"""Read-only public market data adapter for LN Markets REST v3."""
import asyncio
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from lnmarkets_sdk.rest.v3.http.client import LNMClient
from lnmarkets_sdk.rest.v3.models.perp import PerpMarketKey, GetPerpCandlesParams

@dataclass(frozen=True)
class Candle:
    time: datetime
    open: float
    high: float
    low: float
    close: float

@dataclass(frozen=True)
class MarketSnapshot:
    received_at: datetime
    mark_price: float
    last_price: float
    funding_rate: float
    next_funding_at: datetime
    candles: tuple[Candle, ...]

def normalize_candles(rows, interval_minutes=5, now=None):
    now = now or datetime.now(timezone.utc)
    by_time = {}
    for row in rows:
        stamp = datetime.fromisoformat(str(row.time).replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        by_time[stamp] = Candle(stamp, float(row.open), float(row.high),
                               float(row.low), float(row.close))
    cutoff = now.astimezone(timezone.utc)
    complete = [c for stamp, c in by_time.items()
                if stamp + timedelta(minutes=interval_minutes) <= cutoff]
    return tuple(sorted(complete, key=lambda c: c.time))

async def fetch_snapshot(limit=300, interval="5m"):
    if not 50 <= limit <= 1000:
        raise ValueError("limit must be between 50 and 1000")
    minutes = {"1m": 1, "3m": 3, "5m": 5, "15m": 15}.get(interval)
    if minutes is None:
        raise ValueError("Supported intervals: 1m, 3m, 5m, 15m")
    key = PerpMarketKey(instrument="inverse_perp", pair="btc_usd")
    async with LNMClient() as client:
        ticker = await client.perp.get_ticker(key)
        await asyncio.sleep(1.1)
        response = await client.perp.get_candles(GetPerpCandlesParams(
            instrument="inverse_perp", pair="btc_usd", range=interval, limit=limit))
    candles = normalize_candles(response.data, interval_minutes=minutes)
    if len(candles) < 30:
        raise RuntimeError(f"Only {len(candles)} completed {interval} candles received")
    return MarketSnapshot(datetime.now(timezone.utc), float(ticker.mark),
        float(ticker.last_price), float(ticker.funding_rate),
        datetime.fromisoformat(ticker.funding_time.replace("Z", "+00:00")), candles)

if __name__ == "__main__":
    s = asyncio.run(fetch_snapshot(interval="1m"))
    print({"mark": s.mark_price, "candles": len(s.candles),
           "last_completed": s.candles[-1].time.isoformat()})