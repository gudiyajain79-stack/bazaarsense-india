import React, { useEffect, useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { CheckCircle2, Loader2 } from 'lucide-react';
import { api } from '../api';
import type { ComparisonResponse } from '../types';
import { formatINR, formatPct, toneClass } from '../utils/format';

const BAR_COLORS: Record<string, string> = {
  'Savings 3%': '#64748b',
  'Bank FD 7%': '#f59e0b',
  'PPF 7.1%': '#eab308',
  'NIFTY 50': '#a855f7',
  TCS: '#38bdf8',
  INFY: '#0ea5e9',
  ICICIBANK: '#10b981',
  NESTLEIND: '#ec4899',
  RELIANCE: '#fb923c',
};

export const ComparisonTab: React.FC = () => {
  const [amount, setAmount] = useState(100000);
  const [data, setData] = useState<ComparisonResponse | null>(null);
  const [loading, setLoading] = useState(true);

  const load = (amt: number) => {
    setLoading(true);
    api.comparison(amt).then(setData).finally(() => setLoading(false));
  };

  useEffect(() => {
    load(amount);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const keys = data
    ? [
        ...data.fixedIncome.map((f) => f.short),
        ...data.equities.map((e) => e.short),
      ]
    : [];

  return (
    <div className="space-y-4">
      <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4 flex flex-col md:flex-row md:items-center md:justify-between gap-3">
        <div>
          <h2 className="text-base font-bold text-white">Investment Comparison Report (Upgraded from Reference Excel)</h2>
          <p className="text-xs text-slate-400">
            Compares Indian blue-chips vs NIFTY 50 vs Savings (3%), Bank FD (7%) &amp; PPF (7.1%) with true compound interest
          </p>
        </div>
        <div className="flex items-center gap-2">
          <label className="text-xs text-slate-400">Amount (₹)</label>
          <input
            type="number"
            min="1000"
            step="10000"
            value={amount}
            onChange={(e) => setAmount(Number(e.target.value))}
            className="w-32 bg-slate-900 border border-slate-700 rounded-xl px-3 py-1.5 text-xs font-mono text-white"
          />
          <button onClick={() => load(amount)} className="px-3.5 py-1.5 rounded-xl bg-sky-500 text-slate-950 font-semibold text-xs cursor-pointer">
            Recalculate
          </button>
        </div>
      </div>

      {data && (
        <div className="bg-emerald-500/8 border border-emerald-500/25 rounded-2xl p-4 space-y-1.5">
          <p className="text-xs font-semibold text-emerald-300">Data Accuracy Bugs Fixed from Reference Repository:</p>
          {data.fixesApplied.map((f, i) => (
            <p key={i} className="text-[11px] text-emerald-100/90 flex items-center gap-2">
              <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0" /> {f}
            </p>
          ))}
        </div>
      )}

      {loading && (
        <div className="bg-[#0e1626] border border-slate-800 rounded-2xl p-14 flex items-center justify-center gap-3 text-slate-400 text-sm">
          <Loader2 className="w-5 h-5 animate-spin text-sky-400" /> Loading 5-year historical NSE data…
        </div>
      )}

      {data && !loading && (
        <>
          <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4">
            <h3 className="text-sm font-semibold text-white mb-3">Today's Value of {formatINR(data.amount, 0)} Invested Across Horizons</h3>
            <div className="h-[340px]">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.chartData}>
                  <CartesianGrid stroke="#172236" strokeDasharray="3 3" />
                  <XAxis dataKey="horizon" tick={{ fill: '#cbd5e1', fontSize: 12 }} />
                  <YAxis tick={{ fill: '#94a3b8', fontSize: 11 }} tickFormatter={(v) => `₹${(v / 1000).toFixed(0)}k`} width={60} />
                  <Tooltip
                    contentStyle={{ backgroundColor: '#0b1220', borderColor: '#1e293b', borderRadius: 12, fontSize: 11 }}
                    formatter={(v: unknown, name: unknown) => [formatINR(Number(v), 0), String(name)]}
                  />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  {keys.map((k) => (
                    <Bar key={k} dataKey={k} fill={BAR_COLORS[k] || '#38bdf8'} radius={[4, 4, 0, 0]} />
                  ))}
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-xs font-mono">
                <thead className="bg-slate-900/70 text-[10px] text-slate-400 uppercase tracking-wider font-sans">
                  <tr>
                    <th className="text-left px-4 py-3">Asset / Instrument</th>
                    <th className="text-right px-3 py-3">Current Price</th>
                    {data.horizons.map((h) => (
                      <th key={h} className="text-right px-3 py-3">{h} Value (CAGR)</th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {data.equities.map((e) => (
                    <tr key={e.symbol} className="hover:bg-slate-800/35">
                      <td className="px-4 py-3 font-sans">
                        <div className="font-semibold text-white">{e.short}</div>
                        <div className="text-[10px] text-slate-400">{e.name}</div>
                      </td>
                      <td className="px-3 py-3 text-right text-slate-200">{formatINR(e.currentPrice)}</td>
                      {data.horizons.map((h) => (
                        <td key={h} className="px-3 py-3 text-right">
                          <div className="text-white font-semibold">{formatINR(e.values[h], 0)}</div>
                          <div className={`text-[10px] ${toneClass(e.cagrPct[h])}`}>{formatPct(e.cagrPct[h], 1)}/yr</div>
                        </td>
                      ))}
                    </tr>
                  ))}
                  {data.fixedIncome.map((f) => (
                    <tr key={f.short} className="bg-slate-900/40">
                      <td className="px-4 py-3 font-sans">
                        <div className="font-semibold text-amber-300">{f.name}</div>
                        <div className="text-[10px] text-slate-500">Fixed-income benchmark</div>
                      </td>
                      <td className="px-3 py-3 text-right text-slate-500">—</td>
                      {data.horizons.map((h) => (
                        <td key={h} className="px-3 py-3 text-right">
                          <div className="text-amber-200">{formatINR(f.values[h], 0)}</div>
                          <div className="text-[10px] text-slate-400">+{f.ratePct}%/yr</div>
                        </td>
                      ))}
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
