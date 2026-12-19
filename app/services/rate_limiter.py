import time

from redis.asyncio import Redis

from app.config import settings


class RateLimiter:
    def __init__(self, redis: Redis):
        self.redis = redis
        self.max_requests = settings.RATE_LIMIT_PER_MINUTE
        self.window_seconds = 60

    async def is_rate_limited(self, key: str) -> bool:
        now = time.time()
        window_start = now - self.window_seconds
        pipe = self.redis.pipeline()
        pipe.zremrangebyscore(key, 0, window_start)
        pipe.zadd(key, {str(now): now})
        pipe.zcard(key)
        pipe.expire(key, self.window_seconds)
        results = await pipe.execute()
        request_count = results[2]
        return request_count > self.max_requests

    async def get_usage(self, key: str) -> int:
        now = time.time()
        window_start = now - self.window_seconds
        await self.redis.zremrangebyscore(key, 0, window_start)
        return await self.redis.zcard(key)
