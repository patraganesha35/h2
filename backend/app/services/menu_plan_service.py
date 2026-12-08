from datetime import date, timedelta
from pathlib import Path
from typing import Dict, List, Optional
from uuid import UUID, uuid4

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.security import utcnow
from app.core.tenancy import ensure_tenant_match, set_rls_bypass
from app.models.hotel import Hotel, HotelMembership, HotelRole, HotelStatus
from app.models.tenant import (
    DEFAULT_MEAL_TYPES,
    DailyMenu,
    FoodItem,
    MealPlan,
    MealSelection,
    MealSelectionPolicy,
    MealSelectionStatus,
    MealTypeConfig,
    MenuItem,
)
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.menu_plan import (
    DailyMenuDetailResponse,
    DailyMenuUpsertRequest,
    FoodItemCreateRequest,
    FoodItemResponse,
    FoodItemUpdateRequest,
    ImageUploadResponse,
    MealPlanCreateV4Request,
    MealPlanV4Response,
    MealSelectionCreateRequest,
    MealSelectionResponse,
    MealTypeCreateRequest,
    MealTypeResponse,
    MealTypeUpdateRequest,
    MenuItemResponse,
    WeeklyMenuCreateRequest,
)
from app.services.hotel_service import record_audit_log

_ALLOWED_IMAGE_TYPES = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/webp": ".webp",
}


def serialize_food_item(item: FoodItem) -> FoodItemResponse:
    return FoodItemResponse(
        id=item.id,
        hotel_id=item.hotel_id,
        name=item.name,
        description=item.description,
        image_url=item.image_url,
        price_paise=item.price_paise,
        is_vegetarian=item.is_vegetarian,
        is_available=item.is_available,
        availability_notes=item.availability_notes,
        available_meal_types=list(item.available_meal_types or []),
        is_archived=item.is_archived,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def serialize_meal_type(mt: MealTypeConfig) -> MealTypeResponse:
    return MealTypeResponse(
        id=mt.id,
        hotel_id=mt.hotel_id,
        code=mt.code,
        name=mt.name,
        is_default=mt.is_default,
        default_start_time=mt.default_start_time,
        default_end_time=mt.default_end_time,
        display_order=mt.display_order,
        is_active=mt.is_active,
    )


def serialize_menu(menu: DailyMenu) -> DailyMenuDetailResponse:
    today = date.today()
    items = [
        MenuItemResponse(
            id=mi.id,
            hotel_id=mi.hotel_id,
            menu_id=mi.menu_id,
            food_item_id=mi.food_item_id,
            item_name=mi.item_name,
            item_description=mi.item_description,
            price_paise=mi.price_paise,
            is_vegetarian=mi.is_vegetarian,
            image_url=mi.image_url,
            is_available=mi.is_available,
            max_portions=mi.max_portions,
            portions_remaining=mi.portions_remaining,
            customization_options=list(mi.customization_options or []),
            sort_order=mi.sort_order,
        )
        for mi in (menu.menu_items or [])
    ]
    return DailyMenuDetailResponse(
        id=menu.id,
        hotel_id=menu.hotel_id,
        meal_type_id=menu.meal_type_id,
        menu_date=menu.menu_date,
        meal_type=menu.meal_type,
        title=menu.title,
        items_summary=menu.items_summary,
        notes=menu.notes,
        is_published=menu.is_published,
        published_at=menu.published_at,
        selection_deadline=menu.selection_deadline,
        customization_config=dict(menu.customization_config or {}),
        is_active=menu.is_active,
        is_locked=(menu.menu_date < today),
        items=items,
        created_at=menu.created_at,
    )


def serialize_meal_plan(plan: MealPlan) -> MealPlanV4Response:
    return MealPlanV4Response(
        id=plan.id,
        hotel_id=plan.hotel_id,
        name=plan.name,
        description=plan.description,
        price_paise=plan.price_paise,
        plan_type=plan.plan_type,
        billing_model=plan.billing_model,
        included_meal_types=list(plan.included_meal_types or []),
        included_credits=plan.included_credits,
        eligible_days=list(plan.eligible_days or []),
        duration_days=plan.duration_days,
        meals_per_day=plan.meals_per_day,
        credit_expiry_policy=plan.credit_expiry_policy,
        credit_grace_days=plan.credit_grace_days,
        rollover_policy=plan.rollover_policy,
        max_rollover_credits=plan.max_rollover_credits,
        cancellation_deadline_hours=plan.cancellation_deadline_hours,
        meal_selection_policy=plan.meal_selection_policy,
        is_published=plan.is_published,
        is_active=plan.is_active,
        created_at=plan.created_at,
    )


def _verify_image_magic_bytes(data: bytes, content_type: str) -> None:
    """Validate binary image signatures to block spoofed Content-Type payloads (e.g. HTML/SVG/scripts)."""
    if content_type == "image/png" and data.startswith(b"\x89PNG\r\n\x1a\n"):
        return
    if content_type in {"image/jpeg", "image/jpg"} and data.startswith(b"\xff\xd8\xff"):
        return
    if content_type == "image/webp" and len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="File bytes do not match a valid PNG, JPEG, or WebP image signature",
    )


