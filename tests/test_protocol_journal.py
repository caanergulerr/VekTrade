"""Test protokolü: walk-forward + kilitli son test + değişmez tahmin günlüğü."""
import json

import numpy as np
import pytest
from sqlalchemy import text

from services.core.schemas import Candle
from services.db.session import Database
from services.features.indicators import candles_to_frame
from services.forecasting.probabilistic import band, code_digest, digest, prob_up, probabilistic_metrics
from services.forecasting.protocol import (
    FinalTestLock, Fold, ProtocolConfig, check_no_leakage, development_end, final_test, fit_development,
    make_folds, select_by_brier, walk_forward,
)
from services.forecasting.registry import create_strategy
from services.ingestion.simulated import generate_history
from services.journal.ledger import ForecastJournal

STEP = 60_000
T0 = 1_800_000_000_000 - (1_800_000_000_000 % STEP)


# --------------------------------------------------------------------------- olasılık / bant
def test_probability_and_band():
    assert prob_up(0.0, 0.01) == pytest.approx(0.5)
    assert prob_up(0.01, 0.01) > 0.8 > 0.2 > prob_up(-0.01, 0.01)
    assert 0.001 <= prob_up(10.0, 1e-9) <= 0.999
    lo, hi = band(100.0, 0.001, 0.01)
    assert lo < 100 * np.exp(0.001) < hi
    m = probabilistic_metrics([100, 100], [101, 99], [100.5, 100.5], [1.0, 1.0], [90, 90], [110, 110])
    assert m["brier"] == pytest.approx(0.5) and m["direction_acc"] == 0.5 and m["band_coverage"] == 1.0


def test_code_digest_ignores_crlf(tmp_path, monkeypatch):
    import services.forecasting.probabilistic as pr

    (tmp_path / "a.py").write_bytes(b"x = 1\nprint(x)\n")
    monkeypatch.setattr(pr, "_ROOT", tmp_path)
    lf = code_digest(("a.py",))
    (tmp_path / "a.py").write_bytes(b"x = 1\r\nprint(x)\r\n")
    assert code_digest(("a.py",)) == lf


# --------------------------------------------------------------------------- walk-forward
def test_folds_are_expanding_with_gap_and_no_leakage():
    cfg = ProtocolConfig(n_folds=3, fold_size=100, gap=1, holdout_ratio=0.2)
    n_dev = development_end(1500, cfg)
    folds = make_folds(n_dev, cfg)
    assert n_dev == 1200 and len(folds) == 3
    assert [f.val_start for f in folds] == [900, 1000, 1100] and folds[-1].val_end == n_dev
    for f in folds:
        assert f.train_end == f.val_start - 1  # bir mum boşluk
    with pytest.raises(AssertionError):
        check_no_leakage(Fold(1, train_end=900, val_start=900, val_end=1000), gap=1)


def test_walk_forward_selection_and_final_test(tmp_path):
    df = candles_to_frame(generate_history("BTCUSDT", "1m", 900, seed=3))
    cfg = ProtocolConfig(n_folds=3, gap=1, holdout_ratio=0.2)

    def factory():
        return create_strategy("rsi_ema", "BTCUSDT", "1m")

    wf = walk_forward(factory, df, None, cfg)
    assert len(wf["folds"]) == 3 and wf["mean"]["n"] > 0
    assert 0 <= wf["mean"]["brier"] <= 1 and 0 <= wf["baseline_mean"]["band_coverage"] <= 1
    sel = select_by_brier([{"strategy": "rsi_ema", "walk_forward": wf}])
    assert {r["name"] for r in sel["ranking"]} == {"rsi_ema", "historical_rate"}

    ft = final_test(fit_development(factory, df, None, cfg), df, None, cfg)
    assert ft["holdout_size"] == len(df) - development_end(len(df), cfg)
    assert ft["model"]["n"] == ft["holdout_size"]

    lock = FinalTestLock(tmp_path / "locks.json")
    lock.seal("v1", {"results": {"x": ft["model"]["brier"]}})
    assert lock.get("v1")["results"]["x"] == ft["model"]["brier"]
    with pytest.raises(PermissionError):
        lock.seal("v1", {"results": {}})
    data = json.loads((tmp_path / "locks.json").read_text())
    data["v1"]["results"]["x"] = 0.0  # kurcalama
    (tmp_path / "locks.json").write_text(json.dumps(data))
    with pytest.raises(ValueError):
        lock.get("v1")


# --------------------------------------------------------------------------- tahmin günlüğü
def _fields(strategy="lstm", ref_open=T0, close=100.0, point=100.2):
    lo, hi = band(close, float(np.log(point / close)), 0.002)
    return {"strategy": strategy, "symbol": "BTCUSDT", "interval": "1m", "reference_open_time": ref_open,
            "reference_close": close, "point": point, "lower": float(lo), "upper": float(hi),
            "probability_up": 0.7, "baseline_probability": 0.5, "signal": "BUY", "model_sha256": "m",
            "code_sha256": "c", "data_sha256": "d"}


