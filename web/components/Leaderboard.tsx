import type { OfflineReport, StrategyOverview } from "@/lib/api";
import { colorFor, fmtPct, fmtUsd, pnlClass } from "@/lib/format";
import { Card, Dot } from "./ui";

const num = (v: number | null | undefined, d = 2) => (v == null || !Number.isFinite(v) ? "—" : v.toFixed(d));

export default function Leaderboard({ strategies, report, symbol }: { strategies: StrategyOverview[]; report: OfflineReport[] | null; symbol: string }) {
  const sorted = [...strategies].sort((a, b) => (b.account?.return_pct ?? -1e9) - (a.account?.return_pct ?? -1e9));
  const offline = (name: string) => report?.find((r) => r.strategy === name && r.symbol === symbol);
  const naive = report?.find((r) => r.symbol === symbol)?.naive_test;
  const th = "px-3 py-2 text-right font-medium";
  return (
    <Card title="Model Karşılaştırması · Canlı PnL ve Tahmin Başarımı" right={<span className="text-[11px] text-zinc-500">her model kendi sanal cüzdanıyla işlem yapar</span>}>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[980px] text-sm">
          <thead className="text-[11px] uppercase tracking-wide text-zinc-500">
            <tr className="border-b border-zinc-800">
              <th className="px-3 py-2 text-left font-medium">Model</th>
              <th className={th}>Özsermaye</th>
              <th className={th}>Getiri</th>
              <th className={th} title="Toplam PnL = gerçekleşen + açık pozisyon">PnL</th>
              <th className={th}>Sharpe</th>
              <th className={th}>Max DD</th>
              <th className={th}>Kazanma</th>
              <th className={th}>İşlem</th>
              <th className={th} title="Canlı tahminlerde yön doğruluğu">Canlı Yön</th>
              <th className={th} title="Canlı tahminlerde ortalama mutlak % hata">Canlı MAPE</th>
              <th className={th} title={`Geliştirme dönemi walk-forward ortalaması (${symbol}); son test kilitli`}>WF RMSE</th>
              <th className={th} title={`Geliştirme dönemi walk-forward ortalaması (${symbol}); son test kilitli`}>WF R²</th>
            </tr>
          </thead>
          <tbody className="font-mono">
            {sorted.map((s) => {
              const a = s.account;
              const o = offline(s.name);
              return (
                <tr key={s.name} className="border-b border-zinc-800/60 last:border-0">
                  <td className="px-3 py-2 font-sans">
                    <span className="flex items-center gap-2">
                      <Dot color={colorFor(s.name)} />
                      {s.display_name}
                      {o?.selected && <span className="rounded bg-sky-500/15 px-1 text-[10px] text-sky-300" title="Geliştirme döneminde ortalama Brier ile seçildi">SEÇİLDİ</span>}
                      {a?.halted && <span className="rounded bg-rose-500/15 px-1 text-[10px] text-rose-400">DURDU</span>}
                    </span>
                  </td>
                  <td className="px-3 py-2 text-right">{fmtUsd(a?.total_equity_usdt)}</td>
                  <td className={`px-3 py-2 text-right ${pnlClass(a?.return_pct)}`}>{fmtPct(a?.return_pct)}</td>
                  <td className="px-3 py-2 text-right">
                    {a ? (
                      <>
                        <div className={pnlClass(a.realized_pnl + a.unrealized_pnl)}>{fmtUsd(a.realized_pnl + a.unrealized_pnl, true)}</div>
                        <div className="text-[10px] text-zinc-500">
                          gerç. {fmtUsd(a.realized_pnl, true)} · açık {fmtUsd(a.unrealized_pnl, true)}
                        </div>
                      </>
                    ) : (
                      "—"
                    )}
                  </td>
                  <td className="px-3 py-2 text-right">{num(a?.performance.sharpe_ratio)}</td>
                  <td className="px-3 py-2 text-right text-rose-300">{fmtPct(a?.performance.max_drawdown_pct, 2, false)}</td>
                  <td className="px-3 py-2 text-right">{a?.performance.closed_trades ? fmtPct(a.performance.win_rate_pct, 0, false) : "—"}</td>
                  <td className="px-3 py-2 text-right">{a?.performance.total_trades ?? 0}</td>
                  <td className="px-3 py-2 text-right">{s.live_accuracy.direction_acc_pct == null ? "—" : fmtPct(s.live_accuracy.direction_acc_pct, 1, false)}</td>
                  <td className="px-3 py-2 text-right">{s.live_accuracy.mape_pct == null ? "—" : `${num(s.live_accuracy.mape_pct, 3)}%`}</td>
                  <td className="px-3 py-2 text-right">{o ? num(o.test.rmse, 4) : "—"}</td>
                  <td className="px-3 py-2 text-right">{o ? num(o.test.r2, 4) : "—"}</td>
                </tr>
              );
            })}
            {naive && (
              <tr className="text-zinc-500">
                <td className="px-3 py-2 font-sans italic">Naive baseline (fiyat değişmez)</td>
                <td colSpan={9} />
                <td className="px-3 py-2 text-right">{num(naive.rmse, 4)}</td>
                <td className="px-3 py-2 text-right">{num(naive.r2, 4)}</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      {!report && (
        <p className="border-t border-zinc-800 px-4 py-2 text-[11px] text-zinc-500">
          Offline (walk-forward) metrikleri için: <code className="text-zinc-300">python -m services.forecasting.train</code>
        </p>
      )}
    </Card>
  );
}
