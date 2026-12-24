from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

IST = timezone(timedelta(hours=5, minutes=30))

# Curated NSE universe anchored around the reference repository's 5 stocks
# (explicitly correcting NSRGY -> NESTLEIND.NS and bare tickers -> .NS NSE symbols)
NSE_UNIVERSE: List[Dict] = [
    {"symbol": "TCS.NS", "short": "TCS", "name": "Tata Consultancy Services", "sector": "IT Services", "exchange": "NSE/BSE", "index": "NIFTY 50", "ref_repo": True},
    {"symbol": "INFY.NS", "short": "INFY", "name": "Infosys Limited", "sector": "IT Services", "exchange": "NSE/BSE", "index": "NIFTY 50", "ref_repo": True},
    {"symbol": "ICICIBANK.NS", "short": "ICICIBANK", "name": "ICICI Bank Limited", "sector": "Banking & Finance", "exchange": "NSE/BSE", "index": "NIFTY 50", "ref_repo": True},
    {"symbol": "NESTLEIND.NS", "short": "NESTLEIND", "name": "Nestle India Limited", "sector": "FMCG", "exchange": "NSE/BSE", "index": "NIFTY 50", "ref_repo": True, "note": "Fixed from NSRGY (USD ADR) in reference repo"},
    {"symbol": "RELIANCE.NS", "short": "RELIANCE", "name": "Reliance Industries", "sector": "Energy & Conglomerate", "exchange": "NSE/BSE", "index": "NIFTY 50", "ref_repo": True},
    {"symbol": "HDFCBANK.NS", "short": "HDFCBANK", "name": "HDFC Bank Limited", "sector": "Banking & Finance", "exchange": "NSE/BSE", "index": "NIFTY 50"},
    {"symbol": "SBIN.NS", "short": "SBIN", "name": "State Bank of India", "sector": "Banking & Finance", "exchange": "NSE/BSE", "index": "NIFTY 50"},
    {"symbol": "KOTAKBANK.NS", "short": "KOTAKBANK", "name": "Kotak Mahindra Bank", "sector": "Banking & Finance", "exchange": "NSE/BSE", "index": "NIFTY 50"},
    {"symbol": "AXISBANK.NS", "short": "AXISBANK", "name": "Axis Bank Limited", "sector": "Banking & Finance", "exchange": "NSE/BSE", "index": "NIFTY 50"},
    {"symbol": "BAJFINANCE.NS", "short": "BAJFINANCE", "name": "Bajaj Finance Limited", "sector": "Banking & Finance", "exchange": "NSE/BSE", "index": "NIFTY 50"},
    {"symbol": "HCLTECH.NS", "short": "HCLTECH", "name": "HCL Technologies", "sector": "IT Services", "exchange": "NSE/BSE", "index": "NIFTY 50"},
    {"symbol": "WIPRO.NS", "short": "WIPRO", "name": "Wipro Limited", "sector": "IT Services", "exchange": "NSE/BSE", "index": "NIFTY 50"},
    {"symbol": "TECHM.NS", "short": "TECHM", "name": "Tech Mahindra", "sector": "IT Services", "exchange": "NSE/BSE", "index": "NIFTY 50"},
    {"symbol": "ITC.NS", "short": "ITC", "name": "ITC Limited", "sector": "FMCG", "exchange": "NSE/BSE", "index": "NIFTY 50"},
    {"symbol": "HINDUNILVR.NS", "short": "HINDUNILVR", "name": "Hindustan Unilever", "sector": "FMCG", "exchange": "NSE/BSE", "index": "NIFTY 50"},
    {"symbol": "BRITANNIA.NS", "short": "BRITANNIA", "name": "Britannia Industries", "sector": "FMCG", "exchange": "NSE/BSE", "index": "NIFTY 50"},
    {"symbol": "TATACONSUM.NS", "short": "TATACONSUM", "name": "Tata Consumer Products", "sector": "FMCG", "exchange": "NSE/BSE", "index": "NIFTY 50"},
    {"symbol": "LT.NS", "short": "LT", "name": "Larsen & Toubro", "sector": "Infrastructure & Capital Goods", "exchange": "NSE/BSE", "index": "NIFTY 50"},
    {"symbol": "BHARTIARTL.NS", "short": "BHARTIARTL", "name": "Bharti Airtel", "sector": "Telecom", "exchange": "NSE/BSE", "index": "NIFTY 50"},
    {"symbol": "SUNPHARMA.NS", "short": "SUNPHARMA", "name": "Sun Pharmaceutical", "sector": "Pharma & Healthcare", "exchange": "NSE/BSE", "index": "NIFTY 50"},
    {"symbol": "DRREDDY.NS", "short": "DRREDDY", "name": "Dr. Reddy's Laboratories", "sector": "Pharma & Healthcare", "exchange": "NSE/BSE", "index": "NIFTY 50"},
    {"symbol": "CIPLA.NS", "short": "CIPLA", "name": "Cipla Limited", "sector": "Pharma & Healthcare", "exchange": "NSE/BSE", "index": "NIFTY 50"},
    {"symbol": "MARUTI.NS", "short": "MARUTI", "name": "Maruti Suzuki India", "sector": "Automobiles", "exchange": "NSE/BSE", "index": "NIFTY 50"},
    {"symbol": "M&M.NS", "short": "M&M", "name": "Mahindra & Mahindra", "sector": "Automobiles", "exchange": "NSE/BSE", "index": "NIFTY 50"},
    {"symbol": "TATAMOTORS.NS", "short": "TATAMOTORS", "name": "Tata Motors Limited", "sector": "Automobiles", "exchange": "NSE/BSE", "index": "NIFTY 50"},
    {"symbol": "BAJAJ-AUTO.NS", "short": "BAJAJ-AUTO", "name": "Bajaj Auto Limited", "sector": "Automobiles", "exchange": "NSE/BSE", "index": "NIFTY 50"},
    {"symbol": "TATASTEEL.NS", "short": "TATASTEEL", "name": "Tata Steel Limited", "sector": "Metals & Mining", "exchange": "NSE/BSE", "index": "NIFTY 50"},
    {"symbol": "HINDALCO.NS", "short": "HINDALCO", "name": "Hindalco Industries", "sector": "Metals & Mining", "exchange": "NSE/BSE", "index": "NIFTY 50"},
    {"symbol": "NTPC.NS", "short": "NTPC", "name": "NTPC Limited", "sector": "Power & Utilities", "exchange": "NSE/BSE", "index": "NIFTY 50"},
    {"symbol": "POWERGRID.NS", "short": "POWERGRID", "name": "Power Grid Corp", "sector": "Power & Utilities", "exchange": "NSE/BSE", "index": "NIFTY 50"},
    {"symbol": "ONGC.NS", "short": "ONGC", "name": "Oil & Natural Gas Corp", "sector": "Energy & Conglomerate", "exchange": "NSE/BSE", "index": "NIFTY 50"},
    {"symbol": "ASIANPAINT.NS", "short": "ASIANPAINT", "name": "Asian Paints Limited", "sector": "Consumer Discretionary", "exchange": "NSE/BSE", "index": "NIFTY 50"},
    {"symbol": "TITAN.NS", "short": "TITAN", "name": "Titan Company Limited", "sector": "Consumer Discretionary", "exchange": "NSE/BSE", "index": "NIFTY 50"},
    {"symbol": "ADANIENT.NS", "short": "ADANIENT", "name": "Adani Enterprises", "sector": "Energy & Conglomerate", "exchange": "NSE/BSE", "index": "NIFTY 50"},
    {"symbol": "ADANIPORTS.NS", "short": "ADANIPORTS", "name": "Adani Ports & SEZ", "sector": "Infrastructure & Capital Goods", "exchange": "NSE/BSE", "index": "NIFTY 50"},
    {"symbol": "ULTRACEMCO.NS", "short": "ULTRACEMCO", "name": "UltraTech Cement", "sector": "Infrastructure & Capital Goods", "exchange": "NSE/BSE", "index": "NIFTY 50"},
    {"symbol": "TRENT.NS", "short": "TRENT", "name": "Trent Limited", "sector": "Consumer Discretionary", "exchange": "NSE/BSE", "index": "NIFTY 50"},
    {"symbol": "ETERNAL.NS", "short": "ETERNAL", "name": "Eternal (Zomato) Ltd", "sector": "New Age Tech", "exchange": "NSE/BSE", "index": "NIFTY 50"},
    {"symbol": "HAL.NS", "short": "HAL", "name": "Hindustan Aeronautics", "sector": "Defence & Aerospace", "exchange": "NSE/BSE", "index": "NIFTY NEXT 50"},
    {"symbol": "BEL.NS", "short": "BEL", "name": "Bharat Electronics", "sector": "Defence & Aerospace", "exchange": "NSE/BSE", "index": "NIFTY 50"},
]

