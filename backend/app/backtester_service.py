from __future__ import annotations

import math
from typing import Dict, List

import backtrader as bt
import pandas as pd

from .market_service import fetch_chart_df
from .india_data import normalize_symbol


class RefSmaRsiStrategy(bt.Strategy):
    """Reference repository baseline: Buy when Close > SMA50 and RSI14 > 50; exit otherwise."""
    def __init__(self):
        self.sma50 = bt.indicators.SimpleMovingAverage(self.data.close, period=50)
        self.rsi = bt.indicators.RSI_Wilder(self.data.close, period=14)
        self.order = None

    def next(self):
        if self.order:
            return
        if not self.position:
            if self.data.close[0] > self.sma50[0] and self.rsi[0] > 50:
                size = int((self.broker.getcash() * 0.95) // self.data.close[0])
                if size > 0:
                    self.order = self.buy(size=size)
        else:
            if self.data.close[0] < self.sma50[0] and self.rsi[0] < 48:
                self.order = self.sell(size=self.position.size)

    def notify_order(self, order):
        if order.status in [order.Completed, order.Canceled, order.Margin, order.Rejected]:
            self.order = None


class EnhancedRegimeStrategy(bt.Strategy):
    """Enhanced Indian blue-chip regime strategy: Mean-reversion fear dips + ADX/SMA200 confirmed uptrends."""
    def __init__(self):
        self.sma50 = bt.indicators.SimpleMovingAverage(self.data.close, period=50)
        self.sma200 = bt.indicators.SimpleMovingAverage(self.data.close, period=200)
        self.rsi = bt.indicators.RSI_Wilder(self.data.close, period=14)
        self.bb = bt.indicators.BollingerBands(self.data.close, period=20, devfactor=2.0)
        self.adx = bt.indicators.AverageDirectionalMovementIndex(self.data, period=14)
        self.atr = bt.indicators.AverageTrueRange(self.data, period=14)
        self.entry_price = 0.0
        self.order = None

    def next(self):
        if self.order:
            return
        close = self.data.close[0]
        if not self.position:
            buy_dip = self.rsi[0] < 35 and close <= self.bb.lines.bot[0] * 1.01
            buy_trend = self.adx[0] >= 22 and close > self.sma50[0] and close > self.sma200[0] and 50 < self.rsi[0] < 66
            if buy_dip or buy_trend:
                size = int((self.broker.getcash() * 0.95) // close)
                if size > 0:
                    self.entry_price = close
                    self.order = self.buy(size=size)
        else:
            overbought_exit = self.rsi[0] > 72 and close >= self.bb.lines.top[0] * 0.99
            stop_exit = self.entry_price > 0 and close <= self.entry_price - 2.2 * self.atr[0]
            if overbought_exit or stop_exit:
                self.order = self.sell(size=self.position.size)

    def notify_order(self, order):
        if order.status in [order.Completed, order.Canceled, order.Margin, order.Rejected]:
            self.order = None


def _run_bt(df: pd.DataFrame, strategy_cls, cash: float = 100000.0) -> dict:
    bt_df = df.copy()
    bt_df["datetime"] = pd.to_datetime(bt_df["time"])
    bt_df = bt_df.set_index("datetime")[["open", "high", "low", "close", "volume"]].astype(float)

    cerebro = bt.Cerebro()
    cerebro.broker.setcash(cash)
    # Realistic Indian NSE delivery statutory cost (~0.11% per side incl. STT, stamp, GST, txn)
    cerebro.broker.setcommission(commission=0.0011)
    data = bt.feeds.PandasData(dataname=bt_df)
    cerebro.adddata(data)
    cerebro.addstrategy(strategy_cls)
    cerebro.addanalyzer(bt.analyzers.SharpeRatio, _name="sharpe", timeframe=bt.TimeFrame.Days, annualize=True, riskfreerate=0.068)
    cerebro.addanalyzer(bt.analyzers.DrawDown, _name="dd")
    cerebro.addanalyzer(bt.analyzers.TradeAnalyzer, _name="trades")

    results = cerebro.run()
    strat = results[0]
    end_val = float(cerebro.broker.getvalue())
    ret_pct = (end_val - cash) / cash * 100.0

    sharpe_raw = strat.analyzers.sharpe.get_analysis().get("sharperatio")
    sharpe = round(float(sharpe_raw), 2) if sharpe_raw is not None and not math.isnan(sharpe_raw) else 0.0
    max_dd = round(float(strat.analyzers.dd.get_analysis().get("max", {}).get("drawdown", 0.0)), 2)

    ta = strat.analyzers.trades.get_analysis()
    closed = int(ta.get("total", {}).get("closed", 0))
    won = int(ta.get("won", {}).get("total", 0))
    win_rate = round((won / closed * 100.0), 1) if closed > 0 else 0.0

    return {
        "startingCash": cash,
        "endingValue": round(end_val, 2),
        "totalReturnPct": round(ret_pct, 2),
        "sharpe": sharpe,
        "maxDrawdownPct": -abs(max_dd),
        "closedTrades": closed,
        "winningTrades": won,
        "winRatePct": win_rate,
    }


def run_backtrader_comparison(symbol: str, range_str: str = "2y", cash: float = 100000.0) -> dict:
    sym = normalize_symbol(symbol)
    df, _ = fetch_chart_df(sym, range_str=range_str, interval="1d", use_cache=True)
    if len(df) < 220:
        return {"available": False, "engine": "Backtrader", "reason": "Need 220+ daily candles (try 2y or 5y range)"}

    base = _run_bt(df, RefSmaRsiStrategy, cash=cash)
    enh = _run_bt(df, EnhancedRegimeStrategy, cash=cash)
    return {
        "available": True,
        "engine": f"Backtrader {bt.__version__}",
        "symbol": sym,
        "candles": len(df),
        "baseline": {"name": "Ref SMA50 + RSI14", **base},
        "enhanced": {"name": "Enhanced Regime + ATR", **enh},
        "returnDeltaPct": round(enh["totalReturnPct"] - base["totalReturnPct"], 2),
        "drawdownSavedPct": round(abs(base["maxDrawdownPct"]) - abs(enh["maxDrawdownPct"]), 2),
    }
