from __future__ import annotations

import json
import math
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime
from typing import Dict, List, Optional

import numpy as np

from .india_data import IST, calculate_indian_charges, get_symbol_meta
from .intraday_swing_service import LIQUID_TRADING_SCRIPS
from .market_service import fetch_closes_batch
from .options_engine import calculate_fno_charges

_EDGE_LOCK = threading.Lock()
_EDGE_CACHE: tuple = (0.0, None)
EDGE_TTL_SECONDS = 300  # 5 min cache

GLOBAL_CUES_META = [
    {"symbol": "^GSPC", "name": "S&P 500", "group": "US", "unit": "", "weight": 0.24, "posGood": True, "indiaImpact": "Broad global risk appetite & FII equity flows"},
    {"symbol": "^IXIC", "name": "Nasdaq", "group": "US", "unit": "", "weight": 0.20, "posGood": True, "indiaImpact": "Direct cue for NIFTY IT (TCS, INFY, HCLTECH)"},
    {"symbol": "^N225", "name": "Nikkei 225", "group": "Asia", "unit": "", "weight": 0.12, "posGood": True, "indiaImpact": "Morning Asian session risk tone"},
    {"symbol": "^HSI", "name": "Hang Seng", "group": "Asia", "unit": "", "weight": 0.08, "posGood": True, "indiaImpact": "EM & Metals demand sentiment"},
    {"symbol": "INR=X", "name": "USD / INR", "group": "FX", "unit": "₹", "weight": -0.14, "posGood": False, "indiaImpact": "Rupee fall helps IT/Pharma exports; hurts importers & FIIs"},
    {"symbol": "BZ=F", "name": "Brent Crude", "group": "Commodity", "unit": "$", "weight": -0.14, "posGood": False, "indiaImpact": "Higher oil hurts Paints, Aviation, Tyres & India CAD"},
    {"symbol": "DX-Y.NYB", "name": "DXY Dollar", "group": "FX", "unit": "", "weight": -0.10, "posGood": False, "indiaImpact": "Stronger USD often triggers FII selling in NSE"},
    {"symbol": "^TNX", "name": "US 10Y Yield", "group": "Rates", "unit": "%", "weight": -0.08, "posGood": False, "indiaImpact": "Spiking US yields pressure EM valuations & banks"},
    {"symbol": "GC=F", "name": "Gold (COMEX)", "group": "Commodity", "unit": "$", "weight": 0.0, "posGood": None, "indiaImpact": "Safe-haven gauge; supports Titan & gold financiers"},
    {"symbol": "^INDIAVIX", "name": "India VIX", "group": "India", "unit": "", "weight": -0.12, "posGood": False, "indiaImpact": "<14 calm trend · 14–18 normal · >20 sharp swings"},
]

NSE_SECTORS_META = [
    {"symbol": "^NSEBANK", "name": "NIFTY Bank", "short": "BANK", "leadStocks": "HDFCBANK · ICICIBANK · SBIN"},
    {"symbol": "^CNXIT", "name": "NIFTY IT", "short": "IT", "leadStocks": "TCS · INFY · HCLTECH"},
    {"symbol": "^CNXAUTO", "name": "NIFTY Auto", "short": "AUTO", "leadStocks": "M&M · MARUTI · TATAMOTORS"},
    {"symbol": "^CNXPHARMA", "name": "NIFTY Pharma", "short": "PHARMA", "leadStocks": "SUNPHARMA · CIPLA · DRREDDY"},
    {"symbol": "^CNXMETAL", "name": "NIFTY Metal", "short": "METAL", "leadStocks": "TATASTEEL · HINDALCO · VEDL"},
    {"symbol": "^CNXFMCG", "name": "NIFTY FMCG", "short": "FMCG", "leadStocks": "ITC · HINDUNILVR · NESTLEIND"},
    {"symbol": "^CNXENERGY", "name": "NIFTY Energy", "short": "ENERGY", "leadStocks": "RELIANCE · NTPC · ONGC"},
    {"symbol": "^CNXREALTY", "name": "NIFTY Realty", "short": "REALTY", "leadStocks": "DLF · GODREJPROP · LODHA"},
    {"symbol": "^CNXINFRA", "name": "NIFTY Infra", "short": "INFRA", "leadStocks": "LT · ADANIPORTS · ULTRACEMCO"},
]

