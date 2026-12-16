"""Değişmez canlı tahmin günlüğü (finans. projesindeki forecast ledger protokolünün uyarlaması).

Kurallar:
1. (strateji, sembol, aralık, hedef mum) başına **tek kayıt**. Tekrar çalıştırma önceki tahmini değiştirmez.
2. Kayıt, hedef mumun açılışından sonraki ilk `on_time` penceresinde yapıldıysa `on_time`, sonra
   ise `late` olur. Geç kayda eski zaman atanmaz; hedef mum kapandıktan sonra kayıt yapılmaz.
3. Kayıt = gerçek kayıt zamanı, veri kesimi, referans fiyat, nokta tahmin + %80 bant, P(yükseliş),
   tarihsel oran referansı, model/kod/veri SHA-256 özetleri. `id` = kanonik JSON'un SHA-256'sı ve
   okumada yeniden doğrulanır. Tablolar UPDATE/DELETE engelleyen tetikleyicilerle korunur.
4. Yalnızca kapanmış hedef mumlar sonuçlandırılır. Kaynak sonradan farklı kapanış bildirirse ilk
   sonuç korunur, revizyon uyarısı eklenir ve kayıt toplu skordan çıkarılır.
5. Metrikler on_time / late ayrı raporlanır; değişimsiz fiyat (naive) ve tarihsel oran referansıyla.
"""
from __future__ import annotations

import json
import logging
import math
import time
from typing import Any

from sqlalchemy import and_, select

from services.core.config import interval_to_seconds
from services.core.schemas import Candle
from services.db.models import CandleRow, ForecastJournalRow, JournalOutcomeRow, JournalRevisionRow
from services.db.session import Database
from services.forecasting.probabilistic import BAND_LEVEL, digest

log = logging.getLogger(__name__)
JOURNAL_PROTOCOL = "vektrade-journal-v1"
MAX_ON_TIME_MS = 30 * 60 * 1000
CLOCK_SKEW_MS = 5_000  # yerel saat ile borsa saati arasındaki küçük farka tolerans
REQUIRED = ("strategy", "symbol", "interval", "reference_open_time", "reference_close", "point", "lower",
            "upper", "probability_up", "baseline_probability")


def now_ms() -> int:
    return int(time.time() * 1000)


def _same(a: float, b: float) -> bool:
    return math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-12)


