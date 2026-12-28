import asyncio
import hmac
from datetime import timedelta
from typing import Literal, Optional, Tuple
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.exceptions import (
    BadRequestException,
    ConflictException,
    NotFoundException,
    UnauthorizedException,
)
from app.core.logging import get_logger
from app.core.tenancy import set_rls_bypass, set_user_rls_context
from app.core.security import (
    create_access_token,
    ensure_utc,
    generate_numeric_otp,
    generate_opaque_token,
    generate_otp_salt,
    hash_otp,
    hash_password,
    hash_token,
    mask_email,
    normalize_email,
    normalize_phone,
    password_needs_rehash,
    utcnow,
    verify_dummy_password,
    verify_otp_hash,
    verify_password,
)
from app.models.auth import (
    AdminCredential,
    AuthSession,
    EmailOtpChallenge,
    PasswordResetToken,
    PendingRegistration,
    RefreshToken,
)
from app.models.hotel import AuditLog, HotelInvitation, HotelMembership, InvitationStatus
from app.models.user import User
from app.schemas.auth import (
    MembershipSummary,
    PasswordResetConfirmSchema,
    PasswordResetOtpInitResponse,
    RegisterRequest,
    RegistrationOtpInitResponse,
    UserProfileResponse,
    VerifyRegistrationOtpRequest,
)
from app.schemas.common import PlatformRole

logger = get_logger(__name__)


def build_user_profile(user: User) -> UserProfileResponse:
    """Serialize a User with loaded memberships into a UserProfileResponse."""
    platform_roles = [PlatformRole.SUPER_ADMIN] if user.is_superuser else []
    memberships = [
        MembershipSummary(
            id=m.id,
            hotel_id=m.hotel_id,
            hotel_name=m.hotel.name,
            hotel_slug=m.hotel.slug,
            hotel_status=m.hotel.status,
            role=m.role,
            is_active=m.is_active and m.hotel.is_active,
        )
        for m in (user.memberships or [])
        if m.hotel is not None
    ]
    raw_account_type = getattr(user, "account_type", "STUDENT") or "STUDENT"
    account_type: Literal["STUDENT", "HOTEL_OWNER"] = (
        "HOTEL_OWNER" if raw_account_type == "HOTEL_OWNER" else "STUDENT"
    )
    return UserProfileResponse(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        phone_number=user.phone_number,
        account_type=account_type,
        is_active=user.is_active,
        email_verified=bool(getattr(user, "email_verified", True)),
        is_superuser=user.is_superuser,
        platform_roles=platform_roles,
        memberships=memberships,
        created_at=user.created_at,
    )


async def get_user_with_memberships(db: AsyncSession, user_id: UUID) -> Optional[User]:
    await set_user_rls_context(db, user_id)
    stmt = (
        select(User)
        .options(selectinload(User.memberships).selectinload(HotelMembership.hotel))
        .where(User.id == user_id)
    )
    result = await db.execute(stmt)
    return result.scalar_one_or_none()


_GENERIC_REG_CONFLICT_MSG = (
    "Unable to complete registration with the details provided. "
    "If you already have an account, please sign in or reset your password."
)


