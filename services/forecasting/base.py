from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, ClassVar

import numpy as np
import pandas as pd

SIGNALS = ("BUY", "SELL", "HOLD")


class BaseForecastingStrategy(ABC):
    """
    Modüler Tahmin Motoru Arayüzü (Strategy Pattern).
    Sisteme eklenecek tüm modeller (GCN-BiLSTM, LSTM, Kural Tabanlı) bu sınıfı miras almalıdır.

    Veri sözleşmesi:
        data / recent_window : OHLCV DataFrame -> [open_time(ms), open, high, low, close, volume]
        sentiment_data       : DataFrame -> [timestamp(ms), sentiment ∈ [-1, 1]] (opsiyonel)
    """

    name: ClassVar[str] = "base"
    display_name: ClassVar[str] = "Base"
    requires_training: ClassVar[bool] = False

    def __init__(self, symbol: str, interval: str, window_size: int = 30, signal_threshold: float = 0.0003):
        self.symbol, self.interval = symbol, interval
        self.window_size = window_size
        self.signal_threshold = signal_threshold
        self.metrics: dict[str, Any] = {}
        self._ready = not self.requires_training

    # ------------------------------------------------------------------ durum
    @property
    def is_ready(self) -> bool:
        return self._ready

    @property
    def min_history(self) -> int:
        return self.window_size + 1

    # ------------------------------------------------------------------ sözleşme
    @abstractmethod
    def train(self, data: pd.DataFrame, sentiment_data: pd.DataFrame | None = None) -> dict[str, Any]:
        """Modeli geçmiş veriler üzerinde eğitir. Eğitim/validasyon metriklerini döner."""

    @abstractmethod
    def predict(self, recent_window: pd.DataFrame, current_sentiment: float) -> dict[str, Any]:
        """
        Anlık pencere ve duygu skoruna göre bir sonraki mum için tahmin üretir.
        Dönüş:
            - predicted_price: float
            - predicted_return: float (log getiri)
            - signal: 'BUY' | 'SELL' | 'HOLD'
            - confidence: float (0.0 - 1.0)
        """

    def predict_series(self, data: pd.DataFrame, sentiment_data: pd.DataFrame | None = None) -> np.ndarray:
        """Her t için (yalnızca t'ye kadarki veriyle) close[t+1] tahmini. Erişilemeyen yerler NaN.
        Varsayılan: kayan pencere ile `predict` çağrısı. Alt sınıflar toplu (batch) sürüm yazabilir."""
        from services.features.indicators import align_sentiment

        data = data.reset_index(drop=True)
        sent = align_sentiment(data, sentiment_data)
        out = np.full(len(data), np.nan)
        for t in range(self.min_history - 1, len(data)):
            win = data.iloc[max(0, t - self.window_size * 3 + 1): t + 1]
            out[t] = self.predict(win, float(sent.iloc[t]))["predicted_price"]
        return out

    def uncertainty(self, recent_window: pd.DataFrame) -> float:
        """Bir adımlık log-getiri belirsizliği σ (olasılık ve %80 bant için).
        Varsayılan: penceredeki gerçekleşmiş log getirilerin standart sapması."""
        from services.forecasting.probabilistic import log_return_std

        return log_return_std(recent_window["close"].to_numpy(dtype=np.float64))

    def save(self, path: str | Path) -> None:  # pragma: no cover - eğitimsiz stratejiler için no-op
        pass

    def load(self, path: str | Path) -> None:  # pragma: no cover
        pass

    # ------------------------------------------------------------------ yardımcılar
    def make_signal(self, predicted_return: float) -> str:
        if predicted_return > self.signal_threshold:
            return "BUY"
        if predicted_return < -self.signal_threshold:
            return "SELL"
        return "HOLD"

    def info(self) -> dict[str, Any]:
        return {
            "name": self.name, "display_name": self.display_name, "symbol": self.symbol,
            "interval": self.interval, "ready": self.is_ready, "requires_training": self.requires_training,
            "metrics": self.metrics,
        }
