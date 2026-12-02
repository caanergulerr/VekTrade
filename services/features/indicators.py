"""Teknik indikatörler ve tahmin modelleri için özellik (feature) üretimi."""
from __future__ import annotations

import numpy as np
import pandas as pd

from services.core.schemas import Candle

# Modellerin kullandığı özellikler (ölçekten bağımsız olacak şekilde seçildi)
FEATURE_COLUMNS = [
    "log_return", "hl_range", "volume_change", "sma_ratio", "ema_ratio", "rsi", "macd_hist", "sentiment",
]


def sma(s: pd.Series, n: int) -> pd.Series:
    return s.rolling(n, min_periods=1).mean()


def ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False).mean()


def rsi(s: pd.Series, n: int = 14) -> pd.Series:
    """Wilder RSI (0-100)."""
    delta = s.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / n, adjust=False, min_periods=1).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / n, adjust=False, min_periods=1).mean()
    rs = gain / loss.replace(0, np.nan)
    out = 100 - 100 / (1 + rs)
    out = out.where(loss != 0, 100.0).where(~((gain == 0) & (loss == 0)), 50.0)
    return out.fillna(50.0)


def macd(s: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> tuple[pd.Series, pd.Series, pd.Series]:
    line = ema(s, fast) - ema(s, slow)
    sig = ema(line, signal)
    return line, sig, line - sig


def candles_to_frame(candles: list[Candle]) -> pd.DataFrame:
    df = pd.DataFrame([c.to_dict() for c in candles])
    if df.empty:
        return pd.DataFrame(columns=["open_time", "open", "high", "low", "close", "volume"])
    return df[["open_time", "open", "high", "low", "close", "volume"]].reset_index(drop=True)


def align_sentiment(df: pd.DataFrame, sentiment: pd.DataFrame | None) -> pd.Series:
    """`sentiment` (timestamp[ms], sentiment) verisini mum zamanlarına ileri doldurarak hizalar."""
    if sentiment is None or sentiment.empty:
        return pd.Series(0.0, index=df.index)
    s = sentiment.sort_values("timestamp")
    merged = pd.merge_asof(
        df[["open_time"]].astype({"open_time": "int64"}).sort_values("open_time"),
        s.rename(columns={"timestamp": "open_time"}).astype({"open_time": "int64"}),
        on="open_time", direction="backward",
    )
    return pd.Series(merged["sentiment"].fillna(0.0).to_numpy(), index=df.index)


def build_features(df: pd.DataFrame, sentiment: pd.DataFrame | float | None = None) -> pd.DataFrame:
    """OHLCV DataFrame'den indikatör + özellik tablosu üretir. İlk satırlar ısınma nedeniyle atılmaz;
    NaN'lar nötr değerlerle doldurulur."""
    out = df.copy().reset_index(drop=True)
    close = out["close"].astype(float)
    out["sma_20"] = sma(close, 20)
    out["ema_12"] = ema(close, 12)
    out["ema_26"] = ema(close, 26)
    out["rsi_14"] = rsi(close, 14)
    _, _, hist = macd(close)

    out["log_return"] = np.log(close / close.shift(1)).fillna(0.0)
    out["hl_range"] = ((out["high"] - out["low"]) / close).fillna(0.0)
    vol = out["volume"].astype(float).replace(0, np.nan)
    out["volume_change"] = np.log(vol / vol.shift(1)).replace([np.inf, -np.inf], np.nan).fillna(0.0).clip(-5, 5)
    out["sma_ratio"] = close / out["sma_20"] - 1
    out["ema_ratio"] = out["ema_12"] / out["ema_26"] - 1
    out["rsi"] = out["rsi_14"] / 100.0 - 0.5
    out["macd_hist"] = hist / close
    if isinstance(sentiment, (int, float)):
        out["sentiment"] = float(sentiment)
    else:
        out["sentiment"] = align_sentiment(out, sentiment)
    return out
