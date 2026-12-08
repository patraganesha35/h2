import os
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.security import hash_password
from app.core.tenancy import (
    BYPASS_RLS_KEY,
    RLS_USER_ID_KEY,
    TENANT_HOTEL_ID_KEY,
    _restore_rls_context_on_begin,
    clear_rls_context,
    get_active_tenant_id,
    set_rls_bypass,
    set_tenant_context,
    set_user_rls_context,
)
from app.models import Base
from app.models.hotel import (
    Hotel,
    HotelInvitation,
    HotelMembership,
    HotelRole,
    HotelStatus,
    InvitationStatus,
)
from app.models.tenant import (
    MealPlan,
    Subscription,
    SubscriptionStatus,
)
from app.models.user import User
from app.services import credit_service

_TEST_DB_URL = os.environ.get("TEST_DATABASE_URL", "")
_HAS_POSTGRES_TEST_DB = _TEST_DB_URL.strip().lower().startswith("postgresql")

# All 22 tenant-isolated tables that enforce PostgreSQL RLS in migrations 0003-0008
_HOTEL_SCOPED_RLS_TABLES = [
    "meal_plans",
    "menus",
    "subscriptions",
    "attendance_records",
    "payments",
    "hotel_invitations",
    "audit_logs",
    "meal_types",
    "food_items",
    "menu_items",
    "meal_selections",
    "payment_orders",
    "refunds",
    "credit_accounts",
    "credit_transactions",
    "meal_reservations",
    "meal_cancellations",
    "hotel_closures",
    "hotel_qr_codes",
    "meal_service_controls",
    "generated_reports",
]


def test_alembic_env_registers_all_37_model_tables():
    """Verify alembic/env.py target_metadata includes all 37 tables (including notification & platform)."""
    from pathlib import Path

    # Import all model modules just as alembic/env.py does
    import app.models.user  # noqa: F401
    import app.models.hotel  # noqa: F401
    import app.models.auth  # noqa: F401
    import app.models.tenant  # noqa: F401
    import app.models.notification  # noqa: F401
    import app.models.platform  # noqa: F401

    env_path = Path(__file__).resolve().parents[1] / "alembic" / "env.py"
    env_source = env_path.read_text(encoding="utf-8")
    assert "import app.models.notification" in env_source
    assert "import app.models.platform" in env_source
    assert "String(128)" in env_source
    assert "ALTER TABLE alembic_version ALTER COLUMN version_num TYPE VARCHAR(128)" in env_source
    assert len(Base.metadata.tables) == 37
    expected_phase10_11 = {
        "notifications",
        "notification_deliveries",
        "push_subscriptions",
        "background_job_runs",
        "generated_reports",
        "platform_plans",
        "hotel_platform_subscriptions",
        "platform_invoice_payments",
    }
    assert expected_phase10_11.issubset(set(Base.metadata.tables.keys()))


def test_after_begin_restores_rls_context_on_postgresql_and_skips_nested_or_cleared():
    """
    Verify `_restore_rls_context_on_begin` issues transaction-local `set_config(..., true)`
    when a new top-level PostgreSQL transaction starts, skips nested savepoints,
    and does nothing after `clear_rls_context`.
    """
    hotel_id = uuid4()
    user_id = uuid4()
    fake_conn = MagicMock()
    fake_conn.dialect.name = "postgresql"

    fake_session = SimpleNamespace(
        info={
            TENANT_HOTEL_ID_KEY: hotel_id,
            RLS_USER_ID_KEY: user_id,
            BYPASS_RLS_KEY: False,
        }
    )

    # Top-level transaction restores all three settings
    _restore_rls_context_on_begin(
        fake_session,  # type: ignore[arg-type]
        SimpleNamespace(nested=False),  # type: ignore[arg-type]
        fake_conn,
    )
    assert fake_conn.execute.call_count == 1
    sql_text = str(fake_conn.execute.call_args.args[0])
    params = fake_conn.execute.call_args.args[1]
    assert "set_config('app.bypass_rls', :bypass_rls, true)" in sql_text
    assert "set_config('app.current_hotel_id', :hotel_id, true)" in sql_text
    assert "set_config('app.current_user_id', :user_id, true)" in sql_text
    assert params == {
        "bypass_rls": "off",
        "hotel_id": str(hotel_id),
        "user_id": str(user_id),
    }

    # Nested savepoint must not emit duplicate set_config
    fake_conn.execute.reset_mock()
    _restore_rls_context_on_begin(
        fake_session,  # type: ignore[arg-type]
        SimpleNamespace(nested=True),  # type: ignore[arg-type]
        fake_conn,
    )
    fake_conn.execute.assert_not_called()

    # Non-PostgreSQL dialect (e.g. SQLite) must be a no-op
    fake_sqlite_conn = MagicMock()
    fake_sqlite_conn.dialect.name = "sqlite"
    _restore_rls_context_on_begin(
        fake_session,  # type: ignore[arg-type]
        SimpleNamespace(nested=False),  # type: ignore[arg-type]
        fake_sqlite_conn,
    )
    fake_sqlite_conn.execute.assert_not_called()

    # Clearing context prevents leakage to any future transaction
    clear_rls_context(fake_session)  # type: ignore[arg-type]
    fake_conn.execute.reset_mock()
    _restore_rls_context_on_begin(
        fake_session,  # type: ignore[arg-type]
        SimpleNamespace(nested=False),  # type: ignore[arg-type]
        fake_conn,
    )
    fake_conn.execute.assert_not_called()


