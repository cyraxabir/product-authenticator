import logging
import sys
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from redis.asyncio import Redis

from app.api.public.verify import router as verify_router
from app.config import settings
from app.database import engine
from app.services.cache import CacheService

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
    stream=sys.stdout,
)
logger = logging.getLogger("authenticator.scan")

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.redis = Redis.from_url(settings.REDIS_URL, decode_responses=True)
    app.state.cache = CacheService(app.state.redis)
    yield
    await app.state.redis.aclose()
    await engine.dispose()


app = FastAPI(
    title="Product Authentication Scan Portal",
    version="1.0.0",
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(verify_router)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled exception: %s", exc)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/", response_class=HTMLResponse)
async def scan_home():
    return FileResponse(str(STATIC_DIR / "scan.html"))


@app.get("/scan")
@app.get("/scan/{rest:path}")
async def scan_prefix_disabled(rest: str = ""):
    raise HTTPException(status_code=404, detail="Not found")


@app.get("/{code:path}", response_class=HTMLResponse)
async def scan_page(code: str):
    return FileResponse(str(STATIC_DIR / "scan.html"))


if __name__ == "__main__":
    uvicorn.run("app.scan_app:app", host="0.0.0.0", port=9000, reload=True)
