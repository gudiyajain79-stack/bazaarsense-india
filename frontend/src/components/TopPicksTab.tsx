import React, { useEffect, useState } from 'react';
import {
  AlertOctagon,
  ArrowRightLeft,
  CandlestickChart,
  CheckCircle2,
  Clock,
  ExternalLink,
  Loader2,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Target,
  TrendingDown,
  TrendingUp,
} from 'lucide-react';
import { api } from '../api';
import type { PickItem, TopPicksResponse } from '../types';
import { formatINR, formatPct, sentimentBadgeClass, toneClass } from '../utils/format';

interface Props {
  onSelectStockChart: (symbol: string) => void;
  onAskAdvisor: (symbol: string) => void;
  onQuickTrade: (symbol: string, price: number, sl: number, target: number) => void;
}

const PriceLadder: React.FC<{ sl: number; buyLow: number; buyHigh: number; cmp: number; t1: number; t2: number }> = ({
  sl,
  buyLow,
  buyHigh,
  cmp,
  t1,
  t2,
}) => {
  const min = Math.min(sl, cmp) * 0.99;
  const max = Math.max(t2, cmp) * 1.01;
  const span = Math.max(max - min, 1e-6);
  const pct = (v: number) => `${Math.max(0, Math.min(100, ((v - min) / span) * 100))}%`;

  return (
    <div className="space-y-1.5 pt-1">
      <div className="relative h-2.5 bg-slate-900 rounded-full overflow-hidden border border-slate-800">
        {/* Risk zone */}
        <div
          className="absolute top-0 bottom-0 bg-rose-500/35"
          style={{ left: pct(sl), width: `calc(${pct(buyLow)} - ${pct(sl)})` }}
        />
        {/* Buy zone */}
        <div
          className="absolute top-0 bottom-0 bg-sky-400/75"
          style={{ left: pct(buyLow), width: `max(6px, calc(${pct(buyHigh)} - ${pct(buyLow)}))` }}
        />
        {/* Profit zone */}
        <div
          className="absolute top-0 bottom-0 bg-emerald-500/35"
          style={{ left: pct(buyHigh), width: `calc(${pct(t2)} - ${pct(buyHigh)})` }}
        />
        {/* Current Price pin */}
        <div
          className="absolute top-0 bottom-0 w-1 bg-white shadow-[0_0_6px_#fff]"
          style={{ left: pct(cmp) }}
          title={`Current Price: ${formatINR(cmp)}`}
        />
      </div>
      <div className="flex items-center justify-between text-[10px] font-mono tabular-nums">
        <span className="text-rose-400">SL {formatINR(sl, 0)}</span>
        <span className="text-sky-300">Buy {formatINR(buyLow, 0)}–{formatINR(buyHigh, 0)}</span>
        <span className="text-emerald-300">T1 {formatINR(t1, 0)}</span>
        <span className="text-emerald-400">T2 {formatINR(t2, 0)}</span>
      </div>
    </div>
  );
};