async def save_food_image(hotel_id: UUID, file: UploadFile) -> ImageUploadResponse:
    content_type = (file.content_type or "").lower()
    if content_type not in _ALLOWED_IMAGE_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PNG, JPEG, or WebP images are supported",
        )
    data = await file.read()
    if not data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded image is empty")
    if len(data) > settings.MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="Image exceeds maximum 5 MB size limit",
        )
    _verify_image_magic_bytes(data, content_type)

    ext = _ALLOWED_IMAGE_TYPES[content_type]
    filename = f"{uuid4().hex}{ext}"
    target_dir = Path(settings.UPLOAD_DIR) / "hotels" / str(hotel_id)
    target_dir.mkdir(parents=True, exist_ok=True)
    target_path = target_dir / filename
    target_path.write_bytes(data)

    return ImageUploadResponse(
        image_url=f"/uploads/hotels/{hotel_id}/{filename}",
        filename=filename,
        content_type=content_type,
        size_bytes=len(data),
    )


async def ensure_default_meal_types(db: AsyncSession, hotel_id: UUID) -> List[MealTypeConfig]:
    existing = (
        await db.execute(
            select(MealTypeConfig)
            .where(MealTypeConfig.hotel_id == hotel_id)
            .order_by(MealTypeConfig.display_order.asc(), MealTypeConfig.name.asc())
        )
    ).scalars().all()
    existing_codes = {mt.code for mt in existing}
    added = False
    for code, name, start_t, end_t, order in DEFAULT_MEAL_TYPES:
        if code not in existing_codes:
            db.add(
                MealTypeConfig(
                    hotel_id=hotel_id,
                    code=code,
                    name=name,
                    is_default=True,
                    default_start_time=start_t,
                    default_end_time=end_t,
                    display_order=order,
                    is_active=True,
                )
            )
            added = True
    if added:
        await db.commit()
        existing = (
            await db.execute(
                select(MealTypeConfig)
                .where(MealTypeConfig.hotel_id == hotel_id)
                .order_by(MealTypeConfig.display_order.asc(), MealTypeConfig.name.asc())
            )
        ).scalars().all()
    return list(existing)


async def create_custom_meal_type(
    db: AsyncSession,
    hotel: Hotel,
    actor: User,
    payload: MealTypeCreateRequest,
) -> MealTypeConfig:
    await ensure_default_meal_types(db, hotel.id)
    mt = MealTypeConfig(
        hotel_id=hotel.id,
        code=payload.code,
        name=payload.name.strip(),
        is_default=False,
        default_start_time=payload.default_start_time,
        default_end_time=payload.default_end_time,
        display_order=payload.display_order,
        is_active=True,
    )
    db.add(mt)
    try:
        await db.flush()
        record_audit_log(
            db,
            hotel_id=hotel.id,
            actor_user_id=actor.id,
            action="meal_type.created",
            resource_type="meal_type",
            resource_id=str(mt.id),
            details={"code": mt.code, "name": mt.name},
        )
        await db.commit()
        await db.refresh(mt)
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Meal type '{payload.code}' already exists for this hotel",
        )
    return mt


