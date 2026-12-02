"""Model eğitimi & karşılaştırma CLI.

Örnek:
    python -m services.forecasting.train --symbols BTCUSDT ETHUSDT --interval 1h --candles 3000
    python -m services.forecasting.train --source simulated --models gcn_bilstm lstm

Checkpoint'ler `checkpoints/`, raporlar `reports/` altına yazılır.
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
from services.forecasting.evaluation import train_and_evaluate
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


def print_table(reports: list[dict]) -> None:
    header = f"{'Sembol':<9} {'Model':<24} {'RMSE':>11} {'MAE':>11} {'MAPE%':>7} {'R²':>8} {'Yön%':>6}"
    print("\n" + header + "\n" + "-" * len(header))
    for r in reports:
        t = r["test"]
        print(f"{r['symbol']:<9} {r['display_name']:<24} {t['rmse']:>11.4f} {t['mae']:>11.4f} "
              f"{t['mape']:>7.3f} {t['r2']:>8.4f} {t['direction_acc'] * 100:>6.1f}")
    seen = set()
    for r in reports:
        if r["symbol"] in seen:
            continue
        seen.add(r["symbol"])
        n = r["naive_test"]
        print(f"{r['symbol']:<9} {'Naive (persistence)':<24} {n['rmse']:>11.4f} {n['mae']:>11.4f} "
              f"{n['mape']:>7.3f} {n['r2']:>8.4f} {'  -':>6}")


async def main() -> None:
    s = get_settings()
    p = argparse.ArgumentParser(description="VekTrade model eğitimi ve karşılaştırması")
    p.add_argument("--symbols", nargs="+", default=s.symbols)
    p.add_argument("--interval", default=s.interval)
    p.add_argument("--models", nargs="+", default=s.strategies, choices=list(STRATEGY_REGISTRY))
    p.add_argument("--candles", type=int, default=s.train_candles)
    p.add_argument("--epochs", type=int, default=s.train_epochs)
    p.add_argument("--window", type=int, default=s.window_size)
    p.add_argument("--test-ratio", type=float, default=0.2)
    p.add_argument("--source", default=s.market_source, choices=["binance", "simulated"])
    p.add_argument("--checkpoint-dir", default=s.checkpoint_dir)
    p.add_argument("--report-dir", default="reports")
    args = p.parse_args()
    setup_logging(s.log_level)

    sentiment = await load_sentiment(args.source)
    reports = []
    for symbol in args.symbols:
        df = await load_data(args.source, symbol, args.interval, args.candles, s.binance_rest_url)
        log.info("%s %s: %d mum yüklendi", symbol, args.interval, len(df))
        for name in args.models:
            extra = {"epochs": args.epochs, "threshold_quantile": s.signal_threshold_quantile} if name != "rsi_ema" else {}
            strat = create_strategy(name, symbol, args.interval, window_size=args.window,
                                    signal_threshold=s.signal_threshold, **extra)
            t0 = time.time()
            rep = await asyncio.to_thread(train_and_evaluate, strat, df, sentiment, args.test_ratio)
            rep["train_seconds"] = round(time.time() - t0, 1)
            if strat.requires_training:
                strat.save(checkpoint_path(args.checkpoint_dir, name, symbol, args.interval))
            reports.append(rep)
            log.info("%s/%s bitti (%.1fs) test RMSE=%.4f R²=%.4f", symbol, name, rep["train_seconds"],
                     rep["test"]["rmse"], rep["test"]["r2"])

    print_table(reports)
    out = Path(args.report_dir)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"comparison_{args.interval}_{int(time.time())}.json"
    path.write_text(json.dumps(reports, indent=2, default=float))
    (out / "latest.json").write_text(json.dumps(reports, indent=2, default=float))
    print(f"\nRapor: {path}")


if __name__ == "__main__":
    asyncio.run(main())
