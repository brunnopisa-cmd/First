# LN BTC BOT V3 — implementation plan

Spec: `ln-btc-bot/docs/superpowers/specs/2026-12-17-live-paper-feed-design.md`
Branch: `feat/ln-btc-live-paper-feed`

## Global constraints
- PAPER only. No private API authentication or order submission.
- Use official LN Markets Stream API v1 public topics.
- Use closed 1m candles only for decisions; no look-ahead.
- Preserve the user's short-horizon configuration: LONG/SHORT, one position, max five minutes, 10x–50x research range, Q-Learning, minimum 100 PAPER trades before evaluation.
- Never claim 24/7 until deployed and observed on a persistent host.
- Every task is test-first; CI is the verification environment when local execution is unavailable.

## Task 1 — Public market feed adapter
Files:
- Create `ln_btc_bot/market_feed.py`
- Create `tests/test_market_feed.py`
- Modify `.github/workflows/ln-btc-bot-tests.yml` only if additional dependencies are required.

Steps:
1. Add failing tests for JSON-RPC subscription payload parsing, OHLC validation, timestamp normalization, ticker parsing, and rejection of malformed/out-of-order data.
2. Implement a dependency-light parser and an async Stream API client with reconnect/backoff and explicit stale-data status.
3. Run `python -m unittest discover -s tests -v`.

Expected: all market-feed tests and existing tests pass; no API key or secret is needed.

## Task 2 — PAPER runtime and Q-Learning integration
Files:
- Create `ln_btc_bot/paper_runtime.py`
- Create `tests/test_paper_runtime.py`
- Modify existing engine only where tests prove necessary.

Steps:
1. Add failing tests for closed-candle-only decisions, Q-Learning action mapping, one-position limit, five-minute time exit, and hard stop on stale feed/daily loss.
2. Implement a PAPER runtime that consumes validated candles, uses the existing Q-Learning agent, records simulated fills and metrics, and never calls an exchange order API.
3. Run the complete unittest suite.

Expected: runtime tests prove PAPER-only behavior and all prior tests remain green.

## Task 3 — Runtime API and mobile dashboard
Files:
- Create `ln_btc_bot/server.py` and API tests.
- Modify `index.html` to replace illustrative placeholders with clearly sourced live ticker/candle data and PAPER state.
- Add a safe configuration example without secrets.

Steps:
1. Add failing tests for status/health payloads and safe defaults.
2. Implement a minimal HTTP/WebSocket service for dashboard state; bind only to configured host/port; no account credentials.
3. Connect the dashboard to the service, show feed health and source timestamps, and make pause/resume affect only the PAPER runtime.
4. Run tests and inspect the generated dashboard source for secret/order-routing leakage.

Expected: a runnable local/containerized PAPER service and responsive dashboard. It is not yet a hosted 24/7 service.

## Task 4 — Runbook and validation gate
Files:
- Update `README.md`, architecture docs, and workflow as needed.

Steps:
1. Document local/container startup, health checks, data provenance, recovery behavior, and export of PAPER trades.
2. Define evaluation only after 100 closed PAPER trades, reporting net return, max drawdown, win rate, profit factor, average duration, fees and benchmark.
3. Run the complete CI suite and security checks.

Expected: reproducible PAPER validation. Live trading remains out of scope.
