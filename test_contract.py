"""Offline contract tests and opt-in HTTP checks for the Helm release."""

import os
import unittest
from uuid import uuid4

from lab.summarize import summary


class Evidence(unittest.TestCase):
    def test_consistency(self):
        self.assertRaises(ValueError, summary, [])
        row = '{"second":0,"status":{"202":1},"ms":{"7":1},"max_lag":1}'
        self.assertRaises(ValueError, summary, [row, row])
        self.assertEqual(summary([row])["p99_ms"], 7)

    def test_rejected(self):
        values = summary(['{"second":0,"status":{"503":1},"ms":{},"max_lag":1}'])
        self.assertEqual(values["errors"], 1)
        self.assertIsNone(values["p99_ms"])


@unittest.skipUnless(os.getenv("LAB_URL"), "requires isolated Helm deployment")
class Transfers(unittest.TestCase):
    def setUp(self):
        import httpx

        self.client = httpx.Client(base_url=os.environ["LAB_URL"], timeout=5)
        self.addCleanup(self.client.close)

    def test_idempotency(self):
        key = str(uuid4())

        def send(amount):
            return self.client.post("/transfers/" + key, params={"cents": amount})

        self.assertEqual(send(100).status_code, 202)
        self.assertEqual(send(100).json(), {"id": key})
        self.assertEqual(send(101).status_code, 409)

    def test_bounds(self):
        for amount in (0, -1, 100001):
            self.assertEqual(
                self.client.post(f"/transfers/{uuid4()}?cents={amount}").status_code,
                422,
            )

    def test_health(self):
        self.assertEqual(self.client.get("/health").json()["role"], "api")
        self.assertIn("accept_seconds", self.client.get("/metrics").text)
