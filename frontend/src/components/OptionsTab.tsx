import React, { useEffect, useState } from 'react';
import {
  Area,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  Activity,
  CheckCircle2,
  Clock,
  Layers,
  Loader2,
  RefreshCw,
  RotateCcw,
  Sparkles,
  Trash2,
  TrendingDown,
  TrendingUp,
  Wallet,
} from 'lucide-react';
import { api } from '../api';
import { formatINR, formatSignedINR, toneClass } from '../utils/format';

const INDEX_LIST = ['NIFTY', 'BANKNIFTY', 'FINNIFTY'];
const EQUITY_LIST = ['RELIANCE', 'TCS', 'HDFCBANK', 'ICICIBANK', 'INFY', 'SBIN', 'CIPLA', 'LT', 'ITC', 'TATAMOTORS', 'SUNPHARMA', 'AXISBANK', 'BAJFINANCE'];

export const OptionsTab: React.FC = () => {
  const [view, setView] = useState<'picks' | 'chain' | 'paper'>('picks');
  const [picks, setPicks] = useState<any>(null);
  const [picksLoading, setPicksLoading] = useState(true);

  const [symbol, setSymbol] = useState('NIFTY');
  const [expiry, setExpiry] = useState<string | undefined>(undefined);
  const [chainData, setChainData] = useState<any>(null);
  const [chainLoading, setChainLoading] = useState(false);
  const [selectedStratIdx, setSelectedStratIdx] = useState(0);
  const [lastAutoAt, setLastAutoAt] = useState<string>('');

  const [foPortfolio, setFoPortfolio] = useState<any>(null);
  const [foCapInput, setFoCapInput] = useState<string>('200000');
  const [paperMsg, setPaperMsg] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);
  const [executing, setExecuting] = useState<string | null>(null);

  // Custom Manual Option Trade & "Is It Good?" Checker
  const [cSym, setCSym] = useState('NIFTY');
  const [cOptType, setCOptType] = useState<'CE' | 'PE'>('CE');
  const [cAction, setCAction] = useState<'BUY' | 'SELL'>('BUY');
  const [cExpiry, setCExpiry] = useState<string>('');
  const [cExpiries, setCExpiries] = useState<string[]>([]);
  const [cStrike, setCStrike] = useState<string>('25500');
  const [cLots, setCLots] = useState<number>(1);
  const [cPrice, setCPrice] = useState<string>('');
  const [cEval, setCEval] = useState<any>(null);
  const [cChecking, setCChecking] = useState(false);

  // Auto-load real live NSE expiry dates whenever user changes underlying symbol
  useEffect(() => {
    const s = cSym.trim().toUpperCase();
    if (s.length < 2) return;
    const id = setTimeout(() => {
      api
        .optionsExpiries(s)
        .then((res) => {
          setCExpiries(res.expiries || []);
          setCExpiry((prev) => (res.expiries?.includes(prev) ? prev : res.expiries?.[0] || ''));
        })
        .catch(() => setCExpiries([]));
    }, 250);
    return () => clearTimeout(id);
  }, [cSym]);

  const handleCheckCustomOption = async () => {
    setCChecking(true);
    setPaperMsg(null);
    try {
      const res = await api.optionsEvaluate({
        symbol: cSym,
        strike: Number(cStrike) || 25500,
        opt_type: cOptType,
        action: cAction,
        lots: Math.max(1, Number(cLots) || 1),
        expiry: cExpiry || undefined,
        entry_price: cPrice ? Number(cPrice) : undefined,
      });
      setCEval(res);
      if (res.expiry) setCExpiry(res.expiry);
      if (!cPrice && res.liveLtp) setCPrice(String(res.liveLtp));
    } catch (e: any) {
      setPaperMsg({ type: 'err', text: e?.response?.data?.detail || e.message || 'Could not evaluate option' });
    } finally {
      setCChecking(false);
    }
  };

  const handleExecuteCustomOption = async (e: React.FormEvent) => {
    e.preventDefault();
    setPaperMsg(null);
    try {
      const leg = {
        symbol: cSym.trim().toUpperCase(),
        strike: Number(cStrike),
        optType: cOptType,
        action: cAction,
        lots: Math.max(1, Number(cLots) || 1),
        entryPrice: Number(cPrice) || 0,
        expiry: cExpiry || cEval?.expiry || undefined,
      };
      const res = await api.optionsTrade([leg], `Custom ${cAction} ${cOptType}`);
      setPaperMsg({ type: 'ok', text: `Added ${res.legsExecuted[0]} (${cExpiry || 'Auto'}) · Charges ${formatINR(res.totalCharges)} · Margin Left ${formatINR(res.cashMargin, 0)}` });
      loadPaper();
    } catch (err: any) {
      setPaperMsg({ type: 'err', text: err?.response?.data?.detail || err.message || 'Order failed' });
    }
  };

  const loadPicks = (refresh = false, silent = false) => {
    if (!silent) setPicksLoading(true);
    api
      .optionsPicks(refresh)
      .then((d) => {
        setPicks(d);
        setLastAutoAt(new Date().toLocaleTimeString('en-IN', { hour12: false }));
      })
      .catch(() => {})
      .finally(() => {
        if (!silent) setPicksLoading(false);
      });
  };

  const loadChain = (sym = symbol, exp?: string, refresh = false, silent = false) => {
    if (!silent) {
      setChainLoading(true);
      setSelectedStratIdx(0);
    }
    api
      .optionsChain(sym, exp, refresh)
      .then((d) => {
        setChainData(d);
        if (!exp) setExpiry(d.chainSummary.expiry);
        setLastAutoAt(new Date().toLocaleTimeString('en-IN', { hour12: false }));
      })
      .catch(() => {})
      .finally(() => {
        if (!silent) setChainLoading(false);
      });
  };

  const loadPaper = (silent = false) => {
    api
      .optionsPortfolio()
      .then((d) => {
        setFoPortfolio(d);
        if (!silent) setLastAutoAt(new Date().toLocaleTimeString('en-IN', { hour12: false }));
        else setLastAutoAt(new Date().toLocaleTimeString('en-IN', { hour12: false }));
      })
      .catch(() => {});
  };

  useEffect(() => {
    loadPicks(false, false);
    loadPaper(true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (view === 'chain' && !chainData) {
      loadChain(symbol, undefined, false, false);
    }
    if (view === 'paper') {
      loadPaper(true);
    }
    // Auto-refresh active Options view silently (pauses when browser tab is hidden)
    const intervalMs = view === 'chain' ? 15000 : view === 'paper' ? 10000 : 45000;
    const id = setInterval(() => {
      if (document.hidden) return;
      if (view === 'picks') loadPicks(false, true);
      else if (view === 'chain') loadChain(symbol, expiry, false, true);
      else if (view === 'paper') loadPaper(true);
    }, intervalMs);
    return () => clearInterval(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [view, symbol, expiry]);

  const executeStrategy = async (strat: any) => {
    setExecuting(strat.id);
    setPaperMsg(null);
    try {
      const res = await api.optionsTrade(strat.legs, `${strat.symbol} ${strat.name}`);
      setPaperMsg({
        type: 'ok',
        text: `Executed ${strat.symbol} ${strat.name}: ${res.legsExecuted.join(' + ')} · Charges ${formatINR(res.totalCharges)} · Margin Left ${formatINR(res.cashMargin, 0)}`,
      });
      loadPaper();
    } catch (e: any) {
      setPaperMsg({ type: 'err', text: e?.response?.data?.detail || e.message || 'Order failed' });
    } finally {
      setExecuting(null);
    }
  };

  const executeSingleLeg = async (row: any, optType: 'CE' | 'PE', action: 'BUY' | 'SELL') => {
    const side = optType === 'CE' ? row.ce : row.pe;
    const leg = {
      symbol: chainData.chainSummary.symbol,
      expiry: chainData.chainSummary.expiry,
      strike: row.strike,
      optType,
      action,
      lots: 1,
      lotSize: chainData.chainSummary.lotSize,
      entryPrice: side.ltp,
    };
    setPaperMsg(null);
    try {
      const res = await api.optionsTrade([leg], `Single ${action} ${optType}`);
      setPaperMsg({ type: 'ok', text: `${res.legsExecuted[0]} · Charges ${formatINR(res.totalCharges)}` });
      loadPaper();
    } catch (e: any) {
      setPaperMsg({ type: 'err', text: e?.response?.data?.detail || 'Order failed' });
    }
  };

  const renderPickCard = (p: any) => {
    const stanceCls =
      p.stance === 'BULLISH'
        ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/35'
        : p.stance === 'BEARISH'
        ? 'bg-rose-500/15 text-rose-300 border-rose-500/35'
        : 'bg-sky-500/15 text-sky-300 border-sky-500/35';

    return (
      <div key={p.id} className="bg-[#0e1626] border border-slate-800/90 hover:border-purple-500/45 rounded-2xl p-4 flex flex-col justify-between gap-3 transition">
        <div className="space-y-2.5">
          <div className="flex items-start justify-between gap-2">
            <div>
              <div className="flex items-center gap-2 flex-wrap">
                <h4 className="text-base font-bold text-white">{p.symbol}</h4>
                <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full border ${stanceCls}`}>
                  {p.stance}
                </span>
                <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-purple-500/15 text-purple-300">
                  {p.creditOrDebit}
                </span>
              </div>
              <p className="text-xs font-semibold text-purple-200 mt-0.5">{p.name}</p>
              <p className="text-[10px] text-slate-400 font-mono">
                Spot {formatINR(p.spotPrice, 0)} · Exp {p.expiry} ({p.dte}d) · Lot {p.lotSize} · PCR {p.pcrOi}
              </p>
            </div>
            <div className="text-right shrink-0">
              <p className="text-[10px] text-slate-400">POP</p>
              <p className="text-lg font-extrabold font-mono text-emerald-400">{p.popPct}%</p>
              <p className="text-[10px] text-slate-400 font-mono">IV {p.atmIv}%</p>
            </div>
          </div>

          {/* Legs */}
          <div className="flex flex-wrap gap-1.5">
            {p.legs.map((l: any, i: number) => (
              <span key={i} className={`text-[10px] font-mono px-2 py-0.5 rounded-md font-semibold ${
                l.action === 'BUY' ? 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/30' : 'bg-rose-500/15 text-rose-300 border border-rose-500/30'
              }`}>
                {l.action} {l.strike}{l.optType} @ ₹{l.entryPrice}
              </span>
            ))}
          </div>

          {/* Entry / Target / SL */}
          <div className="grid grid-cols-3 gap-2 text-center bg-slate-950/60 border border-slate-800 rounded-xl p-2 text-[10px] font-mono">
            <div>
              <span className="text-sky-400 font-sans">Entry Prem</span>
              <p className="text-white font-bold text-xs mt-0.5">₹{p.entryPremium}</p>
            </div>
            <div className="border-x border-slate-800">
              <span className="text-emerald-400 font-sans">Target Exit</span>
              <p className="text-emerald-300 font-bold text-xs mt-0.5">₹{p.targetPremium}</p>
            </div>
            <div>
              <span className="text-rose-400 font-sans">Stop-Loss</span>
              <p className="text-rose-300 font-bold text-xs mt-0.5">₹{p.stopLossPremium}</p>
            </div>
          </div>

          <div className="flex justify-between text-[10px] font-mono text-slate-300 px-0.5">
            <span>Max Profit: <strong className="text-emerald-400">{formatINR(p.maxProfitInr, 0)}</strong></span>
            <span>Max Loss: <strong className="text-rose-400">{formatINR(p.maxLossInr, 0)}</strong></span>
            <span>EV: <strong className={toneClass(p.expectedValueInr)}>{formatSignedINR(p.expectedValueInr, 0)}</strong></span>
          </div>

          <div className="space-y-1.5 text-[11px] bg-slate-900/60 border border-slate-800/80 rounded-xl p-2.5">
            <p className="text-slate-300 leading-snug"><strong className="text-emerald-300">When to Buy:</strong> {p.whenToBuy}</p>
            <p className="text-slate-300 leading-snug"><strong className="text-rose-300">When to Sell:</strong> {p.whenToSell}</p>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-2 pt-2 border-t border-slate-800">
          <button
            onClick={() => executeStrategy(p)}
            disabled={executing === p.id}
            className="py-2 rounded-lg bg-purple-500 hover:bg-purple-400 text-slate-950 font-bold text-[11px] cursor-pointer transition"
          >
            {executing === p.id ? 'Executing…' : 'Paper Trade Strategy'}
          </button>
          <button
            onClick={() => {
              setSymbol(p.symbol);
              setView('chain');
              loadChain(p.symbol, p.expiry);
            }}
            className="py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 font-semibold text-[11px] cursor-pointer transition"
          >
            Chain &amp; Payoff
          </button>
        </div>
      </div>
    );
  };

  const activeStrat = chainData?.strategies?.[selectedStratIdx];

  return (
    <div className="space-y-4">
      {/* Separate Options Header */}
      <div className="bg-gradient-to-br from-[#1b1230] via-[#121426] to-[#0c1423] border border-purple-500/35 rounded-2xl p-4 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-3">
        <div>
          <h2 className="text-lg font-extrabold text-white flex items-center gap-2">
            <Layers className="w-5 h-5 text-purple-400" />
            Options Trading Desk (NSE F&amp;O — Separate from Equity)
          </h2>
          <p className="text-xs text-slate-300 mt-0.5">
            Live <strong>NSE Option Chain v3</strong> · Exact <strong>Black-Scholes-Merton + SciPy</strong> Greeks &amp; IV · Risk-Neutral <strong>POP % / EV</strong> · Separate <strong>₹2,00,000</strong> F&amp;O Paper Account
          </p>
        </div>
        <div className="flex flex-wrap gap-1.5 bg-slate-950/60 p-1 rounded-xl border border-slate-800">
          {[
            { id: 'picks', label: 'Top Picks (Index & Equity)', icon: Sparkles },
            { id: 'chain', label: 'Live Chain & Payoff', icon: Activity },
            { id: 'paper', label: `F&O Paper (${foPortfolio?.account?.openCount ?? 0})`, icon: Wallet },
          ].map((b) => {
            const Icon = b.icon;
            return (
              <button
                key={b.id}
                onClick={() => setView(b.id as any)}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-bold cursor-pointer transition ${
                  view === b.id ? 'bg-purple-500 text-slate-950' : 'text-slate-300 hover:text-white'
                }`}
              >
                <Icon className="w-3.5 h-3.5" /> {b.label}
              </button>
            );
          })}
        </div>
      </div>

      {paperMsg && (
        <div className={`rounded-xl border p-3 text-xs flex items-center gap-2 ${
          paperMsg.type === 'ok' ? 'bg-emerald-500/12 border-emerald-500/40 text-emerald-200' : 'bg-rose-500/12 border-rose-500/40 text-rose-200'
        }`}>
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{paperMsg.text}</span>
        </div>
      )}

      {/* VIEW 1: TOP PICKS (INDEX & EQUITY SEPARATELY) */}
      {view === 'picks' && (
        <div className="space-y-5">
          {picksLoading ? (
            <div className="bg-[#0e1626] border border-slate-800 rounded-2xl p-14 flex flex-col items-center gap-3 text-slate-400">
              <Loader2 className="w-7 h-7 animate-spin text-purple-400" />
              <p className="text-sm text-white">Scanning live NSE Option Chains (Indices + Equity F&amp;O) with BSM Greeks &amp; POP %…</p>
            </div>
          ) : picks ? (
            <>
              <div className="flex items-center justify-between px-1">
                <h3 className="text-sm font-bold text-purple-300 flex items-center gap-2">
                  <TrendingUp className="w-4 h-4" /> Top Index Option Picks (NIFTY · BANKNIFTY · FINNIFTY)
                </h3>
                <div className="flex items-center gap-2">
                  {lastAutoAt && <span className="text-[10px] font-mono text-emerald-300/85">Auto 45s · {lastAutoAt}</span>}
                  <button onClick={() => loadPicks(true, false)} className="inline-flex items-center gap-1 text-xs text-slate-400 hover:text-white cursor-pointer">
                    <RefreshCw className={`w-3.5 h-3.5 ${picksLoading ? 'animate-spin' : ''}`} /> Refresh
                  </button>
                </div>
              </div>
              <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
                {picks.indexPicks.map(renderPickCard)}
              </div>

              <h3 className="text-sm font-bold text-sky-300 flex items-center gap-2 pt-2 px-1">
                <TrendingDown className="w-4 h-4" /> Top Equity Stock Option Picks (RELIANCE · TCS · HDFCBANK · ICICIBANK · INFY · SBIN)
              </h3>
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                {picks.equityPicks.map(renderPickCard)}
              </div>
            </>
          ) : null}
        </div>
      )}

      {/* VIEW 2: LIVE OPTION CHAIN, GREEKS, OI WALLS & PAYOFF */}
      {view === 'chain' && (
        <div className="space-y-4">
          {/* Picker Bar */}
          <div className="bg-[#0e1626] border border-slate-800 rounded-2xl p-3.5 flex flex-wrap items-center gap-2.5">
            <select
              value={symbol}
              onChange={(e) => {
                setSymbol(e.target.value);
                setExpiry(undefined);
                loadChain(e.target.value, undefined, false, false);
              }}
              className="bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-xs font-bold text-white"
            >
              <optgroup label="NSE Indices">
                {INDEX_LIST.map((s) => <option key={s} value={s}>{s}</option>)}
              </optgroup>
              <optgroup label="Equity F&O">
                {EQUITY_LIST.map((s) => <option key={s} value={s}>{s}</option>)}
              </optgroup>
            </select>

            {chainData?.chainSummary?.expiries && (
              <select
                value={expiry || ''}
                onChange={(e) => {
                  setExpiry(e.target.value);
                  loadChain(symbol, e.target.value, false, false);
                }}
                className="bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-xs font-mono text-white"
              >
                {chainData.chainSummary.expiries.map((ex: string) => <option key={ex} value={ex}>{ex}</option>)}
              </select>
            )}

            <button
              onClick={() => loadChain(symbol, expiry, true, false)}
              className="inline-flex items-center gap-1 px-3 py-2 rounded-xl bg-purple-500 text-slate-950 font-bold text-xs cursor-pointer"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${chainLoading ? 'animate-spin' : ''}`} /> Refresh Chain
            </button>

            <span className="text-[10px] font-mono text-emerald-300/85">
              Auto 15s{lastAutoAt ? ` · ${lastAutoAt}` : ''}
            </span>

            {chainData && (
              <span className="ml-auto text-[10px] text-slate-400">
                {chainData.chainSummary.source} · Updated {chainData.chainSummary.updatedAt}
              </span>
            )}
          </div>

          {chainLoading && (
            <div className="bg-[#0e1626] border border-slate-800 rounded-2xl p-14 flex items-center justify-center gap-2 text-slate-400 text-sm">
              <Loader2 className="w-5 h-5 animate-spin text-purple-400" /> Loading live NSE option chain &amp; computing BSM Greeks…
            </div>
          )}

          {chainData && !chainLoading && (
            <>
              {/* Key Option Chain Metrics */}
              <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2.5 text-center">
                {[
                  { label: 'Spot Price', val: formatINR(chainData.chainSummary.spotPrice, 1), sub: `${chainData.bias} (${chainData.directionalScore >= 0 ? '+' : ''}${chainData.directionalScore})` },
                  { label: 'PCR (OI)', val: chainData.chainSummary.pcrOi, sub: chainData.chainSummary.pcrOi >= 1.15 ? 'Bullish Support' : chainData.chainSummary.pcrOi <= 0.78 ? 'Bearish Supply' : 'Balanced' },
                  { label: 'Max Pain', val: formatINR(chainData.chainSummary.maxPain, 0), sub: 'Expiry magnet' },
                  { label: 'Put / Call Wall', val: `${chainData.chainSummary.putWall} / ${chainData.chainSummary.callWall}`, sub: 'Support / Res OI' },
                  { label: 'ATM IV / VRP', val: `${chainData.chainSummary.atmIv}%`, sub: `VRP ${chainData.chainSummary.vrp >= 0 ? '+' : ''}${chainData.chainSummary.vrp}%` },
                  { label: 'Expected Move', val: `±${chainData.chainSummary.expectedMovePct}%`, sub: `Straddle ₹${chainData.chainSummary.atmStraddle}` },
                ].map((m) => (
                  <div key={m.label} className="bg-[#0e1626] border border-slate-800 rounded-xl p-3">
                    <p className="text-[10px] text-slate-400 uppercase">{m.label}</p>
                    <p className="text-sm font-bold font-mono text-white mt-0.5">{m.val}</p>
                    <p className="text-[10px] text-purple-300 mt-0.5 truncate">{m.sub}</p>
                  </div>
                ))}
              </div>

              {/* Strategy Payoff + OI Chart + IV Skew */}
              <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
                <div className="bg-[#0e1626] border border-slate-800 rounded-2xl p-4 space-y-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-sm font-semibold text-white">Strategy Payoff Diagram</h3>
                    <select
                      value={selectedStratIdx}
                      onChange={(e) => setSelectedStratIdx(Number(e.target.value))}
                      className="bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-1 text-xs text-white"
                    >
                      {chainData.strategies.map((s: any, idx: number) => (
                        <option key={s.id} value={idx}>#{idx + 1} {s.name} (POP {s.popPct}%)</option>
                      ))}
                    </select>
                  </div>
                  {activeStrat && (
                    <>
                      <div className="h-[225px]">
                        <ResponsiveContainer width="100%" height="100%">
                          <ComposedChart data={activeStrat.payoff}>
                            <CartesianGrid stroke="#172236" strokeDasharray="3 3" />
                            <XAxis dataKey="spot" tick={{ fill: '#94a3b8', fontSize: 10 }} />
                            <YAxis tick={{ fill: '#94a3b8', fontSize: 10 }} tickFormatter={(v) => `₹${(v / 1000).toFixed(0)}k`} width={48} />
                            <Tooltip contentStyle={{ backgroundColor: '#0b1220', borderColor: '#1e293b', borderRadius: 10, fontSize: 11 }} formatter={(v: unknown, n: unknown) => [formatSignedINR(Number(v), 0), String(n)]} />
                            <ReferenceLine y={0} stroke="#64748b" strokeDasharray="4 4" />
                            <ReferenceLine x={chainData.chainSummary.spotPrice} stroke="#a855f7" strokeDasharray="3 3" />
                            <Area type="monotone" dataKey="expiryPnl" name="Expiry P&L" stroke="#10b981" fill="#10b981" fillOpacity={0.14} strokeWidth={2} />
                            <Line type="monotone" dataKey="todayPnl" name="T+0 BSM P&L" stroke="#38bdf8" strokeWidth={1.8} strokeDasharray="4 2" dot={false} />
                          </ComposedChart>
                        </ResponsiveContainer>
                      </div>
                      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] bg-slate-900/70 rounded-xl p-2.5">
                        <span className="font-mono text-slate-300">
                          Net Δ <strong>{activeStrat.netGreeks.delta}</strong> · Θ/d <strong className={toneClass(activeStrat.netGreeks.thetaPerDayInr)}>{formatSignedINR(activeStrat.netGreeks.thetaPerDayInr, 0)}</strong> · ν <strong>₹{activeStrat.netGreeks.vegaInr}</strong>
                        </span>
                        <button
                          onClick={() => executeStrategy(activeStrat)}
                          className="px-3 py-1 rounded-lg bg-purple-500 text-slate-950 font-bold text-[11px] cursor-pointer"
                        >
                          Paper Trade {activeStrat.name}
                        </button>
                      </div>
                    </>
                  )}
                </div>

                <div className="grid grid-rows-2 gap-4">
                  <div className="bg-[#0e1626] border border-slate-800 rounded-2xl p-3.5">
                    <h3 className="text-xs font-semibold text-white mb-1.5">Call OI vs Put OI Walls</h3>
                    <div className="h-[115px]">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={chainData.chain}>
                          <XAxis dataKey="strike" tick={{ fill: '#94a3b8', fontSize: 9 }} />
                          <YAxis hide />
                          <Tooltip contentStyle={{ backgroundColor: '#0b1220', borderColor: '#1e293b', fontSize: 10 }} />
                          <Bar dataKey="pe.oi" name="Put OI (Support)" fill="#10b981" />
                          <Bar dataKey="ce.oi" name="Call OI (Resistance)" fill="#ef4444" />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  </div>
                  <div className="bg-[#0e1626] border border-slate-800 rounded-2xl p-3.5">
                    <h3 className="text-xs font-semibold text-white mb-1.5">Implied Volatility Smile (CE vs PE IV %)</h3>
                    <div className="h-[115px]">
                      <ResponsiveContainer width="100%" height="100%">
                        <LineChart data={chainData.chain}>
                          <XAxis dataKey="strike" tick={{ fill: '#94a3b8', fontSize: 9 }} />
                          <YAxis domain={['auto', 'auto']} tick={{ fill: '#94a3b8', fontSize: 9 }} width={30} />
                          <Tooltip contentStyle={{ backgroundColor: '#0b1220', borderColor: '#1e293b', fontSize: 10 }} />
                          <Legend wrapperStyle={{ fontSize: 9 }} />
                          <Line type="monotone" dataKey="ce.iv" name="Call IV%" stroke="#ef4444" strokeWidth={1.8} dot={false} />
                          <Line type="monotone" dataKey="pe.iv" name="Put IV%" stroke="#10b981" strokeWidth={1.8} dot={false} />
                        </LineChart>
                      </ResponsiveContainer>
                    </div>
                  </div>
                </div>
              </div>

              {/* OpenAlgo-style Dealer Gamma Exposure (GEX) & Put-Call Parity Synthetic Future */}
              {(() => {
                const cs = chainData.chainSummary as any;
                const netGex = Number(cs.totalNetGex ?? 0);
                const isPosGamma = netGex >= 0;
                const flip = cs.zeroGammaFlip as number | null | undefined;
                const synFut = Number(cs.syntheticFuture ?? cs.spotPrice);
                const synBasis = Number(cs.syntheticBasis ?? 0);
                const synBasisPct = Number(cs.syntheticBasisPct ?? 0);
                return (
                  <div className="bg-[#0e1626] border border-slate-800 rounded-2xl p-4 space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <h3 className="text-sm font-semibold text-white flex items-center gap-2">
                          Dealer Gamma Exposure (GEX) &amp; Synthetic Future
                          <span
                            className={`text-[10px] px-2 py-0.5 rounded-full border font-bold ${
                              isPosGamma
                                ? 'bg-emerald-500/15 border-emerald-500/40 text-emerald-300'
                                : 'bg-rose-500/15 border-rose-500/40 text-rose-300'
                            }`}
                          >
                            {cs.gammaRegime || (isPosGamma ? 'POSITIVE GAMMA' : 'NEGATIVE GAMMA')}
                          </span>
                          {!cs.isLiveNse && (
                            <span className="text-[9px] px-2 py-0.5 rounded-full border border-amber-500/35 bg-amber-500/10 text-amber-200 font-semibold">
                              BSM Model Fallback
                            </span>
                          )}
                        </h3>
                        <p className="text-[11px] text-slate-400 mt-0.5">
                          {cs.gammaImplication || 'Positive GEX dampens moves near walls; negative GEX accelerates breakouts.'}
                        </p>
                      </div>
                      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-center font-mono text-[10px]">
                        <div className="bg-slate-950/70 border border-slate-800 rounded-xl px-2.5 py-1.5">
                          <span className="text-slate-400 uppercase font-sans text-[9px]">Net GEX</span>
                          <p className={`font-bold text-xs ${isPosGamma ? 'text-emerald-300' : 'text-rose-300'}`}>
                            {netGex >= 0 ? '+' : ''}₹{netGex.toFixed(1)}Cr
                          </p>
                        </div>
                        <div className="bg-slate-950/70 border border-slate-800 rounded-xl px-2.5 py-1.5">
                          <span className="text-slate-400 uppercase font-sans text-[9px]">Zero-Gamma Flip</span>
                          <p className="font-bold text-xs text-amber-300">{flip ? formatINR(flip, 0) : '—'}</p>
                        </div>
                        <div className="bg-slate-950/70 border border-slate-800 rounded-xl px-2.5 py-1.5">
                          <span className="text-slate-400 uppercase font-sans text-[9px]">Synthetic Future</span>
                          <p className="font-bold text-xs text-sky-300">{formatINR(synFut, 1)}</p>
                        </div>
                        <div className="bg-slate-950/70 border border-slate-800 rounded-xl px-2.5 py-1.5">
                          <span className="text-slate-400 uppercase font-sans text-[9px]">Parity Basis</span>
                          <p className={`font-bold text-xs ${toneClass(synBasis)}`}>
                            {synBasis >= 0 ? '+' : ''}{synBasis.toFixed(1)} ({synBasisPct >= 0 ? '+' : ''}{synBasisPct.toFixed(2)}%)
                          </p>
                        </div>
                      </div>
                    </div>

                    <div className="h-[165px]">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={chainData.chain}>
                          <CartesianGrid stroke="#172236" strokeDasharray="3 3" />
                          <XAxis dataKey="strike" tick={{ fill: '#94a3b8', fontSize: 9 }} />
                          <YAxis tick={{ fill: '#94a3b8', fontSize: 9 }} width={40} tickFormatter={(v) => `${Number(v).toFixed(0)}`} />
                          <Tooltip
                            contentStyle={{ backgroundColor: '#0b1220', borderColor: '#1e293b', borderRadius: 10, fontSize: 11 }}
                            formatter={(v: unknown) => [`₹${Number(v).toFixed(2)} Cr`, 'Net GEX']}
                          />
                          <ReferenceLine y={0} stroke="#64748b" />
                          <Bar dataKey="gex" name="Net GEX (₹ Cr)" radius={[3, 3, 0, 0]}>
                            {chainData.chain.map((row: any) => (
                              <Cell key={row.strike} fill={Number(row.gex || 0) >= 0 ? '#10b981' : '#f43f5e'} />
                            ))}
                          </Bar>
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  </div>
                );
              })()}

              {/* Full Live Option Chain Table with 1-Click Buy/Sell */}
              <div className="bg-[#0e1626] border border-slate-800 rounded-2xl overflow-hidden">
                <div className="p-3.5 border-b border-slate-800 text-xs font-semibold text-white flex justify-between">
                  <span>Live Option Chain — {chainData.chainSummary.symbol} ({chainData.chainSummary.expiry})</span>
                  <span className="text-[10px] text-slate-400">Click B / S to paper trade 1 lot</span>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-[11px] font-mono">
                    <thead className="bg-slate-900/80 text-[10px] text-slate-400 uppercase">
                      <tr>
                        <th className="px-2 py-2 text-right">OI</th>
                        <th className="px-2 py-2 text-right">IV%</th>
                        <th className="px-2 py-2 text-right">Δ</th>
                        <th className="px-2 py-2 text-right text-emerald-400">CE LTP</th>
                        <th className="px-2 py-2 text-center">CE</th>
                        <th className="px-3 py-2 text-center bg-slate-950 text-white">STRIKE</th>
                        <th className="px-2 py-2 text-center">PE</th>
                        <th className="px-2 py-2 text-left text-rose-400">PE LTP</th>
                        <th className="px-2 py-2 text-left">Δ</th>
                        <th className="px-2 py-2 text-left">IV%</th>
                        <th className="px-2 py-2 text-left">OI</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/60">
                      {chainData.chain.map((r: any) => {
                        const isAtm = r.strike === chainData.chainSummary.atmStrike;
                        return (
                          <tr key={r.strike} className={isAtm ? 'bg-purple-500/12' : 'hover:bg-slate-800/30'}>
                            <td className="px-2 py-1.5 text-right text-slate-400">{(r.ce.oi / 1000).toFixed(0)}k</td>
                            <td className="px-2 py-1.5 text-right text-slate-300">{r.ce.iv}</td>
                            <td className="px-2 py-1.5 text-right text-slate-400">{r.ce.delta}</td>
                            <td className="px-2 py-1.5 text-right font-bold text-emerald-300">₹{r.ce.ltp}</td>
                            <td className="px-1.5 py-1.5 text-center whitespace-nowrap">
                              <button onClick={() => executeSingleLeg(r, 'CE', 'BUY')} className="px-1.5 py-0.5 mr-1 rounded bg-emerald-500/20 text-emerald-300 text-[9px] font-bold cursor-pointer">B</button>
                              <button onClick={() => executeSingleLeg(r, 'CE', 'SELL')} className="px-1.5 py-0.5 rounded bg-rose-500/20 text-rose-300 text-[9px] font-bold cursor-pointer">S</button>
                            </td>
                            <td className="px-3 py-1.5 text-center bg-slate-950/70 font-bold text-white">{r.strike}</td>
                            <td className="px-1.5 py-1.5 text-center whitespace-nowrap">
                              <button onClick={() => executeSingleLeg(r, 'PE', 'BUY')} className="px-1.5 py-0.5 mr-1 rounded bg-emerald-500/20 text-emerald-300 text-[9px] font-bold cursor-pointer">B</button>
                              <button onClick={() => executeSingleLeg(r, 'PE', 'SELL')} className="px-1.5 py-0.5 rounded bg-rose-500/20 text-rose-300 text-[9px] font-bold cursor-pointer">S</button>
                            </td>
                            <td className="px-2 py-1.5 text-left font-bold text-rose-300">₹{r.pe.ltp}</td>
                            <td className="px-2 py-1.5 text-left text-slate-400">{r.pe.delta}</td>
                            <td className="px-2 py-1.5 text-left text-slate-300">{r.pe.iv}</td>
                            <td className="px-2 py-1.5 text-left text-slate-400">{(r.pe.oi / 1000).toFixed(0)}k</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          )}
        </div>
      )}

      {/* VIEW 3: SEPARATE F&O PAPER PORTFOLIO */}
      {view === 'paper' && foPortfolio && (
        <div className="space-y-4">
          {/* Custom Manual Option Ticket + "Is This Pick Good?" Checker */}
          <form onSubmit={handleExecuteCustomOption} className="bg-[#0e1626] border border-purple-500/35 rounded-2xl p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-sm font-bold text-white">Add Your Own Option Trade &amp; Check If It's Good</h3>
                <p className="text-[11px] text-slate-400">Leave premium blank to auto-fill live NSE LTP. Evaluates Delta, Theta, IV, PCR &amp; POP% before you buy!</p>
              </div>
              <button
                type="button"
                onClick={handleCheckCustomOption}
                disabled={cChecking}
                className="px-3.5 py-1.5 rounded-xl bg-sky-500/20 hover:bg-sky-500/30 border border-sky-500/40 text-sky-200 font-bold text-xs cursor-pointer"
              >
                {cChecking ? 'Checking…' : 'Is This Option Good?'}
              </button>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 items-end">
              <div>
                <label className="text-[10px] text-slate-400 uppercase font-semibold">Underlying</label>
                <input
                  value={cSym}
                  onChange={(e) => {
                    setCSym(e.target.value.toUpperCase());
                    setCPrice('');
                    setCEval(null);
                  }}
                  list="fo-underlyings"
                  className="mt-1 w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-xs font-mono text-white"
                />
                <datalist id="fo-underlyings">
                  {[...INDEX_LIST, ...EQUITY_LIST].map((s) => <option key={s} value={s} />)}
                </datalist>
              </div>
              <div>
                <label className="text-[10px] text-purple-300 uppercase font-semibold">Expiry Date (NSE)</label>
                {cExpiries.length > 0 ? (
                  <select
                    value={cExpiry}
                    onChange={(e) => {
                      setCExpiry(e.target.value);
                      setCPrice('');
                      setCEval(null);
                    }}
                    className="mt-1 w-full bg-slate-900 border border-purple-500/50 rounded-lg px-3 py-2 text-xs font-mono text-white"
                  >
                    {cExpiries.map((ex) => (
                      <option key={ex} value={ex}>{ex}</option>
                    ))}
                  </select>
                ) : (
                  <input
                    value={cExpiry}
                    onChange={(e) => setCExpiry(e.target.value)}
                    placeholder="e.g. 29-Dec-2026"
                    className="mt-1 w-full bg-slate-900 border border-purple-500/50 rounded-lg px-3 py-2 text-xs font-mono text-white"
                  />
                )}
              </div>
              <div>
                <label className="text-[10px] text-slate-400 uppercase font-semibold">Side (Buy / Sell)</label>
                <select value={cAction} onChange={(e) => setCAction(e.target.value as 'BUY' | 'SELL')} className="mt-1 w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-xs font-bold text-white">
                  <option value="BUY">BUY</option>
                  <option value="SELL">SELL</option>
                </select>
              </div>
              <div>
                <label className="text-[10px] text-slate-400 uppercase font-semibold">Option Type</label>
                <select value={cOptType} onChange={(e) => setCOptType(e.target.value as 'CE' | 'PE')} className="mt-1 w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-xs font-bold text-white">
                  <option value="CE">CE (Call)</option>
                  <option value="PE">PE (Put)</option>
                </select>
              </div>
              <div>
                <label className="text-[10px] text-slate-400 uppercase font-semibold">Strike Price (₹)</label>
                <input type="number" value={cStrike} onChange={(e) => setCStrike(e.target.value)} className="mt-1 w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-xs font-mono text-white" />
              </div>
              <div>
                <label className="text-[10px] text-slate-400 uppercase font-semibold">Lots</label>
                <input type="number" min="1" value={cLots} onChange={(e) => setCLots(Number(e.target.value))} className="mt-1 w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-xs font-mono text-white" />
              </div>
              <div>
                <label className="text-[10px] text-slate-400 uppercase font-semibold">Premium ₹ (blank = LTP)</label>
                <input type="number" step="0.05" placeholder="Auto Live LTP" value={cPrice} onChange={(e) => setCPrice(e.target.value)} className="mt-1 w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-xs font-mono text-white" />
              </div>
              <button type="submit" className="py-2.5 rounded-lg bg-purple-500 hover:bg-purple-400 text-slate-950 font-bold text-xs cursor-pointer transition">
                Add F&amp;O Paper Trade
              </button>
            </div>

            {cEval && (
              <div className={`rounded-xl border p-3 text-xs space-y-2 ${
                cEval.color === 'bull' ? 'bg-emerald-500/10 border-emerald-500/40' : cEval.color === 'bear' ? 'bg-rose-500/10 border-rose-500/40' : 'bg-amber-500/10 border-amber-500/40'
              }`}>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-extrabold text-sm text-white">
                    {cEval.verdict} — {cEval.leg.action} {cEval.leg.symbol} {cEval.leg.strike}{cEval.leg.optType}
                  </span>
                  <span className="font-mono text-[11px] text-slate-200">
                    LTP ₹{cEval.liveLtp} · POP <strong>{cEval.popPct}%</strong> · Δ {cEval.greeks.delta} · Θ/d {formatSignedINR(cEval.greeks.thetaPerDayInr, 0)} · Tgt ₹{cEval.suggestedTarget} · SL ₹{cEval.suggestedStopLoss}
                  </span>
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-2 text-[11px]">
                  <div className="space-y-0.5 text-emerald-200">
                    {cEval.reasons.map((r: string, i: number) => <p key={i}>✓ {r}</p>)}
                  </div>
                  <div className="space-y-0.5 text-rose-200">
                    {cEval.warnings.map((w: string, i: number) => <p key={i}>! {w}</p>)}
                  </div>
                </div>
              </div>
            )}
          </form>

          <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
            <div className="bg-[#0e1626] border border-slate-800 rounded-2xl p-4">
              <p className="text-[11px] text-slate-400">F&amp;O Margin Available</p>
              <p className="text-xl font-bold font-mono text-white mt-1">{formatINR(foPortfolio.account.cashMargin, 0)}</p>
            </div>
            <div className="bg-[#0e1626] border border-slate-800 rounded-2xl p-4">
              <p className="text-[11px] text-slate-400">Net F&amp;O P&amp;L</p>
              <p className={`text-xl font-bold font-mono mt-1 ${toneClass(foPortfolio.account.netPnl)}`}>{formatSignedINR(foPortfolio.account.netPnl, 0)}</p>
            </div>
            <div className="bg-[#0e1626] border border-slate-800 rounded-2xl p-4">
              <p className="text-[11px] text-slate-400">Net Portfolio Δ</p>
              <p className="text-xl font-bold font-mono text-sky-300 mt-1">{foPortfolio.portfolioGreeks.netDelta}</p>
            </div>
            <div className="bg-[#0e1626] border border-slate-800 rounded-2xl p-4">
              <p className="text-[11px] text-slate-400">Daily Θ Decay</p>
              <p className={`text-xl font-bold font-mono mt-1 ${toneClass(foPortfolio.portfolioGreeks.netThetaPerDayInr)}`}>{formatSignedINR(foPortfolio.portfolioGreeks.netThetaPerDayInr, 0)}</p>
            </div>
            <div className="bg-[#0e1626] border border-slate-800 rounded-2xl p-4 flex items-center justify-between">
              <div>
                <p className="text-[11px] text-slate-400">Net Vega (ν)</p>
                <p className="text-xl font-bold font-mono text-purple-300 mt-1">₹{foPortfolio.portfolioGreeks.netVegaInr}</p>
              </div>
              <button
                onClick={async () => {
                  if (!window.confirm('Reset F&O paper margin account back to ₹2,00,000? (Clears all positions)')) return;
                  await api.optionsReset(200000);
                  setFoCapInput('200000');
                  loadPaper();
                }}
                className="p-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-300 cursor-pointer"
                title="Reset ₹2L F&O Account"
              >
                <RotateCcw className="w-4 h-4" />
              </button>
            </div>
          </div>

          {/* Non-Destructive F&O Demo Margin Updater */}
          <div className="bg-[#0e1626] border border-slate-800 rounded-2xl p-3.5 flex flex-wrap items-center gap-2 text-xs">
            <Wallet className="w-4 h-4 text-purple-400" />
            <span className="text-slate-400">Update F&amp;O Demo Margin (keeps positions):</span>
            <input
              type="number"
              value={foCapInput}
              onChange={(e) => setFoCapInput(e.target.value)}
              className="w-28 bg-slate-900 border border-slate-700 rounded-lg px-2 py-1 text-xs font-mono text-white"
            />
            <button
              onClick={async () => {
                const res = await api.optionsUpdateCapital(Number(foCapInput) || 0, 'set_cash');
                setPaperMsg({ type: 'ok', text: `F&O margin updated to ${formatINR(res.cashMargin, 0)} (positions preserved!)` });
                loadPaper();
              }}
              className="px-2.5 py-1 rounded-lg bg-purple-500 text-white font-bold text-[11px] cursor-pointer"
            >
              Set Margin ₹
            </button>
            {[100000, 200000, 500000].map((add) => (
              <button
                key={add}
                onClick={async () => {
                  const res = await api.optionsUpdateCapital(add, 'add_cash');
                  setFoCapInput(String(Math.round(res.cashMargin)));
                  setPaperMsg({ type: 'ok', text: `Added ${formatINR(add, 0)} F&O margin → Available ${formatINR(res.cashMargin, 0)}` });
                  loadPaper();
                }}
                className="px-2 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-emerald-300 font-semibold text-[10px] cursor-pointer"
              >
                +{add / 100000}L
              </button>
            ))}
          </div>

          <div className="bg-[#0e1626] border border-slate-800 rounded-2xl overflow-hidden">
            <div className="p-3.5 border-b border-slate-800 flex items-center justify-between">
              <h3 className="text-sm font-semibold text-white">Open F&amp;O Positions ({foPortfolio.openPositions.length})</h3>
              <div className="flex items-center gap-2">
                {lastAutoAt && <span className="text-[10px] font-mono text-emerald-300/85">Auto 10s · {lastAutoAt}</span>}
                <button onClick={() => loadPaper(false)} className="text-xs text-sky-400 cursor-pointer flex items-center gap-1"><RefreshCw className="w-3 h-3" /> Refresh MTM</button>
              </div>
            </div>
            {foPortfolio.openPositions.length === 0 ? (
              <div className="p-10 text-center text-xs text-slate-400 flex flex-col items-center gap-2">
                <Clock className="w-5 h-5 text-slate-500" />
                <span>No open option positions yet. Click <strong>Paper Trade Strategy</strong> in <strong>Top Picks</strong> or <strong>B / S</strong> in the Option Chain!</span>
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-xs font-mono">
                  <thead className="bg-slate-900/70 text-[10px] text-slate-400 uppercase font-sans">
                    <tr>
                      <th className="text-left px-4 py-2.5">Contract / Strategy</th>
                      <th className="text-center px-3 py-2.5">Side</th>
                      <th className="text-right px-3 py-2.5">Lots (Qty)</th>
                      <th className="text-right px-3 py-2.5">Entry / LTP</th>
                      <th className="text-right px-3 py-2.5">Θ/day</th>
                      <th className="text-right px-3 py-2.5">MTM P&amp;L</th>
                      <th className="text-right px-4 py-2.5">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60">
                    {foPortfolio.openPositions.map((pos: any) => (
                      <tr key={pos.id}>
                        <td className="px-4 py-2.5">
                          <div className="font-bold text-white">{pos.symbol} {pos.strike} {pos.opt_type} <span className="text-[10px] text-slate-400">({pos.expiry})</span></div>
                          <div className="text-[10px] font-sans text-purple-300">{pos.strategy_tag}</div>
                        </td>
                        <td className="px-3 py-2.5 text-center">
                          <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${pos.action === 'BUY' ? 'bg-emerald-500/20 text-emerald-300' : 'bg-rose-500/20 text-rose-300'}`}>{pos.action}</span>
                        </td>
                        <td className="px-3 py-2.5 text-right text-slate-200">{pos.lots}L ({pos.lots * pos.lot_size})</td>
                        <td className="px-3 py-2.5 text-right text-white">₹{pos.entry_price} / ₹{pos.currentPrice}</td>
                        <td className={`px-3 py-2.5 text-right ${toneClass(pos.thetaPerDay)}`}>{formatSignedINR(pos.thetaPerDay, 0)}</td>
                        <td className={`px-3 py-2.5 text-right font-bold ${toneClass(pos.unrealisedPnl)}`}>{formatSignedINR(pos.unrealisedPnl, 0)}</td>
                        <td className="px-4 py-2.5 text-right whitespace-nowrap">
                          <div className="inline-flex items-center gap-1.5">
                            <button
                              onClick={async () => {
                                await api.optionsClose(pos.id);
                                loadPaper();
                              }}
                              className="px-2.5 py-1 rounded-lg bg-amber-500/20 hover:bg-amber-500/35 text-amber-300 text-[10px] font-bold cursor-pointer"
                            >
                              Square Off
                            </button>
                            <button
                              onClick={async () => {
                                if (!window.confirm(`Delete open option ${pos.symbol} ${pos.strike} ${pos.opt_type}? (Refunds entry margin back to F&O cash)`)) return;
                                await api.optionsDeletePosition(pos.id);
                                setPaperMsg({ type: 'ok', text: `Deleted ${pos.symbol} ${pos.strike} ${pos.opt_type} & refunded margin.` });
                                loadPaper();
                              }}
                              title="Delete option position & refund margin"
                              className="p-1.5 rounded-lg bg-rose-500/15 hover:bg-rose-500/35 text-rose-300 cursor-pointer"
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
            )}
          </div>

          {/* Closed F&O Positions History (with Delete!) */}
          <div className="bg-[#0e1626] border border-slate-800 rounded-2xl overflow-hidden">
            <div className="p-3.5 border-b border-slate-800 flex items-center justify-between">
              <h3 className="text-sm font-semibold text-white">Closed F&amp;O Trades ({(foPortfolio.closedPositions || []).length})</h3>
              <span className="text-[11px] text-slate-400">Realised P&amp;L feeds directly into Day-wise P&amp;L Console</span>
            </div>
            {(foPortfolio.closedPositions || []).length === 0 ? (
              <div className="p-6 text-center text-xs text-slate-500">No closed F&amp;O positions yet. Square off an open position to see realised P&amp;L here.</div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-xs font-mono">
                  <thead className="bg-slate-900/70 text-[10px] text-slate-400 uppercase font-sans">
                    <tr>
                      <th className="text-left px-4 py-2.5">Closed</th>
                      <th className="text-left px-3 py-2.5">Contract</th>
                      <th className="text-center px-3 py-2.5">Side</th>
                      <th className="text-right px-3 py-2.5">Entry / Exit</th>
                      <th className="text-right px-3 py-2.5">Realised P&amp;L</th>
                      <th className="text-right px-4 py-2.5">Del</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60">
                    {(foPortfolio.closedPositions || []).map((c: any) => (
                      <tr key={c.id}>
                        <td className="px-4 py-2 text-[10px] text-slate-400 whitespace-nowrap">{c.closed_at}</td>
                        <td className="px-3 py-2 text-white font-semibold">{c.symbol} {c.strike} {c.opt_type} <span className="text-[10px] text-slate-400">({c.lots}L)</span></td>
                        <td className="px-3 py-2 text-center">{c.action}</td>
                        <td className="px-3 py-2 text-right text-slate-300">₹{c.entry_price} / ₹{c.exit_price}</td>
                        <td className={`px-3 py-2 text-right font-bold ${toneClass(c.realised_pnl)}`}>{formatSignedINR(c.realised_pnl, 2)}</td>
                        <td className="px-4 py-2 text-right">
                          <button
                            onClick={async () => {
                              if (!window.confirm(`Delete closed F&O trade #${c.id}?`)) return;
                              await api.optionsDeletePosition(c.id);
                              loadPaper();
                            }}
                            title="Delete closed F&O trade"
                            className="p-1 rounded-lg hover:bg-rose-500/20 text-slate-500 hover:text-rose-300 cursor-pointer"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
