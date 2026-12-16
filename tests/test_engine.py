import pytest

from services.paper_trading.engine import PaperTradingEngine
from services.paper_trading.risk import RiskManager


def make(balance=10_000.0):
    return PaperTradingEngine(balance, commission_fee_pct=0.001, slippage_pct=0.0)


def test_buy_then_sell_realized_pnl_includes_fees():
    e = make()
    e.execute_market_order("BTCUSDT", "BUY", 0.1, 50_000)
    assert e.balance_usdt == pytest.approx(10_000 - 5_000 - 5)
    assert e.positions["BTCUSDT"].avg_price == pytest.approx(50_050)  # komisyon maliyete dahil
    t = e.execute_market_order("BTCUSDT", "SELL", 0.1, 55_000)
    # 5500 - 5.5 fee - 5005 maliyet
    assert t["realized_pnl"] == pytest.approx(489.5)
    assert e.balance_usdt == pytest.approx(10_489.5)
    assert e.portfolio == {}


def test_slippage_direction():
    e = PaperTradingEngine(10_000, commission_fee_pct=0, slippage_pct=0.01)
    assert e.execute_market_order("X", "BUY", 1, 100)["price"] == pytest.approx(101)
    assert e.execute_market_order("X", "SELL", 1, 100)["price"] == pytest.approx(99)


@pytest.mark.parametrize("side,qty", [("buy", 1), ("HOLD", 1), ("BUY", 0), ("BUY", -1)])
def test_validation(side, qty):
    e = make()
    if side == "buy":  # küçük harf kabul edilir
        e.execute_market_order("X", side, qty, 10)
        return
    with pytest.raises(ValueError):
        e.execute_market_order("X", side, qty, 10)


def test_insufficient_balance_and_position():
    e = make(100)
    with pytest.raises(ValueError, match="bakiye"):
        e.execute_market_order("X", "BUY", 10, 100)
    with pytest.raises(ValueError, match="yeterli"):
        e.execute_market_order("X", "SELL", 1, 100)
    assert e.balance_usdt == 100 and not e.trade_history


def test_limit_order_reserves_and_fills():
    e = make()
    o = e.place_limit_order("X", "BUY", 10, 100)
    assert e.available_cash == pytest.approx(10_000 - 1001)
    assert e.on_price("X", 101) == []
    trades = e.on_price("X", 99.5)
    assert len(trades) == 1 and trades[0]["price"] == 100  # limit fiyatından dolar
    assert not e.open_orders and e.portfolio["X"] == 10
    o2 = e.place_limit_order("X", "SELL", 10, 120)
    with pytest.raises(ValueError):  # miktar rezerve edildi
        e.execute_market_order("X", "SELL", 1, 110)
    e.cancel_order(o2["id"])
    assert e.available_quantity("X") == 10
    assert o["status"] == "NEW"


def test_stop_loss_and_take_profit():
    e = make()
    e.execute_market_order("X", "BUY", 10, 100)
    e.set_protection("X", stop_loss=95, take_profit=110)
    assert e.on_price("X", 100) == []
    trades = e.on_price("X", 94)
    assert trades[0]["reason"] == "stop_loss" and "X" not in e.portfolio

    e.execute_market_order("X", "BUY", 10, 100)
    e.set_protection("X", stop_loss=95, take_profit=110)
    assert e.on_price("X", 111)[0]["reason"] == "take_profit"


def test_summary_and_state_roundtrip():
    e = make()
    e.execute_market_order("X", "BUY", 10, 100)
    e.place_limit_order("X", "SELL", 5, 150)
    e.mark_equity(1)
    s = e.get_portfolio_summary({"X": 120})
    assert s["unrealized_pnl"] == pytest.approx((120 - 100.1) * 10)
    assert s["total_equity_usdt"] == pytest.approx(e.balance_usdt + 1200)
    e2 = PaperTradingEngine.from_state(e.to_state())
    assert e2.get_portfolio_summary({"X": 120}) == {**s}
    assert e2.available_quantity("X") == 5


def test_performance_metrics():
    e = make()
    e.execute_market_order("X", "BUY", 10, 100)
    for i, p in enumerate([100, 105, 98, 110]):
        e.on_price("X", p)
        e.mark_equity(i)
    e.execute_market_order("X", "SELL", 10, 110)
    perf = e.performance(periods_per_year=365)
    assert perf["closed_trades"] == 1 and perf["win_rate_pct"] == 100
    assert perf["max_drawdown_pct"] > 0
    assert perf["total_return_pct"] > 0


def test_risk_manager_sizing_and_halt():
    e = make()
    rm = RiskManager(position_fraction=0.25, max_drawdown_pct=0.1)
    qty = rm.buy_quantity(e, 100)
    assert qty * 100 <= 2500 and qty * 100 > 2480
    e.execute_market_order("X", "BUY", 50, 100)
    e.mark_equity()
    e.on_price("X", 70)  # özsermaye ~%15 düştü
    assert rm.is_halted(e) and rm.buy_quantity(e, 70) == 0
    sl, tp = rm.protection_levels(100)
    assert sl < 100 < tp


def test_void_open_positions_refunds_and_hides_unsold_buys():
    from services.paper_trading.engine import PaperTradingEngine

    e = PaperTradingEngine(10_000, 0.001, 0.0)
    e.execute_market_order("BTCUSDT", "BUY", 0.1, 100)
    e.execute_market_order("BTCUSDT", "SELL", 0.1, 110)  # tamamlanmış işlem
    realized = e.trade_history[-1]["realized_pnl"]
    cash_before = e.balance_usdt
    e.execute_market_order("BTCUSDT", "BUY", 0.2, 120)  # bitmemiş
    e.set_protection("BTCUSDT", stop_loss=100)
    e.place_limit_order("ETHUSDT", "BUY", 1, 10)

    res = e.void_open_positions()
    assert len(res["trades"]) == 1
    assert [t["side"] for t in e.trade_history] == ["BUY", "SELL"]  # tamamlanan çift korundu
    assert e.balance_usdt == pytest.approx(cash_before)  # alış (komisyon dahil) iade edildi
    assert e.available_quantity("BTCUSDT") == 0 and not e.open_orders
    assert e.trade_history[-1]["realized_pnl"] == realized
    assert e.on_price("BTCUSDT", 50) == []  # SL kaldırıldı, sahte satış yok
