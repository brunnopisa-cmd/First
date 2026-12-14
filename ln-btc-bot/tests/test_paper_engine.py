import unittest
from ln_btc_bot.paper_engine import BotConfig, Candle, PaperEngine

class EngineTests(unittest.TestCase):
    def test_ema(self):
        self.assertEqual(PaperEngine.ema([1, 2, 3], 1), [1, 2, 3])

    def test_long_take_profit_and_fees(self):
        engine = PaperEngine(BotConfig(margin_per_trade=100, leverage=2, stop_pct=.01, take_profit_pct=.02, fee_rate=0))
        pos = engine.open_position("long", 100, 1000)
        self.assertAlmostEqual(pos.quantity, 2)
        trade = engine.on_price(102, 1100)
        self.assertEqual(trade.reason, "take_profit")
        self.assertAlmostEqual(trade.pnl, 4)
        self.assertIsNone(engine.position)

    def test_short_stop_loss(self):
        engine = PaperEngine(BotConfig(margin_per_trade=100, leverage=1, stop_pct=.01, take_profit_pct=.02, fee_rate=0))
        engine.open_position("short", 100, 1000)
        trade = engine.on_price(101, 1100)
        self.assertEqual(trade.reason, "stop_loss")
        self.assertAlmostEqual(trade.pnl, -1)

    def test_daily_loss_halts(self):
        engine = PaperEngine(BotConfig(margin_per_trade=100, leverage=10, stop_pct=.01, take_profit_pct=.02, fee_rate=0, max_daily_loss=5))
        engine.open_position("long", 100, 1000)
        trade = engine.on_price(99, 2000)
        self.assertLessEqual(engine.daily_realized, -5)
        self.assertTrue(engine.halted)
        with self.assertRaises(RuntimeError):
            engine.open_position("long", 100, 3000)

    def test_no_signal_on_short_history(self):
        candles = [Candle(i, 100, 101, 99, 100) for i in range(20)]
        self.assertIsNone(PaperEngine().signal(candles))

if __name__ == "__main__":
    unittest.main()
