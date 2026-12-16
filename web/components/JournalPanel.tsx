"use client";

import { useEffect, useState } from "react";
import { api, type JournalResponse, type JournalScores, type ProtocolReport, type StrategyOverview } from "@/lib/api";
import { baseAsset, colorFor, fmtPrice } from "@/lib/format";
import { Card, Dot } from "./ui";

const f = (v: number | null | undefined, d = 4) => (v == null || !Number.isFinite(v) ? "—" : v.toFixed(d));
const pct = (v: number | null | undefined, d = 1) => (v == null || !Number.isFinite(v) ? "—" : `${(v * 100).toFixed(d)}%`);

/** Model referanstan iyiyse yeşil, kötüyse kırmızı (düşük = iyi metrikler için). */
function vsBase(model: number | null, base: number | null) {
  if (model == null || base == null) return "";
  return model < base ? "text-emerald-400" : model > base ? "text-rose-400" : "";
}

function ScoreCells({ s }: { s: JournalScores }) {
  return (
    <>
      <td className="px-3 py-2 text-right">{s.samples}</td>
      <td className={`px-3 py-2 text-right ${vsBase(s.brier, s.baseline_brier)}`}>{f(s.brier)}</td>
      <td className="px-3 py-2 text-right text-zinc-500">{f(s.baseline_brier)}</td>
      <td className="px-3 py-2 text-right">{pct(s.direction_accuracy)}</td>
      <td className={`px-3 py-2 text-right ${vsBase(s.mae, s.naive_mae)}`}>{f(s.mae, 3)}</td>
      <td className="px-3 py-2 text-right text-zinc-500">{f(s.naive_mae, 3)}</td>
      <td className="px-3 py-2 text-right">{pct(s.interval_coverage)}</td>
    </>
  );
}

