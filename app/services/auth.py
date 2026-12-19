import secrets

import bcrypt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.tenant import Tenant


def hash_api_key(api_key: str) -> str:
    return bcrypt.hashpw(api_key.encode(), bcrypt.gensalt()).decode()


def verify_api_key(api_key: str, api_key_hash: str) -> bool:
    return bcrypt.checkpw(api_key.encode(), api_key_hash.encode())


def generate_api_key() -> str:
    return secrets.token_urlsafe(32)


async def get_tenant_by_api_key(db: AsyncSession, api_key: str) -> Tenant | None:
    stmt = select(Tenant)
    result = await db.execute(stmt)
    tenants = result.scalars().all()
    for tenant in tenants:
        if verify_api_key(api_key, tenant.api_key_hash):
            return tenant
    return None
