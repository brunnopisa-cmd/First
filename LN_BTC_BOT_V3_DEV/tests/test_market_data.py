from datetime import datetime, timezone, timedelta
from types import SimpleNamespace
from market_data import normalize_candles


def candle(t, close):
    return SimpleNamespace(time=t, open=close, high=close+1, low=close-1, close=close)


def test_normalize_sorts_deduplicates_and_drops_incomplete():
    now = datetime(2026, 12, 10, 12, 17, tzinfo=timezone.utc)
    rows = [
        candle("2026-12-10T12:15:00.000Z", 3),  # still forming until 12:20
        candle("2026-12-10T12:05:00.000Z", 2),
        candle("2026-12-10T12:10:00.000Z", 4),
        candle("2026-12-10T12:10:00.000Z", 5),  # duplicate; last wins
    ]
    got = normalize_candles(rows, now=now)
    assert [x.close for x in got] == [2, 5]
    assert got[0].time < got[1].time


def test_normalize_empty_for_only_incomplete():
    now = datetime(2026, 12, 10, 12, 17, tzinfo=timezone.utc)
    got = normalize_candles([candle("2026-12-10T12:15:00Z", 3)], now=now)
    assert got == ()
from datetime import datetime, timezone
from types import SimpleNamespace
from market_data import normalize_candles


def test_normalize_one_minute_drops_current_candle():
    now = datetime(2026, 12, 10, 12, 2, tzinfo=timezone.utc)
    rows = [
        SimpleNamespace(time="2026-12-10T12:00:00Z", open=1, high=2, low=0, close=1.5),
        SimpleNamespace(time="2026-12-10T12:01:00Z", open=1.5, high=2, low=1, close=1.8),
    ]
    got = normalize_candles(rows, interval_minutes=1, now=now)
    assert len(got) == 2
    assert got[-1].time.minute == 1


def test_normalize_one_minute_excludes_unfinished_bar():
    now = datetime(2026, 12, 10, 12, 1, 30, tzinfo=timezone.utc)
    row = SimpleNamespace(time="2026-12-10T12:01:00Z", open=1, high=2, low=0, close=1.5)
    assert normalize_candles([row], interval_minutes=1, now=now) == ()