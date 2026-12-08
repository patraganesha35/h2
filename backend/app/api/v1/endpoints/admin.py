from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import require_platform_admin
from app.core.database import get_db
from app.core.security import utcnow
from app.core.tenancy import set_rls_bypass
from app.models.hotel import AuditLog, Hotel, HotelMembership, HotelStatus
from app.models.user import User
from app.schemas.auth import UserProfileResponse
from app.schemas.common import PaginatedResponse
from app.schemas.hotel import (
    AuditLogResponse,
    HotelCreateRequest,
    HotelMembershipAssignRequest,
    HotelMembershipResponse,
    HotelResponse,
    HotelStatusActionRequest,
)
from app.schemas.notification import BackgroundJobRunResponse
from app.schemas.platform_admin import (
    AdminAuditedCreditAdjustmentRequest,
    AdminHotelProfileResponse,
    AdminMonitoringResponse,
    AdminPlatformOverviewResponse,
    AdminUserStatusUpdateRequest,
    HotelPlatformSubAssignRequest,
    HotelPlatformSubUpdateRequest,
    HotelPlatformSubscriptionResponse,
    PlatformPlanCreateRequest,
    PlatformPlanResponse,
    PlatformPlanUpdateRequest,
)
from app.services import hotel_service, job_service, platform_admin_service
from app.services.auth_service import build_user_profile

router = APIRouter()


