import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_create_product_requires_auth(client: AsyncClient):
    response = await client.post(
        "/admin/products",
        json={"name": "Widget", "sku": "W-001"},
    )
    assert response.status_code == 422 or response.status_code == 401


@pytest.mark.asyncio
async def test_create_product_with_valid_key(client: AsyncClient, test_tenant):
    tenant, api_key = test_tenant
    response = await client.post(
        "/admin/products",
        json={"name": "Widget", "sku": "W-001", "category": "Tools"},
        headers={"X-API-Key": api_key},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "Widget"
    assert data["sku"] == "W-001"


@pytest.mark.asyncio
async def test_create_product_invalid_key(client: AsyncClient):
    response = await client.post(
        "/admin/products",
        json={"name": "Widget", "sku": "W-001"},
        headers={"X-API-Key": "invalid-key"},
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_create_batch_and_export_csv(client: AsyncClient, test_tenant, test_product):
    tenant, api_key = test_tenant
    response = await client.post(
        "/admin/batches",
        json={
            "product_id": str(test_product.id),
            "batch_number": "B-001",
            "manufacture_date": "2026-01-15",
            "quantity": 5,
        },
        headers={"X-API-Key": api_key},
    )
    assert response.status_code == 200
    # Response should be CSV
    assert "text/csv" in response.headers["content-type"]
    content = response.text
    lines = content.strip().split("\n")
    assert lines[0] == "code"
    assert len(lines) == 6  # header + 5 codes


@pytest.mark.asyncio
async def test_re_export_blocked(client: AsyncClient, test_tenant, test_product):
    tenant, api_key = test_tenant
    # Create batch
    response = await client.post(
        "/admin/batches",
        json={
            "product_id": str(test_product.id),
            "batch_number": "B-002",
            "manufacture_date": "2026-02-01",
            "quantity": 3,
        },
        headers={"X-API-Key": api_key},
    )
    batch_id = response.headers.get("x-batch-id")  # might not be set

    # Try to export again via the export endpoint
    # (batch was already exported via create_batch)
    # We need to get the batch_id from the DB
    from sqlalchemy import select
    from app.models.batch import Batch
    from app.database import async_session_factory

    async with async_session_factory() as db:
        stmt = select(Batch).where(Batch.batch_number == "B-002", Batch.tenant_id == tenant.id)
        result = await db.execute(stmt)
        batch = result.scalar_one_or_none()

    if batch:
        response = await client.get(
            f"/admin/batches/{batch.id}/codes/export",
            headers={"X-API-Key": api_key},
        )
        assert response.status_code == 403


@pytest.mark.asyncio
async def test_batch_stats(client: AsyncClient, test_tenant, test_product, test_code):
    tenant, api_key = test_tenant
    code_obj, plaintext = test_code

    # Scan the code to create stats
    await client.post("/verify", json={"code": plaintext})

    # Get batch stats
    from sqlalchemy import select
    from app.models.batch import Batch
    from app.database import async_session_factory

    async with async_session_factory() as db:
        stmt = select(Batch).where(Batch.tenant_id == tenant.id)
        result = await db.execute(stmt)
        batch = result.scalar_one_or_none()

    if batch:
        response = await client.get(
            f"/admin/batches/{batch.id}/stats",
            headers={"X-API-Key": api_key},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["total_codes"] >= 1
        assert data["genuine"] >= 1
