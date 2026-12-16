"""Async veritabanı motoru, şema oluşturma ve sık kullanılan sorgular."""
from __future__ import annotations

import logging
from collections.abc import Iterable
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from services.core.schemas import Candle, NewsItem
from services.db.models import APPEND_ONLY_TABLES, Base, CandleRow, NewsRow

log = logging.getLogger(__name__)


class Database:
    def __init__(self, url: str):
        self.url = url
        self.engine: AsyncEngine = create_async_engine(url, future=True, pool_pre_ping=True)
        self.session: async_sessionmaker[AsyncSession] = async_sessionmaker(self.engine, expire_on_commit=False)

    @property
    def dialect(self) -> str:
        return self.engine.dialect.name

    async def init(self) -> None:
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        await self._append_only_triggers()
        if self.dialect == "postgresql":
            await self._try_timescale()
        log.info("Veritabanı hazır (%s)", self.dialect)

    async def _append_only_triggers(self) -> None:
        """Tahmin günlüğü tablolarında UPDATE/DELETE'i veritabanı seviyesinde engeller.
        (Uygulama içi eklemeli kayıt disiplini; DB yöneticisine karşı harici noter değildir.)"""
        async with self.engine.begin() as conn:
            if self.dialect == "sqlite":
                for t in APPEND_ONLY_TABLES:
                    for op in ("UPDATE", "DELETE"):
                        await conn.execute(text(
                            f"CREATE TRIGGER IF NOT EXISTS {t}_no_{op.lower()} BEFORE {op} ON {t} "
                            f"BEGIN SELECT RAISE(ABORT, '{t} eklemelidir (append-only)'); END"))
            elif self.dialect == "postgresql":
                await conn.execute(text(
                    "CREATE OR REPLACE FUNCTION vek_append_only() RETURNS trigger AS $$ BEGIN "
                    "RAISE EXCEPTION '% eklemelidir (append-only)', TG_TABLE_NAME; END; $$ LANGUAGE plpgsql"))
                for t in APPEND_ONLY_TABLES:
                    await conn.execute(text(f"DROP TRIGGER IF EXISTS {t}_append_only ON {t}"))
                    await conn.execute(text(
                        f"CREATE TRIGGER {t}_append_only BEFORE UPDATE OR DELETE ON {t} "
                        f"FOR EACH ROW EXECUTE FUNCTION vek_append_only()"))

    async def _try_timescale(self) -> None:
        try:
            async with self.engine.begin() as conn:
                await conn.execute(text("CREATE EXTENSION IF NOT EXISTS timescaledb"))
                await conn.execute(text(
                    "SELECT create_hypertable('candles', 'open_time', chunk_time_interval => 86400000, "
                    "if_not_exists => TRUE, migrate_data => TRUE)"
                ))
            log.info("TimescaleDB hypertable aktif: candles")
        except Exception as exc:  # noqa: BLE001
            log.info("TimescaleDB kullanılamıyor, düz PostgreSQL tablosu ile devam (%s)", type(exc).__name__)

    async def close(self) -> None:
        await self.engine.dispose()

    # ------------------------------------------------------------------ upsert yardımcıları
    def _insert(self, table):
        if self.dialect == "postgresql":
            from sqlalchemy.dialects.postgresql import insert
        else:
            from sqlalchemy.dialects.sqlite import insert
        return insert(table)

    async def upsert_candles(self, candles: Iterable[Candle]) -> None:
        rows = [
            {"symbol": c.symbol, "interval": c.interval, "open_time": c.open_time, "open": c.open,
             "high": c.high, "low": c.low, "close": c.close, "volume": c.volume}
            for c in candles if c.closed
        ]
        if not rows:
            return
        for i in range(0, len(rows), 500):
            chunk = rows[i:i + 500]
            stmt = self._insert(CandleRow).values(chunk)
            stmt = stmt.on_conflict_do_update(
                index_elements=["symbol", "interval", "open_time"],
                set_={k: getattr(stmt.excluded, k) for k in ("open", "high", "low", "close", "volume")},
            )
            async with self.session() as s:
                await s.execute(stmt)
                await s.commit()

    async def upsert_news(self, item: NewsItem) -> None:
        stmt = self._insert(NewsRow).values(**item.to_dict())
        stmt = stmt.on_conflict_do_update(index_elements=["id"], set_={"sentiment": stmt.excluded.sentiment})
        async with self.session() as s:
            await s.execute(stmt)
            await s.commit()

    async def recent_news(self, limit: int = 50) -> list[dict[str, Any]]:
        async with self.session() as s:
            rows = (await s.execute(select(NewsRow).order_by(NewsRow.published_at.desc()).limit(limit))).scalars()
            return [
                NewsItem(r.id, r.title, r.summary, r.source, r.url, r.published_at, r.symbols or [], r.sentiment).to_dict()
                for r in rows
            ]
