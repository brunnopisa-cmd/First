# WIN SMC Mobile PWA Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox syntax.

**Goal:** Deliver an installable, offline-capable mobile web app for local WIN CSV research.
**Architecture:** Static PWA using vanilla HTML/CSS/JS. All CSV processing and simulation run in the browser; GitHub Pages hosts static assets.
**Tech Stack:** HTML, CSS, ES modules, Web App Manifest, Service Worker, Node built-in test runner.
**Spec:** docs/superpowers/specs/2026-12-03-win-smc-mobile-pwa-design.md

## Constraints
- No live Profit connection, order routing, account credentials or paid services.
- User CSV remains local to the browser.
- 1m execution bars; only closed candles; no future leakage.
- Daily loss budget R$50, maximum 2 contracts, default 1; per-trade risk must be explicitly entered.
- All A/B/C comparisons use identical data and execution assumptions.
- Never claim profitability without user historical data and out-of-sample testing.

## Review focus
- Locale decimal/time formats and UTF-8 BOM; reject ambiguous timestamps.
- Duplicate, unordered, invalid OHLC and mixed contract rows.
- Stop and target touched in same OHLC candle resolves stop-first.
- Daily loss is net of costs and prevents new trades.
- Service worker only caches same-origin app assets; no imported CSV persistence.

## Tasks
1. **Core engine:** tests first for CSV validation, indicators, strategy outputs and risk simulation; implement web/src/core.js.
2. **Mobile UI:** create responsive dashboard with CSV picker, risk settings, comparison table, chart, metrics and trade list; add accessible empty/error/loading states.
3. **PWA shell:** manifest, icons, service worker, offline fallback and install instructions.
4. **CI and deployment:** Node test workflow and GitHub Pages workflow; deploy from this branch only after CI.
5. **Verification:** run full node test suite in CI, inspect deployed site at mobile viewport, test CSV import and offline reload; document limits and URL.

No live order capability will be added.
