"""Sats-ledger backtest for the active Breakout SHORT setup.
No exchange order routing. Historical OHLC/funding simulation only.
"""
import csv, json, math, statistics
from datetime import datetime, timezone
from pathlib import Path

from lnm_contract import (
    SAT, D, inverse_pnl_sats, margin_sats, liquidation_price,
    funding_cashflow_sats, trading_fee_sats, sats_to_usd,
)

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
REPORTS = ROOT / "reports"
REPORTS.mkdir(exist_ok=True)

BANKROLL_USD = 100.0
QUANTITY_USD = 100.0
LEVERAGE = 10.0
TP_PCT = 1.5
FEE_RATE = 0.001
ENTRY_SLIPPAGE = 0.0005
TOPUP_TRIGGER = 0.50
TOPUP_CHUNK_USD = 5.0
TOPUP_CAP_USD = 20.0
MAX_HOLD_HOURS = 168


def epoch(iso):
    return int(datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp())


def load_data():
    with (DATA / "lnmarkets_inverse_perp_5m_365d.csv").open(encoding="utf-8-sig", newline="") as f:
        bars = list(csv.DictReader(f))
    bars = [{
        "time": x["time"], "ts": epoch(x["time"]),
        "open": float(x["open"]), "high": float(x["high"]),
        "low": float(x["low"]), "close": float(x["close"]),
    } for x in bars]
    bars.sort(key=lambda x: x["ts"])
    # The current source file contains more than 365 days; use the latest 365d only.
    cutoff = bars[-1]["ts"] - 365 * 24 * 3600
    bars = [b for b in bars if b["ts"] >= cutoff]
    first_ts = bars[0]["ts"]
    with (DATA / "lnmarkets_inverse_perp_funding_365d.csv").open(encoding="utf-8-sig", newline="") as f:
        funding_rows = list(csv.DictReader(f))
    funding = {
        epoch(x["time"]): {
            "rate": float(x["fundingRate"]),
            "price": float(x["fixingPrice"]),
            "time": x["time"],
        } for x in funding_rows if epoch(x["time"]) >= first_ts
    }
    if len(bars) < 1000 or len(funding) < 100:
        raise RuntimeError("Historical data files appear incomplete")
    return bars, funding


def ema_first_value(values, period):
    out = [None] * len(values)
    if not values:
        return out
    alpha = 2.0 / (period + 1)
    out[0] = float(values[0])
    for i in range(1, len(values)):
        out[i] = alpha * float(values[i]) + (1 - alpha) * out[i - 1]
    return out


def make_short_signals(bars):
    closes = [b["close"] for b in bars]
    e21 = ema_first_value(closes, 21)
    signal = [False] * len(bars)
    for i in range(12, len(bars)):
        prior_low = min(b["low"] for b in bars[i - 12:i])
        signal[i] = closes[i] < prior_low and closes[i] < e21[i]
    return signal


def usd_to_sats(usd, price):
    return D(usd) / D(price) * SAT


def stats(trades, equity_curve, start_usd, end_usd, hold_btc_end_usd):
    wins = [t for t in trades if D(t["net_sats"]) > 0]
    losses = [t for t in trades if D(t["net_sats"]) < 0]
    gross_profit = sum(D(t["net_sats"]) for t in wins)
    gross_loss = -sum(D(t["net_sats"]) for t in losses)
    peak = -math.inf
    max_dd = 0.0
    for value in equity_curve:
        peak = max(peak, value)
        max_dd = max(max_dd, peak - value)
    return {
        "trades": len(trades),
        "wins": len(wins),
        "losses": len(losses),
        "win_rate_pct": round(100 * len(wins) / len(trades), 2) if trades else 0,
        "net_trade_pnl_usd_at_exit": round(sum(t["net_usd_at_exit"] for t in trades), 4),
        "profit_factor": round(float(gross_profit / gross_loss), 4) if gross_loss else None,
        "liquidations": sum(t["reason"] == "LIQUIDATION" for t in trades),
        "take_profits": sum(t["reason"] == "TAKE_PROFIT" for t in trades),
        "time_exits": sum(t["reason"] == "TIME_EXIT" for t in trades),
        "funding_net_usd_at_exit": round(sum(t["funding_usd_at_exit"] for t in trades), 4),
        "margin_added_usd": round(sum(t["added_margin_usd"] for t in trades), 4),
        "peak_margin_usd": round(max([t["peak_margin_usd"] for t in trades], default=10), 4),
        "avg_hold_hours": round(statistics.mean([t["hold_hours"] for t in trades]), 2) if trades else 0,
        "starting_equity_usd": round(start_usd, 4),
        "ending_equity_usd": round(end_usd, 4),
        "buy_and_hold_btc_end_usd": round(hold_btc_end_usd, 4),
        "alpha_vs_btc_hold_usd": round(end_usd - hold_btc_end_usd, 4),
        "max_drawdown_usd": round(max_dd, 4),
    }


