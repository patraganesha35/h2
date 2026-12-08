import re
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.security import normalize_email, utcnow
from app.core.tenancy import ensure_tenant_match, set_rls_bypass
from app.models.hotel import (
    AuditLog,
    Hotel,
    HotelInvitation,
    HotelMembership,
    HotelRole,
    HotelStatus,
    InvitationStatus,
    default_hotel_settings,
)
from app.models.tenant import FoodItem, MealPlan
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.hotel import (
    AuditLogResponse,
    HotelInvitationResponse,
    HotelMembershipResponse,
    HotelOnboardRequest,
    HotelProfileUpdateRequest,
    HotelResponse,
    HotelSettingsSchema,
    MealPlanResponse,
    OperatingHoursUpdateRequest,
    PublicFoodOptionSummary,
    PublicHotelDetailResponse,
    PublicHotelSummary,
    StaffInviteRequest,
    StaffUpdateRequest,
)

_SLUG_CLEAN_RE = re.compile(r"[^a-z0-9]+")


def serialize_hotel(hotel: Hotel) -> HotelResponse:
    return HotelResponse(
        id=hotel.id,
        name=hotel.name,
        slug=hotel.slug,
        description=hotel.description,
        owner_user_id=hotel.owner_user_id,
        owner_name=hotel.owner_name,
        owner_email=hotel.owner_email,
        owner_phone=hotel.owner_phone,
        phone_number=hotel.phone_number,
        email=hotel.email,
        address_line=hotel.address_line,
        city=hotel.city,
        state=hotel.state,
        pin_code=hotel.pin_code,
        logo_url=hotel.logo_url,
        images=list(hotel.images or []),
        operating_hours=dict(hotel.operating_hours or {}),
        status=hotel.status,
        rejection_reason=hotel.rejection_reason,
        approved_at=hotel.approved_at,
        is_active=hotel.is_active,
        is_publicly_bookable=hotel.is_publicly_bookable,
        created_at=hotel.created_at,
    )


def record_audit_log(
    db: AsyncSession,
    *,
    hotel_id: Optional[UUID],
    actor_user_id: Optional[UUID],
    action: str,
    resource_type: str,
    resource_id: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None,
) -> AuditLog:
    entry = AuditLog(
        hotel_id=hotel_id,
        actor_user_id=actor_user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        details=details or {},
    )
    db.add(entry)
    return entry


async def _generate_unique_slug(db: AsyncSession, name: str, requested_slug: Optional[str]) -> str:
    base = requested_slug or _SLUG_CLEAN_RE.sub("-", name.strip().lower()).strip("-") or "hotel"
    base = base[:100]
    candidate = base
    suffix = 1
    while True:
        existing = (
            await db.execute(select(Hotel.id).where(Hotel.slug == candidate))
        ).scalar_one_or_none()
        if existing is None:
            return candidate
        suffix += 1
        candidate = f"{base}-{suffix}"


async def onboard_hotel(
    db: AsyncSession,
    owner_user: User,
    payload: HotelOnboardRequest,
) -> Hotel:
    slug = await _generate_unique_slug(db, payload.name, payload.slug)

    await set_rls_bypass(db, True)
    hotel = Hotel(
        name=payload.name.strip(),
        slug=slug,
        description=payload.description.strip(),
        owner_user_id=owner_user.id,
        owner_name=payload.owner_name.strip(),
        owner_email=payload.owner_email,
        owner_phone=payload.owner_phone,
        phone_number=payload.phone_number,
        email=payload.email,
        address_line=payload.address_line.strip(),
        city=payload.city.strip(),
        state=payload.state.strip(),
        pin_code=payload.pin_code,
        logo_url=payload.logo_url,
        images=payload.images,
        operating_hours=payload.operating_hours,
        settings=default_hotel_settings(),
        status=HotelStatus.PENDING,
        is_active=True,
    )
    db.add(hotel)
    await db.flush()

    membership = HotelMembership(
        user_id=owner_user.id,
        hotel_id=hotel.id,
        role=HotelRole.HOTEL_OWNER,
        is_active=True,
    )
    db.add(membership)
    record_audit_log(
        db,
        hotel_id=hotel.id,
        actor_user_id=owner_user.id,
        action="hotel.onboarded",
        resource_type="hotel",
        resource_id=str(hotel.id),
        details={"status": HotelStatus.PENDING.value, "city": hotel.city},
    )
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A hotel with this slug already exists",
        )
    await db.refresh(hotel)
    return hotel


