import os
from typing import AsyncGenerator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings
from app.core.database import get_db
from app.core.rate_limit import auth_rate_limiter, otp_rate_limiter, scan_rate_limiter
from app.main import app
from app.models import Base


@pytest.fixture(autouse=True)
def _force_log_email_transport(monkeypatch):
    # Prevent tests from attempting live SMTP connections when local .env enables SMTP
    monkeypatch.setattr(settings, "EMAIL_TRANSPORT", "log")


@pytest.fixture(autouse=True)
def _reset_rate_limiters():
    scan_rate_limiter.reset()
    auth_rate_limiter.reset()
    otp_rate_limiter.reset()
    yield
    scan_rate_limiter.reset()
    auth_rate_limiter.reset()
    otp_rate_limiter.reset()


@pytest_asyncio.fixture
async def db_session(tmp_path) -> AsyncGenerator[AsyncSession, None]:
    db_url = os.environ.get("TEST_DATABASE_URL")
    if not db_url:
        db_file = tmp_path / "test_mealpass.db"
        db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"

    engine = create_async_engine(db_url, future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
    )

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        async with session_factory() as session:
            try:
                yield session
            except Exception:
                await session.rollback()
                raise
            finally:
                await session.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        async with session_factory() as session:
            yield session
    finally:
        app.dependency_overrides.clear()
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
        await engine.dispose()


@pytest_asyncio.fixture
async def async_client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client
