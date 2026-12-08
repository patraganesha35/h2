from datetime import date, datetime, time, timedelta, timezone, tzinfo
from typing import Dict, List, Optional, Tuple
from uuid import UUID
from zoneinfo import ZoneInfoNotFoundError

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.core.security import ensure_utc, utcnow
from app.core.tenancy import ensure_tenant_match, set_rls_bypass, set_tenant_context
from app.core.timezone_utils import is_supported_timezone, resolve_timezone
from app.models.hotel import Hotel, default_hotel_settings, default_meal_service_windows
from app.models.tenant import (
    AttendanceRecord,
    CreditAccount,
    CreditAccountStatus,
    CreditExpiryPolicy,
    CreditTransaction,
    CreditTransactionType,
    HotelClosure,
    MealCancellation,
    MealPlan,
    MealReservation,
    MealReservationStatus,
    MealTypeConfig,
    RolloverPolicy,
    Subscription,
    SubscriptionStatus,
)
from app.models.user import User
from app.schemas.credit import (
    AdminCreditAdjustmentRequest,
    CreditAccountDetailResponse,
    CreditAccountResponse,
    CreditTransactionResponse,
    ExpectedMealCountItem,
    ExpiryRunResponse,
    HotelClosureCreateRequest,
    HotelClosureResponse,
    MealBookRequest,
    MealCancellationConfirmationResponse,
    MealCancelRequest,
    MealDeductRequest,
    MealWalletResponse,
    ReconciliationReportResponse,
    UpcomingMealSlotResponse,
)
from app.services.hotel_service import record_audit_log

logger = get_logger(__name__)


def get_hotel_timezone_name(hotel: Optional[Hotel]) -> str:
    if hotel and isinstance(hotel.settings, dict):
        tz_name = str(hotel.settings.get("timezone") or "Asia/Kolkata")
        if is_supported_timezone(tz_name):
            return tz_name
    return "Asia/Kolkata"


def get_hotel_tz(hotel: Optional[Hotel]) -> tzinfo:
    try:
        return resolve_timezone(get_hotel_timezone_name(hotel))
    except ZoneInfoNotFoundError:
        return resolve_timezone("Asia/Kolkata")


def get_hotel_local_now(hotel: Optional[Hotel], now_utc: Optional[datetime] = None) -> datetime:
    base = ensure_utc(now_utc) if now_utc is not None else utcnow()
    return base.astimezone(get_hotel_tz(hotel))


def _parse_hhmm(raw: str) -> time:
    hh, mm = raw.strip().split(":")
    return time(hour=int(hh), minute=int(mm))


def get_effective_hotel_settings(hotel: Optional[Hotel]) -> Dict:
    base = default_hotel_settings()
    if hotel and isinstance(hotel.settings, dict):
        base.update(hotel.settings)
    if not isinstance(base.get("meal_service_windows"), dict):
        base["meal_service_windows"] = default_meal_service_windows()
    return base


def resolve_meal_schedule_and_deadline(
    hotel: Optional[Hotel],
    subscription: Subscription,
    meal_date: date,
    meal_type: str,
) -> Tuple[datetime, datetime, datetime, str, str]:
    """
    Resolve (service_start_local, service_end_local, deadline_local, start_str, end_str)
    strictly using the hotel's local timezone.
    """
    tz = get_hotel_tz(hotel)
    settings_dict = get_effective_hotel_settings(hotel)
    windows = settings_dict.get("meal_service_windows") or default_meal_service_windows()
    normalized_type = meal_type.strip().upper().replace(" ", "_")

    win = windows.get(normalized_type) or {}
    start_str = str(win.get("service_start") or "12:00")
    end_str = str(win.get("service_end") or "14:30")
    snapshot = dict(subscription.plan_snapshot or {})
    default_hours = int(snapshot.get("cancellation_deadline_hours", 3) or 3)
    deadline_hours = int(win.get("deadline_hours_before", default_hours))

    service_start_local = datetime.combine(meal_date, _parse_hhmm(start_str), tzinfo=tz)
    service_end_local = datetime.combine(meal_date, _parse_hhmm(end_str), tzinfo=tz)

    explicit_deadline = win.get("deadline_time")
    if explicit_deadline:
        deadline_local = datetime.combine(meal_date, _parse_hhmm(str(explicit_deadline)), tzinfo=tz)
    else:
        deadline_local = service_start_local - timedelta(hours=deadline_hours)

    return service_start_local, service_end_local, deadline_local, start_str, end_str


def serialize_credit_transaction(
    tx: CreditTransaction,
    *,
    created_by_email: Optional[str] = None,
) -> CreditTransactionResponse:
    return CreditTransactionResponse(
        id=tx.id,
        hotel_id=tx.hotel_id,
        account_id=tx.account_id,
        amount=tx.amount,
        balance_after=tx.balance_after,
        transaction_type=tx.transaction_type,
        reference_id=tx.reference_id,
        description=tx.description,
        created_by_user_id=tx.created_by_user_id,
        created_by_email=created_by_email,
        created_at=tx.created_at,
    )


async def _compute_ledger_sum(db: AsyncSession, account_id: UUID) -> int:
    val = (
        await db.execute(
            select(func.coalesce(func.sum(CreditTransaction.amount), 0)).where(
                CreditTransaction.account_id == account_id
            )
        )
    ).scalar()
    return int(val or 0)


async def serialize_credit_account(
    db: AsyncSession,
    account: CreditAccount,
    *,
    subscription: Optional[Subscription] = None,
    hotel: Optional[Hotel] = None,
) -> CreditAccountResponse:
    if hotel is None:
        hotel = (await db.execute(select(Hotel).where(Hotel.id == account.hotel_id))).scalar_one_or_none()
    if subscription is None:
        subscription = (
            await db.execute(select(Subscription).where(Subscription.id == account.subscription_id))
        ).scalar_one_or_none()

    ledger_sum = await _compute_ledger_sum(db, account.id)
    plan_name = "Meal Subscription"
    if subscription and isinstance(subscription.plan_snapshot, dict):
        plan_name = str(subscription.plan_snapshot.get("name") or plan_name)

    available = max(0, account.current_balance - account.reserved_credits)
    return CreditAccountResponse(
        id=account.id,
        hotel_id=account.hotel_id,
        hotel_name=hotel.name if hotel else None,
        hotel_timezone=get_hotel_timezone_name(hotel),
        subscription_id=account.subscription_id,
        student_user_id=account.student_user_id,
        plan_name=plan_name,
        initial_credits=account.initial_credits,
        current_balance=account.current_balance,
        reserved_credits=account.reserved_credits,
        available_credits=available,
        rollover_credits=account.rollover_credits,
        status=account.status,
        expires_at=account.expires_at,
        grace_ends_at=account.grace_ends_at,
        last_reconciled_at=account.last_reconciled_at,
        ledger_sum=ledger_sum,
        is_reconciled=(ledger_sum == account.current_balance),
        created_at=account.created_at,
    )


