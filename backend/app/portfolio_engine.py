from __future__ import annotations

import json
import math
import os
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from .india_data import (
    INDIA_STRESS_SCENARIOS,
    IST,
    calculate_indian_charges,
    format_inr,
    get_symbol_meta,
    normalize_symbol,
)
from .market_service import fetch_chart_df, fetch_india_vix, fetch_quotes_batch
from .news_service import get_sentiment_for_symbols
from .profile_ctx import get_active_profile_id, get_profile_db_path
from .quant_engine import analyze_stock

_DB_LOCK = threading.Lock()
_INITIALIZED_DBS: set = set()


def _conn() -> sqlite3.Connection:
    path = get_profile_db_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    if path not in _INITIALIZED_DBS:
        _ensure_schema(con, path)
    return con


def _ensure_schema(con: sqlite3.Connection, path: str) -> None:
    cur = con.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS account (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            initial_capital REAL NOT NULL DEFAULT 100000.0,
            cash_balance REAL NOT NULL DEFAULT 100000.0,
            include_charges INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS positions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT NOT NULL UNIQUE,
            quantity REAL NOT NULL,
            avg_price REAL NOT NULL,
            stop_loss REAL,
            target_price REAL,
            product TEXT NOT NULL DEFAULT 'CNC',
            strategy TEXT NOT NULL DEFAULT 'Combined Trend+S/R+RSI+SMA',
            entry_date TEXT NOT NULL,
            notes TEXT DEFAULT ''
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS trades (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT NOT NULL,
            side TEXT NOT NULL,
            product TEXT NOT NULL DEFAULT 'CNC',
            quantity REAL NOT NULL,
            price REAL NOT NULL,
            turnover REAL NOT NULL,
            charges REAL NOT NULL,
            net_amount REAL NOT NULL,
            realised_pnl REAL,
            strategy TEXT NOT NULL DEFAULT 'Combined Trend+S/R+RSI+SMA',
            stop_loss REAL,
            target_price REAL,
            plan_followed INTEGER NOT NULL DEFAULT 1,
            mistake_tag TEXT DEFAULT '',
            entry_reason TEXT DEFAULT '',
            key_learning TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'EXECUTED',
            executed_at TEXT NOT NULL
        )
    """)
    con.commit()
    row = cur.execute("SELECT id FROM account WHERE id = 1").fetchone()
    if not row:
        _seed_default_portfolio(con)
    _INITIALIZED_DBS.add(path)


def init_db() -> None:
    with _DB_LOCK:
        con = _conn()
        con.close()


def _seed_default_portfolio(con: sqlite3.Connection) -> None:
    """
    Seeds ₹1,00,000 paper portfolio inspired directly by the reference repository's 5 Indian stocks
    (TCS, INFY, ICICI Bank, Nestle India [fixing NSRGY], Reliance Industries) + realistic journal history.
    """
    now_str = datetime.now(IST).strftime("%Y-%m-%d %H:%M IST")
    cur = con.cursor()
    cur.execute("DELETE FROM positions")
    cur.execute("DELETE FROM trades")
    cur.execute("DELETE FROM account")

    initial_capital = 100000.0
    # Target approximate live prices for realistic seeding; fallback safely if offline
    seed_specs = [
        ("TCS.NS", 6, "Combined Trend+S/R+RSI+SMA", "2026-10-12", "Price reclaimed SMA 50 with RSI > 52 and strong deal pipeline news."),
        ("INFY.NS", 12, "Trend-Based (S/R)", "2026-10-18", "Bounce off swing support zone; staggered IT allocation."),
        ("ICICIBANK.NS", 12, "Combined Trend+S/R+RSI+SMA", "2026-10-25", "Sector leader in private banking; steady higher highs & strong Q2 NII."),
        ("NESTLEIND.NS", 10, "Mean Reversion (BB/RSI)", "2026-11-04", "Fixed from reference repo NSRGY (USD ADR) to NSE INR ticker NESTLEIND.NS."),
        ("RELIANCE.NS", 12, "Breakout + Volume", "2026-11-12", "Energy + Jio telecom diversification near pivot support."),
    ]
    syms = [s[0] for s in seed_specs]
    try:
        qmap = fetch_quotes_batch(syms)
    except Exception:
        qmap = {}

    fallback_prices = {
        "TCS.NS": 2500.0,
        "INFY.NS": 1120.0,
        "ICICIBANK.NS": 1610.0,
        "NESTLEIND.NS": 1300.0,
        "RELIANCE.NS": 1240.0,
    }

    total_invested = 0.0
    total_charges = 0.0

    for i, (sym, qty, strat, dt, note) in enumerate(seed_specs):
        live = float(qmap.get(sym, {}).get("price") or fallback_prices[sym])
        # Realistic entry slightly offset so positions show live mix of gains/losses
        offsets = [-0.032, 0.018, -0.045, -0.014, 0.024]
        entry = round(live * (1.0 + offsets[i]), 2)
        sl = round(entry * 0.94, 2)
        tp = round(entry * 1.12, 2)
        ch = calculate_indian_charges(entry, qty, side="BUY", product="CNC", include_charges=True)
        total_invested += ch["turnover"]
        total_charges += ch["total_charges"]

        cur.execute("""
            INSERT INTO positions (symbol, quantity, avg_price, stop_loss, target_price, product, strategy, entry_date, notes)
            VALUES (?, ?, ?, ?, ?, 'CNC', ?, ?, ?)
        """, (sym, qty, entry, sl, tp, strat, dt, note))

        cur.execute("""
            INSERT INTO trades (symbol, side, product, quantity, price, turnover, charges, net_amount, realised_pnl, strategy, stop_loss, target_price, plan_followed, mistake_tag, entry_reason, key_learning, status, executed_at)
            VALUES (?, 'BUY', 'CNC', ?, ?, ?, ?, ?, NULL, ?, ?, ?, 1, '', ?, 'Pre-planned SL/Target with disciplined sizing.', 'OPEN', ?)
        """, (sym, qty, entry, ch["turnover"], ch["total_charges"], ch["turnover"] + ch["total_charges"], strat, sl, tp, note, f"{dt} 10:15 IST"))

    # Add 4 historical closed trades illustrating discipline & the reference repo's classic risk lesson
    closed_samples = [
        ("HDFCBANK.NS", 10, 845.0, 872.0, "Combined Trend+S/R+RSI+SMA", 1, "", "Reclaimed SMA 50 near support with bullish engulfing.", "Waiting for candle close improved entry accuracy.", "2026-09-14 14:20 IST"),
        ("ITC.NS", 25, 432.0, 446.5, "RSI Mean Reversion", 1, "", "Oversold RSI(29) rebound at strong demand zone.", "Defensive FMCG cushion lowers portfolio volatility.", "2026-09-29 11:10 IST"),
        ("SBIN.NS", 12, 815.0, 830.0, "Trend-Based (S/R)", 1, "Early Exit", "Clean breakout above R1 with rising OBV.", "Took profit too early before Target 1.", "2026-10-08 13:45 IST"),
        ("TATAMOTORS.NS", 12, 920.0, 876.0, "RSI Only (Unfiltered)", 0, "No Stop-Loss", "Bought on raw RSI dip without checking ADX downtrend.", "Single unfiltered loss wiped out 2 small wins — always enforce SL & ADX regime!", "2026-10-21 15:05 IST"),
    ]
    realised_sum = 0.0
    for sym, qty, buy_p, sell_p, strat, followed, mistake, reason, learning, ts in closed_samples:
        ch_b = calculate_indian_charges(buy_p, qty, "BUY", "CNC", True)
        ch_s = calculate_indian_charges(sell_p, qty, "SELL", "CNC", True)
        pnl = round((sell_p - buy_p) * qty - ch_b["total_charges"] - ch_s["total_charges"], 2)
        realised_sum += pnl
        cur.execute("""
            INSERT INTO trades (symbol, side, product, quantity, price, turnover, charges, net_amount, realised_pnl, strategy, stop_loss, target_price, plan_followed, mistake_tag, entry_reason, key_learning, status, executed_at)
            VALUES (?, 'SELL', 'CNC', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'CLOSED', ?)
        """, (sym, qty, sell_p, ch_s["turnover"], ch_s["total_charges"], ch_s["turnover"] - ch_s["total_charges"], pnl, strat, round(buy_p * 0.95, 2), round(buy_p * 1.10, 2), followed, mistake, reason, learning, ts))

    cash_balance = round(initial_capital - total_invested - total_charges + realised_sum, 2)
    if cash_balance < 2000:
        cash_balance = 12500.0
        initial_capital = round(total_invested + total_charges - realised_sum + cash_balance, 2)

    cur.execute("""
        INSERT INTO account (id, initial_capital, cash_balance, include_charges, created_at)
        VALUES (1, ?, ?, 1, ?)
    """, (initial_capital, cash_balance, now_str))
    con.commit()


def reset_account(initial_capital: float = 100000.0, load_demo: bool = True) -> dict:
    with _DB_LOCK:
        con = _conn()
        for k in ("active_portfolio_source", "active_portfolio_type", "active_portfolio_updated_at"):
            con.execute("DELETE FROM settings WHERE key = ?", (k,))
        if load_demo:
            _seed_default_portfolio(con)
        else:
            now_str = datetime.now(IST).strftime("%Y-%m-%d %H:%M IST")
            con.execute("DELETE FROM positions")
            con.execute("DELETE FROM trades")
            con.execute("DELETE FROM account")
            con.execute("""
                INSERT INTO account (id, initial_capital, cash_balance, include_charges, created_at)
                VALUES (1, ?, ?, 1, ?)
            """, (float(initial_capital), float(initial_capital), now_str))
            con.commit()
        con.close()
    return {"ok": True, "loadDemo": load_demo}


def replace_portfolio_from_upload(
    holdings: List[dict],
    source_name: str = "Uploaded CSV",
    source_type: str = "csv",
) -> dict:
    """
    Replaces the active default portfolio in SQLite with the uploaded CSV/Excel/Screenshot holdings.
    All tabs (Portfolio & Graphs, Correlation, Scenarios, Stress Tests, Comparison) immediately fit this portfolio
    and sync across all devices sharing this backend.
    """
    if not holdings:
        raise ValueError("No holdings provided")

    clean_list = []
    seen = set()
    for h in holdings[:60]:
        sym = normalize_symbol(h.get("symbol", ""))
        if not sym or sym in seen:
            continue
        seen.add(sym)
        qty = max(0.01, float(h.get("quantity") or 1))
        avg_raw = h.get("avgPrice") or h.get("avg_price")
        avg_p = float(avg_raw) if avg_raw and float(avg_raw) > 0 else None
        clean_list.append({"symbol": sym, "quantity": qty, "avgPrice": avg_p})

    if not clean_list:
        raise ValueError("No valid NSE/BSE symbols found in upload")

    # Fetch live quotes for any holdings missing an average buy price
    missing_syms = [x["symbol"] for x in clean_list if not x["avgPrice"]]
    qmap = fetch_quotes_batch(missing_syms) if missing_syms else {}

    now_ist = datetime.now(IST)
    today = now_ist.strftime("%Y-%m-%d")
    now_str = now_ist.strftime("%d %b %Y, %H:%M IST")
    total_invested = 0.0

    with _DB_LOCK:
        con = _conn()
        con.execute("DELETE FROM positions")
        con.execute("DELETE FROM trades")

        for item in clean_list:
            sym = item["symbol"]
            qty = round(item["quantity"], 4)
            avg_p = item["avgPrice"]
            if not avg_p:
                q_price = float(qmap.get(sym, {}).get("price") or 0.0)
                avg_p = round(q_price, 2) if q_price > 0 else 100.0
            else:
                avg_p = round(avg_p, 2)
            cost = avg_p * qty
            total_invested += cost
            con.execute("""
                INSERT INTO positions (symbol, quantity, avg_price, stop_loss, target_price, product, strategy, entry_date, notes)
                VALUES (?, ?, ?, NULL, NULL, 'CNC', ?, ?, ?)
            """, (sym, qty, avg_p, f"Uploaded ({source_type.upper()})", today, f"Imported from {source_name}"))

        con.execute("DELETE FROM account")
        con.execute("""
            INSERT INTO account (id, initial_capital, cash_balance, include_charges, created_at)
            VALUES (1, ?, 0.0, 1, ?)
        """, (round(max(total_invested, 1.0), 2), now_str))

        con.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('active_portfolio_source', ?)", (source_name,))
        con.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('active_portfolio_type', ?)", (source_type,))
        con.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('active_portfolio_updated_at', ?)", (now_str,))
        con.commit()
        con.close()

    return {
        "ok": True,
        "count": len(clean_list),
        "investedValue": round(total_invested, 2),
        "activeSource": {
            "name": source_name,
            "type": source_type,
            "updatedAt": now_str,
            "count": len(clean_list),
            "isCustom": True,
        },
    }


def get_api_keys() -> Dict[str, str]:
    with _DB_LOCK:
        con = _conn()
        rows = con.execute("SELECT key, value FROM settings").fetchall()
        con.close()
    return {r["key"]: r["value"] for r in rows}


def save_settings(updates: Dict[str, str], include_charges: Optional[bool] = None) -> dict:
    with _DB_LOCK:
        con = _conn()
        for k, v in updates.items():
            if k in {"newsapi", "gnews", "finnhub"}:
                if v is None:
                    continue
                con.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (k, v.strip()))
        if include_charges is not None:
            con.execute("UPDATE account SET include_charges = ? WHERE id = 1", (1 if include_charges else 0,))
        con.commit()
        con.close()
    return {"ok": True}


def get_account_state() -> dict:
    with _DB_LOCK:
        con = _conn()
        acc = dict(con.execute("SELECT * FROM account WHERE id = 1").fetchone())
        positions = [dict(r) for r in con.execute("SELECT * FROM positions ORDER BY symbol").fetchall()]
        trades = [dict(r) for r in con.execute("SELECT * FROM trades ORDER BY id DESC").fetchall()]
        con.close()
    return {"account": acc, "positions": positions, "trades": trades}


def execute_paper_trade(
    symbol: str,
    side: str,
    quantity: float,
    price: Optional[float] = None,
    product: str = "CNC",
    stop_loss: Optional[float] = None,
    target_price: Optional[float] = None,
    strategy: str = "Combined Trend+S/R+RSI+SMA",
    entry_reason: str = "",
    plan_followed: bool = True,
    mistake_tag: str = "",
    key_learning: str = "",
) -> dict:
    sym = normalize_symbol(symbol)
    side_u = side.upper()
    prod_u = product.upper()
    qty = float(quantity)
    if qty <= 0:
        raise ValueError("Quantity must be greater than 0")
    if side_u not in {"BUY", "SELL"}:
        raise ValueError("Side must be BUY or SELL")

    if price is None or price <= 0:
        q = fetch_quotes_batch([sym]).get(sym, {})
        price = float(q.get("price") or 0.0)
        if price <= 0:
            raise ValueError(f"Could not fetch live market price for {sym}")
    price = round(float(price), 2)

    with _DB_LOCK:
        con = _conn()
        acc = dict(con.execute("SELECT * FROM account WHERE id = 1").fetchone())
        include_charges = bool(acc["include_charges"])
        ch = calculate_indian_charges(price, qty, side_u, prod_u, include_charges)
        now_str = datetime.now(IST).strftime("%Y-%m-%d %H:%M IST")
        pos = con.execute("SELECT * FROM positions WHERE symbol = ?", (sym,)).fetchone()

        if side_u == "BUY":
            needed = ch["turnover"] + ch["total_charges"]
            if needed > acc["cash_balance"] + 0.01:
                con.close()
                raise ValueError(f"Insufficient virtual cash. Required {format_inr(needed)}, available {format_inr(acc['cash_balance'])}.")
            new_cash = round(acc["cash_balance"] - needed, 2)
            con.execute("UPDATE account SET cash_balance = ? WHERE id = 1", (new_cash,))

            if pos:
                old_qty = float(pos["quantity"])
                new_qty = old_qty + qty
                new_avg = (old_qty * float(pos["avg_price"]) + qty * price) / new_qty
                con.execute("""
                    UPDATE positions SET quantity=?, avg_price=?, stop_loss=COALESCE(?, stop_loss),
                    target_price=COALESCE(?, target_price), strategy=?, notes=? WHERE symbol=?
                """, (new_qty, round(new_avg, 2), stop_loss, target_price, strategy, entry_reason or pos["notes"], sym))
            else:
                con.execute("""
                    INSERT INTO positions (symbol, quantity, avg_price, stop_loss, target_price, product, strategy, entry_date, notes)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (sym, qty, price, stop_loss, target_price, prod_u, strategy, datetime.now(IST).strftime("%Y-%m-%d"), entry_reason))

            con.execute("""
                INSERT INTO trades (symbol, side, product, quantity, price, turnover, charges, net_amount, realised_pnl, strategy, stop_loss, target_price, plan_followed, mistake_tag, entry_reason, key_learning, status, executed_at)
                VALUES (?, 'BUY', ?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, ?, ?, ?, 'OPEN', ?)
            """, (sym, prod_u, qty, price, ch["turnover"], ch["total_charges"], needed, strategy, stop_loss, target_price, 1 if plan_followed else 0, mistake_tag, entry_reason, key_learning, now_str))
            realised = None
        else:
            if not pos or float(pos["quantity"]) < qty - 1e-6:
                avail = float(pos["quantity"]) if pos else 0.0
                con.close()
                raise ValueError(f"Insufficient holding quantity for {sym}. Available: {avail:g}")
            old_qty = float(pos["quantity"])
            avg_p = float(pos["avg_price"])
            buy_ch_est = calculate_indian_charges(avg_p, qty, "BUY", prod_u, include_charges)["total_charges"]
            proceeds = ch["turnover"] - ch["total_charges"]
            realised = round((price - avg_p) * qty - ch["total_charges"] - buy_ch_est, 2)
            new_cash = round(acc["cash_balance"] + proceeds, 2)
            con.execute("UPDATE account SET cash_balance = ? WHERE id = 1", (new_cash,))

            rem = old_qty - qty
            if rem <= 1e-6:
                con.execute("DELETE FROM positions WHERE symbol = ?", (sym,))
            else:
                con.execute("UPDATE positions SET quantity = ? WHERE symbol = ?", (round(rem, 4), sym))

            con.execute("""
                INSERT INTO trades (symbol, side, product, quantity, price, turnover, charges, net_amount, realised_pnl, strategy, stop_loss, target_price, plan_followed, mistake_tag, entry_reason, key_learning, status, executed_at)
                VALUES (?, 'SELL', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'CLOSED', ?)
            """, (sym, prod_u, qty, price, ch["turnover"], ch["total_charges"], proceeds, realised, strategy or pos["strategy"], pos["stop_loss"], pos["target_price"], 1 if plan_followed else 0, mistake_tag, entry_reason or pos["notes"], key_learning, now_str))

        con.commit()
        con.close()

    return {
        "ok": True,
        "symbol": sym,
        "side": side_u,
        "quantity": qty,
        "price": price,
        "charges": ch,
        "realisedPnl": realised,
        "cashBalance": new_cash,
    }


