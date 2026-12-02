import numpy as np
import pandas as pd
import pytest

from services.features.indicators import FEATURE_COLUMNS, build_features, candles_to_frame, rsi
from services.forecasting.evaluation import train_and_evaluate
from services.forecasting.metrics import directional_accuracy, regression_metrics
from services.forecasting.registry import STRATEGY_REGISTRY, checkpoint_path, create_strategy
from services.ingestion.simulated import generate_history


@pytest.fixture(scope="module")
def df():
    return candles_to_frame(generate_history("BTCUSDT", "1m", 400, seed=1))


def test_rsi_bounds_and_extremes():
    up = pd.Series(np.arange(1, 50, dtype=float))
    assert rsi(up).iloc[-1] == pytest.approx(100)
    flat = pd.Series([5.0] * 20)
    assert rsi(flat).iloc[-1] == pytest.approx(50)


def test_features_no_nan(df):
    f = build_features(df, 0.3)
    assert not f[FEATURE_COLUMNS].isna().any().any()
    assert (f["sentiment"] == 0.3).all()


def test_sentiment_alignment(df):
    sent = pd.DataFrame({"timestamp": [int(df.open_time.iloc[100])], "sentiment": [0.5]})
    f = build_features(df, sent)
    assert f["sentiment"].iloc[99] == 0 and f["sentiment"].iloc[100] == 0.5 and f["sentiment"].iloc[-1] == 0.5


def test_metrics():
    m = regression_metrics(np.array([1, 2, 3.0]), np.array([1, 2, 3.0]))
    assert m["rmse"] == 0 and m["r2"] == 1
    assert directional_accuracy(np.array([1, 1.0]), np.array([2, 0.0]), np.array([3, 2.0])) == 0.5


def test_rule_based(df):
    s = create_strategy("rsi_ema", "BTCUSDT", "1m")
    p = s.predict(df.tail(60), 0.0)
    assert p["signal"] in ("BUY", "SELL", "HOLD") and 0 <= p["confidence"] <= 1
    assert s.predict(df.tail(60), -0.9)["signal"] != "BUY"  # negatif duygu alımı engeller


@pytest.mark.parametrize("name", [n for n in STRATEGY_REGISTRY if n != "rsi_ema"])
def test_torch_strategy_train_predict_save_load(df, tmp_path, name):
    s = create_strategy(name, "BTCUSDT", "1m", window_size=20, epochs=2)
    assert not s.is_ready
    rep = train_and_evaluate(s, df, None, test_ratio=0.2)
    assert s.is_ready and rep["test"]["n"] > 50 and np.isfinite(rep["test"]["rmse"])
    p = s.predict(df.tail(120), 0.1)
    assert p["predicted_price"] > 0 and p["signal"] in ("BUY", "SELL", "HOLD")

    path = checkpoint_path(tmp_path, name, "BTCUSDT", "1m")
    s.save(path)
    s2 = create_strategy(name, "BTCUSDT", "1m", window_size=20, checkpoint_dir=tmp_path)
    assert s2.is_ready
    assert s2.predict(df.tail(120), 0.1)["predicted_price"] == pytest.approx(p["predicted_price"], rel=1e-5)


def test_gcn_adjacency_normalized():
    import torch

    from services.forecasting.nn_models import GCNBiLSTM, window_adjacency

    x = torch.randn(4, 10, 8)
    a = window_adjacency(x)
    assert a.shape == (4, 10, 10)
    assert torch.allclose(a, a.transpose(1, 2), atol=1e-6)  # simetrik
    assert GCNBiLSTM(8)(x).shape == (4,)
