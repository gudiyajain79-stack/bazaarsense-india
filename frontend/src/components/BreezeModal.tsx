import React, { useEffect, useState } from 'react';
import {
  CheckCircle2,
  ExternalLink,
  KeyRound,
  Loader2,
  PlugZap,
  RefreshCw,
  ShieldCheck,
  Unplug,
  X,
  AlertTriangle,
} from 'lucide-react';
import { api } from '../api';

export interface BreezeStatus {
  sdkInstalled: boolean;
  hasApiKey: boolean;
  hasApiSecret: boolean;
  hasSessionToken: boolean;
  envConfigured: boolean;
  connected: boolean;
  wsActive: boolean;
  feedSource: string;
  subscribedCount: number;
  tickCount: number;
  liveSymbolsCached: number;
  lastTickAt: string | null;
  lastPriceChangeAt?: string | null;
  lastPriceChangeSymbol?: string | null;
  connectedAt: string | null;
  lastError: string | null;
  scripMapCount: number;
  loginUrl: string | null;
}

interface Props {
  open: boolean;
  onClose: () => void;
  onStatusChange?: (status: BreezeStatus) => void;
}

export const BreezeModal: React.FC<Props> = ({ open, onClose, onStatusChange }) => {
  const [status, setStatus] = useState<BreezeStatus | null>(null);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [apiKey, setApiKey] = useState('');
  const [apiSecret, setApiSecret] = useState('');
  const [sessionToken, setSessionToken] = useState('');
  const [saveCreds, setSaveCreds] = useState(true);
  const [msg, setMsg] = useState<{ kind: 'ok' | 'err'; text: string } | null>(null);

  const loadStatus = async () => {
    setLoading(true);
    try {
      const s = await api.breezeStatus();
      setStatus(s);
      onStatusChange?.(s);
    } catch (e: any) {
      setMsg({ kind: 'err', text: e?.response?.data?.detail || e.message || 'Could not reach Breeze status endpoint.' });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!open) return;
    setMsg(null);
    loadStatus();
    const id = setInterval(() => {
      api.breezeStatus().then((s) => {
        setStatus(s);
        onStatusChange?.(s);
      }).catch(() => {});
    }, 3000);
    return () => clearInterval(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  if (!open) return null;

  const loginUrl =
    apiKey.trim().length > 0
      ? `https://api.icicidirect.com/apiuser/login?api_key=${encodeURIComponent(apiKey.trim())}`
      : status?.loginUrl || 'https://api.icicidirect.com/apiuser/home';

  const handleConnect = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setMsg(null);
    try {
      const res = await api.breezeConnect({
        api_key: apiKey.trim() || undefined,
        api_secret: apiSecret.trim() || undefined,
        session_token: sessionToken.trim() || undefined,
        save_credentials: saveCreds,
      });
      setStatus(res);
      onStatusChange?.(res);
      if (res.connected) {
        setMsg({
          kind: 'ok',
          text: `Connected to ICICI Breeze Live! ${res.wsActive ? `Streaming ${res.subscribedCount} NSE symbols over WebSocket.` : 'Connected in REST quote mode.'}`,
        });
        setSessionToken('');
        setApiSecret('');
      } else {
        setMsg({ kind: 'err', text: res.lastError || 'Failed to connect. Check API Key, Secret, and daily Session Token.' });
      }
    } catch (err: any) {
      setMsg({ kind: 'err', text: err?.response?.data?.detail || err.message || 'Connection failed' });
    } finally {
      setBusy(false);
    }
  };

  const handleDisconnect = async () => {
    setBusy(true);
    setMsg(null);
    try {
      const res = await api.breezeDisconnect();
      setStatus(res);
      onStatusChange?.(res);
      setMsg({ kind: 'ok', text: 'Disconnected Breeze. Switched back to NSE/Yahoo live fallback.' });
    } catch (err: any) {
      setMsg({ kind: 'err', text: err?.message || 'Failed to disconnect' });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4" onClick={onClose}>
      <div
        className="w-full max-w-lg bg-[#0d1526] border border-slate-700/90 rounded-2xl shadow-2xl overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-center justify-between px-5 py-4 border-b border-slate-800 bg-gradient-to-r from-[#0f1d33] to-[#0d1526]">
          <div className="flex items-center gap-2.5">
            <div className={`w-9 h-9 rounded-xl flex items-center justify-center border ${
              status?.connected
                ? 'bg-emerald-500/15 border-emerald-500/40 text-emerald-300'
                : 'bg-sky-500/15 border-sky-500/35 text-sky-300'
            }`}>
              <PlugZap className="w-4.5 h-4.5" />
            </div>
            <div>
              <h2 className="text-sm font-extrabold text-white flex items-center gap-2">
                ICICI Direct Breeze API
                <span className={`text-[9px] px-2 py-0.5 rounded-full border font-bold ${
                  status?.connected
                    ? 'bg-emerald-500/15 border-emerald-500/40 text-emerald-300'
                    : 'bg-amber-500/15 border-amber-500/35 text-amber-300'
                }`}>
                  {status?.connected ? 'BREEZE LIVE' : 'FALLBACK MODE'}
                </span>
              </h2>
              <p className="text-[11px] text-slate-400">Real-time NSE WebSocket ticks for indices, watchlist &amp; portfolio</p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-5 space-y-4 max-h-[80vh] overflow-y-auto text-xs">
          {/* Live Status Strip */}
          {loading && !status ? (
            <div className="flex items-center justify-center py-4 text-slate-400 gap-2">
              <Loader2 className="w-4 h-4 animate-spin text-sky-400" /> Checking Breeze status…
            </div>
          ) : status ? (
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
              <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-2.5 text-center">
                <p className="text-[9px] uppercase text-slate-400 font-semibold">Feed Source</p>
                <p className={`text-[11px] font-bold mt-0.5 ${status.connected ? 'text-emerald-300' : 'text-amber-300'}`}>
                  {status.connected ? 'Breeze Live' : 'NSE/Yahoo'}
                </p>
              </div>
              <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-2.5 text-center">
                <p className="text-[9px] uppercase text-slate-400 font-semibold">Subscribed</p>
                <p className="text-[11px] font-mono font-bold text-white mt-0.5">{status.subscribedCount}</p>
              </div>
              <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-2.5 text-center">
                <p className="text-[9px] uppercase text-slate-400 font-semibold">Live Ticks</p>
                <p className="text-[11px] font-mono font-bold text-sky-300 mt-0.5">{status.tickCount.toLocaleString('en-IN')}</p>
              </div>
              <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-2.5 text-center">
                <p className="text-[9px] uppercase text-slate-400 font-semibold">Scrip Map</p>
                <p className="text-[11px] font-mono font-bold text-slate-200 mt-0.5">{status.scripMapCount > 0 ? status.scripMapCount.toLocaleString('en-IN') : 'Ready'}</p>
              </div>
            </div>
          ) : null}

          {status && !status.sdkInstalled && (
            <div className="bg-amber-500/10 border border-amber-500/35 text-amber-200 rounded-xl p-3 flex items-start gap-2 text-[11px]">
              <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5 text-amber-300" />
              <div>
                <p className="font-bold">SDK not installed yet on this server</p>
                <p className="text-amber-200/85 mt-0.5">
                  Run <code className="bg-slate-900 px-1.5 py-0.5 rounded font-mono text-[10px]">pip install breeze-connect</code> (or restart <code className="bg-slate-900 px-1.5 py-0.5 rounded font-mono text-[10px]">./update_and_run.command</code>).
                </p>
              </div>
            </div>
          )}

          {(status?.lastTickAt || status?.lastPriceChangeAt) && status.connected && (
            <div className="flex flex-wrap items-center justify-between gap-2 text-[10px] font-mono bg-emerald-500/8 border border-emerald-500/25 rounded-lg px-2.5 py-1.5">
              {status.lastTickAt && (
                <span className="text-emerald-300/90 flex items-center gap-1.5">
                  <CheckCircle2 className="w-3.5 h-3.5 shrink-0" /> Last tick: {status.lastTickAt}
                </span>
              )}
              {status.lastPriceChangeAt && (
                <span className="text-sky-300">
                  Last price change: {status.lastPriceChangeAt}
                  {status.lastPriceChangeSymbol ? ` (${status.lastPriceChangeSymbol.replace('.NS', '')})` : ''}
                </span>
              )}
            </div>
          )}

          {msg && (
            <div className={`rounded-xl p-3 text-[11px] border ${
              msg.kind === 'ok'
                ? 'bg-emerald-500/10 border-emerald-500/35 text-emerald-200'
                : 'bg-rose-500/10 border-rose-500/35 text-rose-200'
            }`}>
              {msg.text}
            </div>
          )}

          {status?.lastError && !msg && (
            <div className="rounded-xl p-3 text-[11px] border bg-rose-500/10 border-rose-500/35 text-rose-200">
              {status.lastError}
            </div>
          )}

          {/* Setup Form */}
          <form onSubmit={handleConnect} className="space-y-3">
            <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-3 space-y-1.5 text-[11px] text-slate-300">
              <p className="font-bold text-white flex items-center gap-1.5">
                <KeyRound className="w-3.5 h-3.5 text-sky-400" /> Quick 3-Step Daily Login
              </p>
              <ol className="list-decimal list-inside space-y-1 text-slate-400">
                <li>Create/copy your <strong className="text-slate-200">API Key</strong> &amp; <strong className="text-slate-200">API Secret</strong> from ICICI Direct Breeze portal.</li>
                <li>Click <strong className="text-sky-300">Get Session Token</strong> below and log in to ICICI Direct.</li>
                <li>Copy the <code className="font-mono text-slate-200">apisession=XXXXXXX</code> value from the redirect URL and paste it below.</li>
              </ol>
              <div className="pt-1">
                <a
                  href={loginUrl}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-sky-500/20 hover:bg-sky-500/30 border border-sky-500/40 text-sky-200 font-bold text-[11px]"
                >
                  <ExternalLink className="w-3.5 h-3.5" /> Get Daily Session Token
                </a>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="text-[10px] uppercase text-slate-400 font-semibold">
                  API Key {status?.hasApiKey ? <span className="text-emerald-400">(Saved)</span> : null}
                </label>
                <input
                  value={apiKey}
                  onChange={(e) => setApiKey(e.target.value)}
                  placeholder={status?.hasApiKey ? 'Leave blank to reuse saved key' : 'Enter Breeze API Key'}
                  className="mt-1 w-full bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white placeholder-slate-500 font-mono"
                />
              </div>
              <div>
                <label className="text-[10px] uppercase text-slate-400 font-semibold">
                  API Secret {status?.hasApiSecret ? <span className="text-emerald-400">(Saved)</span> : null}
                </label>
                <input
                  type="password"
                  value={apiSecret}
                  onChange={(e) => setApiSecret(e.target.value)}
                  placeholder={status?.hasApiSecret ? 'Leave blank to reuse saved secret' : 'Enter Breeze API Secret'}
                  className="mt-1 w-full bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white placeholder-slate-500 font-mono"
                />
              </div>
            </div>

            <div>
              <label className="text-[10px] uppercase text-slate-400 font-semibold">
                Daily Session Token (<code className="lowercase font-mono">apisession</code>)
              </label>
              <input
                type="password"
                value={sessionToken}
                onChange={(e) => setSessionToken(e.target.value)}
                placeholder="Paste today's apisession number (expires daily)"
                className="mt-1 w-full bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white placeholder-slate-500 font-mono"
              />
            </div>

            <label className="flex items-center gap-2 text-[11px] text-slate-300 cursor-pointer">
              <input
                type="checkbox"
                checked={saveCreds}
                onChange={(e) => setSaveCreds(e.target.checked)}
                className="accent-sky-500"
              />
              Save API Key &amp; Secret locally on this server (<code className="font-mono text-[10px] text-slate-400">gitignored</code>, never exposed in UI)
            </label>

            <div className="flex flex-wrap items-center gap-2 pt-1">
              <button
                type="submit"
                disabled={busy}
                className="flex-1 inline-flex items-center justify-center gap-1.5 px-4 py-2.5 rounded-xl bg-emerald-500 hover:bg-emerald-400 disabled:opacity-60 text-slate-950 font-bold text-xs cursor-pointer transition"
              >
                {busy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <PlugZap className="w-3.5 h-3.5" />}
                {status?.connected ? 'Reconnect Breeze Live' : 'Connect Breeze Live'}
              </button>
              {status?.connected && (
                <button
                  type="button"
                  onClick={handleDisconnect}
                  disabled={busy}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2.5 rounded-xl bg-rose-500/15 hover:bg-rose-500/25 border border-rose-500/35 text-rose-200 font-bold text-xs cursor-pointer"
                >
                  <Unplug className="w-3.5 h-3.5" /> Disconnect
                </button>
              )}
              <button
                type="button"
                onClick={loadStatus}
                className="p-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-300 cursor-pointer"
                title="Refresh status"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
              </button>
            </div>
          </form>

          {/* Safety Note */}
          <div className="text-[10px] text-slate-500 flex items-start gap-2 pt-2 border-t border-slate-800/80">
            <ShieldCheck className="w-3.5 h-3.5 text-emerald-500/70 shrink-0 mt-0.5" />
            <span>
              <strong>Read-only live market data:</strong> Breeze is used strictly for real-time NSE price updates (never places real-money orders). When disconnected or after daily token expiry, BazaarSense automatically falls back to NSE/Yahoo live quotes. Also supports env vars <code className="font-mono">BREEZE_API_KEY</code>, <code className="font-mono">BREEZE_API_SECRET</code>, <code className="font-mono">BREEZE_SESSION_TOKEN</code>.
            </span>
          </div>
        </div>
      </div>
    </div>
  );
};
