export interface MarketStatus {
  state: string;
  label: string;
  is_open: boolean;
  ist_time: string;
  exchange_hours: string;
}

export interface IndexQuote {
  symbol: string;
  name: string;
  exchange: string;
  description: string;
  price: number;
  previousClose: number;
  change: number;
  changePct: number;
  source?: string;
  marketTimeIst?: string | null;
  lastChangedAt?: string | null;
  tickDir?: 'up' | 'down' | 'flat';
  tickDelta?: number;
}

export interface StockQuote {
  symbol: string;
  short: string;
  name: string;
  sector: string;
  exchange: string;
  price: number;
  previousClose: number;
  change: number;
  changePct: number;
  sparkline?: number[];
  refRepo?: boolean;
  note?: string;
}

export interface NewsArticle {
  id: string;
  title: string;
  summary: string;
  link: string;
  source: string;
  feed: string;
  publishedAt: string;
  timestamp: number;
  sentimentScore: number;
  sentimentLabel: 'Bullish' | 'Neutral' | 'Bearish';
  keywords: string[];
  tickers: string[];
}

export interface NewsSourceStatus {
  name: string;
  status: 'live' | 'error' | 'optional';
  count: number;
  latencyMs?: number;
  error?: string;
  note?: string;
}

export interface NewsResponse {
  symbol: string | null;
  query: string | null;
  articles: NewsArticle[];
  sentiment: {
    score: number;
    label: string;
    bullishCount: number;
    neutralCount: number;
    bearishCount: number;
    total: number;
  };
  sources: NewsSourceStatus[];
  updatedAt: string;
}

export interface Holding {
  symbol: string;
  short: string;
  name: string;
  sector: string;
  exchange: string;
  quantity: number;
  avgPrice: number;
  ltp: number;
  previousClose: number;
  costValue: number;
  marketValue: number;
  pnl: number;
  pnlPct: number;
  dayPnl: number;
  dayChangePct: number;
  weightPct: number;
  stopLoss: number | null;
  targetPrice: number | null;
  strategy: string;
  entryDate: string;
  notes: string;
  refRepo?: boolean;
  note?: string;
  sentiment: {
    score: number;
    label: string;
    total: number;
    topHeadline?: string;
  };
  signal: {
    verdict: string;
    bias: string;
    score: number;
    confidencePct: number;
    mostProbable: string;
    regime: string;
    rsi14: number;
    adx14: number;
    nearestSupport: number;
    nearestResistance: number;
    suggestedSL: number;
    suggestedTarget: number;
    accuracyEnhancedPct: number | null;
    accuracyBaselinePct: number | null;
    expected30dReturnPct: number;
  } | null;
}

export interface TradeRecord {
  id: number;
  symbol: string;
  side: 'BUY' | 'SELL';
  product: string;
  quantity: number;
  price: number;
  turnover: number;
  charges: number;
  net_amount: number;
  realised_pnl: number | null;
  strategy: string;
  stop_loss: number | null;
  target_price: number | null;
  plan_followed: number;
  mistake_tag: string;
  entry_reason: string;
  key_learning: string;
  status: string;
  executed_at: string;
}

export interface FanPoint {
  day: number;
  p5: number;
  p25: number;
  p50: number;
  p75: number;
  p95: number;
}

