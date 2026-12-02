"""Sembol başına bellek içi mum geçmişi + anlık (kapanmamış) mum."""
from __future__ import annotations

from collections import deque

import pandas as pd

from services.core.schemas import Candle
from services.features.indicators import candles_to_frame


class MarketState:
    def __init__(self, maxlen: int = 2000):
        self.maxlen = maxlen
        self.closed: dict[str, deque[Candle]] = {}
        self.live: dict[str, Candle] = {}

    def set_history(self, symbol: str, candles: list[Candle]) -> None:
        self.closed[symbol] = deque(sorted(candles, key=lambda c: c.open_time)[-self.maxlen:], maxlen=self.maxlen)

    def update(self, c: Candle) -> bool:
        """Mumu işler. Yeni bir kapanmış mum eklendiyse True döner."""
        if not c.closed:
            self.live[c.symbol] = c
            return False
        dq = self.closed.setdefault(c.symbol, deque(maxlen=self.maxlen))
        if dq and dq[-1].open_time >= c.open_time:
            if dq[-1].open_time == c.open_time:
                dq[-1] = c
            return False
        dq.append(c)
        if (live := self.live.get(c.symbol)) and live.open_time <= c.open_time:
            del self.live[c.symbol]
        return True

    def last_price(self, symbol: str) -> float | None:
        if symbol in self.live:
            return self.live[symbol].close
        dq = self.closed.get(symbol)
        return dq[-1].close if dq else None

    def prices(self) -> dict[str, float]:
        return {s: p for s in set(self.closed) | set(self.live) if (p := self.last_price(s)) is not None}

    def candles(self, symbol: str, limit: int | None = None, include_live: bool = False) -> list[Candle]:
        out = list(self.closed.get(symbol, []))
        if limit:
            out = out[-limit:]
        if include_live and symbol in self.live:
            out.append(self.live[symbol])
        return out

    def frame(self, symbol: str, limit: int | None = None) -> pd.DataFrame:
        return candles_to_frame(self.candles(symbol, limit))
