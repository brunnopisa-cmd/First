"""Signal logic over completed 5-minute inverse_perp candles."""
from datetime import timezone

def ema(values, period=21):
    if len(values) < period: return None
    alpha = 2.0 / (period + 1)
    value = float(values[0])
    for price in values[1:]: value = alpha * float(price) + (1 - alpha) * value
    return value

def atr(candles, period=14):
    bars = list(candles)
    if len(bars) <= period: return None
    tr = []
    for i in range(1, len(bars)):
        cur, prev = bars[i], bars[i - 1]
        tr.append(max(float(cur.high)-float(cur.low), abs(float(cur.high)-float(prev.close)), abs(float(cur.low)-float(prev.close))))
    return sum(tr[-period:]) / period

def evaluate_breakout_short(completed_candles):
    """Return a SHORT setup with exchange-side protective levels."""
    bars = list(completed_candles)
    if len(bars) < 30:
        return {"signal":"WARMUP","reason":"Need at least 30 completed 5m candles","bars":len(bars)}
    closes = [float(b.close) for b in bars]
    ema21 = ema(closes, 21)
    latest = bars[-1]
    prior_lows = [float(b.low) for b in bars[-13:-1]]
    prior_low = min(prior_lows)
    volatility = atr(bars, 14)
    triggered = float(latest.close) < prior_low and float(latest.close) < ema21
    entry = float(latest.close)
    stoploss = entry + 1.5 * volatility if volatility else None
    takeprofit = entry - 3.0 * volatility if volatility else None
    valid = stoploss is not None and takeprofit is not None and takeprofit > 0 and stoploss > entry > takeprofit
    return {
        "signal":"SHORT" if triggered and valid else "WAIT",
        "reason":("5m breakout with ATR protective levels" if triggered and valid else "Breakout conditions not met" if not triggered else "Protective levels unavailable; entry blocked"),
        "bar_time":latest.time.astimezone(timezone.utc).isoformat(),
        "close":entry,"ema21":round(ema21,2),"prior_12_low":prior_low,
        "atr14":volatility,"stoploss":stoploss,"takeprofit":takeprofit,
        "bars":len(bars),"timeframe":"5m"
    }