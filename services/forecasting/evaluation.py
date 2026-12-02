"""Kronolojik train/test ayrımıyla eğitim + değerlendirme (offline model karşılaştırması)."""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from services.forecasting.base import BaseForecastingStrategy
from services.forecasting.metrics import directional_accuracy, regression_metrics


def _score(close: np.ndarray, preds: np.ndarray, start: int) -> dict[str, float]:
    t = np.arange(start, len(close) - 1)
    m = regression_metrics(close[t + 1], preds[t])
    m["direction_acc"] = directional_accuracy(close[t], close[t + 1], preds[t])
    return m


def train_and_evaluate(strategy: BaseForecastingStrategy, data: pd.DataFrame,
                       sentiment_data: pd.DataFrame | None = None, test_ratio: float = 0.2) -> dict[str, Any]:
    """Verinin ilk (1-test_ratio) kısmıyla eğitir, son kısımda close[t+1] tahminlerini puanlar.
    Karşılaştırma için naive (persistence: close[t+1] = close[t]) baseline'ı da döner."""
    df = data.reset_index(drop=True)
    split = int(len(df) * (1 - test_ratio))
    train_metrics = strategy.train(df.iloc[:split], sentiment_data) if strategy.requires_training else {}
    preds = strategy.predict_series(df, sentiment_data)
    close = df["close"].to_numpy(dtype=np.float64)
    start = split - 1
    test = _score(close, preds, start)
    naive = _score(close, close.copy(), start)
    return {
        "strategy": strategy.name, "display_name": strategy.display_name,
        "symbol": strategy.symbol, "interval": strategy.interval,
        "train": train_metrics, "test": test, "naive_test": naive,
        "train_size": split, "test_size": len(df) - split,
    }
