"""Event Bus soyutlaması.

- `InMemoryBus`: tek process modunda asyncio kuyrukları ile fan-out.
- `RedisStreamBus`: dağıtık modda Redis Streams (XADD / XREAD) üzerinden servisler arası iletişim.
"""
from __future__ import annotations

import asyncio
import json
import logging
from abc import ABC, abstractmethod
from collections import defaultdict
from typing import Any

log = logging.getLogger(__name__)


class Subscription(ABC):
    def __aiter__(self) -> "Subscription":
        return self

    @abstractmethod
    async def __anext__(self) -> dict[str, Any]: ...

    def close(self) -> None:  # pragma: no cover - varsayılan no-op
        pass


class EventBus(ABC):
    async def start(self) -> None:
        pass

    async def stop(self) -> None:
        pass

    @abstractmethod
    async def publish(self, topic: str, payload: dict[str, Any]) -> None: ...

    @abstractmethod
    def subscribe(self, topic: str) -> Subscription:
        """Abonelik çağrı anında kaydolur; sonraki tüm mesajlar teslim edilir."""


# --------------------------------------------------------------------------- bellek içi
class _MemorySubscription(Subscription):
    def __init__(self, bus: "InMemoryBus", topic: str, maxsize: int):
        self._bus, self._topic = bus, topic
        self.queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=maxsize)

    async def __anext__(self) -> dict[str, Any]:
        return await self.queue.get()

    def close(self) -> None:
        self._bus._subs[self._topic].discard(self)


class InMemoryBus(EventBus):
    def __init__(self, maxsize: int = 5000):
        self._subs: dict[str, set[_MemorySubscription]] = defaultdict(set)
        self._maxsize = maxsize

    async def publish(self, topic: str, payload: dict[str, Any]) -> None:
        for sub in list(self._subs[topic]):
            if sub.queue.full():  # yavaş tüketici: en eski mesajı at
                sub.queue.get_nowait()
            sub.queue.put_nowait(payload)

    def subscribe(self, topic: str) -> Subscription:
        sub = _MemorySubscription(self, topic, self._maxsize)
        self._subs[topic].add(sub)
        return sub


# --------------------------------------------------------------------------- redis streams
class _RedisSubscription(Subscription):
    def __init__(self, bus: "RedisStreamBus", topic: str):
        self._bus = bus
        self._key = bus.key(topic)
        self._last_id: str | None = None  # ilk okumada mevcut son id'ye sabitlenir
        self._buffer: list[dict[str, Any]] = []

    async def _init_last_id(self) -> None:
        latest = await self._bus.redis.xrevrange(self._key, count=1)
        self._last_id = latest[0][0] if latest else "0-0"

    async def __anext__(self) -> dict[str, Any]:
        if self._last_id is None:
            await self._init_last_id()
        while not self._buffer:
            resp = await self._bus.redis.xread({self._key: self._last_id}, block=5000, count=100)
            for _stream, messages in resp or []:
                for msg_id, fields in messages:
                    self._last_id = msg_id
                    self._buffer.append(json.loads(fields["data"]))
        return self._buffer.pop(0)


class RedisStreamBus(EventBus):
    def __init__(self, url: str, prefix: str = "vek", maxlen: int = 10_000):
        import redis.asyncio as redis_async

        self.redis = redis_async.from_url(url, decode_responses=True)
        self.prefix, self.maxlen = prefix, maxlen

    def key(self, topic: str) -> str:
        return f"{self.prefix}:{topic}"

    async def start(self) -> None:
        await self.redis.ping()

    async def stop(self) -> None:
        await self.redis.aclose()

    async def publish(self, topic: str, payload: dict[str, Any]) -> None:
        await self.redis.xadd(
            self.key(topic), {"data": json.dumps(payload, default=str)},
            maxlen=self.maxlen, approximate=True,
        )

    def subscribe(self, topic: str) -> Subscription:
        sub = _RedisSubscription(self, topic)
        return sub


async def create_bus(redis_url: str | None) -> EventBus:
    """Redis URL verilmişse ve erişilebiliyorsa Redis Streams, değilse bellek içi bus döner."""
    if redis_url:
        bus = RedisStreamBus(redis_url)
        try:
            await asyncio.wait_for(bus.start(), timeout=3)
            log.info("Event bus: Redis Streams (%s)", redis_url)
            return bus
        except Exception as exc:  # noqa: BLE001
            log.warning("Redis'e bağlanılamadı (%s); bellek içi bus kullanılacak.", exc)
    log.info("Event bus: bellek içi")
    return InMemoryBus()
