import React, { useEffect, useRef } from 'react';
import {
  CandlestickSeries,
  ColorType,
  createChart,
  createSeriesMarkers,
  HistogramSeries,
  LineSeries,
  LineStyle,
} from 'lightweight-charts';
import type { IChartApi, ISeriesApi, Time } from 'lightweight-charts';
import type { StockAnalysis } from '../types';

interface Props {
  data: StockAnalysis;
  overlays: {
    sma20: boolean;
    sma50: boolean;
    sma200: boolean;
    ema9: boolean;
    ema21: boolean;
    bb: boolean;
    sr: boolean;
    plan: boolean;
    patterns: boolean;
  };
}

export const CandleChart: React.FC<Props> = ({ data, overlays }) => {
  const containerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el || !data.candles.length) return;

    if (chartRef.current) {
      chartRef.current.remove();
      chartRef.current = null;
    }

    const chart = createChart(el, {
      width: el.clientWidth,
      height: 410,
      layout: {
        background: { type: ColorType.Solid, color: '#0c1322' },
        textColor: '#94a3b8',
        fontFamily: 'JetBrains Mono, monospace',
        fontSize: 11,
      },
      grid: {
        vertLines: { color: '#172236' },
        horzLines: { color: '#172236' },
      },
      crosshair: {
        vertLine: { color: '#38bdf8', width: 1, style: LineStyle.Dashed, labelBackgroundColor: '#0284c7' },
        horzLine: { color: '#38bdf8', width: 1, style: LineStyle.Dashed, labelBackgroundColor: '#0284c7' },
      },
      rightPriceScale: { borderColor: '#1e293b' },
      timeScale: { borderColor: '#1e293b', timeVisible: false },
    });
    chartRef.current = chart;

    const candleSeries = chart.addSeries(CandlestickSeries, {
      upColor: '#10b981',
      downColor: '#ef4444',
      borderVisible: false,
      wickUpColor: '#10b981',
      wickDownColor: '#ef4444',
    });

    candleSeries.setData(
      data.candles.map((c) => ({
        time: c.time as Time,
        open: c.open,
        high: c.high,
        low: c.low,
        close: c.close,
      }))
    );

    // Volume histogram at bottom 18%
    const volSeries = chart.addSeries(HistogramSeries, {
      priceFormat: { type: 'volume' },
      priceScaleId: '',
    });
    volSeries.priceScale().applyOptions({
      scaleMargins: { top: 0.82, bottom: 0 },
    });
    volSeries.setData(
      data.candles.map((c) => ({
        time: c.time as Time,
        value: c.volume,
        color: c.close >= c.open ? 'rgba(16, 185, 129, 0.25)' : 'rgba(239, 68, 68, 0.25)',
      }))
    );

    const addOverlayLine = (arr: (number | null)[], color: string, width: 1 | 2 = 1, style = LineStyle.Solid, title = '') => {
      const series = chart.addSeries(LineSeries, {
        color,
        lineWidth: width,
        lineStyle: style,
        priceLineVisible: false,
        lastValueVisible: Boolean(title),
        title,
      });
      const pts = data.indicators.times
        .map((t, idx) => (arr[idx] !== null && arr[idx] !== undefined ? { time: t as Time, value: arr[idx] as number } : null))
        .filter((x): x is { time: Time; value: number } => x !== null);
      series.setData(pts);
      return series;
    };

    if (overlays.sma20) addOverlayLine(data.indicators.sma20, '#fbbf24', 1, LineStyle.Solid, 'SMA20');
    if (overlays.sma50) addOverlayLine(data.indicators.sma50, '#38bdf8', 2, LineStyle.Solid, 'SMA50');
    if (overlays.sma200) addOverlayLine(data.indicators.sma200, '#c084fc', 2, LineStyle.Solid, 'SMA200');
    if (overlays.ema9) addOverlayLine(data.indicators.ema9, '#2dd4bf', 1, LineStyle.Dotted);
    if (overlays.ema21) addOverlayLine(data.indicators.ema21, '#fb7185', 1, LineStyle.Dotted);
    if (overlays.bb) {
      addOverlayLine(data.indicators.bbUpper, 'rgba(148,163,184,0.65)', 1, LineStyle.Dashed);
      addOverlayLine(data.indicators.bbLower, 'rgba(148,163,184,0.65)', 1, LineStyle.Dashed);
    }

    // Horizontal Support / Resistance lines
    if (overlays.sr) {
      data.supportResistance.supports.slice(0, 2).forEach((s, idx) => {
        candleSeries.createPriceLine({
          price: s.price,
          color: '#10b981',
          lineWidth: 1,
          lineStyle: LineStyle.Dashed,
          axisLabelVisible: true,
          title: `S${idx + 1}`,
        });
      });
      data.supportResistance.resistances.slice(0, 2).forEach((r, idx) => {
        candleSeries.createPriceLine({
          price: r.price,
          color: '#ef4444',
          lineWidth: 1,
          lineStyle: LineStyle.Dashed,
          axisLabelVisible: true,
          title: `R${idx + 1}`,
        });
      });
    }

    // Pre-trade Stop-Loss & Target levels
    if (overlays.plan) {
      const tp = data.ensemble.tradePlan;
      candleSeries.createPriceLine({
        price: tp.stopLoss,
        color: '#f43f5e',
        lineWidth: 2,
        lineStyle: LineStyle.Solid,
        axisLabelVisible: true,
        title: 'SL',
      });
      candleSeries.createPriceLine({
        price: tp.target1,
        color: '#22c55e',
        lineWidth: 2,
        lineStyle: LineStyle.Solid,
        axisLabelVisible: true,
        title: 'T1',
      });
    }

    // Candlestick pattern markers
    if (overlays.patterns && data.patterns.length) {
      const validTimes = new Set(data.candles.map((c) => c.time));
      const markers = data.patterns
        .filter((p) => validTimes.has(p.time))
        .map((p) => ({
          time: p.time as Time,
          position: (p.bias === 'Bullish' ? 'belowBar' : p.bias === 'Bearish' ? 'aboveBar' : 'inBar') as 'belowBar' | 'aboveBar' | 'inBar',
          color: p.bias === 'Bullish' ? '#10b981' : p.bias === 'Bearish' ? '#ef4444' : '#f59e0b',
          shape: (p.bias === 'Bullish' ? 'arrowUp' : p.bias === 'Bearish' ? 'arrowDown' : 'circle') as 'arrowUp' | 'arrowDown' | 'circle',
          text: p.pattern.replace(' Engulfing', '').replace('Shooting Star', 'Star'),
        }));
      if (markers.length) {
        createSeriesMarkers(candleSeries as ISeriesApi<'Candlestick'>, markers);
      }
    }

    chart.timeScale().fitContent();

    const ro = new ResizeObserver(() => {
      if (containerRef.current && chartRef.current) {
        chartRef.current.applyOptions({ width: containerRef.current.clientWidth });
      }
    });
    ro.observe(el);

    return () => {
      ro.disconnect();
      if (chartRef.current) {
        chartRef.current.remove();
        chartRef.current = null;
      }
    };
  }, [data, overlays]);

  return <div ref={containerRef} className="w-full h-[410px] rounded-xl overflow-hidden" />;
};
