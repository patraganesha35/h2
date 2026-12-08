from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import check_database_connection
from app.core.security import ensure_utc, utcnow
from app.core.tenancy import set_rls_bypass
from app.models.auth import AuthSession, PasswordResetToken
from app.models.hotel import AuditLog, Hotel, HotelMembership, HotelRole, HotelStatus
from app.models.notification import BackgroundJobRun, JobRunStatus, NotificationEventType
from app.models.platform import (
    DEFAULT_PLATFORM_PLANS,
    HotelPlatformSubStatus,
    HotelPlatformSubscription,
    PlatformBillingCycle,
    PlatformInvoicePayment,
    PlatformInvoiceStatus,
    PlatformPlan,
)
from app.models.tenant import (
    HotelQrCode,
    MealPlan,
    PaymentRecord,
    PaymentStatus,
    Subscription,
    SubscriptionStatus,
)
from app.models.user import User
from app.schemas.credit import AdminCreditAdjustmentRequest
from app.schemas.hotel import AuditLogResponse
from app.schemas.platform_admin import (
    AdminAuditedCreditAdjustmentRequest,
    AdminHotelProfileResponse,
    AdminMonitoringResponse,
    AdminPlatformOverviewResponse,
    AdminUserStatusUpdateRequest,
    FailedPaymentEventView,
    HotelPlatformSubAssignRequest,
    HotelPlatformSubUpdateRequest,
    HotelPlatformSubscriptionResponse,
    MonthlyGrowthPoint,
    PlatformPlanCreateRequest,
    PlatformPlanResponse,
    PlatformPlanUpdateRequest,
    SecurityEventView,
    SuspendedAccountView,
    SystemHealthSnapshot,
)
from app.services import auth_service, credit_service, hotel_service, notification_service


def _serialize_platform_plan(p: PlatformPlan) -> PlatformPlanResponse:
    return PlatformPlanResponse(
        id=p.id,
        code=p.code,
        name=p.name,
        description=p.description,
        monthly_price_paise=p.monthly_price_paise,
        annual_price_paise=p.annual_price_paise,
        max_students=p.max_students,
        max_staff=p.max_staff,
        max_meal_plans=p.max_meal_plans,
        features=list(p.features or []),
        is_active=p.is_active,
        sort_order=p.sort_order,
        created_at=p.created_at,
    )


def _serialize_hotel_platform_sub(
    sub: HotelPlatformSubscription,
    *,
    hotel_name: str,
    plan: PlatformPlan,
) -> HotelPlatformSubscriptionResponse:
    return HotelPlatformSubscriptionResponse(
        id=sub.id,
        hotel_id=sub.hotel_id,
        hotel_name=hotel_name,
        platform_plan_id=sub.platform_plan_id,
        plan_code=plan.code,
        plan_name=plan.name,
        billing_cycle=sub.billing_cycle,
        status=sub.status,
        amount_paise=sub.amount_paise,
        starts_at=sub.starts_at,
        ends_at=sub.ends_at,
        auto_renew=sub.auto_renew,
        notes=sub.notes,
        created_at=sub.created_at,
    )


async def ensure_default_platform_plans(db: AsyncSession) -> List[PlatformPlan]:
    await set_rls_bypass(db, True)
    existing = (
        await db.execute(select(PlatformPlan).order_by(PlatformPlan.sort_order.asc()))
    ).scalars().all()
    existing_codes = {p.code.upper() for p in existing}

    created = False
    for spec in DEFAULT_PLATFORM_PLANS:
        if spec["code"] not in existing_codes:
            db.add(PlatformPlan(**spec, is_active=True))
            created = True

    if created:
        await db.commit()
        existing = (
            await db.execute(select(PlatformPlan).order_by(PlatformPlan.sort_order.asc()))
        ).scalars().all()
    return list(existing)


