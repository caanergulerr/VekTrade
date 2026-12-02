"""Duygu skorlama worker'ı: `news.raw` -> RoBERTa -> `news.scored`."""
from __future__ import annotations

import asyncio
import logging

from services.core.bus import EventBus
from services.core.schemas import TOPIC_NEWS_RAW, TOPIC_NEWS_SCORED, NewsItem
from services.sentiment.analyzer import SentimentAnalyzer

log = logging.getLogger(__name__)


class SentimentWorker:
    def __init__(self, bus: EventBus, analyzer_factory, batch_size: int = 16):
        self.bus = bus
        self._factory = analyzer_factory
        self.analyzer: SentimentAnalyzer | None = None
        self.batch_size = batch_size

    async def run(self) -> None:
        sub = self.bus.subscribe(TOPIC_NEWS_RAW)
        # Model yükleme yavaş olabilir: event loop'u bloklamamak için thread'de
        self.analyzer = await asyncio.to_thread(self._factory)
        while True:
            batch = [NewsItem.from_dict(await sub.__anext__())]
            while len(batch) < self.batch_size:
                try:
                    batch.append(NewsItem.from_dict(await asyncio.wait_for(sub.__anext__(), timeout=0.2)))
                except asyncio.TimeoutError:
                    break
            texts = [f"{n.title}. {n.summary}"[:600] for n in batch]
            try:
                scores = await asyncio.to_thread(self.analyzer.score_batch, texts)
            except Exception as exc:  # noqa: BLE001
                log.warning("Duygu skorlama hatası: %s", exc)
                continue
            for item, score in zip(batch, scores):
                item.sentiment = score
                await self.bus.publish(TOPIC_NEWS_SCORED, item.to_dict())
