import type { StrategyOverview } from "@/lib/api";
import { colorFor, fmtPct, fmtPrice } from "@/lib/format";
import { Card, Dot, SignalBadge } from "./ui";

export default function SignalsPanel({
  strategies,
  symbol,
  overlays,
  onToggle,
}: {
  strategies: StrategyOverview[];
  symbol: string;
  overlays: string[];
  onToggle: (name: string) => void;
}) {
  return (
    <Card title={`Modellerin Önerisi · ${symbol.replace(/USDT$/, "")}`} right={<span className="text-[11px] text-zinc-500">tıkla: tahmini grafikte gör</span>}>
      <div className="grid grid-cols-1 gap-2 p-3 sm:grid-cols-2 xl:grid-cols-4">
        {strategies.map((s) => {
          const p = s.latest[symbol];
          const status = s.status[symbol] ?? "—";
          const on = overlays.includes(s.name);
          return (
            <button
              key={s.name}
              onClick={() => onToggle(s.name)}
              className={`rounded-lg border p-3 text-left transition ${on ? "border-zinc-600 bg-zinc-800/60" : "border-zinc-800 bg-zinc-950/40 hover:border-zinc-700"}`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="flex min-w-0 items-center gap-2 text-sm font-medium">
                  <Dot color={colorFor(s.name)} />
                  <span className="truncate">{s.display_name}</span>
                </span>
                <SignalBadge signal={p?.signal} />
              </div>
              {p ? (
                <div className="mt-2 grid grid-cols-2 gap-x-2 font-mono text-xs text-zinc-400">
                  <span>Sonraki fiyat</span>
                  <span className="text-right text-zinc-200">{fmtPrice(p.predicted_price)}</span>
                  <span>Değişim</span>
                  <span className={`text-right ${p.predicted_return > 0 ? "text-emerald-400" : p.predicted_return < 0 ? "text-rose-400" : ""}`}>
                    {fmtPct(p.predicted_return * 100, 3)}
                  </span>
                  <span>Güven</span>
                  <span className="text-right">{(p.confidence * 100).toFixed(0)}%</span>
                </div>
              ) : (
                <p className="mt-2 text-xs text-zinc-500">
                  {status === "training" ? "Model eğitiliyor…" : status.startsWith("error") ? status : "Sıradaki tahmin bekleniyor…"}
                </p>
              )}
            </button>
          );
        })}
      </div>
    </Card>
  );
}
