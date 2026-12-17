# LN BTC BOT V3 — live market data + PAPER loop design

Date: 2026-12-17
Branch: feat/ln-btc-live-paper-feed

## Intent
Turn the existing LN BTC Bot reconstruction into an auditable, continuously updating PAPER research system using LN Markets' official public BTC/USD inverse-perpetual market feed. Preserve mobile access and the existing strategy selector while connecting market data, closed-candle decisions, Q-Learning evaluation, and simulated position management.

## Goals
- Consume public LN Markets Stream API data for `inverse_perp/btc_usd/ohlc/1m` and ticker without API credentials.
- Validate and normalize candle/ticker payloads; reject malformed, stale, duplicate, or out-of-order data.
- Make decisions only after a candle closes; never use the currently forming candle for Q-Learning decisions.
- Integrate the existing Q-Learning agent with a PAPER-only short-horizon loop.
- Keep one simulated position at a time and enforce a maximum holding period of five minutes.
- Keep a clear PAPER indicator, live feed status, last update time, signal, position, PnL, and trade history in the mobile dashboard.
- Record at least 100 PAPER closed trades before strategy evaluation; report net metrics and compare against a baseline.
- Preserve a hard separation from any real order-routing code.

## Non-goals
- No real orders, private account access, deposits, withdrawals, or API secrets.
- No claim of profitability or autonomous operation while the process is not deployed and observed.
- No automatic promotion of Q-Learning actions into a live strategy.
- No attempt to use a static GitHub Pages tab as a 24/7 server.

## Constraints and decisions
- Official source: LN Markets Stream API v1, `wss://stream.lnmarkets.com/v1`.
- Public topics: `inverse_perp/btc_usd/ohlc/1m` and `inverse_perp/btc_usd/ticker`; no credentials are needed for these topics.
- Instrument/pair: `inverse_perp` / `btc_usd`.
- Existing user preference: short trades on 1-minute candles, LONG and SHORT, one position, max five-minute holding period, 10x–50x leverage range for experiments, Q-Learning, minimum 100 PAPER trades.
- Risk controls must be explicit and enforced by the PAPER engine; leverage is an input, not a promise of safe exposure. Real-account risk settings are not activated by this work.
- Existing Q-Learning is tabular and experimental. Keep deterministic evaluation separate from exploratory training and use chronological data only.
- GitHub Pages can host the static dashboard but cannot keep the Python process alive. A later always-on worker deployment requires a hosting account and explicit setup by the user.

## Approaches considered
1. Browser-only WebSocket + JavaScript simulation: easiest to display live prices, but not persistent, not a dependable 24/7 worker, and would require a second Q-Learning implementation in JavaScript.
2. Python PAPER worker + small authenticated dashboard API: best path to one source of truth for Q-Learning and simulation; supports a later persistent host, but deployment requires a separate hosting service.
3. Full LN Markets authenticated trading integration: explicitly excluded because the current milestone is PAPER validation and the repository has no safe execution layer.

## Chosen approach
Use a Python worker and API as the single PAPER runtime, with the static mobile dashboard as a client. Implement the public market-data adapter first, then the candle-close decision loop and Q-Learning integration. Keep live order routing absent. The first deliverable is a runnable local/containerized PAPER service plus automated tests; deployment and 24/7 claims wait for an actual host and observed uptime.

## Acceptance criteria
- Unit tests cover payload parsing, timestamp normalization, stale/out-of-order candle rejection, closed-candle gating, max holding time, one-position rule, risk halt, and PAPER-only guarantees.
- CI passes on the feature branch.
- Dashboard shows data source and timestamp and clearly distinguishes real market data from simulated trades.
- The app does not contain API credentials or order-routing calls.
- A 100-trade PAPER run can be exported with reproducible metrics; no profitability claim is made from synthetic fixtures.
