"""Isolated candidate scalping motor. Signals and risk sizing only; never routes orders.

Designed for completed 1-minute candles. Not connected to the live monitor or exchange.
"""
from dataclasses import dataclass
from math import isfinite


def ema(values, period):
    if len(values) < period:
        return None
    alpha = 2.0 / (period + 1)
    value = float(values[0])
    for item in values[1:]:
        value = alpha * float(item) + (1 - alpha) * value
    return value


def rsi(values, period=14):
    if len(values) <= period:
        return None
    changes = [float(values[i]) - float(values[i-1]) for i in range(1, len(values))]
    gains = sum(max(x, 0.0) for x in changes[-period:]) / period
    losses = sum(max(-x, 0.0) for x in changes[-period:]) / period
    if losses == 0:
        return 100.0 if gains else 50.0
    rs = gains / losses
    return 100.0 - (100.0 / (1.0 + rs))


def atr(candles, period=14):
    if len(candles) <= period:
        return None
    ranges = []
    for i in range(1, len(candles)):
        bar, prev = candles[i], candles[i-1]
        ranges.append(max(float(bar.high)-float(bar.low),
                          abs(float(bar.high)-float(prev.close)),
                          abs(float(bar.low)-float(prev.close))))
    return sum(ranges[-period:]) / period


def evaluate_scalp(completed_candles):
    """Use the separately tested multi-timeframe candidate signal engine."""
    from scalping_engine_candidate import evaluate_candidate
    return evaluate_candidate(completed_candles)


@dataclass(frozen=True)
class RiskDecision:
    allowed: bool
    reason: str
    quantity_usd: float = 0.0
    margin_usd: float = 0.0
    risk_budget_usd: float = 0.0
    leverage: float = 10.0


def size_position(*, equity_sats, baseline_sats, available_sats, entry_price,
                  stop_distance, leverage=10.0, fee_rate=0.001,
                  slippage_rate=0.0005, max_trade_risk=0.05,
                  max_drawdown=0.20):
    """Conservative inverse-contract sizing with hard bankroll loss limits.

    Risk estimate includes stop move, two taker fees and round-trip slippage.
    The output is a candidate size only; it does not submit an order.
    """
    vals = (equity_sats, baseline_sats, available_sats, entry_price,
            stop_distance, leverage, fee_rate, slippage_rate)
    if not all(isfinite(float(x)) for x in vals):
        return RiskDecision(False, "Non-finite risk input")
    if min(equity_sats, baseline_sats, available_sats, entry_price, stop_distance) <= 0:
        return RiskDecision(False, "Equity, price and stop must be positive")
    if not 10.0 <= float(leverage) <= 50.0:
        return RiskDecision(False, "Leverage must be between 10x and 50x")
    if not 0 < max_trade_risk <= 0.05 or not 0 < max_drawdown <= 0.20:
        return RiskDecision(False, "Risk policy cannot exceed 5% per trade / 20% drawdown")
    if equity_sats <= baseline_sats * (1.0 - max_drawdown):
        return RiskDecision(False, "Cumulative drawdown limit reached")
    price_move = stop_distance / entry_price
    estimated_cost = price_move + (2.0 * fee_rate) + (2.0 * slippage_rate)
    if estimated_cost <= 0:
        return RiskDecision(False, "Invalid stop/cost model")
    equity_usd = equity_sats / 100_000_000.0 * entry_price
    available_usd = available_sats / 100_000_000.0 * entry_price
    risk_budget = equity_usd * max_trade_risk
    notional = risk_budget / estimated_cost
    margin = notional / float(leverage)
    if margin > available_usd:
        return RiskDecision(False, "Insufficient available margin for risk-sized position",
                            leverage=float(leverage), risk_budget_usd=risk_budget)
    return RiskDecision(True, "Risk-sized candidate; paper validation only",
                        quantity_usd=notional, margin_usd=margin,
                        risk_budget_usd=risk_budget, leverage=float(leverage))


class QLearningSelector:
    """Small tabular selector for offline/PAPER rewards only.

    It cannot alter risk limits, leverage, size, or authorize order execution.
    """
    def __init__(self, actions=("trend_pullback", "breakout", "mean_reversion"),
                 alpha=0.1, gamma=0.9, epsilon=0.1):
        self.actions = tuple(actions)
        self.alpha, self.gamma, self.epsilon = alpha, gamma, epsilon
        self.q = {}

    def update(self, state, action, reward, next_state):
        if action not in self.actions:
            raise ValueError("Unknown strategy action")
        key = (str(state), action)
        old = self.q.get(key, 0.0)
        future = max((self.q.get((str(next_state), a), 0.0)
                      for a in self.actions), default=0.0)
        self.q[key] = old + self.alpha * (float(reward) + self.gamma * future - old)

    def choose(self, state):
        # Deterministic exploitation for reproducible tests. Exploration is
        # deliberately disabled until an offline experiment supplies a seed.
        return max(self.actions, key=lambda a: self.q.get((str(state), a), 0.0))