async def transition_hotel_status(
    db: AsyncSession,
    hotel_id: UUID,
    admin_user: User,
    target_status: HotelStatus,
    reason: Optional[str] = None,
) -> Hotel:
    await set_rls_bypass(db, True)
    hotel = (await db.execute(select(Hotel).where(Hotel.id == hotel_id))).scalar_one_or_none()
    if hotel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hotel not found")

    if target_status in (HotelStatus.REJECTED, HotelStatus.SUSPENDED) and not (reason and reason.strip()):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"A reason is required when marking a hotel {target_status.value}",
        )

    previous_status = hotel.status
    hotel.status = target_status
    if target_status == HotelStatus.APPROVED:
        hotel.is_active = True
        hotel.approved_at = utcnow()
        hotel.approved_by_id = admin_user.id
        hotel.rejection_reason = None
        from app.services import attendance_service

        await attendance_service.ensure_permanent_qr_for_hotel(
            db, hotel=hotel, actor_user_id=admin_user.id
        )
    elif target_status in (HotelStatus.REJECTED, HotelStatus.SUSPENDED):
        hotel.rejection_reason = reason.strip() if reason else None

    record_audit_log(
        db,
        hotel_id=hotel.id,
        actor_user_id=admin_user.id,
        action=f"hotel.status_{target_status.value.lower()}",
        resource_type="hotel",
        resource_id=str(hotel.id),
        details={
            "previous_status": previous_status.value,
            "new_status": target_status.value,
            "reason": hotel.rejection_reason,
        },
    )
    await db.commit()
    await db.refresh(hotel)
    return hotel


async def update_hotel_profile(
    db: AsyncSession,
    hotel: Hotel,
    actor: User,
    payload: HotelProfileUpdateRequest,
) -> Hotel:
    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(hotel, field, value.strip() if isinstance(value, str) else value)

    record_audit_log(
        db,
        hotel_id=hotel.id,
        actor_user_id=actor.id,
        action="hotel.profile_updated",
        resource_type="hotel",
        resource_id=str(hotel.id),
        details={"updated_fields": sorted(updates.keys())},
    )
    await db.commit()
    await db.refresh(hotel)
    return hotel


async def update_operating_hours(
    db: AsyncSession,
    hotel: Hotel,
    actor: User,
    payload: OperatingHoursUpdateRequest,
) -> Hotel:
    hotel.operating_hours = payload.operating_hours
    record_audit_log(
        db,
        hotel_id=hotel.id,
        actor_user_id=actor.id,
        action="hotel.operating_hours_updated",
        resource_type="hotel",
        resource_id=str(hotel.id),
        details={"days": sorted(payload.operating_hours.keys())},
    )
    await db.commit()
    await db.refresh(hotel)
    return hotel


async def update_hotel_settings(
    db: AsyncSession,
    hotel: Hotel,
    actor: User,
    payload: HotelSettingsSchema,
) -> HotelSettingsSchema:
    hotel.settings = payload.model_dump(mode="json")
    record_audit_log(
        db,
        hotel_id=hotel.id,
        actor_user_id=actor.id,
        action="hotel.settings_updated",
        resource_type="hotel",
        resource_id=str(hotel.id),
        details={
            "auto_accept_subscribers": payload.auto_accept_subscribers,
            "timezone": payload.timezone,
        },
    )
    await db.commit()
    await db.refresh(hotel)
    return HotelSettingsSchema(**(hotel.settings or {}))