async def update_meal_type(
    db: AsyncSession,
    hotel: Hotel,
    actor: User,
    meal_type_id: UUID,
    payload: MealTypeUpdateRequest,
) -> MealTypeConfig:
    mt = (
        await db.execute(
            select(MealTypeConfig).where(
                MealTypeConfig.id == meal_type_id,
                MealTypeConfig.hotel_id == hotel.id,
            )
        )
    ).scalar_one_or_none()
    if mt is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Meal type not found")
    ensure_tenant_match(mt.hotel_id, hotel.id)

    updates = payload.model_dump(exclude_unset=True)
    for k, v in updates.items():
        setattr(mt, k, v.strip() if isinstance(v, str) else v)
    record_audit_log(
        db,
        hotel_id=hotel.id,
        actor_user_id=actor.id,
        action="meal_type.updated",
        resource_type="meal_type",
        resource_id=str(mt.id),
        details={"updated_fields": sorted(updates.keys())},
    )
    await db.commit()
    await db.refresh(mt)
    return mt


async def create_food_item(
    db: AsyncSession,
    hotel: Hotel,
    actor: User,
    payload: FoodItemCreateRequest,
) -> FoodItem:
    item = FoodItem(
        hotel_id=hotel.id,
        name=payload.name.strip(),
        description=payload.description.strip() if payload.description else None,
        image_url=payload.image_url.strip() if payload.image_url else None,
        price_paise=payload.price_paise,
        is_vegetarian=payload.is_vegetarian,
        is_available=payload.is_available,
        availability_notes=payload.availability_notes.strip() if payload.availability_notes else None,
        available_meal_types=payload.available_meal_types,
        is_archived=False,
    )
    db.add(item)
    await db.flush()
    record_audit_log(
        db,
        hotel_id=hotel.id,
        actor_user_id=actor.id,
        action="food_item.created",
        resource_type="food_item",
        resource_id=str(item.id),
        details={"name": item.name, "is_vegetarian": item.is_vegetarian},
    )
    await db.commit()
    await db.refresh(item)
    return item


