import redis.asyncio as redis
from typing import AsyncIterator

pool = redis.ConnectionPool.from_url(
    "redis://localhost:6579/0",
    encoding="utf-8",
    decode_responses=True
)

async def get_redis() -> AsyncIterator[redis.Redis]:
    client = redis.Redis(connection_pool=pool)
    try:
        yield client
    finally:
        await client.close()