def upsert_holding_direct(symbol: str, quantity: float, avg_price: float, stop_loss: Optional[float] = None, target_price: Optional[float] = None, strategy: str = "Manual Import") -> dict:
    """Allows importing your OWN real portfolio holdings directly for full analytics & scenario deduction."""
    sym = normalize_symbol(symbol)
    qty = float(quantity)
    avg_p = float(avg_price)
    if qty <= 0 or avg_p <= 0:
        raise ValueError("Quantity and average price must be positive")
    with _DB_LOCK:
        con = _conn()
        pos = con.execute("SELECT id FROM positions WHERE symbol = ?", (sym,)).fetchone()
        today = datetime.now(IST).strftime("%Y-%m-%d")
        if pos:
            con.execute("""
                UPDATE positions SET quantity=?, avg_price=?, stop_loss=?, target_price=?, strategy=? WHERE symbol=?
            """, (qty, round(avg_p, 2), stop_loss, target_price, strategy, sym))
        else:
            con.execute("""
                INSERT INTO positions (symbol, quantity, avg_price, stop_loss, target_price, product, strategy, entry_date, notes)
                VALUES (?, ?, ?, ?, ?, 'CNC', ?, ?, 'Imported for analysis')
            """, (sym, qty, round(avg_p, 2), stop_loss, target_price, strategy, today))
        con.commit()
        con.close()
    return {"ok": True, "symbol": sym}