async def get_admin_platform_overview(db: AsyncSession) -> AdminPlatformOverviewResponse:
    await set_rls_bypass(db, True)
    now = utcnow()

    user_count = int((await db.execute(select(func.count(User.id)))).scalar() or 0)
    hotel_count = int((await db.execute(select(func.count(Hotel.id)))).scalar() or 0)
    pending_hotels = int(
        (
            await db.execute(select(func.count(Hotel.id)).where(Hotel.status == HotelStatus.PENDING))
        ).scalar()
        or 0
    )
    approved_hotels = int(
        (
            await db.execute(select(func.count(Hotel.id)).where(Hotel.status == HotelStatus.APPROVED))
        ).scalar()
        or 0
    )
    rejected_hotels = int(
        (
            await db.execute(select(func.count(Hotel.id)).where(Hotel.status == HotelStatus.REJECTED))
        ).scalar()
        or 0
    )
    suspended_hotels = int(
        (
            await db.execute(select(func.count(Hotel.id)).where(Hotel.status == HotelStatus.SUSPENDED))
        ).scalar()
        or 0
    )
    membership_count = int((await db.execute(select(func.count(HotelMembership.id)))).scalar() or 0)

    active_student_subs = int(
        (
            await db.execute(
                select(func.count(Subscription.id)).where(
                    Subscription.status == SubscriptionStatus.ACTIVE.value
                )
            )
        ).scalar()
        or 0
    )
    active_platform_subs = int(
        (
            await db.execute(
                select(func.count(HotelPlatformSubscription.id)).where(
                    HotelPlatformSubscription.status.in_(
                        [HotelPlatformSubStatus.ACTIVE.value, HotelPlatformSubStatus.TRIALING.value]
                    )
                )
            )
        ).scalar()
        or 0
    )

    platform_rev = int(
        (
            await db.execute(
                select(func.coalesce(func.sum(PlatformInvoicePayment.amount_paise), 0)).where(
                    PlatformInvoicePayment.status == PlatformInvoiceStatus.PAID.value
                )
            )
        ).scalar()
        or 0
    )
    student_food_gmv = int(
        (
            await db.execute(
                select(func.coalesce(func.sum(PaymentRecord.amount_paise), 0)).where(
                    PaymentRecord.status.in_(
                        [
                            PaymentStatus.CAPTURED.value,
                            PaymentStatus.RECORDED_OFFLINE.value,
                            PaymentStatus.PAID.value,
                        ]
                    )
                )
            )
        ).scalar()
        or 0
    )

    # Monthly growth series (last 6 calendar months)
    hotels_dates = (await db.execute(select(Hotel.created_at))).scalars().all()
    users_dates = (await db.execute(select(User.created_at))).scalars().all()
    inv_rows = (
        await db.execute(
            select(PlatformInvoicePayment.paid_at, PlatformInvoicePayment.amount_paise).where(
                PlatformInvoicePayment.status == PlatformInvoiceStatus.PAID.value
            )
        )
    ).all()

    months: List[str] = []
    yr, mo = now.year, now.month
    for _ in range(6):
        months.append(f"{yr:04d}-{mo:02d}")
        mo -= 1
        if mo == 0:
            mo = 12
            yr -= 1
    months.reverse()

    hotel_by_mo = {m: 0 for m in months}
    user_by_mo = {m: 0 for m in months}
    rev_by_mo = {m: 0 for m in months}
    for dt in hotels_dates:
        key = ensure_utc(dt).strftime("%Y-%m")
        if key in hotel_by_mo:
            hotel_by_mo[key] += 1
    for dt in users_dates:
        key = ensure_utc(dt).strftime("%Y-%m")
        if key in user_by_mo:
            user_by_mo[key] += 1
    for dt, amt in inv_rows:
        key = ensure_utc(dt).strftime("%Y-%m")
        if key in rev_by_mo:
            rev_by_mo[key] += int(amt or 0)

    growth_points = [
        MonthlyGrowthPoint(
            month=m,
            new_hotels=hotel_by_mo[m],
            new_users=user_by_mo[m],
            platform_revenue_paise=rev_by_mo[m],
        )
        for m in months
    ]

    cur_m = months[-1]
    prev_m = months[-2]
    hotel_growth_pct = (
        round(((hotel_by_mo[cur_m] - hotel_by_mo[prev_m]) / max(1, hotel_by_mo[prev_m])) * 100.0, 1)
        if hotel_by_mo[prev_m] > 0
        else (100.0 if hotel_by_mo[cur_m] > 0 else 0.0)
    )
    user_growth_pct = (
        round(((user_by_mo[cur_m] - user_by_mo[prev_m]) / max(1, user_by_mo[prev_m])) * 100.0, 1)
        if user_by_mo[prev_m] > 0
        else (100.0 if user_by_mo[cur_m] > 0 else 0.0)
    )

    return AdminPlatformOverviewResponse(
        total_users=user_count,
        total_hotels=hotel_count,
        pending_hotels=pending_hotels,
        approved_hotels=approved_hotels,
        total_memberships=membership_count,
        rejected_hotels=rejected_hotels,
        suspended_hotels=suspended_hotels,
        active_subscriptions=active_student_subs,
        active_hotel_platform_subscriptions=active_platform_subs,
        platform_revenue_paise=platform_rev,
        student_food_gmv_paise=student_food_gmv,
        hotel_growth_pct=hotel_growth_pct,
        user_growth_pct=user_growth_pct,
        monthly_growth=growth_points,
    )


