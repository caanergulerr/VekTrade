"""Canlı tahmin doğruluğu takibi: her tahmin bir sonraki kapanışla karşılaştırılır."""
from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass
class _Stats:
    n: int = 0
    sq_err: float = 0.0
    abs_pct_err: float = 0.0
    direction_hits: int = 0
    direction_n: int = 0


class LiveAccuracy:
    def __init__(self) -> None:
        self._pending: dict[tuple[str, str], tuple[float, float]] = {}  # (strat, sym) -> (close_t, pred_t+1)
        self._stats: dict[tuple[str, str], _Stats] = {}

    def record(self, strategy: str, symbol: str, close: float, predicted: float) -> None:
        self._pending[(strategy, symbol)] = (close, predicted)

    def resolve(self, symbol: str, actual_close: float) -> None:
        for (strat, sym), (prev, pred) in list(self._pending.items()):
            if sym != symbol:
                continue
            st = self._stats.setdefault((strat, sym), _Stats())
            st.n += 1
            st.sq_err += (pred - actual_close) ** 2
            st.abs_pct_err += abs(pred - actual_close) / actual_close * 100
            if actual_close != prev and pred != prev:
                st.direction_n += 1
                st.direction_hits += int((actual_close > prev) == (pred > prev))
            del self._pending[(strat, sym)]

    def summary(self, strategy: str) -> dict[str, float | int]:
        agg = _Stats()
        for (strat, _), st in self._stats.items():
            if strat == strategy:
                agg.n += st.n
                agg.abs_pct_err += st.abs_pct_err
                agg.direction_hits += st.direction_hits
                agg.direction_n += st.direction_n
        return {
            "predictions": agg.n,
            "mape_pct": agg.abs_pct_err / agg.n if agg.n else math.nan,
            "direction_acc_pct": agg.direction_hits / agg.direction_n * 100 if agg.direction_n else math.nan,
        }