async def list_food_items(
    db: AsyncSession,
    hotel_id: UUID,
    *,
    include_archived: bool = False,
    is_vegetarian: Optional[bool] = None,
    q: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedResponse[FoodItemResponse]:
    filters = [FoodItem.hotel_id == hotel_id]
    if not include_archived:
        filters.append(FoodItem.is_archived.is_(False))
    if is_vegetarian is not None:
        filters.append(FoodItem.is_vegetarian.is_(is_vegetarian))
    if q and q.strip():
        filters.append(FoodItem.name.ilike(f"%{q.strip()}%"))

    total = (await db.execute(select(func.count(FoodItem.id)).where(*filters))).scalar() or 0
    rows = (
        await db.execute(
            select(FoodItem)
            .where(*filters)
            .order_by(FoodItem.is_archived.asc(), FoodItem.name.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()
    return PaginatedResponse.create(
        items=[serialize_food_item(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


async def update_food_item(
    db: AsyncSession,
    hotel: Hotel,
    actor: User,
    item_id: UUID,
    payload: FoodItemUpdateRequest,
) -> FoodItem:
    item = (
        await db.execute(
            select(FoodItem).where(FoodItem.id == item_id, FoodItem.hotel_id == hotel.id)
        )
    ).scalar_one_or_none()
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Food item not found")
    ensure_tenant_match(item.hotel_id, hotel.id)

    updates = payload.model_dump(exclude_unset=True)
    for k, v in updates.items():
        setattr(item, k, v.strip() if isinstance(v, str) else v)
    record_audit_log(
        db,
        hotel_id=hotel.id,
        actor_user_id=actor.id,
        action="food_item.updated",
        resource_type="food_item",
        resource_id=str(item.id),
        details={"updated_fields": sorted(updates.keys())},
    )
    await db.commit()
    await db.refresh(item)
    return item


async def set_food_item_archived(
    db: AsyncSession,
    hotel: Hotel,
    actor: User,
    item_id: UUID,
    archived: bool,
) -> FoodItem:
    item = (
        await db.execute(
            select(FoodItem).where(FoodItem.id == item_id, FoodItem.hotel_id == hotel.id)
        )
    ).scalar_one_or_none()
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Food item not found")
    ensure_tenant_match(item.hotel_id, hotel.id)

    item.is_archived = archived
    if archived:
        item.is_available = False
    record_audit_log(
        db,
        hotel_id=hotel.id,
        actor_user_id=actor.id,
        action="food_item.archived" if archived else "food_item.restored",
        resource_type="food_item",
        resource_id=str(item.id),
        details={"name": item.name},
    )
    await db.commit()
    await db.refresh(item)
    return item


async def _upsert_single_menu(
    db: AsyncSession,
    hotel: Hotel,
    actor: User,
    payload: DailyMenuUpsertRequest,
    meal_types_by_code: Dict[str, MealTypeConfig],
) -> DailyMenu:
    today = date.today()
    if payload.menu_date < today:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Past menus are locked and cannot be created or edited",
        )

    mt_config = meal_types_by_code.get(payload.meal_type)
    if mt_config is None or not mt_config.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Meal type '{payload.meal_type}' is not active for this hotel",
        )

    requested_food_ids = [item.food_item_id for item in payload.items]
    food_rows = (
        await db.execute(
            select(FoodItem).where(
                FoodItem.hotel_id == hotel.id,
                FoodItem.id.in_(requested_food_ids),
            )
        )
    ).scalars().all()
    foods_by_id = {f.id: f for f in food_rows}

    for food_id in requested_food_ids:
        food = foods_by_id.get(food_id)
        if food is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Food item {food_id} not found in this hotel",
            )
        if food.is_archived:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Archived food item '{food.name}' cannot be added to a menu",
            )

    existing_menu = (
        await db.execute(
            select(DailyMenu)
            .options(selectinload(DailyMenu.menu_items))
            .where(
                DailyMenu.hotel_id == hotel.id,
                DailyMenu.menu_date == payload.menu_date,
                DailyMenu.meal_type == payload.meal_type,
            )
        )
    ).scalar_one_or_none()

    summary_names = [foods_by_id[item.food_item_id].name for item in payload.items]
    items_summary = ", ".join(summary_names)
    now = utcnow()

    if existing_menu is None:
        menu = DailyMenu(
            hotel_id=hotel.id,
            meal_type_id=mt_config.id,
            menu_date=payload.menu_date,
            meal_type=payload.meal_type,
            title=payload.title,
            items_summary=items_summary,
            notes=payload.notes,
            is_published=payload.is_published,
            published_at=now if payload.is_published else None,
            selection_deadline=payload.selection_deadline,
            customization_config=payload.customization_config,
            is_active=True,
        )
        db.add(menu)
        await db.flush()
    else:
        menu = existing_menu
        menu.meal_type_id = mt_config.id
        menu.title = payload.title
        menu.items_summary = items_summary
        menu.notes = payload.notes
        menu.is_published = payload.is_published
        if payload.is_published and menu.published_at is None:
            menu.published_at = now
        menu.selection_deadline = payload.selection_deadline
        menu.customization_config = payload.customization_config
        await db.execute(delete(MenuItem).where(MenuItem.menu_id == menu.id))
        await db.flush()

    for idx, item_in in enumerate(payload.items):
        food = foods_by_id[item_in.food_item_id]
        db.add(
            MenuItem(
                hotel_id=hotel.id,
                menu_id=menu.id,
                food_item_id=food.id,
                item_name=food.name,
                item_description=food.description,
                price_paise=food.price_paise,
                is_vegetarian=food.is_vegetarian,
                image_url=food.image_url,
                is_available=item_in.is_available and food.is_available,
                max_portions=item_in.max_portions,
                portions_remaining=item_in.max_portions,
                customization_options=[opt.model_dump() for opt in item_in.customization_options],
                sort_order=item_in.sort_order if item_in.sort_order else idx,
            )
        )

    record_audit_log(
        db,
        hotel_id=hotel.id,
        actor_user_id=actor.id,
        action="menu.upserted",
        resource_type="menu",
        resource_id=str(menu.id),
        details={
            "menu_date": str(menu.menu_date),
            "meal_type": menu.meal_type,
            "item_count": len(payload.items),
            "is_published": menu.is_published,
        },
    )
    return menu


async def upsert_daily_menu(
    db: AsyncSession,
    hotel: Hotel,
    actor: User,
    payload: DailyMenuUpsertRequest,
) -> DailyMenuDetailResponse:
    meal_types = await ensure_default_meal_types(db, hotel.id)
    mt_map = {mt.code: mt for mt in meal_types}
    menu = await _upsert_single_menu(db, hotel, actor, payload, mt_map)
    await db.commit()

    loaded = (
        await db.execute(
            select(DailyMenu)
            .options(selectinload(DailyMenu.menu_items))
            .where(DailyMenu.id == menu.id)
        )
    ).scalar_one()
    return serialize_menu(loaded)


async def create_weekly_menus(
    db: AsyncSession,
    hotel: Hotel,
    actor: User,
    payload: WeeklyMenuCreateRequest,
) -> List[DailyMenuDetailResponse]:
    if payload.start_date < date.today():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Weekly menu start_date cannot be in the past",
        )
    meal_types = await ensure_default_meal_types(db, hotel.id)
    mt_map = {mt.code: mt for mt in meal_types}

    menu_ids: List[UUID] = []
    for slot in payload.slots:
        target_date = payload.start_date + timedelta(days=slot.day_offset)
        menu = await _upsert_single_menu(
            db,
            hotel,
            actor,
            DailyMenuUpsertRequest(
                menu_date=target_date,
                meal_type=slot.meal_type,
                title=slot.title,
                notes=slot.notes,
                is_published=slot.is_published,
                items=slot.items,
            ),
            mt_map,
        )
        menu_ids.append(menu.id)

    await db.commit()
    rows = (
        await db.execute(
            select(DailyMenu)
            .options(selectinload(DailyMenu.menu_items))
            .where(DailyMenu.id.in_(menu_ids))
            .order_by(DailyMenu.menu_date.asc(), DailyMenu.meal_type.asc())
        )
    ).scalars().all()
    serialized_menus = [serialize_menu(r) for r in rows]

    if any(m.is_published for m in serialized_menus):
        from app.models.notification import NotificationEventType
        from app.services import notification_service

        student_ids = (
            await db.execute(
                select(HotelMembership.user_id).where(
                    HotelMembership.hotel_id == hotel.id,
                    HotelMembership.role == HotelRole.STUDENT,
                    HotelMembership.is_active.is_(True),
                )
            )
        ).scalars().all()
        for stu_uid in set(student_ids):
            await notification_service.emit_notification_safe(
                db,
                user_id=stu_uid,
                hotel_id=hotel.id,
                event_type=NotificationEventType.WEEKLY_MENU_PUBLICATION.value,
                title=f"Weekly Menu Published — {hotel.name}",
                body=f"{hotel.name} published {len(serialized_menus)} menu slot(s) starting {payload.start_date.isoformat()}. Check My Meals to view dishes.",
                payload={"hotel_id": str(hotel.id), "start_date": payload.start_date.isoformat()},
                dedup_key=f"weekly_menu:{hotel.id}:{payload.start_date.isoformat()}:{stu_uid}",
            )

    return serialized_menus


async def list_menus_calendar(
    db: AsyncSession,
    hotel_id: UUID,
    *,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    meal_type: Optional[str] = None,
    published_only: bool = False,
) -> List[DailyMenuDetailResponse]:
    filters = [DailyMenu.hotel_id == hotel_id, DailyMenu.is_active.is_(True)]
    if start_date is not None:
        filters.append(DailyMenu.menu_date >= start_date)
    if end_date is not None:
        filters.append(DailyMenu.menu_date <= end_date)
    if meal_type and meal_type.strip():
        filters.append(DailyMenu.meal_type == meal_type.strip().upper())
    if published_only:
        filters.append(DailyMenu.is_published.is_(True))

    rows = (
        await db.execute(
            select(DailyMenu)
            .options(selectinload(DailyMenu.menu_items))
            .where(*filters)
            .order_by(DailyMenu.menu_date.asc(), DailyMenu.meal_type.asc())
        )
    ).scalars().all()
    return [serialize_menu(r) for r in rows]


async def list_public_hotel_menus(
    db: AsyncSession,
    hotel_id: UUID,
    *,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    meal_type: Optional[str] = None,
) -> List[DailyMenuDetailResponse]:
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
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approved hotel not found")

    return await list_menus_calendar(
        db,
        hotel_id,
        start_date=start_date,
        end_date=end_date,
        meal_type=meal_type,
        published_only=True,
    )


async def create_meal_plan_v4(
    db: AsyncSession,
    hotel: Hotel,
    actor: User,
    payload: MealPlanCreateV4Request,
) -> MealPlan:
    meal_types = await ensure_default_meal_types(db, hotel.id)
    active_codes = {mt.code for mt in meal_types if mt.is_active}
    invalid = [code for code in payload.included_meal_types if code not in active_codes]
    if invalid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown or inactive meal types for this hotel: {', '.join(invalid)}",
        )

    plan = MealPlan(
        hotel_id=hotel.id,
        name=payload.name.strip(),
        description=payload.description.strip(),
        price_paise=payload.price_paise,
        plan_type=payload.plan_type,
        billing_model=payload.billing_model,
        included_meal_types=payload.included_meal_types,
        included_credits=payload.included_credits,
        eligible_days=payload.eligible_days,
        duration_days=payload.duration_days,
        meals_per_day=payload.meals_per_day,
        credit_expiry_policy=payload.credit_expiry_policy,
        credit_grace_days=payload.credit_grace_days,
        rollover_policy=payload.rollover_policy,
        max_rollover_credits=payload.max_rollover_credits,
        cancellation_deadline_hours=payload.cancellation_deadline_hours,
        meal_selection_policy=payload.meal_selection_policy,
        is_published=payload.is_published,
        is_active=True,
    )
    db.add(plan)
    await db.flush()
    record_audit_log(
        db,
        hotel_id=hotel.id,
        actor_user_id=actor.id,
        action="meal_plan.created",
        resource_type="meal_plan",
        resource_id=str(plan.id),
        details={
            "name": plan.name,
            "plan_type": plan.plan_type.value,
            "billing_model": plan.billing_model.value,
        },
    )
    await db.commit()
    await db.refresh(plan)
    return plan


async def create_meal_selection(
    db: AsyncSession,
    hotel: Hotel,
    student: User,
    payload: MealSelectionCreateRequest,
) -> MealSelectionResponse:
    menu = (
        await db.execute(
            select(DailyMenu)
            .options(selectinload(DailyMenu.menu_items))
            .where(DailyMenu.id == payload.menu_id, DailyMenu.hotel_id == hotel.id)
        )
    ).scalar_one_or_none()
    if menu is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Menu not found in this hotel")
    ensure_tenant_match(menu.hotel_id, hotel.id)

    if not menu.is_active or not menu.is_published:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot select meals from an unpublished or inactive menu",
        )
    if menu.menu_date < date.today():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot select meals for a past date",
        )
    if menu.selection_deadline and utcnow() > menu.selection_deadline:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Meal selection deadline for this menu has passed",
        )

    selected_item_id: Optional[UUID] = payload.menu_item_id
    if payload.selection_mode == MealSelectionPolicy.FIXED_HOTEL_MENU:
        selected_item_id = None
    else:
        if payload.menu_item_id is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="menu_item_id is required unless selection_mode is FIXED_HOTEL_MENU",
            )
        menu_item = next((mi for mi in menu.menu_items if mi.id == payload.menu_item_id), None)
        if menu_item is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Menu item not found on this menu",
            )
        if not menu_item.is_available:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Selected meal item is currently unavailable",
            )
        if menu_item.portions_remaining is not None and menu_item.portions_remaining <= 0:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Selected meal item is sold out",
            )
        if menu_item.food_item_id is not None:
            food = (
                await db.execute(
                    select(FoodItem).where(
                        FoodItem.id == menu_item.food_item_id,
                        FoodItem.hotel_id == hotel.id,
                    )
                )
            ).scalar_one_or_none()
            if food is not None and (food.is_archived or not food.is_available):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Selected meal item is unavailable or archived",
                )

        # Validate required customization options
        for opt in (menu_item.customization_options or []):
            opt_name = opt.get("name")
            if opt.get("required") and not payload.selected_customizations.get(opt_name):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=f"Customization choice '{opt_name}' is required",
                )

        if menu_item.portions_remaining is not None:
            menu_item.portions_remaining -= 1

    selection = MealSelection(
        hotel_id=hotel.id,
        student_user_id=student.id,
        subscription_id=payload.subscription_id,
        menu_id=menu.id,
        menu_item_id=selected_item_id,
        selection_date=menu.menu_date,
        meal_type=menu.meal_type,
        selection_mode=payload.selection_mode,
        selected_customizations=payload.selected_customizations,
        status=MealSelectionStatus.SELECTED,
    )
    db.add(selection)
    await db.commit()
    await db.refresh(selection)

    return MealSelectionResponse(
        id=selection.id,
        hotel_id=selection.hotel_id,
        student_user_id=selection.student_user_id,
        subscription_id=selection.subscription_id,
        menu_id=selection.menu_id,
        menu_item_id=selection.menu_item_id,
        selection_date=selection.selection_date,
        meal_type=selection.meal_type,
        selection_mode=selection.selection_mode,
        selected_customizations=dict(selection.selected_customizations or {}),
        status=selection.status,
        created_at=selection.created_at,
    )
