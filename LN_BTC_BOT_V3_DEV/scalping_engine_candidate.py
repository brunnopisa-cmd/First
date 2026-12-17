"""BTC scalping signal engine. The live runner applies independent execution gates.

5m trend alignment + 1m EMA pullback/reclaim + candle confirmation.
Includes a conservative OHLC backtest helper; this module never places orders.
"""
from dataclasses import dataclass
from math import isfinite

@dataclass
class Bar:
    time: object
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0

def ema(values, period):
    if len(values) < period: return None
    alpha=2.0/(period+1); value=float(values[0])
    for x in values[1:]: value=alpha*float(x)+(1-alpha)*value
    return value

def rsi(values, period=14):
    if len(values) <= period: return None
    ch=[float(values[i])-float(values[i-1]) for i in range(1,len(values))]
    gains=sum(max(x,0) for x in ch[-period:])/period
    losses=sum(max(-x,0) for x in ch[-period:])/period
    if losses==0: return 100.0 if gains else 50.0
    return 100.0-100.0/(1.0+gains/losses)

def atr(bars, period=14):
    if len(bars)<=period: return None
    tr=[]
    for i in range(1,len(bars)):
        b,p=bars[i],bars[i-1]
        tr.append(max(b.high-b.low,abs(b.high-p.close),abs(b.low-p.close)))
    return sum(tr[-period:])/period

