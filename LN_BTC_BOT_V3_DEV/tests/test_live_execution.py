import pytest
import pytest
from live_execution import size_inverse_order


def test_risk_sizing_allows_short_with_stop_above_entry():
    r=size_inverse_order(balance_sats=5000,equity_sats=5000,baseline_sats=5000,entry=45000,stoploss=45200,side="SHORT",leverage=10)
    assert r.allowed and r.margin_sats>0 and r.estimated_stop_loss_sats<=r.risk_budget_sats


def test_short_stop_must_be_above_entry():
    r=size_inverse_order(balance_sats=5000,equity_sats=5000,baseline_sats=5000,entry=45000,stoploss=44900,side="SHORT",leverage=10)
    assert not r.allowed


def test_drawdown_lockout_at_20_percent():
    r=size_inverse_order(balance_sats=4000,equity_sats=4000,baseline_sats=5000,entry=45000,stoploss=45200,side="SHORT",leverage=10)
    assert not r.allowed and "drawdown" in r.reason.lower()


def test_leverage_outside_policy_is_blocked():
    r=size_inverse_order(balance_sats=5000,equity_sats=5000,baseline_sats=5000,entry=45000,stoploss=45200,side="SHORT",leverage=5)
    assert not r.allowed


def test_trade_risk_cannot_exceed_five_percent():
    r=size_inverse_order(balance_sats=5000,equity_sats=5000,baseline_sats=5000,entry=45000,stoploss=45200,side="SHORT",leverage=10,max_risk=0.10)
    assert not r.allowed


def test_sdk_trade_reconciliation_uses_client_id_field():
    from lnmarkets_sdk.rest.v3.models.perp import GetPerpTradeParams
    client_id = "a" * 64
    params = GetPerpTradeParams(clientId=client_id)
    assert params.client_id == client_id


def test_live_executor_builds_and_submits_market_order(monkeypatch, tmp_path):
    import asyncio
    from datetime import datetime, timezone
    from types import SimpleNamespace
    import live_execution
    from live_execution import LNMLiveExecutor

    class FakeIsolated:
        def __init__(self):
            self.submitted = None
        async def get_running_trades(self):
            return []
        async def get_open_trades(self):
            return []
        async def get_trade(self, params):
            raise RuntimeError("404 NOT_FOUND")
        async def new_trade(self, order):
            self.submitted = order
            return SimpleNamespace(id="trade-test-1", running=True,
                                   stoploss=1.0, stoploss_trailing_distance=0.001)

    isolated = FakeIsolated()
    async def account():
        return SimpleNamespace(balance=5100)
    async def ticker(key):
        return SimpleNamespace(mark=45000.0, time="test")
    client = SimpleNamespace(
        account=SimpleNamespace(get_account=account),
        perp=SimpleNamespace(isolated=isolated, get_ticker=ticker))
    monkeypatch.setattr(live_execution, "STATE_PATH", tmp_path / "risk.json")
    monkeypatch.setenv("LN_BOT_LIVE_CONFIRM", "ENABLE_REAL_ORDERS")
    config = {"live_enabled": True, "default_leverage": 10,
              "max_risk_per_trade": 0.05, "max_drawdown": 0.20,
              "max_margin_fraction": 0.70, "fee_rate": 0.001,
              "slippage_rate": 0.0005}
    executor = LNMLiveExecutor(client, config)
    signal = {"signal": "SHORT", "bar_time": datetime.now(timezone.utc).isoformat(),
              "stoploss": 45100.0, "trailing_stop_fraction": 0.001}
    result = asyncio.run(executor.execute_signal(signal))
    assert result["status"] == "OPEN", result
    assert isolated.submitted is not None
    assert isolated.submitted.type == "market"
    assert isolated.submitted.side == "sell"
    assert isolated.submitted.leverage == 10
    assert isolated.submitted.margin > 0
    assert isolated.submitted.stoploss.mode == "trailing"


def test_trailing_distance_rounds_up_to_exchange_increment():
    from live_execution import normalize_trailing_distance
    assert normalize_trailing_distance(0.0018311427) == 0.002
    assert normalize_trailing_distance(0.0029) == 0.003
    assert normalize_trailing_distance(0.0005) == 0.001


def test_trailing_distance_rejects_out_of_bounds():
    from live_execution import normalize_trailing_distance
    with pytest.raises(ValueError):
        normalize_trailing_distance(0.02)