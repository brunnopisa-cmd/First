"""Local/container dashboard service for the LN BTC PAPER runtime.

Public market data only. No account authentication, API secrets, or live orders.
"""
from __future__ import annotations

import asyncio
import hmac
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from aiohttp import WSMsgType, web

from .inverse_paper_engine import InverseBotConfig, InversePaperEngine
from .market_feed import MarketEvent, stream_events
from .paper_runtime import ClosedCandleGate, PaperRuntime

BASE_DIR = Path(__file__).resolve().parents[1]


class MarketService:
    def __init__(self, control_token: str | None = None, start_feed: bool = True):
        config = InverseBotConfig(
            starting_balance_sats=float(os.getenv("PAPER_STARTING_BALANCE_SATS", "5000")),
            margin_per_trade_sats=float(os.getenv("PAPER_MARGIN_SATS", "250")),
            leverage=float(os.getenv("PAPER_LEVERAGE", "10")),
            stop_pct=float(os.getenv("PAPER_STOP_PCT", "0.005")),
            take_profit_pct=float(os.getenv("PAPER_TAKE_PROFIT_PCT", "0.01")),
            fee_rate=float(os.getenv("LNM_FEE_RATE", "0.001")),
            max_margin_pct=0.05,
            max_trade_loss_pct=0.05,
            max_daily_loss_pct=0.20,
        )
        self.engine = InversePaperEngine(config)
        self.runtime = PaperRuntime(engine=self.engine)
        self.candle_gate = ClosedCandleGate()
        self.control_token = control_token
        self.start_feed = start_feed
        self.paused = False
        self.feed_status = "connecting" if start_feed else "offline"
        self.last_event_at: float | None = None
        self.last_error: str | None = None
        self.latest_ticker: dict[str, Any] | None = None
        self.latest_candle: dict[str, Any] | None = None
        self.last_decision: dict[str, Any] | None = None
        self._feed_task: asyncio.Task | None = None

    async def start(self, app: web.Application) -> None:
        if self.start_feed:
            self._feed_task = asyncio.create_task(self._run_feed())

    async def stop(self, app: web.Application) -> None:
        if self._feed_task is not None:
            self._feed_task.cancel()
            try:
                await self._feed_task
            except asyncio.CancelledError:
                pass

    async def _run_feed(self) -> None:
        try:
            async for event in stream_events():
                self.handle_event(event)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self.feed_status = "error"
            self.last_error = str(exc)

    def handle_event(self, event: MarketEvent) -> None:
        self.last_event_at = time.time()
        self.feed_status = "live"
        self.last_error = None
        if event.kind == "ticker":
            self.latest_ticker = dict(event.data)
        elif event.kind == "candle":
            self.latest_candle = dict(event.data)
            closed = self.candle_gate.push(event.data)
            if closed is not None and not self.paused:
                self.last_decision = self.runtime.on_closed_candle(closed)

    def _open_pnl_sats(self) -> float | None:
        position = self.engine.position
        ticker = self.latest_ticker
        if position is None or ticker is None or ticker.get("mark") is None:
            return None
        mark = float(ticker["mark"])
        gross = self.engine._gross_pnl(position.side, position.quantity_usd, position.entry_price, mark)
        fees = self.engine._fees(position.quantity_usd, position.entry_price, mark)
        return gross - fees

    def snapshot(self) -> dict[str, Any]:
        if self.last_event_at is not None and time.time() - self.last_event_at > 90:
            feed_status = "stale"
        else:
            feed_status = self.feed_status
        ticker = self.latest_ticker or {}
        return {
            "mode": "PAPER",
            "live_orders_enabled": False,
            "paused": self.paused,
            "feed_status": feed_status,
            "last_feed_at": datetime.fromtimestamp(self.last_event_at, timezone.utc).isoformat() if self.last_event_at else None,
            "last_error": self.last_error,
            "market": {
                "instrument": "inverse_perp",
                "pair": "btc_usd",
                "mark": ticker.get("mark"),
                "last_price": ticker.get("last_price"),
                "funding_rate": ticker.get("funding_rate"),
                "timestamp": ticker.get("timestamp"),
                "source": "LN Markets Stream API v1",
            },
            "open_pnl_sats": self._open_pnl_sats(),
            "position": self.engine.state()["position"],
            "metrics": self.runtime.metrics(),
            "last_decision": self.last_decision,
        }


def _authorized(request: web.Request, service: MarketService) -> bool:
    if not service.control_token:
        raise web.HTTPServiceUnavailable(text="PAPER control is disabled; configure DASHBOARD_TOKEN")
    supplied = request.headers.get("Authorization", "")
    expected = f"Bearer {service.control_token}"
    return hmac.compare_digest(supplied, expected)


async def index(request: web.Request) -> web.StreamResponse:
    return web.FileResponse(BASE_DIR / "index.html")


async def status(request: web.Request) -> web.Response:
    return web.json_response(request.app["service"].snapshot())


async def trades(request: web.Request) -> web.Response:
    service: MarketService = request.app["service"]
    return web.json_response([vars(trade) for trade in service.engine.trades])


async def pause(request: web.Request) -> web.Response:
    service: MarketService = request.app["service"]
    if not _authorized(request, service):
        raise web.HTTPUnauthorized(text="Bearer token required")
    service.paused = True
    return web.json_response({"paused": True, "mode": "PAPER", "live_orders_enabled": False})


async def resume(request: web.Request) -> web.Response:
    service: MarketService = request.app["service"]
    if not _authorized(request, service):
        raise web.HTTPUnauthorized(text="Bearer token required")
    service.paused = False
    return web.json_response({"paused": False, "mode": "PAPER", "live_orders_enabled": False})


async def websocket_status(request: web.Request) -> web.WebSocketResponse:
    service: MarketService = request.app["service"]
    socket = web.WebSocketResponse(heartbeat=20)
    await socket.prepare(request)
    try:
        while not socket.closed:
            await socket.send_json(service.snapshot())
            await asyncio.sleep(1)
    except (asyncio.CancelledError, ConnectionResetError):
        pass
    finally:
        await socket.close()
    return socket


def create_app(service: MarketService | None = None) -> web.Application:
    service = service or MarketService(control_token=os.getenv("DASHBOARD_TOKEN"))
    app = web.Application()
    app["service"] = service
    app.router.add_get("/", index)
    app.router.add_get("/api/status", status)
    app.router.add_get("/api/trades", trades)
    app.router.add_post("/api/paper/pause", pause)
    app.router.add_post("/api/paper/resume", resume)
    app.router.add_get("/ws", websocket_status)
    app.on_startup.append(service.start)
    app.on_cleanup.append(service.stop)
    return app


if __name__ == "__main__":
    print("LN BTC BOT — PAPER ONLY. Live orders are not implemented.")
    web.run_app(create_app(), host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", "8765")))
