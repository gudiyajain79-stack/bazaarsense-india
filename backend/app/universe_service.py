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
NSE_CSV_URL = "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv"
USER_AGENT = "Mozilla/5.0"
UNIVERSE_TTL_SECONDS = 7 * 24 * 3600  # Refresh full NSE list every 7 days

_LOCK = threading.Lock()
_UNIVERSE_CACHE: List[dict] = []
_LAST_LOADED: float = 0.0
_SOURCE_NAME: str = "curated"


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
    # Put curated liquid NIFTY 50 stocks first for UX
    items.sort(key=lambda x: (0 if x["isLiquidCore"] else 1, 0 if x["series"] == "EQ" else 1, x["short"]))
    return items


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
                    _UNIVERSE_CACHE = rows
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
                with _LOCK:
                    _UNIVERSE_CACHE = saved["stocks"]
                    _LAST_LOADED = now
                    _SOURCE_NAME = "NSE India EQUITY_L.csv + FinanceDatabase"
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
                json.dump({"fetchedAt": now, "source": "NSE India EQUITY_L.csv (official)", "count": len(parsed), "stocks": parsed}, f)
            with _LOCK:
                _UNIVERSE_CACHE = parsed
                _LAST_LOADED = now
                _SOURCE_NAME = "NSE India EQUITY_L.csv (official)"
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
                with _LOCK:
                    _UNIVERSE_CACHE = saved["stocks"]
                    _LAST_LOADED = now
                    _SOURCE_NAME = "NSE India EQUITY_L.csv + FinanceDatabase (bundled)"
                return _UNIVERSE_CACHE
        except Exception:
            pass

    if os.path.exists(CACHE_PATH):
        try:
            with open(CACHE_PATH, "r", encoding="utf-8") as f:
                saved = json.load(f)
            if saved.get("stocks"):
                with _LOCK:
                    _UNIVERSE_CACHE = saved["stocks"]
                    _LAST_LOADED = now
                    _SOURCE_NAME = "NSE India CSV (offline cache)"
                return _UNIVERSE_CACHE
        except Exception:
            pass

    fallback = [
        {
            **item,
            "series": "EQ",
            "isin": "",
            "listingDate": "",
            "faceValue": "",
            "isLiquidCore": True,
        }
        for item in NSE_UNIVERSE
    ]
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
) -> dict:
    stocks = load_full_nse_universe(force_refresh=refresh)
    filtered = stocks

    if series and series.upper() != "ALL":
        su = series.upper()
        filtered = [s for s in filtered if s.get("series", "").upper() == su]

    if sector and sector.upper() != "ALL":
        sec_l = sector.lower()
        filtered = [s for s in filtered if sec_l in s.get("sector", "").lower()]

    if q.strip():
        ql = q.strip().upper()
        # Exact ticker prefix matches first
        prefix = [s for s in filtered if s["short"].startswith(ql)]
        contains = [
            s for s in filtered
            if not s["short"].startswith(ql)
            and (ql in s["short"] or ql in s["name"].upper() or ql in s.get("isin", "").upper() or ql in s.get("sector", "").upper())
        ]
        filtered = prefix + contains

    total_all = len(stocks)
    total_eq = sum(1 for s in stocks if s.get("series") == "EQ")
    sectors = sorted({s.get("sector", "NSE Listed Equity") for s in stocks if s.get("isLiquidCore")})
    page = filtered[offset:offset + max(1, min(200, limit))]

    return {
        "totalUniverse": total_all,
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
