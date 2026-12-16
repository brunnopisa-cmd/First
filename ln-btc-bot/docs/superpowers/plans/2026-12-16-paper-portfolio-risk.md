# Motor de carteira PAPER Implementation Plan

> For agentic workers: REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox syntax for tracking.

**Goal:** Add a separate multi-position PAPER portfolio engine with percentage-based margin allocation and daily risk controls.

**Architecture:** Add PortfolioConfig, PortfolioPosition, PortfolioTrade, and PortfolioEngine in ln_btc_bot/portfolio_engine.py. Keep paper_engine.py unchanged; use linear price PnL strictly as a research proxy.

**Tech Stack:** Python 3.12, standard library, unittest.

**Spec:** docs/superpowers/specs/2026-12-16-paper-portfolio-risk-design.md

## Global Constraints

- PAPER only; live_orders_enabled is always false.
- Maximum simultaneous positions: 50.
- Capital allocation per trade is a configurable fraction of currently free margin.
- Research leverage range: 1x–50x; future real-mode policy remains 10x–50x.
- Linear PnL is a proxy, not LN Markets inverse-contract accounting.
- Do not add dependencies or touch credentials, workflows, UI, or live integrations.

## Review Focus

- Invalid percentages, leverage, limits, negative/zero prices, and malformed sides are rejected.
- Repeated entries cannot allocate more margin than the free balance.
- Closing multiple positions on one price tick updates balance and daily PnL exactly once per trade.
- A gap through both stop and target resolves as stop-loss.
- Day rollover resets daily realized loss tracking without clearing open positions.

---

### Task 1: Portfolio sizing and concurrent entries

**Files:**
- Create: ln-btc-bot/ln_btc_bot/portfolio_engine.py
- Create: ln-btc-bot/tests/test_portfolio_engine.py

**Interfaces:**
- Produces PortfolioConfig, PortfolioPosition, and PortfolioEngine.open_position(side, price, timestamp).
- PortfolioEngine.free_margin returns current balance less reserved margins.

- [ ] Step 1: Write failing tests for percentage sizing, multiple positions, maximum position count, invalid configuration, invalid side/price, and insufficient free margin.
- [ ] Step 2: Run python -m unittest tests.test_portfolio_engine -v.
  Expected: FAIL because ln_btc_bot.portfolio_engine does not exist.
- [ ] Step 3: Implement validated config and position models, margin reservation, percentage-based sizing, and the 50-position ceiling.
- [ ] Step 4: Run python -m unittest tests.test_portfolio_engine -v.
  Expected: all Task 1 tests PASS.
- [ ] Step 5: Run full suite python -m unittest discover -s tests -v.
  Expected: existing and new tests PASS.
- [ ] Step 6: Commit as add paper portfolio sizing and concurrent positions.

### Task 2: Position exits, accounting, and daily risk

**Files:**
- Modify: ln-btc-bot/ln_btc_bot/portfolio_engine.py
- Modify: ln-btc-bot/tests/test_portfolio_engine.py

**Interfaces:**
- Produces PortfolioEngine.on_price(price, timestamp) returning the list of trades closed on that tick.
- Produces PortfolioEngine.unrealized_pnl(price) and PortfolioEngine.state().

- [ ] Step 1: Write failing tests for LONG/SHORT take-profit, stop-loss, fees, unrealized PnL, simultaneous exits, stop priority, UTC day rollover, daily-loss halt, and PAPER state.
- [ ] Step 2: Run python -m unittest tests.test_portfolio_engine -v.
  Expected: FAIL because exit/accounting methods are absent.
- [ ] Step 3: Implement per-position exit evaluation, fee accounting, mark-to-market PnL, daily loss tracking, and serializable PAPER state.
- [ ] Step 4: Run python -m unittest tests.test_portfolio_engine -v.
  Expected: all portfolio tests PASS.
- [ ] Step 5: Run full suite python -m unittest discover -s tests -v.
  Expected: all existing and new tests PASS.
- [ ] Step 6: Commit as add paper portfolio exits and daily risk controls.

---

## Self-review

- Spec coverage: multi-position, percentage sizing, leverage validation, SL/TP, fee accounting, unrealized PnL, daily halt, explicit PAPER state, and linear-model limitation are covered by Tasks 1–2.
- Step scan: each step is one test, implementation, verification, or commit action.
- Type consistency: Task 1 defines the models and entry method consumed by Task 2.
- Review focus: all five identified failure classes are included in the test steps.
- Proportion: two independently testable tasks; no live API or UI scope is mixed in.
