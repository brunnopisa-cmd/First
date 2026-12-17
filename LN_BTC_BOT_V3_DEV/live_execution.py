"""Fail-closed LN Markets live execution adapter for isolated inverse BTC/USD.

No order is sent unless live_config.json enables it AND the process environment
contains LN_BOT_LIVE_CONFIRM=ENABLE_REAL_ORDERS. Default configuration is disabled.
"""
import asyncio, hashlib, json, os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from lnmarkets_sdk.rest.v3.http.client import LNMClient, APIClientConfig, APIAuthContext
from lnmarkets_sdk.rest.v3.models.perp import PerpMarketFilter, PerpMarketKey, PerpOrder, PerpStoploss, GetPerpTradeParams, PerpTradeParams

ROOT=Path(__file__).resolve().parent
CONFIG_PATH=ROOT/"live_config.json"
STATE_PATH=ROOT/"live_risk_state.json"
SAT=100_000_000

def load_config():
    c=json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    if not isinstance(c.get("live_enabled"),bool): raise ValueError("live_enabled must be boolean")
    if not 10<=int(c["default_leverage"])<=50: raise ValueError("Leverage policy is 10x–50x")
    if not 0<float(c["max_risk_per_trade"])<=0.05: raise ValueError("Risk per trade must be <=5%")
    if not 0<float(c["max_drawdown"])<=0.20: raise ValueError("Drawdown must be <=20%")
    if not 0<float(c["max_margin_fraction"])<=0.70: raise ValueError("Margin cap must be <=70%")
    return c

def load_credentials():
    key = os.getenv("LN_MARKETS_API_KEY")
    secret = os.getenv("LN_MARKETS_API_SECRET")
    phrase = os.getenv("LN_MARKETS_API_PASSPHRASE")
    if not all((key, secret, phrase)):
        raise RuntimeError("Set LN_MARKETS_API_KEY, LN_MARKETS_API_SECRET and LN_MARKETS_API_PASSPHRASE in the process environment")
    return key, secret, phrase

def make_client():
    key,secret,phrase=load_credentials()
    cfg=APIClientConfig(authentication=APIAuthContext(key=key,secret=secret,passphrase=phrase),network="mainnet",timeout=15,max_retries=0)
    return LNMClient(cfg)

def _error_details(exc):
    api_error=getattr(exc,"error",None)
    return {
        "error_type":type(exc).__name__,
        "error":str(exc)[:500],
        "http_status":getattr(api_error,"status",None),
        "api_code":getattr(api_error,"code",None),
        "api_message":getattr(api_error,"message",None),
    }

@dataclass(frozen=True)
class SizedOrder:
    allowed:bool
    reason:str
    quantity_usd:float=0.0
    margin_sats:int=0
    risk_budget_sats:float=0.0
    estimated_stop_loss_sats:float=0.0