def run_segment(bars, funding, signals, start, end):
    first_price = bars[start]["close"]
    start_balance_sats = usd_to_sats(BANKROLL_USD, first_price)
    balance_sats = start_balance_sats
    position = None
    trades = []
    equity_curve = []
    max_hold_bars = MAX_HOLD_HOURS * 12

    for i in range(start + 1, end):
        bar = bars[i]
        ts = bar["ts"]

        # 1) Apply funding only to positions that existed before settlement time.
        if position and ts in funding and position["entry_ts"] < ts:
            f = funding[ts]
            cashflow = funding_cashflow_sats(
                QUANTITY_USD, f["price"], f["rate"], "short"
            )
            position["margin_sats"] += cashflow
            position["funding_cashflow_sats"] += cashflow
            funding_pnl = inverse_pnl_sats(QUANTITY_USD, position["entry"], f["price"], "short")
            funding_liq = float(liquidation_price(QUANTITY_USD, position["entry"], position["margin_sats"], "short", FEE_RATE)) if position["margin_sats"] > 0 else 0.0
            funding_reserve = trading_fee_sats(QUANTITY_USD, max(1.0, funding_liq), FEE_RATE) if funding_liq > 0 else D(0)
            if position["margin_sats"] <= 0 or position["margin_sats"] + funding_pnl <= funding_reserve:
                exit_price = f["price"]
                reason = "LIQUIDATION"
                closed = close_position(position, exit_price, ts, reason)
                balance_sats += D(closed["returned_margin_sats"])
                trades.append(closed)
                position = None

        # 2) Open at the next bar's open from the previous completed bar signal.
        if position is None and signals[i - 1]:
            entry = bar["open"] * (1 - ENTRY_SLIPPAGE)
            initial_margin = margin_sats(QUANTITY_USD, entry, LEVERAGE)
            open_fee = trading_fee_sats(QUANTITY_USD, entry, FEE_RATE)
            required = initial_margin + open_fee
            if balance_sats >= required:
                balance_sats -= required
                position = {
                    "entry": entry, "entry_i": i, "entry_ts": ts,
                    "margin_sats": initial_margin,
                    "initial_margin_sats": initial_margin,
                    "open_fee_sats": open_fee,
                    "funding_cashflow_sats": D(0),
                    "added_margin_sats": D(0),
                    "added_margin_usd": 0.0,
                    "peak_margin_sats": initial_margin,
                }

        # 3) Manage current position using conservative liquidation-first OHLC.
        if position:
            entry = position["entry"]
            liq = float(liquidation_price(
                QUANTITY_USD, entry, position["margin_sats"], "short", FEE_RATE
            ))
            target = entry * (1 - TP_PCT / 100)
            age = i - position["entry_i"]
            liquidation_hit = bar["high"] >= liq
            tp_hit = bar["low"] <= target
            if liquidation_hit:
                closed = close_position(position, liq, ts, "LIQUIDATION")
                balance_sats += D(closed["returned_margin_sats"])
                trades.append(closed)
                position = None
            elif tp_hit:
                closed = close_position(position, target, ts, "TAKE_PROFIT")
                balance_sats += D(closed["returned_margin_sats"])
                trades.append(closed)
                position = None
            elif age >= max_hold_bars:
                exit_price = bar["close"] * (1 + ENTRY_SLIPPAGE)
                closed = close_position(position, exit_price, ts, "TIME_EXIT")
                balance_sats += D(closed["returned_margin_sats"])
                trades.append(closed)
                position = None
            else:
                unrealized = inverse_pnl_sats(
                    QUANTITY_USD, entry, bar["close"], "short"
                )
                trigger = position["margin_sats"] * D(TOPUP_TRIGGER)
                if -unrealized >= trigger and position["added_margin_usd"] < TOPUP_CAP_USD:
                    add_usd = min(TOPUP_CHUNK_USD, TOPUP_CAP_USD - position["added_margin_usd"])
                    add_sats = usd_to_sats(add_usd, bar["close"])
                    if balance_sats >= add_sats:
                        balance_sats -= add_sats
                        position["margin_sats"] += add_sats
                        position["added_margin_sats"] += add_sats
                        position["added_margin_usd"] += add_usd
                        position["peak_margin_sats"] = max(
                            position["peak_margin_sats"], position["margin_sats"]
                        )

        # 4) Mark-to-market equity in sats, converted at the current OHLC close.
        if position:
            unrealized = inverse_pnl_sats(
                QUANTITY_USD, position["entry"], bar["close"], "short"
            )
            close_fee_reserve = trading_fee_sats(
                QUANTITY_USD, max(1.0, bar["close"]), FEE_RATE
            )
            equity_sats = balance_sats + position["margin_sats"] + unrealized - close_fee_reserve
        else:
            equity_sats = balance_sats
        equity_curve.append(float(sats_to_usd(equity_sats, bar["close"])))

    # Close an open position at the end of the segment.
    last = bars[end - 1]
    if position:
        exit_price = last["close"] * (1 + ENTRY_SLIPPAGE)
        closed = close_position(position, exit_price, last["ts"], "END_OF_SEGMENT")
        balance_sats += D(closed["returned_margin_sats"])
        trades.append(closed)

    end_price = last["close"]
    end_equity = float(sats_to_usd(balance_sats, end_price))
    hold_btc_end = float(sats_to_usd(start_balance_sats, end_price))
    result = stats(trades, equity_curve, BANKROLL_USD, end_equity, hold_btc_end)
    trade_net_sats = sum((D(t["net_sats"]) for t in trades), D(0))
    result["net_trade_pnl_sats"] = round(float(trade_net_sats), 6)
    result["net_trade_pnl_usd_at_final_mark"] = round(float(sats_to_usd(trade_net_sats, end_price)), 4)
    result["accounting_reconciliation_delta_sats"] = round(float(balance_sats - start_balance_sats - trade_net_sats), 6)
    return result, trades


