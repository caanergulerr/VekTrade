from datetime import datetime
from typing import Dict, Any, List

class PaperTradingEngine:
    """
    Sanal Alım-Satım (Paper Trading) ve Emir Eşleme Motoru.
    Gerçek piyasa fiyatlarına göre sanal bakiye yönetir, komisyon ve kaymayı simüle eder.
    """

    def __init__(self, initial_balance: float = 10000.0, commission_fee_pct: float = 0.001):
        self.balance_usdt = initial_balance
        self.portfolio: Dict[str, float] = {}  # {'BTC': 0.15, ...}
        self.commission_fee_pct = commission_fee_pct
        self.trade_history: List[Dict[str, Any]] = []

    def execute_market_order(self, symbol: str, side: str, quantity: float, current_price: float, slippage_pct: float = 0.0005) -> Dict[str, Any]:
        """
        Piyasa emri gerçekleştirir.
        side: 'BUY' veya 'SELL'
        """
        effective_price = current_price * (1 + slippage_pct) if side == 'BUY' else current_price * (1 - slippage_pct)
        total_cost = effective_price * quantity
        fee = total_cost * self.commission_fee_pct

        if side == 'BUY':
            if self.balance_usdt < (total_cost + fee):
                raise ValueError("Yetersiz bakiye!")
            self.balance_usdt -= (total_cost + fee)
            self.portfolio[symbol] = self.portfolio.get(symbol, 0.0) + quantity
        elif side == 'SELL':
            if self.portfolio.get(symbol, 0.0) < quantity:
                raise ValueError(f"Portföyde yeterli {symbol} bulunmuyor!")
            self.portfolio[symbol] -= quantity
            self.balance_usdt += (total_cost - fee)

        trade_record = {
            "timestamp": datetime.utcnow().isoformat(),
            "symbol": symbol,
            "side": side,
            "quantity": quantity,
            "price": effective_price,
            "fee": fee,
            "balance_usdt": self.balance_usdt
        }
        self.trade_history.append(trade_record)
        return trade_record

    def get_portfolio_summary(self, current_prices: Dict[str, float]) -> Dict[str, Any]:
        """Anlık portföy toplam değerini ve PnL durumunu döner."""
        assets_value = sum(qty * current_prices.get(sym, 0.0) for sym, qty in self.portfolio.items())
        total_equity = self.balance_usdt + assets_value
        return {
            "cash_usdt": self.balance_usdt,
            "holdings": self.portfolio,
            "assets_value_usdt": assets_value,
            "total_equity_usdt": total_equity,
            "trades_count": len(self.trade_history)
        }
