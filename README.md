# BazaarSense — India Paper Trading & Portfolio Scenario Intelligence

Built using [`Youthaleshia/Paper-Trading-Portfolio-Analysis-in-Share-Market-Trading-`](https://github.com/Youthaleshia/Paper-Trading-Portfolio-Analysis-in-Share-Market-Trading-.git) as a reference — rebuilt as a **live, full-stack web application tuned strictly for India (NSE/BSE, ₹ INR)** with real-time Indian financial news APIs, deep portfolio analytics, TradingView-grade charts, walk-forward accuracy benchmarking, and correlated Monte Carlo scenario deduction.

## Key Upgrades Over the Reference Repository

1. **Tuned Strictly to India (NSE/BSE, ₹ INR)**
   - Live indices bar: `NIFTY 50`, `SENSEX`, `NIFTY BANK`, `INDIA VIX` + IST market hours (`09:15–15:30 IST`).
   - Fixed symbol & currency bugs from the reference Excel report (`NSRGY` USD ADR → `NESTLEIND.NS` INR; `ICICI` → `ICICIBANK.NS`; standardized `.NS` symbols).
   - Fixed fixed-income comparison benchmarks from simple interest to **true compound interest** (`Savings 3%`, `Bank FD 7%`, `PPF 7.1%`) + `NIFTY 50`.
   - Realistic **Indian statutory brokerage & tax calculator**: Delivery (`CNC`) & Intraday (`MIS`) STT, NSE txn fee, SEBI fee, Stamp duty, 18% GST, DP charge (₹15.93 on delivery sell), plus STCG (20%) & LTCG (12.5% above ₹1.25L) reminders.

2. **Live Indian News APIs & Sentiment Scoring**
   - Works out-of-the-box with **zero API keys** via **Economic Times Markets RSS**, **Moneycontrol RSS**, and **Google News India (`en-IN`) RSS** (market-wide & per-stock).
   - Optional adapters ready for `NEWSAPI_KEY`, `GNEWS_KEY`, and `FINNHUB_KEY` (configurable in `backend/.env` or inside the UI **API Keys** button).
   - Negation-aware Indian financial sentiment lexicon scoring headlines `[-1, +1]` with freshness decay and automatic ticker tagging.

3. **Improved Accuracy Engine (Real Walk-Forward Backtests)**
   - Upgrades the reference repo's raw `SMA 50 + RSI 14` rule (which suffered false signals in oscillating markets) with:
     - **Market Regime Classification** (`ADX 14` + `India VIX` + Bollinger Bandwidth)
     - **6-Pillar Regime-Adaptive Ensemble**: Trend (`SMA20/50/200`, `EMA9/21`), Momentum (`Wilder RSI 14`, `MACD`), Mean Reversion (`Bollinger %B`, `Stochastic`), Volume & Structure (`OBV`, `Volume Ratio`, Pivot `S/R`), Candlestick Patterns, and Live News Sentiment.
     - Honest **out-of-sample 10-day walk-forward backtest** comparing `Ref SMA50+RSI14` vs `Enhanced Regime-Adaptive` on real 2Y NSE OHLCV history (directional hit rate, return, max drawdown, profit factor, Sharpe).

4. **Portfolio Analysis & "Most Probable Scenario" Deduction**
   - **1,000-path Cholesky-correlated Student-t Monte Carlo simulation** over 30 / 60 / 90 trading days (using real holding covariance + ensemble drift tilt + India VIX volatility scaling).
   - Deduces calibrated **Bull / Base (Most Likely) / Bear** scenarios summing to 100% with transparent rationale.
   - **5 India-specific Macro Stress Tests** (`NIFTY -10%`, `RBI +50 bps`, `US IT Freeze`, `India VIX → 24`, `Domestic Rally +12%`).
   - **Automated Risk Diagnostics**: flags sector concentration (`>35%`), single-stock over-sizing (`>28%`), missing stop-losses, high correlation pairs (`TCS & INFY`), and the reference repo's **high win rate / negative expectancy trap**.

5. **Interactive Graphs Suite**
   - TradingView Lightweight Candlestick Chart (`lightweight-charts` v5) with SMA 20/50/200, EMA 9/21, Bollinger Bands, S/R lines, SL/Target lines, Volume & Candlestick Pattern markers.
   - RSI / MACD / ADX sub-charts, Monte Carlo Probability Fan Chart, Equity Curve vs NIFTY 50, Underwater Drawdown, Sector Donut, Risk-Return Scatter, Pearson Correlation Heatmap, Macro Stress Tests Bar Chart, Accuracy Comparison Chart, Strategy P&L, Sentiment Donut, and ₹1L Multi-Horizon Comparison Bar Chart.

## Quick Start

```bash
chmod +x start.sh
./start.sh
```

Or run manually in two terminals:

```bash
# Terminal 1 — Backend
cd backend
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

# Terminal 2 — Frontend
cd frontend
npm run dev
```

Open **http://localhost:5173** in your browser.
