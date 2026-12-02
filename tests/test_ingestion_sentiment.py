import asyncio
import time

import pytest

from services.core.bus import InMemoryBus
from services.core.schemas import NewsItem
from services.ingestion.binance import parse_ws_kline
from services.ingestion.news import parse_feed, tag_symbols
from services.orchestrator.market_state import MarketState
from services.sentiment.analyzer import LexiconSentiment
from services.sentiment.index import SentimentIndex

RSS = """<?xml version="1.0"?><rss version="2.0"><channel><title>Test Feed</title>
<item><title>Bitcoin surges to record high as ETF inflows jump</title><link>https://x/1</link>
<description>&lt;p&gt;BTC rally&lt;/p&gt;</description><pubDate>Mon, 01 Dec 2025 10:00:00 GMT</pubDate></item>
<item><title>Solana network hack sparks selloff</title><link>https://x/2</link></item>
</channel></rss>"""


def test_parse_feed_and_tagging():
    items = parse_feed(RSS, "u", ["BTCUSDT", "ETHUSDT", "SOLUSDT"])
    assert [i.symbols for i in items] == [["BTCUSDT"], ["SOLUSDT"]]
    assert items[0].summary == "BTC rally" and items[0].source == "Test Feed"
    assert tag_symbols("Solution for ether holders", ["SOLUSDT", "ETHUSDT"]) == ["ETHUSDT"]


def test_lexicon():
    a = LexiconSentiment()
    pos, neg, neu = a.score_batch(["Bitcoin surges to record high", "Exchange hacked, prices crash", "Meeting today"])
    assert pos > 0 > neg and neu == 0


def test_sentiment_index_decay_and_symbol_weight():
    idx = SentimentIndex(half_life_minutes=60)
    now = time.time()
    idx.add(NewsItem("a", "t", "", "", "", now, ["BTCUSDT"], 1.0))
    idx.add(NewsItem("b", "t", "", "", "", now - 3600 * 10, ["BTCUSDT"], -1.0))  # çok eski
    idx.add(NewsItem("c", "t", "", "", "", now, ["ETHUSDT"], -1.0))
    assert idx.value("BTCUSDT", now) > 0.99
    assert idx.value("ETHUSDT", now) == -1.0
    assert idx.value("SOLUSDT", now) == 0.0


def test_parse_ws_kline():
    c = parse_ws_kline({"s": "BTCUSDT", "i": "1m", "t": 1, "o": "1", "h": "2", "l": "0.5", "c": "1.5", "v": "3",
                        "x": True})
    assert c.close == 1.5 and c.closed


def test_market_state_update():
    from services.core.schemas import Candle

    m = MarketState()
    assert m.update(Candle("X", "1m", 0, 1, 1, 1, 1, 1, closed=True))
    assert not m.update(Candle("X", "1m", 60_000, 1, 2, 1, 2, 1, closed=False))
    assert m.last_price("X") == 2
    assert not m.update(Candle("X", "1m", 0, 1, 1, 1, 1.1, 1, closed=True))  # tekrar
    assert m.update(Candle("X", "1m", 60_000, 1, 2, 1, 1.9, 1, closed=True))
    assert m.last_price("X") == 1.9 and len(m.candles("X")) == 2


def test_memory_bus_fanout():
    async def run():
        bus = InMemoryBus()
        s1, s2 = bus.subscribe("t"), bus.subscribe("t")
        await bus.publish("t", {"a": 1})
        return await asyncio.wait_for(s1.__anext__(), 1), await asyncio.wait_for(s2.__anext__(), 1)

    assert asyncio.run(run()) == ({"a": 1}, {"a": 1})
