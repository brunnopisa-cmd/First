"""Strict ingestion and validation for Profit-exported WIN OHLCV candles."""
from __future__ import annotations
import csv
import math
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Sequence
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

@dataclass(frozen=True)
class CandleBar:
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float | None = None
    symbol: str | None = None

def _normalise_header(value: str) -> str:
    return "".join(ch for ch in value.strip().lower() if ch.isalnum())

_HEADER_ALIASES = {
    "timestamp": {"timestamp", "datetime", "date", "time", "datahora", "data"},
    "open": {"open", "abertura"}, "high": {"high", "max", "maxima"},
    "low": {"low", "min", "minima"}, "close": {"close", "fechamento", "ultimo", "last"},
    "volume": {"volume", "vol"}, "symbol": {"symbol", "ticker", "ativo", "contrato"},
}

def _parse_timestamp(raw: str, zone: ZoneInfo) -> datetime:
    value = raw.strip()
    if not value: raise ValueError("empty timestamp")
    parsed = None
    try: parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        for fmt in ("%Y-%m-%d %H:%M:%S", "%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M"):
            try:
                parsed = datetime.strptime(value, fmt); break
            except ValueError: pass
    if parsed is None: raise ValueError(f"invalid timestamp: {raw!r}")
    if parsed.tzinfo is None: parsed = parsed.replace(tzinfo=zone)
    return parsed

def validate_bars(bars: Sequence[CandleBar]) -> None:
    if not bars: raise ValueError("CSV is empty: no candle rows found")
    previous = None
    symbols: set[str] = set()
    for index, bar in enumerate(bars, start=1):
        if bar.timestamp.tzinfo is None or bar.timestamp.utcoffset() is None:
            raise ValueError(f"row {index}: timestamp must include timezone")
        if previous is not None and bar.timestamp <= previous:
            raise ValueError("timestamps must be strictly increasing; duplicate or out-of-order row")
        previous = bar.timestamp
        values = (bar.open, bar.high, bar.low, bar.close)
        if not all(math.isfinite(v) for v in values):
            raise ValueError(f"row {index}: OHLC values must be finite numbers")
        if bar.high < max(bar.open, bar.close, bar.low) or bar.low > min(bar.open, bar.close, bar.high):
            raise ValueError(f"row {index}: invalid OHLC envelope")
        if bar.volume is not None and (not math.isfinite(bar.volume) or bar.volume < 0):
            raise ValueError(f"row {index}: volume must be a finite non-negative number")
        if bar.symbol: symbols.add(bar.symbol.strip().upper())
    if len(symbols) > 1: raise ValueError(f"Mixed symbols in one file: {', '.join(sorted(symbols))}")

def load_candles(path: str, *, timezone: str, expected_symbol: str | None = None) -> list[CandleBar]:
    try: zone = ZoneInfo(timezone)
    except ZoneInfoNotFoundError as exc: raise ValueError(f"unknown timezone: {timezone}") from exc
    file_path = Path(path)
    if not file_path.exists() or not file_path.is_file(): raise ValueError(f"CSV file not found: {path}")
    try: handle = file_path.open("r", encoding="utf-8-sig", newline="")
    except OSError as exc: raise ValueError(f"cannot read CSV: {exc}") from exc
    with handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames: raise ValueError("CSV is empty or has no header")
        mapped = {}
        for original in reader.fieldnames:
            normal = _normalise_header(original)
            for canonical, aliases in _HEADER_ALIASES.items():
                if normal in aliases:
                    if canonical in mapped: raise ValueError(f"duplicate columns for {canonical}")
                    mapped[canonical] = original
        required = {"timestamp", "open", "high", "low", "close"}
        missing = required - mapped.keys()
        if missing: raise ValueError(f"missing required columns: {', '.join(sorted(missing))}")
        bars = []
        for line_number, row in enumerate(reader, start=2):
            try:
                if None in row: raise ValueError("row has more fields than header")
                timestamp = _parse_timestamp(row[mapped["timestamp"]], zone)
                numbers = {key: float(row[mapped[key]].strip().replace(",", ".")) for key in ("open", "high", "low", "close")}
                volume = None
                if "volume" in mapped and row[mapped["volume"]].strip(): volume = float(row[mapped["volume"]].strip().replace(",", "."))
                symbol = row[mapped["symbol"]].strip() if "symbol" in mapped and row[mapped["symbol"]] else None
                bars.append(CandleBar(timestamp=timestamp, **numbers, volume=volume, symbol=symbol))
            except (ValueError, TypeError) as exc: raise ValueError(f"row {line_number}: {exc}") from exc
    validate_bars(bars)
    if expected_symbol:
        actual = {bar.symbol.strip().upper() for bar in bars if bar.symbol}
        if actual and actual != {expected_symbol.strip().upper()}:
            raise ValueError(f"symbol mismatch: expected {expected_symbol}, found {', '.join(sorted(actual))}")
    return bars