def delete_holding(symbol: str) -> dict:
    sym = normalize_symbol(symbol)
    with _DB_LOCK:
        con = _conn()
        con.execute("DELETE FROM positions WHERE symbol = ?", (sym,))
        con.commit()
        con.close()
    return {"ok": True, "symbol": sym}


def update_demo_capital(amount: float, mode: str = "set_cash") -> dict:
    """
    Update Equity paper trading demo cash/capital WITHOUT wiping holdings or trade history!
    mode:
      - 'set_cash': sets available cash_balance to `amount`
      - 'add_cash': adds `amount` (can be negative to withdraw) to cash_balance & initial_capital
      - 'set_initial': updates initial_capital baseline only
    """
    amt = float(amount)
    mode_l = mode.lower().strip()
    with _DB_LOCK:
        con = _conn()
        acc = dict(con.execute("SELECT * FROM account WHERE id = 1").fetchone())
        cur_cash = float(acc["cash_balance"])
        cur_init = float(acc["initial_capital"])
        if mode_l == "add_cash":
            new_cash = max(0.0, round(cur_cash + amt, 2))
            new_init = max(0.0, round(cur_init + amt, 2))
        elif mode_l == "set_initial":
            new_cash = cur_cash
            new_init = max(1000.0, round(amt, 2))
        else:  # set_cash
            if amt < 0:
                raise ValueError("Demo cash balance cannot be negative.")
            delta = amt - cur_cash
            new_cash = round(amt, 2)
            new_init = max(new_cash, round(cur_init + delta, 2))
        con.execute("UPDATE account SET initial_capital = ?, cash_balance = ? WHERE id = 1", (new_init, new_cash))
        con.commit()
        con.close()
    return {"ok": True, "initialCapital": new_init, "cashBalance": new_cash, "mode": mode_l}


