from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.credit import (
    CreditAccountDetailResponse,
    MealBookRequest,
    MealCancellationConfirmationResponse,
    MealCancelRequest,
    MealWalletResponse,
    UpcomingMealSlotResponse,
)
from app.services import credit_service

router = APIRouter()


@router.get(
    "/wallet",
    response_model=MealWalletResponse,
    summary="Get authenticated student's Meal Wallet, balances, and recent immutable credit ledger",
)
async def get_my_meal_wallet(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MealWalletResponse:
    return await credit_service.get_student_meal_wallet(db, current_user)


@router.get(
    "/accounts/{subscription_id}",
    response_model=CreditAccountDetailResponse,
    summary="Get detailed credit account and full immutable ledger history for a subscription",
)
async def get_my_credit_account_detail(
    subscription_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CreditAccountDetailResponse:
    return await credit_service.get_credit_account_detail(
        db,
        subscription_id=subscription_id,
        student_user=current_user,
    )


@router.get(
    "/upcoming-meals",
    response_model=List[UpcomingMealSlotResponse],
    summary="List upcoming eligible meals with hotel-local deadlines and cancellation eligibility",
)
async def list_upcoming_meals(
    days_ahead: int = Query(default=7, ge=1, le=31),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[UpcomingMealSlotResponse]:
    return await credit_service.list_student_upcoming_meals(
        db,
        current_user,
        days_ahead=days_ahead,
    )


@router.post(
    "/upcoming-meals/book",
    response_model=UpcomingMealSlotResponse,
    summary="Reserve an upcoming meal slot (places 1 credit hold on the Meal Wallet)",
)
async def book_upcoming_meal(
    payload: MealBookRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UpcomingMealSlotResponse:
    return await credit_service.book_upcoming_meal(
        db,
        student_user=current_user,
        payload=payload,
    )


@router.post(
    "/cancellations",
    response_model=MealCancellationConfirmationResponse,
    summary="Cancel an upcoming meal before hotel-local deadline and restore meal credit once",
)
async def cancel_upcoming_meal(
    payload: MealCancelRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MealCancellationConfirmationResponse:
    return await credit_service.cancel_upcoming_meal(
        db,
        student_user=current_user,
        payload=payload,
    )
