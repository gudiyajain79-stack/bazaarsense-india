import React, { Suspense, useEffect, useState } from 'react';
import {
  Activity,
  BarChart3,
  BookOpen,
  CalendarDays,
  Camera,
  CandlestickChart,
  Compass,
  HelpCircle,
  Layers,
  Loader2,
  Newspaper,
  PlugZap,
  RefreshCw,
  Scale,
  ShieldCheck,
  Sparkles,
  User,
  Wallet,
} from 'lucide-react';
import { api } from './api';
import {
  getDeviceProfileId,
  getDeviceProfileName,
  setDeviceProfileId,
  setDeviceProfileName,
} from './utils/profile';
import type { IndexQuote, MarketStatus, PortfolioAnalysis } from './types';
import { formatPct, toneClass } from './utils/format';
import { ScreenshotTab } from './components/ScreenshotTab';

// Code-split heavy chart/data tabs so initial mobile & cloud load is blazingly fast!
const TopPicksTab = React.lazy(() => import('./components/TopPicksTab').then((m) => ({ default: m.TopPicksTab })));
const AdvisorTab = React.lazy(() => import('./components/AdvisorTab').then((m) => ({ default: m.AdvisorTab })));
const OptionsTab = React.lazy(() => import('./components/OptionsTab').then((m) => ({ default: m.OptionsTab })));
const TechnicalTab = React.lazy(() => import('./components/TechnicalTab').then((m) => ({ default: m.TechnicalTab })));
const IndiaEdgeTab = React.lazy(() => import('./components/IndiaEdgeTab').then((m) => ({ default: m.IndiaEdgeTab })));
const PortfolioTab = React.lazy(() => import('./components/PortfolioTab').then((m) => ({ default: m.PortfolioTab })));
const StockLabTab = React.lazy(() => import('./components/StockLabTab').then((m) => ({ default: m.StockLabTab })));
const TradeJournalTab = React.lazy(() => import('./components/TradeJournalTab').then((m) => ({ default: m.TradeJournalTab })));
const DailyPnLTab = React.lazy(() => import('./components/DailyPnLTab').then((m) => ({ default: m.DailyPnLTab })));
const HelpModal = React.lazy(() => import('./components/HelpModal').then((m) => ({ default: m.HelpModal })));
const BreezeModal = React.lazy(() => import('./components/BreezeModal').then((m) => ({ default: m.BreezeModal })));
const NewsTab = React.lazy(() => import('./components/NewsTab').then((m) => ({ default: m.NewsTab })));
const ComparisonTab = React.lazy(() => import('./components/ComparisonTab').then((m) => ({ default: m.ComparisonTab })));

const TabFallback: React.FC = () => (
  <div className="h-[40vh] flex flex-col items-center justify-center gap-2 text-slate-400">
    <Loader2 className="w-6 h-6 animate-spin text-sky-400" />
    <span className="text-xs">Loading view…</span>
  </div>
);

type MainTab = 'scan' | 'picks' | 'ta' | 'edge' | 'ask' | 'options' | 'more';
type MoreSubTab = 'portfolio' | 'pnl' | 'lab' | 'trade' | 'news' | 'comparison';

