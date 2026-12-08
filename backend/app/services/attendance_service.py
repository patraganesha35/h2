import io
import secrets
from datetime import date, datetime, time, timedelta
from typing import Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urlparse
from uuid import UUID

import segno
from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.logging import get_logger
from app.core.security import ensure_utc, utcnow
from app.core.tenancy import ensure_tenant_match, set_rls_bypass, set_tenant_context
from app.models.hotel import Hotel, HotelStatus
from app.models.tenant import (
    AttendanceRecord,
    CreditAccount,
    CreditTransaction,
    CreditTransactionType,
    DailyMenu,
    HotelClosure,
    HotelQrCode,
    MealCancellation,
    MealReservation,
    MealReservationStatus,
    MealServiceControl,
    MealTypeConfig,
    Subscription,
    SubscriptionStatus,
)
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.attendance import (
    AttendanceRecordView,
    CheckInConfirmationResponse,
    CheckInRequest,
    MealServiceSummaryItem,
    OwnerAttendanceSummaryResponse,
    PermanentQrResponse,
    QrScanResolutionResponse,
    ScannedServiceOption,
    ScannedSubscriptionOption,
    ServiceControlResponse,
    StudentAttendanceHistoryItem,
)
from app.services import credit_service
from app.services.hotel_service import record_audit_log

logger = get_logger(__name__)


def extract_qr_token(raw_input: str) -> str:
    """Extract the opaque hotel QR token from either a scanned URL or a raw token string."""
    cleaned = raw_input.strip()
    if "?" in cleaned or cleaned.startswith(("http://", "https://", "/")):
        parsed = urlparse(cleaned)
        qs = parse_qs(parsed.query)
        for key in ("qr", "token", "code"):
            vals = qs.get(key)
            if vals and vals[0].strip():
                return vals[0].strip()
    return cleaned


def build_qr_scan_url(qr_token: str) -> str:
    base = settings.FRONTEND_PUBLIC_URL.rstrip("/")
    return f"{base}/student/scanner?qr={qr_token}"


def render_qr_svg(scan_url: str) -> str:
    """Render an ISO/IEC 18004 SVG QR graphic without adding any expiry/dynamic state."""
    qr = segno.make(scan_url, error="m")
    buf = io.BytesIO()
    qr.save(buf, kind="svg", scale=6, border=2, xmldecl=False, dark="#000000", light="#ffffff")
    return buf.getvalue().decode("utf-8")


def serialize_permanent_qr(qr: HotelQrCode, hotel: Hotel) -> PermanentQrResponse:
    scan_url = build_qr_scan_url(qr.qr_token)
    return PermanentQrResponse(
        id=qr.id,
        hotel_id=qr.hotel_id,
        hotel_name=hotel.name,
        qr_token=qr.qr_token,
        scan_url=scan_url,
        svg_markup=render_qr_svg(scan_url),
        version=qr.version,
        is_active=qr.is_active,
        created_at=qr.created_at,
    )


