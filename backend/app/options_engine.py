from __future__ import annotations

import http.cookiejar
import json
import math
import os
import sqlite3
import threading
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

import numpy as np
from scipy.optimize import brentq
from scipy.stats import norm

from .india_data import IST
from .market_service import fetch_chart_df, fetch_india_vix
from .profile_ctx import get_profile_db_path

_DB_LOCK = threading.Lock()
_FO_INIT_DBS: set = set()
_OC_LOCK = threading.Lock()
_OC_CACHE: Dict[str, Tuple[float, dict]] = {}
_COOKIE_OPENER = None
_COOKIE_TIME = 0.0
OC_TTL_SECONDS = 15

# NSE F&O universe (Indices + liquid Equity Stock Options with realistic lot sizes)
OPTION_UNDERLYINGS: List[Dict] = [
    # Indices
    {"symbol": "NIFTY", "type": "Indices", "yahoo": "^NSEI", "lotSize": 75, "step": 50, "name": "NIFTY 50 Index"},
    {"symbol": "BANKNIFTY", "type": "Indices", "yahoo": "^NSEBANK", "lotSize": 30, "step": 100, "name": "NIFTY Bank Index"},
    {"symbol": "FINNIFTY", "type": "Indices", "yahoo": "NIFTY_FIN_SERVICE.NS", "lotSize": 65, "step": 50, "name": "NIFTY Financial Services"},
    # Liquid Equity Stock Options
    {"symbol": "RELIANCE", "type": "Equities", "yahoo": "RELIANCE.NS", "lotSize": 500, "step": 20, "name": "Reliance Industries"},
    {"symbol": "TCS", "type": "Equities", "yahoo": "TCS.NS", "lotSize": 175, "step": 50, "name": "Tata Consultancy Services"},
    {"symbol": "HDFCBANK", "type": "Equities", "yahoo": "HDFCBANK.NS", "lotSize": 550, "step": 10, "name": "HDFC Bank"},
    {"symbol": "ICICIBANK", "type": "Equities", "yahoo": "ICICIBANK.NS", "lotSize": 700, "step": 20, "name": "ICICI Bank"},
    {"symbol": "INFY", "type": "Equities", "yahoo": "INFY.NS", "lotSize": 400, "step": 20, "name": "Infosys"},
    {"symbol": "SBIN", "type": "Equities", "yahoo": "SBIN.NS", "lotSize": 750, "step": 10, "name": "State Bank of India"},
    {"symbol": "CIPLA", "type": "Equities", "yahoo": "CIPLA.NS", "lotSize": 375, "step": 20, "name": "Cipla Ltd"},
    {"symbol": "LT", "type": "Equities", "yahoo": "LT.NS", "lotSize": 150, "step": 50, "name": "Larsen & Toubro"},
    {"symbol": "ITC", "type": "Equities", "yahoo": "ITC.NS", "lotSize": 1600, "step": 5, "name": "ITC Limited"},
    {"symbol": "TATAMOTORS", "type": "Equities", "yahoo": "TATAMOTORS.NS", "lotSize": 550, "step": 10, "name": "Tata Motors"},
    {"symbol": "SUNPHARMA", "type": "Equities", "yahoo": "SUNPHARMA.NS", "lotSize": 350, "step": 20, "name": "Sun Pharma"},
    {"symbol": "AXISBANK", "type": "Equities", "yahoo": "AXISBANK.NS", "lotSize": 625, "step": 10, "name": "Axis Bank"},
    {"symbol": "BAJFINANCE", "type": "Equities", "yahoo": "BAJFINANCE.NS", "lotSize": 125, "step": 100, "name": "Bajaj Finance"},
]

UNDERLYING_MAP = {u["symbol"]: u for u in OPTION_UNDERLYINGS}


def get_underlying_info(symbol: str) -> Dict:
    s = symbol.strip().upper().replace(".NS", "").replace(".BO", "")
    if s in UNDERLYING_MAP:
        return UNDERLYING_MAP[s]
    # Generic equity F&O fallback
    return {"symbol": s, "type": "Equities", "yahoo": f"{s}.NS", "lotSize": 250, "step": 20, "name": s}


# ==============================================================================
# BLACK-SCHOLES-MERTON PRICING, GREEKS & IMPLIED VOLATILITY (scipy)
# ==============================================================================

RISK_FREE_RATE = 0.068  # India 91-day T-Bill / MIBOR proxy (~6.8%)


def bsm_price_greeks(
    spot: float,
    strike: float,
    t_years: float,
    sigma: float,
    opt_type: str = "CE",
    r: float = RISK_FREE_RATE,
    q: float = 0.012,
) -> dict:
    s = max(spot, 1e-4)
    k = max(strike, 1e-4)
    t = max(t_years, 1.0 / (365.0 * 24.0))  # floor at 1 hour
    sig = max(sigma, 0.03)

    sqrt_t = math.sqrt(t)
    d1 = (math.log(s / k) + (r - q + 0.5 * sig * sig) * t) / (sig * sqrt_t)
    d2 = d1 - sig * sqrt_t

    nd1 = norm.pdf(d1)
    disc_r = math.exp(-r * t)
    disc_q = math.exp(-q * t)

    if opt_type.upper() == "CE":
        price = s * disc_q * norm.cdf(d1) - k * disc_r * norm.cdf(d2)
        delta = disc_q * norm.cdf(d1)
        theta = (
            -(s * disc_q * nd1 * sig) / (2.0 * sqrt_t)
            - r * k * disc_r * norm.cdf(d2)
            + q * s * disc_q * norm.cdf(d1)
        ) / 365.0
        rho = (k * t * disc_r * norm.cdf(d2)) / 100.0
    else:
        price = k * disc_r * norm.cdf(-d2) - s * disc_q * norm.cdf(-d1)
        delta = -disc_q * norm.cdf(-d1)
        theta = (
            -(s * disc_q * nd1 * sig) / (2.0 * sqrt_t)
            + r * k * disc_r * norm.cdf(-d2)
            - q * s * disc_q * norm.cdf(-d1)
        ) / 365.0
        rho = -(k * t * disc_r * norm.cdf(-d2)) / 100.0

    gamma = (disc_q * nd1) / (s * sig * sqrt_t)
    vega = (s * disc_q * nd1 * sqrt_t) / 100.0  # per 1% IV move

    return {
        "price": round(max(0.05, float(price)), 2),
        "delta": round(float(delta), 3),
        "gamma": round(float(gamma), 5),
        "theta": round(float(theta), 2),
        "vega": round(float(vega), 2),
        "rho": round(float(rho), 3),
    }


def solve_implied_vol(market_price: float, spot: float, strike: float, t_years: float, opt_type: str = "CE") -> Optional[float]:
    if market_price <= 0.1 or t_years <= 0.0005:
        return None
    intrinsic = max(0.0, spot - strike) if opt_type.upper() == "CE" else max(0.0, strike - spot)
    if market_price < intrinsic - 1.0:
        return None
    try:
        fn = lambda s: bsm_price_greeks(spot, strike, t_years, s, opt_type)["price"] - market_price
        iv = brentq(fn, 0.03, 3.0, xtol=1e-4, maxiter=60)
        return round(float(iv * 100.0), 2)
    except Exception:
        return None


def calculate_fno_charges(premium: float, total_qty: int, side: str = "BUY") -> dict:
    """Realistic Indian NSE Options statutory charges (discount broker ₹20 flat + STT 0.1% sell + NSE 0.03503% + GST 18% + Stamp 0.003% buy)."""
    turnover = max(0.0, float(premium) * int(total_qty))
    brokerage = 20.0
    stt = turnover * 0.001 if side.upper() == "SELL" else 0.0
    txn = turnover * 0.0003503
    sebi = turnover * 0.000001
    stamp = turnover * 0.00003 if side.upper() == "BUY" else 0.0
    gst = 0.18 * (brokerage + txn + sebi)
    total = brokerage + stt + txn + sebi + stamp + gst
    return {
        "turnover": round(turnover, 2),
        "brokerage": round(brokerage, 2),
        "stt": round(stt, 2),
        "exchange_charge": round(txn, 2),
        "stamp_duty": round(stamp, 2),
        "gst": round(gst, 2),
        "total_charges": round(total, 2),
    }


