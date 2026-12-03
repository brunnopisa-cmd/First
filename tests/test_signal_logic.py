from src.signal_logic_reference import Candle, SignalConfig, evaluate_signal


def test_buy_signal_requires_uptrend_strength_and_closed_breakout():
    candles = [
        Candle(100, 101, 99, 100),
        Candle(100, 102, 99, 101),
        Candle(101, 103, 100, 102),
        Candle(102, 104, 101, 103),
        Candle(103, 106, 102, 105),
    ]
    result = evaluate_signal(
        candles, fast_ema=[99, 100, 101, 102, 103],
        slow_ema=[98, 99, 100, 101, 102], rsi=[50, 53, 56, 58, 60],
        config=SignalConfig(breakout_lookback=3, stop_lookback=4,
                            stop_buffer=1, max_stop_points=50),
    )
    assert result.direction == "BUY"
    assert result.entry_reference == 105
    assert result.stop_price == 98
    assert result.stop_points == 7


def test_no_signal_when_breakout_candle_did_not_close_above_prior_high():
    candles = [Candle(100, 101, 99, 100), Candle(100, 102, 99, 101),
               Candle(101, 103, 100, 102), Candle(102, 104, 101, 103),
               Candle(104, 105, 102, 103)]
    result = evaluate_signal(candles, [99, 100, 101, 102, 103],
                             [98, 99, 100, 101, 102], [50, 53, 56, 58, 60],
                             SignalConfig(3, 4, 1, 50))
    assert result.direction is None


def test_no_signal_when_technical_stop_exceeds_maximum_distance():
    candles = [Candle(100, 101, 70, 100), Candle(100, 102, 80, 101),
               Candle(101, 103, 90, 102), Candle(102, 104, 95, 103),
               Candle(103, 120, 100, 119)]
    result = evaluate_signal(candles, [99, 100, 101, 102, 103],
                             [98, 99, 100, 101, 102], [50, 53, 56, 58, 60],
                             SignalConfig(3, 4, 1, 49))
    assert result.direction is None


def test_no_signal_until_enough_history_exists():
    candles = [Candle(100, 101, 99, 100), Candle(100, 102, 99, 101)]
    result = evaluate_signal(candles, [99, 100], [98, 99], [50, 53],
                             SignalConfig(3, 4, 1, 50))
    assert result.direction is None


def test_buy_and_sell_are_mutually_exclusive():
    candles = [Candle(100, 101, 99, 100), Candle(100, 102, 99, 101),
               Candle(101, 103, 100, 102), Candle(102, 104, 101, 103),
               Candle(103, 106, 102, 105)]
    result = evaluate_signal(candles, [99, 100, 101, 102, 103],
                             [98, 99, 100, 101, 102], [50, 53, 56, 58, 60],
                             SignalConfig(3, 4, 1, 50))
    assert not (result.buy and result.sell)


def test_sell_signal_requires_downtrend_strength_and_closed_breakdown():
    candles = [Candle(110, 111, 109, 110), Candle(110, 111, 108, 109),
               Candle(109, 110, 107, 108), Candle(108, 109, 106, 107),
               Candle(107, 108, 104, 105)]
    result = evaluate_signal(candles, [111, 110, 109, 108, 107],
                             [112, 111, 110, 109, 108], [50, 47, 44, 42, 40],
                             SignalConfig(3, 4, 1, 50))
    assert result.direction == "SELL"
    assert result.entry_reference == 105
    assert result.stop_price == 112
    assert result.stop_points == 7


def test_no_signal_when_rsi_is_outside_directional_strength_band():
    candles = [Candle(100, 101, 99, 100), Candle(100, 102, 99, 101),
               Candle(101, 103, 100, 102), Candle(102, 104, 101, 103),
               Candle(103, 106, 102, 105)]
    result = evaluate_signal(candles, [99, 100, 101, 102, 103],
                             [98, 99, 100, 101, 102], [50, 53, 56, 58, 80],
                             SignalConfig(3, 4, 1, 50))
    assert result.direction is None
