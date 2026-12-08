from datetime import date
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import (
    HotelAccessContext,
    get_current_user,
    require_hotel_manager,
    require_hotel_member,
    require_hotel_owner,
    require_hotel_staff,
    require_hotel_student,
    require_student,
)
from app.core.database import get_db
from app.core.tenancy import ensure_tenant_match
from app.models.hotel import HotelInvitation, HotelMembership, HotelRole
from app.models.tenant import (
    AttendanceRecord,
    CreditAccount,
    DailyMenu,
    MealPlan,
    PaymentRecord,
    RefundRecord,
    Subscription,
)
from app.models.user import User
from app.schemas.auth import MembershipSummary
from app.schemas.common import PaginatedResponse
from app.schemas.credit import (
    AdminCreditAdjustmentRequest,
    CreditAccountDetailResponse,
    CreditAccountResponse,
    ExpectedMealCountItem,
    ExpiryRunResponse,
    HotelClosureCreateRequest,
    HotelClosureResponse,
    MealDeductRequest,
    ReconciliationReportResponse,
)
from app.schemas.subscription_payment import (
    ManualPaymentCreateRequest,
    PaymentLedgerResponse,
    ReconciliationResponse,
    RefundCreateRequest,
    RefundResponse,
)
from app.schemas.attendance import (
    AttendanceRecordView,
    OwnerAttendanceSummaryResponse,
    PermanentQrResponse,
    QrReplaceRequest,
    ServiceControlResponse,
    ServiceControlUpdateRequest,
)
from app.schemas.hotel_dashboard import (
    ComprehensiveReportsResponse,
    DashboardOverviewMetricsResponse,
    EnrichedHotelSubscriptionResponse,
    HotelStudentDetailResponse,
    HotelStudentRowResponse,
)
from app.schemas.notification import GeneratedReportSummaryResponse
from app.schemas.hotel import (
    AttendanceResponse,
    AuditLogResponse,
    DailyMenuCreateRequest,
    DailyMenuResponse,
    HotelInvitationResponse,
    HotelMembershipAssignRequest,
    HotelMembershipResponse,
    HotelOnboardRequest,
    HotelOverviewResponse,
    HotelProfileUpdateRequest,
    HotelReportResponse,
    HotelResponse,
    HotelSettingsSchema,
    MealPlanCreateRequest,
    MealPlanResponse,
    OperatingHoursUpdateRequest,
    PaymentResponse,
    StaffInviteRequest,
    StaffUpdateRequest,
    SubscriptionResponse,
)
from app.services import (
    attendance_service,
    credit_service,
    hotel_dashboard_service,
    hotel_service,
    subscription_payment_service,
)

router = APIRouter()


