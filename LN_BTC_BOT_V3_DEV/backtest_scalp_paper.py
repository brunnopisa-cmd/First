"""Chronological PAPER backtest for the 1m inverse BTC/USD scalp.

Signals use only candles available through the current completed bar. Entries
are filled at the next candle open. Optional Q-Learning runs online in
walk-forward order and gates PAPER entries; it never sends exchange orders.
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
from q_learning_shadow import ShadowQLearner
from scalping_engine import atr, evaluate_scalp


def load_bars(path: Path):
    bars = []
    with path.open("r", newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            bars.append(SimpleNamespace(
                time=datetime.fromisoformat(row["time"].replace("Z", "+00:00")),
                open=float(row["open"]), high=float(row["high"]),
                low=float(row["low"]), close=float(row["close"]),
                volume=float(row.get("volume") or 0),
            ))
    if len(bars) < 300:
        raise ValueError("Need at least 300 completed 1m candles")
    for previous, current in zip(bars, bars[1:]):
        if current.time <= previous.time:
            raise ValueError("Candles must be strictly chronological and unique")
    return bars


def run_backtest(
    bars, config: ScalpPaperConfig, use_q_learning: bool = False,
    q_horizon: int = 5, q_min_samples: int = 20, q_min_value_bps: float = 0.0,
) -> dict:
    engine = InverseScalpPaper(config)
    learner = None
    if use_q_learning:
        learner = ShadowQLearner(
            Path(".q_learning_backtest_state.json"),
            horizon=q_horizon, fee_slippage_bps=30, seed=7,
        )
        learner._defer_save = True

    signal_counts = Counter()
    event_counts = Counter()
    q_allowed = 0
    q_blocked = 0
    q_strategies = Counter()
    for index, bar in enumerate(bars):
        history = bars[max(0, index - 500): index + 1]
        base_signal = evaluate_scalp(history)
        signal_counts[str(base_signal.get("signal", "WAIT"))] += 1

        if learner is None:
            paper_signal = base_signal
        else:
            if index and (bar.time - bars[index - 1].time).total_seconds() > 90:
                learner.data["pending"] = []
            learner.observe(history)
            decision = learner.authorize_entry(
                history, base_signal, min_samples=q_min_samples,
                min_q_value=q_min_value_bps,
            )
            if decision.get("allowed"):
                q_allowed += 1
                action = decision.get("selected_strategy", "unknown")
                q_strategies[action] += 1
                volatility = atr(history, 14)
                stop_distance = 1.2 * float(volatility) if volatility else 0.0
                paper_signal = {
                    "signal": decision["decision"],
                    "stop_distance": stop_distance,
                    "take_profit_distance": 1.8 * stop_distance,
                    "strategy": action,
                } if stop_distance > 0 else {"signal": "WAIT"}
            else:
                q_blocked += 1
                paper_signal = {"signal": "WAIT", "reason": decision.get("reason")}

        result = engine.on_completed_bar(bar, paper_signal, allow_entry=True)
        if result:
            event_counts[result["event"]] += 1

    trades = engine.trades
    report = {
        "mode": "PAPER_BACKTEST",
        "live_orders_enabled": False,
        "q_learning_gate": use_q_learning,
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
    if learner is not None:
        report["q_learning"] = {
            "horizon_bars": q_horizon,
            "min_samples": q_min_samples,
            "min_q_value_bps": q_min_value_bps,
            "allowed_bars": q_allowed,
            "blocked_bars": q_blocked,
            "selected_strategies": dict(q_strategies),
            "status": learner.status("WALK_FORWARD"),
        }
    return report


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
    parser.add_argument("--q-learning", action="store_true")
    parser.add_argument("--q-horizon", type=int, default=5)
    parser.add_argument("--q-min-samples", type=int, default=20)
    parser.add_argument("--q-min-value-bps", type=float, default=0.0)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    config = ScalpPaperConfig(
        starting_balance_sats=args.balance_sats, leverage=args.leverage,
        fee_rate=args.fee_rate, slippage_rate=args.slippage_rate,
        max_risk_per_trade=args.risk, max_drawdown=args.drawdown,
        max_margin_fraction=args.margin_fraction, max_hold_bars=args.max_hold_bars,
    )
    report = run_backtest(
        load_bars(args.csv), config, use_q_learning=args.q_learning,
        q_horizon=args.q_horizon, q_min_samples=args.q_min_samples,
        q_min_value_bps=args.q_min_value_bps,
    )
    rendered = json.dumps(report, indent=2, ensure_ascii=False)
    print(rendered)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
