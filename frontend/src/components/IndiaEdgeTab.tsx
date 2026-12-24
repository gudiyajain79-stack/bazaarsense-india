import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Calculator,
  Calendar,
  Compass,
  Globe2,
  Loader2,
  Receipt,
  RefreshCw,
  ShieldCheck,
  TrendingDown,
  TrendingUp,
} from 'lucide-react';
import { api } from '../api';
import { formatINR } from '../utils/format';

export const IndiaEdgeTab: React.FC = () => {
  const [pulse, setPulse] = useState<any | null>(null);
  const [tax, setTax] = useState<any | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadingTax, setLoadingTax] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Interactive Indian Position Sizer state
  const [cap, setCap] = useState(100000);
  const [riskPct, setRiskPct] = useState(1.5);
  const [product, setProduct] = useState<'CNC' | 'MIS' | 'FO_OPT' | 'FO_FUT'>('CNC');
  const [entry, setEntry] = useState(1250);
  const [sl, setSl] = useState(1210);
  const [target, setTarget] = useState(1340);
  const [lotSize, setLotSize] = useState(75);
  const [plan, setPlan] = useState<any | null>(null);
  const [calcLoading, setCalcLoading] = useState(false);

  const [lastAutoAt, setLastAutoAt] = useState<string>('');

  const loadPulse = async (force = false, silent = false) => {
    if (!silent) {
      if (force) setRefreshing(true);
      else setLoading(true);
      setError(null);
    }
    try {
      const data = await api.indiaEdgePulse(force);
      setPulse(data);
      setLastAutoAt(new Date().toLocaleTimeString('en-IN', { hour12: false }));
    } catch (e: any) {
      if (!silent) setError(e?.response?.data?.detail || e?.message || 'Failed to load India Edge pulse');
    } finally {
      if (!silent) {
        setLoading(false);
        setRefreshing(false);
      }
    }
  };

  const loadTax = async (silent = false) => {
    if (!silent) setLoadingTax(true);
    try {
      const data = await api.indiaEdgeTaxReport();
      setTax(data);
    } catch {
      if (!silent) setTax(null);
    } finally {
      if (!silent) setLoadingTax(false);
    }
  };

  const runSizer = async () => {
    setCalcLoading(true);
    try {
      const res = await api.indiaEdgePositionSizer({
        capital: cap,
        risk_pct: riskPct,
        entry,
        stop_loss: sl,
        target,
        product,
        lot_size: lotSize,
      });
      setPlan(res);
    } catch {
      setPlan(null);
    } finally {
      setCalcLoading(false);
    }
  };

  useEffect(() => {
    loadPulse(false, false);
    loadTax(false);
    runSizer();
    const id = setInterval(() => {
      if (document.hidden) return;
      loadPulse(false, true);
      loadTax(true);
    }, 60000);
    return () => clearInterval(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const bias = pulse?.niftyOpeningBias;
  const breadth = pulse?.marketBreadth;

  const quadStyle = (q: string) => {
    if (q === 'LEADING') return 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30';
    if (q === 'IMPROVING') return 'bg-sky-500/15 text-sky-300 border-sky-500/30';
    if (q === 'WEAKENING') return 'bg-amber-500/15 text-amber-300 border-amber-500/30';
    return 'bg-rose-500/15 text-rose-300 border-rose-500/30';
  };

  const biasColor = (s: number) =>
    s >= 10 ? 'text-emerald-400' : s <= -10 ? 'text-rose-400' : 'text-amber-300';

  return (
    <div className="space-y-5">
      {/* Header Banner */}
      <div className="flex flex-wrap items-center justify-between gap-3 bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4">
        <div>
          <h2 className="text-base font-extrabold text-white flex items-center gap-2">
            <ShieldCheck className="w-5 h-5 text-emerald-400" />
            India Market Edge — Complete Command Center
          </h2>
          <p className="text-xs text-slate-400 mt-0.5">
            Global Cues (USD/INR, Brent, US Futures) · NSE Sector Rotation (RRG) · Market Breadth · Budget 2024+ Tax Harvester · Exact Position Sizer · F&amp;O Guardrails
          </p>
        </div>
        <div className="flex items-center gap-2">
          {lastAutoAt && (
            <span className="text-[10px] font-mono text-emerald-300/85">Auto 60s · {lastAutoAt}</span>
          )}
          <button
            onClick={() => {
              loadPulse(true, false);
              loadTax(false);
            }}
            disabled={refreshing}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-slate-900 border border-slate-700 hover:border-sky-500/60 text-xs font-semibold text-slate-200 cursor-pointer"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${refreshing ? 'animate-spin text-sky-400' : ''}`} />
            Refresh Pulse
          </button>
        </div>
      </div>

      {error && (
        <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300">
          {error}
        </div>
      )}

      {loading && !pulse ? (
        <div className="h-[36vh] flex flex-col items-center justify-center gap-2 text-slate-400">
          <Loader2 className="w-7 h-7 animate-spin text-sky-400" />
          <p className="text-xs">Scanning global cues, 9 NSE sector indices &amp; market breadth…</p>
        </div>
      ) : pulse ? (
        <>
          {/* Morning Game Plan Hero Row */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            {/* NIFTY Opening Bias */}
            <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4 flex flex-col justify-between">
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-bold uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
                  <Globe2 className="w-3.5 h-3.5 text-sky-400" /> Global → NIFTY Bias
                </span>
                <span className="text-[10px] text-slate-500">{pulse.updatedAt}</span>
              </div>
              <div className="mt-3">
                <div className={`text-2xl font-black ${biasColor(bias?.score ?? 0)}`}>
                  {bias?.label}
                </div>
                <div className="text-xs text-slate-400 mt-1 flex items-center gap-3 flex-wrap">
                  <span>Composite: <b className="text-white">{bias?.score > 0 ? `+${bias.score}` : bias?.score}</b>/100</span>
                  <span>NIFTY 1D: <b className={(bias?.nifty1d ?? 0) >= 0 ? 'text-emerald-400' : 'text-rose-400'}>{bias?.nifty1d >= 0 ? `+${bias.nifty1d}` : bias?.nifty1d}%</b></span>
                  <span>1M: <b className={(bias?.nifty1m ?? 0) >= 0 ? 'text-emerald-400' : 'text-rose-400'}>{bias?.nifty1m >= 0 ? `+${bias.nifty1m}` : bias?.nifty1m}%</b></span>
                </div>
              </div>
              {bias?.alerts?.length > 0 && (
                <div className="mt-3 space-y-1.5 border-t border-slate-800 pt-2.5">
                  {bias.alerts.map((a: string, i: number) => (
                    <div key={i} className="text-[11px] text-amber-200/90 leading-snug">• {a}</div>
                  ))}
                </div>
              )}
            </div>

            {/* Market Breadth */}
            <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4 lg:col-span-2">
              <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
                <span className="text-[11px] font-bold uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
                  <Compass className="w-3.5 h-3.5 text-emerald-400" /> NIFTY 500 Market Breadth ({breadth?.universeSize} Stocks)
                </span>
                <span className={`px-2.5 py-0.5 rounded-full text-[10px] font-extrabold border ${
                  (breadth?.pctAboveSma50 ?? 0) >= 50
                    ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
                    : 'bg-amber-500/15 text-amber-300 border-amber-500/30'
                }`}>
                  {breadth?.regime}
                </span>
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-3">
                <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-2.5">
                  <div className="text-[10px] text-slate-400">Adv / Dec Ratio</div>
                  <div className="text-lg font-extrabold text-white">{breadth?.adRatio}×</div>
                  <div className="text-[10px] text-slate-400">
                    <span className="text-emerald-400">{breadth?.advancing}↑</span> / <span className="text-rose-400">{breadth?.declining}↓</span>
                  </div>
                </div>
                <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-2.5">
                  <div className="text-[10px] text-slate-400">Near 52W High</div>
                  <div className="text-lg font-extrabold text-emerald-300">{breadth?.pctNear52wHigh}%</div>
                  <div className="text-[10px] text-slate-500">within 10% of peak</div>
                </div>
                <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-2.5">
                  <div className="text-[10px] text-slate-400">Oversold (RSI&lt;35)</div>
                  <div className="text-lg font-extrabold text-sky-300">{breadth?.pctOversoldRsi}%</div>
                  <div className="text-[10px] text-slate-500">bounce candidates</div>
                </div>
                <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-2.5">
                  <div className="text-[10px] text-slate-400">Above 200 SMA</div>
                  <div className="text-lg font-extrabold text-white">{breadth?.pctAboveSma200}%</div>
                  <div className="text-[10px] text-slate-500">long-term health</div>
                </div>
              </div>
              <div className="space-y-2">
                {[
                  { label: '% Above SMA 20 (Short-Term)', val: breadth?.pctAboveSma20 ?? 0 },
                  { label: '% Above SMA 50 (Swing Trend)', val: breadth?.pctAboveSma50 ?? 0 },
                  { label: '% Above SMA 200 (Structural Bull)', val: breadth?.pctAboveSma200 ?? 0 },
                ].map((bar) => (
                  <div key={bar.label} className="space-y-1">
                    <div className="flex justify-between text-[11px]">
                      <span className="text-slate-400">{bar.label}</span>
                      <span className="font-bold text-slate-200">{bar.val}%</span>
                    </div>
                    <div className="h-2 bg-slate-800 rounded-full overflow-hidden">
                      <div
                        className={`h-full rounded-full ${bar.val >= 60 ? 'bg-emerald-500' : bar.val >= 40 ? 'bg-amber-400' : 'bg-rose-500'}`}
                        style={{ width: `${Math.min(100, Math.max(2, bar.val))}%` }}
                      />
                    </div>
                  </div>
                ))}
              </div>
              {Array.isArray(pulse.capBreadth) && pulse.capBreadth.length > 0 && (
                <div className="grid grid-cols-3 gap-2 mt-3 pt-3 border-t border-slate-800/80">
                  {pulse.capBreadth.map((cb: any) => (
                    <div key={cb.cap} className="bg-slate-950/65 border border-slate-800 rounded-xl p-2 text-[10px]">
                      <div className="flex items-center justify-between font-bold text-white">
                        <span>{cb.cap}</span>
                        <span className={cb.avgRet20d >= 0 ? 'text-emerald-400' : 'text-rose-400'}>
                          1M {cb.avgRet20d >= 0 ? '+' : ''}{cb.avgRet20d}%
                        </span>
                      </div>
                      <div className="text-slate-400 font-mono mt-0.5">
                        &gt;SMA50: <b className="text-slate-200">{cb.pctAboveSma50}%</b> · A/D {cb.adRatio}×
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          {/* Global Cues Grid */}
          <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4">
            <h3 className="text-sm font-bold text-white mb-3 flex items-center gap-2">
              <Globe2 className="w-4 h-4 text-sky-400" />
              Global Pre-Market Cues &amp; India Impact
            </h3>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-2.5">
              {(pulse.globalCues || []).map((c: any) => (
                <div key={c.symbol} className="bg-slate-900/75 border border-slate-800 rounded-xl p-3 flex flex-col justify-between">
                  <div className="flex items-center justify-between gap-1">
                    <span className="text-[11px] font-bold text-slate-200 truncate">{c.name}</span>
                    <span className={`px-1.5 py-0.5 rounded text-[9px] font-bold ${
                      c.impact === 'BULLISH' ? 'bg-emerald-500/15 text-emerald-300' :
                      c.impact === 'BEARISH' ? 'bg-rose-500/15 text-rose-300' : 'bg-slate-700/60 text-slate-300'
                    }`}>
                      {c.impact}
                    </span>
                  </div>
                  <div className="mt-1.5 flex items-baseline justify-between gap-1">
                    <span className="text-sm font-extrabold text-white">{c.unit}{c.price.toLocaleString('en-IN')}</span>
                    <span className={`text-xs font-bold inline-flex items-center gap-0.5 ${c.changePct >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                      {c.changePct >= 0 ? <TrendingUp className="w-3 h-3" /> : <TrendingDown className="w-3 h-3" />}
                      {c.changePct >= 0 ? `+${c.changePct}` : c.changePct}%
                    </span>
                  </div>
                  <p className="text-[10px] text-slate-500 mt-1.5 leading-snug">{c.indiaImpact}</p>
                </div>
              ))}
            </div>
          </div>

          {/* NSE Sector Rotation Matrix (RRG) */}
          <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4">
            <h3 className="text-sm font-bold text-white mb-1">NSE Sector Rotation Matrix (Relative Strength vs NIFTY 50)</h3>
            <p className="text-[11px] text-slate-400 mb-3">
              Focus long swings in <b className="text-emerald-300">LEADING</b> / <b className="text-sky-300">IMPROVING</b> sectors and avoid chasing <b className="text-rose-300">LAGGING</b> sectors.
            </p>
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr className="text-left text-[10px] uppercase tracking-wider text-slate-400 border-b border-slate-800">
                    <th className="py-2 pr-3">Sector</th>
                    <th className="py-2 px-2">Quadrant</th>
                    <th className="py-2 px-2 text-right">1D %</th>
                    <th className="py-2 px-2 text-right">5D %</th>
                    <th className="py-2 px-2 text-right">1M %</th>
                    <th className="py-2 px-2 text-right">RS vs NIFTY (1M)</th>
                    <th className="py-2 pl-3">Top Constituents</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {(pulse.sectorRotation || []).map((s: any) => (
                    <tr key={s.symbol} className="hover:bg-slate-800/30">
                      <td className="py-2 pr-3 font-bold text-white">{s.name}</td>
                      <td className="py-2 px-2">
                        <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${quadStyle(s.quadrant)}`}>
                          {s.quadrant}
                        </span>
                      </td>
                      <td className={`py-2 px-2 text-right font-semibold ${s.ret1d >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                        {s.ret1d >= 0 ? `+${s.ret1d}` : s.ret1d}%
                      </td>
                      <td className={`py-2 px-2 text-right font-semibold ${s.ret5d >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                        {s.ret5d >= 0 ? `+${s.ret5d}` : s.ret5d}%
                      </td>
                      <td className={`py-2 px-2 text-right font-semibold ${s.ret1m >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                        {s.ret1m >= 0 ? `+${s.ret1m}` : s.ret1m}%
                      </td>
                      <td className={`py-2 px-2 text-right font-extrabold ${s.rsVsNifty1m >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>
                        {s.rsVsNifty1m >= 0 ? `+${s.rsVsNifty1m}` : s.rsVsNifty1m}%
                      </td>
                      <td className="py-2 pl-3 text-[11px] text-slate-400">{s.leadStocks}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      ) : null}

      {/* Smart Position Sizer + Tax & Risk Audit Side-by-Side */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {/* Interactive Smart Position Sizer */}
        <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4 space-y-3">
          <h3 className="text-sm font-bold text-white flex items-center gap-2">
            <Calculator className="w-4 h-4 text-sky-400" />
            Smart Position Sizer &amp; Exact Charge Breakeven
          </h3>
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5 text-xs">
            <label className="space-y-1">
              <span className="text-[10px] text-slate-400">Capital (₹)</span>
              <input type="number" value={cap} onChange={(e) => setCap(Number(e.target.value))}
                className="w-full bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-1.5 text-white" />
            </label>
            <label className="space-y-1">
              <span className="text-[10px] text-slate-400">Risk / Trade (%)</span>
              <input type="number" step="0.25" value={riskPct} onChange={(e) => setRiskPct(Number(e.target.value))}
                className="w-full bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-1.5 text-white" />
            </label>
            <label className="space-y-1">
              <span className="text-[10px] text-slate-400">Product</span>
              <select value={product} onChange={(e) => setProduct(e.target.value as any)}
                className="w-full bg-slate-900 border border-slate-700 rounded-lg px-2 py-1.5 text-white">
                <option value="CNC">CNC Delivery</option>
                <option value="MIS">MIS Intraday (5x)</option>
                <option value="FO_OPT">F&amp;O Options</option>
                <option value="FO_FUT">F&amp;O Futures</option>
              </select>
            </label>
            <label className="space-y-1">
              <span className="text-[10px] text-slate-400">Entry (₹)</span>
              <input type="number" value={entry} onChange={(e) => setEntry(Number(e.target.value))}
                className="w-full bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-1.5 text-white" />
            </label>
            <label className="space-y-1">
              <span className="text-[10px] text-slate-400">Stop Loss (₹)</span>
              <input type="number" value={sl} onChange={(e) => setSl(Number(e.target.value))}
                className="w-full bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-1.5 text-white" />
            </label>
            <label className="space-y-1">
              <span className="text-[10px] text-slate-400">Target (₹)</span>
              <input type="number" value={target} onChange={(e) => setTarget(Number(e.target.value))}
                className="w-full bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-1.5 text-white" />
            </label>
          </div>
          <div className="flex items-center gap-2">
            {product.startsWith('FO') && (
              <label className="flex items-center gap-2 text-xs text-slate-400">
                Lot Size:
                <input type="number" value={lotSize} onChange={(e) => setLotSize(Number(e.target.value))}
                  className="w-20 bg-slate-900 border border-slate-700 rounded-lg px-2 py-1 text-white" />
              </label>
            )}
            <button onClick={runSizer} disabled={calcLoading}
              className="ml-auto px-4 py-1.5 rounded-xl bg-sky-500 hover:bg-sky-400 text-slate-950 font-bold text-xs cursor-pointer">
              {calcLoading ? 'Calculating…' : 'Calculate Safe Qty'}
            </button>
          </div>

          {plan && (
            <div className="space-y-2.5 pt-2 border-t border-slate-800">
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
                <div className="bg-slate-900 rounded-xl p-2.5 border border-slate-800">
                  <div className="text-[10px] text-slate-400">Recommended Qty</div>
                  <div className="text-base font-black text-sky-300">
                    {plan.quantity}{plan.lots > 0 ? ` (${plan.lots} lot)` : ''}
                  </div>
                </div>
                <div className="bg-slate-900 rounded-xl p-2.5 border border-slate-800">
                  <div className="text-[10px] text-slate-400">Margin Needed</div>
                  <div className="text-sm font-extrabold text-white">{formatINR(plan.marginRequired)}</div>
                  <div className="text-[10px] text-slate-500">{plan.capitalUsedPct}% of capital</div>
                </div>
                <div className="bg-slate-900 rounded-xl p-2.5 border border-slate-800">
                  <div className="text-[10px] text-slate-400">Breakeven</div>
                  <div className="text-sm font-extrabold text-amber-300">₹{plan.breakevenPrice}</div>
                  <div className="text-[10px] text-slate-500">Tax/fee: ₹{plan.roundTripCharges}</div>
                </div>
                <div className="bg-slate-900 rounded-xl p-2.5 border border-slate-800">
                  <div className="text-[10px] text-slate-400">Net R:R</div>
                  <div className={`text-base font-black ${plan.netRR >= 1.8 ? 'text-emerald-400' : plan.netRR >= 1.4 ? 'text-amber-300' : 'text-rose-400'}`}>
                    {plan.netRR}:1
                  </div>
                  <div className="text-[10px] text-slate-500">Risk {plan.actualRiskPct}%</div>
                </div>
              </div>
              <div className="flex justify-between text-[11px] bg-slate-900/60 rounded-xl px-3 py-2 border border-slate-800">
                <span className="text-emerald-400">Net Profit at Target: <b>+{formatINR(plan.netProfit)}</b></span>
                <span className="text-rose-400">Net Loss at SL: <b>-{formatINR(plan.netLoss)}</b></span>
              </div>
              {plan.warnings?.length > 0 && (
                <div className="space-y-1">
                  {plan.warnings.map((w: string, i: number) => (
                    <div key={i} className="text-[11px] text-amber-300 flex items-start gap-1.5">
                      <AlertTriangle className="w-3.5 h-3.5 shrink-0 mt-0.5" />
                      <span>{w}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>

        {/* Budget 2024+ Indian Tax & Risk Health (Active Device Portfolio) */}
        <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-white flex items-center gap-2">
              <Receipt className="w-4 h-4 text-emerald-400" />
              Indian Tax Estimator &amp; Harvesting ({tax?.fyLabel || 'FY'})
            </h3>
            {tax && (
              <span className="text-[10px] px-2 py-0.5 rounded-full bg-slate-800 text-slate-300">
                {tax.daysToFyEnd}d to Mar 31
              </span>
            )}
          </div>
          {loadingTax ? (
            <div className="py-10 flex justify-center text-slate-400 text-xs gap-2">
              <Loader2 className="w-4 h-4 animate-spin text-sky-400" /> Auditing your active portfolio…
            </div>
          ) : tax ? (
            <>
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 text-xs">
                <div className="bg-slate-900 rounded-xl p-2.5 border border-slate-800">
                  <div className="text-[10px] text-slate-400">STCG Tax (20%+4%)</div>
                  <div className="text-sm font-extrabold text-rose-300">{formatINR(tax.estimatedStcgTax)}</div>
                  <div className="text-[10px] text-slate-500">Gains: {formatINR(tax.unrealizedStcgGain)}</div>
                </div>
                <div className="bg-slate-900 rounded-xl p-2.5 border border-slate-800">
                  <div className="text-[10px] text-slate-400">₹1.25L LTCG Free</div>
                  <div className="text-sm font-extrabold text-emerald-300">{formatINR(tax.ltcgExemptionRemaining)}</div>
                  <div className="text-[10px] text-slate-500">left this FY</div>
                </div>
                <div className="bg-slate-900 rounded-xl p-2.5 border border-slate-800">
                  <div className="text-[10px] text-slate-400">Tax-Loss Savings</div>
                  <div className="text-sm font-extrabold text-sky-300">{formatINR(tax.potentialHarvestTaxSaved)}</div>
                  <div className="text-[10px] text-slate-500">if harvested</div>
                </div>
              </div>
              <div className="bg-slate-900/70 rounded-xl p-3 border border-slate-800 text-[11px] flex flex-wrap justify-between gap-2">
                <span>Diversification: <b className="text-white">{tax.concentration?.diversificationLabel}</b> (HHI {tax.concentration?.hhi})</span>
                <span>Top Stock: <b className="text-amber-300">{tax.concentration?.topStock} ({tax.concentration?.topStockPct}%)</b></span>
                <span>Top Sector: <b className="text-sky-300">{tax.concentration?.topSector} ({tax.concentration?.topSectorPct}%)</b></span>
              </div>
              {tax.taxLossCandidates?.length > 0 && (
                <div className="space-y-1">
                  <div className="text-[10px] uppercase tracking-wider text-slate-400 font-bold">Top Loss-Harvesting Candidates</div>
                  <div className="space-y-1 max-h-36 overflow-y-auto">
                    {tax.taxLossCandidates.map((h: any) => (
                      <div key={h.symbol} className="flex items-center justify-between text-xs bg-slate-900/50 rounded-lg px-2.5 py-1.5 border border-slate-800/70">
                        <span className="font-bold text-white">{h.short}</span>
                        <span className="text-rose-400">{formatINR(h.unrealizedLoss)}</span>
                        <span className="text-[10px] text-emerald-300">~{formatINR(h.estTaxSaved)} tax offset</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
              <p className="text-[10px] text-slate-500">{tax.note}</p>
            </>
          ) : (
            <p className="text-xs text-slate-400">Upload or open your portfolio to compute STCG/LTCG tax estimates.</p>
          )}
        </div>
      </div>

      {/* First-Time Trader Guardrails & Macro Calendar */}
      {pulse && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4 space-y-2.5">
            <h3 className="text-sm font-bold text-white flex items-center gap-2">
              <ShieldCheck className="w-4 h-4 text-amber-400" />
              Essential Indian Market &amp; F&amp;O Rules
            </h3>
            <div className="space-y-2">
              {(pulse.guardrails || []).map((g: any, i: number) => (
                <div key={i} className="bg-slate-900/70 border border-slate-800 rounded-xl p-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-bold text-white">{g.title}</span>
                    <span className={`text-[9px] px-1.5 py-0.5 rounded font-bold ${
                      g.severity === 'HIGH' ? 'bg-rose-500/20 text-rose-300' :
                      g.severity === 'MEDIUM' ? 'bg-amber-500/20 text-amber-300' : 'bg-sky-500/20 text-sky-300'
                    }`}>
                      {g.category} · {g.severity}
                    </span>
                  </div>
                  <p className="text-[11px] text-slate-400 mt-1 leading-snug">{g.detail}</p>
                </div>
              ))}
            </div>
          </div>

          <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4 space-y-2.5">
            <h3 className="text-sm font-bold text-white flex items-center gap-2">
              <Calendar className="w-4 h-4 text-sky-400" />
              Key Indian Macro &amp; Volatility Events
            </h3>
            <div className="space-y-2">
              {(pulse.macroCalendar || []).map((ev: any, i: number) => (
                <div key={i} className="bg-slate-900/70 border border-slate-800 rounded-xl p-3">
                  <div className="flex flex-wrap items-center justify-between gap-1">
                    <span className="text-xs font-bold text-white">{ev.event}</span>
                    <span className="text-[10px] text-sky-300 font-semibold">{ev.frequency}</span>
                  </div>
                  <p className="text-[11px] text-slate-400 mt-1">Impacts: {ev.affects}</p>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