async def _issue_challenge_for_pending(
    db: AsyncSession,
    *,
    pending: PendingRegistration,
    client_ip: Optional[str],
) -> RegistrationOtpInitResponse:
    now = utcnow()
    # Invalidate previous unused OTPs whenever issuing a fresh one
    await db.execute(
        update(EmailOtpChallenge)
        .where(
            EmailOtpChallenge.pending_registration_id == pending.id,
            EmailOtpChallenge.used_at.is_(None),
            EmailOtpChallenge.invalidated_at.is_(None),
        )
        .values(invalidated_at=now)
    )

    otp_code = generate_numeric_otp(settings.EMAIL_OTP_LENGTH)
    otp_salt = generate_otp_salt()
    otp_digest = hash_otp(otp_code, email=pending.email, salt=otp_salt)
    expires_seconds = settings.EMAIL_OTP_EXPIRE_MINUTES * 60
    cooldown_seconds = settings.EMAIL_OTP_RESEND_COOLDOWN_SECONDS

    challenge = EmailOtpChallenge(
        pending_registration_id=pending.id,
        email=pending.email,
        purpose="REGISTER",
        otp_salt=otp_salt,
        otp_hash=otp_digest,
        attempt_count=0,
        max_attempts=settings.EMAIL_OTP_MAX_ATTEMPTS,
        expires_at=now + timedelta(minutes=settings.EMAIL_OTP_EXPIRE_MINUTES),
        resend_available_at=now + timedelta(seconds=cooldown_seconds),
        requested_ip=client_ip,
    )
    db.add(challenge)
    await db.flush()

    from app.services import notification_service

    try:
        await notification_service.send_registration_otp_email(
            to_email=pending.email,
            full_name=pending.full_name,
            otp_code=otp_code,
            expire_minutes=settings.EMAIL_OTP_EXPIRE_MINUTES,
        )
    except Exception as exc:
        await db.rollback()
        logger.warning(f"OTP email dispatch failed for pending registration {pending.id}: {exc}")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to deliver verification code email right now. Please try again shortly.",
        )

    await db.commit()
    return RegistrationOtpInitResponse(
        status="otp_sent",
        email_masked=mask_email(pending.email),
        expires_in_seconds=expires_seconds,
        resend_cooldown_seconds=cooldown_seconds,
        otp_length=settings.EMAIL_OTP_LENGTH,
        message="We have sent a verification code to your email address.",
    )