async def invite_staff(
    db: AsyncSession,
    hotel: Hotel,
    actor: User,
    payload: StaffInviteRequest,
) -> Tuple[HotelInvitationResponse, Optional[HotelMembershipResponse]]:
    email = normalize_email(payload.email)
    role = HotelRole(payload.role)
    target_user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()

    if target_user is not None:
        existing_membership = (
            await db.execute(
                select(HotelMembership).where(
                    HotelMembership.hotel_id == hotel.id,
                    HotelMembership.user_id == target_user.id,
                )
            )
        ).scalar_one_or_none()

        if existing_membership is not None:
            if existing_membership.role == HotelRole.HOTEL_OWNER:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Cannot reassign an existing hotel owner via staff invite",
                )
            existing_membership.role = role
            existing_membership.is_active = True
            membership = existing_membership
        else:
            membership = HotelMembership(
                hotel_id=hotel.id,
                user_id=target_user.id,
                role=role,
                is_active=True,
            )
            db.add(membership)
        await db.flush()

        invitation = HotelInvitation(
            hotel_id=hotel.id,
            invited_by_id=actor.id,
            email=email,
            role=role,
            status=InvitationStatus.ACCEPTED,
            accepted_by_id=target_user.id,
        )
        db.add(invitation)
        await db.flush()

        record_audit_log(
            db,
            hotel_id=hotel.id,
            actor_user_id=actor.id,
            action="staff.invited_and_assigned",
            resource_type="hotel_membership",
            resource_id=str(membership.id),
            details={"email": email, "role": role.value},
        )
        await db.commit()
        await db.refresh(invitation)
        await db.refresh(membership)

        return (
            HotelInvitationResponse(
                id=invitation.id,
                hotel_id=invitation.hotel_id,
                email=invitation.email,
                role=invitation.role,
                status=invitation.status,
                created_at=invitation.created_at,
            ),
            HotelMembershipResponse(
                id=membership.id,
                user_id=membership.user_id,
                user_email=target_user.email,
                user_full_name=target_user.full_name,
                hotel_id=membership.hotel_id,
                role=membership.role,
                is_active=membership.is_active,
                created_at=membership.created_at,
            ),
        )

    invitation = HotelInvitation(
        hotel_id=hotel.id,
        invited_by_id=actor.id,
        email=email,
        role=role,
        status=InvitationStatus.PENDING,
    )
    db.add(invitation)
    await db.flush()
    record_audit_log(
        db,
        hotel_id=hotel.id,
        actor_user_id=actor.id,
        action="staff.invitation_sent",
        resource_type="hotel_invitation",
        resource_id=str(invitation.id),
        details={"email": email, "role": role.value},
    )
    await db.commit()
    await db.refresh(invitation)

    return (
        HotelInvitationResponse(
            id=invitation.id,
            hotel_id=invitation.hotel_id,
            email=invitation.email,
            role=invitation.role,
            status=invitation.status,
            created_at=invitation.created_at,
        ),
        None,
    )


async def update_staff_membership(
    db: AsyncSession,
    hotel: Hotel,
    actor: User,
    membership_id: UUID,
    payload: StaffUpdateRequest,
) -> HotelMembershipResponse:
    membership = (
        await db.execute(
            select(HotelMembership)
            .options(selectinload(HotelMembership.user))
            .where(
                HotelMembership.id == membership_id,
                HotelMembership.hotel_id == hotel.id,
            )
        )
    ).scalar_one_or_none()
    if membership is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Staff membership not found")

    ensure_tenant_match(membership.hotel_id, hotel.id)

    if membership.role == HotelRole.HOTEL_OWNER or membership.user_id == actor.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot modify hotel owner membership via staff management",
        )
    if membership.role == HotelRole.STUDENT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Membership is a student membership, not staff",
        )

    changes: Dict[str, Any] = {}
    if payload.role is not None:
        membership.role = HotelRole(payload.role)
        changes["role"] = membership.role.value
    if payload.is_active is not None:
        membership.is_active = payload.is_active
        changes["is_active"] = payload.is_active

    record_audit_log(
        db,
        hotel_id=hotel.id,
        actor_user_id=actor.id,
        action="staff.membership_updated",
        resource_type="hotel_membership",
        resource_id=str(membership.id),
        details={"target_user_id": str(membership.user_id), **changes},
    )
    await db.commit()
    await db.refresh(membership)

    return HotelMembershipResponse(
        id=membership.id,
        user_id=membership.user_id,
        user_email=membership.user.email,
        user_full_name=membership.user.full_name,
        hotel_id=membership.hotel_id,
        role=membership.role,
        is_active=membership.is_active,
        created_at=membership.created_at,
    )


