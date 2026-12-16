"""TradingCore: canlı sistemin orkestratörü.

Akış:
  market.kline  ──► MarketState ──► (her tick) limit / SL / TP eşleme
                                └─► (mum kapanışı) strateji tahminleri ─► bot sinyalleri ─► paper trading
  news.scored   ──► SentimentIndex (+ DB) ──► stratejilere anlık duygu skoru
Tüm olaylar `broadcast` geri çağrısıyla WebSocket istemcilerine iletilir.
"""
from __future__ import annotations

import asyncio
import logging
import time
from collections import deque
from collections.abc import Awaitable, Callable
from functools import partial
from typing import Any

import pandas as pd

from services.core.bus import EventBus
from services.core.config import Settings
from services.core.schemas import TOPIC_KLINE, TOPIC_NEWS_SCORED, Candle, NewsItem
from services.core.utils import json_safe
from services.db.models import PredictionRow
from services.db.session import Database
from services.features.indicators import candles_to_frame
from services.forecasting.base import BaseForecastingStrategy
from services.forecasting.probabilistic import band, code_digest, digest, file_digest, prob_up, up_rate
from services.forecasting.registry import checkpoint_path, create_strategy
from services.ingestion.binance import BinanceKlineStream, fetch_history
from services.ingestion.news import NewsCollector
from services.ingestion.simulated import SimulatedKlineStream, generate_history
from services.journal.ledger import ForecastJournal
from services.orchestrator.market_state import MarketState
from services.paper_trading.engine import EPS
from services.paper_trading.risk import RiskManager
from services.paper_trading.service import TradingService, bot_account_id
from services.sentiment.analyzer import create_analyzer
from services.sentiment.index import SentimentIndex, fetch_fear_greed_history
from services.sentiment.worker import SentimentWorker

log = logging.getLogger(__name__)
Broadcast = Callable[[dict[str, Any]], Awaitable[None]]


async def _noop_broadcast(_: dict[str, Any]) -> None:
    return None


