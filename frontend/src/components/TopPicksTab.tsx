import React, { useEffect, useMemo, useState } from 'react';
import {
  Activity,
  AlertOctagon,
  ArrowRightLeft,
  CandlestickChart,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Clock,
  Compass,
  ExternalLink,
  Flame,
  Layers,
  Loader2,
  RefreshCw,
  Search,
  Shield,
  ShieldCheck,
  Sparkles,
  Target,
  TrendingDown,
  TrendingUp,
} from 'lucide-react';
import { api } from '../api';
import {
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from 'recharts';
import type { PickItem, SectorSummaryItem, TopPicksResponse } from '../types';
import { formatINR, formatPct, sentimentBadgeClass, toneClass } from '../utils/format';

interface Props {
  onSelectStockChart: (symbol: string) => void;
  onAskAdvisor: (symbol: string) => void;
  onQuickTrade: (symbol: string, price: number, sl: number, target: number) => void;
}

type CategoryKey =
  | 'overall'
  | 'largeCap'
  | 'midCap'
  | 'smallCap'
  | 'momentum'
  | 'pullback'
  | 'swing'
  | 'intraday'
  | 'longTerm'
  | 'defensive'
  | 'sectors';

const CATEGORY_TABS: {
  id: CategoryKey;
  label: string;
  desc: string;
  icon: React.ComponentType<{ className?: string }>;
  accent: string;
}[] = [
  { id: 'overall', label: 'Overall Top', desc: 'Best trend-adapted picks across all 500 NIFTY 500 stocks', icon: Sparkles, accent: 'emerald' },
  { id: 'largeCap', label: 'Large Cap', desc: 'Top picks from NIFTY 50 + NIFTY NEXT 50 (100 stocks)', icon: ShieldCheck, accent: 'sky' },
  { id: 'midCap', label: 'Mid Cap', desc: 'Top picks from NIFTY MIDCAP 150 (150 stocks)', icon: TrendingUp, accent: 'indigo' },
  { id: 'smallCap', label: 'Small Cap', desc: 'Top picks from NIFTY SMALLCAP 250 (250 stocks)', icon: Flame, accent: 'amber' },
  { id: 'momentum', label: 'Momentum', desc: 'High Relative Strength & near-52W breakout leaders', icon: Activity, accent: 'emerald' },
  { id: 'pullback', label: 'Buy the Dip', desc: 'Uptrending (>SMA200) stocks cooled off near support', icon: Target, accent: 'sky' },
  { id: 'swing', label: 'Swing (5–15D)', desc: 'Clean trend & pullback setups with strong Risk:Reward', icon: Compass, accent: 'teal' },
  { id: 'intraday', label: 'Intraday (MIS)', desc: 'Best daily-range & directional Long/Short setups', icon: Flame, accent: 'amber' },
  { id: 'longTerm', label: 'Long-Term Core', desc: '1Y consistency, lower drawdown & SMA50 > SMA200', icon: Layers, accent: 'purple' },
  { id: 'defensive', label: 'Defensive', desc: 'Low-volatility resilient leaders for uncertain markets', icon: Shield, accent: 'cyan' },
  { id: 'sectors', label: 'By Sector', desc: 'All 20 official NSE industries ranked by trend & top picks', icon: Compass, accent: 'orange' },
];

const capBadgeClass = (cap?: string) => {
  if (cap === 'Large Cap') return 'bg-sky-500/15 text-sky-300 border-sky-500/30';
  if (cap === 'Mid Cap') return 'bg-indigo-500/15 text-indigo-300 border-indigo-500/30';
  if (cap === 'Small Cap') return 'bg-amber-500/15 text-amber-300 border-amber-500/30';
  return 'bg-slate-800 text-slate-300 border-slate-700';
};

const trendBadgeClass = (t?: string) => {
  const u = (t || '').toUpperCase();
  if (u.includes('STRONG UP')) return 'bg-emerald-500/20 text-emerald-300 border-emerald-500/35';
  if (u.includes('UPTREND')) return 'bg-emerald-500/12 text-emerald-300 border-emerald-500/25';
  if (u.includes('PULLBACK')) return 'bg-sky-500/15 text-sky-300 border-sky-500/30';
  if (u.includes('DOWN')) return 'bg-rose-500/15 text-rose-300 border-rose-500/30';
  return 'bg-amber-500/12 text-amber-300 border-amber-500/25';
};

const quadBadgeClass = (q: SectorSummaryItem['quadrant']) => {
  if (q === 'LEADING') return 'bg-emerald-500/18 text-emerald-300 border-emerald-500/35';
  if (q === 'IMPROVING') return 'bg-sky-500/18 text-sky-300 border-sky-500/35';
  if (q === 'WEAKENING') return 'bg-amber-500/18 text-amber-300 border-amber-500/35';
  return 'bg-rose-500/18 text-rose-300 border-rose-500/35';
};

const PriceLadder: React.FC<{ sl: number; buyLow: number; buyHigh: number; cmp: number; t1: number; t2: number }> = ({
  sl,
  buyLow,
  buyHigh,
  cmp,
  t1,
  t2,
}) => {
  const min = Math.min(sl, cmp, buyLow) * 0.99;
  const max = Math.max(t2, cmp, buyHigh) * 1.01;
  const span = Math.max(max - min, 1e-6);
  const pct = (v: number) => `${Math.max(0, Math.min(100, ((v - min) / span) * 100))}%`;

  return (
    <div className="space-y-1.5 pt-1">
      <div className="relative h-2.5 bg-slate-900 rounded-full overflow-hidden border border-slate-800">
        <div
          className="absolute top-0 bottom-0 bg-rose-500/35"
          style={{ left: pct(sl), width: `max(2px, calc(${pct(buyLow)} - ${pct(sl)}))` }}
        />
        <div
          className="absolute top-0 bottom-0 bg-sky-400/75"
          style={{ left: pct(buyLow), width: `max(6px, calc(${pct(buyHigh)} - ${pct(buyLow)}))` }}
        />
        <div
          className="absolute top-0 bottom-0 bg-emerald-500/35"
          style={{ left: pct(buyHigh), width: `max(2px, calc(${pct(t2)} - ${pct(buyHigh)}))` }}
        />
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
  const [activeCategory, setActiveCategory] = useState<CategoryKey>('overall');
  const [intradaySide, setIntradaySide] = useState<'ALL' | 'BUY' | 'SHORT'>('ALL');
  const [error, setError] = useState('');

  // Full Nifty 500 table filters
  const [searchQ, setSearchQ] = useState('');
  const [capFilter, setCapFilter] = useState('ALL');
  const [sectorFilter, setSectorFilter] = useState('ALL');
  const [trendFilter, setTrendFilter] = useState('ALL');
  const [signalFilter, setSignalFilter] = useState('ALL');
  const [sortBy, setSortBy] = useState<'rankScore' | 'changePct' | 'ret20dPct' | 'ret63dPct' | 'rsi14' | 'riskReward' | 'momentumScore' | 'pullbackScore'>('rankScore');
  const [page, setPage] = useState(1);
  const [nowSec, setNowSec] = useState<number>(() => Math.floor(Date.now() / 1000));
  const [justUpdated, setJustUpdated] = useState(false);
  const lastScanEpochRef = React.useRef<number>(0);
  const PAGE_SIZE = 40;

  const applyData = (res: TopPicksResponse, silent = false) => {
    const ep = Number(res.updatedAtEpoch || 0);
    if (silent && ep > 0 && ep === lastScanEpochRef.current) return;
    const isFreshUpdate = lastScanEpochRef.current > 0 && ep > lastScanEpochRef.current;
    if (ep > 0) lastScanEpochRef.current = ep;
    setData(res);
    if (isFreshUpdate) {
      setJustUpdated(true);
      setTimeout(() => setJustUpdated(false), 3000);
    }
  };

  const load = (refresh = false, silent = false) => {
    if (!silent) {
      if (refresh) setRefreshing(true);
      else setLoading(true);
      setError('');
    }
    api
      .topPicks(6, refresh)
      .then((res) => applyData(res, silent))
      .catch((e) => {
        if (!silent) {
          setError(e?.response?.data?.detail || e.message || 'Failed to scan NIFTY 500 market');
        }
      })
      .finally(() => {
        if (!silent) {
          setLoading(false);
          setRefreshing(false);
        }
      });
  };

  useEffect(() => {
    load(false, false);
    const tickId = setInterval(() => setNowSec(Math.floor(Date.now() / 1000)), 1000);
    // Silently pick up backend background 60s NIFTY 500 rescans automatically
    const pollId = setInterval(() => load(false, true), 20000);
    return () => {
      clearInterval(tickId);
      clearInterval(pollId);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    setPage(1);
  }, [searchQ, capFilter, sectorFilter, trendFilter, signalFilter, sortBy]);

  const activeCards: PickItem[] = useMemo(() => {
    if (!data || activeCategory === 'sectors') return [];
    const cats = data.categories;
    if (!cats) return data.topPicks;
    if (activeCategory === 'intraday') {
      if (intradaySide === 'BUY' && cats.intradayLongs) return cats.intradayLongs.slice(0, 6);
      if (intradaySide === 'SHORT' && cats.intradayShorts) return cats.intradayShorts.slice(0, 6);
      return cats.intraday.slice(0, 6);
    }
    if (activeCategory === 'overall') return data.topPicks.slice(0, 6);
    return (cats[activeCategory] || data.topPicks).slice(0, 6);
  }, [data, activeCategory, intradaySide]);

  const sectors = useMemo(() => {
    if (!data) return ['ALL'];
    return ['ALL', ...Array.from(new Set(data.allScanned.map((s) => s.sector))).sort()];
  }, [data]);

  const filteredScanner = useMemo(() => {
    if (!data) return [];
    const ql = searchQ.trim().toUpperCase();
    const list = data.allScanned.filter((s) => {
      if (capFilter !== 'ALL' && s.capCategory !== capFilter) return false;
      if (sectorFilter !== 'ALL' && s.sector !== sectorFilter) return false;
      if (trendFilter !== 'ALL' && s.trendLabel !== trendFilter) return false;
      if (signalFilter === 'BUY' && s.shortAnswer !== 'YES') return false;
      if (signalFilter === 'WAIT' && s.shortAnswer !== 'WAIT') return false;
      if (signalFilter === 'NO' && s.shortAnswer !== 'NO') return false;
      if (ql && !(s.short.includes(ql) || s.name.toUpperCase().includes(ql) || s.sector.toUpperCase().includes(ql))) return false;
      return true;
    });
    return [...list].sort((a, b) => {
      const av = Number((a as any)[sortBy] ?? 0);
      const bv = Number((b as any)[sortBy] ?? 0);
      return sortBy === 'rsi14' ? av - bv : bv - av;
    });
  }, [data, capFilter, sectorFilter, trendFilter, signalFilter, searchQ, sortBy]);

  const totalPages = Math.max(1, Math.ceil(filteredScanner.length / PAGE_SIZE));
  const pagedRows = filteredScanner.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);

  const renderBadge = (item: PickItem) => {
    if (item.actionColor === 'bull') {
      return (
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-emerald-500/15 border border-emerald-500/35 text-emerald-300 text-[10px] font-bold whitespace-nowrap">
          <TrendingUp className="w-3 h-3" /> {item.decision}
        </span>
      );
    }
    if (item.actionColor === 'bear') {
      return (
        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-rose-500/15 border border-rose-500/35 text-rose-300 text-[10px] font-bold whitespace-nowrap">
          <TrendingDown className="w-3 h-3" /> {item.decision}
        </span>
      );
    }
    return (
      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-amber-500/15 border border-amber-500/35 text-amber-300 text-[10px] font-bold whitespace-nowrap">
        <Clock className="w-3 h-3" /> {item.decision}
      </span>
    );
  };

  const getCategoryScoreLabel = (p: PickItem) => {
    if (activeCategory === 'momentum') return { label: 'Momentum', val: p.momentumScore };
    if (activeCategory === 'pullback') return { label: 'Dip Score', val: p.pullbackScore };
    if (activeCategory === 'swing') return { label: 'Swing', val: p.swingScore };
    if (activeCategory === 'intraday') return { label: 'Intraday', val: p.intradayScore };
    if (activeCategory === 'longTerm') return { label: 'LT Quality', val: p.longTermScore };
    if (activeCategory === 'defensive') return { label: 'Defensive', val: p.defensiveScore };
    return { label: 'Trend Rank', val: Math.round(p.rankScore * 100) };
  };

  const activeMeta = CATEGORY_TABS.find((t) => t.id === activeCategory)!;
  const mt = data?.marketTrend;
  const br = data?.breadth;

  const trendBannerClass =
    mt?.color === 'bull'
      ? 'from-emerald-950/50 via-[#0e1626] to-[#0c1423] border-emerald-500/35'
      : mt?.color === 'bear'
      ? 'from-rose-950/45 via-[#0e1626] to-[#0c1423] border-rose-500/35'
      : 'from-amber-950/40 via-[#0e1626] to-[#0c1423] border-amber-500/35';

  const scrollToTableWithSector = (sec: string) => {
    setSectorFilter(sec);
    setCapFilter('ALL');
    setSignalFilter('ALL');
    setTrendFilter('ALL');
    document.getElementById('nifty500-full-table')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };

  return (
    <div className="space-y-5">
      {/* Header + Market Trend Intelligence Banner */}
      <div className={`bg-gradient-to-br border rounded-2xl p-5 space-y-4 ${trendBannerClass}`}>
        <div className="flex flex-col lg:flex-row lg:items-start lg:justify-between gap-4">
          <div className="space-y-2 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald-500/15 border border-emerald-500/35 text-emerald-300 text-xs font-bold">
                <Sparkles className="w-3.5 h-3.5" /> NIFTY 500 Trend-Adaptive Engine
              </span>
              {mt && (
                <span
                  className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border text-xs font-extrabold ${
                    mt.color === 'bull'
                      ? 'bg-emerald-500/20 border-emerald-500/45 text-emerald-200'
                      : mt.color === 'bear'
                      ? 'bg-rose-500/20 border-rose-500/45 text-rose-200'
                      : 'bg-amber-500/20 border-amber-500/45 text-amber-200'
                  }`}
                >
                  {mt.color === 'bull' ? <TrendingUp className="w-3.5 h-3.5" /> : mt.color === 'bear' ? <TrendingDown className="w-3.5 h-3.5" /> : <Activity className="w-3.5 h-3.5" />}
                  {mt.label} ({mt.score > 0 ? `+${mt.score}` : mt.score}/100)
                </span>
              )}
              {data && (
                <span className="text-xs text-slate-400">
                  Scanned <strong className="text-white">{data.scannedCount}</strong>/{data.totalUniverse ?? 500} stocks · India VIX {data.indiaVix}
                  {data.scanDurationSec ? ` · ${data.scanDurationSec}s` : ''}
                </span>
              )}
            </div>

            <h2 className="text-xl font-extrabold text-white">
              NIFTY 500 Stock Suggestions — All Categories Adapted to Current Market Trend
            </h2>

            {mt ? (
              <div className="space-y-1">
                <p className="text-xs text-slate-200 leading-relaxed max-w-4xl">
                  <strong className="text-sky-300">Strategy Posture:</strong> {mt.posture} {mt.guidance}
                </p>
                <div className="flex flex-wrap items-center gap-2 pt-0.5 text-[10px]">
                  <span className="text-slate-400 uppercase font-semibold">Favored Right Now:</span>
                  {mt.favoredCategories.map((fc) => (
                    <span key={fc} className="px-2 py-0.5 rounded-full bg-slate-900/90 border border-slate-700 text-emerald-300 font-semibold">
                      {fc}
                    </span>
                  ))}
                  {data?.signalCounts && (
                    <span className="ml-auto text-slate-400 font-mono">
                      Signals across 500: <b className="text-emerald-300">{data.signalCounts.buy} BUY</b> ·{' '}
                      <b className="text-amber-300">{data.signalCounts.wait} WAIT</b> ·{' '}
                      <b className="text-rose-300">{data.signalCounts.avoid} AVOID</b>
                    </span>
                  )}
                </div>
              </div>
            ) : (
              <p className="text-xs text-slate-400 max-w-3xl">
                Scans all 500 official NSE Nifty 500 stocks across Large Cap, Mid Cap, Small Cap, Momentum, Pullback, Swing, Intraday, Long-Term, Defensive &amp; all 20 sectors.
              </p>
            )}
          </div>

          <div className="flex flex-col sm:flex-row xl:flex-col items-start sm:items-center xl:items-end gap-2 shrink-0">
            <button
              onClick={() => load(true, false)}
              disabled={refreshing || loading}
              className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-sky-500 hover:bg-sky-400 disabled:opacity-60 text-slate-950 font-bold text-xs cursor-pointer transition"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${refreshing ? 'animate-spin' : ''}`} />
              {refreshing ? 'Scanning 500…' : 'Rescan Nifty 500'}
            </button>
            {data && (() => {
              const scanAge = data.updatedAtEpoch ? Math.max(0, nowSec - Math.floor(data.updatedAtEpoch)) : -1;
              const ageStr = scanAge < 0 ? '' : scanAge >= 60 ? `${Math.floor(scanAge / 60)}m ${scanAge % 60}s ago` : `${scanAge}s ago`;
              const nextSec = data.nextScanEpoch ? Math.max(0, Math.ceil(data.nextScanEpoch - nowSec)) : -1;
              const nextStr =
                !data.marketIsOpen && data.scanIntervalSec && data.scanIntervalSec >= 300
                  ? 'Auto: 15m (closed)'
                  : nextSec > 0
                    ? `Next auto-scan: ${nextSec}s`
                    : 'Auto-scan pending…';
              const pxTime = data.latestPriceTimeIst || data.updatedAtShort || data.updatedAt;
              return (
                <div
                  className={`flex flex-wrap xl:justify-end items-center gap-x-2 gap-y-1 px-2.5 py-1.5 rounded-xl border text-[10px] font-mono transition-colors duration-500 ${
                    justUpdated
                      ? 'border-emerald-400/75 bg-emerald-500/20 text-emerald-200'
                      : 'border-slate-700/80 bg-slate-950/70 text-slate-300'
                  }`}
                  title={`Full scan completed: ${data.updatedAt} • Latest exchange price: ${pxTime} • Auto-rescan every ${data.scanIntervalSec || 60}s`}
                >
                  <span className="inline-flex items-center gap-1 text-emerald-300 font-semibold">
                    <Clock className="w-3 h-3 shrink-0" />
                    Prices: {pxTime}
                  </span>
                  <span className="text-slate-500">·</span>
                  <span>
                    Scanned: <b className="text-white">{data.updatedAtShort || data.updatedAt}</b>
                    {ageStr ? <span className="text-slate-400"> ({ageStr})</span> : null}
                  </span>
                  {typeof data.pricesChangedCount === 'number' && data.pricesChangedCount > 0 && (
                    <>
                      <span className="text-slate-500">·</span>
                      <span className="text-sky-300 font-semibold">{data.pricesChangedCount} moved</span>
                    </>
                  )}
                  <span className="text-slate-500">·</span>
                  <span className={data.marketIsOpen ? 'text-sky-300' : 'text-slate-400'}>{nextStr}</span>
                </div>
              );
            })()}
          </div>
        </div>

        {/* NIFTY 500 Breadth + Cap Rotation Strip */}
        {data && br && (
          <div className="grid grid-cols-1 lg:grid-cols-4 gap-3 pt-2 border-t border-slate-800/80">
            {/* Overall Breadth */}
            <div className="bg-slate-950/65 border border-slate-800 rounded-xl p-3 space-y-1.5">
              <div className="flex items-center justify-between text-[10px]">
                <span className="uppercase font-bold text-slate-400">NIFTY 500 Breadth</span>
                <span className="font-mono text-white font-bold">A/D {br.adRatio}×</span>
              </div>
              <div className="h-2 rounded-full bg-rose-500/45 overflow-hidden flex">
                <div
                  className="bg-emerald-400 h-full"
                  style={{ width: `${(br.advancing / Math.max(br.universeSize, 1)) * 100}%` }}
                />
              </div>
              <div className="flex justify-between text-[10px] font-mono">
                <span className="text-emerald-300">{br.advancing} Adv</span>
                <span className="text-slate-400">{br.pctAboveSma50}% &gt;SMA50</span>
                <span className="text-rose-300">{br.declining} Dec</span>
              </div>
              <div className="text-[10px] text-slate-400 flex justify-between font-mono">
                <span>&gt;SMA200: <b className="text-white">{br.pctAboveSma200}%</b></span>
                <span>Near 52W Hi: <b className="text-emerald-300">{br.pctNear52wHigh}%</b></span>
              </div>
            </div>

            {/* Large / Mid / Small Cap Live Cards */}
            {(data.capBreadth || []).map((cb) => {
              const targetTab: CategoryKey = cb.cap === 'Large Cap' ? 'largeCap' : cb.cap === 'Mid Cap' ? 'midCap' : 'smallCap';
              const isSelected = activeCategory === targetTab;
              return (
                <button
                  key={cb.cap}
                  onClick={() => setActiveCategory(targetTab)}
                  className={`text-left bg-slate-950/65 hover:bg-slate-900/90 border rounded-xl p-3 space-y-1 transition cursor-pointer ${
                    isSelected ? 'border-sky-400/70 ring-1 ring-sky-400/30' : 'border-slate-800'
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-extrabold text-white">{cb.cap}</span>
                    <span className={`text-[10px] font-mono font-bold ${toneClass(cb.avgRet20d ?? 0)}`}>
                      1M {formatPct(cb.avgRet20d ?? 0, 1)}
                    </span>
                  </div>
                  <p className="text-[10px] text-slate-400">{cb.indexLabel} · {cb.universeSize} stocks</p>
                  <div className="flex items-center justify-between text-[10px] font-mono pt-0.5">
                    <span className="text-slate-300">&gt;SMA50: <b className="text-white">{cb.pctAboveSma50}%</b></span>
                    <span className={toneClass(cb.rsVsNifty20d)}>RS {cb.rsVsNifty20d >= 0 ? '+' : ''}{cb.rsVsNifty20d}%</span>
                  </div>
                  {cb.topPickShort && (
                    <p className="text-[10px] text-emerald-300/90 truncate">
                      Top pick: <strong>{cb.topPickShort}</strong> →
                    </p>
                  )}
                </button>
              );
            })}
          </div>
        )}
      </div>

      {error && (
        <div className="bg-rose-500/10 border border-rose-500/35 text-rose-200 rounded-2xl p-4 text-sm">{error}</div>
      )}

      {loading && (
        <div className="bg-[#0e1626] border border-slate-800 rounded-2xl p-16 flex flex-col items-center gap-3 text-slate-400">
          <Loader2 className="w-8 h-8 animate-spin text-emerald-400" />
          <p className="text-sm font-medium text-slate-200">Scanning all 500 NIFTY 500 stocks in parallel…</p>
          <p className="text-xs text-slate-500">
            Computing market breadth, Large/Mid/Small Cap rotation, sector trends, entry/target/SL plans &amp; live Indian news sentiment
          </p>
        </div>
      )}

      {data && !loading && (
        <>
          {/* Category Switcher Pills */}
          <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-3 space-y-2.5">
            <div className="flex flex-wrap gap-1.5">
              {CATEGORY_TABS.map((t) => {
                const Icon = t.icon;
                const active = activeCategory === t.id;
                return (
                  <button
                    key={t.id}
                    onClick={() => setActiveCategory(t.id)}
                    className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-bold whitespace-nowrap cursor-pointer transition border ${
                      active
                        ? 'bg-sky-500 text-slate-950 border-sky-400 shadow-md shadow-sky-500/20'
                        : 'bg-slate-900/75 text-slate-300 border-slate-800 hover:bg-slate-800 hover:text-white'
                    }`}
                  >
                    <Icon className="w-3.5 h-3.5" />
                    {t.label}
                  </button>
                );
              })}
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2 px-1">
              <p className="text-xs text-slate-400">
                <strong className="text-white">{activeMeta.label}:</strong> {activeMeta.desc}
              </p>
              {activeCategory === 'intraday' && (
                <div className="flex bg-slate-900 p-0.5 rounded-lg text-[10px] font-bold">
                  {(['ALL', 'BUY', 'SHORT'] as const).map((side) => (
                    <button
                      key={side}
                      onClick={() => setIntradaySide(side)}
                      className={`px-2.5 py-1 rounded-md cursor-pointer ${
                        intradaySide === side
                          ? side === 'SHORT'
                            ? 'bg-rose-500 text-white'
                            : 'bg-emerald-500 text-slate-950'
                          : 'text-slate-400'
                      }`}
                    >
                      {side === 'ALL' ? 'All MIS' : side === 'BUY' ? 'Longs' : 'Shorts'}
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>

          {/* VIEW A: BY SECTOR RRG MAP + GRID (All 20 official NSE industries!) */}
          {activeCategory === 'sectors' && (() => {
            const rrgData = (data.sectorSummary || []).map((s) => ({
              ...s,
              x: s.rsRatio ?? Number((100 + s.rsVsNifty20d).toFixed(2)),
              y: s.rsMomentum ?? Number((100 + s.rsMom5d).toFixed(2)),
              z: Math.max(8, s.count),
            }));
            const quadColor = (q: SectorSummaryItem['quadrant']) =>
              q === 'LEADING' ? '#10b981' : q === 'IMPROVING' ? '#38bdf8' : q === 'WEAKENING' ? '#f59e0b' : '#f43f5e';
            return (
            <div className="space-y-4">
              {rrgData.length > 0 && (
                <div className="bg-[#0e1626] border border-slate-800 rounded-2xl p-4 space-y-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <h3 className="text-sm font-extrabold text-white">Sector Relative Rotation Map (RRG vs NIFTY 50)</h3>
                      <p className="text-[11px] text-slate-400">
                        X-axis: <strong>RS-Ratio</strong> (1M strength vs NIFTY 50, base 100) · Y-axis: <strong>RS-Momentum</strong> (1W acceleration, base 100). Click any dot to filter its stocks.
                      </p>
                    </div>
                    <div className="flex flex-wrap items-center gap-1.5 text-[10px] font-bold">
                      {(['LEADING', 'IMPROVING', 'WEAKENING', 'LAGGING'] as const).map((q) => (
                        <span key={q} className={`px-2 py-0.5 rounded-full border ${quadBadgeClass(q)}`}>{q}</span>
                      ))}
                    </div>
                  </div>
                  <div className="h-[260px]">
                    <ResponsiveContainer width="100%" height="100%">
                      <ScatterChart margin={{ top: 14, right: 20, bottom: 10, left: 4 }}>
                        <CartesianGrid stroke="#172236" strokeDasharray="3 3" />
                        <XAxis
                          type="number"
                          dataKey="x"
                          name="RS-Ratio"
                          domain={['dataMin - 1.5', 'dataMax + 1.5']}
                          tick={{ fill: '#94a3b8', fontSize: 10 }}
                          tickFormatter={(v) => Number(v).toFixed(1)}
                        />
                        <YAxis
                          type="number"
                          dataKey="y"
                          name="RS-Momentum"
                          domain={['dataMin - 1.0', 'dataMax + 1.0']}
                          tick={{ fill: '#94a3b8', fontSize: 10 }}
                          width={40}
                          tickFormatter={(v) => Number(v).toFixed(1)}
                        />
                        <ZAxis type="number" dataKey="z" range={[90, 320]} />
                        <ReferenceLine x={100} stroke="#64748b" strokeDasharray="4 4" label={{ value: 'NIFTY (100)', position: 'top', fill: '#94a3b8', fontSize: 9 }} />
                        <ReferenceLine y={100} stroke="#64748b" strokeDasharray="4 4" />
                        <Tooltip
                          cursor={{ strokeDasharray: '3 3', stroke: '#475569' }}
                          content={({ active, payload }) => {
                            if (!active || !payload?.length) return null;
                            const d = payload[0].payload as SectorSummaryItem & { x: number; y: number };
                            return (
                              <div className="bg-[#0b1220] border border-slate-700 rounded-xl p-2.5 text-[11px] space-y-1 shadow-xl">
                                <p className="font-bold text-white flex items-center gap-1.5">
                                  {d.sector}
                                  <span className={`px-1.5 py-0.2 rounded text-[9px] border ${quadBadgeClass(d.quadrant)}`}>{d.quadrant}</span>
                                </p>
                                <p className="font-mono text-slate-300">RS-Ratio: <b>{d.x}</b> · RS-Mom: <b>{d.y}</b></p>
                                <p className="font-mono text-slate-400">
                                  1M: <b className={toneClass(d.avgRet20d)}>{formatPct(d.avgRet20d, 1)}</b> · 1W: <b className={toneClass(d.avgRet5d)}>{formatPct(d.avgRet5d, 1)}</b> · {d.count} stocks
                                </p>
                                {d.topPicks?.[0] && (
                                  <p className="text-emerald-300 text-[10px]">Top pick: <b>{d.topPicks[0].short}</b> ({d.topPicks[0].shortAnswer})</p>
                                )}
                              </div>
                            );
                          }}
                        />
                        <Scatter
                          data={rrgData}
                          onClick={(pt: any) => {
                            if (pt?.sector) scrollToTableWithSector(pt.sector);
                          }}
                          className="cursor-pointer"
                        >
                          {rrgData.map((entry) => (
                            <Cell key={entry.sector} fill={quadColor(entry.quadrant)} fillOpacity={0.85} stroke="#080d16" strokeWidth={1.5} />
                          ))}
                        </Scatter>
                      </ScatterChart>
                    </ResponsiveContainer>
                  </div>
                </div>
              )}
              <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3.5">
              {(data.sectorSummary || []).map((sec) => (
                <div
                  key={sec.sector}
                  className="bg-[#0e1626] border border-slate-800 hover:border-sky-500/40 rounded-2xl p-4 space-y-3 transition"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <button
                        onClick={() => scrollToTableWithSector(sec.sector)}
                        className="text-left text-sm font-extrabold text-white hover:text-sky-300 cursor-pointer"
                      >
                        {sec.sector}
                      </button>
                      <p className="text-[10px] text-slate-400 mt-0.5 font-mono">
                        {sec.count} stocks · {sec.advancing}↑ / {sec.declining}↓ · &gt;SMA50: <b className="text-white">{sec.pctAboveSma50}%</b>
                      </p>
                    </div>
                    <span className={`px-2 py-0.5 rounded-full text-[9px] font-extrabold border shrink-0 ${quadBadgeClass(sec.quadrant)}`}>
                      {sec.quadrant}
                    </span>
                  </div>

                  {/* Mini returns row */}
                  <div className="grid grid-cols-4 gap-1.5 text-center bg-slate-950/60 border border-slate-800/80 rounded-xl p-2 font-mono text-[10px]">
                    <div><span className="text-slate-500">1D</span><p className={`font-bold ${toneClass(sec.avgRet1d)}`}>{formatPct(sec.avgRet1d, 1)}</p></div>
                    <div><span className="text-slate-500">1W</span><p className={`font-bold ${toneClass(sec.avgRet5d)}`}>{formatPct(sec.avgRet5d, 1)}</p></div>
                    <div><span className="text-slate-500">1M</span><p className={`font-bold ${toneClass(sec.avgRet20d)}`}>{formatPct(sec.avgRet20d, 1)}</p></div>
                    <div><span className="text-slate-500">RS 1M</span><p className={`font-bold ${toneClass(sec.rsVsNifty20d)}`}>{formatPct(sec.rsVsNifty20d, 1)}</p></div>
                  </div>

                  {/* Top 3-4 Picks inside this sector */}
                  <div className="space-y-1.5">
                    {sec.topPicks.slice(0, 3).map((tp) => (
                      <button
                        key={tp.symbol}
                        onClick={() => onAskAdvisor(tp.symbol)}
                        className="w-full flex items-center justify-between gap-2 bg-slate-900/70 hover:bg-slate-800 border border-slate-800/80 rounded-xl px-2.5 py-2 text-left transition cursor-pointer"
                      >
                        <div className="min-w-0">
                          <div className="flex items-center gap-1.5">
                            <span className="text-xs font-bold text-white">{tp.short}</span>
                            <span className={`text-[9px] px-1.5 py-0.2 rounded border ${capBadgeClass(tp.capCategory)}`}>
                              {tp.capCategory.replace(' Cap', '')}
                            </span>
                          </div>
                          <p className="text-[10px] text-slate-400 truncate">
                            Buy {formatINR(tp.idealBuy, 0)} · T1 {formatINR(tp.target1, 0)} · R:R 1:{tp.riskReward}
                          </p>
                        </div>
                        <div className="text-right shrink-0 font-mono">
                          <p className="text-xs font-bold text-white">{formatINR(tp.currentPrice, 0)}</p>
                          <p className={`text-[10px] font-bold ${tp.shortAnswer === 'YES' ? 'text-emerald-300' : tp.shortAnswer === 'NO' ? 'text-rose-300' : 'text-amber-300'}`}>
                            {tp.shortAnswer} · 1M {formatPct(tp.ret20dPct, 1)}
                          </p>
                          {tp.priceUpdatedAt && (
                            <p className="text-[9px] text-slate-500">{tp.priceUpdatedAt.replace(' IST', '')}</p>
                          )}
                        </div>
                      </button>
                    ))}
                  </div>
                </div>
              ))}
              </div>
            </div>
            );
          })()}

          {/* VIEW B: TOP 6 CARDS FOR SELECTED CATEGORY */}
          {activeCategory !== 'sectors' && (
            <div className="grid grid-cols-1 lg:grid-cols-2 xl:grid-cols-3 gap-4">
              {activeCards.map((p, idx) => {
                const isIntra = activeCategory === 'intraday';
                const catScore = getCategoryScoreLabel(p);
                const cardSl = isIntra && p.intradayStopLoss ? p.intradayStopLoss : p.stopLoss;
                const cardT1 = isIntra && p.intradayTarget1 ? p.intradayTarget1 : p.target1;
                const cardT2 = isIntra && p.intradayTarget2 ? p.intradayTarget2 : p.target2;
                const cardBuyLow = isIntra ? p.currentPrice : p.buyZoneLow;
                const cardBuyHigh = isIntra ? p.currentPrice : p.buyZoneHigh;

                return (
                  <div
                    key={p.symbol}
                    className={`bg-[#0e1626] border rounded-2xl p-4 flex flex-col justify-between gap-3 transition hover:border-sky-500/45 ${
                      idx === 0 ? 'border-emerald-500/50 ring-1 ring-emerald-500/20' : 'border-slate-800/90'
                    }`}
                  >
                    <div className="space-y-2.5">
                      {/* Header */}
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="inline-flex items-center justify-center w-6 h-6 rounded-lg bg-slate-800 text-xs font-bold text-emerald-300 font-mono">
                              #{idx + 1}
                            </span>
                            <h3 className="text-base font-bold text-white">{p.short}</h3>
                            {p.capCategory && (
                              <span className={`text-[9px] px-1.5 py-0.5 rounded border font-semibold ${capBadgeClass(p.capCategory)}`}>
                                {p.capCategory}
                              </span>
                            )}
                          </div>
                          <p className="text-[11px] text-slate-400 mt-0.5 truncate">{p.name}</p>
                          <p className="text-[10px] text-slate-500 truncate">{p.sector}</p>
                        </div>
                        <div className="text-right shrink-0">
                          <p className="text-base font-bold font-mono tabular-nums text-white">{formatINR(p.currentPrice)}</p>
                          <p className={`text-[11px] font-mono tabular-nums font-semibold ${toneClass(p.changePct)}`}>
                            {formatPct(p.changePct)}
                          </p>
                          <p className="text-[10px] font-mono text-sky-300">
                            {catScore.label}: <strong>{catScore.val ?? '—'}</strong>
                          </p>
                          {(p.priceUpdatedAt || data.updatedAtShort) && (
                            <p
                              className="text-[9px] font-mono text-slate-400 inline-flex items-center justify-end gap-1 mt-0.5"
                              title={`Price updated: ${p.priceUpdatedAt || data.updatedAt} • Source: ${p.priceSource || 'NSE/Yahoo'}`}
                            >
                              <Clock className="w-2.5 h-2.5 text-emerald-400/80" />
                              {p.priceUpdatedAt || data.updatedAtShort}
                            </p>
                          )}
                        </div>
                      </div>

                      {/* Badges */}
                      <div className="flex flex-wrap items-center justify-between gap-1.5">
                        {isIntra ? (
                          <span
                            className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[10px] font-extrabold border ${
                              p.intradayDirection === 'SHORT'
                                ? 'bg-rose-500/20 border-rose-500/40 text-rose-300'
                                : 'bg-emerald-500/20 border-emerald-500/40 text-emerald-300'
                            }`}
                          >
                            {p.intradayDirection === 'SHORT' ? <TrendingDown className="w-3 h-3" /> : <TrendingUp className="w-3 h-3" />}
                            INTRADAY {p.intradayDirection || 'BUY'} (MIS)
                          </span>
                        ) : (
                          renderBadge(p)
                        )}
                        {p.trendLabel && (
                          <span className={`text-[9px] font-bold px-2 py-0.5 rounded-full border ${trendBadgeClass(p.trendLabel)}`}>
                            {p.trendLabel}
                          </span>
                        )}
                      </div>

                      {/* Exact Numbers Grid */}
                      <div className="grid grid-cols-3 gap-2 text-center bg-slate-950/60 border border-slate-800/80 rounded-xl p-2.5">
                        <div>
                          <p className="text-[10px] uppercase text-sky-400 font-semibold">{isIntra ? 'Entry CMP' : 'Buy Zone'}</p>
                          <p className="text-xs font-bold font-mono text-white mt-0.5">{formatINR(isIntra ? p.currentPrice : p.idealBuy, 0)}</p>
                          <p className="text-[9px] font-mono text-slate-400">
                            {isIntra ? `ATR ${p.atrPct}%` : `${formatINR(p.buyZoneLow, 0)}–${formatINR(p.buyZoneHigh, 0)}`}
                          </p>
                        </div>
                        <div className="border-x border-slate-800">
                          <p className="text-[10px] uppercase text-emerald-400 font-semibold">Target 1 / 2</p>
                          <p className="text-xs font-bold font-mono text-emerald-300 mt-0.5">{formatINR(cardT1, 0)}</p>
                          <p className="text-[9px] font-mono text-emerald-400/80">
                            T2 {formatINR(cardT2, 0)} {!isIntra && `(${formatPct(p.upsideT1Pct, 1)})`}
                          </p>
                        </div>
                        <div>
                          <p className="text-[10px] uppercase text-rose-400 font-semibold">Stop-Loss</p>
                          <p className="text-xs font-bold font-mono text-rose-300 mt-0.5">{formatINR(cardSl, 0)}</p>
                          <p className="text-[9px] font-mono text-rose-400/80">
                            R:R 1:{isIntra ? p.intradayRR : p.riskReward}
                          </p>
                        </div>
                      </div>

                      {/* Ladder (skip for intraday SHORT since SL > Entry > Target) */}
                      {!(isIntra && p.intradayDirection === 'SHORT') && (
                        <PriceLadder
                          sl={cardSl}
                          buyLow={cardBuyLow}
                          buyHigh={cardBuyHigh}
                          cmp={p.currentPrice}
                          t1={cardT1}
                          t2={cardT2}
                        />
                      )}

                      {/* Timing Playbook */}
                      <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-2.5 text-[11px] leading-relaxed text-slate-300">
                        <span className="font-semibold text-sky-300 flex items-center gap-1 mb-0.5">
                          <Clock className="w-3 h-3" /> {isIntra ? 'Intraday Rule' : 'When to Buy'}
                        </span>
                        {isIntra
                          ? `Trade ${p.intradayDirection || 'BUY'} after 09:30 IST holding opening range · Auto square-off by 15:15 IST.`
                          : p.whenToBuy}
                      </div>

                      {/* Metrics Strip */}
                      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[10px] text-slate-400 font-mono">
                        <span>1M <strong className={toneClass(p.ret20dPct ?? 0)}>{formatPct(p.ret20dPct ?? 0, 1)}</strong></span>
                        <span>3M <strong className={toneClass(p.ret63dPct ?? 0)}>{formatPct(p.ret63dPct ?? 0, 1)}</strong></span>
                        <span>RSI <strong className="text-white">{p.rsi14}</strong></span>
                        {p.distFrom52wHighPct !== undefined && (
                          <span>52W <strong className="text-slate-200">{p.distFrom52wHighPct}%</strong></span>
                        )}
                        {p.newsLabel && p.newsLabel !== 'Neutral' && (
                          <span className={`px-1.5 py-0.5 rounded border text-[9px] font-sans ${sentimentBadgeClass(p.newsLabel)}`}>
                            News: {p.newsLabel}
                          </span>
                        )}
                      </div>

                      {p.reasonsFor?.[0] && (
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

                    {/* Footer Actions */}
                    <div className="space-y-2 pt-2 border-t border-slate-800/80">
                      <div className="flex items-center justify-between text-[10px] text-slate-400 font-mono">
                        <span>Qty ₹1L (1.5% risk): <strong className="text-white">{p.positionSizing.suggestedQty} sh</strong></span>
                        <span>Alloc {formatINR(p.positionSizing.allocatedInr, 0)}</span>
                      </div>
                      <div className="grid grid-cols-3 gap-1.5">
                        <button
                          onClick={() => onQuickTrade(p.symbol, isIntra ? p.currentPrice : p.idealBuy, cardSl, cardT1)}
                          className="col-span-1 inline-flex items-center justify-center gap-1 py-2 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-bold text-[11px] cursor-pointer transition"
                        >
                          <ArrowRightLeft className="w-3 h-3" /> Trade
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
                );
              })}
            </div>
          )}

          {/* Avoid / Caution Watch */}
          <div className="bg-[#0e1626] border border-rose-500/25 rounded-2xl p-4">
            <h3 className="text-sm font-semibold text-rose-300 flex items-center gap-2 mb-3">
              <AlertOctagon className="w-4 h-4" /> Avoid / Caution Watch — Weakest NIFTY 500 Setups Right Now
            </h3>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-2.5">
              {data.avoidWatch.slice(0, 6).map((a) => (
                <button
                  key={a.symbol}
                  onClick={() => onAskAdvisor(a.symbol)}
                  className="text-left bg-slate-900/70 hover:bg-slate-800/80 border border-slate-800 hover:border-rose-500/35 rounded-xl p-3 transition cursor-pointer"
                >
                  <div className="flex items-center justify-between gap-1">
                    <span className="text-xs font-bold text-white truncate">{a.short}</span>
                    <span className="text-[10px] font-mono text-rose-400">{a.ensembleScore.toFixed(2)}</span>
                  </div>
                  <p className="text-[10px] text-slate-400 truncate">{a.capCategory} · {a.sector}</p>
                  <p className="text-[11px] font-mono text-slate-300 mt-1">{formatINR(a.currentPrice)} · RSI {a.rsi14}</p>
                  <p className="text-[10px] text-rose-300/90 mt-0.5">Dip watch: {formatINR(a.buyZoneLow, 0)}–{formatINR(a.buyZoneHigh, 0)}</p>
                </button>
              ))}
            </div>
          </div>

          {/* Full NIFTY 500 Screener Table */}
          <div id="nifty500-full-table" className="bg-[#0e1626] border border-slate-800/90 rounded-2xl overflow-hidden">
            <div className="p-4 border-b border-slate-800 space-y-3">
              <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
                <div>
                  <h3 className="text-sm font-bold text-white flex items-center gap-2">
                    <ShieldCheck className="w-4 h-4 text-sky-400" /> Full NIFTY 500 Rankings ({filteredScanner.length} stocks)
                  </h3>
                  <p className="text-[11px] text-slate-400">
                    Search, filter by cap/sector/trend/verdict &amp; click any stock to open its full Buy/Wait/Avoid Advisor plan
                  </p>
                </div>
                <div className="relative w-full sm:w-64">
                  <Search className="w-3.5 h-3.5 text-slate-500 absolute left-2.5 top-1/2 -translate-y-1/2" />
                  <input
                    value={searchQ}
                    onChange={(e) => setSearchQ(e.target.value)}
                    placeholder="Search symbol, name or sector…"
                    className="w-full bg-slate-900 border border-slate-700 rounded-lg pl-8 pr-2.5 py-1.5 text-xs text-white placeholder-slate-500"
                  />
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <select
                  value={capFilter}
                  onChange={(e) => setCapFilter(e.target.value)}
                  className="bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-1.5 text-xs text-white"
                >
                  <option value="ALL">All Caps (500)</option>
                  <option value="Large Cap">Large Cap (100)</option>
                  <option value="Mid Cap">Mid Cap (150)</option>
                  <option value="Small Cap">Small Cap (250)</option>
                </select>
                <select
                  value={sectorFilter}
                  onChange={(e) => setSectorFilter(e.target.value)}
                  className="bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-1.5 text-xs text-white max-w-[200px]"
                >
                  {sectors.map((s) => (
                    <option key={s} value={s}>{s === 'ALL' ? 'All Sectors (20)' : s}</option>
                  ))}
                </select>
                <select
                  value={trendFilter}
                  onChange={(e) => setTrendFilter(e.target.value)}
                  className="bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-1.5 text-xs text-white"
                >
                  <option value="ALL">All Trends</option>
                  <option value="STRONG UPTREND">Strong Uptrend</option>
                  <option value="UPTREND">Uptrend</option>
                  <option value="PULLBACK">Pullback</option>
                  <option value="SIDEWAYS">Sideways</option>
                  <option value="DOWNTREND">Downtrend</option>
                </select>
                <select
                  value={sortBy}
                  onChange={(e) => setSortBy(e.target.value as any)}
                  className="bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-1.5 text-xs text-white"
                >
                  <option value="rankScore">Sort: Trend Rank</option>
                  <option value="momentumScore">Sort: Momentum</option>
                  <option value="pullbackScore">Sort: Buy-the-Dip</option>
                  <option value="changePct">Sort: 1D Return</option>
                  <option value="ret20dPct">Sort: 1M Return</option>
                  <option value="ret63dPct">Sort: 3M Return</option>
                  <option value="riskReward">Sort: Best R:R</option>
                  <option value="rsi14">Sort: Lowest RSI</option>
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
                    <th className="text-left px-2 py-2.5">Cap / Trend</th>
                    <th className="text-right px-2.5 py-2.5">CMP (1D / Time)</th>
                    <th className="text-right px-2.5 py-2.5">1M / 3M</th>
                    <th className="text-right px-2.5 py-2.5">Buy Zone</th>
                    <th className="text-right px-2.5 py-2.5">Target 1</th>
                    <th className="text-right px-2.5 py-2.5">Stop-Loss</th>
                    <th className="text-center px-2 py-2.5">R:R / RSI</th>
                    <th className="text-center px-3 py-2.5">Verdict</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {pagedRows.map((s, idx) => (
                    <tr
                      key={s.symbol}
                      onClick={() => onAskAdvisor(s.symbol)}
                      className="hover:bg-slate-800/40 cursor-pointer transition"
                    >
                      <td className="px-4 py-2.5">
                        <div className="font-semibold text-white">
                          <span className="text-slate-500 font-mono mr-2">#{(page - 1) * PAGE_SIZE + idx + 1}</span>
                          {s.short}
                        </div>
                        <div className="text-[10px] text-slate-400 truncate max-w-[200px]">{s.sector}</div>
                      </td>
                      <td className="px-2 py-2.5">
                        <div className="flex flex-col gap-1 items-start">
                          {s.capCategory && (
                            <span className={`text-[9px] px-1.5 py-0.2 rounded border font-semibold ${capBadgeClass(s.capCategory)}`}>
                              {s.capCategory}
                            </span>
                          )}
                          {s.trendLabel && (
                            <span className="text-[9px] text-slate-400 font-mono">{s.trendLabel}</span>
                          )}
                        </div>
                      </td>
                      <td className="px-2.5 py-2.5 text-right font-mono tabular-nums">
                        <div className="text-white">{formatINR(s.currentPrice)}</div>
                        <div className={`text-[10px] ${toneClass(s.changePct)}`}>{formatPct(s.changePct)}</div>
                        {s.priceUpdatedAt && (
                          <div
                            className="text-[9px] text-slate-500"
                            title={`Price updated: ${s.priceUpdatedAt} • Source: ${s.priceSource || 'NSE/Yahoo'}`}
                          >
                            {s.priceUpdatedAt.replace(' IST', '')}
                          </div>
                        )}
                      </td>
                      <td className="px-2.5 py-2.5 text-right font-mono tabular-nums text-[10px]">
                        <div className={toneClass(s.ret20dPct ?? 0)}>{formatPct(s.ret20dPct ?? 0, 1)}</div>
                        <div className={toneClass(s.ret63dPct ?? 0)}>{formatPct(s.ret63dPct ?? 0, 1)}</div>
                      </td>
                      <td className="px-2.5 py-2.5 text-right font-mono tabular-nums text-sky-300">
                        {formatINR(s.buyZoneLow, 0)}–{formatINR(s.buyZoneHigh, 0)}
                      </td>
                      <td className="px-2.5 py-2.5 text-right font-mono tabular-nums text-emerald-300">
                        {formatINR(s.target1, 0)} <span className="text-[10px]">({formatPct(s.upsideT1Pct, 1)})</span>
                      </td>
                      <td className="px-2.5 py-2.5 text-right font-mono tabular-nums text-rose-300">
                        {formatINR(s.stopLoss, 0)}
                      </td>
                      <td className="px-2 py-2.5 text-center font-mono text-[11px] text-slate-200">
                        1:{s.riskReward} <span className="text-slate-500">· {s.rsi14}</span>
                      </td>
                      <td className="px-3 py-2.5 text-center">{renderBadge(s)}</td>
                    </tr>
                  ))}
                  {pagedRows.length === 0 && (
                    <tr>
                      <td colSpan={9} className="text-center py-8 text-slate-500 text-xs">
                        No Nifty 500 stocks match the selected filters.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>

            {/* Pagination Footer */}
            {totalPages > 1 && (
              <div className="px-4 py-3 border-t border-slate-800 flex items-center justify-between text-xs text-slate-400">
                <span>
                  Showing {(page - 1) * PAGE_SIZE + 1}–{Math.min(page * PAGE_SIZE, filteredScanner.length)} of {filteredScanner.length}
                </span>
                <div className="flex items-center gap-1.5">
                  <button
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                    disabled={page === 1}
                    className="p-1.5 rounded-lg bg-slate-900 border border-slate-700 disabled:opacity-40 cursor-pointer"
                  >
                    <ChevronLeft className="w-3.5 h-3.5" />
                  </button>
                  <span className="font-mono text-white px-2">
                    {page} / {totalPages}
                  </span>
                  <button
                    onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                    disabled={page === totalPages}
                    className="p-1.5 rounded-lg bg-slate-900 border border-slate-700 disabled:opacity-40 cursor-pointer"
                  >
                    <ChevronRight className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
};
