import React, { useState } from 'react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from 'recharts';
import {
  Activity,
  AlertTriangle,
  ArrowUpRight,
  CheckCircle2,
  Compass,
  Info,
  Pencil,
  ShieldAlert,
  Sparkles,
  Trash2,
  TrendingDown,
  TrendingUp,
} from 'lucide-react';
import { api } from '../api';
import type { PortfolioAnalysis } from '../types';
import { formatINR, formatPct, formatSignedINR, sentimentBadgeClass, toneClass } from '../utils/format';

interface Props {
  data: PortfolioAnalysis;
  horizon: number;
  onHorizonChange: (h: number) => void;
  onSelectStock: (symbol: string) => void;
  onUploadNew?: () => void;
  onResetDemo?: () => void;
  onRefresh?: () => void;
}

const SECTOR_COLORS = ['#38bdf8', '#10b981', '#a855f7', '#f59e0b', '#f43f5e', '#2dd4bf', '#6366f1', '#fb923c'];

function corrColor(val: number): string {
  if (val >= 0.75) return 'bg-rose-500/75 text-white';
  if (val >= 0.5) return 'bg-amber-500/55 text-amber-50';
  if (val >= 0.25) return 'bg-sky-500/35 text-sky-100';
  if (val > -0.25) return 'bg-slate-800/80 text-slate-300';
  return 'bg-emerald-500/50 text-emerald-50';
}