export default function JournalPanel({ symbol, strategies }: { symbol: string; strategies: StrategyOverview[] }) {
  const [data, setData] = useState<JournalResponse | null>(null);
  const [protocol, setProtocol] = useState<ProtocolReport | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    const load = () =>
      api
        .journal(symbol, 12)
        .then((d) => alive && (setData(d), setError(null)))
        .catch((e: Error) => alive && setError(e.message));
    load();
    api.protocolReport().then(setProtocol).catch(() => setProtocol(null));
    const t = setInterval(load, 20_000);
    return () => {
      alive = false;
      clearInterval(t);
    };
  }, [symbol]);

  const names = strategies.map((s) => s.name);
  const display = (n: string) => strategies.find((s) => s.name === n)?.display_name ?? n;
  const sel = protocol?.selection?.[symbol];
  const th = "px-3 py-2 text-right font-medium";

  return (
    <Card
      title={`Değişmez Tahmin Günlüğü · ${baseAsset(symbol)}`}
      right={
        <div className="flex items-center gap-3 text-[11px] text-zinc-500">
          {data && <span>{data.total} kayıt</span>}
          {data && data.integrity_errors > 0 && <span className="text-rose-400">{data.integrity_errors} bozuk kayıt!</span>}
          <a className="rounded border border-zinc-700 px-2 py-0.5 text-zinc-300 hover:bg-zinc-800" href={api.journalCsvUrl(symbol)}>
            CSV
          </a>
        </div>
      }
    >
      {error && <p className="px-4 py-3 text-sm text-zinc-500">Günlük okunamadı: {error}</p>}
      <div className="overflow-x-auto">
        <table className="w-full min-w-[900px] text-sm">
          <thead className="text-[11px] uppercase tracking-wide text-zinc-500">
            <tr className="border-b border-zinc-800">
              <th className="px-3 py-2 text-left font-medium">Model · zamanında kayıtlar</th>
              <th className={th} title="Sonuçlanmış zamanında (on_time) tahmin sayısı">Örnek</th>
              <th className={th} title="Olasılık hatası (düşük iyi)">Brier</th>
              <th className={th} title="Tarihsel yükseliş oranı referansının Brier skoru">Ref. Brier</th>
              <th className={th} title="P(yükseliş) ≥ 0.5 ise yükseliş tahmini">Yön</th>
              <th className={th} title="Nokta tahmini ortalama mutlak hata (USDT)">MAE</th>
              <th className={th} title="Değişimsiz fiyat referansının MAE'si">Naive MAE</th>
              <th className={th} title="Gerçekleşmenin %80 bantta kalma oranı (hedef ≈ %80)">Bant</th>
              <th className={th} title="Geç kayıtlar ayrı tutulur; toplu skora karışmaz">Geç</th>
              <th className={th}>Bekleyen</th>
              <th className={th} title="Kaynak kapanışı sonradan değişti: ilk sonuç korunur, kayıt skordan çıkar">Revizyon</th>
            </tr>
          </thead>
          <tbody className="font-mono">
            {names.map((n) => {
              const g = data?.groups[n];
              return (
                <tr key={n} className="border-b border-zinc-800/60 last:border-0">
                  <td className="px-3 py-2 font-sans">
                    <span className="flex items-center gap-2">
                      <Dot color={colorFor(n)} />
                      {display(n)}
                      {sel?.selected === n && (
                        <span className="rounded bg-sky-500/15 px-1 text-[10px] text-sky-300" title="Offline walk-forward Brier ile seçilen model">
                          SEÇİLDİ
                        </span>
                      )}
                    </span>
                  </td>
                  {g ? <ScoreCells s={g.on_time} /> : <td colSpan={7} className="px-3 py-2 text-right text-zinc-600">kayıt yok</td>}
                  <td className="px-3 py-2 text-right text-zinc-400">{g?.late_total ?? 0}</td>
                  <td className="px-3 py-2 text-right text-zinc-400">{g?.pending ?? 0}</td>
                  <td className={`px-3 py-2 text-right ${g?.revision_alerts ? "text-amber-400" : "text-zinc-400"}`}>{g?.revision_alerts ?? 0}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {data && data.items.length > 0 && (
        <details className="border-t border-zinc-800">
          <summary className="cursor-pointer px-4 py-2 text-[11px] text-zinc-400 hover:text-zinc-200">Son {data.items.length} kayıt</summary>
          <div className="overflow-x-auto">
          <table className="w-full min-w-[900px] text-xs">
            <thead className="text-[10px] uppercase tracking-wide text-zinc-500">
              <tr>
                <th className="px-3 py-1.5 text-left font-medium">Hedef mum</th>
                <th className="px-3 py-1.5 text-left font-medium">Model</th>
                <th className="px-3 py-1.5 text-left font-medium">Kayıt</th>
                <th className="px-3 py-1.5 text-right font-medium">Referans</th>
                <th className="px-3 py-1.5 text-right font-medium">Tahmin [%80 bant]</th>
                <th className="px-3 py-1.5 text-right font-medium">P(↑)</th>
                <th className="px-3 py-1.5 text-right font-medium">Gerçekleşen</th>
              </tr>
            </thead>
            <tbody className="font-mono text-zinc-300">
              {data.items.map((i) => (
                <tr key={i.id} className="border-t border-zinc-800/40" title={`SHA-256: ${i.id}`}>
                  <td className="px-3 py-1.5">{new Date(i.target_open_time).toLocaleTimeString("tr-TR")}</td>
                  <td className="px-3 py-1.5 font-sans">
                    <span className="flex items-center gap-1.5">
                      <Dot color={colorFor(i.strategy)} />
                      {display(i.strategy)}
                    </span>
                  </td>
                  <td className={`px-3 py-1.5 font-sans ${i.mode === "late" ? "text-amber-400" : "text-zinc-400"}`}>
                    {i.mode === "on_time" ? "zamanında" : "geç"}
                  </td>
                  <td className="px-3 py-1.5 text-right">{fmtPrice(i.reference_close)}</td>
                  <td className="px-3 py-1.5 text-right">
                    {fmtPrice(i.point)} <span className="text-zinc-500">[{fmtPrice(i.lower)} – {fmtPrice(i.upper)}]</span>
                  </td>
                  <td className="px-3 py-1.5 text-right">{(i.probability_up * 100).toFixed(1)}%</td>
                  <td className="px-3 py-1.5 text-right">
                    {i.actual_close == null ? (
                      <span className="text-zinc-500">bekliyor</span>
                    ) : (
                      <span className={i.direction_correct ? "text-emerald-400" : "text-rose-400"}>{fmtPrice(i.actual_close)}</span>
                    )}
                    {i.has_revision && <span className="ml-1 text-amber-400" title="Revizyon uyarısı">⚠</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          </div>
        </details>
      )}

      <p className="border-t border-zinc-800 px-4 py-2 text-[11px] leading-relaxed text-zinc-500">
        Her tahmin hedef mum başlamadan önceki veriyle bir kez mühürlenir (SHA-256), sonradan değiştirilemez. Hedef mumun ilk ¼&apos;ünde
        yapılan kayıt <em>zamanında</em>, sonrası <em>geç</em> sayılır. Yeşil/kırmızı = referanstan iyi/kötü.
        {protocol && (
          <>
            {" "}
            Offline protokol <code className="text-zinc-400">{protocol.protocol}</code> · sürüm{" "}
            <code className="text-zinc-400">{protocol.version_sha256.slice(0, 12)}</code> · son test: {protocol.final_test_status}
            {sel && <> · {baseAsset(symbol)} için seçilen: <span className="text-sky-300">{sel.selected === "historical_rate" ? "tarihsel oran (referans)" : display(sel.selected)}</span></>}
          </>
        )}
      </p>
    </Card>
  );
}
