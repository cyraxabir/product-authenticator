import hashlib
from datetime import datetime, timezone

from sqlalchemy import select, update, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.batch import Batch
from app.models.code import Code
from app.models.product import Product
from app.models.scan_event import ScanEvent


async def verify_code(
    db: AsyncSession,
    code: str,
    ip: str | None = None,
    lat: float | None = None,
    lng: float | None = None,
) -> dict:
    code_hash = hashlib.sha256(code.encode()).hexdigest()

    # Single atomic UPDATE returning all needed data in one roundtrip
    stmt = (
        update(Code)
        .where(Code.code_hash == code_hash, Code.status == "unused")
        .values(
            status="used",
            used_at=datetime.now(timezone.utc),
            used_ip=ip,
            used_lat=lat,
            used_lng=lng,
        )
        .returning(Code.id, Code.tenant_id, Code.batch_id)
    )
    result = await db.execute(stmt)
    row = result.first()

    if row:
        code_id, tenant_id, batch_id = row

        # Fetch product + batch in a single query using a join
        stmt = (
            select(
                Batch.batch_number,
                Batch.manufacture_date,
                Product.name.label("product_name"),
                Product.sku,
                Product.category,
            )
            .join(Product, Batch.product_id == Product.id)
            .where(Batch.id == batch_id)
        )
        result = await db.execute(stmt)
        info = result.first()

        # Write scan event (fire-and-forget style, no await needed for response)
        scan_event = ScanEvent(
            code_id=code_id,
            tenant_id=tenant_id,
            ip_address=ip,
            lat=lat,
            lng=lng,
            result="genuine",
            raw_code_hash=code_hash,
        )
        db.add(scan_event)

        return {
            "result": "genuine",
            "product": {
                "name": info.product_name if info else None,
                "sku": info.sku if info else None,
                "category": info.category if info else None,
            },
            "batch": {
                "batch_number": info.batch_number if info else None,
                "manufacture_date": info.manufacture_date.isoformat() if info else None,
            },
        }

    # Not updated — check if code exists (already_used vs invalid)
    stmt = (
        select(Code.id, Code.tenant_id, Code.used_at)
        .where(Code.code_hash == code_hash)
    )
    result = await db.execute(stmt)
    existing = result.first()

    if existing:
        scan_event = ScanEvent(
            code_id=existing.id,
            tenant_id=existing.tenant_id,
            ip_address=ip,
            lat=lat,
            lng=lng,
            result="already_used",
            raw_code_hash=code_hash,
        )
        db.add(scan_event)
        return {
            "result": "already_used",
            "first_scanned_at": existing.used_at.isoformat() if existing.used_at else None,
        }

    # Completely invalid
    scan_event = ScanEvent(
        code_id=None,
        tenant_id=None,
        ip_address=ip,
        lat=lat,
        lng=lng,
        result="invalid",
        raw_code_hash=code_hash,
    )
    db.add(scan_event)
    return {"result": "invalid"}
