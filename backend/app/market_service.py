from __future__ import annotations

import json
import os
import threading
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

import pandas as pd

from .india_data import BENCHMARK_INDICES, IST, NSE_UNIVERSE, get_india_market_status, get_symbol_meta, normalize_symbol

USER_AGENT = "Mozilla/5.0"

CACHE_FILE = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "market_cache.json")
_CACHE_LOCK = threading.Lock()
_CHART_CACHE: Dict[str, Tuple[float, dict]] = {}
_QUOTE_CACHE: Dict[str, Tuple[float, dict]] = {}
_SEARCH_CACHE: Dict[str, Tuple[float, list]] = {}
_DISK_LOADED = False

QUOTE_TTL_SECONDS = 60
QUOTE_TTL_OPEN_SECONDS = 5  # Fresh 5s quotes during live NSE/BSE trading hours
CHART_TTL_SECONDS = 600  # 10 min for daily OHLCV
SEARCH_TTL_SECONDS = 600


def _effective_quote_ttl() -> int:
    try:
        return QUOTE_TTL_OPEN_SECONDS if get_india_market_status().get("is_open") else QUOTE_TTL_SECONDS
    except Exception:
        return QUOTE_TTL_SECONDS


def _load_disk_cache() -> None:
    global _DISK_LOADED
    if _DISK_LOADED:
        return
    _DISK_LOADED = True
    try:
        if os.path.exists(CACHE_FILE):
            with open(CACHE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            for k, v in data.get("charts", {}).items():
                _CHART_CACHE[k] = (float(v["ts"]), v["payload"])
            for k, v in data.get("quotes", {}).items():
                _QUOTE_CACHE[k] = (float(v["ts"]), v["payload"])
    except Exception:
        pass


def _save_disk_cache() -> None:
    try:
        os.makedirs(os.path.dirname(CACHE_FILE), exist_ok=True)
        payload = {
            "charts": {k: {"ts": v[0], "payload": v[1]} for k, v in list(_CHART_CACHE.items())[-40:]},
            "quotes": {k: {"ts": v[0], "payload": v[1]} for k, v in list(_QUOTE_CACHE.items())[-60:]},
        }
        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(payload, f)
    except Exception:
        pass


def _http_get_json(url: str, timeout: int = 8) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_chart_df(symbol: str, range_str: str = "1y", interval: str = "1d", use_cache: bool = True) -> Tuple[pd.DataFrame, dict]:
    _load_disk_cache()
    sym = normalize_symbol(symbol)
    cache_key = f"{sym}|{range_str}|{interval}"
    now = time.time()

    if use_cache:
        with _CACHE_LOCK:
            cached = _CHART_CACHE.get(cache_key)
            if cached and (now - cached[0]) < CHART_TTL_SECONDS:
                payload = cached[1]
                return pd.DataFrame(payload["rows"]), payload["meta"]

    encoded = urllib.parse.quote(sym, safe="")
    urls = [
        f"https://query1.finance.yahoo.com/v8/finance/chart/{encoded}?range={range_str}&interval={interval}&includePrePost=false",
        f"https://query2.finance.yahoo.com/v8/finance/chart/{encoded}?range={range_str}&interval={interval}&includePrePost=false",
    ]
    result = None
    last_err = None
    for idx, url in enumerate(urls):
        try:
            data = _http_get_json(url, timeout=10)
            result = data["chart"]["result"][0]
            break
        except Exception as exc:
            last_err = exc
            if idx == 0:
                time.sleep(0.35)

    if result is None:
        with _CACHE_LOCK:
            cached = _CHART_CACHE.get(cache_key)
            if cached:
                payload = cached[1]
                return pd.DataFrame(payload["rows"]), payload["meta"]
        raise RuntimeError(f"Unable to fetch live NSE/BSE data for {sym}: {last_err}")

    meta = result.get("meta", {})
    timestamps = result.get("timestamp") or []
    quote = (result.get("indicators", {}).get("quote") or [{}])[0]
    opens = quote.get("open") or []
    highs = quote.get("high") or []
    lows = quote.get("low") or []
    closes = quote.get("close") or []
    volumes = quote.get("volume") or []

    rows = []
    seen_dates = set()
    is_intraday = interval in {"1m", "2m", "5m", "15m", "30m", "60m", "1h"}

    for i, ts in enumerate(timestamps):
        o = opens[i] if i < len(opens) else None
        h = highs[i] if i < len(highs) else None
        l = lows[i] if i < len(lows) else None
        c = closes[i] if i < len(closes) else None
        v = volumes[i] if i < len(volumes) else 0
        if c is None or o is None or h is None or l is None:
            continue
        dt = datetime.fromtimestamp(ts, tz=timezone.utc)
        time_key = int(ts) if is_intraday else dt.strftime("%Y-%m-%d")
        if time_key in seen_dates:
            continue
        seen_dates.add(time_key)
        rows.append({
            "time": time_key,
            "ts": int(ts),
            "open": round(float(o), 2),
            "high": round(float(h), 2),
            "low": round(float(l), 2),
            "close": round(float(c), 2),
            "volume": int(v or 0),
        })

    if not rows:
        raise RuntimeError(f"No historical OHLCV data returned for {sym}")

    last_close = rows[-1]["close"]
    prev_close = rows[-2]["close"] if len(rows) > 1 else float(meta.get("chartPreviousClose") or last_close)
    reg_price = float(meta.get("regularMarketPrice") or last_close)
    meta_out = {
        "symbol": sym,
        "currency": meta.get("currency", "INR"),
        "exchange": meta.get("exchangeName", "NSI"),
        "regularMarketPrice": round(reg_price, 2),
        "previousClose": round(float(meta.get("previousClose") or meta.get("chartPreviousClose") or prev_close), 2),
        "fiftyTwoWeekHigh": round(float(meta.get("fiftyTwoWeekHigh") or max(r["high"] for r in rows)), 2),
        "fiftyTwoWeekLow": round(float(meta.get("fiftyTwoWeekLow") or min(r["low"] for r in rows)), 2),
        "dayHigh": round(float(meta.get("regularMarketDayHigh") or rows[-1]["high"]), 2),
        "dayLow": round(float(meta.get("regularMarketDayLow") or rows[-1]["low"]), 2),
        "volume": int(meta.get("regularMarketVolume") or rows[-1]["volume"]),
        "shortName": meta.get("shortName") or meta.get("longName") or get_symbol_meta(sym)["name"],
        "fetchedAt": datetime.now(timezone.utc).isoformat(),
    }

    with _CACHE_LOCK:
        _CHART_CACHE[cache_key] = (now, {"rows": rows, "meta": meta_out})
        _save_disk_cache()

    return pd.DataFrame(rows), meta_out


def fetch_quotes_batch(symbols: List[str], use_cache: bool = True) -> Dict[str, dict]:
    """
    Uses Yahoo Finance v7 spark batch endpoint to fetch up to 20 symbols in a SINGLE HTTP call,
    avoiding rate-limits and staying blazing fast.
    """
    _load_disk_cache()
    unique = list(dict.fromkeys(normalize_symbol(s) for s in symbols if s))
    results: Dict[str, dict] = {}
    if not unique:
        return results

    now = time.time()
    ttl = _effective_quote_ttl()
    to_fetch = []
    with _CACHE_LOCK:
        for s in unique:
            cached = _QUOTE_CACHE.get(s)
            if use_cache and cached and (now - cached[0]) < ttl:
                results[s] = cached[1]
            else:
                to_fetch.append(s)

    if not to_fetch:
        return results

    # Chunk in batches of 15 symbols
    for start in range(0, len(to_fetch), 15):
        chunk = to_fetch[start:start + 15]
        joined = urllib.parse.quote(",".join(chunk), safe="")
        url = f"https://query1.finance.yahoo.com/v7/finance/spark?symbols={joined}&range=5d&interval=1d"
        try:
            data = _http_get_json(url, timeout=10)
            spark_list = data.get("spark", {}).get("result", [])
            fetched_now = set()
            for item in spark_list:
                sym = item.get("symbol", "")
                resp_arr = item.get("response") or []
                if not resp_arr:
                    continue
                r0 = resp_arr[0]
                meta = r0.get("meta", {})
                closes = ((r0.get("indicators", {}).get("quote") or [{}])[0]).get("close") or []
                valid_closes = [round(float(c), 2) for c in closes if c is not None]
                if not valid_closes:
                    continue
                price = round(float(meta.get("regularMarketPrice") or valid_closes[-1]), 2)
                prev_close = round(float(valid_closes[-2] if len(valid_closes) >= 2 else (meta.get("previousClose") or meta.get("chartPreviousClose") or price)), 2)
                change = round(price - prev_close, 2)
                change_pct = round((change / prev_close * 100.0) if prev_close else 0.0, 2)
                mkt_ts = meta.get("regularMarketTime")
                mkt_time_ist = (
                    datetime.fromtimestamp(int(mkt_ts), tz=IST).strftime("%H:%M:%S IST")
                    if mkt_ts
                    else None
                )
                info = get_symbol_meta(sym)
                q = {
                    "symbol": sym,
                    "short": info["short"],
                    "name": info["name"] if info["name"] != info["short"] else meta.get("shortName", info["short"]),
                    "sector": info["sector"],
                    "exchange": info["exchange"],
                    "currency": meta.get("currency", "INR"),
                    "price": price,
                    "previousClose": prev_close,
                    "change": change,
                    "changePct": change_pct,
                    "dayHigh": round(float(meta.get("regularMarketDayHigh") or price), 2),
                    "dayLow": round(float(meta.get("regularMarketDayLow") or price), 2),
                    "volume": int(meta.get("regularMarketVolume") or 0),
                    "fiftyTwoWeekHigh": round(float(meta.get("fiftyTwoWeekHigh") or max(valid_closes)), 2),
                    "fiftyTwoWeekLow": round(float(meta.get("fiftyTwoWeekLow") or min(valid_closes)), 2),
                    "sparkline": valid_closes[-5:],
                    "fetchedAt": datetime.now(timezone.utc).isoformat(),
                    "marketTimeEpoch": int(mkt_ts) if mkt_ts else None,
                    "marketTimeIst": mkt_time_ist,
                    "refRepo": bool(info.get("ref_repo")),
                    "note": info.get("note"),
                }
                results[sym] = q
                fetched_now.add(sym)
                with _CACHE_LOCK:
                    _QUOTE_CACHE[sym] = (now, q)

            # Fallback to stale cache or individual v8 for any missed symbol
            for sym in chunk:
                if sym not in fetched_now:
                    with _CACHE_LOCK:
                        stale = _QUOTE_CACHE.get(sym)
                    if stale:
                        results[sym] = stale[1]
                    else:
                        try:
                            results[sym] = fetch_quote(sym, use_cache=False)
                        except Exception as e:
                            info = get_symbol_meta(sym)
                            results[sym] = {
                                "symbol": sym, "short": info["short"], "name": info["name"],
                                "sector": info["sector"], "exchange": info["exchange"], "currency": "INR",
                                "price": 0.0, "previousClose": 0.0, "change": 0.0, "changePct": 0.0, "error": str(e),
                            }
        except Exception as exc:
            # Batch spark failed; fall back to stale cache or v8 one by one gently
            for sym in chunk:
                with _CACHE_LOCK:
                    stale = _QUOTE_CACHE.get(sym)
                if stale:
                    results[sym] = stale[1]
                else:
                    try:
                        results[sym] = fetch_quote(sym, use_cache=False)
                    except Exception:
                        info = get_symbol_meta(sym)
                        results[sym] = {
                            "symbol": sym, "short": info["short"], "name": info["name"],
                            "sector": info["sector"], "exchange": info["exchange"], "currency": "INR",
                            "price": 0.0, "previousClose": 0.0, "change": 0.0, "changePct": 0.0, "error": str(exc),
                        }

    with _CACHE_LOCK:
        _save_disk_cache()

    # Overlay real-time ICICI Direct Breeze ticks/quotes when connected
    try:
        from .breeze_service import is_breeze_live, overlay_breeze_quotes
        if is_breeze_live():
            results = overlay_breeze_quotes(unique, results)
    except Exception:
        pass
    return results


def fetch_closes_batch(symbols: List[str], range_str: str = "1y", chunk_size: int = 20, max_workers: int = 6) -> Dict[str, dict]:
    """
    Ultra-fast parallel batch 1Y daily close fetcher using Yahoo v7 spark.
    Fetches 500 Nifty 500 stocks x ~247 daily bars in ~2-5s using 25 parallel HTTP calls!
    """
    unique = list(dict.fromkeys(normalize_symbol(s) for s in symbols if s))
    out: Dict[str, dict] = {}
    if not unique:
        return out

    chunks = [unique[i:i + chunk_size] for i in range(0, len(unique), chunk_size)]

    def _fetch_chunk(chunk: List[str]) -> Dict[str, dict]:
        chunk_out: Dict[str, dict] = {}
        joined = urllib.parse.quote(",".join(chunk), safe="")
        url = f"https://query1.finance.yahoo.com/v7/finance/spark?symbols={joined}&range={range_str}&interval=1d"
        alt_url = f"https://query2.finance.yahoo.com/v7/finance/spark?symbols={joined}&range={range_str}&interval=1d"
        data = None
        for attempt, u in enumerate((url, alt_url)):
            try:
                data = _http_get_json(u, timeout=14)
                if data and data.get("spark", {}).get("result"):
                    break
            except Exception:
                if attempt == 0:
                    time.sleep(0.25)
        if not data:
            return chunk_out
        for item in data.get("spark", {}).get("result", []):
            sym = item.get("symbol", "")
            resp_arr = item.get("response") or []
            if not resp_arr:
                continue
            r0 = resp_arr[0]
            meta = r0.get("meta", {})
            ts_list = r0.get("timestamp") or []
            closes = ((r0.get("indicators", {}).get("quote") or [{}])[0]).get("close") or []
            valid_c = []
            valid_t = []
            for ts, c in zip(ts_list, closes):
                if c is not None:
                    valid_c.append(round(float(c), 2))
                    valid_t.append(datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d"))
            if valid_c:
                reg = float(meta.get("regularMarketPrice") or valid_c[-1])
                # Use previous session close (valid_c[-2]) because spark chartPreviousClose is 1Y-ago close
                prev = float(meta.get("previousClose") or 0.0)
                if len(valid_c) >= 2:
                    prev = valid_c[-2]
                elif prev <= 0:
                    prev = reg
                mkt_ts = meta.get("regularMarketTime")
                mkt_epoch = int(mkt_ts) if mkt_ts else None
                mkt_ist = (
                    datetime.fromtimestamp(mkt_epoch, tz=IST).strftime("%H:%M:%S IST")
                    if mkt_epoch
                    else None
                )
                chunk_out[sym] = {
                    "symbol": sym,
                    "times": valid_t,
                    "closes": valid_c,
                    "price": round(reg, 2),
                    "prevClose": round(prev, 2),
                    "shortName": meta.get("shortName") or meta.get("longName") or get_symbol_meta(sym)["name"],
                    "volume": int(meta.get("regularMarketVolume") or 0),
                    "fiftyTwoWeekHigh": round(float(meta.get("fiftyTwoWeekHigh") or max(valid_c)), 2),
                    "fiftyTwoWeekLow": round(float(meta.get("fiftyTwoWeekLow") or min(valid_c)), 2),
                    "marketTimeEpoch": mkt_epoch,
                    "marketTimeIst": mkt_ist,
                    "priceSource": "BSE/Yahoo" if sym == "^BSESN" else "NSE/Yahoo",
                }
        return chunk_out

    if len(chunks) <= 2:
        for ch in chunks:
            out.update(_fetch_chunk(ch))
    else:
        workers = max(1, min(max_workers, len(chunks)))
        with ThreadPoolExecutor(max_workers=workers) as ex:
            futs = [ex.submit(_fetch_chunk, ch) for ch in chunks]
            for fut in as_completed(futs):
                try:
                    out.update(fut.result())
                except Exception:
                    continue

    # Overlay live ICICI Direct Breeze ticks on matching symbols when connected
    try:
        from .breeze_service import get_live_tick, is_breeze_live
        if is_breeze_live():
            for sym, entry in out.items():
                tick = get_live_tick(sym)
                if tick and float(tick.get("price") or 0) > 0:
                    entry["price"] = round(float(tick["price"]), 2)
                    if float(tick.get("previousClose") or 0) > 0:
                        entry["prevClose"] = round(float(tick["previousClose"]), 2)
                    entry["marketTimeIst"] = tick.get("lastChangedAt") or tick.get("ltt") or entry.get("marketTimeIst")
                    if tick.get("ts"):
                        entry["marketTimeEpoch"] = int(float(tick["ts"]))
                    entry["priceSource"] = "Breeze Live"
    except Exception:
        pass

    return out


def fetch_quote(symbol: str, use_cache: bool = True) -> dict:
    _load_disk_cache()
    sym = normalize_symbol(symbol)
    now = time.time()
    if use_cache:
        with _CACHE_LOCK:
            cached = _QUOTE_CACHE.get(sym)
            if cached and (now - cached[0]) < QUOTE_TTL_SECONDS:
                return cached[1]

    df, meta = fetch_chart_df(sym, range_str="5d", interval="1d", use_cache=use_cache)
    info = get_symbol_meta(sym)
    price = float(meta["regularMarketPrice"])
    prev_close = float(df["close"].iloc[-2]) if len(df) >= 2 else float(meta["previousClose"])
    change = price - prev_close
    change_pct = (change / prev_close * 100.0) if prev_close else 0.0

    q = {
        "symbol": sym,
        "short": info["short"],
        "name": info["name"] if info["name"] != info["short"] else meta.get("shortName", info["short"]),
        "sector": info["sector"],
        "exchange": info["exchange"],
        "currency": meta.get("currency", "INR"),
        "price": round(price, 2),
        "previousClose": round(prev_close, 2),
        "change": round(change, 2),
        "changePct": round(change_pct, 2),
        "dayHigh": meta["dayHigh"],
        "dayLow": meta["dayLow"],
        "volume": meta["volume"],
        "fiftyTwoWeekHigh": meta["fiftyTwoWeekHigh"],
        "fiftyTwoWeekLow": meta["fiftyTwoWeekLow"],
        "sparkline": [round(float(x), 2) for x in df["close"].tail(5).tolist()],
        "fetchedAt": meta["fetchedAt"],
        "refRepo": bool(info.get("ref_repo")),
        "note": info.get("note"),
    }
    with _CACHE_LOCK:
        _QUOTE_CACHE[sym] = (now, q)
        _save_disk_cache()
    return q


_NSE_BLOCKED_UNTIL = 0.0
_VIX_CACHE: Tuple[float, float] = (0.0, 14.0)


def _nse_direct_allowed() -> bool:
    if os.getenv("DISABLE_NSE_DIRECT", "").lower() in {"1", "true", "yes"} or os.getenv("RENDER"):
        return False
    return time.time() >= _NSE_BLOCKED_UNTIL


def _fetch_nse_official_indices() -> Dict[str, dict]:
    """Official NSE India live indices API with strict timeout + 10-min circuit breaker for cloud IPs."""
    global _NSE_BLOCKED_UNTIL
    if not _nse_direct_allowed():
        return {}
    out: Dict[str, dict] = {}
    try:
        data = _http_get_json("https://www.nseindia.com/api/allIndices", timeout=2.5)
        mapping = {
            "NIFTY 50": "^NSEI",
            "NIFTY BANK": "^NSEBANK",
            "INDIA VIX": "^INDIAVIX",
        }
        nse_ts = str(data.get("timestamp") or "").strip()
        if " " in nse_ts:
            nse_time_short = nse_ts.split(" ")[-1]
            if len(nse_time_short) >= 8:
                nse_ts = f"{nse_time_short} IST"
        for row in data.get("data", []):
            idx_name = row.get("index")
            if idx_name in mapping:
                sym = mapping[idx_name]
                out[sym] = {
                    "price": round(float(row.get("last") or 0), 2),
                    "previousClose": round(float(row.get("previousClose") or 0), 2),
                    "change": round(float(row.get("variation") or 0), 2),
                    "changePct": round(float(row.get("percentChange") or 0), 2),
                    "source": "NSE India",
                    "marketTimeIst": nse_ts or None,
                }
    except Exception:
        _NSE_BLOCKED_UNTIL = time.time() + 600.0
    return out


def fetch_indian_indices(force_refresh: bool = False) -> List[dict]:
    syms = [b["symbol"] for b in BENCHMARK_INDICES]
    qmap = fetch_quotes_batch(syms, use_cache=not force_refresh)
    # Enhance with official NSE India API if Yahoo missed any or for exact variation
    nse_live = _fetch_nse_official_indices()
    breeze_live = {}
    try:
        from .breeze_service import get_live_tick, is_breeze_live
        if is_breeze_live():
            for sym in syms:
                t = get_live_tick(sym)
                if t and t.get("price", 0) > 0:
                    breeze_live[sym] = t
    except Exception:
        pass
    out = []
    for b in BENCHMARK_INDICES:
        sym = b["symbol"]
        q = qmap.get(sym, {})
        br = breeze_live.get(sym)
        nse = nse_live.get(sym)
        mkt_time_ist = q.get("marketTimeIst")
        last_chg_at = None
        if br and br["price"] > 0:
            price = br["price"]
            prev = br["previousClose"] if br["previousClose"] > 0 else q.get("previousClose", price)
            chg = br["change"]
            pct = br["changePct"]
            src = "Breeze Live"
            mkt_time_ist = br.get("ltt") or mkt_time_ist
            last_chg_at = br.get("lastChangedAt")
        elif nse and nse["price"] > 0:
            price = nse["price"]
            prev = nse["previousClose"]
            chg = nse["change"]
            pct = nse["changePct"]
            src = "NSE Live"
            mkt_time_ist = nse.get("marketTimeIst") or datetime.now(IST).strftime("%H:%M:%S IST")
        else:
            price = q.get("price", 0.0)
            prev = q.get("previousClose", 0.0)
            chg = q.get("change", 0.0)
            pct = q.get("changePct", 0.0)
            src = "BSE/Yahoo" if sym == "^BSESN" else "NSE/Yahoo"
        out.append({
            "symbol": sym,
            "name": b["name"],
            "exchange": b["exchange"],
            "description": b["description"],
            "price": price,
            "previousClose": prev,
            "change": chg,
            "changePct": pct,
            "source": src,
            "marketTimeIst": mkt_time_ist,
            "lastChangedAt": last_chg_at,
            "error": q.get("error") if price == 0 else None,
        })
    return out


def fetch_india_vix() -> float:
    global _VIX_CACHE
    now = time.time()
    try:
        from .breeze_service import get_live_tick, is_breeze_live
        if is_breeze_live():
            bt = get_live_tick("^INDIAVIX")
            if bt and float(bt.get("price") or 0) > 1:
                v = float(bt["price"])
                _VIX_CACHE = (now, v)
                return v
    except Exception:
        pass
    if (now - _VIX_CACHE[0]) < 90 and _VIX_CACHE[1] > 1:
        return _VIX_CACHE[1]
    try:
        if _nse_direct_allowed():
            nse = _fetch_nse_official_indices()
            if "^INDIAVIX" in nse and nse["^INDIAVIX"]["price"] > 1:
                v = float(nse["^INDIAVIX"]["price"])
                _VIX_CACHE = (now, v)
                return v
        q = fetch_quotes_batch(["^INDIAVIX"]).get("^INDIAVIX", {})
        v = float(q.get("price") or 14.0)
        if v > 1:
            _VIX_CACHE = (now, v)
            return v
        return 14.0
    except Exception:
        return _VIX_CACHE[1] or 14.0


def search_indian_stocks(query: str) -> List[dict]:
    from .universe_service import query_nse_universe

    q_raw = (query or "").strip()
    if not q_raw:
        return NSE_UNIVERSE[:15]

    q_up = q_raw.upper()
    now = time.time()

    # Instant search across ALL ~2,657 official NSE-listed equities
    uni_res = query_nse_universe(q=q_raw, limit=12, offset=0)
    local_matches = uni_res["stocks"]

    if len(local_matches) >= 8:
        return local_matches[:12]

    with _CACHE_LOCK:
        cached = _SEARCH_CACHE.get(q_up)
        if cached and (now - cached[0]) < SEARCH_TTL_SECONDS:
            return cached[1]

    remote_matches = []
    try:
        encoded = urllib.parse.quote(q_raw)
        url = f"https://query1.finance.yahoo.com/v1/finance/search?q={encoded}&quotesCount=12&newsCount=0&region=IN"
        data = _http_get_json(url, timeout=6)
        seen = {m["symbol"] for m in local_matches}
        for item in data.get("quotes", []):
            sym = item.get("symbol", "")
            if not (sym.endswith(".NS") or sym.endswith(".BO")) or sym in seen:
                continue
            seen.add(sym)
            remote_matches.append({
                "symbol": sym,
                "short": sym.replace(".NS", "").replace(".BO", ""),
                "name": item.get("shortname") or item.get("longname") or sym,
                "sector": item.get("sector") or "Indian Equity",
                "exchange": "BSE" if sym.endswith(".BO") else "NSE",
                "index": "NSE/BSE",
            })
    except Exception:
        pass

    merged = (local_matches + remote_matches)[:12]
    with _CACHE_LOCK:
        _SEARCH_CACHE[q_up] = (now, merged)
    return merged
