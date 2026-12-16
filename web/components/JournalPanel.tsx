"use client";

import { useEffect, useState } from "react";
import { api, type JournalResponse, type StrategyOverview } from "@/lib/api";
import { baseAsset, colorFor, fmtPrice } from "@/lib/format";
import { BetterBadge } from "./OfflineReportTable";
import { Card, Dot } from "./ui";

const pct = (v: number | null | undefined) => (v == null || !Number.isFinite(v) ? "—" : `%${(v * 100).toFixed(1)}`);

/** Canlı tahmin karnesi: her tahmin yapıldığı anda kilitlenir, mum kapanınca puanlanır. */
export default function JournalPanel({ symbol, strategies }: { symbol: string; strategies: StrategyOverview[] }) {
  const [data, setData] = useState<JournalResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    const load = () =>
      api
        .journal(symbol, 12)
        .then((d) => alive && (setData(d), setError(null)))
        .catch((e: Error) => alive && setError(e.message));
    load();
    const t = setInterval(load, 20_000);
    return () => {
      alive = false;
      clearInterval(t);
    };
  }, [symbol]);

  const display = (n: string) => strategies.find((s) => s.name === n)?.display_name ?? n;
  const th = "px-3 py-2 text-right font-medium";

  return (
    <Card
      title={`Canlı Tahmin Karnesi · ${baseAsset(symbol)}`}
      right={
        <a className="rounded border border-zinc-700 px-2 py-0.5 text-[11px] text-zinc-300 hover:bg-zinc-800" href={api.journalCsvUrl(symbol)}>
          Excel'e aktar (CSV)
        </a>
      }
    >
      {error && <p className="px-4 py-3 text-sm text-zinc-500">Karne okunamadı: {error}</p>}
      {data && data.integrity_errors > 0 && (
        <p className="px-4 py-2 text-xs text-rose-400">Uyarı: {data.integrity_errors} kayıt sonradan değiştirilmiş görünüyor ve hesaba katılmadı.</p>
      )}
      <div className="overflow-x-auto">
        <table className="w-full min-w-[560px] text-sm">
          <thead className="text-[11px] uppercase tracking-wide text-zinc-500">
            <tr className="border-b border-zinc-800">
              <th className="px-3 py-2 text-left font-medium">Model</th>
              <th className={th} title="Sonucu belli olmuş tahmin sayısı">Tahmin sayısı</th>
              <th className={th}>Yönü doğru bilme</th>
              <th className={th} title="Tahmin edilen fiyat ile gerçek fiyat arasındaki ortalama fark">Ortalama fark ($)</th>
              <th className={th} title="'Fiyat aynı kalır' diyen basit tahminden daha isabetli mi?">Basit tahminden iyi mi?</th>
            </tr>
          </thead>
          <tbody className="font-mono">
            {strategies.map((s) => {
              const g = data?.groups[s.name]?.on_time;
              const has = g && g.samples > 0;
              return (
                <tr key={s.name} className="border-b border-zinc-800/60 last:border-0">
                  <td className="px-3 py-2 font-sans">
                    <span className="flex items-center gap-2">
                      <Dot color={colorFor(s.name)} />
                      {s.display_name}
                    </span>
                  </td>
                  <td className="px-3 py-2 text-right">{g?.samples ?? 0}</td>
                  <td className="px-3 py-2 text-right">{has ? pct(g.direction_accuracy) : "—"}</td>
                  <td className="px-3 py-2 text-right">{has ? fmtPrice(g.mae) : "—"}</td>
                  <td className="px-3 py-2 text-right">
                    <BetterBadge better={has && g.brier != null && g.baseline_brier != null ? g.brier < g.baseline_brier : null} />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {data && data.items.length > 0 && (
        <details className="border-t border-zinc-800">
          <summary className="cursor-pointer px-4 py-2 text-[11px] text-zinc-400 hover:text-zinc-200">Son {data.items.length} sonuçlanan tahmin</summary>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[560px] text-xs">
              <thead className="text-[10px] uppercase tracking-wide text-zinc-500">
                <tr>
                  <th className="px-3 py-1.5 text-left font-medium">Saat</th>
                  <th className="px-3 py-1.5 text-left font-medium">Model</th>
                  <th className="px-3 py-1.5 text-right font-medium">Tahmin</th>
                  <th className="px-3 py-1.5 text-right font-medium">Gerçek</th>
                  <th className="px-3 py-1.5 text-right font-medium">Yön</th>
                </tr>
              </thead>
              <tbody className="font-mono text-zinc-300">
                {data.items.map((i) => (
                  <tr key={i.id} className="border-t border-zinc-800/40">
                    <td className="px-3 py-1.5">{new Date(i.target_open_time).toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" })}</td>
                    <td className="px-3 py-1.5 font-sans">
                      <span className="flex items-center gap-1.5">
                        <Dot color={colorFor(i.strategy)} />
                        {display(i.strategy)}
                      </span>
                    </td>
                    <td className="px-3 py-1.5 text-right">{fmtPrice(i.point)}</td>
                    <td className="px-3 py-1.5 text-right">{fmtPrice(i.actual_close)}</td>
                    <td className="px-3 py-1.5 text-right font-sans">
                      {i.direction_correct ? <span className="text-emerald-400">✓ doğru</span> : <span className="text-rose-400">✗ yanlış</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      )}

      <p className="border-t border-zinc-800 px-4 py-2 text-[11px] leading-relaxed text-zinc-500">
        Her tahmin yapıldığı anda kilitlenir ve sonradan değiştirilemez. Fiyat belli olunca otomatik puanlanır. Sonucu henüz belli olmayan tahminler
        listeye alınmaz.
      </p>
    </Card>
  );
}
