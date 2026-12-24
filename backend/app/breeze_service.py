from __future__ import annotations

import csv
import io
import json
import os
import threading
import time
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime
from typing import Dict, List, Optional, Tuple

from .india_data import IST, get_symbol_meta, normalize_symbol

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")
CONFIG_PATH = os.path.join(DATA_DIR, "breeze_config.json")
SCRIP_MAP_PATH = os.path.join(DATA_DIR, "breeze_nse_map.json")
SECURITY_MASTER_URL = "https://directlink.icicidirect.com/NewSecurityMaster/SecurityMaster.zip"
SCRIP_MAP_TTL_SECONDS = 24 * 3600  # Updated daily at 8:00 AM IST by ICICI Direct

_TICK_TTL_SECONDS = 90.0
_MAX_WS_SUBSCRIPTIONS = 120  # Keep WS lean & fast for indices + watchlist + portfolio
_REST_MIN_INTERVAL_SEC = 1.2  # Safe rate limit (~50 calls/min, well under Breeze's 100/min)

# Built-in fallback mappings (official ICICI Direct ShortNames for indices + core Nifty leaders)
_BUILTIN_NSE_TO_BREEZE: Dict[str, str] = {
    "^NSEI": "NIFTY",
    "^NSEBANK": "CNXBAN",
    "^INDIAVIX": "INDVIX",
    "RELIANCE.NS": "RELIND",
    "TCS.NS": "TCS",
    "INFY.NS": "INFTEC",
    "HDFCBANK.NS": "HDFBAN",
    "ICICIBANK.NS": "ICIBAN",
    "SBIN.NS": "STABAN",
    "AXISBANK.NS": "AXIBAN",
    "KOTAKBANK.NS": "KOTMAH",
    "BAJFINANCE.NS": "BAJFIN",
    "ITC.NS": "ITC",
    "HINDUNILVR.NS": "HINUNI",
    "NESTLEIND.NS": "NESIND",
    "LT.NS": "LARTOU",
    "BHARTIARTL.NS": "BHAART",
    "SUNPHARMA.NS": "SUNPHA",
    "DRREDDY.NS": "DRREDD",
    "CIPLA.NS": "CIPLA",
    "MARUTI.NS": "MARUTI",
    "M&M.NS": "MAHMAH",
    "TATAMOTORS.NS": "TATMOT",
    "TATASTEEL.NS": "TATSTE",
    "HINDALCO.NS": "HINDAL",
    "HCLTECH.NS": "HCLTEC",
    "WIPRO.NS": "WIPRO",
    "TECHM.NS": "TECMAH",
    "NTPC.NS": "NTPC",
    "POWERGRID.NS": "POWGRI",
    "ONGC.NS": "ONGC",
    "ASIANPAINT.NS": "ASIPAI",
    "TITAN.NS": "TITIND",
    "ULTRACEMCO.NS": "ULTCEM",
    "ADANIENT.NS": "ADAENT",
    "ADANIPORTS.NS": "ADAPOR",
    "BEL.NS": "BHAELE",
    "HAL.NS": "HINAER",
}

DEFAULT_INDEX_SUBS = ["^NSEI", "^NSEBANK", "^INDIAVIX"]
DEFAULT_WATCH_SUBS = [
    "RELIANCE.NS", "TCS.NS", "INFY.NS", "HDFCBANK.NS", "ICICIBANK.NS",
    "SBIN.NS", "ITC.NS", "NESTLEIND.NS", "AXISBANK.NS", "LT.NS",
    "BHARTIARTL.NS", "SUNPHARMA.NS", "MARUTI.NS", "TATASTEEL.NS", "BAJFINANCE.NS",
]

_LOCK = threading.Lock()
_CLIENT = None
_CONNECTED = False
_WS_ACTIVE = False
_LAST_ERROR: Optional[str] = None
_CONNECTED_AT: Optional[str] = None
_LAST_TICK_TS: float = 0.0
_LAST_TICK_AT: Optional[str] = None
_LAST_PRICE_CHANGE_TS: float = 0.0
_LAST_PRICE_CHANGE_AT: Optional[str] = None
_LAST_PRICE_CHANGE_SYMBOL: Optional[str] = None
_TICK_COUNT: int = 0
_SUBSCRIBED: set = set()
_LAST_REST_CALL_TS: float = 0.0