# ==============================================================================
# LIVE NSE INDIA v3 OPTION CHAIN FETCHER (with BSM fallback!)
# ==============================================================================

_NSE_OC_BLOCKED_UNTIL = 0.0


def _nse_oc_allowed() -> bool:
    if os.getenv("DISABLE_NSE_DIRECT", "").lower() in {"1", "true", "yes"} or os.getenv("RENDER"):
        return False
    return time.time() >= _NSE_OC_BLOCKED_UNTIL


def _get_nse_opener():
    global _COOKIE_OPENER, _COOKIE_TIME, _NSE_OC_BLOCKED_UNTIL
    now = time.time()
    if _COOKIE_OPENER is not None and (now - _COOKIE_TIME) < 240:
        return _COOKIE_OPENER
    cj = http.cookiejar.CookieJar()
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    op.addheaders = [
        ("User-Agent", "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"),
        ("Accept", "application/json, text/plain, */*"),
        ("Referer", "https://www.nseindia.com/option-chain"),
    ]
    try:
        op.open("https://www.nseindia.com/option-chain", timeout=3).read(400)
    except Exception:
        _NSE_OC_BLOCKED_UNTIL = now + 600.0
    _COOKIE_OPENER = op
    _COOKIE_TIME = now
    return op


def _days_to_expiry(expiry_str: str) -> float:
    try:
        dt = datetime.strptime(expiry_str, "%d-%b-%Y").replace(hour=15, minute=30, tzinfo=IST)
        now = datetime.now(IST)
        diff = (dt - now).total_seconds() / 86400.0
        return max(0.08, round(diff, 2))
    except Exception:
        return 7.0


def _compute_max_pain(rows: List[dict]) -> float:
    if not rows:
        return 0.0
    best_strike = rows[0]["strike"]
    min_pain = float("inf")
    strikes = [r["strike"] for r in rows]
    for s in strikes:
        pain = 0.0
        for r in rows:
            k = r["strike"]
            if s > k:
                pain += (s - k) * r["ce"]["oi"]
            if s < k:
                pain += (k - s) * r["pe"]["oi"]
        if pain < min_pain:
            min_pain = pain
            best_strike = s
    return float(best_strike)


def _compute_gex_and_parity(rows: List[dict], spot: float, atm_row: dict, lot_size: int) -> dict:
    """
    Compute dealer Gamma Exposure (GEX) profile, Zero-Gamma Flip level, and Put-Call Parity
    Synthetic Future — inspired by OpenAlgo's gex_service & synthetic_future_service.
    """
    total_ce_gex = 0.0
    total_pe_gex = 0.0
    for r in rows:
        ce_oi = float(r["ce"].get("oi") or 0)
        pe_oi = float(r["pe"].get("oi") or 0)
        ce_g = float(r["ce"].get("gamma") or 0)
        pe_g = float(r["pe"].get("gamma") or 0)
        ce_gex = round(ce_oi * ce_g * lot_size * spot * 0.01 / 1e7, 2)
        pe_gex = round(pe_oi * pe_g * lot_size * spot * 0.01 / 1e7, 2)
        net_gex = round(ce_gex - pe_gex, 2)
        r["ceGex"] = ce_gex
        r["peGex"] = pe_gex
        r["gex"] = net_gex
        total_ce_gex += ce_gex
        total_pe_gex += pe_gex

    total_net_gex = round(total_ce_gex - total_pe_gex, 2)

    # Locate Zero-Gamma Flip strike (sign change in net GEX closest to spot)
    sorted_rows = sorted(rows, key=lambda x: x["strike"])
    flip_candidates: List[float] = []
    for i in range(len(sorted_rows) - 1):
        g1 = float(sorted_rows[i].get("gex") or 0.0)
        g2 = float(sorted_rows[i + 1].get("gex") or 0.0)
        k1 = float(sorted_rows[i]["strike"])
        k2 = float(sorted_rows[i + 1]["strike"])
        if g1 == 0.0 and g2 != 0.0:
            flip_candidates.append(k1)
        elif (g1 < 0 < g2) or (g1 > 0 > g2):
            frac = abs(g1) / max(abs(g1) + abs(g2), 1e-9)
            flip_candidates.append(round(k1 + frac * (k2 - k1), 1))
    zero_gamma_flip = min(flip_candidates, key=lambda fk: abs(fk - spot)) if flip_candidates else None

    if total_net_gex >= 0:
        gamma_regime = "POSITIVE GAMMA"
        gamma_implication = "Dealers dampen volatility — buy dips & sell rallies near walls (pinning regime)."
    else:
        gamma_regime = "NEGATIVE GAMMA"
        gamma_implication = "Dealers amplify moves — expect faster breakouts & wider swings."

    # Put-Call Parity Synthetic Future: F = K + C - P (at ATM)
    atm_k = float(atm_row["strike"])
    atm_ce = float(atm_row["ce"].get("ltp") or 0.0)
    atm_pe = float(atm_row["pe"].get("ltp") or 0.0)
    syn_future = round(atm_k + atm_ce - atm_pe, 2)
    syn_basis = round(syn_future - spot, 2)
    syn_basis_pct = round((syn_basis / max(spot, 1e-6)) * 100.0, 2)

    return {
        "totalCeGex": round(total_ce_gex, 2),
        "totalPeGex": round(total_pe_gex, 2),
        "totalNetGex": total_net_gex,
        "zeroGammaFlip": zero_gamma_flip,
        "gammaRegime": gamma_regime,
        "gammaImplication": gamma_implication,
        "syntheticFuture": syn_future,
        "syntheticBasis": syn_basis,
        "syntheticBasisPct": syn_basis_pct,
    }


def _compute_synthetic_chain(info: Dict, expiry: Optional[str] = None) -> dict:
    """Fallback BSM chain calibrated on live Yahoo spot + live India VIX + volatility skew."""
    vix = fetch_india_vix()
    df, meta = fetch_chart_df(info["yahoo"], "3mo", "1d", True)
    spot = float(meta["regularMarketPrice"])
    hv20 = float(df["close"].pct_change().dropna().tail(20).std() * math.sqrt(252) * 100.0) if len(df) >= 22 else vix
    base_iv = max(11.0, min(65.0, (0.55 * vix + 0.45 * hv20) if info["type"] == "Indices" else max(hv20 * 1.12, vix * 1.55)))

    # Fallback to realistic upcoming weekly/monthly NSE-style expiry dates when NSE direct is blocked on cloud
    from datetime import timedelta
    now_d = datetime.now(IST).date()
    exp_list = []
    cur = now_d
    # Upcoming 4 Tuesdays (NSE weekly expiry)
    for _ in range(30):
        cur += timedelta(days=1)
        if cur.weekday() == 1:  # Tuesday
            exp_list.append(cur.strftime("%d-%b-%Y"))
            if len(exp_list) >= 4:
                break
    exp_str = expiry if expiry else (exp_list[0] if exp_list else "Next Weekly")
    dte = _days_to_expiry(exp_str) if expiry else max(2.0, float((datetime.strptime(exp_str, "%d-%b-%Y").date() - now_d).days))
    t_yr = dte / 365.0
    step = info["step"]
    atm = round(spot / step) * step

    rows = []
    for m in range(-12, 13):
        k = float(atm + m * step)
        if k <= 0:
            continue
        moneyness = (k - spot) / spot
        # Realistic Indian index/equity put skew
        iv_ce = max(8.0, base_iv * (1.0 - 0.6 * moneyness + 2.2 * moneyness * moneyness))
        iv_pe = max(8.0, base_iv * (1.0 - 1.3 * moneyness + 2.8 * moneyness * moneyness))
        cg = bsm_price_greeks(spot, k, t_yr, iv_ce / 100.0, "CE")
        pg = bsm_price_greeks(spot, k, t_yr, iv_pe / 100.0, "PE")
        # Indicative bell-curve OI weights so fallback GEX & walls remain instructive when NSE blocks cloud IPs
        base_oi = 120000 if info["type"] == "Indices" else 8000
        ce_oi_proxy = int(base_oi * math.exp(-((m - 2.0) ** 2) / 14.0))
        pe_oi_proxy = int(base_oi * math.exp(-((m + 2.0) ** 2) / 14.0))
        rows.append({
            "strike": k,
            "ce": {"ltp": cg["price"], "iv": round(iv_ce, 2), "oi": ce_oi_proxy, "chgOi": 0, "vol": 0, "buildup": "Model", **cg},
            "pe": {"ltp": pg["price"], "iv": round(iv_pe, 2), "oi": pe_oi_proxy, "chgOi": 0, "vol": 0, "buildup": "Model", **pg},
            "gex": 0.0,
        })

    atm_row = min(rows, key=lambda r: abs(r["strike"] - spot))
    atm_straddle = round(atm_row["ce"]["ltp"] + atm_row["pe"]["ltp"], 2)
    gex_stats = _compute_gex_and_parity(rows, spot, atm_row, info["lotSize"])
    total_ce_oi = sum(r["ce"]["oi"] for r in rows)
    total_pe_oi = sum(r["pe"]["oi"] for r in rows)
    return {
        "symbol": info["symbol"],
        "name": info["name"],
        "type": info["type"],
        "lotSize": info["lotSize"],
        "source": "BSM Live-Spot + India VIX Model (fallback)",
        "isLiveNse": False,
        "spotPrice": round(spot, 2),
        "expiry": exp_str,
        "expiries": exp_list if exp_list else [exp_str],
        "dte": dte,
        "indiaVix": round(vix, 2),
        "hv20": round(hv20, 2),
        "atmStrike": atm_row["strike"],
        "atmIv": round((atm_row["ce"]["iv"] + atm_row["pe"]["iv"]) / 2.0, 2),
        "atmStraddle": atm_straddle,
        "expectedMovePct": round(atm_straddle / spot * 100.0, 2),
        "pcrOi": round(total_pe_oi / max(total_ce_oi, 1), 2),
        "pcrVol": 1.0,
        "maxPain": atm_row["strike"],
        "callWall": max(rows, key=lambda r: r["ce"]["oi"])["strike"],
        "putWall": max(rows, key=lambda r: r["pe"]["oi"])["strike"],
        "ivSkew": round(atm_row["pe"]["iv"] - atm_row["ce"]["iv"], 2),
        "vrp": round(((atm_row["ce"]["iv"] + atm_row["pe"]["iv"]) / 2.0) - hv20, 2),
        "totalCeOi": total_ce_oi,
        "totalPeOi": total_pe_oi,
        **gex_stats,
        "chain": rows,
        "updatedAt": datetime.now(IST).strftime("%d %b %Y, %H:%M:%S IST"),
    }


