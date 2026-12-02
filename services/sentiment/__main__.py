"""Bağımsız duygu analizi servisi (dağıtık mod): `python -m services.sentiment`"""
import asyncio
from functools import partial

from services.core.bus import create_bus
from services.core.config import get_settings
from services.core.logging import setup_logging
from services.sentiment.analyzer import create_analyzer
from services.sentiment.worker import SentimentWorker


async def main() -> None:
    s = get_settings()
    setup_logging(s.log_level)
    bus = await create_bus(s.redis_url)
    await SentimentWorker(bus, partial(create_analyzer, s.sentiment_backend, s.sentiment_model)).run()


if __name__ == "__main__":
    asyncio.run(main())
