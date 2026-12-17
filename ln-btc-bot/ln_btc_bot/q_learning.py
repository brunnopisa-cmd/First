"""Tabular Q-learning agent for inverse BTC/USD PAPER experiments.

Actions are target exposures: -1 (short), 0 (flat), +1 (long).
Rewards use the inverse-contract BTC return and charge fees per exposure change.
No live order routing or account connectivity exists in this module.
"""
from __future__ import annotations

import math
import random
from collections import defaultdict
from typing import Mapping, Sequence

Candle = Mapping[str, float]
State = tuple[int, int, int, int]
ACTIONS = (-1, 0, 1)


def _ema(values: Sequence[float], period: int) -> list[float]:
    alpha = 2.0 / (period + 1.0)
    out = [values[0]]
    for value in values[1:]:
        out.append(alpha * value + (1.0 - alpha) * out[-1])
    return out


def _features(candles: Sequence[Candle], index: int, position: int) -> State:
    closes = [float(c["close"]) for c in candles[: index + 1]]
    fast = _ema(closes, 8)[-1]
    slow = _ema(closes, 21)[-1]
    trend = (fast / slow - 1.0) if slow else 0.0
    momentum = closes[-1] / closes[max(0, len(closes) - 4)] - 1.0
    window = closes[max(0, len(closes) - 11):]
    returns = [window[i] / window[i - 1] - 1.0 for i in range(1, len(window)) if window[i - 1]]
    volatility = math.sqrt(sum(r * r for r in returns) / len(returns)) if returns else 0.0
    trend_bin = -1 if trend < -0.0005 else (1 if trend > 0.0005 else 0)
    momentum_bin = -1 if momentum < -0.001 else (1 if momentum > 0.001 else 0)
    volatility_bin = 1 if volatility > 0.002 else 0
    return trend_bin, momentum_bin, volatility_bin, position


