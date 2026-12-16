import type { StrategyOverview } from "@/lib/api";
import { colorFor, fmtPct, fmtUsd, pnlClass } from "@/lib/format";
import { Card, Dot } from "./ui";

const num = (v: number | null | undefined, d = 2) => (v == null || !Number.isFinite(v) ? "—" : v.toFixed(d));

/** Botların canlı işlem performansı. Tahmin doğruluğu metrikleri "Test & Doğrulama" sekmesindedir. */
export default function Leaderboard({ strategies }: { strategies: StrategyOverview[] }) {
  const sorted = [...strategies].sort((a, b) => (b.account?.return_pct ?? -1e9) - (a.account?.return_pct ?? -1e9));
  const th = "px-3 py-2 text-right font-medium";
  return (
    <Card title="Model Karşılaştırması · Canlı İşlem Performansı" right={<span className="text-[11px] text-zinc-500">her model kendi sanal cüzdanıyla işlem yapar</span>}>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[640px] text-sm">
          <thead className="text-[11px] uppercase tracking-wide text-zinc-500">
            <tr className="border-b border-zinc-800">
              <th className="px-3 py-2 text-left font-medium">Model</th>
              <th className={th}>Getiri</th>
              <th className={th} title="Toplam PnL = gerçekleşen + açık pozisyon (ayrıntı için üzerine gelin)">PnL</th>
              <th className={th} title="Riske göre düzeltilmiş getiri">Sharpe</th>
              <th className={th} title="En büyük tepe-dip düşüşü">Max DD</th>
              <th className={th}>İşlem</th>
            </tr>
          </thead>
          <tbody className="font-mono">
            {sorted.map((s) => {
              const a = s.account;
              const pnl = a ? a.realized_pnl + a.unrealized_pnl : null;
              return (
                <tr key={s.name} className="border-b border-zinc-800/60 last:border-0">
                  <td className="px-3 py-2 font-sans">
                    <span className="flex items-center gap-2">
                      <Dot color={colorFor(s.name)} />
                      {s.display_name}
                      {a?.halted && <span className="rounded bg-rose-500/15 px-1 text-[10px] text-rose-400">DURDU</span>}
                    </span>
                  </td>
                  <td className={`px-3 py-2 text-right ${pnlClass(a?.return_pct)}`}>{fmtPct(a?.return_pct)}</td>
                  <td
                    className={`px-3 py-2 text-right ${pnlClass(pnl)}`}
                    title={a ? `gerçekleşen ${fmtUsd(a.realized_pnl, true)} · açık ${fmtUsd(a.unrealized_pnl, true)}` : undefined}
                  >
                    {fmtUsd(pnl, true)}
                  </td>
                  <td className="px-3 py-2 text-right">{num(a?.performance.sharpe_ratio)}</td>
                  <td className="px-3 py-2 text-right text-rose-300">{fmtPct(a?.performance.max_drawdown_pct, 2, false)}</td>
                  <td className="px-3 py-2 text-right" title={a?.performance.closed_trades ? `kazanma oranı ${fmtPct(a.performance.win_rate_pct, 0, false)}` : undefined}>
                    {a?.performance.total_trades ?? 0}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </Card>
  );
}
