import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from slowapi.errors import RateLimitExceeded
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth.router import router as auth_router
from src.chat.router import router as chat_router
from src.compliance.router import router as compliance_router
from src.core.config import settings
from src.core.database import AsyncSessionLocal, Base, engine, get_db
from src.core.media_router import router as media_router
from src.core.observability import configure_json_logging, init_sentry, request_logging_middleware
from src.core.ratelimit import limiter
from src.core.redis_client import close_redis, get_redis
from src.donations.router import router as donations_router, webhooks_router
from src.kyc.router import router as kyc_router
from src.listings.router import router as listings_router
from src.listings.service import expire_stale_listings
from src.moderation.router import router as moderation_router
from src.notifications.router import router as notifications_router
from src.partners.router import admin_partners_router, router as partners_router
from src.seed import seed_database

init_sentry()
logger = configure_json_logging()


async def _expiry_worker() -> None:
    while True:
        try:
            await asyncio.sleep(settings.EXPIRY_CHECK_INTERVAL_SECONDS)
            async with AsyncSessionLocal() as db:
                expired_count = await expire_stale_listings(db)
                if expired_count:
                    logger.info("Auto-expired %d stale surplus food listing(s).", expired_count)
        except asyncio.CancelledError:
            break
        except Exception as exc:
            logger.warning("Expiry worker iteration failed: %s", exc)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if not settings.is_production:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        async with AsyncSessionLocal() as db:
            await seed_database(db)

    expiry_task: asyncio.Task | None = None
    # When REDIS_URL is set, the dedicated ARQ worker runs the 60s expiry cron job.
    if settings.ENABLE_AUTO_EXPIRY_WORKER and not settings.REDIS_URL:
        expiry_task = asyncio.create_task(_expiry_worker())

    try:
        yield
    finally:
        if expiry_task is not None:
            expiry_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await expiry_task
        await close_redis()
        await engine.dispose()


app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    description="DabbaDrop 3-City Food Rescue Modular Monolith (Dehradun, Chandigarh & Bangalore)",
    lifespan=lifespan,
)
app.state.limiter = limiter

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def observability_and_security_middleware(request: Request, call_next):
    response = await request_logging_middleware(request, call_next, logger)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


@app.exception_handler(RateLimitExceeded)
async def rate_limit_handler(_request: Request, exc: RateLimitExceeded):
    return JSONResponse(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        content={"detail": f"Rate limit exceeded: {exc.detail}"},
    )


@app.exception_handler(Exception)
async def global_exception_handler(_request: Request, exc: Exception):
    logger.exception("Unhandled error: %s", exc)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Internal server error"},
    )


app.include_router(auth_router)
app.include_router(kyc_router)
app.include_router(partners_router)
app.include_router(admin_partners_router)
app.include_router(listings_router)
app.include_router(moderation_router)
app.include_router(donations_router)
app.include_router(webhooks_router)
app.include_router(media_router)
app.include_router(chat_router)
app.include_router(notifications_router)
app.include_router(compliance_router)

settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=str(settings.UPLOAD_DIR)), name="uploads")


@app.get("/api/health")
async def health():
    return {"status": "ok", "service": "dabbadrop-api"}


@app.get("/health/live")
async def health_live():
    return {"status": "live", "service": "dabbadrop-api"}


@app.get("/health/ready")
async def health_ready(db: AsyncSession = Depends(get_db)):
    try:
        await db.execute(text("SELECT 1"))
    except Exception as exc:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "unready", "database": "error", "detail": str(exc)},
        )

    redis_status = "skipped"
    if settings.REDIS_URL:
        try:
            redis = await get_redis()
            if redis is not None:
                await redis.ping()
                redis_status = "ok"
        except Exception as exc:
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content={"status": "unready", "database": "ok", "redis": "error", "detail": str(exc)},
            )

    return {"status": "ready", "database": "ok", "redis": redis_status}


FRONTEND_DIST = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
if (FRONTEND_DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIST / "assets")), name="frontend-assets")


@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.get("/", include_in_schema=False)
@app.get("/{full_path:path}", include_in_schema=False)
async def serve_spa(full_path: str = ""):
    if full_path.startswith("api/") or full_path == "api" or full_path.startswith("uploads/"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    index_file = FRONTEND_DIST / "index.html"
    if index_file.is_file():
        return FileResponse(index_file)
    return JSONResponse(
        {
            "service": "DabbaDrop FastAPI Backend",
            "docs": "/docs",
            "health": "/api/health",
            "frontend_dev_url": "http://localhost:5173",
        }
    )