SYMBOL_MAP: Dict[str, Dict] = {item["symbol"]: item for item in NSE_UNIVERSE}
SHORT_MAP: Dict[str, Dict] = {item["short"]: item for item in NSE_UNIVERSE}

BENCHMARK_INDICES = [
    {"symbol": "^NSEI", "name": "NIFTY 50", "exchange": "NSE", "description": "Benchmark 50 large-cap Indian equities"},
    {"symbol": "^BSESN", "name": "SENSEX", "exchange": "BSE", "description": "Benchmark 30 flagship BSE equities"},
    {"symbol": "^NSEBANK", "name": "NIFTY BANK", "exchange": "NSE", "description": "12 liquid Indian banking stocks"},
    {"symbol": "^INDIAVIX", "name": "INDIA VIX", "exchange": "NSE", "description": "Implied 30-day volatility gauge"},
]

# Known mistakes from reference repository to automatically normalize
SYMBOL_ALIASES = {
    "NSRGY": "NESTLEIND.NS",
    "NESTLE": "NESTLEIND.NS",
    "ICICI": "ICICIBANK.NS",
    "HDFC": "HDFCBANK.NS",
    "SBI": "SBIN.NS",
    "L&T": "LT.NS",
    "HUL": "HINDUNILVR.NS",
    "AIRTEL": "BHARTIARTL.NS",
    "ZOMATO": "ETERNAL.NS",
    "ZOMATO.NS": "ETERNAL.NS",
    "NIFTY": "^NSEI",
    "NIFTY50": "^NSEI",
    "SENSEX": "^BSESN",
    "BANKNIFTY": "^NSEBANK",
}