export interface PortfolioAnalysis {
  activeSource?: {
    name: string;
    type: string;
    updatedAt: string;
    count: number;
    isCustom: boolean;
  };
  account: {
    initialCapital: number;
    cashBalance: number;
    investedValue: number;
    marketValue: number;
    totalEquity: number;
    realisedPnl: number;
    unrealisedPnl: number;
    netPnl: number;
    netPnlPct: number;
    dayPnl: number;
    totalChargesPaid: number;
    includeCharges: boolean;
    capitalUtilizationPct: number;
  };
  journalStats: {
    totalTrades: number;
    openPositions: number;
    closedTrades: number;
    winningTrades: number;
    losingTrades: number;
    winRatePct: number;
    avgWinInr: number;
    avgLossInr: number;
    profitFactor: number;
    expectancyInr: number;
    planFollowedPct: number;
  };
  diversificationScore: number;
  weightedNewsSentiment: { score: number; label: string };
  weightedEnsembleScore: number;
  indiaVix: number;
  holdings: Holding[];
  sectors: { sector: string; value: number; weightPct: number }[];
  trades: TradeRecord[];
  strategyBreakdown: { strategy: string; trades: number; wins: number; pnl: number; winRatePct: number }[];
  riskMetrics: {
    annualizedVolatilityPct: number;
    sharpeRatio: number;
    sortinoRatio: number;
    maxDrawdownPct: number;
    betaVsNifty: number;
    var95DailyInr: number;
    cvar95DailyInr: number;
    portfolioReturn1yPct: number;
    niftyReturn1yPct: number;
    alphaVsNiftyPct: number;
  };
  equityCurve: { date: string; portfolio: number; nifty50: number | null }[];
  drawdownCurve: { date: string; drawdownPct: number }[];
  correlationMatrix: { symbols: string[]; matrix: number[][] };
  riskReturnPoints: { label: string; type: string; riskPct: number; returnPct: number; weightPct: number }[];
  monteCarlo: {
    available: boolean;
    horizonDays?: number;
    paths?: number;
    indiaVix?: number;
    currentTotalEquity?: number;
    expectedTotalEquity?: number;
    expectedChangeInr?: number;
    expectedChangePct?: number;
    probProfitPct?: number;
    mostProbableId?: string;
    mostProbableTitle?: string;
    rationale?: string[];
    fan: FanPoint[];
    scenarios: {
      id: string;
      name: string;
      probability: number;
      projectedValue: number;
      changeInr: number;
      changePct: number;
      summary: string;
    }[];
  };
  stressTests: {
    id: string;
    name: string;
    description: string;
    marketShockPct: number;
    portfolioImpactInr: number;
    portfolioImpactPct: number;
    postShockValue: number;
    breakdown: { symbol: string; shockPct: number; impactInr: number }[];
  }[];
  diagnostics: { severity: 'ok' | 'info' | 'warning' | 'danger'; title: string; detail: string }[];
  accuracyComparison: {
    baselineAvgPct: number;
    enhancedAvgPct: number;
    improvementPct: number;
    perStock: { symbol: string; baselinePct: number; enhancedPct: number }[];
  };
  updatedAt: string;
}

export interface StockAnalysis {
  symbol: string;
  meta: { shortName: string; exchange: string; currency: string; fiftyTwoWeekHigh: number; fiftyTwoWeekLow: number; volume: number };
  currentPrice: number;
  previousClose: number;
  change: number;
  changePct: number;
  snapshot: {
    rsi14: number; sma20: number; sma50: number; sma200: number; ema9: number; ema21: number;
    macd: number; macdSignal: number; macdHist: number; adx14: number; atr14: number; atrPct: number;
    bbPctB: number; volRatio: number;
  };
  regime: { id: string; label: string; adx: number; indiaVix: number; description: string; weights: Record<string, number> };
  supportResistance: {
    supports: { price: number; touches: number }[];
    resistances: { price: number; touches: number }[];
    nearestSupport: number;
    nearestResistance: number;
    pivots: { P: number; R1: number; R2: number; S1: number; S2: number };
  };
  patterns: { time: string; pattern: string; bias: string; price: number; strength: number }[];
  pillars: { id: string; name: string; score: number; weight: number; detail: string }[];
  ensemble: {
    score: number;
    agreementPct: number;
    verdict: string;
    bias: string;
    mostProbableScenario: string;
    confidencePct: number;
    tradePlan: { entry: number; stopLoss: number; target1: number; target2: number; riskReward: number; riskPct: number };
    scenarios: { id: string; name: string; probability: number; targetPrice: number; returnPct: number; trigger: string }[];
  };
  backtest: {
    available: boolean;
    horizonDays?: number;
    sampleSessions?: number;
    baseline: { name: string; directionalAccuracyPct: number; signals: number; trades: number; totalReturnPct: number; winRatePct: number; profitFactor: number; sharpe: number; maxDrawdownPct: number };
    enhanced: { name: string; directionalAccuracyPct: number; signals: number; trades: number; totalReturnPct: number; winRatePct: number; profitFactor: number; sharpe: number; maxDrawdownPct: number };
    accuracyDeltaPct?: number;
    returnDeltaPct?: number;
    drawdownImprovementPct?: number;
  };
  monteCarlo: { days: number; paths: number; currentPrice: number; expectedPrice: number; expectedReturnPct: number; probPositivePct: number; fan: FanPoint[] };
  candles: { time: string; open: number; high: number; low: number; close: number; volume: number }[];
  indicators: {
    times: string[];
    sma20: (number | null)[];
    sma50: (number | null)[];
    sma200: (number | null)[];
    ema9: (number | null)[];
    ema21: (number | null)[];
    bbUpper: (number | null)[];
    bbLower: (number | null)[];
    rsi14: (number | null)[];
    macd: (number | null)[];
    macdSignal: (number | null)[];
    macdHist: (number | null)[];
    adx14: (number | null)[];
  };
  news: NewsResponse;
}