@pytest.mark.asyncio
async def test_tenancy_helpers_apply_in_active_tx_and_restore_on_commit_and_refresh(
    db_session: AsyncSession,
):
    """
    Verify:
    1. When already inside a PostgreSQL transaction, `set_tenant_context`, `set_user_rls_context`,
       and `set_rls_bypass` immediately emit `set_config(..., true)` on `db.execute`.
    2. SQLAlchemy's real `after_begin` lifecycle fires on initial query, after `commit()`,
       and during `db.refresh()`, keeping RLS context intact across commits until `clear_rls_context`.
    """
    from unittest.mock import AsyncMock
    from sqlalchemy import event
    from sqlalchemy.orm import Session
    from app.core import tenancy as tenancy_mod

    hotel_id = uuid4()
    user_id = uuid4()

    # 1. Verify active-transaction immediate application on a PostgreSQL AsyncSession mock
    pg_db = AsyncMock(spec=AsyncSession)
    pg_db.info = {}
    pg_db.get_bind.return_value = SimpleNamespace(dialect=SimpleNamespace(name="postgresql"))
    pg_db.in_transaction.return_value = True

    await set_user_rls_context(pg_db, user_id)
    await set_tenant_context(pg_db, hotel_id)
    assert pg_db.execute.await_count == 2
    last_params = pg_db.execute.await_args.args[1]
    assert last_params == {
        "bypass_rls": "off",
        "hotel_id": str(hotel_id),
        "user_id": str(user_id),
    }

    await set_rls_bypass(pg_db, True)
    assert pg_db.execute.await_args.args[1]["bypass_rls"] == "on"

    # 2. Verify real Session.after_begin fires across commit() and db.refresh()
    begin_calls: list[dict] = []

    def _spy_after_begin(session, transaction, connection):
        if not transaction.nested and tenancy_mod._has_rls_context(session.info):
            begin_calls.append(tenancy_mod._rls_params_from_info(session.info))

    event.listen(Session, "after_begin", _spy_after_begin)
    try:
        await set_user_rls_context(db_session, user_id)
        await set_tenant_context(db_session, hotel_id)

        user = User(
            full_name="RLS Lifecycle User",
            email=f"rls.lifecycle.{uuid4().hex[:6]}@mealpass.edu",
            phone_number=f"+9199{uuid4().int % 10**8:08d}",
            hashed_password=hash_password("StrongPass123"),
            is_active=True,
        )
        db_session.add(user)
        await db_session.commit()
        await db_session.refresh(user)
        await db_session.execute(select(User).where(User.id == user.id))

        # At least 2 top-level transactions: initial insert+commit, and post-commit refresh
        assert len(begin_calls) >= 2
        assert all(
            c == {"bypass_rls": "off", "hotel_id": str(hotel_id), "user_id": str(user_id)}
            for c in begin_calls
        )

        clear_rls_context(db_session)
        assert get_active_tenant_id(db_session) is None
        assert BYPASS_RLS_KEY not in db_session.info
        assert RLS_USER_ID_KEY not in db_session.info
    finally:
        event.remove(Session, "after_begin", _spy_after_begin)


