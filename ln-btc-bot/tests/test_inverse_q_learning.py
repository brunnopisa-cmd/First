import unittest

from ln_btc_bot.q_learning import QLearningAgent


class InverseQLearningTests(unittest.TestCase):
    def test_inverse_reward_long_and_short(self):
        long_reward = QLearningAgent.inverse_reward(1, 10000, 10100, 0, 10, 0)
        short_reward = QLearningAgent.inverse_reward(-1, 10000, 9900, 0, 10, 0)
        self.assertGreater(long_reward, 0)
        self.assertGreater(short_reward, 0)

    def test_inverse_reward_charges_leveraged_turnover_fees(self):
        reward = QLearningAgent.inverse_reward(1, 10000, 10000, 1, 10, 0.001)
        self.assertAlmostEqual(reward, -0.01)

    def test_state_for_requires_closed_candle_warmup(self):
        agent = QLearningAgent()
        with self.assertRaises(ValueError):
            agent.state_for([{"close": 100.0}] * 20, 0)
        state = agent.state_for([{"close": 100.0 + i} for i in range(21)], 1)
        self.assertEqual(len(state), 4)
        self.assertEqual(state[-1], 1)


if __name__ == "__main__":
    unittest.main()