@router.get(
    "/overview",
    response_model=AdminPlatformOverviewResponse,
    summary="Platform administrator overview telemetry",
)
async def admin_overview(
    _admin: User = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> AdminPlatformOverviewResponse:
    await set_rls_bypass(db, True)
    return await platform_admin_service.get_admin_platform_overview(db)


@router.get(
    "/users",
    response_model=List[UserProfileResponse],
    summary="List all platform users (SUPER_ADMIN only)",
)
async def list_all_users(
    _admin: User = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> List[UserProfileResponse]:
    await set_rls_bypass(db, True)
    stmt = (
        select(User)
        .options(selectinload(User.memberships).selectinload(HotelMembership.hotel))
        .order_by(User.created_at.desc())
    )
    users = (await db.execute(stmt)).scalars().all()
    return [build_user_profile(u) for u in users]


@router.get(
    "/hotels",
    response_model=PaginatedResponse[HotelResponse],
    summary="List all hotels with optional status/city filters and pagination (SUPER_ADMIN only)",
)
async def list_all_hotels(
    status_filter: Optional[HotelStatus] = Query(default=None, alias="status"),
    city: Optional[str] = Query(default=None, max_length=120),
    q: Optional[str] = Query(default=None, max_length=120),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _admin: User = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[HotelResponse]:
    await set_rls_bypass(db, True)
    filters = []
    if status_filter is not None:
        filters.append(Hotel.status == status_filter)
    if city and city.strip():
        filters.append(func.lower(Hotel.city) == city.strip().lower())
    if q and q.strip():
        filters.append(Hotel.name.ilike(f"%{q.strip()}%"))

    total = (await db.execute(select(func.count(Hotel.id)).where(*filters))).scalar() or 0
    offset = (page - 1) * page_size
    hotels = (
        await db.execute(
            select(Hotel)
            .where(*filters)
            .order_by(Hotel.created_at.desc())
            .offset(offset)
            .limit(page_size)
        )
    ).scalars().all()
    return PaginatedResponse.create(
        items=[hotel_service.serialize_hotel(h) for h in hotels],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/hotels",
    response_model=HotelResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new partner hotel (SUPER_ADMIN only)",
)
async def create_hotel(
    payload: HotelCreateRequest,
    admin_user: User = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> HotelResponse:
    await set_rls_bypass(db, True)
    hotel = Hotel(
        name=payload.name.strip(),
        slug=payload.slug.strip().lower(),
        description=payload.description,
        city=payload.city,
        state=payload.state,
        pin_code=payload.pin_code,
        address_line=payload.address_line,
        phone_number=payload.phone_number,
        email=str(payload.email) if payload.email else None,
        status=payload.status,
        approved_at=utcnow() if payload.status == HotelStatus.APPROVED else None,
        approved_by_id=admin_user.id if payload.status == HotelStatus.APPROVED else None,
        is_active=True,
    )
    db.add(hotel)
    try:
        await db.flush()
        if hotel.status == HotelStatus.APPROVED:
            from app.services import attendance_service

            await attendance_service.ensure_permanent_qr_for_hotel(
                db, hotel=hotel, actor_user_id=admin_user.id
            )
        hotel_service.record_audit_log(
            db,
            hotel_id=hotel.id,
            actor_user_id=admin_user.id,
            action="admin.hotel_created",
            resource_type="hotel",
            resource_id=str(hotel.id),
            details={"status": hotel.status.value},
        )
        await db.commit()
        await db.refresh(hotel)
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A hotel with this slug already exists",
        )
    return hotel_service.serialize_hotel(hotel)


@router.post(
    "/hotels/{hotel_id}/approve",
    response_model=HotelResponse,
    summary="Approve a pending or suspended hotel (SUPER_ADMIN only)",
)
async def approve_hotel(
    hotel_id: UUID,
    admin_user: User = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> HotelResponse:
    hotel = await hotel_service.transition_hotel_status(
        db,
        hotel_id=hotel_id,
        admin_user=admin_user,
        target_status=HotelStatus.APPROVED,
    )
    return hotel_service.serialize_hotel(hotel)


@router.post(
    "/hotels/{hotel_id}/reject",
    response_model=HotelResponse,
    summary="Reject a pending hotel application (SUPER_ADMIN only)",
)
async def reject_hotel(
    hotel_id: UUID,
    payload: HotelStatusActionRequest,
    admin_user: User = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> HotelResponse:
    hotel = await hotel_service.transition_hotel_status(
        db,
        hotel_id=hotel_id,
        admin_user=admin_user,
        target_status=HotelStatus.REJECTED,
        reason=payload.reason,
    )
    return hotel_service.serialize_hotel(hotel)


@router.post(
    "/hotels/{hotel_id}/suspend",
    response_model=HotelResponse,
    summary="Suspend an active hotel (SUPER_ADMIN only)",
)
async def suspend_hotel(
    hotel_id: UUID,
    payload: HotelStatusActionRequest,
    admin_user: User = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> HotelResponse:
    hotel = await hotel_service.transition_hotel_status(
        db,
        hotel_id=hotel_id,
        admin_user=admin_user,
        target_status=HotelStatus.SUSPENDED,
        reason=payload.reason,
    )
    return hotel_service.serialize_hotel(hotel)


@router.post(
    "/hotels/{hotel_id}/members",
    response_model=HotelMembershipResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Assign or update a user's membership at any hotel (SUPER_ADMIN only)",
)
async def admin_assign_hotel_member(
    hotel_id: UUID,
    payload: HotelMembershipAssignRequest,
    admin_user: User = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> HotelMembershipResponse:
    await set_rls_bypass(db, True)
    hotel = (await db.execute(select(Hotel).where(Hotel.id == hotel_id))).scalar_one_or_none()
    if hotel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hotel not found")

    target_user = (
        await db.execute(select(User).where(User.id == payload.user_id))
    ).scalar_one_or_none()
    if target_user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target user not found")

    existing = (
        await db.execute(
            select(HotelMembership).where(
                HotelMembership.user_id == payload.user_id,
                HotelMembership.hotel_id == hotel_id,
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
            hotel_id=hotel_id,
            role=payload.role,
            is_active=payload.is_active,
        )
        db.add(membership)

    await db.flush()
    hotel_service.record_audit_log(
        db,
        hotel_id=hotel_id,
        actor_user_id=admin_user.id,
        action="admin.membership_assigned",
        resource_type="hotel_membership",
        resource_id=str(membership.id),
        details={"target_user_id": str(payload.user_id), "role": payload.role.value},
    )
    await db.commit()
    await db.refresh(membership)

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


@router.get(
    "/audit-logs",
    response_model=PaginatedResponse[AuditLogResponse],
    summary="View paginated platform audit logs (SUPER_ADMIN only)",
)
async def list_platform_audit_logs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    _admin: User = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[AuditLogResponse]:
    await set_rls_bypass(db, True)
    total = (await db.execute(select(func.count(AuditLog.id)))).scalar() or 0
    offset = (page - 1) * page_size
    rows = (
        await db.execute(
            select(AuditLog, User.email)
            .outerjoin(User, User.id == AuditLog.actor_user_id)
            .order_by(AuditLog.created_at.desc())
            .offset(offset)
            .limit(page_size)
        )
    ).all()
    items = [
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
    return PaginatedResponse.create(items=items, total=total, page=page, page_size=page_size)


@router.get(
    "/jobs/runs",
    response_model=List[BackgroundJobRunResponse],
    summary="List background automation job execution runs, retries, and errors (SUPER_ADMIN only)",
)
async def list_background_job_runs(
    job_name: Optional[str] = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
    _admin: User = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> List[BackgroundJobRunResponse]:
    return await job_service.list_job_runs(db, job_name=job_name, limit=limit)


@router.post(
    "/jobs/run/{job_name}",
    response_model=BackgroundJobRunResponse,
    summary="Trigger a named background job manually with retries and duplicate guard (SUPER_ADMIN only)",
)
async def trigger_background_job(
    job_name: str,
    allow_duplicate: bool = Query(default=False),
    month: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
    _admin: User = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> BackgroundJobRunResponse:
    return await job_service.trigger_named_job(
        db,
        job_name=job_name,
        allow_duplicate=allow_duplicate,
        target_month=month,
    )


@router.get(
    "/hotels/{hotel_id}/profile",
    response_model=AdminHotelProfileResponse,
    summary="Inspect complete partner hotel profile (SUPER_ADMIN only)",
)
async def get_admin_hotel_profile(
    hotel_id: UUID,
    _admin: User = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> AdminHotelProfileResponse:
    return await platform_admin_service.get_admin_hotel_profile(db, hotel_id=hotel_id)


@router.post(
    "/hotels/{hotel_id}/reactivate",
    response_model=HotelResponse,
    summary="Reactivate a suspended or rejected partner hotel (SUPER_ADMIN only)",
)
async def reactivate_hotel(
    hotel_id: UUID,
    payload: HotelStatusActionRequest,
    admin_user: User = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> HotelResponse:
    hotel = await platform_admin_service.reactivate_hotel(
        db,
        hotel_id=hotel_id,
        admin_user=admin_user,
        reason=payload.reason,
    )
    return hotel_service.serialize_hotel(hotel)


@router.post(
    "/users/{user_id}/status",
    response_model=UserProfileResponse,
    summary="Suspend or reactivate a platform user account (SUPER_ADMIN only)",
)
async def update_user_account_status(
    user_id: UUID,
    payload: AdminUserStatusUpdateRequest,
    admin_user: User = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> UserProfileResponse:
    user = await platform_admin_service.update_user_account_status(
        db,
        admin_user=admin_user,
        target_user_id=user_id,
        payload=payload,
    )
    return build_user_profile(user)


@router.get(
    "/platform-plans",
    response_model=List[PlatformPlanResponse],
    summary="List MealPass SaaS billing plans for partner hotels (SUPER_ADMIN only)",
)
async def list_platform_plans(
    _admin: User = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> List[PlatformPlanResponse]:
    return await platform_admin_service.list_platform_plans(db)


@router.post(
    "/platform-plans",
    response_model=PlatformPlanResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new MealPass SaaS billing plan for hotels (SUPER_ADMIN only)",
)
async def create_platform_plan(
    payload: PlatformPlanCreateRequest,
    admin_user: User = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> PlatformPlanResponse:
    return await platform_admin_service.create_platform_plan(
        db, admin_user=admin_user, payload=payload
    )


@router.patch(
    "/platform-plans/{plan_id}",
    response_model=PlatformPlanResponse,
    summary="Configure an existing MealPass SaaS billing plan (SUPER_ADMIN only)",
)
async def update_platform_plan(
    plan_id: UUID,
    payload: PlatformPlanUpdateRequest,
    admin_user: User = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> PlatformPlanResponse:
    return await platform_admin_service.update_platform_plan(
        db, admin_user=admin_user, plan_id=plan_id, payload=payload
    )


@router.get(
    "/hotel-subscriptions",
    response_model=List[HotelPlatformSubscriptionResponse],
    summary="List hotel SaaS platform subscriptions separate from student food plans (SUPER_ADMIN only)",
)
async def list_hotel_platform_subscriptions(
    hotel_id: Optional[UUID] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    _admin: User = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> List[HotelPlatformSubscriptionResponse]:
    return await platform_admin_service.list_hotel_platform_subscriptions(
        db, hotel_id=hotel_id, status_filter=status_filter
    )


@router.post(
    "/hotels/{hotel_id}/platform-subscription",
    response_model=HotelPlatformSubscriptionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Assign or update a hotel's MealPass SaaS platform subscription (SUPER_ADMIN only)",
)
async def assign_hotel_platform_subscription(
    hotel_id: UUID,
    payload: HotelPlatformSubAssignRequest,
    admin_user: User = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> HotelPlatformSubscriptionResponse:
    return await platform_admin_service.assign_hotel_platform_subscription(
        db, admin_user=admin_user, hotel_id=hotel_id, payload=payload
    )


@router.patch(
    "/hotel-subscriptions/{sub_id}",
    response_model=HotelPlatformSubscriptionResponse,
    summary="Update hotel SaaS platform subscription status or notes (SUPER_ADMIN only)",
)
async def update_hotel_platform_subscription(
    sub_id: UUID,
    payload: HotelPlatformSubUpdateRequest,
    admin_user: User = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> HotelPlatformSubscriptionResponse:
    return await platform_admin_service.update_hotel_platform_subscription(
        db, admin_user=admin_user, sub_id=sub_id, payload=payload
    )


@router.post(
    "/hotels/{hotel_id}/audited-credit-adjustment",
    summary="Execute an audited student meal credit adjustment without mutating historical ledger rows (SUPER_ADMIN only)",
)
async def audited_credit_adjustment(
    hotel_id: UUID,
    payload: AdminAuditedCreditAdjustmentRequest,
    admin_user: User = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await platform_admin_service.audited_admin_credit_adjustment(
        db, admin_user=admin_user, hotel_id=hotel_id, payload=payload
    )


@router.get(
    "/monitoring",
    response_model=AdminMonitoringResponse,
    summary="Platform audit, security, failed payment, suspension, and system health telemetry (SUPER_ADMIN only)",
)
async def get_monitoring_snapshot(
    _admin: User = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> AdminMonitoringResponse:
    return await platform_admin_service.get_admin_monitoring_snapshot(db)
