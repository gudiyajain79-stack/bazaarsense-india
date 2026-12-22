import React, { useRef, useState } from 'react';
import {
  Camera,
  CheckCircle2,
  Loader2,
  Plus,
  Scissors,
  ShieldCheck,
  Sparkles,
  Trash2,
  TrendingDown,
  TrendingUp,
  Upload,
} from 'lucide-react';
import { api } from '../api';
import type { DetectedHolding, ScreenshotAnalysisResponse } from '../types';
import { formatINR, formatPct, sentimentBadgeClass, toneClass } from '../utils/format';

interface Props {
  onSelectStockChart: (symbol: string) => void;
  onAskAdvisor: (symbol: string) => void;
  onPortfolioUpdated?: () => void;
  onOpenPortfolio?: () => void;
}

const SAMPLE_HOLDINGS: DetectedHolding[] = [
  { symbol: 'SUZLON.NS', short: 'SUZLON', name: 'Suzlon Energy', quantity: 200, avgPrice: 42 },
  { symbol: 'TCS.NS', short: 'TCS', name: 'Tata Consultancy Services', quantity: 10, avgPrice: 2800 },
  { symbol: 'ICICIBANK.NS', short: 'ICICIBANK', name: 'ICICI Bank', quantity: 15, avgPrice: 1480 },
  { symbol: 'CIPLA.NS', short: 'CIPLA', name: 'Cipla Ltd', quantity: 12, avgPrice: 1450 },
  { symbol: 'RELIANCE.NS', short: 'RELIANCE', name: 'Reliance Industries', quantity: 15, avgPrice: 1310 },
];

