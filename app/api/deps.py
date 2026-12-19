from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.tenant import Tenant
from app.services.auth import get_tenant_by_api_key
from app.services.rate_limiter import RateLimiter


async def get_current_tenant(
    x_api_key: str = Header(..., alias="X-API-Key"),
    db: AsyncSession = Depends(get_db),
) -> Tenant:
    tenant = await get_tenant_by_api_key(db, x_api_key)
    if not tenant:
        raise HTTPException(status_code=401, detail="Invalid API key")
    return tenant


async def get_rate_limiter(request: Request) -> RateLimiter:
    redis = request.app.state.redis
    return RateLimiter(redis)


async def check_verify_rate_limit(
    request: Request,
    rate_limiter: RateLimiter = Depends(get_rate_limiter),
) -> None:
    client_ip = request.client.host if request.client else "unknown"
    xff = request.headers.get("x-forwarded-for")
    if xff:
        client_ip = xff.split(",")[0].strip()
    key = f"rate_limit:verify:{client_ip}"
    if await rate_limiter.is_rate_limited(key):
        raise HTTPException(status_code=429, detail="Rate limit exceeded. Try again later.")