export interface ComparisonResponse {
  amount: number;
  horizons: string[];
  equities: { symbol: string; short: string; name: string; currentPrice: number; values: Record<string, number>; cagrPct: Record<string, number> }[];
  fixedIncome: { name: string; short: string; ratePct: number; values: Record<string, number> }[];
  chartData: Record<string, string | number>[];
  fixesApplied: string[];
}

export interface UniverseStock {
  symbol: string;
  short: string;
  name: string;
  series: string;
  sector: string;
  index: string;
  exchange: string;
  isin: string;
  listingDate: string;
  faceValue: string;
  isLiquidCore: boolean;
}

export interface UniverseResponse {
  totalUniverse: number;
  totalEqSeries: number;
  matched: number;
  limit: number;
  offset: number;
  source: string;
  sectors: string[];
  stocks: UniverseStock[];
}

export interface PositionSizing {
  capital: number;
  riskPctRule: number;
  suggestedQty: number;
  allocatedInr: number;
  allocationPct: number;
  maxLossAtSL: number;
  profitAtT1: number;
  profitAtT2: number;
  estimatedBuyCharges: number;
}

export interface MarketTrendInfo {
  id: string;
  label: string;
  color: 'bull' | 'wait' | 'bear';
  score: number;
  indiaVix: number;
  niftyPrice: number;
  nifty1dPct: number;
  nifty5dPct: number;
  nifty20dPct: number;
  nifty63dPct: number;
  niftyVsSma20: string;
  niftyVsSma50: string;
  niftyVsSma200: string;
  posture: string;
  guidance: string;
  weights: Record<string, number>;
  favoredCategories: string[];
  breadthPctAbove20: number;
  breadthPctAbove50: number;
  breadthPctAbove200: number;
  adRatio: number;
}

export interface MarketBreadthInfo {
  universeSize: number;
  advancing: number;
  declining: number;
  unchanged: number;
  adRatio: number;
  pctAboveSma20: number;
  pctAboveSma50: number;
  pctAboveSma200: number;
  pctNear52wHigh: number;
  pctOversoldRsi: number;
  pctOverboughtRsi?: number;
  avgRet1d?: number;
  avgRet5d?: number;
  avgRet20d?: number;
  avgRet63d?: number;
  regime: string;
}

export interface CapBreadthItem extends MarketBreadthInfo {
  cap: string;
  indexLabel: string;
  rsVsNifty20d: number;
  topPickSymbol?: string | null;
  topPickShort?: string | null;
}

export interface SectorTopPick {
  symbol: string;
  short: string;
  name: string;
  capCategory: string;
  currentPrice: number;
  changePct: number;
  ret20dPct: number;
  rsi14: number;
  decision: string;
  shortAnswer: string;
  rankScore: number;
  idealBuy: number;
  target1: number;
  stopLoss: number;
  riskReward: number;
  trendLabel: string;
  priceUpdatedAt?: string | null;
}

export interface SectorSummaryItem {
  sector: string;
  count: number;
  avgRet1d: number;
  avgRet5d: number;
  avgRet20d: number;
  avgRet63d: number;
  pctAboveSma50: number;
  pctAboveSma200: number;
  adRatio: number;
  advancing: number;
  declining: number;
  rsVsNifty20d: number;
  rsMom5d: number;
  rsRatio?: number;
  rsMomentum?: number;
  quadrant: 'LEADING' | 'IMPROVING' | 'WEAKENING' | 'LAGGING';
  topPicks: SectorTopPick[];
}