# Live tick cache keyed by normalized NSE/index symbol (e.g. "RELIANCE.NS", "^NSEI")
_LIVE_TICKS: Dict[str, dict] = {}

# Scrip Master lookup tables
_NSE_TO_CODE: Dict[str, str] = {}
_CODE_TO_NSE: Dict[str, str] = {}
_TOKEN_TO_NSE: Dict[str, str] = {}
_NSE_TO_TOKEN: Dict[str, str] = {}
_SCRIP_LOADED_AT: float = 0.0


def _sdk_installed() -> bool:
    try:
        import breeze_connect  # noqa: F401
        return True
    except Exception:
        return False


def _load_saved_config() -> dict:
    cfg = {}
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if isinstance(raw, dict):
                cfg = raw
        except Exception:
            cfg = {}
    return cfg


def _save_config(api_key: str, api_secret: str, session_token: str) -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    payload = {
        "api_key": api_key.strip(),
        "api_secret": api_secret.strip(),
        "session_token": session_token.strip(),
        "updated_at": datetime.now(IST).strftime("%d %b %Y, %H:%M:%S IST"),
    }
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(payload, f)
    try:
        os.chmod(CONFIG_PATH, 0o600)
    except Exception:
        pass


def _resolve_credentials(
    api_key: Optional[str] = None,
    api_secret: Optional[str] = None,
    session_token: Optional[str] = None,
) -> Tuple[str, str, str, bool]:
    saved = _load_saved_config()
    env_key = (os.getenv("BREEZE_API_KEY") or "").strip()
    env_sec = (os.getenv("BREEZE_API_SECRET") or "").strip()
    env_tok = (os.getenv("BREEZE_SESSION_TOKEN") or "").strip()

    key = (api_key or "").strip() or env_key or (saved.get("api_key") or "").strip()
    sec = (api_secret or "").strip() or env_sec or (saved.get("api_secret") or "").strip()
    tok = (session_token or "").strip() or env_tok or (saved.get("session_token") or "").strip()
    from_env = bool(env_key and env_sec)
    return key, sec, tok, from_env


def _make_login_url(api_key: str) -> Optional[str]:
    if not api_key:
        return None
    return f"https://api.icicidirect.com/apiuser/login?api_key={urllib.parse.quote(api_key, safe='')}"