async def ensure_permanent_qr_for_hotel(
    db: AsyncSession,
    *,
    hotel: Hotel,
    actor_user_id: Optional[UUID] = None,
) -> HotelQrCode:
    """
    Guarantee an approved hotel has exactly one active permanent QR code.
    Idempotent: never rotates an existing active permanent QR code.
    """
    existing = (
        await db.execute(
            select(HotelQrCode).where(
                HotelQrCode.hotel_id == hotel.id,
                HotelQrCode.is_active.is_(True),
                HotelQrCode.revoked_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    max_ver = (
        await db.execute(
            select(func.coalesce(func.max(HotelQrCode.version), 0)).where(
                HotelQrCode.hotel_id == hotel.id
            )
        )
    ).scalar() or 0

    qr = HotelQrCode(
        hotel_id=hotel.id,
        qr_token=f"mp_qr_{secrets.token_urlsafe(24)}",
        version=int(max_ver) + 1,
        is_active=True,
        created_by_user_id=actor_user_id,
    )
    db.add(qr)
    await db.flush()
    record_audit_log(
        db,
        hotel_id=hotel.id,
        actor_user_id=actor_user_id,
        action="hotel_qr.generated",
        resource_type="hotel_qr_code",
        resource_id=str(qr.id),
        details={"version": qr.version},
    )
    return qr


async def get_or_create_owner_permanent_qr(
    db: AsyncSession,
    *,
    hotel: Hotel,
    owner_user: User,
) -> PermanentQrResponse:
    if hotel.status != HotelStatus.APPROVED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Permanent QR code is issued only after the hotel is approved",
        )
    existing = (
        await db.execute(
            select(HotelQrCode).where(
                HotelQrCode.hotel_id == hotel.id,
                HotelQrCode.is_active.is_(True),
                HotelQrCode.revoked_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if existing is None:
        existing = await ensure_permanent_qr_for_hotel(
            db, hotel=hotel, actor_user_id=owner_user.id
        )
        await db.commit()
        await db.refresh(existing)
    return serialize_permanent_qr(existing, hotel)


async def revoke_and_replace_permanent_qr(
    db: AsyncSession,
    *,
    hotel: Hotel,
    owner_user: User,
    reason: str,
) -> PermanentQrResponse:
    if hotel.status != HotelStatus.APPROVED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only approved hotels can replace a permanent QR code",
        )

    active_rows = (
        await db.execute(
            select(HotelQrCode)
            .where(
                HotelQrCode.hotel_id == hotel.id,
                HotelQrCode.is_active.is_(True),
            )
            .with_for_update()
        )
    ).scalars().all()

    now = utcnow()
    previous_version = 0
    for old in active_rows:
        previous_version = max(previous_version, old.version)
        old.is_active = False
        old.revoked_at = now
        old.revoked_by_user_id = owner_user.id
        old.revocation_reason = reason.strip()

    await db.flush()

    max_ver = (
        await db.execute(
            select(func.coalesce(func.max(HotelQrCode.version), 0)).where(
                HotelQrCode.hotel_id == hotel.id
            )
        )
    ).scalar() or previous_version

    replacement = HotelQrCode(
        hotel_id=hotel.id,
        qr_token=f"mp_qr_{secrets.token_urlsafe(24)}",
        version=int(max_ver) + 1,
        is_active=True,
        created_by_user_id=owner_user.id,
    )
    db.add(replacement)
    await db.flush()

    record_audit_log(
        db,
        hotel_id=hotel.id,
        actor_user_id=owner_user.id,
        action="hotel_qr.revoked_and_replaced",
        resource_type="hotel_qr_code",
        resource_id=str(replacement.id),
        details={
            "previous_version": previous_version,
            "new_version": replacement.version,
            "reason": reason.strip(),
        },
    )
    await db.commit()
    await db.refresh(replacement)
    return serialize_permanent_qr(replacement, hotel)


async def _load_qr_and_hotel(db: AsyncSession, qr_input: str) -> Tuple[HotelQrCode, Hotel]:
    token = extract_qr_token(qr_input)
    await set_rls_bypass(db, True)
    qr = (
        await db.execute(select(HotelQrCode).where(HotelQrCode.qr_token == token))
    ).scalar_one_or_none()
    if qr is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Invalid hotel QR code",
        )

    hotel = (await db.execute(select(Hotel).where(Hotel.id == qr.hotel_id))).scalar_one_or_none()
    if hotel is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Hotel associated with this QR code was not found",
        )

    if not qr.is_active or qr.revoked_at is not None:
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="This hotel QR code has been revoked. Please scan the replacement QR displayed by the hotel.",
        )

    if not hotel.is_active or hotel.status != HotelStatus.APPROVED:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Hotel is currently not accepting attendance (status: {hotel.status.value})",
        )

    return qr, hotel


async def _get_service_open_map(
    db: AsyncSession,
    hotel_id: UUID,
    service_date: date,
) -> Dict[str, bool]:
    rows = (
        await db.execute(
            select(MealServiceControl).where(
                MealServiceControl.hotel_id == hotel_id,
                MealServiceControl.service_date == service_date,
            )
        )
    ).scalars().all()
    return {row.meal_type.upper(): bool(row.is_open) for row in rows}


