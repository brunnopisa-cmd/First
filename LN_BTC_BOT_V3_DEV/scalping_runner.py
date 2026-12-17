"""1m scalping service with LN Markets live order routing and exchange-side protection."""
import asyncio, csv, json, os, threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from stream_feed import LNMStreamFeed
from scalping_engine import evaluate_scalp, atr
from q_learning_shadow import ShadowQLearner
from live_execution import load_config, make_client, LNMLiveExecutor, normalize_trailing_distance
from recovery_engine import RecoveryEngine
from inverse_scalp_paper import InverseScalpPaper, ScalpPaperConfig

ROOT=Path(__file__).resolve().parent
PORT=8769
CANDLE_ARCHIVE=ROOT/"data"/"live_1m_candles.csv"
STATE={"service":"LN BTC BOT - SCALPING 1M","mode":"LIVE","connection":"STARTING",
       "execution":"Awaiting authenticated preflight","signal":{"signal":"WARMUP"},
       "last_order":None,"account":None,"q_learning":None,"recovery":None,"paper":None,"paper_mark":None,"paper_last_result":None,"warning":"Live runner initialization"}
HTML="""<!doctype html><html lang='pt-BR'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>LN BTC BOT · SCALPING 1M</title><style>body{margin:0;background:#0b1020;color:#e8edf7;font:15px system-ui}main{max-width:900px;margin:auto;padding:22px}h1{font-size:22px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px}.card{background:#121c2d;border:1px solid #263752;border-radius:14px;padding:16px}.k{color:#93a3bd;font-size:12px}.v{font-size:22px;font-weight:700;margin-top:7px;overflow-wrap:anywhere}.banner{margin:14px 0;padding:13px;border-radius:10px;background:#322a18;color:#ffdf9a;border:1px solid #735d2c}pre{white-space:pre-wrap;overflow-wrap:anywhere;color:#c3d0e5;background:#0e1726;padding:14px;border-radius:10px}</style></head><body><main><h1>LN BTC BOT · SCALPING 1M — LIVE</h1><div id='banner' class='banner'>Initializing</div><section class='grid'><div class='card'><div class='k'>API connection</div><div class='v' id='conn'>—</div></div><div class='card'><div class='k'>Execution mode</div><div class='v' id='mode'>—</div></div><div class='card'><div class='k'>Real balance (sats)</div><div class='v' id='bal'>—</div></div><div class='card'><div class='k'>Real equity (sats)</div><div class='v' id='eq'>—</div></div><div class='card'><div class='k'>Index / Reference Price</div><div class='v' id='price'>—</div></div><div class='card'><div class='k'>1m signal</div><div class='v' id='signal'>—</div></div><div class='card'><div class='k'>RSI 14</div><div class='v' id='rsi'>—</div></div><div class='card'><div class='k'>EMA 9 / 21</div><div class='v' id='ema'>—</div></div><div class='card'><div class='k'>Initial risk stop / Trailing stop</div><div class='v' id='levels'>—</div></div><div class='card'><div class='k'>Running positions / pending orders</div><div class='v' id='pos'>—</div></div><div class='card'><div class='k'>Last real order status</div><div class='v' id='order'>—</div></div><div class='card'><div class='k'>Recovery engine</div><div class='v' id='recovery'>—</div></div><div class='card'><div class='k'>PAPER equity (sats)</div><div class='v' id='paperEquity'>—</div></div><div class='card'><div class='k'>PAPER open PnL (sats)</div><div class='v' id='paperPnl'>—</div></div><div class='card'><div class='k'>PAPER closed trades</div><div class='v' id='paperTrades'>0</div></div></section><h3>Live execution diagnostic</h3><pre id='details'>—</pre><small id='updated'></small></main><script>async function refresh(){try{let s=await(await fetch('/api/state',{cache:'no-store'})).json(),g=id=>document.getElementById(id);g('conn').textContent=s.connection||'—';g('mode').textContent=s.mode||'—';g('bal').textContent=s.account?.balance_sats??'—';g('eq').textContent=s.account?.equity_sats??'—';g('price').textContent=s.mark_price??'—';g('signal').textContent=s.signal?.signal||'—';g('rsi').textContent=s.signal?.rsi14?.toFixed?.(2)??'—';g('ema').textContent=(s.signal?.ema9?.toFixed?.(2)??'—')+' / '+(s.signal?.ema21?.toFixed?.(2)??'—');g('levels').textContent=(s.signal?.stoploss??'—')+' / '+(s.signal?.trailing_stop_fraction?((s.signal.trailing_stop_fraction*100).toFixed(3)+'%'):'—');g('pos').textContent=(s.account?.running_positions??'—')+' / '+(s.account?.open_orders??'—');g('order').textContent=s.last_order?.status||'—';g('recovery').textContent=s.recovery?.status||'—';g('paperEquity').textContent=(s.paper_mark?.equity_sats??s.paper?.metrics?.equity_sats)?.toFixed?.(2)??'—';g('paperPnl').textContent=s.paper_mark?.open_pnl_sats?.toFixed?.(2)??'—';g('paperTrades').textContent=s.paper?.metrics?.closed_trades??'0';g('banner').textContent=s.warning||s.execution||'Monitoring';g('details').textContent=JSON.stringify({execution:s.execution,signal_reason:s.signal?.reason,last_order:s.last_order,account:s.account,q_learning:s.q_learning,recovery:s.recovery,paper:s.paper,paper_mark:s.paper_mark,paper_last_result:s.paper_last_result,last_error:s.last_error,feed_last_message:s.last_message_at},null,2);g('updated').textContent=s.updated_at||'';}catch(e){document.getElementById('conn').textContent='OFFLINE';}}refresh();setInterval(refresh,1500);</script></body></html>"""
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path=="/api/state": body=json.dumps(STATE,ensure_ascii=False,default=str).encode();ctype="application/json; charset=utf-8";code=200
        elif self.path in ("/","/index.html"): body=HTML.encode();ctype="text/html; charset=utf-8";code=200
        else: self.send_error(404);return
        self.send_response(code);self.send_header("Content-Type",ctype);self.send_header("Cache-Control","no-store");self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)
    def log_message(self,*args): pass

