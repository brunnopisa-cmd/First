"""Read-only LN Markets historical OHLC backfill with cursor pagination."""
import asyncio,csv,json,time
from pathlib import Path
from datetime import datetime,timezone
from lnmarkets_sdk.rest.v3.http.client import LNMClient
from lnmarkets_sdk.rest.v3.models.perp import GetPerpCandlesParams,PerpCandleCursor

ROOT=Path(__file__).resolve().parent
OUT=ROOT/"data"/"historical_1m_candles.csv"
REPORT=ROOT/"reports"/"historical_backfill.json"

async def main():
    cursor=None; rows={}; pages=0; errors=[]
    async with LNMClient() as client:
        while pages<20:
            params=GetPerpCandlesParams(instrument="inverse_perp",pair="btc_usd",
                range="1m",limit=1000,cursor=cursor)
            try:
                response=await client.perp.get_candles(params)
            except Exception as exc:
                errors.append({"page":pages+1,"error":type(exc).__name__,"message":str(exc)[:250]})
                break
            pages+=1
            for x in response.data:
                stamp=datetime.fromisoformat(str(x.time).replace("Z","+00:00")).astimezone(timezone.utc)
                if (stamp.timestamp()+60) <= datetime.now(timezone.utc).timestamp():
                    rows[stamp.isoformat()]={"time":stamp.isoformat(),"open":float(x.open),
                        "high":float(x.high),"low":float(x.low),"close":float(x.close),"volume":float(x.volume)}
            nxt=getattr(response,"next_cursor",None)
            if not nxt:
                break
            cursor=PerpCandleCursor(value=nxt.value)
            await asyncio.sleep(0.35)
    OUT.parent.mkdir(parents=True,exist_ok=True)
    if OUT.exists():
        with OUT.open("r",newline="",encoding="utf-8") as f:
            for x in csv.DictReader(f):
                if x.get("time"): rows.setdefault(x["time"],x)
    ordered=sorted(rows.values(),key=lambda x:x["time"])
    tmp=OUT.with_suffix(".tmp")
    with tmp.open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=["time","open","high","low","close","volume"])
        w.writeheader();w.writerows(ordered)
    tmp.replace(OUT)
    gaps=[]
    for a,b in zip(ordered,ordered[1:]):
        ta=datetime.fromisoformat(a["time"]);tb=datetime.fromisoformat(b["time"])
        delta=(tb-ta).total_seconds()
        if delta>90:gaps.append({"from":a["time"],"to":b["time"],"minutes":round(delta/60,2)})
    report={"updated_at":datetime.now(timezone.utc).isoformat(),"source":"LN Markets REST v3 public OHLC 1m",
        "pages_fetched":pages,"candles_total":len(ordered),"first":ordered[0]["time"] if ordered else None,
        "last":ordered[-1]["time"] if ordered else None,"gaps_over_90s":len(gaps),
        "largest_gaps":sorted(gaps,key=lambda x:x["minutes"],reverse=True)[:20],"errors":errors,
        "read_only":True,"max_pages":20}
    REPORT.write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report,indent=2),flush=True)
if __name__=="__main__": asyncio.run(main())
