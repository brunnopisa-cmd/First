# WIN 1m SMC Strategy Lab Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a reproducible Python research lab that compares the existing EMA/RSI breakout baseline, a deterministic SMC model, and a Dow+SMC hybrid on identical WIN 1-minute data without look-ahead bias.

**Architecture:** Keep the current signal reference intact as model A. Add a CSV ingestion/validation layer, causal multi-timeframe feature calculations, deterministic strategy signal generators, a conservative event-driven simulator, and machine-readable plus human-readable reports. No NTSL production changes until historical testing identifies a robust candidate and the user approves promotion.

**Tech Stack:** Python 3 standard library first; pytest for tests; CSV input exported by Profit Pro. No paid feed, DLL, cloud service, or new runtime dependency.

**Spec:** `docs/DESIGN-LABORATORIO-SMC-WIN-1M.md`

## Global Constraints

- WIN 1-minute is the execution timeframe; 5- and 15-minute bars provide context only when fully closed.
- Compare A (existing EMA/RSI/breakout), B (SMC), and C (Dow + SMC + context filters) on identical data, costs, session rules, and fill assumptions.
- No look-ahead: pivots, sweeps, BOS/CHoCH, displacement, and FVG are usable only after their confirmation time.
- Simulated fills must be possible after signal confirmation; never fill retroactively inside a completed candle.
- OHLC ambiguity when stop and target are touched in one candle resolves conservatively against the strategy.
- Include configurable fees and slippage; publish gross and net results.
- Daily reference loss budget is R$50; size is at most 2 contracts, start at 1; never model the full R$50 as acceptable risk on one trade by default.
- Model risk per trade and daily stop as configurable; proposed initial default risk per trade R$15, hard daily stop R$50, one contract default, maximum two contracts. Mark these as research defaults, not a guarantee or account-enforced limit.
- WIN reference value is R$0.20 per point per contract; tick size and contract metadata must be explicit and re-confirmed before live use.
- No order routing, account automation, paid data services, or claims of profitability.
- Synthetic fixtures may verify mechanics but cannot support claims about strategy performance.

## Review Focus

- Missing, duplicate, out-of-order, or timezone-ambiguous CSV timestamps must fail validation or require explicit resolution.
- Contract rollover and mixed contract symbols must not silently create false continuous price levels.
- Incomplete higher-timeframe candles must never influence a 1-minute decision.
- Gaps, limit-like jumps, and stop/target collisions within one OHLC bar must use conservative execution assumptions.
- A daily loss limit reached after fees/slippage must prevent additional simulated entries for that day, including after a session boundary/timezone conversion.

---

### Task 1: Historical WIN CSV ingestion and validation

**Files:**
- Create: `src/win_lab/__init__.py`
- Create: `src/win_lab/data.py`
- Create: `tests/test_win_lab_data.py`
- Modify: `src/__init__.py` only if package exports are needed

**Interfaces:**
- Produces: `load_candles(path: str, *, timezone: str, expected_symbol: str | None = None) -> list[CandleBar]`
- Produces: immutable `CandleBar(timestamp, open, high, low, close, volume, symbol)`
- Produces: `validate_bars(bars: Sequence[CandleBar]) -> None`, raising `ValueError` with actionable messages.

- [ ] **Step 1: Write failing tests** for valid Profit-style CSV, alternate common header casing, missing columns, malformed numbers, duplicate/out-of-order timestamps, invalid OHLC envelope, mixed symbols, and empty files.
- [ ] **Step 2: Run** `pytest tests/test_win_lab_data.py -q`; expected: failures because the ingestion module does not exist.
- [ ] **Step 3: Implement** strict CSV parsing with explicit timestamp parsing and timezone handling; do not guess unknown formats or silently sort bad data.
- [ ] **Step 4: Run** `pytest tests/test_win_lab_data.py -q`; expected: all ingestion tests pass.
- [ ] **Step 5: Commit** `feat: add validated WIN CSV ingestion`.

### Task 2: Causal market structure and SMC features

**Files:**
- Create: `src/win_lab/structure.py`
- Create: `tests/test_win_lab_structure.py`

**Interfaces:**
- Consumes: `CandleBar` from Task 1.
- Produces: `confirmed_pivots(bars, left, right)`, `classify_dow_structure(pivots)`, `detect_liquidity_sweeps(bars, levels, min_sweep_ticks)`, `detect_structure_breaks(bars, pivots)`, `detect_displacement(bars, lookback, range_multiple)`, `detect_fvgs(bars)`.
- Every event includes both `event_time` and `available_at`; downstream signals may use it only when `available_at <= decision_time`.

- [ ] **Step 1: Write failing tests** for pivot confirmation delay, equal highs/lows tolerance, bullish/bearish sweep requiring close back through level, BOS vs CHoCH classification, displacement threshold, three-candle FVG creation, and prevention of same-bar look-ahead.
- [ ] **Step 2: Run** `pytest tests/test_win_lab_structure.py -q`; expected: failures because feature functions do not exist.
- [ ] **Step 3: Implement** deterministic event records and causal calculations. Pivots must be timestamped at confirmation, not at the historical extreme.
- [ ] **Step 4: Run** `pytest tests/test_win_lab_structure.py -q`; expected: all feature tests pass.
- [ ] **Step 5: Commit** `feat: detect causal SMC market structure`.

### Task 3: Strategy A/B/C signal models and multi-timeframe context

**Files:**
- Create: `src/win_lab/strategies.py`
- Create: `src/win_lab/timeframes.py`
- Create: `tests/test_win_lab_strategies.py`
- Create: `tests/test_win_lab_timeframes.py`

