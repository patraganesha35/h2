from dataclasses import dataclass
from typing import Callable, Tuple
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, Path, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import decode_access_token, ensure_utc, utcnow
from app.core.tenancy import set_tenant_context, set_user_rls_context
from app.models.auth import AuthSession
from app.models.hotel import Hotel, HotelMembership, HotelRole
from app.models.user import User
from app.services.auth_service import get_user_with_memberships

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class AuthenticatedPrincipal:
    user: User
    session_id: UUID


@dataclass(frozen=True)
class HotelAccessContext:
    user: User
    hotel: Hotel
    membership: HotelMembership


def _unauthorized(detail: str = "Authentication required") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_current_principal(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> AuthenticatedPrincipal:
    """Validate Bearer JWT access token and verify the backing session is active and unrevoked."""
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise _unauthorized("Missing authentication token")

    try:
        payload = decode_access_token(credentials.credentials)
        user_id = UUID(str(payload["sub"]))
        session_id = UUID(str(payload["sid"]))
    except jwt.ExpiredSignatureError:
        raise _unauthorized("Access token has expired")
    except (jwt.InvalidTokenError, ValueError, KeyError):
        raise _unauthorized("Invalid authentication token")

    session = (
        await db.execute(select(AuthSession).where(AuthSession.id == session_id))
    ).scalar_one_or_none()
    if session is None or session.user_id != user_id:
        raise _unauthorized("Session not found")
    if session.revoked_at is not None:
        raise _unauthorized("Session has been revoked")
    if ensure_utc(session.expires_at) <= utcnow():
        raise _unauthorized("Session has expired")

    user = await get_user_with_memberships(db, user_id)
    if user is None or not user.is_active:
        raise _unauthorized("User account is unavailable or inactive")

    await set_user_rls_context(db, user_id)
    return AuthenticatedPrincipal(user=user, session_id=session_id)


async def get_current_user(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
) -> User:
    """Reusable dependency returning the authenticated active User."""
    return principal.user


# Alias matching semantic naming in documentation
require_authenticated_user = get_current_user


async def require_platform_admin(
    current_user: User = Depends(get_current_user),
) -> User:
    """Reusable dependency enforcing platform SUPER_ADMIN privileges."""
    if not current_user.is_superuser:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Platform administrator (SUPER_ADMIN) privileges required",
        )
    return current_user


def require_hotel_roles(*allowed_roles: HotelRole) -> Callable[..., HotelAccessContext]:
    """
    Factory for hotel-scoped authorization dependencies.
    Validates that the target hotel exists and is active, and that the authenticated
    user holds an active membership in `allowed_roles` for that specific hotel.
    """
    allowed_set = set(allowed_roles)

    async def _dependency(
        hotel_id: UUID = Path(..., description="Target hotel UUID"),
        current_user: User = Depends(get_current_user),
        db: AsyncSession = Depends(get_db),
    ) -> HotelAccessContext:
        hotel = (await db.execute(select(Hotel).where(Hotel.id == hotel_id))).scalar_one_or_none()
        if hotel is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Hotel not found",
            )
        if not hotel.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Hotel is inactive",
            )

        await set_tenant_context(db, hotel_id)
        membership = (
            await db.execute(
                select(HotelMembership).where(
                    HotelMembership.user_id == current_user.id,
                    HotelMembership.hotel_id == hotel_id,
                    HotelMembership.is_active.is_(True),
                )
            )
        ).scalar_one_or_none()

        if membership is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Active membership at this hotel is required",
            )
        if membership.role not in allowed_set:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Requires one of hotel roles: {', '.join(r.value for r in allowed_roles)}",
            )

        return HotelAccessContext(user=current_user, hotel=hotel, membership=membership)

    return _dependency


# Hotel-scoped role dependencies
require_hotel_owner = require_hotel_roles(HotelRole.HOTEL_OWNER)
require_hotel_manager = require_hotel_roles(HotelRole.HOTEL_OWNER, HotelRole.HOTEL_MANAGER)
require_hotel_staff = require_hotel_roles(
    HotelRole.HOTEL_OWNER,
    HotelRole.HOTEL_MANAGER,
    HotelRole.HOTEL_STAFF,
)
require_hotel_member = require_hotel_roles(
    HotelRole.HOTEL_OWNER,
    HotelRole.HOTEL_MANAGER,
    HotelRole.HOTEL_STAFF,
    HotelRole.STUDENT,
)
require_hotel_student = require_hotel_roles(HotelRole.STUDENT)


async def require_student(
    current_user: User = Depends(get_current_user),
) -> Tuple[User, list[HotelMembership]]:
    """
    User-scoped Student dependency: verifies the user has at least one active
    STUDENT membership across any active hotel. For hotel-specific routes, use
    `require_hotel_student`.
    """
    student_memberships = [
        m
        for m in (current_user.memberships or [])
        if m.is_active and m.role == HotelRole.STUDENT and m.hotel is not None and m.hotel.is_active
    ]
    if not student_memberships:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Active student membership is required",
        )
    return current_user, student_memberships
