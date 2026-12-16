"use client";

import {
  CandlestickSeries,
  ColorType,
  createChart,
  createSeriesMarkers,
  CrosshairMode,
  HistogramSeries,
  LineSeries,
  LineStyle,
  type IChartApi,
  type ISeriesApi,
  type ISeriesMarkersPluginApi,
  type SeriesMarker,
  type Time,
  type UTCTimestamp,
} from "lightweight-charts";
import { useEffect, useRef } from "react";
import type { Candle, Prediction, Trade } from "@/lib/api";
import { colorFor } from "@/lib/format";

const ts = (ms: number) => Math.floor(ms / 1000) as UTCTimestamp;

interface Props {
  candles: Candle[];
  predictions: Prediction[];
  overlays: string[];
  trades: Trade[];
  intervalMs: number;
}

export default function PriceChart({ candles, predictions, overlays, trades, intervalMs }: Props) {
  const firstCandleTime = candles.length ? candles[0].open_time : -Infinity;
  const el = useRef<HTMLDivElement>(null);
  const chart = useRef<IChartApi | null>(null);
  const candleSeries = useRef<ISeriesApi<"Candlestick"> | null>(null);
  const volumeSeries = useRef<ISeriesApi<"Histogram"> | null>(null);
  const lines = useRef<Map<string, ISeriesApi<"Line">>>(new Map());
  const markers = useRef<ISeriesMarkersPluginApi<Time> | null>(null);
  const loadedKey = useRef<string>("");

  // grafik kurulumu
  useEffect(() => {
    if (!el.current) return;
    const c = createChart(el.current, {
      autoSize: true,
      layout: {
        background: { type: ColorType.Solid, color: "transparent" },
        textColor: "#a1a1aa",
        fontFamily: "var(--font-mono)",
        attributionLogo: false,
      },
      grid: { vertLines: { color: "rgba(63,63,70,0.25)" }, horzLines: { color: "rgba(63,63,70,0.25)" } },
      crosshair: { mode: CrosshairMode.Normal },
      rightPriceScale: { borderColor: "#27272a" },
      timeScale: { borderColor: "#27272a", timeVisible: true, secondsVisible: false, rightOffset: 4 },
    });
    candleSeries.current = c.addSeries(CandlestickSeries, {
      upColor: "#10b981",
      downColor: "#f43f5e",
      borderVisible: false,
      wickUpColor: "#10b981",
      wickDownColor: "#f43f5e",
    });
    volumeSeries.current = c.addSeries(HistogramSeries, {
      priceScaleId: "vol",
      priceFormat: { type: "volume" },
      lastValueVisible: false,
      priceLineVisible: false,
    });
    c.priceScale("vol").applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });
    markers.current = createSeriesMarkers(candleSeries.current, []);
    chart.current = c;
    const lineMap = lines.current;
    return () => {
      c.remove();
      chart.current = null;
      lineMap.clear();
      loadedKey.current = "";
    };
  }, []);

  // mumlar: sembol değişince setData, aksi halde update
  useEffect(() => {
    const cs = candleSeries.current;
    const vs = volumeSeries.current;
    if (!cs || !vs || candles.length === 0) return;
    const key = `${candles[0].symbol}:${candles[0].open_time}`;
    const toBar = (k: Candle) => ({ time: ts(k.open_time), open: k.open, high: k.high, low: k.low, close: k.close });
    const toVol = (k: Candle) => ({
      time: ts(k.open_time),
      value: k.volume,
      color: k.close >= k.open ? "rgba(16,185,129,0.35)" : "rgba(244,63,94,0.35)",
    });
    if (loadedKey.current.split(":")[0] !== candles[0].symbol || loadedKey.current === "") {
      cs.setData(candles.map(toBar));
      vs.setData(candles.map(toVol));
      chart.current?.timeScale().fitContent();
      loadedKey.current = key;
      return;
    }
    const last = candles[candles.length - 1];
    try {
      cs.update(toBar(last));
      vs.update(toVol(last));
    } catch {
      cs.setData(candles.map(toBar));
      vs.setData(candles.map(toVol));
    }
  }, [candles]);

  // tahmin çizgileri
  useEffect(() => {
    const c = chart.current;
    if (!c) return;
    const wanted = new Set(overlays);
    for (const [name, series] of lines.current) {
      if (!wanted.has(name)) {
        c.removeSeries(series);
        lines.current.delete(name);
      }
    }
    for (const name of overlays) {
      let s = lines.current.get(name);
      if (!s) {
        s = c.addSeries(LineSeries, {
          color: colorFor(name),
          lineWidth: 2,
          lineStyle: LineStyle.Dashed,
          priceLineVisible: false,
          lastValueVisible: true,
          crosshairMarkerVisible: false,
          title: name,
        });
        lines.current.set(name, s);
      }
      const seen = new Set<number>();
      // Grafikteki ilk mumdan eski tahminleri gösterme (ör. haftalar önceki oturumdan kalanlar)
      const points = predictions
        .filter((p) => p.strategy === name && p.target_time >= firstCandleTime)
        .map((p) => ({ time: ts(p.target_time), value: p.predicted_price }))
        .filter((p) => (seen.has(p.time) ? false : (seen.add(p.time), true)))
        .sort((a, b) => a.time - b.time);
      // Tahmin akışında boşluk varsa (sunucu kapalıydı, model eğitiliyordu) çizgiyi kes:
      // araya boş (whitespace) nokta koyulmazsa iki uzak nokta düz bir köprüyle birleşir.
      const gapSec = (intervalMs / 1000) * 1.5;
      const data: ({ time: UTCTimestamp; value: number } | { time: UTCTimestamp })[] = [];
      points.forEach((p, i) => {
        if (i > 0 && p.time - points[i - 1].time > gapSec) {
          data.push({ time: (points[i - 1].time + intervalMs / 1000) as UTCTimestamp });
        }
        data.push(p);
      });
      s.setData(data);
    }
  }, [predictions, overlays, firstCandleTime, intervalMs]);

  // işlem işaretleri
  useEffect(() => {
    if (!markers.current) return;
    const symbol = candles[0]?.symbol;
    const firstTime = candles[0]?.open_time ?? 0;
    const m: SeriesMarker<Time>[] = trades
      .filter((t) => t.symbol === symbol)
      .map((t) => {
        const ms = Date.parse(t.timestamp);
        return { t, bar: Math.floor(ms / intervalMs) * intervalMs };
      })
      .filter(({ bar }) => bar >= firstTime)
      .sort((a, b) => a.bar - b.bar)
      .map(({ t, bar }) => ({
        time: ts(bar),
        position: t.side === "BUY" ? "belowBar" : "aboveBar",
        color: t.side === "BUY" ? "#10b981" : "#f43f5e",
        shape: t.side === "BUY" ? "arrowUp" : "arrowDown",
        text: t.reason.startsWith("signal:") ? t.side[0] : t.reason === "manual" ? `${t.side[0]}·siz` : t.reason.toUpperCase(),
      }));
    markers.current.setMarkers(m);
  }, [trades, candles, intervalMs]);

  return <div ref={el} className="h-full w-full" />;
}