def load_scrip_master(force_refresh: bool = False) -> int:
    """Download & cache ICICI Direct's NSEScripMaster.txt mapping NSE symbols <-> Breeze codes & tokens."""
    global _NSE_TO_CODE, _CODE_TO_NSE, _TOKEN_TO_NSE, _NSE_TO_TOKEN, _SCRIP_LOADED_AT
    now = time.time()

    with _LOCK:
        if not force_refresh and _NSE_TO_CODE and (now - _SCRIP_LOADED_AT) < SCRIP_MAP_TTL_SECONDS:
            return len(_NSE_TO_CODE)

    # Seed with built-in map first so core indices & leaders always resolve
    nse_to_code = dict(_BUILTIN_NSE_TO_BREEZE)
    code_to_nse = {v: k for k, v in _BUILTIN_NSE_TO_BREEZE.items()}
    token_to_nse: Dict[str, str] = {}
    nse_to_token: Dict[str, str] = {}

    # Try disk cache first
    loaded_from_disk = False
    if not force_refresh and os.path.exists(SCRIP_MAP_PATH):
        try:
            with open(SCRIP_MAP_PATH, "r", encoding="utf-8") as f:
                cached = json.load(f)
            ts = float(cached.get("ts") or 0)
            if cached.get("nseToCode") and (now - ts) < SCRIP_MAP_TTL_SECONDS:
                nse_to_code.update(cached["nseToCode"])
                code_to_nse.update(cached.get("codeToNse") or {})
                token_to_nse.update(cached.get("tokenToNse") or {})
                nse_to_token.update(cached.get("nseToToken") or {})
                loaded_from_disk = True
        except Exception:
            loaded_from_disk = False

    if not loaded_from_disk:
        try:
            req = urllib.request.Request(
                SECURITY_MASTER_URL,
                headers={"User-Agent": "Mozilla/5.0"},
            )
            raw_zip = urllib.request.urlopen(req, timeout=15).read()
            with zipfile.ZipFile(io.BytesIO(raw_zip)) as zf:
                txt = zf.read("NSEScripMaster.txt").decode("utf-8", errors="ignore")
            reader = csv.reader(io.StringIO(txt))
            hdr = [h.strip().strip('"') for h in next(reader)]
            ti = hdr.index("Token")
            si = hdr.index("ShortName")
            seri = hdr.index("Series")
            ei = hdr.index("ExchangeCode")

            parsed_n2c: Dict[str, str] = {}
            parsed_c2n: Dict[str, str] = {}
            parsed_t2n: Dict[str, str] = {}
            parsed_n2t: Dict[str, str] = {}

            for row in reader:
                if len(row) <= ei:
                    continue
                tok = row[ti].strip().strip('"')
                short_name = row[si].strip().strip('"').upper()
                series = row[seri].strip().strip('"').upper()
                ex_code = row[ei].strip().strip('"').upper()
                if not short_name:
                    continue

                # Map core NSE indices explicitly
                if short_name == "NIFTY" and ("NIFTY" in ex_code or series == "0"):
                    nse_sym = "^NSEI"
                elif short_name == "CNXBAN" and ("BANK" in ex_code or series == "0"):
                    nse_sym = "^NSEBANK"
                elif short_name == "INDVIX":
                    nse_sym = "^INDIAVIX"
                elif series in {"EQ", "BE"} and ex_code and tok and tok != "0":
                    nse_sym = f"{ex_code}.NS"
                else:
                    continue

                parsed_n2c[nse_sym] = short_name
                parsed_c2n[short_name] = nse_sym
                if tok and tok != "0":
                    parsed_t2n[tok] = nse_sym
                    parsed_n2t[nse_sym] = tok

            # Prefer EQ over BE when duplicate tokens exist by overlaying built-ins safely
            nse_to_code.update(parsed_n2c)
            code_to_nse.update(parsed_c2n)
            token_to_nse.update(parsed_t2n)
            nse_to_token.update(parsed_n2t)

            os.makedirs(DATA_DIR, exist_ok=True)
            with open(SCRIP_MAP_PATH, "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "ts": now,
                        "nseToCode": parsed_n2c,
                        "codeToNse": parsed_c2n,
                        "tokenToNse": parsed_t2n,
                        "nseToToken": parsed_n2t,
                    },
                    f,
                )
        except Exception:
            # Keep built-in map if offline/timeout
            pass

    with _LOCK:
        _NSE_TO_CODE = nse_to_code
        _CODE_TO_NSE = code_to_nse
        _TOKEN_TO_NSE = token_to_nse
        _NSE_TO_TOKEN = nse_to_token
        _SCRIP_LOADED_AT = now
        return len(_NSE_TO_CODE)


def _resolve_nse_symbol_from_tick(tick: dict) -> Optional[str]:
    """Map an incoming Breeze WebSocket tick back to normalized BazaarSense symbol."""
    # 1. Exact token match (e.g. "4.1!2885" -> "2885" -> "RELIANCE.NS")
    sym_raw = str(tick.get("symbol") or "").strip()
    if "!" in sym_raw:
        tok = sym_raw.split("!", 1)[1].strip()
        if tok in _TOKEN_TO_NSE:
            return _TOKEN_TO_NSE[tok]

    # 2. Direct stock_code / stock_name / ExchangeCode match
    for k in ("stock_code", "stock_name", "ExchangeCode"):
        val = str(tick.get(k) or "").strip().upper()
        if not val:
            continue
        if val in _CODE_TO_NSE:
            return _CODE_TO_NSE[val]
        if val == "NIFTY 50" or val == "NIFTY":
            return "^NSEI"
        if val == "NIFTY BANK" or val == "CNXBAN":
            return "^NSEBANK"
        if "INDIA VIX" in val or val == "INDVIX":
            return "^INDIAVIX"
        if f"{val}.NS" in _NSE_TO_CODE:
            return f"{val}.NS"
    return None


def _to_float(v, default: float = 0.0) -> float:
    try:
        if v is None or v == "":
            return default
        return float(v)
    except Exception:
        return default