async def _append_ledger_tx(
    db: AsyncSession,
    *,
    account: CreditAccount,
    subscription: Optional[Subscription],
    amount: int,
    transaction_type: CreditTransactionType,
    description: str,
    reference_id: Optional[str] = None,
    idempotency_key: Optional[str] = None,
    created_by_user_id: Optional[UUID] = None,
) -> CreditTransaction:
    """
    Append an immutable CreditTransaction row and update CreditAccount + Subscription balance
    atomically within the caller's database transaction.
    """
    if idempotency_key:
        existing = (
            await db.execute(
                select(CreditTransaction).where(
                    CreditTransaction.account_id == account.id,
                    CreditTransaction.idempotency_key == idempotency_key,
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            return existing

    new_balance = account.current_balance + amount
    if new_balance < 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Insufficient meal credits: balance is {account.current_balance}, requested change is {amount}",
        )

    account.current_balance = new_balance
    if subscription is not None:
        subscription.meals_remaining = new_balance

    tx = CreditTransaction(
        hotel_id=account.hotel_id,
        account_id=account.id,
        amount=amount,
        balance_after=new_balance,
        transaction_type=transaction_type.value,
        reference_id=reference_id,
        idempotency_key=idempotency_key,
        description=description,
        created_by_user_id=created_by_user_id,
    )
    db.add(tx)
    await db.flush()
    return tx


async def ensure_credit_account_and_initial_credits(
    db: AsyncSession,
    subscription: Subscription,
    *,
    hotel: Optional[Hotel] = None,
    actor_user_id: Optional[UUID] = None,
) -> CreditAccount:
    """
    Idempotently create a CreditAccount for an activated subscription and issue its
    INITIAL_CREDIT ledger transaction exactly once.
    """
    account = (
        await db.execute(
            select(CreditAccount)
            .where(CreditAccount.subscription_id == subscription.id)
            .with_for_update()
        )
    ).scalar_one_or_none()

    if hotel is None:
        hotel = (await db.execute(select(Hotel).where(Hotel.id == subscription.hotel_id))).scalar_one_or_none()

    settings_dict = get_effective_hotel_settings(hotel)
    snapshot = dict(subscription.plan_snapshot or {})
    expiry_policy = str(
        snapshot.get("credit_expiry_policy")
        or settings_dict.get("default_credit_expiry_policy")
        or CreditExpiryPolicy.EXPIRE_ON_END.value
    )
    grace_days = int(
        snapshot.get("credit_grace_days")
        if snapshot.get("credit_grace_days") is not None
        else settings_dict.get("default_credit_grace_days", 0)
    )
    grace_ends_at = None
    if expiry_policy == CreditExpiryPolicy.EXPIRE_AFTER_GRACE_DAYS.value and grace_days > 0:
        grace_ends_at = ensure_utc(subscription.ends_at) + timedelta(days=grace_days)

    initial_credits = max(0, int(subscription.total_credits or subscription.meals_remaining or 0))
    if account is None:
        account = CreditAccount(
            hotel_id=subscription.hotel_id,
            subscription_id=subscription.id,
            student_user_id=subscription.student_user_id,
            initial_credits=initial_credits,
            current_balance=0,
            reserved_credits=0,
            rollover_credits=0,
            status=(
                CreditAccountStatus.EXPIRED.value
                if subscription.status == SubscriptionStatus.EXPIRED.value
                else CreditAccountStatus.ACTIVE.value
            ),
            expires_at=subscription.ends_at,
            grace_ends_at=grace_ends_at,
        )
        db.add(account)
        await db.flush()

    if initial_credits > 0:
        plan_name = str(snapshot.get("name") or "Meal Subscription")
        await _append_ledger_tx(
            db,
            account=account,
            subscription=subscription,
            amount=initial_credits,
            transaction_type=CreditTransactionType.INITIAL_CREDIT,
            reference_id=str(subscription.id),
            idempotency_key=f"init:{subscription.id}",
            description=f"Initial credit issuance ({initial_credits} credits) for {plan_name}",
            created_by_user_id=actor_user_id,
        )

    subscription.total_credits = max(subscription.total_credits, initial_credits)
    subscription.meals_remaining = account.current_balance
    return account


async def apply_refund_credit_adjustment(
    db: AsyncSession,
    *,
    subscription: Subscription,
    refund_id: UUID,
    reason: str,
    actor_user_id: Optional[UUID] = None,
) -> Optional[CreditAccount]:
    account = (
        await db.execute(
            select(CreditAccount)
            .where(CreditAccount.subscription_id == subscription.id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if account is None:
        subscription.meals_remaining = 0
        return None

    account.reserved_credits = 0
    account.status = CreditAccountStatus.REFUNDED.value
    if account.current_balance > 0:
        await _append_ledger_tx(
            db,
            account=account,
            subscription=subscription,
            amount=-account.current_balance,
            transaction_type=CreditTransactionType.REFUND_ADJUSTMENT,
            reference_id=str(refund_id),
            idempotency_key=f"refund:{refund_id}",
            description=f"Credits cleared due to refund: {reason}",
            created_by_user_id=actor_user_id,
        )
    else:
        subscription.meals_remaining = 0
    return account


async def apply_expiry_and_rollover_for_subscription(
    db: AsyncSession,
    subscription: Subscription,
    *,
    hotel: Optional[Hotel] = None,
    now_utc: Optional[datetime] = None,
    actor_user_id: Optional[UUID] = None,
) -> Tuple[bool, int, int]:
    """
    Apply subscription validity expiry & configured rollover policy to a subscription
    and its CreditAccount. Returns (expired_now, credits_expired, rollover_preserved).
    """
    now = ensure_utc(now_utc) if now_utc is not None else utcnow()
    if hotel is None:
        hotel = (await db.execute(select(Hotel).where(Hotel.id == subscription.hotel_id))).scalar_one_or_none()

    account = (
        await db.execute(
            select(CreditAccount)
            .where(CreditAccount.subscription_id == subscription.id)
            .with_for_update()
        )
    ).scalar_one_or_none()

    settings_dict = get_effective_hotel_settings(hotel)
    snapshot = dict(subscription.plan_snapshot or {})
    expiry_policy = str(
        snapshot.get("credit_expiry_policy")
        or settings_dict.get("default_credit_expiry_policy")
        or CreditExpiryPolicy.EXPIRE_ON_END.value
    )
    grace_days = int(
        snapshot.get("credit_grace_days")
        if snapshot.get("credit_grace_days") is not None
        else settings_dict.get("default_credit_grace_days", 0)
    )
    rollover_policy = str(
        snapshot.get("rollover_policy")
        or settings_dict.get("default_rollover_policy")
        or RolloverPolicy.NO_ROLLOVER.value
    )
    max_rollover = int(
        snapshot.get("max_rollover_credits")
        if snapshot.get("max_rollover_credits") is not None
        else settings_dict.get("default_max_rollover_credits", 0)
    )

    ends = ensure_utc(subscription.ends_at)
    effective_credit_end = (
        ends + timedelta(days=grace_days)
        if expiry_policy == CreditExpiryPolicy.EXPIRE_AFTER_GRACE_DAYS.value and grace_days > 0
        else ends
    )

    sub_expired = False
    if subscription.status == SubscriptionStatus.ACTIVE.value and ends <= now:
        subscription.status = SubscriptionStatus.EXPIRED.value
        sub_expired = True

    if account is None:
        return sub_expired, 0, 0

    if account.status != CreditAccountStatus.ACTIVE.value:
        return sub_expired, 0, account.rollover_credits

    # Check if credit validity itself has expired (after optional grace days)
    if now < effective_credit_end and subscription.status != SubscriptionStatus.EXPIRED.value:
        return False, 0, 0
    if now < effective_credit_end and expiry_policy == CreditExpiryPolicy.EXPIRE_AFTER_GRACE_DAYS.value and grace_days > 0:
        return sub_expired, 0, 0

    account.reserved_credits = 0
    account.status = CreditAccountStatus.EXPIRED.value

    remaining = account.current_balance
    if remaining <= 0:
        return True, 0, 0

    if rollover_policy == RolloverPolicy.FULL_ROLLOVER.value:
        rollover_kept = remaining
    elif rollover_policy == RolloverPolicy.PARTIAL_ROLLOVER.value or expiry_policy == CreditExpiryPolicy.CARRY_FORWARD_LIMITED.value:
        rollover_kept = min(remaining, max(0, max_rollover))
    else:
        rollover_kept = 0

    expire_amount = remaining - rollover_kept
    account.rollover_credits = rollover_kept

    if expire_amount > 0:
        await _append_ledger_tx(
            db,
            account=account,
            subscription=subscription,
            amount=-expire_amount,
            transaction_type=CreditTransactionType.EXPIRY,
            reference_id=str(subscription.id),
            idempotency_key=f"expiry:{account.id}",
            description=(
                f"Subscription credit expiry ({expiry_policy}); "
                f"expired {expire_amount} credit(s), rollover preserved {rollover_kept}"
            ),
            created_by_user_id=actor_user_id,
        )

    return True, expire_amount, rollover_kept


async def _is_slot_closed(
    db: AsyncSession,
    hotel_id: UUID,
    meal_date: date,
    meal_type: str,
) -> Optional[HotelClosure]:
    normalized = meal_type.strip().upper().replace(" ", "_")
    return (
        await db.execute(
            select(HotelClosure).where(
                HotelClosure.hotel_id == hotel_id,
                HotelClosure.closure_date == meal_date,
                HotelClosure.meal_type.in_(["ALL", normalized]),
            )
        )
    ).scalars().first()


async def compute_expected_meal_count(
    db: AsyncSession,
    hotel: Hotel,
    meal_date: date,
    meal_type: str,
) -> ExpectedMealCountItem:
    normalized = meal_type.strip().upper().replace(" ", "_")
    closure = await _is_slot_closed(db, hotel.id, meal_date, normalized)

    # Active subscriptions whose window includes meal_date and cover this meal_type & weekday
    active_subs = (
        await db.execute(
            select(Subscription).where(
                Subscription.hotel_id == hotel.id,
                Subscription.status == SubscriptionStatus.ACTIVE.value,
            )
        )
    ).scalars().all()

    settings_dict = get_effective_hotel_settings(hotel)
    hotel_service_days = {str(d).lower() for d in (settings_dict.get("service_days") or [])}
    weekday = meal_date.strftime("%A").lower()
    tz = get_hotel_tz(hotel)

    eligible_sub_ids: List[UUID] = []
    for sub in active_subs:
        start_local = ensure_utc(sub.starts_at).astimezone(tz).date()
        end_local = ensure_utc(sub.ends_at).astimezone(tz).date()
        if not (start_local <= meal_date < end_local or (start_local == end_local == meal_date)):
            continue
        snapshot = dict(sub.plan_snapshot or {})
        included_meals = {str(m).upper() for m in (snapshot.get("included_meal_types") or [])}
        plan_days = {str(d).lower() for d in (snapshot.get("eligible_days") or [])}
        if included_meals and normalized not in included_meals:
            continue
        if hotel_service_days and weekday not in hotel_service_days:
            continue
        if plan_days and weekday not in plan_days:
            continue
        eligible_sub_ids.append(sub.id)

    cancelled_count = int(
        (
            await db.execute(
                select(func.count(MealCancellation.id)).where(
                    MealCancellation.hotel_id == hotel.id,
                    MealCancellation.meal_date == meal_date,
                    MealCancellation.meal_type == normalized,
                )
            )
        ).scalar()
        or 0
    )

    reserved_count = int(
        (
            await db.execute(
                select(func.count(MealReservation.id)).where(
                    MealReservation.hotel_id == hotel.id,
                    MealReservation.meal_date == meal_date,
                    MealReservation.meal_type == normalized,
                    MealReservation.status == MealReservationStatus.RESERVED.value,
                )
            )
        ).scalar()
        or 0
    )

    consumed_count = int(
        (
            await db.execute(
                select(func.count(MealReservation.id)).where(
                    MealReservation.hotel_id == hotel.id,
                    MealReservation.meal_date == meal_date,
                    MealReservation.meal_type == normalized,
                    MealReservation.status == MealReservationStatus.CONSUMED.value,
                )
            )
        ).scalar()
        or 0
    )

    if closure is not None:
        expected = 0
    else:
        expected = max(0, len(eligible_sub_ids) - cancelled_count)

    return ExpectedMealCountItem(
        meal_date=meal_date,
        meal_type=normalized,
        active_subscribers=len(eligible_sub_ids),
        reserved_count=reserved_count,
        cancelled_count=cancelled_count,
        consumed_count=consumed_count,
        is_hotel_closed=closure is not None,
        expected_meal_count=expected,
    )


async def book_upcoming_meal(
    db: AsyncSession,
    *,
    student_user: User,
    payload: MealBookRequest,
    now_utc: Optional[datetime] = None,
) -> UpcomingMealSlotResponse:
    await set_rls_bypass(db, True)
    subscription = (
        await db.execute(
            select(Subscription)
            .where(
                Subscription.id == payload.subscription_id,
                Subscription.student_user_id == student_user.id,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if subscription is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subscription not found")

    await set_tenant_context(db, subscription.hotel_id)
    hotel = (await db.execute(select(Hotel).where(Hotel.id == subscription.hotel_id))).scalar_one_or_none()
    if hotel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hotel not found")

    await apply_expiry_and_rollover_for_subscription(db, subscription, hotel=hotel, now_utc=now_utc)
    if subscription.status != SubscriptionStatus.ACTIVE.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Subscription must be ACTIVE to reserve a meal (current: {subscription.status})",
        )

    account = await ensure_credit_account_and_initial_credits(db, subscription, hotel=hotel)
    if account.current_balance - account.reserved_credits < 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No available meal credits remaining to book this meal",
        )

    normalized_type = payload.meal_type
    snapshot = dict(subscription.plan_snapshot or {})
    included_meals = {str(m).upper() for m in (snapshot.get("included_meal_types") or [])}
    if included_meals and normalized_type not in included_meals:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Meal type {normalized_type} is not included in your subscription plan",
        )

    tz = get_hotel_tz(hotel)
    start_local = ensure_utc(subscription.starts_at).astimezone(tz).date()
    end_local = ensure_utc(subscription.ends_at).astimezone(tz).date()
    if not (start_local <= payload.meal_date < end_local or (start_local == end_local == payload.meal_date)):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Selected meal date is outside subscription validity dates",
        )

    settings_dict = get_effective_hotel_settings(hotel)
    hotel_days = {str(d).lower() for d in (settings_dict.get("service_days") or [])}
    plan_days = {str(d).lower() for d in (snapshot.get("eligible_days") or [])}
    weekday = payload.meal_date.strftime("%A").lower()
    if (hotel_days and weekday not in hotel_days) or (plan_days and weekday not in plan_days):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Meal service is not eligible on {weekday}",
        )

    closure = await _is_slot_closed(db, hotel.id, payload.meal_date, normalized_type)
    if closure is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Hotel is closed on {payload.meal_date} for {normalized_type}: {closure.reason}",
        )

    _, service_end_local, deadline_local, start_str, end_str = resolve_meal_schedule_and_deadline(
        hotel, subscription, payload.meal_date, normalized_type
    )
    now_local = get_hotel_local_now(hotel, now_utc)
    if now_local >= service_end_local:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot reserve a meal after service completion time",
        )

    existing_cancel = (
        await db.execute(
            select(MealCancellation).where(
                MealCancellation.subscription_id == subscription.id,
                MealCancellation.meal_date == payload.meal_date,
                MealCancellation.meal_type == normalized_type,
            )
        )
    ).scalar_one_or_none()
    if existing_cancel is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This meal slot was already cancelled and cannot be rebooked",
        )

    existing_res = (
        await db.execute(
            select(MealReservation)
            .where(
                MealReservation.subscription_id == subscription.id,
                MealReservation.meal_date == payload.meal_date,
                MealReservation.meal_type == normalized_type,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if existing_res is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Meal slot already exists with status {existing_res.status}",
        )

    reservation = MealReservation(
        hotel_id=hotel.id,
        subscription_id=subscription.id,
        credit_account_id=account.id,
        student_user_id=student_user.id,
        menu_id=payload.menu_id,
        meal_date=payload.meal_date,
        meal_type=normalized_type,
        status=MealReservationStatus.RESERVED.value,
        credit_deducted=False,
    )
    account.reserved_credits += 1
    db.add(reservation)

    try:
        await db.commit()
        await db.refresh(reservation)
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Concurrent booking detected for the same meal slot",
        )

    expected = await compute_expected_meal_count(db, hotel, payload.meal_date, normalized_type)
    can_cancel = now_local < deadline_local
    return UpcomingMealSlotResponse(
        subscription_id=subscription.id,
        hotel_id=hotel.id,
        hotel_name=hotel.name,
        hotel_timezone=get_hotel_timezone_name(hotel),
        meal_date=payload.meal_date,
        meal_type=normalized_type,
        service_start=start_str,
        service_end=end_str,
        deadline_at=deadline_local,
        deadline_local_display=deadline_local.strftime("%Y-%m-%d %H:%M %Z"),
        status=MealReservationStatus.RESERVED.value,
        reservation_id=reservation.id,
        can_book=False,
        can_cancel=can_cancel,
        block_reason=None if can_cancel else f"Cancellation deadline ({deadline_local.strftime('%H:%M %Z')}) passed",
        expected_meal_count=expected.expected_meal_count,
    )


async def cancel_upcoming_meal(
    db: AsyncSession,
    *,
    student_user: User,
    payload: MealCancelRequest,
    now_utc: Optional[datetime] = None,
) -> MealCancellationConfirmationResponse:
    """
    Cancel a meal before the hotel-local deadline.
    Enforces row locks + unique DB constraints to guarantee idempotency under simultaneous requests,
    prevents cancelling already-consumed or post-service meals, restores 1 credit once,
    and updates expected meal counts.
    """
    await set_rls_bypass(db, True)
    subscription = (
        await db.execute(
            select(Subscription)
            .where(
                Subscription.id == payload.subscription_id,
                Subscription.student_user_id == student_user.id,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if subscription is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subscription not found")

    await set_tenant_context(db, subscription.hotel_id)
    hotel = (await db.execute(select(Hotel).where(Hotel.id == subscription.hotel_id))).scalar_one_or_none()
    if hotel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hotel not found")

    await apply_expiry_and_rollover_for_subscription(db, subscription, hotel=hotel, now_utc=now_utc)
    if subscription.status != SubscriptionStatus.ACTIVE.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot cancel meals on a subscription with status {subscription.status}",
        )

    account = await ensure_credit_account_and_initial_credits(db, subscription, hotel=hotel)
    normalized_type = payload.meal_type

    tz = get_hotel_tz(hotel)
    start_local = ensure_utc(subscription.starts_at).astimezone(tz).date()
    end_local = ensure_utc(subscription.ends_at).astimezone(tz).date()
    if not (start_local <= payload.meal_date < end_local or (start_local == end_local == payload.meal_date)):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Selected meal date is outside subscription validity dates",
        )

    # Lock any existing reservation for this slot
    reservation = (
        await db.execute(
            select(MealReservation)
            .where(
                MealReservation.subscription_id == subscription.id,
                MealReservation.meal_date == payload.meal_date,
                MealReservation.meal_type == normalized_type,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()

    # Prevent duplicate cancellations
    existing_cancellation = (
        await db.execute(
            select(MealCancellation).where(
                MealCancellation.subscription_id == subscription.id,
                MealCancellation.meal_date == payload.meal_date,
                MealCancellation.meal_type == normalized_type,
            )
        )
    ).scalar_one_or_none()
    if existing_cancellation is not None or (
        reservation is not None and reservation.status == MealReservationStatus.CANCELLED.value
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Duplicate cancellation rejected: this meal has already been cancelled",
        )

    # Prevent cancelling already-consumed meals
    if reservation is not None and reservation.status == MealReservationStatus.CONSUMED.value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot cancel an already-consumed meal",
        )

    day_start_utc = datetime.combine(payload.meal_date, time.min, tzinfo=tz).astimezone(timezone.utc)
    day_end_utc = datetime.combine(payload.meal_date + timedelta(days=1), time.min, tzinfo=tz).astimezone(timezone.utc)
    consumed_att = (
        await db.execute(
            select(AttendanceRecord).where(
                AttendanceRecord.subscription_id == subscription.id,
                AttendanceRecord.meal_type == normalized_type,
                AttendanceRecord.scanned_at >= day_start_utc,
                AttendanceRecord.scanned_at < day_end_utc,
            )
        )
    ).scalar_one_or_none()
    if consumed_att is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot cancel an already-consumed meal",
        )

    # Prevent cancelling when hotel already closed this slot
    if await _is_slot_closed(db, hotel.id, payload.meal_date, normalized_type):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Hotel is already closed for this meal slot",
        )

    # Check service completion and hotel-local cancellation deadline
    service_start_local, service_end_local, deadline_local, start_str, _ = resolve_meal_schedule_and_deadline(
        hotel, subscription, payload.meal_date, normalized_type
    )
    now_local = get_hotel_local_now(hotel, now_utc)
    tz_label = get_hotel_timezone_name(hotel)

    if now_local >= service_end_local:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Cancellation rejected: {normalized_type} service on {payload.meal_date.isoformat()} "
                f"already completed at {service_end_local.strftime('%H:%M')} ({tz_label})."
            ),
        )

    if now_local >= deadline_local:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Cancellation rejected: {normalized_type} starts at {start_str} and the cancellation "
                f"deadline was {deadline_local.strftime('%Y-%m-%d %H:%M')} ({tz_label}). "
                f"Current hotel time is {now_local.strftime('%Y-%m-%d %H:%M')} ({tz_label})."
            ),
        )

    # Restore credit safely & idempotently
    credits_restored = 1
    ledger_delta = 0
    if reservation is not None:
        if reservation.credit_deducted:
            ledger_delta = 1
        elif account.reserved_credits > 0:
            account.reserved_credits -= 1
        reservation.status = MealReservationStatus.CANCELLED.value
    elif account.current_balance < account.initial_credits:
        # Unbooked pre-allocated calendar slot recovery capped cleanly below initial issuance
        ledger_delta = 1

    cancel_idemp_key = f"cancel:{subscription.id}:{payload.meal_date.isoformat()}:{normalized_type}"
    ref_str = f"cancel:{payload.meal_date.isoformat()}:{normalized_type}"
    try:
        tx = await _append_ledger_tx(
            db,
            account=account,
            subscription=subscription,
            amount=ledger_delta,
            transaction_type=CreditTransactionType.MEAL_CANCELLED,
            reference_id=ref_str,
            idempotency_key=cancel_idemp_key,
            description=(
                f"Meal cancelled before deadline for {payload.meal_date.isoformat()} {normalized_type}; "
                f"restored {credits_restored} meal credit"
            ),
            created_by_user_id=student_user.id,
        )

        cancellation = MealCancellation(
            hotel_id=hotel.id,
            subscription_id=subscription.id,
            credit_account_id=account.id,
            student_user_id=student_user.id,
            meal_date=payload.meal_date,
            meal_type=normalized_type,
            reason=payload.reason,
            credits_restored=credits_restored,
            credit_transaction_id=tx.id,
            deadline_at=deadline_local,
            cancelled_at=now_local,
        )
        db.add(cancellation)

        record_audit_log(
            db,
            hotel_id=hotel.id,
            actor_user_id=student_user.id,
            action="meal.cancelled_before_deadline",
            resource_type="meal_cancellation",
            resource_id=str(subscription.id),
            details={
                "meal_date": payload.meal_date.isoformat(),
                "meal_type": normalized_type,
                "credits_restored": credits_restored,
                "ledger_delta": ledger_delta,
            },
        )

        await db.commit()
        await db.refresh(cancellation)
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Duplicate cancellation rejected under concurrent request",
        )
    except Exception:
        await db.rollback()
        raise

    expected = await compute_expected_meal_count(db, hotel, payload.meal_date, normalized_type)
    available = max(0, account.current_balance - account.reserved_credits)

    resp = MealCancellationConfirmationResponse(
        cancellation_id=cancellation.id,
        subscription_id=subscription.id,
        hotel_id=hotel.id,
        meal_date=payload.meal_date,
        meal_type=normalized_type,
        status="CANCELLED",
        credits_restored=credits_restored,
        credit_transaction_id=tx.id,
        new_current_balance=account.current_balance,
        new_available_balance=available,
        expected_meal_count=expected.expected_meal_count,
        deadline_at=deadline_local,
        cancelled_at=cancellation.cancelled_at,
        message=(
            f"Cancellation approved before deadline ({deadline_local.strftime('%H:%M %Z')}). "
            f"1 meal credit restored."
        ),
    )

    from app.models.notification import NotificationEventType
    from app.services import notification_service

    canc_id_str = str(resp.cancellation_id)
    await notification_service.emit_notification_safe(
        db,
        user_id=student_user.id,
        hotel_id=hotel.id,
        event_type=NotificationEventType.MEAL_CANCELLATION.value,
        title=f"Meal Cancelled — {normalized_type} ({payload.meal_date.isoformat()})",
        body=f"Your {normalized_type} reservation at {hotel.name} on {payload.meal_date.isoformat()} has been cancelled before deadline.",
        payload={"cancellation_id": canc_id_str, "meal_date": payload.meal_date.isoformat()},
        dedup_key=f"meal_cancel:{canc_id_str}",
    )
    await notification_service.emit_notification_safe(
        db,
        user_id=student_user.id,
        hotel_id=hotel.id,
        event_type=NotificationEventType.CREDIT_RESTORATION.value,
        title="1 Meal Credit Restored",
        body=f"+1 meal credit restored to your {hotel.name} wallet after {normalized_type} cancellation. Available credits: {available}.",
        payload={"cancellation_id": canc_id_str, "new_available_balance": available},
        dedup_key=f"credit_restore:{canc_id_str}",
    )

    return resp