@router.post(
    "/onboard",
    response_model=HotelResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit a new hotel onboarding application (starts as PENDING until SUPER_ADMIN approves)",
)
async def onboard_hotel(
    payload: HotelOnboardRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> HotelResponse:
    hotel = await hotel_service.onboard_hotel(db, owner_user=current_user, payload=payload)
    return hotel_service.serialize_hotel(hotel)


@router.get(
    "/my",
    response_model=List[MembershipSummary],
    summary="List the authenticated user's hotel memberships",
)
async def list_my_hotels(
    current_user: User = Depends(get_current_user),
) -> List[MembershipSummary]:
    return [
        MembershipSummary(
            id=m.id,
            hotel_id=m.hotel_id,
            hotel_name=m.hotel.name,
            hotel_slug=m.hotel.slug,
            hotel_status=m.hotel.status,
            role=m.role,
            is_active=m.is_active and m.hotel.is_active,
        )
        for m in (current_user.memberships or [])
        if m.hotel is not None and m.is_active and m.hotel.is_active
    ]


@router.get(
    "/student-access",
    response_model=List[MembershipSummary],
    summary="Verify user-level student access across active hotels",
)
async def verify_student_access(
    student_ctx=Depends(require_student),
) -> List[MembershipSummary]:
    _, memberships = student_ctx
    return [
        MembershipSummary(
            id=m.id,
            hotel_id=m.hotel_id,
            hotel_name=m.hotel.name,
            hotel_slug=m.hotel.slug,
            hotel_status=m.hotel.status,
            role=m.role,
            is_active=m.is_active,
        )
        for m in memberships
    ]


@router.get(
    "/{hotel_id}",
    response_model=HotelResponse,
    summary="Get hotel details (requires any active membership at this hotel)",
)
async def get_hotel_details(
    ctx: HotelAccessContext = Depends(require_hotel_member),
) -> HotelResponse:
    return hotel_service.serialize_hotel(ctx.hotel)


@router.get(
    "/{hotel_id}/overview",
    response_model=HotelOverviewResponse,
    summary="Hotel workspace overview (requires HOTEL_OWNER, HOTEL_MANAGER, or HOTEL_STAFF)",
)
async def get_hotel_overview(
    ctx: HotelAccessContext = Depends(require_hotel_staff),
    db: AsyncSession = Depends(get_db),
) -> HotelOverviewResponse:
    staff_count = (
        await db.execute(
            select(func.count(HotelMembership.id)).where(
                HotelMembership.hotel_id == ctx.hotel.id,
                HotelMembership.is_active.is_(True),
                HotelMembership.role.in_(
                    [HotelRole.HOTEL_OWNER, HotelRole.HOTEL_MANAGER, HotelRole.HOTEL_STAFF]
                ),
            )
        )
    ).scalar() or 0
    student_count = (
        await db.execute(
            select(func.count(HotelMembership.id)).where(
                HotelMembership.hotel_id == ctx.hotel.id,
                HotelMembership.is_active.is_(True),
                HotelMembership.role == HotelRole.STUDENT,
            )
        )
    ).scalar() or 0
    plan_count = (
        await db.execute(
            select(func.count(MealPlan.id)).where(
                MealPlan.hotel_id == ctx.hotel.id,
                MealPlan.is_published.is_(True),
                MealPlan.is_active.is_(True),
            )
        )
    ).scalar() or 0
    sub_count = (
        await db.execute(
            select(func.count(Subscription.id)).where(
                Subscription.hotel_id == ctx.hotel.id,
                Subscription.status == "ACTIVE",
            )
        )
    ).scalar() or 0

    return HotelOverviewResponse(
        hotel=hotel_service.serialize_hotel(ctx.hotel),
        your_role=ctx.membership.role,
        active_staff_count=staff_count,
        active_student_count=student_count,
        published_meal_plans_count=plan_count,
        active_subscriptions_count=sub_count,
    )


@router.patch(
    "/{hotel_id}/profile",
    response_model=HotelResponse,
    summary="Edit hotel profile details (requires HOTEL_OWNER or HOTEL_MANAGER)",
)
async def update_hotel_profile(
    payload: HotelProfileUpdateRequest,
    ctx: HotelAccessContext = Depends(require_hotel_manager),
    db: AsyncSession = Depends(get_db),
) -> HotelResponse:
    hotel = await hotel_service.update_hotel_profile(db, ctx.hotel, ctx.user, payload)
    return hotel_service.serialize_hotel(hotel)


@router.put(
    "/{hotel_id}/operating-hours",
    response_model=HotelResponse,
    summary="Update hotel operating hours (requires HOTEL_OWNER or HOTEL_MANAGER)",
)
async def update_operating_hours(
    payload: OperatingHoursUpdateRequest,
    ctx: HotelAccessContext = Depends(require_hotel_manager),
    db: AsyncSession = Depends(get_db),
) -> HotelResponse:
    hotel = await hotel_service.update_operating_hours(db, ctx.hotel, ctx.user, payload)
    return hotel_service.serialize_hotel(hotel)


@router.get(
    "/{hotel_id}/settings",
    response_model=HotelSettingsSchema,
    summary="Get owner-only hotel configuration and payout settings (requires HOTEL_OWNER)",
)
async def get_hotel_settings(
    ctx: HotelAccessContext = Depends(require_hotel_owner),
) -> HotelSettingsSchema:
    return HotelSettingsSchema(**credit_service.get_effective_hotel_settings(ctx.hotel))


@router.put(
    "/{hotel_id}/settings",
    response_model=HotelSettingsSchema,
    summary="Update owner-only hotel configuration and payout settings (requires HOTEL_OWNER)",
)
async def update_hotel_settings(
    payload: HotelSettingsSchema,
    ctx: HotelAccessContext = Depends(require_hotel_owner),
    db: AsyncSession = Depends(get_db),
) -> HotelSettingsSchema:
    return await hotel_service.update_hotel_settings(db, ctx.hotel, ctx.user, payload)


# ---------------------------------------------------------------------------
# Staff Management (Owner-Only Control)
# ---------------------------------------------------------------------------
@router.get(
    "/{hotel_id}/staff",
    response_model=List[HotelMembershipResponse],
    summary="List hotel owner, manager, and staff memberships (requires HOTEL_OWNER or HOTEL_MANAGER)",
)
async def list_hotel_staff(
    ctx: HotelAccessContext = Depends(require_hotel_manager),
    db: AsyncSession = Depends(get_db),
) -> List[HotelMembershipResponse]:
    rows = (
        await db.execute(
            select(HotelMembership)
            .options(selectinload(HotelMembership.user))
            .where(
                HotelMembership.hotel_id == ctx.hotel.id,
                HotelMembership.role.in_(
                    [HotelRole.HOTEL_OWNER, HotelRole.HOTEL_MANAGER, HotelRole.HOTEL_STAFF]
                ),
            )
            .order_by(HotelMembership.created_at.asc())
        )
    ).scalars().all()
    return [
        HotelMembershipResponse(
            id=row.id,
            user_id=row.user_id,
            user_email=row.user.email,
            user_full_name=row.user.full_name,
            hotel_id=row.hotel_id,
            role=row.role,
            is_active=row.is_active,
            created_at=row.created_at,
        )
        for row in rows
        if row.user is not None
    ]


@router.get(
    "/{hotel_id}/staff/invitations",
    response_model=List[HotelInvitationResponse],
    summary="List staff invitations for this hotel (requires HOTEL_OWNER)",
)
async def list_staff_invitations(
    ctx: HotelAccessContext = Depends(require_hotel_owner),
    db: AsyncSession = Depends(get_db),
) -> List[HotelInvitationResponse]:
    rows = (
        await db.execute(
            select(HotelInvitation)
            .where(HotelInvitation.hotel_id == ctx.hotel.id)
            .order_by(HotelInvitation.created_at.desc())
        )
    ).scalars().all()
    return [
        HotelInvitationResponse(
            id=inv.id,
            hotel_id=inv.hotel_id,
            email=inv.email,
            role=inv.role,
            status=inv.status,
            created_at=inv.created_at,
        )
        for inv in rows
    ]


@router.post(
    "/{hotel_id}/staff/invite",
    response_model=HotelInvitationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Invite a manager or staff member to this hotel (requires HOTEL_OWNER)",
)
async def invite_staff_member(
    payload: StaffInviteRequest,
    ctx: HotelAccessContext = Depends(require_hotel_owner),
    db: AsyncSession = Depends(get_db),
) -> HotelInvitationResponse:
    invitation, _ = await hotel_service.invite_staff(db, ctx.hotel, ctx.user, payload)
    return invitation


@router.patch(
    "/{hotel_id}/staff/{membership_id}",
    response_model=HotelMembershipResponse,
    summary="Update a staff member's role or active status (requires HOTEL_OWNER)",
)
async def update_staff_member(
    membership_id: UUID,
    payload: StaffUpdateRequest,
    ctx: HotelAccessContext = Depends(require_hotel_owner),
    db: AsyncSession = Depends(get_db),
) -> HotelMembershipResponse:
    return await hotel_service.update_staff_membership(db, ctx.hotel, ctx.user, membership_id, payload)


@router.delete(
    "/{hotel_id}/staff/{membership_id}",
    response_model=HotelMembershipResponse,
    summary="Deactivate a staff membership (requires HOTEL_OWNER)",
)
async def deactivate_staff_member(
    membership_id: UUID,
    ctx: HotelAccessContext = Depends(require_hotel_owner),
    db: AsyncSession = Depends(get_db),
) -> HotelMembershipResponse:
    return await hotel_service.update_staff_membership(
        db,
        ctx.hotel,
        ctx.user,
        membership_id,
        StaffUpdateRequest(is_active=False),
    )


@router.get(
    "/{hotel_id}/staff/activity",
    response_model=PaginatedResponse[AuditLogResponse],
    summary="Review hotel staff and owner activity audit logs (requires HOTEL_OWNER)",
)
async def list_staff_activity(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: HotelAccessContext = Depends(require_hotel_owner),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[AuditLogResponse]:
    return await hotel_service.list_hotel_audit_logs(db, ctx.hotel.id, page, page_size)


# ---------------------------------------------------------------------------
# Tenant-Isolated Operational Endpoints (Students, Subscriptions, Attendance,
# Menus, Meal Plans, Payments, Reports)
# ---------------------------------------------------------------------------
@router.get(
    "/{hotel_id}/students",
    response_model=PaginatedResponse[HotelMembershipResponse],
    summary="List students enrolled at this hotel (tenant-isolated)",
)
async def list_hotel_students(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: HotelAccessContext = Depends(require_hotel_staff),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[HotelMembershipResponse]:
    filters = [
        HotelMembership.hotel_id == ctx.hotel.id,
        HotelMembership.role == HotelRole.STUDENT,
    ]
    total = (await db.execute(select(func.count(HotelMembership.id)).where(*filters))).scalar() or 0
    offset = (page - 1) * page_size
    rows = (
        await db.execute(
            select(HotelMembership)
            .options(selectinload(HotelMembership.user))
            .where(*filters)
            .order_by(HotelMembership.created_at.desc())
            .offset(offset)
            .limit(page_size)
        )
    ).scalars().all()
    items = [
        HotelMembershipResponse(
            id=row.id,
            user_id=row.user_id,
            user_email=row.user.email,
            user_full_name=row.user.full_name,
            hotel_id=row.hotel_id,
            role=row.role,
            is_active=row.is_active,
            created_at=row.created_at,
        )
        for row in rows
        if row.user is not None
    ]
    return PaginatedResponse.create(items=items, total=total, page=page, page_size=page_size)


@router.get(
    "/{hotel_id}/meal-plans",
    response_model=PaginatedResponse[MealPlanResponse],
    summary="List meal plans for this hotel",
)
async def list_hotel_meal_plans(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: HotelAccessContext = Depends(require_hotel_member),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[MealPlanResponse]:
    filters = [MealPlan.hotel_id == ctx.hotel.id]
    total = (await db.execute(select(func.count(MealPlan.id)).where(*filters))).scalar() or 0
    rows = (
        await db.execute(
            select(MealPlan)
            .where(*filters)
            .order_by(MealPlan.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()
    items = [
        MealPlanResponse(
            id=p.id,
            hotel_id=p.hotel_id,
            name=p.name,
            description=p.description,
            price_paise=p.price_paise,
            duration_days=p.duration_days,
            meals_per_day=p.meals_per_day,
            is_published=p.is_published,
            is_active=p.is_active,
            created_at=p.created_at,
        )
        for p in rows
    ]
    return PaginatedResponse.create(items=items, total=total, page=page, page_size=page_size)


@router.post(
    "/{hotel_id}/meal-plans",
    response_model=MealPlanResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a meal plan for this hotel (requires HOTEL_OWNER or HOTEL_MANAGER)",
)
async def create_hotel_meal_plan(
    payload: MealPlanCreateRequest,
    ctx: HotelAccessContext = Depends(require_hotel_manager),
    db: AsyncSession = Depends(get_db),
) -> MealPlanResponse:
    plan = MealPlan(
        hotel_id=ctx.hotel.id,
        name=payload.name.strip(),
        description=payload.description,
        price_paise=payload.price_paise,
        duration_days=payload.duration_days,
        meals_per_day=payload.meals_per_day,
        is_published=payload.is_published,
        is_active=True,
    )
    db.add(plan)
    await db.flush()
    hotel_service.record_audit_log(
        db,
        hotel_id=ctx.hotel.id,
        actor_user_id=ctx.user.id,
        action="meal_plan.created",
        resource_type="meal_plan",
        resource_id=str(plan.id),
        details={"name": plan.name, "price_paise": plan.price_paise},
    )
    await db.commit()
    await db.refresh(plan)
    return MealPlanResponse(
        id=plan.id,
        hotel_id=plan.hotel_id,
        name=plan.name,
        description=plan.description,
        price_paise=plan.price_paise,
        duration_days=plan.duration_days,
        meals_per_day=plan.meals_per_day,
        is_published=plan.is_published,
        is_active=plan.is_active,
        created_at=plan.created_at,
    )


@router.get(
    "/{hotel_id}/menus",
    response_model=PaginatedResponse[DailyMenuResponse],
    summary="List daily menus for this hotel",
)
async def list_hotel_menus(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: HotelAccessContext = Depends(require_hotel_member),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[DailyMenuResponse]:
    filters = [DailyMenu.hotel_id == ctx.hotel.id]
    total = (await db.execute(select(func.count(DailyMenu.id)).where(*filters))).scalar() or 0
    rows = (
        await db.execute(
            select(DailyMenu)
            .where(*filters)
            .order_by(DailyMenu.menu_date.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()
    items = [
        DailyMenuResponse(
            id=m.id,
            hotel_id=m.hotel_id,
            menu_date=m.menu_date,
            meal_type=m.meal_type,
            items_summary=m.items_summary,
            is_active=m.is_active,
            created_at=m.created_at,
        )
        for m in rows
    ]
    return PaginatedResponse.create(items=items, total=total, page=page, page_size=page_size)


@router.post(
    "/{hotel_id}/menus",
    response_model=DailyMenuResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Publish a daily menu for this hotel (requires HOTEL_OWNER or HOTEL_MANAGER)",
)
async def create_hotel_menu(
    payload: DailyMenuCreateRequest,
    ctx: HotelAccessContext = Depends(require_hotel_manager),
    db: AsyncSession = Depends(get_db),
) -> DailyMenuResponse:
    menu = DailyMenu(
        hotel_id=ctx.hotel.id,
        menu_date=payload.menu_date,
        meal_type=payload.meal_type.strip().upper(),
        items_summary=payload.items_summary.strip(),
        is_active=True,
    )
    db.add(menu)
    await db.flush()
    hotel_service.record_audit_log(
        db,
        hotel_id=ctx.hotel.id,
        actor_user_id=ctx.user.id,
        action="menu.created",
        resource_type="menu",
        resource_id=str(menu.id),
        details={"menu_date": str(menu.menu_date), "meal_type": menu.meal_type},
    )
    await db.commit()
    await db.refresh(menu)
    return DailyMenuResponse(
        id=menu.id,
        hotel_id=menu.hotel_id,
        menu_date=menu.menu_date,
        meal_type=menu.meal_type,
        items_summary=menu.items_summary,
        is_active=menu.is_active,
        created_at=menu.created_at,
    )


@router.get(
    "/{hotel_id}/menus/{menu_id}",
    response_model=DailyMenuResponse,
    summary="Get a single menu scoped strictly to this hotel",
)
async def get_hotel_menu_detail(
    menu_id: UUID,
    ctx: HotelAccessContext = Depends(require_hotel_member),
    db: AsyncSession = Depends(get_db),
) -> DailyMenuResponse:
    menu = (
        await db.execute(
            select(DailyMenu).where(DailyMenu.id == menu_id, DailyMenu.hotel_id == ctx.hotel.id)
        )
    ).scalar_one_or_none()
    if menu is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Menu not found")
    ensure_tenant_match(menu.hotel_id, ctx.hotel.id)
    return DailyMenuResponse(
        id=menu.id,
        hotel_id=menu.hotel_id,
        menu_date=menu.menu_date,
        meal_type=menu.meal_type,
        items_summary=menu.items_summary,
        is_active=menu.is_active,
        created_at=menu.created_at,
    )


@router.get(
    "/{hotel_id}/subscriptions",
    response_model=PaginatedResponse[SubscriptionResponse],
    summary="List subscriptions scoped to this hotel",
)
async def list_hotel_subscriptions(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: HotelAccessContext = Depends(require_hotel_staff),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[SubscriptionResponse]:
    filters = [Subscription.hotel_id == ctx.hotel.id]
    total = (await db.execute(select(func.count(Subscription.id)).where(*filters))).scalar() or 0
    rows = (
        await db.execute(
            select(Subscription)
            .where(*filters)
            .order_by(Subscription.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()
    items = [
        SubscriptionResponse(
            id=s.id,
            hotel_id=s.hotel_id,
            student_user_id=s.student_user_id,
            meal_plan_id=s.meal_plan_id,
            status=s.status,
            meals_remaining=s.meals_remaining,
            starts_at=s.starts_at,
            ends_at=s.ends_at,
        )
        for s in rows
    ]
    return PaginatedResponse.create(items=items, total=total, page=page, page_size=page_size)


@router.get(
    "/{hotel_id}/subscriptions/{subscription_id}",
    response_model=SubscriptionResponse,
    summary="Get a single subscription scoped strictly to this hotel",
)
async def get_hotel_subscription_detail(
    subscription_id: UUID,
    ctx: HotelAccessContext = Depends(require_hotel_staff),
    db: AsyncSession = Depends(get_db),
) -> SubscriptionResponse:
    sub = (
        await db.execute(
            select(Subscription).where(
                Subscription.id == subscription_id,
                Subscription.hotel_id == ctx.hotel.id,
            )
        )
    ).scalar_one_or_none()
    if sub is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subscription not found")
    ensure_tenant_match(sub.hotel_id, ctx.hotel.id)
    return SubscriptionResponse(
        id=sub.id,
        hotel_id=sub.hotel_id,
        student_user_id=sub.student_user_id,
        meal_plan_id=sub.meal_plan_id,
        status=sub.status,
        meals_remaining=sub.meals_remaining,
        starts_at=sub.starts_at,
        ends_at=sub.ends_at,
    )


@router.get(
    "/{hotel_id}/attendance",
    response_model=PaginatedResponse[AttendanceResponse],
    summary="List attendance records scoped to this hotel (owner-only)",
)
async def list_hotel_attendance(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: HotelAccessContext = Depends(require_hotel_owner),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[AttendanceResponse]:
    filters = [AttendanceRecord.hotel_id == ctx.hotel.id]
    total = (await db.execute(select(func.count(AttendanceRecord.id)).where(*filters))).scalar() or 0
    rows = (
        await db.execute(
            select(AttendanceRecord)
            .where(*filters)
            .order_by(AttendanceRecord.scanned_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()
    items = [
        AttendanceResponse(
            id=a.id,
            hotel_id=a.hotel_id,
            subscription_id=a.subscription_id,
            student_user_id=a.student_user_id,
            meal_type=a.meal_type,
            scanned_at=a.scanned_at,
        )
        for a in rows
    ]
    return PaginatedResponse.create(items=items, total=total, page=page, page_size=page_size)


@router.get(
    "/{hotel_id}/payments",
    response_model=PaginatedResponse[PaymentLedgerResponse],
    summary="List immutable payment ledger for this hotel (owner-only)",
)
async def list_hotel_payments(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: HotelAccessContext = Depends(require_hotel_owner),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[PaymentLedgerResponse]:
    filters = [PaymentRecord.hotel_id == ctx.hotel.id]
    total = (await db.execute(select(func.count(PaymentRecord.id)).where(*filters))).scalar() or 0
    rows = (
        await db.execute(
            select(PaymentRecord)
            .where(*filters)
            .order_by(PaymentRecord.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()
    user_ids = {
        uid
        for p in rows
        for uid in (p.student_user_id, p.recorded_by_user_id)
        if uid is not None
    }
    emails_by_id = {}
    if user_ids:
        user_rows = (
            await db.execute(select(User.id, User.email).where(User.id.in_(user_ids)))
        ).all()
        emails_by_id = {uid: email for uid, email in user_rows}

    items = [
        subscription_payment_service.serialize_payment(
            p,
            student_email=emails_by_id.get(p.student_user_id) if p.student_user_id else None,
            recorded_by_email=emails_by_id.get(p.recorded_by_user_id) if p.recorded_by_user_id else None,
        )
        for p in rows
    ]
    return PaginatedResponse.create(items=items, total=total, page=page, page_size=page_size)


@router.get(
    "/{hotel_id}/payments/{payment_id}",
    response_model=PaymentLedgerResponse,
    summary="Get a single payment record scoped strictly to this hotel (owner-only)",
)
async def get_hotel_payment_detail(
    payment_id: UUID,
    ctx: HotelAccessContext = Depends(require_hotel_owner),
    db: AsyncSession = Depends(get_db),
) -> PaymentLedgerResponse:
    payment = (
        await db.execute(
            select(PaymentRecord).where(
                PaymentRecord.id == payment_id,
                PaymentRecord.hotel_id == ctx.hotel.id,
            )
        )
    ).scalar_one_or_none()
    if payment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found")
    ensure_tenant_match(payment.hotel_id, ctx.hotel.id)
    return subscription_payment_service.serialize_payment(payment)


@router.post(
    "/{hotel_id}/payments/manual",
    response_model=PaymentLedgerResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Record an authorized manual offline payment (owner-only)",
)
async def record_manual_payment(
    payload: ManualPaymentCreateRequest,
    ctx: HotelAccessContext = Depends(require_hotel_owner),
    db: AsyncSession = Depends(get_db),
) -> PaymentLedgerResponse:
    return await subscription_payment_service.record_manual_offline_payment(
        db,
        hotel=ctx.hotel,
        owner_user=ctx.user,
        payload=payload,
    )


@router.post(
    "/{hotel_id}/payments/{payment_id}/refund",
    response_model=RefundResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Issue an immutable refund record for a hotel payment (owner-only)",
)
async def refund_hotel_payment(
    payment_id: UUID,
    payload: RefundCreateRequest,
    ctx: HotelAccessContext = Depends(require_hotel_owner),
    db: AsyncSession = Depends(get_db),
) -> RefundResponse:
    return await subscription_payment_service.issue_refund(
        db,
        hotel=ctx.hotel,
        owner_user=ctx.user,
        payment_id=payment_id,
        payload=payload,
    )


@router.get(
    "/{hotel_id}/refunds",
    response_model=List[RefundResponse],
    summary="List refund records for this hotel (owner-only)",
)
async def list_hotel_refunds(
    ctx: HotelAccessContext = Depends(require_hotel_owner),
    db: AsyncSession = Depends(get_db),
) -> List[RefundResponse]:
    rows = (
        await db.execute(
            select(RefundRecord)
            .where(RefundRecord.hotel_id == ctx.hotel.id)
            .order_by(RefundRecord.created_at.desc())
        )
    ).scalars().all()
    return [subscription_payment_service.serialize_refund(r) for r in rows]


@router.post(
    "/{hotel_id}/payments/reconcile",
    response_model=ReconciliationResponse,
    summary="Reconcile pending payment orders with provider status (owner-only)",
)
async def reconcile_payments(
    ctx: HotelAccessContext = Depends(require_hotel_owner),
    db: AsyncSession = Depends(get_db),
) -> ReconciliationResponse:
    return await subscription_payment_service.reconcile_hotel_payments(
        db,
        hotel=ctx.hotel,
        owner_user=ctx.user,
    )


# ---------------------------------------------------------------------------
# Phase 6: Hotel Credit Accounts, Ledger Controls, Closures & Expected Counts
# ---------------------------------------------------------------------------
@router.get(
    "/{hotel_id}/credits/accounts",
    response_model=PaginatedResponse[CreditAccountResponse],
    summary="List subscription credit accounts for this hotel (manager/owner)",
)
async def list_hotel_credit_accounts(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: HotelAccessContext = Depends(require_hotel_manager),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[CreditAccountResponse]:
    filters = [CreditAccount.hotel_id == ctx.hotel.id]
    total = (await db.execute(select(func.count(CreditAccount.id)).where(*filters))).scalar() or 0
    rows = (
        await db.execute(
            select(CreditAccount)
            .where(*filters)
            .order_by(CreditAccount.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()
    items = [await credit_service.serialize_credit_account(db, row, hotel=ctx.hotel) for row in rows]
    return PaginatedResponse.create(items=items, total=total, page=page, page_size=page_size)


@router.post(
    "/{hotel_id}/credits/accounts/{subscription_id}/adjust",
    response_model=CreditAccountDetailResponse,
    summary="Issue an immutable ADMIN_ADJUSTMENT on a credit account (owner-only)",
)
async def adjust_hotel_credit_account(
    subscription_id: UUID,
    payload: AdminCreditAdjustmentRequest,
    ctx: HotelAccessContext = Depends(require_hotel_owner),
    db: AsyncSession = Depends(get_db),
) -> CreditAccountDetailResponse:
    return await credit_service.admin_adjust_credits(
        db,
        hotel=ctx.hotel,
        actor=ctx.user,
        subscription_id=subscription_id,
        payload=payload,
    )


@router.post(
    "/{hotel_id}/credits/accounts/{subscription_id}/deduct",
    response_model=CreditAccountDetailResponse,
    summary="Deduct 1 meal credit as MEAL_CONSUMED for a served meal slot (manager/owner)",
)
async def deduct_hotel_meal_credit(
    subscription_id: UUID,
    payload: MealDeductRequest,
    ctx: HotelAccessContext = Depends(require_hotel_manager),
    db: AsyncSession = Depends(get_db),
) -> CreditAccountDetailResponse:
    return await credit_service.deduct_meal_credit(
        db,
        hotel=ctx.hotel,
        actor=ctx.user,
        subscription_id=subscription_id,
        payload=payload,
    )


@router.post(
    "/{hotel_id}/credits/accounts/{subscription_id}/reconcile",
    response_model=ReconciliationReportResponse,
    summary="Reconcile a credit account balance against its immutable ledger sum (manager/owner)",
)
async def reconcile_hotel_credit_account(
    subscription_id: UUID,
    ctx: HotelAccessContext = Depends(require_hotel_manager),
    db: AsyncSession = Depends(get_db),
) -> ReconciliationReportResponse:
    return await credit_service.reconcile_credit_account(
        db,
        hotel=ctx.hotel,
        actor=ctx.user,
        subscription_id=subscription_id,
    )


@router.post(
    "/{hotel_id}/credits/closures",
    response_model=HotelClosureResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Declare hotel closure on a date/meal and credit affected subscribers once (manager/owner)",
)
async def declare_hotel_closure(
    payload: HotelClosureCreateRequest,
    ctx: HotelAccessContext = Depends(require_hotel_manager),
    db: AsyncSession = Depends(get_db),
) -> HotelClosureResponse:
    return await credit_service.declare_hotel_closure(
        db,
        hotel=ctx.hotel,
        actor=ctx.user,
        payload=payload,
    )


@router.get(
    "/{hotel_id}/credits/expected-meals",
    response_model=List[ExpectedMealCountItem],
    summary="Get expected meal counts for a date in hotel-local timezone (staff/manager/owner)",
)
async def get_expected_meals(
    target_date: Optional[date] = Query(default=None),
    ctx: HotelAccessContext = Depends(require_hotel_staff),
    db: AsyncSession = Depends(get_db),
) -> List[ExpectedMealCountItem]:
    effective_date = target_date or credit_service.get_hotel_local_now(ctx.hotel).date()
    return await credit_service.get_hotel_expected_meals_for_date(db, ctx.hotel, effective_date)


@router.post(
    "/{hotel_id}/credits/run-expiry",
    response_model=ExpiryRunResponse,
    summary="Process expired subscriptions & rollover policies for this hotel (owner-only)",
)
async def run_hotel_expiry(
    ctx: HotelAccessContext = Depends(require_hotel_owner),
    db: AsyncSession = Depends(get_db),
) -> ExpiryRunResponse:
    return await credit_service.run_hotel_credit_expiry(
        db,
        hotel=ctx.hotel,
        actor=ctx.user,
    )


@router.get(
    "/{hotel_id}/reports",
    response_model=HotelReportResponse,
    summary="Hotel-scoped operational & revenue report (requires HOTEL_OWNER or HOTEL_MANAGER)",
)
async def get_hotel_report(
    ctx: HotelAccessContext = Depends(require_hotel_manager),
    db: AsyncSession = Depends(get_db),
) -> HotelReportResponse:
    total_students = (
        await db.execute(
            select(func.count(HotelMembership.id)).where(
                HotelMembership.hotel_id == ctx.hotel.id,
                HotelMembership.role == HotelRole.STUDENT,
                HotelMembership.is_active.is_(True),
            )
        )
    ).scalar() or 0
    active_subs = (
        await db.execute(
            select(func.count(Subscription.id)).where(
                Subscription.hotel_id == ctx.hotel.id,
                Subscription.status == "ACTIVE",
            )
        )
    ).scalar() or 0
    total_attendance = (
        await db.execute(
            select(func.count(AttendanceRecord.id)).where(
                AttendanceRecord.hotel_id == ctx.hotel.id,
            )
        )
    ).scalar() or 0
    total_menus = (
        await db.execute(
            select(func.count(DailyMenu.id)).where(
                DailyMenu.hotel_id == ctx.hotel.id,
            )
        )
    ).scalar() or 0
    total_revenue = (
        await db.execute(
            select(func.coalesce(func.sum(PaymentRecord.amount_paise), 0)).where(
                PaymentRecord.hotel_id == ctx.hotel.id,
                PaymentRecord.status.in_(["PAID", "CAPTURED", "RECORDED_OFFLINE"]),
            )
        )
    ).scalar() or 0

    return HotelReportResponse(
        hotel_id=ctx.hotel.id,
        hotel_name=ctx.hotel.name,
        total_students=total_students,
        active_subscriptions=active_subs,
        total_attendance_scans=total_attendance,
        total_menus=total_menus,
        total_revenue_paise=int(total_revenue),
    )


# ---------------------------------------------------------------------------
# Phase 2 Role Check Endpoints (Preserved for RBAC Contracts)
# ---------------------------------------------------------------------------
@router.get("/{hotel_id}/owner-panel", summary="Hotel owner scoped control check")
async def hotel_owner_panel(ctx: HotelAccessContext = Depends(require_hotel_owner)) -> dict:
    return {
        "hotel_id": str(ctx.hotel.id),
        "hotel_name": ctx.hotel.name,
        "role": ctx.membership.role.value,
        "scope": "owner",
    }


@router.get("/{hotel_id}/manager-panel", summary="Hotel manager scoped control check")
async def hotel_manager_panel(ctx: HotelAccessContext = Depends(require_hotel_manager)) -> dict:
    return {
        "hotel_id": str(ctx.hotel.id),
        "hotel_name": ctx.hotel.name,
        "role": ctx.membership.role.value,
        "scope": "manager",
    }


@router.get("/{hotel_id}/staff-panel", summary="Hotel staff scoped control check")
async def hotel_staff_panel(ctx: HotelAccessContext = Depends(require_hotel_staff)) -> dict:
    return {
        "hotel_id": str(ctx.hotel.id),
        "hotel_name": ctx.hotel.name,
        "role": ctx.membership.role.value,
        "scope": "staff",
    }


@router.get("/{hotel_id}/student-panel", summary="Hotel student scoped control check")
async def hotel_student_panel(ctx: HotelAccessContext = Depends(require_hotel_student)) -> dict:
    return {
        "hotel_id": str(ctx.hotel.id),
        "hotel_name": ctx.hotel.name,
        "role": ctx.membership.role.value,
        "scope": "student",
    }


@router.get(
    "/{hotel_id}/members",
    response_model=List[HotelMembershipResponse],
    summary="List members of a hotel (requires HOTEL_OWNER or HOTEL_MANAGER at that hotel)",
)
async def list_hotel_members(
    ctx: HotelAccessContext = Depends(require_hotel_manager),
    db: AsyncSession = Depends(get_db),
) -> List[HotelMembershipResponse]:
    stmt = (
        select(HotelMembership)
        .options(selectinload(HotelMembership.user))
        .where(HotelMembership.hotel_id == ctx.hotel.id)
        .order_by(HotelMembership.created_at.asc())
    )
    rows = (await db.execute(stmt)).scalars().all()
    return [
        HotelMembershipResponse(
            id=row.id,
            user_id=row.user_id,
            user_email=row.user.email,
            user_full_name=row.user.full_name,
            hotel_id=row.hotel_id,
            role=row.role,
            is_active=row.is_active,
            created_at=row.created_at,
        )
        for row in rows
        if row.user is not None
    ]


@router.post(
    "/{hotel_id}/members",
    response_model=HotelMembershipResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Assign or update a user's membership role at this hotel (requires HOTEL_OWNER)",
)
async def assign_hotel_member(
    payload: HotelMembershipAssignRequest,
    ctx: HotelAccessContext = Depends(require_hotel_owner),
    db: AsyncSession = Depends(get_db),
) -> HotelMembershipResponse:
    target_user = (
        await db.execute(select(User).where(User.id == payload.user_id))
    ).scalar_one_or_none()
    if target_user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target user not found")

    existing = (
        await db.execute(
            select(HotelMembership).where(
                HotelMembership.user_id == payload.user_id,
                HotelMembership.hotel_id == ctx.hotel.id,
            )
        )
    ).scalar_one_or_none()

    if existing is not None:
        existing.role = payload.role
        existing.is_active = payload.is_active
        membership = existing
    else:
        membership = HotelMembership(
            user_id=payload.user_id,
            hotel_id=ctx.hotel.id,
            role=payload.role,
            is_active=payload.is_active,
        )
        db.add(membership)

    try:
        await db.commit()
        await db.refresh(membership)
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Membership conflict")

    return HotelMembershipResponse(
        id=membership.id,
        user_id=membership.user_id,
        user_email=target_user.email,
        user_full_name=target_user.full_name,
        hotel_id=membership.hotel_id,
        role=membership.role,
        is_active=membership.is_active,
        created_at=membership.created_at,
    )


# ---------------------------------------------------------------------------
# Phase 7: Permanent Hotel QR & Owner-Only Attendance Controls
# ---------------------------------------------------------------------------
@router.get(
    "/{hotel_id}/qr",
    response_model=PermanentQrResponse,
    summary="Get the permanent QR code for this approved hotel (owner-only; never auto-rotates)",
)
async def get_hotel_permanent_qr(
    ctx: HotelAccessContext = Depends(require_hotel_owner),
    db: AsyncSession = Depends(get_db),
) -> PermanentQrResponse:
    return await attendance_service.get_or_create_owner_permanent_qr(
        db,
        hotel=ctx.hotel,
        owner_user=ctx.user,
    )


@router.post(
    "/{hotel_id}/qr/revoke-replace",
    response_model=PermanentQrResponse,
    summary="Revoke a compromised permanent QR code and issue a replacement (owner-only)",
)
async def replace_hotel_permanent_qr(
    payload: QrReplaceRequest,
    ctx: HotelAccessContext = Depends(require_hotel_owner),
    db: AsyncSession = Depends(get_db),
) -> PermanentQrResponse:
    return await attendance_service.revoke_and_replace_permanent_qr(
        db,
        hotel=ctx.hotel,
        owner_user=ctx.user,
        reason=payload.reason,
    )


@router.get(
    "/{hotel_id}/attendance/summary",
    response_model=OwnerAttendanceSummaryResponse,
    summary="Get daily owner attendance dashboard metrics, service gates & recent check-ins (owner-only)",
)
async def get_owner_attendance_summary(
    target_date: Optional[date] = Query(default=None),
    ctx: HotelAccessContext = Depends(require_hotel_owner),
    db: AsyncSession = Depends(get_db),
) -> OwnerAttendanceSummaryResponse:
    return await attendance_service.get_owner_attendance_summary(
        db,
        hotel=ctx.hotel,
        target_date=target_date,
    )


@router.put(
    "/{hotel_id}/attendance/services/{meal_type}",
    response_model=ServiceControlResponse,
    summary="Open or close attendance check-in for a meal service on a date (owner-only)",
)
async def toggle_attendance_service(
    meal_type: str,
    payload: ServiceControlUpdateRequest,
    ctx: HotelAccessContext = Depends(require_hotel_owner),
    db: AsyncSession = Depends(get_db),
) -> ServiceControlResponse:
    return await attendance_service.set_meal_service_open_state(
        db,
        hotel=ctx.hotel,
        owner_user=ctx.user,
        meal_type=meal_type,
        service_date=payload.service_date,
        is_open=payload.is_open,
    )


# ---------------------------------------------------------------------------
# Phase 8: SaaS Hotel Owner & Staff Dashboard Analytics, Students, Export & Reports
# ---------------------------------------------------------------------------
@router.get(
    "/{hotel_id}/dashboard/overview",
    response_model=DashboardOverviewMetricsResponse,
    summary="Real-time SaaS overview KPIs & 7-day trend (monthly revenue owner-only)",
)
async def get_hotel_dashboard_overview(
    ctx: HotelAccessContext = Depends(require_hotel_staff),
    db: AsyncSession = Depends(get_db),
) -> DashboardOverviewMetricsResponse:
    return await hotel_dashboard_service.get_dashboard_overview(
        db,
        hotel=ctx.hotel,
        caller_role=ctx.membership.role,
    )


@router.get(
    "/{hotel_id}/dashboard/students",
    response_model=PaginatedResponse[HotelStudentRowResponse],
    summary="Searchable, filterable hotel student directory",
)
async def list_dashboard_students(
    q: Optional[str] = Query(default=None, max_length=120),
    status_filter: str = Query(default="all", pattern="^(all|active|expiring|inactive)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: HotelAccessContext = Depends(require_hotel_staff),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[HotelStudentRowResponse]:
    return await hotel_dashboard_service.list_hotel_students_directory(
        db,
        hotel=ctx.hotel,
        caller_role=ctx.membership.role,
        q=q,
        status_filter=status_filter,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/{hotel_id}/dashboard/students/{student_user_id}",
    response_model=HotelStudentDetailResponse,
    summary="Hotel-scoped student profile, subscriptions, credits & (owner-only) attendance history",
)
async def get_dashboard_student_detail(
    student_user_id: UUID,
    ctx: HotelAccessContext = Depends(require_hotel_staff),
    db: AsyncSession = Depends(get_db),
) -> HotelStudentDetailResponse:
    return await hotel_dashboard_service.get_hotel_student_detail(
        db,
        hotel=ctx.hotel,
        caller_role=ctx.membership.role,
        student_user_id=student_user_id,
    )


@router.get(
    "/{hotel_id}/dashboard/subscriptions",
    response_model=PaginatedResponse[EnrichedHotelSubscriptionResponse],
    summary="Searchable, filterable hotel subscriptions table (manager/owner)",
)
async def list_dashboard_subscriptions(
    q: Optional[str] = Query(default=None, max_length=120),
    status_filter: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: HotelAccessContext = Depends(require_hotel_manager),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[EnrichedHotelSubscriptionResponse]:
    return await hotel_dashboard_service.list_enriched_hotel_subscriptions(
        db,
        hotel=ctx.hotel,
        q=q,
        status_filter=status_filter,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/{hotel_id}/dashboard/attendance/history",
    response_model=PaginatedResponse[AttendanceRecordView],
    summary="Filterable & searchable attendance history table (owner-only)",
)
async def list_dashboard_attendance_history(
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    meal_type: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None, max_length=120),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: HotelAccessContext = Depends(require_hotel_owner),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[AttendanceRecordView]:
    return await hotel_dashboard_service.list_attendance_history(
        db,
        hotel=ctx.hotel,
        date_from=date_from,
        date_to=date_to,
        meal_type=meal_type,
        q=q,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/{hotel_id}/dashboard/attendance/export",
    summary="Export filtered attendance history as CSV or Excel spreadsheet (owner-only)",
)
async def export_dashboard_attendance(
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    meal_type: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None, max_length=120),
    format: str = Query(default="csv", pattern="^(csv|excel)$"),
    ctx: HotelAccessContext = Depends(require_hotel_owner),
    db: AsyncSession = Depends(get_db),
) -> Response:
    content, media_type, filename = await hotel_dashboard_service.export_attendance_bytes(
        db,
        hotel=ctx.hotel,
        date_from=date_from,
        date_to=date_to,
        meal_type=meal_type,
        q=q,
        export_format=format,
    )
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get(
    "/{hotel_id}/dashboard/reports",
    response_model=ComprehensiveReportsResponse,
    summary="Full daily/monthly attendance, consumption, subscription, payment & credit reports (owner-only)",
)
async def get_comprehensive_hotel_reports(
    target_date: Optional[date] = Query(default=None),
    month: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
    ctx: HotelAccessContext = Depends(require_hotel_owner),
    db: AsyncSession = Depends(get_db),
) -> ComprehensiveReportsResponse:
    return await hotel_dashboard_service.build_comprehensive_reports(
        db,
        hotel=ctx.hotel,
        target_date=target_date,
        month_str=month,
    )


@router.get(
    "/{hotel_id}/dashboard/reports/export",
    summary="Export comprehensive reports (attendance, weekly consumption, subscriptions, revenue, credits, cancellations) as CSV or Excel (owner-only)",
)
async def export_comprehensive_hotel_reports(
    target_date: Optional[date] = Query(default=None),
    month: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
    format: str = Query(default="csv", pattern="^(csv|excel)$"),
    ctx: HotelAccessContext = Depends(require_hotel_owner),
    db: AsyncSession = Depends(get_db),
) -> Response:
    content, media_type, filename = await hotel_dashboard_service.export_comprehensive_reports_bytes(
        db,
        hotel=ctx.hotel,
        target_date=target_date,
        month_str=month,
        export_format=format,
    )
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get(
    "/{hotel_id}/dashboard/reports/generated",
    response_model=List[GeneratedReportSummaryResponse],
    summary="List automated monthly report snapshots generated for this hotel (owner-only)",
)
async def list_generated_monthly_reports(
    ctx: HotelAccessContext = Depends(require_hotel_owner),
    db: AsyncSession = Depends(get_db),
) -> List[GeneratedReportSummaryResponse]:
    rows = await hotel_dashboard_service.list_generated_reports(db, hotel_id=ctx.hotel.id)
    return [
        GeneratedReportSummaryResponse(
            id=r.id,
            hotel_id=r.hotel_id,
            report_month=r.report_month,
            report_type=r.report_type,
            summary_payload=dict(r.summary_payload or {}),
            created_at=r.created_at,
        )
        for r in rows
    ]
