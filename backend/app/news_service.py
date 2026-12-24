from __future__ import annotations

import hashlib
import html
import json
import os
import re
import threading
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Dict, List, Optional, Tuple

from .india_data import IST, NEWS_KEYWORDS_BY_SYMBOL, NSE_UNIVERSE, get_symbol_meta, normalize_symbol

USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"

_NEWS_LOCK = threading.Lock()
_NEWS_CACHE: Dict[str, Tuple[float, dict]] = {}
NEWS_TTL_SECONDS = 120  # 2 minutes for live news auto-refresh

# Domain-tuned Indian equity lexicon (weighted)
BULLISH_TERMS: Dict[str, float] = {
    "surge": 1.6, "surges": 1.6, "soar": 1.7, "soars": 1.7, "rally": 1.6, "rallies": 1.6,
    "jump": 1.3, "jumps": 1.3, "gain": 1.1, "gains": 1.1, "climb": 1.1, "climbs": 1.1,
    "record high": 1.9, "all-time high": 1.9, "52-week high": 1.5, "breakout": 1.4,
    "bullish": 1.6, "outperform": 1.5, "upgrade": 1.7, "upgrades": 1.7, "buy rating": 1.7,
    "beats estimates": 1.9, "beat estimates": 1.9, "beats": 1.3, "strong": 1.0,
    "profit jumps": 1.8, "profit rises": 1.6, "profit surges": 1.9, "net profit up": 1.7,
    "revenue up": 1.4, "growth": 0.9, "expansion": 1.0, "order win": 1.7, "deal win": 1.6,
    "bagged order": 1.7, "dividend": 1.2, "buyback": 1.6, "bonus issue": 1.4,
    "rate cut": 1.7, "rbi cuts": 1.8, "fii buying": 1.5, "inflows": 1.2, "positive": 0.9,
    "recovery": 1.1, "rebound": 1.3, "momentum": 0.8, "boost": 1.2, "bull run": 1.7,
    "green": 0.7, "higher": 0.7, "rise": 0.9, "rises": 0.9, "upbeat": 1.2, "tops": 1.1,
    "multibagger": 1.4, "robust": 1.2, "resilient": 1.0, "accumulate": 1.3, "overweight": 1.3,
}

BEARISH_TERMS: Dict[str, float] = {
    "crash": -2.0, "crashes": -2.0, "plunge": -1.8, "plunges": -1.8, "slump": -1.6, "slumps": -1.6,
    "tumble": -1.6, "tumbles": -1.6, "tank": -1.7, "tanks": -1.7, "fall": -1.0, "falls": -1.0,
    "drop": -1.0, "drops": -1.0, "decline": -1.1, "declines": -1.1, "slip": -1.0, "slips": -1.0,
    "sell-off": -1.7, "selloff": -1.7, "bloodbath": -2.0, "wipe out": -1.8,
    "bearish": -1.6, "downgrade": -1.7, "downgrades": -1.7, "sell rating": -1.7, "underperform": -1.5,
    "misses estimates": -1.9, "miss estimates": -1.9, "miss": -1.2, "weak": -1.1,
    "profit falls": -1.7, "profit drops": -1.7, "net loss": -1.9, "loss widens": -1.8,
    "margin pressure": -1.4, "headwinds": -1.2, "slowdown": -1.3, "recession": -1.6,
    "rate hike": -1.6, "fii selling": -1.5, "outflows": -1.3, "inflation": -0.9,
    "sebi probe": -1.9, "penalty": -1.5, "fine": -1.1, "fraud": -2.0, "default": -2.0,
    "warning": -1.2, "cut target": -1.5, "lower": -0.7, "red": -0.7, "pressure": -1.0,
    "volatile": -0.6, "uncertainty": -0.8, "tension": -0.9, "tariff": -1.1, "52-week low": -1.5,
    "layoffs": -1.3, "resigns": -1.0, "scandal": -1.9, "underweight": -1.2,
}

NEGATIONS = {"not", "no", "never", "without", "fails", "failed", "neither", "barely", "hardly", "despite"}

INTENSIFIERS = {"sharply": 1.35, "strongly": 1.3, "heavily": 1.35, "massively": 1.4, "record": 1.25, "steep": 1.3, "slightly": 0.65, "modest": 0.7}


