import type { OfflineReport } from "@/lib/api";
import { baseAsset, colorFor } from "@/lib/format";
import { Card, Dot } from "./ui";

const f = (v: number | null | undefined, d = 4) => (v == null || !Number.isFinite(v) ? "—" : v.toFixed(d));
const pct = (v: number | null | undefined) => (v == null || !Number.isFinite(v) ? "—" : `${(v * 100).toFixed(1)}%`);

/** Offline protokol: geliştirme dönemi walk-forward ortalamaları (son test kilitli). */
export default function OfflineReportTable({ report, symbol }: { report: OfflineReport[] | null; symbol: string }) {
  const rows = report?.filter((r) => r.symbol === symbol) ?? [];
  const base = rows[0]?.naive_test;
  const baseSelected = rows.length > 0 && !rows.some((r) => r.selected);
  const th = "px-3 py-2 text-right font-medium";
  return (
    <Card
      title={`Offline Test · Walk-forward (${baseAsset(symbol)})`}
      right={<span className="text-[11px] text-zinc-500">3 ilerleyen pencere · seçim: ortalama Brier</span>}
    >
      {rows.length === 0 ? (
        <p className="px-4 py-3 text-sm text-zinc-500">
          Rapor yok. Üretmek için: <code className="text-zinc-300">python -m services.forecasting.train</code>
        </p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[640px] text-sm">
            <thead className="text-[11px] uppercase tracking-wide text-zinc-500">
              <tr className="border-b border-zinc-800">
                <th className="px-3 py-2 text-left font-medium">Model</th>
                <th className={th} title="Olasılık hatası (düşük iyi) — seçim ölçütü">Brier</th>
                <th className={th}>RMSE</th>
                <th className={th} title="P(yükseliş) ≥ 0.5 ise yükseliş">Yön</th>
                <th className={th} title="Gerçekleşmenin %80 bantta kalma oranı (hedef ≈ %80)">Bant</th>
              </tr>
            </thead>
            <tbody className="font-mono">
              {rows.map((r) => (
                <tr key={r.strategy} className="border-b border-zinc-800/60">
                  <td className="px-3 py-2 font-sans">
                    <span className="flex items-center gap-2">
                      <Dot color={colorFor(r.strategy)} />
                      {r.display_name}
                      {r.selected && <span className="rounded bg-sky-500/15 px-1 text-[10px] text-sky-300">SEÇİLDİ</span>}
                    </span>
                  </td>
                  <td className="px-3 py-2 text-right">{f(r.test.brier)}</td>
                  <td className="px-3 py-2 text-right">{f(r.test.rmse)}</td>
                  <td className="px-3 py-2 text-right">{pct(r.test.direction_acc)}</td>
                  <td className="px-3 py-2 text-right">{pct(r.test.band_coverage)}</td>
                </tr>
              ))}
              {base && (
                <tr className="text-zinc-500">
                  <td className="px-3 py-2 font-sans italic">
                    Referans: fiyat değişmez / tarihsel oran
                    {baseSelected && <span className="ml-2 rounded bg-sky-500/15 px-1 text-[10px] not-italic text-sky-300">SEÇİLDİ</span>}
                  </td>
                  <td className="px-3 py-2 text-right">{f(base.brier)}</td>
                  <td className="px-3 py-2 text-right">{f(base.rmse)}</td>
                  <td className="px-3 py-2 text-right">{pct(base.direction_acc)}</td>
                  <td className="px-3 py-2 text-right">{pct(base.band_coverage)}</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}
