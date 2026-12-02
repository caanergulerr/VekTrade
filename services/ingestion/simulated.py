"""Çevrimdışı demo/test için sentetik piyasa verisi (Geometrik Brown Hareketi).

Binance'e erişim yokken (`VEK_MARKET_SOURCE=simulated`) tüm sistem bu kaynakla uçtan uca çalışır.
"""
from __future__ import annotations

import asyncio
import math
import random
import time

from services.core.bus import EventBus
from services.core.config import interval_to_seconds
from services.core.schemas import TOPIC_KLINE, Candle

BASE_PRICES = {"BTCUSDT": 65_000.0, "ETHUSDT": 3_200.0, "SOLUSDT": 150.0, "BNBUSDT": 580.0}


def _gbm_candle(rng: random.Random, symbol: str, interval: str, open_time: int, open_price: float,
                sigma: float, steps: int = 12) -> Candle:
    price, high, low = open_price, open_price, open_price
    for _ in range(steps):
        price *= math.exp(rng.gauss(0.0, sigma / math.sqrt(steps)))
        high, low = max(high, price), min(low, price)
    return Candle(symbol, interval, open_time, open_price, high, low, price,
                  volume=abs(rng.gauss(100, 30)), closed=True)


def generate_history(symbol: str, interval: str, n: int, seed: int | None = None,
                     end_time_ms: int | None = None, sigma: float = 0.002) -> list[Candle]:
    rng = random.Random(seed if seed is not None else hash(symbol) & 0xFFFF)
    step = interval_to_seconds(interval) * 1000
    end = end_time_ms if end_time_ms is not None else (int(time.time() * 1000) // step) * step
    price = BASE_PRICES.get(symbol, 100.0)
    out = []
    for i in range(n):
        c = _gbm_candle(rng, symbol, interval, end - (n - i) * step, price, sigma)
        out.append(c)
        price = c.close
    return out


class SimulatedKlineStream:
    """Her `tick_seconds`'ta bir canlı (kapanmamış) kline, interval sonunda kapanmış kline yayınlar."""

    def __init__(self, symbols: list[str], interval: str, bus: EventBus, last_closes: dict[str, float] | None = None,
                 tick_seconds: float = 1.0, sigma: float = 0.002):
        self.symbols, self.interval, self.bus = symbols, interval, bus
        self.tick_seconds, self.sigma = tick_seconds, sigma
        self.prices = {s: (last_closes or {}).get(s, BASE_PRICES.get(s, 100.0)) for s in symbols}
        self.rng = random.Random()

    async def run(self) -> None:
        step = interval_to_seconds(self.interval)
        ticks_per_candle = max(1, int(step / self.tick_seconds))
        tick_sigma = self.sigma / math.sqrt(ticks_per_candle)
        while True:
            now = time.time()
            open_time = int(now // step * step * 1000)
            state = {s: {"o": p, "h": p, "l": p, "c": p, "v": 0.0} for s, p in self.prices.items()}
            while int(time.time() // step * step * 1000) == open_time:
                for s, st in state.items():
                    st["c"] *= math.exp(self.rng.gauss(0.0, tick_sigma))
                    st["h"], st["l"] = max(st["h"], st["c"]), min(st["l"], st["c"])
                    st["v"] += abs(self.rng.gauss(100 / ticks_per_candle, 3))
                    await self.bus.publish(TOPIC_KLINE, Candle(s, self.interval, open_time, st["o"], st["h"], st["l"],
                                                               st["c"], st["v"], closed=False).to_dict())
                await asyncio.sleep(self.tick_seconds)
            for s, st in state.items():
                self.prices[s] = st["c"]
                await self.bus.publish(TOPIC_KLINE, Candle(s, self.interval, open_time, st["o"], st["h"], st["l"],
                                                           st["c"], st["v"], closed=True).to_dict())
