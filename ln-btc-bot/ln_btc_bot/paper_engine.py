"""Research-grade PAPER trading core. No exchange connectivity or live order routing."""
from __future__ import annotations
from dataclasses import dataclass, asdict
from typing import Literal

Side = Literal["long", "short"]

@dataclass(frozen=True)
class Candle:
    timestamp: int
    open: float
    high: float
    low: float
    close: float

@dataclass
class Position:
    side: Side
    entry: float
    quantity: float
    leverage: float
    stop: float
    take_profit: float
    opened_at: int
    margin: float

@dataclass
class ClosedTrade:
    side: Side
    entry: float
    exit: float
    quantity: float
    pnl: float
    reason: str
    opened_at: int
    closed_at: int

@dataclass
class BotConfig:
    starting_balance: float = 10000.0
    margin_per_trade: float = 100.0
    leverage: float = 5.0
    stop_pct: float = 0.005
    take_profit_pct: float = 0.01
    max_open_positions: int = 1
    max_daily_loss: float = 15.0
    fee_rate: float = 0.0006

class PaperEngine:
    """Simulated spot-price PnL with configurable leverage; never sends exchange orders."""
    def __init__(self, config: BotConfig | None = None):
        self.config = config or BotConfig()
        self.balance = self.config.starting_balance
        self.position: Position | None = None
        self.trades: list[ClosedTrade] = []
        self.day_key: int | None = None
        self.daily_realized = 0.0
        self.halted = False

    @staticmethod
    def ema(values: list[float], period: int) -> list[float]:
        if period < 1:
            raise ValueError("period must be >= 1")
        if not values:
            return []
        alpha = 2 / (period + 1)
        out = [values[0]]
        for value in values[1:]:
            out.append(alpha * value + (1 - alpha) * out[-1])
        return out

    def signal(self, candles: list[Candle]) -> Side | None:
        """Candidate: EMA trend filter + close breakout of prior 3 bars.
        Uses only closed candles; this is a hypothesis, not a validated edge.
        """
        if len(candles) < 52:
            return None
        closes = [c.close for c in candles]
        e20, e50 = self.ema(closes, 20), self.ema(closes, 50)
        last = candles[-1]
        prior = candles[-4:-1]
        prev_high = max(c.high for c in prior)
        prev_low = min(c.low for c in prior)
        if e20[-1] > e50[-1] and last.close > e20[-1] and last.close > prev_high:
            return "long"
        if e20[-1] < e50[-1] and last.close < e20[-1] and last.close < prev_low:
            return "short"
        return None

    def open_position(self, side: Side, price: float, timestamp: int) -> Position:
        if self.halted:
            raise RuntimeError("daily risk limit reached; engine halted")
        if self.position is not None:
            raise RuntimeError("position already open")
        c = self.config
        if price <= 0 or c.margin_per_trade <= 0 or c.leverage < 1:
            raise ValueError("price, margin and leverage must be positive")
        if c.stop_pct <= 0 or c.take_profit_pct <= 0:
            raise ValueError("stop and take-profit percentages must be positive")
        notional = c.margin_per_trade * c.leverage
        qty = notional / price
        stop = price * (1 - c.stop_pct if side == "long" else 1 + c.stop_pct)
        target = price * (1 + c.take_profit_pct if side == "long" else 1 - c.take_profit_pct)
        self.position = Position(side, price, qty, c.leverage, stop, target, timestamp, c.margin_per_trade)
        return self.position

    def on_price(self, price: float, timestamp: int) -> ClosedTrade | None:
        pos = self.position
        if pos is None:
            return None
        if price <= 0:
            raise ValueError("price must be positive")
        reason = None
        # Stop has priority if price crosses both levels in a single observed tick.
        if pos.side == "long":
            if price <= pos.stop: reason = "stop_loss"
            elif price >= pos.take_profit: reason = "take_profit"
            gross = (price - pos.entry) * pos.quantity
        else:
            if price >= pos.stop: reason = "stop_loss"
            elif price <= pos.take_profit: reason = "take_profit"
            gross = (pos.entry - price) * pos.quantity
        if reason is None:
            return None
        fees = (pos.entry * pos.quantity + price * pos.quantity) * self.config.fee_rate
        pnl = gross - fees
        trade = ClosedTrade(pos.side, pos.entry, price, pos.quantity, pnl, reason, pos.opened_at, timestamp)
        self.trades.append(trade)
        self.balance += pnl
        self.position = None
        day = timestamp // 86400
        if self.day_key != day:
            self.day_key, self.daily_realized = day, 0.0
        self.daily_realized += pnl
        if self.daily_realized <= -abs(self.config.max_daily_loss):
            self.halted = True
        return trade

    def state(self) -> dict:
        return {
            "mode": "PAPER",
            "live_orders_enabled": False,
            "balance": self.balance,
            "daily_realized_pnl": self.daily_realized,
            "halted": self.halted,
            "position": asdict(self.position) if self.position else None,
            "closed_trades": [asdict(t) for t in self.trades],
        }
