from dataclasses import dataclass
from typing import Sequence


@dataclass(frozen=True)
class Candle:
    open: float
    high: float
    low: float
    close: float


@dataclass(frozen=True)
class SignalConfig:
    breakout_lookback: int = 5
    stop_lookback: int = 5
    stop_buffer: float = 5.0
    max_stop_points: float = 50.0
    rsi_buy_min: float = 55.0
    rsi_buy_max: float = 75.0
    rsi_sell_min: float = 25.0
    rsi_sell_max: float = 45.0


@dataclass(frozen=True)
class SignalResult:
    direction: str | None = None
    entry_reference: float | None = None
    stop_price: float | None = None
    stop_points: float | None = None

    @property
    def buy(self) -> bool:
        return self.direction == "BUY"

    @property
    def sell(self) -> bool:
        return self.direction == "SELL"


def evaluate_signal(
    candles: Sequence[Candle],
    fast_ema: Sequence[float],
    slow_ema: Sequence[float],
    rsi: Sequence[float],
    config: SignalConfig,
) -> SignalResult:
    required = max(config.breakout_lookback, config.stop_lookback) + 1
    if min(config.breakout_lookback, config.stop_lookback) < 1:
        return SignalResult()
    if min(len(candles), len(fast_ema), len(slow_ema), len(rsi)) < required:
        return SignalResult()

    signal_bar = len(candles) - 1
    candle = candles[signal_bar]
    prior_breakout = candles[signal_bar - config.breakout_lookback:signal_bar]
    stop_window = candles[signal_bar - config.stop_lookback + 1:signal_bar + 1]
    fast = fast_ema[signal_bar]
    slow = slow_ema[signal_bar]
    strength = rsi[signal_bar]

    buy_trend = fast > slow and fast > fast_ema[signal_bar - 1]
    sell_trend = fast < slow and fast < fast_ema[signal_bar - 1]
    buy_breakout = candle.close > max(item.high for item in prior_breakout) and candle.close > candle.open
    sell_breakdown = candle.close < min(item.low for item in prior_breakout) and candle.close < candle.open

    buy_stop = min(item.low for item in stop_window) - config.stop_buffer
    buy_distance = candle.close - buy_stop
    if (buy_trend and buy_breakout and config.rsi_buy_min <= strength <= config.rsi_buy_max
            and 0 < buy_distance <= config.max_stop_points):
        return SignalResult("BUY", candle.close, buy_stop, buy_distance)

    sell_stop = max(item.high for item in stop_window) + config.stop_buffer
    sell_distance = sell_stop - candle.close
    if (sell_trend and sell_breakdown and config.rsi_sell_min <= strength <= config.rsi_sell_max
            and 0 < sell_distance <= config.max_stop_points):
        return SignalResult("SELL", candle.close, sell_stop, sell_distance)

    return SignalResult()
