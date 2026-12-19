import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_verify_genuine(client: AsyncClient, test_tenant, test_code):
    tenant, api_key = test_tenant
    code_obj, plaintext = test_code

    response = await client.post("/verify", json={"code": plaintext})
    assert response.status_code == 200
    data = response.json()
    assert data["result"] == "genuine"
    assert "product" in data
    assert "batch" in data


@pytest.mark.asyncio
async def test_verify_already_used(client: AsyncClient, test_tenant, test_code):
    tenant, api_key = test_tenant
    code_obj, plaintext = test_code

    # First scan
    response = await client.post("/verify", json={"code": plaintext})
    assert response.status_code == 200
    assert response.json()["result"] == "genuine"

    # Second scan
    response = await client.post("/verify", json={"code": plaintext})
    assert response.status_code == 200
    data = response.json()
    assert data["result"] == "already_used"
    assert "first_scanned_at" in data


@pytest.mark.asyncio
async def test_verify_invalid(client: AsyncClient):
    response = await client.post("/verify", json={"code": "INVALID.nonexistent"})
    assert response.status_code == 200
    data = response.json()
    assert data["result"] == "invalid"


@pytest.mark.asyncio
async def test_scan_events_written(client: AsyncClient, test_tenant, test_code, db_session):
    from sqlalchemy import select
    from app.models.scan_event import ScanEvent

    tenant, api_key = test_tenant
    code_obj, plaintext = test_code

    # Genuine scan
    await client.post("/verify", json={"code": plaintext})
    stmt = select(ScanEvent).where(ScanEvent.result == "genuine")
    result = await db_session.execute(stmt)
    events = result.scalars().all()
    assert len(events) >= 1

    # Already used scan
    await client.post("/verify", json={"code": plaintext})
    stmt = select(ScanEvent).where(ScanEvent.result == "already_used")
    result = await db_session.execute(stmt)
    events = result.scalars().all()
    assert len(events) >= 1

    # Invalid scan
    await client.post("/verify", json={"code": "INVALID.bad"})
    stmt = select(ScanEvent).where(ScanEvent.result == "invalid")
    result = await db_session.execute(stmt)
    events = result.scalars().all()
    assert len(events) >= 1