def _strip_html(text: str) -> str:
    if not text:
        return ""
    clean = html.unescape(text)
    clean = re.sub(r"<[^>]+>", " ", clean)
    clean = re.sub(r"\s+", " ", clean).strip()
    return clean


def score_sentiment(text: str) -> Tuple[float, str, List[str]]:
    if not text:
        return 0.0, "Neutral", []

    lower = text.lower()
    words = re.findall(r"[a-z0-9'-]+", lower)
    total = 0.0
    matched: List[str] = []

    # Multi-word phrases first
    consumed_phrases = []
    for term_map in (BULLISH_TERMS, BEARISH_TERMS):
        for phrase, weight in term_map.items():
            if " " in phrase and phrase in lower:
                total += weight
                matched.append(phrase)
                consumed_phrases.append(phrase)

    # Single tokens with local negation/intensifier window
    for i, w in enumerate(words):
        weight = BULLISH_TERMS.get(w) or BEARISH_TERMS.get(w)
        if weight is None:
            continue
        if any(w in ph for ph in consumed_phrases):
            continue
        window = words[max(0, i - 3):i]
        mult = 1.0
        for prev in window:
            if prev in INTENSIFIERS:
                mult *= INTENSIFIERS[prev]
        if any(prev in NEGATIONS for prev in window[-2:]):
            weight *= -0.75
        total += weight * mult
        matched.append(w)

    # Smooth squashing to [-1, 1]
    score = round(total / (abs(total) + 2.5), 3) if total != 0 else 0.0
    if score >= 0.22:
        label = "Bullish"
    elif score <= -0.22:
        label = "Bearish"
    else:
        label = "Neutral"
    return score, label, matched[:5]


def _parse_pubdate(raw: str) -> Tuple[str, float]:
    if not raw:
        now = datetime.now(IST)
        return now.strftime("%d %b, %H:%M IST"), now.timestamp()
    try:
        dt = parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        dt_ist = dt.astimezone(IST)
        return dt_ist.strftime("%d %b, %H:%M IST"), dt.timestamp()
    except Exception:
        try:
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone(IST)
            return dt.strftime("%d %b, %H:%M IST"), dt.timestamp()
        except Exception:
            now = datetime.now(IST)
            return now.strftime("%d %b, %H:%M IST"), now.timestamp()


def _detect_tickers(text: str) -> List[str]:
    up = text.upper()
    hits = []
    checks = [
        ("TCS.NS", ["TCS", "TATA CONSULTANCY"]),
        ("INFY.NS", ["INFOSYS", "INFY"]),
        ("ICICIBANK.NS", ["ICICI BANK", "ICICIBANK"]),
        ("NESTLEIND.NS", ["NESTLE INDIA", "NESTLEIND", "MAGGI"]),
        ("RELIANCE.NS", ["RELIANCE", "JIO ", "RIL "]),
        ("HDFCBANK.NS", ["HDFC BANK", "HDFCBANK"]),
        ("SBIN.NS", ["STATE BANK OF INDIA", "SBI "]),
        ("ITC.NS", ["ITC LTD", "ITC LIMITED", " ITC "]),
        ("LT.NS", ["LARSEN", "L&T"]),
        ("BHARTIARTL.NS", ["AIRTEL", "BHARTI"]),
        ("TATAMOTORS.NS", ["TATA MOTORS"]),
        ("SUNPHARMA.NS", ["SUN PHARMA"]),
        ("BAJFINANCE.NS", ["BAJAJ FINANCE"]),
        ("ZOMATO.NS", ["ZOMATO", "ETERNAL"]),
        ("TATASTEEL.NS", ["TATA STEEL"]),
    ]
    for sym, keys in checks:
        if any(k in up for k in keys):
            hits.append(sym)
    return hits[:4]


