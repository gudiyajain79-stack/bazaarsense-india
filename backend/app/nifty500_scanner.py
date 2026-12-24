from __future__ import annotations

import gzip
import json
import math
import os
import threading
import time
from datetime import datetime
from typing import Dict, List, Optional, Tuple

import numpy as np

from .india_data import IST, calculate_indian_charges, get_india_market_status
from .market_service import fetch_closes_batch, fetch_india_vix
from .universe_service import get_nifty500_source, load_nifty500_universe

SNAPSHOT_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "nifty500_snapshot.json.gz")
SNAPSHOT_TTL_OPEN_SECONDS = 60     # Rescan all 500 stocks every 60s during live NSE trading hours
SNAPSHOT_TTL_CLOSED_SECONDS = 900  # 15 minutes when market is closed
SNAPSHOT_TTL_SECONDS = SNAPSHOT_TTL_OPEN_SECONDS

_SCAN_LOCK = threading.Lock()
_RUN_LOCK = threading.Lock()
_MEMORY_CACHE: Optional[tuple] = None
_PREV_PRICES: Dict[str, float] = {}
_LAST_CHANGE_AT: Optional[str] = None
_LAST_CHANGE_EPOCH: float = 0.0
_SCAN_SEQ: int = 0


def _effective_snapshot_ttl() -> Tuple[int, bool]:
    try:
        is_open = bool(get_india_market_status().get("is_open"))
    except Exception:
        is_open = False
    return (SNAPSHOT_TTL_OPEN_SECONDS if is_open else SNAPSHOT_TTL_CLOSED_SECONDS), is_open


def get_scan_meta() -> dict:
    with _SCAN_LOCK:
        cached = _MEMORY_CACHE[1] if _MEMORY_CACHE else None
        if not cached:
            return {"scanSeq": _SCAN_SEQ, "updatedAtShort": None, "updatedAtEpoch": 0.0, "latestPriceTimeIst": None, "pricesChangedCount": 0}
        return {
            "scanSeq": cached.get("scanSeq", _SCAN_SEQ),
            "updatedAtShort": cached.get("updatedAtShort"),
            "updatedAtEpoch": cached.get("updatedAtEpoch", 0.0),
            "latestPriceTimeIst": cached.get("latestPriceTimeIst"),
            "pricesChangedCount": cached.get("pricesChangedCount", 0),
        }


def _safe(v: float, default: float = 0.0, ndigits: int = 2) -> float:
    try:
        f = float(v)
        if math.isnan(f) or math.isinf(f):
            return default
        return round(f, ndigits)
    except Exception:
        return default


def _ema(arr: np.ndarray, span: int) -> np.ndarray:
    alpha = 2.0 / (span + 1.0)
    out = np.empty_like(arr, dtype=float)
    out[0] = arr[0]
    for i in range(1, len(arr)):
        out[i] = alpha * arr[i] + (1.0 - alpha) * out[i - 1]
    return out


def _wilder_rsi(arr: np.ndarray, period: int = 14) -> float:
    if len(arr) < period + 2:
        return 50.0
    deltas = np.diff(arr)
    gains = np.where(deltas > 0, deltas, 0.0)
    losses = np.where(deltas < 0, -deltas, 0.0)
    avg_g = float(gains[:period].mean())
    avg_l = float(losses[:period].mean())
    for i in range(period, len(gains)):
        avg_g = (avg_g * (period - 1) + float(gains[i])) / period
        avg_l = (avg_l * (period - 1) + float(losses[i])) / period
    if avg_l < 1e-10:
        return 100.0 if avg_g > 0 else 50.0
    rs = avg_g / avg_l
    return 100.0 - (100.0 / (1.0 + rs))


def _trend_strength_adx_proxy(arr: np.ndarray, period: int = 14) -> float:
    """Directional trend strength proxy in [10, 55] from close-only series (fast for 500 stocks)."""
    n = min(len(arr), 45)
    if n < period + 3:
        return 18.0
    sub = arr[-n:]
    diffs = np.diff(sub)
    abs_sum = float(np.abs(diffs[-period:]).sum())
    if abs_sum < 1e-9:
        return 12.0
    net_move = abs(float(sub[-1] - sub[-period - 1]))
    er = net_move / abs_sum  # Kaufman Efficiency Ratio [0..1]
    # Map ER smoothly to ADX-like range (10..55)
    return 10.0 + er * 45.0


