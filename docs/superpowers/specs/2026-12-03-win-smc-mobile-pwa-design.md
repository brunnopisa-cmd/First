# WIN SMC Strategy Lab — Mobile PWA Design

## Intent
Deliver a phone-first installable web app for the WIN 1-minute strategy research lab. The user needs to open it on Android without installing a desktop Python environment. The current repository is Python/CLI and cannot itself be opened as a mobile app.

## Approaches considered
1. **Static PWA (chosen):** browser-native HTML/CSS/JavaScript, CSV parsing and deterministic calculations on-device, deployable as GitHub Pages. No server or paid dependency; works offline after first visit. Trade-off: no live Profit feed and no cloud sync.
2. **Python API + web frontend:** preserves Python engine but requires a hosted backend, availability/security and likely account setup; rejected for cost and operational complexity.
3. **Native Android APK:** adds signing, distribution and update overhead; unnecessary for a phone-first analysis tool.

## Goals
- Responsive mobile-first dashboard, installable through Android browser.
- Import Profit-exported OHLCV CSV locally; show validation errors and data coverage.
- Compare A baseline EMA/RSI, B deterministic SMC candidate, C hybrid candidate.
- Simulate risk sizing, costs, slippage and daily loss stop with user-configurable settings.
- Show trades, key metrics, equity curve and chart/markers.
- Store settings locally; never upload imported trading data.

## Non-goals and safety
- No live connection to Profit, no broker authentication, no order routing.
- No automatic trade execution or personalized buy/sell advice.
- No claim of profitability. Signals are research candidates; historical OHLC can hide intrabar ordering.
- The daily loss stop is simulated, not an account-enforced lock.
- No data leaves the device; no tracking or analytics.

## Product decisions
- Static PWA, vanilla ES modules, no runtime dependencies.
- GitHub Pages deployment from a dedicated feature branch via Actions; publish only after CI succeeds.
- Brazil locale and America/Sao_Paulo display.
- WIN point value defaults to R$0.20 as a configurable reference; user must reconfirm current contract/tick value and costs before real-world use.
- Default 1 contract, max 2, daily stop R$50. Per-trade risk is a required setting with no preselected value.
- CSV timestamp timezone is explicit in the UI (default America/Sao_Paulo); ambiguous formats rejected.
- Strategy definitions are transparent and versioned; A/B/C are hypotheses, not proven winners.

## Acceptance
- Works at 360px mobile width and desktop.
- CSV parser rejects malformed OHLC, duplicate/out-of-order timestamps and mixed symbols.
- A/B/C outputs share identical data and cost assumptions.
- No look-ahead: signals are computed only from bars already closed; fills occur no earlier than next bar.
- Simulator caps contracts at 2, applies costs/slippage, conservatively handles stop/target ambiguity and stops new entries after daily net loss threshold.
- Unit tests pass; GitHub Pages build/deploy workflow succeeds; deployed URL is opened and smoke-tested before calling it ready.
