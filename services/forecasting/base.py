from abc import ABC, abstractmethod
from typing import Dict, Any, List
import pandas as pd

class BaseForecastingStrategy(ABC):
    """
    Modüler Tahmin Motoru Arayüzü (Strategy Pattern).
    Sisteme eklenecek tüm modeller (GCN-BiLSTM, LSTM, Kural Tabanlı) bu sınıfı miras almalıdır.
    """

    @abstractmethod
    def train(self, data: pd.DataFrame, sentiment_data: pd.DataFrame) -> Dict[str, Any]:
        """Modeli geçmiş veriler üzerinde eğitir."""
        pass

    @abstractmethod
    def predict(self, recent_window: pd.DataFrame, current_sentiment: float) -> Dict[str, Any]:
        """
        Anlık pencere ve duygu skoruna göre tahmin üretir.
        Dönüş:
            - predicted_price: float
            - signal: 'BUY' | 'SELL' | 'HOLD'
            - confidence: float (0.0 - 1.0)
        """
        pass
