"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { EquitySeries } from "@/components/EquityChart";
import JournalPanel from "@/components/JournalPanel";
import Leaderboard from "@/components/Leaderboard";
import NewsFeed from "@/components/NewsFeed";
import OfflineReportTable from "@/components/OfflineReportTable";
import OrderPanel from "@/components/OrderPanel";
import PortfolioPanel from "@/components/PortfolioPanel";
import SentimentGauge from "@/components/SentimentGauge";
import SignalsPanel from "@/components/SignalsPanel";
import TradesTable from "@/components/TradesTable";
import { Card, Dot } from "@/components/ui";
import {
  api,
  type Account,
  type Candle,
  type Config,
  type NewsItem,
  type OfflineReport,
  type Prediction,
  type StrategyOverview,
  type Trade,
} from "@/lib/api";
import { ALL_BOTS, baseAsset, colorFor, fmtPct, fmtPrice } from "@/lib/format";
import { useLiveFeed, type LiveMessage } from "@/lib/useLiveFeed";

// lightweight-charts tarayıcı API'lerine ihtiyaç duyar -> SSR kapalı
const PriceChart = dynamic(() => import("@/components/PriceChart"), { ssr: false });
const EquityChart = dynamic(() => import("@/components/EquityChart"), { ssr: false });

const INTERVAL_MS: Record<string, number> = { "1m": 6e4, "3m": 18e4, "5m": 3e5, "15m": 9e5, "30m": 18e5, "1h": 36e5, "4h": 144e5, "1d": 864e5 };
const MAX_CANDLES = 600;
const MAX_OVERLAYS = 2; // üst üste binen çizgiler okunmuyor
const TABS = [
  { id: "live", label: "Canlı İşlem" },
  { id: "compare", label: "Model Yarışı" },
  { id: "test", label: "Tahmin İsabeti" },
] as const;
type Tab = (typeof TABS)[number]["id"];

/** Tek hesabın ya da tüm bot hesaplarının işlemlerini (yeniden eskiye) getirir. */
async function loadTrades(id: string): Promise<Trade[]> {
  if (id !== ALL_BOTS) return (await api.trades(id, 200)).map((t) => ({ ...t, account_id: id }));
  const bots = (await api.accounts()).filter((a) => a.kind === "bot");
  const lists = await Promise.all(bots.map((b) => api.trades(b.id, 100).then((l) => l.map((t) => ({ ...t, account_id: b.id })))));
  return lists.flat().sort((a, b) => Date.parse(b.timestamp) - Date.parse(a.timestamp));
}

