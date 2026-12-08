from datetime import date, datetime
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class CreditTransactionResponse(BaseModel):
    id: UUID
    hotel_id: UUID
    account_id: UUID
    amount: int
    balance_after: int
    transaction_type: str
    reference_id: Optional[str] = None
    description: str
    created_by_user_id: Optional[UUID] = None
    created_by_email: Optional[str] = None
    created_at: datetime


class CreditAccountResponse(BaseModel):
    id: UUID
    hotel_id: UUID
    hotel_name: Optional[str] = None
    hotel_timezone: str = "Asia/Kolkata"
    subscription_id: UUID
    student_user_id: UUID
    plan_name: str
    initial_credits: int
    current_balance: int
    reserved_credits: int
    available_credits: int
    rollover_credits: int
    status: str
    expires_at: datetime
    grace_ends_at: Optional[datetime] = None
    last_reconciled_at: Optional[datetime] = None
    ledger_sum: int
    is_reconciled: bool
    created_at: datetime


class CreditAccountDetailResponse(BaseModel):
    account: CreditAccountResponse
    transactions: List[CreditTransactionResponse]


class UpcomingMealSlotResponse(BaseModel):
    subscription_id: UUID
    hotel_id: UUID
    hotel_name: str
    hotel_timezone: str
    meal_date: date
    meal_type: str
    service_start: str
    service_end: str
    deadline_at: datetime
    deadline_local_display: str
    status: str  # AVAILABLE | RESERVED | CANCELLED | CONSUMED | HOTEL_CLOSED
    reservation_id: Optional[UUID] = None
    can_book: bool
    can_cancel: bool
    block_reason: Optional[str] = None
    expected_meal_count: int


class MealWalletResponse(BaseModel):
    total_available_credits: int
    total_reserved_credits: int
    total_rollover_credits: int
    total_consumed_credits: int = 0
    total_restored_credits: int = 0
    total_expired_credits: int = 0
    accounts: List[CreditAccountResponse]
    recent_transactions: List[CreditTransactionResponse]


class MealBookRequest(BaseModel):
    subscription_id: UUID
    meal_date: date
    meal_type: str = Field(..., min_length=2, max_length=48)
    menu_id: Optional[UUID] = None

    @field_validator("meal_type")
    @classmethod
    def clean_meal_type(cls, v: str) -> str:
        return v.strip().upper().replace(" ", "_")


class MealCancelRequest(BaseModel):
    subscription_id: UUID
    meal_date: date
    meal_type: str = Field(..., min_length=2, max_length=48)
    reason: Optional[str] = Field(default=None, max_length=500)

    @field_validator("meal_type")
    @classmethod
    def clean_meal_type(cls, v: str) -> str:
        return v.strip().upper().replace(" ", "_")


class MealCancellationConfirmationResponse(BaseModel):
    cancellation_id: UUID
    subscription_id: UUID
    hotel_id: UUID
    meal_date: date
    meal_type: str
    status: str
    credits_restored: int
    credit_transaction_id: Optional[UUID] = None
    new_current_balance: int
    new_available_balance: int
    expected_meal_count: int
    deadline_at: datetime
    cancelled_at: datetime
    message: str


class AdminCreditAdjustmentRequest(BaseModel):
    amount: int = Field(..., ge=-500, le=500)
    description: str = Field(..., min_length=3, max_length=500)
    reference_id: Optional[str] = Field(default=None, max_length=160)

    @field_validator("amount")
    @classmethod
    def amount_must_be_nonzero(cls, v: int) -> int:
        if v == 0:
            raise ValueError("Adjustment amount cannot be 0")
        return v


class MealDeductRequest(BaseModel):
    meal_date: date
    meal_type: str = Field(..., min_length=2, max_length=48)
    reference_id: Optional[str] = Field(default=None, max_length=160)
    notes: Optional[str] = Field(default=None, max_length=300)

    @field_validator("meal_type")
    @classmethod
    def clean_meal_type(cls, v: str) -> str:
        return v.strip().upper().replace(" ", "_")


class HotelClosureCreateRequest(BaseModel):
    closure_date: date
    meal_type: str = Field(default="ALL", min_length=2, max_length=48)
    reason: str = Field(..., min_length=3, max_length=500)

    @field_validator("meal_type")
    @classmethod
    def clean_meal_type(cls, v: str) -> str:
        return v.strip().upper().replace(" ", "_")


class HotelClosureResponse(BaseModel):
    id: UUID
    hotel_id: UUID
    closure_date: date
    meal_type: str
    reason: str
    compensated_accounts: int
    created_at: datetime


class ExpectedMealCountItem(BaseModel):
    meal_date: date
    meal_type: str
    active_subscribers: int
    reserved_count: int
    cancelled_count: int
    consumed_count: int
    is_hotel_closed: bool
    expected_meal_count: int


class ReconciliationReportResponse(BaseModel):
    account_id: UUID
    previous_balance: int
    ledger_sum: int
    reconciled_balance: int
    was_adjusted: bool
    reconciled_at: datetime


class ExpiryRunResponse(BaseModel):
    processed_accounts: int
    expired_accounts: int
    total_credits_expired: int
    total_rollover_preserved: int
