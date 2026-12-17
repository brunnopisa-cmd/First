"""Closed-candle online Q-learning loop for inverse BTC/USD PAPER trading."""
from __future__ import annotations

from typing import Any

from .inverse_paper_engine import InversePaperEngine
from .q_learning import QLearningAgent


class ClosedCandleGate:
    """Only emits a candle after a later candle timestamp proves it closed."""

    def __init__(self) -> None:
        self._current: dict[str, Any] | None = None

    def push(self, candle: dict[str, Any]) -> dict[str, Any] | None:
        timestamp = int(candle["timestamp"])
        if timestamp <= 0:
            raise ValueError("candle timestamp must be positive")
        if self._current is None:
            self._current = dict(candle)
            return None
        current_timestamp = int(self._current["timestamp"])
        if timestamp < current_timestamp:
            return None
        if timestamp == current_timestamp:
            self._current = dict(candle)
            return None
        closed = self._current
        self._current = dict(candle)
        return closed


class PaperRuntime:
    """Online Q-learning with one inverse PAPER position and a five-minute cap."""

    def __init__(
        self,
        engine: InversePaperEngine | None = None,
        agent: QLearningAgent | None = None,
        warmup_candles: int = 30,
        max_holding_seconds: int = 300,
        explore: bool = True,
    ) -> None:
        if warmup_candles < 21 or max_holding_seconds <= 0:
            raise ValueError("warmup must be >=21 candles and max holding time positive")
        self.engine = engine or InversePaperEngine()
        self.agent = agent or QLearningAgent(
            fee_rate=self.engine.config.fee_rate,
            leverage=self.engine.config.leverage,
        )
        self.warmup_candles = warmup_candles
        self.max_holding_seconds = max_holding_seconds
        self.explore = explore
        self.candles: list[dict[str, Any]] = []
        self.last_timestamp: int | None = None
        self._pending: dict[str, Any] | None = None

    def _position(self) -> int:
        if self.engine.position is None:
            return 0
        return 1 if self.engine.position.side == "long" else -1

    def on_closed_candle(self, candle: dict[str, Any]) -> dict[str, Any] | None:
        timestamp = int(candle["timestamp"])
        close = float(candle["close"])
        if timestamp <= 0 or close <= 0:
            raise ValueError("closed candle requires positive timestamp and close")
        if self.last_timestamp is not None and timestamp <= self.last_timestamp:
            return None
        high, low = float(candle["high"]), float(candle["low"])
        if low <= 0 or high < low or high < close or low > close:
            raise ValueError("invalid completed OHLC candle")

        self.last_timestamp = timestamp
        self.candles.append(dict(candle))
        closed_trade = self.engine.on_candle(candle)
        if closed_trade is None and self.engine.position is not None:
            if timestamp - self.engine.position.opened_at >= self.max_holding_seconds:
                closed_trade = self.engine.close_position(close, timestamp, "max_holding_time")

        position_now = self._position()
        if self._pending is not None:
            pending = self._pending
            next_state = self.agent.state_for(self.candles, position_now)
            reward = self.agent.inverse_reward(
                pending["action"], pending["close"], close, pending["turnover"],
                self.engine.config.leverage, self.engine.config.fee_rate,
            )
            self.agent.update(pending["state"], pending["action"], reward, next_state)

        if len(self.candles) < self.warmup_candles:
            return {
                "mode": "PAPER", "live_orders_enabled": False,
                "action": "warmup", "candles_seen": len(self.candles),
                "closed_trade": closed_trade,
            }

        state = self.agent.state_for(self.candles, position_now)
        requested_action = int(self.agent.act(state, explore=self.explore))
        if requested_action not in (-1, 0, 1):
            raise ValueError("Q-learning action must be -1, 0, or 1")
        previous_action = position_now
        just_closed = closed_trade is not None

        if requested_action == 0 and self.engine.position is not None:
            closed_trade = self.engine.close_position(close, timestamp, "agent_flat")
            just_closed = True
        elif requested_action != 0:
            side = "long" if requested_action == 1 else "short"
            if self.engine.position is not None and self.engine.position.side != side:
                closed_trade = self.engine.close_position(close, timestamp, "agent_reverse")
                just_closed = True
            elif self.engine.position is None and not just_closed:
                try:
                    self.engine.open_position(side, close, timestamp)
                except (ValueError, RuntimeError) as exc:
                    error = str(exc)
                else:
                    error = None
            else:
                error = None
        else:
            error = None

        actual_action = self._position()
        turnover = abs(actual_action - previous_action)
        self._pending = {
            "state": state,
            "action": actual_action,
            "close": close,
            "turnover": turnover,
        }
        if hasattr(self.agent, "epsilon"):
            self.agent.epsilon = max(self.agent.epsilon_min, self.agent.epsilon * self.agent.epsilon_decay)

        return {
            "mode": "PAPER",
            "live_orders_enabled": False,
            "action": "long" if actual_action == 1 else ("short" if actual_action == -1 else "flat"),
            "requested_action": requested_action,
            "candles_seen": len(self.candles),
            "closed_trade": closed_trade,
            "error": locals().get("error"),
            "state_count": len(getattr(self.agent, "q", {})),
        }

    def metrics(self) -> dict[str, Any]:
        trades = self.engine.trades
        wins = [trade for trade in trades if trade.net_pnl_sats > 0]
        losses = [trade for trade in trades if trade.net_pnl_sats < 0]
        gross_profit = sum(trade.net_pnl_sats for trade in wins)
        gross_loss = abs(sum(trade.net_pnl_sats for trade in losses))
        return {
            "mode": "PAPER",
            "live_orders_enabled": False,
            "closed_trades": len(trades),
            "wins": len(wins),
            "losses": len(losses),
            "win_rate_pct": len(wins) / len(trades) * 100 if trades else 0.0,
            "net_pnl_sats": sum(trade.net_pnl_sats for trade in trades),
            "profit_factor": gross_profit / gross_loss if gross_loss else None,
            "balance_sats": self.engine.balance_sats,
            "halted": self.engine.halted,
            "evaluation_ready": len(trades) >= 100,
        }