def size_inverse_order(*,balance_sats,equity_sats,baseline_sats,entry,stoploss,side,leverage,
                       fee_rate=0.001,slippage_rate=0.0005,max_risk=0.05,max_drawdown=0.20,max_margin_fraction=0.70):
    vals=(balance_sats,equity_sats,baseline_sats,entry,stoploss,leverage,fee_rate,slippage_rate,max_risk,max_drawdown,max_margin_fraction)
    try:
        if any(not __import__("math").isfinite(float(v)) for v in vals): return SizedOrder(False,"Non-finite input")
    except (TypeError,ValueError): return SizedOrder(False,"Invalid numeric input")
    if min(balance_sats,equity_sats,baseline_sats,entry,stoploss)<=0: return SizedOrder(False,"Balance/equity/prices must be positive")
    if side not in ("LONG","SHORT"): return SizedOrder(False,"Unsupported side")
    if not 10<=float(leverage)<=50: return SizedOrder(False,"Leverage must be 10x–50x")
    if not 0<max_risk<=0.05 or not 0<max_drawdown<=0.20: return SizedOrder(False,"Risk policy exceeds hard limits")
    if not 0<max_margin_fraction<=0.70: return SizedOrder(False,"Margin cap exceeds 70%")
    if equity_sats<=baseline_sats*(1-max_drawdown): return SizedOrder(False,"20% cumulative drawdown lockout")
    if side=="SHORT" and not stoploss>entry: return SizedOrder(False,"SHORT stoploss must be above entry")
    if side=="LONG" and not stoploss<entry: return SizedOrder(False,"LONG stoploss must be below entry")
    adverse_entry=entry*(1-slippage_rate if side=="SHORT" else 1+slippage_rate)
    adverse_exit=stoploss*(1+slippage_rate if side=="SHORT" else 1-slippage_rate)
    if min(adverse_entry,adverse_exit)<=0: return SizedOrder(False,"Invalid adverse execution prices")
    pnl_loss_per_usd=abs((1/adverse_entry)-(1/adverse_exit))*SAT
    fee_per_usd=fee_rate*SAT*((1/adverse_entry)+(1/adverse_exit))
    risk_per_usd=pnl_loss_per_usd+fee_per_usd
    if risk_per_usd<=0: return SizedOrder(False,"Could not calculate stop risk")
    budget=equity_sats*max_risk
    quantity=budget/risk_per_usd
    margin=int(quantity/entry/float(leverage)*SAT)
    margin_cap=int(balance_sats*max_margin_fraction)
    if margin>margin_cap:
        quantity=margin_cap/SAT*entry*float(leverage)
        margin=int(quantity/entry/float(leverage)*SAT)
    estimated=quantity*risk_per_usd
    if margin<1 or margin>margin_cap or margin>balance_sats: return SizedOrder(False,"Insufficient free margin")
    if estimated>budget+1e-6: return SizedOrder(False,"Risk budget exceeded after margin cap")
    return SizedOrder(True,"Inverse-contract risk sizing includes fees and adverse slippage",quantity,margin,budget,estimated)

def normalize_trailing_distance(value):
    """Round trailing distance up to avoid undersizing stop to LN Markets 0.001 increments."""
    from decimal import Decimal, ROUND_CEILING
    raw = Decimal(str(value))
    if raw < Decimal("0.0005") or raw > Decimal("0.01"):
        raise ValueError("Trailing distance outside safety bounds (0.05%–1.00%)")
    normalized = (raw / Decimal("0.001")).to_integral_value(rounding=ROUND_CEILING) * Decimal("0.001")
    if normalized < Decimal("0.001"):
        normalized = Decimal("0.001")
    return float(normalized)


def _load_state():
    return json.loads(STATE_PATH.read_text(encoding="utf-8")) if STATE_PATH.exists() else {}

def _save_state(s):
    tmp=STATE_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(s,indent=2),encoding="utf-8")
    tmp.replace(STATE_PATH)

