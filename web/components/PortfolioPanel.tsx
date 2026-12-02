"use client";

import { api, type Account } from "@/lib/api";
import { baseAsset, fmtPct, fmtPrice, fmtQty, fmtUsd, pnlClass } from "@/lib/format";
import { Card, Stat } from "./ui";

export default function PortfolioPanel({ account, onChange }: { account?: Account; onChange: () => void }) {
  if (!account) return <Card title="Portföy"><p className="p-4 text-sm text-zinc-500">Yükleniyor…</p></Card>;
  const reset = async () => {
    await api.reset(account.id);
    onChange();
  };
  return (
    <Card
      title="Portföy"
      right={
        <button onClick={reset} className="text-[11px] text-zinc-500 hover:text-rose-400">
          Sıfırla
        </button>
      }
    >
      <div className="space-y-4 p-4">
        <div>
          <div className="text-[11px] uppercase tracking-wide text-zinc-500">Toplam özsermaye</div>
          <div className="font-mono text-2xl">{fmtUsd(account.total_equity_usdt)}</div>
          <div className={`font-mono text-sm ${pnlClass(account.total_pnl)}`}>
            {fmtUsd(account.total_pnl, true)} ({fmtPct(account.return_pct)})
          </div>
        </div>
        <div className="grid grid-cols-2 gap-3">
          <Stat label="Nakit" value={fmtUsd(account.cash_usdt)} />
          <Stat label="Gerçekleşen" value={fmtUsd(account.realized_pnl, true)} className={pnlClass(account.realized_pnl)} />
          <Stat label="Gerçekleşmemiş" value={fmtUsd(account.unrealized_pnl, true)} className={pnlClass(account.unrealized_pnl)} />
          <Stat label="İşlem" value={account.trades_count} />
        </div>
        {account.positions.length > 0 && (
          <div className="space-y-2">
            <div className="text-[11px] uppercase tracking-wide text-zinc-500">Pozisyonlar</div>
            {account.positions.map((p) => (
              <div key={p.symbol} className="rounded-lg border border-zinc-800 bg-zinc-950/50 p-2.5 text-xs">
                <div className="flex justify-between">
                  <span className="font-semibold">{baseAsset(p.symbol)} <span className="font-mono font-normal text-zinc-400">{fmtQty(p.quantity)}</span></span>
                  <span className={`font-mono ${pnlClass(p.unrealized_pnl)}`}>{fmtUsd(p.unrealized_pnl, true)} ({fmtPct(p.unrealized_pnl_pct)})</span>
                </div>
                <div className="mt-1 flex justify-between font-mono text-zinc-500">
                  <span>Ort. {fmtPrice(p.avg_price)}</span>
                  <span>
                    {p.stop_loss ? `SL ${fmtPrice(p.stop_loss)}` : ""} {p.take_profit ? `TP ${fmtPrice(p.take_profit)}` : ""}
                  </span>
                </div>
              </div>
            ))}
          </div>
        )}
        {account.open_orders.length > 0 && (
          <div className="space-y-1.5">
            <div className="text-[11px] uppercase tracking-wide text-zinc-500">Açık emirler</div>
            {account.open_orders.map((o) => (
              <div key={o.id} className="flex items-center justify-between text-xs">
                <span className={o.side === "BUY" ? "text-emerald-400" : "text-rose-400"}>
                  {o.side} {fmtQty(o.quantity)} {baseAsset(o.symbol)} @ <span className="font-mono">{fmtPrice(o.price)}</span>
                </span>
                <button
                  onClick={async () => {
                    await api.cancelOrder(account.id, o.id);
                    onChange();
                  }}
                  className="text-zinc-500 hover:text-rose-400"
                >
                  İptal
                </button>
              </div>
            ))}
          </div>
        )}
      </div>
    </Card>
  );
}