def publish(**kw):
    STATE.update(kw);STATE["updated_at"]=datetime.now(timezone.utc).isoformat()

def audit_event(event, **data):
    path=ROOT/"reports"/"live_signal_audit.jsonl"
    path.parent.mkdir(parents=True,exist_ok=True)
    record={"timestamp":datetime.now(timezone.utc).isoformat(),"event":event,**data}
    with path.open("a",encoding="utf-8") as f:
        f.write(json.dumps(record,ensure_ascii=False,default=str)+"\n")

def read_last_archived_time():
    if not CANDLE_ARCHIVE.exists():
        return None
    last=None
    with CANDLE_ARCHIVE.open("r",newline="",encoding="utf-8") as f:
        for row in csv.DictReader(f):
            last=row.get("time")
    if not last:
        return None
    stamp=datetime.fromisoformat(last.replace("Z","+00:00"))
    return stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)

def archive_candle(bar,last_archived):
    if last_archived is not None and bar.time<=last_archived:
        return last_archived
    CANDLE_ARCHIVE.parent.mkdir(parents=True,exist_ok=True)
    new_file=not CANDLE_ARCHIVE.exists()
    with CANDLE_ARCHIVE.open("a",newline="",encoding="utf-8") as f:
        writer=csv.writer(f)
        if new_file:
            writer.writerow(["time","open","high","low","close","volume"])
        writer.writerow([bar.time.isoformat(),bar.open,bar.high,bar.low,bar.close,bar.volume])
    return bar.time

