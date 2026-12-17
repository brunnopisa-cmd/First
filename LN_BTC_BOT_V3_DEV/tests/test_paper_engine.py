from datetime import datetime, timezone, timedelta
from pathlib import Path
from types import SimpleNamespace
from paper_engine import PaperEngine


def candle(t, op, hi, lo, close):
    return SimpleNamespace(time=t, open=op, high=hi, low=lo, close=close, volume=1)


def signal_history():
    start = datetime(2026, 12, 10, 10, 0, tzinfo=timezone.utc)
    bars = []
    for i in range(29):
        bars.append(candle(start + timedelta(minutes=5*i), 110, 111, 100, 110))
    bars.append(candle(start + timedelta(minutes=145), 110, 110, 90, 95))
    return bars


def test_paper_engine_opens_short_from_completed_signal():
    engine = PaperEngine(leverage=5)
    now = datetime(2026, 12, 10, 13, 0, tzinfo=timezone.utc)
    current = candle(now, 95000, 95100, 94900, 95000)
    engine.process_update(signal_history(), current, 95000, now=now)
    snap = engine.snapshot(95000)
    assert snap["position"]["side"] == "SHORT"
    assert snap["position"]["entry_price"] < 95000


def test_paper_engine_closes_at_take_profit():
    journal = Path(__file__).resolve().parents[1] / "reports" / "_test_take_profit.csv"
    if journal.exists():
        journal.unlink()
    engine = PaperEngine(leverage=5)
    engine.journal_path = journal
    now = datetime(2026, 12, 10, 13, 0, tzinfo=timezone.utc)
    current = candle(now, 95000, 95100, 94900, 95000)
    engine.process_update(signal_history(), current, 95000, now=now)
    target = engine.snapshot(95000)["position"]["take_profit"]
    next_bar = candle(now + timedelta(minutes=5), 95000, 95010, target-1, target)
    engine.process_update(signal_history(), next_bar, target, now=now+timedelta(minutes=5))
    snap = engine.snapshot(target)
    assert snap["position"] is None
    assert engine.trades[-1]["reason"] == "TAKE_PROFIT"
    assert engine.trades[-1]["net_sats"] > 0
    journal.unlink()


def test_margin_topup_is_limited_to_once_per_bar():
    engine = PaperEngine(leverage=5)
    now = datetime(2026, 12, 10, 13, 0, tzinfo=timezone.utc)
    current = candle(now, 95000, 95100, 94900, 95000)
    engine.process_update(signal_history(), current, 95000, now=now)
    adverse = 106000
    next_bar = candle(now + timedelta(minutes=5), adverse, adverse, adverse-100, adverse)
    engine.process_update(signal_history(), next_bar, adverse, now=now+timedelta(minutes=5))
    added = engine.position["added_margin_usd"]
    engine.process_update(signal_history(), next_bar, adverse, now=now+timedelta(minutes=5, seconds=10))
    assert engine.position["added_margin_usd"] == added
    assert added > 0


def test_funding_credits_open_short_once():
    engine = PaperEngine(leverage=5)
    now = datetime(2026, 12, 10, 13, 0, tzinfo=timezone.utc)
    funding_time = now + timedelta(minutes=10)
    current = candle(now, 95000, 95100, 94900, 95000)
    engine.process_update(signal_history(), current, 95000,
                          funding_rate=0.0001, funding_time=funding_time, now=now)
    assert engine.position is not None
    next_bar = candle(now + timedelta(minutes=15), 95000, 95100, 94900, 95000)
    after_settlement = funding_time + timedelta(minutes=5)
    engine.process_update(signal_history(), next_bar, 95000,
                          funding_rate=0.0001, funding_time=funding_time, now=after_settlement)
    flow = engine.position["funding_cashflow_sats"]
    assert flow > 0
    engine.process_update(signal_history(), next_bar, 95000,
                          funding_rate=0.0001, funding_time=funding_time,
                          now=after_settlement + timedelta(seconds=5))
    assert engine.position["funding_cashflow_sats"] == flow


