"""Offline değerlendirme protokolü (finans. projesindeki test yönteminin VekTrade uyarlaması).

1. Veri kronolojik olarak **geliştirme** ve **son test** (holdout) dönemlerine ayrılır.
   Son test etiketleri model seçimi ve eğitimde kullanılmaz.
2. Geliştirme döneminin son `n_folds` bloğu, **ilerleyen (expanding) walk-forward**
   pencereleriyle doğrulanır. Her sınırda `gap` mumluk boşluk bırakılır; hedefi doğrulama
   bloğuna (veya boşluğa) taşan eğitim etiketi dışlanır.
3. Seçim ölçütü bu pencerelerin **ortalama Brier skorudur** (düşük = iyi). Ayarlar sonuçlara
   bakılmadan sabittir; hiperparametre araması yapılmaz. Tarihsel yükseliş oranı referansı
   (historical_rate) de aday olarak yarışır — basit referansın kazanması geçerli bir sonuçtur.
4. Son test, aynı protokol/kod/ayar **sürümü için yalnızca bir kez** açılır; sonuç kilit
   dosyasına yazılır, tekrar çalıştırmada yeniden hesaplanmaz (sonuca bakıp ayar değiştirip
   tekrar denemeyi — "test setine bakma" — engeller).

Hedef her zaman close[t+1]; t anındaki tahmin yalnızca t'ye kadarki veriyi görür.
"""
from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from services.forecasting.base import BaseForecastingStrategy
from services.forecasting.metrics import regression_metrics
from services.forecasting.probabilistic import (
    band, code_digest, digest, log_return_std, prob_up, probabilistic_metrics, up_rate,
)

PROTOCOL_VERSION = "vektrade-wf-v1"
StrategyFactory = Callable[[], BaseForecastingStrategy]


@dataclass(frozen=True)
class ProtocolConfig:
    n_folds: int = 3
    fold_size: int | None = None  # None → geliştirme döneminin %10'u (en az 50 mum)
    gap: int = 1
    holdout_ratio: float = 0.2

    def resolve_fold_size(self, n_dev: int) -> int:
        return self.fold_size or max(50, int(n_dev * 0.1))


@dataclass(frozen=True)
class Fold:
    index: int
    train_end: int  # eğitim çerçevesi df[:train_end] (son satırın etiketi yok)
    val_start: int  # doğrulama hedefleri close[val_start : val_end]
    val_end: int


def development_end(n: int, cfg: ProtocolConfig) -> int:
    return int(n * (1 - cfg.holdout_ratio))


def make_folds(n_dev: int, cfg: ProtocolConfig) -> list[Fold]:
    size = cfg.resolve_fold_size(n_dev)
    folds = []
    for k in range(cfg.n_folds):
        val_start = n_dev - (cfg.n_folds - k) * size
        fold = Fold(k + 1, val_start - cfg.gap, val_start, val_start + size)
        if fold.train_end < 100:
            raise ValueError(f"Walk-forward için yetersiz veri: {n_dev} geliştirme mumu, pencere={size}")
        check_no_leakage(fold, cfg.gap)
        folds.append(fold)
    return folds


def check_no_leakage(fold: Fold, gap: int) -> None:
    """df[:train_end] çerçevesinde etiketli son satır train_end-2'dir → hedefi close[train_end-1].
    Bu hedef, doğrulamanın ilk hedefinden en az `gap` mum önce olmalı."""
    last_train_target = fold.train_end - 1
    if last_train_target > fold.val_start - gap - 1:
        raise AssertionError(f"Sızıntı: eğitim hedefi {last_train_target}, doğrulama başlangıcı {fold.val_start}")


def score_targets(strategy: BaseForecastingStrategy, df: pd.DataFrame, train_df: pd.DataFrame,
                  target_start: int, target_end: int, sentiment: pd.DataFrame | None) -> dict[str, Any]:
    """close[target_start:target_end] hedeflerini puanlar. Tahminler yalnızca df[:target_end] ile
    üretilir (sonraki veri görülmez). Model + naive + historical_rate referansları döner."""
    view = df.iloc[:target_end].reset_index(drop=True)
    close = view["close"].to_numpy(dtype=np.float64)
    preds = strategy.predict_series(view, sentiment)
    t = np.arange(target_start - 1, target_end - 1)  # karar anı; hedef t+1
    prev, actual, point = close[t], close[t + 1], preds[t]
    sigma = strategy.uncertainty(train_df)
    r_hat = np.log(point / prev)
    p = prob_up(r_hat, sigma)
    lo, hi = band(prev, r_hat, sigma)
    model = probabilistic_metrics(prev, actual, point, p, lo, hi)
    model["r2"] = regression_metrics(actual, point)["r2"]
    model["sigma"] = float(sigma)

    train_close = train_df["close"].to_numpy(dtype=np.float64)
    rate, s0 = up_rate(train_close), log_return_std(train_close)
    lo0, hi0 = band(prev, np.zeros_like(prev), s0)
    naive = probabilistic_metrics(prev, actual, prev.copy(), np.full_like(prev, rate), lo0, hi0)
    naive["r2"] = regression_metrics(actual, prev)["r2"]
    naive["historical_up_rate"] = rate
    return {"model": model, "baseline": naive}


