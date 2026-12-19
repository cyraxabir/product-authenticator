import json
import hashlib
from typing import Any

from redis.asyncio import Redis


class CacheService:
    def __init__(self, redis: Redis):
        self.redis = redis

    def _key(self, prefix: str, *args) -> str:
        raw = f"{prefix}:" + ":".join(str(a) for a in args)
        return raw

    async def get(self, key: str) -> Any | None:
        data = await self.redis.get(key)
        if data:
            return json.loads(data)
        return None

    async def set(self, key: str, value: Any, ttl: int = 60) -> None:
        await self.redis.set(key, json.dumps(value, default=str), ex=ttl)

    async def invalidate(self, pattern: str) -> None:
        keys = []
        async for key in self.redis.scan_iter(match=pattern):
            keys.append(key)
        if keys:
            await self.redis.delete(*keys)