async def _get_hotel_meal_type_codes(db: AsyncSession, hotel_id: UUID) -> List[str]:
    rows = (
        await db.execute(
            select(MealTypeConfig.code)
            .where(MealTypeConfig.hotel_id == hotel_id, MealTypeConfig.is_active.is_(True))
            .order_by(MealTypeConfig.display_order.asc())
        )
    ).scalars().all()
    return list(rows) if rows else ["BREAKFAST", "LUNCH", "EVENING_SNACKS", "DINNER"]


async def _evaluate_service_for_subscription(
    db: AsyncSession,
    *,
    hotel: Hotel,
    subscription: Subscription,
    account: CreditAccount,
    service_date: date,
    now_local: datetime,
    meal_type: str,
    open_map: Dict[str, bool],
) -> ScannedServiceOption:
    normalized = meal_type.strip().upper().replace(" ", "_")
    service_start_local, service_end_local, _, start_str, end_str = (
        credit_service.resolve_meal_schedule_and_deadline(hotel, subscription, service_date, normalized)
    )
    is_open = open_map.get(normalized, True)
    within_window = service_start_local <= now_local <= service_end_local

    closure = await credit_service._is_slot_closed(db, hotel.id, service_date, normalized)
    is_closed = closure is not None

    cancelled = (
        await db.execute(
            select(MealCancellation.id).where(
                MealCancellation.subscription_id == subscription.id,
                MealCancellation.meal_date == service_date,
                MealCancellation.meal_type == normalized,
            )
        )
    ).scalar_one_or_none() is not None

    already_checked = (
        await db.execute(
            select(AttendanceRecord.id).where(
                AttendanceRecord.subscription_id == subscription.id,
                AttendanceRecord.service_date == service_date,
                AttendanceRecord.meal_type == normalized,
            )
        )
    ).scalar_one_or_none() is not None

    reservation = (
        await db.execute(
            select(MealReservation).where(
                MealReservation.subscription_id == subscription.id,
                MealReservation.meal_date == service_date,
                MealReservation.meal_type == normalized,
            )
        )
    ).scalar_one_or_none()
    if reservation is not None and reservation.status == MealReservationStatus.CONSUMED.value:
        already_checked = True

    settings_dict = credit_service.get_effective_hotel_settings(hotel)
    hotel_days = {str(d).lower() for d in (settings_dict.get("service_days") or [])}
    snapshot = dict(subscription.plan_snapshot or {})
    plan_days = {str(d).lower() for d in (snapshot.get("eligible_days") or [])}
    included_meals = {str(m).upper() for m in (snapshot.get("included_meal_types") or [])}
    weekday = service_date.strftime("%A").lower()

    # Check available credits accounting for reservations OTHER than this slot
    other_reserved = account.reserved_credits
    if reservation is not None and reservation.status == MealReservationStatus.RESERVED.value and other_reserved > 0:
        other_reserved -= 1
    usable_credits = account.current_balance - other_reserved

    block_reason: Optional[str] = None
    if already_checked:
        block_reason = "ALREADY_CHECKED_IN"
    elif is_closed:
        block_reason = f"Hotel closed: {closure.reason}" if closure else "Hotel closed"
    elif not is_open:
        block_reason = f"{normalized} attendance is currently closed by the hotel"
    elif cancelled:
        block_reason = "Meal was cancelled"
    elif included_meals and normalized not in included_meals:
        block_reason = f"{normalized} is not included in this subscription plan"
    elif (hotel_days and weekday not in hotel_days) or (plan_days and weekday not in plan_days):
        block_reason = f"Plan does not include service on {weekday}"
    elif not within_window:
        block_reason = (
            f"Outside service window ({start_str}–{end_str} "
            f"{credit_service.get_hotel_timezone_name(hotel)})"
        )
    elif usable_credits < 1:
        block_reason = "Insufficient meal credits remaining"

    return ScannedServiceOption(
        meal_type=normalized,
        service_start=start_str,
        service_end=end_str,
        is_open=is_open,
        within_service_window=within_window,
        is_hotel_closed=is_closed,
        eligible_to_check_in=(block_reason is None),
        already_checked_in=already_checked,
        is_cancelled=cancelled,
        block_reason=block_reason,
    )


