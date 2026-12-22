from __future__ import annotations

import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from typing import Dict, List, Optional

from .india_data import IST, NSE_UNIVERSE, calculate_indian_charges, get_symbol_meta, normalize_symbol
from .market_service import fetch_chart_df, fetch_india_vix, fetch_quotes_batch
from .news_service import fetch_news
from .quant_engine import analyze_stock
from .universe_service import lookup_stock_in_universe

SCREENER_CACHE_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "screener_cache.json")
SCREENER_TTL_SECONDS = 1800  # 30 min cache for blazing fast repeat loads & low RAM
_CACHE_LOCK = threading.Lock()
_SCREENER_CACHE: Optional[tuple] = None

# 28 high-liquidity Indian stocks spanning all major NSE sectors
LIQUID_SCAN_SYMBOLS = [
    "TCS.NS", "INFY.NS", "HCLTECH.NS", "WIPRO.NS",
    "ICICIBANK.NS", "HDFCBANK.NS", "SBIN.NS", "AXISBANK.NS", "KOTAKBANK.NS", "BAJFINANCE.NS",
    "RELIANCE.NS", "ONGC.NS", "NTPC.NS", "POWERGRID.NS",
    "NESTLEIND.NS", "ITC.NS", "HINDUNILVR.NS", "BRITANNIA.NS",
    "SUNPHARMA.NS", "CIPLA.NS", "DRREDDY.NS",
    "LT.NS", "BHARTIARTL.NS", "MARUTI.NS", "M&M.NS",
    "TATASTEEL.NS", "TITAN.NS", "BEL.NS",
]