class TradingCore:
    def __init__(self, settings: Settings, bus: EventBus, db: Database, broadcast: Broadcast | None = None):
        self.s, self.bus, self.db = settings, bus, db
        self.broadcast = broadcast or _noop_broadcast
        self.market = MarketState(maxlen=max(settings.history_limit, 300) + 50)
        self.sentiment = SentimentIndex(settings.sentiment_half_life_minutes)
        self.trading = TradingService(db, settings.initial_balance, settings.commission_pct, settings.slippage_pct)
        self.risk = RiskManager(settings.position_fraction, settings.stop_loss_pct, settings.take_profit_pct,
                                settings.max_drawdown_pct)
        self.journal = ForecastJournal(db, settings.journal_on_time_fraction) if settings.journal_enabled else None
        self.code_hash = code_digest()
        self.model_hashes: dict[tuple[str, str], str] = {}
        self.strategies: dict[str, dict[str, BaseForecastingStrategy]] = {}
        self.status: dict[str, dict[str, str]] = {}
        self.latest_predictions: dict[str, dict[str, dict[str, Any]]] = {}
        self.recent_news: deque[dict[str, Any]] = deque(maxlen=200)
        self._tasks: list[asyncio.Task] = []
        self._fng: pd.DataFrame | None = None
        self.started_at = time.time()

    @property
    def periods_per_year(self) -> float:
        return 365 * 24 * 3600 / self.s.interval_seconds

    # ------------------------------------------------------------------ yaşam döngüsü
    async def start(self) -> None:
        await self.trading.load(self.s.strategies)
        # Sistem kapalıyken fiyat takip edilemedi; bitmemiş işlemler açılışta iptal edilir ki
        # aradaki fiyat sıçraması sahte kâr/zarar (ör. gecikmiş stop-loss) üretmesin
        await self.trading.void_open_positions(self.s.void_open_positions_on_start)
        await self._backfill()
        await self._load_news()
        self._init_strategies()
        await self.prune_predictions()
        if self.journal is not None:
            res = await self.journal.settle_from_db(self.s.interval)
            log.info("Tahmin günlüğü başlangıç sonuçlandırması: %s", res)
        # Önce abonelikler (mesaj kaçırmamak için), sonra üreticiler
        kline_sub = self.bus.subscribe(TOPIC_KLINE)
        news_sub = self.bus.subscribe(TOPIC_NEWS_SCORED)
        self._spawn(self._consume_klines(kline_sub), "klines")
        self._spawn(self._consume_news(news_sub), "news")
        if self.s.run_ingestion:
            self._spawn(self._market_stream().run(), "market-stream")
        if self.s.run_news:
            self._spawn(NewsCollector(self.s.news_feeds, self.s.symbols, self.bus, self.s.news_poll_seconds).run(),
                        "news-collector")
        if self.s.run_sentiment:
            factory = partial(create_analyzer, self.s.sentiment_backend, self.s.sentiment_model)
            self._spawn(SentimentWorker(self.bus, factory).run(), "sentiment-worker")
        if self.s.auto_train:
            self._spawn(self._auto_train(), "auto-train")
        log.info("TradingCore başladı: %s @ %s, stratejiler=%s", self.s.symbols, self.s.interval, self.s.strategies)

    async def stop(self) -> None:
        for t in self._tasks:
            t.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)

    def _spawn(self, coro, name: str) -> None:
        async def guarded():
            try:
                await coro
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001
                log.exception("Arka plan görevi çöktü: %s", name)
        self._tasks.append(asyncio.create_task(guarded(), name=name))

    def _market_stream(self):
        if self.s.market_source == "simulated":
            last = {s: p for s in self.s.symbols if (p := self.market.last_price(s)) is not None}
            return SimulatedKlineStream(self.s.symbols, self.s.interval, self.bus, last_closes=last)
        return BinanceKlineStream(self.s.binance_ws_url, self.s.symbols, self.s.interval, self.bus)

    # ------------------------------------------------------------------ başlangıç verisi
    async def _history(self, symbol: str, n: int) -> list[Candle]:
        if self.s.market_source == "simulated":
            return generate_history(symbol, self.s.interval, n)
        return await fetch_history(self.s.binance_rest_url, symbol, self.s.interval, n)

    async def _backfill(self) -> None:
        for sym in self.s.symbols:
            try:
                candles = await self._history(sym, self.s.history_limit)
                self.market.set_history(sym, candles)
                await self.db.upsert_candles(candles)
                log.info("%s: %d geçmiş mum yüklendi", sym, len(candles))
            except Exception as exc:  # noqa: BLE001
                log.error("%s geçmiş verisi alınamadı: %s", sym, exc)

    async def _load_news(self) -> None:
        for d in reversed(await self.db.recent_news(200)):
            item = NewsItem.from_dict(d)
            self.sentiment.add(item)
            self.recent_news.appendleft(d)

    def _init_strategies(self) -> None:
        for name in self.s.strategies:
            self.strategies[name], self.status[name] = {}, {}
            for sym in self.s.symbols:
                try:
                    strat = create_strategy(name, sym, self.s.interval, window_size=self.s.window_size,
                                            signal_threshold=self.s.signal_threshold,
                                            checkpoint_dir=self.s.checkpoint_dir,
                                            **({"epochs": self.s.train_epochs, "threshold_quantile": self.s.signal_threshold_quantile}
                                               if name != "rsi_ema" else {}))
                except Exception as exc:  # noqa: BLE001 (ör. torch kurulu değil)
                    self.status[name][sym] = f"error: {exc}"
                    log.warning("Strateji oluşturulamadı %s/%s: %s", name, sym, exc)
                    continue
                self.strategies[name][sym] = strat
                self._refresh_model_hash(name, sym)
                self.status[name][sym] = "ready" if strat.is_ready else (
                    "pending" if self.s.auto_train else "untrained")

    # ------------------------------------------------------------------ otomatik eğitim
    async def _auto_train(self) -> None:
        if any(not st.is_ready for per in self.strategies.values() for st in per.values()) and \
                self.s.market_source != "simulated":
            try:
                self._fng = await fetch_fear_greed_history()
            except Exception as exc:  # noqa: BLE001
                log.warning("Fear & Greed geçmişi alınamadı: %s", exc)
        data_cache: dict[str, pd.DataFrame] = {}
        for name, per_symbol in self.strategies.items():
            for sym, strat in per_symbol.items():
                if strat.is_ready:
                    continue
                await self._set_status(name, sym, "training")
                try:
                    if sym not in data_cache:
                        data_cache[sym] = candles_to_frame(await self._history(sym, self.s.train_candles))
                    metrics = await asyncio.to_thread(strat.train, data_cache[sym], self._fng)
                    await asyncio.to_thread(strat.save, checkpoint_path(self.s.checkpoint_dir, name, sym,
                                                                        self.s.interval))
                    self._refresh_model_hash(name, sym)
                    log.info("Eğitildi %s/%s: %s", name, sym, metrics)
                    await self._set_status(name, sym, "ready")
                except Exception as exc:  # noqa: BLE001
                    log.exception("Eğitim başarısız %s/%s", name, sym)
                    await self._set_status(name, sym, f"error: {exc}")

    async def prune_predictions(self) -> int:
        """Grafik tahminlerini (predictions tablosu) son `history_limit` mumla sınırlar; daha eskiler
        (ör. haftalar önceki oturumdan kalanlar) silinir. Değişmez tahmin günlüğüne dokunulmaz."""
        from sqlalchemy import delete

        cutoff = int(time.time() * 1000) - self.s.history_limit * self.s.interval_seconds * 1000
        async with self.db.session() as s:
            n = (await s.execute(delete(PredictionRow).where(PredictionRow.open_time < cutoff))).rowcount
            await s.commit()
        if n:
            log.info("%d eski grafik tahmini silindi", n)
        return n

    def _refresh_model_hash(self, name: str, sym: str) -> None:
        strat = self.strategies[name][sym]
        h = file_digest(checkpoint_path(self.s.checkpoint_dir, name, sym, self.s.interval)) \
            if strat.requires_training else None
        self.model_hashes[(name, sym)] = h or digest({
            "strategy": name, "class": type(strat).__name__,
            "params": {k: v for k, v in vars(strat).items() if isinstance(v, (int, float, str, bool))}})

    async def _set_status(self, name: str, sym: str, status: str) -> None:
        self.status.setdefault(name, {})[sym] = status
        await self.broadcast({"type": "strategy_status", "data": {"strategy": name, "symbol": sym, "status": status}})

    # ------------------------------------------------------------------ olay döngüleri
    async def _consume_klines(self, sub) -> None:
        async for payload in sub:
            try:
                await self.on_kline(Candle.from_dict(payload))
            except Exception:  # noqa: BLE001
                log.exception("Kline işlenemedi")

    async def _consume_news(self, sub) -> None:
        async for payload in sub:
            try:
                item = NewsItem.from_dict(payload)
                if any(n["id"] == item.id for n in self.recent_news):
                    continue  # yeniden başlatma sonrası tekrar yayınlanan haber
                self.sentiment.add(item)
                self.recent_news.appendleft(item.to_dict())
                await self.db.upsert_news(item)
                await self.broadcast({"type": "news", "data": item.to_dict()})
                await self.broadcast({"type": "sentiment", "data": self.sentiment.snapshot(self.s.symbols)})
            except Exception:  # noqa: BLE001
                log.exception("Haber işlenemedi")

    async def on_kline(self, c: Candle) -> None:
        if c.symbol not in self.s.symbols:
            return
        new_close = self.market.update(c)
        await self.broadcast({"type": "kline", "data": c.to_dict()})
        trades = await self.trading.on_price(c.symbol, c.close)
        for t in trades:
            await self.broadcast({"type": "trade", "data": t})
        if not new_close:
            return
        await self.db.upsert_candles([c])
        if self.journal is not None:
            try:
                await self.journal.settle(c)
            except Exception:  # noqa: BLE001
                log.exception("Tahmin günlüğü sonuçlandırılamadı")
        await self.run_strategies(c.symbol)
        if c.symbol == self.s.symbols[0]:
            await self.prune_predictions()
            await self.trading.snapshot_equity(c.open_time + self.s.interval_seconds * 1000)
            await self.broadcast({"type": "portfolios", "data": self.portfolios()})

    # ------------------------------------------------------------------ tahmin + bot
    async def run_strategies(self, symbol: str) -> None:
        df = self.market.frame(symbol, limit=300)
        if df.empty:
            return
        sentiment = self.sentiment.value(symbol)
        last = df.iloc[-1]
        closes = df["close"].to_numpy(dtype=float)
        data_hash = digest({"t": df["open_time"].astype(int).tolist(), "c": closes.tolist()})
        base_rate = up_rate(closes)
        for name, per_symbol in self.strategies.items():
            strat = per_symbol.get(symbol)
            if strat is None or not strat.is_ready or len(df) < strat.min_history:
                continue
            try:
                pred = await asyncio.to_thread(strat.predict, df, sentiment)
            except Exception as exc:  # noqa: BLE001
                log.warning("Tahmin hatası %s/%s: %s", name, symbol, exc)
                continue
            record = {
                "strategy": name, "symbol": symbol, "interval": self.s.interval,
                "open_time": int(last["open_time"]), "target_time": int(last["open_time"]) + self.s.interval_seconds * 1000,
                "close": float(last["close"]), "sentiment": sentiment, **pred,
            }
            self.latest_predictions.setdefault(name, {})[symbol] = record
            async with self.db.session() as s:
                s.add(PredictionRow(
                    symbol=symbol, interval=self.s.interval, strategy=name, open_time=record["open_time"],
                    close=record["close"], predicted_price=float(pred["predicted_price"]),
                    predicted_return=float(pred["predicted_return"]), signal=pred["signal"],
                    confidence=float(pred["confidence"]), sentiment=sentiment,
                ))
                await s.commit()
            await self.broadcast({"type": "prediction", "data": json_safe(record)})
            if self.journal is not None:
                await self._journal_issue(name, strat, df, record, pred, data_hash, base_rate)
            await self._act_on_signal(name, symbol, pred, float(last["close"]))

    async def _journal_issue(self, name: str, strat: BaseForecastingStrategy, df: pd.DataFrame,
                             record: dict[str, Any], pred: dict[str, Any], data_hash: str, base_rate: float) -> None:
        try:
            r_hat = float(pred["predicted_return"])
            sigma = float(strat.uncertainty(df))
            lo, hi = band(record["close"], r_hat, sigma)
            res = await self.journal.issue({
                "strategy": name, "symbol": record["symbol"], "interval": self.s.interval,
                "reference_open_time": record["open_time"], "reference_close": record["close"],
                "point": float(pred["predicted_price"]), "lower": float(lo), "upper": float(hi),
                "predicted_return": r_hat, "sigma": sigma, "probability_up": float(prob_up(r_hat, sigma)),
                "baseline_probability": base_rate, "signal": pred["signal"],
                "confidence": float(pred["confidence"]), "sentiment": float(record["sentiment"]),
                "model_sha256": self.model_hashes.get((name, record["symbol"])), "code_sha256": self.code_hash,
                "data_sha256": data_hash,
            })
            if res["status"] == "issued" and res["mode"] == "late":
                log.info("Geç tahmin kaydı %s/%s (on_time penceresi kaçırıldı)", name, record["symbol"])
        except Exception:  # noqa: BLE001
            log.exception("Tahmin günlüğüne yazılamadı %s/%s", name, record["symbol"])

    async def _act_on_signal(self, strategy: str, symbol: str, pred: dict[str, Any], close: float) -> None:
        acc = self.trading.accounts.get(bot_account_id(strategy))
        if acc is None:
            return
        eng = acc.engine
        price = self.market.last_price(symbol) or close
        held = eng.available_quantity(symbol)
        try:
            if pred["signal"] == "BUY" and held <= EPS and pred.get("confidence", 0) >= self.s.min_confidence:
                qty = self.risk.buy_quantity(eng, price, pred.get("confidence", 1.0))
                if qty > 0:
                    trade = eng.execute_market_order(symbol, "BUY", qty, price, reason=f"signal:{strategy}")
                    sl, tp = self.risk.protection_levels(trade["price"])
                    eng.set_protection(symbol, sl, tp)
            elif pred["signal"] == "SELL" and held > EPS:
                eng.execute_market_order(symbol, "SELL", held, price, reason=f"signal:{strategy}")
        except ValueError as exc:
            log.info("Bot emri reddedildi %s/%s: %s", strategy, symbol, exc)
        for t in await self.trading.flush(acc.id):
            await self.broadcast({"type": "trade", "data": t})

    # ------------------------------------------------------------------ görünümler (API)
    def portfolios(self) -> list[dict[str, Any]]:
        prices = self.market.prices()
        out = []
        for acc in self.trading.accounts.values():
            summary = acc.engine.get_portfolio_summary(prices)
            out.append(json_safe({**acc.info(), **summary,
                                  "performance": acc.engine.performance(self.periods_per_year),
                                  "halted": self.risk.is_halted(acc.engine)}))
        return out

    def strategy_overview(self) -> list[dict[str, Any]]:
        prices = self.market.prices()
        rows = []
        for name in self.s.strategies:
            per_symbol = self.strategies.get(name, {})
            acc = self.trading.accounts.get(bot_account_id(name))
            sample = next(iter(per_symbol.values()), None)
            rows.append(json_safe({
                "name": name,
                "display_name": sample.display_name if sample else name,
                "status": self.status.get(name, {}),
                "offline_metrics": {sym: st.metrics for sym, st in per_symbol.items() if st.metrics},
                "latest": self.latest_predictions.get(name, {}),
                "account": None if acc is None else {
                    "id": acc.id, **{k: v for k, v in acc.engine.get_portfolio_summary(prices).items()
                                     if k in ("total_equity_usdt", "return_pct", "realized_pnl", "unrealized_pnl",
                                              "trades_count")},
                    "performance": acc.engine.performance(self.periods_per_year),
                    "halted": self.risk.is_halted(acc.engine),
                },
            }))
        return rows
