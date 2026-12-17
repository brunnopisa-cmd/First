from datetime import datetime, timezone, timedelta
from types import SimpleNamespace
from signal_engine import evaluate_breakout_short


def make_bars(last_close, prior_low=100, ema_base=110):
    start = datetime(2026, 12, 10, 10, 0, tzinfo=timezone.utc)
    bars = []
    for i in range(29):
        price = ema_base
        bars.append(SimpleNamespace(
            time=start + timedelta(minutes=5*i),
            open=price, high=price+1, low=prior_low, close=price, volume=1,
        ))
    bars.append(SimpleNamespace(
        time=start + timedelta(minutes=145),
        open=ema_base, high=ema_base, low=last_close-1,
        close=last_close, volume=1,
    ))
    return bars


def test_short_signal_when_close_breaks_prior_12_low_and_ema():
    result = evaluate_breakout_short(make_bars(95, prior_low=100, ema_base=110))
    assert result["signal"] == "SHORT"


def test_wait_when_only_ema_condition_fails():
    result = evaluate_breakout_short(make_bars(105, prior_low=100, ema_base=110))
    assert result["signal"] == "WAIT"


def test_warmup_requires_30_completed_bars():
    assert evaluate_breakout_short(make_bars(95)[:29])["signal"] == "WARMUP"