def aggregate(bars, minutes):
    """Build correctly UTC-aligned, fully completed higher-timeframe candles."""
    groups={}
    for bar in bars:
        minute=int(bar.time.timestamp()//60)
        groups.setdefault(minute//minutes,[]).append(bar)
    out=[]
    for bucket,chunk in sorted(groups.items()):
        if len(chunk)!=minutes:
            continue
        stamps=[int(x.time.timestamp()//60) for x in chunk]
        if stamps!=list(range(bucket*minutes,(bucket+1)*minutes)):
            continue
        out.append(Bar(chunk[-1].time,chunk[0].open,max(x.high for x in chunk),
                       min(x.low for x in chunk),chunk[-1].close,sum(x.volume for x in chunk)))
    return out


def evaluate_candidate(bars):
    bars=list(bars)
    if len(bars)<260:
        return {"signal":"WAIT","reason":"Need at least 260 contiguous 1m candles to establish 5m trend context",
                "bars":len(bars),"strategy":"5m_trend_1m_pullback_reclaim"}
    # Use completed 5m bars only; discard the currently forming 5m bucket.
    five=aggregate(bars,5)
    if len(five)<50:
        return {"signal":"WAIT","reason":"Insufficient completed 5m candles for trend filter",
                "bars_5m":len(five),"strategy":"5m_trend_1m_pullback_reclaim"}
    c=[b.close for b in bars]; c5=[b.close for b in five]
    e9=ema(c[-80:],9); e21=ema(c[-100:],21)
    e20_5=ema(c5[-80:],20); e50_5=ema(c5[-100:],50)
    momentum=rsi(c,14); volatility=atr(bars,14)
    if not all(x is not None and isfinite(float(x)) for x in (e9,e21,e20_5,e50_5,momentum,volatility)):
        return {"signal":"WAIT","reason":"Indicator warmup or invalid data"}
    if volatility<=0: return {"signal":"WAIT","reason":"Invalid ATR"}
    last,prev=bars[-1],bars[-2]
    # Avoid low-range/doji confirmations and entries after an extended candle.
    body=abs(last.close-last.open)
    if body < 0.25*volatility:
        side="WAIT"; reason="Confirmation candle too weak"
    elif body > 1.35*volatility:
        side="WAIT"; reason="Move already extended; do not chase"
    else:
        # 5m direction + 1m direction must agree.
        up5=e20_5>e50_5 and e20_5>ema([x.close for x in five[-25:]],20)
        dn5=e20_5<e50_5 and e20_5<ema([x.close for x in five[-25:]],20)
        up1=e9>e21
        dn1=e9<e21
        recent=bars[-4:-1]
        touched_long=any(x.low <= e9+0.20*volatility for x in recent)
        touched_short=any(x.high >= e9-0.20*volatility for x in recent)
        reclaim_long=(last.close>e9 and last.close>prev.high and last.close>last.open)
        reclaim_short=(last.close<e9 and last.close<prev.low and last.close<last.open)
        if up5 and up1 and touched_long and reclaim_long and 48<=momentum<=68:
            side="LONG"; reason="5m uptrend + 1m EMA pullback + bullish reclaim confirmation"
        elif dn5 and dn1 and touched_short and reclaim_short and 32<=momentum<=52:
            side="SHORT"; reason="5m downtrend + 1m EMA pullback + bearish reclaim confirmation"
        else:
            side="WAIT"; reason="No aligned 5m trend + 1m pullback/reclaim setup"
    entry=float(last.close); stop=1.5*volatility
    # Expected 2R must exceed round-trip cost by a meaningful buffer.
    round_trip_cost=2*(0.001+0.0005)
    target_fraction=(2*stop)/entry
    if side in ("LONG","SHORT") and target_fraction < round_trip_cost*1.5:
        side="WAIT"; reason="Expected target does not clear fees/slippage with 1.5x cost buffer"
    return {"signal":side,"reason":reason,"bar_time":last.time.isoformat(),
            "entry_reference":entry,"stop_distance":stop,"take_profit_distance":2*stop,
            "ema9":e9,"ema21":e21,"ema20_5m":e20_5,"ema50_5m":e50_5,
            "rsi14":momentum,"atr14":volatility,"bars":len(bars),"bars_5m":len(five),
            "timeframe":"1m","trend_timeframe":"5m","strategy":"5m_trend_1m_pullback_reclaim",
            "estimated_round_trip_cost_bps":30,"target_distance_bps":target_fraction*10000}

def backtest(bars, fee_rate=0.001, slippage_rate=0.0005, horizon=12):
    bars=list(bars); trades=[]; i=260
    while i < len(bars)-horizon-1:
        sig=evaluate_candidate(bars[:i+1])
        if sig["signal"] not in ("LONG","SHORT"):
            i+=1; continue
        side=sig["signal"]; entry_bar=bars[i+1]
        entry=entry_bar.open; dist=sig["stop_distance"]
        stop=entry-dist if side=="LONG" else entry+dist
        target=entry+2*dist if side=="LONG" else entry-2*dist
        exit_price=None; outcome="TIME"
        for j in range(i+1,min(i+1+horizon,len(bars))):
            b=bars[j]
            if side=="LONG":
                if b.low<=stop: exit_price=stop; outcome="STOP"; break
                if b.high>=target: exit_price=target; outcome="TARGET"; break
            else:
                if b.high>=stop: exit_price=stop; outcome="STOP"; break
                if b.low<=target: exit_price=target; outcome="TARGET"; break
        if exit_price is None: exit_price=bars[min(i+horizon,len(bars)-1)].close
        gross=((exit_price-entry)/entry if side=="LONG" else (entry-exit_price)/entry)*10000
        net=gross-2*(fee_rate+slippage_rate)*10000
        trades.append({"side":side,"outcome":outcome,"gross_bps":gross,"net_bps":net,
                       "entry_time":entry_bar.time.isoformat(),"entry":entry,"exit":exit_price})
        i+=horizon
    if not trades: return {"trades":0,"note":"No entries triggered in available sample"}
    nets=[x["net_bps"] for x in trades]; wins=sum(x>0 for x in nets)
    eq=peak=0.0; maxdd=0.0
    for x in nets:
        eq+=x; peak=max(peak,eq); maxdd=max(maxdd,peak-eq)
    return {"trades":len(trades),"wins_net":wins,"losses_net":len(trades)-wins,
            "win_rate_net":round(100*wins/len(trades),2),
            "avg_gross_bps":round(sum(x["gross_bps"] for x in trades)/len(trades),2),
            "avg_net_bps":round(sum(nets)/len(nets),2),"total_net_bps":round(sum(nets),2),
            "max_drawdown_bps":round(maxdd,2),"fees_slippage_round_trip_bps":round(2*(fee_rate+slippage_rate)*10000,2),
            "outcomes":{k:sum(t["outcome"]==k for t in trades) for k in ("TARGET","STOP","TIME")},
            "sample_trades":trades[-10:]}