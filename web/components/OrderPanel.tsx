"use client";

import { useState } from "react";
import { api, type Account } from "@/lib/api";
import { baseAsset, fmtPrice, fmtUsd } from "@/lib/format";
import { Card } from "./ui";

export default function OrderPanel({ account, symbol, price, onDone, commissionPct = 0.001, slippagePct = 0.0005 }: { account?: Account; symbol: string; price?: number; onDone: () => void; commissionPct?: number; slippagePct?: number }) {
  const [side, setSide] = useState<"BUY" | "SELL">("BUY");
  const [type, setType] = useState<"MARKET" | "LIMIT">("MARKET");
  const [qty, setQty] = useState("");
  const [limit, setLimit] = useState("");
  const [sl, setSl] = useState("");
  const [tp, setTp] = useState("");
  const [busy, setBusy] = useState(false);
  const [advanced, setAdvanced] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  const held = account?.holdings[symbol] ?? 0;
  const refPrice = type === "LIMIT" && Number(limit) > 0 ? Number(limit) : price ?? 0;
  const notional = Number(qty) * refPrice;

  const setFraction = (f: number) => {
    if (!account || !refPrice) return;
    const q = side === "BUY" ? (account.available_cash_usdt * f) / (refPrice * (1 + commissionPct) * (1 + slippagePct) * 1.0001) : held * f;
    setQty(q > 0 ? q.toPrecision(6) : "");
  };

  const submit = async () => {
    if (!account) return;
    setBusy(true);
    setMsg(null);
    try {
      await api.placeOrder(account.id, {
        symbol,
        side,
        type,
        quantity: Number(qty),
        ...(type === "LIMIT" ? { price: Number(limit) } : {}),
        ...(side === "BUY" && type === "MARKET" && Number(sl) > 0 ? { stop_loss: Number(sl) } : {}),
        ...(side === "BUY" && type === "MARKET" && Number(tp) > 0 ? { take_profit: Number(tp) } : {}),
      });
      setMsg({ ok: true, text: type === "MARKET" ? "İşlem gerçekleşti" : "Emir bekliyor; fiyat gelince gerçekleşecek" });
      setQty("");
      onDone();
    } catch (e) {
      setMsg({ ok: false, text: (e as Error).message });
    } finally {
      setBusy(false);
    }
  };

  const input = "w-full rounded-md border border-zinc-700 bg-zinc-950 px-2.5 py-1.5 font-mono text-sm outline-none focus:border-zinc-500";

  return (
    <Card title="Al / Sat" right={<span className="text-[11px] text-zinc-500">sanal para</span>}>
      <div className="space-y-3 p-4">
        <div className="grid grid-cols-2 gap-1 rounded-lg bg-zinc-950 p-1">
          {(["BUY", "SELL"] as const).map((s) => (
            <button
              key={s}
              onClick={() => setSide(s)}
              className={`rounded-md py-1.5 text-sm font-semibold transition ${side === s ? (s === "BUY" ? "bg-emerald-600 text-white" : "bg-rose-600 text-white") : "text-zinc-400 hover:text-zinc-200"}`}
            >
              {s === "BUY" ? "Al" : "Sat"}
            </button>
          ))}
        </div>
        <div className="flex justify-between text-xs text-zinc-500">
          <span>Güncel fiyat</span>
          <span className="font-mono text-zinc-300">{fmtPrice(price)}</span>
        </div>
        {type === "LIMIT" && (
          <label className="block text-xs text-zinc-400">
            Hangi fiyattan? (USDT)
            <input className={input} inputMode="decimal" value={limit} onChange={(e) => setLimit(e.target.value)} placeholder={fmtPrice(price)} />
          </label>
        )}
        <label className="block text-xs text-zinc-400">
          Kaç {baseAsset(symbol)}?
          <input className={input} inputMode="decimal" value={qty} onChange={(e) => setQty(e.target.value)} placeholder="0.00" />
        </label>
        <div className="grid grid-cols-4 gap-1">
          {[0.25, 0.5, 0.75, 1].map((f) => (
            <button key={f} onClick={() => setFraction(f)} className="rounded border border-zinc-800 py-1 text-[11px] text-zinc-400 hover:border-zinc-600 hover:text-zinc-200">
              %{f * 100}
            </button>
          ))}
        </div>
        <button onClick={() => setAdvanced((v) => !v)} className="text-[11px] text-zinc-500 hover:text-zinc-300">
          {advanced ? "▾" : "▸"} Gelişmiş: belirli fiyattan emir, otomatik zarar kes / kâr al
        </button>
        {advanced && (
          <div className="space-y-2 rounded-lg border border-zinc-800 p-2.5">
            <label className="flex items-center gap-2 text-xs text-zinc-400">
              <input type="checkbox" checked={type === "LIMIT"} onChange={(e) => setType(e.target.checked ? "LIMIT" : "MARKET")} className="accent-emerald-500" />
              Fiyat istediğim seviyeye gelince işlem yap
            </label>
            {side === "BUY" && type === "MARKET" && (
              <div className="grid grid-cols-2 gap-2">
                <label className="block text-xs text-zinc-400" title="Fiyat bu seviyeye düşerse otomatik satılır (Stop-Loss)">
                  Zarar kes fiyatı
                  <input className={input} inputMode="decimal" value={sl} onChange={(e) => setSl(e.target.value)} placeholder="boş bırakılabilir" />
                </label>
                <label className="block text-xs text-zinc-400" title="Fiyat bu seviyeye çıkarsa otomatik satılır (Take-Profit)">
                  Kâr al fiyatı
                  <input className={input} inputMode="decimal" value={tp} onChange={(e) => setTp(e.target.value)} placeholder="boş bırakılabilir" />
                </label>
              </div>
            )}
          </div>
        )}
        <div className="flex justify-between text-xs text-zinc-500">
          <span>Tutar ≈ <span className="font-mono text-zinc-300">{fmtUsd(Number.isFinite(notional) ? notional : 0)}</span></span>
          <span>
            {side === "BUY" ? <>Bakiye: <span className="font-mono text-zinc-300">{fmtUsd(account?.available_cash_usdt)}</span></> : <>Elindeki: <span className="font-mono text-zinc-300">{held.toPrecision(6)}</span></>}
          </span>
        </div>
        <button
          disabled={busy || !account || !(Number(qty) > 0) || (type === "LIMIT" && !(Number(limit) > 0))}
          onClick={submit}
          className={`w-full rounded-md py-2 text-sm font-semibold text-white transition disabled:cursor-not-allowed disabled:opacity-40 ${side === "BUY" ? "bg-emerald-600 hover:bg-emerald-500" : "bg-rose-600 hover:bg-rose-500"}`}
        >
          {busy ? "Gönderiliyor…" : `${side === "BUY" ? "Al" : "Sat"} ${baseAsset(symbol)}`}
        </button>
        {msg && <p className={`text-xs ${msg.ok ? "text-emerald-400" : "text-rose-400"}`}>{msg.text}</p>}
        <p className="text-[11px] leading-snug text-zinc-500" title={`Komisyon %${(commissionPct * 100).toFixed(2)}, fiyat kayması %${(slippagePct * 100).toFixed(3)} gerçek borsadaki gibi hesaba katılır.`}>
          Gerçek para kullanılmaz. Borsa masrafları gerçekteki gibi düşülür.
        </p>
      </div>
    </Card>
  );
}