async def _enforce_otp_resend_cooldown(
    db: AsyncSession,
    pending_id: UUID,
    now,
) -> None:
    """Ensure the latest OTP challenge's resend cooldown is respected even after wrong-attempt lockout."""
    latest_challenge = (
        await db.execute(
            select(EmailOtpChallenge)
            .where(
                EmailOtpChallenge.pending_registration_id == pending_id,
                EmailOtpChallenge.used_at.is_(None),
            )
            .order_by(EmailOtpChallenge.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if latest_challenge is not None and ensure_utc(latest_challenge.resend_available_at) > now:
        wait_s = max(
            1,
            int((ensure_utc(latest_challenge.resend_available_at) - now).total_seconds()),
        )
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Please wait {wait_s} seconds before requesting another verification code.",
        )


async def initiate_registration_otp(
    db: AsyncSession,
    payload: RegisterRequest,
    *,
    client_ip: Optional[str] = None,
) -> RegistrationOtpInitResponse:
    """
    Validate registration inputs, verify no active/verified account owns the email,
    store/update a PendingRegistration, and dispatch a 6-digit single-use OTP.
    No active User row is created until OTP verification succeeds.
    """
    email = normalize_email(payload.email)
    phone = normalize_phone(payload.phone_number)
    await set_rls_bypass(db, True)

    existing_users = (
        await db.execute(select(User).where(or_(User.email == email, User.phone_number == phone)))
    ).scalars().all()
    if existing_users:
        # Uniform non-enumerating error prevents confirming email/phone existence
        raise ConflictException(message=_GENERIC_REG_CONFLICT_MSG)

    now = utcnow()
    pending = (
        await db.execute(
            select(PendingRegistration)
            .where(PendingRegistration.email == email)
            .with_for_update()
        )
    ).scalar_one_or_none()

    # Prevent two different pending emails reserving the same active phone simultaneously
    other_pending_phone = (
        await db.execute(
            select(PendingRegistration).where(
                PendingRegistration.phone_number == phone,
                PendingRegistration.email != email,
                PendingRegistration.expires_at > now,
            )
        )
    ).scalar_one_or_none()
    if other_pending_phone is not None:
        raise ConflictException(message=_GENERIC_REG_CONFLICT_MSG)

    if pending is not None:
        await _enforce_otp_resend_cooldown(db, pending.id, now)

    hashed_password = await asyncio.to_thread(hash_password, payload.password)

    if pending is not None:
        pending.full_name = payload.full_name
        pending.phone_number = phone
        pending.hashed_password = hashed_password
        pending.account_type = payload.account_type
        pending.accepted_terms = True
        pending.expires_at = now + timedelta(minutes=max(30, settings.EMAIL_OTP_EXPIRE_MINUTES * 6))
    else:
        pending = PendingRegistration(
            email=email,
            phone_number=phone,
            full_name=payload.full_name,
            hashed_password=hashed_password,
            account_type=payload.account_type,
            accepted_terms=True,
            expires_at=now + timedelta(minutes=max(30, settings.EMAIL_OTP_EXPIRE_MINUTES * 6)),
        )
        db.add(pending)
        await db.flush()

    return await _issue_challenge_for_pending(db, pending=pending, client_ip=client_ip)


async def resend_registration_otp(
    db: AsyncSession,
    *,
    email_raw: str,
    client_ip: Optional[str] = None,
) -> RegistrationOtpInitResponse:
    email = normalize_email(email_raw)
    await set_rls_bypass(db, True)

    existing_user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if existing_user is not None:
        raise ConflictException(message=_GENERIC_REG_CONFLICT_MSG)

    now = utcnow()
    pending = (
        await db.execute(
            select(PendingRegistration)
            .where(PendingRegistration.email == email)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if pending is None or ensure_utc(pending.expires_at) <= now:
        raise BadRequestException(
            message="No active pending registration found for this email. Please register again."
        )

    await _enforce_otp_resend_cooldown(db, pending.id, now)

    return await _issue_challenge_for_pending(db, pending=pending, client_ip=client_ip)


async def verify_registration_otp(
    db: AsyncSession,
    payload: VerifyRegistrationOtpRequest,
    *,
    client_ip: Optional[str] = None,
) -> User:
    """
    Verify OTP atomically inside a locked transaction, create & activate the User,
    fulfill hotel invitations, record audit log, and remove used pending state.
    """
    email = normalize_email(payload.email)
    otp = payload.otp.strip()
    now = utcnow()
    await set_rls_bypass(db, True)

    pending = (
        await db.execute(
            select(PendingRegistration)
            .where(PendingRegistration.email == email)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if pending is None or ensure_utc(pending.expires_at) <= now:
        raise BadRequestException(
            message="No active pending registration found. Please register again."
        )

    challenge = (
        await db.execute(
            select(EmailOtpChallenge)
            .where(
                EmailOtpChallenge.pending_registration_id == pending.id,
                EmailOtpChallenge.invalidated_at.is_(None),
            )
            .order_by(EmailOtpChallenge.created_at.desc())
            .limit(1)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if challenge is None:
        raise BadRequestException(
            message="No active verification code found. Please request a new OTP."
        )
    if challenge.used_at is not None:
        raise BadRequestException(
            message="Verification code has already been used. Please request a new OTP."
        )
    if ensure_utc(challenge.expires_at) <= now:
        raise BadRequestException(
            message="Verification code has expired. Please click Resend OTP for a new code."
        )
    if challenge.attempt_count >= challenge.max_attempts:
        raise BadRequestException(
            message="Maximum verification attempts exceeded. Please request a new verification code."
        )

    if not verify_otp_hash(otp, email=email, salt=challenge.otp_salt, expected_hash=challenge.otp_hash):
        challenge.attempt_count += 1
        attempts_left = max(0, challenge.max_attempts - challenge.attempt_count)
        if attempts_left == 0:
            challenge.invalidated_at = now
        db.add(
            AuditLog(
                actor_user_id=None,
                action="auth.registration_otp_failed",
                resource_type="pending_registration",
                resource_id=str(pending.id),
                details={
                    "email": email,
                    "attempt_count": challenge.attempt_count,
                    "ip_address": client_ip,
                },
            )
        )
        await db.commit()
        if attempts_left == 0:
            raise BadRequestException(
                message="Maximum verification attempts exceeded. Please request a new verification code."
            )
        raise BadRequestException(
            message=f"Invalid verification code. {attempts_left} attempt(s) remaining."
        )

    # Check user uniqueness again under lock
    existing_users = (
        await db.execute(
            select(User).where(
                or_(User.email == pending.email, User.phone_number == pending.phone_number)
            )
        )
    ).scalars().all()
    if existing_users:
        raise ConflictException(message=_GENERIC_REG_CONFLICT_MSG)

    challenge.used_at = now
    await db.execute(
        update(EmailOtpChallenge)
        .where(
            EmailOtpChallenge.pending_registration_id == pending.id,
            EmailOtpChallenge.id != challenge.id,
            EmailOtpChallenge.invalidated_at.is_(None),
        )
        .values(invalidated_at=now)
    )

    user = User(
        full_name=pending.full_name,
        email=pending.email,
        phone_number=pending.phone_number,
        hashed_password=pending.hashed_password,
        account_type=pending.account_type,
        is_active=True,
        email_verified=True,
        email_verified_at=now,
        is_superuser=False,
    )
    db.add(user)
    try:
        await db.flush()
        pending_invites = (
            await db.execute(
                select(HotelInvitation).where(
                    HotelInvitation.email == email,
                    HotelInvitation.status == InvitationStatus.PENDING,
                )
            )
        ).scalars().all()
        for invite in pending_invites:
            db.add(
                HotelMembership(
                    user_id=user.id,
                    hotel_id=invite.hotel_id,
                    role=invite.role,
                    is_active=True,
                )
            )
            invite.status = InvitationStatus.ACCEPTED
            invite.accepted_by_id = user.id
            db.add(
                AuditLog(
                    hotel_id=invite.hotel_id,
                    actor_user_id=user.id,
                    action="staff.invitation_accepted",
                    resource_type="hotel_invitation",
                    resource_id=str(invite.id),
                    details={"email": email, "role": invite.role.value},
                )
            )

        db.add(
            AuditLog(
                actor_user_id=user.id,
                action="auth.email_verified_registered",
                resource_type="user",
                resource_id=str(user.id),
                details={"account_type": pending.account_type, "ip_address": client_ip},
            )
        )
        await db.delete(pending)
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise ConflictException(message=_GENERIC_REG_CONFLICT_MSG)

    new_user_id = user.id
    new_user_name = user.full_name
    from app.models.notification import NotificationEventType
    from app.services import notification_service

    await notification_service.emit_notification_safe(
        db,
        user_id=new_user_id,
        event_type=NotificationEventType.ACCOUNT_REGISTRATION.value,
        title="Welcome to MealPass!",
        body=f"Hi {new_user_name}, your email is verified and your MealPass account is active.",
        dedup_key=f"reg:{new_user_id}",
    )

    loaded = await get_user_with_memberships(db, new_user_id)
    return loaded or user


def _verify_admin_credential_password(plain_password: str, stored_password: str) -> bool:
    """Verify password against an AdminCredential row (plaintext or Argon2id hash)."""
    if stored_password.startswith("$argon2"):
        return verify_password(plain_password, stored_password)
    return hmac.compare_digest(stored_password, plain_password)


async def _authenticate_via_admin_table(
    db: AsyncSession,
    normalized_email: str,
    password: str,
) -> Optional[User]:
    """
    Authenticate against the direct `admin_credentials` table when an entry exists.
    Ensures a matching SUPER_ADMIN User record exists and stays active.
    """
    admin_cred = (
        await db.execute(
            select(AdminCredential).where(
                func.lower(func.trim(AdminCredential.email)) == normalized_email
            )
        )
    ).scalar_one_or_none()
    if admin_cred is None:
        return None

    if not admin_cred.is_active:
        raise UnauthorizedException(message="User account is inactive")

    user_stmt = (
        select(User)
        .options(selectinload(User.memberships).selectinload(HotelMembership.hotel))
        .where(User.email == normalized_email)
    )
    user = (await db.execute(user_stmt)).scalar_one_or_none()

    if not _verify_admin_credential_password(password, admin_cred.password):
        if user is not None:
            try:
                db.add(
                    AuditLog(
                        actor_user_id=user.id,
                        action="auth.login_failed",
                        resource_type="user",
                        resource_id=str(user.id),
                        details={"email": normalized_email, "reason": "invalid_password"},
                    )
                )
                await db.commit()
            except Exception as exc:
                get_logger("auth").warning("failed_login_audit_error", error=str(exc))
                await db.rollback()
        raise UnauthorizedException(message="Invalid email or password")

    if user is None:
        user = User(
            full_name="MealPass Super Admin",
            email=normalized_email,
            phone_number=None,
            hashed_password=hash_password(password),
            is_active=True,
            email_verified=True,
            email_verified_at=utcnow(),
            is_superuser=True,
            account_type="STUDENT",
        )
        db.add(user)
        await db.commit()
        return await get_user_with_memberships(db, user.id) or user

    updated = False
    if not user.is_superuser:
        user.is_superuser = True
        updated = True
    if not user.is_active:
        user.is_active = True
        updated = True
    if not getattr(user, "email_verified", True):
        user.email_verified = True
        user.email_verified_at = utcnow()
        updated = True
    if not verify_password(password, user.hashed_password):
        user.hashed_password = hash_password(password)
        updated = True
    if updated:
        await db.commit()

    return user


async def authenticate_user(db: AsyncSession, email: str, password: str) -> User:
    normalized_email = normalize_email(email)
    await set_rls_bypass(db, True)

    admin_user = await _authenticate_via_admin_table(db, normalized_email, password)
    if admin_user is not None:
        return admin_user

    stmt = (
        select(User)
        .options(selectinload(User.memberships).selectinload(HotelMembership.hotel))
        .where(User.email == normalized_email)
    )
    user = (await db.execute(stmt)).scalar_one_or_none()
    if user is None:
        verify_dummy_password(password)
        raise UnauthorizedException(message="Invalid email or password")

    if not verify_password(password, user.hashed_password):
        try:
            db.add(
                AuditLog(
                    actor_user_id=user.id,
                    action="auth.login_failed",
                    resource_type="user",
                    resource_id=str(user.id),
                    details={"email": normalized_email, "reason": "invalid_password"},
                )
            )
            await db.commit()
        except Exception as exc:
            get_logger("auth").warning("failed_login_audit_error", error=str(exc))
            await db.rollback()
        raise UnauthorizedException(message="Invalid email or password")

    if not user.is_active:
        raise UnauthorizedException(message="User account is inactive")

    if not getattr(user, "email_verified", True):
        raise UnauthorizedException(message="Please verify your email address before signing in")

    if password_needs_rehash(user.hashed_password):
        user.hashed_password = hash_password(password)
        await db.commit()

    return user


async def create_session_and_tokens(
    db: AsyncSession,
    user: User,
    user_agent: Optional[str] = None,
    ip_address: Optional[str] = None,
) -> Tuple[AuthSession, str, str, int, str]:
    now = utcnow()
    session_expires = now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)

    session = AuthSession(
        user_id=user.id,
        user_agent=user_agent[:512] if user_agent else None,
        ip_address=ip_address[:64] if ip_address else None,
        expires_at=session_expires,
        last_used_at=now,
    )
    db.add(session)
    await db.flush()

    raw_refresh = generate_opaque_token(48)
    refresh_record = RefreshToken(
        session_id=session.id,
        token_hash=hash_token(raw_refresh),
        expires_at=session_expires,
    )
    db.add(refresh_record)
    await db.commit()

    access_token, access_expires_at = create_access_token(
        user_id=user.id,
        session_id=session.id,
        is_superuser=user.is_superuser,
    )
    expires_in = max(1, int((access_expires_at - now).total_seconds()))
    csrf_token = generate_opaque_token(32)
    return session, access_token, raw_refresh, expires_in, csrf_token


async def revoke_session(
    db: AsyncSession,
    session_id: UUID,
    user_id: Optional[UUID] = None,
    reason: str = "revoked",
) -> bool:
    now = utcnow()
    stmt = select(AuthSession).where(AuthSession.id == session_id)
    if user_id is not None:
        stmt = stmt.where(AuthSession.user_id == user_id)

    session = (await db.execute(stmt)).scalar_one_or_none()
    if session is None:
        return False

    if session.revoked_at is None:
        session.revoked_at = now
        session.revoked_reason = reason
    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.session_id == session.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    await db.commit()
    return True


async def revoke_all_user_sessions(
    db: AsyncSession,
    user_id: UUID,
    reason: str = "revoke_all",
) -> int:
    now = utcnow()
    active_ids_stmt = select(AuthSession.id).where(
        AuthSession.user_id == user_id,
        AuthSession.revoked_at.is_(None),
    )
    session_ids = list((await db.execute(active_ids_stmt)).scalars().all())
    if not session_ids:
        return 0

    await db.execute(
        update(AuthSession)
        .where(AuthSession.id.in_(session_ids))
        .values(revoked_at=now, revoked_reason=reason)
    )
    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.session_id.in_(session_ids), RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    await db.commit()
    return len(session_ids)


async def rotate_refresh_token(
    db: AsyncSession,
    raw_refresh_token: str,
) -> Tuple[User, AuthSession, str, str, int, str]:
    now = utcnow()
    token_digest = hash_token(raw_refresh_token)
    stmt = (
        select(RefreshToken)
        .options(selectinload(RefreshToken.session))
        .where(RefreshToken.token_hash == token_digest)
    )
    token_row = (await db.execute(stmt)).scalar_one_or_none()
    if token_row is None:
        raise UnauthorizedException(message="Invalid refresh token")

    session = token_row.session
    if session is None or session.revoked_at is not None:
        raise UnauthorizedException(message="Session has been revoked")

    # Reuse or revocation of a rotated token triggers full session revocation
    if token_row.used_at is not None or token_row.revoked_at is not None:
        logger.warning(f"Refresh token reuse detected for session {session.id}; revoking session.")
        await revoke_session(db, session.id, reason="refresh_token_reuse_detected")
        raise UnauthorizedException(message="Refresh token has already been used or revoked")

    if ensure_utc(token_row.expires_at) <= now or ensure_utc(session.expires_at) <= now:
        await revoke_session(db, session.id, reason="refresh_token_expired")
        raise UnauthorizedException(message="Refresh token has expired")

    user = await get_user_with_memberships(db, session.user_id)
    if user is None or not user.is_active:
        await revoke_session(db, session.id, reason="user_inactive_or_missing")
        raise UnauthorizedException(message="User account is unavailable")

    new_raw_refresh = generate_opaque_token(48)
    new_refresh_row = RefreshToken(
        session_id=session.id,
        token_hash=hash_token(new_raw_refresh),
        expires_at=session.expires_at,
    )
    db.add(new_refresh_row)
    await db.flush()

    token_row.used_at = now
    token_row.replaced_by_id = new_refresh_row.id
    session.last_used_at = now
    await db.commit()

    access_token, access_expires_at = create_access_token(
        user_id=user.id,
        session_id=session.id,
        is_superuser=user.is_superuser,
    )
    expires_in = max(1, int((access_expires_at - now).total_seconds()))
    csrf_token = generate_opaque_token(32)
    return user, session, access_token, new_raw_refresh, expires_in, csrf_token


async def request_password_reset(
    db: AsyncSession,
    email: str,
    *,
    client_ip: Optional[str] = None,
) -> PasswordResetOtpInitResponse:
    """
    Create a single-use 6-digit password reset OTP if the active user exists and
    dispatch it via email. Returns a generic non-enumerating response (never exposes OTP).
    """
    await set_rls_bypass(db, True)
    normalized = normalize_email(email)
    expires_seconds = settings.EMAIL_OTP_EXPIRE_MINUTES * 60
    cooldown_seconds = settings.EMAIL_OTP_RESEND_COOLDOWN_SECONDS
    generic_response = PasswordResetOtpInitResponse(
        status="otp_sent",
        email_masked=mask_email(normalized),
        expires_in_seconds=expires_seconds,
        resend_cooldown_seconds=cooldown_seconds,
        otp_length=settings.EMAIL_OTP_LENGTH,
        message="If an account with that email exists, a 6-digit verification code has been sent.",
    )

    user = (
        await db.execute(select(User).where(User.email == normalized).with_for_update())
    ).scalar_one_or_none()
    if user is None or not user.is_active:
        return generic_response

    user_id = user.id
    user_email = user.email
    user_name = user.full_name or "MealPass User"
    now = utcnow()
    latest_reset = (
        await db.execute(
            select(PasswordResetToken)
            .where(
                PasswordResetToken.user_id == user_id,
                PasswordResetToken.used_at.is_(None),
            )
            .order_by(PasswordResetToken.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if (
        latest_reset is not None
        and latest_reset.resend_available_at is not None
        and ensure_utc(latest_reset.resend_available_at) > now
    ):
        wait_s = max(
            1,
            int((ensure_utc(latest_reset.resend_available_at) - now).total_seconds()),
        )
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Please wait {wait_s} seconds before requesting another verification code.",
        )

    # Invalidate previously issued unused reset OTPs
    await db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.user_id == user_id,
            PasswordResetToken.used_at.is_(None),
            PasswordResetToken.invalidated_at.is_(None),
        )
        .values(invalidated_at=now)
    )

    otp_code = generate_numeric_otp(settings.EMAIL_OTP_LENGTH)
    otp_salt = generate_otp_salt()
    otp_digest = hash_otp(otp_code, email=user_email, salt=otp_salt)

    reset_record = PasswordResetToken(
        user_id=user_id,
        token_hash=otp_digest,
        otp_salt=otp_salt,
        attempt_count=0,
        max_attempts=settings.EMAIL_OTP_MAX_ATTEMPTS,
        expires_at=now + timedelta(minutes=settings.EMAIL_OTP_EXPIRE_MINUTES),
        resend_available_at=now + timedelta(seconds=cooldown_seconds),
    )
    db.add(reset_record)
    await db.flush()

    from app.services import notification_service

    try:
        await notification_service.send_password_reset_otp_email(
            to_email=user_email,
            full_name=user_name,
            otp_code=otp_code,
            expire_minutes=settings.EMAIL_OTP_EXPIRE_MINUTES,
        )
    except Exception as exc:
        await db.rollback()
        logger.warning(f"Password reset OTP email dispatch failed for user {user_id}: {exc}")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to deliver verification code email right now. Please try again shortly.",
        )

    db.add(
        AuditLog(
            actor_user_id=user_id,
            action="auth.password_reset_otp_sent",
            resource_type="user",
            resource_id=str(user_id),
            details={"ip_address": client_ip},
        )
    )
    await db.commit()
    return generic_response


async def confirm_password_reset(
    db: AsyncSession,
    payload: PasswordResetConfirmSchema,
    *,
    client_ip: Optional[str] = None,
) -> User:
    await set_rls_bypass(db, True)
    email = normalize_email(payload.email)
    otp = payload.otp.strip()
    now = utcnow()

    user = (
        await db.execute(select(User).where(User.email == email).with_for_update())
    ).scalar_one_or_none()
    if user is None or not user.is_active:
        raise BadRequestException(message="Invalid or expired password reset verification code.")

    reset_row = (
        await db.execute(
            select(PasswordResetToken)
            .where(
                PasswordResetToken.user_id == user.id,
                PasswordResetToken.invalidated_at.is_(None),
            )
            .order_by(PasswordResetToken.created_at.desc())
            .with_for_update()
            .limit(1)
        )
    ).scalar_one_or_none()

    if reset_row is None:
        raise BadRequestException(
            message="No active password reset verification code found. Please request a new OTP."
        )
    if reset_row.used_at is not None:
        raise BadRequestException(
            message="Verification code has already been used. Please request a new OTP."
        )
    if ensure_utc(reset_row.expires_at) <= now:
        raise BadRequestException(
            message="Verification code has expired. Please click Resend OTP for a new code."
        )
    if reset_row.attempt_count >= reset_row.max_attempts:
        raise BadRequestException(
            message="Maximum verification attempts exceeded. Please request a new OTP."
        )

    if not reset_row.otp_salt or not verify_otp_hash(
        otp, email=email, salt=reset_row.otp_salt, expected_hash=reset_row.token_hash
    ):
        reset_row.attempt_count += 1
        remaining = max(0, reset_row.max_attempts - reset_row.attempt_count)
        if remaining == 0:
            reset_row.invalidated_at = now
        db.add(
            AuditLog(
                actor_user_id=user.id,
                action="auth.password_reset_otp_failed",
                resource_type="user",
                resource_id=str(user.id),
                details={"attempts": reset_row.attempt_count, "ip_address": client_ip},
            )
        )
        await db.commit()
        if remaining == 0:
            raise BadRequestException(
                message="Maximum verification attempts exceeded. Please request a new OTP."
            )
        raise BadRequestException(
            message=f"Invalid verification code. {remaining} attempt(s) remaining."
        )

    user.hashed_password = await asyncio.to_thread(hash_password, payload.new_password)
    if not getattr(user, "email_verified", True):
        user.email_verified = True
        user.email_verified_at = now
    reset_row.used_at = now
    await db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.id != reset_row.id,
            PasswordResetToken.invalidated_at.is_(None),
        )
        .values(invalidated_at=now)
    )
    db.add(
        AuditLog(
            actor_user_id=user.id,
            action="auth.password_reset_completed",
            resource_type="user",
            resource_id=str(user.id),
            details={"ip_address": client_ip},
        )
    )
    await db.commit()

    # Revoke all active sessions after password reset
    await revoke_all_user_sessions(db, user.id, reason="password_reset")
    loaded = await get_user_with_memberships(db, user.id)
    return loaded or user