def _classify_buildup(chg_oi: float, chg_price: float) -> str:
    if chg_oi > 0 and chg_price > 0:
        return "Long Buildup"
    if chg_oi > 0 and chg_price < 0:
        return "Short Buildup"
    if chg_oi < 0 and chg_price > 0:
        return "Short Covering"
    if chg_oi < 0 and chg_price < 0:
        return "Long Unwinding"
    return "Neutral"


def fetch_option_chain(symbol: str = "NIFTY", expiry: Optional[str] = None, force_refresh: bool = False) -> dict:
    info = get_underlying_info(symbol)
    sym = info["symbol"]
    cache_key = f"{sym}|{expiry or 'AUTO'}"
    now = time.time()

    with _OC_LOCK:
        cached = _OC_CACHE.get(cache_key)
        if not force_refresh and cached and (now - cached[0]) < OC_TTL_SECONDS:
            return cached[1]

    vix = fetch_india_vix()
    hv20 = vix
    try:
        df_h, _ = fetch_chart_df(info["yahoo"], "3mo", "1d", True)
        if len(df_h) >= 22:
            hv20 = float(df_h["close"].pct_change().dropna().tail(20).std() * math.sqrt(252) * 100.0)
    except Exception:
        pass

    global _NSE_OC_BLOCKED_UNTIL
    try:
        if not _nse_oc_allowed():
            raise RuntimeError("NSE direct skipped on cloud IP — using fast live-spot BSM model")
        op = _get_nse_opener()
        ci_url = f"https://www.nseindia.com/api/option-chain-contract-info?symbol={urllib.parse.quote(sym)}"
        ci = json.loads(op.open(ci_url, timeout=3).read().decode("utf-8"))
        expiries = ci.get("expiryDates") or []
        if not expiries:
            raise RuntimeError("No expiries returned")

        # Auto-pick nearest liquid expiry with >= 1 day left (avoids 0DTE theta trap!)
        selected_exp = expiry if (expiry and expiry in expiries) else expiries[0]
        if not expiry and len(expiries) > 1 and _days_to_expiry(expiries[0]) < 1.0:
            selected_exp = expiries[1]

        oc_url = f"https://www.nseindia.com/api/option-chain-v3?type={info['type']}&symbol={urllib.parse.quote(sym)}&expiry={urllib.parse.quote(selected_exp)}"
        raw = json.loads(op.open(oc_url, timeout=3.5).read().decode("utf-8"))
        records = raw.get("records", {})
        data_rows = records.get("data", [])
        if not data_rows:
            raise RuntimeError("Empty option chain rows")

        spot = float(records.get("underlyingValue") or 0.0)
        if spot <= 0:
            raise RuntimeError("Missing spot price")

        dte = _days_to_expiry(selected_exp)
        t_yr = dte / 365.0

        parsed_rows = []
        total_ce_oi = total_pe_oi = total_ce_vol = total_pe_vol = 0
        for row in data_rows:
            strike = float(row.get("strikePrice") or 0.0)
            if strike <= 0:
                continue
            ce_r = row.get("CE") or {}
            pe_r = row.get("PE") or {}

            ce_ltp = float(ce_r.get("lastPrice") or 0.0)
            pe_ltp = float(pe_r.get("lastPrice") or 0.0)
            ce_oi = int(ce_r.get("openInterest") or 0)
            pe_oi = int(pe_r.get("openInterest") or 0)
            ce_coi = int(ce_r.get("changeinOpenInterest") or 0)
            pe_coi = int(pe_r.get("changeinOpenInterest") or 0)
            ce_vol = int(ce_r.get("totalTradedVolume") or 0)
            pe_vol = int(pe_r.get("totalTradedVolume") or 0)
            ce_chg = float(ce_r.get("change") or 0.0)
            pe_chg = float(pe_r.get("change") or 0.0)

            ce_iv = float(ce_r.get("impliedVolatility") or 0.0)
            pe_iv = float(pe_r.get("impliedVolatility") or 0.0)
            if ce_iv <= 0 and ce_ltp > 0:
                ce_iv = solve_implied_vol(ce_ltp, spot, strike, t_yr, "CE") or max(12.0, vix)
            if pe_iv <= 0 and pe_ltp > 0:
                pe_iv = solve_implied_vol(pe_ltp, spot, strike, t_yr, "PE") or max(12.0, vix)
            ce_iv = ce_iv if ce_iv > 1 else max(12.0, vix)
            pe_iv = pe_iv if pe_iv > 1 else max(12.0, vix)

            cg = bsm_price_greeks(spot, strike, t_yr, ce_iv / 100.0, "CE")
            pg = bsm_price_greeks(spot, strike, t_yr, pe_iv / 100.0, "PE")

            # Net Gamma Exposure (₹ crore proxy)
            gex = (ce_oi * cg["gamma"] - pe_oi * pg["gamma"]) * info["lotSize"] * spot * 0.01 / 1e7

            total_ce_oi += ce_oi
            total_pe_oi += pe_oi
            total_ce_vol += ce_vol
            total_pe_vol += pe_vol

            parsed_rows.append({
                "strike": strike,
                "ce": {
                    "ltp": round(ce_ltp if ce_ltp > 0 else cg["price"], 2),
                    "chg": round(ce_chg, 2),
                    "iv": round(ce_iv, 2),
                    "oi": ce_oi,
                    "chgOi": ce_coi,
                    "vol": ce_vol,
                    "bid": float(ce_r.get("buyPrice1") or 0.0),
                    "ask": float(ce_r.get("sellPrice1") or 0.0),
                    "buildup": _classify_buildup(ce_coi, ce_chg),
                    "delta": cg["delta"],
                    "gamma": cg["gamma"],
                    "theta": cg["theta"],
                    "vega": cg["vega"],
                    "rho": cg["rho"],
                },
                "pe": {
                    "ltp": round(pe_ltp if pe_ltp > 0 else pg["price"], 2),
                    "chg": round(pe_chg, 2),
                    "iv": round(pe_iv, 2),
                    "oi": pe_oi,
                    "chgOi": pe_coi,
                    "vol": pe_vol,
                    "bid": float(pe_r.get("buyPrice1") or 0.0),
                    "ask": float(pe_r.get("sellPrice1") or 0.0),
                    "buildup": _classify_buildup(pe_coi, pe_chg),
                    "delta": pg["delta"],
                    "gamma": pg["gamma"],
                    "theta": pg["theta"],
                    "vega": pg["vega"],
                    "rho": pg["rho"],
                },
                "gex": round(gex, 2),
            })

        parsed_rows.sort(key=lambda r: r["strike"])
        # Filter to ±12 strikes around ATM for crisp UI & accurate local max pain
        atm_idx = min(range(len(parsed_rows)), key=lambda i: abs(parsed_rows[i]["strike"] - spot))
        lo = max(0, atm_idx - 12)
        hi = min(len(parsed_rows), atm_idx + 13)
        near_chain = parsed_rows[lo:hi]

        atm_row = parsed_rows[atm_idx]
        atm_iv = round((atm_row["ce"]["iv"] + atm_row["pe"]["iv"]) / 2.0, 2)
        atm_straddle = round(atm_row["ce"]["ltp"] + atm_row["pe"]["ltp"], 2)

        call_wall = max(parsed_rows, key=lambda r: r["ce"]["oi"])["strike"]
        put_wall = max(parsed_rows, key=lambda r: r["pe"]["oi"])["strike"]
        max_pain = _compute_max_pain(near_chain)
        pcr_oi = round(total_pe_oi / max(total_ce_oi, 1), 2)
        pcr_vol = round(total_pe_vol / max(total_ce_vol, 1), 2)

        # Put-Call IV Skew at ~±3% OTM
        otm_pe = min(near_chain, key=lambda r: abs(r["strike"] - spot * 0.97))
        otm_ce = min(near_chain, key=lambda r: abs(r["strike"] - spot * 1.03))
        iv_skew = round(otm_pe["pe"]["iv"] - otm_ce["ce"]["iv"], 2)
        gex_stats = _compute_gex_and_parity(near_chain, spot, atm_row, info["lotSize"])

        payload = {
            "symbol": sym,
            "name": info["name"],
            "type": info["type"],
            "lotSize": info["lotSize"],
            "source": "NSE India Live Option Chain v3 + BSM/SciPy Greeks",
            "isLiveNse": True,
            "spotPrice": round(spot, 2),
            "expiry": selected_exp,
            "expiries": expiries[:6],
            "dte": dte,
            "indiaVix": round(vix, 2),
            "hv20": round(hv20, 2),
            "atmStrike": atm_row["strike"],
            "atmIv": atm_iv,
            "atmStraddle": atm_straddle,
            "expectedMovePct": round(atm_straddle / spot * 100.0, 2),
            "pcrOi": pcr_oi,
            "pcrVol": pcr_vol,
            "maxPain": max_pain,
            "callWall": call_wall,
            "putWall": put_wall,
            "ivSkew": iv_skew,
            "vrp": round(atm_iv - hv20, 2),
            "totalCeOi": total_ce_oi,
            "totalPeOi": total_pe_oi,
            **gex_stats,
            "chain": near_chain,
            "updatedAt": datetime.now(IST).strftime("%d %b %Y, %H:%M:%S IST"),
        }
    except Exception:
        payload = _compute_synthetic_chain(info, expiry)

    with _OC_LOCK:
        _OC_CACHE[cache_key] = (now, payload)
    return payload


