import asyncio
import unittest

from benchmark import request, summarize
from service import Service


class CapacityTests(unittest.IsolatedAsyncioTestCase):
    async def test_http(self):
        async with Service().serve() as port:
            self.assertEqual(await request(port), 200)
            reader, writer = await asyncio.open_connection("127.0.0.1", port)
            writer.write(b"GET /other HTTP/1.1\r\n\r\n")
            self.assertIn(b"404", await reader.readline())
            writer.close()
            await writer.wait_closed()

    async def test_overload_and_recovery(self):
        async with Service(workers=1, limit=1, delay=0.1).serve() as port:
            statuses = await asyncio.gather(*(request(port) for _ in range(8)))
            self.assertIn(503, statuses)
            self.assertIn(200, statuses)
            self.assertEqual(await request(port), 200)

    def test_statistics(self):
        rows = [
            dict(status=200, latency_ms=i, depth=0, finish=1) for i in range(1, 101)
        ]
        self.assertEqual(summarize(rows, 1)["p99_ms"], 99)
        rows[0]["status"] = 503
        self.assertFalse(summarize(rows, 1)["passes"])
        self.assertEqual(summarize(rows, 1)["goodput"], 99)

    def test_invalid_limits(self):
        for args in [(0, 1), (1, -1)]:
            with self.assertRaises(ValueError):
                Service(*args)
