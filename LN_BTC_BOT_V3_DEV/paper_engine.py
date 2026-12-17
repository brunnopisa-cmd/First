"""PAPER-only inverse contract execution simulator. Never sends exchange orders."""
from datetime import datetime, timezone
import csv
from pathlib import Path
from decimal import Decimal

from lnm_contract import (
    D, SAT, inverse_pnl_sats, margin_sats, liquidation_price,
    funding_cashflow_sats, trading_fee_sats, sats_to_usd,
)
from signal_engine import evaluate_breakout_short


class PaperEngine:
    def __init__(
        self, starting_balance_usd=100.0, quantity_usd=100.0, leverage=5.0,
        take_profit_pct=1.5, stop_loss_pct=0.0, fee_rate=0.001, slippage=0.0005,
        max_hold_hours=168, margin_add_trigger=0.50,
        margin_add_chunk_fraction=0.50, margin_add_cap_fraction=2.0,
    ):
        if leverage < 1 or leverage > 50:
            raise ValueError("leverage must be between 1x and 50x")
        self.starting_balance_usd = float(starting_balance_usd)
        self.quantity_usd = float(quantity_usd)
        self.leverage = float(leverage)
        self.take_profit_pct = float(take_profit_pct)
        self.stop_loss_pct = float(stop_loss_pct)
        self.paused = False
        self.fee_rate = D(fee_rate)
        self.slippage = D(slippage)
        self.max_hold_hours = float(max_hold_hours)
        self.margin_add_trigger = D(margin_add_trigger)
        self.margin_add_chunk_fraction = D(margin_add_chunk_fraction)
        self.margin_add_cap_fraction = D(margin_add_cap_fraction)
        self.balance_sats = None
        self.position = None
        self.realized_net_sats = D(0)
        self.trades = []
        self.journal_path = Path(__file__).resolve().parent / 'reports' / 'paper_trades_v3.csv'
        self.journal_path.parent.mkdir(parents=True, exist_ok=True)
        self.last_current_bar_time = None
        self.last_topup_bar_time = None
        self.last_applied_funding_time = None
        self.last_funding_time = None
        self.last_funding_rate = None
        self.last_event = "Waiting for market data"

    def _initialize(self, mark):
        self.balance_sats = D(self.starting_balance_usd) / D(mark) * SAT

    def _open_short(self, current_candle, now):
        entry = D(current_candle.open) * (D(1) - self.slippage)
        margin = margin_sats(self.quantity_usd, entry, self.leverage)
        open_fee = trading_fee_sats(self.quantity_usd, entry, self.fee_rate)
        if self.balance_sats < margin + open_fee:
            self.last_event = "Insufficient free balance for paper margin"
            return
        self.balance_sats -= margin + open_fee
        initial_margin_usd = self.quantity_usd / self.leverage
        self.position = {
            "side": "short",
            "entry": entry,
            "entry_time": current_candle.time,
            "margin_sats": margin,
            "initial_margin_sats": margin,
            "open_fee_sats": open_fee,
            "funding_cashflow_sats": D(0),
            "added_margin_sats": D(0),
            "added_margin_usd": 0.0,
            "initial_margin_usd": initial_margin_usd,
        }
        self.last_event = "PAPER SHORT opened"

    def _append_trade(self, trade):
        fields = list(trade.keys())
        exists = self.journal_path.exists()
        with self.journal_path.open("a", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            if not exists:
                writer.writeheader()
            writer.writerow(trade)

    def _close(self, exit_price, now, reason):
        p = self.position
        if p is None:
            return
        pnl = inverse_pnl_sats(self.quantity_usd, p["entry"], exit_price, "short")
        close_fee = trading_fee_sats(self.quantity_usd, exit_price, self.fee_rate)
        returned = p["margin_sats"] + pnl - close_fee
        if returned < 0:
            returned = D(0)
        net = pnl + p["funding_cashflow_sats"] - p["open_fee_sats"] - close_fee
        self.balance_sats += returned
        self.realized_net_sats += net
        trade = {
            "side": "SHORT",
            "quantity_usd": self.quantity_usd,
            "leverage": self.leverage,
            "take_profit_pct": self.take_profit_pct,
            "stop_loss_pct": self.stop_loss_pct,
            "entry_time": p["entry_time"].isoformat(),
            "exit_time": now.isoformat(),
            "entry_price": float(p["entry"]),
            "exit_price": float(exit_price),
            "reason": reason,
            "net_sats": float(net),
            "net_usd_at_exit": float(sats_to_usd(net, exit_price)),
            "added_margin_usd": round(p["added_margin_usd"], 4),
            "funding_cashflow_sats": float(p["funding_cashflow_sats"]),
        }
        self._append_trade(trade)
        self.trades.append(trade)
        self.trades = self.trades[-100:]
        self.position = None
        self.last_event = "PAPER SHORT closed: " + reason

    def _settle_due_funding(self, mark, now):
        if (self.last_funding_time is None or self.last_funding_rate is None
                or now < self.last_funding_time
                or self.last_applied_funding_time == self.last_funding_time):
            return
        if self.position and self.position["entry_time"] < self.last_funding_time:
            flow = funding_cashflow_sats(
                self.quantity_usd, mark, self.last_funding_rate, "short"
            )
            self.position["margin_sats"] += flow
            self.position["funding_cashflow_sats"] += flow
            self.last_event = "Funding applied in PAPER (mark-price estimate)"
        # Mark settled even when flat, preventing retroactive charges.
        self.last_applied_funding_time = self.last_funding_time

    def process_update(self, completed_candles, current_candle, mark_price,
                       funding_rate=None, funding_time=None, now=None):
        if mark_price is None or current_candle is None:
            return
        now = now or datetime.now(timezone.utc)
        mark = D(mark_price)
        if self.balance_sats is None:
            self._initialize(mark)

        if funding_time is not None and funding_rate is not None:
            if self.last_funding_time is None:
                self.last_funding_time = funding_time
                self.last_funding_rate = D(funding_rate)
            elif funding_time > self.last_funding_time:
                self._settle_due_funding(mark, now)
                self.last_funding_time = funding_time
                self.last_funding_rate = D(funding_rate)
            elif funding_time == self.last_funding_time:
                self.last_funding_rate = D(funding_rate)
        self._settle_due_funding(mark, now)

        is_new_bar = current_candle.time != self.last_current_bar_time
        if is_new_bar:
            self.last_current_bar_time = current_candle.time
            if self.position is None and not self.paused:
                signal = evaluate_breakout_short(completed_candles)
                if signal["signal"] == "SHORT":
                    self._open_short(current_candle, now)

        if self.position is None:
            return

        p = self.position
        liq = liquidation_price(
            self.quantity_usd, p["entry"], p["margin_sats"], "short", self.fee_rate
        )
        target = p["entry"] * (D(1) - D(self.take_profit_pct) / D(100))
        high, low = D(current_candle.high), D(current_candle.low)

        if high >= liq:
            self._close(liq, now, "LIQUIDATION")
            return
        if self.stop_loss_pct > 0:
            stop_price = p["entry"] * (D(1) + D(self.stop_loss_pct) / D(100))
            if high >= stop_price:
                self._close(stop_price, now, "STOP_LOSS")
                return
        if low <= target:
            self._close(target, now, "TAKE_PROFIT")
            return

        age_hours = (current_candle.time - p["entry_time"]).total_seconds() / 3600
        if age_hours >= self.max_hold_hours:
            self._close(mark * (D(1) + self.slippage), now, "TIME_EXIT")
            return

        if self.last_topup_bar_time != current_candle.time:
            unrealized = inverse_pnl_sats(
                self.quantity_usd, p["entry"], mark, "short"
            )
            trigger = p["margin_sats"] * self.margin_add_trigger
            cap = p["initial_margin_usd"] * float(self.margin_add_cap_fraction)
            if -unrealized >= trigger and p["added_margin_usd"] < cap:
                chunk = p["initial_margin_usd"] * float(self.margin_add_chunk_fraction)
                add_usd = min(chunk, cap - p["added_margin_usd"])
                add_sats = D(add_usd) / mark * SAT
                if self.balance_sats >= add_sats:
                    self.balance_sats -= add_sats
                    p["margin_sats"] += add_sats
                    p["added_margin_sats"] += add_sats
                    p["added_margin_usd"] += add_usd
                    self.last_event = "PAPER margin added: $" + format(add_usd, ".2f")
            self.last_topup_bar_time = current_candle.time

    def config_snapshot(self):
        return {
            "starting_balance_usd": self.starting_balance_usd,
            "quantity_usd": self.quantity_usd,
            "leverage": self.leverage,
            "take_profit_pct": self.take_profit_pct,
            "stop_loss_pct": self.stop_loss_pct,
            "max_hold_hours": self.max_hold_hours,
            "margin_add_trigger": float(self.margin_add_trigger),
            "margin_add_chunk_fraction": float(self.margin_add_chunk_fraction),
            "margin_add_cap_fraction": float(self.margin_add_cap_fraction),
            "paused": self.paused,
        }

    def configure(self, values):
        if self.position is not None:
            raise RuntimeError("Close the PAPER position before changing risk settings")
        allowed = {
            "quantity_usd": (10.0, 10000.0),
            "leverage": (1.0, 50.0),
            "take_profit_pct": (0.1, 20.0),
            "stop_loss_pct": (0.0, 50.0),
            "max_hold_hours": (1.0, 720.0),
            "margin_add_trigger": (0.1, 0.9),
            "margin_add_chunk_fraction": (0.1, 2.0),
            "margin_add_cap_fraction": (0.0, 10.0),
        }
        for key, value in values.items():
            if key not in allowed:
                raise ValueError("Unsupported setting: " + key)
            number = float(value)
            low, high = allowed[key]
            if not low <= number <= high:
                raise ValueError(f"{key} must be between {low} and {high}")
            if key in ("margin_add_trigger", "margin_add_chunk_fraction", "margin_add_cap_fraction"):
                setattr(self, key, D(number))
            else:
                setattr(self, key, number)
        self.last_event = "PAPER risk settings updated"

    def restart(self, mark_price=None):
        config = self.config_snapshot()
        starting = self.starting_balance_usd
        self.__init__(
            starting_balance_usd=starting,
            quantity_usd=config["quantity_usd"],
            leverage=config["leverage"],
            take_profit_pct=config["take_profit_pct"],
            stop_loss_pct=config["stop_loss_pct"],
            max_hold_hours=config["max_hold_hours"],
            margin_add_trigger=config["margin_add_trigger"],
            margin_add_chunk_fraction=config["margin_add_chunk_fraction"],
            margin_add_cap_fraction=config["margin_add_cap_fraction"],
        )
        if mark_price is not None:
            self._initialize(mark_price)
        self.last_event = "PAPER simulation restarted"

    def snapshot(self, mark_price):
        if mark_price is None or self.balance_sats is None:
            return {
                "balance_usd": None, "equity_usd": None, "realized_pnl_usd": None,
                "unrealized_pnl_usd": None, "position": None, "last_event": self.last_event,
            }
        mark = D(mark_price)
        unrealized = D(0)
        pos = None
        equity_sats = self.balance_sats
        if self.position:
            p = self.position
            unrealized = inverse_pnl_sats(self.quantity_usd, p["entry"], mark, "short")
            liq = liquidation_price(
                self.quantity_usd, p["entry"], p["margin_sats"], "short", self.fee_rate
            )
            target = p["entry"] * (D(1) - D(self.take_profit_pct) / D(100))
            close_reserve = trading_fee_sats(self.quantity_usd, mark, self.fee_rate)
            equity_sats += p["margin_sats"] + unrealized - close_reserve
            pos = {
                "side": "SHORT",
                "entry_price": float(p["entry"]),
                "mark_price": float(mark),
                "take_profit": float(target),
                "liquidation_estimate": float(liq),
                "margin_usd": float(sats_to_usd(p["margin_sats"], mark)),
                "added_margin_usd": p["added_margin_usd"],
                "unrealized_pnl_usd": float(sats_to_usd(unrealized, mark)),
                "age_hours": round((datetime.now(timezone.utc) - p["entry_time"]).total_seconds()/3600, 2),
            }
        return {
            "balance_usd": round(float(sats_to_usd(self.balance_sats, mark)), 4),
            "equity_usd": round(float(sats_to_usd(equity_sats, mark)), 4),
            "realized_pnl_usd": round(float(sats_to_usd(self.realized_net_sats, mark)), 4),
            "unrealized_pnl_usd": round(float(sats_to_usd(unrealized, mark)), 4),
            "position": pos,
            "last_event": self.last_event,
            "config": self.config_snapshot(),
            "trades": list(self.trades[-10:]),
        }