**Interfaces:**
- Consumes: validated bars and causal features from Tasks 1–2.
- Produces: `Signal(strategy, side, decision_time, entry_after, stop_price, target_price, reason_codes)`.
- Produces: `aggregate_closed_bars(bars, minutes)` for 5m/15m context; only completed aggregates are visible.
- Model A wraps or faithfully mirrors the existing reference logic; do not silently change its behavior.
- Model B requires sweep + confirmed structure shift + displacement; FVG retest is a separate entry trigger.
- Model C adds confirmed Dow direction from 5m/15m and explicit session/volatility filters.
- Order Block remains observational only in this version, not a mandatory trigger.

- [ ] **Step 1: Write failing tests** for A parity, B setup sequence, C higher-timeframe alignment, no incomplete 5m/15m leakage, no duplicate signal, no FVG entry before full formation, and no entry when the next executable price invalidates the stop.
- [ ] **Step 2: Run** `pytest tests/test_win_lab_strategies.py tests/test_win_lab_timeframes.py -q`; expected: failures.
- [ ] **Step 3: Implement** the three strategy models and closed-bar aggregation using only events available at decision time.
- [ ] **Step 4: Run** the targeted tests; expected: all pass.
- [ ] **Step 5: Commit** `feat: add comparable WIN strategy models`.

### Task 4: Conservative event-driven backtest and risk sizing

**Files:**
- Create: `src/win_lab/backtest.py`
- Create: `src/win_lab/risk.py`
- Create: `tests/test_win_lab_backtest.py`
- Create: `tests/test_win_lab_risk.py`

**Interfaces:**
- Consumes: bars, `Signal`, and `BacktestConfig`.
- Produces: `TradeRecord` with entry/exit, side, contracts, stop/target, gross P&L, costs, net P&L, exit reason.
- Produces: `size_position(stop_points, risk_per_trade_brl, max_contracts, point_value_brl, estimated_round_trip_cost_brl) -> int`.
- Daily stop default: R$50; 1 contract default, 2 max. Risk per trade is a required configurable input and must not be silently fixed at R$15 or any other value without user approval.
- If a gap opens beyond stop, simulate fill at the worse opening price. If stop and target are both touched in one OHLC bar, assume stop first.
- No new trade after realized daily net loss reaches the configured daily stop.

- [ ] **Step 1: Write failing tests** for point-value conversion, cost-aware sizing, max two contracts, stop gap, stop/target same-bar collision, daily stop including costs, no entry after daily stop, and end-of-data open trade handling.
- [ ] **Step 2: Run** `pytest tests/test_win_lab_risk.py tests/test_win_lab_backtest.py -q`; expected: failures.
- [ ] **Step 3: Implement** deterministic simulation with explicit fill assumptions and no same-bar hindsight.
- [ ] **Step 4: Run** targeted tests; expected: all pass.
- [ ] **Step 5: Commit** `feat: simulate WIN trades with conservative risk controls`.

### Task 5: Metrics, validation splits, and reports

**Files:**
- Create: `src/win_lab/metrics.py`
- Create: `src/win_lab/validation.py`
- Create: `src/win_lab/report.py`
- Create: `tests/test_win_lab_metrics.py`
- Create: `tests/test_win_lab_validation.py`
- Create: `tests/test_win_lab_report.py`

**Interfaces:**
- Produces: `calculate_metrics(trades) -> Metrics` with net profit, expectancy, profit factor, win rate, average win/loss, max drawdown, trade count, monthly and session breakdown.
- Produces: chronological train/validation/test split and walk-forward windows; no random shuffle.
- Produces: same-data A/B/C comparison and machine-readable JSON/CSV plus Markdown summary.
- Sensitivity tests perturb key parameters within declared small ranges; report all runs, not only the best.

- [ ] **Step 1: Write failing tests** for metric edge cases (zero losses/no trades), drawdown, chronological split boundaries, no overlap, walk-forward ordering, and report completeness.
- [ ] **Step 2: Run** targeted tests; expected: failures.
- [ ] **Step 3: Implement** metrics and chronological validation/report generation.
- [ ] **Step 4: Run** targeted tests; expected: all pass.
- [ ] **Step 5: Commit** `feat: report robust out-of-sample strategy metrics`.

### Task 6: CLI, sample data contract, and user guide

**Files:**
- Create: `src/win_lab/cli.py`
- Create: `tests/test_win_lab_cli.py`
- Create: `docs/USO-LABORATORIO-WIN.md`
- Create: `examples/win_csv_schema.csv` with synthetic, clearly labeled sample rows only.

**Interfaces:**
- CLI: `python -m src.win_lab.cli --csv PATH --timezone America/Sao_Paulo --symbol SYMBOL --output DIR`.
- CLI runs A/B/C using one configuration and outputs a warning if only synthetic/sample data is used.
- CLI must refuse to label a run as historical performance when the input is the bundled synthetic example.

- [ ] **Step 1: Write failing tests** for CLI arguments, missing CSV, symbol mismatch, output generation, and synthetic sample warning.
- [ ] **Step 2: Run** `pytest tests/test_win_lab_cli.py -q`; expected: failures.
- [ ] **Step 3: Implement** CLI and usage guide, including how to export WIN 1m data from Profit and required columns.
- [ ] **Step 4: Run** `pytest -q`; expected: full suite passes.
- [ ] **Step 5: Commit** `feat: add WIN strategy lab CLI and guide`.

## Completion Contract

- Full test suite passes with fresh output.
- Synthetic fixtures validate mechanics only; no profitability conclusion is published without user-supplied historical WIN data.
- All strategy comparisons use identical timestamps, fees, slippage, session filters, and execution assumptions.
- No production NTSL file is changed by this plan.
- Final report clearly separates in-sample, validation, and out-of-sample metrics and records data limitations.
