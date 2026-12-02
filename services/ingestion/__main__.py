"""Bağımsız ingestion servisi (dağıtık mod): `python -m services.ingestion`

Fiyat (Binance WS veya simülatör) ve haber akışlarını Redis Streams'e yazar.
"""
import asyncio
import logging

from services.core.bus import create_bus
from services.core.config import get_settings
from services.core.logging import setup_logging
from services.ingestion.binance import BinanceKlineStream
from services.ingestion.news import NewsCollector
from services.ingestion.simulated import SimulatedKlineStream

log = logging.getLogger("ingestion")


async def main() -> None:
    s = get_settings()
    setup_logging(s.log_level)
    bus = await create_bus(s.redis_url)
    tasks = []
    if s.run_ingestion:
        stream = (SimulatedKlineStream(s.symbols, s.interval, bus) if s.market_source == "simulated"
                  else BinanceKlineStream(s.binance_ws_url, s.symbols, s.interval, bus))
        tasks.append(asyncio.create_task(stream.run()))
    if s.run_news:
        tasks.append(asyncio.create_task(NewsCollector(s.news_feeds, s.symbols, bus, s.news_poll_seconds).run()))
    log.info("Ingestion servisi çalışıyor (%d görev)", len(tasks))
    await asyncio.gather(*tasks)


if __name__ == "__main__":
    asyncio.run(main())