def _mean(items: list[dict[str, float]]) -> dict[str, float]:
    keys = [k for k in items[0] if isinstance(items[0][k], (int, float))]
    out = {k: float(np.nanmean([it[k] for it in items])) for k in keys if k != "n"}
    out["n"] = int(sum(it.get("n", 0) for it in items))
    return out


def walk_forward(factory: StrategyFactory, df: pd.DataFrame, sentiment: pd.DataFrame | None,
                 cfg: ProtocolConfig) -> dict[str, Any]:
    """Geliştirme döneminde ilerleyen pencereli doğrulama. Her pencerede sıfırdan model."""
    df = df.reset_index(drop=True)
    n_dev = development_end(len(df), cfg)
    folds_out, model_m, base_m = [], [], []
    for fold in make_folds(n_dev, cfg):
        strat = factory()
        train_df = df.iloc[:fold.train_end]
        if strat.requires_training:
            strat.train(train_df, sentiment)
        res = score_targets(strat, df, train_df, fold.val_start, fold.val_end, sentiment)
        folds_out.append({**asdict(fold), **res})
        model_m.append(res["model"])
        base_m.append(res["baseline"])
    return {"folds": folds_out, "mean": _mean(model_m), "baseline_mean": _mean(base_m),
            "development_size": n_dev}


def fit_development(factory: StrategyFactory, df: pd.DataFrame, sentiment: pd.DataFrame | None,
                    cfg: ProtocolConfig) -> BaseForecastingStrategy:
    """Canlıda kullanılacak model: yalnızca geliştirme dönemiyle eğitilir (son test etiketleri hariç)."""
    df = df.reset_index(drop=True)
    strat = factory()
    if strat.requires_training:
        strat.train(df.iloc[:development_end(len(df), cfg) - cfg.gap], sentiment)
    return strat


def final_test(strategy: BaseForecastingStrategy, df: pd.DataFrame, sentiment: pd.DataFrame | None,
               cfg: ProtocolConfig) -> dict[str, Any]:
    df = df.reset_index(drop=True)
    n_dev = development_end(len(df), cfg)
    train_df = df.iloc[:n_dev - cfg.gap]
    res = score_targets(strategy, df, train_df, n_dev, len(df), sentiment)
    return {**res, "holdout_start": n_dev, "holdout_size": len(df) - n_dev,
            "holdout_open_time_start": int(df["open_time"].iloc[n_dev]),
            "holdout_open_time_end": int(df["open_time"].iloc[-1])}


def select_by_brier(results: list[dict[str, Any]]) -> dict[str, Any]:
    """Bir sembol için walk-forward sonuçlarından ortalama Brier'e göre seçim.
    historical_rate referansı da aday olarak yer alır."""
    if not results:
        raise ValueError("Seçim için sonuç yok")
    cands = [(r["strategy"], r["walk_forward"]["mean"]["brier"]) for r in results]
    cands.append(("historical_rate", results[0]["walk_forward"]["baseline_mean"]["brier"]))
    ranked = sorted(cands, key=lambda c: (np.inf if not np.isfinite(c[1]) else c[1]))
    return {"selected": ranked[0][0], "ranking": [{"name": n, "mean_brier": b} for n, b in ranked],
            "criterion": "walk-forward ortalama Brier (düşük iyi)"}


# --------------------------------------------------------------------------- son test kilidi
def version_key(config: dict[str, Any]) -> dict[str, str]:
    code = code_digest()
    return {"protocol": PROTOCOL_VERSION, "code_sha256": code,
            "config_sha256": digest(config), "version_sha256": digest({"p": PROTOCOL_VERSION, "c": code,
                                                                        "cfg": config})}


class FinalTestLock:
    """Son test sonuçlarını sürüm başına bir kez kaydeden eklemeli kilit dosyası."""

    def __init__(self, path: str | Path):
        self.path = Path(path)

    def _load(self) -> dict[str, Any]:
        return json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}

    def get(self, version_sha: str) -> dict[str, Any] | None:
        entry = self._load().get(version_sha)
        if entry is None:
            return None
        sealed = {k: v for k, v in entry.items() if k != "record_sha256"}
        if digest(sealed) != entry.get("record_sha256"):
            raise ValueError(f"Son test kilit kaydı bozulmuş: {version_sha[:12]}")
        return entry

    def seal(self, version_sha: str, record: dict[str, Any]) -> dict[str, Any]:
        data = self._load()
        if version_sha in data:
            raise PermissionError("Bu sürüm için son test zaten açıldı; sonuç değiştirilemez.")
        entry = {**record, "opened_at_ms": int(time.time() * 1000)}
        entry["record_sha256"] = digest(entry)
        data[version_sha] = entry
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.path)
        return entry
