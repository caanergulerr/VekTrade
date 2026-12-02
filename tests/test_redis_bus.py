"""RedisStreamBus'ın XADD/XREAD semantiği (fakeredis ile, gerçek Redis gerektirmez)."""
import asyncio

import pytest

fakeredis = pytest.importorskip("fakeredis")

from services.core.bus import RedisStreamBus  # noqa: E402


def make_bus():
    bus = RedisStreamBus.__new__(RedisStreamBus)
    bus.redis = fakeredis.FakeAsyncRedis(decode_responses=True)
    bus.prefix, bus.maxlen = "vek", 100
    return bus


def test_redis_bus_delivers_only_new_messages_in_order():
    async def run():
        bus = make_bus()
        await bus.publish("t", {"n": 0})  # abonelikten önce: teslim edilmemeli
        sub = bus.subscribe("t")
        await sub._init_last_id()
        for i in range(1, 4):
            await bus.publish("t", {"n": i})
        return [(await asyncio.wait_for(sub.__anext__(), 2))["n"] for _ in range(3)]

    assert asyncio.run(run()) == [1, 2, 3]
