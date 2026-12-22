import React, { useEffect, useState } from 'react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  ArrowRightLeft,
  ExternalLink,
  Loader2,
  Search,
  ShieldCheck,
  Sparkles,
  Target,
} from 'lucide-react';
import { api } from '../api';
import type { StockAnalysis } from '../types';
import { formatINR, formatPct, sentimentBadgeClass, shortSym, toneClass } from '../utils/format';
import { CandleChart } from './CandleChart';

interface Props {
  symbol: string;
  onSelectSymbol: (sym: string) => void;
  onQuickTrade: (sym: string, price: number, sl: number, target: number) => void;
}

const QUICK_STOCKS = [
  { symbol: 'RELIANCE.NS', label: 'RELIANCE' },
  { symbol: 'TCS.NS', label: 'TCS' },
  { symbol: 'INFY.NS', label: 'INFY' },
  { symbol: 'ICICIBANK.NS', label: 'ICICIBANK' },
  { symbol: 'NESTLEIND.NS', label: 'NESTLEIND' },
  { symbol: 'HDFCBANK.NS', label: 'HDFCBANK' },
  { symbol: 'SBIN.NS', label: 'SBIN' },
  { symbol: 'ITC.NS', label: 'ITC' },
];

export const StockLabTab: React.FC<Props> = ({ symbol, onSelectSymbol, onQuickTrade }) => {
  const [data, setData] = useState<StockAnalysis | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [range, setRange] = useState<'1y' | '2y' | '5y'>('2y');
  const [query, setQuery] = useState('');
  const [searchResults, setSearchResults] = useState<{ symbol: string; short: string; name: string; sector: string; exchange: string }[]>([]);
  const [subChart, setSubChart] = useState<'rsi' | 'macd' | 'adx'>('rsi');
  const [overlays, setOverlays] = useState({
    sma20: true,
    sma50: true,
    sma200: true,
    ema9: false,
    ema21: false,
    bb: true,
    sr: true,
    plan: true,
    patterns: true,
  });

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError('');
    api
      .stockAnalysis(symbol, range)
      .then((res) => {
        if (active) setData(res);
      })
      .catch((e) => {
        if (active) setError(e?.response?.data?.detail || e.message || 'Failed to load stock analysis');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [symbol, range]);

  useEffect(() => {
    if (!query.trim()) {
      setSearchResults([]);
      return;
    }
    const id = setTimeout(() => {
      api.searchStocks(query).then(setSearchResults).catch(() => setSearchResults([]));
    }, 250);
    return () => clearTimeout(id);
  }, [query]);

  const oscData = data
    ? data.indicators.times.slice(-110).map((t, idx) => {
        const i = data.indicators.times.length - Math.min(110, data.indicators.times.length) + idx;
        return {
          time: String(t).slice(5),
          rsi: data.indicators.rsi14[i],
          macd: data.indicators.macd[i],
          signal: data.indicators.macdSignal[i],
          hist: data.indicators.macdHist[i],
          adx: data.indicators.adx14[i],
        };
      })
    : [];

  return (
    <div className="space-y-4">
      {/* Search & Quick Picker */}
      <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-3.5 flex flex-col lg:flex-row lg:items-center gap-3">
        <div className="relative lg:w-80">
          <Search className="w-4 h-4 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search any NSE/BSE stock (e.g. TATAMOTORS)..."
            className="w-full bg-slate-900 border border-slate-700/80 rounded-xl pl-9 pr-3 py-2 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-sky-500"
          />
          {searchResults.length > 0 && (
            <div className="absolute left-0 right-0 top-full mt-1.5 bg-[#0f172a] border border-slate-700 rounded-xl shadow-2xl z-30 max-h-64 overflow-y-auto">
              {searchResults.map((r) => (
                <button
                  key={r.symbol}
                  onClick={() => {
                    onSelectSymbol(r.symbol);
                    setQuery('');
                    setSearchResults([]);
                  }}
                  className="w-full text-left px-3 py-2 hover:bg-slate-800 flex items-center justify-between text-xs cursor-pointer"
                >
                  <div>
                    <p className="font-semibold text-white">{r.short} <span className="text-[10px] text-slate-400">({r.exchange})</span></p>
                    <p className="text-[10px] text-slate-400">{r.name}</p>
                  </div>
                  <span className="text-[10px] text-sky-400">{r.sector}</span>
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="flex flex-wrap gap-1.5 flex-1">
          {QUICK_STOCKS.map((q) => (
            <button
              key={q.symbol}
              onClick={() => onSelectSymbol(q.symbol)}
              className={`px-2.5 py-1.5 rounded-lg text-[11px] font-medium transition cursor-pointer ${
                symbol === q.symbol
                  ? 'bg-sky-500 text-slate-950 font-semibold'
                  : 'bg-slate-900 text-slate-300 border border-slate-800 hover:border-slate-600'
              }`}
            >
              {q.label}
            </button>
          ))}
        </div>

        <div className="flex gap-1 bg-slate-900 rounded-lg p-0.5 self-start">
          {(['1y', '2y', '5y'] as const).map((r) => (
            <button
              key={r}
              onClick={() => setRange(r)}
              className={`px-2.5 py-1 text-[11px] rounded-md uppercase cursor-pointer ${range === r ? 'bg-slate-700 text-white font-semibold' : 'text-slate-400'}`}
            >
              {r}
            </button>
          ))}
        </div>
      </div>

      {loading && (
        <div className="bg-[#0e1626] border border-slate-800 rounded-2xl p-16 flex flex-col items-center gap-3 text-slate-400">
          <Loader2 className="w-7 h-7 animate-spin text-sky-400" />
          <p className="text-sm">Analyzing live NSE data, indicators, walk-forward backtest &amp; Indian news for {shortSym(symbol)}…</p>
        </div>
      )}

      {error && !loading && (
        <div className="bg-rose-500/10 border border-rose-500/35 text-rose-200 rounded-2xl p-4 text-sm">{error}</div>
      )}

      {data && !loading && (
        <>
          {/* Header Quote & Verdict Bar */}
          <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-xl font-bold text-white">{shortSym(data.symbol)}</h2>
                <span className="text-xs px-2 py-0.5 rounded bg-slate-800 text-slate-300 font-mono">{data.meta.exchange} · INR</span>
                <span className="text-xs px-2.5 py-0.5 rounded-full bg-indigo-500/15 border border-indigo-500/30 text-indigo-300 font-medium">
                  Regime: {data.regime.label} (ADX {data.regime.adx})
                </span>
              </div>
              <p className="text-xs text-slate-400 mt-0.5">{data.meta.shortName} · 52W: {formatINR(data.meta.fiftyTwoWeekLow)} – {formatINR(data.meta.fiftyTwoWeekHigh)}</p>
              <div className="flex items-baseline gap-3 mt-2">
                <span className="text-3xl font-bold font-mono tabular-nums text-white">{formatINR(data.currentPrice)}</span>
                <span className={`text-sm font-semibold font-mono tabular-nums ${toneClass(data.change)}`}>
                  {data.change >= 0 ? '+' : ''}{data.change.toFixed(2)} ({formatPct(data.changePct)})
                </span>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-3">
              <div className="bg-slate-900/90 border border-slate-800 rounded-xl px-4 py-2.5 text-center">
                <p className="text-[10px] uppercase tracking-wider text-slate-400">Ensemble Verdict</p>
                <p className={`text-sm font-bold mt-0.5 ${data.ensemble.bias === 'BULLISH' ? 'text-emerald-400' : data.ensemble.bias === 'BEARISH' ? 'text-rose-400' : 'text-amber-300'}`}>
                  {data.ensemble.verdict}
                </p>
                <p className="text-[10px] text-slate-400 tabular-nums">Conf {data.ensemble.confidencePct}% · {data.ensemble.agreementPct}% aligned</p>
              </div>
              <div className="bg-slate-900/90 border border-slate-800 rounded-xl px-4 py-2.5 text-center">
                <p className="text-[10px] uppercase tracking-wider text-slate-400">ATR Trade Plan</p>
                <p className="text-xs font-mono text-slate-200 mt-0.5">
                  SL <span className="text-rose-400 font-semibold">{formatINR(data.ensemble.tradePlan.stopLoss, 0)}</span> · T1 <span className="text-emerald-400 font-semibold">{formatINR(data.ensemble.tradePlan.target1, 0)}</span>
                </p>
                <p className="text-[10px] text-slate-400">R:R 1:{data.ensemble.tradePlan.riskReward} · Risk {data.ensemble.tradePlan.riskPct}%</p>
              </div>
              <button
                onClick={() => onQuickTrade(data.symbol, data.currentPrice, data.ensemble.tradePlan.stopLoss, data.ensemble.tradePlan.target1)}
                className="inline-flex items-center gap-1.5 px-4 py-3 rounded-xl bg-sky-500 hover:bg-sky-400 text-slate-950 font-semibold text-xs transition cursor-pointer"
              >
                <ArrowRightLeft className="w-4 h-4" /> Paper Trade
              </button>
            </div>
          </div>

          {/* Main Candlestick + Subcharts */}
          <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
            <div className="xl:col-span-2 bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-sm font-semibold text-white">TradingView Candlestick, S/R, Indicators &amp; Patterns</h3>
                <div className="flex flex-wrap gap-1.5">
                  {(
                    [
                      ['sma20', 'SMA20'],
                      ['sma50', 'SMA50'],
                      ['sma200', 'SMA200'],
                      ['ema9', 'EMA9'],
                      ['bb', 'BB'],
                      ['sr', 'S/R'],
                      ['plan', 'SL/T1'],
                      ['patterns', 'Patterns'],
                    ] as const
                  ).map(([key, label]) => (
                    <button
                      key={key}
                      onClick={() => setOverlays((o) => ({ ...o, [key]: !o[key] }))}
                      className={`px-2 py-1 text-[10px] rounded-md border font-medium transition cursor-pointer ${
                        overlays[key]
                          ? 'bg-sky-500/20 border-sky-500/50 text-sky-200'
                          : 'bg-slate-900 border-slate-800 text-slate-500'
                      }`}
                    >
                      {label}
                    </button>
                  ))}
                </div>
              </div>

              <CandleChart data={data} overlays={overlays} />

              {/* Subchart */}
              <div className="pt-2 border-t border-slate-800/80">
                <div className="flex items-center justify-between mb-2">
                  <div className="flex gap-1 bg-slate-900 rounded-lg p-0.5">
                    {(['rsi', 'macd', 'adx'] as const).map((k) => (
                      <button
                        key={k}
                        onClick={() => setSubChart(k)}
                        className={`px-2.5 py-1 text-[10px] uppercase font-semibold rounded-md cursor-pointer ${
                          subChart === k ? 'bg-sky-500 text-slate-950' : 'text-slate-400'
                        }`}
                      >
                        {k === 'rsi' ? 'RSI (14)' : k === 'macd' ? 'MACD (12,26,9)' : 'ADX (14) Regime'}
                      </button>
                    ))}
                  </div>
                  <span className="text-[11px] font-mono text-slate-400">
                    RSI {data.snapshot.rsi14} · MACD {data.snapshot.macdHist >= 0 ? '+' : ''}{data.snapshot.macdHist} · ADX {data.snapshot.adx14} · Vol {data.snapshot.volRatio}x
                  </span>
                </div>
                <div className="h-[155px]">
                  <ResponsiveContainer width="100%" height="100%">
                    {subChart === 'rsi' ? (
                      <LineChart data={oscData}>
                        <CartesianGrid stroke="#172236" strokeDasharray="3 3" />
                        <XAxis dataKey="time" tick={{ fill: '#64748b', fontSize: 10 }} minTickGap={25} />
                        <YAxis domain={[0, 100]} tick={{ fill: '#94a3b8', fontSize: 10 }} width={32} />
                        <Tooltip contentStyle={{ backgroundColor: '#0b1220', borderColor: '#1e293b', borderRadius: 10, fontSize: 11 }} />
                        <ReferenceLine y={70} stroke="#ef4444" strokeDasharray="3 3" />
                        <ReferenceLine y={50} stroke="#475569" strokeDasharray="3 3" />
                        <ReferenceLine y={30} stroke="#10b981" strokeDasharray="3 3" />
                        <Line type="monotone" dataKey="rsi" name="RSI(14)" stroke="#38bdf8" strokeWidth={2} dot={false} />
                      </LineChart>
                    ) : subChart === 'macd' ? (
                      <ComposedChart data={oscData}>
                        <CartesianGrid stroke="#172236" strokeDasharray="3 3" />
                        <XAxis dataKey="time" tick={{ fill: '#64748b', fontSize: 10 }} minTickGap={25} />
                        <YAxis tick={{ fill: '#94a3b8', fontSize: 10 }} width={40} />
                        <Tooltip contentStyle={{ backgroundColor: '#0b1220', borderColor: '#1e293b', borderRadius: 10, fontSize: 11 }} />
                        <ReferenceLine y={0} stroke="#475569" />
                        <Bar dataKey="hist" name="Histogram">
                          {oscData.map((e, idx) => (
                            <Cell key={idx} fill={(e.hist ?? 0) >= 0 ? '#10b981' : '#ef4444'} />
                          ))}
                        </Bar>
                        <Line type="monotone" dataKey="macd" name="MACD" stroke="#38bdf8" strokeWidth={1.6} dot={false} />
                        <Line type="monotone" dataKey="signal" name="Signal" stroke="#f59e0b" strokeWidth={1.4} dot={false} />
                      </ComposedChart>
                    ) : (
                      <AreaChart data={oscData}>
                        <CartesianGrid stroke="#172236" strokeDasharray="3 3" />
                        <XAxis dataKey="time" tick={{ fill: '#64748b', fontSize: 10 }} minTickGap={25} />
                        <YAxis domain={[0, 60]} tick={{ fill: '#94a3b8', fontSize: 10 }} width={32} />
                        <Tooltip contentStyle={{ backgroundColor: '#0b1220', borderColor: '#1e293b', borderRadius: 10, fontSize: 11 }} />
                        <ReferenceLine y={25} stroke="#f59e0b" strokeDasharray="3 3" label={{ value: 'Trend 25', fill: '#f59e0b', fontSize: 10 }} />
                        <Area type="monotone" dataKey="adx" name="ADX(14)" stroke="#a855f7" fill="#a855f7" fillOpacity={0.22} />
                      </AreaChart>
                    )}
                  </ResponsiveContainer>
                </div>
              </div>
            </div>

            {/* Right Sidebar: 6-Pillar Confluence + Scenarios */}
            <div className="space-y-4">
              <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4 space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-semibold text-white flex items-center gap-1.5">
                    <Sparkles className="w-4 h-4 text-sky-400" /> 6-Pillar Ensemble Score
                  </h3>
                  <span className={`font-mono text-sm font-bold ${toneClass(data.ensemble.score)}`}>
                    {data.ensemble.score >= 0 ? '+' : ''}{data.ensemble.score.toFixed(2)}
                  </span>
                </div>
                <p className="text-[11px] text-slate-400 leading-relaxed">{data.regime.description}</p>
                <div className="space-y-2.5">
                  {data.pillars.map((p) => {
                    const pct = ((p.score + 1) / 2) * 100;
                    return (
                      <div key={p.id} className="space-y-1">
                        <div className="flex items-center justify-between text-[11px]">
                          <span className="text-slate-200 font-medium">{p.name} <span className="text-slate-500">({Math.round(p.weight * 100)}%)</span></span>
                          <span className={`font-mono font-semibold ${toneClass(p.score)}`}>{p.score >= 0 ? '+' : ''}{p.score.toFixed(2)}</span>
                        </div>
                        <div className="h-1.5 rounded-full bg-slate-900 overflow-hidden relative">
                          <div className="absolute left-1/2 top-0 bottom-0 w-px bg-slate-600" />
                          <div
                            style={{ width: `${pct}%` }}
                            className={`h-full rounded-full transition-all ${p.score > 0.12 ? 'bg-emerald-500' : p.score < -0.12 ? 'bg-rose-500' : 'bg-amber-400'}`}
                          />
                        </div>
                        <p className="text-[10px] text-slate-500 leading-tight">{p.detail}</p>
                      </div>
                    );
                  })}
                </div>
              </div>

              <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4 space-y-2.5">
                <h3 className="text-sm font-semibold text-white flex items-center gap-1.5">
                  <Target className="w-4 h-4 text-emerald-400" /> Most Probable Scenario
                </h3>
                <p className="text-xs font-semibold text-sky-300">{data.ensemble.mostProbableScenario}</p>
                <div className="space-y-2">
                  {data.ensemble.scenarios.map((s) => (
                    <div key={s.id} className="bg-slate-900/70 border border-slate-800 rounded-xl p-2.5">
                      <div className="flex items-center justify-between text-xs">
                        <span className="font-semibold text-slate-200">{s.name}</span>
                        <span className="font-mono font-bold text-white">{s.probability}%</span>
                      </div>
                      <div className="flex items-center justify-between text-[11px] mt-1 font-mono">
                        <span className="text-white">{formatINR(s.targetPrice)}</span>
                        <span className={toneClass(s.returnPct)}>{formatPct(s.returnPct)}</span>
                      </div>
                      <p className="text-[10px] text-slate-400 mt-1">{s.trigger}</p>
                    </div>
                  ))}
                </div>
                <div className="pt-1 border-t border-slate-800 text-[10px] font-mono text-slate-400 grid grid-cols-5 gap-1 text-center">
                  <div><span className="text-rose-400">S2</span><br />{data.supportResistance.pivots.S2.toFixed(0)}</div>
                  <div><span className="text-rose-300">S1</span><br />{data.supportResistance.pivots.S1.toFixed(0)}</div>
                  <div><span className="text-sky-300">P</span><br />{data.supportResistance.pivots.P.toFixed(0)}</div>
                  <div><span className="text-emerald-300">R1</span><br />{data.supportResistance.pivots.R1.toFixed(0)}</div>
                  <div><span className="text-emerald-400">R2</span><br />{data.supportResistance.pivots.R2.toFixed(0)}</div>
                </div>
              </div>
            </div>
          </div>

          {/* Walk-Forward Backtest + Stock Monte Carlo Fan */}
          <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
            <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4 space-y-3">
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="text-sm font-semibold text-white flex items-center gap-1.5">
                    <ShieldCheck className="w-4 h-4 text-emerald-400" /> Walk-Forward Backtest Accuracy Comparison
                  </h3>
                  <p className="text-[11px] text-slate-400">
                    Real {data.backtest.sampleSessions ?? 0} NSE trading sessions · {data.backtest.horizonDays ?? 10}-day swing · 0.2% cost deducted
                  </p>
                </div>
              </div>
              {data.backtest.available ? (
                <>
                  <div className="overflow-x-auto">
                    <table className="w-full text-xs font-mono">
                      <thead className="text-[10px] text-slate-400 uppercase border-b border-slate-800">
                        <tr>
                          <th className="text-left py-2">Model</th>
                          <th className="text-right py-2">Hit Rate</th>
                          <th className="text-right py-2">Return</th>
                          <th className="text-right py-2">Max DD</th>
                          <th className="text-right py-2">PF</th>
                          <th className="text-right py-2">Sharpe</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800/60">
                        <tr>
                          <td className="py-2.5 text-slate-300 font-sans">Ref SMA50 + RSI14</td>
                          <td className="text-right text-slate-300">{data.backtest.baseline.directionalAccuracyPct}%</td>
                          <td className={`text-right ${toneClass(data.backtest.baseline.totalReturnPct)}`}>{formatPct(data.backtest.baseline.totalReturnPct)}</td>
                          <td className="text-right text-rose-400">{data.backtest.baseline.maxDrawdownPct}%</td>
                          <td className="text-right text-slate-300">{data.backtest.baseline.profitFactor}</td>
                          <td className="text-right text-slate-300">{data.backtest.baseline.sharpe}</td>
                        </tr>
                        <tr className="bg-emerald-500/5">
                          <td className="py-2.5 text-emerald-300 font-sans font-semibold">Enhanced Regime-Adaptive</td>
                          <td className="text-right text-emerald-300 font-bold">{data.backtest.enhanced.directionalAccuracyPct}%</td>
                          <td className={`text-right font-bold ${toneClass(data.backtest.enhanced.totalReturnPct)}`}>{formatPct(data.backtest.enhanced.totalReturnPct)}</td>
                          <td className="text-right text-amber-300 font-semibold">{data.backtest.enhanced.maxDrawdownPct}%</td>
                          <td className="text-right text-emerald-300 font-semibold">{data.backtest.enhanced.profitFactor}</td>
                          <td className="text-right text-emerald-300 font-semibold">{data.backtest.enhanced.sharpe}</td>
                        </tr>
                      </tbody>
                    </table>
                  </div>
                  <div className="h-[140px]">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart
                        data={[
                          { metric: 'Hit Rate %', Baseline: data.backtest.baseline.directionalAccuracyPct, Enhanced: data.backtest.enhanced.directionalAccuracyPct },
                          { metric: 'Win Rate %', Baseline: data.backtest.baseline.winRatePct, Enhanced: data.backtest.enhanced.winRatePct },
                        ]}
                      >
                        <CartesianGrid stroke="#172236" strokeDasharray="3 3" />
                        <XAxis dataKey="metric" tick={{ fill: '#cbd5e1', fontSize: 11 }} />
                        <YAxis domain={[0, 100]} tick={{ fill: '#94a3b8', fontSize: 10 }} width={35} />
                        <Tooltip contentStyle={{ backgroundColor: '#0b1220', borderColor: '#1e293b', borderRadius: 10, fontSize: 11 }} />
                        <Bar dataKey="Baseline" fill="#64748b" radius={[4, 4, 0, 0]} />
                        <Bar dataKey="Enhanced" fill="#10b981" radius={[4, 4, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </>
              ) : (
                <p className="text-xs text-slate-400">Need at least 120 daily candles for walk-forward evaluation.</p>
              )}
            </div>

            <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4">
              <div className="flex items-center justify-between mb-3">
                <div>
                  <h3 className="text-sm font-semibold text-white">30-Day Monte Carlo Price Cone ({shortSym(data.symbol)})</h3>
                  <p className="text-[11px] text-slate-400">600 Student-t paths · Expected {formatINR(data.monteCarlo.expectedPrice)} ({formatPct(data.monteCarlo.expectedReturnPct)})</p>
                </div>
                <span className="text-[11px] font-semibold px-2.5 py-1 rounded-full bg-sky-500/15 border border-sky-500/30 text-sky-300">
                  P(Up): {data.monteCarlo.probPositivePct}%
                </span>
              </div>
              <div className="h-[225px]">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={data.monteCarlo.fan}>
                    <CartesianGrid stroke="#172236" strokeDasharray="3 3" />
                    <XAxis dataKey="day" tick={{ fill: '#94a3b8', fontSize: 10 }} tickFormatter={(v) => `D${v}`} />
                    <YAxis domain={['auto', 'auto']} tick={{ fill: '#94a3b8', fontSize: 10 }} width={52} tickFormatter={(v) => `₹${v}`} />
                    <Tooltip contentStyle={{ backgroundColor: '#0b1220', borderColor: '#1e293b', borderRadius: 10, fontSize: 11 }} formatter={(v: unknown) => [formatINR(Number(v)), '']} />
                    <ReferenceLine y={data.currentPrice} stroke="#64748b" strokeDasharray="3 3" />
                    <Area type="monotone" dataKey="p95" name="P95" stroke="#10b981" fill="#10b981" fillOpacity={0.1} />
                    <Area type="monotone" dataKey="p75" name="P75" stroke="#38bdf8" fill="#38bdf8" fillOpacity={0.15} />
                    <Area type="monotone" dataKey="p50" name="Median" stroke="#ffffff" strokeWidth={2} fill="none" />
                    <Area type="monotone" dataKey="p25" name="P25" stroke="#f59e0b" fill="none" />
                    <Area type="monotone" dataKey="p5" name="P5" stroke="#ef4444" fill="none" />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          {/* Stock-Specific Live News */}
          <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4">
            <div className="flex items-center justify-between mb-3">
              <h3 className="text-sm font-semibold text-white">Live Indian News for {shortSym(data.symbol)}</h3>
              <span className={`px-2.5 py-1 rounded-full border text-xs font-medium ${sentimentBadgeClass(data.news.sentiment.label)}`}>
                {data.news.sentiment.label} ({data.news.sentiment.score >= 0 ? '+' : ''}{data.news.sentiment.score.toFixed(2)}) · {data.news.sentiment.bullishCount}↑ / {data.news.sentiment.neutralCount}→ / {data.news.sentiment.bearishCount}↓
              </span>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
              {data.news.articles.slice(0, 6).map((a) => (
                <a
                  key={a.id}
                  href={a.link}
                  target="_blank"
                  rel="noreferrer"
                  className="bg-slate-900/60 hover:bg-slate-800/70 border border-slate-800 rounded-xl p-3 transition flex flex-col justify-between gap-2"
                >
                  <div>
                    <div className="flex items-center justify-between gap-2 mb-1.5">
                      <span className="text-[10px] text-slate-400 truncate">{a.source}</span>
                      <span className={`text-[10px] px-1.5 py-0.5 rounded border shrink-0 ${sentimentBadgeClass(a.sentimentLabel)}`}>
                        {a.sentimentLabel}
                      </span>
                    </div>
                    <p className="text-xs font-medium text-slate-100 leading-snug line-clamp-2">{a.title}</p>
                  </div>
                  <div className="flex items-center justify-between text-[10px] text-slate-500">
                    <span>{a.publishedAt}</span>
                    <ExternalLink className="w-3 h-3" />
                  </div>
                </a>
              ))}
            </div>
          </div>
        </>
      )}
    </div>
  );
};
