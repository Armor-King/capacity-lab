"""Run inside the client pod. One JSON histogram per scheduled second."""

import asyncio
import collections
import json
import sys
import time
import uuid

import httpx


async def run(rate, seconds):
    async with httpx.AsyncClient(
        base_url="http://api:8080",
        timeout=3,
        limits=httpx.Limits(max_connections=80, max_keepalive_connections=8),
    ) as client:
        start = time.monotonic()

        async def send(i):
            due = start + i / rate
            await asyncio.sleep(max(0, due - time.monotonic()))
            lag = time.monotonic() - due
            try:
                response = await client.post(f"/transfers/{uuid.uuid4()}?cents=123")
                status = response.status_code
            except httpx.HTTPError:
                status = 0
            return status, round(1000 * (time.monotonic() - due)), round(lag * 1000)

        async def window(second):
            rows = await asyncio.gather(*(send(second * rate + i) for i in range(rate)))
            print(
                json.dumps(
                    dict(
                        second=second,
                        status=collections.Counter(x[0] for x in rows),
                        ms=collections.Counter(t for code, t, _ in rows if code == 202),
                        max_lag=max(x[2] for x in rows),
                    )
                ),
                flush=True,
            )

        active = set()
        for second in range(seconds):
            await asyncio.sleep(max(0, start + second - time.monotonic()))
            task = asyncio.create_task(window(second))
            active.add(task)
            task.add_done_callback(active.discard)
        await asyncio.gather(*active)


if __name__ == "__main__":
    asyncio.run(run(*map(int, sys.argv[1:])))