export default function Dashboard() {
  const [config, setConfig] = useState<Config | null>(null);
  const [symbol, setSymbol] = useState("BTCUSDT");
  const [candles, setCandles] = useState<Record<string, Candle[]>>({});
  const [predictions, setPredictions] = useState<Record<string, Prediction[]>>({});
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [strategies, setStrategies] = useState<StrategyOverview[]>([]);
  const [news, setNews] = useState<NewsItem[]>([]);
  const [sentiment, setSentiment] = useState<Record<string, number>>({});
  const [newsCount, setNewsCount] = useState(0);
  const [report, setReport] = useState<OfflineReport[] | null>(null);
  const [overlays, setOverlays] = useState<string[]>(["gcn_bilstm"]);
  const [tab, setTab] = useState<Tab>("live");
  // Sayfada tek hesap seçimi: portföy ve işlem geçmişi aynı hesabı gösterir
  const [account, setAccount] = useState("demo");
  const [allBotTrades, setAllBotTrades] = useState(false);
  const tradeAccount = allBotTrades ? ALL_BOTS : account;
  const [trades, setTrades] = useState<Trade[]>([]);
  const [chartTrades, setChartTrades] = useState<Trade[]>([]);
  const [equity, setEquity] = useState<EquitySeries[]>([]);
  const [error, setError] = useState<string | null>(null);

  const tradeAccountRef = useRef(tradeAccount);
  tradeAccountRef.current = tradeAccount;
  const overlaysRef = useRef(overlays);
  overlaysRef.current = overlays;

  const intervalMs = INTERVAL_MS[config?.interval ?? "1m"] ?? 6e4;
  const chartAccounts = useMemo(() => ["demo", ...overlays.map((o) => `bot-${o}`)], [overlays]);

  // ------------------------------------------------------------------ veri yükleme
  const refreshAccounts = useCallback(() => api.accounts().then(setAccounts).catch(() => {}), []);
  const refreshStrategies = useCallback(() => api.strategies().then(setStrategies).catch(() => {}), []);

  const refreshEquity = useCallback(async () => {
    const accs = await api.accounts().catch(() => [] as Account[]);
    const series = await Promise.all(
      accs.map(async (a) => ({
        id: a.id,
        label: a.kind === "bot" ? (a.strategy ?? a.name) : "demo",
        colorKey: a.kind === "bot" ? (a.strategy ?? "") : "demo",
        initial: a.initial_balance,
        points: await api.equity(a.id).catch(() => []),
      })),
    );
    setEquity(series.filter((s) => s.points.length > 1));
  }, []);

  useEffect(() => {
    (async () => {
      try {
        const cfg = await api.config();
        setConfig(cfg);
        setSymbol((s) => (cfg.symbols.includes(s) ? s : cfg.symbols[0]));
        const entries = await Promise.all(cfg.symbols.map(async (s) => [s, await api.candles(s, 500)] as const));
        setCandles(Object.fromEntries(entries));
        const sent = await api.sentiment();
        setSentiment(sent.index);
        setNewsCount(sent.news_count);
        setError(null);
      } catch (e) {
        setError(`Backend'e bağlanılamadı (${(e as Error).message}). API çalışıyor mu?`);
      }
      refreshAccounts();
      refreshStrategies();
      api.news(60).then(setNews).catch(() => {});
      api.report().then(setReport).catch(() => setReport(null));
      refreshEquity();
    })();
    const t1 = setInterval(refreshStrategies, 15_000);
    const t2 = setInterval(refreshEquity, 30_000);
    return () => {
      clearInterval(t1);
      clearInterval(t2);
    };
  }, [refreshAccounts, refreshStrategies, refreshEquity]);

  useEffect(() => {
    api.predictions(symbol, 800).then((p) => setPredictions((prev) => ({ ...prev, [symbol]: p }))).catch(() => {});
  }, [symbol]);

  useEffect(() => {
    loadTrades(tradeAccount).then(setTrades).catch(() => setTrades([]));
  }, [tradeAccount]);

  useEffect(() => {
    Promise.all(chartAccounts.map((id) => api.trades(id, 300).catch(() => [] as Trade[]))).then((lists) =>
      setChartTrades(lists.flatMap((l, i) => l.map((t) => ({ ...t, account_id: chartAccounts[i] })))),
    );
  }, [chartAccounts]);

  // ------------------------------------------------------------------ canlı akış
  const onMessage = useCallback((msg: LiveMessage) => {
    switch (msg.type) {
      case "kline": {
        const c = msg.data as Candle;
        setCandles((prev) => {
          const list = prev[c.symbol];
          if (!list) return prev;
          const last = list[list.length - 1];
          let next: Candle[];
          if (last && last.open_time === c.open_time) next = [...list.slice(0, -1), c];
          else if (!last || c.open_time > last.open_time) next = [...list, c].slice(-MAX_CANDLES);
          else return prev;
          return { ...prev, [c.symbol]: next };
        });
        break;
      }
      case "prediction": {
        const p = msg.data as Prediction;
        setPredictions((prev) => (prev[p.symbol] ? { ...prev, [p.symbol]: [...prev[p.symbol], p].slice(-2000) } : prev));
        setStrategies((prev) => prev.map((s) => (s.name === p.strategy ? { ...s, latest: { ...s.latest, [p.symbol]: p } } : s)));
        break;
      }
      case "strategy_status": {
        const { strategy, symbol: sym, status } = msg.data;
        setStrategies((prev) => prev.map((s) => (s.name === strategy ? { ...s, status: { ...s.status, [sym]: status } } : s)));
        break;
      }
      case "news":
        setNews((prev) => [msg.data as NewsItem, ...prev.filter((n) => n.id !== msg.data.id)].slice(0, 100));
        setNewsCount((n) => n + 1);
        break;
      case "sentiment":
        setSentiment(msg.data);
        break;
      case "hello":
        if (msg.data?.sentiment) setSentiment(msg.data.sentiment);
        break;
      case "portfolios":
        setAccounts(msg.data as Account[]);
        break;
      case "trade": {
        const t = msg.data as Trade;
        const sel = tradeAccountRef.current;
        if (t.account_id === sel || (sel === ALL_BOTS && t.account_id?.startsWith("bot-")))
          setTrades((prev) => [t, ...prev].slice(0, 300));
        if (t.account_id && (t.account_id === "demo" || overlaysRef.current.some((o) => `bot-${o}` === t.account_id)))
          setChartTrades((prev) => [...prev, t]);
        break;
      }
    }
  }, []);
  const connected = useLiveFeed(onMessage);

  // ------------------------------------------------------------------ türetilmiş değerler
  const symbolCandles = candles[symbol] ?? [];
  const lastPrice = symbolCandles[symbolCandles.length - 1]?.close;
  const demo = accounts.find((a) => a.id === "demo");
  const livePrices = useMemo(() => {
    const out: Record<string, number> = {};
    for (const [s, list] of Object.entries(candles)) if (list.length) out[s] = list[list.length - 1].close;
    return out;
  }, [candles]);
  const toggleOverlay = (name: string) =>
    setOverlays((o) => (o.includes(name) ? o.filter((x) => x !== name) : [...o, name].slice(-MAX_OVERLAYS)));
  const afterOrder = () => {
    refreshAccounts();
    loadTrades(tradeAccount).then(setTrades).catch(() => {});
    api.trades("demo", 300).then((l) => setChartTrades((prev) => [...prev.filter((t) => t.account_id !== "demo"), ...l.map((t) => ({ ...t, account_id: "demo" }))]));
  };

  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-20 border-b border-zinc-800 bg-zinc-950/90 backdrop-blur" style={{ top: "env(safe-area-inset-top, 0px)" }}>
        <div className="mx-auto flex max-w-[1600px] flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
          <div className="flex items-baseline gap-2">
            <span className="text-lg font-bold tracking-tight">
              Vek<span className="text-emerald-400">Trade</span>
            </span>
            <span className="hidden text-xs text-zinc-500 sm:inline">Canlı Borsa Simülasyonu</span>
          </div>
          <nav className="flex flex-wrap gap-1">
            {(config?.symbols ?? [symbol]).map((s) => {
              const list = candles[s] ?? [];
              const last = list[list.length - 1]?.close;
              const first = list[0]?.open;
              const chg = last && first ? (last / first - 1) * 100 : null;
              return (
                <button
                  key={s}
                  onClick={() => setSymbol(s)}
                  className={`rounded-lg px-3 py-1.5 text-left transition ${s === symbol ? "bg-zinc-800" : "hover:bg-zinc-900"}`}
                >
                  <div className="text-[11px] font-semibold text-zinc-400">{baseAsset(s)}/USDT</div>
                  <div className="flex items-baseline gap-2">
                    <span className="font-mono text-sm">{fmtPrice(last)}</span>
                    <span className={`font-mono text-[11px] ${chg == null ? "text-zinc-500" : chg >= 0 ? "text-emerald-400" : "text-rose-400"}`}>{fmtPct(chg, 2)}</span>
                  </div>
                </button>
              );
            })}
          </nav>
          <div className="flex gap-1 rounded-lg border border-zinc-800 p-0.5 text-xs">
            {TABS.map((t) => (
              <button
                key={t.id}
                onClick={() => setTab(t.id)}
                className={`rounded-md px-3 py-1.5 transition ${tab === t.id ? "bg-zinc-800 text-zinc-100" : "text-zinc-400 hover:text-zinc-200"}`}
              >
                {t.label}
              </button>
            ))}
          </div>
          <div className="ml-auto flex items-center gap-3 text-xs text-zinc-400">
            {config && (
              <span className="rounded border border-zinc-800 px-2 py-0.5">
                {config.market_source === "simulated" ? "Deneme verisi" : "Canlı Binance verisi"} · {({ "1m": "dakikalık", "5m": "5 dakikalık", "15m": "15 dakikalık", "1h": "saatlik", "4h": "4 saatlik", "1d": "günlük" } as Record<string, string>)[config.interval] ?? config.interval}
              </span>
            )}
            <span className="flex items-center gap-1.5">
              <Dot color={connected ? "#10b981" : "#f43f5e"} />
              {connected ? "Bağlı" : "Bağlantı yok"}
            </span>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-[1600px] space-y-4 px-4 py-4">
        {error && <div className="rounded-lg border border-rose-900 bg-rose-950/40 px-4 py-3 text-sm text-rose-300">{error}</div>}

        {tab === "live" && (
          <>
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
              <div className="min-w-0 space-y-4 lg:col-span-8">
            <Card
              title={`${baseAsset(symbol)}/USDT · ${config?.interval ?? ""}`}
              right={
                <div className="flex flex-wrap items-center gap-3 text-[11px] text-zinc-400">
                  {overlays.length === 0 && <span>Tahmin çizgisi için aşağıdan bir model seçin</span>}
                  {overlays.map((o) => (
                    <span key={o} className="flex items-center gap-1">
                      <span className="inline-block h-0.5 w-4 border-t-2 border-dashed" style={{ borderColor: colorFor(o) }} />
                      {strategies.find((s) => s.name === o)?.display_name ?? o}
                    </span>
                  ))}
                </div>
              }
            >
              <div className="h-[440px] p-1 sm:h-[480px]">
                <PriceChart candles={symbolCandles} predictions={predictions[symbol] ?? []} overlays={overlays} trades={chartTrades} intervalMs={intervalMs} />
              </div>
            </Card>
            <SignalsPanel strategies={strategies} symbol={symbol} overlays={overlays} onToggle={toggleOverlay} />
              </div>

              <div className="min-w-0 space-y-4 lg:col-span-4">
                <SentimentGauge symbol={symbol} value={sentiment[symbol] ?? 0} market={sentiment.MARKET ?? 0} newsCount={newsCount} />
                <OrderPanel
                  account={demo}
                  symbol={symbol}
                  price={lastPrice}
                  onDone={afterOrder}
                  commissionPct={config?.commission_pct}
                  slippagePct={config?.slippage_pct}
                />
                <PortfolioPanel accounts={accounts} accountId={account} onSelect={setAccount} prices={livePrices} onChange={afterOrder} />
              </div>
            </div>

            <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
              <div className="min-w-0 lg:col-span-8">
                <TradesTable trades={trades} accounts={accounts} accountId={account} allBots={allBotTrades} onAllBots={setAllBotTrades} prices={livePrices} />
              </div>
              <div className="min-w-0 lg:col-span-4">
                <NewsFeed news={news} />
              </div>
            </div>
          </>
        )}

        {tab === "compare" && (
          <>
            <Leaderboard strategies={strategies} />
            <Card title="Hesap Değerinin Zamanla Değişimi (%)">
              <div className="h-[420px] p-1">
                {equity.length ? (
                  <EquityChart series={equity} />
                ) : (
                  <p className="p-4 text-sm text-zinc-500">Grafik her dakika güncellenir…</p>
                )}
              </div>
            </Card>
          </>
        )}

        {tab === "test" && (
          <>
            <OfflineReportTable report={report} symbol={symbol} />
            <JournalPanel symbol={symbol} strategies={strategies} />
          </>
        )}

        <footer className="pb-6 pt-2 text-center text-[11px] text-zinc-600">
          VekTrade · Fırat Üniversitesi Yazılım Mühendisliği · Yatırım tavsiyesi değildir; tüm işlemler sanal bakiye ile yapılır.
        </footer>
      </main>
    </div>
  );
}
