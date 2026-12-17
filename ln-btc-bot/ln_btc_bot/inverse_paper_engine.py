"""PAPER accounting for LN Markets inverse BTC/USD perpetual contracts.

P&L and margin formulas follow the official LN Markets inverse-perpetual
contract specification. This module never connects to an account or sends orders.
"""
from __future__ import annotations

from dataclasses import dataclass

SATOSHIS_PER_BTC = 100_000_000


@dataclass(frozen=True)
class InverseBotConfig:
    starting_balance_sats: float = 5_000
    margin_per_trade_sats: float = 250
    leverage: float = 10
    stop_pct: float = 0.005
    take_profit_pct: float = 0.01
    fee_rate: float = 0.001
    max_margin_pct: float = 0.05
    max_trade_loss_pct: float = 0.05
    max_daily_loss_pct: float = 0.20


@dataclass
class InversePosition:
    side: str
    entry_price: float
    quantity_usd: float
    margin_sats: float
    leverage: float
    stop_price: float
    take_profit_price: float
    liquidation_price: float | None
    opened_at: int
    opening_fee_sats: float


@dataclass
class InverseClosedTrade:
    side: str
    entry_price: float
    exit_price: float
    quantity_usd: float
    gross_pnl_sats: float
    fees_sats: float
    net_pnl_sats: float
    reason: str
    opened_at: int
    closed_at: int


class InversePaperEngine:
    """Single-position inverse BTC/USD PAPER engine; all balances are in sats."""

    def __init__(self, config: InverseBotConfig | None = None):
        self.config = config or InverseBotConfig()
        self._validate_config()
        self.balance_sats = float(self.config.starting_balance_sats)
        self.position: InversePosition | None = None
        self.trades: list[InverseClosedTrade] = []
        self.daily_realized_sats = 0.0
        self.day_key: int | None = None
        self.halted = False

    def _validate_config(self) -> None:
        c = self.config
        if c.starting_balance_sats <= 0 or c.margin_per_trade_sats <= 0:
            raise ValueError("starting balance and margin must be positive")
        if not 10 <= c.leverage <= 50:
            raise ValueError("PAPER leverage must be between 10x and 50x")
        if c.margin_per_trade_sats > c.starting_balance_sats * c.max_margin_pct:
            raise ValueError("trade margin exceeds configured account allocation")
        if c.stop_pct <= 0 or c.take_profit_pct <= 0 or c.fee_rate < 0:
            raise ValueError("invalid stop, take-profit, or fee rate")
        for value in (c.max_margin_pct, c.max_trade_loss_pct, c.max_daily_loss_pct):
            if not 0 < value <= 1:
                raise ValueError("risk percentages must be in (0, 1]")

    @staticmethod
    def _gross_pnl(side: str, quantity_usd: float, entry: float, exit_price: float) -> float:
        if side == "long":
            return quantity_usd * (1 / entry - 1 / exit_price) * SATOSHIS_PER_BTC
        return quantity_usd * (1 / exit_price - 1 / entry) * SATOSHIS_PER_BTC

    def _fees(self, quantity_usd: float, entry: float, exit_price: float) -> float:
        return (quantity_usd / entry + quantity_usd / exit_price) * self.config.fee_rate * SATOSHIS_PER_BTC

    def open_position(self, side: str, price: float, timestamp: int) -> InversePosition:
        if self.halted:
            raise RuntimeError("daily risk limit reached; engine halted")
        if self.position is not None:
            raise RuntimeError("one-position limit reached")
        if side not in ("long", "short") or price <= 0:
            raise ValueError("side must be long/short and price must be positive")
        c = self.config
        if c.margin_per_trade_sats > self.balance_sats:
            raise ValueError("insufficient PAPER balance for margin")
        margin_btc = c.margin_per_trade_sats / SATOSHIS_PER_BTC
        quantity = margin_btc * c.leverage * price
        stop = price * (1 - c.stop_pct if side == "long" else 1 + c.stop_pct)
        target = price * (1 + c.take_profit_pct if side == "long" else 1 - c.take_profit_pct)
        liquidation_denominator = (1 / price + margin_btc / quantity) if side == "long" else (1 / price - margin_btc / quantity)
        liquidation = 1 / liquidation_denominator if liquidation_denominator > 0 else None
        projected_gross = self._gross_pnl(side, quantity, price, stop)
        projected_fees = self._fees(quantity, price, stop)
        projected_loss = max(0.0, -projected_gross) + projected_fees
        if projected_loss > self.balance_sats * c.max_trade_loss_pct:
            raise ValueError("stop-loss risk exceeds configured per-trade account risk")
        opening_fee = quantity / price * c.fee_rate * SATOSHIS_PER_BTC
        self.position = InversePosition(
            side, price, quantity, c.margin_per_trade_sats, c.leverage,
            stop, target, liquidation, int(timestamp), opening_fee,
        )
        return self.position

    def close_position(self, exit_price: float, timestamp: int, reason: str) -> InverseClosedTrade:
        pos = self.position
        if pos is None:
            raise RuntimeError("no open PAPER position")
        if exit_price <= 0:
            raise ValueError("exit price must be positive")
        gross = self._gross_pnl(pos.side, pos.quantity_usd, pos.entry_price, exit_price)
        fees = self._fees(pos.quantity_usd, pos.entry_price, exit_price)
        trade = InverseClosedTrade(
            pos.side, pos.entry_price, exit_price, pos.quantity_usd,
            gross, fees, gross - fees, reason, pos.opened_at, int(timestamp),
        )
        self.trades.append(trade)
        self.balance_sats += trade.net_pnl_sats
        self.position = None
        day = int(timestamp) // 86400
        if self.day_key != day:
            self.day_key, self.daily_realized_sats = day, 0.0
        self.daily_realized_sats += trade.net_pnl_sats
        daily_limit = self.config.starting_balance_sats * self.config.max_daily_loss_pct
        if self.daily_realized_sats <= -daily_limit:
            self.halted = True
        if self.balance_sats <= 0:
            self.halted = True
        return trade

    def on_candle(self, candle: dict) -> InverseClosedTrade | None:
        """Resolve SL/TP/liquidation from one completed OHLC candle, stop first."""
        pos = self.position
        if pos is None:
            return None
        high, low = float(candle["high"]), float(candle["low"])
        timestamp = int(candle["timestamp"])
        if high < low or low <= 0:
            raise ValueError("invalid candle range")
        if pos.side == "long":
            if low <= pos.stop_price:
                return self.close_position(pos.stop_price, timestamp, "stop_loss")
            if pos.liquidation_price is not None and low <= pos.liquidation_price:
                return self.close_position(pos.liquidation_price, timestamp, "liquidation")
            if high >= pos.take_profit_price:
                return self.close_position(pos.take_profit_price, timestamp, "take_profit")
        else:
            if high >= pos.stop_price:
                return self.close_position(pos.stop_price, timestamp, "stop_loss")
            if pos.liquidation_price is not None and high >= pos.liquidation_price:
                return self.close_position(pos.liquidation_price, timestamp, "liquidation")
            if low <= pos.take_profit_price:
                return self.close_position(pos.take_profit_price, timestamp, "take_profit")
        return None

    def state(self) -> dict:
        return {
            "mode": "PAPER",
            "live_orders_enabled": False,
            "balance_sats": self.balance_sats,
            "daily_realized_sats": self.daily_realized_sats,
            "halted": self.halted,
            "position": vars(self.position) if self.position else None,
            "closed_trades": [vars(trade) for trade in self.trades],
        }
