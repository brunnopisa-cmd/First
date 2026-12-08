"""Deterministic, conservative OHLC backtest for the WIN research desk.

Signals are evaluated only after a candle closes and entered at the next candle open.
If stop and target are both touched in one OHLC candle, the stop is assumed first.
This is a research simulator, not a broker connection or an order router.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path
from typing import Iterable

from src.signal_logic_reference import Candle, SignalConfig, evaluate_signal

WIN_POINT_VALUE_BRL = 0.20


@dataclass(frozen=True)
class MarketBar:
    timestamp: str
    candle: Candle


@dataclass(frozen=True)
class BacktestConfig:
    daily_loss_limit_brl: float = 15.0
    contracts: int = 1
    point_value_brl: float = WIN_POINT_VALUE_BRL
    fee_per_side_brl: float = 0.0
    slippage_points_per_side: float = 0.0
    reward_risk: float = 1.5
    signal: SignalConfig = SignalConfig()


@dataclass(frozen=True)
class Trade:
    entry_time: str
    exit_time: str
    direction: str
    entry_price: float
    stop_price: float
    target_price: float
    exit_price: float
    stop_points: float
    pnl_brl: float
    exit_reason: str


def load_bars(path: str | Path) -> list[MarketBar]:
    """Load timestamp, open, high, low, close CSV columns and validate them."""
    bars: list[MarketBar] = []
    with Path(path).open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise ValueError("CSV sem cabeçalho.")
        columns = {name.strip().lower(): name for name in reader.fieldnames}
        time_key = next((columns[k] for k in ("timestamp", "datetime", "date", "time") if k in columns), None)
        required = {"open", "high", "low", "close"}
        if time_key is None or not required.issubset(columns):
            raise ValueError("CSV precisa de timestamp/date e open, high, low, close.")
        for row_number, row in enumerate(reader, start=2):
            timestamp = (row.get(time_key) or "").strip()
            try:
                datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
                candle = Candle(*(float(row[columns[k]]) for k in ("open", "high", "low", "close")))
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Linha {row_number}: timestamp ou OHLC inválido.") from exc
            if min(candle.open, candle.high, candle.low, candle.close) <= 0:
                raise ValueError(f"Linha {row_number}: preços devem ser positivos.")
            if candle.high < max(candle.open, candle.close, candle.low) or candle.low > min(candle.open, candle.close, candle.high):
                raise ValueError(f"Linha {row_number}: OHLC inconsistente.")
            if bars and timestamp <= bars[-1].timestamp:
                raise ValueError(f"Linha {row_number}: timestamps devem ser estritamente crescentes.")
            bars.append(MarketBar(timestamp, candle))
    if len(bars) < 30:
        raise ValueError("Histórico insuficiente: forneça pelo menos 30 candles.")
    return bars


def ema(values: list[float], period: int) -> list[float]:
    if period < 1:
        raise ValueError("Período EMA deve ser positivo.")
    alpha = 2 / (period + 1)
    output: list[float] = []
    for value in values:
        output.append(value if not output else alpha * value + (1 - alpha) * output[-1])
    return output


def rsi(values: list[float], period: int = 14) -> list[float]:
    if period < 2:
        raise ValueError("Período RSI deve ser maior que 1.")
    output = [50.0] * len(values)
    for index in range(period, len(values)):
        changes = [values[j] - values[j - 1] for j in range(index - period + 1, index + 1)]
        gains = sum(max(change, 0) for change in changes) / period
        losses = sum(max(-change, 0) for change in changes) / period
        output[index] = 100.0 if losses == 0 and gains > 0 else 50.0 if losses == 0 else 100 - 100 / (1 + gains / losses)
    return output


def run_backtest(bars: list[MarketBar], config: BacktestConfig = BacktestConfig()) -> dict:
    if config.daily_loss_limit_brl <= 0 or config.contracts < 1 or config.reward_risk <= 0:
        raise ValueError("Limite diário, contratos e reward/risk devem ser positivos.")
    if config.fee_per_side_brl < 0 or config.slippage_points_per_side < 0:
        raise ValueError("Custos e slippage não podem ser negativos.")
    closes = [bar.candle.close for bar in bars]
    fast = ema(closes, 9)
    slow = ema(closes, 21)
    strength = rsi(closes, config.signal_rsi_period if hasattr(config, "signal_rsi_period") else 14)
    daily_pnl: dict[str, float] = {}
    trades: list[Trade] = []
    index = 30
    while index < len(bars) - 1:
        signal_bar = bars[index]
        day = signal_bar.timestamp[:10]
        realized = daily_pnl.get(day, 0.0)
        if realized <= -config.daily_loss_limit_brl:
            index += 1
            continue
        signal = evaluate_signal(
            [bar.candle for bar in bars[: index + 1]],
            fast[: index + 1], slow[: index + 1], strength[: index + 1],
            config.signal,
        )
        if signal.direction is None:
            index += 1
            continue

        entry_bar = bars[index + 1]
        direction = 1 if signal.direction == "BUY" else -1
        slip = config.slippage_points_per_side
        entry = entry_bar.candle.open + direction * slip
        stop = float(signal.stop_price)
        if (direction == 1 and entry <= stop) or (direction == -1 and entry >= stop):
            index += 1
            continue
        stop_points = abs(entry - stop)
        estimated_risk = (stop_points + 2 * slip) * config.point_value_brl * config.contracts + 2 * config.fee_per_side_brl * config.contracts
        if estimated_risk <= 0 or realized - estimated_risk < -config.daily_loss_limit_brl:
            index += 1
            continue
        target = entry + direction * stop_points * config.reward_risk
        exit_price = bars[-1].candle.close - direction * slip
        exit_time = bars[-1].timestamp
        exit_reason = "FIM_DOS_DADOS"
        exit_index = len(bars) - 1

        for cursor in range(index + 1, len(bars)):
            candle = bars[cursor].candle
            stop_hit = candle.low <= stop if direction == 1 else candle.high >= stop
            target_hit = candle.high >= target if direction == 1 else candle.low <= target
            if stop_hit:  # conservative tie-break: stop wins if both levels touched
                exit_price = stop - direction * slip
                exit_time = bars[cursor].timestamp
                exit_reason = "STOP"
                exit_index = cursor
                break
            if target_hit:
                exit_price = target - direction * slip
                exit_time = bars[cursor].timestamp
                exit_reason = "ALVO"
                exit_index = cursor
                break

        pnl = (exit_price - entry) * direction * config.point_value_brl * config.contracts
        pnl -= 2 * config.fee_per_side_brl * config.contracts
        trade = Trade(signal_bar.timestamp, exit_time, signal.direction, entry, stop, target,
                      exit_price, stop_points, round(pnl, 2), exit_reason)
        trades.append(trade)
        daily_pnl[day] = round(realized + trade.pnl_brl, 2)
        index = max(index + 1, exit_index + 1)

    wins = [trade for trade in trades if trade.pnl_brl > 0]
    losses = [trade for trade in trades if trade.pnl_brl < 0]
    gross_profit = sum(trade.pnl_brl for trade in wins)
    gross_loss = abs(sum(trade.pnl_brl for trade in losses))
    net = round(sum(trade.pnl_brl for trade in trades), 2)
    return {
        "trades": [asdict(trade) for trade in trades],
        "summary": {
            "trades": len(trades), "wins": len(wins), "losses": len(losses),
            "win_rate_pct": round(100 * len(wins) / len(trades), 2) if trades else 0.0,
            "net_pnl_brl": net,
            "profit_factor": round(gross_profit / gross_loss, 3) if gross_loss else None,
            "max_daily_loss_limit_brl": config.daily_loss_limit_brl,
            "daily_net_pnl_brl": daily_pnl,
            "execution_model": "next_open; stop-first when stop and target share an OHLC candle",
            "fees_and_slippage_included": True,
        },
    }
