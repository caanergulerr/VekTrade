"""VekTrade API Gateway.

Çalıştırma:  uvicorn services.api_gateway.main:app --reload
"""
from __future__ import annotations

import json
import time
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from services.api_gateway.ws import WebSocketHub
from services.core.bus import create_bus
from services.core.config import Settings, get_settings
from services.core.logging import setup_logging
from services.core.utils import json_safe
from services.db.models import PredictionRow
from services.db.session import Database
from services.orchestrator.core import TradingCore

log = logging.getLogger(__name__)


# --------------------------------------------------------------------------- şemalar
class OrderRequest(BaseModel):
    symbol: str
    side: Literal["BUY", "SELL"]
    type: Literal["MARKET", "LIMIT"] = "MARKET"
    quantity: float = Field(gt=0)
    price: float | None = Field(default=None, gt=0)
    stop_loss: float | None = Field(default=None, gt=0)
    take_profit: float | None = Field(default=None, gt=0)


class ProtectionRequest(BaseModel):
    symbol: str
    stop_loss: float | None = Field(default=None, gt=0)
    take_profit: float | None = Field(default=None, gt=0)


class AccountRequest(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    initial_balance: float | None = Field(default=None, gt=0, le=10_000_000)


# --------------------------------------------------------------------------- uygulama
def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    setup_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        db = Database(settings.database_url)
        await db.init()
        bus = await create_bus(settings.redis_url)
        hub = WebSocketHub()
        core = TradingCore(settings, bus, db, hub.broadcast)
        app.state.db, app.state.bus, app.state.hub, app.state.core = db, bus, hub, core
        await core.start()
        try:
            yield
        finally:
            await core.stop()
            await bus.stop()
            await db.close()

    app = FastAPI(
        title="VekTrade API Gateway",
        description="Modüler Finansal Veri Analiz ve Canlı Borsa Simülasyon API'si",
        version="0.2.0",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def core_of(request: Request) -> TradingCore:
        return request.app.state.core

    def check_symbol(core: TradingCore, symbol: str) -> str:
        symbol = symbol.upper()
        if symbol not in core.s.symbols:
            raise HTTPException(404, f"Bilinmeyen sembol: {symbol}")
        return symbol

    def user_account(core: TradingCore, account_id: str):
        try:
            acc = core.trading.get(account_id)
        except KeyError as exc:
            raise HTTPException(404, str(exc)) from exc
        return acc

    # ------------------------------------------------------------------ genel
    @app.get("/health")
    async def health_check(request: Request):
        core = core_of(request)
        return {"status": "ok", "service": "VekTrade API Gateway",
                "uptime_s": round(time.time() - core.started_at),
                "symbols_with_data": [s for s in core.s.symbols if core.market.last_price(s) is not None]}

    @app.get("/api/config")
    async def config(request: Request):
        s = core_of(request).s
        return {"symbols": s.symbols, "interval": s.interval, "strategies": s.strategies,
                "market_source": s.market_source, "initial_balance": s.initial_balance,
                "commission_pct": s.commission_pct, "slippage_pct": s.slippage_pct,
                "risk": {"position_fraction": s.position_fraction, "stop_loss_pct": s.stop_loss_pct,
                         "take_profit_pct": s.take_profit_pct, "max_drawdown_pct": s.max_drawdown_pct}}

    # ------------------------------------------------------------------ piyasa
    @app.get("/api/market/candles")
    async def candles(request: Request, symbol: str, limit: int = Query(300, ge=1, le=2000)):
        core = core_of(request)
        symbol = check_symbol(core, symbol)
        return [c.to_dict() for c in core.market.candles(symbol, limit, include_live=True)]

    @app.get("/api/market/prices")
    async def prices(request: Request):
        return core_of(request).market.prices()

    # ------------------------------------------------------------------ duygu & haber
    @app.get("/api/sentiment")
    async def sentiment(request: Request):
        core = core_of(request)
        return {"index": core.sentiment.snapshot(core.s.symbols), "news_count": len(core.sentiment.items)}

    @app.get("/api/news")
    async def news(request: Request, limit: int = Query(30, ge=1, le=200), symbol: str | None = None):
        items = list(core_of(request).recent_news)
        if symbol:
            items = [n for n in items if symbol.upper() in n.get("symbols", []) or not n.get("symbols")]
        return items[:limit]

    # ------------------------------------------------------------------ stratejiler & tahminler
    @app.get("/api/strategies")
    async def strategies(request: Request):
        return core_of(request).strategy_overview()

    @app.get("/api/predictions")
    async def predictions(request: Request, symbol: str, strategy: str | None = None,
                          limit: int = Query(300, ge=1, le=5000)):
        core = core_of(request)
        symbol = check_symbol(core, symbol)
        q = select(PredictionRow).where(PredictionRow.symbol == symbol, PredictionRow.interval == core.s.interval)
        if strategy:
            q = q.where(PredictionRow.strategy == strategy)
        q = q.order_by(PredictionRow.id.desc()).limit(limit)
        async with core.db.session() as s:
            rows = (await s.execute(q)).scalars().all()
        step = core.s.interval_seconds * 1000
        return [{"strategy": r.strategy, "symbol": r.symbol, "open_time": r.open_time,
                 "target_time": r.open_time + step, "close": r.close, "predicted_price": r.predicted_price,
                 "predicted_return": r.predicted_return, "signal": r.signal, "confidence": r.confidence,
                 "sentiment": r.sentiment} for r in reversed(rows)]

    # ------------------------------------------------------------------ değişmez tahmin günlüğü (salt okunur)
    async def _journal(request: Request, strategy: str | None, symbol: str | None, limit: int):
        core = core_of(request)
        if core.journal is None:
            raise HTTPException(404, "Tahmin günlüğü kapalı (VEK_JOURNAL_ENABLED=false)")
        return await core.journal.read(strategy=strategy, symbol=check_symbol(core, symbol) if symbol else None,
                                       interval=core.s.interval, limit=limit)

    @app.get("/api/journal")
    async def journal(request: Request, strategy: str | None = None, symbol: str | None = None,
                      limit: int = Query(90, ge=1, le=2000)):
        return json_safe(await _journal(request, strategy, symbol, limit))

    @app.get("/api/journal.csv")
    async def journal_csv(request: Request, strategy: str | None = None, symbol: str | None = None,
                          limit: int = Query(2000, ge=1, le=100000)):
        import csv
        import io

        data = await _journal(request, strategy, symbol, limit)
        cols = ["id", "strategy", "symbol", "interval", "mode", "recorded_at_ms", "data_cutoff_ms",
                "target_open_time", "target_close_time", "reference_close", "point", "lower", "upper",
                "probability_up", "baseline_probability", "signal", "actual_close", "settled_at_ms",
                "has_revision", "model_sha256", "code_sha256", "data_sha256"]
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(data["items"])
        return Response(buf.getvalue(), media_type="text/csv",
                        headers={"Content-Disposition": "attachment; filename=vektrade_journal.csv"})

    @app.get("/api/reports/protocol")
    async def protocol_report():
        path = Path("reports/latest_protocol.json")
        if not path.exists():
            raise HTTPException(404, "Henüz protokollü eğitim raporu yok (python -m services.forecasting.train)")
        return json_safe(json.loads(path.read_text(encoding="utf-8")))

    @app.get("/api/reports/latest")
    async def latest_report():
        path = Path("reports/latest.json")
        if not path.exists():
            raise HTTPException(404, "Henüz offline karşılaştırma raporu yok (python -m services.forecasting.train)")
        return json_safe(json.loads(path.read_text()))

    # ------------------------------------------------------------------ hesaplar & emirler
    @app.get("/api/accounts")
    async def accounts(request: Request):
        return core_of(request).portfolios()

    @app.post("/api/accounts", status_code=201)
    async def create_account(request: Request, body: AccountRequest):
        core = core_of(request)
        acc = await core.trading.create_account(body.name, initial_balance=body.initial_balance)
        return next(p for p in core.portfolios() if p["id"] == acc.id)

    @app.get("/api/accounts/{account_id}")
    async def account(request: Request, account_id: str):
        core = core_of(request)
        user_account(core, account_id)
        return next(p for p in core.portfolios() if p["id"] == account_id)

    @app.post("/api/accounts/{account_id}/orders", status_code=201)
    async def place_order(request: Request, account_id: str, body: OrderRequest):
        core = core_of(request)
        acc = user_account(core, account_id)
        if acc.kind == "bot":
            raise HTTPException(403, "Bot hesaplarına manuel emir gönderilemez")
        symbol = check_symbol(core, body.symbol)
        price = core.market.last_price(symbol)
        if price is None:
            raise HTTPException(409, f"{symbol} için henüz fiyat yok")
        eng = acc.engine
        try:
            if body.type == "MARKET":
                result = eng.execute_market_order(symbol, body.side, body.quantity, price)
                if body.side == "BUY" and (body.stop_loss or body.take_profit):
                    eng.set_protection(symbol, body.stop_loss, body.take_profit)
            else:
                if body.price is None:
                    raise ValueError("Limit emir için fiyat gerekli")
                result = eng.place_limit_order(symbol, body.side, body.quantity, body.price)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        trades = await core.trading.flush(account_id)
        for t in trades:
            await core.broadcast({"type": "trade", "data": t})
        await core.broadcast({"type": "portfolios", "data": core.portfolios()})
        return json_safe(result)

    @app.delete("/api/accounts/{account_id}/orders/{order_id}")
    async def cancel_order(request: Request, account_id: str, order_id: str):
        core = core_of(request)
        acc = user_account(core, account_id)
        try:
            result = acc.engine.cancel_order(order_id)
        except KeyError as exc:
            raise HTTPException(404, str(exc)) from exc
        await core.trading.flush(account_id)
        return result

    @app.post("/api/accounts/{account_id}/protection")
    async def protection(request: Request, account_id: str, body: ProtectionRequest):
        core = core_of(request)
        acc = user_account(core, account_id)
        if acc.kind == "bot":
            raise HTTPException(403, "Bot hesaplarının risk ayarları otomatik yönetilir")
        try:
            result = acc.engine.set_protection(check_symbol(core, body.symbol), body.stop_loss, body.take_profit)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        await core.trading.flush(account_id)
        return result

    @app.post("/api/accounts/{account_id}/reset")
    async def reset(request: Request, account_id: str):
        core = core_of(request)
        user_account(core, account_id)
        await core.trading.reset_account(account_id)
        return next(p for p in core.portfolios() if p["id"] == account_id)

    @app.get("/api/accounts/{account_id}/trades")
    async def trades(request: Request, account_id: str, limit: int = Query(100, ge=1, le=1000)):
        core = core_of(request)
        user_account(core, account_id)
        return await core.trading.trades(account_id, limit)

    @app.get("/api/accounts/{account_id}/equity")
    async def equity(request: Request, account_id: str, limit: int = Query(2000, ge=1, le=20000)):
        core = core_of(request)
        user_account(core, account_id)
        return await core.trading.equity_history(account_id, limit)

    # ------------------------------------------------------------------ websocket
    @app.websocket("/ws")
    async def ws_endpoint(websocket: WebSocket):
        hub: WebSocketHub = websocket.app.state.hub
        core: TradingCore = websocket.app.state.core
        await hub.connect(websocket)
        try:
            await websocket.send_json(json_safe({"type": "hello", "data": {
                "symbols": core.s.symbols, "interval": core.s.interval,
                "sentiment": core.sentiment.snapshot(core.s.symbols)}}))
            while True:
                await websocket.receive_text()  # ping / istemci mesajları
        except WebSocketDisconnect:
            pass
        finally:
            await hub.disconnect(websocket)

    return app


app = create_app()
