import io
import logging
import uuid
import zipfile
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select, case, cast, Date
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_tenant
from app.database import get_db
from app.models.batch import Batch
from app.models.code import Code
from app.models.product import Product
from app.models.scan_event import ScanEvent
from app.models.tenant import Tenant
from app.schemas.batch import BatchCreate, BatchStats, ProductCreate, ProductResponse
from app.services.code_generator import codes_to_csv, generate_codes

logger = logging.getLogger("authenticator")

router = APIRouter(prefix="/admin", tags=["admin"])


def _cache_key(tenant_id, prefix, *args):
    return f"cache:{tenant_id}:{prefix}:" + ":".join(str(a) for a in args)


@router.get("/me")
async def verify_key(tenant: Tenant = Depends(get_current_tenant)):
    return {"tenant_id": str(tenant.id), "tenant_name": tenant.name, "code_prefix": tenant.code_prefix}


@router.post("/products", response_model=ProductResponse)
async def create_product(
    data: ProductCreate,
    tenant: Tenant = Depends(get_current_tenant),
    db: AsyncSession = Depends(get_db),
):
    product = Product(
        tenant_id=tenant.id,
        name=data.name,
        sku=data.sku,
        category=data.category,
    )
    db.add(product)
    await db.flush()
    await db.refresh(product)
    return product


@router.get("/products", response_model=list[ProductResponse])
async def list_products(
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=200),
    tenant: Tenant = Depends(get_current_tenant),
    db: AsyncSession = Depends(get_db),
):
    offset = (page - 1) * size
    stmt = select(Product).where(Product.tenant_id == tenant.id).order_by(Product.created_at.desc()).offset(offset).limit(size)
    result = await db.execute(stmt)
    return result.scalars().all()


def _generate_qr_zip(plaintext_codes: list[str], csv_content: str, base_url: str) -> io.BytesIO:
    try:
        import qrcode
    except ImportError:
        raise RuntimeError("qrcode package not installed. Run: pip install qrcode[pil]")

    qr_zip_buf = io.BytesIO()
    with zipfile.ZipFile(qr_zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for code in plaintext_codes:
            scan_url = f"{base_url.rstrip('/')}/{code}"
            img = qrcode.make(scan_url, box_size=10, border=2)
            img_buf = io.BytesIO()
            img.save(img_buf, format="PNG")
            img_buf.seek(0)
            safe_name = code.replace("/", "_").replace("\\", "_")
            zf.writestr(f"{safe_name}.png", img_buf.getvalue())
            img_buf.close()
        zf.writestr("codes.csv", csv_content)
    qr_zip_buf.seek(0)
    return qr_zip_buf


@router.post("/batches")
async def create_batch(
    data: BatchCreate,
    base_url: str = "http://localhost:8000/scan",
    tenant: Tenant = Depends(get_current_tenant),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Product).where(
        Product.id == data.product_id,
        Product.tenant_id == tenant.id,
    )
    result = await db.execute(stmt)
    product = result.scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    prefix = data.code_prefix.strip().upper()
    if not prefix or len(prefix) < 2 or len(prefix) > 16 or not prefix.isalnum():
        raise HTTPException(status_code=400, detail="Code prefix must be 2-16 alphanumeric characters")

    batch = Batch(
        tenant_id=tenant.id,
        product_id=data.product_id,
        batch_number=data.batch_number,
        manufacture_date=data.manufacture_date,
        quantity=data.quantity,
        code_prefix=prefix,
    )
    db.add(batch)
    await db.flush()
    await db.refresh(batch)

    plaintext_codes = await generate_codes(db, tenant, batch, prefix)
    csv_content = codes_to_csv(plaintext_codes)
    batch.codes_exported = True

    try:
        qr_zip_buf = _generate_qr_zip(plaintext_codes, csv_content, base_url)
    except Exception as e:
        logger.exception("QR generation failed")
        raise HTTPException(status_code=500, detail=f"QR generation failed: {e}")

    return StreamingResponse(
        qr_zip_buf,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="batch_{batch.batch_number}_codes_qr.zip"',
            "X-Batch-Id": str(batch.id),
        },
    )


@router.get("/batches")
async def list_batches(
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=200),
    tenant: Tenant = Depends(get_current_tenant),
    db: AsyncSession = Depends(get_db),
):
    offset = (page - 1) * size
    stmt = (
        select(Batch, Product.name.label("product_name"))
        .join(Product, Batch.product_id == Product.id)
        .where(Batch.tenant_id == tenant.id)
        .order_by(Batch.created_at.desc())
        .offset(offset)
        .limit(size)
    )
    result = await db.execute(stmt)
    rows = result.all()

    return [
        {
            "id": str(b.id),
            "batch_number": b.batch_number,
            "product_id": str(b.product_id),
            "product_name": pname,
            "manufacture_date": b.manufacture_date.isoformat(),
            "quantity": b.quantity,
            "codes_exported": b.codes_exported,
            "code_prefix": b.code_prefix,
            "created_at": b.created_at.isoformat() if b.created_at else None,
        }
        for b, pname in rows
    ]


