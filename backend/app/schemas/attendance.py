from datetime import date, datetime
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class PermanentQrResponse(BaseModel):
    id: UUID
    hotel_id: UUID
    hotel_name: str
    qr_token: str
    scan_url: str
    svg_markup: str
    version: int
    is_active: bool
    created_at: datetime


class QrReplaceRequest(BaseModel):
    reason: str = Field(..., min_length=3, max_length=500)


class QrScanRequest(BaseModel):
    qr_input: str = Field(..., min_length=4, max_length=1024)


class ScannedServiceOption(BaseModel):
    meal_type: str
    service_start: str
    service_end: str
    is_open: bool
    within_service_window: bool
    is_hotel_closed: bool
    eligible_to_check_in: bool
    already_checked_in: bool
    is_cancelled: bool
    block_reason: Optional[str] = None


class ScannedSubscriptionOption(BaseModel):
    subscription_id: UUID
    plan_name: str
    status: str
    available_credits: int
    current_balance: int
    starts_at: datetime
    ends_at: datetime
    eligible_services: List[ScannedServiceOption]


class QrScanResolutionResponse(BaseModel):
    hotel_id: UUID
    hotel_name: str
    hotel_city: Optional[str] = None
    hotel_timezone: str
    service_date: date
    qr_version: int
    subscriptions: List[ScannedSubscriptionOption]


class CheckInRequest(BaseModel):
    qr_input: str = Field(..., min_length=4, max_length=1024)
    subscription_id: UUID
    meal_type: str = Field(..., min_length=2, max_length=48)
    idempotency_key: str = Field(..., min_length=8, max_length=128)

    @field_validator("meal_type")
    @classmethod
    def clean_meal_type(cls, v: str) -> str:
        return v.strip().upper().replace(" ", "_")


class CheckInConfirmationResponse(BaseModel):
    attendance_id: UUID
    status: str
    hotel_id: UUID
    hotel_name: str
    subscription_id: UUID
    student_name: str
    service_date: date
    meal_type: str
    scanned_at: datetime
    credits_remaining: int
    available_credits: int
    credit_transaction_id: Optional[UUID] = None
    idempotent_replay: bool = False
    message: str


class ServiceControlUpdateRequest(BaseModel):
    service_date: Optional[date] = None
    is_open: bool


class ServiceControlResponse(BaseModel):
    hotel_id: UUID
    service_date: date
    meal_type: str
    is_open: bool
    updated_at: datetime


class MealServiceSummaryItem(BaseModel):
    meal_type: str
    service_start: str
    service_end: str
    is_open: bool
    expected_meals: int
    checked_in_count: int
    cancelled_count: int
    pending_arrivals: int


class AttendanceRecordView(BaseModel):
    id: UUID
    hotel_id: UUID
    subscription_id: UUID
    student_user_id: UUID
    student_name: str
    student_email: Optional[str] = None
    service_date: date
    meal_type: str
    status: str
    scanned_at: datetime


class StudentAttendanceHistoryItem(BaseModel):
    id: UUID
    hotel_id: UUID
    hotel_name: str
    subscription_id: UUID
    service_date: date
    meal_type: str
    status: str
    scanned_at: datetime
    food_served: List[str] = Field(default_factory=list)


class OwnerAttendanceSummaryResponse(BaseModel):
    hotel_id: UUID
    hotel_name: str
    hotel_timezone: str
    service_date: date
    expected_meals: int
    total_checked_in: int
    cancelled_meals: int
    pending_arrivals: int
    meal_breakdown: List[MealServiceSummaryItem]
    recent_attendance: List[AttendanceRecordView]
