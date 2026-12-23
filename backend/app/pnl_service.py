from __future__ import annotations

import os
import re
import sqlite3
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Dict, List, Optional

from .india_data import IST
from .profile_ctx import get_profile_db_path


def _parse_iso_date(raw: Optional[str]) -> str:
    """Normalizes '2026-12-23 10:15 IST' or '23 Dec 2026, 14:30 IST' -> 'YYYY-MM-DD'."""
    if not raw:
        return datetime.now(IST).strftime("%Y-%m-%d")
    s = str(raw).strip()
    m = re.match(r"^(\d{4}-\d{2}-\d{2})", s)
    if m:
        return m.group(1)
    for fmt in ("%d %b %Y, %H:%M IST", "%d %b %Y, %H:%M:%S IST", "%d %b %Y"):
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except Exception:
            continue
    return datetime.now(IST).strftime("%Y-%m-%d")


def _safe_float(v, default: float = 0.0) -> float:
    try:
        return float(v) if v is not None else default
    except Exception:
        return default


def get_daily_pnl_report(segment: str = "ALL", days: int = 90) -> dict:
    """
    Zerodha Console-standard Unified Day-wise Profit & Loss report across ALL trading types:
      - CNC (Equity Delivery)
      - MIS (Equity Intraday)
      - FO  (Index & Stock Options / Futures)
      - ALL (Combined)
    Returns daily series, calendar heatmap cells, cumulative P&L curve, segment comparison,
    and institutional journal stats (Win Rate, Profit Factor, Expectancy, Max Drawdown).
    """
    seg_filter = segment.upper().strip()
    if seg_filter not in ("ALL", "CNC", "MIS", "FO"):
        seg_filter = "ALL"

    from .portfolio_engine import init_db
    from .options_engine import init_options_db, get_options_portfolio
    from .market_service import fetch_quotes_batch

    init_db()
    init_options_db()

    path = get_profile_db_path()
    trades_rows: List[dict] = []
    pos_rows: List[dict] = []
    fo_closed: List[dict] = []
    fo_open_rows: List[dict] = []
    acc_eq = {}
    acc_fo = {}

    if os.path.exists(path):
        con = sqlite3.connect(path)
        con.row_factory = sqlite3.Row
        try:
            r_eq = con.execute("SELECT * FROM account WHERE id = 1").fetchone()
            if r_eq:
                acc_eq = dict(r_eq)
            trades_rows = [dict(r) for r in con.execute("SELECT * FROM trades ORDER BY id ASC").fetchall()]
            pos_rows = [dict(r) for r in con.execute("SELECT * FROM positions").fetchall()]
        except Exception:
            pass
        try:
            r_fo = con.execute("SELECT * FROM fo_account WHERE id = 1").fetchone()
            if r_fo:
                acc_fo = dict(r_fo)
            fo_closed = [dict(r) for r in con.execute("SELECT * FROM fo_positions WHERE status = 'CLOSED' ORDER BY id ASC").fetchall()]
            fo_open_rows = [dict(r) for r in con.execute("SELECT * FROM fo_positions WHERE status = 'OPEN' ORDER BY id ASC").fetchall()]
        except Exception:
            pass
        con.close()

    # Live unrealized MTM per segment
    mtm_by_seg = {"CNC": 0.0, "MIS": 0.0, "FO": 0.0}
    if pos_rows:
        syms = [p["symbol"] for p in pos_rows]
        qmap = fetch_quotes_batch(syms)
        for p in pos_rows:
            prod = "MIS" if str(p.get("product") or "CNC").upper() == "MIS" else "CNC"
            q = qmap.get(p["symbol"])
            ltp = float(q["price"]) if q and q.get("price") else float(p["avg_price"])
            mtm_by_seg[prod] += (ltp - float(p["avg_price"])) * float(p["quantity"])

    if fo_open_rows:
        try:
            fo_pf = get_options_portfolio()
            mtm_by_seg["FO"] = _safe_float((fo_pf.get("account") or {}).get("unrealisedPnl"), 0.0)
        except Exception:
            mtm_by_seg["FO"] = 0.0

    # Collect normalized ledger events across ALL segments
    ledger: List[dict] = []
    for t in trades_rows:
        prod = "MIS" if str(t.get("product") or "CNC").upper() == "MIS" else "CNC"
        realised = t.get("realised_pnl")
        ch = _safe_float(t.get("charges"))
        # For realised equity trades in portfolio_engine, realised_pnl is net of sell charges; gross = realised + ch
        net_val = _safe_float(realised) if realised is not None else 0.0
        gross_val = (net_val + ch) if realised is not None else 0.0
        ledger.append({
            "date": _parse_iso_date(t.get("executed_at")),
            "segment": prod,
            "symbol": t.get("symbol", ""),
            "side": t.get("side", ""),
            "qty": _safe_float(t.get("quantity")),
            "price": _safe_float(t.get("price")),
            "charges": round(ch, 2),
            "grossPnl": round(gross_val, 2),
            "netPnl": round(net_val, 2),
            "isRealized": realised is not None,
            "timestamp": t.get("executed_at", ""),
        })

    for fp in fo_closed:
        ch = _safe_float(fp.get("entry_charges"))
        net_val = _safe_float(fp.get("realised_pnl"))
        gross_val = net_val + ch
        qty = int(fp.get("lots") or 1) * int(fp.get("lot_size") or 1)
        ledger.append({
            "date": _parse_iso_date(fp.get("closed_at") or fp.get("opened_at")),
            "segment": "FO",
            "symbol": f"{fp.get('symbol')} {int(fp.get('strike') or 0)} {fp.get('opt_type')}",
            "side": fp.get("action", ""),
            "qty": qty,
            "price": _safe_float(fp.get("exit_price") or fp.get("entry_price")),
            "charges": round(ch, 2),
            "grossPnl": round(gross_val, 2),
            "netPnl": round(net_val, 2),
            "isRealized": True,
            "timestamp": fp.get("closed_at") or fp.get("opened_at") or "",
        })

    # Segment summary totals (always returned for side-by-side comparison cards!)
    seg_totals: Dict[str, dict] = {}
    for s in ("CNC", "MIS", "FO", "ALL"):
        rows = ledger if s == "ALL" else [e for e in ledger if e["segment"] == s]
        closed = [e for e in rows if e["isRealized"]]
        gross = sum(e["grossPnl"] for e in closed)
        charges = sum(e["charges"] for e in rows)
        net_realized = sum(e["netPnl"] for e in closed)
        mtm = sum(mtm_by_seg.values()) if s == "ALL" else mtm_by_seg[s]
        wins = sum(1 for e in closed if e["netPnl"] > 0)
        losses = sum(1 for e in closed if e["netPnl"] < 0)
        seg_totals[s] = {
            "segment": s,
            "grossRealized": round(gross, 2),
            "charges": round(charges, 2),
            "netRealized": round(net_realized, 2),
            "openMtm": round(mtm, 2),
            "totalPnl": round(net_realized + mtm, 2),
            "tradesCount": len(rows),
            "closedCount": len(closed),
            "winCount": wins,
            "lossCount": losses,
            "winRatePct": round(wins / max(len(closed), 1) * 100.0, 1) if closed else 0.0,
        }

    # Filter ledger for the active segment
    active_ledger = ledger if seg_filter == "ALL" else [e for e in ledger if e["segment"] == seg_filter]

    # Aggregate day-wise
    daily_map: Dict[str, dict] = defaultdict(lambda: {
        "date": "",
        "grossPnl": 0.0,
        "charges": 0.0,
        "netPnl": 0.0,
        "tradesCount": 0,
        "closedCount": 0,
        "winCount": 0,
        "lossCount": 0,
        "cncNet": 0.0,
        "misNet": 0.0,
        "foNet": 0.0,
    })

    for e in active_ledger:
        d = daily_map[e["date"]]
        d["date"] = e["date"]
        d["tradesCount"] += 1
        d["charges"] += e["charges"]
        if e["isRealized"]:
            d["closedCount"] += 1
            d["grossPnl"] += e["grossPnl"]
            d["netPnl"] += e["netPnl"]
            if e["netPnl"] > 0:
                d["winCount"] += 1
            elif e["netPnl"] < 0:
                d["lossCount"] += 1
            if e["segment"] == "CNC":
                d["cncNet"] += e["netPnl"]
            elif e["segment"] == "MIS":
                d["misNet"] += e["netPnl"]
            elif e["segment"] == "FO":
                d["foNet"] += e["netPnl"]

    daily_rows = sorted(daily_map.values(), key=lambda x: x["date"])
    cum = 0.0
    peak = 0.0
    max_dd = 0.0
    for d in daily_rows:
        d["grossPnl"] = round(d["grossPnl"], 2)
        d["charges"] = round(d["charges"], 2)
        d["netPnl"] = round(d["netPnl"], 2)
        d["cncNet"] = round(d["cncNet"], 2)
        d["misNet"] = round(d["misNet"], 2)
        d["foNet"] = round(d["foNet"], 2)
        cum = round(cum + d["netPnl"], 2)
        d["cumulativePnl"] = cum
        peak = max(peak, cum)
        max_dd = min(max_dd, cum - peak)

    # Calendar heatmap for last `days` calendar days (default 90 = ~13 weeks)
    today_dt = datetime.now(IST).date()
    n_days = max(30, min(180, int(days)))
    heatmap = []
    for offset in range(n_days - 1, -1, -1):
        day_dt = today_dt - timedelta(days=offset)
        ds = day_dt.strftime("%Y-%m-%d")
        rec = daily_map.get(ds)
        heatmap.append({
            "date": ds,
            "label": day_dt.strftime("%d %b"),
            "weekday": day_dt.weekday(),
            "netPnl": round(rec["netPnl"], 2) if rec else 0.0,
            "charges": round(rec["charges"], 2) if rec else 0.0,
            "tradesCount": rec["tradesCount"] if rec else 0,
            "hasActivity": rec is not None,
        })

    # Pro Journal Metrics
    closed_active = [e for e in active_ledger if e["isRealized"]]
    wins_list = [e["netPnl"] for e in closed_active if e["netPnl"] > 0]
    losses_list = [e["netPnl"] for e in closed_active if e["netPnl"] < 0]
    sum_wins = sum(wins_list)
    sum_losses = abs(sum(losses_list))
    avg_win = sum_wins / len(wins_list) if wins_list else 0.0
    avg_loss = -sum_losses / len(losses_list) if losses_list else 0.0
    profit_factor = round(sum_wins / sum_losses, 2) if sum_losses > 0 else (99.9 if sum_wins > 0 else 0.0)
    win_rate = (len(wins_list) / len(closed_active) * 100.0) if closed_active else 0.0
    expectancy = (win_rate / 100.0) * avg_win + (1.0 - win_rate / 100.0) * avg_loss if closed_active else 0.0

    best_day = max(daily_rows, key=lambda d: d["netPnl"]) if daily_rows else None
    worst_day = min(daily_rows, key=lambda d: d["netPnl"]) if daily_rows else None
    green_days = sum(1 for d in daily_rows if d["netPnl"] > 0)
    red_days = sum(1 for d in daily_rows if d["netPnl"] < 0)

    return {
        "updatedAt": datetime.now(IST).strftime("%d %b %Y, %H:%M:%S IST"),
        "segment": seg_filter,
        "summary": {
            **seg_totals[seg_filter],
            "profitFactor": profit_factor,
            "expectancyInr": round(expectancy, 2),
            "avgWinInr": round(avg_win, 2),
            "avgLossInr": round(avg_loss, 2),
            "maxDrawdownInr": round(max_dd, 2),
            "greenDays": green_days,
            "redDays": red_days,
            "bestDay": {"date": best_day["date"], "netPnl": best_day["netPnl"]} if best_day else None,
            "worstDay": {"date": worst_day["date"], "netPnl": worst_day["netPnl"]} if worst_day else None,
        },
        "segmentTotals": seg_totals,
        "accounts": {
            "equityInitial": round(_safe_float(acc_eq.get("initial_capital"), 100000.0), 2),
            "equityCash": round(_safe_float(acc_eq.get("cash_balance"), 100000.0), 2),
            "foInitial": round(_safe_float(acc_fo.get("initial_margin"), 200000.0), 2),
            "foCash": round(_safe_float(acc_fo.get("cash_margin"), 200000.0), 2),
        },
        "daily": list(reversed(daily_rows)),  # newest first for ledger table
        "chartSeries": daily_rows,            # oldest -> newest for charts
        "heatmap": heatmap,
        "recentTrades": list(reversed(active_ledger[-60:])),
    }
