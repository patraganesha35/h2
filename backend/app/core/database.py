from typing import AsyncGenerator
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from app.core.config import settings
from app.core.logging import get_logger
from app.core.tenancy import clear_rls_context

logger = get_logger(__name__)

_db_url = settings.async_database_url
_is_sqlite = _db_url.strip().lower().startswith("sqlite")

# SQLAlchemy 2.0 async engine (supports PostgreSQL pooling or zero-config local SQLite dev)
if _is_sqlite:
    engine = create_async_engine(
        _db_url,
        echo=False,
        future=True,
        connect_args={"check_same_thread": False},
    )
else:
    engine = create_async_engine(
        _db_url,
        echo=False,
        future=True,
        pool_pre_ping=True,
        pool_size=10,
        max_overflow=20,
    )

# Async session factory
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
)


async def ensure_local_sqlite_schema() -> None:
    """Create tables automatically and backfill missing columns in local SQLite mode."""
    if not _is_sqlite:
        return
    from app.models import Base

    def _sync_missing_sqlite_columns(sync_conn) -> None:
        migrations = {
            "users": [
                ("account_type", "VARCHAR(32) NOT NULL DEFAULT 'STUDENT'"),
            ],
            "password_reset_tokens": [
                ("otp_salt", "VARCHAR(64)"),
                ("attempt_count", "INTEGER NOT NULL DEFAULT 0"),
                ("max_attempts", "INTEGER NOT NULL DEFAULT 5"),
                ("resend_available_at", "DATETIME"),
                ("invalidated_at", "DATETIME"),
            ],
        }
        for table_name, columns in migrations.items():
            rows = sync_conn.execute(text(f"PRAGMA table_info({table_name})")).fetchall()
            existing_cols = {r[1] for r in rows}
            for col_name, col_def in columns:
                if col_name not in existing_cols:
                    sync_conn.execute(
                        text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_def}")
                    )

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.run_sync(_sync_missing_sqlite_columns)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Dependency for providing database session to endpoints."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        finally:
            clear_rls_context(session)
            await session.close()


async def check_database_connection() -> bool:
    """Utility to test database connectivity asynchronously."""
    try:
        async with engine.connect() as conn:
            result = await conn.execute(text("SELECT 1"))
            scalar = result.scalar()
            return scalar == 1
    except Exception as exc:
        logger.warning(f"Database connection check failed: {exc}")
        return False
