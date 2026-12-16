import type { StrategyOverview } from "@/lib/api";
import { colorFor, fmtPct, fmtUsd, pnlClass } from "@/lib/format";
import { Card, Dot } from "./ui";

/** Botların canlı işlem performansı (her model kendi sanal cüzdanıyla işlem yapar). */
export default function Leaderboard({ strategies }: { strategies: StrategyOverview[] }) {
  const sorted = [...strategies].sort((a, b) => (b.account?.return_pct ?? -1e9) - (a.account?.return_pct ?? -1e9));
  const th = "px-3 py-2 text-right font-medium";
  return (
    <Card title="Hangi Model Daha Çok Kazandı?" right={<span className="text-[11px] text-zinc-500">her model 10.000$ sanal parayla başladı</span>}>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[560px] text-sm">
          <thead className="text-[11px] uppercase tracking-wide text-zinc-500">
            <tr className="border-b border-zinc-800">
              <th className="px-3 py-2 text-left font-medium">Sıra · Model</th>
              <th className={th}>Kazanç</th>
              <th className={th}>Kâr / Zarar</th>
              <th className={th} title="Hesabın zirveden en fazla ne kadar düştüğü">En büyük düşüş</th>
              <th className={th}>İşlem sayısı</th>
            </tr>
          </thead>
          <tbody className="font-mono">
            {sorted.map((s, i) => {
              const a = s.account;
              const pnl = a ? a.realized_pnl + a.unrealized_pnl : null;
              return (
                <tr key={s.name} className="border-b border-zinc-800/60 last:border-0">
                  <td className="px-3 py-2 font-sans">
                    <span className="flex items-center gap-2">
                      <span className="w-4 text-zinc-500">{i + 1}.</span>
                      <Dot color={colorFor(s.name)} />
                      {s.display_name}
                      {a?.halted && (
                        <span className="rounded bg-rose-500/15 px-1 text-[10px] text-rose-400" title="Çok zarar ettiği için yeni alım yapmayı durdurdu">
                          DURDU
                        </span>
                      )}
                    </span>
                  </td>
                  <td className={`px-3 py-2 text-right ${pnlClass(a?.return_pct)}`}>{fmtPct(a?.return_pct)}</td>
                  <td className={`px-3 py-2 text-right ${pnlClass(pnl)}`}>{fmtUsd(pnl, true)}</td>
                  <td className="px-3 py-2 text-right text-rose-300">{fmtPct(a?.performance.max_drawdown_pct, 2, false)}</td>
                  <td className="px-3 py-2 text-right">{a?.performance.total_trades ?? 0}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </Card>
  );
}