def _classify_market_trend(nifty_metrics: dict, breadth: dict, vix: float) -> dict:
    """Classify the exact current Indian market trend and compute adaptive weights for suggestions."""
    p = nifty_metrics.get("price", 0.0)
    s20 = nifty_metrics.get("sma20", p)
    s50 = nifty_metrics.get("sma50", p)
    s200 = nifty_metrics.get("sma200", p)
    r5 = nifty_metrics.get("ret5dPct", 0.0)
    r20 = nifty_metrics.get("ret20dPct", 0.0)
    r63 = nifty_metrics.get("ret63dPct", 0.0)

    pct20 = breadth.get("pctAboveSma20", 50.0)
    pct50 = breadth.get("pctAboveSma50", 50.0)
    pct200 = breadth.get("pctAboveSma200", 50.0)
    ad = breadth.get("adRatio", 1.0)

    # Composite market score [-100, +100]
    score = 0.0
    if p > 0:
        score += 14.0 if p > s20 else -14.0
        score += 16.0 if p > s50 else -16.0
        score += 16.0 if p > s200 else -16.0
    score += max(-15.0, min(15.0, r20 * 2.2))
    score += max(-10.0, min(10.0, r63 * 0.9))
    score += max(-16.0, min(16.0, (pct50 - 50.0) * 0.65))
    score += max(-10.0, min(10.0, (pct200 - 50.0) * 0.35))
    if vix >= 22:
        score -= 10.0
    elif vix <= 14.5:
        score += 4.0
    score = _safe(max(-100.0, min(100.0, score)), 0.0, 1)

    if score >= 45 and pct50 >= 60 and vix < 18:
        regime_id = "STRONG_BULL"
        label = "STRONG BULLISH TREND"
        color = "bull"
        posture = "Deploy aggressively on breakouts & relative-strength leaders (80–100% equity posture)."
        guidance = "Broad participation across Nifty 500. Favor Momentum Breakouts, Mid/Small Cap leaders, and trend-following Swing longs."
        weights = {"momentum": 0.38, "trend": 0.28, "pullback": 0.14, "quality": 0.12, "defensive": 0.08}
        favored = ["Momentum", "Mid Cap", "Small Cap", "Swing (5–15D)"]
    elif score >= 15:
        regime_id = "BULLISH"
        label = "BULLISH UPTREND"
        color = "bull"
        posture = "Stay invested with trailing stops; buy pullbacks in leading sectors (65–85% equity posture)."
        guidance = "Positive trend with healthy breadth. Favor Swing continuations, Large/Mid Cap leaders, and high-RS Pullbacks."
        weights = {"momentum": 0.30, "trend": 0.28, "pullback": 0.22, "quality": 0.12, "defensive": 0.08}
        favored = ["Large Cap", "Swing (5–15D)", "Momentum", "Buy the Dip"]
    elif score > -15:
        regime_id = "CONSOLIDATING"
        label = "SELECTIVE / CONSOLIDATING"
        color = "wait"
        posture = "Be selective & size smaller; prefer dip-buys near support over breakout chasing (45–65% equity posture)."
        guidance = "Mixed Nifty 500 breadth — stock-picking matters most. Favor Pullbacks in >SMA200 uptrends, Quality Large Caps, and Sector Leaders."
        weights = {"momentum": 0.18, "trend": 0.22, "pullback": 0.30, "quality": 0.18, "defensive": 0.12}
        favored = ["Buy the Dip", "Large Cap", "Long-Term Core", "By Sector"]
    elif score > -45:
        regime_id = "RISK_OFF"
        label = "RISK-OFF / CORRECTION"
        color = "bear"
        posture = "Defensive tilt & strict stop-losses; stagger buys only in strong >SMA200 names (25–45% equity posture)."
        guidance = "Weak market breadth (<40–45% above SMA50). Favor Defensive/Low-Vol leaders, Large Cap core, oversold dip setups, and Intraday Shorts."
        weights = {"momentum": 0.10, "trend": 0.18, "pullback": 0.24, "quality": 0.22, "defensive": 0.26}
        favored = ["Defensive", "Large Cap", "Long-Term Core", "Intraday (MIS)"]
    else:
        regime_id = "BEARISH"
        label = "BEARISH / HIGH VOLATILITY"
        color = "bear"
        posture = "Capital preservation first; keep high cash buffer & avoid falling knives (10–30% equity posture)."
        guidance = "Broad sell-off across Nifty 500. Prioritize Defensive low-beta stocks, Intraday Short setups, and patient accumulation only at major support."
        weights = {"momentum": 0.05, "trend": 0.15, "pullback": 0.18, "quality": 0.22, "defensive": 0.40}
        favored = ["Defensive", "Intraday (MIS)", "Long-Term Core"]

    return {
        "id": regime_id,
        "label": label,
        "color": color,
        "score": score,
        "indiaVix": _safe(vix, 14.0, 2),
        "niftyPrice": _safe(p, 0.0, 2),
        "nifty1dPct": _safe(nifty_metrics.get("dayChangePct", 0.0), 0.0, 2),
        "nifty5dPct": _safe(r5, 0.0, 2),
        "nifty20dPct": _safe(r20, 0.0, 2),
        "nifty63dPct": _safe(r63, 0.0, 2),
        "niftyVsSma20": "ABOVE" if p >= s20 else "BELOW",
        "niftyVsSma50": "ABOVE" if p >= s50 else "BELOW",
        "niftyVsSma200": "ABOVE" if p >= s200 else "BELOW",
        "posture": posture,
        "guidance": guidance,
        "weights": weights,
        "favoredCategories": favored,
        "breadthPctAbove20": pct20,
        "breadthPctAbove50": pct50,
        "breadthPctAbove200": pct200,
        "adRatio": ad,
    }


def _compute_breadth(items: List[dict]) -> dict:
    total = len(items)
    if total == 0:
        return {
            "universeSize": 0, "advancing": 0, "declining": 0, "unchanged": 0, "adRatio": 1.0,
            "pctAboveSma20": 0.0, "pctAboveSma50": 0.0, "pctAboveSma200": 0.0,
            "pctNear52wHigh": 0.0, "pctOversoldRsi": 0.0, "pctOverboughtRsi": 0.0,
            "avgRet1d": 0.0, "avgRet5d": 0.0, "avgRet20d": 0.0, "avgRet63d": 0.0,
            "regime": "NO DATA",
        }
    adv = sum(1 for x in items if x["changePct"] > 0.08)
    dec = sum(1 for x in items if x["changePct"] < -0.08)
    unch = total - adv - dec
    a20 = sum(1 for x in items if x["currentPrice"] >= x["sma20"])
    a50 = sum(1 for x in items if x["currentPrice"] >= x["sma50"])
    a200 = sum(1 for x in items if x["currentPrice"] >= x["sma200"])
    near_hi = sum(1 for x in items if x["distFrom52wHighPct"] >= -10.0)
    oversold = sum(1 for x in items if x["rsi14"] < 35.0)
    overbought = sum(1 for x in items if x["rsi14"] > 70.0)

    pct20 = _safe(a20 / total * 100.0, 0.0, 1)
    pct50 = _safe(a50 / total * 100.0, 0.0, 1)
    pct200 = _safe(a200 / total * 100.0, 0.0, 1)
    ad_ratio = _safe(adv / max(dec, 1), 1.0, 2)

    if pct50 >= 65 and ad_ratio >= 1.25:
        b_reg = "STRONG RISK-ON"
    elif pct50 >= 50:
        b_reg = "HEALTHY UPTREND"
    elif pct50 >= 35:
        b_reg = "SELECTIVE / CHOPPY"
    elif pct50 >= 20:
        b_reg = "DISTRIBUTION / WEAK"
    else:
        b_reg = "CAPITULATION ZONE"

    return {
        "universeSize": total,
        "advancing": adv,
        "declining": dec,
        "unchanged": unch,
        "adRatio": ad_ratio,
        "pctAboveSma20": pct20,
        "pctAboveSma50": pct50,
        "pctAboveSma200": pct200,
        "pctNear52wHigh": _safe(near_hi / total * 100.0, 0.0, 1),
        "pctOversoldRsi": _safe(oversold / total * 100.0, 0.0, 1),
        "pctOverboughtRsi": _safe(overbought / total * 100.0, 0.0, 1),
        "avgRet1d": _safe(np.mean([x["changePct"] for x in items]), 0.0, 2),
        "avgRet5d": _safe(np.mean([x["ret5dPct"] for x in items]), 0.0, 2),
        "avgRet20d": _safe(np.mean([x["ret20dPct"] for x in items]), 0.0, 2),
        "avgRet63d": _safe(np.mean([x["ret63dPct"] for x in items]), 0.0, 2),
        "regime": b_reg,
    }