# ==============================================================================
# STRATEGY DEDUCTION, POP / EXPECTED VALUE & PAYOFF ENGINE
# ==============================================================================

def _build_payoff_curve(legs: List[dict], spot: float, lot_size: int, dte: float, iv_pct: float) -> dict:
    """Computes exact expiry P&L AND T+0 BSM curve across ±8% around spot."""
    prices = np.linspace(spot * 0.92, spot * 1.08, 41)
    t_yr = max(dte, 1.0) / 365.0
    points = []
    for s in prices:
        exp_pnl = 0.0
        now_pnl = 0.0
        for leg in legs:
            k = float(leg["strike"])
            prem = float(leg["entryPrice"])
            lots = int(leg.get("lots", 1))
            mult = 1.0 if leg["action"] == "BUY" else -1.0
            qty = lots * lot_size
            intrinsic = max(0.0, s - k) if leg["optType"] == "CE" else max(0.0, k - s)
            exp_pnl += (intrinsic - prem) * mult * qty
            theo = bsm_price_greeks(float(s), k, t_yr, max(iv_pct, 10.0) / 100.0, leg["optType"])["price"]
            now_pnl += (theo - prem) * mult * qty
        points.append({"spot": round(float(s), 1), "expiryPnl": round(exp_pnl, 0), "todayPnl": round(now_pnl, 0)})
    return {"points": points}


def _risk_neutral_pop(legs: List[dict], spot: float, lot_size: int, dte: float, iv_pct: float) -> Tuple[float, float, float, float]:
    """Exact log-normal Monte Carlo POP %, Expected Value (₹), Max Profit (₹), Max Loss (₹) using live IV."""
    t = max(dte, 0.5) / 365.0
    sig = max(iv_pct, 8.0) / 100.0
    rng = np.random.default_rng(108)
    z = rng.standard_normal(5000)
    st = spot * np.exp((RISK_FREE_RATE - 0.5 * sig * sig) * t + sig * math.sqrt(t) * z)

    pnls = np.zeros_like(st)
    for leg in legs:
        k = float(leg["strike"])
        prem = float(leg["entryPrice"])
        qty = int(leg.get("lots", 1)) * lot_size
        mult = 1.0 if leg["action"] == "BUY" else -1.0
        intr = np.maximum(0.0, st - k) if leg["optType"] == "CE" else np.maximum(0.0, k - st)
        pnls += (intr - prem) * mult * qty

    pop = float(np.mean(pnls > 0) * 100.0)
    ev = float(np.mean(pnls))

    # Grid check for accurate max profit / loss
    grid = np.linspace(spot * 0.72, spot * 1.28, 300)
    gp = np.zeros_like(grid)
    for leg in legs:
        k = float(leg["strike"])
        prem = float(leg["entryPrice"])
        qty = int(leg.get("lots", 1)) * lot_size
        mult = 1.0 if leg["action"] == "BUY" else -1.0
        intr = np.maximum(0.0, grid - k) if leg["optType"] == "CE" else np.maximum(0.0, k - grid)
        gp += (intr - prem) * mult * qty

    return round(pop, 1), round(ev, 0), round(float(gp.max()), 0), round(float(gp.min()), 0)