export interface PickItem {
  symbol: string;
  short: string;
  name: string;
  sector: string;
  industry?: string;
  indexBucket?: string;
  capCategory?: string;
  exchange: string;
  currentPrice: number;
  priceUpdatedAt?: string | null;
  priceUpdatedEpoch?: number | null;
  priceSource?: string;
  changePct: number;
  ret5dPct?: number;
  ret20dPct?: number;
  ret63dPct?: number;
  ret126dPct?: number;
  ret252dPct?: number;
  rs20d?: number;
  rs63d?: number;
  atrPct?: number;
  volAnnPct?: number;
  maxDrawdown1yPct?: number;
  distFrom52wHighPct?: number;
  pos52wPct?: number;
  trendLabel?: string;
  setupType?: string;
  ensembleScore: number;
  confidencePct: number;
  agreementPct: number;
  regime: string;
  rsi14: number;
  adx14: number;
  newsScore: number;
  newsLabel: string;
  topHeadline?: string | null;
  topHeadlineLink?: string | null;
  accuracyPct: number | null;
  baselineAccuracyPct: number | null;
  expected30dReturnPct: number;
  probUpPct: number;
  nearestSupport: number;
  nearestResistance: number;
  decision: string;
  shortAnswer: 'YES' | 'WAIT' | 'NO';
  actionColor: 'bull' | 'wait' | 'bear';
  entryStatus: string;
  idealBuy: number;
  buyZoneLow: number;
  buyZoneHigh: number;
  stopLoss: number;
  target1: number;
  target2: number;
  upsideT1Pct: number;
  upsideT2Pct: number;
  riskPct: number;
  riskReward: number;
  intradayDirection?: 'BUY' | 'SHORT';
  intradayStopLoss?: number;
  intradayTarget1?: number;
  intradayTarget2?: number;
  intradayRR?: number;
  momentumScore?: number;
  pullbackScore?: number;
  swingScore?: number;
  intradayScore?: number;
  longTermScore?: number;
  defensiveScore?: number;
  whenToBuy: string;
  timingConditions: string[];
  positionSizing: PositionSizing;
  reasonsFor: string[];
  risksAgainst: string[];
  rankScore: number;
}

export interface Nifty500Categories {
  overall: PickItem[];
  largeCap: PickItem[];
  midCap: PickItem[];
  smallCap: PickItem[];
  momentum: PickItem[];
  pullback: PickItem[];
  swing: PickItem[];
  intraday: PickItem[];
  intradayLongs?: PickItem[];
  intradayShorts?: PickItem[];
  longTerm: PickItem[];
  defensive: PickItem[];
  avoid: PickItem[];
}

export interface TopPicksResponse {
  updatedAt: string;
  updatedAtShort?: string | null;
  updatedAtEpoch?: number;
  latestPriceTimeIst?: string | null;
  latestPriceTimeEpoch?: number;
  scanSeq?: number;
  scanIntervalSec?: number;
  nextScanEpoch?: number;
  marketIsOpen?: boolean;
  pricesChangedCount?: number;
  lastPriceChangeAt?: string | null;
  lastPriceChangeEpoch?: number;
  scanDurationSec?: number;
  indiaVix: number;
  universeSource?: string;
  totalUniverse?: number;
  scannedCount: number;
  signalCounts?: { buy: number; wait: number; avoid: number };
  marketTrend?: MarketTrendInfo;
  breadth?: MarketBreadthInfo;
  capBreadth?: CapBreadthItem[];
  sectorSummary?: SectorSummaryItem[];
  categories?: Nifty500Categories;
  bySector?: Record<string, SectorTopPick[]>;
  topPicks: PickItem[];
  avoidWatch: PickItem[];
  allScanned: PickItem[];
  methodology: string;
}

