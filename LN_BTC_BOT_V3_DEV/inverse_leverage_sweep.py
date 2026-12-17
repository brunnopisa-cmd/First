"""Compare leverage settings with the same active Breakout SHORT signal and risk rules."""
import json, csv
from pathlib import Path
import inverse_backtest as bt

bars, funding = bt.load_data()
signals = bt.make_short_signals(bars)
split = int(len(bars) * 0.60)
results = []
for lev in (2.0, 5.0, 10.0, 15.0, 20.0, 30.0, 50.0):
    bt.LEVERAGE = lev
    initial_margin_usd = bt.QUANTITY_USD / lev
    bt.TOPUP_CHUNK_USD = initial_margin_usd * 0.50
    bt.TOPUP_CAP_USD = initial_margin_usd * 2.0
    validation, _ = bt.run_segment(bars, funding, signals, 0, split)
    holdout, trades = bt.run_segment(bars, funding, signals, split, len(bars))
    results.append({
        "leverage": lev,
        "initial_margin_usd": initial_margin_usd,
        "topup_chunk_usd": bt.TOPUP_CHUNK_USD,
        "topup_cap_usd": bt.TOPUP_CAP_USD,
        "validation": validation,
        "holdout": holdout,
    })

report = {
    "strategy": "Active bot Breakout SHORT, 5m completed close below prior 12-bar low and EMA21",
    "data_start": bars[0]["time"], "data_end": bars[-1]["time"],
    "candles_5m": len(bars), "funding_settlements": len(funding),
    "split": "chronological 60% validation / 40% holdout",
    "quantity_usd": bt.QUANTITY_USD, "take_profit_pct": bt.TP_PCT,
    "fee_each_side_pct": bt.FEE_RATE * 100,
    "entry_slippage_pct_per_side": bt.ENTRY_SLIPPAGE * 100,
    "funding_included": True,
    "risk_rules": "Initial margin = notional/leverage; add 50% initial margin when loss reaches 50% of current margin; max cumulative additions = 200% of initial margin.",
    "execution": "No same-candle re-entry after an intrabar exit; entry only at next eligible bar open. Liquidation-first if TP and liquidation both touched.",
    "limitations": [
        "5m OHLC is a proxy for mark price; no historical order-book depth or exact Mark Price candles.",
        "Funding settlement records are applied at their fixing prices.",
        "Exchange risk engine and actual fee tier may differ from the theoretical model.",
        "No real orders or credentials."
    ],
    "results": results,
}
out = Path(__file__).resolve().parent / "reports"
(out / "inverse_leverage_sweep.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
with (out / "inverse_leverage_sweep.csv").open("w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["leverage", "initial_margin_usd", "holdout_trades", "holdout_net_pnl_usd_at_exit", "holdout_net_pnl_usd_at_final_mark", "holdout_pf_sats", "holdout_win_pct", "holdout_liquidations", "holdout_funding_usd", "holdout_added_margin_usd", "holdout_ending_equity_usd", "holdout_alpha_vs_btc_usd", "holdout_max_dd_usd", "reconciliation_delta_sats"])
    for r in results:
        h = r["holdout"]
        w.writerow([r["leverage"], r["initial_margin_usd"], h["trades"], h["net_trade_pnl_usd_at_exit"], h["net_trade_pnl_usd_at_final_mark"], h["profit_factor"], h["win_rate_pct"], h["liquidations"], h["funding_net_usd_at_exit"], h["margin_added_usd"], h["ending_equity_usd"], h["alpha_vs_btc_hold_usd"], h["max_drawdown_usd"], h["accounting_reconciliation_delta_sats"]])
print(json.dumps(report, indent=2), flush=True)