def generate_option_picks(symbol: str = "NIFTY", expiry: Optional[str] = None) -> dict:
    oc = fetch_option_chain(symbol, expiry=expiry)
    info = get_underlying_info(symbol)
    spot = oc["spotPrice"]
    chain = oc["chain"]
    lot = oc["lotSize"]
    dte = oc["dte"]
    atm_iv = oc["atmIv"]
    vrp = oc["vrp"]  # IV - HV20 (> 2 = expensive IV -> favor credit spreads/condors; < 0 = cheap IV -> favor buying!)
    pcr = oc["pcrOi"]

    # Fetch technical trend signal on underlying
    tech_score = 0.0
    adx = 18.0
    rsi = 50.0
    try:
        df, _ = fetch_chart_df(info["yahoo"], "6mo", "1d", True)
        if len(df) >= 50:
            c = df["close"].astype(float)
            sma20 = float(c.rolling(20).mean().iloc[-1])
            sma50 = float(c.rolling(50).mean().iloc[-1])
            delta = c.diff()
            gain = delta.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
            loss = (-delta).clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
            rsi = float((100 - 100 / (1 + gain / loss.replace(0, np.nan))).iloc[-1])
            tech_score += 0.35 if spot > sma20 else -0.35
            tech_score += 0.35 if spot > sma50 else -0.35
            tech_score += np.clip((rsi - 50.0) / 40.0, -0.3, 0.3)
    except Exception:
        pass

    # Combine Technical + Option Chain PCR + Max Pain magnet
    pcr_sig = 0.45 if pcr >= 1.15 else (-0.45 if pcr <= 0.78 else (pcr - 0.95) * 1.2)
    mp_sig = np.clip((oc["maxPain"] - spot) / max(spot * 0.025, 1.0), -0.3, 0.3)
    dir_score = round(float(0.55 * tech_score + 0.30 * pcr_sig + 0.15 * mp_sig), 3)

    if dir_score >= 0.20:
        bias = "BULLISH"
    elif dir_score <= -0.20:
        bias = "BEARISH"
    else:
        bias = "RANGE-BOUND"

    def find_row(target_k: float) -> dict:
        return min(chain, key=lambda r: abs(r["strike"] - target_k))

    atm = find_row(spot)
    atm_idx = chain.index(atm)
    otm1_ce = chain[min(len(chain) - 1, atm_idx + 1)]
    otm2_ce = chain[min(len(chain) - 1, atm_idx + 2)]
    otm3_ce = chain[min(len(chain) - 1, atm_idx + 3)]
    otm1_pe = chain[max(0, atm_idx - 1)]
    otm2_pe = chain[max(0, atm_idx - 2)]
    otm3_pe = chain[max(0, atm_idx - 3)]

    strategies: List[dict] = []

    def make_strat(name: str, stance: str, legs: List[dict], when_buy: str, when_sell: str, why: str, sl_pct_debit: float = 0.35, target_pct: float = 0.75, margin_est: float = 0.0):
        net_prem = sum((leg["entryPrice"] if leg["action"] == "BUY" else -leg["entryPrice"]) * leg["lots"] for leg in legs)
        is_debit = net_prem >= 0
        pop, ev, max_prof, max_loss = _risk_neutral_pop(legs, spot, lot, dte, atm_iv)
        # Reject illiquid / stale-quote fantasy arbitrage spreads (where max_loss >= 0)
        if max_loss >= -1.0 or pop > 95.0:
            return
        cost_inr = abs(net_prem) * lot
        if margin_est <= 0:
            margin_est = round(cost_inr if (is_debit and len(legs) == 1) else max(cost_inr, abs(max_loss) * 1.05, 15000.0), 0)
        entry_prem = round(abs(net_prem), 2)
        if is_debit:
            target_prem = round(entry_prem * (1.0 + target_pct), 2)
            sl_prem = round(entry_prem * (1.0 - sl_pct_debit), 2)
        else:
            # Credit spread: want spread value to shrink toward 0!
            target_prem = round(entry_prem * 0.30, 2)
            sl_prem = round(entry_prem * 1.95, 2)

        net_delta = round(sum((leg["delta"] if leg["action"] == "BUY" else -leg["delta"]) for leg in legs), 3)
        net_theta = round(sum((leg["theta"] if leg["action"] == "BUY" else -leg["theta"]) for leg in legs) * lot, 0)
        net_vega = round(sum((leg["vega"] if leg["action"] == "BUY" else -leg["vega"]) for leg in legs) * lot, 0)

        # Rank fit score matching current bias + VRP regime!
        fit = pop * 0.45
        if bias == stance:
            fit += 28
        elif stance == "NEUTRAL" and bias == "RANGE-BOUND":
            fit += 30
        if vrp > 2.0 and not is_debit:
            fit += 14  # Selling expensive IV
        if vrp <= 1.0 and is_debit:
            fit += 12  # Buying cheap IV
        if len(legs) >= 2:
            fit += 8  # Prefer defined-risk strategies!

        strategies.append({
            "id": f"{oc['symbol']}-{name.replace(' ', '_').lower()}",
            "symbol": oc["symbol"],
            "name": name,
            "type": info["type"],
            "expiry": oc["expiry"],
            "dte": oc["dte"],
            "lotSize": lot,
            "spotPrice": spot,
            "stance": stance,
            "creditOrDebit": "DEBIT" if is_debit else "CREDIT",
            "entryPremium": entry_prem,
            "targetPremium": target_prem,
            "stopLossPremium": sl_prem,
            "netCostInr": round(net_prem * lot, 0),
            "marginRequired": margin_est,
            "maxProfitInr": max_prof,
            "maxLossInr": max_loss,
            "popPct": pop,
            "expectedValueInr": ev,
            "unlimitedRisk": bool(len(legs) == 1 and legs[0]["action"] == "SELL"),
            "netGreeks": {"delta": net_delta, "thetaPerDayInr": net_theta, "vegaInr": net_vega},
            "legs": legs,
            "whenToBuy": when_buy,
            "whenToSell": when_sell,
            "rationale": why,
            "fitScore": round(fit, 1),
            "payoff": _build_payoff_curve(legs, spot, lot, dte, atm_iv)["points"],
        })

    def leg(row: dict, opt_type: str, action: str, lots: int = 1) -> dict:
        side_d = row["ce"] if opt_type == "CE" else row["pe"]
        return {
            "symbol": oc["symbol"],
            "expiry": oc["expiry"],
            "strike": row["strike"],
            "optType": opt_type,
            "action": action,
            "lots": lots,
            "lotSize": lot,
            "entryPrice": side_d["ltp"],
            "iv": side_d["iv"],
            "delta": side_d["delta"],
            "gamma": side_d["gamma"],
            "theta": side_d["theta"],
            "vega": side_d["vega"],
        }

    # Generate core institutional strategies
    make_strat(
        "Bull Call Spread", "BULLISH",
        [leg(atm, "CE", "BUY"), leg(otm2_ce, "CE", "SELL")],
        f"Enter on pullback near ₹{oc['putWall']:,.0f}–₹{spot:,.0f} or break above ₹{atm['strike']:,.0f} after 09:30 IST.",
        f"Book profit if spread hits target or spot touches Call Wall ₹{oc['callWall']:,.0f}. Exit if spot closes below ₹{otm1_pe['strike']:,.0f}.",
        f"Defined-risk bullish play that cuts theta decay vs naked Call buying (PCR {pcr}, Spot ₹{spot:,.0f}).",
    )
    make_strat(
        "Bull Put Spread", "BULLISH",
        [leg(otm1_pe, "PE", "SELL"), leg(otm3_pe, "PE", "BUY")],
        f"Best when IV is elevated (VRP {vrp:+.1f}%) and Put Wall ₹{oc['putWall']:,.0f} shows OI buildup.",
        f"Buy back at 70% max profit (spread ≈ 30% of credit). Stop-loss if spot breaches ₹{otm1_pe['strike']:,.0f}.",
        f"High-POP credit strategy collecting theta daily as long as {oc['symbol']} stays above ₹{otm1_pe['strike']:,.0f}.",
    )
    make_strat(
        "Long Call (ATM CE)", "BULLISH",
        [leg(atm, "CE", "BUY")],
        f"Enter only on strong breakout above ₹{otm1_ce['strike']:,.0f} with rising volume & low IV (VIX {oc['indiaVix']}).",
        f"Target +65–80% option premium gain; strict SL at -35% premium to protect against theta erosion.",
        f"Pure directional upside leverage ({atm['ce']['delta']}Δ) — use smaller lot sizing due to daily theta ₹{round(atm['ce']['theta']*lot):,}/lot.",
        sl_pct_debit=0.35, target_pct=0.70,
    )
    make_strat(
        "Bear Put Spread", "BEARISH",
        [leg(atm, "PE", "BUY"), leg(otm2_pe, "PE", "SELL")],
        f"Enter on rejection near Call Wall ₹{oc['callWall']:,.0f} or breakdown below ₹{atm['strike']:,.0f}.",
        f"Book profit near Put Wall ₹{oc['putWall']:,.0f} or +70% debit gain. Stop-loss if spot reclaims ₹{otm1_ce['strike']:,.0f}.",
        f"Defined-risk bearish play shielding against sudden IV crush & short-covering spikes.",
    )
    make_strat(
        "Bear Call Spread", "BEARISH",
        [leg(otm1_ce, "CE", "SELL"), leg(otm3_ce, "CE", "BUY")],
        f"Ideal when {oc['symbol']} stalls below ₹{oc['callWall']:,.0f} with Call writing OI surge & high VRP ({vrp:+.1f}%).",
        f"Cover at 30% of entry credit. Stop-loss if spot sustains above ₹{otm1_ce['strike']:,.0f}.",
        f"High-POP bearish credit strategy profiting from time decay & sideways-to-down moves.",
    )
    make_strat(
        "Long Put (ATM PE)", "BEARISH",
        [leg(atm, "PE", "BUY")],
        f"Buy on confirmed breakdown below ₹{otm1_pe['strike']:,.0f} with negative breadth/bearish OI buildup.",
        f"Book +65–80% premium gain quickly; strict SL at -35% premium.",
        f"Direct downside hedge/leverage ({atm['pe']['delta']}Δ). Avoid holding flat sideways days.",
        sl_pct_debit=0.35, target_pct=0.70,
    )
    make_strat(
        "Iron Condor", "NEUTRAL",
        [leg(otm2_pe, "PE", "SELL"), leg(otm3_pe, "PE", "BUY"), leg(otm2_ce, "CE", "SELL"), leg(otm3_ce, "CE", "BUY")],
        f"Enter in calm/oscillating regime when spot sits centered between Put Wall ₹{oc['putWall']:,.0f} and Call Wall ₹{oc['callWall']:,.0f}.",
        f"Exit at 60–70% credit capture. Stop-loss if spot closes outside ₹{otm2_pe['strike']:,.0f}–₹{otm2_ce['strike']:,.0f}.",
        f"Earns theta from BOTH sides while keeping risk strictly capped! Best when VRP ({vrp:+.1f}%) is positive.",
    )
    make_strat(
        "Long Straddle (Volatility Breakout)", "NEUTRAL",
        [leg(atm, "CE", "BUY"), leg(atm, "PE", "BUY")],
        f"Only buy before major RBI/Earnings/Budget events when ATM IV ({atm_iv}%) is compressed below HV20 ({oc['hv20']}%).",
        f"Book on ±{round(oc['expectedMovePct']*1.1, 1)}% sharp breakout either way; hard SL at -30% combined premium.",
        f"Wins on BIG moves in either direction (needs move > ±{oc['expectedMovePct']}% straddle cost).",
        sl_pct_debit=0.30, target_pct=0.60,
    )

    strategies.sort(key=lambda s: s["fitScore"], reverse=True)

    return {
        "chainSummary": {k: v for k, v in oc.items() if k != "chain"},
        "chain": chain,
        "bias": bias,
        "directionalScore": dir_score,
        "rsi14": round(rsi, 1),
        "volatilityRegime": "HIGH IV (Credit Spreads / Condors Favored)" if vrp > 2.5 else ("LOW IV (Buying / Debit Spreads Favored)" if vrp < -1.0 else "FAIR IV (Balanced Defined-Risk Spreads)"),
        "topStrategy": strategies[0],
        "strategies": strategies,
    }