INDIA_GUARDRAILS = [
    {
        "title": "Stock Options Physical Delivery Trap",
        "severity": "HIGH",
        "category": "F&O",
        "detail": "In India, ITM stock options held to monthly expiry require mandatory physical share delivery (not cash settled!). Margin jumps sharply in expiry week — square off ITM stock options before the last 2 days.",
    },
    {
        "title": "Expiry-Day Gamma & Theta Decay",
        "severity": "HIGH",
        "category": "F&O",
        "detail": "Option buyers lose fastest in the final 48 hours (steep Theta decay) and face violent Gamma swings on expiry day. Never put >10% of trading capital into weekly OTM calls/puts.",
    },
    {
        "title": "F&O Ban List (>95% MWPL)",
        "severity": "MEDIUM",
        "category": "F&O",
        "detail": "When a stock's combined F&O open interest crosses 95% of Market-Wide Position Limit, NSE bans fresh positions until OI drops below 80%. You can only square off existing trades.",
    },
    {
        "title": "Budget 2024+ Indian Taxes & STT",
        "severity": "INFO",
        "category": "Tax",
        "detail": "Equity Delivery: STCG (<1 yr) 20%, LTCG (>1 yr) 12.5% above ₹1.25L/yr exemption. STT: 0.1% Delivery (buy & sell), 0.025% Intraday sell, 0.1% Options sell premium, 0.02% Futures sell.",
    },
    {
        "title": "Circuit Limits, ASM/GSM & T+1",
        "severity": "INFO",
        "category": "Cash",
        "detail": "Non-F&O NSE stocks have 2%–20% daily circuit bands; F&O stocks use dynamic 10%+ limits. Avoid stocks under ASM/GSM Stage 2+ surveillance. Settlement is T+1 across NSE/BSE.",
    },
    {
        "title": "The 1–2% Rule (First-Time Protection)",
        "severity": "INFO",
        "category": "Risk",
        "detail": "Never risk more than 1–2% of total capital on one trade's stop-loss. Even a 5-trade losing streak leaves 90–95% of your account intact to recover calmly.",
    },
]

MACRO_CHECKLIST = [
    {"event": "RBI Monetary Policy (MPC)", "frequency": "Bi-monthly (Feb/Apr/Jun/Aug/Oct/Dec)", "affects": "Banks, Auto, Realty, NBFCs, 10Y G-Sec"},
    {"event": "India CPI Inflation & IIP", "frequency": "12th of every month (17:30 IST)", "affects": "Rate-sensitive sectors & Bond yields"},
    {"event": "Union Budget & Economic Survey", "frequency": "1 Feb annually (live market day)", "affects": "Infra, Defence, Railways, Capex, Taxes"},
    {"event": "US Fed FOMC Decision & CPI", "frequency": "8× per year (late IST / next open)", "affects": "FII flows, DXY, IT & Pharma exports"},
    {"event": "NSE Monthly F&O Expiry", "frequency": "Last expiry day of month", "affects": "Rollover volatility, Physical delivery, Basis"},
    {"event": "Quarterly Earnings (Q1–Q4)", "frequency": "Jan / Apr / Jul / Oct", "affects": "High IV crush risk in single-stock options"},
]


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


def _fetch_raw_spark(symbols: List[str], range_str: str = "5d") -> Dict[str, dict]:
    """Direct Yahoo v7/spark call supporting global indices, FX (INR=X), and commodities (BZ=F, GC=F)."""
    out: Dict[str, dict] = {}
    if not symbols:
        return out
    try:
        sym_str = ",".join(symbols)
        url = (
            f"https://query1.finance.yahoo.com/v7/finance/spark"
            f"?symbols={urllib.parse.quote(sym_str)}&range={range_str}&interval=1d"
        )
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=7) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        for item in data.get("spark", {}).get("result", []):
            sym = item.get("symbol")
            r0 = (item.get("response") or [{}])[0]
            meta = r0.get("meta") or {}
            closes_raw = (((r0.get("indicators") or {}).get("quote") or [{}])[0].get("close")) or []
            closes = [float(x) for x in closes_raw if x is not None and not math.isnan(float(x))]
            price = float(meta.get("regularMarketPrice") or (closes[-1] if closes else 0.0))
            if not sym or price <= 0:
                continue
            prev_close = closes[-2] if len(closes) >= 2 else float(meta.get("chartPreviousClose") or price)
            out[sym] = {"price": price, "prevClose": prev_close, "closes": closes}
    except Exception:
        pass
    return out