def test_funding_is_not_charged_retroactively_to_new_position():
    engine = PaperEngine(leverage=5)
    now = datetime(2026, 12, 10, 13, 20, tzinfo=timezone.utc)
    funding_time = now - timedelta(minutes=5)
    current = candle(now, 95000, 95100, 94900, 95000)
    engine.process_update(signal_history(), current, 95000,
                          funding_rate=0.0001, funding_time=funding_time, now=now)
    assert engine.position is not None
    assert engine.position["funding_cashflow_sats"] == 0


def test_settings_allow_leverage_1_to_50_and_reject_out_of_range():
    engine = PaperEngine()
    engine.configure({"leverage": 50, "quantity_usd": 250, "take_profit_pct": 2.0, "stop_loss_pct": 3.0})
    config = engine.config_snapshot()
    assert config["leverage"] == 50
    assert config["quantity_usd"] == 250
    assert config["take_profit_pct"] == 2.0
    assert config["stop_loss_pct"] == 3.0
    try:
        engine.configure({"leverage": 51})
    except ValueError:
        pass
    else:
        assert False, "leverage above 50 must be rejected"


def test_settings_cannot_change_during_open_paper_position():
    engine = PaperEngine()
    now = datetime(2026, 12, 10, 13, 0, tzinfo=timezone.utc)
    engine.process_update(signal_history(), candle(now, 95000, 95100, 94900, 95000), 95000, now=now)
    try:
        engine.configure({"leverage": 10})
    except RuntimeError:
        pass
    else:
        assert False, "risk settings must be locked while a position is open"


def test_pause_blocks_new_paper_entries():
    engine = PaperEngine()
    engine.paused = True
    now = datetime(2026, 12, 10, 13, 0, tzinfo=timezone.utc)
    engine.process_update(signal_history(), candle(now, 95000, 95100, 94900, 95000), 95000, now=now)
    assert engine.position is None


def test_stop_loss_closes_short():
    journal = Path(__file__).resolve().parents[1] / "reports" / "_test_stop_loss.csv"
    if journal.exists():
        journal.unlink()
    engine = PaperEngine(stop_loss_pct=2.0)
    engine.journal_path = journal
    now = datetime(2026, 12, 10, 13, 0, tzinfo=timezone.utc)
    engine.process_update(signal_history(), candle(now, 95000, 95100, 94900, 95000), 95000, now=now)
    next_bar = candle(now + timedelta(minutes=5), 97000, 97000, 96900, 97000)
    engine.process_update(signal_history(), next_bar, 97000, now=now+timedelta(minutes=5))
    assert engine.position is None
    assert engine.trades[-1]["reason"] == "STOP_LOSS"
    journal.unlink()


def test_restart_resets_paper_balance_and_position():
    engine = PaperEngine()
    now = datetime(2026, 12, 10, 13, 0, tzinfo=timezone.utc)
    engine.process_update(signal_history(), candle(now, 95000, 95100, 94900, 95000), 95000, now=now)
    engine.restart(mark_price=95000)
    assert engine.position is None
    assert engine.trades == []
    assert engine.snapshot(95000)["equity_usd"] == 100.0


def test_paper_trade_is_written_to_append_only_csv():
    journal = Path(__file__).resolve().parents[1] / "reports" / "_test_paper_journal.csv"
    if journal.exists():
        journal.unlink()
    engine = PaperEngine(leverage=5)
    engine.journal_path = journal
    now = datetime(2026, 12, 10, 13, 0, tzinfo=timezone.utc)
    current = candle(now, 95000, 95100, 94900, 95000)
    engine.process_update(signal_history(), current, 95000, now=now)
    target = engine.snapshot(95000)["position"]["take_profit"]
    next_bar = candle(now + timedelta(minutes=5), 95000, 95010, target-1, target)
    engine.process_update(signal_history(), next_bar, target, now=now+timedelta(minutes=5))
    text = journal.read_text(encoding="utf-8")
    assert "TAKE_PROFIT" in text
    assert "net_sats" in text
    journal.unlink()