NEWS_KEYWORDS_BY_SYMBOL: Dict[str, str] = {
    "TCS.NS": "TCS Tata Consultancy Services NSE share",
    "INFY.NS": "Infosys INFY NSE stock",
    "ICICIBANK.NS": "ICICI Bank NSE share",
    "NESTLEIND.NS": "Nestle India NSE stock",
    "RELIANCE.NS": "Reliance Industries RIL NSE stock",
    "HDFCBANK.NS": "HDFC Bank NSE share",
    "SBIN.NS": "SBI State Bank of India NSE share",
    "ITC.NS": "ITC NSE share stock",
    "HINDUNILVR.NS": "Hindustan Unilever HUL NSE",
    "LT.NS": "Larsen Toubro LT NSE share",
    "BHARTIARTL.NS": "Bharti Airtel NSE share",
    "SUNPHARMA.NS": "Sun Pharma NSE share",
    "TATAMOTORS.NS": "Tata Motors NSE share",
    "MARUTI.NS": "Maruti Suzuki NSE share",
    "TATASTEEL.NS": "Tata Steel NSE share",
    "BAJFINANCE.NS": "Bajaj Finance NSE share",
}

# Indian macro stress test scenarios (calibrated sector shocks)
INDIA_STRESS_SCENARIOS: List[Dict] = [
    {
        "id": "nifty_correction",
        "name": "NIFTY -10% Broad Correction",
        "description": "Global risk-off / FII outflow triggers a 10% broad NSE sell-off",
        "market_shock_pct": -10.0,
        "sector_shocks": {"IT Services": -11.0, "Banking & Finance": -12.5, "FMCG": -5.0, "Pharma & Healthcare": -4.0, "Metals & Mining": -15.0, "Energy & Conglomerate": -9.5, "Automobiles": -11.5, "New Age Tech": -16.0, "Defence & Aerospace": -13.0},
    },
    {
        "id": "rbi_rate_hike",
        "name": "RBI Rate Hike (+50 bps)",
        "description": "Sticky CPI inflation forces RBI MPC surprise tightening",
        "market_shock_pct": -4.5,
        "sector_shocks": {"Banking & Finance": -7.0, "Automobiles": -6.5, "Infrastructure & Capital Goods": -6.0, "Consumer Discretionary": -5.5, "IT Services": -1.5, "FMCG": -2.0, "Pharma & Healthcare": -1.0, "Power & Utilities": -4.5},
    },
    {
        "id": "it_usd_shock",
        "name": "US Recession / IT Spend Freeze",
        "description": "US slowdown pressures Indian IT deal wins despite INR depreciation cushion",
        "market_shock_pct": -3.5,
        "sector_shocks": {"IT Services": -12.0, "New Age Tech": -8.0, "Banking & Finance": -3.0, "FMCG": 1.5, "Pharma & Healthcare": 2.0, "Energy & Conglomerate": -2.5},
    },
    {
        "id": "vix_spike",
        "name": "India VIX Spike (→ 24)",
        "description": "Election/geopolitical shock drives sharp volatility spike & stop-loss cascades",
        "market_shock_pct": -7.5,
        "sector_shocks": {"Banking & Finance": -9.0, "Metals & Mining": -11.0, "Defence & Aerospace": -8.5, "Energy & Conglomerate": -7.0, "FMCG": -2.5, "Pharma & Healthcare": -2.0, "IT Services": -5.0},
    },
    {
        "id": "bull_breakout",
        "name": "Domestic Growth Rally (+12%)",
        "description": "Strong GDP print, RBI rate cut & FII inflows fuel large-cap breakout",
        "market_shock_pct": 12.0,
        "sector_shocks": {"Banking & Finance": 15.0, "Automobiles": 14.0, "Infrastructure & Capital Goods": 15.5, "IT Services": 10.5, "Energy & Conglomerate": 11.5, "FMCG": 6.5, "Pharma & Healthcare": 7.0, "Consumer Discretionary": 13.5, "Defence & Aerospace": 16.0},
    },
]


