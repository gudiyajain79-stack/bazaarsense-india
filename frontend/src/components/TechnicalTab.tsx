import React, { useEffect, useState } from 'react';
import {
  Activity,
  ArrowRightLeft,
  CandlestickChart,
  Clock,
  Flame,
  Loader2,
  RefreshCw,
  Search,
  Sparkles,
  Target,
  TrendingDown,
  TrendingUp,
} from 'lucide-react';
import { api } from '../api';
import { formatINR, formatPct, toneClass } from '../utils/format';

interface Props {
  initialSymbol?: string;
  onSelectStockChart: (symbol: string) => void;
  onQuickTrade: (symbol: string, price: number, sl: number, target: number) => void;
}

const ratingClass = (r: string) => {
  const u = (r || '').toUpperCase();
  if (u.includes('STRONG BUY') || u === 'BUY') return 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40';
  if (u.includes('STRONG SELL') || u === 'SELL') return 'bg-rose-500/20 text-rose-300 border-rose-500/40';
  return 'bg-amber-500/20 text-amber-300 border-amber-500/40';
};

export const TechnicalTab: React.FC<Props> = ({ initialSymbol = 'RELIANCE.NS', onSelectStockChart, onQuickTrade }) => {
  const [view, setView] = useState<'best' | 'ta'>('best');
  const [favData, setFavData] = useState<any>(null);
  const [favLoading, setFavLoading] = useState(true);
  const [favError, setFavError] = useState('');

  const [symbol, setSymbol] = useState(initialSymbol);
  const [mode, setMode] = useState<'intraday' | 'swing'>('intraday');
  const [query, setQuery] = useState('');
  const [suggestions, setSuggestions] = useState<any[]>([]);
  const [taData, setTaData] = useState<any>(null);
  const [taLoading, setTaLoading] = useState(false);
  const [taError, setTaError] = useState('');

  const [lastAutoAt, setLastAutoAt] = useState<string>('');

  const loadFav = (refresh = false, silent = false) => {
    if (!silent) {
      setFavLoading(true);
      setFavError('');
    }
    api
      .favorableScripts(refresh)
      .then((d) => {
        setFavData(d);
        setLastAutoAt(new Date().toLocaleTimeString('en-IN', { hour12: false }));
      })
      .catch((e) => {
        if (!silent) setFavError(e?.response?.data?.detail || e.message || 'Failed to scan intraday & swing scrips');
      })
      .finally(() => {
        if (!silent) setFavLoading(false);
      });
  };

  const loadTa = (sym = symbol, m = mode, silent = false) => {
    if (!silent) {
      setTaLoading(true);
      setTaError('');
    }
    api
      .technicalAnalysis(sym, m)
      .then((d) => {
        setTaData(d);
        setLastAutoAt(new Date().toLocaleTimeString('en-IN', { hour12: false }));
      })
      .catch((e) => {
        if (!silent) setTaError(e?.response?.data?.detail || e.message || 'Failed to load technical analysis');
      })
      .finally(() => {
        if (!silent) setTaLoading(false);
      });
  };

  useEffect(() => {
    loadFav(false, false);
    const id = setInterval(() => {
      if (!document.hidden) loadFav(false, true);
    }, 30000);
    return () => clearInterval(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (view === 'ta') {
      loadTa(symbol, mode, false);
      const id = setInterval(() => {
        if (!document.hidden) loadTa(symbol, mode, true);
      }, 60000);
      return () => clearInterval(id);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [view, symbol, mode]);

  useEffect(() => {
    if (!query.trim()) {
      setSuggestions([]);
      return;
    }
    const id = setTimeout(() => {
      api.searchStocks(query).then(setSuggestions).catch(() => setSuggestions([]));
    }, 200);
    return () => clearTimeout(id);
  }, [query]);

  const openTaFor = (sym: string, m: 'intraday' | 'swing') => {
    setSymbol(sym);
    setMode(m);
    setView('ta');
  };

  return (
    <div className="space-y-4">
      {/* Header Switcher */}
      <div className="bg-gradient-to-br from-[#0e1d30] via-[#0e1626] to-[#131326] border border-cyan-500/30 rounded-2xl p-4 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-3">
        <div>
          <h2 className="text-lg font-extrabold text-white flex items-center gap-2">
            <Activity className="w-5 h-5 text-cyan-400" />
            NIFTY 500 Technical Analysis &amp; Best Intraday / Swing Scrips
          </h2>
          <p className="text-xs text-slate-300 mt-0.5">
            Full <strong>NIFTY 500</strong> scanner ranking today&apos;s best <strong>Intraday (MIS)</strong> &amp; <strong>Swing (5–15D CNC)</strong> setups across Large/Mid/Small Cap + VWAP, Opening Range, Pivots, Camarilla &amp; Fibonacci.
          </p>
        </div>

        <div className="flex flex-wrap gap-1.5 bg-slate-950/60 p-1 rounded-xl border border-slate-800">
          <button
            onClick={() => setView('best')}
            className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-xs font-bold cursor-pointer transition ${
              view === 'best' ? 'bg-cyan-400 text-slate-950' : 'text-slate-300 hover:text-white'
            }`}
          >
            <Flame className="w-3.5 h-3.5" /> Best Intraday &amp; Swing
          </button>
          <button
            onClick={() => setView('ta')}
            className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-xs font-bold cursor-pointer transition ${
              view === 'ta' ? 'bg-cyan-400 text-slate-950' : 'text-slate-300 hover:text-white'
            }`}
          >
            <Target className="w-3.5 h-3.5" /> Full Technical Analysis
          </button>
        </div>
      </div>

      {/* VIEW 1: MOST FAVORABLE INTRADAY & SWING SCRIPS */}
      {view === 'best' && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 px-1">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs text-slate-400">
                {favData ? `Scanned ${favData.scannedCount} NIFTY 500 stocks · India VIX ${favData.indiaVix} · Updated ${favData.updatedAt}` : 'Scanning all 500 NIFTY 500 stocks…'}
              </span>
              {favData?.marketTrend?.label && (
                <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full border ${
                  favData.marketTrend.color === 'bull'
                    ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/35'
                    : favData.marketTrend.color === 'bear'
                    ? 'bg-rose-500/15 text-rose-300 border-rose-500/35'
                    : 'bg-amber-500/15 text-amber-300 border-amber-500/35'
                }`}>
                  {favData.marketTrend.label}
                </span>
              )}
            </div>
            <div className="flex items-center gap-2">
              {lastAutoAt && (
                <span className="text-[10px] font-mono text-emerald-300/85">Auto 30s · {lastAutoAt}</span>
              )}
              <button
                onClick={() => loadFav(true, false)}
                disabled={favLoading}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-white cursor-pointer"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${favLoading ? 'animate-spin' : ''}`} /> Rescan 500
              </button>
            </div>
          </div>

          {favError && <div className="bg-rose-500/10 border border-rose-500/35 text-rose-200 rounded-2xl p-4 text-xs">{favError}</div>}

          {favLoading && (
            <div className="bg-[#0e1626] border border-slate-800 rounded-2xl p-14 flex flex-col items-center gap-2 text-slate-400">
              <Loader2 className="w-7 h-7 animate-spin text-cyan-400" />
              <p className="text-sm text-white">Scanning all 500 NIFTY 500 stocks for Intraday &amp; Swing leaders…</p>
            </div>
          )}

          {favData && !favLoading && (
            <>
              {/* Cap-wise Best Picks Strip */}
              {Array.isArray(favData.capBreakdown) && favData.capBreakdown.length > 0 && (
                <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                  {favData.capBreakdown.map((cb: any) => (
                    <div key={cb.cap} className="bg-[#0e1626] border border-slate-800 rounded-2xl p-3.5 space-y-2">
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-extrabold text-white">{cb.cap}</span>
                        <span className="text-[10px] font-mono text-slate-400">{cb.count} stocks</span>
                      </div>
                      <div className="grid grid-cols-2 gap-2 text-[11px]">
                        <button
                          onClick={() => openTaFor(cb.bestIntraday.symbol, 'intraday')}
                          className="text-left bg-slate-900/80 hover:bg-slate-800 border border-amber-500/25 rounded-xl p-2 cursor-pointer"
                        >
                          <p className="text-[9px] uppercase text-amber-300 font-bold">Best Intraday</p>
                          <p className="font-bold text-white truncate">{cb.bestIntraday.short}</p>
                          <p className={`text-[10px] font-mono ${cb.bestIntraday.direction === 'BUY' ? 'text-emerald-300' : 'text-rose-300'}`}>
                            {cb.bestIntraday.direction} · ATR {cb.bestIntraday.atrPct}%
                          </p>
                        </button>
                        <button
                          onClick={() => openTaFor(cb.bestSwing.symbol, 'swing')}
                          className="text-left bg-slate-900/80 hover:bg-slate-800 border border-emerald-500/25 rounded-xl p-2 cursor-pointer"
                        >
                          <p className="text-[9px] uppercase text-emerald-300 font-bold">Best Swing</p>
                          <p className="font-bold text-white truncate">{cb.bestSwing.short}</p>
                          <p className="text-[10px] font-mono text-emerald-300">
                            {formatPct(cb.bestSwing.upsidePct, 1)} · 1:{cb.bestSwing.riskReward}
                          </p>
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
              {/* #1 Hero Cards Side by Side */}
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                {favData.topIntraday && (
                  <div className="bg-gradient-to-br from-amber-950/35 via-[#0e1626] to-[#0c1423] border border-amber-500/45 rounded-2xl p-5 space-y-3">
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-amber-500/20 border border-amber-500/40 text-amber-300 text-[10px] font-extrabold uppercase">
                          <Flame className="w-3 h-3" /> #1 Most Favorable Intraday Scrip
                        </span>
                        <h3 className="text-2xl font-extrabold text-white mt-2 flex items-center gap-2">
                          {favData.topIntraday.short}
                          <span className={`text-xs px-2 py-0.5 rounded-full border ${
                            favData.topIntraday.direction === 'BUY' ? 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40' : 'bg-rose-500/20 text-rose-300 border-rose-500/40'
                          }`}>
                            {favData.topIntraday.direction} MIS
                          </span>
                        </h3>
                        <p className="text-xs text-slate-400">{favData.topIntraday.name} · {favData.topIntraday.sector}</p>
                      </div>
                      <div className="text-right font-mono">
                        <p className="text-xl font-bold text-white">{formatINR(favData.topIntraday.currentPrice)}</p>
                        <p className={`text-xs font-semibold ${toneClass(favData.topIntraday.dayChangePct)}`}>{formatPct(favData.topIntraday.dayChangePct)}</p>
                        <p className="text-[10px] text-amber-300">Score {favData.topIntraday.score}</p>
                      </div>
                    </div>

                    <div className="grid grid-cols-3 gap-2 text-center bg-slate-950/60 border border-slate-800 rounded-xl p-2.5 font-mono text-xs">
                      <div><span className="text-[10px] font-sans text-sky-400">Entry</span><p className="font-bold text-white">{formatINR(favData.topIntraday.entry)}</p></div>
                      <div className="border-x border-slate-800"><span className="text-[10px] font-sans text-emerald-400">Target 1 / 2</span><p className="font-bold text-emerald-300">{formatINR(favData.topIntraday.target1, 0)} / {formatINR(favData.topIntraday.target2, 0)}</p></div>
                      <div><span className="text-[10px] font-sans text-rose-400">Stop-Loss</span><p className="font-bold text-rose-300">{formatINR(favData.topIntraday.stopLoss, 0)}</p></div>
                    </div>

                    <p className="text-xs text-slate-300 flex items-start gap-1.5"><Clock className="w-3.5 h-3.5 text-amber-300 shrink-0 mt-0.5" /> {favData.topIntraday.reason}</p>

                    <div className="grid grid-cols-3 gap-2 pt-1">
                      <button onClick={() => onQuickTrade(favData.topIntraday.symbol, favData.topIntraday.entry, favData.topIntraday.stopLoss, favData.topIntraday.target1)} className="py-2 rounded-lg bg-amber-400 hover:bg-amber-300 text-slate-950 font-bold text-xs cursor-pointer inline-flex items-center justify-center gap-1"><ArrowRightLeft className="w-3.5 h-3.5" /> Trade</button>
                      <button onClick={() => openTaFor(favData.topIntraday.symbol, 'intraday')} className="py-2 rounded-lg bg-cyan-500/20 border border-cyan-500/40 text-cyan-200 font-bold text-xs cursor-pointer">15m TA</button>
                      <button onClick={() => onSelectStockChart(favData.topIntraday.symbol)} className="py-2 rounded-lg bg-slate-800 text-slate-200 font-semibold text-xs cursor-pointer inline-flex items-center justify-center gap-1"><CandlestickChart className="w-3.5 h-3.5" /> Chart</button>
                    </div>
                  </div>
                )}

                {favData.topSwing && (
                  <div className="bg-gradient-to-br from-emerald-950/35 via-[#0e1626] to-[#0c1423] border border-emerald-500/45 rounded-2xl p-5 space-y-3">
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-emerald-500/20 border border-emerald-500/40 text-emerald-300 text-[10px] font-extrabold uppercase">
                          <Sparkles className="w-3 h-3" /> #1 Most Favorable Swing Scrip
                        </span>
                        <h3 className="text-2xl font-extrabold text-white mt-2 flex items-center gap-2">
                          {favData.topSwing.short}
                          <span className="text-xs px-2 py-0.5 rounded-full bg-sky-500/20 text-sky-300 border border-sky-500/40">
                            {favData.topSwing.setupType}
                          </span>
                        </h3>
                        <p className="text-xs text-slate-400">{favData.topSwing.name} · Hold {favData.topSwing.holdingDays}</p>
                      </div>
                      <div className="text-right font-mono">
                        <p className="text-xl font-bold text-white">{formatINR(favData.topSwing.currentPrice)}</p>
                        <p className={`text-xs font-semibold ${toneClass(favData.topSwing.ret20dPct)}`}>20D {formatPct(favData.topSwing.ret20dPct, 1)}</p>
                        <p className="text-[10px] text-emerald-300">Score {favData.topSwing.score}</p>
                      </div>
                    </div>

                    <div className="grid grid-cols-3 gap-2 text-center bg-slate-950/60 border border-slate-800 rounded-xl p-2.5 font-mono text-xs">
                      <div><span className="text-[10px] font-sans text-sky-400">Buy Zone</span><p className="font-bold text-white">{formatINR(favData.topSwing.buyZoneLow, 0)}–{formatINR(favData.topSwing.buyZoneHigh, 0)}</p></div>
                      <div className="border-x border-slate-800"><span className="text-[10px] font-sans text-emerald-400">Target 1 ({formatPct(favData.topSwing.upsidePct, 1)})</span><p className="font-bold text-emerald-300">{formatINR(favData.topSwing.target1, 0)}</p></div>
                      <div><span className="text-[10px] font-sans text-rose-400">Swing SL</span><p className="font-bold text-rose-300">{formatINR(favData.topSwing.stopLoss, 0)}</p></div>
                    </div>

                    <p className="text-xs text-slate-300">{favData.topSwing.reason}</p>

                    <div className="grid grid-cols-3 gap-2 pt-1">
                      <button onClick={() => onQuickTrade(favData.topSwing.symbol, favData.topSwing.entry, favData.topSwing.stopLoss, favData.topSwing.target1)} className="py-2 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-bold text-xs cursor-pointer inline-flex items-center justify-center gap-1"><ArrowRightLeft className="w-3.5 h-3.5" /> Trade</button>
                      <button onClick={() => openTaFor(favData.topSwing.symbol, 'swing')} className="py-2 rounded-lg bg-cyan-500/20 border border-cyan-500/40 text-cyan-200 font-bold text-xs cursor-pointer">1D TA</button>
                      <button onClick={() => onSelectStockChart(favData.topSwing.symbol)} className="py-2 rounded-lg bg-slate-800 text-slate-200 font-semibold text-xs cursor-pointer inline-flex items-center justify-center gap-1"><CandlestickChart className="w-3.5 h-3.5" /> Chart</button>
                    </div>
                  </div>
                )}
              </div>

              {/* Tables: Intraday Top 10 & Swing Top 10 */}
              <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
                <div className="bg-[#0e1626] border border-slate-800 rounded-2xl overflow-hidden">
                  <div className="p-3.5 border-b border-slate-800 text-sm font-bold text-amber-300 flex items-center gap-2">
                    <Flame className="w-4 h-4" /> Top {favData.intradayPicks?.length || 10} Intraday Scrips (MIS)
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full text-xs font-mono">
                      <thead className="bg-slate-900/70 text-[10px] text-slate-400 uppercase font-sans">
                        <tr>
                          <th className="text-left px-3 py-2">Scrip</th>
                          <th className="text-center px-2 py-2">Side</th>
                          <th className="text-right px-2 py-2">Entry</th>
                          <th className="text-right px-2 py-2">T1</th>
                          <th className="text-right px-2 py-2">SL</th>
                          <th className="text-center px-2 py-2">ATR%</th>
                          <th className="text-right px-3 py-2">TA</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800/60">
                        {favData.intradayPicks.map((s: any) => (
                          <tr key={s.symbol} className="hover:bg-slate-800/35">
                            <td className="px-3 py-2 font-sans font-semibold text-white">
                              {s.short} <span className="text-[10px] font-mono text-slate-400">{formatPct(s.dayChangePct, 1)}</span>
                              {s.capCategory && <div className="text-[9px] text-slate-500 font-normal">{s.capCategory}</div>}
                            </td>
                            <td className="px-2 py-2 text-center"><span className={`px-1.5 py-0.5 rounded text-[9px] font-bold ${s.direction === 'BUY' ? 'bg-emerald-500/20 text-emerald-300' : 'bg-rose-500/20 text-rose-300'}`}>{s.direction}</span></td>
                            <td className="px-2 py-2 text-right text-white">{formatINR(s.entry, 0)}</td>
                            <td className="px-2 py-2 text-right text-emerald-300">{formatINR(s.target1, 0)}</td>
                            <td className="px-2 py-2 text-right text-rose-300">{formatINR(s.stopLoss, 0)}</td>
                            <td className="px-2 py-2 text-center text-slate-300">{s.atrPct}%</td>
                            <td className="px-3 py-2 text-right"><button onClick={() => openTaFor(s.symbol, 'intraday')} className="text-[10px] font-sans font-bold text-cyan-300 hover:underline cursor-pointer">15m TA</button></td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>

                <div className="bg-[#0e1626] border border-slate-800 rounded-2xl overflow-hidden">
                  <div className="p-3.5 border-b border-slate-800 text-sm font-bold text-emerald-300 flex items-center gap-2">
                    <TrendingUp className="w-4 h-4" /> Top {favData.swingPicks?.length || 10} Swing Trade Scrips (5–15 Days)
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full text-xs font-mono">
                      <thead className="bg-slate-900/70 text-[10px] text-slate-400 uppercase font-sans">
                        <tr>
                          <th className="text-left px-3 py-2">Scrip</th>
                          <th className="text-left px-2 py-2">Setup</th>
                          <th className="text-right px-2 py-2">Buy Zone</th>
                          <th className="text-right px-2 py-2">T1</th>
                          <th className="text-right px-2 py-2">SL</th>
                          <th className="text-center px-2 py-2">R:R</th>
                          <th className="text-right px-3 py-2">TA</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800/60">
                        {favData.swingPicks.map((s: any) => (
                          <tr key={s.symbol} className="hover:bg-slate-800/35">
                            <td className="px-3 py-2 font-sans font-semibold text-white">
                              {s.short}
                              {s.capCategory && <div className="text-[9px] text-slate-500 font-normal">{s.capCategory}</div>}
                            </td>
                            <td className="px-2 py-2 font-sans text-[10px] text-sky-300">{s.setupType}</td>
                            <td className="px-2 py-2 text-right text-white">{formatINR(s.buyZoneLow, 0)}–{formatINR(s.buyZoneHigh, 0)}</td>
                            <td className="px-2 py-2 text-right text-emerald-300">{formatINR(s.target1, 0)}</td>
                            <td className="px-2 py-2 text-right text-rose-300">{formatINR(s.stopLoss, 0)}</td>
                            <td className="px-2 py-2 text-center text-slate-200">1:{s.riskReward}</td>
                            <td className="px-3 py-2 text-right"><button onClick={() => openTaFor(s.symbol, 'swing')} className="text-[10px] font-sans font-bold text-cyan-300 hover:underline cursor-pointer">1D TA</button></td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              </div>

              {/* Intraday Shorts Watchlist */}
              {Array.isArray(favData.intradayShorts) && favData.intradayShorts.length > 0 && (
                <div className="bg-[#0e1626] border border-rose-500/25 rounded-2xl p-4 space-y-2.5">
                  <h3 className="text-xs font-extrabold uppercase tracking-wider text-rose-300 flex items-center gap-1.5">
                    <TrendingDown className="w-4 h-4" /> Top Intraday Short Candidates (Bearish Momentum · MIS Only)
                  </h3>
                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5">
                    {favData.intradayShorts.slice(0, 8).map((s: any) => (
                      <button
                        key={s.symbol}
                        onClick={() => openTaFor(s.symbol, 'intraday')}
                        className="text-left bg-slate-900/75 hover:bg-slate-800 border border-slate-800 hover:border-rose-500/35 rounded-xl p-2.5 cursor-pointer"
                      >
                        <div className="flex items-center justify-between text-xs font-bold text-white">
                          <span>{s.short}</span>
                          <span className="text-rose-400 font-mono text-[10px]">{formatPct(s.dayChangePct, 1)}</span>
                        </div>
                        <p className="text-[10px] text-slate-400">{s.capCategory} · ATR {s.atrPct}%</p>
                        <p className="text-[10px] font-mono text-slate-200 mt-1">
                          Short {formatINR(s.entry, 0)} · T1 {formatINR(s.target1, 0)} · SL {formatINR(s.stopLoss, 0)}
                        </p>
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      )}

      {/* VIEW 2: FULL TECHNICAL ANALYSIS SCORECARD */}
      {view === 'ta' && (
        <div className="space-y-4">
          <div className="bg-[#0e1626] border border-slate-800 rounded-2xl p-3.5 flex flex-wrap items-center gap-3">
            <div className="relative flex-1 min-w-[220px]">
              <Search className="w-4 h-4 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && query.trim()) {
                    setSymbol(query.trim().toUpperCase());
                    setQuery('');
                    setSuggestions([]);
                  }
                }}
                placeholder={`Search any of 2,657 NSE stocks (current: ${symbol})…`}
                className="w-full bg-slate-900 border border-slate-700 rounded-xl pl-9 pr-3 py-2 text-xs text-white"
              />
              {suggestions.length > 0 && (
                <div className="absolute left-0 right-0 top-full mt-1 bg-[#0f172a] border border-slate-700 rounded-xl shadow-2xl z-30 max-h-60 overflow-y-auto">
                  {suggestions.map((s) => (
                    <button
                      key={s.symbol}
                      onClick={() => {
                        setSymbol(s.symbol);
                        setQuery('');
                        setSuggestions([]);
                      }}
                      className="w-full text-left px-3 py-2 hover:bg-slate-800 text-xs flex justify-between cursor-pointer"
                    >
                      <span className="font-bold text-white">{s.short} <span className="font-normal text-slate-400">{s.name}</span></span>
                      <span className="text-[10px] text-cyan-400">{s.exchange}</span>
                    </button>
                  ))}
                </div>
              )}
            </div>

            <div className="flex bg-slate-900 p-1 rounded-xl gap-1">
              <button onClick={() => setMode('intraday')} className={`px-3 py-1.5 rounded-lg text-xs font-bold cursor-pointer ${mode === 'intraday' ? 'bg-amber-400 text-slate-950' : 'text-slate-400'}`}>Intraday (15m)</button>
              <button onClick={() => setMode('swing')} className={`px-3 py-1.5 rounded-lg text-xs font-bold cursor-pointer ${mode === 'swing' ? 'bg-emerald-400 text-slate-950' : 'text-slate-400'}`}>Swing (1D)</button>
            </div>
          </div>

          {taError && <div className="bg-rose-500/10 border border-rose-500/35 text-rose-200 rounded-2xl p-3.5 text-xs">{taError}</div>}

          {taLoading && (
            <div className="bg-[#0e1626] border border-slate-800 rounded-2xl p-12 flex items-center justify-center gap-2 text-slate-400 text-sm">
              <Loader2 className="w-5 h-5 animate-spin text-cyan-400" /> Computing technical indicators for {symbol}…
            </div>
          )}

          {taData && !taLoading && (
            <>
              {/* 3 Classic TA Summary Meters */}
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3.5">
                {[
                  { title: 'Overall Technical Rating', rating: taData.summary.overall, counts: taData.summary.overallCounts },
                  { title: `Moving Averages ${taData.mode === 'intraday' ? '(+ VWAP)' : ''}`, rating: taData.summary.movingAverages.rating, counts: taData.summary.movingAverages },
                  { title: 'Oscillators (RSI / MACD / ADX / BB)', rating: taData.summary.oscillators.rating, counts: taData.summary.oscillators },
                ].map((m) => (
                  <div key={m.title} className="bg-[#0e1626] border border-slate-800 rounded-2xl p-4 text-center space-y-2">
                    <p className="text-[11px] text-slate-400 uppercase font-semibold">{m.title}</p>
                    <span className={`inline-block px-4 py-1.5 rounded-xl border text-base font-extrabold ${ratingClass(m.rating)}`}>
                      {m.rating}
                    </span>
                    <div className="flex justify-center gap-4 text-[11px] font-mono">
                      <span className="text-emerald-400">Buy: {m.counts.buy}</span>
                      <span className="text-amber-300">Neutral: {m.counts.neutral}</span>
                      <span className="text-rose-400">Sell: {m.counts.sell}</span>
                    </div>
                  </div>
                ))}
              </div>

              {/* Actionable Trade Plan Strip */}
              <div className="bg-[#0e1626] border border-cyan-500/35 rounded-2xl p-4 flex flex-wrap items-center justify-between gap-4">
                <div>
                  <p className="text-xs font-bold text-white flex items-center gap-2">
                    {taData.short} ({taData.timeframe}) · {taData.tradePlan.product}
                    <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${taData.tradePlan.direction === 'LONG' ? 'bg-emerald-500/20 text-emerald-300' : 'bg-rose-500/20 text-rose-300'}`}>
                      {taData.tradePlan.direction === 'LONG' ? <TrendingUp className="w-3 h-3 inline mr-1" /> : <TrendingDown className="w-3 h-3 inline mr-1" />}
                      {taData.tradePlan.direction}
                    </span>
                  </p>
                  <p className="text-xs font-mono text-slate-300 mt-1">
                    Entry <strong className="text-white">{formatINR(taData.tradePlan.entry)}</strong> · T1 <strong className="text-emerald-300">{formatINR(taData.tradePlan.target1)}</strong> · T2 <strong className="text-emerald-400">{formatINR(taData.tradePlan.target2)}</strong> · SL <strong className="text-rose-300">{formatINR(taData.tradePlan.stopLoss)}</strong> · R:R <strong>1:{taData.tradePlan.riskReward}</strong>
                    {taData.vwap && <span className="ml-2 text-cyan-300">· VWAP {formatINR(taData.vwap)}</span>}
                    {taData.openingRange && <span className="ml-2 text-amber-300">· ORB {taData.openingRange.status} ({formatINR(taData.openingRange.low, 0)}–{formatINR(taData.openingRange.high, 0)})</span>}
                  </p>
                </div>
                <button
                  onClick={() => onQuickTrade(taData.symbol, taData.tradePlan.entry, taData.tradePlan.stopLoss, taData.tradePlan.target1)}
                  className="px-4 py-2 rounded-xl bg-cyan-400 hover:bg-cyan-300 text-slate-950 font-bold text-xs cursor-pointer inline-flex items-center gap-1.5"
                >
                  <ArrowRightLeft className="w-3.5 h-3.5" /> Paper Trade Plan
                </button>
              </div>

              {/* MA Table + Oscillators + Pivots & Fibonacci */}
              <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
                <div className="bg-[#0e1626] border border-slate-800 rounded-2xl overflow-hidden">
                  <div className="p-3 border-b border-slate-800 text-xs font-bold text-white">Moving Averages</div>
                  <table className="w-full text-xs font-mono">
                    <tbody className="divide-y divide-slate-800/60">
                      {taData.movingAverages.map((m: any) => (
                        <tr key={m.name}>
                          <td className="px-3 py-2 font-sans text-slate-300">{m.name}</td>
                          <td className="px-2 py-2 text-right text-white">{formatINR(m.value)}</td>
                          <td className={`px-2 py-2 text-right text-[10px] ${toneClass(m.distPct)}`}>{formatPct(m.distPct, 1)}</td>
                          <td className={`px-3 py-2 text-right text-[10px] font-bold ${m.signal === 'BUY' ? 'text-emerald-400' : m.signal === 'SELL' ? 'text-rose-400' : 'text-amber-300'}`}>{m.signal}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                <div className="bg-[#0e1626] border border-slate-800 rounded-2xl overflow-hidden">
                  <div className="p-3 border-b border-slate-800 text-xs font-bold text-white">Oscillators &amp; Momentum</div>
                  <table className="w-full text-xs font-mono">
                    <tbody className="divide-y divide-slate-800/60">
                      {taData.oscillators.map((o: any) => (
                        <tr key={o.name}>
                          <td className="px-3 py-2.5 font-sans text-slate-300">{o.name}</td>
                          <td className="px-2 py-2.5 text-right text-white">{o.value}</td>
                          <td className={`px-3 py-2.5 text-right text-[10px] font-bold ${o.signal === 'BUY' ? 'text-emerald-400' : o.signal === 'SELL' ? 'text-rose-400' : 'text-amber-300'}`}>{o.signal}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  {taData.patterns?.length > 0 && (
                    <div className="p-3 border-t border-slate-800 space-y-1">
                      <p className="text-[10px] uppercase text-slate-400 font-semibold">Recent Candlestick Patterns</p>
                      <div className="flex flex-wrap gap-1.5">
                        {taData.patterns.map((p: any, i: number) => (
                          <span key={i} className={`text-[10px] px-2 py-0.5 rounded border ${p.bias === 'Bullish' ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30' : p.bias === 'Bearish' ? 'bg-rose-500/15 text-rose-300 border-rose-500/30' : 'bg-amber-500/15 text-amber-300 border-amber-500/30'}`}>
                            {p.pattern}
                          </span>
                        ))}
                      </div>
                    </div>
                  )}
                </div>

                <div className="space-y-4">
                  <div className="bg-[#0e1626] border border-slate-800 rounded-2xl p-3.5 space-y-2">
                    <p className="text-xs font-bold text-white">Pivot Points (Classic &amp; Camarilla)</p>
                    <div className="grid grid-cols-5 gap-1 text-center font-mono text-[10px]">
                      {(['S2', 'S1', 'P', 'R1', 'R2'] as const).map((k) => (
                        <div key={k} className="bg-slate-900 rounded-lg p-1.5">
                          <span className={k.startsWith('R') ? 'text-emerald-400' : k.startsWith('S') ? 'text-rose-400' : 'text-sky-300'}>{k}</span>
                          <p className="text-white font-bold mt-0.5">{taData.pivots.classic[k].toFixed(0)}</p>
                        </div>
                      ))}
                    </div>
                    <div className="grid grid-cols-4 gap-1 text-center font-mono text-[10px] pt-1">
                      {(['L4', 'L3', 'H3', 'H4'] as const).map((k) => (
                        <div key={k} className="bg-slate-950/70 border border-slate-800 rounded-lg p-1.5">
                          <span className="text-purple-300">Cam {k}</span>
                          <p className="text-white font-bold mt-0.5">{taData.pivots.camarilla[k].toFixed(0)}</p>
                        </div>
                      ))}
                    </div>
                  </div>

                  <div className="bg-[#0e1626] border border-slate-800 rounded-2xl p-3.5 space-y-1.5">
                    <p className="text-xs font-bold text-white">Fibonacci Retracement Levels</p>
                    {taData.fibonacci.map((f: any) => (
                      <div key={f.label} className="flex justify-between text-[11px] font-mono">
                        <span className="text-slate-400 font-sans">{f.label}</span>
                        <span className={f.ratio === 0.618 ? 'text-amber-300 font-bold' : 'text-slate-200'}>{formatINR(f.price)}</span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </>
          )}
        </div>
      )}
    </div>
  );
};
