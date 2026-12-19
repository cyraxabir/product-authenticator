import hashlib
import secrets

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.code import Code
from app.models.tenant import Tenant
from app.services.auth import hash_api_key
from app.services.code_generator import codes_to_csv, generate_codes
from app.models.batch import Batch
from app.models.product import Product
from datetime import date


@pytest.mark.asyncio
async def test_code_generation_uniqueness(db_session: AsyncSession):
    tenant = Tenant(
        name="Gen Test Tenant",
        api_key_hash=hash_api_key("gen-test-key"),
        hmac_secret=secrets.token_hex(32),
        code_prefix="GEN",
    )
    db_session.add(tenant)
    await db_session.flush()

    product = Product(tenant_id=tenant.id, name="P", sku="S")
    db_session.add(product)
    await db_session.flush()

    batch = Batch(
        tenant_id=tenant.id,
        product_id=product.id,
        batch_number="B-GEN-001",
        manufacture_date=date(2026, 1, 1),
        quantity=100,
    )
    db_session.add(batch)
    await db_session.flush()

    codes = await generate_codes(db_session, tenant, batch)

    assert len(codes) == 100

    # All codes unique
    assert len(set(codes)) == 100

    # All codes start with prefix
    for code in codes:
        assert code.startswith("GEN."), f"Code {code} missing prefix"


@pytest.mark.asyncio
async def test_code_format(db_session: AsyncSession):
    tenant = Tenant(
        name="Fmt Test Tenant",
        api_key_hash=hash_api_key("fmt-test-key"),
        hmac_secret=secrets.token_hex(32),
        code_prefix="FMT",
    )
    db_session.add(tenant)
    await db_session.flush()

    product = Product(tenant_id=tenant.id, name="P", sku="S")
    db_session.add(product)
    await db_session.flush()

    batch = Batch(
        tenant_id=tenant.id,
        product_id=product.id,
        batch_number="B-FMT-001",
        manufacture_date=date(2026, 1, 1),
        quantity=5,
    )
    db_session.add(batch)
    await db_session.flush()

    codes = await generate_codes(db_session, tenant, batch)

    for code in codes:
        parts = code.split(".", 1)
        assert len(parts) == 2, f"Code {code} doesn't match PREFIX.TOKEN format"
        assert parts[0] == "FMT"
        assert len(parts[1]) > 0


@pytest.mark.asyncio
async def test_code_hash_stored_correctly(db_session: AsyncSession):
    tenant = Tenant(
        name="Hash Test Tenant",
        api_key_hash=hash_api_key("hash-test-key"),
        hmac_secret=secrets.token_hex(32),
        code_prefix="HSH",
    )
    db_session.add(tenant)
    await db_session.flush()

    product = Product(tenant_id=tenant.id, name="P", sku="S")
    db_session.add(product)
    await db_session.flush()

    batch = Batch(
        tenant_id=tenant.id,
        product_id=product.id,
        batch_number="B-HSH-001",
        manufacture_date=date(2026, 1, 1),
        quantity=3,
    )
    db_session.add(batch)
    await db_session.flush()

    codes = await generate_codes(db_session, tenant, batch)

    # Verify hashes in DB match SHA-256 of plaintext
    from sqlalchemy import select
    stmt = select(Code).where(Code.batch_id == batch.id)
    result = await db_session.execute(stmt)
    db_codes = result.scalars().all()

    for plaintext, db_code in zip(codes, db_codes):
        expected_hash = hashlib.sha256(plaintext.encode()).hexdigest()
        assert db_code.code_hash == expected_hash


@pytest.mark.asyncio
async def test_csv_export():
    codes = ["TEST.abc123", "TEST.def456", "TEST.ghi789"]
    csv = codes_to_csv(codes)
    lines = csv.strip().split("\n")
    assert lines[0] == "code"
    assert len(lines) == 4  # header + 3 codes
    assert "TEST.abc123" in csv
