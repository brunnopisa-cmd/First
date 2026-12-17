"""Public LN Markets Stream API v1 market-data adapter.

This module only subscribes to public BTC/USD inverse-perpetual market data.
It has no authentication, account access, or order-routing capability.
"""
from __future__ import annotations

import asyncio
import json
import math
from collections import deque
from dataclasses import dataclass
from typing import Any, AsyncIterator

STREAM_URL = "wss://stream.lnmarkets.com/v1"
CANDLE_TOPIC = "inverse_perp/btc_usd/ohlc/1m"
TICKER_TOPIC = "inverse_perp/btc_usd/ticker"
PUBLIC_TOPICS = (CANDLE_TOPIC, TICKER_TOPIC)


@dataclass(frozen=True)
class MarketEvent:
    topic: str
    kind: str
    data: dict[str, Any]


def _timestamp_seconds(value: Any) -> int:
    try:
        stamp = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("market timestamp must be numeric") from exc
    if not math.isfinite(stamp) or stamp <= 0:
        raise ValueError("market timestamp must be a positive finite number")
    # Stream payloads may use Unix milliseconds; normalize to Unix seconds.
    if stamp >= 100_000_000_000:
        stamp /= 1000.0
    return int(stamp)


def _positive_number(value: Any, field: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be numeric") from exc
    if not math.isfinite(number) or number <= 0:
        raise ValueError(f"{field} must be positive and finite")
    return number


def _parse_candle(data: dict[str, Any]) -> dict[str, Any]:
    if data.get("instrument") != "inverse_perp" or data.get("pair") != "btc_usd":
        raise ValueError("unexpected market instrument or pair")
    opened = _positive_number(data.get("open"), "open")
    high = _positive_number(data.get("high"), "high")
    low = _positive_number(data.get("low"), "low")
    close = _positive_number(data.get("close"), "close")
    try:
        volume = float(data.get("volume"))
    except (TypeError, ValueError) as exc:
        raise ValueError("volume must be numeric") from exc
    if not math.isfinite(volume) or volume < 0:
        raise ValueError("volume must be finite and non-negative")
    if high < max(opened, close) or low > min(opened, close) or high < low:
        raise ValueError("invalid OHLC range")
    return {
        "timestamp": _timestamp_seconds(data.get("time")),
        "open": opened,
        "high": high,
        "low": low,
        "close": close,
        "volume": volume,
        "instrument": "inverse_perp",
        "pair": "btc_usd",
    }


def _parse_ticker(data: dict[str, Any]) -> dict[str, Any]:
    if data.get("instrument") != "inverse_perp" or data.get("pair") != "btc_usd":
        raise ValueError("unexpected market instrument or pair")
    funding = data.get("funding") or {}
    if not isinstance(funding, dict):
        raise ValueError("funding must be an object")
    mark_raw = data.get("mark")
    last_raw = data.get("lastPrice")
    mark = None if mark_raw is None else _positive_number(mark_raw, "mark")
    last = None if last_raw is None else _positive_number(last_raw, "lastPrice")
    if mark is None and last is None:
        raise ValueError("ticker must contain mark or lastPrice")
    rate = funding.get("rate")
    if rate is not None:
        try:
            rate = float(rate)
        except (TypeError, ValueError) as exc:
            raise ValueError("funding rate must be numeric") from exc
        if not math.isfinite(rate):
            raise ValueError("funding rate must be finite")
    funding_time = funding.get("time")
    return {
        "timestamp": _timestamp_seconds(data.get("time")),
        "mark": mark,
        "last_price": last,
        "funding_rate": rate,
        "funding_timestamp": _timestamp_seconds(funding_time) if funding_time else None,
        "instrument": "inverse_perp",
        "pair": "btc_usd",
    }


def parse_stream_message(raw: str | bytes) -> MarketEvent:
    """Parse one JSON-RPC subscription notification from the public stream."""
    try:
        message = json.loads(raw)
    except (TypeError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("invalid JSON-RPC message") from exc
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
        raise ValueError("unsupported JSON-RPC envelope")
    if message.get("method") != "subscription":
        raise ValueError("message is not a subscription notification")
    params = message.get("params")
    if not isinstance(params, dict) or not isinstance(params.get("data"), dict):
        raise ValueError("subscription params/data are missing")
    topic, data = params.get("topic"), params["data"]
    if topic == CANDLE_TOPIC:
        return MarketEvent(topic, "candle", _parse_candle(data))
    if topic == TICKER_TOPIC:
        return MarketEvent(topic, "ticker", _parse_ticker(data))
    raise ValueError("unsupported market topic")


def build_subscribe_message(request_id: int = 1) -> str:
    if not isinstance(request_id, int) or request_id < 1:
        raise ValueError("request_id must be a positive integer")
    return json.dumps({
        "jsonrpc": "2.0",
        "id": request_id,
        "method": "subscribe",
        "params": {"topics": list(PUBLIC_TOPICS)},
    })


class CandleBuffer:
    """Bounded chronological buffer; duplicate/out-of-order candles are rejected."""

    def __init__(self, maxlen: int = 1000) -> None:
        if maxlen < 2:
            raise ValueError("maxlen must be at least 2")
        self._items: deque[dict[str, Any]] = deque(maxlen=maxlen)
        self._last_timestamp: int | None = None

    def add(self, candle: dict[str, Any]) -> bool:
        timestamp = int(candle["timestamp"])
        if self._last_timestamp is not None and timestamp <= self._last_timestamp:
            return False
        self._items.append(dict(candle))
        self._last_timestamp = timestamp
        return True

    def snapshot(self) -> list[dict[str, Any]]:
        return [dict(item) for item in self._items]

    def __len__(self) -> int:
        return len(self._items)


async def stream_events(
    reconnect_min_seconds: float = 1.0,
    reconnect_max_seconds: float = 30.0,
) -> AsyncIterator[MarketEvent]:
    """Yield validated public market events, reconnecting with capped backoff."""
    if reconnect_min_seconds <= 0 or reconnect_max_seconds < reconnect_min_seconds:
        raise ValueError("invalid reconnect backoff bounds")
    import websockets

    delay = reconnect_min_seconds
    while True:
        try:
            async with websockets.connect(
                STREAM_URL, ping_interval=20, ping_timeout=20, close_timeout=5
            ) as socket:
                await socket.send(build_subscribe_message())
                delay = reconnect_min_seconds
                async for raw in socket:
                    try:
                        yield parse_stream_message(raw)
                    except ValueError:
                        # Ignore acknowledgements, server errors, and malformed
                        # notifications; the caller can monitor last valid data.
                        continue
        except asyncio.CancelledError:
            raise
        except Exception:
            await asyncio.sleep(delay)
            delay = min(reconnect_max_seconds, delay * 2)
