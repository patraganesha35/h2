from datetime import date, datetime
from typing import Any, Dict, List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class SubscriptionOrderCreateRequest(BaseModel):
    hotel_id: UUID
    meal_plan_id: UUID
    start_date: date
    confirm_terms: bool = Field(..., description="Student confirms reviewing plan rules and validity")

    @field_validator("confirm_terms")
    @classmethod
    def must_confirm_terms(cls, v: bool) -> bool:
        if not v:
            raise ValueError("You must review and confirm the subscription rules before creating an order")
        return v


class VerifyCheckoutPaymentRequest(BaseModel):
    razorpay_order_id: str = Field(..., min_length=4, max_length=120)
    razorpay_payment_id: str = Field(..., min_length=4, max_length=120)
    razorpay_signature: str = Field(..., min_length=16, max_length=256)
    payment_method: str = Field(default="ONLINE", max_length=32)


class PaymentOrderResponse(BaseModel):
    id: UUID
    hotel_id: UUID
    subscription_id: UUID
    student_user_id: UUID
    provider: str
    provider_order_id: str
    amount_paise: int
    currency: str
    status: str
    receipt: str
    created_at: datetime


class PaymentLedgerResponse(BaseModel):
    id: UUID
    hotel_id: UUID
    subscription_id: Optional[UUID] = None
    payment_order_id: Optional[UUID] = None
    student_user_id: Optional[UUID] = None
    student_email: Optional[str] = None
    provider: str
    provider_order_id: Optional[str] = None
    provider_payment_id: Optional[str] = None
    amount_paise: int
    currency: str
    status: str
    payment_method: str
    is_manual: bool
    recorded_by_user_id: Optional[UUID] = None
    recorded_by_email: Optional[str] = None
    reference: str
    failure_reason: Optional[str] = None
    created_at: datetime


class SubscriptionDetailResponse(BaseModel):
    id: UUID
    hotel_id: UUID
    hotel_name: Optional[str] = None
    student_user_id: UUID
    meal_plan_id: UUID
    status: str
    total_credits: int
    meals_remaining: int
    credits_issued: bool
    credits_issued_at: Optional[datetime] = None
    amount_paise: int
    currency: str
    plan_snapshot: Dict[str, Any] = Field(default_factory=dict)
    starts_at: datetime
    ends_at: datetime
    activated_at: Optional[datetime] = None
    cancelled_at: Optional[datetime] = None
    cancellation_reason: Optional[str] = None
    is_currently_usable: bool
    latest_order: Optional[PaymentOrderResponse] = None
    payments: List[PaymentLedgerResponse] = Field(default_factory=list)
    created_at: datetime


class CheckoutOrderResponse(BaseModel):
    subscription: SubscriptionDetailResponse
    payment_order: PaymentOrderResponse
    razorpay_key_id: str
    razorpay_mode: str


class ManualPaymentCreateRequest(BaseModel):
    subscription_id: Optional[UUID] = None
    student_user_id: Optional[UUID] = None
    amount_paise: int = Field(..., gt=0)
    payment_method: Literal["CASH", "UPI_OFFLINE", "BANK_TRANSFER", "CHEQUE", "CARD_POS"]
    reference: str = Field(..., min_length=2, max_length=200)
    notes: Optional[str] = Field(default=None, max_length=500)


class RefundCreateRequest(BaseModel):
    amount_paise: Optional[int] = Field(default=None, gt=0)
    reason: str = Field(..., min_length=3, max_length=500)


class RefundResponse(BaseModel):
    id: UUID
    hotel_id: UUID
    payment_id: UUID
    subscription_id: Optional[UUID] = None
    provider: str
    provider_refund_id: Optional[str] = None
    amount_paise: int
    currency: str
    status: str
    reason: str
    initiated_by_user_id: Optional[UUID] = None
    created_at: datetime


class ReconciliationResponse(BaseModel):
    checked: int
    reconciled_paid: int
    reconciled_failed: int
    unchanged: int


class CancelSubscriptionRequest(BaseModel):
    reason: str = Field(..., min_length=3, max_length=500)


class StudentPaymentHistoryItem(BaseModel):
    id: UUID
    hotel_id: UUID
    hotel_name: str
    subscription_id: Optional[UUID] = None
    plan_name: Optional[str] = None
    provider: str
    provider_order_id: Optional[str] = None
    provider_payment_id: Optional[str] = None
    payment_method: str
    amount_paise: int
    currency: str
    status: str
    is_manual: bool
    reference: str
    failure_reason: Optional[str] = None
    refunds: List[RefundResponse] = Field(default_factory=list)
    created_at: datetime
