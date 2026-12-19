"""Measure HTTP goodput from a separate process or pod."""

import argparse
import asyncio
import csv
import sys
from time import perf_counter


async def run(host, port):
    output = csv.writer(sys.stdout)
    output.writerow(["repeat", "rate", "i", "status", "latency_ms", "finish"])
    for repeat in range(1, 4):
        for rate in (140, 180, 240, 320, 420):

            async def send(i):
                due = start + i / rate
                await asyncio.sleep(max(0, due - perf_counter()))
                status = 0
                try:
                    async with asyncio.timeout(4):
                        reader, writer = await asyncio.open_connection(host, port)
                        try:
                            writer.write(
                                b"GET /transaction HTTP/1.1\r\nHost: lab\r\n\r\n"
                            )
                            await writer.drain()
                            status = int((await reader.readline()).split()[1])
                        finally:
                            writer.close()
                except (OSError, IndexError, ValueError):
                    pass
                end = perf_counter()
                return [
                    repeat,
                    rate,
                    i,
                    status,
                    round((end - due) * 1000, 3),
                    round(end - start, 6),
                ]

            start = perf_counter()
            output.writerows(await asyncio.gather(*(send(i) for i in range(2 * rate))))
            sys.stdout.flush()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("host")
    parser.add_argument("port", type=int, default=8080, nargs="?")
    asyncio.run(run(**vars(parser.parse_args())))
