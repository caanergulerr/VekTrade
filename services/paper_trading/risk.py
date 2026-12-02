"""Risk yönetimi: pozisyon boyutlandırma, SL/TP seviyeleri ve maksimum düşüş koruması."""
from __future__ import annotations

from dataclasses import dataclass

from services.paper_trading.engine import PaperTradingEngine


@dataclass
class RiskManager:
    position_fraction: float = 0.25  # her girişte özsermayenin en fazla bu oranı
    stop_loss_pct: float = 0.02
    take_profit_pct: float = 0.04
    max_drawdown_pct: float = 0.25  # aşılırsa yeni giriş yapılmaz (circuit breaker)
    min_notional: float = 10.0

    def is_halted(self, engine: PaperTradingEngine) -> bool:
        return engine.drawdown >= self.max_drawdown_pct

    def buy_quantity(self, engine: PaperTradingEngine, price: float, confidence: float = 1.0) -> float:
        if self.is_halted(engine) or price <= 0:
            return 0.0
        budget = min(engine.available_cash, engine.equity() * self.position_fraction)
        budget /= (1 + engine.commission_fee_pct) * (1 + engine.slippage_pct)
        if budget < self.min_notional:
            return 0.0
        return budget / price

    def protection_levels(self, entry_price: float) -> tuple[float | None, float | None]:
        sl = entry_price * (1 - self.stop_loss_pct) if self.stop_loss_pct > 0 else None
        tp = entry_price * (1 + self.take_profit_pct) if self.take_profit_pct > 0 else None
        return sl, tp
