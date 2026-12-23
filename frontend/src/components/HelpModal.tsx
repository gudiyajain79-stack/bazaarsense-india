import React, { useMemo, useState } from 'react';
import {
  BookOpen,
  Download,
  ExternalLink,
  Search,
  ShieldAlert,
  X,
} from 'lucide-react';

interface HelpItem {
  term: string;
  badge: string;
  good: string;
  caution: string;
}

interface HelpSection {
  id: string;
  title: string;
  summary: string;
  items: HelpItem[];
}

const HELP_SECTIONS: HelpSection[] = [
  {
    id: 'candles',
    title: 'Chart Lab (Candles & S/R)',
    summary: 'Read any added NSE script using TradingView candles, trend averages, and Support/Resistance.',
    items: [
      { term: 'Green / Red Candle Body', badge: 'Price Action', good: 'Green = closed above open (buyers won). Long lower wick near support = strong dip buying.', caution: 'Red = sellers won. Long upper wick near resistance = rejection / profit booking.' },
      { term: 'Doji (Tiny Body)', badge: 'Reversal', good: 'At strong Support, signals sellers are tiring out — watch for a green confirmation candle.', caution: 'In the middle of a range it just means chop; do not force a trade.' },
      { term: 'Support & Resistance', badge: 'Levels', good: 'Buy near Support with Stop-Loss just below it; or buy a high-volume breakout above Resistance.', caution: 'Never buy right into a major Red Resistance line expecting magic.' },
      { term: 'SMA 20 / 50 / 200', badge: 'Trend', good: 'Price above SMA 20 > 50 > 200 = healthy uptrend.', caution: 'Below SMA 200 = long-term downtrend — avoid blindly averaging down losers.' },
      { term: 'EMA 9 / 21 & Bollinger', badge: 'Momentum', good: 'EMA 9 crossing above EMA 21 shows fresh short-term buying.', caution: 'Price poking far outside the upper Bollinger Band often pauses or pulls back.' },
    ],
  },
  {
    id: 'ta',
    title: 'Tech & Intraday (15m / 1D)',
    summary: 'Use 15m for MIS intraday (exit by 15:15 IST) and 1D for 3–15 day CNC swing trades.',
    items: [
      { term: 'VWAP (15m only)', badge: 'Intraday', good: 'Price above VWAP → institutional buyers control the session.', caution: 'Below a falling VWAP → avoid buying dips blindly.' },
      { term: 'ORB (Opening Range)', badge: 'Breakout', good: 'Clean close above first 30-min high = bullish breakout.', caution: 'INSIDE RANGE = sideways chop — wait for a confirmed break.' },
      { term: 'RSI (14)', badge: 'Oscillator', good: '50–68 = healthy uptrend strength; <30 = oversold bounce watch.', caution: '>72 = stretched/overbought (but strong stocks can stay high for weeks!).' },
      { term: 'MACD Histogram', badge: 'Momentum', good: 'Green / rising bars above signal line confirm upside momentum.', caution: 'Lags in sideways markets — always pair with ADX.' },
      { term: 'ADX / DI Trend', badge: 'Filter', good: 'ADX ≥ 22 with +DI > -DI = real trending market.', caution: 'ADX < 18 = choppy range where trend signals fail often.' },
      { term: 'Classic & Camarilla Pivots', badge: 'Levels', good: 'Bounces at S1/L3 or breakouts above R1/H4 work well on NIFTY 50 stocks.', caution: 'Less reliable on illiquid small-caps or news-gap days.' },
      { term: 'Fibonacci (38.2% / 61.8%)', badge: 'Pullback', good: 'Uptrend pullbacks frequently find buyers around 38.2%–61.8% (Golden).', caution: 'Treat as price zones, not exact single rupees.' },
    ],
  },
  {
    id: 'portfolio',
    title: 'Portfolio & Graphs',
    summary: 'Understand risk, overlap, and scenarios across all your uploaded or added scripts.',
    items: [
      { term: 'Equity Curve vs NIFTY 50', badge: 'Benchmark', good: 'Your line rising above purple NIFTY 50 means you are beating the index.', caution: 'Consistent underperformance suggests keeping core funds in an index ETF.' },
      { term: 'Monte Carlo Fan (1,000 Paths)', badge: 'Scenarios', good: 'Uses Student-t fat tails: Base (P50) = likely case; Bull (P90) = upside range.', caution: 'Always size so you can survive Bear (P10) without panic selling.' },
      { term: 'Sector Donut Chart', badge: 'Allocation', good: 'Balanced spread across 4–6 unrelated sectors.', caution: 'Any single sector >35% or single stock >20% creates concentration risk.' },
      { term: 'Risk vs Return Scatter', badge: 'Efficiency', good: 'Top-Left = high annual return with lower volatility (sweet spot!).', caution: 'Bottom-Right = low/negative return with big swings — review or trim.' },
      { term: 'Correlation Matrix (r)', badge: 'Diversify', good: 'r near 0 or negative (blue/green) truly reduces portfolio swings.', caution: 'r > 0.70 (red/orange) = duplicate risk (stocks move together).' },
      { term: 'Macro Stress Tests', badge: 'Downside', good: 'Shows ₹ impact of NIFTY -10%, RBI +50 bps hike, IT/USD shock & VIX spike.', caution: 'Use this before adding more cyclical/high-beta stocks.' },
      { term: 'Row Actions (Edit / Exit / Del)', badge: 'Manage', good: 'Edit fixes OCR qty/avg price; Exit books real P&L into Day-wise P&L.', caution: 'Delete removes the script without recording a trade or cash move.' },
    ],
  },
  {
    id: 'options',
    title: 'Options F&O & Greeks',
    summary: 'Payoff lines, walls, IV edge, and critical Indian F&O expiry safety rules.',
    items: [
      { term: 'Payoff Curve (Expiry vs T+0)', badge: 'Payoff', good: 'Straight line = expiry P&L; smooth curve = today P&L. Target must clear breakeven!', caution: 'Wide gap between T+0 and expiry line shows Theta time decay risk.' },
      { term: 'Call Wall / Put Wall / Max Pain', badge: 'OI Levels', good: 'High Put OI = support floor; high Call OI = resistance ceiling; Max Pain = expiry magnet.', caution: 'Walls shift rapidly on strong intraday breakouts — refresh chain!' },
      { term: 'PCR (OI) & Expected Move', badge: 'Range', good: 'PCR 0.8–1.2 balanced; >1.3 strong put support. ±1σ range shows priced-in move.', caution: 'Buying strikes far outside ±1σ Expected Move has very low POP.' },
      { term: 'VRP (IV − HV20)', badge: 'Volatility', good: 'Negative VRP = cheap options (favors buying). Positive = expensive (favors hedged spreads).', caution: 'Beware IV Crush right after earnings, RBI MPC, or Budget.' },
      { term: 'Greeks (Δ, Θ, Γ, ν)', badge: 'Risk', good: 'Delta = speed vs spot; Vega = sensitivity to IV% shifts.', caution: 'Theta burns buyers daily; Gamma explodes in the final 48h of expiry!' },
      { term: 'Physical Delivery Trap', badge: 'India Rule', good: 'Index options (NIFTY/BANKNIFTY) are safely cash-settled.', caution: 'ITM STOCK options held to expiry trigger MANDATORY physical share delivery & margin spikes!' },
    ],
  },
  {
    id: 'edge',
    title: 'India Edge & Risk Sizing',
    summary: 'Morning global cues, institutional sector rotation, sizing, and Budget 2024+ taxes.',
    items: [
      { term: 'Global → NIFTY Bias', badge: 'Pre-Market', good: 'Scores S&P 500, Nasdaq, Nikkei, Hang Seng, USD/INR, Brent, DXY, US 10Y & VIX.', caution: 'Overnight gap bias can fade after the first 30 min — confirm with ORB/VWAP.' },
      { term: 'Sector Rotation (RRG)', badge: 'Leadership', good: 'LEADING (green) & IMPROVING (blue) sectors carry the best swing setups.', caution: 'Avoid chasing LAGGING (red) sectors on weak bounces.' },
      { term: 'Market Breadth (% > SMA50)', badge: 'Health', good: '>60% above SMA50 + A/D > 1.3× = healthy broad rally.', caution: '<35% = narrow/weak market — cut trade sizes.' },
      { term: 'Smart Position Sizer', badge: '1–2% Rule', good: 'Exact safe Qty/Lots + Breakeven after STT, NSE fee, Stamp, SEBI, GST & DP.', caution: 'Never risk >2% of capital on one trade SL; aim for Net R:R ≥ 1.8:1.' },
      { term: 'STCG / LTCG Tax Harvester', badge: 'Tax', good: 'Tracks STCG (20%+4% cess), ₹1.25L free LTCG & losing scripts to offset gains by Mar 31.', caution: 'Always confirm final ITR figures with a CA.' },
    ],
  },
  {
    id: 'pnl',
    title: 'Day-wise P&L Console',
    summary: 'Review your equity (CNC/MIS) and F&O performance net of exact Indian statutory charges.',
    items: [
      { term: '90-Day Calendar Heatmap', badge: 'Journal', good: 'Aim for many small controlled reds and larger green days.', caution: 'One giant red square usually means a skipped Stop-Loss or over-sizing.' },
      { term: 'Win Rate vs Profit Factor', badge: 'Edge', good: 'Profit Factor (Total Wins ÷ Losses) > 1.5 shows a solid edge even at 45% win rate.', caution: 'High win rate with PF < 1.0 is the classic small-win / huge-loss trap.' },
      { term: 'Expectancy & Max Drawdown', badge: 'Math', good: 'Positive Expectancy (₹/trade after fees) proves your system earns over time.', caution: 'Export CSV weekly to spot mistake patterns in Excel.' },
    ],
  },
];