@pytest.mark.asyncio
async def test_get_credit_account_detail_sets_and_locks_rls_context(db_session: AsyncSession):
    """
    Verify `get_credit_account_detail` handles student cross-hotel lookup safely:
    - Enables bypass only to resolve the student's own Subscription, then locks
      tenant context to `subscription.hotel_id` (`bypass_rls=False`).
    - Rejects another student's access with 404 and resets `bypass_rls=False`.
    - Works post-commit when credit account initialization/expiry commits mid-call.
    """
    student_a = User(
        full_name="Student A",
        email="rls.credit.a@mealpass.edu",
        phone_number="+919811110001",
        hashed_password=hash_password("StrongPass123"),
        is_active=True,
    )
    student_b = User(
        full_name="Student B",
        email="rls.credit.b@mealpass.edu",
        phone_number="+919811110002",
        hashed_password=hash_password("StrongPass123"),
        is_active=True,
    )
    hotel_a = Hotel(name="RLS Mess A", slug=f"rls-mess-a-{uuid4().hex[:6]}", status=HotelStatus.APPROVED)
    hotel_b = Hotel(name="RLS Mess B", slug=f"rls-mess-b-{uuid4().hex[:6]}", status=HotelStatus.APPROVED)
    db_session.add_all([student_a, student_b, hotel_a, hotel_b])
    await db_session.flush()

    plan_a = MealPlan(hotel_id=hotel_a.id, name="Plan A", price_paise=150000, included_credits=15)
    plan_b = MealPlan(hotel_id=hotel_b.id, name="Plan B", price_paise=200000, included_credits=20)
    db_session.add_all([plan_a, plan_b])
    await db_session.flush()

    now = datetime.now(timezone.utc)
    sub_a = Subscription(
        hotel_id=hotel_a.id,
        student_user_id=student_a.id,
        meal_plan_id=plan_a.id,
        status=SubscriptionStatus.ACTIVE.value,
        total_credits=15,
        meals_remaining=15,
        credits_issued=False,
        amount_paise=150000,
        starts_at=now - timedelta(days=1),
        ends_at=now + timedelta(days=29),
    )
    sub_b = Subscription(
        hotel_id=hotel_b.id,
        student_user_id=student_b.id,
        meal_plan_id=plan_b.id,
        status=SubscriptionStatus.ACTIVE.value,
        total_credits=20,
        meals_remaining=20,
        credits_issued=True,
        amount_paise=200000,
        starts_at=now - timedelta(days=1),
        ends_at=now + timedelta(days=29),
    )
    db_session.add_all([sub_a, sub_b])
    await db_session.commit()

    # Clear context so session starts with no hotel context, matching GET /credits/accounts/{id}
    clear_rls_context(db_session)
    detail = await credit_service.get_credit_account_detail(
        db_session,
        sub_a.id,
        student_user=student_a,
    )
    assert detail.account.subscription_id == sub_a.id
    assert detail.account.current_balance == 15
    assert len(detail.transactions) == 1
    assert get_active_tenant_id(db_session) == hotel_a.id
    assert db_session.info.get(BYPASS_RLS_KEY) is False

    # Student B cannot view Student A's subscription, and bypass_rls must be reset to False
    clear_rls_context(db_session)
    with pytest.raises(HTTPException) as exc_info:
        await credit_service.get_credit_account_detail(
            db_session,
            sub_a.id,
            student_user=student_b,
        )
    assert exc_info.value.status_code == 404
    assert db_session.info.get(BYPASS_RLS_KEY) is False


