from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.schemas.hotel import AuditLogResponse, HotelResponse


class MonthlyGrowthPoint(BaseModel):
    month: str
    new_hotels: int
    new_users: int
    platform_revenue_paise: int


class AdminPlatformOverviewResponse(BaseModel):
    # Backward-compatible core counts
    total_users: int
    total_hotels: int
    pending_hotels: int
    approved_hotels: int
    total_memberships: int
    # Phase 11 extended overview metrics
    rejected_hotels: int = 0
    suspended_hotels: int = 0
    active_subscriptions: int = 0
    active_hotel_platform_subscriptions: int = 0
    platform_revenue_paise: int = 0
    student_food_gmv_paise: int = 0
    hotel_growth_pct: float = 0.0
    user_growth_pct: float = 0.0
    monthly_growth: List[MonthlyGrowthPoint] = Field(default_factory=list)


class PlatformPlanResponse(BaseModel):
    id: UUID
    code: str
    name: str
    description: Optional[str] = None
    monthly_price_paise: int
    annual_price_paise: int
    max_students: int
    max_staff: int
    max_meal_plans: int
    features: List[str] = Field(default_factory=list)
    is_active: bool
    sort_order: int
    created_at: datetime


class PlatformPlanCreateRequest(BaseModel):
    code: str = Field(..., min_length=2, max_length=32)
    name: str = Field(..., min_length=2, max_length=120)
    description: Optional[str] = Field(default=None, max_length=1000)
    monthly_price_paise: int = Field(default=0, ge=0)
    annual_price_paise: int = Field(default=0, ge=0)
    max_students: int = Field(default=50, ge=1)
    max_staff: int = Field(default=2, ge=1)
    max_meal_plans: int = Field(default=2, ge=1)
    features: List[str] = Field(default_factory=list)
    is_active: bool = True
    sort_order: int = Field(default=10, ge=1)


class PlatformPlanUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    description: Optional[str] = Field(default=None, max_length=1000)
    monthly_price_paise: Optional[int] = Field(default=None, ge=0)
    annual_price_paise: Optional[int] = Field(default=None, ge=0)
    max_students: Optional[int] = Field(default=None, ge=1)
    max_staff: Optional[int] = Field(default=None, ge=1)
    max_meal_plans: Optional[int] = Field(default=None, ge=1)
    features: Optional[List[str]] = None
    is_active: Optional[bool] = None


class HotelPlatformSubAssignRequest(BaseModel):
    platform_plan_id: UUID
    billing_cycle: Literal["MONTHLY", "ANNUAL"] = "MONTHLY"
    record_payment: bool = True
    payment_method: str = Field(default="INVOICE", max_length=32)
    payment_reference: Optional[str] = Field(default=None, max_length=200)
    notes: Optional[str] = Field(default=None, max_length=1000)


class HotelPlatformSubUpdateRequest(BaseModel):
    status: Optional[Literal["ACTIVE", "TRIALING", "PAST_DUE", "CANCELLED", "EXPIRED"]] = None
    auto_renew: Optional[bool] = None
    notes: Optional[str] = Field(default=None, max_length=1000)
    extend_days: Optional[int] = Field(default=None, ge=1, le=365)


class HotelPlatformSubscriptionResponse(BaseModel):
    id: UUID
    hotel_id: UUID
    hotel_name: str
    platform_plan_id: UUID
    plan_code: str
    plan_name: str
    billing_cycle: str
    status: str
    amount_paise: int
    starts_at: datetime
    ends_at: datetime
    auto_renew: bool
    notes: Optional[str] = None
    created_at: datetime


class AdminHotelProfileResponse(BaseModel):
    hotel: HotelResponse
    staff_count: int
    student_count: int
    published_meal_plans_count: int
    active_student_subscriptions_count: int
    has_active_permanent_qr: bool
    platform_subscription: Optional[HotelPlatformSubscriptionResponse] = None
    recent_audit_logs: List[AuditLogResponse] = Field(default_factory=list)


class AdminUserStatusUpdateRequest(BaseModel):
    is_active: bool
    reason: str = Field(..., min_length=4, max_length=500)


class AdminAuditedCreditAdjustmentRequest(BaseModel):
    subscription_id: UUID
    amount: int
    reason: str = Field(..., min_length=5, max_length=500)

    @field_validator("amount")
    @classmethod
    def amount_must_be_non_zero(cls, v: int) -> int:
        if v == 0:
            raise ValueError("Credit adjustment amount must be non-zero")
        return v


class FailedPaymentEventView(BaseModel):
    source: str  # STUDENT_PAYMENT | PLATFORM_INVOICE
    payment_id: UUID
    hotel_id: UUID
    hotel_name: str
    amount_paise: int
    reference: str
    failure_reason: Optional[str] = None
    created_at: datetime


class SecurityEventView(BaseModel):
    event_id: str
    category: str
    user_email: Optional[str] = None
    summary: str
    ip_address: Optional[str] = None
    created_at: datetime


class SuspendedAccountView(BaseModel):
    account_type: Literal["USER", "HOTEL"]
    id: UUID
    name: str
    email: Optional[str] = None
    status_label: str
    reason: Optional[str] = None
    updated_at: datetime


class SystemHealthSnapshot(BaseModel):
    api_status: str
    version: str
    database_connected: bool
    redis_connected: bool
    failed_jobs_count: int


class AdminMonitoringResponse(BaseModel):
    platform_activity: List[AuditLogResponse]
    hotel_onboarding_activity: List[AuditLogResponse]
    security_events: List[SecurityEventView]
    failed_payment_events: List[FailedPaymentEventView]
    suspended_accounts: List[SuspendedAccountView]
    system_health: SystemHealthSnapshot
