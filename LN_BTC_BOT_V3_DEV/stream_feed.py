"""Read-only configurable WebSocket feed for LN Markets inverse_perp BTC/USD."""
import asyncio
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from lnmarkets_sdk.stream.v1 import StreamClient, StreamClientConfig
from lnmarkets_sdk.stream.v1.models.subscription import SubscribeParams
from market_data import fetch_snapshot

TICKER_TOPIC = "futures/inverse/btc_usd/ticker"

@dataclass(frozen=True)
class StreamCandle:
    time: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float

class LNMStreamFeed:
    def __init__(self, history_size: int = 300, timeframe: str = "5m"):
        if timeframe not in ("1m", "3m", "5m", "15m"):
            raise ValueError("Unsupported timeframe")
        self.timeframe = timeframe
        self.ohlc_topic = f"futures/inverse/btc_usd/ohlc/{timeframe}"
        self.topics = [TICKER_TOPIC, self.ohlc_topic]
        self.client = None
        self.connected = False
        self.last_error = None
        self.last_message_at = None
        self.last_ticker_at = None
        self.last_ohlc_at = None
        self.mark_price = self.last_price = self.funding_rate = None
        self.funding_time = None
        self.completed_candles = deque(maxlen=history_size)
        self.current_candle = None
        self.updates = asyncio.Queue(maxsize=100)
        self._stopped = asyncio.Event()

    def _emit(self, event: dict[str, Any]):
        if self.updates.full():
            try: self.updates.get_nowait()
            except asyncio.QueueEmpty: pass
        try: self.updates.put_nowait(event)
        except asyncio.QueueFull: pass

    def _on_ticker(self, data):
        received_at = datetime.now(timezone.utc)
        self.last_message_at = received_at
        self.last_ticker_at = received_at
        # Stream ticker v1 publishes index + lastPrice (not mark); REST preflight
        # remains the authoritative mark-price source immediately before an order.
        reference = data.get("mark")
        if reference is None: reference = data.get("index")
        if reference is None: reference = data.get("lastPrice")
        if reference is not None: self.mark_price = float(reference)
        self.last_price = float(data["lastPrice"]) if data.get("lastPrice") is not None else None
        funding = data.get("funding") or {}
        self.funding_rate = float(funding["rate"]) if funding.get("rate") is not None else None
        self.funding_time = datetime.fromtimestamp(funding["time"]/1000, timezone.utc) if funding.get("time") is not None else None
        self._emit({"type":"ticker","mark":self.mark_price,"last":self.last_price})

    def _on_ohlc(self, data):
        received_at = datetime.now(timezone.utc)
        self.last_message_at = received_at
        self.last_ohlc_at = received_at
        stamp = datetime.fromtimestamp(int(data["time"])/1000, timezone.utc)
        candle = StreamCandle(stamp,float(data["open"]),float(data["high"]),
                              float(data["low"]),float(data["close"]),float(data.get("volume",0)))
        if self.current_candle is None:
            self.current_candle = candle
        elif stamp > self.current_candle.time:
            self.completed_candles.append(self.current_candle)
            self.current_candle = candle
        elif stamp == self.current_candle.time:
            old=self.current_candle
            self.current_candle=StreamCandle(stamp,old.open,max(old.high,candle.high),
                min(old.low,candle.low),candle.close,candle.volume)
        else:
            return
        self._emit({"type":"ohlc","time":stamp,"completed_count":len(self.completed_candles)})

    async def _on_reconnected(self, _payload):
        await self.client.subscription.subscribe(SubscribeParams(topics=self.topics))
        self.connected=True
        self._emit({"type":"reconnected","topics":self.topics})

    def _on_close(self, code, reason):
        self.connected=False
        self._emit({"type":"closed","code":code,"reason":reason})

    def _on_error(self,error):
        self.last_error=str(error)
        self._emit({"type":"error","message":self.last_error})

    async def start(self):
        if self.client is not None: raise RuntimeError("feed already started")
        try:
            seed=await fetch_snapshot(limit=300,interval=self.timeframe)
            self.mark_price,self.last_price=seed.mark_price,seed.last_price
            self.funding_rate,self.funding_time=seed.funding_rate,seed.next_funding_at
            for c in seed.candles:
                self.completed_candles.append(StreamCandle(c.time,c.open,c.high,c.low,c.close,0.0))
        except Exception as exc:
            self.last_error=f"REST history seed failed: {exc}"
        self.client=StreamClient(StreamClientConfig(reconnect_enabled=True,reconnect_interval=3.0,max_reconnect_attempts=100))
        self.client.on("reconnected",self._on_reconnected)
        self.client.on("close",self._on_close)
        self.client.on("error",self._on_error)
        self.client.on(TICKER_TOPIC,self._on_ticker)
        self.client.on(self.ohlc_topic,self._on_ohlc)
        await self.client.connect()
        await self.client.subscription.subscribe(SubscribeParams(topics=self.topics))
        self.connected=True
        self._emit({"type":"connected","topics":self.topics})

    async def next_update(self,timeout=None):
        if timeout is None: return await self.updates.get()
        return await asyncio.wait_for(self.updates.get(),timeout=timeout)

    def snapshot(self):
        return {"connected":self.connected,"mark_price":self.mark_price,
            "last_price":self.last_price,"funding_rate":self.funding_rate,
            "funding_time":self.funding_time,"completed_candles":tuple(self.completed_candles),
            "current_candle":self.current_candle,"last_error":self.last_error,
            "last_message_at":self.last_message_at,"last_ticker_at":self.last_ticker_at,
            "last_ohlc_at":self.last_ohlc_at,"timeframe":self.timeframe}

    async def close(self):
        if self.client is not None:
            await self.client.close()
            self.client=None
        self.connected=False
        self._stopped.set()