export interface AdvisorResponse {
  symbol: string;
  short: string;
  name: string;
  sector: string;
  industry?: string;
  isNifty500?: boolean;
  indexBucket?: string;
  capCategory?: string;
  exchange: string;
  isin: string;
  series: string;
  currentPrice: number;
  changePct: number;
  indiaVix: number;
  regime: { id: string; label: string; adx: number; indiaVix: number; description: string };
  snapshot: StockAnalysis['snapshot'];
  supportResistance: StockAnalysis['supportResistance'];
  ensemble: {
    score: number;
    confidencePct: number;
    agreementPct: number;
    mostProbableScenario: string;
    scenarios: StockAnalysis['ensemble']['scenarios'];
  };
  pillars: StockAnalysis['pillars'];
  backtest: StockAnalysis['backtest'];
  monteCarlo: { expectedPrice: number; expectedReturnPct: number; probPositivePct: number };
  newsSentiment: NewsResponse['sentiment'];
  newsHeadlines: NewsResponse['articles'];
  advice: {
    decision: string;
    shortAnswer: 'YES' | 'WAIT' | 'NO';
    actionColor: 'bull' | 'wait' | 'bear';
    entryStatus: string;
    idealBuy: number;
    buyZoneLow: number;
    buyZoneHigh: number;
    stopLoss: number;
    target1: number;
    target2: number;
    upsideT1Pct: number;
    upsideT2Pct: number;
    riskPct: number;
    riskReward: number;
    whenToBuy: string;
    timingConditions: string[];
    positionSizing: PositionSizing;
    reasonsFor: string[];
    risksAgainst: string[];
  };
  betterAlternatives: {
    symbol: string;
    short: string;
    name: string;
    capCategory?: string;
    currentPrice: number;
    decision: string;
    idealBuy: number;
    target1: number;
    stopLoss: number;
    riskReward: number;
  }[];
  updatedAt: string;
}

export interface DetectedHolding {
  symbol: string;
  short?: string;
  name?: string;
  sector?: string;
  quantity: number;
  avgPrice: number | null;
  rawLine?: string;
}

export interface ScreenshotScanResponse {
  ocrEngine: string;
  fileType?: 'image' | 'csv' | 'excel';
  detectedCount: number;
  rawLineCount: number;
  rawLinesPreview: string[];
  detected: DetectedHolding[];
  setAsDefaultPortfolio?: boolean;
  activeSource?: { name: string; type: string; updatedAt: string; count: number; isCustom: boolean };
}

export interface HoldingVerdict {
  symbol: string;
  short: string;
  name: string;
  sector?: string;
  quantity?: number;
  avgPrice?: number | null;
  currentPrice?: number;
  marketValue?: number;
  weightPct?: number;
  pnlPct?: number | null;
  action?: 'SELL' | 'TRIM' | 'HOLD' | 'ADD';
  badge?: string;
  reasonSummary?: string;
  reasons?: string[];
  actionPrice?: string;
  trailingStopLoss?: number;
  targetPrice?: number;
  ensembleScore?: number;
  confidencePct?: number;
  rsi14?: number;
  regime?: string;
  newsLabel?: string;
  topHeadline?: string | null;
  betterReplacement?: { symbol: string; short: string; idealBuy: number; target1: number; stopLoss: number; decision: string } | null;
  error?: string;
}

export interface ScreenshotAnalysisResponse {
  updatedAt: string;
  indiaVix: number;
  totalValue: number;
  summary: { total: number; sellCount: number; trimCount: number; holdCount: number; addCount: number };
  verdicts: HoldingVerdict[];
  topReplacements: { symbol: string; short: string; idealBuy: number; target1: number; stopLoss: number; decision: string }[];
}

export interface BacktraderResponse {
  available: boolean;
  engine: string;
  symbol?: string;
  candles?: number;
  reason?: string;
  baseline?: { name: string; startingCash: number; endingValue: number; totalReturnPct: number; sharpe: number; maxDrawdownPct: number; closedTrades: number; winningTrades: number; winRatePct: number };
  enhanced?: { name: string; startingCash: number; endingValue: number; totalReturnPct: number; sharpe: number; maxDrawdownPct: number; closedTrades: number; winningTrades: number; winRatePct: number };
  returnDeltaPct?: number;
  drawdownSavedPct?: number;
}