class ForecastJournal:
    def __init__(self, db: Database, on_time_fraction: float = 0.25):
        self.db = db
        self.on_time_fraction = on_time_fraction
        self._verified: set[str] = set()

    def on_time_window_ms(self, interval: str) -> int:
        return min(MAX_ON_TIME_MS, int(interval_to_seconds(interval) * 1000 * self.on_time_fraction))

    # ------------------------------------------------------------------ kayıt
    async def issue(self, fields: dict[str, Any], now: int | None = None) -> dict[str, Any]:
        now = now_ms() if now is None else now
        missing = [k for k in REQUIRED if fields.get(k) is None]
        if missing:
            raise ValueError(f"Eksik alanlar: {missing}")
        step = interval_to_seconds(fields["interval"]) * 1000
        target_open = int(fields["reference_open_time"]) + step
        target_close = target_open + step
        if not target_open - CLOCK_SKEW_MS <= now < target_close:
            return {"status": "skipped", "reason": "referans mum kapanmadı veya hedef mum zaten kapandı"}
        for k in ("reference_close", "point", "lower", "upper"):
            if not math.isfinite(float(fields[k])) or float(fields[k]) <= 0:
                raise ValueError(f"{k} sonlu ve pozitif olmalı")
        if not float(fields["lower"]) <= float(fields["point"]) <= float(fields["upper"]):
            raise ValueError("Bant sıralaması geçersiz (lower ≤ point ≤ upper)")
        for k in ("probability_up", "baseline_probability"):
            if not 0.0 <= float(fields[k]) <= 1.0:
                raise ValueError(f"{k} [0,1] aralığında olmalı")

        mode = "on_time" if now <= target_open + self.on_time_window_ms(fields["interval"]) else "late"
        sealed = {**fields, "protocol": JOURNAL_PROTOCOL, "band_level": BAND_LEVEL,
                  "data_cutoff_ms": target_open, "target_open_time": target_open,
                  "target_close_time": target_close, "recorded_at_ms": now, "mode": mode}
        record_id = digest(sealed)  # NaN/inf içeren kayıt burada reddedilir
        stmt = self.db._insert(ForecastJournalRow).values(
            id=record_id, strategy=fields["strategy"], symbol=fields["symbol"], interval=fields["interval"],
            target_open_time=target_open, recorded_at=now, mode=mode,
            payload=json.dumps(sealed, sort_keys=True, ensure_ascii=False, allow_nan=False),
        ).on_conflict_do_nothing()
        async with self.db.session() as s:
            inserted = (await s.execute(stmt)).rowcount
            await s.commit()
            existing = (await s.execute(select(ForecastJournalRow.id, ForecastJournalRow.mode).where(
                ForecastJournalRow.strategy == fields["strategy"], ForecastJournalRow.symbol == fields["symbol"],
                ForecastJournalRow.interval == fields["interval"],
                ForecastJournalRow.target_open_time == target_open))).one()
        return {"status": "issued" if inserted else "already_recorded", "forecast_id": existing[0],
                "mode": existing[1]}

    # ------------------------------------------------------------------ sonuçlandırma
    async def settle(self, candle: Candle, now: int | None = None) -> dict[str, int]:
        """Kapanan mum, onu hedefleyen tahminleri sonuçlandırır (veya revizyon uyarısı üretir)."""
        if not candle.closed:
            return {"settled": 0, "revision_alerts": 0}
        return await self._settle_pairs([(candle.symbol, candle.interval, candle.open_time, candle.close)],
                                        now_ms() if now is None else now)

    async def settle_from_db(self, interval: str, now: int | None = None) -> dict[str, int]:
        """Başlangıçta: kapanışı geçmiş bekleyen tahminleri ve önceki sonuçları DB mumlarıyla karşılaştırır."""
        now = now_ms() if now is None else now
        step = interval_to_seconds(interval) * 1000
        q = (select(ForecastJournalRow.symbol, ForecastJournalRow.interval, ForecastJournalRow.target_open_time,
                    CandleRow.close)
             .join(CandleRow, and_(CandleRow.symbol == ForecastJournalRow.symbol,
                                   CandleRow.interval == ForecastJournalRow.interval,
                                   CandleRow.open_time == ForecastJournalRow.target_open_time))
             .where(ForecastJournalRow.interval == interval,
                    ForecastJournalRow.target_open_time + step <= now))
        async with self.db.session() as s:
            pairs = [tuple(r) for r in (await s.execute(q)).all()]
        return await self._settle_pairs(pairs, now)

    async def _settle_pairs(self, pairs: list[tuple[str, str, int, float]], now: int) -> dict[str, int]:
        added = revisions = 0
        async with self.db.session() as s:
            for symbol, interval, open_time, close in dict.fromkeys(pairs):
                step = interval_to_seconds(interval) * 1000
                if open_time + step > now:
                    continue  # hedef mum henüz kapanmadı
                rows = (await s.execute(
                    select(ForecastJournalRow.id, JournalOutcomeRow.actual_close)
                    .outerjoin(JournalOutcomeRow, JournalOutcomeRow.forecast_id == ForecastJournalRow.id)
                    .where(ForecastJournalRow.symbol == symbol, ForecastJournalRow.interval == interval,
                           ForecastJournalRow.target_open_time == open_time))).all()
                for fid, actual in rows:
                    if actual is None:
                        added += (await s.execute(self.db._insert(JournalOutcomeRow).values(
                            forecast_id=fid, actual_close=float(close), settled_at=now)
                            .on_conflict_do_nothing())).rowcount
                    elif not _same(float(actual), float(close)):
                        revisions += (await s.execute(self.db._insert(JournalRevisionRow).values(
                            forecast_id=fid, actual_close=float(close), observed_at=now)
                            .on_conflict_do_nothing())).rowcount
            await s.commit()
        if revisions:
            log.warning("Tahmin günlüğü: %d revizyon uyarısı (ilk sonuç korundu)", revisions)
        return {"settled": added, "revision_alerts": revisions}

    # ------------------------------------------------------------------ okuma + metrikler
    async def read(self, strategy: str | None = None, symbol: str | None = None,
                   interval: str | None = None, limit: int = 90) -> dict[str, Any]:
        q = (select(ForecastJournalRow.id, ForecastJournalRow.payload, JournalOutcomeRow.actual_close,
                    JournalOutcomeRow.settled_at)
             .outerjoin(JournalOutcomeRow, JournalOutcomeRow.forecast_id == ForecastJournalRow.id))
        if strategy:
            q = q.where(ForecastJournalRow.strategy == strategy)
        if symbol:
            q = q.where(ForecastJournalRow.symbol == symbol)
        if interval:
            q = q.where(ForecastJournalRow.interval == interval)
        q = q.order_by(ForecastJournalRow.target_open_time.desc())
        async with self.db.session() as s:
            rows = (await s.execute(q)).all()
            revised = {r[0] for r in (await s.execute(select(JournalRevisionRow.forecast_id).distinct())).all()}

        items, corrupted = [], 0
        for fid, raw, actual, settled_at in rows:
            item = json.loads(raw)
            if fid not in self._verified:
                if digest(item) != fid:
                    corrupted += 1
                    log.error("Tahmin günlüğü kaydı özeti tutmuyor: %s", fid)
                    continue
                self._verified.add(fid)
            item.update({"id": fid, "actual_close": actual, "settled_at_ms": settled_at,
                         "has_revision": fid in revised})
            if actual is not None:
                up = actual > item["reference_close"]
                item["absolute_error"] = abs(item["point"] - actual)
                item["direction_correct"] = (item["probability_up"] >= 0.5) == up
                item["interval_hit"] = item["lower"] <= actual <= item["upper"]
            items.append(item)

        now = now_ms()
        groups: dict[str, dict[str, Any]] = {}
        for name in dict.fromkeys(i["strategy"] for i in items):
            mine = [i for i in items if i["strategy"] == name]
            clean = [i for i in mine if not i["has_revision"]]
            groups[name] = {
                "on_time": scores([i for i in clean if i["mode"] == "on_time"]),
                "late": scores([i for i in clean if i["mode"] == "late"]),
                "total": len(mine),
                # sonucu henüz beklenen (hedef mum açık) tahminler
                "pending": sum(i["actual_close"] is None and i["target_close_time"] > now for i in mine),
                # hedef mum kapandı ama sonuç yok (ör. sunucu o sırada kapalıydı) → skora girmez
                "missed": sum(i["actual_close"] is None and i["target_close_time"] <= now for i in mine),
                "on_time_total": sum(i["mode"] == "on_time" for i in mine),
                "late_total": sum(i["mode"] == "late" for i in mine),
                "revision_alerts": sum(i["has_revision"] for i in mine),
            }
        # Geçmiş listesi yalnızca sonuçlanmış tahminleri içerir; bitmemişler listeye alınmaz
        settled = [i for i in items if i["actual_close"] is not None]
        return {"protocol": JOURNAL_PROTOCOL, "total": len(items), "integrity_errors": corrupted,
                "groups": groups, "items": settled[:limit]}


