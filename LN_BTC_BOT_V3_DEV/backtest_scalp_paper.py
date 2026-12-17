"""Chronological, PAPER-only backtest for the 1m inverse BTC/USD scalp candidate.

Signals use only candles through the current completed bar. Entries are filled
at the next candle open by InverseScalpPaper. This script never sends orders.
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

from inverse_scalp_paper import InverseScalpPaper, ScalpPaperConfig
from scalping_engine import evaluate_scalp


def load_bars(path: Path):
    bars = []
    with path.open("r", newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            bars.append(SimpleNamespace(
                time=datetime.fromisoformat(row["time"].replace("Z", "+00:00")),
                open=float(row["open"]),
                high=float(row["high"]),
                low=float(row["low"]),
                close=float(row["close"]),
                volume=float(row.get("volume") or 0),
            ))
    if len(bars) < 300:
        raise ValueError("Need at least 300 completed 1m candles")
    for previous, current in zip(bars, bars[1:]):
        if current.time <= previous.time:
            raise ValueError("Candles must be strictly chronological and unique")
    return bars


def run_backtest(bars, config: ScalpPaperConfig) -> dict:
    engine = InverseScalpPaper(config)
    signal_counts = Counter()
    event_counts = Counter()
    for index, bar in enumerate(bars):
        # Rolling history is strictly prior/current; no future candle is visible.
        history = bars[max(0, index - 500): index + 1]
        signal = evaluate_scalp(history)
        signal_counts[str(signal.get("signal", "WAIT"))] += 1
        result = engine.on_completed_bar(bar, signal, allow_entry=True)
        if result:
            event_counts[result["event"]] += 1

    trades = engine.trades
    return {
        "mode": "PAPER_BACKTEST",
        "live_orders_enabled": False,
        "bars": len(bars),
        "first_bar": bars[0].time.isoformat(),
        "last_bar": bars[-1].time.isoformat(),
        "signals": dict(signal_counts),
        "events": dict(event_counts),
        "metrics": engine.metrics(),
        "by_side": {
            side: {
                "trades": sum(t.side == side for t in trades),
                "net_pnl_sats": round(sum(t.net_pnl_sats for t in trades if t.side == side), 4),
            }
            for side in ("LONG", "SHORT")
        },
        "exit_reasons": {
            reason: sum(t.reason == reason for t in trades)
            for reason in sorted({t.reason for t in trades})
        },
        "open_position_at_end": engine.position is not None,
        "pending_signal_at_end": engine.pending_signal is not None,
        "evaluation_ready": len(trades) >= 100,
        "warning": "Research result only; no profitability or future performance is implied.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, default=Path("data/historical_1m_candles.csv"))
    parser.add_argument("--balance-sats", type=float, default=5000)
    parser.add_argument("--leverage", type=float, default=10)
    parser.add_argument("--risk", type=float, default=0.05)
    parser.add_argument("--drawdown", type=float, default=0.20)
    parser.add_argument("--margin-fraction", type=float, default=0.70)
    parser.add_argument("--fee-rate", type=float, default=0.001)
    parser.add_argument("--slippage-rate", type=float, default=0.0005)
    parser.add_argument("--max-hold-bars", type=int, default=5)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    config = ScalpPaperConfig(
        starting_balance_sats=args.balance_sats,
        leverage=args.leverage,
        fee_rate=args.fee_rate,
        slippage_rate=args.slippage_rate,
        max_risk_per_trade=args.risk,
        max_drawdown=args.drawdown,
        max_margin_fraction=args.margin_fraction,
        max_hold_bars=args.max_hold_bars,
    )
    report = run_backtest(load_bars(args.csv), config)
    rendered = json.dumps(report, indent=2, ensure_ascii=False)
    print(rendered)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