async def resolve_permanent_qr_for_student(
    db: AsyncSession,
    *,
    student_user: User,
    qr_input: str,
    now_utc: Optional[datetime] = None,
) -> QrScanResolutionResponse:
    qr, hotel = await _load_qr_and_hotel(db, qr_input)
    await set_tenant_context(db, hotel.id)

    now_local = credit_service.get_hotel_local_now(hotel, now_utc)
    today_local = now_local.date()
    tz = credit_service.get_hotel_tz(hotel)
    open_map = await _get_service_open_map(db, hotel.id, today_local)

    subs = (
        await db.execute(
            select(Subscription)
            .where(
                Subscription.student_user_id == student_user.id,
                Subscription.hotel_id == hotel.id,
            )
            .order_by(Subscription.created_at.desc())
        )
    ).scalars().all()

    dirty = False
    options: List[ScannedSubscriptionOption] = []
    for sub in subs:
        did_expire, _, _ = await credit_service.apply_expiry_and_rollover_for_subscription(
            db, sub, hotel=hotel, now_utc=now_utc
        )
        if did_expire:
            dirty = True
        if sub.status != SubscriptionStatus.ACTIVE.value:
            continue
        start_local = ensure_utc(sub.starts_at).astimezone(tz).date()
        end_local = ensure_utc(sub.ends_at).astimezone(tz).date()
        if not (start_local <= today_local < end_local or (start_local == end_local == today_local)):
            continue

        account = await credit_service.ensure_credit_account_and_initial_credits(db, sub, hotel=hotel)
        snapshot = dict(sub.plan_snapshot or {})
        plan_name = str(snapshot.get("name") or "Meal Subscription")
        meal_types = [
            str(m).upper() for m in (snapshot.get("included_meal_types") or ["BREAKFAST", "LUNCH", "DINNER"])
        ]

        service_opts = [
            await _evaluate_service_for_subscription(
                db,
                hotel=hotel,
                subscription=sub,
                account=account,
                service_date=today_local,
                now_local=now_local,
                meal_type=mt,
                open_map=open_map,
            )
            for mt in meal_types
        ]

        options.append(
            ScannedSubscriptionOption(
                subscription_id=sub.id,
                plan_name=plan_name,
                status=sub.status,
                available_credits=max(0, account.current_balance - account.reserved_credits),
                current_balance=account.current_balance,
                starts_at=sub.starts_at,
                ends_at=sub.ends_at,
                eligible_services=service_opts,
            )
        )

    record_audit_log(
        db,
        hotel_id=hotel.id,
        actor_user_id=student_user.id,
        action="attendance.qr_scanned",
        resource_type="hotel_qr_code",
        resource_id=str(qr.id),
        details={"service_date": today_local.isoformat(), "eligible_subscriptions": len(options)},
    )
    if dirty:
        await db.commit()
    else:
        await db.commit()

    return QrScanResolutionResponse(
        hotel_id=hotel.id,
        hotel_name=hotel.name,
        hotel_city=hotel.city,
        hotel_timezone=credit_service.get_hotel_timezone_name(hotel),
        service_date=today_local,
        qr_version=qr.version,
        subscriptions=options,
    )


