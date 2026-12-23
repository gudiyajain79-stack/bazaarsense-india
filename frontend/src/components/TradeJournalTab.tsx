import React, { useEffect, useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { CheckCircle2, Plus, RotateCcw, Trash2, Upload, Wallet } from 'lucide-react';
import { api } from '../api';
import type { PortfolioAnalysis } from '../types';
import { formatINR, formatSignedINR, shortSym, toneClass } from '../utils/format';

interface Props {
  data: PortfolioAnalysis;
  prefill?: { symbol: string; price: number; sl: number; target: number } | null;
  onRefresh: () => void;
}

const STRATEGIES = [
  'Combined Trend+S/R+RSI+SMA',
  'Trend-Based (S/R)',
  'Mean Reversion (BB/RSI)',
  'Breakout + Volume',
  'News Catalyst',
  'RSI Only (Unfiltered)',
];

const MISTAKES = ['', 'Early Entry', 'Late Entry', 'Early Exit', 'No Stop-Loss', 'Over-Sized', 'Emotional / FOMO', 'Counter-Trend'];

export const TradeJournalTab: React.FC<Props> = ({ data, prefill, onRefresh }) => {
  const [symbol, setSymbol] = useState(prefill?.symbol || 'RELIANCE.NS');
  const [side, setSide] = useState<'BUY' | 'SELL'>('BUY');
  const [product, setProduct] = useState<'CNC' | 'MIS'>('CNC');
  const [quantity, setQuantity] = useState(5);
  const [price, setPrice] = useState<string>(prefill ? String(prefill.price) : '');
  const [stopLoss, setStopLoss] = useState<string>(prefill ? String(prefill.sl) : '');
  const [target, setTarget] = useState<string>(prefill ? String(prefill.target) : '');
  const [strategy, setStrategy] = useState(STRATEGIES[0]);
  const [reason, setReason] = useState('');
  const [mistake, setMistake] = useState('');
  const [learning, setLearning] = useState('');
  const [planFollowed, setPlanFollowed] = useState(true);
  const [riskPctRule, setRiskPctRule] = useState(1.5);
  const [charges, setCharges] = useState<any>(null);
  const [stockCheck, setStockCheck] = useState<any>(null);
  const [checkingStock, setCheckingStock] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [msg, setMsg] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  const checkChosenStock = async () => {
    if (!symbol.trim()) return;
    setCheckingStock(true);
    try {
      const res = await api.adviseStock(symbol.trim().toUpperCase(), data.account.totalEquity || 100000, riskPctRule);
      setStockCheck(res);
    } catch {
      setStockCheck(null);
    } finally {
      setCheckingStock(false);
    }
  };

  // Import real portfolio state
  const [showImport, setShowImport] = useState(false);
  const [capInput, setCapInput] = useState(String(Math.round(data.account.cashBalance || 100000)));
  const [impSym, setImpSym] = useState('HDFCBANK.NS');
  const [impQty, setImpQty] = useState(10);
  const [impAvg, setImpAvg] = useState(850);
  const [impSL, setImpSL] = useState('');

  useEffect(() => {
    if (prefill) {
      setSymbol(prefill.symbol);
      setPrice(String(prefill.price));
      setStopLoss(String(prefill.sl));
      setTarget(String(prefill.target));
    }
  }, [prefill]);

  const numericPrice = Number(price) || 0;
  useEffect(() => {
    if (numericPrice > 0 && quantity > 0) {
      api.charges(numericPrice, quantity, side, product).then(setCharges).catch(() => setCharges(null));
    } else {
      setCharges(null);
    }
  }, [numericPrice, quantity, side, product]);

  const slNum = Number(stopLoss) || 0;
  const tgtNum = Number(target) || 0;
  const rrRatio =
    numericPrice > 0 && slNum > 0 && tgtNum > 0 && Math.abs(numericPrice - slNum) > 0
      ? Math.abs(tgtNum - numericPrice) / Math.abs(numericPrice - slNum)
      : null;

  const suggestedQty =
    numericPrice > 0 && slNum > 0 && Math.abs(numericPrice - slNum) > 0
      ? Math.max(1, Math.floor((data.account.totalEquity * (riskPctRule / 100)) / Math.abs(numericPrice - slNum)))
      : null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setMsg(null);
    try {
      const res = await api.executeTrade({
        symbol,
        side,
        quantity: Number(quantity),
        price: numericPrice > 0 ? numericPrice : undefined,
        product,
        stop_loss: slNum > 0 ? slNum : null,
        target_price: tgtNum > 0 ? tgtNum : null,
        strategy,
        entry_reason: reason,
        plan_followed: planFollowed,
        mistake_tag: mistake,
        key_learning: learning,
      });
      setMsg({
        type: 'ok',
        text: `${side} ${quantity} ${shortSym(res.symbol)} @ ${formatINR(res.price)} executed! Charges: ${formatINR(res.charges.total_charges)}${
          res.realisedPnl !== null && res.realisedPnl !== undefined ? ` · Realised P&L: ${formatSignedINR(res.realisedPnl, 2)}` : ''
        }`,
      });
      setReason('');
      setLearning('');
      onRefresh();
    } catch (err: any) {
      setMsg({ type: 'err', text: err?.response?.data?.detail || err.message || 'Trade failed' });
    } finally {
      setSubmitting(false);
    }
  };

  const handleImport = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.importHolding({
        symbol: impSym,
        quantity: Number(impQty),
        avg_price: Number(impAvg),
        stop_loss: Number(impSL) || null,
      });
      setMsg({ type: 'ok', text: `Imported ${impQty} ${shortSym(impSym)} @ ${formatINR(impAvg)} into portfolio!` });
      setShowImport(false);
      onRefresh();
    } catch (err: any) {
      setMsg({ type: 'err', text: err?.response?.data?.detail || 'Import failed' });
    }
  };

  const handleReset = async (loadDemo: boolean) => {
    if (!window.confirm(loadDemo ? 'Reset portfolio back to ₹1,00,000 demo (5 Indian blue-chip stocks)?' : 'Clear all holdings and start fresh with ₹1,00,000 virtual cash?')) return;
    await api.resetAccount(100000, loadDemo);
    onRefresh();
  };

  return (
    <div className="space-y-5">
      {msg && (
        <div className={`rounded-xl border p-3 text-xs flex items-center gap-2 ${msg.type === 'ok' ? 'bg-emerald-500/10 border-emerald-500/35 text-emerald-200' : 'bg-rose-500/10 border-rose-500/35 text-rose-200'}`}>
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{msg.text}</span>
        </div>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        {/* Order Ticket with Pre-Trade Risk Plan */}
        <form onSubmit={handleSubmit} className="xl:col-span-1 bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-white flex items-center gap-1.5">
              <Wallet className="w-4 h-4 text-sky-400" /> Paper Order &amp; Risk Planner
            </h3>
            <span className="text-[11px] font-mono text-slate-400">Cash: {formatINR(data.account.cashBalance, 0)}</span>
          </div>

          <div className="grid grid-cols-2 gap-1.5 bg-slate-900 p-1 rounded-xl">
            <button type="button" onClick={() => setSide('BUY')} className={`py-2 text-xs font-bold rounded-lg cursor-pointer ${side === 'BUY' ? 'bg-emerald-500 text-slate-950' : 'text-slate-400'}`}>BUY</button>
            <button type="button" onClick={() => setSide('SELL')} className={`py-2 text-xs font-bold rounded-lg cursor-pointer ${side === 'SELL' ? 'bg-rose-500 text-white' : 'text-slate-400'}`}>SELL</button>
          </div>

          <div className="grid grid-cols-2 gap-2.5">
            <div>
              <label className="text-[10px] text-slate-400 uppercase">NSE/BSE Symbol</label>
              <div className="flex gap-1 mt-1">
                <input value={symbol} onChange={(e) => setSymbol(e.target.value.toUpperCase())} className="w-full bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-2 text-xs font-mono text-white" />
                <button type="button" onClick={checkChosenStock} disabled={checkingStock} className="px-2 rounded-lg bg-sky-500/20 border border-sky-500/40 text-sky-200 text-[10px] font-bold cursor-pointer shrink-0">
                  {checkingStock ? '…' : 'Good?'}
                </button>
              </div>
            </div>
            <div>
              <label className="text-[10px] text-slate-400 uppercase">Product</label>
              <select value={product} onChange={(e) => setProduct(e.target.value as 'CNC' | 'MIS')} className="mt-1 w-full bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-2 text-xs text-white">
                <option value="CNC">CNC (Delivery)</option>
                <option value="MIS">MIS (Intraday)</option>
              </select>
            </div>
          </div>

          {stockCheck && (
            <div className={`rounded-xl border p-2.5 text-[11px] space-y-1 ${
              stockCheck.advice.shortAnswer === 'YES'
                ? 'bg-emerald-500/10 border-emerald-500/40 text-emerald-200'
                : stockCheck.advice.shortAnswer === 'NO'
                ? 'bg-rose-500/10 border-rose-500/40 text-rose-200'
                : 'bg-amber-500/10 border-amber-500/40 text-amber-200'
            }`}>
              <div className="flex items-center justify-between gap-2">
                <span className="font-bold">{stockCheck.short}: {stockCheck.advice.decision}</span>
                <span className="font-mono text-[10px]">{stockCheck.ensemble.confidencePct}% conf</span>
              </div>
              <p className="text-[10px] font-mono">
                Buy {formatINR(stockCheck.advice.idealBuy, 0)} · T1 {formatINR(stockCheck.advice.target1, 0)} · SL {formatINR(stockCheck.advice.stopLoss, 0)} (1:{stockCheck.advice.riskReward})
              </p>
              <button
                type="button"
                onClick={() => {
                  setPrice(String(stockCheck.currentPrice));
                  setStopLoss(String(stockCheck.advice.stopLoss));
                  setTarget(String(stockCheck.advice.target1));
                }}
                className="text-[10px] underline font-semibold text-white cursor-pointer"
              >
                Auto-fill live price, SL &amp; Target
              </button>
            </div>
          )}

          <div className="grid grid-cols-2 gap-2.5">
            <div>
              <label className="text-[10px] text-slate-400 uppercase">Quantity</label>
              <input type="number" min="1" value={quantity} onChange={(e) => setQuantity(Number(e.target.value))} className="mt-1 w-full bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-2 text-xs font-mono text-white" />
            </div>
            <div>
              <label className="text-[10px] text-slate-400 uppercase">Price (blank = live)</label>
              <input type="number" step="0.05" placeholder="Live LTP" value={price} onChange={(e) => setPrice(e.target.value)} className="mt-1 w-full bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-2 text-xs font-mono text-white" />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-2.5">
            <div>
              <label className="text-[10px] text-rose-400 uppercase">Stop-Loss (₹)</label>
              <input type="number" step="0.05" placeholder="Required!" value={stopLoss} onChange={(e) => setStopLoss(e.target.value)} className="mt-1 w-full bg-slate-900 border border-rose-500/35 rounded-lg px-2.5 py-2 text-xs font-mono text-white" />
            </div>
            <div>
              <label className="text-[10px] text-emerald-400 uppercase">Target (₹)</label>
              <input type="number" step="0.05" placeholder="Target price" value={target} onChange={(e) => setTarget(e.target.value)} className="mt-1 w-full bg-slate-900 border border-emerald-500/35 rounded-lg px-2.5 py-2 text-xs font-mono text-white" />
            </div>
          </div>

          {/* 1-2% Risk Position Sizing Helper (fixes Session 26 61% over-sizing!) */}
          <div className="bg-slate-950/60 border border-slate-800 rounded-xl p-2.5 text-[11px] space-y-1">
            <div className="flex items-center justify-between">
              <span className="text-slate-400">Max Risk Rule ({riskPctRule}%)</span>
              <input type="range" min="0.5" max="3" step="0.5" value={riskPctRule} onChange={(e) => setRiskPctRule(Number(e.target.value))} className="w-24 accent-sky-500" />
            </div>
            <div className="flex items-center justify-between font-mono">
              <span className="text-slate-300">
                Suggested Qty: <strong className="text-sky-400">{suggestedQty ?? 'Enter SL & Price'}</strong>
              </span>
              {rrRatio !== null && (
                <span className={rrRatio >= 2 ? 'text-emerald-400 font-semibold' : rrRatio >= 1.5 ? 'text-amber-300' : 'text-rose-400'}>
                  R:R 1:{rrRatio.toFixed(2)}
                </span>
              )}
            </div>
          </div>

          <div>
            <label className="text-[10px] text-slate-400 uppercase">Strategy (Ref Journal)</label>
            <select value={strategy} onChange={(e) => setStrategy(e.target.value)} className="mt-1 w-full bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-2 text-xs text-white">
              {STRATEGIES.map((s) => <option key={s} value={s}>{s}</option>)}
            </select>
          </div>

          <input value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Entry thesis (why this trade?)" className="w-full bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-2 text-xs text-white" />

          <div className="grid grid-cols-2 gap-2.5 items-center">
            <select value={mistake} onChange={(e) => setMistake(e.target.value)} className="bg-slate-900 border border-slate-700 rounded-lg px-2 py-2 text-[11px] text-white">
              {MISTAKES.map((m) => <option key={m} value={m}>{m || 'No mistake tag'}</option>)}
            </select>
            <label className="flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
              <input type="checkbox" checked={planFollowed} onChange={(e) => setPlanFollowed(e.target.checked)} className="accent-emerald-500" />
              Plan followed?
            </label>
          </div>

          <input value={learning} onChange={(e) => setLearning(e.target.value)} placeholder="Key learning / reflection note" className="w-full bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-2 text-xs text-white" />

          {/* Indian Statutory Charges Breakdown */}
          {charges && (
            <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-2.5 text-[10px] font-mono text-slate-400 space-y-0.5">
              <div className="flex justify-between"><span>Turnover</span><span className="text-slate-200">{formatINR(charges.turnover)}</span></div>
              <div className="flex justify-between"><span>STT ({product === 'CNC' ? '0.1%' : '0.025% sell'}) + Stamp</span><span>{formatINR(charges.stt + charges.stamp_duty)}</span></div>
              <div className="flex justify-between"><span>NSE + SEBI + GST(18%) + DP</span><span>{formatINR(charges.exchange_charge + charges.sebi_charge + charges.gst + charges.dp_charge)}</span></div>
              <div className="flex justify-between pt-1 border-t border-slate-800 text-amber-300 font-semibold">
                <span>Total Indian Charges</span><span>{formatINR(charges.total_charges)}</span>
              </div>
            </div>
          )}

          <button
            type="submit"
            disabled={submitting}
            className={`w-full py-2.5 rounded-xl font-bold text-xs transition cursor-pointer ${
              side === 'BUY' ? 'bg-emerald-500 hover:bg-emerald-400 text-slate-950' : 'bg-rose-500 hover:bg-rose-400 text-white'
            }`}
          >
            {submitting ? 'Executing…' : `Execute Simulated ${side}`}
          </button>
        </form>

        {/* Right: Strategy Performance, Import Real Portfolio & Discipline Stats */}
        <div className="xl:col-span-2 space-y-4">
          <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-sm font-semibold text-white">Manage Demo Capital &amp; Portfolio</h3>
                <p className="text-[11px] text-slate-400">Update demo cash without wiping holdings, import real scripts, or reset</p>
              </div>
              <div className="flex flex-wrap gap-2">
                <button onClick={() => setShowImport(!showImport)} className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-sky-500 hover:bg-sky-400 text-slate-950 font-semibold text-xs cursor-pointer">
                  <Upload className="w-3.5 h-3.5" /> Import Holding
                </button>
                <button onClick={() => handleReset(true)} className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs cursor-pointer">
                  <RotateCcw className="w-3.5 h-3.5" /> Reset Demo (₹1L)
                </button>
                <button onClick={() => handleReset(false)} className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-slate-900 border border-slate-700 hover:border-rose-500/50 text-slate-300 text-xs cursor-pointer">
                  Fresh ₹1L Cash
                </button>
              </div>
            </div>
            {/* Non-destructive Demo Amount Updater */}
            <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-slate-800/80 text-xs">
              <Wallet className="w-3.5 h-3.5 text-emerald-400" />
              <span className="text-slate-400">Available Demo Cash:</span>
              <span className="font-mono font-bold text-white mr-1">{formatINR(data.account.cashBalance, 0)}</span>
              <input
                type="number"
                value={capInput}
                onChange={(e) => setCapInput(e.target.value)}
                className="w-28 bg-slate-900 border border-slate-700 rounded-lg px-2 py-1 text-xs font-mono text-white"
                placeholder="₹ amount"
              />
              <button
                type="button"
                onClick={async () => {
                  const res = await api.updateDemoCapital(Number(capInput) || 0, 'set_cash');
                  setMsg({ type: 'ok', text: `Demo cash updated to ${formatINR(res.cashBalance, 0)} (holdings preserved!)` });
                  onRefresh();
                }}
                className="px-2.5 py-1 rounded-lg bg-emerald-500 text-slate-950 font-bold text-[11px] cursor-pointer"
              >
                Set Cash ₹
              </button>
              {[50000, 100000, 500000].map((add) => (
                <button
                  key={add}
                  type="button"
                  onClick={async () => {
                    const res = await api.updateDemoCapital(add, 'add_cash');
                    setCapInput(String(Math.round(res.cashBalance)));
                    setMsg({ type: 'ok', text: `Added ${formatINR(add, 0)} demo cash → Balance ${formatINR(res.cashBalance, 0)}` });
                    onRefresh();
                  }}
                  className="px-2 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-emerald-300 font-semibold text-[10px] cursor-pointer"
                >
                  +{add >= 100000 ? `${add / 100000}L` : `${add / 1000}K`}
                </button>
              ))}
            </div>
          </div>

          {showImport && (
            <form onSubmit={handleImport} className="bg-[#0e192d] border border-sky-500/35 rounded-2xl p-4 grid grid-cols-1 sm:grid-cols-5 gap-3 items-end">
              <div>
                <label className="text-[10px] text-slate-400">Symbol (.NS)</label>
                <input value={impSym} onChange={(e) => setImpSym(e.target.value)} className="mt-1 w-full bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-2 text-xs font-mono text-white" />
              </div>
              <div>
                <label className="text-[10px] text-slate-400">Qty</label>
                <input type="number" value={impQty} onChange={(e) => setImpQty(Number(e.target.value))} className="mt-1 w-full bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-2 text-xs font-mono text-white" />
              </div>
              <div>
                <label className="text-[10px] text-slate-400">Avg Buy Price (₹)</label>
                <input type="number" step="0.05" value={impAvg} onChange={(e) => setImpAvg(Number(e.target.value))} className="mt-1 w-full bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-2 text-xs font-mono text-white" />
              </div>
              <div>
                <label className="text-[10px] text-slate-400">Stop-Loss (opt)</label>
                <input type="number" step="0.05" value={impSL} onChange={(e) => setImpSL(e.target.value)} className="mt-1 w-full bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-2 text-xs font-mono text-white" />
              </div>
              <button type="submit" className="inline-flex items-center justify-center gap-1 py-2 px-3 rounded-lg bg-emerald-500 text-slate-950 font-semibold text-xs cursor-pointer">
                <Plus className="w-3.5 h-3.5" /> Add Holding
              </button>
            </form>
          )}

          {/* Discipline Scorecard + Strategy P&L Chart */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4 space-y-3">
              <h3 className="text-sm font-semibold text-white">Discipline &amp; Process Scorecard</h3>
              <div className="grid grid-cols-2 gap-2.5 text-xs">
                <div className="bg-slate-900/70 rounded-xl p-3">
                  <p className="text-[10px] text-slate-400">Plan Followed %</p>
                  <p className="text-xl font-bold font-mono text-emerald-400 mt-0.5">{data.journalStats.planFollowedPct}%</p>
                </div>
                <div className="bg-slate-900/70 rounded-xl p-3">
                  <p className="text-[10px] text-slate-400">Closed Trades (W/L)</p>
                  <p className="text-xl font-bold font-mono text-white mt-0.5">{data.journalStats.winningTrades}W / {data.journalStats.losingTrades}L</p>
                </div>
                <div className="bg-slate-900/70 rounded-xl p-3">
                  <p className="text-[10px] text-slate-400">Avg Win</p>
                  <p className="text-base font-bold font-mono text-emerald-400 mt-0.5">{formatSignedINR(data.journalStats.avgWinInr, 0)}</p>
                </div>
                <div className="bg-slate-900/70 rounded-xl p-3">
                  <p className="text-[10px] text-slate-400">Avg Loss</p>
                  <p className="text-base font-bold font-mono text-rose-400 mt-0.5">{formatSignedINR(data.journalStats.avgLossInr, 0)}</p>
                </div>
              </div>
              <p className="text-[11px] text-slate-400">
                STCG tax note (India): Equity delivery held &lt; 12M taxed at <strong className="text-slate-200">20%</strong>; LTCG (&gt;12M) at <strong className="text-slate-200">12.5%</strong> above ₹1.25L/yr exemption.
              </p>
            </div>

            <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4">
              <h3 className="text-sm font-semibold text-white mb-2">Strategy-wise Realised P&amp;L (₹)</h3>
              <div className="h-[185px]">
                {data.strategyBreakdown.length > 0 ? (
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={data.strategyBreakdown} layout="vertical" margin={{ left: 10, right: 15 }}>
                      <CartesianGrid stroke="#172236" strokeDasharray="3 3" horizontal={false} />
                      <XAxis type="number" tick={{ fill: '#94a3b8', fontSize: 10 }} />
                      <YAxis type="category" dataKey="strategy" width={120} tick={{ fill: '#cbd5e1', fontSize: 10 }} />
                      <Tooltip contentStyle={{ backgroundColor: '#0b1220', borderColor: '#1e293b', borderRadius: 10, fontSize: 11 }} formatter={(v: unknown) => [formatSignedINR(Number(v), 2), 'P&L']} />
                      <ReferenceLine x={0} stroke="#475569" />
                      <Bar dataKey="pnl" radius={[0, 4, 4, 0]}>
                        {data.strategyBreakdown.map((s, idx) => (
                          <Cell key={idx} fill={s.pnl >= 0 ? '#10b981' : '#ef4444'} />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                ) : (
                  <p className="text-xs text-slate-500 text-center py-12">Close a paper trade to see strategy P&amp;L.</p>
                )}
              </div>
            </div>
          </div>

          {/* Open Holdings quick remove */}
          <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4">
            <h3 className="text-sm font-semibold text-white mb-2">Current Holdings</h3>
            <div className="flex flex-wrap gap-2">
              {data.holdings.map((h) => (
                <div key={h.symbol} className="inline-flex items-center gap-2 bg-slate-900 border border-slate-800 rounded-xl px-3 py-1.5 text-xs">
                  <span className="font-semibold text-white">{h.short}</span>
                  <span className="text-slate-400 font-mono">{h.quantity} @ {formatINR(h.avgPrice, 0)}</span>
                  <button
                    onClick={async () => {
                      if (!window.confirm(`Square off ${h.short} (${h.quantity} qty @ live LTP)?`)) return;
                      await api.squareOffHolding(h.symbol, h.ltp);
                      setMsg({ type: 'ok', text: `Squared off ${h.short} & logged P&L to Day-wise P&L.` });
                      onRefresh();
                    }}
                    title="Square off at live LTP"
                    className="px-1.5 py-0.5 rounded bg-amber-500/20 hover:bg-amber-500/35 text-amber-300 text-[9px] font-bold cursor-pointer"
                  >
                    Exit
                  </button>
                  <button
                    onClick={async () => {
                      if (!window.confirm(`Delete ${h.short} from holdings?`)) return;
                      await api.deleteHolding(h.symbol);
                      onRefresh();
                    }}
                    title="Delete holding"
                    className="text-slate-500 hover:text-rose-400 cursor-pointer"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* Trading Journal Table (Upgrading Sessions 23, 27, 28, 29) */}
      <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl overflow-hidden">
        <div className="p-4 border-b border-slate-800">
          <h3 className="text-sm font-semibold text-white">Trading Journal &amp; Mistake Reflection Log</h3>
          <p className="text-[11px] text-slate-400">Tracks strategy, plan adherence, Indian charges, mistake tags, and key learnings for every trade</p>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="bg-slate-900/70 text-[10px] text-slate-400 uppercase tracking-wider">
              <tr>
                <th className="text-left px-4 py-2.5">Date</th>
                <th className="text-left px-3 py-2.5">Stock / Side</th>
                <th className="text-right px-3 py-2.5">Qty @ Price</th>
                <th className="text-right px-3 py-2.5">Charges</th>
                <th className="text-right px-3 py-2.5">Realised P&amp;L</th>
                <th className="text-left px-3 py-2.5">Strategy</th>
                <th className="text-center px-3 py-2.5">Plan?</th>
                <th className="text-left px-3 py-2.5">Mistake / Learning</th>
                <th className="text-right px-4 py-2.5">Del</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {data.trades.map((t) => (
                <tr key={t.id} className="hover:bg-slate-800/30">
                  <td className="px-4 py-2.5 font-mono text-[10px] text-slate-400 whitespace-nowrap">{t.executed_at}</td>
                  <td className="px-3 py-2.5 whitespace-nowrap">
                    <span className="font-semibold text-white mr-1.5">{shortSym(t.symbol)}</span>
                    <span className={`text-[10px] px-1.5 py-0.5 rounded font-bold ${t.side === 'BUY' ? 'bg-emerald-500/15 text-emerald-300' : 'bg-rose-500/15 text-rose-300'}`}>{t.side}</span>
                  </td>
                  <td className="px-3 py-2.5 text-right font-mono tabular-nums text-slate-200 whitespace-nowrap">{t.quantity} @ {formatINR(t.price)}</td>
                  <td className="px-3 py-2.5 text-right font-mono tabular-nums text-amber-300/90">{formatINR(t.charges)}</td>
                  <td className={`px-3 py-2.5 text-right font-mono tabular-nums font-semibold ${t.realised_pnl === null ? 'text-slate-500' : toneClass(t.realised_pnl)}`}>
                    {t.realised_pnl === null ? 'OPEN' : formatSignedINR(t.realised_pnl, 2)}
                  </td>
                  <td className="px-3 py-2.5 text-[11px] text-slate-300 max-w-[160px] truncate">{t.strategy}</td>
                  <td className="px-3 py-2.5 text-center">{t.plan_followed ? <span className="text-emerald-400">✓</span> : <span className="text-rose-400">✗</span>}</td>
                  <td className="px-3 py-2.5 text-[11px] text-slate-400 max-w-[260px]">
                    {t.mistake_tag && <span className="inline-block mr-1.5 px-1.5 py-0.5 rounded bg-rose-500/15 text-rose-300 text-[10px]">{t.mistake_tag}</span>}
                    {t.key_learning || t.entry_reason}
                  </td>
                  <td className="px-4 py-2.5 text-right">
                    <button
                      onClick={async () => {
                        if (!window.confirm(`Delete trade #${t.id} (${shortSym(t.symbol)} ${t.side}) from journal?`)) return;
                        await api.deleteTrade(t.id);
                        setMsg({ type: 'ok', text: `Deleted trade #${t.id} from journal.` });
                        onRefresh();
                      }}
                      title="Delete trade log entry"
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
      </div>
    </div>
  );
};
