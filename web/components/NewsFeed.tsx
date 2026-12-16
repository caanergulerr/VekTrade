"use client";

import { useState } from "react";
import type { NewsItem } from "@/lib/api";
import { baseAsset, timeAgo } from "@/lib/format";
import { Card } from "./ui";

function Score({ v }: { v: number | null }) {
  if (v == null) return <span className="text-zinc-600">…</span>;
  const cls = v > 0.15 ? "text-emerald-400" : v < -0.15 ? "text-rose-400" : "text-zinc-400";
  return <span className={`font-mono ${cls}`}>{v >= 0 ? "+" : ""}{v.toFixed(2)}</span>;
}

const COLLAPSED = 5;

export default function NewsFeed({ news }: { news: NewsItem[] }) {
  const [all, setAll] = useState(false);
  const shown = all ? news : news.slice(0, COLLAPSED);
  return (
    <Card
      title="Haber Akışı & Duygu Skorları"
      className="max-h-[460px]"
      right={
        news.length > COLLAPSED && (
          <button onClick={() => setAll((v) => !v)} className="text-[11px] text-zinc-400 hover:text-zinc-200">
            {all ? "daralt" : `tümü (${news.length})`}
          </button>
        )
      }
    >
      <ul className="h-full max-h-[410px] divide-y divide-zinc-800/70 overflow-y-auto">
        {news.length === 0 && <li className="p-4 text-sm text-zinc-500">Haberler yükleniyor…</li>}
        {shown.map((n) => (
          <li key={n.id} className="flex gap-3 px-4 py-2.5">
            <div className="w-11 shrink-0 pt-0.5 text-right text-xs"><Score v={n.sentiment} /></div>
            <div className="min-w-0">
              <a href={n.url} target="_blank" rel="noreferrer" className="line-clamp-2 text-sm text-zinc-200 hover:text-white">
                {n.title}
              </a>
              <div className="mt-0.5 flex flex-wrap gap-x-2 text-[11px] text-zinc-500">
                <span>{n.source}</span>
                <span>{timeAgo(n.published_at)}</span>
                {n.symbols.map((s) => (
                  <span key={s} className="text-zinc-400">#{baseAsset(s)}</span>
                ))}
              </div>
            </div>
          </li>
        ))}
      </ul>
    </Card>
  );
}