def _fetch_rss(url: str, source_name: str, timeout: int = 7, limit: int = 18) -> Tuple[List[dict], dict]:
    items = []
    t0 = time.time()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/rss+xml, application/xml, text/xml"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
        root = ET.fromstring(raw)
        for el in root.findall(".//item")[:limit]:
            title = _strip_html(el.findtext("title") or "")
            link = (el.findtext("link") or "").strip()
            desc = _strip_html(el.findtext("description") or "")
            pub = el.findtext("pubDate") or ""
            src_el = el.find("source")
            publisher = _strip_html(src_el.text) if src_el is not None and src_el.text else source_name

            # Google News appends " - Publisher" to title
            if " - " in title and source_name.startswith("Google News"):
                parts = title.rsplit(" - ", 1)
                title = parts[0].strip()
                if not publisher or publisher.startswith("Google News"):
                    publisher = parts[1].strip()

            if not title:
                continue
            combined_text = f"{title}. {desc}"
            s_score, s_label, keywords = score_sentiment(combined_text)
            pub_ist, ts = _parse_pubdate(pub)
            items.append({
                "id": hashlib.md5(f"{title}|{link}".encode("utf-8")).hexdigest()[:12],
                "title": title,
                "summary": desc[:220] + ("…" if len(desc) > 220 else ""),
                "link": link,
                "source": publisher,
                "feed": source_name,
                "publishedAt": pub_ist,
                "timestamp": ts,
                "sentimentScore": s_score,
                "sentimentLabel": s_label,
                "keywords": keywords,
                "tickers": _detect_tickers(combined_text),
            })
        status = {"name": source_name, "status": "live", "count": len(items), "latencyMs": int((time.time() - t0) * 1000)}
    except Exception as exc:
        status = {"name": source_name, "status": "error", "count": 0, "error": str(exc)[:120], "latencyMs": int((time.time() - t0) * 1000)}
    return items, status


def _fetch_newsapi(query: str, api_key: str) -> Tuple[List[dict], dict]:
    t0 = time.time()
    try:
        q = urllib.parse.quote(query)
        url = f"https://newsapi.org/v2/everything?q={q}&language=en&sortBy=publishedAt&pageSize=12&apiKey={api_key}"
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=7) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        out = []
        for art in data.get("articles", []):
            title = _strip_html(art.get("title") or "")
            desc = _strip_html(art.get("description") or "")
            if not title or title == "[Removed]":
                continue
            score, label, kws = score_sentiment(f"{title}. {desc}")
            pub_ist, ts = _parse_pubdate(art.get("publishedAt") or "")
            out.append({
                "id": hashlib.md5(f"{title}|{art.get('url','')}".encode()).hexdigest()[:12],
                "title": title,
                "summary": desc[:220],
                "link": art.get("url") or "",
                "source": (art.get("source") or {}).get("name") or "NewsAPI",
                "feed": "NewsAPI.org",
                "publishedAt": pub_ist,
                "timestamp": ts,
                "sentimentScore": score,
                "sentimentLabel": label,
                "keywords": kws,
                "tickers": _detect_tickers(f"{title} {desc}"),
            })
        return out, {"name": "NewsAPI.org", "status": "live", "count": len(out), "latencyMs": int((time.time() - t0) * 1000)}
    except Exception as exc:
        return [], {"name": "NewsAPI.org", "status": "error", "count": 0, "error": str(exc)[:120], "latencyMs": int((time.time() - t0) * 1000)}


def _fetch_gnews(query: str, api_key: str) -> Tuple[List[dict], dict]:
    t0 = time.time()
    try:
        q = urllib.parse.quote(query)
        url = f"https://gnews.io/api/v4/search?q={q}&lang=en&country=in&max=10&apikey={api_key}"
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=7) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        out = []
        for art in data.get("articles", []):
            title = _strip_html(art.get("title") or "")
            desc = _strip_html(art.get("description") or "")
            if not title:
                continue
            score, label, kws = score_sentiment(f"{title}. {desc}")
            pub_ist, ts = _parse_pubdate(art.get("publishedAt") or "")
            out.append({
                "id": hashlib.md5(f"{title}|{art.get('url','')}".encode()).hexdigest()[:12],
                "title": title,
                "summary": desc[:220],
                "link": art.get("url") or "",
                "source": (art.get("source") or {}).get("name") or "GNews",
                "feed": "GNews India",
                "publishedAt": pub_ist,
                "timestamp": ts,
                "sentimentScore": score,
                "sentimentLabel": label,
                "keywords": kws,
                "tickers": _detect_tickers(f"{title} {desc}"),
            })
        return out, {"name": "GNews India", "status": "live", "count": len(out), "latencyMs": int((time.time() - t0) * 1000)}
    except Exception as exc:
        return [], {"name": "GNews India", "status": "error", "count": 0, "error": str(exc)[:120], "latencyMs": int((time.time() - t0) * 1000)}