async def list_hotel_audit_logs(
    db: AsyncSession,
    hotel_id: UUID,
    page: int,
    page_size: int,
) -> PaginatedResponse[AuditLogResponse]:
    total = (
        await db.execute(select(func.count(AuditLog.id)).where(AuditLog.hotel_id == hotel_id))
    ).scalar() or 0
    offset = (page - 1) * page_size
    rows = (
        await db.execute(
            select(AuditLog, User.email)
            .outerjoin(User, User.id == AuditLog.actor_user_id)
            .where(AuditLog.hotel_id == hotel_id)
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


async def discover_approved_hotels(
    db: AsyncSession,
    *,
    q: Optional[str],
    city: Optional[str],
    page: int,
    page_size: int,
) -> PaginatedResponse[PublicHotelSummary]:
    await set_rls_bypass(db, True)
    filters = [
        Hotel.is_active.is_(True),
        Hotel.status == HotelStatus.APPROVED,
    ]
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        filters.append(Hotel.name.ilike(pattern))
    if city and city.strip():
        filters.append(func.lower(Hotel.city) == city.strip().lower())

    total = (await db.execute(select(func.count(Hotel.id)).where(*filters))).scalar() or 0
    offset = (page - 1) * page_size
    hotels = (
        await db.execute(
            select(Hotel)
            .where(*filters)
            .order_by(Hotel.name.asc())
            .offset(offset)
            .limit(page_size)
        )
    ).scalars().all()

    hotel_ids = [h.id for h in hotels]
    plan_counts: Dict[UUID, int] = {}
    min_prices: Dict[UUID, int] = {}
    if hotel_ids:
        counts_rows = (
            await db.execute(
                select(MealPlan.hotel_id, func.count(MealPlan.id), func.min(MealPlan.price_paise))
                .where(
                    MealPlan.hotel_id.in_(hotel_ids),
                    MealPlan.is_published.is_(True),
                    MealPlan.is_active.is_(True),
                )
                .group_by(MealPlan.hotel_id)
            )
        ).all()
        plan_counts = {hid: cnt for hid, cnt, _ in counts_rows}
        min_prices = {hid: mp for hid, _, mp in counts_rows if mp is not None}

    items = [
        PublicHotelSummary(
            id=h.id,
            name=h.name,
            slug=h.slug,
            description=h.description,
            city=h.city,
            state=h.state,
            pin_code=h.pin_code,
            address_line=h.address_line,
            phone_number=h.phone_number,
            logo_url=h.logo_url,
            images=list(h.images or []),
            operating_hours=dict(h.operating_hours or {}),
            published_meal_plans_count=plan_counts.get(h.id, 0),
            min_plan_price_paise=min_prices.get(h.id),
        )
        for h in hotels
    ]
    return PaginatedResponse.create(items=items, total=total, page=page, page_size=page_size)


async def get_public_hotel_detail(db: AsyncSession, hotel_id: UUID) -> PublicHotelDetailResponse:
    await set_rls_bypass(db, True)
    hotel = (
        await db.execute(
            select(Hotel).where(
                Hotel.id == hotel_id,
                Hotel.is_active.is_(True),
                Hotel.status == HotelStatus.APPROVED,
            )
        )
    ).scalar_one_or_none()
    if hotel is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Approved hotel not found",
        )

    plans = (
        await db.execute(
            select(MealPlan)
            .where(
                MealPlan.hotel_id == hotel.id,
                MealPlan.is_published.is_(True),
                MealPlan.is_active.is_(True),
            )
            .order_by(MealPlan.price_paise.asc())
        )
    ).scalars().all()

    food_items = (
        await db.execute(
            select(FoodItem)
            .where(
                FoodItem.hotel_id == hotel.id,
                FoodItem.is_archived.is_(False),
            )
            .order_by(FoodItem.is_available.desc(), FoodItem.name.asc())
        )
    ).scalars().all()

    return PublicHotelDetailResponse(
        id=hotel.id,
        name=hotel.name,
        slug=hotel.slug,
        description=hotel.description,
        city=hotel.city,
        state=hotel.state,
        pin_code=hotel.pin_code,
        address_line=hotel.address_line,
        phone_number=hotel.phone_number,
        email=hotel.email,
        logo_url=hotel.logo_url,
        images=list(hotel.images or []),
        operating_hours=dict(hotel.operating_hours or {}),
        published_meal_plans_count=len(plans),
        min_plan_price_paise=plans[0].price_paise if plans else None,
        meal_plans=[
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
            for p in plans
        ],
        food_options=[
            PublicFoodOptionSummary(
                id=fi.id,
                name=fi.name,
                description=fi.description,
                price_paise=fi.price_paise,
                is_vegetarian=fi.is_vegetarian,
                image_url=fi.image_url,
                is_available=fi.is_available,
            )
            for fi in food_items
        ],
    )
