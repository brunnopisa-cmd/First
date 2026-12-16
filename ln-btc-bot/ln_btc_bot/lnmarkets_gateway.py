"""Authenticated gateway for real LN Markets v3 BTC perpetuals.

This module wraps the official LN Markets Python SDK. It does not place orders
unless an explicit open_market_trade() call is made by the execution manager.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Any, Literal
from uuid import uuid4

Network = Literal["mainnet", "signet"]
TradeSide = Literal["long", "short"]

BTC_MARKET = {"instrument": "inverse_perp", "pair": "btc_usd"}


@dataclass(frozen=True)
class ApiCredentials:
    key: str = field(repr=False)
    secret: str = field(repr=False)
    passphrase: str = field(repr=False)


class LNMarketsGateway:
    """Thin async adapter over the official LN Markets REST v3 SDK."""

    def __init__(
        self,
        credentials: ApiCredentials,
        network: Network = "mainnet",
        client_factory: Any | None = None,
    ) -> None:
        if not all((credentials.key, credentials.secret, credentials.passphrase)):
            raise ValueError("LN Markets API key, secret and passphrase are required")
        if network not in ("mainnet", "signet"):
            raise ValueError("network must be 'mainnet' or 'signet'")
        self._credentials = credentials
        self._network = network
        self._client_factory = client_factory
        self._client: Any | None = None

    async def __aenter__(self) -> "LNMarketsGateway":
        if self._client_factory is None:
            from lnmarkets_sdk.rest.v3.http.client import (
                APIAuthContext,
                APIClientConfig,
                LNMClient,
            )

            auth = APIAuthContext(
                key=self._credentials.key,
                secret=self._credentials.secret,
                passphrase=self._credentials.passphrase,
            )
            config = APIClientConfig(authentication=auth, network=self._network)
            self._client = LNMClient(config)
        else:
            self._client = self._client_factory()

        await self._client.__aenter__()
        try:
            await self._client.ping()
            await self._client.account.get_account()
        except Exception:
            await self._client.__aexit__(None, None, None)
            self._client = None
            raise
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        if self._client is not None:
            await self._client.__aexit__(exc_type, exc, tb)
            self._client = None

    def _require_client(self) -> Any:
        if self._client is None:
            raise RuntimeError("Gateway is not connected")
        return self._client

    async def get_account(self) -> Any:
        return await self._require_client().account.get_account()

    async def get_ticker(self) -> Any:
        from lnmarkets_sdk.rest.v3.models.perp import PerpMarketKey

        return await self._require_client().perp.get_ticker(PerpMarketKey(**BTC_MARKET))

    async def get_running_trades(self) -> Any:
        from lnmarkets_sdk.rest.v3.models.perp import PerpMarketFilter

        return await self._require_client().perp.isolated.get_running_trades(
            PerpMarketFilter(**BTC_MARKET)
        )

    async def get_open_trades(self) -> Any:
        from lnmarkets_sdk.rest.v3.models.perp import PerpMarketFilter

        return await self._require_client().perp.isolated.get_open_trades(
            PerpMarketFilter(**BTC_MARKET)
        )

    async def open_market_trade(
        self,
        *,
        side: TradeSide,
        margin_sats: int,
        leverage: float,
        stoploss_price: float,
        takeprofit_price: float,
        client_id: str | None = None,
        label: str = "ln-btc-bot",
    ) -> Any:
        """Open a protected isolated market position.

        client_id is generated once when omitted. Callers should persist it
        before invoking this method so an ambiguous timeout can be reconciled.
        """
        if side not in ("long", "short"):
            raise ValueError("side must be 'long' or 'short'")
        if isinstance(margin_sats, bool) or not isinstance(margin_sats, int) or margin_sats < 1:
            raise ValueError("margin_sats must be a positive integer")
        if not isinstance(leverage, (int, float)) or isinstance(leverage, bool) or not math.isfinite(leverage) or not 10 <= leverage <= 50:
            raise ValueError("leverage must be finite and between 10x and 50x")
        if not all(
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(value)
            and value > 0
            for value in (stoploss_price, takeprofit_price)
        ):
            raise ValueError("stop-loss and take-profit prices must be finite and positive")
        if side == "long" and stoploss_price >= takeprofit_price:
            raise ValueError("long trades require stop-loss below take-profit")
        if side == "short" and stoploss_price <= takeprofit_price:
            raise ValueError("short trades require stop-loss above take-profit")
        if client_id is None:
            client_id = str(uuid4())
        if not client_id.strip() or len(client_id) > 64:
            raise ValueError("client_id must contain 1 to 64 characters")
        if not label.strip() or len(label) > 64:
            raise ValueError("label must contain 1 to 64 characters")

        from lnmarkets_sdk.rest.v3.models.perp import (
            GetPerpTradeParams,
            PerpOrder,
            PerpStoploss,
        )

        client = self._require_client()
        order = PerpOrder(
            **BTC_MARKET,
            type="market",
            side="buy" if side == "long" else "sell",
            margin=margin_sats,
            leverage=leverage,
            stoploss=PerpStoploss(mode="fixed", value=stoploss_price),
            takeprofit=takeprofit_price,
            client_id=client_id,
            label=label,
        )
        try:
            return await client.perp.isolated.new_trade(order)
        except Exception as order_error:
            # Never retry with a new clientId after an ambiguous network error.
            # Query the original id first to discover whether the order was placed.
            try:
                return await client.perp.isolated.get_trade(
                    GetPerpTradeParams(client_id=client_id)
                )
            except Exception:
                raise order_error

    async def close_trade(self, trade_id: str) -> Any:
        from lnmarkets_sdk.rest.v3.models.perp import PerpTradeParams

        params = PerpTradeParams(id=trade_id, **BTC_MARKET)
        return await self._require_client().perp.isolated.close(params)