def _fetch_finnhub_india(api_key: str) -> Tuple[List[dict], dict]:
    t0 = time.time()
    try:
        url = f"https://finnhub.io/api/v1/news?category=general&token={api_key}"
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=7) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        out = []
        for art in (data or [])[:12]:
            title = _strip_html(art.get("headline") or "")
            desc = _strip_html(art.get("summary") or "")
            if not title:
                continue
            score, label, kws = score_sentiment(f"{title}. {desc}")
            ts = float(art.get("datetime") or time.time())
            pub_ist = datetime.fromtimestamp(ts, tz=IST).strftime("%d %b, %H:%M IST")
            out.append({
                "id": hashlib.md5(f"{title}|{art.get('url','')}".encode()).hexdigest()[:12],
                "title": title,
                "summary": desc[:220],
                "link": art.get("url") or "",
                "source": art.get("source") or "Finnhub",
                "feed": "Finnhub",
                "publishedAt": pub_ist,
                "timestamp": ts,
                "sentimentScore": score,
                "sentimentLabel": label,
                "keywords": kws,
                "tickers": _detect_tickers(f"{title} {desc}"),
            })
        return out, {"name": "Finnhub", "status": "live", "count": len(out), "latencyMs": int((time.time() - t0) * 1000)}
    except Exception as exc:
        return [], {"name": "Finnhub", "status": "error", "count": 0, "error": str(exc)[:120], "latencyMs": int((time.time() - t0) * 1000)}


def _aggregate_sentiment(articles: List[dict]) -> dict:
    if not articles:
        return {
            "score": 0.0,
            "label": "Neutral",
            "bullishCount": 0,
            "neutralCount": 0,
            "bearishCount": 0,
            "total": 0,
        }
    now_ts = time.time()
    weighted_sum = 0.0
    weight_total = 0.0
    bull = neu = bear = 0
    for a in articles:
        age_hours = max(0.0, (now_ts - a.get("timestamp", now_ts)) / 3600.0)
        # Freshness exponential decay (half-life ~ 48 hours)
        w = 0.5 ** (age_hours / 48.0)
        weighted_sum += a["sentimentScore"] * w
        weight_total += w
        if a["sentimentLabel"] == "Bullish":
            bull += 1
        elif a["sentimentLabel"] == "Bearish":
            bear += 1
        else:
            neu += 1
    avg = round(weighted_sum / weight_total, 3) if weight_total else 0.0
    label = "Bullish" if avg >= 0.12 else ("Bearish" if avg <= -0.12 else "Neutral")
    return {
        "score": avg,
        "label": label,
        "bullishCount": bull,
        "neutralCount": neu,
        "bearishCount": bear,
        "total": len(articles),
    }