def close_position(position, exit_price, exit_ts, reason):
    pnl = inverse_pnl_sats(QUANTITY_USD, position["entry"], exit_price, "short")
    close_fee = trading_fee_sats(QUANTITY_USD, exit_price, FEE_RATE)
    # Funding is already reflected in position margin; it is not added twice.
    returned = position["margin_sats"] + pnl - close_fee
    if returned < 0:
        returned = D(0)
    net_sats = pnl + position["funding_cashflow_sats"] - position["open_fee_sats"] - close_fee
    net_usd = float(sats_to_usd(net_sats, exit_price))
    funding_usd = float(sats_to_usd(position["funding_cashflow_sats"], exit_price))
    return {
        "entry_time": datetime.fromtimestamp(position["entry_ts"], timezone.utc).isoformat(),
        "exit_time": datetime.fromtimestamp(exit_ts, timezone.utc).isoformat(),
        "entry_price": position["entry"],
        "exit_price": exit_price,
        "reason": reason,
        "hold_hours": (exit_ts - position["entry_ts"]) / 3600,
        "net_sats": float(net_sats),
        "net_usd_at_exit": net_usd,
        "funding_usd_at_exit": funding_usd,
        "added_margin_usd": position["added_margin_usd"],
        "peak_margin_usd": float(sats_to_usd(position["peak_margin_sats"], position["entry"])),
        "returned_margin_sats": float(returned),
    }


def main():
    bars, funding = load_data()
    signals = make_short_signals(bars)
    split = int(len(bars) * 0.60)
    validation, vtrades = run_segment(bars, funding, signals, 0, split)
    holdout, htrades = run_segment(bars, funding, signals, split, len(bars))
    report = {
        "strategy": "Active bot Breakout SHORT: completed 5m close below previous 12-bar low and EMA21",
        "data_start": bars[0]["time"], "data_end": bars[-1]["time"],
        "candles_5m": len(bars), "funding_settlements": len(funding),
        "split": "chronological 60% validation / 40% holdout",
        "contract": "inverse_perp / btc_usd",
        "quantity_usd": QUANTITY_USD, "leverage": LEVERAGE,
        "initial_margin_usd": BANKROLL_USD * 0.10,
        "take_profit_pct": TP_PCT,
        "fee_each_side_pct": FEE_RATE * 100,
        "entry_slippage_pct_per_side": ENTRY_SLIPPAGE * 100,
        "funding_included": True,
        "margin_rule": "Add $5 when unrealized loss reaches 50% of current position margin; max $20 total added per trade; funded from available wallet sats.",
        "liquidation_model": "Inverse contract liquidation equation including estimated closing-fee reserve; 5m OHLC proxy; liquidation assumed before TP if both touched.",
        "accounting": "Wallet and position margin tracked in sats; PnL, funding and fees in sats; USD equity marked at candle close. Entry/timeout slippage applied; TP/liquidation filled at trigger level.",
        "limitations": [
            "Historical 5m OHLC does not contain historical mark-price series or order-book depth. Candle close/high/low are proxies.",
            "Funding settlements use official historical fixingPrice/rate records; position funding is applied only if open before settlement timestamp.",
            "Closing fee reserve uses the configured 0.1% tier; actual fee tier may differ.",
            "No order execution or live credentials; paper/research only."
        ],
        "validation": validation, "holdout": holdout,
    }
    out = REPORTS / "inverse_breakout_short_backtest.json"
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    with (REPORTS / "inverse_breakout_short_trades.csv").open("w", newline="", encoding="utf-8") as f:
        fields = list((vtrades + htrades)[0]) if vtrades + htrades else []
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(vtrades + htrades)
    print(json.dumps(report, indent=2), flush=True)


if __name__ == "__main__":
    main()