"""Loopback transaction simulator. Queue size zero disables admission limits."""

import argparse
import asyncio
from contextlib import asynccontextmanager


class Service:
    def __init__(self, workers=4, limit=16, delay=0.02):
        if workers < 1 or limit < 0 or not 0 < delay <= 1:
            raise ValueError("Invalid worker count, queue limit or delay")
        self.workers = workers
        self.queue = asyncio.Queue(limit)
        self.delay = delay

    async def worker(self):
        while True:
            future = await self.queue.get()
            try:
                await asyncio.sleep(self.delay)
                if not future.done():
                    future.set_result(True)
            finally:
                self.queue.task_done()

    async def handle(self, reader, writer):
        try:
            headers = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 3)
            if headers.split(b"\r\n")[0] != b"GET /transaction HTTP/1.1":
                status = "404 Not Found"
            else:
                done = asyncio.get_running_loop().create_future()
                try:
                    self.queue.put_nowait(done)
                    await done
                    status = "200 OK"
                except asyncio.QueueFull:
                    status = "503 Service Unavailable"
            writer.write(
                f"HTTP/1.1 {status}\r\nContent-Length: 0\r\nConnection: close\r\n\r\n".encode()
            )
            await writer.drain()
        except (
            TimeoutError,
            ConnectionError,
            asyncio.IncompleteReadError,
            asyncio.LimitOverrunError,
        ):
            pass
        finally:
            writer.close()

    @asynccontextmanager
    async def serve(self, port=0, host="127.0.0.1"):
        server = await asyncio.start_server(self.handle, host, port)
        tasks = [asyncio.create_task(self.worker()) for _ in range(self.workers)]
        try:
            async with server:
                yield server.sockets[0].getsockname()[1]
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--limit", type=int, default=16)
    parser.add_argument("--host", default="127.0.0.1")
    args = parser.parse_args()
    async with Service(args.workers, args.limit).serve(8080, args.host):
        print("Listening on http://127.0.0.1:8080/transaction")
        await asyncio.Event().wait()


if __name__ == "__main__":
    asyncio.run(main())
