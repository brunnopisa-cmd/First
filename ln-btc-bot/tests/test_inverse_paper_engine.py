import unittest

from ln_btc_bot.inverse_paper_engine import InverseBotConfig, InversePaperEngine


class InversePaperEngineTests(unittest.TestCase):
    def make_engine(self, **overrides):
        values = dict(
            starting_balance_sats=5000,
            margin_per_trade_sats=250,
            leverage=10,
            stop_pct=0.005,
            take_profit_pct=0.01,
            fee_rate=0.0,
            max_margin_pct=0.05,
            max_trade_loss_pct=0.05,
            max_daily_loss_pct=0.20,
        )
        values.update(overrides)
        return InversePaperEngine(InverseBotConfig(**values))

    def test_long_pnl_uses_inverse_contract_formula_in_sats(self):
        engine = self.make_engine()
        position = engine.open_position("long", 10000, 1000)
        self.assertAlmostEqual(position.quantity_usd, 0.25)
        trade = engine.close_position(11000, 1060, "test")
        expected = 0.25 * (1 / 10000 - 1 / 11000) * 100_000_000
        self.assertAlmostEqual(trade.gross_pnl_sats, expected)
        self.assertAlmostEqual(trade.net_pnl_sats, expected)

    def test_short_pnl_uses_inverse_contract_formula_in_sats(self):
        engine = self.make_engine()
        engine.open_position("short", 10000, 1000)
        trade = engine.close_position(9000, 1060, "test")
        expected = 0.25 * (1 / 9000 - 1 / 10000) * 100_000_000
        self.assertAlmostEqual(trade.gross_pnl_sats, expected)
        self.assertGreater(trade.net_pnl_sats, 0)

    def test_open_and_close_fees_are_charged_in_sats(self):
        engine = self.make_engine(fee_rate=0.001)
        engine.open_position("long", 10000, 1000)
        trade = engine.close_position(10000, 1060, "test")
        expected_fees = (0.25 / 10000 + 0.25 / 10000) * 0.001 * 100_000_000
        self.assertAlmostEqual(trade.fees_sats, expected_fees)
        self.assertLess(trade.net_pnl_sats, 0)

    def test_leverage_is_limited_to_user_experiment_range(self):
        with self.assertRaises(ValueError):
            self.make_engine(leverage=5).open_position("long", 10000, 1000)
        with self.assertRaises(ValueError):
            self.make_engine(leverage=51).open_position("long", 10000, 1000)
        self.make_engine(leverage=50).open_position("long", 10000, 1000)

    def test_one_position_and_five_percent_margin_allocation(self):
        engine = self.make_engine()
        engine.open_position("long", 10000, 1000)
        with self.assertRaises(RuntimeError):
            engine.open_position("short", 10000, 1060)
        with self.assertRaises(ValueError):
            self.make_engine(margin_per_trade_sats=251).open_position("long", 10000, 1000)

    def test_rejects_trade_whose_stop_risk_exceeds_five_percent_equity(self):
        engine = self.make_engine(leverage=50, stop_pct=0.03, take_profit_pct=0.04)
        with self.assertRaises(ValueError):
            engine.open_position("long", 10000, 1000)

    def test_liquidation_price_matches_inverse_contract_formula(self):
        position = self.make_engine().open_position("long", 10000, 1000)
        expected = 1 / (1 / 10000 + (250 / 100_000_000) / 0.25)
        self.assertAlmostEqual(position.liquidation_price, expected)

    def test_stop_has_priority_when_stop_and_target_touch_same_candle(self):
        engine = self.make_engine()
        engine.open_position("long", 10000, 1000)
        trade = engine.on_candle({
            "timestamp": 1060, "open": 10000, "high": 10200,
            "low": 9900, "close": 10100, "volume": 1,
        })
        self.assertEqual(trade.reason, "stop_loss")

    def test_daily_loss_limit_halts_new_positions(self):
        engine = self.make_engine(max_daily_loss_pct=0.01)
        engine.open_position("long", 10000, 1000)
        engine.close_position(9000, 1060, "test_loss")
        self.assertTrue(engine.halted)
        with self.assertRaises(RuntimeError):
            engine.open_position("long", 10000, 1120)


if __name__ == "__main__":
    unittest.main()
