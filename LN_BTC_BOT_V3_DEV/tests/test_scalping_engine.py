from datetime import datetime, timedelta, timezone
from datetime import datetime, timezone, timedelta
from types import SimpleNamespace
from scalping_engine import evaluate_scalp, size_position, QLearningSelector


def bars(n=40, start=100.0, step=0.03):
    t = datetime(2026, 12, 1, tzinfo=timezone.utc)
    out = []
    price = start
    for i in range(n):
        price += step
        out.append(SimpleNamespace(time=t+timedelta(minutes=i), open=price-0.02,
            high=price+0.05, low=price-0.05, close=price, volume=1))
    return out


def test_scalp_waits_for_260_candles_to_build_completed_5m_context():
    result = evaluate_scalp(bars(259))
    assert result["signal"] == "WAIT"
    assert "260" in result["reason"]


def test_scalp_returns_supported_signals_and_timeframes():
    result = evaluate_scalp(bars(300))
    assert result["signal"] in {"LONG", "SHORT", "WAIT"}
    assert result["timeframe"] == "1m"
    assert result["trend_timeframe"] == "5m"


def test_risk_sizing_respects_leverage_bounds():
    ok = size_position(equity_sats=5_000, baseline_sats=5_000,
        available_sats=5_000, entry_price=90_000, stop_distance=100,
        leverage=20)
    assert ok.allowed
    assert ok.margin_usd > 0
    assert not size_position(equity_sats=5_000, baseline_sats=5_000,
        available_sats=5_000, entry_price=90_000, stop_distance=100,
        leverage=5).allowed


def test_risk_engine_blocks_at_20_percent_drawdown():
    result = size_position(equity_sats=4_000, baseline_sats=5_000,
        available_sats=4_000, entry_price=90_000, stop_distance=100,
        leverage=10)
    assert not result.allowed
    assert "drawdown" in result.reason.lower()


def test_risk_engine_never_allows_more_than_5_percent_per_trade():
    result = size_position(equity_sats=5_000, baseline_sats=5_000,
        available_sats=5_000, entry_price=90_000, stop_distance=100,
        leverage=10, max_trade_risk=0.10)
    assert not result.allowed


def test_q_learning_updates_and_selects_highest_value_action():
    agent = QLearningSelector()
    agent.update("bull", "trend_pullback", 1.0, "bull2")
    assert agent.choose("bull") == "trend_pullback"