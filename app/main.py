import logging
import sys
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from redis.asyncio import Redis
from sqlalchemy import select

from app.api.admin.products import router as admin_router
from app.api.public.verify import router as verify_router
from app.config import settings
from app.database import async_session_factory, engine, Base
from app.models.tenant import Tenant
from app.services.auth import hash_api_key
from app.services.cache import CacheService

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
    stream=sys.stdout,
)
logger = logging.getLogger("authenticator")

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.redis = Redis.from_url(settings.REDIS_URL, decode_responses=True)
    app.state.cache = CacheService(app.state.redis)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    if settings.BOOTSTRAP_ADMIN_API_KEY:
        async with async_session_factory() as db:
            stmt = select(Tenant).where(Tenant.code_prefix == settings.BOOTSTRAP_TENANT_PREFIX)
            result = await db.execute(stmt)
            existing = result.scalar_one_or_none()
            if not existing:
                api_key_hash = hash_api_key(settings.BOOTSTRAP_ADMIN_API_KEY)
                import secrets as _secrets
                tenant = Tenant(
                    name=settings.BOOTSTRAP_TENANT_NAME,
                    api_key_hash=api_key_hash,
                    hmac_secret=_secrets.token_hex(32),
                    code_prefix=settings.BOOTSTRAP_TENANT_PREFIX,
                )
                db.add(tenant)
                await db.commit()
                logger.info("Bootstrapped tenant: %s (prefix=%s)", settings.BOOTSTRAP_TENANT_NAME, settings.BOOTSTRAP_TENANT_PREFIX)

    yield

    await app.state.redis.aclose()
    await engine.dispose()


app = FastAPI(
    title="Product Authentication API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(admin_router)
app.include_router(verify_router)

# Mount static files
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled exception: %s", exc)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/", response_class=HTMLResponse)
async def admin_panel():
    return FileResponse(str(STATIC_DIR / "admin.html"))


@app.get("/admin", response_class=HTMLResponse)
async def admin_panel_alt():
    return FileResponse(str(STATIC_DIR / "admin.html"))


@app.get("/scan/{code:path}", response_class=HTMLResponse)
async def scan_page(code: str):
    return FileResponse(str(STATIC_DIR / "scan.html"))


@app.get("/scan", response_class=HTMLResponse)
async def scan_page_no_code():
    return FileResponse(str(STATIC_DIR / "scan.html"))


if __name__ == "__main__":
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
