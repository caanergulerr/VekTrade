"""Kural tabanlı baseline: EMA kesişimi + RSI filtresi + duygu kapısı."""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from services.features.indicators import ema, rsi
from services.forecasting.base import BaseForecastingStrategy


class RsiEmaStrategy(BaseForecastingStrategy):
    name = "rsi_ema"
    display_name = "RSI + EMA (Kural Tabanlı)"
    requires_training = False

    def __init__(self, *args, fast: int = 12, slow: int = 26, rsi_period: int = 14,
                 overbought: float = 70, oversold: float = 30, sentiment_block: float = -0.4, **kwargs):
        super().__init__(*args, **kwargs)
        self.fast, self.slow, self.rsi_period = fast, slow, rsi_period
        self.overbought, self.oversold, self.sentiment_block = overbought, oversold, sentiment_block

    @property
    def min_history(self) -> int:
        return self.slow + 2

    def train(self, data: pd.DataFrame, sentiment_data: pd.DataFrame | None = None) -> dict[str, Any]:
        return {}

    def predict(self, recent_window: pd.DataFrame, current_sentiment: float) -> dict[str, Any]:
        close = recent_window["close"].astype(float).reset_index(drop=True)
        last = float(close.iloc[-1])
        if len(close) < 3:
            return {"predicted_price": last, "predicted_return": 0.0, "signal": "HOLD", "confidence": 0.0}
        ef, es = ema(close, self.fast), ema(close, self.slow)
        r = float(rsi(close, self.rsi_period).iloc[-1])
        spread = float(ef.iloc[-1] - es.iloc[-1])
        prev_spread = float(ef.iloc[-2] - es.iloc[-2])

        # "Tahmin": hızlı EMA eğiminin bir adım ekstrapolasyonu (sezgisel)
        slope = float(ef.iloc[-1] - ef.iloc[-2])
        predicted = last + slope
        pred_ret = float(np.log(predicted / last)) if predicted > 0 else 0.0

        signal = "HOLD"
        if spread > 0 and r < self.overbought and (prev_spread <= 0 or r < 50):
            signal = "BUY"
        elif spread < 0 or r > self.overbought:
            signal = "SELL"
        if signal == "BUY" and current_sentiment < self.sentiment_block:
            signal = "HOLD"

        conf = min(1.0, abs(spread) / (last * 0.002) * 0.5 + abs(r - 50) / 100)
        return {"predicted_price": predicted, "predicted_return": pred_ret, "signal": signal,
                "confidence": round(float(conf), 4), "rsi": round(r, 2)}