class QLearningAgent:
    """Small, explainable tabular agent; intended for research, not live trading."""

    def __init__(
        self,
        learning_rate: float = 0.08,
        discount: float = 0.90,
        epsilon: float = 0.25,
        epsilon_min: float = 0.03,
        epsilon_decay: float = 0.995,
        fee_rate: float = 0.0006,
        leverage: float = 10.0,
        seed: int = 42,
    ) -> None:
        if not 0 < learning_rate <= 1 or not 0 <= discount <= 1:
            raise ValueError("learning_rate must be in (0,1] and discount in [0,1]")
        if fee_rate < 0 or leverage <= 0:
            raise ValueError("fee_rate must be non-negative and leverage positive")
        if not 0 <= epsilon <= 1 or not 0 <= epsilon_min <= epsilon or not 0 < epsilon_decay <= 1:
            raise ValueError("invalid exploration schedule")
        self.alpha = learning_rate
        self.gamma = discount
        self.epsilon = epsilon
        self.epsilon_min = epsilon_min
        self.epsilon_decay = epsilon_decay
        self.fee_rate = fee_rate
        self.leverage = leverage
        self.rng = random.Random(seed)
        self.q: dict[State, dict[int, float]] = defaultdict(lambda: {a: 0.0 for a in ACTIONS})

    @staticmethod
    def inverse_reward(
        action: int, current: float, following: float, turnover: float,
        leverage: float, fee_rate: float,
    ) -> float:
        """Return on margin for inverse BTCUSD: side * leverage * (1-entry/exit)."""
        if action not in ACTIONS or current <= 0 or following <= 0:
            raise ValueError("invalid action or price for inverse reward")
        if turnover < 0 or leverage <= 0 or fee_rate < 0:
            raise ValueError("invalid turnover, leverage, or fee rate")
        return leverage * action * (1.0 - current / following) - turnover * leverage * fee_rate

    def state_for(self, candles: Sequence[Candle], position: int) -> State:
        if len(candles) < 21:
            raise ValueError("at least 21 closed candles are required")
        if position not in ACTIONS:
            raise ValueError("position must be -1, 0, or 1")
        return _features(candles, len(candles) - 1, position)

    def act(self, state: State, explore: bool = False) -> int:
        if explore and self.rng.random() < self.epsilon:
            return self.rng.choice(ACTIONS)
        values = self.q[state]
        best = max(values.values())
        return next(a for a in (0, 1, -1) if values[a] == best)

    def update(self, state: State, action: int, reward: float, next_state: State) -> None:
        old = self.q[state][action]
        future = max(self.q[next_state].values())
        self.q[state][action] = old + self.alpha * (reward + self.gamma * future - old)

    def train(self, candles: Sequence[Candle], episodes: int = 20) -> dict[str, float]:
        if episodes < 1:
            raise ValueError("episodes must be at least 1")
        if len(candles) < 30:
            raise ValueError("at least 30 candles are required")
        rewards: list[float] = []
        for _ in range(episodes):
            position = 0
            total = 0.0
            for i in range(21, len(candles) - 1):
                state = _features(candles, i, position)
                action = self.act(state, explore=True)
                current = float(candles[i]["close"])
                following = float(candles[i + 1]["close"])
                if current <= 0 or following <= 0:
                    raise ValueError("candle close prices must be positive")
                turnover = abs(action - position)
                reward = self.inverse_reward(action, current, following, turnover, self.leverage, self.fee_rate)
                next_state = _features(candles, i + 1, action)
                self.update(state, action, reward, next_state)
                total += reward
                position = action
            total -= abs(position) * self.leverage * self.fee_rate
            rewards.append(total)
            self.epsilon = max(self.epsilon_min, self.epsilon * self.epsilon_decay)
        return {
            "episodes": float(episodes),
            "mean_episode_reward": sum(rewards) / len(rewards),
            "epsilon": self.epsilon,
            "states_learned": float(len(self.q)),
        }

    def evaluate(self, candles: Sequence[Candle]) -> dict[str, float]:
        """Greedy chronological evaluation; caller must pass unseen later candles."""
        if len(candles) < 30:
            raise ValueError("at least 30 candles are required")
        position = 0
        equity = 1.0
        trades = wins = 0
        trade_return = 0.0
        trade_open = False
        for i in range(21, len(candles) - 1):
            state = _features(candles, i, position)
            action = self.act(state, explore=False)
            current = float(candles[i]["close"])
            following = float(candles[i + 1]["close"])
            if current <= 0 or following <= 0:
                raise ValueError("candle close prices must be positive")
            turnover = abs(action - position)
            net = self.inverse_reward(action, current, following, turnover, self.leverage, self.fee_rate)
            equity *= max(0.0, 1.0 + net)
            if action != position:
                if trade_open:
                    trades += 1
                    wins += int(trade_return > 0)
                trade_open = action != 0
                trade_return = 0.0
            if trade_open:
                trade_return += net
            position = action
        if position:
            equity *= max(0.0, 1.0 - self.leverage * self.fee_rate)
            trades += 1
            wins += int(trade_return - self.leverage * self.fee_rate > 0)
        return {
            "net_return_pct": (equity - 1.0) * 100.0,
            "trades": float(trades),
            "win_rate_pct": (wins / trades * 100.0) if trades else 0.0,
            "ending_equity": equity,
        }


def chronological_split(candles: Sequence[Candle], train_fraction: float = 0.7) -> tuple[list[Candle], list[Candle]]:
    """Split chronologically; never shuffle market candles."""
    if not 0.5 <= train_fraction < 1.0:
        raise ValueError("train_fraction must be in [0.5, 1)")
    cut = int(len(candles) * train_fraction)
    if cut < 30 or len(candles) - cut < 30:
        raise ValueError("both train and test partitions need at least 30 candles")
    return list(candles[:cut]), list(candles[cut - 21:])