def _build_stock_item(meta_info: dict, bdata: dict, nifty_r20: float, nifty_r63: float, vix: float) -> Optional[dict]:
    cs = bdata.get("closes") or []
    if len(cs) < 55:
        return None
    arr = np.array(cs, dtype=float)
    if np.any(arr <= 0) or np.isnan(arr).any():
        arr = arr[~np.isnan(arr) & (arr > 0)]
        if len(arr) < 55:
            return None

    cmp_p = float(bdata.get("price") or arr[-1])
    prev_p = float(bdata.get("prevClose") or (arr[-2] if len(arr) >= 2 else cmp_p))
    if cmp_p <= 0 or prev_p <= 0:
        return None

    day_chg = (cmp_p - prev_p) / prev_p * 100.0
    ret5 = (cmp_p / arr[-6] - 1.0) * 100.0 if len(arr) >= 6 else day_chg
    ret20 = (cmp_p / arr[-21] - 1.0) * 100.0 if len(arr) >= 21 else ret5
    ret63 = (cmp_p / arr[-64] - 1.0) * 100.0 if len(arr) >= 64 else ret20
    ret126 = (cmp_p / arr[-127] - 1.0) * 100.0 if len(arr) >= 127 else ret63
    ret252 = (cmp_p / arr[0] - 1.0) * 100.0

    rs20 = ret20 - nifty_r20
    rs63 = ret63 - nifty_r63

    sma20 = float(arr[-20:].mean())
    sma50 = float(arr[-50:].mean())
    sma100 = float(arr[-min(len(arr), 100):].mean())
    sma200 = float(arr[-min(len(arr), 200):].mean())
    ema9 = float(_ema(arr[-60:], 9)[-1])
    ema21 = float(_ema(arr[-60:], 21)[-1])

    # Wilder RSI 14
    rsi = _wilder_rsi(arr[-60:], 14)

    # MACD (12,26,9) histogram
    tail_m = arr[-min(len(arr), 90):]
    macd_line = _ema(tail_m, 12) - _ema(tail_m, 26)
    macd_sig = _ema(macd_line, 9)
    macd_h = float(macd_line[-1] - macd_sig[-1])
    macd_prev_h = float(macd_line[-2] - macd_sig[-2]) if len(macd_line) >= 2 else macd_h

    # Bollinger %B (20)
    bb_std = float(arr[-20:].std(ddof=0))
    bb_up = sma20 + 2.0 * bb_std
    bb_lo = sma20 - 2.0 * bb_std
    bb_pct_b = (cmp_p - bb_lo) / max(bb_up - bb_lo, 1e-6)

    # Volatility & ATR proxy (calibrated for close-only series)
    rets = np.diff(arr) / np.maximum(arr[:-1], 1e-6)
    daily_abs_20 = np.abs(rets[-20:])
    atr_pct = max(0.6, float(daily_abs_20.mean()) * 100.0 * 1.32)
    atr = cmp_p * (atr_pct / 100.0)
    vol_ann_pct = float(rets[-min(len(rets), 63):].std(ddof=0)) * math.sqrt(252.0) * 100.0

    # Max drawdown over available window (up to 1Y)
    running_max = np.maximum.accumulate(arr)
    dd_arr = (arr / np.maximum(running_max, 1e-6) - 1.0) * 100.0
    max_dd_pct = float(dd_arr.min())

    # 52W High/Low
    hi52 = max(float(arr.max()), float(bdata.get("fiftyTwoWeekHigh") or 0.0), cmp_p)
    lo52 = min(float(arr.min()), float(bdata.get("fiftyTwoWeekLow") or cmp_p), cmp_p)
    if lo52 <= 0:
        lo52 = float(arr.min())
    dist_hi_pct = (cmp_p / max(hi52, 1e-6) - 1.0) * 100.0
    pos_52w_pct = (cmp_p - lo52) / max(hi52 - lo52, 1e-6) * 100.0

    adx_proxy = _trend_strength_adx_proxy(arr)

    # Support / Resistance levels (90-day empirical clusters)
    sr_win = arr[-min(len(arr), 90):]
    sup1 = float(np.percentile(sr_win, 18))
    res1 = float(np.percentile(sr_win, 90))
    if sup1 >= cmp_p * 0.99:
        sup1 = float(np.min(arr[-min(len(arr), 25):]))
    if res1 <= cmp_p * 1.01:
        res1 = max(hi52, cmp_p * 1.06)

    # Raw Technical Pillar Sub-scores [-1, +1]
    t_pts = 0.0
    t_pts += 0.25 if cmp_p > sma20 else -0.25
    t_pts += 0.28 if cmp_p > sma50 else -0.28
    t_pts += 0.25 if cmp_p > sma200 else -0.25
    t_pts += 0.12 if ema9 > ema21 else -0.12
    t_pts += 0.10 if sma50 > sma200 else -0.10
    trend_score = max(-1.0, min(1.0, t_pts))

    m_pts = 0.0
    if 52 <= rsi <= 68:
        m_pts += 0.35
    elif 42 <= rsi < 52:
        m_pts += 0.08
    elif 30 <= rsi < 42:
        m_pts += 0.18 if cmp_p > sma200 else -0.28
    elif rsi < 30:
        m_pts += 0.12 if cmp_p > sma200 * 0.95 else -0.35
    elif rsi > 76:
        m_pts -= 0.30
    else:  # 68..76
        m_pts += 0.12

    if macd_h > 0 and macd_h >= macd_prev_h:
        m_pts += 0.35
    elif macd_h > 0:
        m_pts += 0.12
    elif macd_h < 0 and macd_h > macd_prev_h:
        m_pts -= 0.05
    else:
        m_pts -= 0.32

    m_pts += max(-0.32, min(0.32, rs20 / 12.0))
    mom_raw = max(-1.0, min(1.0, m_pts))

    # Trend Label
    if cmp_p > sma20 > sma50 > sma200 and rs20 >= 0:
        trend_label = "STRONG UPTREND"
    elif cmp_p > sma50 and cmp_p > sma200:
        if rsi < 48 or cmp_p < sma20:
            trend_label = "PULLBACK"
        else:
            trend_label = "UPTREND"
    elif cmp_p < sma50 and cmp_p < sma200:
        trend_label = "DOWNTREND"
    elif cmp_p > sma200:
        trend_label = "PULLBACK"
    else:
        trend_label = "SIDEWAYS"

    # Style-Specific Scores (0..100 scale for crystal clear ranking)
    # 1. Momentum / Breakout score
    rs_bonus = max(0.0, min(30.0, (rs20 * 1.4 + rs63 * 0.55) + 10.0))
    near_hi_bonus = max(0.0, min(25.0, (dist_hi_pct + 22.0) * 1.15))
    ma_stack_pts = (10.0 if cmp_p > sma20 else 0.0) + (10.0 if cmp_p > sma50 else 0.0) + (10.0 if cmp_p > sma200 else 0.0) + (5.0 if sma50 > sma200 else 0.0)
    rsi_mom_pts = 10.0 if 54 <= rsi <= 72 else (5.0 if 48 <= rsi < 54 else (-8.0 if rsi > 78 else 0.0))
    momentum_score = max(0.0, min(100.0, rs_bonus + near_hi_bonus + ma_stack_pts + rsi_mom_pts))

    # 2. Buy-the-Dip / Pullback in Uptrend score
    long_ok = 30.0 if cmp_p > sma200 else (12.0 if cmp_p > sma200 * 0.94 else 0.0)
    dip_rsi = 32.0 if 30 <= rsi <= 46 else (20.0 if 46 < rsi <= 53 else (14.0 if rsi < 30 and cmp_p > sma200 * 0.95 else 0.0))
    near_sup = 20.0 if 0.0 <= (cmp_p / max(sup1, 1e-6) - 1.0) * 100.0 <= 6.5 else (10.0 if cmp_p <= sma20 * 1.005 else 0.0)
    dd_healthy = 12.0 if -22.0 <= dist_hi_pct <= -4.5 else (5.0 if dist_hi_pct < -22.0 and cmp_p > sma200 * 0.96 else 0.0)
    macd_turn = 6.0 if macd_h >= macd_prev_h else 0.0
    pullback_score = max(0.0, min(100.0, long_ok + dip_rsi + near_sup + dd_healthy + macd_turn))

    # 3. Long-Term / Positional Quality Core score
    sharpe_like = (ret252 / max(vol_ann_pct, 8.0))  # simple 1Y return/vol
    lt_pts = 0.0
    lt_pts += max(0.0, min(30.0, 12.0 + sharpe_like * 12.0))
    lt_pts += 22.0 if (cmp_p > sma200 and sma50 > sma200) else (12.0 if cmp_p > sma200 else 0.0)
    lt_pts += max(0.0, min(20.0, (ret126 + 5.0) * 0.55))
    lt_pts += max(0.0, min(18.0, (35.0 + max_dd_pct) * 0.72))  # smaller drawdown -> higher score
    lt_pts += 10.0 if rs63 > 0 else 4.0
    long_term_score = max(0.0, min(100.0, lt_pts))

    # 4. Defensive / Low-Volatility Resilient score
    low_vol_pts = max(0.0, min(40.0, (42.0 - vol_ann_pct) * 1.5))
    low_dd_pts = max(0.0, min(30.0, (32.0 + max_dd_pct) * 1.15))
    trend_res = 20.0 if cmp_p > sma200 else (10.0 if cmp_p > sma50 else 0.0)
    sec_l = (meta_info.get("sector") or "").lower()
    def_sec_bonus = 10.0 if any(k in sec_l for k in ("fast moving", "fmcg", "healthcare", "pharma", "power", "telecom")) else 0.0
    defensive_score = max(0.0, min(100.0, low_vol_pts + low_dd_pts + trend_res + def_sec_bonus))

    # 5. Intraday (MIS) setup score + plan (avoid chasing >12% spikes & avoid shorting hyper-oversold RSI<28)
    vol_fit = 1.0 if 1.25 <= atr_pct <= 4.2 else (0.65 if 0.85 <= atr_pct <= 5.5 else 0.25)
    mom_abs = abs(day_chg) * 0.55 + abs(ret5) * 0.45
    trend_clean = 1.0 if ((cmp_p > sma20 > sma50) or (cmp_p < sma20 < sma50)) else 0.55
    intra_dir = "BUY" if ((day_chg >= 0 and cmp_p >= sma20) or (day_chg > 0.8 and cmp_p >= sma50)) else "SHORT"
    cap_cat = meta_info.get("capCategory", "Small Cap")
    cap_liq_bonus = 8.0 if cap_cat == "Large Cap" else (5.0 if cap_cat == "Mid Cap" else 0.0)
    spike_pen = -20.0 if abs(day_chg) > 10.0 else (-8.0 if abs(day_chg) > 7.0 else 0.0)
    squeeze_pen = -16.0 if (intra_dir == "SHORT" and rsi < 28) else (-12.0 if (intra_dir == "BUY" and rsi > 78) else 0.0)
    align_bonus = 8.0 if ((intra_dir == "BUY" and cmp_p > sma50) or (intra_dir == "SHORT" and cmp_p < sma50)) else 0.0
    intraday_score = _safe(max(0.0, min(100.0, vol_fit * 32.0 + min(mom_abs, 5.5) * 6.0 + trend_clean * 20.0 + cap_liq_bonus + align_bonus + spike_pen + squeeze_pen)), 0.0, 1)
    if intra_dir == "BUY":
        i_sl = round(cmp_p - 0.85 * atr, 2)
        i_t1 = round(cmp_p + 1.55 * atr, 2)
        i_t2 = round(cmp_p + 2.35 * atr, 2)
    else:
        i_sl = round(cmp_p + 0.85 * atr, 2)
        i_t1 = round(cmp_p - 1.55 * atr, 2)
        i_t2 = round(cmp_p - 2.35 * atr, 2)

    # 6. Swing (5-15D) score
    bull_align = (1.0 if cmp_p > sma20 else 0.0) + (1.0 if cmp_p > sma50 else 0.0) + (1.0 if cmp_p > sma200 else 0.0)
    dip_sw = 18.0 if (30 <= rsi <= 45 and cmp_p > sma200 * 0.96) else 0.0
    rsi_sw = 22.0 if (50 <= rsi <= 66) else (12.0 if 44 <= rsi < 50 else 0.0)
    ob_pen = -22.0 if rsi > 73 else 0.0
    swing_score = _safe(max(0.0, min(100.0, bull_align * 18.0 + rsi_sw + dip_sw + min(max(ret20, -6.0), 12.0) * 1.25 + ob_pen + (4.0 if macd_h >= macd_prev_h else 0.0))), 0.0, 1)

    # Placeholder ensemble before market-trend weighting is applied
    base_ens = max(-1.0, min(1.0, 0.50 * trend_score + 0.35 * mom_raw + 0.15 * max(-1.0, min(1.0, (pos_52w_pct - 50.0) / 50.0))))

    # Build initial trade plan (levels: SL < BuyZone < T1 < T2)
    if base_ens >= 0.08:
        anchor_low = max(sup1 * 1.002, min(cmp_p * 0.985, sma20 if sma20 < cmp_p else cmp_p * 0.988))
        buy_lo = round(min(cmp_p * 0.992, anchor_low), 2)
        buy_hi = round(cmp_p * 1.005, 2)
        ideal_buy = round((buy_lo + buy_hi) / 2.0, 2)
        stop_loss = round(max(sup1 * 0.982, ideal_buy - 1.85 * atr), 2)
        if stop_loss >= ideal_buy * 0.982:
            stop_loss = round(ideal_buy - 1.8 * atr, 2)
        risk_u = max(ideal_buy - stop_loss, ideal_buy * 0.015)
        t1 = round(max(res1 if res1 > ideal_buy + 1.3 * risk_u else ideal_buy + 2.0 * risk_u, ideal_buy + 1.8 * risk_u), 2)
        t2 = round(max(t1 + 1.2 * risk_u, ideal_buy + 3.2 * risk_u), 2)
    else:
        dip_anchor = round(min(sup1 * 1.01, cmp_p * 0.955), 2)
        buy_lo = round(dip_anchor * 0.988, 2)
        buy_hi = round(dip_anchor * 1.01, 2)
        ideal_buy = round((buy_lo + buy_hi) / 2.0, 2)
        stop_loss = round(max(0.05, ideal_buy - 1.75 * atr), 2)
        risk_u = max(ideal_buy - stop_loss, ideal_buy * 0.015)
        t1 = round(max(sma50 if sma50 > ideal_buy + 1.4 * risk_u else ideal_buy + 2.0 * risk_u, ideal_buy + 1.8 * risk_u), 2)
        t2 = round(max(res1, ideal_buy + 3.0 * risk_u), 2)

    upside_t1 = _safe((t1 - ideal_buy) / max(ideal_buy, 1e-6) * 100.0, 0.0, 2)
    upside_t2 = _safe((t2 - ideal_buy) / max(ideal_buy, 1e-6) * 100.0, 0.0, 2)
    down_sl = _safe((stop_loss - ideal_buy) / max(ideal_buy, 1e-6) * 100.0, 0.0, 2)
    rr_ratio = _safe(abs(t1 - ideal_buy) / max(abs(ideal_buy - stop_loss), 1e-6), 1.5, 2)

    if buy_lo <= cmp_p <= buy_hi:
        entry_status = "IN BUY ZONE"
    elif cmp_p < buy_lo:
        entry_status = "BELOW ZONE (CONFIRM SUPPORT)"
    else:
        entry_status = "WAIT FOR DIP"

    # Risk-managed position sizing for ₹1L default / 1.5% risk
    capital = 100000.0
    risk_pct = 1.5
    per_share_risk = max(abs(ideal_buy - stop_loss), ideal_buy * 0.01)
    suggested_qty = max(1, min(int((capital * (risk_pct / 100.0)) // per_share_risk), int((capital * 0.25) // max(ideal_buy, 1.0)))) if ideal_buy <= capital else 0
    allocated_inr = round(suggested_qty * ideal_buy, 2)
    charges_buy = calculate_indian_charges(ideal_buy, suggested_qty, "BUY", "CNC", True) if suggested_qty > 0 else {"total_charges": 0.0}

    return {
        "symbol": meta_info["symbol"],
        "short": meta_info["short"],
        "name": meta_info["name"],
        "sector": meta_info.get("sector") or "Diversified",
        "industry": meta_info.get("industry") or meta_info.get("sector") or "Diversified",
        "indexBucket": meta_info.get("indexBucket") or "NIFTY 500",
        "capCategory": cap_cat,
        "exchange": "NSE",
        "currentPrice": _safe(cmp_p, 0.0, 2),
        "priceUpdatedAt": bdata.get("marketTimeIst"),
        "priceUpdatedEpoch": bdata.get("marketTimeEpoch"),
        "priceSource": bdata.get("priceSource") or "NSE/Yahoo",
        "changePct": _safe(day_chg, 0.0, 2),
        "ret5dPct": _safe(ret5, 0.0, 2),
        "ret20dPct": _safe(ret20, 0.0, 2),
        "ret63dPct": _safe(ret63, 0.0, 2),
        "ret126dPct": _safe(ret126, 0.0, 2),
        "ret252dPct": _safe(ret252, 0.0, 2),
        "rs20d": _safe(rs20, 0.0, 2),
        "rs63d": _safe(rs63, 0.0, 2),
        "sma20": _safe(sma20, 0.0, 2),
        "sma50": _safe(sma50, 0.0, 2),
        "sma100": _safe(sma100, 0.0, 2),
        "sma200": _safe(sma200, 0.0, 2),
        "ema9": _safe(ema9, 0.0, 2),
        "ema21": _safe(ema21, 0.0, 2),
        "rsi14": _safe(rsi, 50.0, 1),
        "macdHist": _safe(macd_h, 0.0, 2),
        "macdRising": bool(macd_h >= macd_prev_h),
        "adx14": _safe(adx_proxy, 18.0, 1),
        "bbPctB": _safe(bb_pct_b, 0.5, 2),
        "atrPct": _safe(atr_pct, 1.5, 2),
        "volAnnPct": _safe(vol_ann_pct, 25.0, 1),
        "maxDrawdown1yPct": _safe(max_dd_pct, 0.0, 1),
        "high52w": _safe(hi52, 0.0, 2),
        "low52w": _safe(lo52, 0.0, 2),
        "distFrom52wHighPct": _safe(dist_hi_pct, 0.0, 1),
        "pos52wPct": _safe(pos_52w_pct, 50.0, 1),
        "trendLabel": trend_label,
        "nearestSupport": _safe(sup1, 0.0, 2),
        "nearestResistance": _safe(res1, 0.0, 2),
        "ensembleScore": _safe(base_ens, 0.0, 3),
        "confidencePct": _safe(min(94.0, 48.0 + abs(base_ens) * 44.0 + (4.0 if trend_label in {"STRONG UPTREND", "DOWNTREND"} else 0.0)), 50.0, 0),
        "agreementPct": _safe(min(100.0, 50.0 + abs(trend_score + mom_raw) * 25.0), 50.0, 0),
        "regime": trend_label.title(),
        "newsScore": 0.0,
        "newsLabel": "Neutral",
        "topHeadline": None,
        "accuracyPct": None,
        "baselineAccuracyPct": None,
        "expected30dReturnPct": _safe(max(-15.0, min(22.0, rs20 * 0.35 + base_ens * 6.5)), 0.0, 1),
        "probUpPct": _safe(max(20.0, min(84.0, 50.0 + base_ens * 24.0 + (3.0 if cmp_p > sma200 else -3.0))), 50.0, 0),
        "entryStatus": entry_status,
        "idealBuy": ideal_buy,
        "buyZoneLow": buy_lo,
        "buyZoneHigh": buy_hi,
        "stopLoss": stop_loss,
        "target1": t1,
        "target2": t2,
        "upsideT1Pct": upside_t1,
        "upsideT2Pct": upside_t2,
        "riskPct": down_sl,
        "riskReward": rr_ratio,
        "intradayDirection": intra_dir,
        "intradayStopLoss": i_sl,
        "intradayTarget1": i_t1,
        "intradayTarget2": i_t2,
        "intradayRR": _safe(abs(i_t1 - cmp_p) / max(abs(cmp_p - i_sl), 1e-6), 1.8, 2),
        "momentumScore": _safe(momentum_score, 0.0, 1),
        "pullbackScore": _safe(pullback_score, 0.0, 1),
        "swingScore": _safe(swing_score, 0.0, 1),
        "intradayScore": _safe(intraday_score, 0.0, 1),
        "longTermScore": _safe(long_term_score, 0.0, 1),
        "defensiveScore": _safe(defensive_score, 0.0, 1),
        "trendScoreRaw": _safe(trend_score, 0.0, 3),
        "setupType": (
            "Dip-Buy Pullback" if (30 <= rsi <= 46 and cmp_p > sma200 * 0.96)
            else ("52W Breakout Leader" if dist_hi_pct >= -6.0 and rs20 > 2.0 else ("Trend Continuation" if bull_align >= 2 else "Watchlist"))
        ),
        "holdingDays": "5–15 days",
        "positionSizing": {
            "capital": capital,
            "riskPctRule": risk_pct,
            "suggestedQty": suggested_qty,
            "allocatedInr": allocated_inr,
            "allocationPct": _safe((allocated_inr / capital) * 100.0, 0.0, 1),
            "maxLossAtSL": round(suggested_qty * per_share_risk, 2),
            "profitAtT1": round(suggested_qty * (t1 - ideal_buy), 2),
            "profitAtT2": round(suggested_qty * (t2 - ideal_buy), 2),
            "estimatedBuyCharges": charges_buy["total_charges"],
        },
    }


def _apply_market_trend_adaptation(item: dict, trend: dict) -> None:
    """Adapt final verdict, rankScore, reasons & timing playbook to the CURRENT market trend."""
    w = trend["weights"]
    # Convert [0..100] style scores to weighted composite [0..1]
    adaptive = (
        w["momentum"] * (item["momentumScore"] / 100.0)
        + w["trend"] * ((item["trendScoreRaw"] + 1.0) / 2.0)
        + w["pullback"] * (item["pullbackScore"] / 100.0)
        + w["quality"] * (item["longTermScore"] / 100.0)
        + w["defensive"] * (item["defensiveScore"] / 100.0)
    )
    in_zone_bonus = 0.05 if item["entryStatus"] == "IN BUY ZONE" else 0.0
    ob_pen = -0.14 if item["rsi14"] > 74 else 0.0
    news_bonus = item.get("newsScore", 0.0) * 0.08
    rr_bonus = min(item["riskReward"], 3.5) / 3.5 * 0.07
    rank_score = _safe(adaptive * 0.85 + rr_bonus + in_zone_bonus + ob_pen + news_bonus, 0.0, 4)

    # Blend ensembleScore slightly toward market regime reality (tighter in bear markets)
    regime_shift = 0.06 if trend["id"] == "STRONG_BULL" else (-0.08 if trend["id"] == "RISK_OFF" else (-0.14 if trend["id"] == "BEARISH" else 0.0))
    ens = _safe(max(-1.0, min(1.0, item["ensembleScore"] * 0.72 + (adaptive - 0.5) * 0.9 + regime_shift)), 0.0, 3)

    rsi = item["rsi14"]
    cmp_p = item["currentPrice"]
    sma50 = item["sma50"]
    sma200 = item["sma200"]
    res1 = item["nearestResistance"]
    sup1 = item["nearestSupport"]

    # Adaptive BUY threshold (stricter in Risk-Off / Bearish trends!)
    strong_buy_thr = 0.34 if trend["color"] == "bull" else (0.40 if trend["color"] == "wait" else 0.48)
    buy_thr = 0.16 if trend["color"] == "bull" else (0.22 if trend["color"] == "wait" else 0.30)

    if ens >= strong_buy_thr and rsi < 74:
        decision = "STRONG BUY"
        short_answer = "YES"
        action_color = "bull"
    elif ens >= buy_thr and rsi < 72:
        decision = "BUY / ACCUMULATE"
        short_answer = "YES"
        action_color = "bull"
    elif ens >= -0.12 and rsi <= 72:
        if cmp_p > sma50 and rsi >= 46:
            decision = "WAIT — BUY ON DIP"
        else:
            decision = "HOLD / OBSERVE"
        short_answer = "WAIT"
        action_color = "wait"
    else:
        if rsi > 72:
            decision = "WAIT — OVERBOUGHT"
            short_answer = "WAIT"
            action_color = "wait"
        else:
            decision = "NO — AVOID FOR NOW"
            short_answer = "NO"
            action_color = "bear"

    # Plain-English timing & reasons
    buy_lo = item["buyZoneLow"]
    buy_hi = item["buyZoneHigh"]
    sl = item["stopLoss"]
    if short_answer == "YES":
        if item["entryStatus"] == "IN BUY ZONE":
            when_to_buy = f"CMP (₹{cmp_p:,.1f}) is inside the buy zone (₹{buy_lo:,.1f}–₹{buy_hi:,.1f}). Enter in 2 tranches after 09:30 IST holding above ₹{buy_lo:,.1f}."
        else:
            when_to_buy = f"Wait for pullback to ₹{buy_lo:,.1f}–₹{buy_hi:,.1f}, or confirmed breakout close above ₹{res1:,.1f}."
        timing_conditions = [
            f"Market regime is {trend['label']} — keep SL strictly at ₹{sl:,.1f}.",
            f"Preferred window: 09:30–11:00 IST or 14:45–15:20 IST (avoid opening 15-min noise).",
            f"Scale in: 60% in buy zone, 40% on strength above ₹{max(cmp_p, item['sma20']):,.1f}.",
        ]
    elif short_answer == "WAIT":
        when_to_buy = f"Wait for pullback into ₹{buy_lo:,.1f}–₹{buy_hi:,.1f} with reversal candle, or breakout close above ₹{res1:,.1f}."
        timing_conditions = [
            f"Re-check when RSI(14) stabilizes in 38–52 zone (now {rsi:.1f}).",
            f"Look for green close above EMA9/SMA20 near support ₹{sup1:,.1f}.",
        ]
    else:
        when_to_buy = f"Avoid fresh buys ({item['trendLabel']}). Revisit only above SMA50 (₹{sma50:,.1f}) or base near ₹{buy_lo:,.1f}–₹{buy_hi:,.1f}."
        timing_conditions = [
            f"Wait for price to reclaim SMA50 (₹{sma50:,.1f}) with rising MACD.",
            f"Protect capital in top-ranked Nifty 500 leaders matching today's trend.",
        ]

    reasons_for: List[str] = []
    risks_against: List[str] = []
    if item["rs20d"] >= 3.0:
        reasons_for.append(f"Outperforming NIFTY 50 by {item['rs20d']:+.1f}% over 1M (strong relative strength).")
    if cmp_p > sma200:
        reasons_for.append(f"Trading above long-term SMA200 (₹{sma200:,.1f}) — primary uptrend intact.")
    else:
        risks_against.append(f"Below SMA200 (₹{sma200:,.1f}) — macro overhead supply.")
    if item["distFrom52wHighPct"] >= -8.0:
        reasons_for.append(f"Near 52W high ({item['distFrom52wHighPct']:+.1f}%) showing institutional demand.")
    if 30 <= rsi <= 47 and cmp_p > sma200 * 0.96:
        reasons_for.append(f"Healthy dip-buy RSI ({rsi:.1f}) inside larger uptrend.")
    elif rsi > 72:
        risks_against.append(f"Overbought RSI ({rsi:.1f}) — higher pullback risk.")
    if item["macdRising"] and item["macdHist"] >= 0:
        reasons_for.append("MACD momentum turning/staying positive.")
    elif item["macdHist"] < 0 and not item["macdRising"]:
        risks_against.append("Negative & falling MACD momentum.")
    if item["riskReward"] >= 1.8:
        reasons_for.append(f"Attractive Risk:Reward 1:{item['riskReward']:.2f} (T1 {item['upsideT1Pct']:+.1f}% vs SL {item['riskPct']:.1f}%).")
    elif item["riskReward"] < 1.3:
        risks_against.append(f"Tight Risk:Reward (1:{item['riskReward']:.2f}) — wait for a dip.")
    if item["volAnnPct"] > 42:
        risks_against.append(f"Elevated volatility ({item['volAnnPct']:.1f}% annualized) — use smaller size.")

    item.update({
        "ensembleScore": ens,
        "rankScore": rank_score,
        "decision": decision,
        "shortAnswer": short_answer,
        "actionColor": action_color,
        "whenToBuy": when_to_buy,
        "timingConditions": timing_conditions,
        "reasonsFor": reasons_for[:4],
        "risksAgainst": risks_against[:4],
    })


def _compact_for_list(item: dict) -> dict:
    """Keep all rich fields needed by UI cards & tables while staying compact in JSON."""
    return item


def scan_nifty500_all_categories(force_refresh: bool = False) -> dict:
    """
    Scan ALL 500 NIFTY 500 stocks via parallel Yahoo v7 spark (~2-5s live!),
    classify the exact current market trend, and generate trend-adaptive suggestions
    for ALL categories (Large/Mid/Small Cap, Momentum, Pullback, Swing, Intraday,
    Long-Term Core, Defensive, Avoid, and every NSE Sector!).
    """
    global _MEMORY_CACHE, _PREV_PRICES, _LAST_CHANGE_AT, _LAST_CHANGE_EPOCH, _SCAN_SEQ
    now = time.time()
    ttl_sec, is_open = _effective_snapshot_ttl()

    with _SCAN_LOCK:
        if not force_refresh and _MEMORY_CACHE and (now - _MEMORY_CACHE[0]) < ttl_sec:
            return _MEMORY_CACHE[1]

        if not force_refresh and os.path.exists(SNAPSHOT_PATH):
            try:
                with gzip.open(SNAPSHOT_PATH, "rt", encoding="utf-8") as f:
                    saved = json.load(f)
                saved_ts = float(saved.get("ts", 0))
                if saved.get("payload") and (now - saved_ts) < ttl_sec:
                    _MEMORY_CACHE = (saved_ts, saved["payload"])
                    return saved["payload"]
            except Exception:
                pass

    # If a background scan is already running and caller didn't force refresh, return cached immediately
    if not force_refresh and not _RUN_LOCK.acquire(blocking=False):
        with _SCAN_LOCK:
            if _MEMORY_CACHE:
                return _MEMORY_CACHE[1]
        _RUN_LOCK.acquire()
    elif force_refresh:
        _RUN_LOCK.acquire()

    try:
        return _run_nifty500_scan(ttl_sec, is_open)
    finally:
        _RUN_LOCK.release()


def _run_nifty500_scan(ttl_sec: int, is_open: bool) -> dict:
    global _MEMORY_CACHE, _PREV_PRICES, _LAST_CHANGE_AT, _LAST_CHANGE_EPOCH, _SCAN_SEQ
    now = time.time()
    t0 = time.time()
    n500 = load_nifty500_universe(force_refresh=False)
    vix = fetch_india_vix()

    # Fetch benchmark ^NSEI + all 500 stocks in parallel chunks of 20
    all_syms = ["^NSEI"] + [s["symbol"] for s in n500]
    closes_map = fetch_closes_batch(all_syms, range_str="1y", chunk_size=20, max_workers=8)

    # Compute NIFTY 50 benchmark metrics
    n_data = closes_map.get("^NSEI") or {}
    n_cs = np.array(n_data.get("closes") or [], dtype=float)
    nifty_metrics = {"price": 0.0, "dayChangePct": 0.0, "ret5dPct": 0.0, "ret20dPct": 0.0, "ret63dPct": 0.0, "sma20": 0.0, "sma50": 0.0, "sma200": 0.0}
    if len(n_cs) >= 25:
        np_p = float(n_data.get("price") or n_cs[-1])
        np_prev = float(n_data.get("prevClose") or n_cs[-2])
        nifty_metrics = {
            "price": np_p,
            "dayChangePct": (np_p - np_prev) / max(np_prev, 1e-6) * 100.0,
            "ret5dPct": (np_p / n_cs[-6] - 1.0) * 100.0 if len(n_cs) >= 6 else 0.0,
            "ret20dPct": (np_p / n_cs[-21] - 1.0) * 100.0 if len(n_cs) >= 21 else 0.0,
            "ret63dPct": (np_p / n_cs[-64] - 1.0) * 100.0 if len(n_cs) >= 64 else 0.0,
            "sma20": float(n_cs[-20:].mean()),
            "sma50": float(n_cs[-min(len(n_cs), 50):].mean()),
            "sma200": float(n_cs[-min(len(n_cs), 200):].mean()),
        }

    # Build metrics for every Nifty 500 stock
    items: List[dict] = []
    for meta_info in n500:
        bdata = closes_map.get(meta_info["symbol"])
        if not bdata:
            continue
        it = _build_stock_item(meta_info, bdata, nifty_metrics["ret20dPct"], nifty_metrics["ret63dPct"], vix)
        if it:
            items.append(it)

    # Guard: if network completely failed, fall back to stale disk snapshot if available
    if len(items) < 50 and os.path.exists(SNAPSHOT_PATH):
        try:
            with gzip.open(SNAPSHOT_PATH, "rt", encoding="utf-8") as f:
                saved = json.load(f)
            if saved.get("payload"):
                with _SCAN_LOCK:
                    _MEMORY_CACHE = (now, saved["payload"])
                return saved["payload"]
        except Exception:
            pass

    # True NIFTY 500 market breadth
    overall_breadth = _compute_breadth(items)
    market_trend = _classify_market_trend(nifty_metrics, overall_breadth, vix)

    # Adapt every stock's score & verdict to the CURRENT market trend!
    for it in items:
        _apply_market_trend_adaptation(it, market_trend)

    # Cap-wise breadth & rotation (Large Cap / Mid Cap / Small Cap)
    cap_groups = {
        "Large Cap": [x for x in items if x["capCategory"] == "Large Cap"],
        "Mid Cap": [x for x in items if x["capCategory"] == "Mid Cap"],
        "Small Cap": [x for x in items if x["capCategory"] == "Small Cap"],
    }
    cap_breadth: List[dict] = []
    for cap_name, group in cap_groups.items():
        b = _compute_breadth(group)
        top_pick = max(group, key=lambda x: x["rankScore"]) if group else None
        cap_breadth.append({
            "cap": cap_name,
            "indexLabel": "NIFTY 50 + Next 50" if cap_name == "Large Cap" else ("NIFTY MIDCAP 150" if cap_name == "Mid Cap" else "NIFTY SMALLCAP 250"),
            **b,
            "rsVsNifty20d": _safe(b["avgRet20d"] - nifty_metrics["ret20dPct"], 0.0, 2),
            "topPickSymbol": top_pick["symbol"] if top_pick else None,
            "topPickShort": top_pick["short"] if top_pick else None,
        })

    # Sector-wise breadth, RRG rotation & top picks across ALL Nifty 500 industries
    sector_buckets: Dict[str, List[dict]] = {}
    for it in items:
        sector_buckets.setdefault(it["sector"], []).append(it)

    sector_summary: List[dict] = []
    by_sector: Dict[str, List[dict]] = {}
    for sec_name, group in sector_buckets.items():
        b = _compute_breadth(group)
        rs_20 = _safe(b["avgRet20d"] - nifty_metrics["ret20dPct"], 0.0, 2)
        rs_5 = _safe(b["avgRet5d"] - nifty_metrics["ret5dPct"], 0.0, 2)
        if rs_20 >= 0 and rs_5 >= 0:
            quad = "LEADING"
        elif rs_20 < 0 and rs_5 >= 0:
            quad = "IMPROVING"
        elif rs_20 >= 0 and rs_5 < 0:
            quad = "WEAKENING"
        else:
            quad = "LAGGING"

        ranked = sorted(group, key=lambda x: x["rankScore"], reverse=True)
        top_picks_sec = [
            {
                "symbol": x["symbol"], "short": x["short"], "name": x["name"],
                "capCategory": x["capCategory"], "currentPrice": x["currentPrice"],
                "changePct": x["changePct"], "ret20dPct": x["ret20dPct"],
                "rsi14": x["rsi14"], "decision": x["decision"],
                "shortAnswer": x["shortAnswer"], "rankScore": x["rankScore"],
                "idealBuy": x["idealBuy"], "target1": x["target1"], "stopLoss": x["stopLoss"],
                "riskReward": x["riskReward"], "trendLabel": x["trendLabel"],
                "priceUpdatedAt": x.get("priceUpdatedAt"),
            }
            for x in ranked[:4]
        ]
        by_sector[sec_name] = top_picks_sec
        sector_summary.append({
            "sector": sec_name,
            "count": len(group),
            "avgRet1d": b["avgRet1d"],
            "avgRet5d": b["avgRet5d"],
            "avgRet20d": b["avgRet20d"],
            "avgRet63d": b["avgRet63d"],
            "pctAboveSma50": b["pctAboveSma50"],
            "pctAboveSma200": b["pctAboveSma200"],
            "adRatio": b["adRatio"],
            "advancing": b["advancing"],
            "declining": b["declining"],
            "rsVsNifty20d": rs_20,
            "rsMom5d": rs_5,
            "rsRatio": _safe(100.0 + rs_20, 100.0, 2),
            "rsMomentum": _safe(100.0 + rs_5, 100.0, 2),
            "quadrant": quad,
            "topPicks": top_picks_sec,
        })
    sector_summary.sort(key=lambda x: (x["rsVsNifty20d"], x["pctAboveSma50"]), reverse=True)

    # Sort master list by trend-adapted rankScore
    items.sort(key=lambda x: x["rankScore"], reverse=True)

    # Build ALL Category Suggestion Lists (Top 10 each)
    def top_k(lst: List[dict], key_fn, k: int = 10, reverse: bool = True) -> List[dict]:
        return sorted(lst, key=key_fn, reverse=reverse)[:k]

    # Prefer healthy/actionable stocks for buy-side category lists while keeping strong fallbacks
    liquid_large = cap_groups["Large Cap"]
    liquid_mid = cap_groups["Mid Cap"]
    liquid_small = cap_groups["Small Cap"]

    pullback_pool = [x for x in items if x["currentPrice"] >= x["sma200"] * 0.94 and x["rsi14"] <= 56] or items
    momentum_pool = [x for x in items if x["currentPrice"] >= x["sma50"] and x["rsi14"] <= 76] or items
    intra_long_pool = [x for x in items if x["intradayDirection"] == "BUY" and x["changePct"] >= -0.5] or [x for x in items if x["intradayDirection"] == "BUY"] or items
    intra_short_pool = [x for x in items if x["intradayDirection"] == "SHORT" and x["changePct"] <= 0.5] or [x for x in items if x["intradayDirection"] == "SHORT"] or items

    categories = {
        "overall": top_k(items, lambda x: x["rankScore"], 10),
        "largeCap": top_k(liquid_large, lambda x: x["rankScore"], 10),
        "midCap": top_k(liquid_mid, lambda x: x["rankScore"], 10),
        "smallCap": top_k(liquid_small, lambda x: x["rankScore"], 10),
        "momentum": top_k(momentum_pool, lambda x: x["momentumScore"], 10),
        "pullback": top_k(pullback_pool, lambda x: x["pullbackScore"], 10),
        "swing": top_k(items, lambda x: x["swingScore"], 10),
        "intraday": top_k(items, lambda x: x["intradayScore"], 10),
        "intradayLongs": top_k(intra_long_pool, lambda x: x["intradayScore"], 8),
        "intradayShorts": top_k(intra_short_pool, lambda x: x["intradayScore"], 8),
        "longTerm": top_k(items, lambda x: x["longTermScore"], 10),
        "defensive": top_k(items, lambda x: x["defensiveScore"], 10),
        "avoid": top_k(items, lambda x: x["ensembleScore"], 10, reverse=False),
    }

    # Count actionable signals across Nifty 500
    signal_counts = {
        "buy": sum(1 for x in items if x["shortAnswer"] == "YES"),
        "wait": sum(1 for x in items if x["shortAnswer"] == "WAIT"),
        "avoid": sum(1 for x in items if x["shortAnswer"] == "NO"),
    }

    elapsed = round(time.time() - t0, 2)
    done_epoch = time.time()
    done_dt = datetime.now(IST)
    updated_at_full = done_dt.strftime("%d %b %Y, %H:%M:%S IST")
    updated_at_short = done_dt.strftime("%H:%M:%S IST")

    # Compute how many NIFTY 500 stocks actually moved since the previous scan
    prices_changed = 0
    latest_px_epoch = 0
    latest_px_ist = None
    cur_prices: Dict[str, float] = {}
    for x in items:
        sym = x["symbol"]
        px = float(x.get("currentPrice") or 0.0)
        if px > 0:
            cur_prices[sym] = px
            prev_px = _PREV_PRICES.get(sym)
            if prev_px is not None and abs(px - prev_px) > 1e-6:
                prices_changed += 1
        ep = x.get("priceUpdatedEpoch")
        if ep and int(ep) > latest_px_epoch:
            latest_px_epoch = int(ep)
            latest_px_ist = x.get("priceUpdatedAt")

    with _SCAN_LOCK:
        is_first_scan = not _PREV_PRICES
        _PREV_PRICES = cur_prices
        _SCAN_SEQ += 1
        cur_seq = _SCAN_SEQ
        if prices_changed > 0 or is_first_scan or not _LAST_CHANGE_AT:
            _LAST_CHANGE_AT = updated_at_short
            _LAST_CHANGE_EPOCH = done_epoch
        last_chg_at = _LAST_CHANGE_AT
        last_chg_epoch = _LAST_CHANGE_EPOCH

    payload = {
        "updatedAt": updated_at_full,
        "updatedAtShort": updated_at_short,
        "updatedAtEpoch": done_epoch,
        "latestPriceTimeIst": latest_px_ist or updated_at_short,
        "latestPriceTimeEpoch": latest_px_epoch or int(done_epoch),
        "scanSeq": cur_seq,
        "scanIntervalSec": ttl_sec,
        "nextScanEpoch": done_epoch + ttl_sec,
        "marketIsOpen": is_open,
        "pricesChangedCount": prices_changed,
        "lastPriceChangeAt": last_chg_at,
        "lastPriceChangeEpoch": last_chg_epoch,
        "scanDurationSec": elapsed,
        "universeSource": get_nifty500_source(),
        "totalUniverse": len(n500),
        "scannedCount": len(items),
        "indiaVix": _safe(vix, 14.0, 2),
        "signalCounts": signal_counts,
        "marketTrend": market_trend,
        "breadth": overall_breadth,
        "capBreadth": cap_breadth,
        "sectorSummary": sector_summary,
        "categories": categories,
        "bySector": by_sector,
        "allScanned": items,
        "methodology": (
            f"Live scan of {len(items)} NIFTY 500 stocks adapted to current {market_trend['label']} "
            f"(VIX {vix:.1f}, {overall_breadth['pctAboveSma50']}% > SMA50). "
            "Weights shift dynamically across Momentum, Trend, Dip Pullback, Long-Term Quality & Low-Vol Defensive."
        ),
    }

    try:
        os.makedirs(os.path.dirname(SNAPSHOT_PATH), exist_ok=True)
        with gzip.open(SNAPSHOT_PATH, "wt", encoding="utf-8") as f:
            json.dump({"ts": done_epoch, "payload": payload}, f, separators=(",", ":"))
    except Exception:
        pass

    with _SCAN_LOCK:
        _MEMORY_CACHE = (done_epoch, payload)
    return payload
