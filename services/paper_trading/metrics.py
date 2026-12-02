"""Portföy performans metrikleri: getiri, Sharpe, maksimum düşüş (drawdown), kazanma oranı, kâr faktörü."""
from __future__ import annotations

import math
from typing import Any

import numpy as np


def max_drawdown(equity: list[float]) -> float:
    if not equity:
        return 0.0
    arr = np.asarray(equity, float)
    peaks = np.maximum.accumulate(arr)
    return float(np.max((peaks - arr) / np.where(peaks > 0, peaks, 1)))


def sharpe_ratio(equity: list[float], periods_per_year: float) -> float:
    if len(equity) < 3:
        return 0.0
    arr = np.asarray(equity, float)
    rets = np.diff(arr) / arr[:-1]
    sd = rets.std(ddof=1)
    if sd < 1e-12:
        return 0.0
    return float(rets.mean() / sd * math.sqrt(periods_per_year))


def performance_metrics(equity: list[float], trades: list[dict[str, Any]], initial_balance: float,
                        current_equity: float, periods_per_year: float) -> dict[str, Any]:
    closes = [t for t in trades if t["side"] == "SELL"]
    wins = [t["realized_pnl"] for t in closes if t["realized_pnl"] > 0]
    losses = [t["realized_pnl"] for t in closes if t["realized_pnl"] <= 0]
    gross_loss = -sum(losses)
    return {
        "total_return_pct": (current_equity / initial_balance - 1) * 100,
        "max_drawdown_pct": max_drawdown(equity + [current_equity]) * 100,
        "sharpe_ratio": sharpe_ratio(equity, periods_per_year),
        "win_rate_pct": (len(wins) / len(closes) * 100) if closes else 0.0,
        "profit_factor": (sum(wins) / gross_loss) if gross_loss > 0 else (float("inf") if wins else 0.0),
        "closed_trades": len(closes),
        "total_trades": len(trades),
        "total_fees": sum(t["fee"] for t in trades),
    }
