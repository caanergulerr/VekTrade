"""Binance piyasa verisi: REST ile geçmiş mumlar, WebSocket ile canlı kline akışı.

Varsayılan uç noktalar `data-api.binance.vision` / `data-stream.binance.vision`'dır
(sadece piyasa verisi sunan, API anahtarı gerektirmeyen resmi aynalar).
"""
from __future__ import annotations

import asyncio
import json
import logging
import time

import httpx
import websockets

from services.core.bus import EventBus
from services.core.config import interval_to_seconds
from services.core.schemas import TOPIC_KLINE, Candle

log = logging.getLogger(__name__)


def _parse_rest_kline(symbol: str, interval: str, k: list) -> Candle:
    return Candle(symbol=symbol, interval=interval, open_time=int(k[0]), open=float(k[1]), high=float(k[2]),
                  low=float(k[3]), close=float(k[4]), volume=float(k[5]), closed=True)


def parse_ws_kline(k: dict) -> Candle:
    return Candle(symbol=k["s"], interval=k["i"], open_time=int(k["t"]), open=float(k["o"]), high=float(k["h"]),
                  low=float(k["l"]), close=float(k["c"]), volume=float(k["v"]), closed=bool(k["x"]))


async def fetch_history(base_url: str, symbol: str, interval: str, total: int,
                        client: httpx.AsyncClient | None = None) -> list[Candle]:
    """Son `total` kapanmış mumu getirir (1000'lik sayfalarla geriye doğru)."""
    own = client is None
    client = client or httpx.AsyncClient(timeout=15)
    try:
        candles: list[Candle] = []
        end_time: int | None = None
        while len(candles) < total:
            params: dict = {"symbol": symbol, "interval": interval, "limit": min(1000, total - len(candles) + 1)}
            if end_time is not None:
                params["endTime"] = end_time
            r = await client.get(f"{base_url}/api/v3/klines", params=params)
            r.raise_for_status()
            batch = [_parse_rest_kline(symbol, interval, k) for k in r.json()]
            if not batch:
                break
            candles = batch + candles
            end_time = batch[0].open_time - 1
            if len(batch) < params["limit"]:
                break
        # Son mum henüz kapanmamış olabilir -> at
        step = interval_to_seconds(interval) * 1000
        if candles and candles[-1].open_time + step > time.time() * 1000:
            candles = candles[:-1]
        # tekrarları temizle
        seen, unique = set(), []
        for c in candles:
            if c.open_time not in seen:
                seen.add(c.open_time)
                unique.append(c)
        return unique[-total:]
    finally:
        if own:
            await client.aclose()


class BinanceKlineStream:
    """Birden çok sembol için birleşik kline WebSocket akışı; otomatik yeniden bağlanır."""

    def __init__(self, ws_url: str, symbols: list[str], interval: str, bus: EventBus):
        self.ws_url, self.symbols, self.interval, self.bus = ws_url, symbols, interval, bus

    @property
    def url(self) -> str:
        streams = "/".join(f"{s.lower()}@kline_{self.interval}" for s in self.symbols)
        return f"{self.ws_url}/stream?streams={streams}"

    async def run(self) -> None:
        backoff = 1
        while True:
            try:
                async with websockets.connect(self.url, ping_interval=20, ping_timeout=20) as ws:
                    log.info("Binance WS bağlandı: %s", ", ".join(self.symbols))
                    backoff = 1
                    async for raw in ws:
                        msg = json.loads(raw)
                        k = (msg.get("data") or {}).get("k")
                        if k:
                            await self.bus.publish(TOPIC_KLINE, parse_ws_kline(k).to_dict())
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001
                log.warning("Binance WS koptu (%s); %ss sonra yeniden denenecek", exc, backoff)
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 60)