def scores(items: list[dict[str, Any]]) -> dict[str, Any]:
    settled = [i for i in items if i.get("actual_close") is not None]
    n = len(settled)
    if not n:
        return {"samples": 0, "mae": None, "rmse": None, "mape_pct": None, "naive_mae": None,
                "naive_rmse": None, "direction_accuracy": None, "brier": None, "baseline_brier": None,
                "interval_coverage": None}
    y = [float(i["actual_close"] > i["reference_close"]) for i in settled]
    err = [i["point"] - i["actual_close"] for i in settled]
    nerr = [i["reference_close"] - i["actual_close"] for i in settled]
    return {
        "samples": n,
        "mae": sum(abs(e) for e in err) / n,
        "rmse": math.sqrt(sum(e * e for e in err) / n),
        "mape_pct": 100 * sum(abs(e) / i["actual_close"] for e, i in zip(err, settled)) / n,
        "naive_mae": sum(abs(e) for e in nerr) / n,
        "naive_rmse": math.sqrt(sum(e * e for e in nerr) / n),
        "direction_accuracy": sum((i["probability_up"] >= 0.5) == bool(t) for i, t in zip(settled, y)) / n,
        "brier": sum((i["probability_up"] - t) ** 2 for i, t in zip(settled, y)) / n,
        "baseline_brier": sum((i["baseline_probability"] - t) ** 2 for i, t in zip(settled, y)) / n,
        "interval_coverage": sum(i["lower"] <= i["actual_close"] <= i["upper"] for i in settled) / n,
    }
