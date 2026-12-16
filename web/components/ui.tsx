import type { ReactNode } from "react";

export function Card({ title, right, children, className = "" }: { title?: ReactNode; right?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`flex min-w-0 flex-col rounded-xl border border-zinc-800 bg-zinc-900/60 ${className}`}>
      {(title || right) && (
        <header className="flex items-center justify-between gap-3 border-b border-zinc-800 px-4 py-2.5">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-zinc-400">{title}</h2>
          {right}
        </header>
      )}
      <div className="min-h-0 flex-1">{children}</div>
    </section>
  );
}

export function SignalBadge({ signal }: { signal?: string }) {
  const cls =
    signal === "BUY"
      ? "bg-emerald-500/15 text-emerald-400 ring-emerald-500/30"
      : signal === "SELL"
        ? "bg-rose-500/15 text-rose-400 ring-rose-500/30"
        : "bg-zinc-500/15 text-zinc-400 ring-zinc-500/30";
  const text = signal === "BUY" ? "AL" : signal === "SELL" ? "SAT" : signal === "HOLD" ? "BEKLE" : "—";
  return <span className={`inline-flex rounded px-1.5 py-0.5 text-[11px] font-semibold ring-1 ring-inset ${cls}`}>{text}</span>;
}

export function Stat({ label, value, className = "" }: { label: string; value: ReactNode; className?: string }) {
  return (
    <div className="min-w-0">
      <div className="text-[11px] uppercase tracking-wide text-zinc-500">{label}</div>
      <div className={`truncate font-mono text-sm ${className}`}>{value}</div>
    </div>
  );
}

export function Dot({ color }: { color: string }) {
  return <span className="inline-block h-2 w-2 shrink-0 rounded-full" style={{ background: color }} />;
}