async def run():
    cfg=load_config()
    server=ThreadingHTTPServer(("127.0.0.1",PORT),Handler)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    print(f"SCALPING_LIVE_DASHBOARD=http://127.0.0.1:{PORT}",flush=True)
    feed=LNMStreamFeed(history_size=500,timeframe="1m")
    recovery=RecoveryEngine(ROOT/"reports",max_retries=2)
    publish(recovery=recovery.status())
    try:
        async with make_client() as client:
            executor=LNMLiveExecutor(client,cfg)
            audit=await recovery.preflight(executor)
            publish(connection="API ONLINE",mode="LIVE ARMED" if executor.enabled() else "LIVE DISARMED",
                execution="REAL ORDER ROUTING ENABLED" if executor.enabled() else "REAL ORDER ROUTING DISABLED",
                account={"balance_sats":audit["balance_sats"],"equity_sats":audit["equity_sats"],
                    "running_positions":len(audit["running"]),"open_orders":len(audit["open_orders"])},
                mark_price=audit["mark_price"],warning="Real funds mode. Single position; exchange trailing stop; risk gates active." if executor.enabled() else "Live gate is off; no orders can be submitted.")
            await feed.start()
            learner=ShadowQLearner(ROOT/"reports"/"q_learning_shadow_state_h5.json",horizon=int(os.getenv("QL_HORIZON_BARS","5")),fee_slippage_bps=30).load()
            paper=InverseScalpPaper(ScalpPaperConfig(
                starting_balance_sats=float(os.getenv("PAPER_STARTING_BALANCE_SATS","5000")),
                leverage=float(os.getenv("PAPER_LEVERAGE","10")),
                fee_rate=float(cfg.get("fee_rate",0.001)),
                slippage_rate=float(cfg.get("slippage_rate",0.0005)),
                max_risk_per_trade=float(cfg.get("max_risk_per_trade",0.05)),
                max_drawdown=float(cfg.get("max_drawdown",0.20)),
                max_margin_fraction=float(cfg.get("max_margin_fraction",0.70)),
                max_hold_bars=int(os.getenv("PAPER_MAX_HOLD_BARS","5")),
            ))
            publish(q_learning=learner.status("WAITING_FOR_HEALTHY_BAR"),paper=paper.snapshot())
            audit_event("RUNNER_STARTED",mode="LIVE",q_learning=learner.status("WAITING_FOR_HEALTHY_BAR"))
            seeded=feed.snapshot()["completed_candles"]
            last_archived=read_last_archived_time()
            trained_until_text=learner.data.get("last_bar_time")
            trained_until=datetime.fromisoformat(trained_until_text) if trained_until_text else None
            for i,historical_bar in enumerate(seeded):
                last_archived=archive_candle(historical_bar,last_archived)
                if trained_until is None or historical_bar.time>trained_until:
                    q_state=learner.observe(seeded[:i+1])
                    trained_until=historical_bar.time
            publish(q_learning=learner.status("HISTORY_CAUGHT_UP"))
            last_seen_bar=seeded[-1].time if seeded else None
            last_paper_bar=seeded[-1].time if seeded else None
            last_account_refresh=datetime.now(timezone.utc)
            while True:
                snap=feed.snapshot();bars=snap["completed_candles"];sig=evaluate_scalp(bars)
                now=datetime.now(timezone.utc)
                msg_age=(now-snap["last_message_at"]).total_seconds() if snap["last_message_at"] else 999999
                ticker_age=(now-snap["last_ticker_at"]).total_seconds() if snap.get("last_ticker_at") else 999999
                bar_age=(now-bars[-1].time).total_seconds() if bars else 999999
                # Mark-price freshness must come from ticker events, not the much slower OHLC stream.
                healthy=bool(snap["connected"] and snap["mark_price"] and ticker_age<=15 and bar_age<=120)
                if not healthy: sig={"signal":"WAIT","reason":"Feed stale/disconnected; live entries blocked","bars":len(bars),"timeframe":"1m"}
                if healthy and sig.get("signal") in ("LONG","SHORT"):
                    entry=float(snap["mark_price"]);dist=float(sig["stop_distance"])
                    try:
                        trail=normalize_trailing_distance(dist/entry)
                        dist=entry*trail
                        sig["stoploss"]=entry-dist if sig["signal"]=="LONG" else entry+dist
                        sig["trailing_stop_fraction"]=trail
                        sig["takeprofit"]=None
                        sig["entry_reference"]=entry
                    except ValueError as exc:
                        sig["signal"]="WAIT";sig["reason"]=f"Execution stop rejected: {exc}"
                base_sig=sig.copy()
                q_decision=learner.authorize_entry(bars,base_sig) if healthy and bars else {"allowed":False,"decision":"WAIT","reason":"Feed/context unavailable"}
                # Q-learning is advisory/shadow only; it no longer vetoes a valid
                # technical signal. Hard execution and account-risk checks remain active.
                sig["q_learning_decision"]=q_decision
                result=None
                bar=bars[-1] if bars else None
                paper_mark=paper.mark_to_market(float(snap["mark_price"])) if healthy and snap.get("mark_price") else None
                if bar is not None and bar.time!=last_paper_bar:
                    last_paper_bar=bar.time
                    paper_signal={"signal":"WAIT","reason":"Q-Learning gate rejected or feed unhealthy"}
                    if healthy and q_decision.get("allowed"):
                        paper_vol=atr(bars,14)
                        if paper_vol and float(paper_vol)>0:
                            paper_stop=1.2*float(paper_vol)
                            paper_signal={"signal":q_decision["decision"],"stop_distance":paper_stop,
                                "take_profit_distance":1.8*paper_stop,"strategy":q_decision.get("selected_strategy")}
                    paper_result=paper.on_completed_bar(bar,paper_signal,allow_entry=healthy)
                    publish(paper=paper.snapshot(),paper_mark=paper_mark,paper_last_result=paper_result)
                    if paper_result and paper_result.get("event") in ("paper_entry","paper_exit"):
                        audit_event("PAPER_LIFECYCLE",bar_time=bar.time.isoformat(),result=paper_result)
                if healthy and bar is not None and bar.time!=last_seen_bar:
                    last_seen_bar=bar.time
                    last_archived=archive_candle(bar,last_archived)
                    sig["bar_time"]=bar.time.isoformat()
                    q_state=learner.observe(bars)
                    q_decision=learner.authorize_entry(bars,base_sig)
                    sig=base_sig.copy()
                    # Q-Learning is shadow-only: it cannot create live entry signals.
                    if sig.get("signal") in ("LONG","SHORT"):
                        entry=float(snap["mark_price"]);dist=float(sig["stop_distance"])
                        try:
                            trail=normalize_trailing_distance(dist/entry)
                            dist=entry*trail
                            sig["stoploss"]=entry-dist if sig["signal"]=="LONG" else entry+dist
                            sig["trailing_stop_fraction"]=trail
                            sig["takeprofit"]=None
                            sig["entry_reference"]=entry
                        except ValueError as exc:
                            sig["signal"]="WAIT";sig["reason"]=f"Execution stop rejected: {exc}"
                    sig["bar_time"]=bar.time.isoformat()
                    sig["q_learning_decision"]=q_decision
                    publish(q_learning={**q_state,"live_decision":q_decision})
                    audit_event("BAR_EVALUATION",bar_time=bar.time.isoformat(),signal=sig.get("signal"),
                        reason=sig.get("reason"),ema9=sig.get("ema9"),ema21=sig.get("ema21"),
                        rsi14=sig.get("rsi14"),atr14=sig.get("atr14"),mark_price=snap["mark_price"],
                        feed_message_age_seconds=round(msg_age,2),ticker_age_seconds=round(ticker_age,2),completed_bar_age_seconds=round(bar_age,2),
                        q_learning=q_state)
                    if sig.get("signal") in ("LONG","SHORT"):
                        if executor.enabled():
                            result=await recovery.execute(executor,sig)
                            publish(last_order=result,execution="REAL ORDER ROUTING ENABLED",recovery=recovery.status())
                            audit_event("ORDER_ATTEMPT_RESULT",bar_time=bar.time.isoformat(),signal=sig.get("signal"),result=result)
                        else:
                            audit_event("ENTRY_BLOCKED",bar_time=bar.time.isoformat(),reason="Live order routing disabled")
                if (now-last_account_refresh).total_seconds()>=20:
                    try:
                        audit=await recovery.preflight(executor);last_account_refresh=now
                        publish(account={"balance_sats":audit["balance_sats"],"equity_sats":audit["equity_sats"],
                            "running_positions":len(audit["running"]),"open_orders":len(audit["open_orders"])},
                            mark_price=audit["mark_price"],recovery=recovery.status())
                    except Exception as exc:
                        recovery.last_error=f"{type(exc).__name__}: {str(exc)[:400]}"
                        recovery.record("ACCOUNT_REFRESH_FAILED",error_type=type(exc).__name__,error=str(exc)[:600])
                        publish(recovery=recovery.status(),warning="API account refresh failing; entries remain protected until preflight recovers.")
                publish(connection="ONLINE" if healthy else "STALE / BLOCKED",mark_price=snap["mark_price"],last_price=snap["last_price"],
                    signal=sig,q_learning={**learner.status("SHADOW_ONLY"),"live_decision":q_decision},
                    last_message_at=snap["last_message_at"],last_ticker_at=snap.get("last_ticker_at"),
                    last_ohlc_at=snap.get("last_ohlc_at"),last_error=snap["last_error"],
                    mode="LIVE ARMED" if executor.enabled() else "LIVE DISARMED",
                    execution="REAL ORDER ROUTING ENABLED" if executor.enabled() else "REAL ORDER ROUTING DISABLED",
                    recovery=recovery.status(),paper=paper.snapshot(),paper_mark=paper_mark,
                    warning=("Feed healthy; monitoring completed 1m candles." if healthy else "Feed stale/disconnected: live entries blocked."))
                try: await feed.next_update(timeout=1.5)
                except asyncio.TimeoutError: pass
    except Exception as exc:
        publish(connection="ERROR",mode="LIVE HALTED",execution="ORDER ROUTING HALTED",warning="Service exception; no further entries.",last_error=f"{type(exc).__name__}: {exc}")
        raise
    finally:
        await feed.close();server.shutdown();server.server_close()
if __name__=="__main__": asyncio.run(run())