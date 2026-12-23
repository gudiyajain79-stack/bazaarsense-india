# BazaarSense — Complete Guide to Reading Charts & Graphs for Your Scripts

This guide explains **every chart, graph, indicator, and gauge in BazaarSense** in plain English so you can quickly read any stock you add, upload (Screenshot/Excel/CSV), or paper trade.

> **Golden rule before reading any chart:** Never make a Buy/Sell decision from **one single indicator**. Look for **3+ signals agreeing** (Trend + Support/Resistance + Volume/Momentum) and always check the **Risk:Reward ratio** (`>= 1:1.8`) first.

---

## Quick 60-Second Reading Workflow

1. **India Edge** — Check Global Bias, India VIX, Market Breadth & which NSE Sectors are `LEADING`.
2. **Chart Lab / Tech & Intraday** — Check Trend (`SMA 20/50/200`), `VWAP` (`15m`), Support/Resistance, and `ADX/RSI`.
3. **Portfolio & Graphs** — Check if the stock overlaps too closely (`Correlation > 0.70`) or pushes one sector `>35%`.
4. **Position Sizer** — Cap risk at **1–2%** of capital and verify **Net R:R** after Indian charges.
5. **Day-wise P&L Console** — Review weekly **Win Rate, Profit Factor, Expectancy & Charges**.

---

## 1. Candlestick Chart (*Portfolio & More → Chart Lab*)

- **Green Body:** Price closed higher than it opened (buyers won).
- **Red Body:** Price closed lower than it opened (sellers won).
- **Long Upper Wick:** Sellers rejected higher prices (resistance clue).
- **Long Lower Wick:** Buyers stepped in sharply (support clue).
- **Doji (tiny body + long wicks):** Indecision; watch for reversal near Support/Resistance.
- **Support (Green zone):** Floor where buyers stop falls. Look for entries with Stop-Loss just below it.
- **Resistance (Red zone):** Ceiling where sellers cap rallies. Book partial profits or wait for high-volume breakout.
- **SMA 20/50/200:** Price above all three = healthy uptrend. Below `SMA 200` = long-term downtrend.
- **EMA 9/21:** Short-term momentum lines (`EMA 9 > EMA 21` = bullish tilt).
- **Bollinger Bands:** Measure stretched moves; avoid blindly buying far outside the upper band.
- **Patterns:** Bullish (*Hammer, Bullish Engulfing, Morning Star*) strongest near Support; Bearish (*Shooting Star, Bearish Engulfing, Evening Star*) strongest near Resistance.

## 2. Tech & Intraday (*Tech & Intraday* Tab)

Use **`15m (Intraday)`** for `MIS` (square off by `15:15 IST`), **`1D (Swing)`** for `3–15` day `CNC` holds.

- **VWAP (15m):** Above VWAP = institutional buyers in control; below = sellers in control.
- **ORB (Opening Range):** First 30-min high/low breakout vs breakdown. `INSIDE RANGE` = choppy.
- **RSI (14):** `50–68` healthy uptrend · `<30` oversold · `>72` stretched · `<45` weak.
- **MACD Histogram:** Green/rising above signal line = bullish momentum.
- **ADX / DI:** `ADX >= 22` = real trend (`+DI > -DI` up, `-DI > +DI` down). `<18` = sideways chop!
- **Classic & Camarilla Pivots:** Intraday support/resistance levels (`S1/S2/L3/L4`, `R1/R2/H3/H4`).
- **Fibonacci (`38.2%`, `50%`, `61.8%`):** Common pullback zones in trending stocks.

## 3. Portfolio & Graphs (*Portfolio & More → Portfolio & Graphs*)

- **Equity Curve vs NIFTY 50:** Above `NIFTY 50` = outperforming the index.
- **Drawdown Graph:** Peak-to-trough fall; shallower = safer ride.
- **Monte Carlo Fan (1,000 Student-t paths):** `Bear (P10)`, `Base (P50)`, `Bull (P90)` — fat-tail crash aware.
- **Sector Donut:** Keep any single sector `<35%` and any single stock `<20%`.
- **Risk vs Return Scatter:** **Top-left** = best (high return, low risk); **Bottom-right** = review/trim.
- **Correlation Matrix (Pearson r):** `>0.70` = duplicate risk exposure!
- **India Macro Stress Tests:** Simulated `₹` impact of `NIFTY -10%`, `RBI +50 bps`, `IT/USD shock`, `VIX -> 24`, `Rally +12%`.
- **`₹1L` Compound Comparison:** Your top holdings vs `Savings 3%`, `FD 7%`, `PPF 7.1%`.
- **Row Actions:** `Edit` (fix qty/avg/SL/target), `Exit` (square off & log to Day-wise P&L), `Delete` (remove script cleanly).

## 4. Options F&O Charts & Greeks (*Options F&O* Tab)

- **Payoff Diagram:** Expiry line vs `T+0` curve + Breakeven points.
- **Call Wall / Put Wall / Max Pain:** High Call OI = resistance; high Put OI = support; Max Pain = expiry magnet.
- **PCR (OI):** `<0.7` bearish · `0.8–1.2` balanced · `>1.3` strong put support.
- **Expected Move (`±1σ` ATM Straddle):** Market-implied expiry range.
- **VRP (`IV - HV20`):** Positive = expensive options (favors spreads/selling); negative = cheap (favors buying).
- **Greeks:** `Delta` (speed vs spot), `Theta` (daily decay), `Gamma` (acceleration near expiry), `Vega` (IV sensitivity).
- **CRITICAL INDIA RULE:** ITM **stock options** held to expiry trigger **mandatory physical share delivery** & sharp margin spikes! Exit before the final 2 days.

## 5. India Edge (*India Edge* Tab)

- **Global -> NIFTY Opening Bias (`-100` to `+100`):** US, Asia, USD/INR, Brent Crude, DXY, US 10Y & India VIX.
- **Sector Rotation Matrix (RRG):** Focus swings on `LEADING` / `IMPROVING`; avoid `LAGGING`.
- **Market Breadth:** `% Above SMA 20/50/200` + `A/D Ratio` show whether the rally is broad or narrow.
- **Position Sizer:** Exact safe Qty/Lots + Breakeven after STT/GST/Stamp/SEBI/Exchange.
- **Tax Estimator (Budget 2024+):** `STCG (20% + 4% cess)`, `₹1.25L LTCG` exemption left, and tax-loss harvesting before March 31.

## 6. Day-wise P&L Console (*Portfolio & More → Day-wise P&L*)

- **90-Day Calendar Heatmap:** Hover any day for trades, charges & net P&L. Aim for small controlled reds & bigger greens.
- **Win Rate %, Profit Factor (`>1.5` strong), Expectancy (`₹/trade`), Max Drawdown, Export CSV.**

---
*Research, education & paper trading only — not SEBI-registered investment advice. Consult a CA for ITR filing.*
