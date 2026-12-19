import asyncio
import hashlib
import secrets
from datetime import date

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import settings
from app.database import Base, get_db
from app.main import app
from app.models.batch import Batch
from app.models.code import Code
from app.models.product import Product
from app.models.tenant import Tenant
from app.services.auth import hash_api_key


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


TEST_DB_URL = settings.DATABASE_URL.replace("/authenticator", "/authenticator_test")


@pytest_asyncio.fixture(scope="session")
async def test_engine():
    engine = create_async_engine(TEST_DB_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest_asyncio.fixture
async def db_session(test_engine):
    session_factory = async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        yield session


@pytest_asyncio.fixture
async def test_tenant(db_session: AsyncSession):
    api_key = "test-admin-api-key-12345"
    tenant = Tenant(
        name="Test Tenant",
        api_key_hash=hash_api_key(api_key),
        hmac_secret=secrets.token_hex(32),
        code_prefix="TEST",
    )
    db_session.add(tenant)
    await db_session.flush()
    await db_session.commit()
    await db_session.refresh(tenant)
    return tenant, api_key


@pytest_asyncio.fixture
async def test_product(db_session: AsyncSession, test_tenant):
    tenant, _ = test_tenant
    product = Product(
        tenant_id=tenant.id,
        name="Test Product",
        sku="TP-001",
        category="Electronics",
    )
    db_session.add(product)
    await db_session.flush()
    await db_session.commit()
    await db_session.refresh(product)
    return product


@pytest_asyncio.fixture
async def test_batch(db_session: AsyncSession, test_tenant, test_product):
    tenant, _ = test_tenant
    batch = Batch(
        tenant_id=tenant.id,
        product_id=test_product.id,
        batch_number="BATCH-001",
        manufacture_date=date(2026, 1, 15),
        quantity=10,
    )
    db_session.add(batch)
    await db_session.flush()
    await db_session.commit()
    await db_session.refresh(batch)
    return batch


@pytest_asyncio.fixture
async def test_code(db_session: AsyncSession, test_tenant, test_batch):
    tenant, _ = test_tenant
    plaintext = f"{tenant.code_prefix}.{secrets.token_urlsafe(16)}"
    code_hash = hashlib.sha256(plaintext.encode()).hexdigest()
    code = Code(
        batch_id=test_batch.id,
        tenant_id=tenant.id,
        code_hash=code_hash,
        status="unused",
    )
    db_session.add(code)
    await db_session.flush()
    await db_session.commit()
    await db_session.refresh(code)
    return code, plaintext


@pytest_asyncio.fixture
async def client(test_engine):
    session_factory = async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)

    async def override_get_db():
        async with session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    app.dependency_overrides[get_db] = override_get_db

    # Mock Redis for tests
    from unittest.mock import AsyncMock
    mock_redis = AsyncMock()
    mock_redis.pipeline.return_value = mock_redis
    mock_redis.zremrangebyscore = AsyncMock()
    mock_redis.zadd = AsyncMock(return_value=1)
    mock_redis.zcard = AsyncMock(return_value=0)
    mock_redis.expire = AsyncMock()
    app.state.redis = mock_redis

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac

    app.dependency_overrides.clear()