async def deduct_meal_credit(
    db: AsyncSession,
    *,
    hotel: Hotel,
    actor: User,
    subscription_id: UUID,
    payload: MealDeductRequest,
    now_utc: Optional[datetime] = None,
) -> CreditAccountDetailResponse:
    """
    Deduct 1 meal credit for a consumed meal (MEAL_CONSUMED) and mark the meal slot CONSUMED
    so it can never be cancelled afterwards.
    """
    subscription = (
        await db.execute(
            select(Subscription)
            .where(
                Subscription.id == subscription_id,
                Subscription.hotel_id == hotel.id,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if subscription is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subscription not found")
    ensure_tenant_match(subscription.hotel_id, hotel.id)

    await apply_expiry_and_rollover_for_subscription(db, subscription, hotel=hotel, now_utc=now_utc)
    if subscription.status != SubscriptionStatus.ACTIVE.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot consume meal credit on subscription with status {subscription.status}",
        )

    account = await ensure_credit_account_and_initial_credits(db, subscription, hotel=hotel)
    normalized_type = payload.meal_type

    existing_cancel = (
        await db.execute(
            select(MealCancellation).where(
                MealCancellation.subscription_id == subscription.id,
                MealCancellation.meal_date == payload.meal_date,
                MealCancellation.meal_type == normalized_type,
            )
        )
    ).scalar_one_or_none()
    if existing_cancel is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot consume a cancelled meal slot",
        )

    reservation = (
        await db.execute(
            select(MealReservation)
            .where(
                MealReservation.subscription_id == subscription.id,
                MealReservation.meal_date == payload.meal_date,
                MealReservation.meal_type == normalized_type,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()

    if reservation is not None and reservation.status == MealReservationStatus.CONSUMED.value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Meal credit has already been deducted for this meal slot",
        )

    now = ensure_utc(now_utc) if now_utc is not None else utcnow()
    if reservation is None:
        reservation = MealReservation(
            hotel_id=hotel.id,
            subscription_id=subscription.id,
            credit_account_id=account.id,
            student_user_id=subscription.student_user_id,
            meal_date=payload.meal_date,
            meal_type=normalized_type,
            status=MealReservationStatus.CONSUMED.value,
            credit_deducted=True,
            consumed_at=now,
        )
        db.add(reservation)
    else:
        if reservation.status == MealReservationStatus.RESERVED.value and account.reserved_credits > 0:
            account.reserved_credits -= 1
        reservation.status = MealReservationStatus.CONSUMED.value
        reservation.credit_deducted = True
        reservation.consumed_at = now

    ref_id = payload.reference_id or f"consumed:{payload.meal_date.isoformat()}:{normalized_type}"
    try:
        await _append_ledger_tx(
            db,
            account=account,
            subscription=subscription,
            amount=-1,
            transaction_type=CreditTransactionType.MEAL_CONSUMED,
            reference_id=ref_id,
            idempotency_key=f"consume:{subscription.id}:{payload.meal_date.isoformat()}:{normalized_type}",
            description=payload.notes or f"Consumed {normalized_type} on {payload.meal_date.isoformat()}",
            created_by_user_id=actor.id,
        )
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Duplicate meal consumption rejected",
        )
    except Exception:
        await db.rollback()
        raise

    return await get_credit_account_detail(db, subscription.id)


async def admin_adjust_credits(
    db: AsyncSession,
    *,
    hotel: Hotel,
    actor: User,
    subscription_id: UUID,
    payload: AdminCreditAdjustmentRequest,
) -> CreditAccountDetailResponse:
    subscription = (
        await db.execute(
            select(Subscription)
            .where(
                Subscription.id == subscription_id,
                Subscription.hotel_id == hotel.id,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if subscription is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subscription not found")
    ensure_tenant_match(subscription.hotel_id, hotel.id)

    account = await ensure_credit_account_and_initial_credits(db, subscription, hotel=hotel)
    await _append_ledger_tx(
        db,
        account=account,
        subscription=subscription,
        amount=payload.amount,
        transaction_type=CreditTransactionType.ADMIN_ADJUSTMENT,
        reference_id=payload.reference_id or f"adj:{hotel.id}:{actor.id}",
        idempotency_key=None,
        description=payload.description,
        created_by_user_id=actor.id,
    )

    record_audit_log(
        db,
        hotel_id=hotel.id,
        actor_user_id=actor.id,
        action="credits.admin_adjusted",
        resource_type="credit_account",
        resource_id=str(account.id),
        details={"amount": payload.amount, "description": payload.description},
    )

    try:
        await db.commit()
    except Exception:
        await db.rollback()
        raise

    return await get_credit_account_detail(db, subscription.id)


async def declare_hotel_closure(
    db: AsyncSession,
    *,
    hotel: Hotel,
    actor: User,
    payload: HotelClosureCreateRequest,
) -> HotelClosureResponse:
    existing = (
        await db.execute(
            select(HotelClosure).where(
                HotelClosure.hotel_id == hotel.id,
                HotelClosure.closure_date == payload.closure_date,
                HotelClosure.meal_type == payload.meal_type,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Closure already recorded for {payload.closure_date} ({payload.meal_type})",
        )

    closure = HotelClosure(
        hotel_id=hotel.id,
        closure_date=payload.closure_date,
        meal_type=payload.meal_type,
        reason=payload.reason,
        created_by_user_id=actor.id,
    )
    db.add(closure)
    await db.flush()

    # Compensate affected ACTIVE credit accounts once per closure
    tz = get_hotel_tz(hotel)
    weekday = payload.closure_date.strftime("%A").lower()
    active_subs = (
        await db.execute(
            select(Subscription)
            .where(
                Subscription.hotel_id == hotel.id,
                Subscription.status == SubscriptionStatus.ACTIVE.value,
            )
            .with_for_update()
        )
    ).scalars().all()

    compensated = 0
    for sub in active_subs:
        start_local = ensure_utc(sub.starts_at).astimezone(tz).date()
        end_local = ensure_utc(sub.ends_at).astimezone(tz).date()
        if not (start_local <= payload.closure_date < end_local or (start_local == end_local == payload.closure_date)):
            continue
        snapshot = dict(sub.plan_snapshot or {})
        included = {str(m).upper() for m in (snapshot.get("included_meal_types") or [])}
        plan_days = {str(d).lower() for d in (snapshot.get("eligible_days") or [])}
        if plan_days and weekday not in plan_days:
            continue
        if payload.meal_type != "ALL" and included and payload.meal_type not in included:
            continue

        account = await ensure_credit_account_and_initial_credits(db, sub, hotel=hotel)
        # Release any RESERVED booking for this closed date/meal_type
        res_filters = [
            MealReservation.subscription_id == sub.id,
            MealReservation.meal_date == payload.closure_date,
            MealReservation.status == MealReservationStatus.RESERVED.value,
        ]
        if payload.meal_type != "ALL":
            res_filters.append(MealReservation.meal_type == payload.meal_type)
        open_res = (await db.execute(select(MealReservation).where(*res_filters).with_for_update())).scalars().all()
        for r in open_res:
            r.status = MealReservationStatus.HOTEL_CLOSED.value
            if account.reserved_credits > 0:
                account.reserved_credits -= 1

        # Grant +1 compensation credit idempotently per closure
        await _append_ledger_tx(
            db,
            account=account,
            subscription=sub,
            amount=1,
            transaction_type=CreditTransactionType.HOTEL_CLOSED,
            reference_id=str(closure.id),
            idempotency_key=f"closure:{closure.id}:{account.id}",
            description=f"Hotel closed on {payload.closure_date.isoformat()} ({payload.meal_type}): {payload.reason}",
            created_by_user_id=actor.id,
        )
        compensated += 1

    record_audit_log(
        db,
        hotel_id=hotel.id,
        actor_user_id=actor.id,
        action="hotel.closure_declared",
        resource_type="hotel_closure",
        resource_id=str(closure.id),
        details={
            "closure_date": payload.closure_date.isoformat(),
            "meal_type": payload.meal_type,
            "compensated_accounts": compensated,
        },
    )

    try:
        await db.commit()
        await db.refresh(closure)
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Closure conflict")
    except Exception:
        await db.rollback()
        raise

    compensated_student_ids = [sub.student_user_id for sub in active_subs]
    resp = HotelClosureResponse(
        id=closure.id,
        hotel_id=closure.hotel_id,
        closure_date=closure.closure_date,
        meal_type=closure.meal_type,
        reason=closure.reason,
        compensated_accounts=compensated,
        created_at=closure.created_at,
    )

    from app.models.notification import NotificationEventType
    from app.services import notification_service

    closure_id_str = str(resp.id)
    for stu_uid in set(compensated_student_ids):
        await notification_service.emit_notification_safe(
            db,
            user_id=stu_uid,
            hotel_id=hotel.id,
            event_type=NotificationEventType.HOTEL_CLOSURE.value,
            title=f"Hotel Closure Notice — {hotel.name} ({payload.closure_date.isoformat()})",
            body=(
                f"{hotel.name} declared closure for {payload.meal_type} on {payload.closure_date.isoformat()} "
                f"({payload.reason}). +1 compensation credit has been added to your Meal Wallet."
            ),
            payload={"closure_id": closure_id_str, "closure_date": payload.closure_date.isoformat()},
            dedup_key=f"hotel_closure:{closure_id_str}:{stu_uid}",
        )

    return resp


async def reconcile_credit_account(
    db: AsyncSession,
    *,
    hotel: Hotel,
    actor: User,
    subscription_id: UUID,
) -> ReconciliationReportResponse:
    subscription = (
        await db.execute(
            select(Subscription)
            .where(
                Subscription.id == subscription_id,
                Subscription.hotel_id == hotel.id,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if subscription is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subscription not found")

    account = await ensure_credit_account_and_initial_credits(db, subscription, hotel=hotel)
    previous = account.current_balance
    ledger_sum = max(0, await _compute_ledger_sum(db, account.id))
    was_adjusted = previous != ledger_sum or subscription.meals_remaining != ledger_sum
    account.current_balance = ledger_sum
    subscription.meals_remaining = ledger_sum
    now = utcnow()
    account.last_reconciled_at = now

    record_audit_log(
        db,
        hotel_id=hotel.id,
        actor_user_id=actor.id,
        action="credits.reconciled",
        resource_type="credit_account",
        resource_id=str(account.id),
        details={"previous": previous, "ledger_sum": ledger_sum, "was_adjusted": was_adjusted},
    )
    await db.commit()

    return ReconciliationReportResponse(
        account_id=account.id,
        previous_balance=previous,
        ledger_sum=ledger_sum,
        reconciled_balance=ledger_sum,
        was_adjusted=was_adjusted,
        reconciled_at=now,
    )


async def run_hotel_credit_expiry(
    db: AsyncSession,
    *,
    hotel: Hotel,
    actor: User,
    now_utc: Optional[datetime] = None,
) -> ExpiryRunResponse:
    subs = (
        await db.execute(
            select(Subscription)
            .where(Subscription.hotel_id == hotel.id)
            .with_for_update()
        )
    ).scalars().all()

    processed = 0
    expired_count = 0
    total_expired_credits = 0
    total_rollover = 0

    for sub in subs:
        processed += 1
        did_expire, exp_amt, kept = await apply_expiry_and_rollover_for_subscription(
            db,
            sub,
            hotel=hotel,
            now_utc=now_utc,
            actor_user_id=actor.id,
        )
        if did_expire:
            expired_count += 1
        total_expired_credits += exp_amt
        total_rollover += kept

    await db.commit()
    return ExpiryRunResponse(
        processed_accounts=processed,
        expired_accounts=expired_count,
        total_credits_expired=total_expired_credits,
        total_rollover_preserved=total_rollover,
    )


async def get_credit_account_detail(
    db: AsyncSession,
    subscription_id: UUID,
    *,
    student_user: Optional[User] = None,
) -> CreditAccountDetailResponse:
    if student_user is not None:
        # Student endpoint looks up a subscription across hotels by subscription_id;
        # scope strictly to student_user.id, then immediately pin tenant context.
        await set_rls_bypass(db, True)
    stmt = select(Subscription).where(Subscription.id == subscription_id)
    if student_user is not None:
        stmt = stmt.where(Subscription.student_user_id == student_user.id)
    subscription = (await db.execute(stmt)).scalar_one_or_none()
    if subscription is None:
        if student_user is not None:
            await set_rls_bypass(db, False)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subscription not found")

    await set_tenant_context(db, subscription.hotel_id)
    hotel = (await db.execute(select(Hotel).where(Hotel.id == subscription.hotel_id))).scalar_one_or_none()
    changed = False
    account = (
        await db.execute(select(CreditAccount).where(CreditAccount.subscription_id == subscription.id))
    ).scalar_one_or_none()
    if account is None and subscription.status in (
        SubscriptionStatus.ACTIVE.value,
        SubscriptionStatus.EXPIRED.value,
        SubscriptionStatus.REFUNDED.value,
    ):
        account = await ensure_credit_account_and_initial_credits(db, subscription, hotel=hotel)
        changed = True
    did_expire, _, _ = await apply_expiry_and_rollover_for_subscription(db, subscription, hotel=hotel)
    if changed or did_expire:
        await db.commit()

    if account is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Credit account not initialized yet (payment pending)",
        )

    txs = (
        await db.execute(
            select(CreditTransaction)
            .where(CreditTransaction.account_id == account.id)
            .order_by(CreditTransaction.created_at.desc())
        )
    ).scalars().all()
    user_ids = {t.created_by_user_id for t in txs if t.created_by_user_id is not None}
    emails: Dict[UUID, str] = {}
    if user_ids:
        rows = (await db.execute(select(User.id, User.email).where(User.id.in_(user_ids)))).all()
        emails = {uid: em for uid, em in rows}

    return CreditAccountDetailResponse(
        account=await serialize_credit_account(db, account, subscription=subscription, hotel=hotel),
        transactions=[
            serialize_credit_transaction(
                t,
                created_by_email=emails.get(t.created_by_user_id) if t.created_by_user_id else None,
            )
            for t in txs
        ],
    )


async def get_student_meal_wallet(db: AsyncSession, student_user: User) -> MealWalletResponse:
    await set_rls_bypass(db, True)
    subs = (
        await db.execute(
            select(Subscription)
            .where(Subscription.student_user_id == student_user.id)
            .order_by(Subscription.created_at.desc())
        )
    ).scalars().all()

    dirty = False
    accounts: List[CreditAccountResponse] = []
    for sub in subs:
        if sub.status in (
            SubscriptionStatus.ACTIVE.value,
            SubscriptionStatus.EXPIRED.value,
            SubscriptionStatus.REFUNDED.value,
        ):
            hotel = (await db.execute(select(Hotel).where(Hotel.id == sub.hotel_id))).scalar_one_or_none()
            account = (
                await db.execute(select(CreditAccount).where(CreditAccount.subscription_id == sub.id))
            ).scalar_one_or_none()
            if account is None:
                account = await ensure_credit_account_and_initial_credits(db, sub, hotel=hotel)
                dirty = True
            did_expire, _, _ = await apply_expiry_and_rollover_for_subscription(db, sub, hotel=hotel)
            if did_expire:
                dirty = True
            accounts.append(await serialize_credit_account(db, account, subscription=sub, hotel=hotel))

    if dirty:
        await db.commit()

    txs = (
        await db.execute(
            select(CreditTransaction)
            .join(CreditAccount, CreditAccount.id == CreditTransaction.account_id)
            .where(CreditAccount.student_user_id == student_user.id)
            .order_by(CreditTransaction.created_at.desc())
            .limit(50)
        )
    ).scalars().all()

    user_ids = {t.created_by_user_id for t in txs if t.created_by_user_id is not None}
    emails: Dict[UUID, str] = {}
    if user_ids:
        rows = (await db.execute(select(User.id, User.email).where(User.id.in_(user_ids)))).all()
        emails = {uid: em for uid, em in rows}

    tx_sums = (
        await db.execute(
            select(CreditTransaction.transaction_type, func.sum(CreditTransaction.amount))
            .join(CreditAccount, CreditAccount.id == CreditTransaction.account_id)
            .where(CreditAccount.student_user_id == student_user.id)
            .group_by(CreditTransaction.transaction_type)
        )
    ).all()
    sum_by_type = {ttype: int(total or 0) for ttype, total in tx_sums}
    total_consumed = abs(sum_by_type.get(CreditTransactionType.MEAL_CONSUMED.value, 0))
    total_restored = (
        max(0, sum_by_type.get(CreditTransactionType.MEAL_CANCELLED.value, 0))
        + max(0, sum_by_type.get(CreditTransactionType.HOTEL_CLOSED.value, 0))
    )
    total_expired = abs(sum_by_type.get(CreditTransactionType.EXPIRY.value, 0))

    total_available = sum(a.available_credits for a in accounts if a.status == CreditAccountStatus.ACTIVE.value)
    total_reserved = sum(a.reserved_credits for a in accounts if a.status == CreditAccountStatus.ACTIVE.value)
    total_rollover = sum(a.rollover_credits for a in accounts)

    return MealWalletResponse(
        total_available_credits=total_available,
        total_reserved_credits=total_reserved,
        total_rollover_credits=total_rollover,
        total_consumed_credits=total_consumed,
        total_restored_credits=total_restored,
        total_expired_credits=total_expired,
        accounts=accounts,
        recent_transactions=[
            serialize_credit_transaction(
                t,
                created_by_email=emails.get(t.created_by_user_id) if t.created_by_user_id else None,
            )
            for t in txs
        ],
    )


async def list_student_upcoming_meals(
    db: AsyncSession,
    student_user: User,
    *,
    days_ahead: int = 7,
    now_utc: Optional[datetime] = None,
) -> List[UpcomingMealSlotResponse]:
    await set_rls_bypass(db, True)
    subs = (
        await db.execute(
            select(Subscription).where(
                Subscription.student_user_id == student_user.id,
                Subscription.status == SubscriptionStatus.ACTIVE.value,
            )
        )
    ).scalars().all()

    slots: List[UpcomingMealSlotResponse] = []
    for sub in subs:
        hotel = (await db.execute(select(Hotel).where(Hotel.id == sub.hotel_id))).scalar_one_or_none()
        if hotel is None:
            continue
        account = await ensure_credit_account_and_initial_credits(db, sub, hotel=hotel)
        tz = get_hotel_tz(hotel)
        tz_label = get_hotel_timezone_name(hotel)
        now_local = get_hotel_local_now(hotel, now_utc)
        today_local = now_local.date()

        start_local = ensure_utc(sub.starts_at).astimezone(tz).date()
        end_local = ensure_utc(sub.ends_at).astimezone(tz).date()
        snapshot = dict(sub.plan_snapshot or {})
        included_meals = [str(m).upper() for m in (snapshot.get("included_meal_types") or ["LUNCH", "DINNER"])]
        settings_dict = get_effective_hotel_settings(hotel)
        hotel_days = {str(d).lower() for d in (settings_dict.get("service_days") or [])}
        plan_days = {str(d).lower() for d in (snapshot.get("eligible_days") or [])}

        for offset in range(max(1, days_ahead)):
            slot_date = today_local + timedelta(days=offset)
            if not (start_local <= slot_date < end_local or (start_local == end_local == slot_date)):
                continue
            weekday = slot_date.strftime("%A").lower()
            if (hotel_days and weekday not in hotel_days) or (plan_days and weekday not in plan_days):
                continue

            for mtype in included_meals:
                _, service_end_local, deadline_local, start_str, end_str = resolve_meal_schedule_and_deadline(
                    hotel, sub, slot_date, mtype
                )
                closure = await _is_slot_closed(db, hotel.id, slot_date, mtype)
                cancellation = (
                    await db.execute(
                        select(MealCancellation).where(
                            MealCancellation.subscription_id == sub.id,
                            MealCancellation.meal_date == slot_date,
                            MealCancellation.meal_type == mtype,
                        )
                    )
                ).scalar_one_or_none()
                reservation = (
                    await db.execute(
                        select(MealReservation).where(
                            MealReservation.subscription_id == sub.id,
                            MealReservation.meal_date == slot_date,
                            MealReservation.meal_type == mtype,
                        )
                    )
                ).scalar_one_or_none()

                if closure is not None:
                    slot_status = MealReservationStatus.HOTEL_CLOSED.value
                    can_book = False
                    can_cancel = False
                    block_reason = f"Hotel closed: {closure.reason}"
                elif cancellation is not None or (reservation and reservation.status == MealReservationStatus.CANCELLED.value):
                    slot_status = MealReservationStatus.CANCELLED.value
                    can_book = False
                    can_cancel = False
                    block_reason = "Already cancelled"
                elif reservation and reservation.status == MealReservationStatus.CONSUMED.value:
                    slot_status = MealReservationStatus.CONSUMED.value
                    can_book = False
                    can_cancel = False
                    block_reason = "Meal already consumed"
                elif reservation and reservation.status == MealReservationStatus.RESERVED.value:
                    slot_status = MealReservationStatus.RESERVED.value
                    can_book = False
                    can_cancel = now_local < deadline_local and now_local < service_end_local
                    block_reason = (
                        None
                        if can_cancel
                        else f"Cancellation deadline ({deadline_local.strftime('%H:%M')} {tz_label}) passed"
                    )
                else:
                    slot_status = "AVAILABLE"
                    can_book = (
                        now_local < service_end_local
                        and (account.current_balance - account.reserved_credits >= 1)
                    )
                    can_cancel = now_local < deadline_local and now_local < service_end_local
                    block_reason = (
                        None
                        if can_cancel
                        else f"Cancellation deadline ({deadline_local.strftime('%H:%M')} {tz_label}) passed"
                    )

                expected = await compute_expected_meal_count(db, hotel, slot_date, mtype)
                slots.append(
                    UpcomingMealSlotResponse(
                        subscription_id=sub.id,
                        hotel_id=hotel.id,
                        hotel_name=hotel.name,
                        hotel_timezone=tz_label,
                        meal_date=slot_date,
                        meal_type=mtype,
                        service_start=start_str,
                        service_end=end_str,
                        deadline_at=deadline_local,
                        deadline_local_display=deadline_local.strftime("%Y-%m-%d %H:%M %Z"),
                        status=slot_status,
                        reservation_id=reservation.id if reservation else None,
                        can_book=can_book,
                        can_cancel=can_cancel,
                        block_reason=block_reason,
                        expected_meal_count=expected.expected_meal_count,
                    )
                )

    await db.commit()
    return slots


async def get_hotel_expected_meals_for_date(
    db: AsyncSession,
    hotel: Hotel,
    target_date: date,
) -> List[ExpectedMealCountItem]:
    mt_rows = (
        await db.execute(
            select(MealTypeConfig.code)
            .where(MealTypeConfig.hotel_id == hotel.id, MealTypeConfig.is_active.is_(True))
            .order_by(MealTypeConfig.display_order.asc())
        )
    ).scalars().all()
    meal_types = list(mt_rows) if mt_rows else ["BREAKFAST", "LUNCH", "EVENING_SNACKS", "DINNER"]
    return [await compute_expected_meal_count(db, hotel, target_date, mt) for mt in meal_types]