@pytest.mark.skipif(
    not _HAS_POSTGRES_TEST_DB,
    reason="Requires TEST_DATABASE_URL pointing to PostgreSQL to verify real PostgreSQL RLS policies",
)
@pytest.mark.asyncio
async def test_live_postgresql_rls_post_commit_refresh_isolation_and_pool_safety():
    """
    Live PostgreSQL integration test verifying:
    1. `ENABLE ROW LEVEL SECURITY` + `FORCE ROW LEVEL SECURITY` isolation across hotels.
    2. Queries before and after `commit()`.
    3. `db.refresh()` after `commit()` on RLS-protected tables.
    4. No tenant leakage across pooled connections / fresh sessions.
    5. `get_credit_account_detail` under real PostgreSQL `FORCE ROW LEVEL SECURITY`.
    """
    schema_name = f"test_rls_{uuid4().hex[:10]}"
    admin_engine = create_async_engine(_TEST_DB_URL, future=True)
    rls_role: str | None = None
    db_name: str | None = None

    # Create an isolated temporary schema inside TEST_DATABASE_URL without touching public
    async with admin_engine.begin() as conn:
        role_row = (
            await conn.execute(
                text(
                    "SELECT current_database(), rolsuper, rolbypassrls "
                    "FROM pg_roles WHERE rolname = current_user"
                )
            )
        ).one()
        db_name, is_superuser, has_bypassrls = role_row[0], bool(role_row[1]), bool(role_row[2])

        await conn.execute(text(f"CREATE SCHEMA {schema_name}"))
        await conn.execute(text(f"SET LOCAL search_path TO {schema_name}"))
        await conn.run_sync(Base.metadata.create_all)
        for table in _HOTEL_SCOPED_RLS_TABLES:
            await conn.execute(text(f"ALTER TABLE {schema_name}.{table} ENABLE ROW LEVEL SECURITY"))
            await conn.execute(text(f"ALTER TABLE {schema_name}.{table} FORCE ROW LEVEL SECURITY"))
            await conn.execute(
                text(
                    f"""
                    CREATE POLICY tenant_isolation_{table} ON {schema_name}.{table}
                    USING (
                        current_setting('app.bypass_rls', true) = 'on'
                        OR hotel_id = NULLIF(current_setting('app.current_hotel_id', true), '')::uuid
                    )
                    WITH CHECK (
                        current_setting('app.bypass_rls', true) = 'on'
                        OR hotel_id = NULLIF(current_setting('app.current_hotel_id', true), '')::uuid
                    )
                    """
                )
            )
        await conn.execute(text(f"ALTER TABLE {schema_name}.hotel_memberships ENABLE ROW LEVEL SECURITY"))
        await conn.execute(text(f"ALTER TABLE {schema_name}.hotel_memberships FORCE ROW LEVEL SECURITY"))
        await conn.execute(
            text(
                f"""
                CREATE POLICY tenant_isolation_hotel_memberships ON {schema_name}.hotel_memberships
                USING (
                    current_setting('app.bypass_rls', true) = 'on'
                    OR hotel_id = NULLIF(current_setting('app.current_hotel_id', true), '')::uuid
                    OR user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                )
                WITH CHECK (
                    current_setting('app.bypass_rls', true) = 'on'
                    OR hotel_id = NULLIF(current_setting('app.current_hotel_id', true), '')::uuid
                )
                """
            )
        )

        # PostgreSQL SUPERUSER / BYPASSRLS roles always bypass RLS even with FORCE ROW LEVEL SECURITY.
        # If TEST_DATABASE_URL connects as a superuser (like Docker's default POSTGRES_USER), create a
        # temporary NOSUPERUSER NOBYPASSRLS role scoped strictly to `schema_name` so PostgreSQL
        # genuinely enforces RLS policies during the test.
        if is_superuser or has_bypassrls:
            rls_role = f"rls_test_{uuid4().hex[:10]}"
            rls_password = uuid4().hex
            await conn.execute(
                text(
                    f"CREATE ROLE {rls_role} WITH LOGIN PASSWORD '{rls_password}' "
                    "NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS"
                )
            )
            await conn.execute(text(f'GRANT CONNECT ON DATABASE "{db_name}" TO {rls_role}'))
            await conn.execute(text(f"GRANT USAGE ON SCHEMA {schema_name} TO {rls_role}"))
            await conn.execute(
                text(
                    f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA {schema_name} TO {rls_role}"
                )
            )
            pg_url = make_url(_TEST_DB_URL).set(username=rls_role, password=rls_password)
        else:
            pg_url = make_url(_TEST_DB_URL)

    pg_engine = create_async_engine(
        pg_url,
        future=True,
        connect_args={"server_settings": {"search_path": schema_name}},
        pool_size=2,
        max_overflow=0,
    )
    session_factory = async_sessionmaker(
        bind=pg_engine,
        class_=AsyncSession,
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
    )

    try:
        async with session_factory() as db:
            await set_rls_bypass(db, True)
            owner_a = User(
                full_name="PG Owner A",
                email=f"pg.owner.a.{uuid4().hex[:6]}@mealpass.edu",
                phone_number=f"+9197{uuid4().int % 10**8:08d}",
                hashed_password=hash_password("StrongPass123"),
                is_active=True,
            )
            student_a = User(
                full_name="PG Student A",
                email=f"pg.stu.a.{uuid4().hex[:6]}@mealpass.edu",
                phone_number=f"+9196{uuid4().int % 10**8:08d}",
                hashed_password=hash_password("StrongPass123"),
                is_active=True,
            )
            student_b = User(
                full_name="PG Student B",
                email=f"pg.stu.b.{uuid4().hex[:6]}@mealpass.edu",
                phone_number=f"+9195{uuid4().int % 10**8:08d}",
                hashed_password=hash_password("StrongPass123"),
                is_active=True,
            )
            hotel_a = Hotel(name="PG Hotel A", slug=f"pg-a-{uuid4().hex[:6]}", status=HotelStatus.APPROVED)
            hotel_b = Hotel(name="PG Hotel B", slug=f"pg-b-{uuid4().hex[:6]}", status=HotelStatus.APPROVED)
            db.add_all([owner_a, student_a, student_b, hotel_a, hotel_b])
            await db.flush()

            plan_a = MealPlan(hotel_id=hotel_a.id, name="PG Plan A", price_paise=120000, included_credits=10)
            plan_b = MealPlan(hotel_id=hotel_b.id, name="PG Plan B", price_paise=220000, included_credits=20)
            db.add_all([plan_a, plan_b])
            await db.flush()

            now = datetime.now(timezone.utc)
            sub_a = Subscription(
                hotel_id=hotel_a.id,
                student_user_id=student_a.id,
                meal_plan_id=plan_a.id,
                status=SubscriptionStatus.ACTIVE.value,
                total_credits=10,
                meals_remaining=10,
                credits_issued=False,
                amount_paise=120000,
                starts_at=now - timedelta(days=1),
                ends_at=now + timedelta(days=29),
            )
            sub_b = Subscription(
                hotel_id=hotel_b.id,
                student_user_id=student_b.id,
                meal_plan_id=plan_b.id,
                status=SubscriptionStatus.ACTIVE.value,
                total_credits=20,
                meals_remaining=20,
                credits_issued=False,
                amount_paise=220000,
                starts_at=now - timedelta(days=1),
                ends_at=now + timedelta(days=29),
            )
            db.add_all([sub_a, sub_b])
            await db.commit()
            clear_rls_context(db)

        # 1. Test queries before & after commit + db.refresh() under Hotel A tenant context
        async with session_factory() as db:
            await set_user_rls_context(db, owner_a.id)
            await set_tenant_context(db, hotel_a.id)

            plans_before = (await db.execute(select(MealPlan))).scalars().all()
            assert [p.id for p in plans_before] == [plan_a.id]

            inv = HotelInvitation(
                hotel_id=hotel_a.id,
                invited_by_id=owner_a.id,
                email="pg.staff@mealpass.edu",
                role=HotelRole.HOTEL_STAFF,
                status=InvitationStatus.PENDING,
            )
            db.add(inv)
            await db.commit()

            # Post-commit refresh & follow-up query must succeed under PostgreSQL RLS
            await db.refresh(inv)
            assert inv.email == "pg.staff@mealpass.edu"
            plans_after = (await db.execute(select(MealPlan))).scalars().all()
            assert [p.id for p in plans_after] == [plan_a.id]

            # Cross-hotel insert must fail RLS WITH CHECK
            db.add(
                HotelInvitation(
                    hotel_id=hotel_b.id,
                    invited_by_id=owner_a.id,
                    email="cross.tenant@mealpass.edu",
                    role=HotelRole.HOTEL_STAFF,
                    status=InvitationStatus.PENDING,
                )
            )
            with pytest.raises(DBAPIError):
                await db.commit()
            await db.rollback()

            # Cross-hotel get_credit_account_detail without student_user must return 404
            with pytest.raises(HTTPException) as exc_cross:
                await credit_service.get_credit_account_detail(db, sub_b.id)
            assert exc_cross.value.status_code == 404

            clear_rls_context(db)

        # 2. Pooled connection reuse with no RLS context must see 0 tenant rows
        async with session_factory() as fresh_db:
            assert (await fresh_db.execute(select(Subscription))).scalars().all() == []
            assert (await fresh_db.execute(select(MealPlan))).scalars().all() == []

        # 3. Student get_credit_account_detail under real PostgreSQL RLS
        async with session_factory() as stu_db:
            await set_user_rls_context(stu_db, student_a.id)
            detail = await credit_service.get_credit_account_detail(
                stu_db, sub_a.id, student_user=student_a
            )
            assert detail.account.subscription_id == sub_a.id
            assert detail.account.current_balance == 10
            assert len(detail.transactions) == 1
            clear_rls_context(stu_db)
    finally:
        await pg_engine.dispose()
        async with admin_engine.begin() as conn:
            await conn.execute(text(f"DROP SCHEMA IF EXISTS {schema_name} CASCADE"))
            if rls_role is not None and db_name is not None:
                await conn.execute(text(f'REVOKE ALL ON DATABASE "{db_name}" FROM {rls_role}'))
                await conn.execute(text(f"DROP ROLE IF EXISTS {rls_role}"))
        await admin_engine.dispose()
