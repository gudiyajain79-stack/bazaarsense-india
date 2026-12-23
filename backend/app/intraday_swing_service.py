from __future__ import annotations

import math
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from .india_data import IST, get_symbol_meta, normalize_symbol
from .market_service import fetch_chart_df, fetch_closes_batch, fetch_india_vix, fetch_quotes_batch
from .quant_engine import compute_indicators, detect_candlestick_patterns, detect_support_resistance

_FAV_LOCK = threading.Lock()
_FAV_CACHE: tuple = (0.0, None)
FAV_TTL_SECONDS = 300  # 5 min cache


def _to_native(obj):
    if isinstance(obj, np.bool_):
        return bool(obj)
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.floating):
        val = float(obj)
        return None if (math.isnan(val) or math.isinf(val)) else val
    if isinstance(obj, float):
        return None if (math.isnan(obj) or math.isinf(obj)) else obj
    if isinstance(obj, dict):
        return {k: _to_native(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_to_native(v) for v in obj]
    return obj

# High-liquidity Indian intraday & swing universe (tight spreads, high daily volume on NSE)
LIQUID_TRADING_SCRIPS = [
    "RELIANCE.NS", "TCS.NS", "INFY.NS", "HDFCBANK.NS", "ICICIBANK.NS", "SBIN.NS",
    "AXISBANK.NS", "KOTAKBANK.NS", "BAJFINANCE.NS", "LT.NS", "BHARTIARTL.NS",
    "SUNPHARMA.NS", "CIPLA.NS", "ITC.NS", "NESTLEIND.NS", "HINDUNILVR.NS",
    "MARUTI.NS", "M&M.NS", "TATAMOTORS.NS", "TATASTEEL.NS", "HINDALCO.NS",
    "NTPC.NS", "POWERGRID.NS", "ONGC.NS", "TITAN.NS", "TRENT.NS", "BEL.NS", "HAL.NS",
]


def _compute_vwap(df: pd.DataFrame) -> float:
    if df.empty:
        return 0.0
    tp = (df["high"].astype(float) + df["low"].astype(float) + df["close"].astype(float)) / 3.0
    vol = df["volume"].astype(float).replace(0, np.nan).fillna(1.0)
    # Use latest trading day bars for true intraday VWAP
    last_ts = df["ts"].iloc[-1] if "ts" in df.columns else None
    if last_ts is not None:
        last_day = datetime.fromtimestamp(int(last_ts), tz=IST).date()
        mask = [datetime.fromtimestamp(int(t), tz=IST).date() == last_day for t in df["ts"]]
        if any(mask):
            tp = tp[mask]
            vol = vol[mask]
    denom = float(vol.sum())
    return round(float((tp * vol).sum() / denom), 2) if denom > 0 else round(float(df["close"].iloc[-1]), 2)


def _compute_camarilla_pivots(prev_h: float, prev_l: float, prev_c: float) -> dict:
    rng = max(prev_h - prev_l, prev_c * 0.005)
    p = (prev_h + prev_l + prev_c) / 3.0
    return {
        "classic": {
            "R2": round(p + rng, 2),
            "R1": round(2 * p - prev_l, 2),
            "P": round(p, 2),
            "S1": round(2 * p - prev_h, 2),
            "S2": round(p - rng, 2),
        },
        "camarilla": {
            "H4": round(prev_c + rng * 1.1 / 2.0, 2),
            "H3": round(prev_c + rng * 1.1 / 4.0, 2),
            "L3": round(prev_c - rng * 1.1 / 4.0, 2),
            "L4": round(prev_c - rng * 1.1 / 2.0, 2),
        },
    }


def _compute_fibonacci(df: pd.DataFrame, lookback: int = 60) -> List[dict]:
    sub = df.tail(min(len(df), lookback))
    hi = float(sub["high"].astype(float).max())
    lo = float(sub["low"].astype(float).min())
    diff = max(hi - lo, 1e-6)
    levels = [
        ("0.0% (High)", 0.0),
        ("23.6%", 0.236),
        ("38.2%", 0.382),
        ("50.0% (Mid)", 0.500),
        ("61.8% (Golden)", 0.618),
        ("78.6%", 0.786),
        ("100% (Low)", 1.0),
    ]
    return [{"label": lbl, "ratio": r, "price": round(hi - diff * r, 2)} for lbl, r in levels]


def _ta_rating(buy_count: int, sell_count: int, neutral_count: int) -> str:
    net = buy_count - sell_count
    if net >= 4:
        return "STRONG BUY"
    if net >= 2:
        return "BUY"
    if net <= -4:
        return "STRONG SELL"
    if net <= -2:
        return "SELL"
    return "NEUTRAL"


def get_full_technical_analysis(symbol: str, mode: str = "swing") -> dict:
    """
    Complete TradingView-style Technical Analysis for ANY NSE/BSE stock:
      - mode="intraday": 15m bars (VWAP, Opening Range, EMA9/21, Pivot/Camarilla, Intraday SL/Target)
      - mode="swing": 1D bars (SMA10/20/50/100/200, EMA9/21/50, Oscillators, Fibonacci, Swing SL/Target)
    """
    sym = normalize_symbol(symbol)
    mode_l = "intraday" if mode.lower() == "intraday" else "swing"
    if mode_l == "intraday":
        df_raw, meta = fetch_chart_df(sym, range_str="5d", interval="15m", use_cache=True)
        # Also pull daily prev bar for accurate Classic/Camarilla Pivots
        try:
            df_d, _ = fetch_chart_df(sym, range_str="1mo", interval="1d", use_cache=True)
            prev_bar = df_d.iloc[-2] if len(df_d) >= 2 else df_d.iloc[-1]
        except Exception:
            prev_bar = df_raw.iloc[-2] if len(df_raw) >= 2 else df_raw.iloc[-1]
        vwap = _compute_vwap(df_raw)
    else:
        df_raw, meta = fetch_chart_df(sym, range_str="1y", interval="1d", use_cache=True)
        prev_bar = df_raw.iloc[-2] if len(df_raw) >= 2 else df_raw.iloc[-1]
        vwap = None

    df = compute_indicators(df_raw)
    c = df["close"].astype(float)
    last = df.iloc[-1]
    prev = df.iloc[-2] if len(df) >= 2 else last
    cmp_p = float(meta.get("regularMarketPrice") or last["close"])
    atr = max(float(last["atr14"]) if not math.isnan(float(last["atr14"])) else cmp_p * 0.015, cmp_p * 0.004)

    # Moving Averages Table
    ma_specs = [
        ("EMA 9", float(c.ewm(span=9, adjust=False).mean().iloc[-1])),
        ("SMA 10", float(c.rolling(min(10, len(c))).mean().iloc[-1])),
        ("SMA 20", float(c.rolling(min(20, len(c))).mean().iloc[-1])),
        ("EMA 21", float(c.ewm(span=21, adjust=False).mean().iloc[-1])),
        ("SMA 50", float(c.rolling(min(50, len(c))).mean().iloc[-1])),
        ("EMA 50", float(c.ewm(span=50, adjust=False).mean().iloc[-1])),
        ("SMA 100", float(c.rolling(min(100, len(c))).mean().iloc[-1])),
        ("SMA 200", float(c.rolling(min(200, len(c))).mean().iloc[-1])),
    ]
    ma_rows = []
    ma_buy = ma_sell = ma_neu = 0
    for name, val in ma_specs:
        if math.isnan(val):
            sig = "NEUTRAL"
            ma_neu += 1
        elif cmp_p > val * 1.001:
            sig = "BUY"
            ma_buy += 1
        elif cmp_p < val * 0.999:
            sig = "SELL"
            ma_sell += 1
        else:
            sig = "NEUTRAL"
            ma_neu += 1
        ma_rows.append({"name": name, "value": round(val, 2), "signal": sig, "distPct": round((cmp_p - val) / max(val, 1e-6) * 100.0, 2)})

    if vwap is not None:
        vsig = "BUY" if cmp_p > vwap * 1.001 else ("SELL" if cmp_p < vwap * 0.999 else "NEUTRAL")
        if vsig == "BUY": ma_buy += 1
        elif vsig == "SELL": ma_sell += 1
        else: ma_neu += 1
        ma_rows.insert(0, {"name": "VWAP (Intraday)", "value": vwap, "signal": vsig, "distPct": round((cmp_p - vwap) / max(vwap, 1e-6) * 100.0, 2)})

    # Oscillators Table
    rsi = float(last["rsi14"])
    macd_v = float(last["macd"])
    macd_s = float(last["macd_signal"])
    macd_h = float(last["macd_hist"])
    prev_h = float(prev["macd_hist"])
    stoch_k = float(last["stoch_k"]) if not math.isnan(float(last["stoch_k"])) else 50.0
    stoch_d = float(last["stoch_d"]) if not math.isnan(float(last["stoch_d"])) else 50.0
    adx = float(last["adx14"]) if not math.isnan(float(last["adx14"])) else 18.0
    plus_di = float(last["plus_di"]) if not math.isnan(float(last["plus_di"])) else 20.0
    minus_di = float(last["minus_di"]) if not math.isnan(float(last["minus_di"])) else 20.0
    pct_b = float(last["bb_pct_b"]) if not math.isnan(float(last["bb_pct_b"])) else 0.5
    vol_ratio = float(last["vol_ratio"]) if not math.isnan(float(last["vol_ratio"])) else 1.0

    osc_rows = [
        {"name": "RSI (14)", "value": round(rsi, 1), "signal": "BUY" if (50 < rsi < 70 or rsi < 30) else ("SELL" if (rsi > 72 or 30 <= rsi < 45) else "NEUTRAL")},
        {"name": "MACD (12,26,9)", "value": round(macd_h, 2), "signal": "BUY" if (macd_v > macd_s and macd_h >= prev_h) else ("SELL" if (macd_v < macd_s and macd_h <= prev_h) else "NEUTRAL")},
        {"name": "Stochastic (14,3)", "value": round(stoch_k, 1), "signal": "BUY" if (stoch_k < 25 and stoch_k > stoch_d) else ("SELL" if (stoch_k > 75 and stoch_k < stoch_d) else "NEUTRAL")},
        {"name": "ADX / DI Trend", "value": round(adx, 1), "signal": "BUY" if (adx >= 22 and plus_di > minus_di) else ("SELL" if (adx >= 22 and minus_di > plus_di) else "NEUTRAL")},
        {"name": "Bollinger %B", "value": round(pct_b, 2), "signal": "BUY" if pct_b < 0.2 else ("SELL" if pct_b > 0.85 else "NEUTRAL")},
        {"name": "Volume Ratio (20)", "value": round(vol_ratio, 2), "signal": "BUY" if (vol_ratio > 1.25 and cmp_p >= float(prev["close"])) else ("SELL" if (vol_ratio > 1.25 and cmp_p < float(prev["close"])) else "NEUTRAL")},
    ]
    osc_buy = sum(1 for r in osc_rows if r["signal"] == "BUY")
    osc_sell = sum(1 for r in osc_rows if r["signal"] == "SELL")
    osc_neu = sum(1 for r in osc_rows if r["signal"] == "NEUTRAL")

    tot_buy = ma_buy + osc_buy
    tot_sell = ma_sell + osc_sell
    tot_neu = ma_neu + osc_neu
    overall = _ta_rating(tot_buy, tot_sell, tot_neu)

    pivots = _compute_camarilla_pivots(float(prev_bar["high"]), float(prev_bar["low"]), float(prev_bar["close"]))
    fibs = _compute_fibonacci(df_raw, lookback=40 if mode_l == "intraday" else 90)
    sr = detect_support_resistance(df_raw)
    patterns = detect_candlestick_patterns(df_raw, lookback=25)

    # Opening Range (Intraday)
    orb = None
    if mode_l == "intraday" and "ts" in df_raw.columns and len(df_raw) >= 2:
        last_day = datetime.fromtimestamp(int(df_raw["ts"].iloc[-1]), tz=IST).date()
        today_bars = [df_raw.iloc[i] for i in range(len(df_raw)) if datetime.fromtimestamp(int(df_raw["ts"].iloc[i]), tz=IST).date() == last_day]
        if len(today_bars) >= 2:
            orb_hi = round(max(float(b["high"]) for b in today_bars[:2]), 2)
            orb_lo = round(min(float(b["low"]) for b in today_bars[:2]), 2)
            status = "BULLISH BREAKOUT" if cmp_p > orb_hi else ("BEARISH BREAKDOWN" if cmp_p < orb_lo else "INSIDE RANGE")
            orb = {"high": orb_hi, "low": orb_lo, "status": status}

    # Exact Actionable Trade Plan tailored to Intraday vs Swing
    direction = "LONG" if tot_buy >= tot_sell else "SHORT"
    sl_mult = 1.4 if mode_l == "intraday" else 1.85
    t1_mult = 2.1 if mode_l == "intraday" else 2.8
    t2_mult = 3.2 if mode_l == "intraday" else 4.2
    if direction == "LONG":
        sl = round(cmp_p - sl_mult * atr, 2)
        t1 = round(cmp_p + t1_mult * atr, 2)
        t2 = round(cmp_p + t2_mult * atr, 2)
    else:
        sl = round(cmp_p + sl_mult * atr, 2)
        t1 = round(cmp_p - t1_mult * atr, 2)
        t2 = round(cmp_p - t2_mult * atr, 2)
    rr = round(abs(t1 - cmp_p) / max(abs(cmp_p - sl), 1e-6), 2)

    info = get_symbol_meta(sym)
    return _to_native({
        "symbol": sym,
        "short": info["short"],
        "name": meta.get("shortName") or info["name"],
        "sector": info["sector"],
        "mode": mode_l,
        "timeframe": "15m" if mode_l == "intraday" else "1D",
        "currentPrice": round(cmp_p, 2),
        "atr": round(atr, 2),
        "atrPct": round(atr / max(cmp_p, 1e-6) * 100.0, 2),
        "vwap": vwap,
        "openingRange": orb,
        "summary": {
            "overall": overall,
            "overallCounts": {"buy": tot_buy, "neutral": tot_neu, "sell": tot_sell},
            "movingAverages": {"rating": _ta_rating(ma_buy, ma_sell, ma_neu), "buy": ma_buy, "neutral": ma_neu, "sell": ma_sell},
            "oscillators": {"rating": _ta_rating(osc_buy, osc_sell, osc_neu), "buy": osc_buy, "neutral": osc_neu, "sell": osc_sell},
        },
        "tradePlan": {
            "direction": direction,
            "product": "MIS (Intraday — square off by 15:15 IST)" if mode_l == "intraday" else "CNC (Swing — hold 3–15 sessions)",
            "entry": round(cmp_p, 2),
            "stopLoss": sl,
            "target1": t1,
            "target2": t2,
            "riskReward": rr,
            "riskPct": round(abs(cmp_p - sl) / max(cmp_p, 1e-6) * 100.0, 2),
            "rewardPct": round(abs(t1 - cmp_p) / max(cmp_p, 1e-6) * 100.0, 2),
        },
        "movingAverages": ma_rows,
        "oscillators": osc_rows,
        "pivots": pivots,
        "fibonacci": fibs,
        "supportResistance": sr,
        "patterns": patterns[-6:],
        "updatedAt": datetime.now(IST).strftime("%d %b %Y, %H:%M:%S IST"),
    })


def get_favorable_scripts(refresh: bool = False) -> dict:
    """
    Fast batch scanner returning:
      - Most Favorable Intraday Scrip (#1) + Top 5 Intraday Long & Short picks
      - Most Favorable Swing Scrip (#1) + Top 5 Swing picks
    Uses v7/spark batch (2 HTTP calls!) + 15m chart scan on top finalists.
    """
    global _FAV_CACHE
    now = time.time()
    with _FAV_LOCK:
        if not refresh and _FAV_CACHE[1] is not None and (now - _FAV_CACHE[0]) < FAV_TTL_SECONDS:
            return _FAV_CACHE[1]

    vix = fetch_india_vix()
    qmap = fetch_quotes_batch(LIQUID_TRADING_SCRIPS)
    closes_map = fetch_closes_batch(LIQUID_TRADING_SCRIPS, range_str="1y")

    intraday_cands: List[dict] = []
    swing_cands: List[dict] = []

    for sym, bdata in closes_map.items():
        cs = bdata.get("closes") or []
        if len(cs) < 55:
            continue
        arr = np.array(cs, dtype=float)
        cmp_p = float(bdata["price"])
        prev_p = float(bdata["prevClose"])
        day_chg = (cmp_p - prev_p) / max(prev_p, 1e-6) * 100.0
        sma20 = float(arr[-20:].mean())
        sma50 = float(arr[-50:].mean())
        sma200 = float(arr[-min(len(arr), 200):].mean())
        ret5 = (cmp_p / arr[-6] - 1.0) * 100.0
        ret20 = (cmp_p / arr[-21] - 1.0) * 100.0

        # Real daily volatility (ATR proxy)
        daily_abs = np.abs(np.diff(arr[-21:]) / np.maximum(arr[-21:-1], 1e-6))
        atr_pct = float(daily_abs.mean()) * 100.0 * 1.25
        atr = cmp_p * (atr_pct / 100.0)

        # RSI 14
        diffs = np.diff(arr[-35:])
        g = np.where(diffs > 0, diffs, 0.0)[-14:].mean()
        l = np.where(diffs < 0, -diffs, 0.0)[-14:].mean()
        rsi = 100.0 if l < 1e-9 else (100.0 - 100.0 / (1.0 + g / l))

        info = get_symbol_meta(sym)

        # --- Intraday Favorability Score (high liquidity + clean ATR volatility 1.2–3.5% + directional momentum) ---
        vol_fit = 1.0 if 1.2 <= atr_pct <= 3.6 else (0.6 if atr_pct >= 0.8 else 0.3)
        mom_abs = abs(day_chg) * 0.65 + abs(ret5) * 0.35
        trend_clean = 1.0 if ((cmp_p > sma20 > sma50) or (cmp_p < sma20 < sma50)) else 0.55
        intra_score = round((vol_fit * 35.0 + min(mom_abs, 5.0) * 8.0 + trend_clean * 25.0), 1)
        intra_dir = "BUY" if (day_chg >= 0 and cmp_p >= sma20) or (day_chg > 0.6) else "SHORT"
        sl_i = round(cmp_p - 0.85 * atr if intra_dir == "BUY" else cmp_p + 0.85 * atr, 2)
        t1_i = round(cmp_p + 1.55 * atr if intra_dir == "BUY" else cmp_p - 1.55 * atr, 2)
        t2_i = round(cmp_p + 2.35 * atr if intra_dir == "BUY" else cmp_p - 2.35 * atr, 2)

        intraday_cands.append({
            "symbol": sym,
            "short": info["short"],
            "name": info["name"],
            "sector": info["sector"],
            "currentPrice": round(cmp_p, 2),
            "dayChangePct": round(day_chg, 2),
            "ret5dPct": round(ret5, 2),
            "atrPct": round(atr_pct, 2),
            "rsi14": round(rsi, 1),
            "direction": intra_dir,
            "score": intra_score,
            "entry": round(cmp_p, 2),
            "stopLoss": sl_i,
            "target1": t1_i,
            "target2": t2_i,
            "riskReward": round(abs(t1_i - cmp_p) / max(abs(cmp_p - sl_i), 1e-6), 2),
            "reason": f"{'Strong intraday upside' if intra_dir == 'BUY' else 'Bearish momentum short'} · ATR {atr_pct:.2f}% · {('Price > SMA20/50' if cmp_p > sma20 > sma50 else 'Price < SMA20/50' if cmp_p < sma20 < sma50 else 'Active swing range')} · Square off by 15:15 IST",
        })

        # --- Swing Trade Favorability Score (clean trend OR oversold bounce near support, strong R:R, controlled vol) ---
        bull_align = (1.0 if cmp_p > sma20 else 0.0) + (1.0 if cmp_p > sma50 else 0.0) + (1.0 if cmp_p > sma200 else 0.0)
        dip_setup = 18.0 if (30 <= rsi <= 44 and cmp_p > sma200 * 0.96) else 0.0
        rsi_sweet = 22.0 if (50 <= rsi <= 66) else (12.0 if 44 <= rsi < 50 else 0.0)
        overbought_pen = -25.0 if rsi > 72 else 0.0
        swing_score = round(max(0.0, bull_align * 18.0 + rsi_sweet + dip_setup + min(max(ret20, -5), 10) * 1.4 + overbought_pen), 1)
        sup = round(float(np.percentile(arr[-75:], 18)), 2)
        res = round(float(np.percentile(arr[-75:], 90)), 2)
        buy_lo = round(min(cmp_p * 0.985, max(sup, sma20 if sma20 < cmp_p else cmp_p * 0.98)), 2)
        sl_s = round(max(sup * 0.98, cmp_p - 1.9 * atr), 2)
        t1_s = round(max(res if res > cmp_p + 1.8 * atr else cmp_p + 2.8 * atr, cmp_p + 2.2 * atr), 2)
        t2_s = round(t1_s + 1.4 * atr, 2)

        swing_cands.append({
            "symbol": sym,
            "short": info["short"],
            "name": info["name"],
            "sector": info["sector"],
            "currentPrice": round(cmp_p, 2),
            "dayChangePct": round(day_chg, 2),
            "ret20dPct": round(ret20, 2),
            "atrPct": round(atr_pct, 2),
            "rsi14": round(rsi, 1),
            "setupType": "Dip-Buy Pullback" if dip_setup > 0 else ("Trend Continuation" if bull_align >= 2 else "Watchlist"),
            "holdingDays": "5–15 days",
            "score": swing_score,
            "buyZoneLow": buy_lo,
            "buyZoneHigh": round(cmp_p * 1.006, 2),
            "entry": round(cmp_p, 2),
            "stopLoss": sl_s,
            "target1": t1_s,
            "target2": t2_s,
            "riskReward": round(abs(t1_s - cmp_p) / max(abs(cmp_p - sl_s), 1e-6), 2),
            "upsidePct": round((t1_s - cmp_p) / max(cmp_p, 1e-6) * 100.0, 1),
            "reason": f"{'Uptrend above SMA20/50/200' if bull_align == 3 else 'Supported trend setup'} · RSI {rsi:.1f} · 20D {ret20:+.1f}% · Est. upside {(t1_s - cmp_p) / cmp_p * 100:+.1f}%",
        })

    intraday_cands.sort(key=lambda x: x["score"], reverse=True)
    swing_cands.sort(key=lambda x: x["score"], reverse=True)

    payload = _to_native({
        "updatedAt": datetime.now(IST).strftime("%d %b %Y, %H:%M:%S IST"),
        "indiaVix": round(vix, 2),
        "scannedCount": len(closes_map),
        "topIntraday": intraday_cands[0] if intraday_cands else None,
        "intradayPicks": intraday_cands[:6],
        "topSwing": swing_cands[0] if swing_cands else None,
        "swingPicks": swing_cands[:6],
        "intradayShorts": [x for x in intraday_cands if x["direction"] == "SHORT"][:4],
    })

    with _FAV_LOCK:
        _FAV_CACHE = (now, payload)
    return payload
