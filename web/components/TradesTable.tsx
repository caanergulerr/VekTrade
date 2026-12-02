import type { Account, Trade } from "@/lib/api";
import { ALL_BOTS, baseAsset, colorFor, fmtPrice, fmtQty, fmtUsd, pnlClass } from "@/lib/format";
import { Card, Dot } from "./ui";

const REASON: Record<string, string> = { manual: "Manuel", stop_loss: "Stop-Loss", take_profit: "Take-Profit" };

export default function TradesTable({
  trades,
  accounts,
  accountId,
  onAccount,
}: {
  trades: Trade[];
  accounts: Account[];
  accountId: string;
  onAccount: (id: string) => void;
}) {
  const allBots = accountId === ALL_BOTS;
  const cols = allBots ? 7 : 6;
  return (
    <Card
      title="İşlem Geçmişi"
      className="max-h-[460px]"
      right={
        <select
          value={accountId}
          onChange={(e) => onAccount(e.target.value)}
          className="rounded border border-zinc-700 bg-zinc-950 px-2 py-0.5 text-xs text-zinc-300"
        >
          <option value={ALL_BOTS}>Tüm botlar</option>
          {accounts.map((a) => (
            <option key={a.id} value={a.id}>
              {a.name}
            </option>
          ))}
        </select>
      }
    >
      <div className="max-h-[410px] overflow-auto">
        <table className="w-full min-w-[520px] text-xs">
          <thead className="sticky top-0 bg-zinc-900 text-[11px] uppercase tracking-wide text-zinc-500">
            <tr>
              <th className="px-3 py-2 text-left font-medium">Zaman</th>
              {allBots && <th className="px-3 py-2 text-left font-medium">Bot</th>}
              <th className="px-3 py-2 text-left font-medium">İşlem</th>
              <th className="px-3 py-2 text-right font-medium">Fiyat</th>
              <th className="px-3 py-2 text-right font-medium">Miktar</th>
              <th className="px-3 py-2 text-right font-medium">PnL</th>
              <th className="px-3 py-2 text-left font-medium">Neden</th>
            </tr>
          </thead>
          <tbody className="font-mono">
            {trades.length === 0 && (
              <tr>
                <td colSpan={cols} className="px-3 py-6 text-center font-sans text-zinc-500">
                  Henüz işlem yok
                </td>
              </tr>
            )}
            {trades.map((t) => (
              <tr key={`${t.account_id ?? ""}-${t.id}`} className="border-t border-zinc-800/60">
                <td className="px-3 py-1.5 text-zinc-500">{new Date(t.timestamp).toLocaleTimeString("tr-TR")}</td>
                {allBots && (
                  <td className="px-3 py-1.5 font-sans">
                    <span className="flex items-center gap-1.5">
                      <Dot color={colorFor(t.account_id?.replace(/^bot-/, ""))} />
                      {t.account_id?.replace(/^bot-/, "")}
                    </span>
                  </td>
                )}
                <td className={`px-3 py-1.5 ${t.side === "BUY" ? "text-emerald-400" : "text-rose-400"}`}>
                  {t.side} {baseAsset(t.symbol)}
                </td>
                <td className="px-3 py-1.5 text-right">{fmtPrice(t.price)}</td>
                <td className="px-3 py-1.5 text-right">{fmtQty(t.quantity)}</td>
                <td className={`px-3 py-1.5 text-right ${t.side === "SELL" ? pnlClass(t.realized_pnl) : "text-zinc-600"}`}>
                  {t.side === "SELL" ? fmtUsd(t.realized_pnl, true) : <span title="PnL pozisyon kapanınca (satışta) gerçekleşir; açık PnL Portföy panelinde">açılış</span>}
                </td>
                <td className="px-3 py-1.5 font-sans text-zinc-400">{REASON[t.reason] ?? (t.reason.startsWith("signal:") ? "Model sinyali" : t.reason)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}
