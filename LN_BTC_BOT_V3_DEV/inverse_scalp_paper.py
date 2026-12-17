"""Inverse-contract 1m PAPER lifecycle for LN Markets BTC/USD.

Entries are queued on a completed signal candle and filled at the next candle
open. This module never creates an exchange client or submits an order.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime
from typing import Any

from lnm_contract import (
    closing_fee_sats,
    inverse_pnl_sats,
    liquidation_price,
    opening_fee_sats,
)
from live_execution import size_inverse_order


@dataclass(frozen=True)
class ScalpPaperConfig:
    starting_balance_sats: float = 5_000
    leverage: float = 10
    fee_rate: float = 0.001
    slippage_rate: float = 0.0005
    max_risk_per_trade: float = 0.05
    max_drawdown: float = 0.20
    max_margin_fraction: float = 0.70
    max_hold_bars: int = 5

    def validate(self) -> None:
        if self.starting_balance_sats <= 0:
            raise ValueError("starting PAPER balance must be positive")
        if not 10 <= self.leverage <= 50:
            raise ValueError("PAPER leverage must be between 10x and 50x")
        if not 0 < self.max_risk_per_trade <= 0.05:
            raise ValueError("per-trade risk cannot exceed 5%")
        if not 0 < self.max_drawdown <= 0.20:
            raise ValueError("drawdown cannot exceed 20%")
        if not 0 < self.max_margin_fraction <= 0.70:
            raise ValueError("margin allocation cannot exceed 70%")
        if self.fee_rate < 0 or self.slippage_rate < 0:
            raise ValueError("fees and slippage must be non-negative")
        if self.max_hold_bars < 1:
            raise ValueError("max_hold_bars must be positive")


@dataclass
class ScalpPaperPosition:
    side: str
    entry_price: float
    quantity_usd: float
    margin_sats: float
    stop_price: float
    target_price: float
    liquidation_price: float
    opening_fee_sats: float
    closing_fee_reserve_sats: float
    opened_at: int
    bars_held: int = 0


@dataclass
class ScalpPaperTrade:
    side: str
    entry_price: float
    exit_price: float
    quantity_usd: float
    gross_pnl_sats: float
    opening_fee_sats: float
    closing_fee_sats: float
    net_pnl_sats: float
    reason: str
    opened_at: int
    closed_at: int
    bars_held: int


class InverseScalpPaper:
    """One-position inverse PAPER ledger for the 1m scalp candidate."""

    def __init__(self, config: ScalpPaperConfig | None = None):
        self.config = config or ScalpPaperConfig()
        self.config.validate()
        self.baseline_sats = float(self.config.starting_balance_sats)
        self.free_balance_sats = self.baseline_sats
        self.peak_equity_sats = self.baseline_sats
        self.max_drawdown_pct = 0.0
        self.position: ScalpPaperPosition | None = None
        self.pending_signal: dict[str, Any] | None = None
        self.trades: list[ScalpPaperTrade] = []
        self.last_bar_timestamp: int | None = None
        self.paused = False
        self.halted = False
        self.last_error: str | None = None

    @staticmethod
    def _get(value: Any, key: str) -> Any:
        return value.get(key) if isinstance(value, dict) else getattr(value, key)

    @classmethod
    def _timestamp(cls, bar: Any) -> int:
        value = cls._get(bar, "time")
        if value is None:
            value = cls._get(bar, "timestamp")
        if isinstance(value, datetime):
            return int(value.timestamp())
        if isinstance(value, str):
            return int(datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp())
        return int(value)

    @staticmethod
    def _position_dict(position: ScalpPaperPosition | None) -> dict | None:
        return asdict(position) if position else None

    def pause(self) -> None:
        self.paused = True
        self.pending_signal = None

    def resume(self) -> None:
        if not self.halted:
            self.paused = False

    def _equity(self, mark_price: float | None = None) -> float:
        if self.position is None:
            return self.free_balance_sats
        pos = self.position
        mark = mark_price or pos.entry_price
        gross = inverse_pnl_sats(pos.quantity_usd, pos.entry_price, mark, pos.side.lower())
        return self.free_balance_sats + pos.margin_sats + float(gross) - pos.closing_fee_reserve_sats

    def _update_drawdown(self, mark_price: float | None = None) -> float:
        equity = self._equity(mark_price)
        self.peak_equity_sats = max(self.peak_equity_sats, equity)
        drawdown = max(0.0, 1.0 - equity / self.baseline_sats)
        self.max_drawdown_pct = max(self.max_drawdown_pct, drawdown)
        if equity <= self.baseline_sats * (1.0 - self.config.max_drawdown):
            self.halted = True
            self.pending_signal = None
        return equity

    def _open(self, signal: dict[str, Any], bar: Any, timestamp: int) -> bool:
        side = str(signal.get("signal", "")).upper()
        if side not in ("LONG", "SHORT") or self.position is not None or self.halted:
            return False
        reference_entry = float(self._get(bar, "open"))
        stop_distance = float(signal.get("stop_distance") or 0)
        target_distance = float(signal.get("take_profit_distance") or 0)
        if reference_entry <= 0 or stop_distance <= 0 or target_distance <= 0:
            self.last_error = "Signal requires positive entry, stop distance and target distance"
            return False
        stop_reference = reference_entry - stop_distance if side == "LONG" else reference_entry + stop_distance
        target_reference = reference_entry + target_distance if side == "LONG" else reference_entry - target_distance
        equity_before = self._equity()
        remaining_drawdown_budget = max(
            0.0, equity_before - self.baseline_sats * (1.0 - self.config.max_drawdown)
        )
        required_risk_budget = equity_before * self.config.max_risk_per_trade
        if remaining_drawdown_budget < required_risk_budget:
            self.halted = True
            self.pending_signal = None
            self.last_error = "Insufficient drawdown headroom for one full-risk PAPER trade"
            return False
        effective_risk = self.config.max_risk_per_trade
        sizing = size_inverse_order(
            balance_sats=self.free_balance_sats,
            equity_sats=equity_before,
            baseline_sats=self.baseline_sats,
            entry=reference_entry,
            stoploss=stop_reference,
            side=side,
            leverage=self.config.leverage,
            fee_rate=self.config.fee_rate,
            slippage_rate=self.config.slippage_rate,
            max_risk=effective_risk,
            max_drawdown=self.config.max_drawdown,
            max_margin_fraction=self.config.max_margin_fraction,
        )
        if not sizing.allowed:
            self.last_error = sizing.reason
            return False

        slip = self.config.slippage_rate
        entry_fill = reference_entry * (1 + slip if side == "LONG" else 1 - slip)
        stop_fill = stop_reference * (1 - slip if side == "LONG" else 1 + slip)
        target_fill = target_reference * (1 - slip if side == "LONG" else 1 + slip)
        qty = float(sizing.quantity_usd)
        margin = float(sizing.margin_sats)
        liq = float(liquidation_price(qty, entry_fill, margin, side.lower()))
        open_fee = float(opening_fee_sats(qty, entry_fill, self.config.fee_rate))
        close_fee_reserve = float(closing_fee_sats(qty, liq, self.config.fee_rate))
        if margin + open_fee > self.free_balance_sats:
            self.last_error = "Insufficient free balance after margin and opening fee"
            return False
        self.free_balance_sats -= margin + open_fee
        self.position = ScalpPaperPosition(
            side, entry_fill, qty, margin, stop_fill, target_fill, liq,
            open_fee, close_fee_reserve, timestamp, 0,
        )
        self.last_error = None
        return True

    def _close(self, exit_reference: float, timestamp: int, reason: str) -> ScalpPaperTrade:
        pos = self.position
        if pos is None:
            raise RuntimeError("no PAPER position to close")
        slip = self.config.slippage_rate
        exit_fill = exit_reference * (1 - slip if pos.side == "LONG" else 1 + slip)
        gross = float(inverse_pnl_sats(pos.quantity_usd, pos.entry_price, exit_fill, pos.side.lower()))
        close_fee = float(closing_fee_sats(pos.quantity_usd, pos.liquidation_price, self.config.fee_rate))
        net = gross - pos.opening_fee_sats - close_fee
        returned_margin = max(0.0, pos.margin_sats + gross - close_fee)
        self.free_balance_sats += returned_margin
        trade = ScalpPaperTrade(
            pos.side, pos.entry_price, exit_fill, pos.quantity_usd, gross,
            pos.opening_fee_sats, close_fee, net, reason,
            pos.opened_at, timestamp, pos.bars_held,
        )
        self.trades.append(trade)
        self.position = None
        self._update_drawdown()
        return trade

    def _resolve_bar(self, bar: Any, timestamp: int, increment: bool) -> ScalpPaperTrade | None:
        pos = self.position
        if pos is None:
            return None
        if increment:
            pos.bars_held += 1
        high, low = float(self._get(bar, "high")), float(self._get(bar, "low"))
        close = float(self._get(bar, "close"))
        if pos.side == "LONG":
            if low <= pos.stop_price:
                return self._close(pos.stop_price, timestamp, "stop_loss")
            if low <= pos.liquidation_price:
                return self._close(pos.liquidation_price, timestamp, "liquidation")
            if high >= pos.target_price:
                return self._close(pos.target_price, timestamp, "take_profit")
        else:
            if high >= pos.stop_price:
                return self._close(pos.stop_price, timestamp, "stop_loss")
            if high >= pos.liquidation_price:
                return self._close(pos.liquidation_price, timestamp, "liquidation")
            if low <= pos.target_price:
                return self._close(pos.target_price, timestamp, "take_profit")
        if pos.bars_held >= self.config.max_hold_bars:
            return self._close(close, timestamp, "max_hold_bars")
        return None

    def on_completed_bar(self, bar: Any, signal: dict[str, Any] | None = None, allow_entry: bool = True) -> dict[str, Any] | None:
        timestamp = self._timestamp(bar)
        if timestamp <= 0 or (self.last_bar_timestamp is not None and timestamp <= self.last_bar_timestamp):
            return None
        open_price, high = float(self._get(bar, "open")), float(self._get(bar, "high"))
        low, close = float(self._get(bar, "low")), float(self._get(bar, "close"))
        if min(open_price, low, close) <= 0 or high < max(open_price, close) or low > min(open_price, close):
            raise ValueError("invalid completed OHLC bar")
        self.last_bar_timestamp = timestamp
        closed_trade = self._resolve_bar(bar, timestamp, increment=True) if self.position else None
        event = "no_action"

        if self.position is None and self.pending_signal is not None and closed_trade is None:
            pending = self.pending_signal
            self.pending_signal = None
            age = timestamp - int(pending["timestamp"])
            if not allow_entry:
                event = "stale_signal_discarded"
            elif 0 < age <= 90 and not self.paused and not self.halted:
                if self._open(pending["signal"], bar, timestamp):
                    event = "paper_entry"
                    self.position.bars_held = 1
                    closed_trade = self._resolve_bar(bar, timestamp, increment=False)
                    if closed_trade is not None:
                        event = "paper_exit"
                else:
                    event = "entry_blocked"
            else:
                event = "stale_signal_discarded"

        if self.position is None and closed_trade is None:
            side = str((signal or {}).get("signal", "WAIT")).upper()
            if self.paused:
                event = "paused"
            elif self.halted:
                event = "risk_halt"
            elif not allow_entry:
                event = "feed_unhealthy"
            elif side in ("LONG", "SHORT"):
                self.pending_signal = {"signal": dict(signal), "timestamp": timestamp}
                if event == "no_action":
                    event = "signal_queued"

        equity = self._update_drawdown()
        trade_data = asdict(closed_trade) if closed_trade else None
        return {
            "mode": "PAPER",
            "live_orders_enabled": False,
            "event": event,
            "closed_trade": trade_data,
            "position": self._position_dict(self.position),
            "equity_sats": equity,
            "last_error": self.last_error,
            "metrics": self.metrics(),
        }

    def mark_to_market(self, mark_price: float) -> dict[str, float | None]:
        if mark_price <= 0:
            raise ValueError("mark price must be positive")
        equity = self._update_drawdown(mark_price)
        if self.position is None:
            open_pnl = None
        else:
            pos = self.position
            gross = inverse_pnl_sats(pos.quantity_usd, pos.entry_price, mark_price, pos.side.lower())
            close_fee = pos.closing_fee_reserve_sats
            open_pnl = float(gross) - close_fee
        return {"equity_sats": equity, "open_pnl_sats": open_pnl}

    def metrics(self) -> dict[str, Any]:
        wins = [t for t in self.trades if t.net_pnl_sats > 0]
        losses = [t for t in self.trades if t.net_pnl_sats < 0]
        profit = sum(t.net_pnl_sats for t in wins)
        loss = abs(sum(t.net_pnl_sats for t in losses))
        return {
            "closed_trades": len(self.trades),
            "wins": len(wins),
            "losses": len(losses),
            "win_rate_pct": len(wins) / len(self.trades) * 100 if self.trades else 0.0,
            "net_pnl_sats": sum(t.net_pnl_sats for t in self.trades),
            "profit_factor": profit / loss if loss else None,
            "balance_sats": self.free_balance_sats,
            "equity_sats": self._equity(),
            "max_drawdown_pct": self.max_drawdown_pct * 100,
            "evaluation_ready": len(self.trades) >= 100,
            "halted": self.halted,
            "paused": self.paused,
        }

    def snapshot(self) -> dict[str, Any]:
        return {
            "mode": "PAPER",
            "live_orders_enabled": False,
            "position": self._position_dict(self.position),
            "pending_signal": self.pending_signal,
            "metrics": self.metrics(),
            "last_error": self.last_error,
        }
