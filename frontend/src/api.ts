import axios from 'axios';
import { getDeviceProfileId } from './utils/profile';
import type {
  AdvisorResponse,
  BacktraderResponse,
  ComparisonResponse,
  DetectedHolding,
  IndexQuote,
  MarketStatus,
  NewsResponse,
  PortfolioAnalysis,
  ScreenshotAnalysisResponse,
  ScreenshotScanResponse,
  StockAnalysis,
  StockQuote,
  TopPicksResponse,
  UniverseResponse,
} from './types';

const http = axios.create({ baseURL: '/api', timeout: 30000 });

// Automatically attach this device's fixed Profile ID so every device gets its own isolated portfolio & uploads!
http.interceptors.request.use((config) => {
  config.headers = config.headers || {};
  config.headers['X-Profile-Id'] = getDeviceProfileId();
  return config;
});

export const api = {
  marketOverview: async () => {
    const { data } = await http.get<{ status: MarketStatus; indices: IndexQuote[]; watchlist: StockQuote[]; universeCount: number }>('/market/overview');
    return data;
  },
  searchStocks: async (q: string) => {
    const { data } = await http.get<{ results: { symbol: string; short: string; name: string; sector: string; exchange: string }[] }>('/market/search', { params: { q } });
    return data.results;
  },
  charges: async (price: number, quantity: number, side: string, product: string) => {
    const { data } = await http.get('/market/charges', { params: { price, quantity, side, product } });
    return data as { turnover: number; brokerage: number; stt: number; exchange_charge: number; sebi_charge: number; stamp_duty: number; gst: number; dp_charge: number; total_charges: number };
  },
  stockAnalysis: async (symbol: string, range = '2y') => {
    const { data } = await http.get<StockAnalysis>(`/stock/${encodeURIComponent(symbol)}/analysis`, { params: { range } });
    return data;
  },
  news: async (params?: { symbol?: string; q?: string; refresh?: boolean }) => {
    const { data } = await http.get<NewsResponse>('/news', { params });
    return data;
  },
  portfolioAnalysis: async (horizon = 30) => {
    const { data } = await http.get<PortfolioAnalysis>('/portfolio/analysis', { params: { horizon } });
    return data;
  },
  executeTrade: async (payload: {
    symbol: string;
    side: 'BUY' | 'SELL';
    quantity: number;
    price?: number;
    product: 'CNC' | 'MIS';
    stop_loss?: number | null;
    target_price?: number | null;
    strategy: string;
    entry_reason: string;
    plan_followed: boolean;
    mistake_tag?: string;
    key_learning?: string;
  }) => {
    const { data } = await http.post('/portfolio/trade', payload);
    return data;
  },
  importHolding: async (payload: { symbol: string; quantity: number; avg_price: number; stop_loss?: number | null; target_price?: number | null; strategy?: string }) => {
    const { data } = await http.post('/portfolio/import', payload);
    return data;
  },
  deleteHolding: async (symbol: string) => {
    const { data } = await http.delete(`/portfolio/holding/${encodeURIComponent(symbol)}`);
    return data;
  },
  updateDemoCapital: async (amount: number, mode: 'set_cash' | 'add_cash' | 'set_initial' = 'set_cash') => {
    const { data } = await http.post('/portfolio/capital', { amount, mode });
    return data;
  },
  deleteTrade: async (tradeId: number) => {
    const { data } = await http.delete(`/portfolio/trade/${tradeId}`);
    return data;
  },
  squareOffHolding: async (symbol: string, exit_price?: number) => {
    const { data } = await http.post(`/portfolio/square-off/${encodeURIComponent(symbol)}`, { exit_price });
    return data;
  },
  dailyPnl: async (segment: 'ALL' | 'CNC' | 'MIS' | 'FO' = 'ALL', days = 90) => {
    const { data } = await http.get<any>('/pnl/daily', { params: { segment, days }, timeout: 30000 });
    return data;
  },
  resetAccount: async (initial_capital = 100000, load_demo = true) => {
    const { data } = await http.post('/portfolio/reset', { initial_capital, load_demo });
    return data;
  },
  comparison: async (amount = 100000, symbols?: string[]) => {
    const { data } = await http.get<ComparisonResponse>('/comparison', {
      params: { amount, symbols: symbols?.join(',') },
    });
    return data;
  },
  getSettings: async () => {
    const { data } = await http.get<{ hasNewsApi: boolean; hasGNews: boolean; hasFinnhub: boolean; includeCharges: boolean }>('/settings');
    return data;
  },
  saveSettings: async (payload: { newsapi?: string; gnews?: string; finnhub?: string; include_charges?: boolean }) => {
    const { data } = await http.post('/settings', payload);
    return data;
  },
  universe: async (params?: { q?: string; series?: string; sector?: string; limit?: number; offset?: number; refresh?: boolean }) => {
    const { data } = await http.get<UniverseResponse>('/stocks/universe', { params });
    return data;
  },
  topPicks: async (top_n = 6, refresh = false) => {
    const { data } = await http.get<TopPicksResponse>('/picks/top5', { params: { top_n, refresh }, timeout: 60000 });
    return data;
  },
  nifty500Picks: async (params?: { refresh?: boolean; category?: string; cap?: string; sector?: string; q?: string; limit?: number }) => {
    const { data } = await http.get<TopPicksResponse>('/picks/nifty500', { params, timeout: 60000 });
    return data;
  },
  adviseStock: async (symbol: string, capital = 100000, risk_pct = 1.5) => {
    const { data } = await http.get<AdvisorResponse>(`/advisor/check/${encodeURIComponent(symbol)}`, {
      params: { capital, risk_pct },
    });
    return data;
  },
  scanScreenshot: async (file: File) => {
    const form = new FormData();
    form.append('file', file);
    const { data } = await http.post<ScreenshotScanResponse>('/screenshot/scan', form, {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 45000,
    });
    return data;
  },
  analyzeUploadedHoldings: async (holdings: DetectedHolding[]) => {
    const { data } = await http.post<ScreenshotAnalysisResponse>('/screenshot/analyze-holdings', { holdings }, { timeout: 60000 });
    return data;
  },
  setActivePortfolio: async (holdings: DetectedHolding[], source_name = 'Uploaded Portfolio', source_type = 'screenshot') => {
    const { data } = await http.post('/portfolio/set-active', { holdings, source_name, source_type });
    return data;
  },
  backtraderTest: async (symbol: string, range = '2y') => {
    const { data } = await http.get<BacktraderResponse>(`/backtest/backtrader/${encodeURIComponent(symbol)}`, { params: { range } });
    return data;
  },
  mlPredict: async (symbol: string) => {
    const { data } = await http.get<any>(`/ml/predict/${encodeURIComponent(symbol)}`, { timeout: 60000 });
    return data;
  },
  favorableScripts: async (refresh = false) => {
    const { data } = await http.get<any>('/favorable-scripts', { params: { refresh }, timeout: 45000 });
    return data;
  },
  technicalAnalysis: async (symbol: string, mode: 'swing' | 'intraday' = 'swing') => {
    const { data } = await http.get<any>(`/technical/${encodeURIComponent(symbol)}`, { params: { mode }, timeout: 30000 });
    return data;
  },
  indiaEdgePulse: async (refresh = false) => {
    const { data } = await http.get<any>('/india-edge/pulse', { params: { refresh }, timeout: 45000 });
    return data;
  },
  indiaEdgeTaxReport: async () => {
    const { data } = await http.get<any>('/india-edge/tax-report', { timeout: 45000 });
    return data;
  },
  indiaEdgePositionSizer: async (payload: {
    capital: number;
    risk_pct: number;
    entry: number;
    stop_loss: number;
    target: number;
    product: 'CNC' | 'MIS' | 'FO_OPT' | 'FO_FUT';
    lot_size: number;
  }) => {
    const { data } = await http.post<any>('/india-edge/position-sizer', payload);
    return data;
  },
  optionsPicks: async (refresh = false) => {
    const { data } = await http.get<any>('/options/picks', { params: { refresh }, timeout: 60000 });
    return data;
  },
  optionsChain: async (symbol: string, expiry?: string, refresh = false) => {
    const { data } = await http.get<any>(`/options/chain/${encodeURIComponent(symbol)}`, { params: { expiry, refresh }, timeout: 30000 });
    return data;
  },
  optionsPortfolio: async () => {
    const { data } = await http.get<any>('/options/portfolio', { timeout: 30000 });
    return data;
  },
  optionsTrade: async (legs: any[], strategy_tag: string) => {
    const { data } = await http.post<any>('/options/trade', { legs, strategy_tag });
    return data;
  },
  optionsEvaluate: async (payload: { symbol: string; strike: number; opt_type: 'CE' | 'PE'; action: 'BUY' | 'SELL'; lots: number; expiry?: string; entry_price?: number }) => {
    const { data } = await http.post<any>('/options/evaluate', payload);
    return data;
  },
  optionsExpiries: async (symbol: string) => {
    const { data } = await http.get<{ symbol: string; lotSize: number; step: number; expiries: string[] }>(`/options/expiries/${encodeURIComponent(symbol)}`);
    return data;
  },
  optionsClose: async (posId: number) => {
    const { data } = await http.post<any>(`/options/close/${posId}`);
    return data;
  },
  optionsReset: async (initial_margin = 200000) => {
    const { data } = await http.post<any>('/options/reset', { initial_margin });
    return data;
  },
  optionsUpdateCapital: async (amount: number, mode: 'set_cash' | 'add_cash' | 'set_initial' = 'set_cash') => {
    const { data } = await http.post<any>('/options/capital', { amount, mode });
    return data;
  },
  optionsDeletePosition: async (posId: number) => {
    const { data } = await http.delete<any>(`/options/position/${posId}`);
    return data;
  },
  breezeStatus: async () => {
    const { data } = await http.get<any>('/breeze/status');
    return data;
  },
  breezeConnect: async (payload: {
    api_key?: string;
    api_secret?: string;
    session_token?: string;
    save_credentials?: boolean;
    subscribe_symbols?: string[];
  }) => {
    const { data } = await http.post<any>('/breeze/connect', payload, { timeout: 30000 });
    return data;
  },
  breezeDisconnect: async () => {
    const { data } = await http.post<any>('/breeze/disconnect');
    return data;
  },
  breezeSubscribe: async (symbols: string[]) => {
    const { data } = await http.post<any>('/breeze/subscribe', { symbols });
    return data;
  },
};