def get_india_edge_pulse(refresh: bool = False) -> dict:
    """
    Unified India Market Intelligence (built in 2 fast batch calls):
      1) Global Pre-Market Cues (S&P 500, Nasdaq, Nikkei, Hang Seng, USD/INR, Brent, Gold, DXY, US 10Y, India VIX)
      2) NSE Sector Rotation Matrix (RRG-style Leading/Improving/Weakening/Lagging vs NIFTY 50)
      3) Live Market Breadth (A/D Ratio, % > SMA20/50/200, near 52W high, RSI oversold)
      4) First-time Indian Trader Guardrails & Macro Event Calendar
    """
    global _EDGE_CACHE
    now = time.time()
    with _EDGE_LOCK:
        if not refresh and _EDGE_CACHE[1] is not None and (now - _EDGE_CACHE[0]) < EDGE_TTL_SECONDS:
            return _EDGE_CACHE[1]

    # 1. Global Cues (single v7/spark call)
    global_syms = [g["symbol"] for g in GLOBAL_CUES_META]
    global_raw = _fetch_raw_spark(global_syms, range_str="5d")

    cues: List[dict] = []
    bias_weighted = 0.0
    total_w = 0.0
    for meta in GLOBAL_CUES_META:
        d = global_raw.get(meta["symbol"])
        if not d:
            continue
        price = float(d["price"])
        prev = float(d["prevClose"])
        chg_pct = (price - prev) / max(prev, 1e-6) * 100.0
        # Determine India market sentiment
        if meta["posGood"] is None:
            impact = "NEUTRAL"
        elif (chg_pct > 0.15 and meta["posGood"]) or (chg_pct < -0.15 and not meta["posGood"]):
            impact = "BULLISH"
        elif (chg_pct < -0.15 and meta["posGood"]) or (chg_pct > 0.15 and not meta["posGood"]):
            impact = "BEARISH"
        else:
            impact = "NEUTRAL"

        if meta["weight"] != 0.0:
            clamped = max(-3.0, min(3.0, chg_pct))
            bias_weighted += (clamped / 3.0) * meta["weight"] * 100.0
            total_w += abs(meta["weight"])

        cues.append({
            "symbol": meta["symbol"],
            "name": meta["name"],
            "group": meta["group"],
            "unit": meta["unit"],
            "price": round(price, 2),
            "changePct": round(chg_pct, 2),
            "impact": impact,
            "indiaImpact": meta["indiaImpact"],
        })

    bias_score = round(max(-100.0, min(100.0, bias_weighted / max(total_w, 1e-6))), 1)
    if bias_score >= 30:
        bias_label = "STRONG GAP-UP BIAS"
    elif bias_score >= 10:
        bias_label = "MILD BULLISH CUES"
    elif bias_score <= -30:
        bias_label = "GAP-DOWN RISK"
    elif bias_score <= -10:
        bias_label = "MILD BEARISH CUES"
    else:
        bias_label = "FLAT / MIXED CUES"

    # Quick sector-specific alerts derived from live USD/INR, Brent, Nasdaq
    cue_map = {c["symbol"]: c for c in cues}
    cue_alerts: List[str] = []
    if "BZ=F" in cue_map:
        bchg = cue_map["BZ=F"]["changePct"]
        if bchg >= 1.2:
            cue_alerts.append(f"Brent Crude up {bchg:+.2f}% → Headwind for Paints (Asian Paints), Aviation & OMCs; positive for ONGC/Oil India.")
        elif bchg <= -1.2:
            cue_alerts.append(f"Brent Crude down {bchg:+.2f}% → Tailwind for Paints, Tyres, Aviation & OMC margins.")
    if "INR=X" in cue_map:
        ichg = cue_map["INR=X"]["changePct"]
        if ichg >= 0.35:
            cue_alerts.append(f"USD/INR rising ({cue_map['INR=X']['price']:.2f}, {ichg:+.2f}%) → Export tailwind for IT & Pharma; watch FII outflows.")
        elif ichg <= -0.35:
            cue_alerts.append(f"Rupee strengthening (USD/INR {cue_map['INR=X']['price']:.2f}, {ichg:+.2f}%) → Supportive for FII flows & domestic cyclicals.")
    if "^IXIC" in cue_map:
        nchg = cue_map["^IXIC"]["changePct"]
        if abs(nchg) >= 0.8:
            cue_alerts.append(f"Nasdaq {nchg:+.2f}% overnight → Expect opening momentum in NIFTY IT (TCS, INFY, HCLTECH).")

    # 2. NSE Sector Rotation Matrix (RRG vs NIFTY 50)
    sec_syms = ["^NSEI"] + [s["symbol"] for s in NSE_SECTORS_META]
    sec_raw = _fetch_raw_spark(sec_syms, range_str="3mo")
    nifty_c = (sec_raw.get("^NSEI") or {}).get("closes") or []
    n_1d = ((nifty_c[-1] / nifty_c[-2]) - 1.0) * 100.0 if len(nifty_c) >= 2 else 0.0
    n_5d = ((nifty_c[-1] / nifty_c[-6]) - 1.0) * 100.0 if len(nifty_c) >= 6 else 0.0
    n_1m = ((nifty_c[-1] / nifty_c[-22]) - 1.0) * 100.0 if len(nifty_c) >= 22 else 0.0

    sectors: List[dict] = []
    for sm in NSE_SECTORS_META:
        d = sec_raw.get(sm["symbol"])
        if not d or len(d["closes"]) < 22:
            continue
        cs = d["closes"]
        p = cs[-1]
        r1 = (p / cs[-2] - 1.0) * 100.0 if len(cs) >= 2 else 0.0
        r5 = (p / cs[-6] - 1.0) * 100.0 if len(cs) >= 6 else 0.0
        r1m = (p / cs[-22] - 1.0) * 100.0
        r3m = (p / cs[0] - 1.0) * 100.0
        rs_1m = r1m - n_1m
        rs_5d = r5 - n_5d
        # RRG Quadrant
        if rs_1m >= 0 and rs_5d >= 0:
            quad = "LEADING"
        elif rs_1m < 0 and rs_5d >= 0:
            quad = "IMPROVING"
        elif rs_1m >= 0 and rs_5d < 0:
            quad = "WEAKENING"
        else:
            quad = "LAGGING"

        sectors.append({
            "symbol": sm["symbol"],
            "name": sm["name"],
            "short": sm["short"],
            "leadStocks": sm["leadStocks"],
            "level": round(p, 1),
            "ret1d": round(r1, 2),
            "ret5d": round(r5, 2),
            "ret1m": round(r1m, 2),
            "ret3m": round(r3m, 2),
            "rsVsNifty1m": round(rs_1m, 2),
            "rsMom5d": round(rs_5d, 2),
            "quadrant": quad,
        })
    sectors.sort(key=lambda x: x["rsVsNifty1m"], reverse=True)

    # 3. Market Breadth (reuses fast 1y batch closes of 28 liquid NSE leaders)
    closes_map = fetch_closes_batch(LIQUID_TRADING_SCRIPS, range_str="1y")
    adv = dec = unch = above20 = above50 = above200 = near_hi = oversold = total = 0
    for sym, bd in closes_map.items():
        cs = bd.get("closes") or []
        if len(cs) < 55:
            continue
        arr = np.array(cs, dtype=float)
        p = float(bd["price"])
        prev = float(bd["prevClose"])
        total += 1
        chg = (p - prev) / max(prev, 1e-6) * 100.0
        if chg > 0.08:
            adv += 1
        elif chg < -0.08:
            dec += 1
        else:
            unch += 1
        if p >= float(arr[-20:].mean()):
            above20 += 1
        if p >= float(arr[-50:].mean()):
            above50 += 1
        if p >= float(arr[-min(len(arr), 200):].mean()):
            above200 += 1
        if p >= float(arr.max()) * 0.90:
            near_hi += 1
        # RSI14
        diffs = np.diff(arr[-35:])
        g = float(np.where(diffs > 0, diffs, 0.0)[-14:].mean())
        l = float(np.where(diffs < 0, -diffs, 0.0)[-14:].mean())
        rsi = 100.0 if l < 1e-9 else (100.0 - 100.0 / (1.0 + g / l))
        if rsi < 35.0:
            oversold += 1

    pct20 = round(above20 / max(total, 1) * 100.0, 1)
    pct50 = round(above50 / max(total, 1) * 100.0, 1)
    pct200 = round(above200 / max(total, 1) * 100.0, 1)
    ad_ratio = round(adv / max(dec, 1), 2)
    if pct50 >= 65 and ad_ratio >= 1.4:
        b_regime = "STRONG RISK-ON"
    elif pct50 >= 50:
        b_regime = "HEALTHY UPTREND"
    elif pct50 >= 35:
        b_regime = "SELECTIVE / CHOPPY"
    elif pct50 >= 20:
        b_regime = "DISTRIBUTION / WEAK"
    else:
        b_regime = "CAPITULATION ZONE"

    payload = _to_native({
        "updatedAt": datetime.now(IST).strftime("%d %b %Y, %H:%M:%S IST"),
        "niftyOpeningBias": {
            "score": bias_score,
            "label": bias_label,
            "nifty1d": round(n_1d, 2),
            "nifty5d": round(n_5d, 2),
            "nifty1m": round(n_1m, 2),
            "alerts": cue_alerts,
        },
        "globalCues": cues,
        "sectorRotation": sectors,
        "marketBreadth": {
            "universeSize": total,
            "advancing": adv,
            "declining": dec,
            "unchanged": unch,
            "adRatio": ad_ratio,
            "pctAboveSma20": pct20,
            "pctAboveSma50": pct50,
            "pctAboveSma200": pct200,
            "pctNear52wHigh": round(near_hi / max(total, 1) * 100.0, 1),
            "pctOversoldRsi": round(oversold / max(total, 1) * 100.0, 1),
            "regime": b_regime,
        },
        "guardrails": INDIA_GUARDRAILS,
        "macroCalendar": MACRO_CHECKLIST,
    })

    with _EDGE_LOCK:
        _EDGE_CACHE = (now, payload)
    return payload