export function App() {
  const [tab, setTab] = useState<MainTab>('scan');
  const [subTab, setSubTab] = useState<MoreSubTab>('portfolio');
  const [indices, setIndices] = useState<IndexQuote[]>([]);
  const [marketStatus, setMarketStatus] = useState<MarketStatus | null>(null);
  const [universeCount, setUniverseCount] = useState<number>(2657);
  const [portfolio, setPortfolio] = useState<PortfolioAnalysis | null>(null);
  const [horizon, setHorizon] = useState(30);
  const [selectedStock, setSelectedStock] = useState('RELIANCE.NS');
  const [advisorStock, setAdvisorStock] = useState('ICICIBANK.NS');
  const [tradePrefill, setTradePrefill] = useState<{ symbol: string; price: number; sl: number; target: number } | null>(null);
  const [loadingPortfolio, setLoadingPortfolio] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [tickMs, setTickMs] = useState<number>(1000);
  const [liveTime, setLiveTime] = useState<string>('');
  const [wsConnected, setWsConnected] = useState<boolean>(false);
  const [breezeLive, setBreezeLive] = useState<boolean>(false);
  const [feedSource, setFeedSource] = useState<string>('NSE/Yahoo');
  const [lastPriceChangeAt, setLastPriceChangeAt] = useState<string>('');
  const [lastPriceChangeEpoch, setLastPriceChangeEpoch] = useState<number>(0);
  const [lastPriceChangeSummary, setLastPriceChangeSummary] = useState<string>('');
  const [lastFetchAt, setLastFetchAt] = useState<string>('');
  const [nowSec, setNowSec] = useState<number>(() => Math.floor(Date.now() / 1000));
  const [flashMap, setFlashMap] = useState<Record<string, 'up' | 'down'>>({});
  const [profileId, setProfileId] = useState<string>(() => getDeviceProfileId());
  const [profileName, setProfileName] = useState<string>(() => getDeviceProfileName());
  const [showProfileMenu, setShowProfileMenu] = useState(false);
  const [showHelp, setShowHelp] = useState(false);
  const [showBreeze, setShowBreeze] = useState(false);
  const [customProfileInput, setCustomProfileInput] = useState('');
  const lastSeqRef = React.useRef<number>(0);
  const lastPfAutoRef = React.useRef<number>(0);
  const tabRef = React.useRef<MainTab>(tab);
  const subTabRef = React.useRef<MoreSubTab>(subTab);
  const prevPricesRef = React.useRef<Record<string, number>>({});

  useEffect(() => {
    tabRef.current = tab;
    subTabRef.current = subTab;
  }, [tab, subTab]);

  useEffect(() => {
    const id = setInterval(() => setNowSec(Math.floor(Date.now() / 1000)), 1000);
    return () => clearInterval(id);
  }, []);

  const loadHeader = async () => {
    setRefreshing(true);
    try {
      const ov = await api.marketOverview();
      setIndices(ov.indices);
      setMarketStatus(ov.status);
      if (ov.universeCount) setUniverseCount(ov.universeCount);
    } catch (e) {
      console.error('Failed to load market overview', e);
    } finally {
      setRefreshing(false);
    }
  };

  const loadPortfolio = async (h = horizon) => {
    setLoadingPortfolio(true);
    try {
      const pf = await api.portfolioAnalysis(h);
      setPortfolio(pf);
    } catch (e) {
      console.error('Failed to load portfolio', e);
    } finally {
      setLoadingPortfolio(false);
    }
  };

  useEffect(() => {
    loadHeader();
    api.breezeStatus().then((s) => setBreezeLive(Boolean(s?.connected))).catch(() => {});
    // Lazy-load heavy portfolio analytics only when user opens Portfolio & More (keeps initial load instant!)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (tab === 'more' && (subTab === 'portfolio' || subTab === 'trade') && !portfolio && !loadingPortfolio) {
      loadPortfolio(horizon);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tab, subTab]);

  // Live WebSocket auto-refresh stream (100ms / 1s / 5s / Off)
  useEffect(() => {
    if (tickMs <= 0) {
      setWsConnected(false);
      return;
    }
    const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsUrl = `${proto}//${window.location.host}/api/ws/live?interval_ms=${tickMs}`;
    let ws: WebSocket | null = null;
    let closedByEffect = false;

    const connect = () => {
      try {
        ws = new WebSocket(wsUrl);
        ws.onopen = () => setWsConnected(true);
        ws.onclose = () => {
          setWsConnected(false);
          if (!closedByEffect) setTimeout(connect, 2500);
        };
        ws.onerror = () => setWsConnected(false);
        ws.onmessage = (evt) => {
          try {
            const msg = JSON.parse(evt.data);
            if (msg.serverTimeIst) setLiveTime(msg.serverTimeIst);
            if (msg.lastFetchAt) setLastFetchAt(msg.lastFetchAt);
            if (msg.lastPriceChangeAt) setLastPriceChangeAt(msg.lastPriceChangeAt);
            if (typeof msg.lastPriceChangeEpoch === 'number' && msg.lastPriceChangeEpoch > 0) {
              setLastPriceChangeEpoch(msg.lastPriceChangeEpoch);
            }
            if (msg.lastPriceChangeSummary) setLastPriceChangeSummary(msg.lastPriceChangeSummary);
            if (Array.isArray(msg.indices) && msg.indices.length > 0) {
              const nextFlash: Record<string, 'up' | 'down'> = {};
              for (const it of msg.indices) {
                const prevPx = prevPricesRef.current[it.symbol];
                const curPx = Number(it.price || 0);
                if (prevPx && curPx > 0 && Math.abs(curPx - prevPx) > 1e-6) {
                  nextFlash[it.symbol] = curPx > prevPx ? 'up' : 'down';
                }
                if (curPx > 0) prevPricesRef.current[it.symbol] = curPx;
              }
              if (Object.keys(nextFlash).length > 0) {
                setFlashMap((old) => ({ ...old, ...nextFlash }));
                setTimeout(() => {
                  setFlashMap((old) => {
                    const copy = { ...old };
                    for (const k of Object.keys(nextFlash)) delete copy[k];
                    return copy;
                  });
                }, 1400);
              }
              setIndices(msg.indices);
            }
            if (msg.market) setMarketStatus(msg.market);
            if (typeof msg.feedSource === 'string') {
              setFeedSource(msg.feedSource);
              setBreezeLive(msg.feedSource === 'Breeze Live');
            }
            // Trigger clean portfolio refresh at most every 15s whenever upstream real NSE/Yahoo/Breeze data advances
            if (typeof msg.seq === 'number' && msg.seq > lastSeqRef.current) {
              const first = lastSeqRef.current === 0;
              lastSeqRef.current = msg.seq;
              const nowMs = Date.now();
              if (
                !first &&
                !document.hidden &&
                msg.market?.is_open &&
                nowMs - lastPfAutoRef.current >= 15000
              ) {
                lastPfAutoRef.current = nowMs;
                if (tabRef.current === 'more' && (subTabRef.current === 'portfolio' || subTabRef.current === 'trade')) {
                  loadPortfolio(horizon);
                }
              }
            }
          } catch {
            // ignore malformed frame
          }
        };
      } catch {
        setWsConnected(false);
      }
    };
    connect();

    return () => {
      closedByEffect = true;
      ws?.close();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tickMs]);

  const handleHorizonChange = (h: number) => {
    setHorizon(h);
    loadPortfolio(h);
  };

  const openChart = (sym: string) => {
    setSelectedStock(sym);
    setTab('more');
    setSubTab('lab');
  };

  const openAdvisor = (sym: string) => {
    setAdvisorStock(sym);
    setTab('ask');
  };

  const openTrade = (sym: string, price: number, sl: number, target: number) => {
    setTradePrefill({ symbol: sym, price, sl, target });
    setTab('more');
    setSubTab('trade');
  };

  const mainNav: { id: MainTab; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
    { id: 'scan', label: 'Scan Screenshot', icon: Camera },
    { id: 'picks', label: 'Nifty 500 Picks', icon: Sparkles },
    { id: 'ta', label: 'Tech & Intraday', icon: Activity },
    { id: 'edge', label: 'India Edge', icon: ShieldCheck },
    { id: 'ask', label: 'Ask Any Stock', icon: HelpCircle },
    { id: 'options', label: 'Options F&O', icon: Layers },
    { id: 'more', label: 'Portfolio & More', icon: Compass },
  ];

  const subNav: { id: MoreSubTab; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
    { id: 'portfolio', label: 'Portfolio & Graphs', icon: Compass },
    { id: 'pnl', label: 'Day-wise P&L', icon: CalendarDays },
    { id: 'lab', label: 'Chart Lab', icon: CandlestickChart },
    { id: 'trade', label: 'Paper Trade', icon: Wallet },
    { id: 'news', label: 'Live News', icon: Newspaper },
    { id: 'comparison', label: '₹1L Comparison', icon: Scale },
  ];

  return (
    <div className="min-h-screen bg-[#080d16] text-slate-100 flex flex-col">
      {/* Clean Minimal Top Header */}
      <header className="sticky top-0 z-40 bg-[#080d16]/92 backdrop-blur-md border-b border-slate-800/80">
        <div className="max-w-[1360px] mx-auto px-4 lg:px-6 py-3 space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-sky-500 to-emerald-400 flex items-center justify-center shadow-lg shadow-sky-500/20">
                <BarChart3 className="w-5 h-5 text-slate-950" />
              </div>
              <div>
                <h1 className="text-base font-extrabold tracking-tight text-white flex items-center gap-2">
                  BazaarSense
                  <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-orange-500/15 border border-orange-500/35 text-orange-300">
                    NIFTY 500 · {universeCount.toLocaleString('en-IN')} NSE
                  </span>
                </h1>
                <p className="text-[11px] text-slate-400 hidden sm:block">NIFTY 500 All-Category Trend Suggestions, Scanner &amp; Portfolio Intelligence</p>
              </div>
            </div>

            {/* Compact Live Indices Ribbon */}
            <div className="flex flex-wrap items-center gap-1.5">
              {indices.slice(0, 4).map((idx) => {
                const flash = flashMap[idx.symbol];
                const flashCls =
                  flash === 'up'
                    ? 'border-emerald-500/70 bg-emerald-950/45'
                    : flash === 'down'
                      ? 'border-rose-500/70 bg-rose-950/45'
                      : 'border-slate-800 bg-[#0e1626]';
                const tooltip = `${idx.name} • Source: ${idx.source || feedSource} • Exchange time: ${idx.marketTimeIst || '—'} • Last changed: ${idx.lastChangedAt || '—'}`;
                return (
                  <div
                    key={idx.symbol}
                    title={tooltip}
                    className={`border rounded-xl px-2.5 py-1 flex items-center gap-1.5 text-[11px] transition-colors duration-300 ${flashCls}`}
                  >
                    <span className="font-semibold text-slate-400">{idx.name.replace('NIFTY ', 'N')}</span>
                    <span className="font-mono tabular-nums text-white font-semibold">
                      {idx.price > 0
                        ? idx.price.toLocaleString('en-IN', {
                            minimumFractionDigits: idx.price < 100 ? 2 : 1,
                            maximumFractionDigits: idx.price < 100 ? 2 : 1,
                          })
                        : '—'}
                    </span>
                    <span className={`font-mono tabular-nums text-[10px] font-semibold ${toneClass(idx.changePct)}`}>
                      {formatPct(idx.changePct, 1)}
                    </span>
                  </div>
                );
              })}
              {(() => {
                const ageSec = lastPriceChangeEpoch > 0 ? Math.max(0, nowSec - Math.floor(lastPriceChangeEpoch)) : -1;
                const ageLabel =
                  ageSec < 0
                    ? ''
                    : ageSec >= 60
                      ? `${Math.floor(ageSec / 60)}m ago`
                      : `${ageSec}s ago`;
                const isOpen = Boolean(marketStatus?.is_open);
                const pillCls =
                  !isOpen
                    ? 'border-slate-700/80 bg-slate-900/80 text-slate-300'
                    : ageSec >= 0 && ageSec <= 25
                      ? 'border-emerald-500/45 bg-emerald-500/10 text-emerald-300'
                      : 'border-amber-500/45 bg-amber-500/10 text-amber-200';
                const chgTooltip = `Last price move: ${lastPriceChangeSummary || 'Waiting for tick…'} • Feed: ${feedSource} • Last checked: ${lastFetchAt || '—'}`;
                return (
                  <div
                    className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-xl border text-[10px] font-mono ${pillCls}`}
                    title={chgTooltip}
                  >
                    <span className="uppercase font-sans font-bold tracking-wide opacity-85">Last chg</span>
                    <span className="font-semibold">{lastPriceChangeAt || '—'}</span>
                    {ageLabel && <span className="opacity-80">({ageLabel})</span>}
                  </div>
                );
              })()}
              <div
                className="inline-flex items-center gap-1.5 px-2 py-1 rounded-xl border border-slate-800 bg-slate-900/90 text-[10px]"
                title="WebSocket streams live state at your chosen speed; upstream NSE/Yahoo quotes sync every 5s during market hours (1s with Breeze Live)."
              >
                <span className={`w-1.5 h-1.5 rounded-full ${wsConnected ? 'bg-emerald-400 animate-pulse' : 'bg-amber-400'}`} />
                <span className="font-mono text-slate-300 hidden sm:inline">{liveTime || (marketStatus?.state ?? 'LIVE')}</span>
                <select
                  value={tickMs}
                  onChange={(e) => setTickMs(Number(e.target.value))}
                  className="bg-transparent text-sky-300 font-bold focus:outline-none cursor-pointer"
                >
                  <option value={100} className="bg-slate-900">100ms</option>
                  <option value={1000} className="bg-slate-900">1s</option>
                  <option value={5000} className="bg-slate-900">5s</option>
                  <option value={0} className="bg-slate-900">Off</option>
                </select>
              </div>
              <div className="relative">
                <button
                  onClick={() => setShowProfileMenu((v) => !v)}
                  className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-xl border border-indigo-500/35 bg-indigo-500/12 text-indigo-200 text-[10px] font-semibold cursor-pointer"
                  title="Your fixed device profile — other devices automatically get their own separate portfolio"
                >
                  <User className="w-3 h-3" />
                  <span className="max-w-[90px] truncate">{profileName}</span>
                </button>
                {showProfileMenu && (
                  <div className="absolute right-0 top-full mt-2 w-72 bg-[#0f172a] border border-slate-700 rounded-2xl shadow-2xl p-3.5 z-50 space-y-2.5 text-xs">
                    <div>
                      <p className="font-bold text-white">Fixed Device Profile</p>
                      <p className="text-[10px] text-slate-400 mt-0.5 leading-snug">
                        This device keeps its own private portfolio &amp; F&amp;O account. Anyone opening this link on another device automatically gets their own separate profile!
                      </p>
                    </div>
                    <div>
                      <label className="text-[10px] text-slate-400 uppercase">Device Label</label>
                      <input
                        value={profileName}
                        onChange={(e) => {
                          setProfileName(e.target.value);
                          setDeviceProfileName(e.target.value);
                        }}
                        className="mt-1 w-full bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-1.5 text-xs text-white"
                      />
                    </div>
                    <div className="bg-slate-950/70 border border-slate-800 rounded-lg px-2.5 py-1.5 font-mono text-[10px] text-slate-300 flex items-center justify-between">
                      <span className="truncate">ID: {profileId}</span>
                      <button
                        onClick={() => navigator.clipboard?.writeText(profileId)}
                        className="text-sky-400 font-sans font-semibold ml-2 shrink-0 cursor-pointer"
                      >
                        Copy
                      </button>
                    </div>
                    <form
                      onSubmit={(e) => {
                        e.preventDefault();
                        if (!customProfileInput.trim()) return;
                        const next = setDeviceProfileId(customProfileInput.trim());
                        setProfileId(next);
                        setCustomProfileInput('');
                        setShowProfileMenu(false);
                        loadPortfolio(horizon);
                      }}
                      className="flex gap-1.5 pt-1 border-t border-slate-800"
                    >
                      <input
                        value={customProfileInput}
                        onChange={(e) => setCustomProfileInput(e.target.value)}
                        placeholder="Switch / link Profile ID…"
                        className="flex-1 bg-slate-900 border border-slate-700 rounded-lg px-2 py-1 text-[10px] font-mono text-white"
                      />
                      <button type="submit" className="px-2.5 py-1 rounded-lg bg-sky-500 text-slate-950 font-bold text-[10px] cursor-pointer">
                        Switch
                      </button>
                    </form>
                  </div>
                )}
              </div>
              <button
                onClick={() => setShowBreeze(true)}
                className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-xl border text-[10px] font-bold cursor-pointer transition ${
                  breezeLive
                    ? 'bg-emerald-500/15 border-emerald-500/45 text-emerald-300 hover:bg-emerald-500/25'
                    : 'bg-amber-500/10 border-amber-500/35 text-amber-200 hover:bg-amber-500/20'
                }`}
                title="Connect ICICI Direct Breeze Trading API for real-time live NSE price updates"
              >
                <span className={`w-1.5 h-1.5 rounded-full ${breezeLive ? 'bg-emerald-400 animate-pulse' : 'bg-amber-400'}`} />
                <PlugZap className="w-3 h-3" />
                {breezeLive ? 'Breeze Live' : 'Breeze API'}
              </button>
              <button
                onClick={() => setShowHelp(true)}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-xl bg-sky-500/15 border border-sky-500/35 hover:bg-sky-500/25 text-sky-300 text-[10px] font-bold cursor-pointer"
                title="Open Chart & Graph Reading Guide"
              >
                <BookOpen className="w-3 h-3" />
                Help
              </button>
              <button
                onClick={() => {
                  loadHeader();
                  loadPortfolio(horizon);
                }}
                className="p-1.5 rounded-xl bg-slate-900 border border-slate-800 hover:border-slate-600 text-slate-300 cursor-pointer"
                title="Refresh live data"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${refreshing ? 'animate-spin text-sky-400' : ''}`} />
              </button>
            </div>
          </div>

          {/* Simplified 4-Tab Primary Navigation */}
          <nav className="grid grid-cols-2 sm:flex items-center gap-1.5">
            {mainNav.map((item) => {
              const Icon = item.icon;
              const active = tab === item.id;
              return (
                <button
                  key={item.id}
                  onClick={() => setTab(item.id)}
                  className={`inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-xl text-xs font-bold whitespace-nowrap transition cursor-pointer ${
                    active
                      ? 'bg-sky-500 text-slate-950 shadow-md shadow-sky-500/20'
                      : 'bg-slate-900/70 text-slate-300 hover:text-white hover:bg-slate-800'
                  }`}
                >
                  <Icon className="w-3.5 h-3.5" />
                  {item.label}
                  {item.id === 'more' && portfolio?.activeSource?.isCustom && (
                    <span className={`ml-1 px-1.5 py-0.5 rounded-full text-[9px] font-bold ${
                      active ? 'bg-slate-950/20 text-slate-950' : 'bg-emerald-500/20 text-emerald-300'
                    }`}>
                      {portfolio.activeSource.count}
                    </span>
                  )}
                </button>
              );
            })}
          </nav>
        </div>
      </header>

      {/* Main Content */}
      <main className="max-w-[1360px] w-full mx-auto px-4 lg:px-6 py-5 flex-1 space-y-4">
        <Suspense fallback={<TabFallback />}>
        {tab === 'scan' && (
          <ScreenshotTab
            onSelectStockChart={openChart}
            onAskAdvisor={openAdvisor}
            onPortfolioUpdated={() => loadPortfolio(horizon)}
            onOpenPortfolio={() => {
              setTab('more');
              setSubTab('portfolio');
            }}
          />
        )}

        {tab === 'picks' && (
          <TopPicksTab
            onSelectStockChart={openChart}
            onAskAdvisor={openAdvisor}
            onQuickTrade={openTrade}
          />
        )}

        {tab === 'ask' && (
          <AdvisorTab
            initialSymbol={advisorStock}
            onSelectStockChart={openChart}
            onQuickTrade={openTrade}
          />
        )}

        {tab === 'ta' && (
          <TechnicalTab
            initialSymbol={selectedStock}
            onSelectStockChart={openChart}
            onQuickTrade={openTrade}
          />
        )}

        {tab === 'edge' && <IndiaEdgeTab />}

        {tab === 'options' && <OptionsTab />}

        {tab === 'more' && (
          <div className="space-y-4">
            {/* Clean Sub-Nav Pills */}
            <div className="flex flex-wrap gap-1.5 bg-[#0e1626] border border-slate-800/90 rounded-2xl p-1.5 w-fit">
              {subNav.map((s) => {
                const Icon = s.icon;
                const active = subTab === s.id;
                return (
                  <button
                    key={s.id}
                    onClick={() => setSubTab(s.id)}
                    className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold cursor-pointer transition ${
                      active ? 'bg-slate-100 text-slate-950' : 'text-slate-400 hover:text-white'
                    }`}
                  >
                    <Icon className="w-3.5 h-3.5" />
                    {s.label}
                  </button>
                );
              })}
            </div>

            {subTab === 'portfolio' && (
              loadingPortfolio && !portfolio ? (
                <div className="h-[45vh] flex flex-col items-center justify-center gap-2 text-slate-400">
                  <Loader2 className="w-7 h-7 animate-spin text-sky-400" />
                  <p className="text-sm">Loading portfolio analytics, graphs &amp; Monte Carlo scenarios…</p>
                </div>
              ) : portfolio ? (
                <PortfolioTab
                  data={portfolio}
                  horizon={horizon}
                  onHorizonChange={handleHorizonChange}
                  onSelectStock={openChart}
                  onUploadNew={() => setTab('scan')}
                  onRefresh={() => loadPortfolio(horizon)}
                  onResetDemo={async () => {
                    await api.resetAccount(100000, true);
                    loadPortfolio(horizon);
                  }}
                />
              ) : null
            )}

            {subTab === 'pnl' && (
              <DailyPnLTab onAccountChanged={() => loadPortfolio(horizon)} />
            )}

            {subTab === 'lab' && (
              <StockLabTab
                symbol={selectedStock}
                onSelectSymbol={setSelectedStock}
                onQuickTrade={openTrade}
              />
            )}

            {subTab === 'trade' && portfolio && (
              <TradeJournalTab
                data={portfolio}
                prefill={tradePrefill}
                onRefresh={() => loadPortfolio(horizon)}
              />
            )}

            {subTab === 'news' && <NewsTab />}
            {subTab === 'comparison' && <ComparisonTab />}
          </div>
        )}
        </Suspense>
      </main>

      <footer className="border-t border-slate-800/70 py-3 px-4 text-center text-[11px] text-slate-500">
        BazaarSense India · Powered by NSE Official List + FinanceDatabase, Backtrader, ta, Apple Vision OCR &amp; TradingView Lightweight Charts ·{' '}
        <button onClick={() => setShowHelp(true)} className="text-sky-400 hover:underline font-semibold cursor-pointer">
          Chart &amp; Graph Help Guide
        </button>{' '}
        · Research &amp; paper-trading only, not SEBI-registered advice.
      </footer>

      {showHelp && (
        <Suspense fallback={null}>
          <HelpModal open={showHelp} onClose={() => setShowHelp(false)} />
        </Suspense>
      )}

      {showBreeze && (
        <Suspense fallback={null}>
          <BreezeModal
            open={showBreeze}
            onClose={() => setShowBreeze(false)}
            onStatusChange={(s) => setBreezeLive(Boolean(s?.connected))}
          />
        </Suspense>
      )}
    </div>
  );
}

export default App;
