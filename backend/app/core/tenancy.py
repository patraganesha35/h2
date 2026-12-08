from typing import Any, Dict, Optional
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import Connection, event, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session, SessionTransaction

TENANT_HOTEL_ID_KEY = "tenant_hotel_id"
BYPASS_RLS_KEY = "bypass_rls"
RLS_USER_ID_KEY = "rls_user_id"

_SET_RLS_CONFIG_SQL = text(
    "SELECT "
    "set_config('app.bypass_rls', :bypass_rls, true), "
    "set_config('app.current_hotel_id', :hotel_id, true), "
    "set_config('app.current_user_id', :user_id, true)"
)


def _is_postgresql(db: AsyncSession) -> bool:
    bind = db.get_bind()
    return bind is not None and bind.dialect.name == "postgresql"


def _has_rls_context(info: Dict[Any, Any]) -> bool:
    return (
        TENANT_HOTEL_ID_KEY in info
        or BYPASS_RLS_KEY in info
        or RLS_USER_ID_KEY in info
    )


def _rls_params_from_info(info: Dict[Any, Any]) -> Dict[str, str]:
    hotel_id = info.get(TENANT_HOTEL_ID_KEY)
    user_id = info.get(RLS_USER_ID_KEY)
    return {
        "bypass_rls": "on" if info.get(BYPASS_RLS_KEY) else "off",
        "hotel_id": str(hotel_id) if hotel_id is not None else "",
        "user_id": str(user_id) if user_id is not None else "",
    }


@event.listens_for(Session, "after_begin")
def _restore_rls_context_on_begin(
    session: Session,
    transaction: SessionTransaction,
    connection: Connection,
) -> None:
    """
    Re-apply transaction-local PostgreSQL RLS GUC settings whenever a new top-level
    transaction begins on a Session that carries RLS context in `session.info`.

    Because `set_config(..., is_local=true)` resets at every COMMIT/ROLLBACK,
    any post-commit `db.refresh()` or follow-up query starts a fresh transaction
    and would otherwise lose tenant/user/bypass context under FORCE ROW LEVEL SECURITY.
    Using `is_local=true` ensures settings never leak across pooled connections.
    """
    if transaction.nested:
        return
    if connection.dialect.name != "postgresql":
        return
    if not _has_rls_context(session.info):
        return
    connection.execute(_SET_RLS_CONFIG_SQL, _rls_params_from_info(session.info))


async def _apply_rls_context_if_in_transaction(db: AsyncSession) -> None:
    if _is_postgresql(db) and db.in_transaction():
        await db.execute(_SET_RLS_CONFIG_SQL, _rls_params_from_info(db.info))


async def set_tenant_context(db: AsyncSession, hotel_id: UUID) -> None:
    """
    Bind the current session to a single tenant `hotel_id`.

    Uses PostgreSQL `set_config(..., is_local=true)` so the setting is strictly
    transaction-scoped and cannot leak across pooled connections, while storing
    the desired context in `db.info` so `after_begin` restores it across
    subsequent transactions (e.g. after `commit()`) within the same session.
    """
    db.info[TENANT_HOTEL_ID_KEY] = hotel_id
    db.info[BYPASS_RLS_KEY] = False
    await _apply_rls_context_if_in_transaction(db)


async def set_user_rls_context(db: AsyncSession, user_id: UUID) -> None:
    """Bind the current user's UUID for user-scoped RLS policies (e.g. own memberships)."""
    db.info[RLS_USER_ID_KEY] = user_id
    await _apply_rls_context_if_in_transaction(db)


async def set_rls_bypass(db: AsyncSession, enabled: bool = True) -> None:
    """
    Enable or disable transaction-local RLS bypass for trusted platform-admin
    or public approved-discovery queries.
    """
    db.info[BYPASS_RLS_KEY] = enabled
    await _apply_rls_context_if_in_transaction(db)


def clear_rls_context(db: AsyncSession) -> None:
    """Remove stored RLS context from `db.info` before closing/releasing a session."""
    db.info.pop(TENANT_HOTEL_ID_KEY, None)
    db.info.pop(BYPASS_RLS_KEY, None)
    db.info.pop(RLS_USER_ID_KEY, None)


def get_active_tenant_id(db: AsyncSession) -> Optional[UUID]:
    return db.info.get(TENANT_HOTEL_ID_KEY)


def ensure_tenant_match(record_hotel_id: UUID, expected_hotel_id: UUID) -> None:
    """Application-layer defense-in-depth check ensuring a record belongs to the scoped tenant."""
    if record_hotel_id != expected_hotel_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Resource not found in this hotel workspace",
        )