export const PortfolioTab: React.FC<Props> = ({ data, horizon, onHorizonChange, onSelectStock, onUploadNew, onResetDemo, onRefresh }) => {
  const [curveMode, setCurveMode] = useState<'equity' | 'drawdown'>('equity');
  const [editHolding, setEditHolding] = useState<{ symbol: string; short: string; qty: string; avg: string; sl: string; target: string } | null>(null);
  const [busySym, setBusySym] = useState<string | null>(null);
  const { account, journalStats, riskMetrics, monteCarlo, sectors, holdings, diagnostics, accuracyComparison, stressTests, activeSource } = data;
  const mostProb = monteCarlo.scenarios.find((s) => s.id === monteCarlo.mostProbableId) || monteCarlo.scenarios[1];
  const isCustomUpload = Boolean(activeSource?.isCustom);

  return (
    <div className="space-y-5">
      {/* Active Default Portfolio Source Banner */}
      <div className={`rounded-2xl border p-3.5 flex flex-wrap items-center justify-between gap-3 ${
        isCustomUpload ? 'bg-emerald-500/8 border-emerald-500/35' : 'bg-[#0e1626] border-slate-800/90'
      }`}>
        <div className="text-xs space-y-0.5">
          <p className="font-semibold text-white flex flex-wrap items-center gap-2">
            <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase ${
              isCustomUpload ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/40' : 'bg-sky-500/15 text-sky-300 border border-sky-500/30'
            }`}>
              {isCustomUpload ? `Active ${activeSource?.type.toUpperCase()} Portfolio` : 'Default Demo Portfolio'}
            </span>
            <span>{activeSource?.name || 'Demo Portfolio (5 Reference Stocks)'}</span>
          </p>
          <p className="text-[11px] text-slate-400">
            {holdings.length} holdings · Last synced {activeSource?.updatedAt || data.updatedAt} · Every graph, scenario, stress test &amp; ₹1L comparison below is tailored to this portfolio.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {onUploadNew && (
            <button
              onClick={onUploadNew}
              className="px-3 py-1.5 rounded-xl bg-sky-500 hover:bg-sky-400 text-slate-950 font-bold text-xs cursor-pointer transition"
            >
              Upload New CSV / Excel
            </button>
          )}
          {isCustomUpload && onResetDemo && (
            <button
              onClick={onResetDemo}
              className="px-3 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 font-medium text-xs cursor-pointer transition"
            >
              Reset Demo
            </button>
          )}
        </div>
      </div>

      {/* KPI Strip */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3.5">
        <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4">
          <p className="text-xs font-medium text-slate-400">Total Portfolio Value</p>
          <p className="mt-1.5 text-2xl font-bold tabular-nums text-white">{formatINR(account.totalEquity, 0)}</p>
          <p className="mt-1 text-xs text-slate-400 tabular-nums">
            {isCustomUpload
              ? `Invested ${formatINR(account.investedValue, 0)}`
              : `Cash ${formatINR(account.cashBalance, 0)} · ${account.capitalUtilizationPct}% deployed`}
          </p>
        </div>

        <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4">
          <p className="text-xs font-medium text-slate-400">{isCustomUpload ? 'Unrealised P&L (Live vs Avg)' : 'Net P&L (After Charges)'}</p>
          <p className={`mt-1.5 text-2xl font-bold tabular-nums ${toneClass(account.netPnl)}`}>
            {formatSignedINR(account.netPnl, 0)}
          </p>
          <p className="mt-1 text-xs tabular-nums flex items-center gap-1.5">
            <span className={toneClass(account.netPnlPct)}>{formatPct(account.netPnlPct)}</span>
            <span className="text-slate-500">· Day {formatSignedINR(account.dayPnl, 0)}</span>
          </p>
        </div>

        <div className="bg-[#0e1626] border border-sky-500/35 rounded-2xl p-4 relative overflow-hidden">
          <div className="absolute -right-4 -top-4 w-20 h-20 bg-sky-500/10 rounded-full blur-xl" />
          <p className="text-xs font-medium text-sky-300 flex items-center gap-1">
            <Sparkles className="w-3.5 h-3.5" /> Most Probable ({horizon}D)
          </p>
          <p className="mt-1.5 text-xl font-bold tabular-nums text-white">
            {monteCarlo.available ? formatINR(monteCarlo.expectedTotalEquity, 0) : '—'}
          </p>
          <p className="mt-1 text-xs tabular-nums">
            <span className={toneClass(monteCarlo.expectedChangePct)}>{formatPct(monteCarlo.expectedChangePct)}</span>
            <span className="text-slate-400"> · {mostProb ? `${mostProb.probability}% likely` : ''}</span>
          </p>
        </div>

        <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4">
          <p className="text-xs font-medium text-slate-400">{isCustomUpload ? 'Holdings & Beta vs NIFTY' : 'Win Rate & Expectancy'}</p>
          <p className="mt-1.5 text-2xl font-bold tabular-nums text-white">
            {isCustomUpload ? `${riskMetrics.betaVsNifty.toFixed(2)}β` : `${journalStats.winRatePct}%`}
          </p>
          <p className="mt-1 text-xs tabular-nums">
            {isCustomUpload ? (
              <span className="text-slate-400">Vol {riskMetrics.annualizedVolatilityPct}% · Sharpe {riskMetrics.sharpeRatio}</span>
            ) : (
              <>
                <span className={toneClass(journalStats.expectancyInr)}>Exp {formatSignedINR(journalStats.expectancyInr, 0)}/trade</span>
                <span className="text-slate-500"> · PF {journalStats.profitFactor}</span>
              </>
            )}
          </p>
        </div>

        <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4">
          <p className="text-xs font-medium text-slate-400">Diversification &amp; News</p>
          <p className="mt-1.5 text-2xl font-bold tabular-nums text-white">
            {data.diversificationScore.toFixed(0)}<span className="text-sm text-slate-400 font-normal">/100</span>
          </p>
          <p className="mt-1 text-xs flex items-center gap-1.5">
            <span className={`px-2 py-0.5 rounded-full border text-[10px] font-medium ${sentimentBadgeClass(data.weightedNewsSentiment.label)}`}>
              News: {data.weightedNewsSentiment.label} ({data.weightedNewsSentiment.score >= 0 ? '+' : ''}{data.weightedNewsSentiment.score.toFixed(2)})
            </span>
          </p>
        </div>
      </div>

      {/* Hero Scenario Deduction Banner */}
      {monteCarlo.available && (
        <div className="bg-gradient-to-br from-[#0e192d] via-[#0d1525] to-[#0c1423] border border-sky-500/25 rounded-2xl p-5 shadow-lg">
          <div className="flex flex-col lg:flex-row lg:items-start lg:justify-between gap-4">
            <div className="space-y-2 flex-1">
              <div className="flex flex-wrap items-center gap-2.5">
                <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-sky-500/15 border border-sky-500/35 text-sky-300 text-xs font-semibold">
                  <Compass className="w-3.5 h-3.5" /> Deduced Most Probable Scenario
                </span>
                <span className="text-xs text-slate-400">
                  1,000 Cholesky-correlated Student-t Monte Carlo paths · India VIX {monteCarlo.indiaVix}
                </span>
              </div>
              <h2 className="text-xl font-bold text-white flex items-center gap-2">
                {monteCarlo.mostProbableTitle}
                <span className="text-sm font-semibold text-sky-400">
                  ({mostProb?.probability}% Probability)
                </span>
              </h2>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3 pt-1">
                {monteCarlo.scenarios.map((sc) => {
                  const isMost = sc.id === monteCarlo.mostProbableId;
                  const ring = sc.id === 'bull' ? 'border-emerald-500/40 bg-emerald-500/5' : sc.id === 'bear' ? 'border-rose-500/40 bg-rose-500/5' : 'border-sky-500/45 bg-sky-500/8';
                  return (
                    <div key={sc.id} className={`rounded-xl p-3 border ${ring} ${isMost ? 'ring-1 ring-sky-400/50' : ''}`}>
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-semibold text-slate-200">{sc.name}</span>
                        <span className="text-xs font-bold tabular-nums px-2 py-0.5 rounded-full bg-slate-900/80 text-white">
                          {sc.probability}%
                        </span>
                      </div>
                      <div className="mt-1.5 flex items-baseline gap-2">
                        <span className="text-lg font-bold tabular-nums text-white">{formatINR(sc.projectedValue, 0)}</span>
                        <span className={`text-xs font-semibold tabular-nums ${toneClass(sc.changeInr)}`}>
                          {formatSignedINR(sc.changeInr, 0)} ({formatPct(sc.changePct, 1)})
                        </span>
                      </div>
                      <p className="mt-1 text-[11px] text-slate-400 leading-snug">{sc.summary}</p>
                    </div>
                  );
                })}
              </div>
              {/* Probability Distribution Bar */}
              <div className="pt-1">
                <div className="flex h-2.5 w-full overflow-hidden rounded-full bg-slate-900">
                  {monteCarlo.scenarios.map((sc) => (
                    <div
                      key={sc.id}
                      style={{ width: `${sc.probability}%` }}
                      className={sc.id === 'bull' ? 'bg-emerald-500' : sc.id === 'bear' ? 'bg-rose-500' : 'bg-sky-500'}
                      title={`${sc.name}: ${sc.probability}%`}
                    />
                  ))}
                </div>
              </div>
            </div>

            <div className="lg:w-80 space-y-3 bg-slate-950/40 rounded-xl p-3.5 border border-slate-800/80">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-slate-300">Forecast Horizon</span>
                <div className="flex gap-1 bg-slate-900 rounded-lg p-0.5">
                  {[30, 60, 90].map((h) => (
                    <button
                      key={h}
                      onClick={() => onHorizonChange(h)}
                      className={`px-2.5 py-1 text-xs rounded-md font-medium transition cursor-pointer ${
                        horizon === h ? 'bg-sky-500 text-slate-950 font-semibold' : 'text-slate-400 hover:text-white'
                      }`}
                    >
                      {h}D
                    </button>
                  ))}
                </div>
              </div>
              <div className="space-y-1.5">
                <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Why this scenario wins</p>
                {monteCarlo.rationale?.map((line, i) => (
                  <p key={i} className="text-[11px] text-slate-300 leading-relaxed flex gap-1.5">
                    <span className="text-sky-400 shrink-0">•</span>
                    <span>{line}</span>
                  </p>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Row 1: Monte Carlo Fan Chart + Equity Curve vs NIFTY 50 */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4">
          <div className="flex items-center justify-between mb-3">
            <div>
              <h3 className="text-sm font-semibold text-white">Scenario Probability Cone ({horizon} Trading Days)</h3>
              <p className="text-[11px] text-slate-400">Correlated Monte Carlo P5–P95 &amp; P25–P75 intervals + median trajectory (₹)</p>
            </div>
            <span className="text-[11px] text-emerald-300 bg-emerald-500/10 border border-emerald-500/25 px-2.5 py-1 rounded-full font-medium tabular-nums">
              P(Profit): {monteCarlo.probProfitPct ?? 0}%
            </span>
          </div>
          <div className="h-[270px]">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={monteCarlo.fan}>
                <defs>
                  <linearGradient id="mcOuter" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#38bdf8" stopOpacity={0.18} />
                    <stop offset="95%" stopColor="#38bdf8" stopOpacity={0.03} />
                  </linearGradient>
                  <linearGradient id="mcInner" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#10b981" stopOpacity={0.28} />
                    <stop offset="95%" stopColor="#10b981" stopOpacity={0.05} />
                  </linearGradient>
                </defs>
                <CartesianGrid stroke="#172236" strokeDasharray="3 3" />
                <XAxis dataKey="day" tick={{ fill: '#94a3b8', fontSize: 11 }} tickFormatter={(v) => `D${v}`} />
                <YAxis
                  domain={['auto', 'auto']}
                  tick={{ fill: '#94a3b8', fontSize: 11 }}
                  tickFormatter={(v) => `₹${(v / 1000).toFixed(0)}k`}
                  width={56}
                />
                <Tooltip
                  contentStyle={{ backgroundColor: '#0b1220', borderColor: '#1e293b', borderRadius: 12, fontSize: 12 }}
                  formatter={(val: unknown, name: unknown) => [formatINR(Number(val), 0), String(name)]}
                  labelFormatter={(l) => `Trading Day +${l}`}
                />
                <ReferenceLine y={account.totalEquity} stroke="#64748b" strokeDasharray="4 4" />
                <Area type="monotone" dataKey="p95" name="Bull Tail (P95)" stroke="#10b981" strokeWidth={1.5} strokeDasharray="3 3" fill="url(#mcOuter)" />
                <Area type="monotone" dataKey="p75" name="Upper Base (P75)" stroke="#38bdf8" strokeWidth={1.2} fill="url(#mcInner)" />
                <Area type="monotone" dataKey="p50" name="Median (Most Likely)" stroke="#f8fafc" strokeWidth={2.5} fill="none" />
                <Area type="monotone" dataKey="p25" name="Lower Base (P25)" stroke="#f59e0b" strokeWidth={1.2} fill="none" />
                <Area type="monotone" dataKey="p5" name="Bear Tail (P5)" stroke="#ef4444" strokeWidth={1.5} strokeDasharray="3 3" fill="none" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4">
          <div className="flex items-center justify-between mb-3">
            <div>
              <h3 className="text-sm font-semibold text-white">
                {curveMode === 'equity' ? '1Y Backtested Equity Curve vs NIFTY 50' : 'Underwater Drawdown (%)'}
              </h3>
              <p className="text-[11px] text-slate-400">
                Sharpe {riskMetrics.sharpeRatio} · Sortino {riskMetrics.sortinoRatio} · Beta {riskMetrics.betaVsNifty} · Max DD {riskMetrics.maxDrawdownPct}%
              </p>
            </div>
            <div className="flex gap-1 bg-slate-900 rounded-lg p-0.5">
              <button
                onClick={() => setCurveMode('equity')}
                className={`px-2.5 py-1 text-[11px] rounded-md cursor-pointer ${curveMode === 'equity' ? 'bg-sky-500 text-slate-950 font-semibold' : 'text-slate-400'}`}
              >
                vs NIFTY
              </button>
              <button
                onClick={() => setCurveMode('drawdown')}
                className={`px-2.5 py-1 text-[11px] rounded-md cursor-pointer ${curveMode === 'drawdown' ? 'bg-rose-500 text-white font-semibold' : 'text-slate-400'}`}
              >
                Drawdown
              </button>
            </div>
          </div>
          <div className="h-[270px]">
            <ResponsiveContainer width="100%" height="100%">
              {curveMode === 'equity' ? (
                <LineChart data={data.equityCurve}>
                  <CartesianGrid stroke="#172236" strokeDasharray="3 3" />
                  <XAxis dataKey="date" tick={{ fill: '#94a3b8', fontSize: 10 }} tickFormatter={(d) => String(d).slice(5)} minTickGap={30} />
                  <YAxis domain={['auto', 'auto']} tick={{ fill: '#94a3b8', fontSize: 11 }} tickFormatter={(v) => `₹${(v / 1000).toFixed(0)}k`} width={56} />
                  <Tooltip
                    contentStyle={{ backgroundColor: '#0b1220', borderColor: '#1e293b', borderRadius: 12, fontSize: 12 }}
                    formatter={(val: unknown, name: unknown) => [formatINR(Number(val), 0), String(name)]}
                  />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <ReferenceLine y={100000} stroke="#475569" strokeDasharray="3 3" />
                  <Line type="monotone" dataKey="portfolio" name="Your Portfolio" stroke="#38bdf8" strokeWidth={2.2} dot={false} />
                  <Line type="monotone" dataKey="nifty50" name="NIFTY 50" stroke="#a855f7" strokeWidth={1.8} strokeDasharray="4 3" dot={false} />
                </LineChart>
              ) : (
                <AreaChart data={data.drawdownCurve}>
                  <CartesianGrid stroke="#172236" strokeDasharray="3 3" />
                  <XAxis dataKey="date" tick={{ fill: '#94a3b8', fontSize: 10 }} tickFormatter={(d) => String(d).slice(5)} minTickGap={30} />
                  <YAxis tick={{ fill: '#94a3b8', fontSize: 11 }} tickFormatter={(v) => `${v}%`} width={48} />
                  <Tooltip
                    contentStyle={{ backgroundColor: '#0b1220', borderColor: '#1e293b', borderRadius: 12, fontSize: 12 }}
                    formatter={(val: unknown) => [`${Number(val).toFixed(2)}%`, 'Drawdown']}
                  />
                  <Area type="monotone" dataKey="drawdownPct" stroke="#ef4444" fill="#ef4444" fillOpacity={0.22} />
                </AreaChart>
              )}
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Row 2: Sector Donut + Risk-Return Scatter + Correlation Heatmap */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4">
          <h3 className="text-sm font-semibold text-white">Sector Allocation</h3>
          <p className="text-[11px] text-slate-400 mb-2">Concentration check (target &lt; 35% per sector)</p>
          <div className="h-[220px]">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={sectors} dataKey="weightPct" nameKey="sector" innerRadius={55} outerRadius={85} paddingAngle={3}>
                  {sectors.map((_, idx) => (
                    <Cell key={idx} fill={SECTOR_COLORS[idx % SECTOR_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip
                  contentStyle={{ backgroundColor: '#0b1220', borderColor: '#1e293b', borderRadius: 12, fontSize: 12 }}
                  formatter={(v: unknown) => [`${Number(v).toFixed(1)}%`, 'Weight']}
                />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <div className="space-y-1.5 mt-1">
            {sectors.map((s, idx) => (
              <div key={s.sector} className="flex items-center justify-between text-xs">
                <span className="flex items-center gap-2 text-slate-300 truncate">
                  <span className="w-2.5 h-2.5 rounded-sm shrink-0" style={{ backgroundColor: SECTOR_COLORS[idx % SECTOR_COLORS.length] }} />
                  {s.sector}
                </span>
                <span className={`font-mono tabular-nums font-medium ${s.weightPct > 35 ? 'text-amber-300' : 'text-slate-200'}`}>
                  {s.weightPct.toFixed(1)}%
                </span>
              </div>
            ))}
          </div>
        </div>

        <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4">
          <h3 className="text-sm font-semibold text-white">Risk vs Return Map (1Y Annualized)</h3>
          <p className="text-[11px] text-slate-400 mb-2">Holdings vs Your Portfolio vs NIFTY 50</p>
          <div className="h-[250px]">
            <ResponsiveContainer width="100%" height="100%">
              <ScatterChart margin={{ top: 10, right: 15, bottom: 10, left: 0 }}>
                <CartesianGrid stroke="#172236" strokeDasharray="3 3" />
                <XAxis type="number" dataKey="riskPct" name="Volatility" unit="%" tick={{ fill: '#94a3b8', fontSize: 10 }} />
                <YAxis type="number" dataKey="returnPct" name="Return" unit="%" tick={{ fill: '#94a3b8', fontSize: 10 }} width={45} />
                <ZAxis type="number" dataKey="weightPct" range={[65, 220]} />
                <ReferenceLine y={0} stroke="#475569" strokeDasharray="3 3" />
                <Tooltip
                  cursor={{ strokeDasharray: '3 3' }}
                  contentStyle={{ backgroundColor: '#0b1220', borderColor: '#1e293b', borderRadius: 12, fontSize: 12 }}
                  formatter={(v: unknown, name: unknown) => [`${Number(v).toFixed(1)}%`, String(name)]}
                  labelFormatter={(_, payload) => payload?.[0]?.payload?.label || ''}
                />
                <Scatter data={data.riskReturnPoints} fill="#38bdf8">
                  {data.riskReturnPoints.map((pt, i) => (
                    <Cell
                      key={i}
                      fill={pt.type === 'portfolio' ? '#10b981' : pt.type === 'benchmark' ? '#a855f7' : '#38bdf8'}
                    />
                  ))}
                </Scatter>
              </ScatterChart>
            </ResponsiveContainer>
          </div>
          <div className="flex flex-wrap gap-2 mt-1 text-[10px] text-slate-400">
            <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-emerald-500" /> Portfolio</span>
            <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-purple-500" /> NIFTY 50</span>
            <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-sky-400" /> Holdings</span>
            <span className="ml-auto tabular-nums">VaR95: <strong className="text-rose-300">{formatINR(riskMetrics.var95DailyInr, 0)}/d</strong></span>
          </div>
        </div>

        <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4">
          <h3 className="text-sm font-semibold text-white">Correlation Matrix (Pearson r)</h3>
          <p className="text-[11px] text-slate-400 mb-3">High r (&gt;0.70) means duplicate risk exposure</p>
          {data.correlationMatrix.symbols.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="w-full text-[11px] font-mono border-separate border-spacing-1">
                <thead>
                  <tr>
                    <th />
                    {data.correlationMatrix.symbols.map((s) => (
                      <th key={s} className="text-slate-400 font-medium px-1 py-1 text-center">{s.slice(0, 6)}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {data.correlationMatrix.matrix.map((row, i) => (
                    <tr key={i}>
                      <td className="text-slate-400 font-medium pr-1">{data.correlationMatrix.symbols[i].slice(0, 6)}</td>
                      {row.map((val, j) => (
                        <td
                          key={j}
                          className={`rounded-md text-center py-2 px-1 tabular-nums font-semibold ${i === j ? 'bg-slate-700/70 text-white' : corrColor(val)}`}
                        >
                          {val.toFixed(2)}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="text-xs text-slate-500 py-10 text-center">Add 2+ holdings to compute correlation matrix.</p>
          )}
        </div>
      </div>

      {/* Row 3: India Macro Stress Tests + Accuracy Comparison */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4">
          <h3 className="text-sm font-semibold text-white">India Macro Stress Tests (₹ Impact)</h3>
          <p className="text-[11px] text-slate-400 mb-3">Sector-calibrated shocks across RBI, NIFTY, IT/USD &amp; India VIX scenarios</p>
          <div className="h-[245px]">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={stressTests} layout="vertical" margin={{ left: 10, right: 20 }}>
                <CartesianGrid stroke="#172236" strokeDasharray="3 3" horizontal={false} />
                <XAxis type="number" tick={{ fill: '#94a3b8', fontSize: 10 }} tickFormatter={(v) => `₹${(v / 1000).toFixed(0)}k`} />
                <YAxis type="category" dataKey="name" width={155} tick={{ fill: '#cbd5e1', fontSize: 10 }} />
                <Tooltip
                  contentStyle={{ backgroundColor: '#0b1220', borderColor: '#1e293b', borderRadius: 12, fontSize: 12 }}
                  formatter={(v: unknown) => [formatSignedINR(Number(v), 0), 'Portfolio Impact']}
                />
                <ReferenceLine x={0} stroke="#475569" />
                <Bar dataKey="portfolioImpactInr" radius={[0, 6, 6, 0]}>
                  {stressTests.map((s) => (
                    <Cell key={s.id} fill={s.portfolioImpactInr >= 0 ? '#10b981' : '#ef4444'} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4">
          <div className="flex items-center justify-between mb-3">
            <div>
              <h3 className="text-sm font-semibold text-white">Out-of-Sample Accuracy: Ref Repo vs Enhanced Engine</h3>
              <p className="text-[11px] text-slate-400">Walk-forward 10-day swing hit rate on real NSE history (2Y candles)</p>
            </div>
            <span className={`text-xs font-bold px-2.5 py-1 rounded-full border ${accuracyComparison.improvementPct >= 0 ? 'bg-emerald-500/15 border-emerald-500/30 text-emerald-300' : 'bg-amber-500/15 border-amber-500/30 text-amber-300'}`}>
              Avg Δ {formatPct(accuracyComparison.improvementPct, 1)}
            </span>
          </div>
          <div className="h-[245px]">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={accuracyComparison.perStock}>
                <CartesianGrid stroke="#172236" strokeDasharray="3 3" />
                <XAxis dataKey="symbol" tick={{ fill: '#cbd5e1', fontSize: 11 }} />
                <YAxis domain={[0, 80]} tick={{ fill: '#94a3b8', fontSize: 11 }} tickFormatter={(v) => `${v}%`} width={42} />
                <Tooltip
                  contentStyle={{ backgroundColor: '#0b1220', borderColor: '#1e293b', borderRadius: 12, fontSize: 12 }}
                  formatter={(v: unknown, name: unknown) => [`${Number(v).toFixed(1)}%`, String(name)]}
                />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <ReferenceLine y={50} stroke="#64748b" strokeDasharray="3 3" />
                <Bar dataKey="baselinePct" name="Ref SMA50 + RSI14" fill="#64748b" radius={[4, 4, 0, 0]} />
                <Bar dataKey="enhancedPct" name="Enhanced Regime-Adaptive" fill="#10b981" radius={[4, 4, 0, 0]} />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Diagnostics */}
      <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4">
        <h3 className="text-sm font-semibold text-white mb-3 flex items-center gap-2">
          <Activity className="w-4 h-4 text-sky-400" /> Automated Portfolio Diagnostics &amp; Risk Checks
        </h3>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
          {diagnostics.map((d, i) => {
            const Icon = d.severity === 'danger' ? ShieldAlert : d.severity === 'warning' ? AlertTriangle : d.severity === 'ok' ? CheckCircle2 : Info;
            const style =
              d.severity === 'danger'
                ? 'border-rose-500/35 bg-rose-500/8 text-rose-200'
                : d.severity === 'warning'
                ? 'border-amber-500/35 bg-amber-500/8 text-amber-200'
                : d.severity === 'ok'
                ? 'border-emerald-500/35 bg-emerald-500/8 text-emerald-200'
                : 'border-sky-500/30 bg-sky-500/8 text-sky-200';
            return (
              <div key={i} className={`rounded-xl border p-3 ${style}`}>
                <div className="flex items-start gap-2">
                  <Icon className="w-4 h-4 shrink-0 mt-0.5" />
                  <div>
                    <p className="text-xs font-semibold">{d.title}</p>
                    <p className="text-[11px] opacity-85 mt-0.5 leading-relaxed">{d.detail}</p>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Live Holdings Table */}
      <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl overflow-hidden">
        <div className="p-4 border-b border-slate-800 flex items-center justify-between">
          <div>
            <h3 className="text-sm font-semibold text-white">Live Holdings &amp; Signal Deductions</h3>
            <p className="text-[11px] text-slate-400">Click any NSE stock row to open full TradingView candlestick, indicators, news &amp; backtest lab</p>
          </div>
          <span className="text-[11px] text-slate-400 tabular-nums">{holdings.length} active positions</span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="bg-slate-900/70 text-slate-400 text-[11px] uppercase tracking-wider">
              <tr>
                <th className="text-left px-4 py-3">Stock</th>
                <th className="text-right px-3 py-3">Qty</th>
                <th className="text-right px-3 py-3">Avg / LTP</th>
                <th className="text-right px-3 py-3">Value (Wt)</th>
                <th className="text-right px-3 py-3">P&amp;L</th>
                <th className="text-center px-3 py-3">Regime / RSI</th>
                <th className="text-center px-3 py-3">News</th>
                <th className="text-center px-3 py-3">Signal Verdict</th>
                <th className="text-right px-4 py-3">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {holdings.map((h) => (
                <tr
                  key={h.symbol}
                  onClick={() => onSelectStock(h.symbol)}
                  className="hover:bg-slate-800/45 cursor-pointer transition"
                >
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-2">
                      <div>
                        <p className="font-semibold text-white flex items-center gap-1">
                          {h.short}
                          <ArrowUpRight className="w-3 h-3 text-slate-500" />
                          {h.refRepo && <span className="text-[9px] px-1.5 py-0.5 rounded bg-sky-500/15 text-sky-300 border border-sky-500/25">REF</span>}
                        </p>
                        <p className="text-[10px] text-slate-400">{h.sector}</p>
                      </div>
                    </div>
                  </td>
                  <td className="px-3 py-3 text-right font-mono tabular-nums text-slate-200">{h.quantity}</td>
                  <td className="px-3 py-3 text-right font-mono tabular-nums">
                    <div className="text-white">{formatINR(h.ltp)}</div>
                    <div className="text-[10px] text-slate-500">Avg {formatINR(h.avgPrice)}</div>
                  </td>
                  <td className="px-3 py-3 text-right font-mono tabular-nums">
                    <div className="text-white">{formatINR(h.marketValue, 0)}</div>
                    <div className="text-[10px] text-slate-400">{h.weightPct.toFixed(1)}%</div>
                  </td>
                  <td className="px-3 py-3 text-right font-mono tabular-nums">
                    <div className={`font-semibold ${toneClass(h.pnl)}`}>{formatSignedINR(h.pnl, 0)}</div>
                    <div className={`text-[10px] ${toneClass(h.pnlPct)}`}>{formatPct(h.pnlPct)}</div>
                  </td>
                  <td className="px-3 py-3 text-center">
                    {h.signal ? (
                      <div>
                        <div className="text-[10px] text-slate-300">{h.signal.regime.replace(' / Oscillating Market', '')}</div>
                        <div className="text-[10px] font-mono text-slate-400">RSI {h.signal.rsi14} · ADX {h.signal.adx14}</div>
                      </div>
                    ) : '—'}
                  </td>
                  <td className="px-3 py-3 text-center">
                    <span className={`px-2 py-0.5 rounded-full border text-[10px] font-medium ${sentimentBadgeClass(h.sentiment.label)}`}>
                      {h.sentiment.label}
                    </span>
                  </td>
                  <td className="px-3 py-3 text-center">
                    {h.signal ? (
                      <div className="inline-flex flex-col items-center gap-0.5">
                        <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold border ${
                          h.signal.bias === 'BULLISH'
                            ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
                            : h.signal.bias === 'BEARISH'
                            ? 'bg-rose-500/15 text-rose-300 border-rose-500/30'
                            : 'bg-amber-500/15 text-amber-300 border-amber-500/30'
                        }`}>
                          {h.signal.bias === 'BULLISH' ? <TrendingUp className="w-3 h-3" /> : h.signal.bias === 'BEARISH' ? <TrendingDown className="w-3 h-3" /> : null}
                          {h.signal.verdict}
                        </span>
                        <span className="text-[10px] text-slate-400 tabular-nums">{h.signal.confidencePct}% conf</span>
                      </div>
                    ) : '—'}
                  </td>
                  <td className="px-4 py-3 text-right whitespace-nowrap" onClick={(e) => e.stopPropagation()}>
                    <div className="inline-flex items-center gap-1">
                      <button
                        title="Edit qty / avg price"
                        onClick={() => setEditHolding({
                          symbol: h.symbol,
                          short: h.short,
                          qty: String(h.quantity),
                          avg: String(h.avgPrice),
                          sl: h.stopLoss ? String(h.stopLoss) : '',
                          target: h.targetPrice ? String(h.targetPrice) : '',
                        })}
                        className="p-1.5 rounded-lg bg-slate-800 hover:bg-sky-500/25 text-slate-300 hover:text-sky-300 cursor-pointer"
                      >
                        <Pencil className="w-3.5 h-3.5" />
                      </button>
                      <button
                        title="Square Off (logs realised P&L to Day-wise P&L)"
                        disabled={busySym === h.symbol}
                        onClick={async () => {
                          if (!window.confirm(`Square off ${h.short} (${h.quantity} qty @ live LTP ₹${h.ltp}) and log realised P&L?`)) return;
                          setBusySym(h.symbol);
                          try {
                            await api.squareOffHolding(h.symbol, h.ltp);
                            onRefresh?.();
                          } finally {
                            setBusySym(null);
                          }
                        }}
                        className="px-2 py-1 rounded-lg bg-amber-500/15 hover:bg-amber-500/30 text-amber-300 text-[10px] font-bold cursor-pointer disabled:opacity-40"
                      >
                        Exit
                      </button>
                      <button
                        title="Delete script from portfolio"
                        disabled={busySym === h.symbol}
                        onClick={async () => {
                          if (!window.confirm(`Delete ${h.short} from your portfolio? (Does not affect cash balance)`)) return;
                          setBusySym(h.symbol);
                          try {
                            await api.deleteHolding(h.symbol);
                            onRefresh?.();
                          } finally {
                            setBusySym(null);
                          }
                        }}
                        className="p-1.5 rounded-lg bg-rose-500/15 hover:bg-rose-500/35 text-rose-300 cursor-pointer disabled:opacity-40"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Inline Edit Holding Modal */}
      {editHolding && (
        <div className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-4" onClick={() => setEditHolding(null)}>
          <div className="bg-[#0e1626] border border-slate-700 rounded-2xl p-5 w-full max-w-sm space-y-3" onClick={(e) => e.stopPropagation()}>
            <h4 className="text-sm font-bold text-white">Edit Holding — {editHolding.short}</h4>
            <div className="grid grid-cols-2 gap-2.5 text-xs">
              <label className="space-y-1">
                <span className="text-[10px] text-slate-400">Quantity</span>
                <input type="number" step="1" value={editHolding.qty} onChange={(e) => setEditHolding({ ...editHolding, qty: e.target.value })}
                  className="w-full bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-1.5 text-white font-mono" />
              </label>
              <label className="space-y-1">
                <span className="text-[10px] text-slate-400">Avg Price (₹)</span>
                <input type="number" step="0.05" value={editHolding.avg} onChange={(e) => setEditHolding({ ...editHolding, avg: e.target.value })}
                  className="w-full bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-1.5 text-white font-mono" />
              </label>
              <label className="space-y-1">
                <span className="text-[10px] text-slate-400">Stop-Loss (opt)</span>
                <input type="number" step="0.05" value={editHolding.sl} onChange={(e) => setEditHolding({ ...editHolding, sl: e.target.value })}
                  className="w-full bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-1.5 text-white font-mono" />
              </label>
              <label className="space-y-1">
                <span className="text-[10px] text-slate-400">Target (opt)</span>
                <input type="number" step="0.05" value={editHolding.target} onChange={(e) => setEditHolding({ ...editHolding, target: e.target.value })}
                  className="w-full bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-1.5 text-white font-mono" />
              </label>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button onClick={() => setEditHolding(null)} className="px-3 py-1.5 rounded-lg bg-slate-800 text-slate-300 text-xs cursor-pointer">Cancel</button>
              <button
                onClick={async () => {
                  await api.importHolding({
                    symbol: editHolding.symbol,
                    quantity: Number(editHolding.qty) || 1,
                    avg_price: Number(editHolding.avg) || 1,
                    stop_loss: editHolding.sl ? Number(editHolding.sl) : null,
                    target_price: editHolding.target ? Number(editHolding.target) : null,
                  });
                  setEditHolding(null);
                  onRefresh?.();
                }}
                className="px-4 py-1.5 rounded-lg bg-sky-500 text-slate-950 font-bold text-xs cursor-pointer"
              >
                Save Changes
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