def normalize_symbol(raw: str) -> str:
    s = (raw or "").strip().upper()
    if not s:
        return "RELIANCE.NS"
    if s in SYMBOL_ALIASES:
        return SYMBOL_ALIASES[s]
    if s.startswith("^") or s.endswith(".NS") or s.endswith(".BO"):
        return s
    if s in SHORT_MAP:
        return SHORT_MAP[s]["symbol"]
    return f"{s}.NS"


def get_symbol_meta(symbol: str) -> Dict:
    sym = normalize_symbol(symbol)
    if sym in SYMBOL_MAP:
        return SYMBOL_MAP[sym]
    for b in BENCHMARK_INDICES:
        if b["symbol"] == sym:
            return {"symbol": sym, "short": b["name"], "name": b["name"], "sector": "Index", "exchange": b["exchange"], "index": b["name"]}
    short = sym.replace(".NS", "").replace(".BO", "")
    return {"symbol": sym, "short": short, "name": short, "sector": "Other / Diversified", "exchange": "BSE" if sym.endswith(".BO") else "NSE", "index": "NSE/BSE"}


def get_india_market_status() -> Dict:
    from .trading_calendar import holiday_name, next_trading_day, special_session_name

    now = datetime.now(IST)
    today = now.date()
    weekday = now.weekday()  # 0=Mon, 6=Sun
    mins = now.hour * 60 + now.minute
    pre_open_start = 9 * 60
    open_start = 9 * 60 + 15
    close_end = 15 * 60 + 30
    post_close_end = 16 * 60

    hol = holiday_name(today)
    special = special_session_name(today)
    next_td = next_trading_day(today).strftime("%d %b %Y")

    if hol:
        state = "HOLIDAY"
        label = f"NSE/BSE Holiday — {hol} (Next: {next_td})"
        is_open = False
    elif weekday >= 5 and not special:
        state = "CLOSED"
        label = f"Weekend — NSE/BSE Closed (Next: {next_td})"
        is_open = False
    elif pre_open_start <= mins < open_start:
        state = "PRE_OPEN"
        label = f"{special + ' · ' if special else ''}NSE Pre-Open Session (09:00–09:15 IST)"
        is_open = False
    elif open_start <= mins <= close_end:
        state = "OPEN"
        label = f"{special + ' · ' if special else ''}Live Trading Session (09:15–15:30 IST)"
        is_open = True
    elif close_end < mins <= post_close_end:
        state = "POST_CLOSE"
        label = f"{special + ' · ' if special else ''}Post-Close Session (15:30–16:00 IST)"
        is_open = False
    else:
        state = "CLOSED"
        label = f"After Hours — Market Closed (Next: {next_td} 09:15 IST)"
        is_open = False

    return {
        "state": state,
        "label": label,
        "is_open": is_open,
        "holiday": hol,
        "next_trading_day": next_td,
        "ist_time": now.strftime("%d %b %Y, %H:%M:%S IST"),
        "exchange_hours": "Mon–Fri · 09:15 to 15:30 IST",
    }