def calculate_position_plan(
    capital: float,
    risk_pct: float,
    entry: float,
    stop_loss: float,
    target: float,
    product: str = "CNC",
    lot_size: int = 1,
) -> dict:
    """
    Exact Indian Position Sizing & Statutory Breakeven Calculator:
    Supports CNC (Delivery), MIS (Intraday 5x), FO_OPT (Options), FO_FUT (Futures).
    """
    cap = max(1000.0, float(capital))
    rpct = max(0.1, min(15.0, float(risk_pct)))
    ent = max(0.05, float(entry))
    sl = max(0.01, float(stop_loss))
    tgt = max(0.01, float(target))
    prod = product.upper().strip()
    ls = max(1, int(lot_size)) if prod.startswith("FO") else 1

    direction = "LONG" if tgt >= ent else "SHORT"
    if sl == ent:
        sl = ent * (0.98 if direction == "LONG" else 1.02)

    risk_per_unit = abs(ent - sl)
    reward_per_unit = abs(tgt - ent)
    max_risk_budget = cap * (rpct / 100.0)

    raw_units = max_risk_budget / max(risk_per_unit, 1e-6)
    if prod.startswith("FO"):
        lots = max(1, int(raw_units // ls))
        qty = lots * ls
    else:
        lots = 0
        qty = max(1, int(math.floor(raw_units)))

    # Cap CNC / MIS qty if required margin exceeds account capital
    leverage = 5.0 if prod == "MIS" else (1.0 if prod == "FO_OPT" else (4.5 if prod == "FO_FUT" else 1.0))
    margin_needed = (ent * qty) / leverage
    capped = False
    if margin_needed > cap and not prod.startswith("FO"):
        qty = max(1, int(math.floor((cap * leverage) / ent)))
        margin_needed = (ent * qty) / leverage
        capped = True

    # Exact Indian statutory charges (buy + sell round-trip)
    if prod == "FO_OPT":
        buy_ch = calculate_fno_charges(ent, qty, side="BUY")["total_charges"]
        sell_ch = calculate_fno_charges(tgt, qty, side="SELL")["total_charges"]
    elif prod == "FO_FUT":
        # Futures STT is 0.02% sell side + lower exchange txn 0.00173%
        buy_t = ent * qty
        sell_t = tgt * qty
        buy_ch = 20.0 + buy_t * (0.0000173 + 0.000001 + 0.00002) + 0.18 * (20.0 + buy_t * 0.0000183)
        sell_ch = 20.0 + sell_t * (0.0002 + 0.0000173 + 0.000001) + 0.18 * (20.0 + sell_t * 0.0000183)
    else:
        buy_ch = calculate_indian_charges(ent, qty, product=prod, side="BUY")["total_charges"]
        sell_ch = calculate_indian_charges(tgt, qty, product=prod, side="SELL")["total_charges"]

    total_charges = round(buy_ch + sell_ch, 2)
    charges_per_unit = total_charges / max(qty, 1)
    breakeven = round(ent + charges_per_unit if direction == "LONG" else ent - charges_per_unit, 2)

    gross_profit = reward_per_unit * qty
    gross_loss = risk_per_unit * qty
    net_profit = round(gross_profit - total_charges, 2)
    net_loss = round(gross_loss + total_charges, 2)
    gross_rr = round(reward_per_unit / max(risk_per_unit, 1e-6), 2)
    net_rr = round(net_profit / max(net_loss, 1e-6), 2)
    actual_risk_pct = round(net_loss / cap * 100.0, 2)
    cap_used_pct = round(margin_needed / cap * 100.0, 1)

    warnings: List[str] = []
    if rpct > 2.0 or actual_risk_pct > 2.5:
        warnings.append(f"High risk: {actual_risk_pct}% of capital at SL (recommended ≤ 1–2% per trade).")
    if net_rr < 1.5:
        warnings.append(f"Weak net Risk:Reward ({net_rr}:1 after charges). Aim for ≥ 1.8:1.")
    if capped:
        warnings.append("Quantity was capped to fit your available capital/margin.")
    if prod == "FO_OPT":
        warnings.append("Options buyers face Theta decay & possible total premium loss. Confirm expiry/IV before trading.")
    elif prod == "MIS":
        warnings.append("MIS positions are auto-squared off around 15:15–15:20 IST by Indian brokers.")
    if cap_used_pct > 35 and not prod.startswith("FO"):
        warnings.append(f"Single position uses {cap_used_pct}% of capital — avoid over-concentrating.")

    return {
        "product": prod,
        "direction": direction,
        "capital": round(cap, 2),
        "riskBudget": round(max_risk_budget, 2),
        "quantity": qty,
        "lots": lots,
        "lotSize": ls,
        "marginRequired": round(margin_needed, 2),
        "capitalUsedPct": cap_used_pct,
        "leverage": leverage,
        "roundTripCharges": total_charges,
        "breakevenPrice": breakeven,
        "grossProfit": round(gross_profit, 2),
        "grossLoss": round(gross_loss, 2),
        "netProfit": net_profit,
        "netLoss": net_loss,
        "grossRR": gross_rr,
        "netRR": net_rr,
        "actualRiskPct": actual_risk_pct,
        "warnings": warnings,
        "safe": len(warnings) == 0 or (actual_risk_pct <= 2.2 and net_rr >= 1.5),
    }


def get_portfolio_tax_and_risk_audit(portfolio_data: dict) -> dict:
    """
    Indian Capital Gains Tax (Budget 2024+ rules: STCG 20%, LTCG 12.5% above ₹1.25L/FY)
    + Tax-Loss Harvesting + Concentration Risk audit using the active device's REAL holdings.
    """
    holdings = portfolio_data.get("holdings") or []
    summary = portfolio_data.get("summary") or {}

    ltcg_exemption = 125000.0
    total_stcg_gain = 0.0
    total_stcg_loss = 0.0
    total_ltcg_gain = 0.0
    total_val = 0.0
    sector_map: Dict[str, float] = {}
    harvest_candidates: List[dict] = []

    now_dt = datetime.now(IST)
    for h in holdings:
        sym = h.get("symbol", "")
        val = float(h.get("marketValue") or h.get("currentValue") or 0.0)
        pnl = float(h.get("unrealizedPnl") or h.get("pnl") or 0.0)
        qty = float(h.get("quantity") or h.get("qty") or 0.0)
        sec = h.get("sector") or get_symbol_meta(sym)["sector"]
        total_val += val
        sector_map[sec] = sector_map.get(sec, 0.0) + val

        # Check holding days if available; uploaded screenshots/CSVs without date default conservatively to STCG
        buy_date_str = h.get("buyDate") or h.get("updatedAt") or ""
        is_ltcg = False
        if buy_date_str:
            for fmt in ("%Y-%m-%d", "%d %b %Y"):
                try:
                    dt = datetime.strptime(buy_date_str[:11].strip(), fmt).replace(tzinfo=IST)
                    if (now_dt - dt).days > 365:
                        is_ltcg = True
                    break
                except Exception:
                    continue

        if pnl >= 0:
            if is_ltcg:
                total_ltcg_gain += pnl
            else:
                total_stcg_gain += pnl
        else:
            total_stcg_loss += abs(pnl)
            harvest_candidates.append({
                "symbol": sym,
                "short": h.get("short") or sym.replace(".NS", ""),
                "unrealizedLoss": round(pnl, 2),
                "estTaxSaved": round(abs(pnl) * 0.20, 2),
                "marketValue": round(val, 2),
                "quantity": int(qty) if qty.is_integer() else round(qty, 2),
            })

    # Net tax estimate (Budget 2024+ rates + 4% cess)
    taxable_stcg = max(0.0, total_stcg_gain - total_stcg_loss)
    taxable_ltcg = max(0.0, total_ltcg_gain - ltcg_exemption)
    stcg_tax = taxable_stcg * 0.20 * 1.04
    ltcg_tax = taxable_ltcg * 0.125 * 1.04
    total_tax = round(stcg_tax + ltcg_tax, 2)
    potential_harvest_save = round(min(total_stcg_gain, total_stcg_loss) * 0.20 * 1.04, 2)
    harvest_candidates.sort(key=lambda x: x["unrealizedLoss"])

    # Concentration & HHI risk
    weights = [float(h.get("marketValue") or h.get("currentValue") or 0.0) / max(total_val, 1.0) for h in holdings] if holdings else []
    hhi = sum(w * w for w in weights) * 10000.0
    top_holding = max(holdings, key=lambda h: float(h.get("marketValue") or h.get("currentValue") or 0.0)) if holdings else None
    top_stock_pct = round(float(top_holding.get("marketValue") or top_holding.get("currentValue") or 0.0) / max(total_val, 1.0) * 100.0, 1) if top_holding else 0.0
    top_sector = max(sector_map.items(), key=lambda kv: kv[1]) if sector_map else ("—", 0.0)
    top_sector_pct = round(top_sector[1] / max(total_val, 1.0) * 100.0, 1) if total_val > 0 else 0.0

    # Financial Year March 31 reminder
    fy_end_year = now_dt.year if now_dt.month <= 3 else now_dt.year + 1
    days_to_fy = (datetime(fy_end_year, 3, 31, tzinfo=IST) - now_dt).days

    return _to_native({
        "updatedAt": now_dt.strftime("%d %b %Y, %H:%M:%S IST"),
        "daysToFyEnd": max(0, days_to_fy),
        "fyLabel": f"FY {fy_end_year - 1}–{str(fy_end_year)[-2:]}",
        "holdingsCount": len(holdings),
        "portfolioValue": round(total_val or float(summary.get("totalValue") or 0.0), 2),
        "unrealizedStcgGain": round(total_stcg_gain, 2),
        "unrealizedLosses": round(-total_stcg_loss, 2),
        "unrealizedLtcgGain": round(total_ltcg_gain, 2),
        "ltcgExemptionLimit": ltcg_exemption,
        "ltcgExemptionRemaining": round(max(0.0, ltcg_exemption - total_ltcg_gain), 2),
        "estimatedStcgTax": round(stcg_tax, 2),
        "estimatedLtcgTax": round(ltcg_tax, 2),
        "estimatedTotalTaxIfSoldToday": total_tax,
        "potentialHarvestTaxSaved": potential_harvest_save,
        "taxLossCandidates": harvest_candidates[:6],
        "concentration": {
            "hhi": round(hhi, 0),
            "diversificationLabel": "Well Diversified" if hhi < 1500 else ("Moderately Concentrated" if hhi < 2500 else "Highly Concentrated"),
            "topStock": (top_holding.get("short") or top_holding.get("symbol", "").replace(".NS", "")) if top_holding else "—",
            "topStockPct": top_stock_pct,
            "topSector": top_sector[0],
            "topSectorPct": top_sector_pct,
        },
        "note": "Assumes imported holdings without purchase date are STCG (<1 yr, 20% + 4% cess) conservatively. Consult a CA for final ITR filing.",
    })
