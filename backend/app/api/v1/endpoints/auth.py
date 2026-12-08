from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    AuthenticatedPrincipal,
    get_current_principal,
    get_current_user,
)
from app.core.config import settings
from app.core.database import get_db
from app.core.logging import get_logger
from app.core.rate_limit import enforce_auth_rate_limit, enforce_otp_generation_rate_limit
from app.core.security import decode_access_token, ensure_utc, hash_token, utcnow, verify_csrf_token
from app.models.auth import AuthSession, RefreshToken
from app.models.user import User
from app.schemas.auth import (
    AuthTokenResponse,
    LoginRequest,
    MessageResponse,
    PasswordResetConfirmSchema,
    PasswordResetOtpInitResponse,
    PasswordResetRequestSchema,
    RegisterRequest,
    RegistrationOtpInitResponse,
    ResendRegistrationOtpRequest,
    SessionResponse,
    UserProfileResponse,
    VerifyRegistrationOtpRequest,
)
from app.services import auth_service

logger = get_logger(__name__)
router = APIRouter()


def _should_use_secure_cookie(request: Request) -> bool:
    if settings.COOKIE_SECURE is not None:
        return settings.COOKIE_SECURE
    if request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https":
        return True
    return settings.is_cookie_secure


def _set_auth_cookies(
    response: Response,
    request: Request,
    refresh_token: str,
    csrf_token: str,
) -> None:
    secure = _should_use_secure_cookie(request)
    max_age = settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60
    samesite = settings.COOKIE_SAMESITE.lower()

    response.set_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        value=refresh_token,
        max_age=max_age,
        httponly=True,
        secure=secure,
        samesite=samesite,
        path=f"{settings.API_V1_STR}/auth",
        domain=settings.COOKIE_DOMAIN,
    )
    response.set_cookie(
        key=settings.CSRF_COOKIE_NAME,
        value=csrf_token,
        max_age=max_age,
        httponly=False,
        secure=secure,
        samesite=samesite,
        path="/",
        domain=settings.COOKIE_DOMAIN,
    )


def _clear_auth_cookies(response: Response, request: Request) -> None:
    secure = _should_use_secure_cookie(request)
    samesite = settings.COOKIE_SAMESITE.lower()
    response.delete_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        path=f"{settings.API_V1_STR}/auth",
        domain=settings.COOKIE_DOMAIN,
        secure=secure,
        samesite=samesite,
    )
    response.delete_cookie(
        key=settings.CSRF_COOKIE_NAME,
        path="/",
        domain=settings.COOKIE_DOMAIN,
        secure=secure,
        samesite=samesite,
    )


def _enforce_csrf(request: Request) -> None:
    cookie_csrf = request.cookies.get(settings.CSRF_COOKIE_NAME)
    header_csrf = request.headers.get(settings.CSRF_HEADER_NAME)
    if not verify_csrf_token(cookie_csrf, header_csrf):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing CSRF token",
        )


