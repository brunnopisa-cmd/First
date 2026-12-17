import unittest

from ln_btc_bot.inverse_paper_engine import InverseBotConfig, InversePaperEngine
from ln_btc_bot.paper_runtime import ClosedCandleGate, PaperRuntime


def candle(timestamp, close=10000.0, high=None, low=None):
    return {
        "timestamp": timestamp,
        "open": close,
        "high": high if high is not None else close + 5,
        "low": low if low is not None else close - 5,
        "close": close,
        "volume": 1.0,
    }


class FixedAgent:
    leverage = 10.0
    fee_rate = 0.0

    def __init__(self, action=1):
        self.action = action
        self.updates = []

    def state_for(self, candles, position):
        return (len(candles), position)

    def act(self, state, explore=False):
        return self.action

    @staticmethod
    def inverse_reward(action, current, following, turnover, leverage, fee_rate):
        return leverage * action * (1 - current / following) - turnover * leverage * fee_rate

    def update(self, state, action, reward, next_state):
        self.updates.append((state, action, reward, next_state))


class ClosedCandleGateTests(unittest.TestCase):
    def test_emits_previous_candle_only_when_next_candle_starts(self):
        gate = ClosedCandleGate()
        self.assertIsNone(gate.push(candle(1000, 100)))
        self.assertIsNone(gate.push(candle(1000, 101)))
        closed = gate.push(candle(1060, 102))
        self.assertEqual(closed["timestamp"], 1000)
        self.assertEqual(closed["close"], 101)

    def test_ignores_duplicate_and_out_of_order_updates(self):
        gate = ClosedCandleGate()
        gate.push(candle(1000))
        gate.push(candle(1060))
        self.assertIsNone(gate.push(candle(1000)))
        self.assertIsNone(gate.push(candle(1060)))


class PaperRuntimeTests(unittest.TestCase):
    def make_runtime(self, action=1, **config):
        values = dict(
            starting_balance_sats=5000, margin_per_trade_sats=250,
            leverage=10, stop_pct=0.005, take_profit_pct=0.01,
            fee_rate=0.0, max_margin_pct=0.05,
            max_trade_loss_pct=0.05, max_daily_loss_pct=0.20,
        )
        values.update(config)
        engine = InversePaperEngine(InverseBotConfig(**values))
        agent = FixedAgent(action)
        runtime = PaperRuntime(engine=engine, agent=agent, warmup_candles=3, max_holding_seconds=300)
        return runtime, engine, agent

    def test_waits_for_warmup_then_opens_one_paper_position(self):
        runtime, engine, _ = self.make_runtime()
        self.assertEqual(runtime.on_closed_candle(candle(1000))["action"], "warmup")
        self.assertEqual(runtime.on_closed_candle(candle(1060))["action"], "warmup")
        result = runtime.on_closed_candle(candle(1120))
        self.assertEqual(result["action"], "long")
        self.assertEqual(engine.position.side, "long")
        self.assertFalse(result["live_orders_enabled"])

    def test_q_learning_receives_reward_after_next_closed_candle(self):
        runtime, _, agent = self.make_runtime()
        for ts in (1000, 1060, 1120):
            runtime.on_closed_candle(candle(ts, 10000))
        runtime.on_closed_candle(candle(1180, 10010))
        self.assertEqual(len(agent.updates), 1)
        self.assertGreater(agent.updates[0][2], 0)

    def test_stop_is_resolved_from_completed_candle_and_does_not_reopen_same_bar(self):
        runtime, engine, _ = self.make_runtime()
        for ts in (1000, 1060, 1120):
            runtime.on_closed_candle(candle(ts))
        result = runtime.on_closed_candle(candle(1180, 10000, high=10010, low=9900))
        self.assertEqual(result["closed_trade"].reason, "stop_loss")
        self.assertIsNone(engine.position)

    def test_position_exits_after_five_minutes_and_does_not_reopen_same_bar(self):
        runtime, engine, _ = self.make_runtime()
        for ts in (1000, 1060, 1120):
            runtime.on_closed_candle(candle(ts))
        for ts in (1180, 1240, 1300, 1360):
            runtime.on_closed_candle(candle(ts))
        result = runtime.on_closed_candle(candle(1420))
        self.assertEqual(result["closed_trade"].reason, "max_holding_time")
        self.assertIsNone(engine.position)

    def test_evaluation_not_ready_until_one_hundred_closed_trades(self):
        runtime, _, _ = self.make_runtime()
        self.assertFalse(runtime.metrics()["evaluation_ready"])


if __name__ == "__main__":
    unittest.main()
