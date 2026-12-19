"""Isolated lab only. Commit acceptance and the outbox entry atomically."""

import asyncio
import os
from contextlib import asynccontextmanager
from uuid import UUID

import asyncpg
import httpx
import redis.asyncio as redis
from aiokafka import AIOKafkaConsumer, AIOKafkaProducer
from fastapi import FastAPI, HTTPException, Response
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.trace.sampling import TraceIdRatioBased
from prometheus_client import Counter, Histogram, generate_latest

provider = TracerProvider(sampler=TraceIdRatioBased(0.01))
provider.add_span_processor(
    BatchSpanProcessor(OTLPSpanExporter(endpoint="http://jaeger:4318/v1/traces"))
)
trace.set_tracer_provider(provider)
tracer = trace.get_tracer("lab")
time_spent = Histogram("accept_seconds", "Time to durable acceptance")
cache_events = Counter("cache_events", "Lookup outcomes", ["result"])
role = os.getenv("ROLE", "api")
topic = "accepted"


async def publish(pool):
    producer = AIOKafkaProducer(
        bootstrap_servers="broker:9092", enable_idempotence=True
    )
    await producer.start()
    try:
        while True:
            async with pool.acquire() as conn, conn.transaction():
                rows = await conn.fetch(
                    "SELECT id FROM transfers WHERE NOT published ORDER BY created LIMIT 100 FOR UPDATE SKIP LOCKED"
                )
                if rows:
                    keys = [r["id"] for r in rows]
                    await asyncio.gather(
                        *(producer.send_and_wait(topic, str(k).encode()) for k in keys)
                    )
                    await conn.execute(
                        "UPDATE transfers SET published=true WHERE id=ANY($1::uuid[])",
                        keys,
                    )
            if not rows:
                await asyncio.sleep(0.05)
    finally:
        await producer.stop()


async def consume(pool):
    consumer = AIOKafkaConsumer(
        topic,
        bootstrap_servers="broker:9092",
        group_id="settle",
        auto_offset_reset="earliest",
        enable_auto_commit=False,
    )
    await consumer.start()
    try:
        while True:
            batches = await consumer.getmany(timeout_ms=500, max_records=200)
            ids = [UUID(m.value.decode()) for batch in batches.values() for m in batch]
            if ids:
                await pool.execute(
                    "UPDATE transfers SET processed=true WHERE NOT processed AND id=ANY($1::uuid[])",
                    ids,
                )
                await consumer.commit()
    finally:
        await consumer.stop()


@asynccontextmanager
async def lifespan(app):
    if role == "risk":
        yield
        return
    app.state.pool = pool = await asyncpg.create_pool(
        os.environ["DSN"], min_size=1, max_size=10, command_timeout=2
    )
    cache = app.state.cache = redis.Redis(
        host="cache", socket_timeout=0.05, socket_connect_timeout=0.05
    )
    tasks = []
    async with httpx.AsyncClient(timeout=0.4) as client:
        app.state.client = client
        if role == "worker":
            tasks = [asyncio.create_task(f(pool)) for f in (publish, consume)]
        app.state.tasks = tasks
        try:
            yield
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            await cache.aclose()
            await pool.close()


app = FastAPI(lifespan=lifespan)
FastAPIInstrumentor.instrument_app(app)
slots = asyncio.Semaphore(12)


@app.get("/health")
async def health():
    if role != "risk" and any(t.done() for t in app.state.tasks):
        raise HTTPException(503, "Background task stopped")
    return {"role": role}


@app.get("/metrics")
async def metrics():
    return Response(generate_latest(), media_type="text/plain")


@app.get("/risk")
async def risk():
    await asyncio.sleep(float(os.getenv("DELAY", ".012")))
    return {"limit": 100000}


@app.get("/backlog")
async def backlog():
    return dict(
        await app.state.pool.fetchrow(
            "SELECT count(*) AS total,count(*) FILTER(WHERE NOT processed) AS pending FROM transfers"
        )
    )


@app.post("/transfers/{key}", status_code=202)
async def accept(key: UUID, cents: int):
    if role != "api" or cents <= 0:
        raise HTTPException(422)
    if slots.locked():
        raise HTTPException(503, "Overloaded")
    async with slots:
        with time_spent.time():
            cache = app.state.cache
            try:
                limit = await cache.get("limit")
                cache_events.labels("hit" if limit else "miss").inc()
            except redis.RedisError:
                limit = None
                cache_events.labels("unavailable").inc()
            if not limit:
                from opentelemetry.propagate import inject

                headers: dict[str, str] = {}
                inject(headers)
                try:
                    res = await app.state.client.get(
                        "http://risk:8080/risk", headers=headers
                    )
                    res.raise_for_status()
                    limit = res.json()["limit"]
                except httpx.HTTPError:
                    raise HTTPException(503, "Risk unavailable")
                try:
                    await cache.set("limit", limit, ex=2)
                except redis.RedisError:
                    pass
            if cents > int(limit):
                raise HTTPException(422)
            with tracer.start_as_current_span("postgres.accept"):
                existing = await app.state.pool.fetchval(
                    """INSERT INTO transfers(id,cents)
                    VALUES($1,$2) ON CONFLICT(id) DO UPDATE SET id=excluded.id RETURNING cents""",
                    key,
                    cents,
                )
            if existing != cents:
                raise HTTPException(409, "Key already used with a different amount")
            return {"id": str(key)}