def _on_ticks(ticks) -> None:
    """Callback invoked by BreezeConnect WebSocket thread on every live market tick."""
    global _LAST_TICK_TS, _LAST_TICK_AT, _LAST_PRICE_CHANGE_TS, _LAST_PRICE_CHANGE_AT, _LAST_PRICE_CHANGE_SYMBOL, _TICK_COUNT
    if not ticks:
        return
    tick_list = ticks if isinstance(ticks, list) else [ticks]
    now = time.time()
    now_ist = datetime.now(IST).strftime("%d %b %Y, %H:%M:%S IST")
    short_ist = datetime.now(IST).strftime("%H:%M:%S IST")

    with _LOCK:
        for tick in tick_list:
            if not isinstance(tick, dict):
                continue
            nse_sym = _resolve_nse_symbol_from_tick(tick)
            if not nse_sym:
                continue

            price = _to_float(tick.get("last") or tick.get("ltp") or tick.get("last_trade_price"))
            if price <= 0:
                continue

            existing = _LIVE_TICKS.get(nse_sym) or {}
            prev_price = existing.get("price")
            rounded_price = round(price, 2)
            price_changed = prev_price is None or abs(rounded_price - float(prev_price)) > 1e-6
            last_changed_at = short_ist if price_changed else existing.get("lastChangedAt", short_ist)

            prev_close = _to_float(
                tick.get("close") or tick.get("previous_close") or tick.get("ClosePrice"),
                existing.get("previousClose", 0.0),
            )
            if prev_close <= 0:
                prev_close = existing.get("previousClose") or price

            day_open = _to_float(tick.get("open") or tick.get("OpenPrice"), existing.get("open", price))
            day_high = _to_float(tick.get("high") or tick.get("HighPrice"), existing.get("dayHigh", price))
            day_low = _to_float(tick.get("low") or tick.get("LowPrice"), existing.get("dayLow", price))
            vol = int(_to_float(tick.get("ttq") or tick.get("total_quantity_traded"), existing.get("volume", 0)))

            change = _to_float(tick.get("change"), price - prev_close)
            if prev_close > 0 and abs(change - (price - prev_close)) > max(1.0, price * 0.05):
                change = price - prev_close
            change_pct = round((change / prev_close * 100.0) if prev_close > 0 else 0.0, 2)

            _LIVE_TICKS[nse_sym] = {
                "symbol": nse_sym,
                "price": rounded_price,
                "previousClose": round(prev_close, 2),
                "change": round(change, 2),
                "changePct": change_pct,
                "open": round(day_open, 2),
                "dayHigh": round(max(day_high, price), 2),
                "dayLow": round(min(day_low, price) if day_low > 0 else price, 2),
                "volume": vol,
                "ltt": str(tick.get("ltt") or now_ist),
                "lastChangedAt": last_changed_at,
                "ts": now,
                "source": "Breeze Live",
            }
            _TICK_COUNT += 1
            _LAST_TICK_TS = now
            _LAST_TICK_AT = now_ist
            if price_changed:
                _LAST_PRICE_CHANGE_TS = now
                _LAST_PRICE_CHANGE_AT = now_ist
                _LAST_PRICE_CHANGE_SYMBOL = nse_sym


def _subscribe_symbols_locked(client, symbols: List[str]) -> int:
    """Subscribe a list of NSE/index symbols on an active Breeze WebSocket connection."""
    added = 0
    for raw_s in symbols:
        if len(_SUBSCRIBED) >= _MAX_WS_SUBSCRIPTIONS:
            break
        sym = normalize_symbol(raw_s)
        if sym in _SUBSCRIBED or sym.endswith(".BO") or sym == "^BSESN":
            continue
        code = _NSE_TO_CODE.get(sym)
        if not code:
            continue
        tok = _NSE_TO_TOKEN.get(sym)
        try:
            # Prefer exact exchange token format when available ("4.1!<token>") — most reliable for NSE equities!
            if tok and sym not in {"^NSEI", "^NSEBANK", "^INDIAVIX"}:
                client.subscribe_feeds(stock_token=f"4.1!{tok}")
            else:
                client.subscribe_feeds(
                    exchange_code="NSE",
                    stock_code=code,
                    product_type="cash",
                    get_exchange_quotes=True,
                    get_market_depth=False,
                )
            _SUBSCRIBED.add(sym)
            added += 1
        except Exception:
            continue
    return added


