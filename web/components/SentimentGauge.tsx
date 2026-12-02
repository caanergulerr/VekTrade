import { Card } from "./ui";

function label(v: number) {
  if (v <= -0.5) return { text: "Çok Negatif", cls: "text-rose-400" };
  if (v <= -0.15) return { text: "Negatif", cls: "text-rose-300" };
  if (v < 0.15) return { text: "Nötr", cls: "text-zinc-300" };
  if (v < 0.5) return { text: "Pozitif", cls: "text-emerald-300" };
  return { text: "Çok Pozitif", cls: "text-emerald-400" };
}

/** -1..1 duygu skorunu yarım daire barometre olarak çizer. */
export default function SentimentGauge({ symbol, value, market, newsCount }: { symbol: string; value: number; market: number; newsCount: number }) {
  const v = Math.max(-1, Math.min(1, value || 0));
  const angle = (v + 1) * 90; // 0..180
  const rad = (Math.PI * (180 - angle)) / 180;
  const cx = 100, cy = 95, r = 75;
  const nx = cx + r * 0.85 * Math.cos(rad);
  const ny = cy - r * 0.85 * Math.sin(rad);
  const l = label(v);
  return (
    <Card title="Duygu Barometresi" right={<span className="text-[11px] text-zinc-500">RoBERTa · {newsCount} haber</span>}>
      <div className="flex items-center gap-4 px-4 py-3">
        <svg viewBox="0 0 200 110" className="w-40 shrink-0" role="img" aria-label={`Duygu skoru ${v.toFixed(2)}`}>
          <defs>
            <linearGradient id="sg" x1="0" x2="1">
              <stop offset="0%" stopColor="#f43f5e" />
              <stop offset="50%" stopColor="#71717a" />
              <stop offset="100%" stopColor="#10b981" />
            </linearGradient>
          </defs>
          <path d={`M ${cx - r} ${cy} A ${r} ${r} 0 0 1 ${cx + r} ${cy}`} fill="none" stroke="url(#sg)" strokeWidth="12" strokeLinecap="round" />
          <line x1={cx} y1={cy} x2={nx} y2={ny} stroke="#fafafa" strokeWidth="3" strokeLinecap="round" />
          <circle cx={cx} cy={cy} r="5" fill="#fafafa" />
        </svg>
        <div className="min-w-0">
          <div className="text-[11px] uppercase tracking-wide text-zinc-500">{symbol}</div>
          <div className={`font-mono text-2xl ${l.cls}`}>{v >= 0 ? "+" : ""}{v.toFixed(3)}</div>
          <div className={`text-sm ${l.cls}`}>{l.text}</div>
          <div className="mt-1 text-xs text-zinc-500">
            Piyasa geneli: <span className="font-mono text-zinc-300">{market >= 0 ? "+" : ""}{(market || 0).toFixed(3)}</span>
          </div>
        </div>
      </div>
    </Card>
  );
}
