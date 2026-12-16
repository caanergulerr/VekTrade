"""Nokta tahmininden olasılık ve tahmin bandı üretimi + olasılıksal metrikler.

Getiri tahmini r̂ ve belirsizlik σ (log-getiri biriminde) verildiğinde:
  P(yükseliş) = Φ(r̂ / σ)
  %80 bant    = close · exp(r̂ ± 1.2816·σ)
Bu dönüşüm hem offline protokolde hem canlı tahmin günlüğünde aynı şekilde kullanılır.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any

import numpy as np

BAND_LEVEL = 0.8
BAND_Z = 1.2815515655446004  # Φ⁻¹(0.9) → iki taraflı %80
MIN_SIGMA = 1e-6


def prob_up(predicted_return: float | np.ndarray, sigma: float) -> float | np.ndarray:
    """Φ(r̂/σ); sonuç [0.001, 0.999] aralığına kırpılır (Brier'i sonsuz güvenle bozmamak için)."""
    sigma = max(float(sigma), MIN_SIGMA)
    z = np.asarray(predicted_return, dtype=np.float64) / (sigma * math.sqrt(2.0))
    p = np.clip(0.5 * (1.0 + _ERF(z)), 0.001, 0.999)
    return float(p) if np.ndim(p) == 0 else p


_ERF = np.vectorize(math.erf, otypes=[float])


def band(close: float | np.ndarray, predicted_return: float | np.ndarray, sigma: float):
    sigma = max(float(sigma), MIN_SIGMA)
    c = np.asarray(close, dtype=np.float64)
    r = np.asarray(predicted_return, dtype=np.float64)
    return c * np.exp(r - BAND_Z * sigma), c * np.exp(r + BAND_Z * sigma)


def log_return_std(close: np.ndarray) -> float:
    close = np.asarray(close, dtype=np.float64)
    if len(close) < 3:
        return MIN_SIGMA
    r = np.diff(np.log(close))
    r = r[np.isfinite(r)]
    return max(float(np.std(r)), MIN_SIGMA) if len(r) else MIN_SIGMA


def up_rate(close: np.ndarray) -> float:
    """Tarihsel yükseliş oranı (historical_rate referansı). Eşit kapanış = yükseliş değil."""
    close = np.asarray(close, dtype=np.float64)
    if len(close) < 2:
        return 0.5
    return float(np.mean(close[1:] > close[:-1]))


def probabilistic_metrics(prev: np.ndarray, actual: np.ndarray, point: np.ndarray, p_up: np.ndarray,
                          lower: np.ndarray, upper: np.ndarray) -> dict[str, float]:
    """Fiyat hatası + yön/olasılık + bant kapsaması. Hedef y = 1[actual > prev]."""
    prev, actual, point, p_up, lower, upper = (np.asarray(a, dtype=np.float64)
                                               for a in (prev, actual, point, p_up, lower, upper))
    mask = np.isfinite(prev) & np.isfinite(actual) & np.isfinite(point) & np.isfinite(p_up)
    if not mask.any():
        nan = float("nan")
        return {"n": 0, "mae": nan, "rmse": nan, "mape": nan, "direction_acc": nan, "brier": nan,
                "band_coverage": nan}
    prev, actual, point, p_up, lower, upper = (a[mask] for a in (prev, actual, point, p_up, lower, upper))
    y = (actual > prev).astype(np.float64)
    err = point - actual
    return {
        "n": int(mask.sum()),
        "mae": float(np.mean(np.abs(err))),
        "rmse": float(np.sqrt(np.mean(err ** 2))),
        "mape": float(np.mean(np.abs(err) / np.abs(actual)) * 100),
        "direction_acc": float(np.mean((p_up >= 0.5) == (y == 1))),
        "brier": float(np.mean((p_up - y) ** 2)),
        "band_coverage": float(np.mean((lower <= actual) & (actual <= upper))),
    }


# --------------------------------------------------------------------------- özetler (SHA-256)
def digest(value: Any) -> str:
    """Kanonik JSON (sıralı anahtar, NaN yasak) üzerinden SHA-256."""
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


def file_digest(path: str | Path) -> str | None:
    p = Path(path)
    if not p.exists():
        return None
    return hashlib.sha256(p.read_bytes()).hexdigest()


_ROOT = Path(__file__).resolve().parents[2]
CODE_FILES = (
    "services/forecasting/base.py", "services/forecasting/torch_strategy.py",
    "services/forecasting/nn_models.py", "services/forecasting/rule_based.py",
    "services/forecasting/probabilistic.py", "services/forecasting/protocol.py",
    "services/features/indicators.py",
)


def code_digest(files: tuple[str, ...] = CODE_FILES) -> str:
    """Tahmin motoru kaynak kodu özeti. Satır sonları LF'e normalize edilir; böylece
    Windows'ta git autocrlf (CRLF) dönüşümü özeti değiştirmez."""
    h = hashlib.sha256()
    for rel in files:
        p = _ROOT / rel
        h.update(rel.encode())
        h.update(p.read_bytes().replace(b"\r\n", b"\n") if p.exists() else b"<yok>")
    return h.hexdigest()
