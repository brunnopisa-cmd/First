import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from ln_btc_bot.lnmarkets_gateway import ApiCredentials, LNMarketsGateway


class GatewayTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.credentials = ApiCredentials("key", "secret", "passphrase")
        self.isolated = SimpleNamespace(
            get_running_trades=AsyncMock(return_value=[]),
            get_open_trades=AsyncMock(return_value=[]),
            new_trade=AsyncMock(return_value=SimpleNamespace(id="trade-1")),
            get_trade=AsyncMock(return_value=SimpleNamespace(id="trade-1", running=True)),
            close=AsyncMock(return_value=SimpleNamespace(id="trade-1", closed=True)),
        )
        self.client = SimpleNamespace(
            __aenter__=AsyncMock(),
            __aexit__=AsyncMock(),
            ping=AsyncMock(return_value="pong"),
            account=SimpleNamespace(get_account=AsyncMock(return_value=SimpleNamespace(balance=1000))),
            perp=SimpleNamespace(
                get_ticker=AsyncMock(return_value=SimpleNamespace(mark=90000)),
                isolated=self.isolated,
            ),
        )
        self.gateway = LNMarketsGateway(
            self.credentials, client_factory=lambda: self.client
        )

    async def test_connect_checks_api_and_account(self):
        async with self.gateway:
            account = await self.gateway.get_account()
            self.assertEqual(account.balance, 1000)
        self.client.ping.assert_awaited_once()
        self.client.account.get_account.assert_awaited()

    async def test_reads_real_market_state(self):
        async with self.gateway:
            ticker = await self.gateway.get_ticker()
            running = await self.gateway.get_running_trades()
        self.assertEqual(ticker.mark, 90000)
        self.assertEqual(running, [])

    async def test_open_uses_margin_leverage_and_native_protection(self):
        async with self.gateway:
            trade = await self.gateway.open_market_trade(
                side="long", margin_sats=10, leverage=10,
                stoploss_price=89000, takeprofit_price=92000,
                client_id="test-order-1",
            )
        self.assertEqual(trade.id, "trade-1")
        order = self.isolated.new_trade.await_args.args[0]
        self.assertEqual(order.instrument, "inverse_perp")
        self.assertEqual(order.pair, "btc_usd")
        self.assertEqual(order.side, "buy")
        self.assertEqual(order.margin, 10)
        self.assertEqual(order.leverage, 10)
        self.assertEqual(order.client_id, "test-order-1")
        self.assertEqual(order.stoploss.value, 89000)
        self.assertEqual(order.takeprofit, 92000)

    async def test_short_maps_to_sell_and_50x_is_allowed(self):
        async with self.gateway:
            await self.gateway.open_market_trade(
                side="short", margin_sats=1, leverage=50,
                stoploss_price=91000, takeprofit_price=87000,
                client_id="test-order-2",
            )
        order = self.isolated.new_trade.await_args.args[0]
        self.assertEqual(order.side, "sell")
        self.assertEqual(order.leverage, 50)

    async def test_ambiguous_order_error_looks_up_same_client_id(self):
        self.isolated.new_trade.side_effect = TimeoutError("network timeout")
        async with self.gateway:
            trade = await self.gateway.open_market_trade(
                side="long", margin_sats=1, leverage=10,
                stoploss_price=89000, takeprofit_price=92000,
                client_id="stable-order-id",
            )
        self.assertTrue(trade.running)
        lookup = self.isolated.get_trade.await_args.args[0]
        self.assertEqual(lookup.client_id, "stable-order-id")

    async def test_invalid_risk_parameters_are_rejected_before_order(self):
        async with self.gateway:
            with self.assertRaises(ValueError):
                await self.gateway.open_market_trade(
                    side="long", margin_sats=1, leverage=5,
                    stoploss_price=89000, takeprofit_price=92000,
                )
        self.isolated.new_trade.assert_not_awaited()

    async def test_close_calls_official_sdk(self):
        async with self.gateway:
            result = await self.gateway.close_trade("00000000-0000-0000-0000-000000000001")
        self.assertTrue(result.closed)
        params = self.isolated.close.await_args.args[0]
        self.assertEqual(params.instrument, "inverse_perp")
        self.assertEqual(params.pair, "btc_usd")


if __name__ == "__main__":
    unittest.main()