class LNMLiveExecutor:
    def __init__(self,client,config=None): self.client=client; self.config=config or load_config()
    def enabled(self):
        return self.config.get("live_enabled") is True and os.getenv("LN_BOT_LIVE_CONFIRM")=="ENABLE_REAL_ORDERS"
    async def preflight(self):
        account=await self.client.account.get_account()
        # Query all isolated perpetual markets so an unrelated open trade also blocks this bot.
        running=await self.client.perp.isolated.get_running_trades()
        opened=await self.client.perp.isolated.get_open_trades()
        ticker=await self.client.perp.get_ticker(PerpMarketKey(instrument="inverse_perp",pair="btc_usd"))
        balance=int(account.balance)
        equity=balance+sum(int(getattr(t,"margin",0))+int(getattr(t,"pl",0) or 0) for t in running)
        return {"balance_sats":balance,"equity_sats":equity,"running":running,"open_orders":opened,"mark_price":float(ticker.mark),"market_time":str(ticker.time)}
    async def execute_signal(self,signal):
        if not self.enabled(): return {"status":"BLOCKED","reason":"Live mode disabled; no order sent"}
        if signal.get("signal") not in ("LONG","SHORT"): return {"status":"NO_TRADE","reason":"No directional signal"}
        if not signal.get("bar_time") or not signal.get("stoploss") or not signal.get("trailing_stop_fraction"):
            return {"status":"BLOCKED","reason":"Signal missing candle time, initial risk stop, or trailing distance"}
        try:
            audit=await self.preflight()
        except Exception as exc:
            return {"status":"RETRYABLE_PRECHECK_ERROR","reason":"Exchange preflight failed before any order submission",
                    **_error_details(exc)}
        if audit["running"] or audit["open_orders"]: return {"status":"BLOCKED","reason":"Existing running position/open order; single-position rule"}
        stamp=datetime.fromisoformat(signal["bar_time"].replace("Z","+00:00"))
        if (datetime.now(timezone.utc)-stamp).total_seconds()>600: return {"status":"BLOCKED","reason":"Signal candle is stale"}
        state=_load_state()
        pending=state.get("pending_submission")
        if pending:
            try:
                recovered=await self.client.perp.isolated.get_trade(GetPerpTradeParams(clientId=pending["client_id"]))
            except Exception as exc:
                # A definitive exchange NOT_FOUND response resolves the old clientId.
                # Do not treat auth, timeout, rate-limit, or server errors as absence.
                error_text=str(exc).upper()
                if "NOT_FOUND" in error_text or "404" in error_text:
                    state.pop("pending_submission",None)
                    state["last_reconciliation"]={
                        "client_id":pending.get("client_id"),
                        "result":"CONFIRMED_NOT_FOUND",
                        "reconciled_at":datetime.now(timezone.utc).isoformat()
                    }
                    _save_state(state)
                    pending=None
                else:
                    return {"status":"BLOCKED","reason":"Unresolved prior submission; duplicate entries locked pending manual reconciliation",
                        "client_id":pending.get("client_id"),"error_type":type(exc).__name__}
            if pending is not None and recovered:
                return {"status":"BLOCKED","reason":"Prior submission found; reconcile its exchange position before any new entry",
                    "client_id":pending.get("client_id"),"trade_id":str(getattr(recovered,"id",""))}
            if pending is not None:
                return {"status":"BLOCKED","reason":"Prior submission remains unresolved; no new order will be sent",
                    "client_id":pending.get("client_id")}
        baseline=int(state.get("baseline_equity_sats",audit["equity_sats"]))
        if "baseline_equity_sats" not in state:
            state["baseline_equity_sats"]=baseline
            _save_state(state)
        side=signal["signal"]
        leverage=int(self.config["default_leverage"])
        sized=size_inverse_order(balance_sats=audit["balance_sats"],equity_sats=audit["equity_sats"],baseline_sats=baseline,
            entry=audit["mark_price"],stoploss=float(signal["stoploss"]),side=side,leverage=leverage,
            fee_rate=float(self.config["fee_rate"]),slippage_rate=float(self.config["slippage_rate"]),
            max_risk=float(self.config["max_risk_per_trade"]),max_drawdown=float(self.config["max_drawdown"]),
            max_margin_fraction=float(self.config["max_margin_fraction"]))
        if not sized.allowed: return {"status":"BLOCKED","reason":sized.reason}
        raw=f"lnbtc-v3:{side}:{signal['bar_time']}"
        client_id=hashlib.sha256(raw.encode()).hexdigest()[:64]
        try:
            existing=await self.client.perp.isolated.get_trade(GetPerpTradeParams(client_id=client_id))
            if existing: return {"status":"EXISTS","reason":"Idempotent clientId already exists"}
        except Exception as exc:
            error_text=str(exc).upper()
            if "NOT_FOUND" not in error_text and "404" not in error_text:
                return {"status":"BLOCKED","reason":"Idempotency lookup failed; no order submitted",
                        **_error_details(exc)}
        trail_fraction=float(signal["trailing_stop_fraction"])
        try:
            trail_fraction=normalize_trailing_distance(trail_fraction)
        except ValueError as exc:
            return {"status":"BLOCKED","reason":str(exc),
                    "trailing_stop_fraction":trail_fraction}
        order=PerpOrder(instrument="inverse_perp",pair="btc_usd",type="market",
            side="sell" if side=="SHORT" else "buy",margin=sized.margin_sats,leverage=leverage,
            stoploss=PerpStoploss(mode="trailing",value=trail_fraction),
            clientId=client_id,label="LN-BTC-BOT-V3")
        state["pending_submission"]={"client_id":client_id,"side":side,"bar_time":signal["bar_time"],
            "created_at":datetime.now(timezone.utc).isoformat(),"status":"SUBMISSION_IN_PROGRESS"}
        _save_state(state)
        try:
            trade=await self.client.perp.isolated.new_trade(order)
        except Exception as exc:
            submit_details=_error_details(exc)
            try:
                trade=await self.client.perp.isolated.get_trade(GetPerpTradeParams(client_id=client_id))
                if not trade:
                    state.pop("pending_submission",None)
                    state["last_reconciliation"]={
                        "client_id":client_id,
                        "result":"CONFIRMED_NOT_FOUND_AFTER_SUBMIT_ERROR",
                        "submit_error":submit_details,
                        "reconciled_at":datetime.now(timezone.utc).isoformat()
                    }
                    _save_state(state)
                    return {"status":"REJECTED","reason":"Exchange lookup returned no trade; submission failed; inspect submit_error",
                        "client_id":client_id,"submit_error_type":submit_details["error_type"],
                        "submit_error":submit_details["error"],"submit_http_status":submit_details["http_status"],
                        "submit_api_code":submit_details["api_code"],"reconciliation":"CONFIRMED_NOT_FOUND"}
            except Exception as reconcile_exc:
                reconcile_details=_error_details(reconcile_exc)
                reconcile_text=(str(reconcile_exc)+" "+str(reconcile_details.get("api_code"))).upper()
                if "NOT_FOUND" in reconcile_text or reconcile_details.get("http_status")==404:
                    state.pop("pending_submission",None)
                    state["last_reconciliation"]={
                        "client_id":client_id,
                        "result":"CONFIRMED_NOT_FOUND_AFTER_SUBMIT_ERROR",
                        "submit_error":submit_details,
                        "reconciled_at":datetime.now(timezone.utc).isoformat()
                    }
                    _save_state(state)
                    return {"status":"REJECTED","reason":"Exchange confirms no trade was created; submission failed; inspect submit_error",
                        "client_id":client_id,"submit_error_type":submit_details["error_type"],
                        "submit_error":submit_details["error"],"submit_http_status":submit_details["http_status"],
                        "submit_api_code":submit_details["api_code"],"reconciliation":"CONFIRMED_NOT_FOUND"}
                submit_details=_error_details(exc)
                reconcile_details=_error_details(reconcile_exc)
                state["pending_submission"]["status"]="UNKNOWN_REQUIRES_RECONCILIATION"
                state["pending_submission"]["submit_error"]=submit_details
                state["pending_submission"]["reconcile_error"]=reconcile_details
                _save_state(state)
                return {"status":"UNKNOWN","reason":"Could not reconcile order; manual review required; duplicate entries locked",
                    "client_id":client_id,"submit_error":submit_details,
                    "reconcile_error":reconcile_details}
        state.pop("pending_submission",None)
        state["last_trade"]={"status":"SUBMITTED","trade_id":str(trade.id),"side":side,"leverage":leverage,
            "margin_sats":sized.margin_sats,"quantity_usd":sized.quantity_usd,"client_id":client_id,
            "bar_time":signal["bar_time"],"submitted_at":datetime.now(timezone.utc).isoformat()}
        _save_state(state)
        if not bool(getattr(trade,"running",False)):
            return {"status":"REVIEW","reason":"Order not confirmed running; inspect exchange state","trade_id":str(trade.id)}
        confirmed_trailing=float(getattr(trade,"stoploss_trailing_distance",0) or 0)
        if float(getattr(trade,"stoploss",0) or 0)<=0 or confirmed_trailing<=0:
            await self.client.perp.isolated.close(PerpTradeParams(id=trade.id,instrument="inverse_perp",pair="btc_usd"))
            return {"status":"CLOSED_SAFETY","reason":"Exchange did not confirm an active trailing stop; position close requested",
                "trade_id":str(trade.id),"reported_trailing_distance":confirmed_trailing}
        return {"status":"OPEN","trade_id":str(trade.id),"side":side,"leverage":leverage,
            "margin_sats":sized.margin_sats,"estimated_stop_loss_sats":round(sized.estimated_stop_loss_sats,2),
            "stop_mode":"trailing","trailing_stop_fraction":confirmed_trailing,"takeprofit":"none — trailing stop manages exit"}

async def main():
    c=load_config()
    if not c["live_enabled"] or os.getenv("LN_BOT_LIVE_CONFIRM")!="ENABLE_REAL_ORDERS":
        print("LIVE_DISABLED — adapter ready; no order sent")
        return
    async with make_client() as client:
        ex=LNMLiveExecutor(client,c); a=await ex.preflight()
        print(json.dumps({"status":"PREFLIGHT_ONLY","balance_sats":a["balance_sats"],"equity_sats":a["equity_sats"],
            "running_positions":len(a["running"]),"open_orders":len(a["open_orders"]),"mark_price":a["mark_price"]}))

if __name__=="__main__": asyncio.run(main())