@router.get("/batches/{batch_id}/stats", response_model=BatchStats)
async def batch_stats(
    batch_id: uuid.UUID,
    tenant: Tenant = Depends(get_current_tenant),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Batch).where(Batch.id == batch_id, Batch.tenant_id == tenant.id)
    result = await db.execute(stmt)
    batch = result.scalar_one_or_none()
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")

    stmt = (
        select(Code.status, func.count(Code.id))
        .where(Code.batch_id == batch_id)
        .group_by(Code.status)
    )
    result = await db.execute(stmt)
    status_counts = {row[0]: row[1] for row in result.all()}

    from app.models.scan_event import ScanEvent

    # Count genuine and already_used from scan events linked to batch codes
    stmt = (
        select(ScanEvent.result, func.count(ScanEvent.id))
        .join(Code, ScanEvent.code_id == Code.id)
        .where(Code.batch_id == batch_id)
        .group_by(ScanEvent.result)
    )
    result = await db.execute(stmt)
    scan_counts = {row[0]: row[1] for row in result.all()}

    # Count distinct invalid codes attempted (unique raw_code_hash)
    stmt = (
        select(func.count(func.distinct(ScanEvent.raw_code_hash)))
        .where(ScanEvent.result == "invalid", ScanEvent.raw_code_hash.isnot(None))
    )
    result = await db.execute(stmt)
    invalid_count = result.scalar() or 0

    total_codes = sum(status_counts.values())
    return BatchStats(
        batch_id=batch_id,
        total_codes=total_codes,
        genuine=scan_counts.get("genuine", 0),
        already_used=scan_counts.get("already_used", 0),
        invalid=invalid_count,
    )


@router.get("/sales/timeline")
async def sales_timeline(
    days: int = Query(30, ge=1, le=365),
    tenant: Tenant = Depends(get_current_tenant),
    db: AsyncSession = Depends(get_db),
    request: Request = None,
):
    from fastapi import Request as Req
    cache = request.app.state.cache if request else None
    ck = _cache_key(tenant.id, "timeline", days)

    if cache:
        cached = await cache.get(ck)
        if cached is not None:
            return cached

    since = datetime.now(timezone.utc) - timedelta(days=days)
    stmt = (
        select(
            cast(ScanEvent.scanned_at, Date).label("day"),
            func.count(ScanEvent.id).label("count"),
        )
        .join(Code, ScanEvent.code_id == Code.id)
        .where(Code.tenant_id == tenant.id, ScanEvent.result == "genuine", ScanEvent.scanned_at >= since)
        .group_by(cast(ScanEvent.scanned_at, Date))
        .order_by(cast(ScanEvent.scanned_at, Date))
    )
    result = await db.execute(stmt)
    data = [{"date": str(row.day), "count": row.count} for row in result.all()]

    if cache:
        await cache.set(ck, data, ttl=60)
    return data


@router.get("/sales/by-product")
async def sales_by_product(
    days: int = Query(30, ge=1, le=365),
    tenant: Tenant = Depends(get_current_tenant),
    db: AsyncSession = Depends(get_db),
    request: Request = None,
):
    from fastapi import Request as Req
    cache = request.app.state.cache if request else None
    ck = _cache_key(tenant.id, "by_product", days)

    if cache:
        cached = await cache.get(ck)
        if cached is not None:
            return cached

    since = datetime.now(timezone.utc) - timedelta(days=days)
    stmt = (
        select(
            Product.name.label("product_name"),
            Product.sku.label("product_sku"),
            func.count(ScanEvent.id).label("count"),
        )
        .select_from(ScanEvent)
        .join(Code, ScanEvent.code_id == Code.id)
        .join(Batch, Code.batch_id == Batch.id)
        .join(Product, Batch.product_id == Product.id)
        .where(Code.tenant_id == tenant.id, ScanEvent.result == "genuine", ScanEvent.scanned_at >= since)
        .group_by(Product.name, Product.sku)
        .order_by(func.count(ScanEvent.id).desc())
    )
    result = await db.execute(stmt)
    data = [{"product": row.product_name, "sku": row.product_sku, "count": row.count} for row in result.all()]

    if cache:
        await cache.set(ck, data, ttl=60)
    return data


