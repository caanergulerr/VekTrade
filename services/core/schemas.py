"""Servisler arası taşınan ortak veri yapıları ve event bus topic adları."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

# Event bus topic'leri
TOPIC_KLINE = "market.kline"
TOPIC_NEWS_RAW = "news.raw"
TOPIC_NEWS_SCORED = "news.scored"


@dataclass
class Candle:
    symbol: str
    interval: str
    open_time: int  # ms
    open: float
    high: float
    low: float
    close: float
    volume: float
    closed: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Candle":
        return cls(
            symbol=d["symbol"], interval=d["interval"], open_time=int(d["open_time"]),
            open=float(d["open"]), high=float(d["high"]), low=float(d["low"]),
            close=float(d["close"]), volume=float(d["volume"]), closed=bool(d.get("closed", True)),
        )


@dataclass
class NewsItem:
    id: str
    title: str
    summary: str
    source: str
    url: str
    published_at: float  # unix saniye
    symbols: list[str] = field(default_factory=list)
    sentiment: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "NewsItem":
        return cls(
            id=d["id"], title=d["title"], summary=d.get("summary", ""), source=d.get("source", ""),
            url=d.get("url", ""), published_at=float(d["published_at"]),
            symbols=list(d.get("symbols") or []),
            sentiment=None if d.get("sentiment") is None else float(d["sentiment"]),
        )
