from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any

from services.paper_trading.metrics import performance_metrics

EPS = 1e-9
SIDES = ("BUY", "SELL")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _now_ms() -> int:
    return int(datetime.now(timezone.utc).timestamp() * 1000)


def _new_id() -> str:
    return uuid.uuid4().hex[:16]


@dataclass
class Position:
    symbol: str
    quantity: float = 0.0
    avg_price: float = 0.0  # alış komisyonu dahil maliyet
    realized_pnl: float = 0.0
    stop_loss: float | None = None
    take_profit: float | None = None


@dataclass
class Order:
    id: str
    symbol: str
    side: str
    type: str  # MARKET | LIMIT
    quantity: float
    price: float | None
    status: str  # NEW | FILLED | CANCELED | REJECTED
    created_at: str
    reason: str = "manual"
    reserved: float = 0.0  # BUY limit için ayrılan USDT, SELL limit için ayrılan miktar
    fill_price: float | None = None
    fee: float = 0.0
    updated_at: str | None = None


class PaperTradingEngine:
    """
    Sanal Alım-Satım (Paper Trading) ve Emir Eşleme Motoru.
    Gerçek piyasa fiyatlarına göre sanal bakiye yönetir, komisyon ve kaymayı simüle eder.

    Spot (long-only) model: SELL yalnızca eldeki pozisyonu kapatır/azaltır.
    Desteklenenler: piyasa & limit emir, emir iptali, pozisyon bazlı Stop-Loss / Take-Profit,
    ortalama maliyet, gerçekleşen / gerçekleşmemiş PnL, özsermaye eğrisi ve performans metrikleri.
    """

    def __init__(self, initial_balance: float = 10000.0, commission_fee_pct: float = 0.001,
                 slippage_pct: float = 0.0005, account_id: str = "default"):
        if initial_balance <= 0:
            raise ValueError("Başlangıç bakiyesi pozitif olmalı")
        self.account_id = account_id
        self.initial_balance = float(initial_balance)
        self.balance_usdt = float(initial_balance)
        self.commission_fee_pct = commission_fee_pct
        self.slippage_pct = slippage_pct
        self.positions: dict[str, Position] = {}
        self.open_orders: dict[str, Order] = {}
        self.order_history: list[dict[str, Any]] = []
        self.trade_history: list[dict[str, Any]] = []
        self.equity_curve: list[tuple[int, float]] = []
        self.last_prices: dict[str, float] = {}
        self.peak_equity = float(initial_balance)

    # ------------------------------------------------------------------ görünümler
    @property
    def portfolio(self) -> dict[str, float]:
        """Geriye dönük uyumluluk: {'BTCUSDT': 0.15, ...}"""
        return {s: p.quantity for s, p in self.positions.items() if p.quantity > EPS}

    @property
    def reserved_cash(self) -> float:
        return sum(o.reserved for o in self.open_orders.values() if o.side == "BUY")

    @property
    def available_cash(self) -> float:
        return self.balance_usdt - self.reserved_cash

    def available_quantity(self, symbol: str) -> float:
        pos = self.positions.get(symbol)
        held = pos.quantity if pos else 0.0
        reserved = sum(o.reserved for o in self.open_orders.values() if o.side == "SELL" and o.symbol == symbol)
        return held - reserved

    def equity(self, prices: dict[str, float] | None = None) -> float:
        prices = {**self.last_prices, **(prices or {})}
        value = sum(p.quantity * prices.get(s, p.avg_price) for s, p in self.positions.items())
        return self.balance_usdt + value

    # ------------------------------------------------------------------ doğrulama
    @staticmethod
    def _validate(symbol: str, side: str, quantity: float, price: float | None = None) -> str:
        side = (side or "").upper()
        if side not in SIDES:
            raise ValueError(f"Geçersiz emir yönü: {side!r} (BUY/SELL)")
        if not symbol:
            raise ValueError("Sembol boş olamaz")
        if not quantity or quantity <= 0:
            raise ValueError("Miktar pozitif olmalı")
        if price is not None and price <= 0:
            raise ValueError("Fiyat pozitif olmalı")
        return side

    # ------------------------------------------------------------------ çekirdek dolum
    def _fill(self, order: Order, exec_price: float) -> dict[str, Any]:
        qty = order.quantity
        notional = exec_price * qty
        fee = notional * self.commission_fee_pct
        pos = self.positions.get(order.symbol) or Position(order.symbol)
        realized = 0.0

        if order.side == "BUY":
            cost = notional + fee
            if self.balance_usdt + EPS < cost:
                raise ValueError("Yetersiz bakiye!")
            self.balance_usdt -= cost
            pos.avg_price = (pos.quantity * pos.avg_price + cost) / (pos.quantity + qty)
            pos.quantity += qty
            self.positions[order.symbol] = pos
        else:
            if pos.quantity + EPS < qty:
                raise ValueError(f"Portföyde yeterli {order.symbol} bulunmuyor!")
            qty = min(qty, pos.quantity)
            proceeds = notional - fee
            self.balance_usdt += proceeds
            realized = proceeds - pos.avg_price * qty
            pos.realized_pnl += realized
            pos.quantity -= qty
            if pos.quantity <= EPS:
                pos.quantity, pos.stop_loss, pos.take_profit = 0.0, None, None
            self.positions[order.symbol] = pos

        now = _now_iso()
        order.status, order.fill_price, order.fee, order.updated_at = "FILLED", exec_price, fee, now
        self.last_prices.setdefault(order.symbol, exec_price)
        trade = {
            "id": _new_id(), "order_id": order.id, "timestamp": now, "symbol": order.symbol,
            "side": order.side, "quantity": qty, "price": exec_price, "fee": fee,
            "realized_pnl": realized, "balance_usdt": self.balance_usdt, "reason": order.reason,
        }
        self.trade_history.append(trade)
        self.order_history.append(asdict(order))
        return trade

    # ------------------------------------------------------------------ emirler
    def execute_market_order(self, symbol: str, side: str, quantity: float, current_price: float,
                             slippage_pct: float | None = None, reason: str = "manual") -> dict[str, Any]:
        """
        Piyasa emri gerçekleştirir.
        side: 'BUY' veya 'SELL'
        """
        side = self._validate(symbol, side, quantity, current_price)
        slip = self.slippage_pct if slippage_pct is None else slippage_pct
        effective_price = current_price * (1 + slip) if side == "BUY" else current_price * (1 - slip)
        if side == "BUY":
            needed = effective_price * quantity * (1 + self.commission_fee_pct)
            if self.available_cash + EPS < needed:
                raise ValueError("Yetersiz bakiye!")
        elif self.available_quantity(symbol) + EPS < quantity:
            raise ValueError(f"Portföyde yeterli {symbol} bulunmuyor!")
        order = Order(_new_id(), symbol, side, "MARKET", quantity, None, "NEW", _now_iso(), reason)
        self.last_prices[symbol] = current_price
        return self._fill(order, effective_price)

    def place_limit_order(self, symbol: str, side: str, quantity: float, limit_price: float,
                          reason: str = "manual") -> dict[str, Any]:
        side = self._validate(symbol, side, quantity, limit_price)
        if side == "BUY":
            reserve = limit_price * quantity * (1 + self.commission_fee_pct)
            if self.available_cash + EPS < reserve:
                raise ValueError("Yetersiz bakiye!")
        else:
            reserve = quantity
            if self.available_quantity(symbol) + EPS < quantity:
                raise ValueError(f"Portföyde yeterli {symbol} bulunmuyor!")
        order = Order(_new_id(), symbol, side, "LIMIT", quantity, limit_price, "NEW", _now_iso(), reason, reserve)
        self.open_orders[order.id] = order
        return asdict(order)

    def cancel_order(self, order_id: str) -> dict[str, Any]:
        order = self.open_orders.pop(order_id, None)
        if order is None:
            raise KeyError(f"Açık emir bulunamadı: {order_id}")
        order.status, order.reserved, order.updated_at = "CANCELED", 0.0, _now_iso()
        self.order_history.append(asdict(order))
        return asdict(order)

    def void_open_positions(self) -> dict[str, list[str]]:
        """Bitmemiş işlemleri hiç yapılmamış sayar (sistem kapanıp açıldığında kullanılır).

        * Açık pozisyonun maliyeti (alış komisyonu dahil) nakde iade edilir, pozisyon ve SL/TP silinir.
        * Son satıştan sonraki (yani satılmamış) alımlar işlem geçmişinden çıkarılır.
        * Bekleyen limit emirler iptal edilir (ayrılan bakiye serbest kalır).
        Gerçekleşmiş kâr/zarar değişmez. Silinen işlem ve emir kimliklerini döner.
        """
        removed_trades: list[str] = []
        removed_orders: list[str] = []
        for sym, pos in self.positions.items():
            if pos.quantity <= EPS:
                continue
            self.balance_usdt += pos.quantity * pos.avg_price
            pos.quantity, pos.avg_price, pos.stop_loss, pos.take_profit = 0.0, 0.0, None, None
            last_sell = max((i for i, t in enumerate(self.trade_history) if t["symbol"] == sym and t["side"] == "SELL"),
                            default=-1)
            for t in self.trade_history[last_sell + 1:]:
                if t["symbol"] == sym and t["side"] == "BUY":
                    removed_trades.append(t["id"])
                    removed_orders.append(t["order_id"])
        drop = set(removed_trades)
        self.trade_history = [t for t in self.trade_history if t["id"] not in drop]
        for oid in list(self.open_orders):
            self.cancel_order(oid)
        self.peak_equity = max(self.peak_equity, self.equity())
        return {"trades": removed_trades, "orders": removed_orders}

    def set_protection(self, symbol: str, stop_loss: float | None = None,
                       take_profit: float | None = None) -> dict[str, Any]:
        pos = self.positions.get(symbol)
        if pos is None or pos.quantity <= EPS:
            raise ValueError(f"{symbol} için açık pozisyon yok")
        if stop_loss is not None and stop_loss <= 0:
            raise ValueError("Stop-loss pozitif olmalı")
        if take_profit is not None and take_profit <= 0:
            raise ValueError("Take-profit pozitif olmalı")
        if stop_loss is not None and take_profit is not None and stop_loss >= take_profit:
            raise ValueError("Stop-loss, take-profit seviyesinden düşük olmalı")
        pos.stop_loss, pos.take_profit = stop_loss, take_profit
        return asdict(pos)

    # ------------------------------------------------------------------ fiyat güncellemesi
    def on_price(self, symbol: str, price: float) -> list[dict[str, Any]]:
        """Yeni fiyatta limit emirleri eşler ve SL/TP tetikleyicilerini kontrol eder."""
        self.last_prices[symbol] = price
        trades: list[dict[str, Any]] = []
        for order in [o for o in self.open_orders.values() if o.symbol == symbol]:
            hit = (order.side == "BUY" and price <= order.price) or (order.side == "SELL" and price >= order.price)
            if not hit:
                continue
            del self.open_orders[order.id]
            order.reserved = 0.0
            try:
                trades.append(self._fill(order, order.price))
            except ValueError:
                order.status, order.updated_at = "REJECTED", _now_iso()
                self.order_history.append(asdict(order))

        pos = self.positions.get(symbol)
        if pos and pos.quantity > EPS:
            reason = None
            if pos.stop_loss is not None and price <= pos.stop_loss:
                reason = "stop_loss"
            elif pos.take_profit is not None and price >= pos.take_profit:
                reason = "take_profit"
            if reason:
                qty = self.available_quantity(symbol)
                if qty > EPS:
                    trades.append(self.execute_market_order(symbol, "SELL", qty, price, reason=reason))
        return trades

    def mark_equity(self, timestamp_ms: int | None = None, max_points: int = 20_000) -> float:
        eq = self.equity()
        self.peak_equity = max(self.peak_equity, eq)
        self.equity_curve.append((timestamp_ms or _now_ms(), eq))
        if len(self.equity_curve) > max_points:
            self.equity_curve = self.equity_curve[-max_points:]
        return eq

    @property
    def drawdown(self) -> float:
        eq = self.equity()
        peak = max(self.peak_equity, eq)
        return 0.0 if peak <= 0 else (peak - eq) / peak

    # ------------------------------------------------------------------ raporlama
    def get_portfolio_summary(self, current_prices: dict[str, float] | None = None) -> dict[str, Any]:
        """Anlık portföy toplam değerini ve PnL durumunu döner."""
        prices = {**self.last_prices, **(current_prices or {})}
        positions, assets_value, unrealized = [], 0.0, 0.0
        for sym, p in self.positions.items():
            if p.quantity <= EPS:
                continue
            px = prices.get(sym, p.avg_price)
            value = p.quantity * px
            upnl = (px - p.avg_price) * p.quantity
            assets_value += value
            unrealized += upnl
            positions.append({
                "symbol": sym, "quantity": p.quantity, "avg_price": p.avg_price, "price": px,
                "value_usdt": value, "unrealized_pnl": upnl,
                "unrealized_pnl_pct": (px / p.avg_price - 1) * 100 if p.avg_price else 0.0,
                "stop_loss": p.stop_loss, "take_profit": p.take_profit,
            })
        total_equity = self.balance_usdt + assets_value
        realized = sum(p.realized_pnl for p in self.positions.values())
        return {
            "account_id": self.account_id,
            "cash_usdt": self.balance_usdt,
            "available_cash_usdt": self.available_cash,
            "holdings": self.portfolio,
            "positions": positions,
            "assets_value_usdt": assets_value,
            "total_equity_usdt": total_equity,
            "initial_balance": self.initial_balance,
            "realized_pnl": realized,
            "unrealized_pnl": unrealized,
            "total_pnl": total_equity - self.initial_balance,
            "return_pct": (total_equity / self.initial_balance - 1) * 100,
            "trades_count": len(self.trade_history),
            "open_orders": [asdict(o) for o in self.open_orders.values()],
        }

    def performance(self, periods_per_year: float = 525_600) -> dict[str, Any]:
        return performance_metrics([e for _, e in self.equity_curve], self.trade_history,
                                   self.initial_balance, self.equity(), periods_per_year)

    # ------------------------------------------------------------------ kalıcılık
    def to_state(self, max_trades: int = 2000) -> dict[str, Any]:
        return {
            "account_id": self.account_id, "initial_balance": self.initial_balance,
            "balance_usdt": self.balance_usdt, "commission_fee_pct": self.commission_fee_pct,
            "slippage_pct": self.slippage_pct, "peak_equity": self.peak_equity,
            "positions": {s: asdict(p) for s, p in self.positions.items() if p.quantity > EPS or p.realized_pnl},
            "open_orders": {i: asdict(o) for i, o in self.open_orders.items()},
            "trade_history": self.trade_history[-max_trades:],
            "equity_curve": self.equity_curve[-5000:],
            "last_prices": self.last_prices,
        }

    @classmethod
    def from_state(cls, state: dict[str, Any]) -> "PaperTradingEngine":
        eng = cls(state["initial_balance"], state.get("commission_fee_pct", 0.001),
                  state.get("slippage_pct", 0.0005), state.get("account_id", "default"))
        eng.balance_usdt = float(state["balance_usdt"])
        eng.peak_equity = float(state.get("peak_equity", eng.initial_balance))
        eng.positions = {s: Position(**p) for s, p in (state.get("positions") or {}).items()}
        eng.open_orders = {i: Order(**o) for i, o in (state.get("open_orders") or {}).items()}
        eng.trade_history = list(state.get("trade_history") or [])
        eng.equity_curve = [tuple(x) for x in (state.get("equity_curve") or [])]
        eng.last_prices = dict(state.get("last_prices") or {})
        return eng