@router.get("/sales/by-batch")
async def sales_by_batch(
    days: int = Query(30, ge=1, le=365),
    tenant: Tenant = Depends(get_current_tenant),
    db: AsyncSession = Depends(get_db),
    request: Request = None,
):
    from fastapi import Request as Req
    cache = request.app.state.cache if request else None
    ck = _cache_key(tenant.id, "by_batch", days)

    if cache:
        cached = await cache.get(ck)
        if cached is not None:
            return cached

    since = datetime.now(timezone.utc) - timedelta(days=days)
    stmt = (
        select(
            Batch.batch_number.label("batch_number"),
            Product.name.label("product_name"),
            Batch.quantity.label("total_codes"),
            func.count(ScanEvent.id).label("scanned"),
        )
        .select_from(ScanEvent)
        .join(Code, ScanEvent.code_id == Code.id)
        .join(Batch, Code.batch_id == Batch.id)
        .join(Product, Batch.product_id == Product.id)
        .where(Batch.tenant_id == tenant.id, ScanEvent.result == "genuine", ScanEvent.scanned_at >= since)
        .group_by(Batch.batch_number, Product.name, Batch.quantity)
        .order_by(func.count(ScanEvent.id).desc())
    )
    result = await db.execute(stmt)
    data = [
        {
            "batch": row.batch_number,
            "product": row.product_name,
            "total_codes": row.total_codes,
            "scanned": row.scanned,
            "rate": round(row.scanned / row.total_codes * 100, 1) if row.total_codes else 0,
        }
        for row in result.all()
    ]

    if cache:
        await cache.set(ck, data, ttl=60)
    return data


@router.get("/sales/summary")
async def sales_summary(
    tenant: Tenant = Depends(get_current_tenant),
    db: AsyncSession = Depends(get_db),
    request: Request = None,
):
    from fastapi import Request as Req
    cache = request.app.state.cache if request else None
    ck = _cache_key(tenant.id, "summary", "v1")

    if cache:
        cached = await cache.get(ck)
        if cached is not None:
            return cached

    total_products = await db.scalar(select(func.count(Product.id)).where(Product.tenant_id == tenant.id))
    total_batches = await db.scalar(select(func.count(Batch.id)).where(Batch.tenant_id == tenant.id))
    total_codes = await db.scalar(select(func.count(Code.id)).where(Code.tenant_id == tenant.id))
    total_genuine = await db.scalar(
        select(func.count(ScanEvent.id))
        .join(Code, ScanEvent.code_id == Code.id)
        .where(Code.tenant_id == tenant.id, ScanEvent.result == "genuine")
    )

    today = datetime.now(timezone.utc).date()
    today_start = datetime.combine(today, datetime.min.time()).replace(tzinfo=timezone.utc)
    scans_today = await db.scalar(
        select(func.count(ScanEvent.id))
        .join(Code, ScanEvent.code_id == Code.id)
        .where(Code.tenant_id == tenant.id, ScanEvent.result == "genuine", ScanEvent.scanned_at >= today_start)
    )

    last_scan = await db.scalar(
        select(func.max(ScanEvent.scanned_at))
        .join(Code, ScanEvent.code_id == Code.id)
        .where(Code.tenant_id == tenant.id, ScanEvent.result == "genuine")
    )

    data = {
        "total_products": total_products or 0,
        "total_batches": total_batches or 0,
        "total_codes": total_codes or 0,
        "total_verified": total_genuine or 0,
        "verified_today": scans_today or 0,
        "last_scan_at": last_scan.isoformat() if last_scan else None,
        "verification_rate": round((total_genuine or 0) / (total_codes or 1) * 100, 1),
    }

    if cache:
        await cache.set(ck, data, ttl=30)
    return data


@router.get("/sales/recent")
async def recent_scans(
    limit: int = Query(20, ge=1, le=100),
    tenant: Tenant = Depends(get_current_tenant),
    db: AsyncSession = Depends(get_db),
):
    stmt = (
        select(
            ScanEvent.scanned_at,
            ScanEvent.ip_address,
            Product.name.label("product_name"),
            Batch.batch_number.label("batch_number"),
        )
        .join(Code, ScanEvent.code_id == Code.id)
        .join(Batch, Code.batch_id == Batch.id)
        .join(Product, Batch.product_id == Product.id)
        .where(
            Code.tenant_id == tenant.id,
            ScanEvent.result == "genuine",
        )
        .order_by(ScanEvent.scanned_at.desc())
        .limit(limit)
    )
    result = await db.execute(stmt)
    rows = result.all()

    return [
        {
            "time": row.scanned_at.isoformat(),
            "product": row.product_name,
            "batch": row.batch_number,
            "ip": row.ip_address,
        }
        for row in rows
    ]
