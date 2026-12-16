"""Cüzdan yönetimi ve kalıcılık: motor durumlarını, emirleri, işlemleri ve özsermaye anlık görüntülerini
veritabanına yazar. Her strateji kendi bot cüzdanıyla işlem yapar (canlı PnL karşılaştırması için)."""
from __future__ import annotations

import logging
import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlalchemy import delete, select

from services.db.models import EquitySnapshot, Order, Trade, Wallet
from services.db.session import Database
from services.paper_trading.engine import PaperTradingEngine

log = logging.getLogger(__name__)
DEMO_ACCOUNT = "demo"


def bot_account_id(strategy: str) -> str:
    return f"bot-{strategy}"


@dataclass
class Account:
    id: str
    name: str
    kind: str  # user | bot
    strategy: str | None
    engine: PaperTradingEngine
    persisted_orders: int = 0
    persisted_trades: int = 0
    meta: dict[str, Any] = field(default_factory=dict)

    def info(self) -> dict[str, Any]:
        return {"id": self.id, "name": self.name, "kind": self.kind, "strategy": self.strategy}


class TradingService:
    def __init__(self, db: Database, initial_balance: float, commission_pct: float, slippage_pct: float):
        self.db = db
        self.initial_balance, self.commission_pct, self.slippage_pct = initial_balance, commission_pct, slippage_pct
        self.accounts: dict[str, Account] = {}

    def _new_engine(self, account_id: str, balance: float | None = None) -> PaperTradingEngine:
        return PaperTradingEngine(balance or self.initial_balance, self.commission_pct, self.slippage_pct, account_id)

    # ------------------------------------------------------------------ yükleme / oluşturma
    async def load(self, strategies: list[str]) -> None:
        async with self.db.session() as s:
            wallets = (await s.execute(select(Wallet))).scalars().all()
        for w in wallets:
            try:
                eng = PaperTradingEngine.from_state(w.state) if w.state else self._new_engine(w.id, w.initial_balance)
            except Exception as exc:  # noqa: BLE001
                log.warning("Cüzdan durumu okunamadı (%s): %s; sıfırdan başlatılıyor", w.id, exc)
                eng = self._new_engine(w.id, w.initial_balance)
            self.accounts[w.id] = Account(w.id, w.name, w.kind, w.strategy, eng,
                                          persisted_trades=len(eng.trade_history))
        if DEMO_ACCOUNT not in self.accounts:
            await self.create_account("Demo Kullanıcı", kind="user", account_id=DEMO_ACCOUNT)
        for strat in strategies:
            if bot_account_id(strat) not in self.accounts:
                await self.create_account(f"Bot: {strat}", kind="bot", strategy=strat, account_id=bot_account_id(strat))
        log.info("%d cüzdan yüklendi", len(self.accounts))

    async def create_account(self, name: str, kind: str = "user", strategy: str | None = None,
                             initial_balance: float | None = None, account_id: str | None = None) -> Account:
        if account_id is None:
            slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:24] or "user"
            account_id = f"{slug}-{uuid.uuid4().hex[:6]}"
        if account_id in self.accounts:
            raise ValueError(f"Hesap zaten var: {account_id}")
        balance = initial_balance or self.initial_balance
        acc = Account(account_id, name, kind, strategy, self._new_engine(account_id, balance))
        self.accounts[account_id] = acc
        async with self.db.session() as s:
            s.add(Wallet(id=account_id, name=name, kind=kind, strategy=strategy, initial_balance=balance,
                         state=acc.engine.to_state()))
            await s.commit()
        return acc

    def get(self, account_id: str) -> Account:
        try:
            return self.accounts[account_id]
        except KeyError as exc:
            raise KeyError(f"Hesap bulunamadı: {account_id}") from exc

    async def reset_account(self, account_id: str) -> Account:
        acc = self.get(account_id)
        acc.engine = self._new_engine(account_id, acc.engine.initial_balance)
        acc.persisted_orders = acc.persisted_trades = 0
        async with self.db.session() as s:
            for model in (Trade, Order, EquitySnapshot):
                await s.execute(delete(model).where(model.wallet_id == account_id))
            await s.commit()
        await self.flush(account_id)
        return acc

    async def void_open_positions(self, scope: str = "all") -> dict[str, int]:
        """Açılışta, bir önceki çalışmadan kalan bitmemiş işlemleri iptal eder (bkz. engine.void_open_positions).
        scope: all | bots | none"""
        voided: dict[str, int] = {}
        if scope == "none":
            return voided
        for acc in self.accounts.values():
            if scope == "bots" and acc.kind != "bot":
                continue
            res = acc.engine.void_open_positions()
            if not res["trades"] and not res["orders"]:
                continue
            async with self.db.session() as s:
                if res["trades"]:
                    await s.execute(delete(Trade).where(Trade.wallet_id == acc.id, Trade.id.in_(res["trades"])))
                if res["orders"]:
                    await s.execute(delete(Order).where(Order.wallet_id == acc.id, Order.id.in_(res["orders"])))
                await s.commit()
            acc.persisted_trades = len(acc.engine.trade_history)
            await self.flush(acc.id)  # iptal edilen limit emirler + yeni cüzdan durumu
            voided[acc.id] = len(res["trades"])
        if voided:
            log.info("Bitmemiş işlemler iptal edildi (hesap: silinen alım sayısı): %s", voided)
        return voided

    # ------------------------------------------------------------------ kalıcılık
    async def flush(self, account_id: str) -> list[dict[str, Any]]:
        """Motorda biriken yeni emir/işlemleri DB'ye yazar, cüzdan durumunu günceller. Yeni işlemleri döner."""
        acc = self.get(account_id)
        eng = acc.engine
        new_orders = eng.order_history[acc.persisted_orders:]
        new_trades = eng.trade_history[acc.persisted_trades:]
        acc.persisted_orders, acc.persisted_trades = len(eng.order_history), len(eng.trade_history)
        async with self.db.session() as s:
            for o in new_orders:
                await s.merge(Order(
                    id=o["id"], wallet_id=account_id, symbol=o["symbol"], side=o["side"], type=o["type"],
                    quantity=o["quantity"], price=o["price"], status=o["status"], fill_price=o["fill_price"],
                    fee=o["fee"], reason=o["reason"], created_at=datetime.fromisoformat(o["created_at"]),
                ))
            for t in new_trades:
                s.add(Trade(
                    id=t["id"], wallet_id=account_id, order_id=t["order_id"], symbol=t["symbol"], side=t["side"],
                    quantity=t["quantity"], price=t["price"], fee=t["fee"], realized_pnl=t["realized_pnl"],
                    reason=t["reason"], timestamp=datetime.fromisoformat(t["timestamp"]),
                ))
            wallet = await s.get(Wallet, account_id)
            if wallet is not None:
                wallet.state = eng.to_state()
            await s.commit()
        return [{**t, "account_id": account_id} for t in new_trades]

    async def on_price(self, symbol: str, price: float) -> list[dict[str, Any]]:
        trades: list[dict[str, Any]] = []
        for acc in self.accounts.values():
            if acc.engine.on_price(symbol, price):
                trades.extend(await self.flush(acc.id))
        return trades

    async def snapshot_equity(self, timestamp_ms: int) -> None:
        async with self.db.session() as s:
            for acc in self.accounts.values():
                eq = acc.engine.mark_equity(timestamp_ms)
                s.add(EquitySnapshot(wallet_id=acc.id, timestamp=timestamp_ms, equity=eq))
                wallet = await s.get(Wallet, acc.id)
                if wallet is not None:
                    wallet.state = acc.engine.to_state()
            await s.commit()

    async def equity_history(self, account_id: str, limit: int = 2000) -> list[dict[str, Any]]:
        async with self.db.session() as s:
            rows = (await s.execute(
                select(EquitySnapshot).where(EquitySnapshot.wallet_id == account_id)
                .order_by(EquitySnapshot.timestamp.desc()).limit(limit)
            )).scalars().all()
        return [{"timestamp": r.timestamp, "equity": r.equity} for r in reversed(rows)]

    async def trades(self, account_id: str, limit: int = 200) -> list[dict[str, Any]]:
        async with self.db.session() as s:
            rows = (await s.execute(
                select(Trade).where(Trade.wallet_id == account_id).order_by(Trade.timestamp.desc()).limit(limit)
            )).scalars().all()
        return [{
            "id": r.id, "order_id": r.order_id, "symbol": r.symbol, "side": r.side, "quantity": r.quantity,
            "price": r.price, "fee": r.fee, "realized_pnl": r.realized_pnl, "reason": r.reason,
            "timestamp": r.timestamp.isoformat() if r.timestamp else None,
        } for r in rows]
