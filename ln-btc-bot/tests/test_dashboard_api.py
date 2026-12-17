import unittest

from aiohttp.test_utils import TestClient, TestServer

from ln_btc_bot.server import MarketService, create_app


class DashboardApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.service = MarketService(control_token="test-token", start_feed=False)
        self.client = TestClient(TestServer(create_app(self.service)))
        await self.client.start_server()

    async def asyncTearDown(self):
        await self.client.close()

    async def test_status_is_paper_only_and_reports_feed_state(self):
        response = await self.client.get("/api/status")
        self.assertEqual(response.status, 200)
        data = await response.json()
        self.assertEqual(data["mode"], "PAPER")
        self.assertFalse(data["live_orders_enabled"])
        self.assertEqual(data["feed_status"], "connecting")
        self.assertEqual(data["metrics"]["closed_trades"], 0)

    async def test_control_requires_bearer_token(self):
        response = await self.client.post("/api/paper/pause")
        self.assertEqual(response.status, 401)

    async def test_pause_and_resume_only_control_paper_runtime(self):
        headers = {"Authorization": "Bearer test-token"}
        paused = await self.client.post("/api/paper/pause", headers=headers)
        self.assertEqual(paused.status, 200)
        self.assertTrue((await paused.json())["paused"])
        resumed = await self.client.post("/api/paper/resume", headers=headers)
        self.assertEqual(resumed.status, 200)
        self.assertFalse((await resumed.json())["paused"])
        self.assertFalse(self.service.snapshot()["live_orders_enabled"])

    async def test_control_disabled_without_token_configuration(self):
        service = MarketService(control_token=None, start_feed=False)
        client = TestClient(TestServer(create_app(service)))
        await client.start_server()
        try:
            response = await client.post("/api/paper/pause")
            self.assertEqual(response.status, 503)
        finally:
            await client.close()


if __name__ == "__main__":
    unittest.main()
