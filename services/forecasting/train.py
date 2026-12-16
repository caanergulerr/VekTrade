"""Model eğitimi & karşılaştırma CLI.

Protokol (services/forecasting/protocol.py):
  * geliştirme dönemi: 3 ilerleyen walk-forward penceresi + 1 mum boşluk, seçim = ortalama Brier
  * son test (son %20): varsayılan KAPALI; `--final-test` ile sürüm başına yalnızca bir kez açılır

Örnek:
    python -m services.forecasting.train --symbols BTCUSDT ETHUSDT --interval 1h --candles 3000
    python -m services.forecasting.train --source simulated --models gcn_bilstm lstm
    python -m services.forecasting.train --final-test        # kilitli son testi aç (bir kez)

Checkpoint'ler `checkpoints/` (yalnızca geliştirme verisiyle eğitilmiş), raporlar `reports/` altına yazılır.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import time
from pathlib import Path

import pandas as pd

from services.core.config import get_settings
from services.core.logging import setup_logging
from services.features.indicators import candles_to_frame
from services.forecasting.probabilistic import digest
from services.forecasting.protocol import (
    PROTOCOL_VERSION, FinalTestLock, ProtocolConfig, final_test, fit_development, select_by_brier,
    version_key, walk_forward,
)
from services.forecasting.registry import STRATEGY_REGISTRY, checkpoint_path, create_strategy
from services.ingestion.binance import fetch_history
from services.ingestion.simulated import generate_history
from services.sentiment.index import fetch_fear_greed_history

log = logging.getLogger("train")


async def load_data(source: str, symbol: str, interval: str, n: int, rest_url: str) -> pd.DataFrame:
    if source == "simulated":
        return candles_to_frame(generate_history(symbol, interval, n))
    return candles_to_frame(await fetch_history(rest_url, symbol, interval, n))


async def load_sentiment(source: str) -> pd.DataFrame | None:
    if source == "simulated":
        return None
    try:
        return await fetch_fear_greed_history()
    except Exception as exc:  # noqa: BLE001
        log.warning("Fear & Greed geçmişi alınamadı (%s); duygu özelliği 0 kabul edilecek", exc)
        return None


def _row(label: str, m: dict, mark: str = "") -> str:
    def f(k, d=4, scale=1.0):
        v = m.get(k)
        return f"{v * scale:.{d}f}" if isinstance(v, (int, float)) and v == v else "-"
    return (f"{label:<26}{mark:<2} {f('rmse'):>11} {f('mae'):>11} {f('mape', 3):>7} "
            f"{f('direction_acc', 1, 100):>6} {f('brier'):>7} {f('band_coverage', 1, 100):>6}")


def print_table(reports: list[dict], selections: dict[str, dict], key: str, title: str) -> None:
    header = f"{'Model':<28} {'RMSE':>11} {'MAE':>11} {'MAPE%':>7} {'Yön%':>6} {'Brier':>7} {'Bant%':>6}"
    print(f"\n{title}")
    for symbol in dict.fromkeys(r["symbol"] for r in reports):
        sel = selections.get(symbol, {}).get("selected")
        print(f"\n[{symbol}]\n{header}\n" + "-" * len(header))
        rows = [r for r in reports if r["symbol"] == symbol and r.get(key)]
        for r in rows:
            m = r[key]["mean"] if key == "walk_forward" else r[key]["model"]
            print(_row(r["display_name"], m, "*" if r["strategy"] == sel else ""))
        if rows:
            b = rows[0][key]["baseline_mean"] if key == "walk_forward" else rows[0][key]["baseline"]
            print(_row("Naive / tarihsel oran", b, "*" if sel == "historical_rate" else ""))
    print("\n* = geliştirme döneminde ortalama Brier ile seçilen. Brier ve RMSE düşük olduğunda iyidir. "
          "Bant% = gerçekleşmenin %80 bantta kalma oranı (hedef ≈ %80); yön doğruluğu değildir.")


async def main() -> None:
    s = get_settings()
    p = argparse.ArgumentParser(description="VekTrade model eğitimi ve protokollü karşılaştırma")
    p.add_argument("--symbols", nargs="+", default=s.symbols)
    p.add_argument("--interval", default=s.interval)
    p.add_argument("--models", nargs="+", default=s.strategies, choices=list(STRATEGY_REGISTRY))
    p.add_argument("--candles", type=int, default=s.train_candles)
    p.add_argument("--epochs", type=int, default=s.train_epochs)
    p.add_argument("--window", type=int, default=s.window_size)
    p.add_argument("--holdout-ratio", "--test-ratio", dest="holdout_ratio", type=float, default=0.2)
    p.add_argument("--folds", type=int, default=3)
    p.add_argument("--fold-size", type=int, default=None, help="walk-forward pencere boyu (mum)")
    p.add_argument("--gap", type=int, default=1)
    p.add_argument("--final-test", action="store_true", help="kilitli son testi aç (sürüm başına bir kez)")
    p.add_argument("--source", default=s.market_source, choices=["binance", "simulated"])
    p.add_argument("--checkpoint-dir", default=s.checkpoint_dir)
    p.add_argument("--report-dir", default="reports")
    args = p.parse_args()
    setup_logging(s.log_level)

    cfg = ProtocolConfig(n_folds=args.folds, fold_size=args.fold_size, gap=args.gap,
                         holdout_ratio=args.holdout_ratio)
    run_config = {"symbols": args.symbols, "interval": args.interval, "models": args.models,
                  "candles": args.candles, "epochs": args.epochs, "window": args.window,
                  "source": args.source, "threshold_quantile": s.signal_threshold_quantile,
                  "protocol": {"n_folds": cfg.n_folds, "fold_size": cfg.fold_size, "gap": cfg.gap,
                               "holdout_ratio": cfg.holdout_ratio}}
    version = version_key(run_config)
    out = Path(args.report_dir)
    lock = FinalTestLock(out / "final_test_locks.json")
    opened = lock.get(version["version_sha256"]) if args.final_test else None

    sentiment = await load_sentiment(args.source)
    reports, frames, fitted = [], {}, {}
    for symbol in args.symbols:
        df = await load_data(args.source, symbol, args.interval, args.candles, s.binance_rest_url)
        frames[symbol] = df
        log.info("%s %s: %d mum yüklendi", symbol, args.interval, len(df))
        for name in args.models:
            extra = {"epochs": args.epochs, "threshold_quantile": s.signal_threshold_quantile} if name != "rsi_ema" else {}

            def factory(name=name, symbol=symbol, extra=extra):
                return create_strategy(name, symbol, args.interval, window_size=args.window,
                                       signal_threshold=s.signal_threshold, **extra)

            t0 = time.time()
            wf = await asyncio.to_thread(walk_forward, factory, df, sentiment, cfg)
            strat = await asyncio.to_thread(fit_development, factory, df, sentiment, cfg)
            if strat.requires_training:
                strat.save(checkpoint_path(args.checkpoint_dir, name, symbol, args.interval))
            fitted[(symbol, name)] = strat
            rep = {"strategy": name, "display_name": strat.display_name, "symbol": symbol,
                   "interval": args.interval, "protocol": PROTOCOL_VERSION, "walk_forward": wf,
                   # geriye dönük uyumluluk (UI): geliştirme walk-forward ortalaması
                   "test": wf["mean"], "naive_test": wf["baseline_mean"], "evaluation": "walk_forward_dev",
                   "train": strat.metrics, "train_seconds": round(time.time() - t0, 1),
                   "final_test": None}
            reports.append(rep)
            log.info("%s/%s bitti (%.1fs) WF Brier=%.4f RMSE=%.4f", symbol, name, rep["train_seconds"],
                     wf["mean"]["brier"], wf["mean"]["rmse"])

    selections = {sym: select_by_brier([r for r in reports if r["symbol"] == sym]) for sym in args.symbols}
    for r in reports:
        r["selected"] = selections[r["symbol"]]["selected"] == r["strategy"]
    print_table(reports, selections, "walk_forward", "GELİŞTİRME DÖNEMİ · walk-forward ortalaması")

    final_status = "kapalı"
    if args.final_test:
        if opened is not None:
            final_status = "daha önce açıldı (kilitli sonuç gösteriliyor, yeniden hesaplanmadı)"
            results = opened["results"]
        else:
            results = {}
            for (symbol, name), strat in fitted.items():
                results[f"{symbol}/{name}"] = await asyncio.to_thread(final_test, strat, frames[symbol],
                                                                      sentiment, cfg)
            opened = lock.seal(version["version_sha256"], {
                **version, "config": run_config, "selection": selections, "results": results,
                "data_sha256": {sym: digest({"t": df["open_time"].astype(int).tolist(),
                                             "c": df["close"].astype(float).tolist()})
                                for sym, df in frames.items()},
            })
            final_status = "açıldı ve kilitlendi"
        for r in reports:
            r["final_test"] = results.get(f"{r['symbol']}/{r['strategy']}")
        print_table(reports, selections, "final_test", f"SON TEST · {final_status}")
    else:
        print("\nSon test KAPALI (bu sürüm için açmak: --final-test; sürüm başına bir kez).")

    out.mkdir(parents=True, exist_ok=True)
    meta = {**version, "config": run_config, "selection": selections, "final_test_status": final_status,
            "created_at_ms": int(time.time() * 1000)}
    path = out / f"comparison_{args.interval}_{int(time.time())}.json"
    payload = json.dumps(reports, indent=2, default=float)
    path.write_text(payload)
    (out / "latest.json").write_text(payload)
    (out / "latest_protocol.json").write_text(json.dumps(meta, indent=2, default=float, ensure_ascii=False),
                                             encoding="utf-8")
    print(f"\nRapor: {path}\nSürüm: {version['version_sha256'][:16]}  ·  son test: {final_status}")


if __name__ == "__main__":
    asyncio.run(main())