const GITHUB_GUIDE_URL = 'https://github.com/gudiyajain79-stack/bazaarsense-india/blob/main/CHART_GUIDE.md';

interface Props {
  open: boolean;
  onClose: () => void;
}

export const HelpModal: React.FC<Props> = ({ open, onClose }) => {
  const [query, setQuery] = useState('');
  const [activeSec, setActiveSec] = useState<string>('all');

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return HELP_SECTIONS.filter((s) => activeSec === 'all' || s.id === activeSec)
      .map((s) => ({
        ...s,
        items: q
          ? s.items.filter(
              (i) =>
                i.term.toLowerCase().includes(q) ||
                i.badge.toLowerCase().includes(q) ||
                i.good.toLowerCase().includes(q) ||
                i.caution.toLowerCase().includes(q),
            )
          : s.items,
      }))
      .filter((s) => s.items.length > 0);
  }, [query, activeSec]);

  if (!open) return null;

  const downloadGuide = async () => {
    try {
      const resp = await fetch('/api/help/chart-guide');
      if (!resp.ok) throw new Error('missing');
      const text = await resp.text();
      const blob = new Blob([text], { type: 'text/markdown;charset=utf-8' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'BazaarSense-Chart-Guide.md';
      a.click();
      URL.revokeObjectURL(url);
    } catch {
      window.open(GITHUB_GUIDE_URL, '_blank', 'noopener,noreferrer');
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-3 sm:p-5"
      onClick={onClose}
    >
      <div
        className="bg-[#0b1220] border border-slate-700/90 rounded-2xl shadow-2xl w-full max-w-4xl max-h-[88vh] flex flex-col overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="px-5 py-4 border-b border-slate-800 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-xl bg-sky-500/15 border border-sky-500/35 flex items-center justify-center">
              <BookOpen className="w-4 h-4 text-sky-300" />
            </div>
            <div>
              <h2 className="text-sm sm:text-base font-extrabold text-white">Chart &amp; Graph Reading Guide</h2>
              <p className="text-[11px] text-slate-400">Plain-English help for every chart, indicator, Greek &amp; heatmap on your added scripts</p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300 cursor-pointer"
            title="Close Help"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* 60-Second Workflow Strip */}
        <div className="px-5 py-2.5 bg-slate-900/70 border-b border-slate-800/80 text-[10px] sm:text-[11px] text-slate-300 flex flex-wrap items-center gap-x-2 gap-y-1">
          <span className="font-bold text-emerald-300">60-Sec Check:</span>
          <span>1. India Edge (Mood)</span>
          <span className="text-slate-600">→</span>
          <span>2. Chart Lab / Tech (VWAP &amp; S/R)</span>
          <span className="text-slate-600">→</span>
          <span>3. Portfolio Overlap</span>
          <span className="text-slate-600">→</span>
          <span>4. Position Sizer (1–2% Risk)</span>
          <span className="text-slate-600">→</span>
          <span>5. Day-wise P&amp;L</span>
        </div>

        {/* Search + Section Pills */}
        <div className="px-5 py-3 border-b border-slate-800/80 space-y-2.5">
          <div className="relative">
            <Search className="w-3.5 h-3.5 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search any term… (e.g. VWAP, RSI, Gamma, Physical Delivery, Monte Carlo, Correlation)"
              className="w-full bg-slate-900 border border-slate-700 rounded-xl pl-9 pr-3 py-2 text-xs text-white placeholder:text-slate-500 focus:outline-none focus:border-sky-500"
            />
          </div>
          <div className="flex flex-wrap gap-1.5">
            <button
              onClick={() => setActiveSec('all')}
              className={`px-2.5 py-1 rounded-lg text-[10px] font-bold cursor-pointer ${
                activeSec === 'all' ? 'bg-sky-500 text-slate-950' : 'bg-slate-900 text-slate-400 hover:text-white border border-slate-800'
              }`}
            >
              All Topics
            </button>
            {HELP_SECTIONS.map((s) => (
              <button
                key={s.id}
                onClick={() => setActiveSec(s.id)}
                className={`px-2.5 py-1 rounded-lg text-[10px] font-bold cursor-pointer ${
                  activeSec === s.id ? 'bg-sky-500 text-slate-950' : 'bg-slate-900 text-slate-400 hover:text-white border border-slate-800'
                }`}
              >
                {s.title.split(' (')[0]}
              </button>
            ))}
          </div>
        </div>

        {/* Scrollable Content */}
        <div className="p-5 overflow-y-auto space-y-5 flex-1">
          {filtered.length === 0 ? (
            <p className="text-xs text-slate-400 text-center py-8">No matching chart term for “{query}”.</p>
          ) : (
            filtered.map((sec) => (
              <div key={sec.id} className="space-y-2.5">
                <div>
                  <h3 className="text-sm font-bold text-white">{sec.title}</h3>
                  <p className="text-[11px] text-slate-400">{sec.summary}</p>
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
                  {sec.items.map((item) => (
                    <div key={item.term} className="bg-[#0e1626] border border-slate-800 rounded-xl p-3 space-y-1.5">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-bold text-white">{item.term}</span>
                        <span className="px-1.5 py-0.5 rounded bg-slate-800 text-[9px] font-bold text-sky-300 uppercase shrink-0">
                          {item.badge}
                        </span>
                      </div>
                      <p className="text-[11px] text-emerald-300/90 leading-snug">
                        <strong className="text-emerald-400">Good:</strong> {item.good}
                      </p>
                      <p className="text-[11px] text-amber-200/85 leading-snug flex items-start gap-1">
                        <ShieldAlert className="w-3 h-3 text-amber-400 shrink-0 mt-0.5" />
                        <span><strong className="text-amber-300">Watch:</strong> {item.caution}</span>
                      </p>
                    </div>
                  ))}
                </div>
              </div>
            ))
          )}
        </div>

        {/* Footer Links */}
        <div className="px-5 py-3 border-t border-slate-800 bg-slate-900/60 flex flex-wrap items-center justify-between gap-2 text-[11px]">
          <span className="text-slate-500">Educational &amp; paper-trading guide — not SEBI-registered advice.</span>
          <div className="flex items-center gap-2">
            <button
              onClick={downloadGuide}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 font-semibold cursor-pointer"
            >
              <Download className="w-3.5 h-3.5 text-emerald-400" />
              Download CHART_GUIDE.md
            </button>
            <a
              href={GITHUB_GUIDE_URL}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-sky-500 hover:bg-sky-400 text-slate-950 font-bold"
            >
              <ExternalLink className="w-3.5 h-3.5" />
              Open Full Doc
            </a>
          </div>
        </div>
      </div>
    </div>
  );
};
