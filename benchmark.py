"""Open-loop arrivals. Save every outcome, including refusals."""

import asyncio
import csv
import math
from time import perf_counter as clock

from service import Service


async def request(port):
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    try:
        writer.write(b"GET /transaction HTTP/1.1\r\nHost: localhost\r\n\r\n")
        await writer.drain()
        return int((await reader.readline()).split()[1])
    finally:
        writer.close()
        await writer.wait_closed()


async def trial(limit, rate, duration=2, fault=False):
    service = Service(limit=limit)
    async with service.serve() as port:

        async def arrival(i):
            due = start + i / rate
            await asyncio.sleep(max(0, due - clock()))
            sent = clock()
            depth = service.queue.qsize()
            try:
                status = await asyncio.wait_for(request(port), 5)
            except (OSError, TimeoutError, IndexError):
                status = 0
            end = clock()
            return dict(
                i=i,
                status=status,
                depth=depth,
                lag_ms=round((sent - due) * 1000, 3),
                latency_ms=round((end - due) * 1000, 3),
                finish=round(end - start, 6),
            )

        async def slowdown():
            await asyncio.sleep(1)
            service.delay = 0.06
            await asyncio.sleep(1)
            service.delay = 0.02

        start = clock()
        if fault:
            change = asyncio.create_task(slowdown())
        rows = await asyncio.gather(*(arrival(i) for i in range(rate * duration)))
        if fault:
            await change
        return rows


def summarize(rows, duration):
    ok = sorted(r["latency_ms"] for r in rows if r["status"] == 200)
    p99 = ok[math.ceil(0.99 * len(ok)) - 1] if ok else float("inf")
    errors = (len(rows) - len(ok)) / len(rows)
    return dict(
        goodput=round(len(ok) / max(duration, max(r["finish"] for r in rows)), 2),
        p99_ms=p99,
        errors_pct=round(100 * errors, 3),
        peak_queue=max(r["depth"] for r in rows),
        drain_ms=round(max(0, max(r["finish"] for r in rows) - duration) * 1000, 2),
        passes=p99 < 250 and errors < 0.001,
    )


def save(name, rows):
    with open("results/" + name + ".csv", "w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


async def run():
    raw, summary = [], []
    for repeat in range(1, 4):
        for rate in [80, 140, 180, 240, 120]:
            for limit in [16, 0] if repeat % 2 else [0, 16]:
                fault = rate == 120
                duration = 4 if fault else 2
                key = dict(repeat=repeat, limit=limit, rate=rate, fault=fault)
                rows = await trial(limit, rate, duration, fault)
                raw.extend({**key, **row} for row in rows)
                summary.append({**key, **summarize(rows, duration)})
    save("requests", raw)
    save("summary", summary)


if __name__ == "__main__":
    asyncio.run(run())