def connect_breeze(
    api_key: Optional[str] = None,
    api_secret: Optional[str] = None,
    session_token: Optional[str] = None,
    save_credentials: bool = True,
    subscribe_symbols: Optional[List[str]] = None,
) -> dict:
    """Authenticate with ICICI Direct Breeze API, open live WebSocket, and subscribe key NSE symbols."""
    global _CLIENT, _CONNECTED, _WS_ACTIVE, _LAST_ERROR, _CONNECTED_AT, _SUBSCRIBED

    if not _sdk_installed():
        msg = "Python package 'breeze-connect' is not installed. Run: pip install breeze-connect"
        with _LOCK:
            _LAST_ERROR = msg
            _CONNECTED = False
            _WS_ACTIVE = False
        return get_breeze_status()

    key, sec, tok, _ = _resolve_credentials(api_key, api_secret, session_token)
    if not key or not sec or not tok:
        msg = "API Key, API Secret, and daily Session Token are all required."
        with _LOCK:
            _LAST_ERROR = msg
        return get_breeze_status()

    # Load scrip master before connecting so token mapping is ready for first tick
    load_scrip_master(force_refresh=False)

    # Disconnect any existing session cleanly first
    disconnect_breeze(clear_error=False)

    try:
        from breeze_connect import BreezeConnect

        client = BreezeConnect(api_key=key)
        client.generate_session(api_secret=sec, session_token=tok)

        # Verify session by fetching customer details or NIFTY quote
        verified_ok = False
        verify_err = None
        try:
            q = client.get_quotes(stock_code="NIFTY", exchange_code="NSE", product_type="cash")
            if isinstance(q, dict) and q.get("Status") in (200, "200") and q.get("Success"):
                verified_ok = True
                row = q["Success"][0] if isinstance(q["Success"], list) and q["Success"] else {}
                ltp = _to_float(row.get("ltp"))
                prev_c = _to_float(row.get("previous_close"), ltp)
                if ltp > 0:
                    _on_ticks([{
                        "stock_code": "NIFTY",
                        "last": ltp,
                        "previous_close": prev_c,
                        "open": row.get("open"),
                        "high": row.get("high"),
                        "low": row.get("low"),
                        "ltt": row.get("ltt"),
                    }])
            elif isinstance(q, dict) and q.get("Error"):
                verify_err = str(q.get("Error"))
        except Exception as ve:
            verify_err = str(ve)

        if not verified_ok and verify_err:
            raise RuntimeError(f"Breeze session verification failed: {verify_err}")

        # Open live WebSocket stream in SDK's background thread
        client.on_ticks = _on_ticks
        ws_ok = False
        try:
            client.ws_connect()
            ws_ok = True
        except Exception as wse:
            ws_ok = False
            with _LOCK:
                _LAST_ERROR = f"REST connected, WebSocket warning: {wse}"

        # Subscribe indices + default watchlist + any extra requested symbols
        sub_list = list(dict.fromkeys(DEFAULT_INDEX_SUBS + DEFAULT_WATCH_SUBS + (subscribe_symbols or [])))
        with _LOCK:
            _CLIENT = client
            _CONNECTED = True
            _WS_ACTIVE = ws_ok
            _CONNECTED_AT = datetime.now(IST).strftime("%d %b %Y, %H:%M:%S IST")
            if ws_ok:
                _LAST_ERROR = None
                _SUBSCRIBED = set()
                _subscribe_symbols_locked(client, sub_list)

        if save_credentials:
            _save_config(key, sec, tok)

        return get_breeze_status()
    except Exception as exc:
        err_s = str(exc)
        if "session" in err_s.lower() or "expired" in err_s.lower() or "invalid" in err_s.lower():
            err_s = f"Breeze login failed (check your daily Session Token / API Key & Secret): {err_s}"
        with _LOCK:
            _CLIENT = None
            _CONNECTED = False
            _WS_ACTIVE = False
            _LAST_ERROR = err_s
        return get_breeze_status()


