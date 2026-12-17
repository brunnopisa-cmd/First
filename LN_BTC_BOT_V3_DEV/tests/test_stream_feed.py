from datetime import datetime, timezone
from stream_feed import LNMStreamFeed


def ms(value):
    return int(datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp() * 1000)


def test_stream_ohlc_aggregates_updates_and_only_completes_on_next_bar():
    feed = LNMStreamFeed()
    feed._on_ohlc({"time": ms("2026-12-10T12:00:00Z"), "open": 100, "high": 101, "low": 99, "close": 100.5, "volume": 5})
    feed._on_ohlc({"time": ms("2026-12-10T12:00:00Z"), "open": 100, "high": 103, "low": 98, "close": 102, "volume": 9})
    assert len(feed.completed_candles) == 0
    feed._on_ohlc({"time": ms("2026-12-10T12:05:00Z"), "open": 102, "high": 104, "low": 101, "close": 103, "volume": 3})
    assert len(feed.completed_candles) == 1
    done = feed.completed_candles[0]
    assert done.high == 103
    assert done.low == 98
    assert done.close == 102
    assert feed.current_candle.time == datetime(2026, 12, 10, 12, 5, tzinfo=timezone.utc)


def test_stream_ignores_older_ohlc_message():
    feed = LNMStreamFeed()
    feed._on_ohlc({"time": ms("2026-12-10T12:05:00Z"), "open": 102, "high": 104, "low": 101, "close": 103, "volume": 3})
    feed._on_ohlc({"time": ms("2026-12-10T12:00:00Z"), "open": 100, "high": 101, "low": 99, "close": 100, "volume": 2})
    assert len(feed.completed_candles) == 0
    assert feed.current_candle.time == datetime(2026, 12, 10, 12, 5, tzinfo=timezone.utc)

def test_feed_supports_one_minute_topic():
    feed = LNMStreamFeed(timeframe="1m")
    assert feed.ohlc_topic == "futures/inverse/btc_usd/ohlc/1m"
    assert feed.topics == ["futures/inverse/btc_usd/ticker", "futures/inverse/btc_usd/ohlc/1m"]
    assert feed.timeframe == "1m"


def test_ticker_freshness_is_tracked_separately_from_ohlc():
    feed = LNMStreamFeed(timeframe="1m")
    feed._on_ohlc({"time": ms("2026-12-10T12:00:00Z"), "open": 100, "high": 101, "low": 99, "close": 100.5, "volume": 5})
    assert feed.last_ohlc_at is not None
    assert feed.last_ticker_at is None
    feed._on_ticker({"index": 100.5, "lastPrice": 100.4, "funding": {}})
    assert feed.last_ticker_at is not None
    assert feed.last_message_at == feed.last_ticker_at
    assert feed.mark_price == 100.5
    assert feed.last_price == 100.4