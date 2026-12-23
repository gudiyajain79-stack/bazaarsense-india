from __future__ import annotations

import csv
import io
import json
import os
import threading
import time
import urllib.request
from typing import Dict, List, Optional

from .india_data import NSE_UNIVERSE, SYMBOL_MAP

CACHE_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "nse_universe.json")
NIFTY500_CACHE_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "nifty500_universe.json")
NIFTY500_SEED_PATH = os.path.join(os.path.dirname(__file__), "nifty500_seed.json.gz")
NSE_CSV_URL = "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv"
NSE_INDEX_URLS = [
    "https://nsearchives.nseindia.com/content/indices/{name}",
    "https://niftyindices.com/IndexConstituent/{name}",
]
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
UNIVERSE_TTL_SECONDS = 7 * 24 * 3600  # Refresh full NSE / Nifty 500 list every 7 days

_LOCK = threading.Lock()
_UNIVERSE_CACHE: List[dict] = []
_LAST_LOADED: float = 0.0
_SOURCE_NAME: str = "curated"

_N500_LOCK = threading.Lock()
_N500_CACHE: List[dict] = []
_N500_MAP: Dict[str, dict] = {}
_N500_LAST_LOADED: float = 0.0
_N500_SOURCE: str = "bundled"


def _fetch_nse_index_csv(filename: str, timeout: int = 10) -> List[dict]:
    for tmpl in NSE_INDEX_URLS:
        url = tmpl.format(name=filename)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/csv,*/*"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                txt = resp.read().decode("utf-8", errors="ignore")
            rows = list(csv.DictReader(io.StringIO(txt)))
            if len(rows) >= 40:
                return [{k.strip(): (v or "").strip() for k, v in r.items() if k} for r in rows]
        except Exception:
            continue
    return []


def load_nifty500_universe(force_refresh: bool = False) -> List[dict]:
    """Load official NSE NIFTY 500 constituents tagged with NIFTY 50 / Next 50 / Midcap 150 / Smallcap 250."""
    global _N500_CACHE, _N500_MAP, _N500_LAST_LOADED, _N500_SOURCE
    now = time.time()

    with _N500_LOCK:
        if not force_refresh and _N500_CACHE and (now - _N500_LAST_LOADED) < UNIVERSE_TTL_SECONDS:
            return _N500_CACHE

        if not force_refresh and os.path.exists(NIFTY500_CACHE_PATH):
            try:
                with open(NIFTY500_CACHE_PATH, "r", encoding="utf-8") as f:
                    saved = json.load(f)
                saved_ts = float(saved.get("fetchedAt", 0))
                rows = saved.get("stocks", [])
                if len(rows) >= 450 and (now - saved_ts) < UNIVERSE_TTL_SECONDS:
                    _N500_CACHE = rows
                    _N500_MAP = {r["symbol"]: r for r in rows}
                    _N500_LAST_LOADED = saved_ts
                    _N500_SOURCE = saved.get("source", "NSE Nifty 500 (cached)")
                    return _N500_CACHE
            except Exception:
                pass

    # Prefer bundled seed on non-force startup so load is instantaneous (14KB gzip, <5ms)
    if not force_refresh and os.path.exists(NIFTY500_SEED_PATH):
        try:
            import gzip
            with gzip.open(NIFTY500_SEED_PATH, "rt", encoding="utf-8") as f:
                saved = json.load(f)
            rows = saved.get("stocks", [])
            if len(rows) >= 450:
                with _N500_LOCK:
                    _N500_CACHE = rows
                    _N500_MAP = {r["symbol"]: r for r in rows}
                    _N500_LAST_LOADED = now
                    _N500_SOURCE = saved.get("source", "NSE India Official Nifty 500 (bundled)")
                return _N500_CACHE
        except Exception:
            pass

    # Live fetch from official NSE / NiftyIndices CSVs
    try:
        n500_rows = _fetch_nse_index_csv("ind_nifty500list.csv")
        if len(n500_rows) >= 450:
            n50 = {r.get("Symbol", "").upper() for r in _fetch_nse_index_csv("ind_nifty50list.csv") if r.get("Symbol")}
            nnext50 = {r.get("Symbol", "").upper() for r in _fetch_nse_index_csv("ind_niftynext50list.csv") if r.get("Symbol")}
            nmid150 = {r.get("Symbol", "").upper() for r in _fetch_nse_index_csv("ind_niftymidcap150list.csv") if r.get("Symbol")}
            nsmall250 = {r.get("Symbol", "").upper() for r in _fetch_nse_index_csv("ind_niftysmallcap250list.csv") if r.get("Symbol")}

            parsed: List[dict] = []
            seen = set()
            for r in n500_rows:
                short = r.get("Symbol", "").upper()
                if not short or short in seen:
                    continue
                seen.add(short)
                if short in n50:
                    bucket, cap = "NIFTY 50", "Large Cap"
                elif short in nnext50:
                    bucket, cap = "NIFTY NEXT 50", "Large Cap"
                elif short in nmid150:
                    bucket, cap = "NIFTY MIDCAP 150", "Mid Cap"
                elif short in nsmall250:
                    bucket, cap = "NIFTY SMALLCAP 250", "Small Cap"
                else:
                    bucket, cap = "NIFTY 500", "Mid Cap"
                ind = r.get("Industry") or "Diversified"
                parsed.append({
                    "symbol": f"{short}.NS",
                    "short": short,
                    "name": r.get("Company Name") or short,
                    "sector": ind,
                    "industry": ind,
                    "series": (r.get("Series") or "EQ").upper(),
                    "isin": r.get("ISIN Code") or "",
                    "indexBucket": bucket,
                    "capCategory": cap,
                    "isNifty500": True,
                    "exchange": "NSE",
                })
            # Order: NIFTY 50 -> Next 50 -> Midcap 150 -> Smallcap 250
            order = {"NIFTY 50": 0, "NIFTY NEXT 50": 1, "NIFTY MIDCAP 150": 2, "NIFTY SMALLCAP 250": 3}
            parsed.sort(key=lambda x: (order.get(x["indexBucket"], 4), x["short"]))
            os.makedirs(os.path.dirname(NIFTY500_CACHE_PATH), exist_ok=True)
            src = "NSE India Official Nifty 500 (live)"
            with open(NIFTY500_CACHE_PATH, "w", encoding="utf-8") as f:
                json.dump({"fetchedAt": now, "source": src, "count": len(parsed), "stocks": parsed}, f)
            with _N500_LOCK:
                _N500_CACHE = parsed
                _N500_MAP = {r["symbol"]: r for r in parsed}
                _N500_LAST_LOADED = now
                _N500_SOURCE = src
            return _N500_CACHE
    except Exception:
        pass

    # Final fallback: bundled seed or curated list
    if os.path.exists(NIFTY500_SEED_PATH):
        try:
            import gzip
            with gzip.open(NIFTY500_SEED_PATH, "rt", encoding="utf-8") as f:
                saved = json.load(f)
            rows = saved.get("stocks", [])
            if rows:
                with _N500_LOCK:
                    _N500_CACHE = rows
                    _N500_MAP = {r["symbol"]: r for r in rows}
                    _N500_LAST_LOADED = now
                    _N500_SOURCE = saved.get("source", "NSE India Official Nifty 500 (bundled)")
                return _N500_CACHE
        except Exception:
            pass

    fallback = [
        {
            **item,
            "industry": item.get("sector", "Diversified"),
            "series": "EQ",
            "isin": "",
            "indexBucket": item.get("index", "NIFTY 50"),
            "capCategory": "Large Cap",
            "isNifty500": True,
            "exchange": "NSE",
        }
        for item in NSE_UNIVERSE
    ]
    with _N500_LOCK:
        _N500_CACHE = fallback
        _N500_MAP = {r["symbol"]: r for r in fallback}
        _N500_LAST_LOADED = now
        _N500_SOURCE = "Curated NIFTY 50 fallback"
    return _N500_CACHE


def get_nifty500_meta(symbol: str) -> Optional[dict]:
    if not _N500_MAP:
        load_nifty500_universe()
    s = symbol.strip().upper()
    if not s.endswith(".NS") and not s.endswith(".BO"):
        s = f"{s}.NS"
    return _N500_MAP.get(s)


def get_nifty500_source() -> str:
    return _N500_SOURCE


def _load_financedatabase_india_meta() -> Dict[str, dict]:
    """Optional JerBouma/FinanceDatabase enrichment (disabled on <=512MB free cloud to prevent OOM!)."""
    if os.getenv("ENABLE_FINANCEDATABASE", "1").lower() in {"0", "false", "no"}:
        return {}
    meta: Dict[str, dict] = {}
    try:
        import gc
        import financedatabase as fd
        eq = fd.Equities()
        df = eq.data
        in_df = df[df.index.astype(str).str.endswith(".NS")]
        for sym, row in in_df.iterrows():
            sec = row.get("sector")
            ind = row.get("industry")
            mcap = row.get("market_cap")
            meta[str(sym)] = {
                "sector": str(sec) if sec == sec and sec else "",
                "industry": str(ind) if ind == ind and ind else "",
                "marketCap": str(mcap) if mcap == mcap and mcap else "",
            }
        del df, in_df, eq
        gc.collect()
    except Exception:
        pass
    return meta


def _enrich_with_nifty500(items: List[dict]) -> List[dict]:
    n500 = load_nifty500_universe()
    n500_by_sym = {x["symbol"]: x for x in n500}
    enriched = []
    for row in items:
        sym = row.get("symbol", "")
        meta = n500_by_sym.get(sym)
        if meta:
            enriched.append({
                **row,
                "isNifty500": True,
                "indexBucket": meta["indexBucket"],
                "capCategory": meta["capCategory"],
                "index": meta["indexBucket"],
                "industry": row.get("industry") or meta["industry"],
                "marketCap": meta["capCategory"],
            })
        else:
            enriched.append({
                **row,
                "isNifty500": False,
                "indexBucket": row.get("index", "NSE EQ"),
                "capCategory": row.get("marketCap") or "",
            })
    seen_syms = {r.get("symbol", "") for r in enriched}
    for sym, meta in n500_by_sym.items():
        if sym not in seen_syms:
            enriched.append({
                "symbol": sym,
                "short": meta["short"],
                "name": meta["name"],
                "series": meta.get("series", "EQ"),
                "sector": meta["sector"],
                "industry": meta["industry"],
                "marketCap": meta["capCategory"],
                "capCategory": meta["capCategory"],
                "index": meta["indexBucket"],
                "indexBucket": meta["indexBucket"],
                "exchange": "NSE",
                "isin": meta.get("isin", ""),
                "listingDate": "",
                "faceValue": "",
                "isLiquidCore": False,
                "isNifty500": True,
            })
    bucket_order = {"NIFTY 50": 0, "NIFTY NEXT 50": 1, "NIFTY MIDCAP 150": 2, "NIFTY SMALLCAP 250": 3}
    enriched.sort(key=lambda x: (
        0 if x.get("isLiquidCore") else (1 if x.get("isNifty500") else 2),
        bucket_order.get(x.get("indexBucket", ""), 9),
        0 if x.get("series") == "EQ" else 1,
        x.get("short", ""),
    ))
    return enriched


def _build_from_csv(text: str) -> List[dict]:
    fd_meta = _load_financedatabase_india_meta()
    reader = csv.DictReader(io.StringIO(text))
    items: List[dict] = []
    seen = set()
    for row in reader:
        # Handle leading spaces in NSE CSV headers
        clean_row = {k.strip(): (v or "").strip() for k, v in row.items() if k}
        short = clean_row.get("SYMBOL", "").upper()
        if not short:
            continue
        sym = f"{short}.NS"
        if sym in seen:
            continue
        seen.add(sym)
        series = clean_row.get("SERIES", "EQ").upper()
        curated = SYMBOL_MAP.get(sym)
        fd_info = fd_meta.get(sym, {})
        sector = curated["sector"] if curated else (fd_info.get("sector") or "NSE Listed Equity")
        items.append({
            "symbol": sym,
            "short": short,
            "name": curated["name"] if curated else clean_row.get("NAME OF COMPANY", short),
            "series": series,
            "sector": sector,
            "industry": fd_info.get("industry", ""),
            "marketCap": fd_info.get("marketCap", "Large Cap" if curated else ""),
            "index": curated["index"] if curated else ("NSE EQ" if series == "EQ" else f"NSE {series}"),
            "exchange": "NSE",
            "isin": clean_row.get("ISIN NUMBER", ""),
            "listingDate": clean_row.get("DATE OF LISTING", ""),
            "faceValue": clean_row.get("FACE VALUE", ""),
            "isLiquidCore": bool(curated),
        })
    return _enrich_with_nifty500(items)


def load_full_nse_universe(force_refresh: bool = False) -> List[dict]:
    global _UNIVERSE_CACHE, _LAST_LOADED, _SOURCE_NAME
    now = time.time()

    with _LOCK:
        if not force_refresh and _UNIVERSE_CACHE and (now - _LAST_LOADED) < UNIVERSE_TTL_SECONDS:
            return _UNIVERSE_CACHE

        # Try reading disk cache first
        if not force_refresh and os.path.exists(CACHE_PATH):
            try:
                with open(CACHE_PATH, "r", encoding="utf-8") as f:
                    saved = json.load(f)
                saved_ts = float(saved.get("fetchedAt", 0))
                rows = saved.get("stocks", [])
                if rows and (now - saved_ts) < UNIVERSE_TTL_SECONDS:
                    _UNIVERSE_CACHE = _enrich_with_nifty500(rows)
                    _LAST_LOADED = saved_ts
                    _SOURCE_NAME = saved.get("source", "NSE India CSV (cached)")
                    return _UNIVERSE_CACHE
            except Exception:
                pass

    # Check bundled 91KB nse_seed.json.gz FIRST if offline/slow (instant 12ms load of ALL 2,657 NSE stocks on Render!)
    seed_gz = os.path.join(os.path.dirname(__file__), "nse_seed.json.gz")
    if not force_refresh and os.path.exists(seed_gz):
        try:
            import gzip
            with gzip.open(seed_gz, "rt", encoding="utf-8") as f:
                saved = json.load(f)
            if saved.get("stocks") and len(saved["stocks"]) >= 1000:
                enriched = _enrich_with_nifty500(saved["stocks"])
                with _LOCK:
                    _UNIVERSE_CACHE = enriched
                    _LAST_LOADED = now
                    _SOURCE_NAME = "NSE India EQUITY_L.csv + NIFTY 500 + FinanceDatabase"
                return _UNIVERSE_CACHE
        except Exception:
            pass

    # Download official NSE equity master CSV (~2,600+ stocks)
    try:
        req = urllib.request.Request(NSE_CSV_URL, headers={"User-Agent": USER_AGENT, "Accept": "text/csv"})
        with urllib.request.urlopen(req, timeout=12) as resp:
            text = resp.read().decode("utf-8", errors="ignore")
        parsed = _build_from_csv(text)
        if len(parsed) >= 500:
            os.makedirs(os.path.dirname(CACHE_PATH), exist_ok=True)
            with open(CACHE_PATH, "w", encoding="utf-8") as f:
                json.dump({"fetchedAt": now, "source": "NSE India EQUITY_L.csv + NIFTY 500 (official)", "count": len(parsed), "stocks": parsed}, f)
            with _LOCK:
                _UNIVERSE_CACHE = parsed
                _LAST_LOADED = now
                _SOURCE_NAME = "NSE India EQUITY_L.csv + NIFTY 500 (official)"
            return _UNIVERSE_CACHE
    except Exception:
        pass

    # Fallback to stale disk cache, bundled 91KB nse_seed.json.gz (ALL 2,657 stocks!), or curated list
    seed_gz = os.path.join(os.path.dirname(__file__), "nse_seed.json.gz")
    if os.path.exists(seed_gz):
        try:
            import gzip
            with gzip.open(seed_gz, "rt", encoding="utf-8") as f:
                saved = json.load(f)
            if saved.get("stocks"):
                enriched = _enrich_with_nifty500(saved["stocks"])
                with _LOCK:
                    _UNIVERSE_CACHE = enriched
                    _LAST_LOADED = now
                    _SOURCE_NAME = "NSE India EQUITY_L.csv + NIFTY 500 (bundled)"
                return _UNIVERSE_CACHE
        except Exception:
            pass

    if os.path.exists(CACHE_PATH):
        try:
            with open(CACHE_PATH, "r", encoding="utf-8") as f:
                saved = json.load(f)
            if saved.get("stocks"):
                enriched = _enrich_with_nifty500(saved["stocks"])
                with _LOCK:
                    _UNIVERSE_CACHE = enriched
                    _LAST_LOADED = now
                    _SOURCE_NAME = "NSE India CSV (offline cache)"
                return _UNIVERSE_CACHE
        except Exception:
            pass

    fallback = _enrich_with_nifty500([
        {
            **item,
            "series": "EQ",
            "isin": "",
            "listingDate": "",
            "faceValue": "",
            "isLiquidCore": True,
        }
        for item in NSE_UNIVERSE
    ])
    with _LOCK:
        _UNIVERSE_CACHE = fallback
        _LAST_LOADED = now
        _SOURCE_NAME = "Curated NIFTY 50 fallback"
    return _UNIVERSE_CACHE


def query_nse_universe(
    q: str = "",
    series: str = "",
    sector: str = "",
    limit: int = 50,
    offset: int = 0,
    refresh: bool = False,
    nifty500: bool = False,
    cap: str = "",
) -> dict:
    stocks = load_full_nse_universe(force_refresh=refresh)
    n500 = load_nifty500_universe(force_refresh=refresh)
    filtered = stocks

    if nifty500:
        filtered = [s for s in filtered if s.get("isNifty500")]

    if cap and cap.upper() != "ALL":
        cap_l = cap.strip().lower()
        filtered = [s for s in filtered if (s.get("capCategory") or "").lower() == cap_l or cap_l in (s.get("indexBucket") or "").lower()]

    if series and series.upper() != "ALL":
        su = series.upper()
        filtered = [s for s in filtered if s.get("series", "").upper() == su]

    if sector and sector.upper() != "ALL":
        sec_l = sector.lower()
        filtered = [s for s in filtered if sec_l in s.get("sector", "").lower() or sec_l in s.get("industry", "").lower()]

    if q.strip():
        ql = q.strip().upper()
        prefix = [s for s in filtered if s["short"].startswith(ql)]
        contains = [
            s for s in filtered
            if not s["short"].startswith(ql)
            and (ql in s["short"] or ql in s["name"].upper() or ql in s.get("isin", "").upper() or ql in s.get("sector", "").upper() or ql in s.get("industry", "").upper())
        ]
        filtered = prefix + contains

    total_all = len(stocks)
    total_eq = sum(1 for s in stocks if s.get("series") == "EQ")
    sectors = sorted({s.get("sector", "Diversified") for s in n500 if s.get("sector")})
    page = filtered[offset:offset + max(1, min(500, limit))]

    return {
        "totalUniverse": total_all,
        "totalNifty500": len(n500),
        "totalEqSeries": total_eq,
        "matched": len(filtered),
        "limit": limit,
        "offset": offset,
        "source": _SOURCE_NAME,
        "sectors": sectors,
        "stocks": page,
    }


def lookup_stock_in_universe(symbol: str) -> Optional[dict]:
    short = symbol.strip().upper().replace(".NS", "").replace(".BO", "")
    stocks = load_full_nse_universe()
    for s in stocks:
        if s["short"] == short:
            return s
    return None