def delete_trade(trade_id: int) -> dict:
    """Delete an individual paper trade entry from the trading journal."""
    with _DB_LOCK:
        con = _conn()
        row = con.execute("SELECT id, symbol FROM trades WHERE id = ?", (int(trade_id),)).fetchone()
        if not row:
            con.close()
            raise ValueError(f"Trade #{trade_id} not found.")
        con.execute("DELETE FROM trades WHERE id = ?", (int(trade_id),))
        con.commit()
        con.close()
    return {"ok": True, "deletedTradeId": int(trade_id), "symbol": row["symbol"]}


def square_off_holding(symbol: str, exit_price: Optional[float] = None) -> dict:
    """1-click Square Off of an entire open equity holding at live LTP (logs realised P&L + Indian charges!)."""
    sym = normalize_symbol(symbol)
    with _DB_LOCK:
        con = _conn()
        row = con.execute("SELECT * FROM positions WHERE symbol = ?", (sym,)).fetchone()
        con.close()
    if not row:
        raise ValueError(f"No open holding found for {sym}.")
    p = dict(row)
    qty = float(p["quantity"])
    px = float(exit_price) if (exit_price is not None and float(exit_price) > 0) else 0.0
    if px <= 0:
        from .market_service import fetch_quotes_batch
        q = fetch_quotes_batch([sym]).get(sym)
        px = float(q["price"]) if q and q.get("price") else float(p["avg_price"])
    return execute_paper_trade(
        symbol=sym,
        side="SELL",
        quantity=qty,
        price=px,
        product=p.get("product") or "CNC",
        strategy=p.get("strategy") or "Square Off",
        entry_reason="1-click Square Off from Portfolio / Paper Trade",
    )