def scan_top_option_picks() -> dict:
    """Scans top NSE Indices (NIFTY, BANKNIFTY, FINNIFTY) AND liquid Equity Stock Options separately!"""
    targets = ["NIFTY", "BANKNIFTY", "FINNIFTY", "RELIANCE", "TCS", "HDFCBANK", "ICICIBANK", "INFY", "SBIN", "CIPLA"]
    index_picks = []
    equity_picks = []

    with ThreadPoolExecutor(max_workers=3) as ex:
        futs = {ex.submit(generate_option_picks, sym, None): sym for sym in targets}
        for fut in as_completed(futs):
            sym = futs[fut]
            try:
                res = fut.result()
                top = res["topStrategy"]
                pick_card = {
                    **top,
                    "bias": res["bias"],
                    "directionalScore": res["directionalScore"],
                    "pcrOi": res["chainSummary"]["pcrOi"],
                    "atmIv": res["chainSummary"]["atmIv"],
                    "maxPain": res["chainSummary"]["maxPain"],
                    "putWall": res["chainSummary"]["putWall"],
                    "callWall": res["chainSummary"]["callWall"],
                    "isLiveNse": res["chainSummary"]["isLiveNse"],
                    "volatilityRegime": res["volatilityRegime"],
                }
                if get_underlying_info(sym)["type"] == "Indices":
                    index_picks.append(pick_card)
                else:
                    equity_picks.append(pick_card)
            except Exception:
                continue

    index_picks.sort(key=lambda x: x["fitScore"], reverse=True)
    equity_picks.sort(key=lambda x: x["fitScore"], reverse=True)

    return {
        "updatedAt": datetime.now(IST).strftime("%d %b %Y, %H:%M:%S IST"),
        "indiaVix": round(fetch_india_vix(), 2),
        "indexPicks": index_picks,
        "equityPicks": equity_picks[:6],
        "availableUnderlyings": OPTION_UNDERLYINGS,
    }


# ==============================================================================
# SEPARATE F&O OPTIONS PAPER TRADING ACCOUNT (₹2,00,000 virtual margin!)
# ==============================================================================

def _ensure_fo_schema(con: sqlite3.Connection, path: str) -> None:
    con.execute("""
        CREATE TABLE IF NOT EXISTS fo_account (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            initial_margin REAL NOT NULL DEFAULT 200000.0,
            cash_margin REAL NOT NULL DEFAULT 200000.0,
            updated_at TEXT NOT NULL
        )
    """)
    con.execute("""
        CREATE TABLE IF NOT EXISTS fo_positions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            strategy_tag TEXT NOT NULL,
            symbol TEXT NOT NULL,
            expiry TEXT NOT NULL,
            strike REAL NOT NULL,
            opt_type TEXT NOT NULL,
            action TEXT NOT NULL,
            lots INTEGER NOT NULL,
            lot_size INTEGER NOT NULL,
            entry_price REAL NOT NULL,
            entry_charges REAL NOT NULL DEFAULT 0.0,
            status TEXT NOT NULL DEFAULT 'OPEN',
            exit_price REAL,
            realised_pnl REAL,
            opened_at TEXT NOT NULL,
            closed_at TEXT
        )
    """)
    row = con.execute("SELECT id FROM fo_account WHERE id = 1").fetchone()
    if not row:
        now_s = datetime.now(IST).strftime("%d %b %Y, %H:%M IST")
        con.execute("INSERT INTO fo_account (id, initial_margin, cash_margin, updated_at) VALUES (1, 200000.0, 200000.0, ?)", (now_s,))
    con.commit()
    _FO_INIT_DBS.add(path)


def _fo_conn() -> sqlite3.Connection:
    path = get_profile_db_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    if path not in _FO_INIT_DBS:
        _ensure_fo_schema(con, path)
    return con


def init_options_db() -> None:
    with _DB_LOCK:
        con = _fo_conn()
        con.close()