export const TopPicksTab: React.FC<Props> = ({ onSelectStockChart, onAskAdvisor, onQuickTrade }) => {
  const [data, setData] = useState<TopPicksResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [sectorFilter, setSectorFilter] = useState('ALL');
  const [signalFilter, setSignalFilter] = useState('ALL');
  const [error, setError] = useState('');

  const load = (refresh = false) => {
    if (refresh) setRefreshing(true);
    else setLoading(true);
    setError('');
    api
      .topPicks(5, refresh)
      .then(setData)
      .catch((e) => setError(e?.response?.data?.detail || e.message || 'Failed to scan Indian market'))
      .finally(() => {
        setLoading(false);
        setRefreshing(false);
      });
  };

  useEffect(() => {
    load(false);
  }, []);

  const sectors = data ? ['ALL', ...Array.from(new Set(data.allScanned.map((s) => s.sector))).sort()] : ['ALL'];
  const filteredScanner = data
    ? data.allScanned.filter((s) => {
        if (sectorFilter !== 'ALL' && s.sector !== sectorFilter) return false;
        if (signalFilter === 'BUY' && s.shortAnswer !== 'YES') return false;
        if (signalFilter === 'WAIT' && s.shortAnswer !== 'WAIT') return false;
        if (signalFilter === 'NO' && s.shortAnswer !== 'NO') return false;
        return true;
      })
    : [];

  const renderBadge = (item: PickItem) => {
    if (item.actionColor === 'bull') {
      return (
        <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-emerald-500/15 border border-emerald-500/35 text-emerald-300 text-[11px] font-bold">
          <TrendingUp className="w-3 h-3" /> {item.decision}
        </span>
      );
    }
    if (item.actionColor === 'bear') {
      return (
        <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-rose-500/15 border border-rose-500/35 text-rose-300 text-[11px] font-bold">
          <TrendingDown className="w-3 h-3" /> {item.decision}
        </span>
      );
    }
    return (
      <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-amber-500/15 border border-amber-500/35 text-amber-300 text-[11px] font-bold">
        <Clock className="w-3 h-3" /> {item.decision}
      </span>
    );
  };

  return (
    <div className="space-y-5">
      {/* Header Banner */}
      <div className="bg-gradient-to-br from-[#0e1a2f] via-[#0e1626] to-[#0c1423] border border-emerald-500/25 rounded-2xl p-5 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
        <div className="space-y-1.5">
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald-500/15 border border-emerald-500/35 text-emerald-300 text-xs font-semibold">
              <Sparkles className="w-3.5 h-3.5" /> Live NSE Top 5 Picks Screener
            </span>
            {data && (
              <span className="text-xs text-slate-400">
                Scanned {data.scannedCount} liquid Indian leaders · India VIX {data.indiaVix}
              </span>
            )}
          </div>
          <h2 className="text-xl font-bold text-white">Top 5 Stocks to Buy — Exact Entry, Target &amp; Stop-Loss</h2>
          <p className="text-xs text-slate-400 max-w-3xl">
            {data?.methodology ||
              'Combines ADX/VIX market regime, SMA/EMA trend, Wilder RSI/MACD, Bollinger mean reversion, S/R clusters, ATR risk management, walk-forward accuracy & live Indian news sentiment.'}
          </p>
        </div>

        <div className="flex items-center gap-2.5 shrink-0">
          {data && <span className="text-[10px] text-slate-500 hidden sm:inline">Updated {data.updatedAt}</span>}
          <button
            onClick={() => load(true)}
            disabled={refreshing || loading}
            className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-sky-500 hover:bg-sky-400 disabled:opacity-60 text-slate-950 font-semibold text-xs cursor-pointer transition"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${refreshing ? 'animate-spin' : ''}`} />
            {refreshing ? 'Rescanning…' : 'Rescan Market'}
          </button>
        </div>
      </div>

      {error && (
        <div className="bg-rose-500/10 border border-rose-500/35 text-rose-200 rounded-2xl p-4 text-sm">{error}</div>
      )}

      {loading && (
        <div className="bg-[#0e1626] border border-slate-800 rounded-2xl p-16 flex flex-col items-center gap-3 text-slate-400">
          <Loader2 className="w-8 h-8 animate-spin text-emerald-400" />
          <p className="text-sm font-medium text-slate-200">Scanning liquid NSE stocks across Banking, IT, FMCG, Pharma, Energy, Auto &amp; Infra…</p>
          <p className="text-xs text-slate-500">Computing 6-pillar scores, ATR entry/SL/target levels &amp; fetching live Indian news for top finalists</p>
        </div>
      )}

      {data && !loading && (
        <>
          {/* Top 5 Cards */}
          <div className="grid grid-cols-1 lg:grid-cols-2 xl:grid-cols-3 gap-4">
            {data.topPicks.map((p, idx) => (
              <div
                key={p.symbol}
                className={`bg-[#0e1626] border rounded-2xl p-4 flex flex-col justify-between gap-3.5 transition hover:border-sky-500/45 ${
                  idx === 0 ? 'border-emerald-500/50 ring-1 ring-emerald-500/20' : 'border-slate-800/90'
                }`}
              >
                <div className="space-y-3">
                  {/* Card Header */}
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="inline-flex items-center justify-center w-6 h-6 rounded-lg bg-slate-800 text-xs font-bold text-emerald-300 font-mono">
                          #{idx + 1}
                        </span>
                        <h3 className="text-base font-bold text-white">{p.short}</h3>
                        <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-800 text-slate-400">{p.sector}</span>
                      </div>
                      <p className="text-[11px] text-slate-400 mt-0.5 truncate max-w-[230px]">{p.name}</p>
                    </div>
                    <div className="text-right shrink-0">
                      <p className="text-base font-bold font-mono tabular-nums text-white">{formatINR(p.currentPrice)}</p>
                      <p className={`text-[11px] font-mono tabular-nums font-semibold ${toneClass(p.changePct)}`}>
                        {formatPct(p.changePct)}
                      </p>
                    </div>
                  </div>

                  {/* Verdict & Entry Status */}
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    {renderBadge(p)}
                    <span
                      className={`text-[10px] font-bold px-2 py-0.5 rounded-full border ${
                        p.entryStatus === 'IN BUY ZONE'
                          ? 'bg-sky-500/20 border-sky-500/40 text-sky-200'
                          : 'bg-slate-900 border-slate-700 text-slate-300'
                      }`}
                    >
                      {p.entryStatus}
                    </span>
                  </div>

                  {/* Exact Price Numbers Grid */}
                  <div className="grid grid-cols-3 gap-2 text-center bg-slate-950/60 border border-slate-800/80 rounded-xl p-2.5">
                    <div>
                      <p className="text-[10px] uppercase text-sky-400 font-semibold">Buy Zone</p>
                      <p className="text-xs font-bold font-mono text-white mt-0.5">{formatINR(p.idealBuy, 0)}</p>
                      <p className="text-[9px] font-mono text-slate-400">{formatINR(p.buyZoneLow, 0)}–{formatINR(p.buyZoneHigh, 0)}</p>
                    </div>
                    <div className="border-x border-slate-800">
                      <p className="text-[10px] uppercase text-emerald-400 font-semibold">Sell T1 / T2</p>
                      <p className="text-xs font-bold font-mono text-emerald-300 mt-0.5">{formatINR(p.target1, 0)}</p>
                      <p className="text-[9px] font-mono text-emerald-400/80">T2 {formatINR(p.target2, 0)} ({formatPct(p.upsideT1Pct, 1)})</p>
                    </div>
                    <div>
                      <p className="text-[10px] uppercase text-rose-400 font-semibold">Stop-Loss</p>
                      <p className="text-xs font-bold font-mono text-rose-300 mt-0.5">{formatINR(p.stopLoss, 0)}</p>
                      <p className="text-[9px] font-mono text-rose-400/80">{formatPct(p.riskPct, 1)} · R:R 1:{p.riskReward}</p>
                    </div>
                  </div>

                  {/* Visual Price Ladder */}
                  <PriceLadder
                    sl={p.stopLoss}
                    buyLow={p.buyZoneLow}
                    buyHigh={p.buyZoneHigh}
                    cmp={p.currentPrice}
                    t1={p.target1}
                    t2={p.target2}
                  />

                  {/* When to Buy */}
                  <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-2.5 text-[11px] leading-relaxed text-slate-300">
                    <span className="font-semibold text-sky-300 flex items-center gap-1 mb-0.5">
                      <Clock className="w-3 h-3" /> When to Buy
                    </span>
                    {p.whenToBuy}
                  </div>

                  {/* Metrics strip */}
                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[10px] text-slate-400 font-mono">
                    <span>Conf <strong className="text-white">{p.confidencePct}%</strong></span>
                    <span>RSI <strong className="text-white">{p.rsi14}</strong></span>
                    <span>ADX <strong className="text-white">{p.adx14}</strong></span>
                    {p.accuracyPct !== null && (
                      <span>BT Hit <strong className="text-emerald-300">{p.accuracyPct}%</strong></span>
                    )}
                    <span className={`px-1.5 py-0.5 rounded border text-[9px] font-sans ${sentimentBadgeClass(p.newsLabel)}`}>
                      News: {p.newsLabel}
                    </span>
                  </div>

                  {/* Top reason & news */}
                  {p.reasonsFor[0] && (
                    <p className="text-[11px] text-slate-300 flex items-start gap-1.5 leading-snug">
                      <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0 mt-0.5" />
                      <span>{p.reasonsFor[0]}</span>
                    </p>
                  )}
                  {p.topHeadline && (
                    <a
                      href={p.topHeadlineLink || '#'}
                      target="_blank"
                      rel="noreferrer"
                      className="text-[10px] text-sky-300/90 hover:text-sky-200 flex items-center gap-1 truncate"
                      title={p.topHeadline}
                    >
                      <ExternalLink className="w-3 h-3 shrink-0" />
                      <span className="truncate">{p.topHeadline}</span>
                    </a>
                  )}
                </div>

                {/* Action buttons + Suggested qty */}
                <div className="space-y-2 pt-2 border-t border-slate-800/80">
                  <div className="flex items-center justify-between text-[10px] text-slate-400 font-mono">
                    <span>Qty for ₹1L (1.5% risk): <strong className="text-white">{p.positionSizing.suggestedQty} sh</strong></span>
                    <span>Alloc {formatINR(p.positionSizing.allocatedInr, 0)}</span>
                  </div>
                  <div className="grid grid-cols-3 gap-1.5">
                    <button
                      onClick={() => onQuickTrade(p.symbol, p.idealBuy, p.stopLoss, p.target1)}
                      className="col-span-1 inline-flex items-center justify-center gap-1 py-2 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-bold text-[11px] cursor-pointer transition"
                    >
                      <ArrowRightLeft className="w-3 h-3" /> Buy
                    </button>
                    <button
                      onClick={() => onAskAdvisor(p.symbol)}
                      className="col-span-1 inline-flex items-center justify-center gap-1 py-2 rounded-lg bg-sky-500/20 hover:bg-sky-500/30 border border-sky-500/35 text-sky-200 font-semibold text-[11px] cursor-pointer transition"
                    >
                      <Target className="w-3 h-3" /> Plan
                    </button>
                    <button
                      onClick={() => onSelectStockChart(p.symbol)}
                      className="col-span-1 inline-flex items-center justify-center gap-1 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 font-semibold text-[11px] cursor-pointer transition"
                    >
                      <CandlestickChart className="w-3 h-3" /> Chart
                    </button>
                  </div>
                </div>
              </div>
            ))}
          </div>

          {/* Avoid / Weak Momentum Watch */}
          <div className="bg-[#0e1626] border border-rose-500/25 rounded-2xl p-4">
            <h3 className="text-sm font-semibold text-rose-300 flex items-center gap-2 mb-3">
              <AlertOctagon className="w-4 h-4" /> Avoid / Caution Watch (Weakest Setups Right Now)
            </h3>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-2.5">
              {data.avoidWatch.map((a) => (
                <button
                  key={a.symbol}
                  onClick={() => onAskAdvisor(a.symbol)}
                  className="text-left bg-slate-900/70 hover:bg-slate-800/80 border border-slate-800 hover:border-rose-500/35 rounded-xl p-3 transition cursor-pointer"
                >
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold text-white">{a.short}</span>
                    <span className="text-[10px] font-mono text-rose-400">{a.ensembleScore.toFixed(2)}</span>
                  </div>
                  <p className="text-[11px] font-mono text-slate-300 mt-0.5">{formatINR(a.currentPrice)} · RSI {a.rsi14}</p>
                  <p className="text-[10px] text-rose-300/90 mt-1">Dip watch: {formatINR(a.buyZoneLow, 0)}–{formatINR(a.buyZoneHigh, 0)}</p>
                </button>
              ))}
            </div>
          </div>

          {/* Full Market Scanner Table */}
          <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl overflow-hidden">
            <div className="p-4 border-b border-slate-800 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
              <div>
                <h3 className="text-sm font-semibold text-white flex items-center gap-2">
                  <ShieldCheck className="w-4 h-4 text-sky-400" /> Full Screener Rankings ({filteredScanner.length} stocks)
                </h3>
                <p className="text-[11px] text-slate-400">Click any stock to open its full "Should I Buy / When to Buy" Advisor plan</p>
              </div>
              <div className="flex flex-wrap gap-2">
                <select
                  value={sectorFilter}
                  onChange={(e) => setSectorFilter(e.target.value)}
                  className="bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-1.5 text-xs text-white"
                >
                  {sectors.map((s) => (
                    <option key={s} value={s}>{s === 'ALL' ? 'All Sectors' : s}</option>
                  ))}
                </select>
                <div className="flex bg-slate-900 rounded-lg p-0.5 text-[11px]">
                  {(['ALL', 'BUY', 'WAIT', 'NO'] as const).map((f) => (
                    <button
                      key={f}
                      onClick={() => setSignalFilter(f)}
                      className={`px-2.5 py-1 rounded-md font-medium cursor-pointer ${
                        signalFilter === f ? 'bg-sky-500 text-slate-950 font-semibold' : 'text-slate-400'
                      }`}
                    >
                      {f}
                    </button>
                  ))}
                </div>
              </div>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead className="bg-slate-900/70 text-[10px] text-slate-400 uppercase tracking-wider">
                  <tr>
                    <th className="text-left px-4 py-2.5">Rank / Stock</th>
                    <th className="text-right px-3 py-2.5">CMP (Chg)</th>
                    <th className="text-right px-3 py-2.5">Buy Zone</th>
                    <th className="text-right px-3 py-2.5">Target 1</th>
                    <th className="text-right px-3 py-2.5">Stop-Loss</th>
                    <th className="text-center px-3 py-2.5">R:R</th>
                    <th className="text-center px-3 py-2.5">Score / RSI</th>
                    <th className="text-center px-4 py-2.5">Verdict</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {filteredScanner.map((s, idx) => (
                    <tr
                      key={s.symbol}
                      onClick={() => onAskAdvisor(s.symbol)}
                      className="hover:bg-slate-800/40 cursor-pointer transition"
                    >
                      <td className="px-4 py-2.5">
                        <div className="font-semibold text-white">
                          <span className="text-slate-500 font-mono mr-2">#{idx + 1}</span>
                          {s.short}
                        </div>
                        <div className="text-[10px] text-slate-400">{s.sector}</div>
                      </td>
                      <td className="px-3 py-2.5 text-right font-mono tabular-nums">
                        <div className="text-white">{formatINR(s.currentPrice)}</div>
                        <div className={`text-[10px] ${toneClass(s.changePct)}`}>{formatPct(s.changePct)}</div>
                      </td>
                      <td className="px-3 py-2.5 text-right font-mono tabular-nums text-sky-300">
                        {formatINR(s.buyZoneLow, 0)}–{formatINR(s.buyZoneHigh, 0)}
                      </td>
                      <td className="px-3 py-2.5 text-right font-mono tabular-nums text-emerald-300">
                        {formatINR(s.target1, 0)} <span className="text-[10px]">({formatPct(s.upsideT1Pct, 1)})</span>
                      </td>
                      <td className="px-3 py-2.5 text-right font-mono tabular-nums text-rose-300">
                        {formatINR(s.stopLoss, 0)}
                      </td>
                      <td className="px-3 py-2.5 text-center font-mono text-slate-200">1:{s.riskReward}</td>
                      <td className="px-3 py-2.5 text-center font-mono text-[11px]">
                        <span className={toneClass(s.ensembleScore)}>{s.ensembleScore >= 0 ? '+' : ''}{s.ensembleScore.toFixed(2)}</span>
                        <span className="text-slate-500"> · {s.rsi14}</span>
                      </td>
                      <td className="px-4 py-2.5 text-center">{renderBadge(s)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
};