async def get_admin_hotel_profile(
    db: AsyncSession,
    *,
    hotel_id: UUID,
) -> AdminHotelProfileResponse:
    await set_rls_bypass(db, True)
    hotel = (await db.execute(select(Hotel).where(Hotel.id == hotel_id))).scalar_one_or_none()
    if hotel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hotel not found")

    if hotel.owner_user_id:
        owner = (
            await db.execute(select(User).where(User.id == hotel.owner_user_id))
        ).scalar_one_or_none()
        if owner is not None:
            hotel.owner_user = owner  # attach for serialization

    staff_count = int(
        (
            await db.execute(
                select(func.count(HotelMembership.id)).where(
                    HotelMembership.hotel_id == hotel.id,
                    HotelMembership.is_active.is_(True),
                    HotelMembership.role != HotelRole.STUDENT,
                )
            )
        ).scalar()
        or 0
    )
    student_count = int(
        (
            await db.execute(
                select(func.count(HotelMembership.id)).where(
                    HotelMembership.hotel_id == hotel.id,
                    HotelMembership.is_active.is_(True),
                    HotelMembership.role == HotelRole.STUDENT,
                )
            )
        ).scalar()
        or 0
    )
    plans_count = int(
        (
            await db.execute(
                select(func.count(MealPlan.id)).where(
                    MealPlan.hotel_id == hotel.id,
                    MealPlan.is_published.is_(True),
                    MealPlan.is_active.is_(True),
                )
            )
        ).scalar()
        or 0
    )
    active_subs_count = int(
        (
            await db.execute(
                select(func.count(Subscription.id)).where(
                    Subscription.hotel_id == hotel.id,
                    Subscription.status == SubscriptionStatus.ACTIVE.value,
                )
            )
        ).scalar()
        or 0
    )
    qr_exists = (
        await db.execute(
            select(HotelQrCode.id).where(
                HotelQrCode.hotel_id == hotel.id,
                HotelQrCode.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()

    sub_row = (
        await db.execute(
            select(HotelPlatformSubscription, PlatformPlan)
            .join(PlatformPlan, PlatformPlan.id == HotelPlatformSubscription.platform_plan_id)
            .where(HotelPlatformSubscription.hotel_id == hotel.id)
            .order_by(HotelPlatformSubscription.created_at.desc())
            .limit(1)
        )
    ).first()

    audit_rows = (
        await db.execute(
            select(AuditLog, User.email)
            .outerjoin(User, User.id == AuditLog.actor_user_id)
            .where(AuditLog.hotel_id == hotel.id)
            .order_by(AuditLog.created_at.desc())
            .limit(15)
        )
    ).all()

    return AdminHotelProfileResponse(
        hotel=hotel_service.serialize_hotel(hotel),
        staff_count=staff_count,
        student_count=student_count,
        published_meal_plans_count=plans_count,
        active_student_subscriptions_count=active_subs_count,
        has_active_permanent_qr=qr_exists is not None,
        platform_subscription=(
            _serialize_hotel_platform_sub(sub_row[0], hotel_name=hotel.name, plan=sub_row[1])
            if sub_row is not None
            else None
        ),
        recent_audit_logs=[
            AuditLogResponse(
                id=log.id,
                hotel_id=log.hotel_id,
                actor_user_id=log.actor_user_id,
                actor_email=actor_email,
                action=log.action,
                resource_type=log.resource_type,
                resource_id=log.resource_id,
                details=dict(log.details or {}),
                created_at=log.created_at,
            )
            for log, actor_email in audit_rows
        ],
    )


async def reactivate_hotel(
    db: AsyncSession,
    *,
    hotel_id: UUID,
    admin_user: User,
    reason: Optional[str] = None,
) -> Hotel:
    await set_rls_bypass(db, True)
    hotel = (await db.execute(select(Hotel).where(Hotel.id == hotel_id))).scalar_one_or_none()
    if hotel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hotel not found")
    previous = hotel.status
    hotel.is_active = True
    hotel.status = HotelStatus.APPROVED
    hotel.rejection_reason = None
    hotel.approved_at = utcnow()
    hotel.approved_by_id = admin_user.id

    from app.services import attendance_service

    await attendance_service.ensure_permanent_qr_for_hotel(
        db, hotel=hotel, actor_user_id=admin_user.id
    )
    hotel_service.record_audit_log(
        db,
        hotel_id=hotel.id,
        actor_user_id=admin_user.id,
        action="admin.hotel_reactivated",
        resource_type="hotel",
        resource_id=str(hotel.id),
        details={
            "previous_status": previous.value,
            "new_status": HotelStatus.APPROVED.value,
            "reason": reason or "Reactivated by Super Admin",
        },
    )
    await db.commit()
    await db.refresh(hotel)
    return hotel


async def list_platform_plans(db: AsyncSession) -> List[PlatformPlanResponse]:
    plans = await ensure_default_platform_plans(db)
    return [_serialize_platform_plan(p) for p in plans]


async def create_platform_plan(
    db: AsyncSession,
    *,
    admin_user: User,
    payload: PlatformPlanCreateRequest,
) -> PlatformPlanResponse:
    await ensure_default_platform_plans(db)
    clean_code = payload.code.strip().upper().replace(" ", "_")
    plan = PlatformPlan(
        code=clean_code,
        name=payload.name.strip(),
        description=payload.description,
        monthly_price_paise=payload.monthly_price_paise,
        annual_price_paise=payload.annual_price_paise,
        max_students=payload.max_students,
        max_staff=payload.max_staff,
        max_meal_plans=payload.max_meal_plans,
        features=list(payload.features),
        is_active=payload.is_active,
        sort_order=payload.sort_order,
    )
    db.add(plan)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Platform plan code '{clean_code}' already exists",
        )
    hotel_service.record_audit_log(
        db,
        hotel_id=None,
        actor_user_id=admin_user.id,
        action="platform_billing.plan_created",
        resource_type="platform_plan",
        resource_id=str(plan.id),
        details={"code": plan.code, "monthly_price_paise": plan.monthly_price_paise},
    )
    await db.commit()
    await db.refresh(plan)
    return _serialize_platform_plan(plan)


async def update_platform_plan(
    db: AsyncSession,
    *,
    admin_user: User,
    plan_id: UUID,
    payload: PlatformPlanUpdateRequest,
) -> PlatformPlanResponse:
    await ensure_default_platform_plans(db)
    plan = (await db.execute(select(PlatformPlan).where(PlatformPlan.id == plan_id))).scalar_one_or_none()
    if plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Platform plan not found")

    updates = payload.model_dump(exclude_unset=True)
    for k, v in updates.items():
        setattr(plan, k, v)

    hotel_service.record_audit_log(
        db,
        hotel_id=None,
        actor_user_id=admin_user.id,
        action="platform_billing.plan_updated",
        resource_type="platform_plan",
        resource_id=str(plan.id),
        details={"code": plan.code, "updated_fields": sorted(updates.keys())},
    )
    await db.commit()
    await db.refresh(plan)
    return _serialize_platform_plan(plan)


async def list_hotel_platform_subscriptions(
    db: AsyncSession,
    *,
    hotel_id: Optional[UUID] = None,
    status_filter: Optional[str] = None,
) -> List[HotelPlatformSubscriptionResponse]:
    await set_rls_bypass(db, True)
    filters = []
    if hotel_id is not None:
        filters.append(HotelPlatformSubscription.hotel_id == hotel_id)
    if status_filter:
        filters.append(HotelPlatformSubscription.status == status_filter.strip().upper())

    rows = (
        await db.execute(
            select(HotelPlatformSubscription, Hotel.name, PlatformPlan)
            .join(Hotel, Hotel.id == HotelPlatformSubscription.hotel_id)
            .join(PlatformPlan, PlatformPlan.id == HotelPlatformSubscription.platform_plan_id)
            .where(*filters)
            .order_by(HotelPlatformSubscription.created_at.desc())
        )
    ).all()
    return [
        _serialize_hotel_platform_sub(sub, hotel_name=h_name, plan=plan)
        for sub, h_name, plan in rows
    ]


async def assign_hotel_platform_subscription(
    db: AsyncSession,
    *,
    admin_user: User,
    hotel_id: UUID,
    payload: HotelPlatformSubAssignRequest,
) -> HotelPlatformSubscriptionResponse:
    await ensure_default_platform_plans(db)
    hotel = (await db.execute(select(Hotel).where(Hotel.id == hotel_id))).scalar_one_or_none()
    if hotel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hotel not found")

    plan = (
        await db.execute(select(PlatformPlan).where(PlatformPlan.id == payload.platform_plan_id))
    ).scalar_one_or_none()
    if plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Platform plan not found")

    now = utcnow()
    duration_days = 365 if payload.billing_cycle == PlatformBillingCycle.ANNUAL.value else 30
    amount = (
        plan.annual_price_paise
        if payload.billing_cycle == PlatformBillingCycle.ANNUAL.value
        else plan.monthly_price_paise
    )

    # Mark previous active subscriptions for this hotel expired cleanly
    await db.execute(
        update(HotelPlatformSubscription)
        .where(
            HotelPlatformSubscription.hotel_id == hotel.id,
            HotelPlatformSubscription.status.in_(
                [HotelPlatformSubStatus.ACTIVE.value, HotelPlatformSubStatus.TRIALING.value]
            ),
        )
        .values(status=HotelPlatformSubStatus.EXPIRED.value)
    )

    sub = HotelPlatformSubscription(
        hotel_id=hotel.id,
        platform_plan_id=plan.id,
        billing_cycle=payload.billing_cycle,
        status=HotelPlatformSubStatus.ACTIVE.value,
        amount_paise=amount,
        starts_at=now,
        ends_at=now + timedelta(days=duration_days),
        auto_renew=True,
        notes=payload.notes,
        assigned_by_user_id=admin_user.id,
    )
    db.add(sub)
    await db.flush()

    if payload.record_payment and amount > 0:
        db.add(
            PlatformInvoicePayment(
                hotel_id=hotel.id,
                hotel_platform_subscription_id=sub.id,
                amount_paise=amount,
                currency="INR",
                status=PlatformInvoiceStatus.PAID.value,
                payment_method=payload.payment_method,
                reference=payload.payment_reference or f"mp_saas_{uuid4().hex[:10]}",
                recorded_by_user_id=admin_user.id,
                paid_at=now,
            )
        )

    hotel_service.record_audit_log(
        db,
        hotel_id=hotel.id,
        actor_user_id=admin_user.id,
        action="platform_billing.subscription_assigned",
        resource_type="hotel_platform_subscription",
        resource_id=str(sub.id),
        details={
            "plan_code": plan.code,
            "billing_cycle": payload.billing_cycle,
            "amount_paise": amount,
        },
    )
    await db.commit()
    await db.refresh(sub)
    return _serialize_hotel_platform_sub(sub, hotel_name=hotel.name, plan=plan)


async def update_hotel_platform_subscription(
    db: AsyncSession,
    *,
    admin_user: User,
    sub_id: UUID,
    payload: HotelPlatformSubUpdateRequest,
) -> HotelPlatformSubscriptionResponse:
    await set_rls_bypass(db, True)
    row = (
        await db.execute(
            select(HotelPlatformSubscription, Hotel.name, PlatformPlan)
            .join(Hotel, Hotel.id == HotelPlatformSubscription.hotel_id)
            .join(PlatformPlan, PlatformPlan.id == HotelPlatformSubscription.platform_plan_id)
            .where(HotelPlatformSubscription.id == sub_id)
        )
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Hotel platform subscription not found"
        )
    sub, h_name, plan = row

    if payload.status is not None:
        sub.status = payload.status
    if payload.auto_renew is not None:
        sub.auto_renew = payload.auto_renew
    if payload.notes is not None:
        sub.notes = payload.notes
    if payload.extend_days is not None:
        sub.ends_at = ensure_utc(sub.ends_at) + timedelta(days=payload.extend_days)

    hotel_service.record_audit_log(
        db,
        hotel_id=sub.hotel_id,
        actor_user_id=admin_user.id,
        action="platform_billing.subscription_updated",
        resource_type="hotel_platform_subscription",
        resource_id=str(sub.id),
        details=payload.model_dump(exclude_none=True),
    )
    await db.commit()
    await db.refresh(sub)
    return _serialize_hotel_platform_sub(sub, hotel_name=h_name, plan=plan)


async def update_user_account_status(
    db: AsyncSession,
    *,
    admin_user: User,
    target_user_id: UUID,
    payload: AdminUserStatusUpdateRequest,
) -> User:
    await set_rls_bypass(db, True)
    target = (await db.execute(select(User).where(User.id == target_user_id))).scalar_one_or_none()
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if target.id == admin_user.id and not payload.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Platform administrator cannot suspend their own account",
        )

    target.is_active = payload.is_active
    if not payload.is_active:
        await db.execute(
            update(AuthSession)
            .where(AuthSession.user_id == target.id, AuthSession.revoked_at.is_(None))
            .values(revoked_at=utcnow())
        )

    hotel_service.record_audit_log(
        db,
        hotel_id=None,
        actor_user_id=admin_user.id,
        action="admin.user_suspended" if not payload.is_active else "admin.user_reactivated",
        resource_type="user",
        resource_id=str(target.id),
        details={"is_active": payload.is_active, "reason": payload.reason},
    )
    await db.commit()
    loaded = await auth_service.get_user_with_memberships(db, target.id)
    return loaded or target


async def audited_admin_credit_adjustment(
    db: AsyncSession,
    *,
    admin_user: User,
    hotel_id: UUID,
    payload: AdminAuditedCreditAdjustmentRequest,
) -> Dict[str, Any]:
    """
    Append an audited ADMIN_ADJUSTMENT ledger transaction instead of mutating
    historical credit, attendance, or payment records.
    """
    await set_rls_bypass(db, True)
    hotel = (await db.execute(select(Hotel).where(Hotel.id == hotel_id))).scalar_one_or_none()
    if hotel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hotel not found")

    detail = await credit_service.admin_adjust_credits(
        db,
        hotel=hotel,
        actor=admin_user,
        subscription_id=payload.subscription_id,
        payload=AdminCreditAdjustmentRequest(
            amount=payload.amount,
            description=f"[SUPER_ADMIN AUDITED ADJUSTMENT] {payload.reason}",
            reference_id=f"super_admin:{admin_user.id}",
        ),
    )

    hotel_service.record_audit_log(
        db,
        hotel_id=hotel.id,
        actor_user_id=admin_user.id,
        action="admin.audited_credit_adjustment",
        resource_type="credit_account",
        resource_id=str(detail.account.id),
        details={
            "subscription_id": str(payload.subscription_id),
            "amount": payload.amount,
            "new_balance": detail.account.current_balance,
            "reason": payload.reason,
        },
    )
    await db.commit()

    await notification_service.emit_notification_safe(
        db,
        user_id=detail.account.student_user_id,
        hotel_id=hotel.id,
        event_type=NotificationEventType.CREDIT_RESTORATION.value
        if payload.amount > 0
        else NotificationEventType.ADMIN_ADJUSTMENT.value
        if hasattr(NotificationEventType, "ADMIN_ADJUSTMENT")
        else NotificationEventType.CREDIT_RESTORATION.value,
        title=f"Audited Credit Adjustment ({payload.amount:+d})",
        body=f"Platform Admin adjusted your {hotel.name} meal wallet by {payload.amount:+d} credit(s): {payload.reason}",
        payload={"subscription_id": str(payload.subscription_id), "amount": payload.amount},
    )

    return {
        "subscription_id": str(payload.subscription_id),
        "account_id": str(detail.account.id),
        "amount": payload.amount,
        "new_balance": detail.account.current_balance,
        "reason": payload.reason,
    }


async def get_admin_monitoring_snapshot(db: AsyncSession) -> AdminMonitoringResponse:
    await set_rls_bypass(db, True)

    def _to_audit_list(rows) -> List[AuditLogResponse]:
        return [
            AuditLogResponse(
                id=log.id,
                hotel_id=log.hotel_id,
                actor_user_id=log.actor_user_id,
                actor_email=actor_email,
                action=log.action,
                resource_type=log.resource_type,
                resource_id=log.resource_id,
                details=dict(log.details or {}),
                created_at=log.created_at,
            )
            for log, actor_email in rows
        ]

    # 1. Platform Activity
    act_rows = (
        await db.execute(
            select(AuditLog, User.email)
            .outerjoin(User, User.id == AuditLog.actor_user_id)
            .order_by(AuditLog.created_at.desc())
            .limit(25)
        )
    ).all()

    # 2. Hotel Onboarding Activity
    onb_rows = (
        await db.execute(
            select(AuditLog, User.email)
            .outerjoin(User, User.id == AuditLog.actor_user_id)
            .where(
                AuditLog.action.in_(
                    [
                        "hotel.onboarded",
                        "hotel.status_approved",
                        "hotel.status_rejected",
                        "hotel.status_suspended",
                        "admin.hotel_created",
                        "admin.hotel_reactivated",
                    ]
                )
            )
            .order_by(AuditLog.created_at.desc())
            .limit(25)
        )
    ).all()

    # 3. Security Events (auth audit logs + revoked sessions + password reset requests)
    sec_events: List[SecurityEventView] = []
    sec_audits = (
        await db.execute(
            select(AuditLog, User.email)
            .outerjoin(User, User.id == AuditLog.actor_user_id)
            .where(
                AuditLog.action.in_(
                    [
                        "auth.login_failed",
                        "auth.refresh_reuse_detected",
                        "admin.user_suspended",
                        "admin.user_reactivated",
                        "admin.audited_credit_adjustment",
                    ]
                )
            )
            .order_by(AuditLog.created_at.desc())
            .limit(15)
        )
    ).all()
    for log, email in sec_audits:
        sec_events.append(
            SecurityEventView(
                event_id=str(log.id),
                category=log.action,
                user_email=email,
                summary=str((log.details or {}).get("reason") or log.action),
                ip_address=(log.details or {}).get("ip_address"),
                created_at=log.created_at,
            )
        )

    revoked_sessions = (
        await db.execute(
            select(AuthSession, User.email)
            .join(User, User.id == AuthSession.user_id)
            .where(AuthSession.revoked_at.is_not(None))
            .order_by(AuthSession.revoked_at.desc())
            .limit(10)
        )
    ).all()
    for sess, email in revoked_sessions:
        sec_events.append(
            SecurityEventView(
                event_id=f"sess-{sess.id}",
                category="session.revoked",
                user_email=email,
                summary=f"Session revoked ({sess.user_agent or 'API/Browser'})",
                ip_address=sess.ip_address,
                created_at=sess.revoked_at or sess.created_at,
            )
        )
    reset_rows = (
        await db.execute(
            select(PasswordResetToken, User.email)
            .join(User, User.id == PasswordResetToken.user_id)
            .order_by(PasswordResetToken.created_at.desc())
            .limit(10)
        )
    ).all()
    for tok, email in reset_rows:
        sec_events.append(
            SecurityEventView(
                event_id=f"reset-{tok.id}",
                category="auth.password_reset",
                user_email=email,
                summary="Password reset token issued"
                + (" (used)" if tok.used_at is not None else " (pending)"),
                created_at=tok.created_at,
            )
        )
    sec_events.sort(key=lambda e: ensure_utc(e.created_at), reverse=True)

    # 4. Failed Payment Events
    failed_payments: List[FailedPaymentEventView] = []
    stu_failed = (
        await db.execute(
            select(PaymentRecord, Hotel.name)
            .join(Hotel, Hotel.id == PaymentRecord.hotel_id)
            .where(PaymentRecord.status == PaymentStatus.FAILED.value)
            .order_by(PaymentRecord.created_at.desc())
            .limit(20)
        )
    ).all()
    for pay, h_name in stu_failed:
        failed_payments.append(
            FailedPaymentEventView(
                source="STUDENT_PAYMENT",
                payment_id=pay.id,
                hotel_id=pay.hotel_id,
                hotel_name=h_name,
                amount_paise=pay.amount_paise,
                reference=pay.reference,
                failure_reason=pay.failure_reason,
                created_at=pay.created_at,
            )
        )
    plat_failed = (
        await db.execute(
            select(PlatformInvoicePayment, Hotel.name)
            .join(Hotel, Hotel.id == PlatformInvoicePayment.hotel_id)
            .where(PlatformInvoicePayment.status == PlatformInvoiceStatus.FAILED.value)
            .order_by(PlatformInvoicePayment.created_at.desc())
            .limit(10)
        )
    ).all()
    for inv, h_name in plat_failed:
        failed_payments.append(
            FailedPaymentEventView(
                source="PLATFORM_INVOICE",
                payment_id=inv.id,
                hotel_id=inv.hotel_id,
                hotel_name=h_name,
                amount_paise=inv.amount_paise,
                reference=inv.reference,
                failure_reason="Platform billing payment failed",
                created_at=inv.paid_at,
            )
        )
    failed_payments.sort(key=lambda f: ensure_utc(f.created_at), reverse=True)

    # 5. Suspended Accounts (Users + Hotels)
    suspended_list: List[SuspendedAccountView] = []
    inactive_users = (
        await db.execute(select(User).where(User.is_active.is_(False)).limit(25))
    ).scalars().all()
    for u in inactive_users:
        suspended_list.append(
            SuspendedAccountView(
                account_type="USER",
                id=u.id,
                name=u.full_name,
                email=u.email,
                status_label="SUSPENDED",
                reason="Account deactivated",
                updated_at=u.updated_at,
            )
        )
    susp_hotels = (
        await db.execute(
            select(Hotel).where(Hotel.status.in_([HotelStatus.SUSPENDED, HotelStatus.REJECTED])).limit(25)
        )
    ).scalars().all()
    for h in susp_hotels:
        suspended_list.append(
            SuspendedAccountView(
                account_type="HOTEL",
                id=h.id,
                name=h.name,
                email=h.email,
                status_label=h.status.value,
                reason=h.rejection_reason,
                updated_at=h.updated_at,
            )
        )

    # 6. System Health
    try:
        await db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = await check_database_connection()
    redis_client = await notification_service.get_redis_client()
    redis_ok = redis_client is not None
    if redis_client is not None:
        try:
            await redis_client.aclose()
        except Exception:
            pass
    failed_jobs = int(
        (
            await db.execute(
                select(func.count(BackgroundJobRun.id)).where(
                    BackgroundJobRun.status == JobRunStatus.FAILED.value
                )
            )
        ).scalar()
        or 0
    )

    return AdminMonitoringResponse(
        platform_activity=_to_audit_list(act_rows),
        hotel_onboarding_activity=_to_audit_list(onb_rows),
        security_events=sec_events[:25],
        failed_payment_events=failed_payments[:25],
        suspended_accounts=suspended_list,
        system_health=SystemHealthSnapshot(
            api_status="healthy" if db_ok else "degraded",
            version=settings.VERSION,
            database_connected=db_ok,
            redis_connected=redis_ok,
            failed_jobs_count=failed_jobs,
        ),
    )