export const ScreenshotTab: React.FC<Props> = ({ onSelectStockChart, onAskAdvisor, onPortfolioUpdated, onOpenPortfolio }) => {
  const inputRef = useRef<HTMLInputElement>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [scanning, setScanning] = useState(false);
  const [analyzing, setAnalyzing] = useState(false);
  const [ocrNote, setOcrNote] = useState('');
  const [defaultSyncedMsg, setDefaultSyncedMsg] = useState('');
  const [lastFileName, setLastFileName] = useState('Uploaded Portfolio');
  const [lastFileType, setLastFileType] = useState<'image' | 'csv' | 'excel'>('image');
  const [settingDefault, setSettingDefault] = useState(false);
  const [rawPreview, setRawPreview] = useState<string[]>([]);
  const [showRaw, setShowRaw] = useState(false);
  const [holdings, setHoldings] = useState<DetectedHolding[]>([]);
  const [newSym, setNewSym] = useState('');
  const [newQty, setNewQty] = useState(10);
  const [newAvg, setNewAvg] = useState('');
  const [result, setResult] = useState<ScreenshotAnalysisResponse | null>(null);
  const [error, setError] = useState('');

  const handleFile = async (file: File) => {
    setError('');
    setResult(null);
    setDefaultSyncedMsg('');
    setRawPreview([]);
    setShowRaw(false);
    setLastFileName(file.name);
    const isImage = file.type.startsWith('image/') || /\.(png|jpe?g|webp|heic|bmp)$/i.test(file.name);
    setPreviewUrl(isImage ? URL.createObjectURL(file) : null);
    setScanning(true);
    setOcrNote('');
    try {
      const scan = await api.scanScreenshot(file);
      setHoldings(scan.detected);
      setRawPreview(scan.rawLinesPreview || []);
      if (scan.fileType) setLastFileType(scan.fileType);
      setOcrNote(
        scan.detectedCount > 0
          ? `Found ${scan.detectedCount} stock(s) from "${file.name}" (${scan.ocrEngine}). Review below or add any missing share.`
          : `Read ${scan.rawLineCount} rows/lines from "${file.name}" but couldn't match NSE tickers automatically. Check "Raw Text Read" below or add manually.`
      );
      if (scan.setAsDefaultPortfolio) {
        setDefaultSyncedMsg(
          `"${file.name}" (${scan.detectedCount} stocks) is saved to this device's private profile in Portfolio & More. Other devices keep their own separate profile!`
        );
        onPortfolioUpdated?.();
      }
      if (scan.detected.length > 0) {
        setScanning(false);
        runAnalysis(scan.detected);
      }
    } catch (err: any) {
      setError(err?.response?.data?.detail || err.message || 'Could not read file');
    } finally {
      setScanning(false);
    }
  };

  const handleSetAsDefault = async () => {
    if (!holdings.length) return;
    setSettingDefault(true);
    setError('');
    try {
      await api.setActivePortfolio(holdings, lastFileName, lastFileType);
      setDefaultSyncedMsg(
        `"${lastFileName}" (${holdings.length} stocks) is now your active default portfolio in Portfolio & More — synced across all devices.`
      );
      onPortfolioUpdated?.();
    } catch (err: any) {
      setError(err?.response?.data?.detail || err.message || 'Failed to update default portfolio');
    } finally {
      setSettingDefault(false);
    }
  };

  const runAnalysis = async (list = holdings) => {
    if (!list.length) return;
    setAnalyzing(true);
    setError('');
    try {
      const res = await api.analyzeUploadedHoldings(list);
      setResult(res);
    } catch (err: any) {
      setError(err?.response?.data?.detail || err.message || 'Analysis failed');
    } finally {
      setAnalyzing(false);
    }
  };

  const addManual = (e: React.FormEvent) => {
    e.preventDefault();
    const s = newSym.trim().toUpperCase();
    if (!s) return;
    const updated = [
      ...holdings,
      { symbol: s, short: s.replace('.NS', ''), quantity: Math.max(1, Number(newQty) || 1), avgPrice: Number(newAvg) || null },
    ];
    setHoldings(updated);
    setNewSym('');
    setNewAvg('');
  };

  return (
    <div className="space-y-5 max-w-5xl mx-auto">
      {/* Simple Clean Hero Upload Box */}
      <div
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => {
          e.preventDefault();
          const f = e.dataTransfer.files?.[0];
          if (f) handleFile(f);
        }}
        className="bg-gradient-to-br from-[#0f1c32] to-[#0c1423] border-2 border-dashed border-sky-500/40 hover:border-sky-400/70 rounded-3xl p-6 sm:p-8 text-center transition"
      >
        <input
          ref={inputRef}
          type="file"
          accept="image/*,.xlsx,.xlsm,.csv,.tsv,.txt"
          className="hidden"
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (f) handleFile(f);
            e.target.value = '';
          }}
        />
        <div className="flex flex-col items-center gap-3">
          <div className="w-14 h-14 rounded-2xl bg-sky-500/15 border border-sky-500/35 flex items-center justify-center">
            {scanning ? <Loader2 className="w-7 h-7 text-sky-400 animate-spin" /> : <Camera className="w-7 h-7 text-sky-400" />}
          </div>
          <div>
            <h2 className="text-xl font-bold text-white">Upload Portfolio Screenshot, Excel or CSV</h2>
            <p className="text-xs sm:text-sm text-slate-400 mt-1 max-w-xl mx-auto">
              Accepts <strong className="text-slate-200">PNG/JPG Screenshots, Excel (.xlsx) &amp; CSV (.csv)</strong> from <strong className="text-slate-200">Zerodha Kite, Groww, Upstox, Angel One &amp; INDmoney</strong>. Matches all <strong className="text-sky-300">2,657 NSE stocks</strong> and tells you <span className="text-rose-300 font-semibold">which to SELL</span> and <span className="text-emerald-300 font-semibold">which to HOLD</span>.
            </p>
          </div>
          <div className="flex flex-wrap justify-center gap-2.5 pt-1">
            <button
              onClick={() => inputRef.current?.click()}
              disabled={scanning || analyzing}
              className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-sky-500 hover:bg-sky-400 text-slate-950 font-bold text-sm cursor-pointer transition shadow-lg shadow-sky-500/20"
            >
              <Upload className="w-4 h-4" /> {scanning ? 'Reading File…' : 'Upload Screenshot / Excel / CSV'}
            </button>
            <button
              onClick={() => {
                setPreviewUrl(null);
                setHoldings(SAMPLE_HOLDINGS);
                setOcrNote('Loaded sample Indian portfolio — click any row to edit or review verdicts below.');
                runAnalysis(SAMPLE_HOLDINGS);
              }}
              className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-slate-900 hover:bg-slate-800 border border-slate-700 text-slate-200 text-xs font-semibold cursor-pointer transition"
            >
              <Sparkles className="w-3.5 h-3.5 text-amber-300" /> Try Sample Portfolio
            </button>
          </div>
          {ocrNote && <p className="text-xs text-sky-300 mt-1">{ocrNote}</p>}
          {previewUrl && (
            <img src={previewUrl} alt="Uploaded portfolio preview" className="mt-3 max-h-40 rounded-xl border border-slate-700/80 shadow-md" />
          )}
        </div>
      </div>

      {defaultSyncedMsg && (
        <div className="bg-emerald-500/12 border border-emerald-500/40 text-emerald-200 rounded-2xl p-3.5 text-xs flex flex-wrap items-center justify-between gap-2">
          <span className="flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
            <span>{defaultSyncedMsg}</span>
          </span>
          {onOpenPortfolio && (
            <button
              onClick={onOpenPortfolio}
              className="px-3 py-1.5 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-bold text-[11px] cursor-pointer shrink-0"
            >
              Open Portfolio &amp; Graphs →
            </button>
          )}
        </div>
      )}

      {error && (
        <div className="bg-rose-500/10 border border-rose-500/35 text-rose-200 rounded-2xl p-3.5 text-xs">{error}</div>
      )}

      {/* Editable Detected Holdings Confirmation Bar */}
      {(holdings.length > 0 || ocrNote) && (
        <div className="bg-[#0e1626] border border-slate-800/90 rounded-2xl p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-3">
              <h3 className="text-sm font-semibold text-white">Detected Holdings ({holdings.length}) — Edit if needed</h3>
              {rawPreview.length > 0 && (
                <button
                  type="button"
                  onClick={() => setShowRaw((v) => !v)}
                  className="text-[11px] text-sky-400 hover:text-sky-300 underline cursor-pointer"
                >
                  {showRaw ? 'Hide raw text' : `View raw text read (${rawPreview.length} lines)`}
                </button>
              )}
            </div>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={handleSetAsDefault}
                disabled={settingDefault || !holdings.length}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-sky-500/20 hover:bg-sky-500/30 border border-sky-500/40 disabled:opacity-50 text-sky-200 font-semibold text-xs cursor-pointer transition"
              >
                {settingDefault ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <CheckCircle2 className="w-3.5 h-3.5" />}
                Set as Default Portfolio
              </button>
              <button
                onClick={() => runAnalysis(holdings)}
                disabled={analyzing || !holdings.length}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-emerald-500 hover:bg-emerald-400 disabled:opacity-50 text-slate-950 font-bold text-xs cursor-pointer transition"
              >
                {analyzing ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <ShieldCheck className="w-3.5 h-3.5" />}
                {analyzing ? 'Checking Live Prices…' : 'Check Sell / Hold'}
              </button>
            </div>
          </div>
          {showRaw && (
            <pre className="bg-slate-950 border border-slate-800 rounded-xl p-3 text-[10px] font-mono text-slate-300 max-h-44 overflow-auto whitespace-pre-wrap">
              {rawPreview.join('\n')}
            </pre>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
            {holdings.map((h, i) => (
              <div key={`${h.symbol}-${i}`} className="bg-slate-900/70 border border-slate-800 rounded-xl p-2.5 flex items-center gap-2 text-xs">
                <div className="flex-1 min-w-0">
                  <p className="font-bold text-white font-mono truncate">{h.short || h.symbol.replace('.NS', '')}</p>
                  <div className="flex items-center gap-2 mt-1">
                    <label className="text-[10px] text-slate-400 flex items-center gap-1">
                      Qty
                      <input
                        type="number"
                        min="1"
                        value={h.quantity}
                        onChange={(e) => {
                          const next = [...holdings];
                          next[i] = { ...h, quantity: Math.max(1, Number(e.target.value) || 1) };
                          setHoldings(next);
                        }}
                        className="w-14 bg-slate-950 border border-slate-700 rounded px-1.5 py-0.5 text-[10px] font-mono text-white"
                      />
                    </label>
                    <label className="text-[10px] text-slate-400 flex items-center gap-1">
                      Avg₹
                      <input
                        type="number"
                        placeholder="opt"
                        value={h.avgPrice ?? ''}
                        onChange={(e) => {
                          const next = [...holdings];
                          next[i] = { ...h, avgPrice: e.target.value ? Number(e.target.value) : null };
                          setHoldings(next);
                        }}
                        className="w-16 bg-slate-950 border border-slate-700 rounded px-1.5 py-0.5 text-[10px] font-mono text-white"
                      />
                    </label>
                  </div>
                </div>
                <button
                  onClick={() => setHoldings(holdings.filter((_, idx) => idx !== i))}
                  className="text-slate-500 hover:text-rose-400 cursor-pointer p-1"
                  title="Remove"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            ))}
          </div>

          <form onSubmit={addManual} className="flex flex-wrap gap-2 pt-2 border-t border-slate-800/80">
            <input
              value={newSym}
              onChange={(e) => setNewSym(e.target.value)}
              placeholder="Add missing stock (e.g. INFY)"
              className="flex-1 min-w-[160px] bg-slate-900 border border-slate-700 rounded-lg px-3 py-1.5 text-xs text-white"
            />
            <input
              type="number"
              min="1"
              value={newQty}
              onChange={(e) => setNewQty(Number(e.target.value))}
              placeholder="Qty"
              className="w-20 bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-1.5 text-xs font-mono text-white"
            />
            <input
              type="number"
              placeholder="Avg ₹ (opt)"
              value={newAvg}
              onChange={(e) => setNewAvg(e.target.value)}
              className="w-28 bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-1.5 text-xs font-mono text-white"
            />
            <button type="submit" className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-white cursor-pointer">
              <Plus className="w-3.5 h-3.5" /> Add
            </button>
          </form>
        </div>
      )}

      {analyzing && (
        <div className="bg-[#0e1626] border border-slate-800 rounded-2xl p-12 flex flex-col items-center gap-2 text-slate-400">
          <Loader2 className="w-7 h-7 animate-spin text-emerald-400" />
          <p className="text-sm font-medium text-white">Analyzing every holding against live NSE trends, S/R levels &amp; news…</p>
        </div>
      )}

      {/* Clear Verdict Results */}
      {result && !analyzing && (
        <div className="space-y-4">
          {/* Summary Pills */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="bg-rose-500/10 border border-rose-500/35 rounded-2xl p-3.5 text-center">
              <p className="text-[11px] font-semibold text-rose-300">SELL / EXIT</p>
              <p className="text-3xl font-extrabold font-mono text-rose-400 mt-0.5">{result.summary.sellCount}</p>
            </div>
            <div className="bg-amber-500/10 border border-amber-500/35 rounded-2xl p-3.5 text-center">
              <p className="text-[11px] font-semibold text-amber-300">TRIM / BOOK PROFIT</p>
              <p className="text-3xl font-extrabold font-mono text-amber-300 mt-0.5">{result.summary.trimCount}</p>
            </div>
            <div className="bg-sky-500/10 border border-sky-500/35 rounded-2xl p-3.5 text-center">
              <p className="text-[11px] font-semibold text-sky-300">HOLD</p>
              <p className="text-3xl font-extrabold font-mono text-sky-300 mt-0.5">{result.summary.holdCount}</p>
            </div>
            <div className="bg-emerald-500/10 border border-emerald-500/35 rounded-2xl p-3.5 text-center">
              <p className="text-[11px] font-semibold text-emerald-300">HOLD / ADD</p>
              <p className="text-3xl font-extrabold font-mono text-emerald-400 mt-0.5">{result.summary.addCount}</p>
            </div>
          </div>

          <div className="text-xs text-slate-400 flex flex-wrap items-center justify-between px-1">
            <span>Estimated Portfolio Value: <strong className="text-white font-mono">{formatINR(result.totalValue, 0)}</strong> · India VIX {result.indiaVix}</span>
            <span>Sorted: SELL &amp; TRIM first · {result.updatedAt}</span>
          </div>

          {/* Per-Stock Verdict Cards */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
            {result.verdicts.map((v) => {
              if (v.error) {
                return (
                  <div key={v.symbol} className="bg-[#0e1626] border border-slate-800 rounded-2xl p-4 text-xs text-slate-400">
                    <strong className="text-white">{v.short}</strong>: {v.error}
                  </div>
                );
              }
              const cardBorder =
                v.action === 'SELL'
                  ? 'border-rose-500/50 bg-rose-950/15'
                  : v.action === 'TRIM'
                  ? 'border-amber-500/45 bg-amber-950/15'
                  : v.action === 'ADD'
                  ? 'border-emerald-500/45 bg-emerald-950/15'
                  : 'border-sky-500/35 bg-[#0e1626]';
              const badgeCls =
                v.action === 'SELL'
                  ? 'bg-rose-500 text-white'
                  : v.action === 'TRIM'
                  ? 'bg-amber-400 text-slate-950'
                  : v.action === 'ADD'
                  ? 'bg-emerald-500 text-slate-950'
                  : 'bg-sky-500 text-slate-950';
              const Icon = v.action === 'SELL' ? TrendingDown : v.action === 'TRIM' ? Scissors : v.action === 'ADD' ? TrendingUp : CheckCircle2;

              return (
                <div key={v.symbol} className={`border rounded-2xl p-4 space-y-3 ${cardBorder}`}>
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-extrabold ${badgeCls}`}>
                          <Icon className="w-3.5 h-3.5" /> {v.badge}
                        </span>
                        <h4 className="text-base font-bold text-white">{v.short}</h4>
                        <span className="text-[10px] text-slate-400 font-mono">{v.weightPct}% wt</span>
                      </div>
                      <p className="text-[11px] text-slate-400 mt-1">{v.name} · {v.quantity} sh</p>
                    </div>
                    <div className="text-right font-mono">
                      <p className="text-base font-bold text-white">{formatINR(v.currentPrice)}</p>
                      {v.pnlPct !== null && v.pnlPct !== undefined && (
                        <p className={`text-[11px] font-semibold ${toneClass(v.pnlPct)}`}>P&amp;L {formatPct(v.pnlPct, 1)}</p>
                      )}
                    </div>
                  </div>

                  <p className="text-xs text-slate-200 leading-relaxed">{v.reasonSummary}</p>

                  <div className="bg-slate-950/60 border border-slate-800/80 rounded-xl p-2.5 text-[11px] font-mono space-y-1">
                    <div className="flex justify-between gap-2">
                      <span className="text-slate-400 font-sans">Recommended Action</span>
                      <span className="text-white font-semibold text-right">{v.actionPrice}</span>
                    </div>
                    <div className="flex justify-between text-[10px]">
                      <span className="text-rose-300">Trailing SL: {formatINR(v.trailingStopLoss, 0)}</span>
                      <span className="text-emerald-300">Target: {formatINR(v.targetPrice, 0)}</span>
                      <span className="text-slate-400">RSI {v.rsi14}</span>
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className={`text-[10px] px-2 py-0.5 rounded-full border ${sentimentBadgeClass(v.newsLabel || 'Neutral')}`}>
                      News: {v.newsLabel}
                    </span>
                    <div className="flex gap-1.5">
                      <button
                        onClick={() => onAskAdvisor(v.symbol)}
                        className="px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-[10px] font-semibold text-white cursor-pointer"
                      >
                        Full Plan
                      </button>
                      <button
                        onClick={() => onSelectStockChart(v.symbol)}
                        className="px-2.5 py-1 rounded-lg bg-slate-900 border border-slate-700 hover:border-sky-500 text-[10px] font-semibold text-sky-300 cursor-pointer"
                      >
                        Chart
                      </button>
                    </div>
                  </div>

                  {v.betterReplacement && (
                    <div className="text-[11px] bg-emerald-500/10 border border-emerald-500/30 rounded-xl px-3 py-2 text-emerald-200 flex items-center justify-between gap-2">
                      <span>Consider rotating into <strong>{v.betterReplacement.short}</strong> (Buy {formatINR(v.betterReplacement.idealBuy, 0)} → T1 {formatINR(v.betterReplacement.target1, 0)})</span>
                      <button onClick={() => onAskAdvisor(v.betterReplacement!.symbol)} className="text-[10px] underline font-bold shrink-0 cursor-pointer">View</button>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
};
