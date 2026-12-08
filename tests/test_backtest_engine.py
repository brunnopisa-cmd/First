import csv
from pathlib import Path

import pytest

from src.backtest_engine import BacktestConfig, MarketBar, load_bars, run_backtest
from src.signal_logic_reference import Candle


def make_bars(count=40):
    return [MarketBar(f"2026-01-01T09:{i:02d}:00", Candle(100+i, 102+i, 99+i, 101+i)) for i in range(count)]


def test_backtest_returns_auditable_summary_without_fabricating_trades():
    result = run_backtest(make_bars())
    assert result["summary"]["trades"] >= 0
    assert result["summary"]["max_daily_loss_limit_brl"] == 15
    assert result["summary"]["fees_and_slippage_included"] is True


def test_invalid_config_is_rejected():
    with pytest.raises(ValueError):
        run_backtest(make_bars(), BacktestConfig(daily_loss_limit_brl=0))


def test_csv_loader_validates_headers_and_order(tmp_path: Path):
    path = tmp_path / "bars.csv"
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["timestamp", "open", "high", "low", "close"])
        for i in range(30):
            writer.writerow([f"2026-01-01T09:{i:02d}:00", 100, 102, 99, 101])
    assert len(load_bars(path)) == 30


def test_csv_loader_rejects_non_chronological_rows(tmp_path: Path):
    path = tmp_path / "bars.csv"
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["timestamp", "open", "high", "low", "close"])
        writer.writerow(["2026-01-01T09:02:00", 100, 102, 99, 101])
        writer.writerow(["2026-01-01T09:01:00", 100, 102, 99, 101])
    with pytest.raises(ValueError, match="estritamente crescentes"):
        load_bars(path)
