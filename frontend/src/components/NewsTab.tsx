import React, { useEffect, useState } from 'react';
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from 'recharts';
import { ExternalLink, KeyRound, Loader2, RefreshCw, Search } from 'lucide-react';
import { api } from '../api';
import type { NewsResponse } from '../types';
import { sentimentBadgeClass, shortSym } from '../utils/format';

const FILTERS = [
  { label: 'All India Market', symbol: '' },
  { label: 'TCS', symbol: 'TCS.NS' },
  { label: 'INFY', symbol: 'INFY.NS' },
  { label: 'ICICIBANK', symbol: 'ICICIBANK.NS' },
  { label: 'NESTLEIND', symbol: 'NESTLEIND.NS' },
  { label: 'RELIANCE', symbol: 'RELIANCE.NS' },
  { label: 'HDFCBANK', symbol: 'HDFCBANK.NS' },
];

export const NewsTab: React.FC = () => {
  const [data, setData] = useState<NewsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [activeSym, setActiveSym] = useState('');
  const [q, setQ] = useState('');
  const [showKeys, setShowKeys] = useState(false);
  const [newsapi, setNewsapi] = useState('');
  const [gnews, setGnews] = useState('');
  const [finnhub, setFinnhub] = useState('');
  const [keyStatus, setKeyStatus] = useState('');

  const [lastAutoAt, setLastAutoAt] = useState<string>('');

  const load = (sym = activeSym, search = q, refresh = false, silent = false) => {
    if (!silent) setLoading(true);
    api
      .news({ symbol: sym || undefined, q: !sym && search ? search : undefined, refresh })
      .then((d) => {
        setData(d);
        setLastAutoAt(new Date().toLocaleTimeString('en-IN', { hour12: false }));
      })
      .catch(() => {})
      .finally(() => {
        if (!silent) setLoading(false);
      });
  };

  useEffect(() => {
    load(activeSym, q, false, false);
    const id = setInterval(() => {
      if (!document.hidden) load(activeSym, q, false, true);
    }, 120000);
    return () => clearInterval(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeSym]);

  const handleSaveKeys = async (e: React.FormEvent) => {
    e.preventDefault();
    await api.saveSettings({
      newsapi: newsapi || undefined,
      gnews: gnews || undefined,
      finnhub: finnhub || undefined,
    });
    setKeyStatus('API keys saved! Refreshing feeds…');
    setShowKeys(false);
    load(activeSym, q, true);
  };

  const pieData = data
    ? [
        { name: 'Bullish', value: data.sentiment.bullishCount, color: '#10b981' },
        { name: 'Neutral', value: data.sentiment.neutralCount, color: '#f59e0b' },
        { name: 'Bearish', value: data.sentiment.bearishCount, color: '#ef4444' },
      ].filter((x) => x.value > 0)
    : [];

  return (
    <div className="space-y-4">
      <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4 flex flex-col lg:flex-row lg:items-center gap-3">
        <div className="flex flex-wrap gap-1.5 flex-1">
          {FILTERS.map((f) => (
            <button
              key={f.label}
              onClick={() => {
                setActiveSym(f.symbol);
                setQ('');
              }}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium cursor-pointer transition ${
                activeSym === f.symbol ? 'bg-sky-500 text-slate-950 font-semibold' : 'bg-slate-900 border border-slate-800 text-slate-300 hover:border-slate-600'
              }`}
            >
              {f.label}
            </button>
          ))}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            setActiveSym('');
            load('', q, true);
          }}
          className="flex gap-2"
        >
          <div className="relative">
            <Search className="w-3.5 h-3.5 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Topic (e.g. RBI, SEBI, FII)..."
              className="bg-slate-900 border border-slate-700 rounded-xl pl-8 pr-3 py-1.5 text-xs text-white focus:outline-none focus:border-sky-500"
            />
          </div>
          <button type="button" onClick={() => load(activeSym, q, true, false)} className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 text-[10px] font-mono cursor-pointer" title={`Auto-refreshes every 2 min${lastAutoAt ? ` • Last: ${lastAutoAt}` : ''}`}>
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span className="text-emerald-300/85 hidden sm:inline">Auto 2m{lastAutoAt ? ` · ${lastAutoAt}` : ''}</span>
          </button>
          <button type="button" onClick={() => setShowKeys(!showKeys)} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-indigo-500/20 border border-indigo-500/35 text-indigo-200 text-xs font-medium cursor-pointer">
            <KeyRound className="w-3.5 h-3.5" /> API Keys
          </button>
        </form>
      </div>

      {keyStatus && <div className="text-xs text-emerald-300 px-2">{keyStatus}</div>}

      {showKeys && (
        <form onSubmit={handleSaveKeys} className="bg-[#0e192d] border border-indigo-500/35 rounded-2xl p-4 space-y-3">
          <p className="text-xs text-slate-300">
            Live Indian market news already works <strong>zero-key</strong> via Economic Times Markets RSS, Moneycontrol RSS &amp; Google News India RSS. Optionally add API keys below to merge additional sources:
          </p>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <input type="password" value={newsapi} onChange={(e) => setNewsapi(e.target.value)} placeholder="NEWSAPI_KEY (newsapi.org)" className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white" />
            <input type="password" value={gnews} onChange={(e) => setGnews(e.target.value)} placeholder="GNEWS_KEY (gnews.io)" className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white" />
            <input type="password" value={finnhub} onChange={(e) => setFinnhub(e.target.value)} placeholder="FINNHUB_KEY (finnhub.io)" className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white" />
          </div>
          <button type="submit" className="px-4 py-2 rounded-lg bg-sky-500 text-slate-950 font-semibold text-xs cursor-pointer">Save &amp; Merge Sources</button>
        </form>
      )}

      {loading && (
        <div className="bg-[#0e1626] border border-slate-800 rounded-2xl p-14 flex items-center justify-center gap-3 text-slate-400 text-sm">
          <Loader2 className="w-5 h-5 animate-spin text-sky-400" /> Fetching live Indian financial news feeds…
        </div>
      )}

      {data && !loading && (
        <>
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4 flex items-center gap-4">
              <div className="w-28 h-28 shrink-0">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie data={pieData} dataKey="value" innerRadius={30} outerRadius={48} paddingAngle={3}>
                      {pieData.map((p, i) => <Cell key={i} fill={p.color} />)}
                    </Pie>
                    <Tooltip contentStyle={{ backgroundColor: '#0b1220', borderColor: '#1e293b', borderRadius: 10, fontSize: 11 }} />
                  </PieChart>
                </ResponsiveContainer>
              </div>
              <div>
                <p className="text-xs text-slate-400">Weighted News Sentiment</p>
                <p className="text-2xl font-bold font-mono text-white mt-0.5">
                  {data.sentiment.score >= 0 ? '+' : ''}{data.sentiment.score.toFixed(2)}
                </p>
                <span className={`inline-block mt-1 px-2 py-0.5 rounded-full border text-[11px] font-semibold ${sentimentBadgeClass(data.sentiment.label)}`}>
                  {data.sentiment.label}
                </span>
                <p className="text-[10px] text-slate-400 mt-1.5">
                  {data.sentiment.bullishCount} Bullish · {data.sentiment.neutralCount} Neutral · {data.sentiment.bearishCount} Bearish
                </p>
              </div>
            </div>

            <div className="lg:col-span-2 bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4">
              <div className="flex items-center justify-between mb-2.5">
                <h3 className="text-sm font-semibold text-white">Connected Live News APIs &amp; Feeds</h3>
                <span className="text-[10px] text-slate-500">Updated {data.updatedAt}</span>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
                {data.sources.map((s) => (
                  <div key={s.name} className="bg-slate-900/70 border border-slate-800 rounded-xl p-2.5 flex items-center justify-between text-xs">
                    <div className="min-w-0">
                      <p className="font-medium text-slate-200 truncate">{s.name}</p>
                      <p className="text-[10px] text-slate-500">
                        {s.status === 'live' ? `${s.count} articles · ${s.latencyMs}ms` : s.status === 'optional' ? s.note : s.error || 'Error'}
                      </p>
                    </div>
                    <span className={`px-2 py-0.5 rounded-full text-[9px] font-bold uppercase shrink-0 ${
                      s.status === 'live' ? 'bg-emerald-500/15 text-emerald-300' : s.status === 'optional' ? 'bg-slate-800 text-slate-400' : 'bg-rose-500/15 text-rose-300'
                    }`}>
                      {s.status}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3.5">
            {data.articles.map((a) => (
              <a
                key={a.id}
                href={a.link}
                target="_blank"
                rel="noreferrer"
                className="bg-[#0e1626] hover:bg-[#131e33] border border-slate-800/90 hover:border-slate-700 rounded-2xl p-4 transition flex flex-col justify-between gap-2.5"
              >
                <div className="space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[10px] font-medium text-sky-400 truncate">{a.source}</span>
                    <span className={`text-[10px] font-semibold px-2 py-0.5 rounded-full border shrink-0 ${sentimentBadgeClass(a.sentimentLabel)}`}>
                      {a.sentimentLabel} ({a.sentimentScore >= 0 ? '+' : ''}{a.sentimentScore.toFixed(2)})
                    </span>
                  </div>
                  <h4 className="text-xs font-semibold text-white leading-snug">{a.title}</h4>
                  {a.summary && <p className="text-[11px] text-slate-400 leading-relaxed line-clamp-2">{a.summary}</p>}
                </div>

                <div className="flex items-center justify-between gap-2 pt-2 border-t border-slate-800/70">
                  <div className="flex flex-wrap gap-1">
                    {a.tickers.map((t) => (
                      <span key={t} className="text-[9px] font-mono px-1.5 py-0.5 rounded bg-slate-800 text-slate-300">
                        {shortSym(t)}
                      </span>
                    ))}
                    {a.keywords.slice(0, 2).map((kw) => (
                      <span key={kw} className="text-[9px] px-1.5 py-0.5 rounded bg-slate-900 text-slate-500 italic">
                        {kw}
                      </span>
                    ))}
                  </div>
                  <div className="flex items-center gap-1 text-[10px] text-slate-500 shrink-0">
                    <span>{a.publishedAt.split(',')[0]}</span>
                    <ExternalLink className="w-3 h-3" />
                  </div>
                </div>
              </a>
            ))}
          </div>
        </>
      )}
    </div>
  );
};