def _build_trade_levels_and_timing(analysis: dict, capital: float = 100000.0, risk_pct: float = 1.5) -> dict:
    cmp_price = float(analysis["currentPrice"])
    snap = analysis["snapshot"]
    sr = analysis["supportResistance"]
    ens = analysis["ensemble"]
    regime = analysis["regime"]
    atr = max(float(snap["atr14"]), cmp_price * 0.012)
    rsi = float(snap["rsi14"])
    sma20 = float(snap["sma20"])
    sma50 = float(snap["sma50"])
    sma200 = float(snap["sma200"])
    sup1 = float(sr["nearestSupport"])
    res1 = float(sr["nearestResistance"])
    score = float(ens["score"])
    bias = ens["bias"]

    # Determine clear BUY / WAIT / AVOID decision
    if score >= 0.34 and rsi < 74:
        decision = "STRONG BUY"
        short_answer = "YES"
        action_color = "bull"
    elif score >= 0.14 and rsi < 72:
        decision = "BUY / ACCUMULATE"
        short_answer = "YES"
        action_color = "bull"
    elif score >= -0.14 and rsi <= 70:
        if cmp_price > sma50 and rsi >= 48:
            decision = "WAIT — BUY ON DIP"
            short_answer = "WAIT"
            action_color = "wait"
        else:
            decision = "HOLD / OBSERVE"
            short_answer = "WAIT"
            action_color = "wait"
    else:
        if rsi > 72:
            decision = "NO — OVERBOUGHT (WAIT DIP)"
            short_answer = "WAIT"
            action_color = "wait"
        else:
            decision = "NO — AVOID FOR NOW"
            short_answer = "NO"
            action_color = "bear"

    # Ideal Buy Zone, Stop-Loss, Sell Targets (strictly ordered: SL < BuyZone < T1 < T2 for buys)
    if bias == "BULLISH" or short_answer == "YES":
        # Ideal entry near CMP or gentle pullback toward support/SMA20
        anchor_low = max(sup1 * 1.002, min(cmp_price * 0.985, sma20 if sma20 < cmp_price else cmp_price * 0.988))
        buy_zone_low = round(min(cmp_price * 0.992, anchor_low), 2)
        buy_zone_high = round(cmp_price * 1.005, 2)
        ideal_buy = round((buy_zone_low + buy_zone_high) / 2.0, 2)
        stop_loss = round(max(sup1 * 0.985, ideal_buy - 1.85 * atr), 2)
        if stop_loss >= ideal_buy * 0.985:
            stop_loss = round(ideal_buy - 1.8 * atr, 2)
        risk_unit = max(ideal_buy - stop_loss, ideal_buy * 0.015)
        target1 = round(max(res1 if res1 > ideal_buy + 1.2 * risk_unit else ideal_buy + 2.0 * risk_unit, ideal_buy + 1.8 * risk_unit), 2)
        target2 = round(max(target1 + 1.2 * risk_unit, ideal_buy + 3.2 * risk_unit), 2)
    else:
        # Defensive dip-buy plan (where to consider entering ONLY after reversal)
        dip_anchor = round(min(sup1 * 1.01, cmp_price * 0.955), 2)
        buy_zone_low = round(dip_anchor * 0.988, 2)
        buy_zone_high = round(dip_anchor * 1.01, 2)
        ideal_buy = round((buy_zone_low + buy_zone_high) / 2.0, 2)
        stop_loss = round(ideal_buy - 1.75 * atr, 2)
        risk_unit = max(ideal_buy - stop_loss, ideal_buy * 0.015)
        target1 = round(max(sma50 if sma50 > ideal_buy + 1.4 * risk_unit else ideal_buy + 2.0 * risk_unit, ideal_buy + 1.8 * risk_unit), 2)
        target2 = round(max(res1, ideal_buy + 3.0 * risk_unit), 2)

    upside_t1_pct = round((target1 - ideal_buy) / max(ideal_buy, 1e-6) * 100.0, 2)
    upside_t2_pct = round((target2 - ideal_buy) / max(ideal_buy, 1e-6) * 100.0, 2)
    downside_sl_pct = round((stop_loss - ideal_buy) / max(ideal_buy, 1e-6) * 100.0, 2)
    rr_ratio = round(abs(target1 - ideal_buy) / max(abs(ideal_buy - stop_loss), 1e-6), 2)

    # Check where current price sits vs Buy Zone right now
    if buy_zone_low <= cmp_price <= buy_zone_high:
        entry_status = "IN BUY ZONE"
    elif cmp_price < buy_zone_low:
        entry_status = "BELOW ZONE (CONFIRM SUPPORT)"
    else:
        entry_status = "WAIT FOR DIP"

    # Crystal-clear "When to Buy" timing playbook
    timing_conditions: List[str] = []
    if short_answer == "YES":
        if entry_status == "IN BUY ZONE":
            when_to_buy = f"Current price (₹{cmp_price:,.1f}) is inside the buy zone (₹{buy_zone_low:,.1f}–₹{buy_zone_high:,.1f}). Enter in 2 tranches after 09:30 IST once candle holds above ₹{buy_zone_low:,.1f}."
        else:
            when_to_buy = f"Wait for a pullback into ₹{buy_zone_low:,.1f}–₹{buy_zone_high:,.1f}, OR buy a confirmed breakout close above ₹{res1:,.1f} with volume > 1.2x."
        timing_conditions.append(f"Preferred entry window: 09:30–11:00 IST or 14:45–15:20 IST (avoid opening 15-min noise).")
        timing_conditions.append(f"Confirm RSI(14) stays above {max(40, round(rsi - 6))} and price does not close below ₹{stop_loss:,.1f}.")
        timing_conditions.append(f"Scale-in rule: deploy 60% in buy zone, 40% on daily close above ₹{max(cmp_price, sma20):,.1f}.")
    elif short_answer == "WAIT":
        when_to_buy = f"Do not chase at ₹{cmp_price:,.1f}. Wait for pullback to ₹{buy_zone_low:,.1f}–₹{buy_zone_high:,.1f} with bullish candle reversal, OR strong breakout above ₹{res1:,.1f}."
        timing_conditions.append(f"Re-check when RSI(14) cools into 38–52 zone (currently {rsi:.1f}).")
        timing_conditions.append(f"Require daily green close above EMA9/SMA20 or hammer/engulfing candle near ₹{sup1:,.1f}.")
        timing_conditions.append(f"Volume confirmation: >1.2x 20-day average on the entry day.")
    else:
        when_to_buy = f"Avoid fresh buys right now (downtrend/weak confluence). Only revisit if stock stabilizes above ₹{sma50:,.1f} or forms a base near ₹{buy_zone_low:,.1f}–₹{buy_zone_high:,.1f}."
        timing_conditions.append(f"Wait for price to reclaim SMA50 (₹{sma50:,.1f}) with rising MACD histogram.")
        timing_conditions.append(f"Avoid catching falling knives while ADX ({snap['adx14']}) confirms bearish momentum.")
        timing_conditions.append(f"Keep capital protected in stronger setups from Top 5 Picks.")

    # Risk-managed position sizing for given capital & risk %
    risk_budget = capital * (risk_pct / 100.0)
    per_share_risk = max(abs(ideal_buy - stop_loss), ideal_buy * 0.01)
    qty_by_risk = int(risk_budget // per_share_risk)
    qty_by_cap = int((capital * 0.25) // max(ideal_buy, 1.0))  # Cap single stock at 25% of portfolio
    suggested_qty = max(1, min(qty_by_risk, qty_by_cap)) if ideal_buy <= capital else 0
    allocated_inr = round(suggested_qty * ideal_buy, 2)
    max_loss_inr = round(suggested_qty * per_share_risk, 2)
    profit_t1_inr = round(suggested_qty * (target1 - ideal_buy), 2)
    profit_t2_inr = round(suggested_qty * (target2 - ideal_buy), 2)
    charges_buy = calculate_indian_charges(ideal_buy, suggested_qty, "BUY", "CNC", True) if suggested_qty > 0 else {"total_charges": 0.0}

    # Plain-English Pros & Cons
    reasons_for: List[str] = []
    risks_against: List[str] = []
    for p in analysis["pillars"]:
        if p["score"] >= 0.20:
            reasons_for.append(f"{p['name']}: {p['detail']}")
        elif p["score"] <= -0.20:
            risks_against.append(f"{p['name']}: {p['detail']}")
    if cmp_price > sma200:
        reasons_for.append(f"Long-term uptrend intact (trading above SMA200 ₹{sma200:,.1f}).")
    else:
        risks_against.append(f"Trading below SMA200 (₹{sma200:,.1f}) — macro overhead supply.")
    if rr_ratio >= 1.8:
        reasons_for.append(f"Attractive Risk:Reward of 1:{rr_ratio:.2f} (T1 upside {upside_t1_pct:+.1f}% vs SL risk {downside_sl_pct:.1f}%).")
    elif rr_ratio < 1.3:
        risks_against.append(f"Tight Risk:Reward (1:{rr_ratio:.2f}) — wait for a better dip entry.")

    return {
        "decision": decision,
        "shortAnswer": short_answer,
        "actionColor": action_color,
        "entryStatus": entry_status,
        "idealBuy": ideal_buy,
        "buyZoneLow": buy_zone_low,
        "buyZoneHigh": buy_zone_high,
        "stopLoss": stop_loss,
        "target1": target1,
        "target2": target2,
        "upsideT1Pct": upside_t1_pct,
        "upsideT2Pct": upside_t2_pct,
        "riskPct": downside_sl_pct,
        "riskReward": rr_ratio,
        "whenToBuy": when_to_buy,
        "timingConditions": timing_conditions,
        "positionSizing": {
            "capital": capital,
            "riskPctRule": risk_pct,
            "suggestedQty": suggested_qty,
            "allocatedInr": allocated_inr,
            "allocationPct": round((allocated_inr / max(capital, 1.0)) * 100.0, 1),
            "maxLossAtSL": max_loss_inr,
            "profitAtT1": profit_t1_inr,
            "profitAtT2": profit_t2_inr,
            "estimatedBuyCharges": charges_buy["total_charges"],
        },
        "reasonsFor": reasons_for[:5],
        "risksAgainst": risks_against[:5],
    }


def _rank_score(item: dict) -> float:
    """Composite ranking score favoring high ensemble conviction, good R:R, accuracy, and positive sentiment."""
    ens = item["ensembleScore"]
    rr = min(item["riskReward"], 3.5)
    acc = (item.get("accuracyPct") or 50.0) - 45.0
    news = item["newsScore"]
    in_zone_bonus = 0.08 if item["entryStatus"] == "IN BUY ZONE" else 0.0
    overbought_penalty = -0.25 if item["rsi14"] > 72 else 0.0
    return round(ens * 0.55 + (rr / 3.5) * 0.20 + (acc / 40.0) * 0.12 + news * 0.13 + in_zone_bonus + overbought_penalty, 4)


def get_top_picks(top_n: int = 5, refresh: bool = False, api_keys: Optional[Dict[str, str]] = None) -> dict:
    global _SCREENER_CACHE
    now = time.time()

    with _CACHE_LOCK:
        if not refresh and _SCREENER_CACHE and (now - _SCREENER_CACHE[0]) < SCREENER_TTL_SECONDS:
            return _SCREENER_CACHE[1]

    if not refresh and os.path.exists(SCREENER_CACHE_PATH):
        try:
            with open(SCREENER_CACHE_PATH, "r", encoding="utf-8") as f:
                saved = json.load(f)
            if (now - float(saved.get("ts", 0))) < SCREENER_TTL_SECONDS and saved.get("payload"):
                with _CACHE_LOCK:
                    _SCREENER_CACHE = (float(saved["ts"]), saved["payload"])
                return saved["payload"]
        except Exception:
            pass

    india_vix = fetch_india_vix()
    qmap = fetch_quotes_batch(LIQUID_SCAN_SYMBOLS)

    # Fetch 1Y closes for ALL 28 stocks in just 2 fast HTTP calls (~2s instead of 28 slow requests!)
    from .market_service import fetch_closes_batch
    import pandas as pd
    closes_map = fetch_closes_batch(LIQUID_SCAN_SYMBOLS, range_str="1y")

    hist_map: Dict[str, tuple] = {}
    for sym, bdata in closes_map.items():
        cs = bdata.get("closes") or []
        ts = bdata.get("times") or []
        if len(cs) >= 30:
            df = pd.DataFrame({
                "time": ts,
                "open": cs,
                "high": [round(x * 1.007, 2) for x in cs],
                "low": [round(x * 0.993, 2) for x in cs],
                "close": cs,
                "volume": [1000000] * len(cs),
            })
            hist_map[sym] = (df, {"symbol": sym, "shortName": bdata.get("shortName", sym), "regularMarketPrice": bdata["price"], "previousClose": bdata["prevClose"], "currency": "INR", "exchange": "NSI"})

    # Pass 1: Technical + Regime scoring across all scanned stocks
    prelim: List[dict] = []
    for sym, (df, meta) in hist_map.items():
        try:
            analysis = analyze_stock(sym, df, meta, {"sentiment": {"score": 0.0, "label": "Neutral"}}, india_vix)
            plan = _build_trade_levels_and_timing(analysis, capital=100000.0, risk_pct=1.5)
            info = get_symbol_meta(sym)
            bt = analysis.get("backtest", {})
            item = {
                "symbol": sym,
                "short": info["short"],
                "name": info["name"],
                "sector": info["sector"],
                "exchange": info["exchange"],
                "currentPrice": analysis["currentPrice"],
                "changePct": qmap.get(sym, {}).get("changePct", analysis["changePct"]),
                "ensembleScore": analysis["ensemble"]["score"],
                "confidencePct": analysis["ensemble"]["confidencePct"],
                "agreementPct": analysis["ensemble"]["agreementPct"],
                "regime": analysis["regime"]["label"],
                "rsi14": analysis["snapshot"]["rsi14"],
                "adx14": analysis["snapshot"]["adx14"],
                "newsScore": 0.0,
                "newsLabel": "Neutral",
                "topHeadline": None,
                "accuracyPct": bt["enhanced"]["directionalAccuracyPct"] if bt.get("available") else None,
                "baselineAccuracyPct": bt["baseline"]["directionalAccuracyPct"] if bt.get("available") else None,
                "expected30dReturnPct": analysis["monteCarlo"]["expectedReturnPct"],
                "probUpPct": analysis["monteCarlo"]["probPositivePct"],
                "nearestSupport": analysis["supportResistance"]["nearestSupport"],
                "nearestResistance": analysis["supportResistance"]["nearestResistance"],
                **plan,
                "_analysis": analysis,
            }
            item["rankScore"] = _rank_score(item)
            prelim.append(item)
        except Exception:
            continue

    prelim.sort(key=lambda x: x["rankScore"], reverse=True)

    # Pass 2: Enrich top 5 finalists with LIVE Indian news sentiment (strict 4s timeout!)
    finalists = prelim[:5]
    with ThreadPoolExecutor(max_workers=5) as ex:
        futs = {ex.submit(fetch_news, c["symbol"], None, api_keys, False): c for c in finalists}
        try:
            for fut in as_completed(futs, timeout=4.5):
                c = futs[fut]
                try:
                    news_res = fut.result(timeout=0.5)
                    s_score = float(news_res["sentiment"]["score"])
                    s_label = news_res["sentiment"]["label"]
                    df_s, meta_s = hist_map[c["symbol"]]
                    updated_a = analyze_stock(c["symbol"], df_s, meta_s, news_res, india_vix)
                    updated_plan = _build_trade_levels_and_timing(updated_a, capital=100000.0, risk_pct=1.5)
                    c.update({
                        "ensembleScore": updated_a["ensemble"]["score"],
                        "confidencePct": updated_a["ensemble"]["confidencePct"],
                        "agreementPct": updated_a["ensemble"]["agreementPct"],
                        "newsScore": s_score,
                        "newsLabel": s_label,
                        "topHeadline": news_res["articles"][0]["title"] if news_res["articles"] else None,
                        "topHeadlineLink": news_res["articles"][0]["link"] if news_res["articles"] else None,
                        **updated_plan,
                    })
                    c["rankScore"] = _rank_score(c)
                except Exception:
                    pass
        except Exception:
            pass

    # Strip internal analysis object before JSON serialization
    for c in prelim:
        c.pop("_analysis", None)

    prelim.sort(key=lambda x: x["rankScore"], reverse=True)
    top_picks = prelim[:top_n]
    avoid_list = sorted(prelim, key=lambda x: x["ensembleScore"])[:5]

    payload = {
        "updatedAt": datetime.now(IST).strftime("%d %b %Y, %H:%M:%S IST"),
        "indiaVix": round(india_vix, 2),
        "scannedCount": len(prelim),
        "topPicks": top_picks,
        "avoidWatch": avoid_list,
        "allScanned": prelim,
        "methodology": "Ranked by ADX/VIX regime-adaptive 6-pillar ensemble (Trend, Momentum, Mean Reversion, Volume/S&R, Candlesticks, Live Indian News) + Risk:Reward + Walk-Forward accuracy.",
    }

    try:
        os.makedirs(os.path.dirname(SCREENER_CACHE_PATH), exist_ok=True)
        with open(SCREENER_CACHE_PATH, "w", encoding="utf-8") as f:
            json.dump({"ts": now, "payload": payload}, f)
    except Exception:
        pass

    with _CACHE_LOCK:
        _SCREENER_CACHE = (now, payload)
    return payload


def advise_stock(
    symbol: str,
    capital: float = 100000.0,
    risk_pct: float = 1.5,
    api_keys: Optional[Dict[str, str]] = None,
) -> dict:
    """
    Answers 'Should I buy this stock or not, and when to buy?' for ANY of the 2,657+ NSE/BSE stocks.
    """
    sym = normalize_symbol(symbol)
    df, meta = fetch_chart_df(sym, range_str="2y", interval="1d", use_cache=True)
    india_vix = fetch_india_vix()
    news = fetch_news(symbol=sym, api_keys=api_keys)
    analysis = analyze_stock(sym, df, meta, news, india_vix)
    plan = _build_trade_levels_and_timing(analysis, capital=max(1000.0, capital), risk_pct=max(0.5, min(5.0, risk_pct)))

    uni_info = lookup_stock_in_universe(sym)
    curated = get_symbol_meta(sym)

    # Provide better alternatives from cached screener if verdict is WAIT or NO
    alternatives: List[dict] = []
    if plan["shortAnswer"] != "YES":
        with _CACHE_LOCK:
            cached = _SCREENER_CACHE[1] if _SCREENER_CACHE else None
        if not cached and os.path.exists(SCREENER_CACHE_PATH):
            try:
                with open(SCREENER_CACHE_PATH, "r", encoding="utf-8") as f:
                    cached = json.load(f).get("payload")
            except Exception:
                cached = None
        if cached:
            alternatives = [
                {
                    "symbol": p["symbol"],
                    "short": p["short"],
                    "name": p["name"],
                    "currentPrice": p["currentPrice"],
                    "decision": p["decision"],
                    "idealBuy": p["idealBuy"],
                    "target1": p["target1"],
                    "stopLoss": p["stopLoss"],
                    "riskReward": p["riskReward"],
                }
                for p in cached.get("topPicks", [])
                if p["symbol"] != sym
            ][:3]

    return {
        "symbol": sym,
        "short": curated["short"],
        "name": uni_info["name"] if uni_info else curated["name"],
        "sector": uni_info["sector"] if uni_info else curated["sector"],
        "exchange": "BSE" if sym.endswith(".BO") else "NSE",
        "isin": uni_info.get("isin", "") if uni_info else "",
        "series": uni_info.get("series", "EQ") if uni_info else "EQ",
        "currentPrice": analysis["currentPrice"],
        "changePct": analysis["changePct"],
        "indiaVix": round(india_vix, 2),
        "regime": analysis["regime"],
        "snapshot": analysis["snapshot"],
        "supportResistance": analysis["supportResistance"],
        "ensemble": {
            "score": analysis["ensemble"]["score"],
            "confidencePct": analysis["ensemble"]["confidencePct"],
            "agreementPct": analysis["ensemble"]["agreementPct"],
            "mostProbableScenario": analysis["ensemble"]["mostProbableScenario"],
            "scenarios": analysis["ensemble"]["scenarios"],
        },
        "pillars": analysis["pillars"],
        "backtest": analysis["backtest"],
        "monteCarlo": {
            "expectedPrice": analysis["monteCarlo"]["expectedPrice"],
            "expectedReturnPct": analysis["monteCarlo"]["expectedReturnPct"],
            "probPositivePct": analysis["monteCarlo"]["probPositivePct"],
        },
        "newsSentiment": news["sentiment"],
        "newsHeadlines": news["articles"][:5],
        "advice": plan,
        "betterAlternatives": alternatives,
        "updatedAt": datetime.now(IST).strftime("%d %b %Y, %H:%M:%S IST"),
    }
