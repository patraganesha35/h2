import asyncio
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.api.v1.api import api_router
from app.core.config import settings
from app.core.cors import setup_cors
from app.core.database import (
    AsyncSessionLocal,
    check_database_connection,
    ensure_local_sqlite_schema,
)
from app.core.exceptions import register_exception_handlers
from app.core.logging import get_logger, setup_logging

setup_logging()
logger = get_logger("mealpass.main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    violations = settings.validate_runtime_security()
    if violations:
        for v in violations:
            logger.critical(f"Security configuration violation: {v}")
        if settings.ENVIRONMENT.strip().lower() in {"production", "staging"}:
            raise RuntimeError(
                "Refusing to start MealPass API with unsafe runtime configuration: "
                + "; ".join(violations)
            )

    logger.info(f"Starting {settings.PROJECT_NAME} v{settings.VERSION} [{settings.ENVIRONMENT}]")
    if (
        settings.ENVIRONMENT.strip().lower() == "development"
        and settings.async_database_url.strip().lower().startswith("sqlite")
    ):
        await ensure_local_sqlite_schema()
        from app.cli_seed import seed_local_demo_data

        async with AsyncSessionLocal() as seed_db:
            await seed_local_demo_data(seed_db, only_if_empty=True)

    db_ok = await check_database_connection()
    if db_ok:
        logger.info("PostgreSQL database connection verified successfully.")
    else:
        logger.warning("PostgreSQL database connection check failed at startup (is database running?).")

    scheduler_task: asyncio.Task | None = None
    if settings.ENABLE_BACKGROUND_SCHEDULER and db_ok:
        from app.worker import scheduler_loop

        scheduler_task = asyncio.create_task(scheduler_loop(300))

    yield

    if scheduler_task is not None:
        scheduler_task.cancel()
        with suppress(asyncio.CancelledError):
            await scheduler_task
    logger.info(f"Shutting down {settings.PROJECT_NAME}")


_is_prod = settings.ENVIRONMENT.strip().lower() == "production"
_enable_docs = not _is_prod or settings.ALLOW_SWAGGER_DOCS_IN_PRODUCTION

app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    openapi_url=f"{settings.API_V1_STR}/openapi.json" if _enable_docs else None,
    docs_url=f"{settings.API_V1_STR}/docs" if _enable_docs else None,
    redoc_url=f"{settings.API_V1_STR}/redoc" if _enable_docs else None,
    lifespan=lifespan,
)


@app.middleware("http")
async def security_headers_and_request_id(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or uuid4().hex
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(self), microphone=(), geolocation=()"
    if settings.ENVIRONMENT.strip().lower() != "development":
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    if request.url.path.startswith(f"{settings.API_V1_STR}/auth"):
        response.headers["Cache-Control"] = "no-store"
        response.headers["Pragma"] = "no-cache"
    return response


# Configure CORS
setup_cors(app)

# Register Centralized Exception Handlers
register_exception_handlers(app)

# Mount API Routers
app.include_router(api_router, prefix=settings.API_V1_STR)

# Mount local uploaded media directory
upload_root = Path(settings.UPLOAD_DIR)
upload_root.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=str(upload_root)), name="uploads")


@app.get("/", include_in_schema=False)
async def root_redirect():
    """Root metadata response."""
    return {
        "project": settings.PROJECT_NAME,
        "version": settings.VERSION,
        "docs": f"{settings.API_V1_STR}/docs" if _enable_docs else None,
        "health": f"{settings.API_V1_STR}/health",
    }


@app.get("/health", include_in_schema=False)
async def top_level_health():
    """Convenience redirect to API v1 health endpoint."""
    return RedirectResponse(url=f"{settings.API_V1_STR}/health")
