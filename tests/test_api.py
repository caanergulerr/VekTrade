"""Uçtan uca API testi: simüle piyasa + SQLite, ağ erişimi gerektirmez."""
import asyncio

import pytest
from fastapi.testclient import TestClient

from services.api_gateway.main import create_app
from services.core.config import Settings
from services.core.schemas import Candle, NewsItem


@pytest.fixture()
def client(tmp_path):
    settings = Settings(
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'test.db'}",
        market_source="simulated", symbols=["BTCUSDT", "ETHUSDT"], interval="1m", history_limit=200,
        strategies=["rsi_ema"], auto_train=False, run_ingestion=False, run_news=False, run_sentiment=False,
        checkpoint_dir=str(tmp_path / "ckpt"),
    )
    with TestClient(create_app(settings)) as c:
        yield c


def test_health_and_market(client):
    assert client.get("/health").json()["symbols_with_data"] == ["BTCUSDT", "ETHUSDT"]
    candles = client.get("/api/market/candles", params={"symbol": "btcusdt", "limit": 50}).json()
    assert len(candles) == 50
    assert client.get("/api/market/candles", params={"symbol": "DOGEUSDT"}).status_code == 404


def test_manual_trading_flow(client):
    accs = {a["id"]: a for a in client.get("/api/accounts").json()}
    assert {"demo", "bot-rsi_ema"} <= set(accs)

    r = client.post("/api/accounts/demo/orders", json={"symbol": "BTCUSDT", "side": "BUY", "quantity": 0.01,
                                                       "stop_loss": 1000, "take_profit": 1_000_000})
    assert r.status_code == 201, r.text
    acc = client.get("/api/accounts/demo").json()
    assert acc["holdings"]["BTCUSDT"] == pytest.approx(0.01)
    assert acc["positions"][0]["stop_loss"] == 1000

    assert client.post("/api/accounts/demo/orders", json={"symbol": "BTCUSDT", "side": "SELL", "quantity": 5}
                       ).status_code == 400
    assert client.post("/api/accounts/bot-rsi_ema/orders", json={"symbol": "BTCUSDT", "side": "BUY",
                                                                  "quantity": 0.01}).status_code == 403

    lim = client.post("/api/accounts/demo/orders", json={"symbol": "ETHUSDT", "side": "BUY", "type": "LIMIT",
                                                         "quantity": 1, "price": 10}).json()
    assert client.delete(f"/api/accounts/demo/orders/{lim['id']}").json()["status"] == "CANCELED"

    trades = client.get("/api/accounts/demo/trades").json()
    assert len(trades) == 1 and trades[0]["side"] == "BUY"

    new = client.post("/api/accounts", json={"name": "Ayşe"}).json()
    assert new["total_equity_usdt"] == 10_000
    assert client.post("/api/accounts/demo/reset").json()["trades_count"] == 0


def test_live_candle_drives_strategy_and_bot(client):
    core = client.app.state.core
    last = core.market.candles("BTCUSDT")[-1]
    nxt = Candle("BTCUSDT", "1m", last.open_time + 60_000, last.close, last.close * 1.01, last.close,
                 last.close * 1.005, 10, closed=True)
    client.portal.call(core.on_kline, nxt)
    strategies = client.get("/api/strategies").json()
    assert strategies[0]["latest"]["BTCUSDT"]["open_time"] == nxt.open_time
    preds = client.get("/api/predictions", params={"symbol": "BTCUSDT"}).json()
    assert preds and preds[-1]["strategy"] == "rsi_ema"
    assert client.get("/api/accounts/bot-rsi_ema/equity").json()  # özsermaye anlık görüntüsü alındı


def test_news_updates_sentiment(client):
    core = client.app.state.core
    import time

    item = NewsItem("n1", "Bitcoin surges", "", "src", "", time.time(), ["BTCUSDT"], 0.8)
    client.portal.call(core.bus.publish, "news.scored", item.to_dict())
    for _ in range(50):
        if client.get("/api/news").json():
            break
        client.portal.call(asyncio.sleep, 0.05)
    assert client.get("/api/news").json()[0]["id"] == "n1"
    assert client.get("/api/sentiment").json()["index"]["BTCUSDT"] == pytest.approx(0.8)


def test_websocket_hello(client):
    with client.websocket_connect("/ws") as ws:
        msg = ws.receive_json()
        assert msg["type"] == "hello" and msg["data"]["symbols"] == ["BTCUSDT", "ETHUSDT"]


def test_restart_voids_unfinished_trades(tmp_path):
    settings = Settings(
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'restart.db'}",
        market_source="simulated", symbols=["BTCUSDT"], interval="1m", history_limit=100,
        strategies=["rsi_ema"], auto_train=False, run_ingestion=False, run_news=False, run_sentiment=False,
        checkpoint_dir=str(tmp_path / "ckpt"),
    )
    with TestClient(create_app(settings)) as c:
        assert c.post("/api/accounts/demo/orders", json={"symbol": "BTCUSDT", "side": "BUY", "quantity": 0.01}
                      ).status_code == 201
        assert len(c.get("/api/accounts/demo/trades").json()) == 1
    with TestClient(create_app(settings)) as c:  # terminal kapatılıp yeniden açıldı
        acc = c.get("/api/accounts/demo").json()
        assert acc["positions"] == [] and acc["total_equity_usdt"] == pytest.approx(10_000)
        assert c.get("/api/accounts/demo/trades").json() == []
