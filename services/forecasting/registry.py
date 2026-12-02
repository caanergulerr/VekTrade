"""Strateji kayıt defteri (plug & play). Yeni model eklemek için: sınıfı yazıp buraya kaydedin."""
from __future__ import annotations

import importlib
import logging
from pathlib import Path

from services.forecasting.base import BaseForecastingStrategy

log = logging.getLogger(__name__)

# ad -> "modül:Sınıf" (torch'a ihtiyaç duyan sınıflar tembel yüklenir)
STRATEGY_REGISTRY: dict[str, str] = {
    "rsi_ema": "services.forecasting.rule_based:RsiEmaStrategy",
    "lstm": "services.forecasting.torch_strategy:LSTMStrategy",
    "gru": "services.forecasting.torch_strategy:GRUStrategy",
    "gcn_bilstm": "services.forecasting.torch_strategy:GCNBiLSTMStrategy",
}


def get_strategy_class(name: str) -> type[BaseForecastingStrategy]:
    try:
        module, cls = STRATEGY_REGISTRY[name].split(":")
    except KeyError as exc:
        raise ValueError(f"Bilinmeyen strateji: {name}. Mevcut: {list(STRATEGY_REGISTRY)}") from exc
    return getattr(importlib.import_module(module), cls)


def checkpoint_path(checkpoint_dir: str | Path, name: str, symbol: str, interval: str) -> Path:
    return Path(checkpoint_dir) / f"{symbol}_{interval}_{name}.pt"


def create_strategy(name: str, symbol: str, interval: str, *, window_size: int = 30,
                    signal_threshold: float = 0.0003, checkpoint_dir: str | Path | None = None,
                    **kwargs) -> BaseForecastingStrategy:
    cls = get_strategy_class(name)
    strat = cls(symbol, interval, window_size=window_size, signal_threshold=signal_threshold, **kwargs)
    if strat.requires_training and checkpoint_dir is not None:
        path = checkpoint_path(checkpoint_dir, name, symbol, interval)
        if path.exists():
            try:
                strat.load(path)
                log.info("Checkpoint yüklendi: %s", path)
            except Exception as exc:  # noqa: BLE001
                log.warning("Checkpoint yüklenemedi (%s): %s", path, exc)
    return strat
