"""RSS tabanlı kripto haber toplayıcı. Yeni başlıkları `news.raw` topic'ine yayınlar.

Not: X (Twitter) API'si ücretli olduğundan varsayılan kaynak RSS'tir; `NewsCollector`
yeni kaynak eklemeye açıktır (`fetch_feed` ile aynı NewsItem çıktısını üreten herhangi bir fonksiyon).
"""
from __future__ import annotations

import asyncio
import calendar
import hashlib
import html
import logging
import re
import time
from collections import OrderedDict

import feedparser
import httpx

from services.core.bus import EventBus
from services.core.schemas import TOPIC_NEWS_RAW, NewsItem

log = logging.getLogger(__name__)

SYMBOL_KEYWORDS: dict[str, list[str]] = {
    "BTCUSDT": ["bitcoin", "btc"],
    "ETHUSDT": ["ethereum", "eth", "ether"],
    "SOLUSDT": ["solana", "sol"],
    "BNBUSDT": ["bnb", "binance coin"],
}
_TAG_RE = re.compile(r"<[^>]+>")


def tag_symbols(text: str, symbols: list[str]) -> list[str]:
    low = text.lower()
    found = []
    for sym in symbols:
        words = SYMBOL_KEYWORDS.get(sym, [sym.removesuffix("USDT").lower()])
        if any(re.search(rf"\b{re.escape(w)}\b", low) for w in words):
            found.append(sym)
    return found


def clean_text(s: str) -> str:
    return " ".join(html.unescape(_TAG_RE.sub(" ", s or "")).split())


def parse_feed(content: str | bytes, source_url: str, symbols: list[str]) -> list[NewsItem]:
    feed = feedparser.parse(content)
    source = feed.feed.get("title", source_url) if hasattr(feed, "feed") else source_url
    items = []
    for e in feed.entries:
        title = clean_text(e.get("title", ""))
        if not title:
            continue
        summary = clean_text(e.get("summary", ""))[:500]
        link = e.get("link", "")
        parsed = e.get("published_parsed") or e.get("updated_parsed")
        published = float(calendar.timegm(parsed)) if parsed else time.time()
        uid = hashlib.sha1((e.get("id") or link or title).encode()).hexdigest()[:24]
        items.append(NewsItem(uid, title, summary, source, link, published, tag_symbols(f"{title} {summary}", symbols)))
    return items


class NewsCollector:
    def __init__(self, feeds: list[str], symbols: list[str], bus: EventBus, poll_seconds: int = 120,
                 max_age_hours: float = 48):
        self.feeds, self.symbols, self.bus = feeds, symbols, bus
        self.poll_seconds, self.max_age = poll_seconds, max_age_hours * 3600
        self._seen: OrderedDict[str, None] = OrderedDict()

    async def poll_once(self, client: httpx.AsyncClient) -> int:
        published = 0
        results = await asyncio.gather(*(client.get(u) for u in self.feeds), return_exceptions=True)
        fresh: list[NewsItem] = []
        for url, res in zip(self.feeds, results):
            if isinstance(res, Exception) or res.status_code != 200:
                log.debug("Haber kaynağı okunamadı: %s (%s)", url, res if isinstance(res, Exception) else res.status_code)
                continue
            fresh.extend(parse_feed(res.content, url, self.symbols))
        cutoff = time.time() - self.max_age
        for item in sorted(fresh, key=lambda i: i.published_at):
            if item.id in self._seen or item.published_at < cutoff:
                continue
            self._seen[item.id] = None
            if len(self._seen) > 5000:
                self._seen.popitem(last=False)
            await self.bus.publish(TOPIC_NEWS_RAW, item.to_dict())
            published += 1
        return published

    async def run(self) -> None:
        headers = {"User-Agent": "Mozilla/5.0 (compatible; VekTradeNewsBot/0.2)"}
        async with httpx.AsyncClient(timeout=15, headers=headers, follow_redirects=True) as client:
            while True:
                try:
                    n = await self.poll_once(client)
                    if n:
                        log.info("%d yeni haber yayınlandı", n)
                except asyncio.CancelledError:
                    raise
                except Exception as exc:  # noqa: BLE001
                    log.warning("Haber toplama hatası: %s", exc)
                await asyncio.sleep(self.poll_seconds)