@router.post(
    "/register",
    response_model=RegistrationOtpInitResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Initiate registration and dispatch 6-digit email verification OTP",
)
async def register(
    payload: RegisterRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> RegistrationOtpInitResponse:
    enforce_auth_rate_limit(
        request,
        scope="auth_register",
        identifier=payload.email,
        limit=settings.AUTH_RATE_LIMIT_PER_MINUTE,
    )
    enforce_otp_generation_rate_limit(
        request,
        email=payload.email,
        limit_per_hour=settings.EMAIL_OTP_RATE_LIMIT_PER_HOUR,
    )
    client_ip = request.client.host if request.client else None
    return await auth_service.initiate_registration_otp(db, payload, client_ip=client_ip)


@router.post(
    "/register/verify-otp",
    response_model=UserProfileResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Verify 6-digit email OTP and activate user account",
)
async def verify_registration_otp(
    payload: VerifyRegistrationOtpRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> UserProfileResponse:
    enforce_auth_rate_limit(
        request,
        scope="auth_verify_otp",
        identifier=payload.email,
        limit=settings.AUTH_RATE_LIMIT_PER_MINUTE,
    )
    client_ip = request.client.host if request.client else None
    user = await auth_service.verify_registration_otp(db, payload, client_ip=client_ip)
    return auth_service.build_user_profile(user)


@router.post(
    "/register/resend-otp",
    response_model=RegistrationOtpInitResponse,
    status_code=status.HTTP_200_OK,
    summary="Resend a new 6-digit email OTP after cooldown (invalidates previous OTP)",
)
async def resend_registration_otp(
    payload: ResendRegistrationOtpRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> RegistrationOtpInitResponse:
    enforce_auth_rate_limit(
        request,
        scope="auth_resend_otp",
        identifier=payload.email,
        limit=settings.AUTH_RATE_LIMIT_PER_MINUTE,
    )
    enforce_otp_generation_rate_limit(
        request,
        email=payload.email,
        limit_per_hour=settings.EMAIL_OTP_RATE_LIMIT_PER_HOUR,
    )
    client_ip = request.client.host if request.client else None
    return await auth_service.resend_registration_otp(
        db,
        email_raw=payload.email,
        client_ip=client_ip,
    )


@router.post(
    "/login",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Authenticate with email and password",
)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> AuthTokenResponse:
    enforce_auth_rate_limit(
        request,
        scope="auth_login",
        identifier=payload.email,
        limit=settings.AUTH_RATE_LIMIT_PER_MINUTE,
    )
    user = await auth_service.authenticate_user(db, payload.email, payload.password)
    user_agent = request.headers.get("user-agent")
    ip_address = request.client.host if request.client else None

    _, access_token, raw_refresh, expires_in, csrf_token = (
        await auth_service.create_session_and_tokens(
            db,
            user=user,
            user_agent=user_agent,
            ip_address=ip_address,
        )
    )
    _set_auth_cookies(response, request, raw_refresh, csrf_token)

    return AuthTokenResponse(
        access_token=access_token,
        expires_in=expires_in,
        csrf_token=csrf_token,
        user=auth_service.build_user_profile(user),
    )


@router.post(
    "/refresh",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Rotate refresh token cookie and issue a new access token",
)
async def refresh_session(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> AuthTokenResponse:
    _enforce_csrf(request)
    raw_refresh = request.cookies.get(settings.REFRESH_COOKIE_NAME)
    if not raw_refresh:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing refresh token cookie",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        user, _, access_token, new_refresh, expires_in, csrf_token = (
            await auth_service.rotate_refresh_token(db, raw_refresh)
        )
    except Exception:
        _clear_auth_cookies(response, request)
        raise

    _set_auth_cookies(response, request, new_refresh, csrf_token)
    return AuthTokenResponse(
        access_token=access_token,
        expires_in=expires_in,
        csrf_token=csrf_token,
        user=auth_service.build_user_profile(user),
    )


@router.post(
    "/logout",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Revoke the current session and clear auth cookies",
)
async def logout(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    raw_refresh = request.cookies.get(settings.REFRESH_COOKIE_NAME)
    if raw_refresh:
        _enforce_csrf(request)
        token_row = (
            await db.execute(
                select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw_refresh))
            )
        ).scalar_one_or_none()
        if token_row is not None:
            await auth_service.revoke_session(db, token_row.session_id, reason="user_logout")

    # Also revoke session if Bearer token is supplied without cookie
    auth_header = request.headers.get("authorization")
    if auth_header and auth_header.lower().startswith("bearer "):
        try:
            payload = decode_access_token(auth_header.split(" ", 1)[1].strip())
            await auth_service.revoke_session(
                db,
                UUID(str(payload["sid"])),
                user_id=UUID(str(payload["sub"])),
                reason="user_logout",
            )
        except Exception:
            pass

    _clear_auth_cookies(response, request)
    return MessageResponse(message="Logged out successfully")


@router.post(
    "/logout-all",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Revoke all active sessions for the current user",
)
async def logout_all(
    request: Request,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    revoked_count = await auth_service.revoke_all_user_sessions(
        db,
        user_id=current_user.id,
        reason="user_logout_all",
    )
    _clear_auth_cookies(response, request)
    return MessageResponse(message=f"Revoked {revoked_count} active session(s)")


@router.get(
    "/me",
    response_model=UserProfileResponse,
    status_code=status.HTTP_200_OK,
    summary="Get authenticated user profile and hotel memberships",
)
async def read_current_user(
    current_user: User = Depends(get_current_user),
) -> UserProfileResponse:
    return auth_service.build_user_profile(current_user)


@router.get(
    "/sessions",
    response_model=List[SessionResponse],
    status_code=status.HTTP_200_OK,
    summary="List active sessions for the current user",
)
async def list_sessions(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: AsyncSession = Depends(get_db),
) -> List[SessionResponse]:
    now = utcnow()
    stmt = (
        select(AuthSession)
        .where(
            AuthSession.user_id == principal.user.id,
            AuthSession.revoked_at.is_(None),
        )
        .order_by(AuthSession.created_at.desc())
    )
    sessions = (await db.execute(stmt)).scalars().all()
    return [
        SessionResponse(
            id=s.id,
            user_agent=s.user_agent,
            ip_address=s.ip_address,
            created_at=s.created_at,
            last_used_at=s.last_used_at,
            expires_at=s.expires_at,
            is_current=(s.id == principal.session_id),
        )
        for s in sessions
        if ensure_utc(s.expires_at) > now
    ]


@router.delete(
    "/sessions/{session_id}",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Revoke a specific session belonging to the current user",
)
async def revoke_specific_session(
    session_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    revoked = await auth_service.revoke_session(
        db,
        session_id=session_id,
        user_id=current_user.id,
        reason="session_revoked_by_user",
    )
    if not revoked:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )
    return MessageResponse(message="Session revoked successfully")


@router.post(
    "/password-reset/request",
    response_model=PasswordResetOtpInitResponse,
    status_code=status.HTTP_200_OK,
    summary="Request a 6-digit password reset OTP via email",
)
async def request_password_reset(
    payload: PasswordResetRequestSchema,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> PasswordResetOtpInitResponse:
    enforce_auth_rate_limit(
        request,
        scope="auth_pw_reset",
        identifier=payload.email,
        limit=settings.AUTH_RATE_LIMIT_PER_MINUTE,
    )
    enforce_otp_generation_rate_limit(
        request,
        email=payload.email,
        limit_per_hour=settings.EMAIL_OTP_RATE_LIMIT_PER_HOUR,
    )
    client_ip = request.client.host if request.client else None
    return await auth_service.request_password_reset(db, payload.email, client_ip=client_ip)


@router.post(
    "/password-reset/confirm",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Verify 6-digit password reset OTP, set new password, and revoke existing sessions",
)
async def confirm_password_reset(
    payload: PasswordResetConfirmSchema,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    enforce_auth_rate_limit(
        request,
        scope="auth_pw_reset_confirm",
        identifier=payload.email,
        limit=settings.AUTH_RATE_LIMIT_PER_MINUTE,
    )
    client_ip = request.client.host if request.client else None
    await auth_service.confirm_password_reset(db, payload, client_ip=client_ip)
    _clear_auth_cookies(response, request)
    return MessageResponse(message="Password has been reset successfully. Please sign in again.")
