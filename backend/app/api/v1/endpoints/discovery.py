from datetime import date
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.tenancy import set_rls_bypass
from app.models.hotel import Hotel, HotelStatus
from app.models.tenant import MealPlan
from app.schemas.common import PaginatedResponse
from app.schemas.hotel import PublicHotelDetailResponse, PublicHotelSummary
from app.schemas.menu_plan import DailyMenuDetailResponse, MealPlanV4Response
from app.services import hotel_service, menu_plan_service

router = APIRouter()


@router.get(
    "/hotels",
    response_model=PaginatedResponse[PublicHotelSummary],
    summary="Discover approved partner hotels with search, city filter, and pagination",
)
async def browse_hotels(
    q: Optional[str] = Query(default=None, max_length=120, description="Search by hotel name"),
    city: Optional[str] = Query(default=None, max_length=120, description="Filter by city"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[PublicHotelSummary]:
    return await hotel_service.discover_approved_hotels(
        db,
        q=q,
        city=city,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/hotels/cities",
    response_model=List[str],
    summary="List distinct cities with approved hotels",
)
async def list_discovery_cities(
    db: AsyncSession = Depends(get_db),
) -> List[str]:
    await set_rls_bypass(db, True)
    rows = (
        await db.execute(
            select(Hotel.city)
            .where(
                Hotel.is_active.is_(True),
                Hotel.status == HotelStatus.APPROVED,
                Hotel.city.is_not(None),
            )
            .distinct()
            .order_by(func.lower(Hotel.city).asc())
        )
    ).scalars().all()
    return [c for c in rows if c]


@router.get(
    "/hotels/{hotel_id}",
    response_model=PublicHotelDetailResponse,
    summary="View an approved hotel's profile, operating hours, and published meal plans",
)
async def get_public_hotel(
    hotel_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> PublicHotelDetailResponse:
    return await hotel_service.get_public_hotel_detail(db, hotel_id)


@router.get(
    "/hotels/{hotel_id}/menus",
    response_model=List[DailyMenuDetailResponse],
    summary="Browse published menus for an approved hotel",
)
async def browse_public_hotel_menus(
    hotel_id: UUID,
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    meal_type: Optional[str] = Query(default=None, max_length=48),
    db: AsyncSession = Depends(get_db),
) -> List[DailyMenuDetailResponse]:
    return await menu_plan_service.list_public_hotel_menus(
        db,
        hotel_id,
        start_date=start_date,
        end_date=end_date,
        meal_type=meal_type,
    )


@router.get(
    "/hotels/{hotel_id}/plans",
    response_model=List[MealPlanV4Response],
    summary="View published meal subscription plans with full policy details for an approved hotel",
)
async def browse_public_hotel_plans(
    hotel_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> List[MealPlanV4Response]:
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

    plans = (
        await db.execute(
            select(MealPlan)
            .where(
                MealPlan.hotel_id == hotel_id,
                MealPlan.is_published.is_(True),
                MealPlan.is_active.is_(True),
            )
            .order_by(MealPlan.price_paise.asc())
        )
    ).scalars().all()
    return [menu_plan_service.serialize_meal_plan(p) for p in plans]
