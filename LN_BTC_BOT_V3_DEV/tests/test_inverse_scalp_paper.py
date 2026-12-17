import unittest

from inverse_scalp_paper import InverseScalpPaper, ScalpPaperConfig


def bar(timestamp, open_price=10000.0, high=None, low=None, close=None):
    return {
        "time": timestamp,
        "open": open_price,
        "high": high if high is not None else open_price + 10,
        "low": low if low is not None else open_price - 10,
        "close": close if close is not None else open_price,
    }


def signal(side="LONG", stop_distance=100.0, take_profit_distance=200.0):
    return {
        "signal": side,
        "stop_distance": stop_distance,
        "take_profit_distance": take_profit_distance,
        "reason": "unit test",
    }


class InverseScalpPaperTests(unittest.TestCase):
    def make_engine(self, **overrides):
        values = dict(
            starting_balance_sats=5000,
            leverage=10,
            fee_rate=0.0,
            slippage_rate=0.0,
            max_risk_per_trade=0.05,
            max_drawdown=0.20,
            max_margin_fraction=0.70,
            max_hold_bars=5,
        )
        values.update(overrides)
        return InverseScalpPaper(ScalpPaperConfig(**values))

    def test_signal_is_queued_and_entry_occurs_at_next_bar_open(self):
        engine = self.make_engine()
        first = engine.on_completed_bar(bar(1000), signal("LONG"))
        self.assertEqual(first["event"], "signal_queued")
        self.assertIsNone(engine.position)
        second = engine.on_completed_bar(bar(1060, open_price=10100), {"signal": "WAIT"})
        self.assertEqual(second["event"], "paper_entry")
        self.assertEqual(engine.position.side, "LONG")
        self.assertEqual(engine.position.entry_price, 10100)

    def test_inverse_long_target_closes_with_positive_satoshi_pnl(self):
        engine = self.make_engine()
        engine.on_completed_bar(bar(1000), signal("LONG"))
        result = engine.on_completed_bar(
            bar(1060, open_price=10000, high=10300, low=10000, close=10200),
            {"signal": "WAIT"},
        )
        self.assertEqual(result["closed_trade"]["reason"], "take_profit")
        self.assertGreater(result["closed_trade"]["net_pnl_sats"], 0)
        self.assertIsNone(engine.position)

    def test_stop_has_priority_when_stop_and_target_touch_same_bar(self):
        engine = self.make_engine()
        engine.on_completed_bar(bar(1000), signal("LONG"))
        result = engine.on_completed_bar(
            bar(1060, open_price=10000, high=10300, low=9800, close=10100),
            {"signal": "WAIT"},
        )
        self.assertEqual(result["closed_trade"]["reason"], "stop_loss")
        self.assertLess(result["closed_trade"]["net_pnl_sats"], 0)

    def test_max_holding_time_is_five_completed_bars(self):
        engine = self.make_engine()
        engine.on_completed_bar(bar(1000), signal("LONG"))
        engine.on_completed_bar(bar(1060), {"signal": "WAIT"})
        for ts in (1120, 1180, 1240):
            result = engine.on_completed_bar(bar(ts), {"signal": "WAIT"})
            self.assertIsNone(result.get("closed_trade"))
        result = engine.on_completed_bar(bar(1300), {"signal": "WAIT"})
        self.assertEqual(result["closed_trade"]["reason"], "max_hold_bars")

    def test_duplicate_and_out_of_order_bars_are_ignored(self):
        engine = self.make_engine()
        engine.on_completed_bar(bar(1000), signal("LONG"))
        self.assertIsNone(engine.on_completed_bar(bar(1000), signal("LONG")))
        self.assertIsNone(engine.on_completed_bar(bar(940), signal("SHORT")))

    def test_pause_blocks_new_entries_but_keeps_engine_paper_only(self):
        engine = self.make_engine()
        engine.pause()
        result = engine.on_completed_bar(bar(1000), signal("LONG"))
        self.assertEqual(result["event"], "paused")
        self.assertFalse(engine.snapshot()["live_orders_enabled"])

    def test_one_position_only_and_metrics_gate_at_100_trades(self):
        engine = self.make_engine()
        engine.on_completed_bar(bar(1000), signal("LONG"))
        engine.on_completed_bar(bar(1060), {"signal": "WAIT"})
        engine.on_completed_bar(bar(1120), signal("SHORT"))
        self.assertIsNone(engine.pending_signal)
        self.assertFalse(engine.metrics()["evaluation_ready"])
        self.assertEqual(engine.metrics()["closed_trades"], 0)

    def test_unhealthy_feed_discards_pending_entry(self):
        engine = self.make_engine()
        engine.on_completed_bar(bar(1000), signal("LONG"))
        result = engine.on_completed_bar(bar(1060), {"signal": "WAIT"}, allow_entry=False)
        self.assertEqual(result["event"], "feed_unhealthy")
        self.assertIsNone(engine.position)
        self.assertIsNone(engine.pending_signal)

    def test_drawdown_lockout_clears_pending_signal_at_twenty_percent(self):
        engine = self.make_engine()
        engine.free_balance_sats = 4000
        engine.on_completed_bar(bar(1000), signal("LONG"))
        self.assertTrue(engine.halted)
        self.assertIsNone(engine.pending_signal)
        self.assertFalse(engine.snapshot()["live_orders_enabled"])

    def test_stops_before_insufficient_headroom_for_full_five_percent_risk(self):
        engine = self.make_engine()
        engine.free_balance_sats = 4100
        engine.on_completed_bar(bar(1000), signal("LONG"))
        result = engine.on_completed_bar(bar(1060), {"signal": "WAIT"})
        self.assertEqual(result["event"], "entry_blocked")
        self.assertTrue(engine.halted)
        self.assertIsNone(engine.position)
        self.assertIsNone(engine.pending_signal)

    def test_rejects_leverage_outside_user_policy(self):
        with self.assertRaises(ValueError):
            self.make_engine(leverage=5)


if __name__ == "__main__":
    unittest.main()
