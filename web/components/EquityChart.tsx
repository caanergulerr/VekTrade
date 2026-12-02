"use client";

import { ColorType, createChart, LineSeries, type IChartApi, type ISeriesApi, type UTCTimestamp } from "lightweight-charts";
import { useEffect, useRef } from "react";
import { colorFor } from "@/lib/format";

export interface EquitySeries {
  id: string;
  label: string;
  colorKey: string;
  points: { timestamp: number; equity: number }[];
  initial: number;
}

/** Her hesabın getirisini (%) aynı eksende gösterir: farklı başlangıç bakiyeleri karşılaştırılabilir. */
export default function EquityChart({ series }: { series: EquitySeries[] }) {
  const el = useRef<HTMLDivElement>(null);
  const chart = useRef<IChartApi | null>(null);
  const lines = useRef<Map<string, ISeriesApi<"Line">>>(new Map());

  useEffect(() => {
    if (!el.current) return;
    const c = createChart(el.current, {
      autoSize: true,
      layout: { background: { type: ColorType.Solid, color: "transparent" }, textColor: "#a1a1aa", attributionLogo: false },
      grid: { vertLines: { visible: false }, horzLines: { color: "rgba(63,63,70,0.25)" } },
      rightPriceScale: { borderColor: "#27272a" },
      timeScale: { borderColor: "#27272a", timeVisible: true, secondsVisible: false },
      localization: { priceFormatter: (v: number) => `${v >= 0 ? "+" : ""}${v.toFixed(2)}%` },
    });
    chart.current = c;
    const map = lines.current;
    return () => {
      c.remove();
      map.clear();
    };
  }, []);

  useEffect(() => {
    const c = chart.current;
    if (!c) return;
    const ids = new Set(series.map((s) => s.id));
    for (const [id, s] of lines.current) {
      if (!ids.has(id)) {
        c.removeSeries(s);
        lines.current.delete(id);
      }
    }
    for (const s of series) {
      let line = lines.current.get(s.id);
      if (!line) {
        line = c.addSeries(LineSeries, {
          color: colorFor(s.colorKey),
          lineWidth: s.colorKey === "demo" ? 1 : 2,
          priceLineVisible: false,
          title: s.label,
        });
        lines.current.set(s.id, line);
      }
      const seen = new Set<number>();
      line.setData(
        s.points
          .map((p) => ({ time: Math.floor(p.timestamp / 1000) as UTCTimestamp, value: (p.equity / s.initial - 1) * 100 }))
          .filter((p) => (seen.has(p.time) ? false : (seen.add(p.time), true))),
      );
    }
    c.timeScale().fitContent();
  }, [series]);

  return <div ref={el} className="h-full w-full" />;
}
