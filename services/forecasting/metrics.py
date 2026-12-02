"""Tahmin değerlendirme metrikleri (makaledeki RMSE, MAE, R² + yön doğruluğu)."""
from __future__ import annotations

import numpy as np


def regression_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    y_true, y_pred = np.asarray(y_true, float), np.asarray(y_pred, float)
    mask = ~(np.isnan(y_true) | np.isnan(y_pred))
    y_true, y_pred = y_true[mask], y_pred[mask]
    if len(y_true) == 0:
        return {"rmse": float("nan"), "mae": float("nan"), "mape": float("nan"), "r2": float("nan"), "n": 0}
    err = y_pred - y_true
    ss_res = float(np.sum(err ** 2))
    ss_tot = float(np.sum((y_true - y_true.mean()) ** 2))
    return {
        "rmse": float(np.sqrt(np.mean(err ** 2))),
        "mae": float(np.mean(np.abs(err))),
        "mape": float(np.mean(np.abs(err) / np.abs(y_true)) * 100),
        "r2": 1 - ss_res / ss_tot if ss_tot > 0 else float("nan"),
        "n": int(len(y_true)),
    }


def directional_accuracy(prev: np.ndarray, y_true: np.ndarray, y_pred: np.ndarray) -> float:
    prev, y_true, y_pred = (np.asarray(a, float) for a in (prev, y_true, y_pred))
    mask = ~(np.isnan(prev) | np.isnan(y_true) | np.isnan(y_pred)) & (y_true != prev)
    if not mask.any():
        return float("nan")
    return float(np.mean(np.sign(y_true[mask] - prev[mask]) == np.sign(y_pred[mask] - prev[mask])))
