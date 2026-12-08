from datetime import date
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    HotelAccessContext,
    require_hotel_manager,
    require_hotel_member,
    require_hotel_student,
)
from app.core.database import get_db
from app.models.hotel import HotelRole
from app.models.tenant import MealPlan, MealSelection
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
    WeeklyMenuCreateRequest,
)
from app.services import menu_plan_service
from app.services.hotel_service import record_audit_log

router = APIRouter()


# ---------------------------------------------------------------------------
# Food Items & Image Uploads
# ---------------------------------------------------------------------------
@router.post(
    "/{hotel_id}/uploads/image",
    response_model=ImageUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload a food item image (PNG/JPEG/WebP, max 5 MB)",
)
async def upload_food_image(
    file: UploadFile = File(...),
    ctx: HotelAccessContext = Depends(require_hotel_manager),
) -> ImageUploadResponse:
    return await menu_plan_service.save_food_image(ctx.hotel.id, file)


@router.get(
    "/{hotel_id}/food-items",
    response_model=PaginatedResponse[FoodItemResponse],
    summary="List food items for this hotel",
)
async def list_food_items(
    include_archived: bool = Query(default=False),
    is_vegetarian: Optional[bool] = Query(default=None),
    q: Optional[str] = Query(default=None, max_length=120),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: HotelAccessContext = Depends(require_hotel_member),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[FoodItemResponse]:
    return await menu_plan_service.list_food_items(
        db,
        ctx.hotel.id,
        include_archived=include_archived,
        is_vegetarian=is_vegetarian,
        q=q,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/{hotel_id}/food-items",
    response_model=FoodItemResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new food item (requires HOTEL_OWNER or HOTEL_MANAGER)",
)
async def create_food_item(
    payload: FoodItemCreateRequest,
    ctx: HotelAccessContext = Depends(require_hotel_manager),
    db: AsyncSession = Depends(get_db),
) -> FoodItemResponse:
    item = await menu_plan_service.create_food_item(db, ctx.hotel, ctx.user, payload)
    return menu_plan_service.serialize_food_item(item)


@router.patch(
    "/{hotel_id}/food-items/{item_id}",
    response_model=FoodItemResponse,
    summary="Edit a food item (does not mutate past published menu snapshots)",
)
async def update_food_item(
    item_id: UUID,
    payload: FoodItemUpdateRequest,
    ctx: HotelAccessContext = Depends(require_hotel_manager),
    db: AsyncSession = Depends(get_db),
) -> FoodItemResponse:
    item = await menu_plan_service.update_food_item(db, ctx.hotel, ctx.user, item_id, payload)
    return menu_plan_service.serialize_food_item(item)


@router.post(
    "/{hotel_id}/food-items/{item_id}/archive",
    response_model=FoodItemResponse,
    summary="Archive an unavailable food item",
)
async def archive_food_item(
    item_id: UUID,
    ctx: HotelAccessContext = Depends(require_hotel_manager),
    db: AsyncSession = Depends(get_db),
) -> FoodItemResponse:
    item = await menu_plan_service.set_food_item_archived(db, ctx.hotel, ctx.user, item_id, True)
    return menu_plan_service.serialize_food_item(item)


@router.post(
    "/{hotel_id}/food-items/{item_id}/restore",
    response_model=FoodItemResponse,
    summary="Restore an archived food item",
)
async def restore_food_item(
    item_id: UUID,
    ctx: HotelAccessContext = Depends(require_hotel_manager),
    db: AsyncSession = Depends(get_db),
) -> FoodItemResponse:
    item = await menu_plan_service.set_food_item_archived(db, ctx.hotel, ctx.user, item_id, False)
    return menu_plan_service.serialize_food_item(item)


# ---------------------------------------------------------------------------
# Meal Types (Standard + Custom)
# ---------------------------------------------------------------------------
@router.get(
    "/{hotel_id}/meal-types",
    response_model=List[MealTypeResponse],
    summary="List default and custom meal types for this hotel",
)
async def list_meal_types(
    ctx: HotelAccessContext = Depends(require_hotel_member),
    db: AsyncSession = Depends(get_db),
) -> List[MealTypeResponse]:
    rows = await menu_plan_service.ensure_default_meal_types(db, ctx.hotel.id)
    return [menu_plan_service.serialize_meal_type(r) for r in rows]


@router.post(
    "/{hotel_id}/meal-types",
    response_model=MealTypeResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a custom meal type for this hotel",
)
async def create_meal_type(
    payload: MealTypeCreateRequest,
    ctx: HotelAccessContext = Depends(require_hotel_manager),
    db: AsyncSession = Depends(get_db),
) -> MealTypeResponse:
    mt = await menu_plan_service.create_custom_meal_type(db, ctx.hotel, ctx.user, payload)
    return menu_plan_service.serialize_meal_type(mt)


@router.patch(
    "/{hotel_id}/meal-types/{meal_type_id}",
    response_model=MealTypeResponse,
    summary="Update a meal type configuration",
)
async def update_meal_type(
    meal_type_id: UUID,
    payload: MealTypeUpdateRequest,
    ctx: HotelAccessContext = Depends(require_hotel_manager),
    db: AsyncSession = Depends(get_db),
) -> MealTypeResponse:
    mt = await menu_plan_service.update_meal_type(db, ctx.hotel, ctx.user, meal_type_id, payload)
    return menu_plan_service.serialize_meal_type(mt)


# ---------------------------------------------------------------------------
# Daily & Weekly Menus
# ---------------------------------------------------------------------------
@router.get(
    "/{hotel_id}/menus/calendar",
    response_model=List[DailyMenuDetailResponse],
    summary="Browse daily/weekly menu calendar for this hotel",
)
async def get_menu_calendar(
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    meal_type: Optional[str] = Query(default=None, max_length=48),
    published_only: bool = Query(default=False),
    ctx: HotelAccessContext = Depends(require_hotel_member),
    db: AsyncSession = Depends(get_db),
) -> List[DailyMenuDetailResponse]:
    # Students only see published menus
    if ctx.membership.role == HotelRole.STUDENT:
        published_only = True
    return await menu_plan_service.list_menus_calendar(
        db,
        ctx.hotel.id,
        start_date=start_date,
        end_date=end_date,
        meal_type=meal_type,
        published_only=published_only,
    )


@router.put(
    "/{hotel_id}/menus/daily",
    response_model=DailyMenuDetailResponse,
    summary="Publish or update a future/today daily menu with item snapshots",
)
async def upsert_daily_menu(
    payload: DailyMenuUpsertRequest,
    ctx: HotelAccessContext = Depends(require_hotel_manager),
    db: AsyncSession = Depends(get_db),
) -> DailyMenuDetailResponse:
    return await menu_plan_service.upsert_daily_menu(db, ctx.hotel, ctx.user, payload)


@router.post(
    "/{hotel_id}/menus/weekly",
    response_model=List[DailyMenuDetailResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Publish or update a weekly menu schedule across up to 7 days",
)
async def create_weekly_menus(
    payload: WeeklyMenuCreateRequest,
    ctx: HotelAccessContext = Depends(require_hotel_manager),
    db: AsyncSession = Depends(get_db),
) -> List[DailyMenuDetailResponse]:
    return await menu_plan_service.create_weekly_menus(db, ctx.hotel, ctx.user, payload)


# ---------------------------------------------------------------------------
# Subscription Plans (Full Phase 4 Policies — No Payment Processing)
# ---------------------------------------------------------------------------
@router.get(
    "/{hotel_id}/plans",
    response_model=PaginatedResponse[MealPlanV4Response],
    summary="List meal subscription plans with full policy metadata",
)
async def list_hotel_plans_v4(
    published_only: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: HotelAccessContext = Depends(require_hotel_member),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[MealPlanV4Response]:
    filters = [MealPlan.hotel_id == ctx.hotel.id, MealPlan.is_active.is_(True)]
    if published_only or ctx.membership.role == HotelRole.STUDENT:
        filters.append(MealPlan.is_published.is_(True))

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
    return PaginatedResponse.create(
        items=[menu_plan_service.serialize_meal_plan(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/{hotel_id}/plans",
    response_model=MealPlanV4Response,
    status_code=status.HTTP_201_CREATED,
    summary="Create a meal subscription plan with full validity, credit, rollover & selection policies",
)
async def create_hotel_plan_v4(
    payload: MealPlanCreateV4Request,
    ctx: HotelAccessContext = Depends(require_hotel_manager),
    db: AsyncSession = Depends(get_db),
) -> MealPlanV4Response:
    plan = await menu_plan_service.create_meal_plan_v4(db, ctx.hotel, ctx.user, payload)
    return menu_plan_service.serialize_meal_plan(plan)


@router.patch(
    "/{hotel_id}/plans/{plan_id}/publish",
    response_model=MealPlanV4Response,
    summary="Publish or unpublish a meal subscription plan",
)
async def toggle_plan_publish(
    plan_id: UUID,
    is_published: bool = Query(...),
    ctx: HotelAccessContext = Depends(require_hotel_manager),
    db: AsyncSession = Depends(get_db),
) -> MealPlanV4Response:
    plan = (
        await db.execute(
            select(MealPlan).where(MealPlan.id == plan_id, MealPlan.hotel_id == ctx.hotel.id)
        )
    ).scalar_one_or_none()
    if plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Meal plan not found")
    plan.is_published = is_published
    record_audit_log(
        db,
        hotel_id=ctx.hotel.id,
        actor_user_id=ctx.user.id,
        action="meal_plan.publish_toggled",
        resource_type="meal_plan",
        resource_id=str(plan.id),
        details={"is_published": is_published},
    )
    await db.commit()
    await db.refresh(plan)
    return menu_plan_service.serialize_meal_plan(plan)


# ---------------------------------------------------------------------------
# Meal Selections (Preparation & Availability Enforcement)
# ---------------------------------------------------------------------------
@router.get(
    "/{hotel_id}/meal-selections",
    response_model=List[MealSelectionResponse],
    summary="List meal selections for the current student (or all for managers)",
)
async def list_meal_selections(
    ctx: HotelAccessContext = Depends(require_hotel_member),
    db: AsyncSession = Depends(get_db),
) -> List[MealSelectionResponse]:
    filters = [MealSelection.hotel_id == ctx.hotel.id]
    if ctx.membership.role == HotelRole.STUDENT:
        filters.append(MealSelection.student_user_id == ctx.user.id)
    rows = (
        await db.execute(
            select(MealSelection)
            .where(*filters)
            .order_by(MealSelection.selection_date.desc(), MealSelection.created_at.desc())
        )
    ).scalars().all()
    return [
        MealSelectionResponse(
            id=s.id,
            hotel_id=s.hotel_id,
            student_user_id=s.student_user_id,
            subscription_id=s.subscription_id,
            menu_id=s.menu_id,
            menu_item_id=s.menu_item_id,
            selection_date=s.selection_date,
            meal_type=s.meal_type,
            selection_mode=s.selection_mode,
            selected_customizations=dict(s.selected_customizations or {}),
            status=s.status,
            created_at=s.created_at,
        )
        for s in rows
    ]


@router.post(
    "/{hotel_id}/meal-selections",
    response_model=MealSelectionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Select an available meal item for an upcoming published menu",
)
async def create_meal_selection(
    payload: MealSelectionCreateRequest,
    ctx: HotelAccessContext = Depends(require_hotel_student),
    db: AsyncSession = Depends(get_db),
) -> MealSelectionResponse:
    return await menu_plan_service.create_meal_selection(db, ctx.hotel, ctx.user, payload)