def analyze_full_portfolio(horizon_days: int = 30) -> dict:
    state = get_account_state()
    acc = state["account"]
    raw_positions = state["positions"]
    trades = state["trades"]
    api_keys = get_api_keys()
    india_vix = fetch_india_vix()

    syms = [p["symbol"] for p in raw_positions]
    qmap = fetch_quotes_batch(syms) if syms else {}
    # Sort top 10 holdings by value for fast live news enrichment on large CSV portfolios
    syms_by_val = sorted(
        syms,
        key=lambda s: float(next((p["quantity"] for p in raw_positions if p["symbol"] == s), 1)) * float(qmap.get(s, {}).get("price") or 1),
        reverse=True,
    )
    sent_map = get_sentiment_for_symbols(syms_by_val[:10], api_keys) if syms_by_val else {}

    # Fetch 1y history for each holding + NIFTY 50 in parallel
    hist_map: Dict[str, Tuple[pd.DataFrame, dict]] = {}
    fetch_syms = list(dict.fromkeys(syms + ["^NSEI"]))
    with ThreadPoolExecutor(max_workers=min(3, len(fetch_syms))) as ex:
        futs = {ex.submit(fetch_chart_df, s, "1y", "1d", True): s for s in fetch_syms}
        for fut in as_completed(futs):
            sym = futs[fut]
            try:
                hist_map[sym] = fut.result()
            except Exception:
                pass

    # Enrich holdings + run quant engine on each position
    holdings = []
    invested_value = 0.0
    market_value = 0.0
    day_pnl_total = 0.0
    sector_totals: Dict[str, float] = {}
    position_analyses: Dict[str, dict] = {}

    for p in raw_positions:
        sym = p["symbol"]
        meta_info = get_symbol_meta(sym)
        q = qmap.get(sym, {})
        ltp = float(q.get("price") or p["avg_price"])
        prev = float(q.get("previousClose") or ltp)
        qty = float(p["quantity"])
        avg_p = float(p["avg_price"])
        cost = avg_p * qty
        val = ltp * qty
        pnl = val - cost
        pnl_pct = (pnl / cost * 100.0) if cost else 0.0
        day_pnl = (ltp - prev) * qty

        invested_value += cost
        market_value += val
        day_pnl_total += day_pnl
        sec = meta_info["sector"]
        sector_totals[sec] = sector_totals.get(sec, 0.0) + val

        sent = sent_map.get(sym, {"score": 0.0, "label": "Neutral", "total": 0})
        analysis_summary = None
        if sym in hist_map:
            df_s, meta_s = hist_map[sym]
            try:
                full_a = analyze_stock(sym, df_s, meta_s, {"sentiment": sent}, india_vix)
                position_analyses[sym] = full_a
                analysis_summary = {
                    "verdict": full_a["ensemble"]["verdict"],
                    "bias": full_a["ensemble"]["bias"],
                    "score": full_a["ensemble"]["score"],
                    "confidencePct": full_a["ensemble"]["confidencePct"],
                    "mostProbable": full_a["ensemble"]["mostProbableScenario"],
                    "regime": full_a["regime"]["label"],
                    "rsi14": full_a["snapshot"]["rsi14"],
                    "adx14": full_a["snapshot"]["adx14"],
                    "nearestSupport": full_a["supportResistance"]["nearestSupport"],
                    "nearestResistance": full_a["supportResistance"]["nearestResistance"],
                    "suggestedSL": full_a["ensemble"]["tradePlan"]["stopLoss"],
                    "suggestedTarget": full_a["ensemble"]["tradePlan"]["target1"],
                    "accuracyEnhancedPct": full_a["backtest"]["enhanced"]["directionalAccuracyPct"] if full_a["backtest"].get("available") else None,
                    "accuracyBaselinePct": full_a["backtest"]["baseline"]["directionalAccuracyPct"] if full_a["backtest"].get("available") else None,
                    "expected30dReturnPct": full_a["monteCarlo"]["expectedReturnPct"],
                }
            except Exception:
                pass

        holdings.append({
            "symbol": sym,
            "short": meta_info["short"],
            "name": meta_info["name"],
            "sector": sec,
            "exchange": meta_info["exchange"],
            "quantity": qty,
            "avgPrice": round(avg_p, 2),
            "ltp": round(ltp, 2),
            "previousClose": round(prev, 2),
            "costValue": round(cost, 2),
            "marketValue": round(val, 2),
            "pnl": round(pnl, 2),
            "pnlPct": round(pnl_pct, 2),
            "dayPnl": round(day_pnl, 2),
            "dayChangePct": round((ltp - prev) / max(prev, 1e-6) * 100.0, 2),
            "stopLoss": p["stop_loss"],
            "targetPrice": p["target_price"],
            "strategy": p["strategy"],
            "entryDate": p["entry_date"],
            "notes": p["notes"],
            "sentiment": sent,
            "signal": analysis_summary,
            "refRepo": bool(meta_info.get("ref_repo")),
            "note": meta_info.get("note"),
        })

    # Add weights
    for h in holdings:
        h["weightPct"] = round((h["marketValue"] / market_value * 100.0) if market_value > 0 else 0.0, 2)

    cash = float(acc["cash_balance"])
    total_equity = round(market_value + cash, 2)
    initial_capital = float(acc["initial_capital"])
    unrealised_pnl = round(market_value - invested_value, 2)

    closed_trades = [t for t in trades if t["status"] == "CLOSED" and t["realised_pnl"] is not None]
    realised_pnl = round(sum(float(t["realised_pnl"]) for t in closed_trades), 2)
    net_pnl = round(realised_pnl + unrealised_pnl, 2)
    net_pnl_pct = round((net_pnl / initial_capital * 100.0) if initial_capital > 0 else 0.0, 2)
    total_charges_paid = round(sum(float(t["charges"]) for t in trades), 2)

    # Trade Journal Statistics (directly addressing reference repo's 80% win rate / negative P&L lesson!)
    wins = [float(t["realised_pnl"]) for t in closed_trades if float(t["realised_pnl"]) > 0]
    losses = [float(t["realised_pnl"]) for t in closed_trades if float(t["realised_pnl"]) <= 0]
    win_rate = round(len(wins) / len(closed_trades) * 100.0, 1) if closed_trades else 0.0
    avg_win = round(float(np.mean(wins)), 2) if wins else 0.0
    avg_loss = round(float(np.mean(losses)), 2) if losses else 0.0
    profit_factor = round(sum(wins) / abs(sum(losses)), 2) if losses and abs(sum(losses)) > 0 else (9.9 if wins else 0.0)
    expectancy = round(((win_rate / 100.0) * avg_win) + ((1.0 - win_rate / 100.0) * avg_loss), 2) if closed_trades else 0.0
    plan_followed_pct = round(sum(1 for t in trades if t["plan_followed"]) / len(trades) * 100.0, 1) if trades else 100.0

    # Sector allocation & HHI
    sectors = []
    hhi = 0.0
    for sec, val in sorted(sector_totals.items(), key=lambda x: -x[1]):
        pct = (val / market_value * 100.0) if market_value > 0 else 0.0
        hhi += pct * pct
        sectors.append({"sector": sec, "value": round(val, 2), "weightPct": round(pct, 2)})
    # Normalized diversification score (0-100)
    diversification_score = round(max(0.0, min(100.0, (1.0 - (hhi / 10000.0)) * 115.0)), 1) if holdings else 0.0

    # Strategy performance breakdown
    strat_map: Dict[str, dict] = {}
    for t in closed_trades:
        st = t["strategy"] or "Unspecified"
        s = strat_map.setdefault(st, {"strategy": st, "trades": 0, "wins": 0, "pnl": 0.0})
        s["trades"] += 1
        p_val = float(t["realised_pnl"])
        s["pnl"] = round(s["pnl"] + p_val, 2)
        if p_val > 0:
            s["wins"] += 1
    strategy_breakdown = []
    for st in strat_map.values():
        st["winRatePct"] = round(st["wins"] / st["trades"] * 100.0, 1) if st["trades"] else 0.0
        strategy_breakdown.append(st)

    # Quantitative Portfolio Risk, Correlation, Equity Curve & Correlated Monte Carlo
    equity_curve = []
    drawdown_curve = []
    correlation_matrix = {"symbols": [], "matrix": []}
    risk_return_points = []
    risk_metrics = {
        "annualizedVolatilityPct": 0.0,
        "sharpeRatio": 0.0,
        "sortinoRatio": 0.0,
        "maxDrawdownPct": 0.0,
        "betaVsNifty": 1.0,
        "var95DailyInr": 0.0,
        "cvar95DailyInr": 0.0,
        "portfolioReturn1yPct": 0.0,
        "niftyReturn1yPct": 0.0,
        "alphaVsNiftyPct": 0.0,
    }
    mc_portfolio = {"available": False, "fan": [], "scenarios": []}
    weighted_news_score = 0.0
    weighted_ensemble_score = 0.0
    avg_accuracy_base = []
    avg_accuracy_enh = []

    if holdings and market_value > 0:
        # Align historical close prices across holdings + NIFTY 50
        close_dict = {}
        for h in holdings:
            sym = h["symbol"]
            if sym in hist_map:
                df_s = hist_map[sym][0]
                s_ser = pd.Series(df_s["close"].values, index=df_s["time"].values, name=sym)
                close_dict[sym] = s_ser
        if "^NSEI" in hist_map:
            df_n = hist_map["^NSEI"][0]
            close_dict["^NSEI"] = pd.Series(df_n["close"].values, index=df_n["time"].values, name="^NSEI")

        aligned = pd.DataFrame(close_dict).dropna(how="any")
        active_syms = [h["symbol"] for h in holdings if h["symbol"] in aligned.columns]

        if len(aligned) >= 40 and active_syms:
            rets = aligned[active_syms].pct_change().dropna()
            w_raw = np.array([next(h["marketValue"] for h in holdings if h["symbol"] == s) for s in active_syms], dtype=float)
            w = w_raw / w_raw.sum()

            port_rets = np.sum(rets.values * w, axis=1)
            # Annualized stats (252 Indian trading days, 6.8% Indian G-Sec / T-Bill risk-free rate)
            rf_annual = 0.068
            rf_daily = rf_annual / 252.0
            ann_ret = float(np.mean(port_rets) * 252.0)
            ann_vol = float(np.std(port_rets, ddof=1) * math.sqrt(252.0))
            downside = port_rets[port_rets < rf_daily] - rf_daily
            downside_std = float(np.std(downside, ddof=1) * math.sqrt(252.0)) if len(downside) > 2 else ann_vol

            sharpe = (ann_ret - rf_annual) / max(ann_vol, 1e-6)
            sortino = (ann_ret - rf_annual) / max(downside_std, 1e-6)

            # Equity curve indexed to ₹1,00,000 vs NIFTY 50
            eq_idx = 100000.0 * np.cumprod(1.0 + port_rets)
            eq_dates = rets.index.tolist()
            peaks = np.maximum.accumulate(eq_idx)
            dd_pct = (eq_idx - peaks) / peaks * 100.0
            max_dd = float(dd_pct.min())

            nifty_idx = None
            nifty_ann_ret = 0.0
            beta = 1.0
            if "^NSEI" in aligned.columns:
                n_rets = aligned["^NSEI"].pct_change().dropna().values
                nifty_idx = 100000.0 * np.cumprod(1.0 + n_rets)
                nifty_ann_ret = float(np.mean(n_rets) * 252.0)
                cov_pn = np.cov(port_rets, n_rets)[0, 1]
                var_n = np.var(n_rets, ddof=1)
                beta = float(cov_pn / max(var_n, 1e-9))

            # VaR / CVaR (historical 95%)
            q5 = float(np.percentile(port_rets, 5))
            tail = port_rets[port_rets <= q5]
            cvar5 = float(np.mean(tail)) if len(tail) else q5

            port_1y_ret = float((eq_idx[-1] / 100000.0 - 1.0) * 100.0)
            nifty_1y_ret = float((nifty_idx[-1] / 100000.0 - 1.0) * 100.0) if nifty_idx is not None else 0.0

            risk_metrics = {
                "annualizedVolatilityPct": round(ann_vol * 100.0, 2),
                "sharpeRatio": round(sharpe, 2),
                "sortinoRatio": round(sortino, 2),
                "maxDrawdownPct": round(max_dd, 2),
                "betaVsNifty": round(beta, 2),
                "var95DailyInr": round(abs(q5) * market_value, 2),
                "cvar95DailyInr": round(abs(cvar5) * market_value, 2),
                "portfolioReturn1yPct": round(port_1y_ret, 2),
                "niftyReturn1yPct": round(nifty_1y_ret, 2),
                "alphaVsNiftyPct": round((ann_ret - (rf_annual + beta * (nifty_ann_ret - rf_annual))) * 100.0, 2),
            }

            # Downsample curve smoothly for UI (keep every point up to ~180)
            step = max(1, len(eq_dates) // 160)
            for idx in range(0, len(eq_dates), step):
                equity_curve.append({
                    "date": eq_dates[idx],
                    "portfolio": round(float(eq_idx[idx]), 2),
                    "nifty50": round(float(nifty_idx[idx]), 2) if nifty_idx is not None else None,
                })
                drawdown_curve.append({
                    "date": eq_dates[idx],
                    "drawdownPct": round(float(dd_pct[idx]), 2),
                })

            # Correlation Matrix (top 10 holdings by value so heatmap stays crisp on large CSVs!)
            top_corr_syms = active_syms[:10]
            corr_df = rets[top_corr_syms].corr().round(2)
            short_labels = [get_symbol_meta(s)["short"] for s in top_corr_syms]
            correlation_matrix = {
                "symbols": short_labels,
                "matrix": corr_df.values.tolist(),
            }

            # Risk-Return Scatter Points
            for s, weight in zip(active_syms, w):
                s_arr = rets[s].values
                s_ret = float(np.mean(s_arr) * 252.0 * 100.0)
                s_vol = float(np.std(s_arr, ddof=1) * math.sqrt(252.0) * 100.0)
                risk_return_points.append({
                    "label": get_symbol_meta(s)["short"],
                    "type": "stock",
                    "riskPct": round(s_vol, 2),
                    "returnPct": round(s_ret, 2),
                    "weightPct": round(float(weight * 100.0), 1),
                })
            risk_return_points.append({
                "label": "YOUR PORTFOLIO",
                "type": "portfolio",
                "riskPct": round(ann_vol * 100.0, 2),
                "returnPct": round(ann_ret * 100.0, 2),
                "weightPct": 100.0,
            })
            if "^NSEI" in aligned.columns:
                n_arr = aligned["^NSEI"].pct_change().dropna().values
                risk_return_points.append({
                    "label": "NIFTY 50",
                    "type": "benchmark",
                    "riskPct": round(float(np.std(n_arr, ddof=1) * math.sqrt(252.0) * 100.0), 2),
                    "returnPct": round(float(np.mean(n_arr) * 252.0 * 100.0), 2),
                    "weightPct": 0.0,
                })

            # Weighted News & Ensemble scores
            for h in holdings:
                wt = h["weightPct"] / 100.0
                weighted_news_score += (h["sentiment"]["score"] if h["sentiment"] else 0.0) * wt
                if h["symbol"] in position_analyses:
                    pa = position_analyses[h["symbol"]]
                    weighted_ensemble_score += pa["ensemble"]["score"] * wt
                    if pa["backtest"].get("available"):
                        avg_accuracy_base.append(pa["backtest"]["baseline"]["directionalAccuracyPct"])
                        avg_accuracy_enh.append(pa["backtest"]["enhanced"]["directionalAccuracyPct"])

            # Correlated Cholesky Monte Carlo Simulation (1,000 paths!)
            cov_mat = np.cov(rets.values.T)
            if cov_mat.ndim == 0:
                cov_mat = np.array([[float(cov_mat)]])
            # Regularize covariance matrix for numerical stability
            cov_mat = cov_mat + np.eye(len(active_syms)) * 1e-7
            vix_scale = max(0.85, min(1.45, india_vix / 14.5))
            scaled_cov = cov_mat * (vix_scale ** 2)
            L = np.linalg.cholesky(scaled_cov)

            # Historical mean + mild shrinkage toward ensemble tilt
            hist_mu = np.mean(rets.values, axis=0)
            tilt_vec = np.array([
                (position_analyses[s]["ensemble"]["score"] * 0.0012 if s in position_analyses else 0.0)
                for s in active_syms
            ])
            mu_vec = 0.55 * hist_mu + 0.45 * tilt_vec

            n_paths = 1000
            h_days = max(15, min(90, int(horizon_days)))
            rng = np.random.default_rng(2026)
            # Generate correlated Student-t shocks (captures fat-tailed Indian market moves!)
            z = rng.standard_normal((n_paths, h_days, len(active_syms)))
            chi = rng.chisquare(df=7, size=(n_paths, h_days, 1))
            t_scale = np.sqrt(5.0 / chi)
            corr_shocks = (z * t_scale) @ L.T
            sim_asset_rets = mu_vec + corr_shocks
            sim_port_rets = np.sum(sim_asset_rets * w, axis=2)
            sim_port_rets = np.clip(sim_port_rets, -0.25, 0.25)

            port_paths = market_value * np.cumprod(1.0 + sim_port_rets, axis=1)
            port_paths = np.column_stack([np.full(n_paths, market_value), port_paths])

            # Total equity paths (add cash reserve)
            total_paths = port_paths + cash

            p5 = np.percentile(total_paths, 5, axis=0)
            p25 = np.percentile(total_paths, 25, axis=0)
            p50 = np.percentile(total_paths, 50, axis=0)
            p75 = np.percentile(total_paths, 75, axis=0)
            p95 = np.percentile(total_paths, 95, axis=0)

            fan = []
            for day in range(h_days + 1):
                fan.append({
                    "day": day,
                    "p5": round(float(p5[day]), 2),
                    "p25": round(float(p25[day]), 2),
                    "p50": round(float(p50[day]), 2),
                    "p75": round(float(p75[day]), 2),
                    "p95": round(float(p95[day]), 2),
                })

            final_vals = total_paths[:, -1]
            gain_pcts = (final_vals - total_equity) / max(total_equity, 1e-6) * 100.0
            prob_profit = float(np.mean(final_vals > total_equity) * 100.0)
            prob_bull = int(round(float(np.mean(gain_pcts >= 3.0) * 100.0)))
            prob_bear = int(round(float(np.mean(gain_pcts <= -3.0) * 100.0)))
            # Blend empirical MC probabilities with live ensemble + news sentiment
            shift = int(round((weighted_ensemble_score * 10.0) + (weighted_news_score * 5.0)))
            prob_bull = max(10, min(68, prob_bull + shift))
            prob_bear = max(10, min(65, prob_bear - shift))
            if prob_bull + prob_bear > 86:
                scale_pb = 86 / (prob_bull + prob_bear)
                prob_bull = int(round(prob_bull * scale_pb))
                prob_bear = int(round(prob_bear * scale_pb))
            prob_base = 100 - prob_bull - prob_bear

            bull_val = round(float(np.percentile(final_vals, 82)), 2)
            base_val = round(float(np.percentile(final_vals, 50)), 2)
            bear_val = round(float(np.percentile(final_vals, 18)), 2)

            # Determine deduced most probable scenario
            if prob_bull >= prob_base and prob_bull >= prob_bear:
                most_prob_id = "bull"
                most_prob_title = "Bullish Expansion / Uptrend"
            elif prob_bear >= prob_base and prob_bear >= prob_bull:
                most_prob_id = "bear"
                most_prob_title = "Bearish Pullback / Risk-Off"
            else:
                most_prob_id = "base"
                most_prob_title = "Moderate Drift / Consolidation"

            rationale_bits = [
                f"India VIX is at {india_vix:.2f} ({'calm' if india_vix < 15 else 'moderate' if india_vix < 20 else 'elevated volatility'} regime).",
                f"Portfolio beta vs NIFTY 50 is {beta:.2f} with annualized volatility of {ann_vol*100:.1f}%.",
                f"Weighted multi-factor technical ensemble scores {weighted_ensemble_score:+.2f} and live Indian news sentiment scores {weighted_news_score:+.2f}.",
                f"Diversification score is {diversification_score:.0f}/100 across {len(sectors)} sectors.",
            ]
            if avg_accuracy_base and avg_accuracy_enh:
                b_acc = round(float(np.mean(avg_accuracy_base)), 1)
                e_acc = round(float(np.mean(avg_accuracy_enh)), 1)
                rationale_bits.append(f"On real walk-forward backtests across your holdings, the enhanced regime-adaptive model achieved {e_acc}% directional accuracy vs {b_acc}% for the reference SMA50+RSI14 rule.")

            mc_portfolio = {
                "available": True,
                "horizonDays": h_days,
                "paths": n_paths,
                "indiaVix": round(india_vix, 2),
                "currentTotalEquity": total_equity,
                "expectedTotalEquity": base_val,
                "expectedChangeInr": round(base_val - total_equity, 2),
                "expectedChangePct": round((base_val - total_equity) / max(total_equity, 1e-6) * 100.0, 2),
                "probProfitPct": round(prob_profit, 1),
                "mostProbableId": most_prob_id,
                "mostProbableTitle": most_prob_title,
                "rationale": rationale_bits,
                "fan": fan,
                "scenarios": [
                    {
                        "id": "bull",
                        "name": "Bull Case (Breakout)",
                        "probability": prob_bull,
                        "projectedValue": bull_val,
                        "changeInr": round(bull_val - total_equity, 2),
                        "changePct": round((bull_val - total_equity) / max(total_equity, 1e-6) * 100.0, 2),
                        "summary": "Favorable earnings, FII inflows & sustained breakout above portfolio resistance levels.",
                    },
                    {
                        "id": "base",
                        "name": "Base Case (Most Likely Drift)",
                        "probability": prob_base,
                        "projectedValue": base_val,
                        "changeInr": round(base_val - total_equity, 2),
                        "changePct": round((base_val - total_equity) / max(total_equity, 1e-6) * 100.0, 2),
                        "summary": "Median covariance-adjusted path blending historical returns, technical regime & current news flow.",
                    },
                    {
                        "id": "bear",
                        "name": "Bear Case (Drawdown)",
                        "probability": prob_bear,
                        "projectedValue": bear_val,
                        "changeInr": round(bear_val - total_equity, 2),
                        "changePct": round((bear_val - total_equity) / max(total_equity, 1e-6) * 100.0, 2),
                        "summary": "Risk-off sell-off, FII outflows or negative earnings surprise breaching key supports.",
                    },
                ],
            }

    # India-specific Macro Stress Tests
    stress_results = []
    for sc in INDIA_STRESS_SCENARIOS:
        total_impact = 0.0
        breakdown = []
        for h in holdings:
            shock_pct = sc["sector_shocks"].get(h["sector"], sc["market_shock_pct"])
            imp = h["marketValue"] * (shock_pct / 100.0)
            total_impact += imp
            breakdown.append({"symbol": h["short"], "shockPct": shock_pct, "impactInr": round(imp, 2)})
        stress_results.append({
            "id": sc["id"],
            "name": sc["name"],
            "description": sc["description"],
            "marketShockPct": sc["market_shock_pct"],
            "portfolioImpactInr": round(total_impact, 2),
            "portfolioImpactPct": round((total_impact / max(total_equity, 1e-6)) * 100.0, 2),
            "postShockValue": round(total_equity + total_impact, 2),
            "breakdown": sorted(breakdown, key=lambda x: x["impactInr"]),
        })

    # Automated Health & Reference-Repo Pitfall Diagnostics
    diagnostics = []
    if sectors and sectors[0]["weightPct"] > 35:
        diagnostics.append({
            "severity": "warning",
            "title": f"High Sector Concentration: {sectors[0]['sector']} ({sectors[0]['weightPct']:.1f}%)",
            "detail": "Over 35% of equity sits in one sector. Add uncorrelated sectors (FMCG, Pharma, Infra) to reduce drawdown.",
        })
    for h in holdings:
        if h["weightPct"] > 28:
            diagnostics.append({
                "severity": "warning",
                "title": f"Single-Stock Risk: {h['short']} ({h['weightPct']:.1f}%)",
                "detail": "Similar to Session 26 risk issue in the reference repo — keep individual equity exposure below 20–25%.",
            })
        if not h["stopLoss"]:
            diagnostics.append({
                "severity": "danger",
                "title": f"Missing Stop-Loss on {h['short']}",
                "detail": f"Set an ATR-based stop-loss (suggested: ₹{h['signal']['suggestedSL']:,.1f}) to cap downside risk." if h.get("signal") else "Add a planned stop-loss price.",
            })
    if correlation_matrix["symbols"] and len(correlation_matrix["symbols"]) >= 2:
        syms_c = correlation_matrix["symbols"]
        mat = correlation_matrix["matrix"]
        for i in range(len(syms_c)):
            for j in range(i + 1, len(syms_c)):
                if mat[i][j] >= 0.72:
                    diagnostics.append({
                        "severity": "info",
                        "title": f"High Correlation Pair: {syms_c[i]} & {syms_c[j]} (r = {mat[i][j]:.2f})",
                        "detail": "Both stocks move together strongly — they double your sector beta rather than diversifying risk.",
                    })
    if win_rate >= 65 and expectancy < 0:
        diagnostics.append({
            "severity": "danger",
            "title": "High Win Rate / Negative Expectancy Trap",
            "detail": f"Win rate is {win_rate}% yet expectancy is {format_inr(expectancy)}/trade — exact flaw found in the reference repo's Final Report! Cut losers faster.",
        })
    if india_vix >= 19:
        diagnostics.append({
            "severity": "warning",
            "title": f"Elevated India VIX ({india_vix:.2f})",
            "detail": "Higher market volatility detected on NSE. Reduce position sizing to 1% max capital risk per trade.",
        })
    if not diagnostics:
        diagnostics.append({
            "severity": "ok",
            "title": "Healthy Portfolio Risk Profile",
            "detail": "Diversification, stop-losses, and volatility metrics are all within disciplined ranges.",
        })

    # Accuracy Comparison Summary across holdings
    accuracy_summary = {
        "baselineAvgPct": round(float(np.mean(avg_accuracy_base)), 1) if avg_accuracy_base else 0.0,
        "enhancedAvgPct": round(float(np.mean(avg_accuracy_enh)), 1) if avg_accuracy_enh else 0.0,
        "improvementPct": round((float(np.mean(avg_accuracy_enh)) - float(np.mean(avg_accuracy_base))), 1) if avg_accuracy_base and avg_accuracy_enh else 0.0,
        "perStock": [
            {
                "symbol": h["short"],
                "baselinePct": h["signal"]["accuracyBaselinePct"],
                "enhancedPct": h["signal"]["accuracyEnhancedPct"],
            }
            for h in holdings
            if h.get("signal") and h["signal"].get("accuracyEnhancedPct") is not None
        ],
    }

    src_name = api_keys.get("active_portfolio_source")
    active_source = {
        "name": src_name or "Demo Portfolio (5 Reference Stocks)",
        "type": api_keys.get("active_portfolio_type") or "demo",
        "updatedAt": api_keys.get("active_portfolio_updated_at") or acc.get("created_at", ""),
        "count": len(holdings),
        "isCustom": bool(src_name),
    }

    return {
        "activeSource": active_source,
        "account": {
            "initialCapital": initial_capital,
            "cashBalance": cash,
            "investedValue": round(invested_value, 2),
            "marketValue": round(market_value, 2),
            "totalEquity": total_equity,
            "realisedPnl": realised_pnl,
            "unrealisedPnl": unrealised_pnl,
            "netPnl": net_pnl,
            "netPnlPct": net_pnl_pct,
            "dayPnl": round(day_pnl_total, 2),
            "totalChargesPaid": total_charges_paid,
            "includeCharges": bool(acc["include_charges"]),
            "capitalUtilizationPct": round((market_value / max(total_equity, 1e-6)) * 100.0, 1),
        },
        "journalStats": {
            "totalTrades": len(trades),
            "openPositions": len(holdings),
            "closedTrades": len(closed_trades),
            "winningTrades": len(wins),
            "losingTrades": len(losses),
            "winRatePct": win_rate,
            "avgWinInr": avg_win,
            "avgLossInr": avg_loss,
            "profitFactor": profit_factor,
            "expectancyInr": expectancy,
            "planFollowedPct": plan_followed_pct,
        },
        "diversificationScore": diversification_score,
        "weightedNewsSentiment": {
            "score": round(weighted_news_score, 3),
            "label": "Bullish" if weighted_news_score >= 0.12 else ("Bearish" if weighted_news_score <= -0.12 else "Neutral"),
        },
        "weightedEnsembleScore": round(weighted_ensemble_score, 3),
        "indiaVix": round(india_vix, 2),
        "holdings": holdings,
        "sectors": sectors,
        "trades": trades[:40],
        "strategyBreakdown": strategy_breakdown,
        "riskMetrics": risk_metrics,
        "equityCurve": equity_curve,
        "drawdownCurve": drawdown_curve,
        "correlationMatrix": correlation_matrix,
        "riskReturnPoints": risk_return_points,
        "monteCarlo": mc_portfolio,
        "stressTests": stress_results,
        "diagnostics": diagnostics,
        "accuracyComparison": accuracy_summary,
        "updatedAt": datetime.now(IST).strftime("%d %b %Y, %H:%M:%S IST"),
    }


def compute_investment_comparison(amount: float = 100000.0, symbols: Optional[List[str]] = None) -> dict:
    """
    Directly fixes & upgrades the reference repository's
    'SHARE PRICE ANALYSIS - Investment Comparison Report.xlsx':
      - Fixes NSRGY (USD) -> NESTLEIND.NS (INR)
      - Fixes simple interest -> true compound interest for Savings (3%), FD (7%), PPF (7.1%)
      - Adds NIFTY 50 benchmark across 1Y, 2Y, 3Y, 5Y horizons!
    """
    if symbols:
        target_syms = [normalize_symbol(s) for s in symbols]
    else:
        # Automatically compare the active default portfolio's holdings (up to 6)!
        cur_positions = get_account_state()["positions"]
        if cur_positions:
            cur_positions_sorted = sorted(
                cur_positions,
                key=lambda p: float(p["quantity"]) * float(p["avg_price"]),
                reverse=True,
            )
            target_syms = [p["symbol"] for p in cur_positions_sorted[:6]]
        else:
            target_syms = ["TCS.NS", "INFY.NS", "ICICIBANK.NS", "NESTLEIND.NS", "RELIANCE.NS"]
    fetch_syms = list(dict.fromkeys(target_syms + ["^NSEI"]))
    years_list = [1, 2, 3, 5]

    rows = []
    chart_series = []
    with ThreadPoolExecutor(max_workers=3) as ex:
        futs = {ex.submit(fetch_chart_df, s, "5y", "1d", True): s for s in fetch_syms}
        data_map = {}
        for fut in as_completed(futs):
            sym = futs[fut]
            try:
                data_map[sym] = fut.result()[0]
            except Exception:
                pass

    for sym in fetch_syms:
        if sym not in data_map:
            continue
        df = data_map[sym]
        meta = get_symbol_meta(sym)
        curr = float(df["close"].iloc[-1])
        row = {"symbol": sym, "short": meta["short"], "name": meta["name"], "currentPrice": round(curr, 2), "values": {}, "cagrPct": {}}
        for y in years_list:
            idx_back = min(len(df) - 1, y * 248)
            old_p = float(df["close"].iloc[-1 - idx_back])
            val = amount * (curr / max(old_p, 1e-6))
            cagr = ((curr / max(old_p, 1e-6)) ** (1.0 / y) - 1.0) * 100.0
            row["values"][f"{y}Y"] = round(val, 2)
            row["cagrPct"][f"{y}Y"] = round(cagr, 2)
        rows.append(row)

    # True COMPOUND interest Indian fixed-income benchmarks
    benchmarks = [
        {"name": "Savings Account (3% p.a. compound)", "rate": 0.03, "short": "Savings 3%"},
        {"name": "Indian Bank FD (7% p.a. compound)", "rate": 0.07, "short": "Bank FD 7%"},
        {"name": "PPF Tax-Free (7.1% p.a. compound)", "rate": 0.071, "short": "PPF 7.1%"},
    ]
    bench_rows = []
    for b in benchmarks:
        vals = {f"{y}Y": round(amount * ((1.0 + b["rate"]) ** y), 2) for y in years_list}
        bench_rows.append({"name": b["name"], "short": b["short"], "ratePct": round(b["rate"] * 100, 1), "values": vals})

    # Recharts grouped bar comparison
    for y in years_list:
        entry = {"horizon": f"{y}Y"}
        for b in bench_rows:
            entry[b["short"]] = b["values"][f"{y}Y"]
        for r in rows:
            entry[r["short"]] = r["values"][f"{y}Y"]
        chart_series.append(entry)

    return {
        "amount": amount,
        "horizons": [f"{y}Y" for y in years_list],
        "equities": rows,
        "fixedIncome": bench_rows,
        "chartData": chart_series,
        "fixesApplied": [
            "Replaced NSRGY (USD Nestlé ADR) with NESTLEIND.NS (₹ INR Nestlé India)",
            "Standardized bare tickers (ICICI, TCS, INFY, RELIANCE) to NSE .NS symbols",
            "Upgraded Savings (3%) and FD (7%) from simple interest to compound interest + added PPF (7.1%) & NIFTY 50",
        ],
    }
