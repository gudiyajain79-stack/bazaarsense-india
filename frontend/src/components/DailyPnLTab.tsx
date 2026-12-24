import React, { useEffect, useState } from 'react';
import {
  Area,
  Bar,
  CartesianGrid,
  Cell,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { CalendarDays, Download, Loader2, RefreshCw, TrendingDown, TrendingUp, Wallet } from 'lucide-react';
import { api } from '../api';
import { formatINR, formatSignedINR, toneClass } from '../utils/format';

type Segment = 'ALL' | 'CNC' | 'MIS' | 'FO';

interface Props {
  onAccountChanged?: () => void;
}

export const DailyPnLTab: React.FC<Props> = ({ onAccountChanged }) => {
  const [segment, setSegment] = useState<Segment>('ALL');
  const [data, setData] = useState<any | null>(null);
  const [loading, setLoading] = useState(true);
  const [capBusy, setCapBusy] = useState(false);
  const [eqInput, setEqInput] = useState('100000');
  const [foInput, setFoInput] = useState('200000');
  const [toast, setToast] = useState<string | null>(null);

  const [lastAutoAt, setLastAutoAt] = useState<string>('');

  const load = async (seg = segment, silent = false) => {
    if (!silent) setLoading(true);
    try {
      const res = await api.dailyPnl(seg, 90);
      setData(res);
      setLastAutoAt(new Date().toLocaleTimeString('en-IN', { hour12: false }));
      if (!silent && res?.accounts) {
        setEqInput(String(Math.round(res.accounts.equityCash)));
        setFoInput(String(Math.round(res.accounts.foCash)));
      }
    } catch (e) {
      if (!silent) console.error('Failed to load daily P&L', e);
    } finally {
      if (!silent) setLoading(false);
    }
  };

  useEffect(() => {
    load(segment, false);
    const id = setInterval(() => {
      if (!document.hidden) load(segment, true);
    }, 30000);
    return () => clearInterval(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [segment]);

  const showToast = (msg: string) => {
    setToast(msg);
    setTimeout(() => setToast(null), 3000);
  };

  const updateCapital = async (kind: 'eq' | 'fo', amount: number, mode: 'set_cash' | 'add_cash') => {
    setCapBusy(true);
    try {
      if (kind === 'eq') {
        await api.updateDemoCapital(amount, mode);
        showToast(`Equity demo cash updated (${mode === 'add_cash' ? '+' : 'set '}${formatINR(amount, 0)})`);
      } else {
        await api.optionsUpdateCapital(amount, mode);
        showToast(`F&O demo margin updated (${mode === 'add_cash' ? '+' : 'set '}${formatINR(amount, 0)})`);
      }
      await load(segment);
      onAccountChanged?.();
    } catch (e: any) {
      showToast(e?.response?.data?.detail || 'Update failed');
    } finally {
      setCapBusy(false);
    }
  };

  const exportCsv = () => {
    if (!data?.daily?.length) return;
    const header = ['Date', 'Trades', 'Closed', 'Wins', 'Losses', 'Gross PnL', 'Charges', 'Net PnL', 'CNC Net', 'MIS Net', 'FO Net', 'Cumulative PnL'];
    const rows = data.daily.map((d: any) => [
      d.date, d.tradesCount, d.closedCount, d.winCount, d.lossCount,
      d.grossPnl, d.charges, d.netPnl, d.cncNet, d.misNet, d.foNet, d.cumulativePnl,
    ]);
    const csv = [header.join(','), ...rows.map((r: any[]) => r.join(','))].join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `bazaarsense-daily-pnl-${segment.toLowerCase()}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const heatColor = (cell: any) => {
    if (!cell.hasActivity) return 'bg-slate-800/50 border-slate-800';
    if (cell.netPnl > 2500) return 'bg-emerald-500 border-emerald-400';
    if (cell.netPnl > 0) return 'bg-emerald-600/75 border-emerald-500/70';
    if (cell.netPnl === 0) return 'bg-slate-600/70 border-slate-500';
    if (cell.netPnl > -2500) return 'bg-rose-600/75 border-rose-500/70';
    return 'bg-rose-500 border-rose-400';
  };

  const segTabs: { id: Segment; label: string }[] = [
    { id: 'ALL', label: 'All Trading' },
    { id: 'CNC', label: 'Delivery (CNC)' },
    { id: 'MIS', label: 'Intraday (MIS)' },
    { id: 'FO', label: 'Options / F&O' },
  ];

  const sum = data?.summary;
  const segTotals = data?.segmentTotals;

  return (
    <div className="space-y-4">
      {/* Header + Segment Filter + CSV Export */}
      <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-extrabold text-white flex items-center gap-2">
            <CalendarDays className="w-5 h-5 text-emerald-400" />
            Day-wise Profit &amp; Loss Console (CNC · MIS · F&amp;O)
          </h2>
          <p className="text-xs text-slate-400 mt-0.5">
            Zerodha Console-style daily P&amp;L heatmap, statutory charges, cumulative curve, win rate &amp; demo capital manager
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex bg-slate-900 border border-slate-800 rounded-xl p-1 gap-1">
            {segTabs.map((t) => (
              <button
                key={t.id}
                onClick={() => setSegment(t.id)}
                className={`px-3 py-1.5 rounded-lg text-[11px] font-bold cursor-pointer transition ${
                  segment === t.id ? 'bg-sky-500 text-slate-950' : 'text-slate-400 hover:text-white'
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>
          <button
            onClick={exportCsv}
            disabled={!data?.daily?.length}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-slate-900 border border-slate-700 hover:border-emerald-500/60 text-xs font-semibold text-slate-200 cursor-pointer disabled:opacity-40"
          >
            <Download className="w-3.5 h-3.5 text-emerald-400" />
            Export CSV
          </button>
          <button
            onClick={() => load(segment, false)}
            className="inline-flex items-center gap-1.5 px-2.5 py-2 rounded-xl bg-slate-900 border border-slate-700 hover:border-sky-500/60 text-slate-300 text-[10px] font-mono cursor-pointer"
            title={`Auto-refreshes every 30s${lastAutoAt ? ` • Last: ${lastAutoAt}` : ''}`}
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin text-sky-400' : ''}`} />
            <span className="text-emerald-300/85 hidden sm:inline">Auto 30s{lastAutoAt ? ` · ${lastAutoAt}` : ''}</span>
          </button>
        </div>
      </div>

      {toast && (
        <div className="px-4 py-2 rounded-xl bg-emerald-500/15 border border-emerald-500/35 text-xs text-emerald-300 font-medium">
          {toast}
        </div>
      )}

      {/* Quick Demo Capital / Cash Updater (WITHOUT wiping positions!) */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
        <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-3.5 flex flex-wrap items-center gap-2">
          <Wallet className="w-4 h-4 text-sky-400 shrink-0" />
          <div className="mr-1">
            <div className="text-[10px] text-slate-400 uppercase font-bold">Equity Demo Cash</div>
            <div className="text-sm font-black font-mono text-white">{formatINR(data?.accounts?.equityCash ?? 0, 0)}</div>
          </div>
          <input
            type="number"
            value={eqInput}
            onChange={(e) => setEqInput(e.target.value)}
            className="w-28 bg-slate-900 border border-slate-700 rounded-lg px-2 py-1 text-xs font-mono text-white"
          />
          <button
            disabled={capBusy}
            onClick={() => updateCapital('eq', Number(eqInput) || 0, 'set_cash')}
            className="px-2.5 py-1 rounded-lg bg-sky-500 text-slate-950 font-bold text-[11px] cursor-pointer"
          >
            Set ₹
          </button>
          <button disabled={capBusy} onClick={() => updateCapital('eq', 50000, 'add_cash')} className="px-2 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-emerald-300 font-semibold text-[10px] cursor-pointer">+50K</button>
          <button disabled={capBusy} onClick={() => updateCapital('eq', 100000, 'add_cash')} className="px-2 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-emerald-300 font-semibold text-[10px] cursor-pointer">+1L</button>
          <button disabled={capBusy} onClick={() => updateCapital('eq', 500000, 'add_cash')} className="px-2 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-emerald-300 font-semibold text-[10px] cursor-pointer">+5L</button>
        </div>
        <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-3.5 flex flex-wrap items-center gap-2">
          <Wallet className="w-4 h-4 text-purple-400 shrink-0" />
          <div className="mr-1">
            <div className="text-[10px] text-slate-400 uppercase font-bold">F&amp;O Demo Margin</div>
            <div className="text-sm font-black font-mono text-white">{formatINR(data?.accounts?.foCash ?? 0, 0)}</div>
          </div>
          <input
            type="number"
            value={foInput}
            onChange={(e) => setFoInput(e.target.value)}
            className="w-28 bg-slate-900 border border-slate-700 rounded-lg px-2 py-1 text-xs font-mono text-white"
          />
          <button
            disabled={capBusy}
            onClick={() => updateCapital('fo', Number(foInput) || 0, 'set_cash')}
            className="px-2.5 py-1 rounded-lg bg-purple-500 text-white font-bold text-[11px] cursor-pointer"
          >
            Set ₹
          </button>
          <button disabled={capBusy} onClick={() => updateCapital('fo', 100000, 'add_cash')} className="px-2 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-emerald-300 font-semibold text-[10px] cursor-pointer">+1L</button>
          <button disabled={capBusy} onClick={() => updateCapital('fo', 200000, 'add_cash')} className="px-2 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-emerald-300 font-semibold text-[10px] cursor-pointer">+2L</button>
          <button disabled={capBusy} onClick={() => updateCapital('fo', 500000, 'add_cash')} className="px-2 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-emerald-300 font-semibold text-[10px] cursor-pointer">+5L</button>
        </div>
      </div>

      {loading && !data ? (
        <div className="h-[35vh] flex flex-col items-center justify-center gap-2 text-slate-400">
          <Loader2 className="w-7 h-7 animate-spin text-sky-400" />
          <span className="text-xs">Computing day-wise P&amp;L across CNC, MIS &amp; F&amp;O…</span>
        </div>
      ) : data && sum ? (
        <>
          {/* Segment Comparison Cards */}
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
            {(['ALL', 'CNC', 'MIS', 'FO'] as Segment[]).map((s) => {
              const st = segTotals[s];
              const active = segment === s;
              const title = s === 'ALL' ? 'Combined (All)' : s === 'CNC' ? 'Delivery (CNC)' : s === 'MIS' ? 'Intraday (MIS)' : 'Options & F&O';
              return (
                <button
                  key={s}
                  onClick={() => setSegment(s)}
                  className={`text-left rounded-2xl p-3.5 border transition cursor-pointer ${
                    active ? 'bg-slate-900 border-sky-500/70 shadow-md shadow-sky-500/10' : 'bg-[#0e1626] border-slate-800/90 hover:border-slate-700'
                  }`}
                >
                  <div className="flex items-center justify-between text-[11px] text-slate-400">
                    <span className="font-bold">{title}</span>
                    <span>{st.closedCount} closed</span>
                  </div>
                  <div className={`text-lg font-black font-mono mt-1 ${toneClass(st.totalPnl)}`}>
                    {formatSignedINR(st.totalPnl, 0)}
                  </div>
                  <div className="text-[10px] text-slate-400 mt-1 flex flex-wrap gap-x-2">
                    <span>Real: <b className={toneClass(st.netRealized)}>{formatSignedINR(st.netRealized, 0)}</b></span>
                    <span>MTM: <b className={toneClass(st.openMtm)}>{formatSignedINR(st.openMtm, 0)}</b></span>
                  </div>
                  <div className="text-[10px] text-slate-500 mt-0.5">
                    Charges: ₹{Math.round(st.charges).toLocaleString('en-IN')} · WR {st.winRatePct}%
                  </div>
                </button>
              );
            })}
          </div>

          {/* Pro Trader KPI Strip */}
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2.5 text-xs">
            <div className="bg-[#0e1626] border border-slate-800 rounded-xl p-3">
              <div className="text-[10px] text-slate-400">Net Realised</div>
              <div className={`text-base font-extrabold font-mono ${toneClass(sum.netRealized)}`}>{formatSignedINR(sum.netRealized, 0)}</div>
            </div>
            <div className="bg-[#0e1626] border border-slate-800 rounded-xl p-3">
              <div className="text-[10px] text-slate-400">Win Rate (W / L)</div>
              <div className="text-base font-extrabold font-mono text-white">{sum.winRatePct}%</div>
              <div className="text-[10px] text-slate-500">{sum.winCount}W / {sum.lossCount}L</div>
            </div>
            <div className="bg-[#0e1626] border border-slate-800 rounded-xl p-3">
              <div className="text-[10px] text-slate-400">Profit Factor</div>
              <div className={`text-base font-extrabold font-mono ${sum.profitFactor >= 1.5 ? 'text-emerald-400' : sum.profitFactor >= 1 ? 'text-amber-300' : 'text-rose-400'}`}>
                {sum.profitFactor >= 99 ? '∞' : sum.profitFactor}
              </div>
              <div className="text-[10px] text-slate-500">Exp {formatSignedINR(sum.expectancyInr, 0)}</div>
            </div>
            <div className="bg-[#0e1626] border border-slate-800 rounded-xl p-3">
              <div className="text-[10px] text-slate-400">Max Drawdown</div>
              <div className="text-base font-extrabold font-mono text-rose-400">{formatINR(sum.maxDrawdownInr, 0)}</div>
              <div className="text-[10px] text-slate-500">{sum.greenDays}G / {sum.redDays}R days</div>
            </div>
            <div className="bg-[#0e1626] border border-slate-800 rounded-xl p-3">
              <div className="text-[10px] text-slate-400">Best Day</div>
              <div className="text-base font-extrabold font-mono text-emerald-400 flex items-center gap-1">
                <TrendingUp className="w-3.5 h-3.5" />
                {sum.bestDay ? formatSignedINR(sum.bestDay.netPnl, 0) : '—'}
              </div>
              <div className="text-[10px] text-slate-500">{sum.bestDay?.date || 'no closed trades'}</div>
            </div>
            <div className="bg-[#0e1626] border border-slate-800 rounded-xl p-3">
              <div className="text-[10px] text-slate-400">Worst Day</div>
              <div className="text-base font-extrabold font-mono text-rose-400 flex items-center gap-1">
                <TrendingDown className="w-3.5 h-3.5" />
                {sum.worstDay ? formatSignedINR(sum.worstDay.netPnl, 0) : '—'}
              </div>
              <div className="text-[10px] text-slate-500">{sum.worstDay?.date || 'no closed trades'}</div>
            </div>
          </div>

          {/* 90-Day Zerodha Console Calendar Heatmap */}
          <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
              <div>
                <h3 className="text-sm font-bold text-white">90-Day P&amp;L Calendar Heatmap ({segment})</h3>
                <p className="text-[11px] text-slate-400">Hover any day to inspect trades, statutory charges &amp; net P&amp;L</p>
              </div>
              <div className="flex items-center gap-1.5 text-[10px] text-slate-400">
                <span>Loss</span>
                <span className="w-3 h-3 rounded-sm bg-rose-500" />
                <span className="w-3 h-3 rounded-sm bg-rose-600/75" />
                <span className="w-3 h-3 rounded-sm bg-slate-800/60" />
                <span className="w-3 h-3 rounded-sm bg-emerald-600/75" />
                <span className="w-3 h-3 rounded-sm bg-emerald-500" />
                <span>Profit</span>
              </div>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {(data.heatmap || []).map((cell: any) => (
                <div
                  key={cell.date}
                  title={`${cell.date}: Net ${formatSignedINR(cell.netPnl, 0)} · Charges ₹${cell.charges} · ${cell.tradesCount} trades`}
                  className={`w-6 h-6 sm:w-7 sm:h-7 rounded-md border flex items-center justify-center text-[8px] font-bold text-white/90 transition hover:scale-110 ${heatColor(cell)}`}
                >
                  {cell.hasActivity ? (cell.netPnl >= 0 ? '+' : '−') : ''}
                </div>
              ))}
            </div>
          </div>

          {/* Daily Net P&L Bar + Cumulative Curve */}
          <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4">
            <h3 className="text-sm font-bold text-white mb-2">Daily Net P&amp;L &amp; Cumulative Curve (₹)</h3>
            {data.chartSeries?.length > 0 ? (
              <div className="h-[250px]">
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={data.chartSeries}>
                    <CartesianGrid stroke="#172236" strokeDasharray="3 3" />
                    <XAxis dataKey="date" tick={{ fill: '#94a3b8', fontSize: 10 }} />
                    <YAxis tick={{ fill: '#94a3b8', fontSize: 10 }} width={58} />
                    <Tooltip
                      contentStyle={{ backgroundColor: '#0b1220', borderColor: '#1e293b', borderRadius: 10, fontSize: 11 }}
                      formatter={(v: unknown, name: unknown) => [formatSignedINR(Number(v), 2), String(name)]}
                    />
                    <ReferenceLine y={0} stroke="#475569" />
                    <Bar dataKey="netPnl" name="Daily Net P&L" radius={[4, 4, 0, 0]}>
                      {data.chartSeries.map((row: any, i: number) => (
                        <Cell key={i} fill={row.netPnl >= 0 ? '#10b981' : '#ef4444'} />
                      ))}
                    </Bar>
                    <Area type="monotone" dataKey="cumulativePnl" name="Cumulative" fill="#38bdf822" stroke="none" />
                    <Line type="monotone" dataKey="cumulativePnl" name="Cumulative P&L" stroke="#38bdf8" strokeWidth={2} dot={{ r: 2.5 }} />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <p className="text-xs text-slate-500 text-center py-10">No closed trades recorded yet for {segment}. Execute or square off a paper trade to build your curve!</p>
            )}
          </div>

          {/* Day-wise Ledger Table */}
          <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl overflow-hidden">
            <div className="p-4 border-b border-slate-800 flex items-center justify-between">
              <h3 className="text-sm font-semibold text-white">Day-wise P&amp;L Breakdown Ledger ({data.daily.length} active days)</h3>
              <span className="text-[11px] text-slate-400">Net of STT, GST, Stamp, SEBI &amp; Exchange charges</span>
            </div>
            {data.daily.length === 0 ? (
              <p className="text-xs text-slate-500 text-center py-10">No activity recorded yet.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-xs font-mono">
                  <thead className="bg-slate-900/70 text-[10px] text-slate-400 uppercase font-sans">
                    <tr>
                      <th className="text-left px-4 py-2.5">Date</th>
                      <th className="text-right px-3 py-2.5">Trades (W/L)</th>
                      <th className="text-right px-3 py-2.5">CNC Net</th>
                      <th className="text-right px-3 py-2.5">MIS Net</th>
                      <th className="text-right px-3 py-2.5">F&amp;O Net</th>
                      <th className="text-right px-3 py-2.5">Gross P&amp;L</th>
                      <th className="text-right px-3 py-2.5">Charges</th>
                      <th className="text-right px-3 py-2.5">Net P&amp;L</th>
                      <th className="text-right px-4 py-2.5">Cumulative</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60">
                    {data.daily.map((d: any) => (
                      <tr key={d.date} className="hover:bg-slate-800/30">
                        <td className="px-4 py-2.5 font-semibold text-white whitespace-nowrap">{d.date}</td>
                        <td className="px-3 py-2.5 text-right text-slate-300">{d.tradesCount} ({d.winCount}W/{d.lossCount}L)</td>
                        <td className={`px-3 py-2.5 text-right ${toneClass(d.cncNet)}`}>{d.cncNet ? formatSignedINR(d.cncNet, 0) : '—'}</td>
                        <td className={`px-3 py-2.5 text-right ${toneClass(d.misNet)}`}>{d.misNet ? formatSignedINR(d.misNet, 0) : '—'}</td>
                        <td className={`px-3 py-2.5 text-right ${toneClass(d.foNet)}`}>{d.foNet ? formatSignedINR(d.foNet, 0) : '—'}</td>
                        <td className={`px-3 py-2.5 text-right ${toneClass(d.grossPnl)}`}>{formatSignedINR(d.grossPnl, 0)}</td>
                        <td className="px-3 py-2.5 text-right text-amber-300">{formatINR(d.charges, 2)}</td>
                        <td className={`px-3 py-2.5 text-right font-bold ${toneClass(d.netPnl)}`}>{formatSignedINR(d.netPnl, 2)}</td>
                        <td className={`px-4 py-2.5 text-right font-semibold ${toneClass(d.cumulativePnl)}`}>{formatSignedINR(d.cumulativePnl, 0)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      ) : null}
    </div>
  );
};