def disconnect_breeze(clear_error: bool = True) -> dict:
    global _CLIENT, _CONNECTED, _WS_ACTIVE, _LAST_ERROR, _SUBSCRIBED
    with _LOCK:
        client = _CLIENT
        _CLIENT = None
        _CONNECTED = False
        _WS_ACTIVE = False
        _SUBSCRIBED = set()
        if clear_error:
            _LAST_ERROR = None
    if client is not None:
        try:
            client.ws_disconnect()
        except Exception:
            pass
    return get_breeze_status()


def subscribe_symbols(symbols: List[str]) -> dict:
    """Subscribe additional NSE symbols (e.g. uploaded portfolio holdings) to live Breeze ticks."""
    with _LOCK:
        if not _CONNECTED or not _WS_ACTIVE or _CLIENT is None:
            return {"ok": False, "added": 0, "subscribedCount": len(_SUBSCRIBED), "reason": "Breeze WebSocket not active"}
        added = _subscribe_symbols_locked(_CLIENT, symbols)
        return {"ok": True, "added": added, "subscribedCount": len(_SUBSCRIBED)}


def is_breeze_live() -> bool:
    with _LOCK:
        return bool(_CONNECTED and _CLIENT is not None)


def has_fresh_breeze_ticks(max_age_sec: float = _TICK_TTL_SECONDS) -> bool:
    with _LOCK:
        if not _CONNECTED:
            return False
        if _LAST_TICK_TS <= 0:
            return False
        return (time.time() - _LAST_TICK_TS) <= max_age_sec


def get_live_tick(symbol: str, max_age_sec: float = _TICK_TTL_SECONDS) -> Optional[dict]:
    sym = normalize_symbol(symbol)
    now = time.time()
    with _LOCK:
        t = _LIVE_TICKS.get(sym)
        if t and (now - t["ts"]) <= max_age_sec:
            return dict(t)
    return None


def get_live_quotes_rest(symbols: List[str]) -> Dict[str, dict]:
    """
    Fetch fresh quotes from Breeze REST get_quotes for symbols missing fresh WebSocket ticks.
    Automatically skips BSE/unsupported symbols and enforces a conservative rate limit.
    """
    global _LAST_REST_CALL_TS, _LAST_ERROR, _CONNECTED
    results: Dict[str, dict] = {}
    if not symbols:
        return results

    with _LOCK:
        client = _CLIENT
        connected = _CONNECTED
    if not connected or client is None:
        return results

    # Pull fresh WS ticks first (0ms, zero API quota!)
    missing: List[str] = []
    for raw_s in symbols:
        sym = normalize_symbol(raw_s)
        tick = get_live_tick(sym, max_age_sec=30.0)
        if tick:
            results[sym] = tick
        elif not sym.endswith(".BO") and sym != "^BSESN" and sym in _NSE_TO_CODE:
            missing.append(sym)

    # Cap REST fallback per call so a huge watchlist never exhausts Breeze's 100/min limit
    for sym in missing[:10]:
        code = _NSE_TO_CODE.get(sym)
        if not code:
            continue
        now = time.time()
        wait_s = _REST_MIN_INTERVAL_SEC - (now - _LAST_REST_CALL_TS)
        if wait_s > 0:
            if wait_s > 1.5:
                break
            time.sleep(wait_s)
        try:
            _LAST_REST_CALL_TS = time.time()
            resp = client.get_quotes(stock_code=code, exchange_code="NSE", product_type="cash")
            if isinstance(resp, dict) and resp.get("Status") in (200, "200") and resp.get("Success"):
                rows = resp["Success"]
                row = rows[0] if isinstance(rows, list) and rows else {}
                ltp = _to_float(row.get("ltp"))
                if ltp > 0:
                    prev_c = _to_float(row.get("previous_close"), ltp)
                    chg = ltp - prev_c
                    chg_pct = (chg / prev_c * 100.0) if prev_c > 0 else _to_float(row.get("ltp_percent_change"))
                    q = {
                        "symbol": sym,
                        "price": round(ltp, 2),
                        "previousClose": round(prev_c, 2),
                        "change": round(chg, 2),
                        "changePct": round(chg_pct, 2),
                        "open": round(_to_float(row.get("open"), ltp), 2),
                        "dayHigh": round(_to_float(row.get("high"), ltp), 2),
                        "dayLow": round(_to_float(row.get("low"), ltp), 2),
                        "volume": int(_to_float(row.get("total_quantity_traded"), 0)),
                        "ltt": str(row.get("ltt") or datetime.now(IST).strftime("%d %b %Y, %H:%M:%S IST")),
                        "ts": time.time(),
                        "source": "Breeze Live",
                    }
                    with _LOCK:
                        _LIVE_TICKS[sym] = q
                    results[sym] = q
            elif isinstance(resp, dict) and "session" in str(resp.get("Error") or "").lower():
                with _LOCK:
                    _LAST_ERROR = f"Breeze session expired — please reconnect with today's Session Token."
                    _CONNECTED = False
                break
        except Exception:
            continue

    return results


