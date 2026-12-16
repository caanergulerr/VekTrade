import type { Account, Trade } from "@/lib/api";
import { baseAsset, colorFor, fmtPrice, fmtQty, fmtUsd, pnlClass } from "@/lib/format";
import { Card, Dot } from "./ui";

const REASON: Record<string, string> = { manual: "Elle", stop_loss: "Zarar kes", take_profit: "Kâr al" };

export default function TradesTable({
  trades,
  accounts,
  accountId,
  allBots,
  onAllBots,
  prices,
}: {
  trades: Trade[];
  accounts: Account[];
  /** Portföy panelinde seçili hesap (tek hesap seçimi sayfada ortaktır) */
  accountId: string;
  allBots: boolean;
  onAllBots: (v: boolean) => void;
  prices: Record<string, number>;
}) {
  // Bir alış, aynı hesap+sembolde kendisinden sonra satış yoksa hâlâ açıktır
  const isClosed = (b: Trade) =>
    trades.some(
      (s) => s.side === "SELL" && s.account_id === b.account_id && s.symbol === b.symbol && Date.parse(s.timestamp) > Date.parse(b.timestamp),
    );
  const cols = allBots ? 7 : 6;
  const name = accounts.find((a) => a.id === accountId)?.name ?? accountId;
  return (
    <Card
      title={`İşlem Geçmişi · ${allBots ? "tüm botlar" : name}`}
      className="max-h-[460px]"
      right={
        <label className="flex cursor-pointer items-center gap-1.5 text-[11px] text-zinc-400">
          <input type="checkbox" checked={allBots} onChange={(e) => onAllBots(e.target.checked)} className="accent-emerald-500" />
          tüm botlar
        </label>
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
              <th className="px-3 py-2 text-right font-medium">Kâr / Zarar</th>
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
                  {t.side === "BUY" ? "Alış" : "Satış"} {baseAsset(t.symbol)}
                </td>
                <td className="px-3 py-1.5 text-right">{fmtPrice(t.price)}</td>
                <td className="px-3 py-1.5 text-right">{fmtQty(t.quantity)}</td>
                <PnlCell t={t} closed={t.side === "BUY" && isClosed(t)} price={prices[t.symbol]} />
                <td className="px-3 py-1.5 font-sans text-zinc-400">{REASON[t.reason] ?? (t.reason.startsWith("signal:") ? "Model önerisi" : t.reason)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

function PnlCell({ t, closed, price }: { t: Trade; closed: boolean; price?: number }) {
  if (t.side === "SELL")
    return (
      <td className={`px-3 py-1.5 text-right ${pnlClass(t.realized_pnl)}`} title="Bu satıştan elde edilen kâr/zarar (masraflar dahil)">
        {fmtUsd(t.realized_pnl, true)}
      </td>
    );
  if (closed)
    return (
      <td className="px-3 py-1.5 text-right font-sans text-zinc-500" title="Bu alım satıldı; kâr/zarar satış satırında">
        satıldı
      </td>
    );
  if (price == null) return <td className="px-3 py-1.5 text-right text-zinc-600">—</td>;
  const pnl = (price - t.price) * t.quantity - t.fee;
  return (
    <td className={`px-3 py-1.5 text-right ${pnlClass(pnl)}`} title="Henüz satılmadı: güncel fiyata göre anlık kâr/zarar">
      {fmtUsd(pnl, true)} <span className="font-sans text-[10px] text-zinc-500">elde</span>
    </td>
  );
}
