import asyncio
import hashlib
import secrets
from datetime import date, datetime, timezone

import pytest
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.batch import Batch
from app.models.code import Code
from app.models.product import Product
from app.models.tenant import Tenant
from app.services.auth import hash_api_key
from app.services.code_generator import generate_codes


@pytest.mark.asyncio
async def test_atomic_double_scan_race(test_engine):
    """Simulate concurrent requests scanning the same code.
    Only one should return 'genuine', the rest should return 'already_used'."""
    sf = async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)

    async with sf() as db_session:
        tenant = Tenant(
            name="Race Test Tenant",
            api_key_hash=hash_api_key("race-test-key"),
            hmac_secret=secrets.token_hex(32),
            code_prefix="RACE",
        )
        db_session.add(tenant)
        await db_session.flush()

        product = Product(tenant_id=tenant.id, name="P", sku="S")
        db_session.add(product)
        await db_session.flush()

        batch = Batch(
            tenant_id=tenant.id,
            product_id=product.id,
            batch_number="B-RACE-001",
            manufacture_date=date(2026, 1, 1),
            quantity=1,
        )
        db_session.add(batch)
        await db_session.flush()

        codes = await generate_codes(db_session, tenant, batch)
        plaintext = codes[0]
        code_hash = hashlib.sha256(plaintext.encode()).hexdigest()

        await db_session.commit()

    async def try_verify():
        """Try to atomically claim the code."""
        async with sf() as s:
            stmt = (
                update(Code)
                .where(Code.code_hash == code_hash, Code.status == "unused")
                .values(
                    status="used",
                    used_at=datetime.now(timezone.utc),
                    used_ip="test",
                )
                .returning(Code.id)
            )
            result = await s.execute(stmt)
            row = result.first()
            await s.commit()
            return row is not None

    # Launch N concurrent attempts
    N = 10
    results = await asyncio.gather(*[try_verify() for _ in range(N)])

    successes = sum(1 for r in results if r)
    failures = N - successes

    assert successes == 1, f"Expected exactly 1 success, got {successes}"
    assert failures == N - 1, f"Expected {N-1} failures, got {failures}"
