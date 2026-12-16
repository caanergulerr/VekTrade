"""PyTorch tabanlı tahmin stratejileri için ortak eğitim / çıkarım altyapısı.

Hedef: bir sonraki mumun log getirisi r[t+1] = ln(close[t+1] / close[t]).
Fiyat tahmini: close[t] * exp(r̂). Ölçekleyici yalnızca eğitim verisiyle uydurulur (veri sızıntısı yok).
"""
from __future__ import annotations

import copy
import logging
from abc import abstractmethod
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import torch
from torch import nn

from services.features.indicators import FEATURE_COLUMNS, build_features
from services.forecasting.base import BaseForecastingStrategy
from services.forecasting.nn_models import GCNBiLSTM, RNNRegressor

log = logging.getLogger(__name__)
WARMUP = 30  # indikatör ısınma süresi (EMA26 vb.)


class TorchForecastingStrategy(BaseForecastingStrategy):
    requires_training = True

    def __init__(self, *args, epochs: int = 25, lr: float = 1e-3, batch_size: int = 64, patience: int = 5,
                 seed: int = 42, threshold_quantile: float = 0.8, **kwargs):
        super().__init__(*args, **kwargs)
        self.epochs, self.lr, self.batch_size, self.patience, self.seed = epochs, lr, batch_size, patience, seed
        # >0 ise sinyal eşiği, validasyondaki |tahmin| dağılımının bu yüzdeliğidir (adaptif eşik)
        self.threshold_quantile = threshold_quantile
        self.adaptive_threshold: float | None = None
        self.model: nn.Module | None = None
        self.mean: np.ndarray | None = None
        self.std: np.ndarray | None = None
        self.y_scale = 1.0
        self.resid_std = 1e-3

    @abstractmethod
    def build_model(self, n_features: int) -> nn.Module: ...

    @property
    def min_history(self) -> int:
        return self.window_size + WARMUP

    # ------------------------------------------------------------------ veri hazırlama
    @staticmethod
    def _features(df: pd.DataFrame, sentiment: pd.DataFrame | float | None) -> np.ndarray:
        return build_features(df, sentiment)[FEATURE_COLUMNS].to_numpy(dtype=np.float32)

    def _normalize(self, feats: np.ndarray) -> np.ndarray:
        return ((feats - self.mean) / self.std).astype(np.float32)

    def _windows(self, feats: np.ndarray, ends: np.ndarray) -> np.ndarray:
        w = self.window_size
        view = np.lib.stride_tricks.sliding_window_view(feats, (w, feats.shape[1]))[:, 0]
        return np.ascontiguousarray(view[ends - w + 1])

    def _infer(self, x: np.ndarray) -> np.ndarray:
        assert self.model is not None
        self.model.eval()
        outs = []
        with torch.no_grad():
            for i in range(0, len(x), 512):
                outs.append(self.model(torch.from_numpy(x[i:i + 512])).numpy())
        return np.concatenate(outs) * self.y_scale if outs else np.array([])

    # ------------------------------------------------------------------ eğitim
    def train(self, data: pd.DataFrame, sentiment_data: pd.DataFrame | None = None) -> dict[str, Any]:
        torch.manual_seed(self.seed)
        np.random.seed(self.seed)
        df = data.reset_index(drop=True)
        close = df["close"].to_numpy(dtype=np.float64)
        feats = self._features(df, sentiment_data)
        y = np.log(close[1:] / close[:-1]).astype(np.float32)  # y[t] = r[t+1]

        ends = np.arange(max(self.window_size - 1, WARMUP), len(df) - 1)
        if len(ends) < 50:
            raise ValueError(f"Eğitim için yetersiz veri: {len(df)} mum")
        n_val = max(10, int(len(ends) * 0.15))
        tr_ends, va_ends = ends[:-n_val], ends[-n_val:]

        fit = feats[WARMUP: tr_ends[-1] + 1]
        self.mean = fit.mean(axis=0)
        self.std = np.where(fit.std(axis=0) < 1e-8, 1.0, fit.std(axis=0)).astype(np.float32)
        self.y_scale = float(y[tr_ends].std()) or 1e-3

        nf = self._normalize(feats)
        xtr, ytr = torch.from_numpy(self._windows(nf, tr_ends)), torch.from_numpy(y[tr_ends] / self.y_scale)
        xva, yva = torch.from_numpy(self._windows(nf, va_ends)), torch.from_numpy(y[va_ends] / self.y_scale)

        self.model = self.build_model(len(FEATURE_COLUMNS))
        opt = torch.optim.Adam(self.model.parameters(), lr=self.lr, weight_decay=1e-5)
        loss_fn = nn.MSELoss()
        best, best_state, bad, epochs_run = float("inf"), None, 0, 0
        for epoch in range(self.epochs):
            epochs_run = epoch + 1
            self.model.train()
            perm = torch.randperm(len(xtr))
            for i in range(0, len(xtr), self.batch_size):
                idx = perm[i:i + self.batch_size]
                opt.zero_grad()
                loss = loss_fn(self.model(xtr[idx]), ytr[idx])
                loss.backward()
                nn.utils.clip_grad_norm_(self.model.parameters(), 1.0)
                opt.step()
            self.model.eval()
            with torch.no_grad():
                val = loss_fn(self.model(xva), yva).item()
            if val < best - 1e-5:
                best, best_state, bad = val, copy.deepcopy(self.model.state_dict()), 0
            else:
                bad += 1
                if bad >= self.patience:
                    break
        if best_state is not None:
            self.model.load_state_dict(best_state)

        pred_va = self._infer(xva.numpy())
        true_va = y[va_ends]
        self.resid_std = float(np.std(pred_va - true_va)) or 1e-3
        if self.threshold_quantile > 0:
            self.adaptive_threshold = float(np.quantile(np.abs(pred_va), self.threshold_quantile)) or None
        self.metrics = {
            "val_rmse_return": float(np.sqrt(np.mean((pred_va - true_va) ** 2))),
            "val_direction_acc": float(np.mean(np.sign(pred_va) == np.sign(true_va))),
            "epochs_run": epochs_run,
            "train_samples": int(len(tr_ends)),
            "signal_threshold": self.effective_threshold,
        }
        self._ready = True
        return self.metrics

    # ------------------------------------------------------------------ çıkarım
    @property
    def effective_threshold(self) -> float:
        return self.adaptive_threshold if self.adaptive_threshold else self.signal_threshold

    def make_signal(self, predicted_return: float) -> str:
        thr = self.effective_threshold
        return "BUY" if predicted_return > thr else "SELL" if predicted_return < -thr else "HOLD"

    def predict(self, recent_window: pd.DataFrame, current_sentiment: float) -> dict[str, Any]:
        if not self.is_ready:
            raise RuntimeError(f"{self.name} henüz eğitilmedi")
        df = recent_window.reset_index(drop=True)
        if len(df) < self.window_size:
            raise ValueError(f"En az {self.window_size} mum gerekli")
        feats = self._normalize(self._features(df, float(current_sentiment)))
        r = float(self._infer(feats[-self.window_size:][None])[0])
        last = float(df["close"].iloc[-1])
        return {
            "predicted_price": last * float(np.exp(r)),
            "predicted_return": r,
            "signal": self.make_signal(r),
            # eşik = 0.5 güven; eşiğin 2 katı ve üstü = 1.0
            "confidence": round(min(1.0, abs(r) / (2 * self.effective_threshold)), 4),
        }

    def uncertainty(self, recent_window: pd.DataFrame) -> float:
        """Validasyon artıklarının std'si (modelin kendi hata ölçeği)."""
        return max(float(self.resid_std), 1e-6)

    def predict_series(self, data: pd.DataFrame, sentiment_data: pd.DataFrame | None = None) -> np.ndarray:
        df = data.reset_index(drop=True)
        out = np.full(len(df), np.nan)
        ends = np.arange(max(self.window_size - 1, WARMUP), len(df))
        if len(ends) == 0:
            return out
        nf = self._normalize(self._features(df, sentiment_data))
        r = self._infer(self._windows(nf, ends))
        out[ends] = df["close"].to_numpy(dtype=np.float64)[ends] * np.exp(r)
        return out

    # ------------------------------------------------------------------ kalıcılık
    def save(self, path: str | Path) -> None:
        assert self.model is not None
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        torch.save({
            "strategy": self.name, "symbol": self.symbol, "interval": self.interval,
            "window_size": self.window_size, "features": FEATURE_COLUMNS,
            "state_dict": self.model.state_dict(),
            "mean": self.mean.tolist(), "std": self.std.tolist(),
            "y_scale": self.y_scale, "resid_std": self.resid_std, "metrics": self.metrics,
            "adaptive_threshold": self.adaptive_threshold,
        }, path)

    def load(self, path: str | Path) -> None:
        ckpt = torch.load(path, map_location="cpu", weights_only=True)
        if ckpt.get("features") != FEATURE_COLUMNS:
            raise ValueError("Checkpoint özellik seti güncel değil; modeli yeniden eğitin.")
        self.window_size = int(ckpt["window_size"])
        self.model = self.build_model(len(FEATURE_COLUMNS))
        self.model.load_state_dict(ckpt["state_dict"])
        self.mean = np.asarray(ckpt["mean"], dtype=np.float32)
        self.std = np.asarray(ckpt["std"], dtype=np.float32)
        self.y_scale, self.resid_std = float(ckpt["y_scale"]), float(ckpt["resid_std"])
        self.metrics = dict(ckpt.get("metrics") or {})
        self.adaptive_threshold = ckpt.get("adaptive_threshold") if self.threshold_quantile > 0 else None
        self._ready = True


class LSTMStrategy(TorchForecastingStrategy):
    name = "lstm"
    display_name = "LSTM"

    def build_model(self, n_features: int) -> nn.Module:
        return RNNRegressor(n_features, hidden=64, layers=2, cell="lstm")


class GRUStrategy(TorchForecastingStrategy):
    name = "gru"
    display_name = "GRU"

    def build_model(self, n_features: int) -> nn.Module:
        return RNNRegressor(n_features, hidden=64, layers=2, cell="gru")


class GCNBiLSTMStrategy(TorchForecastingStrategy):
    name = "gcn_bilstm"
    display_name = "GCN-BiLSTM (Hibrit)"

    def build_model(self, n_features: int) -> nn.Module:
        return GCNBiLSTM(n_features, gcn_hidden=32, lstm_hidden=64)
