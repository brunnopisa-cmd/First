import json
import unittest

from ln_btc_bot.market_feed import (
    CandleBuffer,
    build_subscribe_message,
    parse_stream_message,
)


def candle_message(timestamp=1797500000000, close=90000.0):
    return json.dumps({
        "jsonrpc": "2.0",
        "method": "subscription",
        "params": {
            "topic": "inverse_perp/btc_usd/ohlc/1m",
            "data": {
                "time": timestamp,
                "open": close - 10,
                "high": close + 5,
                "low": close - 15,
                "close": close,
                "volume": 2.5,
                "instrument": "inverse_perp",
                "pair": "btc_usd",
            },
        },
    })


class MarketFeedTests(unittest.TestCase):
    def test_subscription_request_contains_public_btc_topics(self):
        request = json.loads(build_subscribe_message(request_id=7))
        self.assertEqual(request["jsonrpc"], "2.0")
        self.assertEqual(request["method"], "subscribe")
        self.assertEqual(request["id"], 7)
        self.assertIn("inverse_perp/btc_usd/ohlc/1m", request["params"]["topics"])
        self.assertIn("inverse_perp/btc_usd/ticker", request["params"]["topics"])

    def test_parse_ohlc_normalizes_milliseconds_to_seconds(self):
        event = parse_stream_message(candle_message())
        self.assertEqual(event.kind, "candle")
        self.assertEqual(event.topic, "inverse_perp/btc_usd/ohlc/1m")
        self.assertEqual(event.data["timestamp"], 1797500000)
        self.assertEqual(event.data["close"], 90000.0)

    def test_rejects_invalid_ohlc_ranges(self):
        payload = json.loads(candle_message())
        payload["params"]["data"]["high"] = 1
        with self.assertRaises(ValueError):
            parse_stream_message(json.dumps(payload))

    def test_rejects_non_finite_prices(self):
        payload = json.loads(candle_message())
        payload["params"]["data"]["close"] = float("nan")
        with self.assertRaises(ValueError):
            parse_stream_message(json.dumps(payload))

    def test_parse_ticker_uses_mark_for_valuation_and_last_for_display(self):
        payload = {
            "jsonrpc": "2.0",
            "method": "subscription",
            "params": {
                "topic": "inverse_perp/btc_usd/ticker",
                "data": {
                    "time": 1797500000000,
                    "lastPrice": 90001.0,
                    "mark": 89999.0,
                    "funding": {"rate": 0.0001, "time": 1797503600000},
                    "instrument": "inverse_perp",
                    "pair": "btc_usd",
                },
            },
        }
        event = parse_stream_message(json.dumps(payload))
        self.assertEqual(event.kind, "ticker")
        self.assertEqual(event.data["mark"], 89999.0)
        self.assertEqual(event.data["last_price"], 90001.0)

    def test_rejects_wrong_market_topic(self):
        payload = json.loads(candle_message())
        payload["params"]["topic"] = "inverse_perp/eth_usd/ohlc/1m"
        with self.assertRaises(ValueError):
            parse_stream_message(json.dumps(payload))

    def test_candle_buffer_rejects_duplicate_and_out_of_order(self):
        first = parse_stream_message(candle_message(timestamp=1797500000000)).data
        second = parse_stream_message(candle_message(timestamp=1797500060000)).data
        older = parse_stream_message(candle_message(timestamp=1797499940000)).data
        buffer = CandleBuffer(maxlen=3)
        self.assertTrue(buffer.add(first))
        self.assertFalse(buffer.add(first))
        self.assertTrue(buffer.add(second))
        self.assertFalse(buffer.add(older))
        self.assertEqual(len(buffer), 2)


if __name__ == "__main__":
    unittest.main()