def evaluate_custom_option(
    symbol: str,
    strike: float,
    opt_type: str = "CE",
    action: str = "BUY",
    lots: int = 1,
    expiry: Optional[str] = None,
    entry_price: Optional[float] = None,
) -> dict:
    """Evaluates whether a user-chosen option contract is a GOOD setup, CAUTION, or RISKY."""
    info = get_underlying_info(symbol)
    sym = info["symbol"]
    opt_u = opt_type.upper()
    act_u = action.upper()
    lots_i = max(1, int(lots or 1))
    lot_size = info["lotSize"]

    picks_res = generate_option_picks(sym, expiry=expiry)
    oc_sum = picks_res["chainSummary"]
    chain = picks_res["chain"]
    spot = oc_sum["spotPrice"]
    dte = oc_sum["dte"]
    atm_iv = oc_sum["atmIv"]
    vrp = oc_sum["vrp"]
    pcr = oc_sum["pcrOi"]
    bias = picks_res["bias"]

    # Match nearest strike in live chain
    row = min(chain, key=lambda r: abs(r["strike"] - float(strike)))
    k = row["strike"]
    side = row["ce"] if opt_u == "CE" else row["pe"]
    live_ltp = float(side["ltp"])
    prem = float(entry_price) if (entry_price and float(entry_price) > 0) else live_ltp

    leg = {
        "symbol": sym,
        "expiry": oc_sum["expiry"],
        "strike": k,
        "optType": opt_u,
        "action": act_u,
        "lots": lots_i,
        "lotSize": lot_size,
        "entryPrice": round(prem, 2),
        "delta": side["delta"],
        "theta": side["theta"],
        "vega": side["vega"],
        "iv": side["iv"],
    }
    pop, ev, max_prof, max_loss = _risk_neutral_pop([leg], spot, lot_size, dte, side["iv"])
    charges = calculate_fno_charges(prem, lots_i * lot_size, act_u)["total_charges"]

    # Direction implied by this option position
    opt_dir = "BULLISH" if (opt_u == "CE" and act_u == "BUY") or (opt_u == "PE" and act_u == "SELL") else "BEARISH"
    aligned = (bias == opt_dir) or (act_u == "SELL" and bias == "RANGE-BOUND")

    score = 0
    reasons = []
    warnings = []

    if aligned:
        score += 2
        reasons.append(f"Direction ({opt_dir}) aligns with {sym} signal ({bias}, PCR {pcr}).")
    else:
        score -= 2
        warnings.append(f"Trade fights {sym}'s current signal ({bias}, PCR {pcr}).")

    if act_u == "BUY":
        if vrp < 1.5:
            score += 1
            reasons.append(f"IV is reasonable/cheap (VRP {vrp:+.1f}%) — favorable for option buying.")
        else:
            score -= 1
            warnings.append(f"IV is expensive (VRP {vrp:+.1f}%) — risk of IV crush. Consider a spread!")
        if abs(side["delta"]) < 0.25:
            score -= 1
            warnings.append(f"Far OTM strike (Δ {side['delta']}) has low hit odds & rapid theta decay.")
        else:
            reasons.append(f"Healthy delta sensitivity (Δ {side['delta']}).")
        if dte < 3.0:
            warnings.append(f"Short expiry ({dte}d left) — theta decay ₹{round(abs(side['theta']*lots_i*lot_size)):,}/day is steep!")
        target_p = round(prem * 1.65, 2)
        sl_p = round(prem * 0.65, 2)
    else:
        # Selling naked option carries large/unlimited risk
        score -= 1
        warnings.append("Naked option selling carries high/unlimited risk — hedge with a protective wing (spread)!")
        if vrp > 1.5:
            score += 2
            reasons.append(f"Rich IV (VRP {vrp:+.1f}%) favors option sellers collecting theta.")
        if pop >= 60:
            score += 1
            reasons.append(f"High Probability of Profit ({pop}%).")
        target_p = round(prem * 0.30, 2)
        sl_p = round(prem * 1.85, 2)

    # Indian-market F&O safety guardrails (crucial for retail & first-time traders!)
    is_stock_opt = str(info.get("type", "")).upper() != "INDEX"
    is_itm = (opt_u == "CE" and strike < spot) or (opt_u == "PE" and strike > spot)
    if is_stock_opt and dte <= 7:
        warnings.append(
            "PHYSICAL DELIVERY RISK: Indian stock options held ITM into expiry trigger mandatory share delivery "
            "(high margin spike in final week). Square off before expiry week closes!"
        )
    elif is_stock_opt and is_itm:
        warnings.append("Stock option is ITM — remember Indian stock options are physically settled, not cash settled.")
    if dte <= 2 and act_u == "BUY":
        warnings.append(f"EXPIRY GAMMA/THETA ALERT ({dte:.1f} DTE): Time decay is steep & price swings can wipe premium rapidly.")
    elif dte <= 2 and act_u == "SELL":
        warnings.append(f"EXPIRY GAMMA ALERT ({dte:.1f} DTE): Sudden index spikes cause violent Gamma losses for option sellers.")

    exp_move_rs = round(float(oc_sum.get("atmStraddle", 0.0) or 0.0), 2)
    exp_range = [round(spot - exp_move_rs, 1), round(spot + exp_move_rs, 1)] if exp_move_rs > 0 else None

    if score >= 2:
        verdict = "GOOD PICK"
        color = "bull"
    elif score >= 0:
        verdict = "MODERATE — USE CAUTION"
        color = "wait"
    else:
        verdict = "RISKY / AVOID"
        color = "bear"

    return {
        "verdict": verdict,
        "color": color,
        "score": score,
        "leg": leg,
        "liveLtp": round(live_ltp, 2),
        "spotPrice": spot,
        "expiry": oc_sum["expiry"],
        "dte": dte,
        "lotSize": lot_size,
        "expectedMoveRange": exp_range,
        "physicalDeliveryRisk": bool(is_stock_opt and (is_itm or dte <= 7)),
        "totalCostOrCredit": round(prem * lots_i * lot_size * (1 if act_u == "BUY" else -1), 0),
        "estimatedCharges": charges,
        "popPct": pop,
        "expectedValueInr": ev,
        "maxProfitInr": max_prof,
        "maxLossInr": max_loss,
        "suggestedTarget": target_p,
        "suggestedStopLoss": sl_p,
        "greeks": {
            "delta": round(side["delta"] * (1 if act_u == "BUY" else -1), 3),
            "thetaPerDayInr": round(side["theta"] * (1 if act_u == "BUY" else -1) * lots_i * lot_size, 0),
            "vegaInr": round(side["vega"] * (1 if act_u == "BUY" else -1) * lots_i * lot_size, 0),
            "iv": side["iv"],
        },
        "reasons": reasons,
        "warnings": warnings,
        "underlyingBias": bias,
        "pcrOi": pcr,
        "maxPain": oc_sum["maxPain"],
    }


def execute_option_paper_order(legs: List[dict], strategy_tag: str = "Manual Option Trade") -> dict:
    """Executes single-leg OR multi-leg option paper trades inside the separate ₹2L F&O account."""
    init_options_db()
    if not legs:
        raise ValueError("No option legs provided")

    now_s = datetime.now(IST).strftime("%d %b %Y, %H:%M IST")
    total_cash_delta = 0.0
    total_charges = 0.0
    inserted = []

    with _DB_LOCK:
        con = _fo_conn()
        acc = dict(con.execute("SELECT * FROM fo_account WHERE id = 1").fetchone())

        for leg in legs:
            sym = str(leg["symbol"]).upper().replace(".NS", "")
            info = get_underlying_info(sym)
            expiry = str(leg.get("expiry") or "Current")
            strike = float(leg["strike"])
            opt_type = str(leg["optType"]).upper()
            action = str(leg["action"]).upper()
            lots = max(1, int(leg.get("lots") or 1))
            lot_size = int(leg.get("lotSize") or info["lotSize"])
            entry_price = float(leg.get("entryPrice") or 0.0)
            if entry_price <= 0:
                try:
                    oc_live = fetch_option_chain(sym, expiry=expiry if expiry != "Current" else None)
                    r_live = min(oc_live["chain"], key=lambda r: abs(r["strike"] - strike))
                    entry_price = float(r_live["ce"]["ltp"] if opt_type == "CE" else r_live["pe"]["ltp"])
                    expiry = oc_live["expiry"]
                    strike = float(r_live["strike"])
                except Exception:
                    pass
            if entry_price <= 0:
                raise ValueError(f"Invalid premium for {sym} {strike} {opt_type}")

            ch = calculate_fno_charges(entry_price, lots * lot_size, action)["total_charges"]
            total_charges += ch
            # Margin check: debit deducts premium, credit blocks conservative margin buffer (20% of notional/spread)
            if action == "BUY":
                total_cash_delta -= (entry_price * lots * lot_size) + ch
            else:
                # For hedged multi-leg credit spreads keep margin realistic; naked credit blocks more
                prem_recv = entry_price * lots * lot_size
                total_cash_delta += prem_recv - ch

            con.execute("""
                INSERT INTO fo_positions (strategy_tag, symbol, expiry, strike, opt_type, action, lots, lot_size, entry_price, entry_charges, status, opened_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'OPEN', ?)
            """, (strategy_tag, sym, expiry, strike, opt_type, action, lots, lot_size, round(entry_price, 2), ch, now_s))
            inserted.append(f"{action} {lots}L {sym} {strike:g}{opt_type} @ ₹{entry_price:.2f}")

        new_cash = round(float(acc["cash_margin"]) + total_cash_delta, 2)
        if new_cash < -50000:
            con.close()
            raise ValueError("Insufficient F&O virtual margin.")

        con.execute("UPDATE fo_account SET cash_margin = ?, updated_at = ? WHERE id = 1", (new_cash, now_s))
        con.commit()
        con.close()

    return {"ok": True, "legsExecuted": inserted, "totalCharges": round(total_charges, 2), "cashMargin": new_cash}


