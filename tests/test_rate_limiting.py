import pytest
from unittest.mock import AsyncMock, patch

from httpx import AsyncClient


@pytest.mark.asyncio
async def test_rate_limit_allows_normal_traffic(client: AsyncClient):
    """Requests under the limit should pass."""
    response = await client.post("/verify", json={"code": "TEST.something"})
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_rate_limit_blocks_excessive_traffic(client: AsyncClient):
    """Requests exceeding the limit should get 429."""
    from app.api.deps import check_verify_rate_limit
    from app.services.rate_limiter import RateLimiter

    # Override rate limiter to always return limited
    async def mock_rate_limit(request):
        raise Exception("Rate limited")

    # Patch the rate limiter's is_rate_limited to return True
    original_is_limited = RateLimiter.is_rate_limited

    async def always_limited(self, key):
        return True

    with patch.object(RateLimiter, "is_rate_limited", always_limited):
        response = await client.post("/verify", json={"code": "TEST.something"})
        assert response.status_code == 429
        assert "Rate limit" in response.json()["detail"]