def overlay_breeze_quotes(symbols: List[str], existing: Dict[str, dict]) -> Dict[str, dict]:
    """Overlay live Breeze prices onto an existing quote dict (Yahoo/NSE fallback stays intact for misses)."""
    if not is_breeze_live():
        return existing

    # Also auto-subscribe requested symbols if room exists on WS
    subscribe_symbols(symbols)

    breeze_map = get_live_quotes_rest(symbols)
    if not breeze_map:
        return existing

    merged = dict(existing)
    for sym, bq in breeze_map.items():
        if bq.get("price", 0) <= 0:
            continue
        info = get_symbol_meta(sym)
        base = dict(merged.get(sym) or {})
        base.update({
            "symbol": sym,
            "short": base.get("short") or info["short"],
            "name": base.get("name") or info["name"],
            "sector": base.get("sector") or info["sector"],
            "exchange": base.get("exchange") or info["exchange"],
            "currency": "INR",
            "price": bq["price"],
            "previousClose": bq["previousClose"] if bq["previousClose"] > 0 else base.get("previousClose", bq["price"]),
            "change": bq["change"],
            "changePct": bq["changePct"],
            "dayHigh": bq["dayHigh"] if bq["dayHigh"] > 0 else base.get("dayHigh", bq["price"]),
            "dayLow": bq["dayLow"] if bq["dayLow"] > 0 else base.get("dayLow", bq["price"]),
            "volume": bq["volume"] or base.get("volume", 0),
            "source": "Breeze Live",
            "fetchedAt": datetime.now(IST).isoformat(),
            "ltt": bq.get("ltt"),
        })
        merged[sym] = base
    return merged


def auto_connect_from_env() -> None:
    """Called at server startup: auto-connects Breeze only if all 3 env vars are configured."""
    env_key = (os.getenv("BREEZE_API_KEY") or "").strip()
    env_sec = (os.getenv("BREEZE_API_SECRET") or "").strip()
    env_tok = (os.getenv("BREEZE_SESSION_TOKEN") or "").strip()
    if env_key and env_sec and env_tok and _sdk_installed():
        try:
            connect_breeze(env_key, env_sec, env_tok, save_credentials=False)
        except Exception:
            pass


def get_breeze_status() -> dict:
    key, sec, tok, from_env = _resolve_credentials()
    with _LOCK:
        return {
            "sdkInstalled": _sdk_installed(),
            "hasApiKey": bool(key),
            "hasApiSecret": bool(sec),
            "hasSessionToken": bool(tok),
            "envConfigured": from_env,
            "connected": _CONNECTED,
            "wsActive": _WS_ACTIVE,
            "feedSource": "Breeze Live" if _CONNECTED else "NSE/Yahoo Fallback",
            "subscribedCount": len(_SUBSCRIBED),
            "tickCount": _TICK_COUNT,
            "liveSymbolsCached": len(_LIVE_TICKS),
            "lastTickAt": _LAST_TICK_AT,
            "lastPriceChangeAt": _LAST_PRICE_CHANGE_AT,
            "lastPriceChangeSymbol": _LAST_PRICE_CHANGE_SYMBOL,
            "connectedAt": _CONNECTED_AT,
            "lastError": _LAST_ERROR,
            "scripMapCount": len(_NSE_TO_CODE),
            "loginUrl": _make_login_url(key),
        }