async def check_in_with_permanent_qr(
    db: AsyncSession,
    *,
    student_user: User,
    payload: CheckInRequest,
    now_utc: Optional[datetime] = None,
) -> CheckInConfirmationResponse:
    """
    Atomically verify QR + hotel + service window + student subscription + credit balance,
    deduct 1 meal credit, and record AttendanceRecord in one locked DB transaction.
    """
    # 1. Authenticate QR & hotel first (no trust in client-side time/hotel/credits)
    student_id_val = student_user.id
    student_name_val = student_user.full_name
    qr, hotel = await _load_qr_and_hotel(db, payload.qr_input)
    hotel_id_val = hotel.id
    hotel_name_val = hotel.name
    await set_tenant_context(db, hotel_id_val)

    now_utc_effective = ensure_utc(now_utc) if now_utc is not None else utcnow()
    now_local = credit_service.get_hotel_local_now(hotel, now_utc_effective)
    today_local = now_local.date()
    tz = credit_service.get_hotel_tz(hotel)
    normalized_meal = payload.meal_type

    # 2. Safe network retry via per-student idempotency key
    existing_replay = (
        await db.execute(
            select(AttendanceRecord).where(
                AttendanceRecord.student_user_id == student_user.id,
                AttendanceRecord.idempotency_key == payload.idempotency_key,
            )
        )
    ).scalar_one_or_none()
    if existing_replay is not None:
        account = (
            await db.execute(
                select(CreditAccount).where(CreditAccount.subscription_id == existing_replay.subscription_id)
            )
        ).scalar_one_or_none()
        return CheckInConfirmationResponse(
            attendance_id=existing_replay.id,
            status=existing_replay.status,
            hotel_id=hotel.id,
            hotel_name=hotel.name,
            subscription_id=existing_replay.subscription_id,
            student_name=student_user.full_name,
            service_date=existing_replay.service_date,
            meal_type=existing_replay.meal_type,
            scanned_at=existing_replay.scanned_at,
            credits_remaining=account.current_balance if account else 0,
            available_credits=max(0, account.current_balance - account.reserved_credits) if account else 0,
            credit_transaction_id=existing_replay.credit_transaction_id,
            idempotent_replay=True,
            message="Check-in confirmed (safe idempotent retry; no duplicate credit deducted).",
        )

    # 3. Lock subscription and verify ownership + hotel scoping
    subscription = (
        await db.execute(
            select(Subscription)
            .where(Subscription.id == payload.subscription_id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if subscription is None or subscription.student_user_id != student_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not own the selected subscription",
        )
    if subscription.hotel_id != hotel.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Selected subscription does not belong to the scanned hotel",
        )

    # 4. Sync expiry & check ACTIVE validity range in hotel-local date
    await credit_service.apply_expiry_and_rollover_for_subscription(
        db, subscription, hotel=hotel, now_utc=now_utc_effective
    )
    if subscription.status != SubscriptionStatus.ACTIVE.value:
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Subscription is not active (status: {subscription.status})",
        )

    start_local = ensure_utc(subscription.starts_at).astimezone(tz).date()
    end_local = ensure_utc(subscription.ends_at).astimezone(tz).date()
    if not (start_local <= today_local < end_local or (start_local == end_local == today_local)):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Subscription is not valid for today's service date",
        )

    # 5. Lock CreditAccount and check duplicate attendance / meal rules
    account = await credit_service.ensure_credit_account_and_initial_credits(db, subscription, hotel=hotel)
    open_map = await _get_service_open_map(db, hotel.id, today_local)
    svc_eval = await _evaluate_service_for_subscription(
        db,
        hotel=hotel,
        subscription=subscription,
        account=account,
        service_date=today_local,
        now_local=now_local,
        meal_type=normalized_meal,
        open_map=open_map,
    )

    if svc_eval.already_checked_in:
        record_audit_log(
            db,
            hotel_id=hotel.id,
            actor_user_id=student_user.id,
            action="attendance.duplicate_blocked",
            resource_type="attendance_record",
            resource_id=str(subscription.id),
            details={"service_date": today_local.isoformat(), "meal_type": normalized_meal},
        )
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="ALREADY_CHECKED_IN: Attendance has already been recorded for this meal service today",
        )

    if not svc_eval.eligible_to_check_in:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=svc_eval.block_reason or "Not eligible to check in for this meal service",
        )

    # 6. Atomic reservation update + credit deduction + AttendanceRecord insert in one transaction
    reservation = (
        await db.execute(
            select(MealReservation)
            .where(
                MealReservation.subscription_id == subscription.id,
                MealReservation.meal_date == today_local,
                MealReservation.meal_type == normalized_meal,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()

    try:
        if reservation is None:
            reservation = MealReservation(
                hotel_id=hotel.id,
                subscription_id=subscription.id,
                credit_account_id=account.id,
                student_user_id=student_user.id,
                meal_date=today_local,
                meal_type=normalized_meal,
                status=MealReservationStatus.CONSUMED.value,
                credit_deducted=True,
                consumed_at=now_utc_effective,
            )
            db.add(reservation)
        else:
            if reservation.status == MealReservationStatus.RESERVED.value and account.reserved_credits > 0:
                account.reserved_credits -= 1
            reservation.status = MealReservationStatus.CONSUMED.value
            reservation.credit_deducted = True
            reservation.consumed_at = now_utc_effective

        tx = await credit_service._append_ledger_tx(
            db,
            account=account,
            subscription=subscription,
            amount=-1,
            transaction_type=CreditTransactionType.MEAL_CONSUMED,
            reference_id=f"att:{today_local.isoformat()}:{normalized_meal}",
            idempotency_key=f"consume:{subscription.id}:{today_local.isoformat()}:{normalized_meal}",
            description=f"Checked in via permanent hotel QR for {normalized_meal} on {today_local.isoformat()}",
            created_by_user_id=student_user.id,
        )

        attendance = AttendanceRecord(
            hotel_id=hotel.id,
            subscription_id=subscription.id,
            student_user_id=student_user.id,
            service_date=today_local,
            meal_type=normalized_meal,
            qr_code_id=qr.id,
            credit_transaction_id=tx.id,
            idempotency_key=payload.idempotency_key,
            status="CHECKED_IN",
            scanned_at=now_utc_effective,
        )
        db.add(attendance)
        await db.flush()

        record_audit_log(
            db,
            hotel_id=hotel.id,
            actor_user_id=student_user.id,
            action="attendance.checked_in",
            resource_type="attendance_record",
            resource_id=str(attendance.id),
            details={
                "subscription_id": str(subscription.id),
                "service_date": today_local.isoformat(),
                "meal_type": normalized_meal,
                "qr_version": qr.version,
                "credits_remaining": account.current_balance,
            },
        )
        await db.commit()
        await db.refresh(attendance)
    except IntegrityError:
        await db.rollback()
        existing_idemp = (
            await db.execute(
                select(AttendanceRecord).where(
                    AttendanceRecord.student_user_id == student_id_val,
                    AttendanceRecord.idempotency_key == payload.idempotency_key,
                )
            )
        ).scalar_one_or_none()
        if existing_idemp is not None:
            acc_reloaded = (
                await db.execute(
                    select(CreditAccount).where(CreditAccount.subscription_id == existing_idemp.subscription_id)
                )
            ).scalar_one_or_none()
            return CheckInConfirmationResponse(
                attendance_id=existing_idemp.id,
                status=existing_idemp.status,
                hotel_id=hotel_id_val,
                hotel_name=hotel_name_val,
                subscription_id=existing_idemp.subscription_id,
                student_name=student_name_val,
                service_date=existing_idemp.service_date,
                meal_type=existing_idemp.meal_type,
                scanned_at=existing_idemp.scanned_at,
                credits_remaining=acc_reloaded.current_balance if acc_reloaded else 0,
                available_credits=(
                    max(0, acc_reloaded.current_balance - acc_reloaded.reserved_credits)
                    if acc_reloaded
                    else 0
                ),
                credit_transaction_id=existing_idemp.credit_transaction_id,
                idempotent_replay=True,
                message="Check-in confirmed (safe idempotent retry; no duplicate credit deducted).",
            )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="ALREADY_CHECKED_IN: Simultaneous scan blocked because attendance was already recorded",
        )
    except Exception:
        await db.rollback()
        raise

    resp = CheckInConfirmationResponse(
        attendance_id=attendance.id,
        status=attendance.status,
        hotel_id=hotel_id_val,
        hotel_name=hotel_name_val,
        subscription_id=subscription.id,
        student_name=student_name_val,
        service_date=attendance.service_date,
        meal_type=attendance.meal_type,
        scanned_at=attendance.scanned_at,
        credits_remaining=account.current_balance,
        available_credits=max(0, account.current_balance - account.reserved_credits),
        credit_transaction_id=tx.id,
        idempotent_replay=False,
        message=f"Checked in for {normalized_meal} on {today_local.isoformat()}. 1 meal credit deducted.",
    )

    # Non-blocking notification after atomic attendance + credit deduction commits
    from app.models.notification import NotificationEventType
    from app.services import notification_service

    await notification_service.emit_notification_safe(
        db,
        user_id=student_id_val,
        hotel_id=hotel_id_val,
        event_type=NotificationEventType.SUCCESSFUL_ATTENDANCE.value,
        title=f"Meal Check-In Confirmed — {normalized_meal}",
        body=(
            f"Checked in at {hotel_name_val} for {normalized_meal} on {today_local.isoformat()}. "
            f"1 credit deducted ({resp.available_credits} available)."
        ),
        payload={"attendance_id": str(resp.attendance_id), "meal_type": normalized_meal},
        dedup_key=f"att_ok:{resp.attendance_id}",
    )

    return resp


async def set_meal_service_open_state(
    db: AsyncSession,
    *,
    hotel: Hotel,
    owner_user: User,
    meal_type: str,
    service_date: Optional[date],
    is_open: bool,
) -> ServiceControlResponse:
    effective_date = service_date or credit_service.get_hotel_local_now(hotel).date()
    normalized = meal_type.strip().upper().replace(" ", "_")

    row = (
        await db.execute(
            select(MealServiceControl)
            .where(
                MealServiceControl.hotel_id == hotel.id,
                MealServiceControl.service_date == effective_date,
                MealServiceControl.meal_type == normalized,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()

    if row is None:
        row = MealServiceControl(
            hotel_id=hotel.id,
            service_date=effective_date,
            meal_type=normalized,
            is_open=is_open,
            updated_by_user_id=owner_user.id,
        )
        db.add(row)
    else:
        row.is_open = is_open
        row.updated_by_user_id = owner_user.id

    record_audit_log(
        db,
        hotel_id=hotel.id,
        actor_user_id=owner_user.id,
        action="attendance.service_gate_toggled",
        resource_type="meal_service_control",
        resource_id=f"{effective_date.isoformat()}:{normalized}",
        details={"service_date": effective_date.isoformat(), "meal_type": normalized, "is_open": is_open},
    )
    await db.commit()
    await db.refresh(row)
    return ServiceControlResponse(
        hotel_id=hotel.id,
        service_date=row.service_date,
        meal_type=row.meal_type,
        is_open=row.is_open,
        updated_at=row.updated_at,
    )


async def get_owner_attendance_summary(
    db: AsyncSession,
    *,
    hotel: Hotel,
    target_date: Optional[date] = None,
) -> OwnerAttendanceSummaryResponse:
    effective_date = target_date or credit_service.get_hotel_local_now(hotel).date()
    meal_codes = await _get_hotel_meal_type_codes(db, hotel.id)
    open_map = await _get_service_open_map(db, hotel.id, effective_date)
    settings_dict = credit_service.get_effective_hotel_settings(hotel)
    windows = settings_dict.get("meal_service_windows") or {}

    att_counts_rows = (
        await db.execute(
            select(AttendanceRecord.meal_type, func.count(AttendanceRecord.id))
            .where(
                AttendanceRecord.hotel_id == hotel.id,
                AttendanceRecord.service_date == effective_date,
            )
            .group_by(AttendanceRecord.meal_type)
        )
    ).all()
    checked_map = {str(m).upper(): int(cnt) for m, cnt in att_counts_rows}

    breakdown: List[MealServiceSummaryItem] = []
    total_expected = 0
    total_checked_in = 0
    total_cancelled = 0
    total_pending = 0

    for code in meal_codes:
        norm = code.strip().upper().replace(" ", "_")
        exp_item = await credit_service.compute_expected_meal_count(db, hotel, effective_date, norm)
        checked_in = checked_map.get(norm, 0)
        pending = max(0, exp_item.expected_meal_count - checked_in)
        win = windows.get(norm) or {}
        breakdown.append(
            MealServiceSummaryItem(
                meal_type=norm,
                service_start=str(win.get("service_start") or "12:00"),
                service_end=str(win.get("service_end") or "14:30"),
                is_open=open_map.get(norm, True),
                expected_meals=exp_item.expected_meal_count,
                checked_in_count=checked_in,
                cancelled_count=exp_item.cancelled_count,
                pending_arrivals=pending,
            )
        )
        total_expected += exp_item.expected_meal_count
        total_checked_in += checked_in
        total_cancelled += exp_item.cancelled_count
        total_pending += pending

    recent_rows = (
        await db.execute(
            select(AttendanceRecord, User.full_name, User.email)
            .join(User, User.id == AttendanceRecord.student_user_id)
            .where(
                AttendanceRecord.hotel_id == hotel.id,
                AttendanceRecord.service_date == effective_date,
            )
            .order_by(AttendanceRecord.scanned_at.desc())
            .limit(50)
        )
    ).all()

    recent_attendance = [
        AttendanceRecordView(
            id=att.id,
            hotel_id=att.hotel_id,
            subscription_id=att.subscription_id,
            student_user_id=att.student_user_id,
            student_name=full_name,
            student_email=email,
            service_date=att.service_date,
            meal_type=att.meal_type,
            status=att.status,
            scanned_at=att.scanned_at,
        )
        for att, full_name, email in recent_rows
    ]

    return OwnerAttendanceSummaryResponse(
        hotel_id=hotel.id,
        hotel_name=hotel.name,
        hotel_timezone=credit_service.get_hotel_timezone_name(hotel),
        service_date=effective_date,
        expected_meals=total_expected,
        total_checked_in=total_checked_in,
        cancelled_meals=total_cancelled,
        pending_arrivals=total_pending,
        meal_breakdown=breakdown,
        recent_attendance=recent_attendance,
    )


async def list_student_attendance_history(
    db: AsyncSession,
    *,
    student_user: User,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedResponse[StudentAttendanceHistoryItem]:
    await set_rls_bypass(db, True)
    total = int(
        (
            await db.execute(
                select(func.count(AttendanceRecord.id)).where(
                    AttendanceRecord.student_user_id == student_user.id
                )
            )
        ).scalar()
        or 0
    )
    offset = (page - 1) * page_size
    rows = (
        await db.execute(
            select(AttendanceRecord, Hotel.name)
            .join(Hotel, Hotel.id == AttendanceRecord.hotel_id)
            .where(AttendanceRecord.student_user_id == student_user.id)
            .order_by(AttendanceRecord.scanned_at.desc())
            .offset(offset)
            .limit(page_size)
        )
    ).all()

    # Load published menu items served for the matched (hotel_id, service_date, meal_type) slots
    menu_lookup: Dict[Tuple[UUID, date, str], List[str]] = {}
    if rows:
        hotel_ids = list({att.hotel_id for att, _ in rows})
        dates = list({att.service_date for att, _ in rows})
        menus = (
            await db.execute(
                select(DailyMenu)
                .options(selectinload(DailyMenu.menu_items))
                .where(
                    DailyMenu.hotel_id.in_(hotel_ids),
                    DailyMenu.menu_date.in_(dates),
                    DailyMenu.is_active.is_(True),
                )
            )
        ).scalars().all()
        for m in menus:
            names = [mi.item_name for mi in (m.menu_items or []) if mi.is_available]
            if not names and m.items_summary:
                names = [part.strip() for part in m.items_summary.split(",") if part.strip()]
            menu_lookup[(m.hotel_id, m.menu_date, m.meal_type.upper())] = names

    items = [
        StudentAttendanceHistoryItem(
            id=att.id,
            hotel_id=att.hotel_id,
            hotel_name=h_name,
            subscription_id=att.subscription_id,
            service_date=att.service_date,
            meal_type=att.meal_type,
            status=att.status,
            scanned_at=att.scanned_at,
            food_served=menu_lookup.get(
                (att.hotel_id, att.service_date, att.meal_type.upper()), []
            ),
        )
        for att, h_name in rows
    ]
    return PaginatedResponse.create(items=items, total=total, page=page, page_size=page_size)