@pytest.fixture()
async def journal(tmp_path):
    db = Database(f"sqlite+aiosqlite:///{tmp_path / 'j.db'}")
    await db.init()
    yield ForecastJournal(db, on_time_fraction=0.25)
    await db.close()


async def test_journal_issue_once_on_time_and_late(journal):
    target_open = T0 + STEP
    r1 = await journal.issue(_fields(), now=target_open + 1_000)
    assert r1 == {"status": "issued", "forecast_id": r1["forecast_id"], "mode": "on_time"}
    again = await journal.issue(_fields(point=150.0), now=target_open + 2_000)
    assert again["status"] == "already_recorded" and again["forecast_id"] == r1["forecast_id"]

    late = await journal.issue(_fields(strategy="gru"), now=target_open + 30_000)  # 15 sn penceresi geçti
    assert late["mode"] == "late"
    skipped = await journal.issue(_fields(strategy="gcn_bilstm"), now=target_open + STEP)  # hedef kapandı
    assert skipped["status"] == "skipped"
    with pytest.raises(ValueError):
        await journal.issue({**_fields(strategy="x"), "lower": 200.0}, now=target_open)

    data = await journal.read()
    assert data["items"] == []  # bitmemiş tahminler geçmiş listesine alınmaz
    g = data["groups"]["lstm"]
    assert g["pending"] + g["missed"] == 1  # sonuçsuz kayıt sayılır ama listede yok
    assert data["groups"]["lstm"]["on_time_total"] == 1 and data["groups"]["gru"]["late_total"] == 1

    await journal.settle(Candle("BTCUSDT", "1m", target_open, 100, 101, 99, 100.5, 1, closed=True),
                         now=target_open + STEP)
    lstm = next(i for i in (await journal.read())["items"] if i["strategy"] == "lstm")
    assert lstm["point"] == 100.2 and lstm["recorded_at_ms"] == target_open + 1_000  # ilk kayıt korundu


async def test_journal_settle_revision_and_scores(journal):
    target_open = T0 + STEP
    await journal.issue(_fields(), now=target_open + 1_000)
    await journal.issue(_fields(strategy="gru", point=99.8), now=target_open + 1_000)
    target = Candle("BTCUSDT", "1m", target_open, 100, 101, 99, 100.5, 1, closed=True)
    assert (await journal.settle(target, now=target_open + STEP - 1))["settled"] == 0  # henüz kapanmadı
    assert (await journal.settle(target, now=target_open + STEP))["settled"] == 2

    data = await journal.read()
    s = data["groups"]["lstm"]["on_time"]
    assert s["samples"] == 1 and s["direction_accuracy"] == 1.0
    assert s["brier"] == pytest.approx(0.09) and s["baseline_brier"] == pytest.approx(0.25)
    assert s["mae"] == pytest.approx(0.3) and s["naive_mae"] == pytest.approx(0.5)

    revised = Candle("BTCUSDT", "1m", target_open, 100, 101, 99, 100.7, 1, closed=True)
    assert (await journal.settle(revised, now=target_open + 2 * STEP))["revision_alerts"] == 2
    data = await journal.read()
    item = next(i for i in data["items"] if i["strategy"] == "lstm")
    assert item["actual_close"] == 100.5 and item["has_revision"]  # ilk sonuç korundu
    assert data["groups"]["lstm"]["on_time"]["samples"] == 0  # toplu skordan çıkarıldı


async def test_journal_tables_are_append_only(journal):
    await journal.issue(_fields(), now=T0 + STEP + 1_000)
    for sql in ("UPDATE forecast_journal SET mode='on_time'", "DELETE FROM forecast_journal"):
        async with journal.db.engine.begin() as conn:
            with pytest.raises(Exception, match="append-only"):
                await conn.execute(text(sql))


async def test_journal_detects_tampered_payload(journal):
    await journal.issue(_fields(), now=T0 + STEP + 1_000)
    async with journal.db.engine.begin() as conn:  # tetikleyiciyi atlayan "dışarıdan" kurcalama
        await conn.execute(text("DROP TRIGGER forecast_journal_no_update"))
        row = (await conn.execute(text("SELECT id, payload FROM forecast_journal"))).one()
        payload = json.loads(row[1])
        payload["point"] = 1.0
        await conn.execute(text("UPDATE forecast_journal SET payload=:p"), {"p": json.dumps(payload)})
    journal._verified.clear()
    data = await journal.read()
    assert data["integrity_errors"] == 1 and data["total"] == 0
    assert digest(payload) != row[0]
