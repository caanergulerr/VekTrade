import type { OfflineReport } from "@/lib/api";
import { baseAsset, colorFor, fmtPrice } from "@/lib/format";
import { Card, Dot } from "./ui";

const pct = (v: number | null | undefined) => (v == null || !Number.isFinite(v) ? "—" : `%${(v * 100).toFixed(1)}`);

export function BetterBadge({ better }: { better: boolean | null }) {
  if (better == null) return <span className="text-zinc-600">—</span>;
  return better ? <span className="font-sans text-emerald-400">✓ Evet</span> : <span className="font-sans text-rose-400">✗ Hayır</span>;
}

/** Geçmiş veride sınama: modeller eğitimde görmedikleri dönemlerde denenir. */
export default function OfflineReportTable({ report, symbol }: { report: OfflineReport[] | null; symbol: string }) {
  const rows = report?.filter((r) => r.symbol === symbol) ?? [];
  const base = rows[0]?.naive_test;
  const baseSelected = rows.length > 0 && !rows.some((r) => r.selected);
  const better = (b?: number) => (b == null || base?.brier == null ? null : b < base.brier);
  const th = "px-3 py-2 text-right font-medium";
  return (
    <Card
      title={`Geçmiş Veride Sınav · ${baseAsset(symbol)}`}
      right={<span className="text-[11px] text-zinc-500">modeller eğitimde görmedikleri günlerde denendi</span>}
    >
      {rows.length === 0 ? (
        <p className="px-4 py-3 text-sm text-zinc-500">Henüz sınav yapılmadı.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[560px] text-sm">
            <thead className="text-[11px] uppercase tracking-wide text-zinc-500">
              <tr className="border-b border-zinc-800">
                <th className="px-3 py-2 text-left font-medium">Model</th>
                <th className={th} title="Fiyatın yükseleceğini / düşeceğini doğru bilme oranı">Yönü doğru bilme</th>
                <th className={th} title="Tahmin edilen fiyat ile gerçek fiyat arasındaki ortalama fark">Ortalama fark ($)</th>
                <th className={th} title="Model, 'fiyat aynı kalır' diyen basit tahminden daha isabetli mi? (olasılık skoruna göre)">
                  Basit tahminden iyi mi?
                </th>
              </tr>
            </thead>
            <tbody className="font-mono">
              {rows.map((r) => (
                <tr key={r.strategy} className="border-b border-zinc-800/60">
                  <td className="px-3 py-2 font-sans">
                    <span className="flex items-center gap-2">
                      <Dot color={colorFor(r.strategy)} />
                      {r.display_name}
                      {r.selected && <span className="rounded bg-sky-500/15 px-1 text-[10px] text-sky-300">EN İYİ</span>}
                    </span>
                  </td>
                  <td className="px-3 py-2 text-right">{pct(r.test.direction_acc)}</td>
                  <td className="px-3 py-2 text-right">{fmtPrice(r.test.mae)}</td>
                  <td className="px-3 py-2 text-right">
                    <BetterBadge better={better(r.test.brier)} />
                  </td>
                </tr>
              ))}
              {base && (
                <tr className="text-zinc-500">
                  <td className="px-3 py-2 font-sans italic">
                    Basit tahmin: &quot;fiyat aynı kalır&quot;
                    {baseSelected && <span className="ml-2 rounded bg-sky-500/15 px-1 text-[10px] not-italic text-sky-300">EN İYİ</span>}
                  </td>
                  <td className="px-3 py-2 text-right">{pct(base.direction_acc)}</td>
                  <td className="px-3 py-2 text-right">{fmtPrice(base.mae)}</td>
                  <td className="px-3 py-2 text-right font-sans">ölçüt</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}
