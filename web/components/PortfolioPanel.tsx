"use client";

import { api, type Account } from "@/lib/api";
import { baseAsset, colorFor, fmtPct, fmtPrice, fmtQty, fmtUsd, pnlClass } from "@/lib/format";
import { Card, Dot, Stat } from "./ui";

/** Sunucudan gelen özet her mum kapanışında güncellenir; açık pozisyon PnL'i burada her fiyat tick'inde yeniden hesaplanır. */
function withLivePrices(a: Account, prices: Record<string, number>): Account {
  let assets = 0;
  let unrealized = 0;
  const positions = a.positions.map((p) => {
    const price = prices[p.symbol] ?? p.price;
    const value = p.quantity * price;
    const upnl = (price - p.avg_price) * p.quantity;
    assets += value;
    unrealized += upnl;
    return { ...p, price, value_usdt: value, unrealized_pnl: upnl, unrealized_pnl_pct: p.avg_price ? (price / p.avg_price - 1) * 100 : 0 };
  });
  const equity = a.cash_usdt + assets;
  return {
    ...a,
    positions,
    unrealized_pnl: unrealized,
    total_equity_usdt: equity,
    total_pnl: equity - a.initial_balance,
    return_pct: (equity / a.initial_balance - 1) * 100,
  };
}

export default function PortfolioPanel({
  accounts,
  accountId,
  onSelect,
  prices,
  onChange,
}: {
  accounts: Account[];
  accountId: string;
  onSelect: (id: string) => void;
  prices: Record<string, number>;
  onChange: () => void;
}) {
  const raw = accounts.find((a) => a.id === accountId);
  const selector = (
    <select
      value={accountId}
      onChange={(e) => onSelect(e.target.value)}
      className="rounded border border-zinc-700 bg-zinc-950 px-2 py-0.5 text-xs text-zinc-300"
    >
      {accounts.map((a) => (
        <option key={a.id} value={a.id}>
          {a.name}
        </option>
      ))}
    </select>
  );
  if (!raw)
    return (
      <Card title="Portföy" right={selector}>
        <p className="p-4 text-sm text-zinc-500">Yükleniyor…</p>
      </Card>
    );

  const account = withLivePrices(raw, prices);
  const isUser = account.kind === "user";
  const reset = async () => {
    await api.reset(account.id);
    onChange();
  };

  return (
    <Card title="Portföy" right={selector}>
      <div className="space-y-4 p-4">
        <div className="flex items-start justify-between gap-2">
          <div>
            <div className="flex items-center gap-1.5 text-[11px] uppercase tracking-wide text-zinc-500">
              {!isUser && <Dot color={colorFor(account.strategy)} />}
              Hesabın toplam değeri
            </div>
            <div className="font-mono text-2xl">{fmtUsd(account.total_equity_usdt)}</div>
          </div>
          {isUser && (
            <button onClick={reset} className="text-[11px] text-zinc-500 hover:text-rose-400">
              Sıfırla
            </button>
          )}
        </div>

        <div className="rounded-lg border border-zinc-800 bg-zinc-950/50 p-3">
          <div className="text-[11px] uppercase tracking-wide text-zinc-500">Toplam kâr / zarar</div>
          <div className={`font-mono text-xl ${pnlClass(account.total_pnl)}`}>
            {fmtUsd(account.total_pnl, true)} <span className="text-sm">({fmtPct(account.return_pct)})</span>
          </div>
          <div className="mt-2 grid grid-cols-2 gap-3">
            <Stat label="Satılanlardan" value={fmtUsd(account.realized_pnl, true)} className={pnlClass(account.realized_pnl)} />
            <Stat label="Eldekilerden" value={fmtUsd(account.unrealized_pnl, true)} className={pnlClass(account.unrealized_pnl)} />
          </div>
        </div>

        <div className="grid grid-cols-3 gap-3">
          <Stat label="Nakit" value={fmtUsd(account.cash_usdt)} />
          <Stat label="İşlem sayısı" value={account.trades_count} />
          <Stat label="Ödenen masraf" value={fmtUsd(account.performance?.total_fees ?? 0)} className="text-zinc-400" />
        </div>
        {account.halted && <p className="text-xs text-rose-400">Bu bot çok zarar ettiği için yeni alım yapmayı durdurdu.</p>}

        <div className="space-y-2">
          <div className="text-[11px] uppercase tracking-wide text-zinc-500">Elimdeki coinler</div>
          {account.positions.length === 0 && <p className="text-xs text-zinc-500">Elde coin yok</p>}
          {account.positions.map((p) => (
            <div key={p.symbol} className="rounded-lg border border-zinc-800 bg-zinc-950/50 p-2.5 text-xs">
              <div className="flex justify-between gap-2">
                <span className="font-semibold">
                  {baseAsset(p.symbol)} <span className="font-mono font-normal text-zinc-400">{fmtQty(p.quantity)}</span>
                </span>
                <span className={`font-mono ${pnlClass(p.unrealized_pnl)}`}>
                  {fmtUsd(p.unrealized_pnl, true)} ({fmtPct(p.unrealized_pnl_pct)})
                </span>
              </div>
              <div className="mt-1 flex justify-between gap-2 font-mono text-zinc-500">
                <span>
                  Ort. {fmtPrice(p.avg_price)} → {fmtPrice(p.price)}
                </span>
                <span>
                  {p.stop_loss ? `SL ${fmtPrice(p.stop_loss)}` : ""} {p.take_profit ? `TP ${fmtPrice(p.take_profit)}` : ""}
                </span>
              </div>
            </div>
          ))}
        </div>

        {account.open_orders.length > 0 && (
          <div className="space-y-1.5">
            <div className="text-[11px] uppercase tracking-wide text-zinc-500">Bekleyen emirler</div>
            {account.open_orders.map((o) => (
              <div key={o.id} className="flex items-center justify-between text-xs">
                <span className={o.side === "BUY" ? "text-emerald-400" : "text-rose-400"}>
                  {o.side} {fmtQty(o.quantity)} {baseAsset(o.symbol)} @ <span className="font-mono">{fmtPrice(o.price)}</span>
                </span>
                {isUser && (
                  <button
                    onClick={async () => {
                      await api.cancelOrder(account.id, o.id);
                      onChange();
                    }}
                    className="text-zinc-500 hover:text-rose-400"
                  >
                    İptal
                  </button>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </Card>
  );
}