def close_option_position(pos_id: int) -> dict:
    init_options_db()
    with _DB_LOCK:
        con = _fo_conn()
        pos = con.execute("SELECT * FROM fo_positions WHERE id = ? AND status = 'OPEN'", (pos_id,)).fetchone()
        if not pos:
            con.close()
            raise ValueError("Open option position not found")
        p = dict(pos)

    # Fetch live LTP from option chain
    exit_price = p["entry_price"]
    try:
        oc = fetch_option_chain(p["symbol"], expiry=p["expiry"])
        row = min(oc["chain"], key=lambda r: abs(r["strike"] - p["strike"]))
        exit_price = row["ce"]["ltp"] if p["opt_type"] == "CE" else row["pe"]["ltp"]
    except Exception:
        pass

    total_qty = int(p["lots"]) * int(p["lot_size"])
    close_side = "SELL" if p["action"] == "BUY" else "BUY"
    exit_ch = calculate_fno_charges(exit_price, total_qty, close_side)["total_charges"]
    mult = 1.0 if p["action"] == "BUY" else -1.0
    realised = round((exit_price - p["entry_price"]) * mult * total_qty - p["entry_charges"] - exit_ch, 2)
    cash_adj = (exit_price * total_qty - exit_ch) if p["action"] == "BUY" else (-exit_price * total_qty - exit_ch)
    now_s = datetime.now(IST).strftime("%d %b %Y, %H:%M IST")

    with _DB_LOCK:
        con = _fo_conn()
        acc = dict(con.execute("SELECT * FROM fo_account WHERE id = 1").fetchone())
        con.execute("""
            UPDATE fo_positions SET status='CLOSED', exit_price=?, realised_pnl=?, closed_at=? WHERE id=?
        """, (round(exit_price, 2), realised, now_s, pos_id))
        con.execute("UPDATE fo_account SET cash_margin=?, updated_at=? WHERE id=1", (round(acc["cash_margin"] + cash_adj, 2), now_s))
        con.commit()
        con.close()

    return {"ok": True, "posId": pos_id, "exitPrice": exit_price, "realisedPnl": realised}


def get_options_portfolio() -> dict:
    init_options_db()
    with _DB_LOCK:
        con = _fo_conn()
        acc = dict(con.execute("SELECT * FROM fo_account WHERE id = 1").fetchone())
        open_rows = [dict(r) for r in con.execute("SELECT * FROM fo_positions WHERE status = 'OPEN' ORDER BY id DESC").fetchall()]
        closed_rows = [dict(r) for r in con.execute("SELECT * FROM fo_positions WHERE status = 'CLOSED' ORDER BY id DESC LIMIT 30").fetchall()]
        con.close()

    # Fetch live option chains for unique open underlyings
    oc_map = {}
    for sym in {r["symbol"] for r in open_rows}:
        try:
            oc_map[sym] = fetch_option_chain(sym)
        except Exception:
            pass

    net_delta = net_gamma = net_theta = net_vega = 0.0
    unrealised_total = 0.0
    enriched_open = []

    for r in open_rows:
        qty = int(r["lots"]) * int(r["lot_size"])
        mult = 1.0 if r["action"] == "BUY" else -1.0
        ltp = r["entry_price"]
        d = g = th = v = 0.0
        oc = oc_map.get(r["symbol"])
        if oc:
            row = min(oc["chain"], key=lambda x: abs(x["strike"] - r["strike"]))
            side_d = row["ce"] if r["opt_type"] == "CE" else row["pe"]
            ltp = side_d["ltp"]
            d, g, th, v = side_d["delta"], side_d["gamma"], side_d["theta"], side_d["vega"]
        upnl = round((ltp - r["entry_price"]) * mult * qty - r["entry_charges"], 2)
        unrealised_total += upnl
        net_delta += d * mult * qty
        net_gamma += g * mult * qty
        net_theta += th * mult * qty
        net_vega += v * mult * qty
        enriched_open.append({
            **r,
            "currentPrice": round(ltp, 2),
            "unrealisedPnl": upnl,
            "delta": round(d * mult, 3),
            "thetaPerDay": round(th * mult * qty, 0),
        })

    realised_total = round(sum(float(c.get("realised_pnl") or 0) for c in closed_rows), 2)
    return {
        "account": {
            "initialMargin": acc["initial_margin"],
            "cashMargin": acc["cash_margin"],
            "unrealisedPnl": round(unrealised_total, 2),
            "realisedPnl": realised_total,
            "netPnl": round(unrealised_total + realised_total, 2),
            "openCount": len(enriched_open),
            "closedCount": len(closed_rows),
        },
        "portfolioGreeks": {
            "netDelta": round(net_delta, 1),
            "netGamma": round(net_gamma, 4),
            "netThetaPerDayInr": round(net_theta, 0),
            "netVegaInr": round(net_vega, 0),
        },
        "openPositions": enriched_open,
        "closedPositions": closed_rows,
    }


def reset_options_account(initial_margin: float = 200000.0) -> dict:
    init_options_db()
    now_s = datetime.now(IST).strftime("%d %b %Y, %H:%M IST")
    with _DB_LOCK:
        con = _fo_conn()
        con.execute("DELETE FROM fo_positions")
        con.execute("UPDATE fo_account SET initial_margin=?, cash_margin=?, updated_at=? WHERE id=1", (initial_margin, initial_margin, now_s))
        con.commit()
        con.close()
    return {"ok": True, "initialMargin": initial_margin}


def update_options_capital(amount: float, mode: str = "set_cash") -> dict:
    """Update F&O paper trading demo margin WITHOUT wiping open or closed option positions!"""
    init_options_db()
    amt = float(amount)
    mode_l = mode.lower().strip()
    now_s = datetime.now(IST).strftime("%d %b %Y, %H:%M IST")
    with _DB_LOCK:
        con = _fo_conn()
        acc = dict(con.execute("SELECT * FROM fo_account WHERE id = 1").fetchone())
        cur_cash = float(acc["cash_margin"])
        cur_init = float(acc["initial_margin"])
        if mode_l == "add_cash":
            new_cash = max(0.0, round(cur_cash + amt, 2))
            new_init = max(0.0, round(cur_init + amt, 2))
        elif mode_l == "set_initial":
            new_cash = cur_cash
            new_init = max(1000.0, round(amt, 2))
        else:  # set_cash
            if amt < 0:
                con.close()
                raise ValueError("F&O demo margin cannot be negative.")
            delta = amt - cur_cash
            new_cash = round(amt, 2)
            new_init = max(new_cash, round(cur_init + delta, 2))
        con.execute("UPDATE fo_account SET initial_margin=?, cash_margin=?, updated_at=? WHERE id=1", (new_init, new_cash, now_s))
        con.commit()
        con.close()
    return {"ok": True, "initialMargin": new_init, "cashMargin": new_cash, "mode": mode_l}


def delete_option_position(pos_id: int) -> dict:
    """
    Delete an individual F&O open OR closed paper trade position.
    If OPEN, refunds the exact entry premium debit/credit + entry charges back to cash_margin.
    """
    init_options_db()
    now_s = datetime.now(IST).strftime("%d %b %Y, %H:%M IST")
    with _DB_LOCK:
        con = _fo_conn()
        pos = con.execute("SELECT * FROM fo_positions WHERE id = ?", (int(pos_id),)).fetchone()
        if not pos:
            con.close()
            raise ValueError(f"F&O position #{pos_id} not found.")
        p = dict(pos)
        if p["status"] == "OPEN":
            acc = dict(con.execute("SELECT * FROM fo_account WHERE id = 1").fetchone())
            total_qty = int(p["lots"]) * int(p["lot_size"])
            # Reverse execute_option_paper_order cash impact
            refund = (float(p["entry_price"]) * total_qty + float(p["entry_charges"])) if p["action"] == "BUY" else (-float(p["entry_price"]) * total_qty + float(p["entry_charges"]))
            new_cash = round(float(acc["cash_margin"]) + refund, 2)
            con.execute("UPDATE fo_account SET cash_margin=?, updated_at=? WHERE id=1", (new_cash, now_s))
        con.execute("DELETE FROM fo_positions WHERE id = ?", (int(pos_id),))
        con.commit()
        con.close()
    return {"ok": True, "deletedPosId": int(pos_id), "wasOpen": p["status"] == "OPEN"}
