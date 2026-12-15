import unittest

from ln_btc_bot.q_learning import QLearningAgent, chronological_split


def sample_candles(n=180):
    rows = []
    price = 50000.0
    for i in range(n):
        drift = 0.0008 if (i // 30) % 2 == 0 else -0.0007
        price *= 1.0 + drift + ((i % 5) - 2) * 0.00003
        rows.append({"open": price, "high": price * 1.001,
                     "low": price * 0.999, "close": price, "volume": 1.0})
    return rows


class QLearningTests(unittest.TestCase):
    def test_training_and_evaluation_are_finite(self):
        train, test = chronological_split(sample_candles())
        agent = QLearningAgent(seed=7)
        report = agent.train(train, episodes=5)
        result = agent.evaluate(test)
        self.assertGreater(report["states_learned"], 0)
        self.assertTrue(-100.0 <= result["net_return_pct"] < 10000.0)
        self.assertGreaterEqual(result["trades"], 0)

    def test_split_is_chronological_and_keeps_warmup(self):
        candles = sample_candles()
        train, test = chronological_split(candles)
        cut = int(len(candles) * 0.7)
        self.assertEqual(train[-1]["close"], candles[cut - 1]["close"])
        self.assertEqual(test[21]["close"], candles[cut]["close"])
        self.assertEqual(len(test), len(candles) - cut + 21)

    def test_short_data_rejected(self):
        with self.assertRaises(ValueError):
            QLearningAgent().train(sample_candles(20))


if __name__ == "__main__":
    unittest.main()