def calculate_indian_charges(
    price: float,
    quantity: float,
    side: str = "BUY",
    product: str = "CNC",
    include_charges: bool = True,
) -> Dict[str, float]:
    """
    Calculate realistic Indian equity statutory charges (Zerodha/Groww-style discount broker).
    - CNC (Delivery): 0 brokerage, 0.1% STT on buy & sell, 0.015% Stamp duty (buy),
      0.00297% NSE txn charge, 0.0001% SEBI fee, 18% GST on brokerage+txn+SEBI,
      ₹15.93 DP charge on sell (incl. GST).
    - MIS (Intraday): min(₹20, 0.03%) brokerage, 0.025% STT on sell only,
      0.003% Stamp duty (buy), 0.00297% NSE txn charge, 0.0001% SEBI fee, 18% GST.
    """
    turnover = max(0.0, float(price) * float(quantity))
    if not include_charges or turnover <= 0:
        return {
            "turnover": round(turnover, 2),
            "brokerage": 0.0,
            "stt": 0.0,
            "exchange_charge": 0.0,
            "sebi_charge": 0.0,
            "stamp_duty": 0.0,
            "gst": 0.0,
            "dp_charge": 0.0,
            "total_charges": 0.0,
        }

    side_u = side.upper()
    prod_u = product.upper()

    if prod_u == "MIS":
        brokerage = min(20.0, turnover * 0.0003)
        stt = turnover * 0.00025 if side_u == "SELL" else 0.0
        stamp_duty = turnover * 0.00003 if side_u == "BUY" else 0.0
        dp_charge = 0.0
    else:  # CNC Delivery
        brokerage = 0.0
        stt = turnover * 0.001  # 0.1% both buy & sell
        stamp_duty = turnover * 0.00015 if side_u == "BUY" else 0.0
        dp_charge = 15.93 if side_u == "SELL" else 0.0

    exchange_charge = turnover * 0.0000297
    sebi_charge = turnover * 0.000001
    gst = 0.18 * (brokerage + exchange_charge + sebi_charge)
    total = brokerage + stt + exchange_charge + sebi_charge + stamp_duty + gst + dp_charge

    return {
        "turnover": round(turnover, 2),
        "brokerage": round(brokerage, 2),
        "stt": round(stt, 2),
        "exchange_charge": round(exchange_charge, 2),
        "sebi_charge": round(sebi_charge, 2),
        "stamp_duty": round(stamp_duty, 2),
        "gst": round(gst, 2),
        "dp_charge": round(dp_charge, 2),
        "total_charges": round(total, 2),
    }


def format_inr(value: float) -> str:
    sign = "-" if value < 0 else ""
    num = abs(value)
    s = f"{num:.2f}"
    whole, dec = s.split(".")
    if len(whole) > 3:
        last3 = whole[-3:]
        rest = whole[:-3]
        groups = []
        while len(rest) > 2:
            groups.insert(0, rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.insert(0, rest)
        whole = ",".join(groups) + "," + last3
    return f"{sign}₹{whole}.{dec}"