def fetch_news(
    symbol: Optional[str] = None,
    query: Optional[str] = None,
    api_keys: Optional[Dict[str, str]] = None,
    force_refresh: bool = False,
) -> dict:
    keys = api_keys or {}
    newsapi_key = keys.get("newsapi") or os.getenv("NEWSAPI_KEY", "")
    gnews_key = keys.get("gnews") or os.getenv("GNEWS_KEY", "")
    finnhub_key = keys.get("finnhub") or os.getenv("FINNHUB_KEY", "")

    norm_sym = normalize_symbol(symbol) if symbol else None
    cache_key = f"{norm_sym or 'MARKET'}|{query or ''}|{bool(newsapi_key)}|{bool(gnews_key)}|{bool(finnhub_key)}"
    now = time.time()

    if not force_refresh:
        with _NEWS_LOCK:
            cached = _NEWS_CACHE.get(cache_key)
            if cached and (now - cached[0]) < NEWS_TTL_SECONDS:
                return cached[1]

    tasks = []
    if norm_sym:
        meta = get_symbol_meta(norm_sym)
        kw = NEWS_KEYWORDS_BY_SYMBOL.get(norm_sym, f"{meta['name']} NSE share India")
        encoded_kw = urllib.parse.quote(kw)
        tasks.append(("rss", f"https://news.google.com/rss/search?q={encoded_kw}&hl=en-IN&gl=IN&ceid=IN:en", f"Google News India ({meta['short']})", 18))
        encoded_kw2 = urllib.parse.quote(f"{meta['short']} stock results target")
        tasks.append(("rss", f"https://news.google.com/rss/search?q={encoded_kw2}&hl=en-IN&gl=IN&ceid=IN:en", f"Google News India (Analyst)", 10))
        search_q = kw
    elif query:
        encoded_q = urllib.parse.quote(f"{query} India stock market")
        tasks.append(("rss", f"https://news.google.com/rss/search?q={encoded_q}&hl=en-IN&gl=IN&ceid=IN:en", "Google News India Search", 20))
        search_q = query
    else:
        tasks.append(("rss", "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms", "Economic Times Markets", 18))
        tasks.append(("rss", "https://www.moneycontrol.com/rss/latestnews.xml", "Moneycontrol", 16))
        tasks.append(("rss", "https://news.google.com/rss/search?q=Nifty+50+Sensex+NSE+RBI+FII+DII&hl=en-IN&gl=IN&ceid=IN:en", "Google News India (Macro)", 14))
        search_q = "Nifty 50 NSE Sensex India stock market"

    all_articles: List[dict] = []
    statuses: List[dict] = []

    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = []
        for kind, url, name, lim in tasks:
            futs.append(ex.submit(_fetch_rss, url, name, 3.5, lim))
        if newsapi_key:
            futs.append(ex.submit(_fetch_newsapi, search_q, newsapi_key))
        if gnews_key:
            futs.append(ex.submit(_fetch_gnews, search_q, gnews_key))
        if finnhub_key and not norm_sym:
            futs.append(ex.submit(_fetch_finnhub_india, finnhub_key))

        try:
            for fut in as_completed(futs, timeout=5.0):
                try:
                    arts, st = fut.result(timeout=0.5)
                    all_articles.extend(arts)
                    statuses.append(st)
                except Exception:
                    pass
        except Exception:
            pass

    # Deduplicate by normalized title prefix
    seen_titles = set()
    deduped = []
    for a in sorted(all_articles, key=lambda x: x["timestamp"], reverse=True):
        key = re.sub(r"[^a-z0-9]", "", a["title"].lower())[:50]
        if key in seen_titles:
            continue
        seen_titles.add(key)
        if norm_sym and norm_sym not in a["tickers"]:
            a["tickers"] = [norm_sym] + a["tickers"]
        deduped.append(a)

    # Also list unconfigured optional APIs transparently
    if not newsapi_key:
        statuses.append({"name": "NewsAPI.org", "status": "optional", "count": 0, "note": "Add NEWSAPI_KEY to enable"})
    if not gnews_key:
        statuses.append({"name": "GNews India", "status": "optional", "count": 0, "note": "Add GNEWS_KEY to enable"})
    if not finnhub_key:
        statuses.append({"name": "Finnhub", "status": "optional", "count": 0, "note": "Add FINNHUB_KEY to enable"})

    result = {
        "symbol": norm_sym,
        "query": query,
        "articles": deduped[:35],
        "sentiment": _aggregate_sentiment(deduped[:25]),
        "sources": statuses,
        "updatedAt": datetime.now(IST).strftime("%d %b %Y, %H:%M IST"),
    }

    with _NEWS_LOCK:
        _NEWS_CACHE[cache_key] = (now, result)
    return result


def get_sentiment_for_symbols(symbols: List[str], api_keys: Optional[Dict[str, str]] = None) -> Dict[str, dict]:
    unique = list(dict.fromkeys(normalize_symbol(s) for s in symbols if s))
    out: Dict[str, dict] = {}
    with ThreadPoolExecutor(max_workers=min(5, len(unique) or 1)) as ex:
        futs = {ex.submit(fetch_news, s, None, api_keys, False): s for s in unique}
        for fut in as_completed(futs):
            sym = futs[fut]
            try:
                res = fut.result()
                out[sym] = {
                    **res["sentiment"],
                    "topHeadline": res["articles"][0]["title"] if res["articles"] else None,
                    "topLink": res["articles"][0]["link"] if res["articles"] else None,
                }
            except Exception:
                out[sym] = {"score": 0.0, "label": "Neutral", "bullishCount": 0, "neutralCount": 0, "bearishCount": 0, "total": 0}
    return out
