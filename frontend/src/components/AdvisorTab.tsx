import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  ArrowRightLeft,
  CandlestickChart,
  CheckCircle2,
  Clock,
  Database,
  ExternalLink,
  HelpCircle,
  Loader2,
  Search,
  Sparkles,
  ThumbsDown,
  ThumbsUp,
} from 'lucide-react';
import { api } from '../api';
import type { AdvisorResponse, BacktraderResponse, UniverseResponse } from '../types';
import { formatINR, formatPct, sentimentBadgeClass, toneClass } from '../utils/format';

interface Props {
  initialSymbol?: string;
  onSelectStockChart: (symbol: string) => void;
  onQuickTrade: (symbol: string, price: number, sl: number, target: number) => void;
}

export const AdvisorTab: React.FC<Props> = ({ initialSymbol = 'ICICIBANK.NS', onSelectStockChart, onQuickTrade }) => {
  const [symbol, setSymbol] = useState(initialSymbol);
  const [searchInput, setSearchInput] = useState('');
  const [suggestions, setSuggestions] = useState<{ symbol: string; short: string; name: string; sector: string; exchange: string }[]>([]);
  const [capital, setCapital] = useState(100000);
  const [riskPct, setRiskPct] = useState(1.5);
  const [advice, setAdvice] = useState<AdvisorResponse | null>(null);
  const [btResult, setBtResult] = useState<BacktraderResponse | null>(null);
  const [btLoading, setBtLoading] = useState(false);
  const [mlPred, setMlPred] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  // Full 2,600+ NSE stocks directory state
  const [uniQuery, setUniQuery] = useState('');
  const [uniSeries, setUniSeries] = useState('EQ');
  const [uniOffset, setUniOffset] = useState(0);
  const [universe, setUniverse] = useState<UniverseResponse | null>(null);
  const [uniLoading, setUniLoading] = useState(false);

  useEffect(() => {
    setSymbol(initialSymbol);
  }, [initialSymbol]);

  const checkStock = (sym = symbol, cap = capital, rPct = riskPct) => {
    setLoading(true);
    setError('');
    setBtResult(null);
    setMlPred(null);
    api
      .adviseStock(sym, cap, rPct)
      .then(setAdvice)
      .catch((e) => setError(e?.response?.data?.detail || e.message || 'Could not analyze stock'))
      .finally(() => setLoading(false));
    setBtLoading(true);
    api
      .backtraderTest(sym, '2y')
      .then(setBtResult)
      .catch(() => setBtResult(null))
      .finally(() => setBtLoading(false));
    api
      .mlPredict(sym)
      .then(setMlPred)
      .catch(() => setMlPred(null));
  };

  useEffect(() => {
    checkStock(symbol, capital, riskPct);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [symbol]);

  useEffect(() => {
    if (!searchInput.trim()) {
      setSuggestions([]);
      return;
    }
    const id = setTimeout(() => {
      api.searchStocks(searchInput).then(setSuggestions).catch(() => setSuggestions([]));
    }, 200);
    return () => clearTimeout(id);
  }, [searchInput]);

  useEffect(() => {
    setUniLoading(true);
    const id = setTimeout(() => {
      api
        .universe({ q: uniQuery, series: uniSeries, limit: 25, offset: uniOffset })
        .then(setUniverse)
        .finally(() => setUniLoading(false));
    }, 220);
    return () => clearTimeout(id);
  }, [uniQuery, uniSeries, uniOffset]);

  const bannerTheme =
    advice?.advice.actionColor === 'bull'
      ? 'from-emerald-950/80 via-[#0e1928] to-[#0e1626] border-emerald-500/45'
      : advice?.advice.actionColor === 'bear'
      ? 'from-rose-950/80 via-[#161222] to-[#0e1626] border-rose-500/45'
      : 'from-amber-950/70 via-[#161822] to-[#0e1626] border-amber-500/45';

  const AnswerIcon =
    advice?.advice.shortAnswer === 'YES'
      ? ThumbsUp
      : advice?.advice.shortAnswer === 'NO'
      ? ThumbsDown
      : Clock;

  return (
    <div className="space-y-5">
      {/* Ask Bar */}
      <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-bold text-white flex items-center gap-2">
              <HelpCircle className="w-4 h-4 text-sky-400" /> Should I Buy This Stock? &amp; When to Buy?
            </h2>
            <p className="text-xs text-slate-400">
              Search any of <strong className="text-sky-300">{universe?.totalUniverse.toLocaleString('en-IN') || '2,650+'} official NSE-listed Indian stocks</strong> (or BSE `.BO`) for an instant verdict, exact Buy/Sell/Stop-Loss &amp; sizing plan.
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-3 items-end">
          <div className="lg:col-span-5 relative">
            <label className="text-[10px] uppercase text-slate-400 font-semibold">Ask Any Indian Stock</label>
            <div className="relative mt-1">
              <Search className="w-4 h-4 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && searchInput.trim()) {
                    setSymbol(searchInput.trim().toUpperCase());
                    setSearchInput('');
                    setSuggestions([]);
                  }
                }}
                placeholder="Type TCS, ZOMATO, SUZLON, TATAMOTORS, IRCTC…"
                className="w-full bg-slate-900 border border-slate-700 rounded-xl pl-9 pr-3 py-2.5 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-sky-500"
              />
              {suggestions.length > 0 && (
                <div className="absolute left-0 right-0 top-full mt-1.5 bg-[#0f172a] border border-slate-700 rounded-xl shadow-2xl z-30 max-h-64 overflow-y-auto">
                  {suggestions.map((s) => (
                    <button
                      key={s.symbol}
                      onClick={() => {
                        setSymbol(s.symbol);
                        setSearchInput('');
                        setSuggestions([]);
                      }}
                      className="w-full text-left px-3 py-2 hover:bg-slate-800 flex items-center justify-between text-xs cursor-pointer"
                    >
                      <div>
                        <span className="font-bold text-white">{s.short}</span>
                        <span className="text-[10px] text-slate-400 ml-2">{s.name}</span>
                      </div>
                      <span className="text-[10px] text-sky-400 shrink-0">{s.exchange}</span>
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>

          <div className="lg:col-span-2">
            <label className="text-[10px] uppercase text-slate-400 font-semibold">My Capital (₹)</label>
            <input
              type="number"
              min="1000"
              step="5000"
              value={capital}
              onChange={(e) => setCapital(Number(e.target.value))}
              className="mt-1 w-full bg-slate-900 border border-slate-700 rounded-xl px-3 py-2.5 text-xs font-mono text-white"
            />
          </div>

          <div className="lg:col-span-3">
            <label className="text-[10px] uppercase text-slate-400 font-semibold">Max Risk per Trade: {riskPct}%</label>
            <input
              type="range"
              min="0.5"
              max="3"
              step="0.5"
              value={riskPct}
              onChange={(e) => setRiskPct(Number(e.target.value))}
              className="mt-3 w-full accent-sky-500"
            />
          </div>

          <button
            onClick={() => checkStock(symbol, capital, riskPct)}
            className="lg:col-span-2 py-2.5 px-4 rounded-xl bg-sky-500 hover:bg-sky-400 text-slate-950 font-bold text-xs cursor-pointer transition"
          >
            Analyze Now
          </button>
        </div>
      </div>

      {loading && (
        <div className="bg-[#0e1626] border border-slate-800 rounded-2xl p-14 flex flex-col items-center gap-3 text-slate-400">
          <Loader2 className="w-7 h-7 animate-spin text-sky-400" />
          <p className="text-sm">Evaluating {symbol} — checking trend, S/R levels, live Indian news &amp; exact entry/SL plan…</p>
        </div>
      )}

      {error && !loading && (
        <div className="bg-rose-500/10 border border-rose-500/35 text-rose-200 rounded-2xl p-4 text-sm">{error}</div>
      )}

      {advice && !loading && (
        <>
          {/* Hero Decision Card */}
          <div className={`bg-gradient-to-br border rounded-2xl p-5 shadow-lg ${bannerTheme}`}>
            <div className="flex flex-col lg:flex-row lg:items-start lg:justify-between gap-4">
              <div className="space-y-2.5 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-xs font-mono px-2 py-0.5 rounded bg-slate-900/90 text-slate-300 border border-slate-700">
                    {advice.short} · {advice.exchange} ({advice.series})
                  </span>
                  {advice.isNifty500 && advice.capCategory && (
                    <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-indigo-500/20 border border-indigo-500/40 text-indigo-200">
                      {advice.indexBucket || 'NIFTY 500'} · {advice.capCategory}
                    </span>
                  )}
                  {advice.isin && <span className="text-[10px] font-mono text-slate-400">ISIN: {advice.isin}</span>}
                  <span className="text-[11px] px-2 py-0.5 rounded-full bg-slate-900/70 border border-slate-700 text-slate-300">
                    {advice.sector}
                  </span>
                  <span className={`text-[11px] px-2 py-0.5 rounded-full border ${sentimentBadgeClass(advice.newsSentiment.label)}`}>
                    News: {advice.newsSentiment.label}
                  </span>
                </div>

                <div>
                  <h3 className="text-lg font-bold text-white">{advice.name}</h3>
                  <div className="flex items-baseline gap-3 mt-1">
                    <span className="text-3xl font-bold font-mono text-white">{formatINR(advice.currentPrice)}</span>
                    <span className={`text-sm font-mono font-semibold ${toneClass(advice.changePct)}`}>
                      {formatPct(advice.changePct)}
                    </span>
                    <span className="text-xs text-slate-400">
                      Regime: <strong className="text-slate-200">{advice.regime.label}</strong>
                    </span>
                  </div>
                </div>

                {/* Big Crystal-Clear Verdict */}
                <div className="flex flex-wrap items-center gap-3 pt-1">
                  <div className={`inline-flex items-center gap-2 px-4 py-2 rounded-xl font-extrabold text-base border ${
                    advice.advice.shortAnswer === 'YES'
                      ? 'bg-emerald-500/20 border-emerald-400/50 text-emerald-300'
                      : advice.advice.shortAnswer === 'NO'
                      ? 'bg-rose-500/20 border-rose-400/50 text-rose-300'
                      : 'bg-amber-500/20 border-amber-400/50 text-amber-300'
                  }`}>
                    <AnswerIcon className="w-5 h-5" />
                    {advice.advice.decision}
                  </div>
                  <div className="text-xs text-slate-300 font-mono">
                    Confidence <strong className="text-white">{advice.ensemble.confidencePct}%</strong> · Alignment <strong className="text-white">{advice.ensemble.agreementPct}%</strong> · Entry Status:{' '}
                    <strong className="text-sky-300">{advice.advice.entryStatus}</strong>
                  </div>
                </div>
              </div>

              <div className="flex flex-col gap-2 shrink-0 lg:w-56">
                <button
                  onClick={() => onQuickTrade(advice.symbol, advice.advice.idealBuy, advice.advice.stopLoss, advice.advice.target1)}
                  className="w-full inline-flex items-center justify-center gap-1.5 py-2.5 px-4 rounded-xl bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-bold text-xs cursor-pointer transition"
                >
                  <ArrowRightLeft className="w-4 h-4" /> Paper Trade Plan
                </button>
                <button
                  onClick={() => onSelectStockChart(advice.symbol)}
                  className="w-full inline-flex items-center justify-center gap-1.5 py-2.5 px-4 rounded-xl bg-slate-900 hover:bg-slate-800 border border-slate-700 text-white font-semibold text-xs cursor-pointer transition"
                >
                  <CandlestickChart className="w-4 h-4" /> Open Full Chart Lab
                </button>
              </div>
            </div>

            {/* Price Targets Strip */}
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 mt-5">
              <div className="bg-slate-950/60 border border-sky-500/35 rounded-xl p-3">
                <p className="text-[10px] uppercase font-semibold text-sky-400">Buy Price / Zone</p>
                <p className="text-xl font-bold font-mono text-white mt-0.5">{formatINR(advice.advice.idealBuy)}</p>
                <p className="text-[10px] font-mono text-slate-400">Zone: {formatINR(advice.advice.buyZoneLow, 0)} – {formatINR(advice.advice.buyZoneHigh, 0)}</p>
              </div>
              <div className="bg-slate-950/60 border border-emerald-500/35 rounded-xl p-3">
                <p className="text-[10px] uppercase font-semibold text-emerald-400">Sell Target 1 / Target 2</p>
                <p className="text-xl font-bold font-mono text-emerald-300 mt-0.5">{formatINR(advice.advice.target1)}</p>
                <p className="text-[10px] font-mono text-emerald-400/80">
                  T2: {formatINR(advice.advice.target2, 0)} · Upside {formatPct(advice.advice.upsideT1Pct, 1)} / {formatPct(advice.advice.upsideT2Pct, 1)}
                </p>
              </div>
              <div className="bg-slate-950/60 border border-rose-500/35 rounded-xl p-3">
                <p className="text-[10px] uppercase font-semibold text-rose-400">Stop-Loss</p>
                <p className="text-xl font-bold font-mono text-rose-300 mt-0.5">{formatINR(advice.advice.stopLoss)}</p>
                <p className="text-[10px] font-mono text-rose-400/80">Risk {formatPct(advice.advice.riskPct, 1)} · R:R 1:{advice.advice.riskReward}</p>
              </div>
              <div className="bg-slate-950/60 border border-slate-700 rounded-xl p-3">
                <p className="text-[10px] uppercase font-semibold text-purple-300">Position Size (For {formatINR(advice.advice.positionSizing.capital, 0)})</p>
                <p className="text-xl font-bold font-mono text-white mt-0.5">{advice.advice.positionSizing.suggestedQty} shares</p>
                <p className="text-[10px] font-mono text-slate-400">
                  Alloc {formatINR(advice.advice.positionSizing.allocatedInr, 0)} · Max Loss {formatINR(advice.advice.positionSizing.maxLossAtSL, 0)}
                </p>
              </div>
            </div>
          </div>

          {/* When to Buy + Pros & Cons */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            <div className="bg-[#0e1626] border border-sky-500/25 rounded-2xl p-4 space-y-2.5">
              <h3 className="text-sm font-semibold text-white flex items-center gap-2">
                <Clock className="w-4 h-4 text-sky-400" /> When to Buy — Timing Playbook
              </h3>
              <p className="text-xs text-slate-200 leading-relaxed bg-sky-500/8 border border-sky-500/20 rounded-xl p-3">
                {advice.advice.whenToBuy}
              </p>
              <div className="space-y-1.5 pt-1">
                {advice.advice.timingConditions.map((c, i) => (
                  <p key={i} className="text-[11px] text-slate-300 flex gap-2 leading-snug">
                    <span className="text-sky-400 font-bold">{i + 1}.</span>
                    <span>{c}</span>
                  </p>
                ))}
              </div>
              <div className="pt-2 border-t border-slate-800 text-[10px] font-mono text-slate-400 flex justify-between">
                <span>Est. Profit T1: <strong className="text-emerald-300">{formatINR(advice.advice.positionSizing.profitAtT1, 0)}</strong></span>
                <span>Buy Charges: <strong className="text-amber-300">{formatINR(advice.advice.positionSizing.estimatedBuyCharges)}</strong></span>
              </div>
            </div>

            <div className="bg-[#0e1626] border border-emerald-500/20 rounded-2xl p-4 space-y-2.5">
              <h3 className="text-sm font-semibold text-emerald-300 flex items-center gap-2">
                <CheckCircle2 className="w-4 h-4" /> Reasons To Buy
              </h3>
              {advice.advice.reasonsFor.length > 0 ? (
                advice.advice.reasonsFor.map((r, i) => (
                  <p key={i} className="text-xs text-slate-300 leading-snug flex gap-2">
                    <span className="text-emerald-400 shrink-0">✓</span>
                    <span>{r}</span>
                  </p>
                ))
              ) : (
                <p className="text-xs text-slate-500">No strong bullish signals currently aligned.</p>
              )}
            </div>

            <div className="bg-[#0e1626] border border-rose-500/20 rounded-2xl p-4 space-y-2.5">
              <h3 className="text-sm font-semibold text-rose-300 flex items-center gap-2">
                <AlertTriangle className="w-4 h-4" /> Risks &amp; Warnings
              </h3>
              {advice.advice.risksAgainst.length > 0 ? (
                advice.advice.risksAgainst.map((r, i) => (
                  <p key={i} className="text-xs text-slate-300 leading-snug flex gap-2">
                    <span className="text-rose-400 shrink-0">!</span>
                    <span>{r}</span>
                  </p>
                ))
              ) : (
                <p className="text-xs text-slate-500">No major red flags detected right now.</p>
              )}
              <div className="pt-2 border-t border-slate-800 text-[10px] font-mono text-slate-400">
                Support: {formatINR(advice.supportResistance.nearestSupport, 0)} · Resistance: {formatINR(advice.supportResistance.nearestResistance, 0)} · 30D MC Expected: <span className={toneClass(advice.monteCarlo.expectedReturnPct)}>{formatPct(advice.monteCarlo.expectedReturnPct)}</span>
              </div>
            </div>
          </div>

          {/* Better Alternatives (if WAIT / NO) */}
          {advice.betterAlternatives.length > 0 && (
            <div className="bg-[#0e1626] border border-emerald-500/25 rounded-2xl p-4">
              <h3 className="text-sm font-semibold text-white flex items-center gap-2 mb-3">
                <Sparkles className="w-4 h-4 text-emerald-400" /> Better-Ranked Alternatives Right Now (from NIFTY 500 Picks)
              </h3>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                {advice.betterAlternatives.map((alt) => (
                  <button
                    key={alt.symbol}
                    onClick={() => setSymbol(alt.symbol)}
                    className="text-left bg-slate-900/70 hover:bg-slate-800 border border-slate-800 hover:border-emerald-500/40 rounded-xl p-3 transition cursor-pointer"
                  >
                    <div className="flex items-center justify-between gap-1">
                      <span className="font-bold text-white text-xs">{alt.short}</span>
                      <span className="text-[10px] text-emerald-300 font-semibold">{alt.decision}</span>
                    </div>
                    <p className="text-[10px] text-slate-400 truncate">
                      {alt.capCategory ? `${alt.capCategory} · ` : ''}{alt.name}
                    </p>
                    <p className="text-[11px] font-mono text-slate-200 mt-1.5">
                      Buy {formatINR(alt.idealBuy, 0)} · T1 {formatINR(alt.target1, 0)} · SL {formatINR(alt.stopLoss, 0)} (1:{alt.riskReward})
                    </p>
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* ML+VIX 20-Day Ensemble Forecast Card (Purged Walk-Forward Validated!) */}
          {mlPred?.available && (
            <div className="bg-gradient-to-br from-[#0d1c2e] to-[#0e1626] border border-sky-500/35 rounded-2xl p-4 space-y-2.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-sm font-bold text-white flex items-center gap-2">
                  <Sparkles className="w-4 h-4 text-sky-400" />
                  ML + India VIX + NIFTY Relative Strength (20-Day Forecast)
                </h3>
                <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-emerald-500/15 border border-emerald-500/35 text-emerald-300">
                  Purged OOS Acc: {mlPred.validation.mlAllAccuracyPct}% vs {mlPred.validation.baselineAccuracyPct}% ref ({mlPred.oosSamples.toLocaleString('en-IN')} trades)
                </span>
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-center font-mono">
                <div className="bg-slate-950/60 border border-slate-800 rounded-xl p-2.5">
                  <p className="text-[10px] text-slate-400 font-sans">P(Up in 20D)</p>
                  <p className={`text-xl font-extrabold mt-0.5 ${mlPred.probUpPct >= 54 ? 'text-emerald-400' : mlPred.probUpPct <= 46 ? 'text-rose-400' : 'text-amber-300'}`}>
                    {mlPred.probUpPct}%
                  </p>
                </div>
                <div className="bg-slate-950/60 border border-slate-800 rounded-xl p-2.5">
                  <p className="text-[10px] text-slate-400 font-sans">ML Signal</p>
                  <p className="text-xs font-bold text-white mt-1.5 font-sans">{mlPred.signal}</p>
                </div>
                <div className="bg-slate-950/60 border border-slate-800 rounded-xl p-2.5">
                  <p className="text-[10px] text-slate-400 font-sans">3-Model Split</p>
                  <p className="text-[11px] text-slate-200 mt-1">
                    LR {mlPred.modelBreakdown.logRegPct}% · RF {mlPred.modelBreakdown.randomForestPct}% · GB {mlPred.modelBreakdown.gradBoostPct}%
                  </p>
                </div>
                <div className="bg-slate-950/60 border border-slate-800 rounded-xl p-2.5">
                  <p className="text-[10px] text-slate-400 font-sans">Avg 20D OOS Net Ret</p>
                  <p className="text-sm font-bold text-emerald-300 mt-1">
                    {formatPct(mlPred.validation.mlAllAvg20dRetPct)} <span className="text-[10px] text-slate-400">(vs {formatPct(mlPred.validation.baselineAvg20dRetPct)})</span>
                  </p>
                </div>
              </div>
              <p className="text-[10px] text-slate-400">
                Top predictive features: {mlPred.topFeatures.map((f: any) => `${f.name} (${f.importancePct}%)`).join(' · ')}
              </p>
            </div>
          )}

          {/* Backtrader Event-Driven Backtest Card */}
          <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-2.5">
              <h3 className="text-sm font-semibold text-white">
                Backtrader Event-Driven Verification ({btResult?.engine || 'Backtrader 1.9.78'})
              </h3>
              <span className="text-[10px] text-slate-400">Simulates ₹1,00,000 over 2Y with Indian delivery STT/charges</span>
            </div>
            {btLoading && <p className="text-xs text-slate-400">Running Backtrader simulation…</p>}
            {!btLoading && btResult?.available && btResult.baseline && btResult.enhanced && (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs font-mono">
                <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-3">
                  <p className="font-sans font-semibold text-slate-300">{btResult.baseline.name}</p>
                  <p className={`text-lg font-bold mt-1 ${toneClass(btResult.baseline.totalReturnPct)}`}>{formatPct(btResult.baseline.totalReturnPct)}</p>
                  <p className="text-[10px] text-slate-400">End {formatINR(btResult.baseline.endingValue, 0)} · Max DD {btResult.baseline.maxDrawdownPct}% · Win {btResult.baseline.winRatePct}%</p>
                </div>
                <div className="bg-emerald-500/8 border border-emerald-500/35 rounded-xl p-3">
                  <p className="font-sans font-semibold text-emerald-300">{btResult.enhanced.name}</p>
                  <p className={`text-lg font-bold mt-1 ${toneClass(btResult.enhanced.totalReturnPct)}`}>{formatPct(btResult.enhanced.totalReturnPct)}</p>
                  <p className="text-[10px] text-slate-300">End {formatINR(btResult.enhanced.endingValue, 0)} · Max DD {btResult.enhanced.maxDrawdownPct}% · Win {btResult.enhanced.winRatePct}%</p>
                </div>
              </div>
            )}
            {!btLoading && btResult && !btResult.available && (
              <p className="text-xs text-slate-400">{btResult.reason}</p>
            )}
          </div>

          {/* Latest Headlines */}
          {advice.newsHeadlines.length > 0 && (
            <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4">
              <h3 className="text-sm font-semibold text-white mb-2.5">Latest Live News Driving {advice.short}</h3>
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-2.5">
                {advice.newsHeadlines.slice(0, 3).map((a) => (
                  <a key={a.id} href={a.link} target="_blank" rel="noreferrer" className="bg-slate-900/70 hover:bg-slate-800 border border-slate-800 rounded-xl p-3 text-xs flex flex-col justify-between gap-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[10px] text-sky-400 truncate">{a.source}</span>
                      <span className={`text-[9px] px-1.5 py-0.5 rounded border ${sentimentBadgeClass(a.sentimentLabel)}`}>{a.sentimentLabel}</span>
                    </div>
                    <p className="font-medium text-slate-100 line-clamp-2">{a.title}</p>
                    <span className="text-[10px] text-slate-500 flex items-center justify-between">{a.publishedAt}<ExternalLink className="w-3 h-3" /></span>
                  </a>
                ))}
              </div>
            </div>
          )}
        </>
      )}

      {/* Full Official NSE Universe Explorer (2,650+ Indian Stocks) */}
      <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl overflow-hidden">
        <div className="p-4 border-b border-slate-800 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-3">
          <div>
            <h3 className="text-sm font-semibold text-white flex items-center gap-2">
              <Database className="w-4 h-4 text-sky-400" />
              All Indian NSE Stocks Directory ({universe?.totalUniverse.toLocaleString('en-IN') || '—'} equities)
            </h3>
            <p className="text-[11px] text-slate-400">
              Source: {universe?.source || 'NSE India EQUITY_L.csv'} · EQ series: {universe?.totalEqSeries.toLocaleString('en-IN') || '—'} · Click any stock to ask Buy/No!
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <input
              value={uniQuery}
              onChange={(e) => {
                setUniQuery(e.target.value);
                setUniOffset(0);
              }}
              placeholder="Filter by ticker, company or ISIN…"
              className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-1.5 text-xs text-white focus:outline-none focus:border-sky-500"
            />
            <select
              value={uniSeries}
              onChange={(e) => {
                setUniSeries(e.target.value);
                setUniOffset(0);
              }}
              className="bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-1.5 text-xs text-white"
            >
              <option value="EQ">Series: EQ</option>
              <option value="BE">Series: BE</option>
              <option value="ALL">All Series</option>
            </select>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="bg-slate-900/70 text-[10px] text-slate-400 uppercase tracking-wider">
              <tr>
                <th className="text-left px-4 py-2.5">Symbol</th>
                <th className="text-left px-3 py-2.5">Company Name</th>
                <th className="text-center px-3 py-2.5">Series</th>
                <th className="text-left px-3 py-2.5">ISIN</th>
                <th className="text-left px-3 py-2.5">Listed</th>
                <th className="text-right px-4 py-2.5">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {uniLoading && !universe && (
                <tr><td colSpan={6} className="text-center py-8 text-slate-400">Loading NSE equity directory…</td></tr>
              )}
              {universe?.stocks.map((st) => (
                <tr key={st.symbol} className="hover:bg-slate-800/35">
                  <td className="px-4 py-2 font-mono font-semibold text-white">
                    {st.short}
                    {st.isLiquidCore && <span className="ml-1.5 text-[9px] px-1.5 py-0.5 rounded bg-sky-500/15 text-sky-300 font-sans">NIFTY</span>}
                  </td>
                  <td className="px-3 py-2 text-slate-200">{st.name}</td>
                  <td className="px-3 py-2 text-center font-mono text-[10px] text-slate-400">{st.series}</td>
                  <td className="px-3 py-2 font-mono text-[10px] text-slate-400">{st.isin || '—'}</td>
                  <td className="px-3 py-2 font-mono text-[10px] text-slate-400">{st.listingDate || '—'}</td>
                  <td className="px-4 py-2 text-right space-x-1.5 whitespace-nowrap">
                    <button
                      onClick={() => {
                        setSymbol(st.symbol);
                        window.scrollTo({ top: 0, behavior: 'smooth' });
                      }}
                      className="px-2.5 py-1 rounded-md bg-sky-500/20 hover:bg-sky-500/35 border border-sky-500/35 text-sky-200 text-[10px] font-semibold cursor-pointer"
                    >
                      Buy / No?
                    </button>
                    <button
                      onClick={() => onSelectStockChart(st.symbol)}
                      className="px-2.5 py-1 rounded-md bg-slate-800 hover:bg-slate-700 text-slate-200 text-[10px] font-semibold cursor-pointer"
                    >
                      Chart
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {universe && (
          <div className="p-3 border-t border-slate-800 flex items-center justify-between text-xs text-slate-400">
            <span>
              Showing {universe.matched ? universe.offset + 1 : 0}–{Math.min(universe.offset + universe.limit, universe.matched)} of {universe.matched.toLocaleString('en-IN')} matched
            </span>
            <div className="flex gap-2">
              <button
                disabled={uniOffset === 0}
                onClick={() => setUniOffset(Math.max(0, uniOffset - 25))}
                className="px-3 py-1 rounded-lg bg-slate-900 border border-slate-700 disabled:opacity-40 cursor-pointer"
              >
                Prev
              </button>
              <button
                disabled={uniOffset + 25 >= universe.matched}
                onClick={() => setUniOffset(uniOffset + 25)}
                className="px-3 py-1 rounded-lg bg-slate-900 border border-slate-700 disabled:opacity-40 cursor-pointer"
              >
                Next
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
