"""Veritabanı şeması (SQLAlchemy 2.0). PostgreSQL/TimescaleDB ve SQLite ile çalışır."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import JSON, BigInteger, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Wallet(Base):
    """Sanal cüzdan. `state` alanı paper trading motorunun tam anlık görüntüsünü tutar."""
    __tablename__ = "wallets"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    name: Mapped[str] = mapped_column(String(128))
    kind: Mapped[str] = mapped_column(String(16))  # user | bot
    strategy: Mapped[str | None] = mapped_column(String(64), nullable=True)
    initial_balance: Mapped[float] = mapped_column(Float)
    state: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Order(Base):
    __tablename__ = "orders"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    wallet_id: Mapped[str] = mapped_column(ForeignKey("wallets.id"), index=True)
    symbol: Mapped[str] = mapped_column(String(32))
    side: Mapped[str] = mapped_column(String(8))
    type: Mapped[str] = mapped_column(String(16))
    quantity: Mapped[float] = mapped_column(Float)
    price: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(16))
    fill_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    fee: Mapped[float] = mapped_column(Float, default=0.0)
    reason: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Trade(Base):
    __tablename__ = "trades"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    wallet_id: Mapped[str] = mapped_column(ForeignKey("wallets.id"), index=True)
    order_id: Mapped[str] = mapped_column(String(64))
    symbol: Mapped[str] = mapped_column(String(32))
    side: Mapped[str] = mapped_column(String(8))
    quantity: Mapped[float] = mapped_column(Float)
    price: Mapped[float] = mapped_column(Float)
    fee: Mapped[float] = mapped_column(Float)
    realized_pnl: Mapped[float] = mapped_column(Float, default=0.0)
    reason: Mapped[str] = mapped_column(String(64), default="")
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class CandleRow(Base):
    """OHLCV mumları. PostgreSQL'de TimescaleDB varsa hypertable'a dönüştürülür."""
    __tablename__ = "candles"
    symbol: Mapped[str] = mapped_column(String(32), primary_key=True)
    interval: Mapped[str] = mapped_column(String(8), primary_key=True)
    open_time: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    open: Mapped[float] = mapped_column(Float)
    high: Mapped[float] = mapped_column(Float)
    low: Mapped[float] = mapped_column(Float)
    close: Mapped[float] = mapped_column(Float)
    volume: Mapped[float] = mapped_column(Float)


class NewsRow(Base):
    __tablename__ = "news"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    title: Mapped[str] = mapped_column(Text)
    summary: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(String(128), default="")
    url: Mapped[str] = mapped_column(Text, default="")
    published_at: Mapped[float] = mapped_column(Float, index=True)
    symbols: Mapped[list] = mapped_column(JSON, default=list)
    sentiment: Mapped[float | None] = mapped_column(Float, nullable=True)


class PredictionRow(Base):
    __tablename__ = "predictions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    symbol: Mapped[str] = mapped_column(String(32))
    interval: Mapped[str] = mapped_column(String(8))
    strategy: Mapped[str] = mapped_column(String(64))
    open_time: Mapped[int] = mapped_column(BigInteger)  # tahminin yapıldığı (kapanan) mumun zamanı
    close: Mapped[float] = mapped_column(Float)
    predicted_price: Mapped[float] = mapped_column(Float)
    predicted_return: Mapped[float] = mapped_column(Float)
    signal: Mapped[str] = mapped_column(String(8))
    confidence: Mapped[float] = mapped_column(Float)
    sentiment: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (Index("ix_pred_sym_strat_time", "symbol", "strategy", "open_time"),)


class EquitySnapshot(Base):
    __tablename__ = "equity_snapshots"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    wallet_id: Mapped[str] = mapped_column(ForeignKey("wallets.id"), index=True)
    timestamp: Mapped[int] = mapped_column(BigInteger)  # ms
    equity: Mapped[float] = mapped_column(Float)


# --------------------------------------------------------------------------- değişmez tahmin günlüğü
class ForecastJournalRow(Base):
    """Mühürlü canlı tahmin. (strateji, sembol, aralık, hedef mum) başına tek kayıt.
    `id` = payload'ın SHA-256 özeti; okumada yeniden doğrulanır. UPDATE/DELETE tetikleyiciyle engellidir."""
    __tablename__ = "forecast_journal"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    strategy: Mapped[str] = mapped_column(String(64))
    symbol: Mapped[str] = mapped_column(String(32))
    interval: Mapped[str] = mapped_column(String(8))
    target_open_time: Mapped[int] = mapped_column(BigInteger)  # tahmin edilen mumun açılışı (ms)
    recorded_at: Mapped[int] = mapped_column(BigInteger)  # gerçek kayıt zamanı (ms) — geriye tarih atılmaz
    mode: Mapped[str] = mapped_column(String(8))  # on_time | late
    payload: Mapped[str] = mapped_column(Text)

    __table_args__ = (
        UniqueConstraint("strategy", "symbol", "interval", "target_open_time", name="uq_journal_target"),
        Index("ix_journal_sym_target", "symbol", "interval", "target_open_time"),
    )


class JournalOutcomeRow(Base):
    """İlk gerçekleşme (hedef mumun kapanışı). Eklemeli; değiştirilemez."""
    __tablename__ = "journal_outcomes"
    forecast_id: Mapped[str] = mapped_column(ForeignKey("forecast_journal.id"), primary_key=True)
    actual_close: Mapped[float] = mapped_column(Float)
    settled_at: Mapped[int] = mapped_column(BigInteger)


class JournalRevisionRow(Base):
    """Kaynak sonradan farklı kapanış bildirirse uyarı. İlk sonuç korunur, kayıt toplu skordan çıkar."""
    __tablename__ = "journal_revisions"
    forecast_id: Mapped[str] = mapped_column(ForeignKey("forecast_journal.id"), primary_key=True)
    actual_close: Mapped[float] = mapped_column(Float, primary_key=True)
    observed_at: Mapped[int] = mapped_column(BigInteger)


APPEND_ONLY_TABLES = ("forecast_journal", "journal_outcomes", "journal_revisions")
