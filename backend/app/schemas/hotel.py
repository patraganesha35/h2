import re
from datetime import date, datetime
from typing import Any, Dict, List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.core.security import normalize_email, normalize_phone
from app.core.timezone_utils import is_supported_timezone
from app.models.hotel import HotelRole, HotelStatus, InvitationStatus, default_meal_service_windows
from app.models.tenant import CreditExpiryPolicy, RolloverPolicy

_TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
_PIN_RE = re.compile(r"^[A-Za-z0-9\- ]{4,12}$")
_VALID_DAYS = {
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
}


class OperatingDayHours(BaseModel):
    open: str = Field(..., description="Opening time in 24h HH:MM format")
    close: str = Field(..., description="Closing time in 24h HH:MM format")
    is_closed: bool = False

    @field_validator("open", "close")
    @classmethod
    def validate_time(cls, v: str) -> str:
        if not _TIME_RE.match(v.strip()):
            raise ValueError("Time must be in 24-hour HH:MM format")
        return v.strip()

    @model_validator(mode="after")
    def validate_range(self) -> "OperatingDayHours":
        if not self.is_closed and self.open >= self.close:
            raise ValueError("Opening time must be earlier than closing time")
        return self


def _validate_operating_hours_dict(hours: Dict[str, OperatingDayHours]) -> Dict[str, Any]:
    normalized: Dict[str, Any] = {}
    for key, val in hours.items():
        day = key.strip().lower()
        if day not in _VALID_DAYS:
            raise ValueError(f"Invalid day of week: {key}")
        normalized[day] = val.model_dump()
    return normalized


class HotelOnboardRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=255)
    slug: Optional[str] = Field(default=None, min_length=2, max_length=120, pattern=r"^[a-z0-9-]+$")
    owner_name: str = Field(..., min_length=2, max_length=255)
    owner_email: EmailStr
    owner_phone: str = Field(..., min_length=10, max_length=32)
    phone_number: str = Field(..., min_length=10, max_length=32)
    email: EmailStr
    address_line: str = Field(..., min_length=5, max_length=500)
    city: str = Field(..., min_length=2, max_length=120)
    state: str = Field(..., min_length=2, max_length=120)
    pin_code: str = Field(..., min_length=4, max_length=20)
    description: str = Field(..., min_length=10, max_length=3000)
    logo_url: Optional[str] = Field(default=None, max_length=1024)
    images: List[str] = Field(default_factory=list, max_length=10)
    operating_hours: Dict[str, OperatingDayHours]

    @field_validator("owner_email", "email")
    @classmethod
    def clean_emails(cls, v: EmailStr) -> str:
        return normalize_email(str(v))

    @field_validator("owner_phone", "phone_number")
    @classmethod
    def clean_phones(cls, v: str) -> str:
        return normalize_phone(v)

    @field_validator("pin_code")
    @classmethod
    def clean_pin(cls, v: str) -> str:
        cleaned = v.strip()
        if not _PIN_RE.match(cleaned):
            raise ValueError("PIN code must be 4 to 12 alphanumeric characters")
        return cleaned

    @field_validator("operating_hours")
    @classmethod
    def validate_hours(cls, v: Dict[str, OperatingDayHours]) -> Dict[str, Any]:
        if not v:
            raise ValueError("Operating hours are required")
        return _validate_operating_hours_dict(v)


class HotelCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=255)
    slug: str = Field(..., min_length=2, max_length=120, pattern=r"^[a-z0-9-]+$")
    description: Optional[str] = Field(default=None, max_length=3000)
    city: Optional[str] = Field(default=None, max_length=120)
    state: Optional[str] = Field(default=None, max_length=120)
    pin_code: Optional[str] = Field(default=None, max_length=20)
    address_line: Optional[str] = Field(default=None, max_length=500)
    phone_number: Optional[str] = Field(default=None, max_length=32)
    email: Optional[EmailStr] = None
    status: HotelStatus = HotelStatus.APPROVED


class HotelProfileUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=255)
    description: Optional[str] = Field(default=None, min_length=5, max_length=3000)
    phone_number: Optional[str] = Field(default=None, min_length=10, max_length=32)
    email: Optional[EmailStr] = None
    address_line: Optional[str] = Field(default=None, min_length=5, max_length=500)
    city: Optional[str] = Field(default=None, min_length=2, max_length=120)
    state: Optional[str] = Field(default=None, min_length=2, max_length=120)
    pin_code: Optional[str] = Field(default=None, min_length=4, max_length=20)
    logo_url: Optional[str] = Field(default=None, max_length=1024)
    images: Optional[List[str]] = Field(default=None, max_length=10)

    @field_validator("email")
    @classmethod
    def clean_email(cls, v: Optional[EmailStr]) -> Optional[str]:
        return normalize_email(str(v)) if v else None

    @field_validator("phone_number")
    @classmethod
    def clean_phone(cls, v: Optional[str]) -> Optional[str]:
        return normalize_phone(v) if v else None

    @field_validator("pin_code")
    @classmethod
    def clean_pin(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        if not _PIN_RE.match(cleaned):
            raise ValueError("PIN code must be 4 to 12 alphanumeric characters")
        return cleaned


class OperatingHoursUpdateRequest(BaseModel):
    operating_hours: Dict[str, OperatingDayHours]

    @field_validator("operating_hours")
    @classmethod
    def validate_hours(cls, v: Dict[str, OperatingDayHours]) -> Dict[str, Any]:
        if not v:
            raise ValueError("Operating hours cannot be empty")
        return _validate_operating_hours_dict(v)


class MealServiceWindowConfig(BaseModel):
    service_start: str = Field(..., pattern=r"^\d{2}:\d{2}$")
    service_end: str = Field(..., pattern=r"^\d{2}:\d{2}$")
    deadline_hours_before: int = Field(default=3, ge=0, le=72)
    deadline_time: Optional[str] = Field(default=None, pattern=r"^\d{2}:\d{2}$")

    @model_validator(mode="after")
    def validate_times(self) -> "MealServiceWindowConfig":
        if self.service_start >= self.service_end:
            raise ValueError("service_end must be after service_start")
        if self.deadline_time and self.deadline_time > self.service_start:
            raise ValueError("deadline_time cannot be after service_start")
        return self


class HotelSettingsSchema(BaseModel):
    auto_accept_subscribers: bool = True
    payout_account_label: str = Field(default="", max_length=120)
    payout_upi_or_bank: str = Field(default="", max_length=160)
    notifications_enabled: bool = True
    timezone: str = Field(default="Asia/Kolkata", min_length=2, max_length=64)
    meal_service_windows: Dict[str, MealServiceWindowConfig] = Field(
        default_factory=lambda: {
            k: MealServiceWindowConfig(**v) for k, v in default_meal_service_windows().items()
        }
    )
    default_credit_expiry_policy: CreditExpiryPolicy = CreditExpiryPolicy.EXPIRE_ON_END
    default_credit_grace_days: int = Field(default=0, ge=0, le=90)
    default_rollover_policy: RolloverPolicy = RolloverPolicy.NO_ROLLOVER
    default_max_rollover_credits: int = Field(default=0, ge=0, le=365)
    service_days: List[str] = Field(
        default_factory=lambda: list(_VALID_DAYS),
        min_length=1,
    )
    min_subscription_validity_days: int = Field(default=1, ge=1, le=365)
    max_subscription_validity_days: int = Field(default=365, ge=1, le=365)

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, v: str) -> str:
        tz = v.strip()
        if not is_supported_timezone(tz):
            raise ValueError(f"Invalid IANA timezone: {tz}")
        return tz

    @field_validator("service_days")
    @classmethod
    def validate_service_days(cls, v: List[str]) -> List[str]:
        normalized = []
        for day in v:
            d = day.strip().lower()
            if d not in _VALID_DAYS:
                raise ValueError(f"Invalid weekday in service_days: {day}")
            if d not in normalized:
                normalized.append(d)
        return normalized

    @model_validator(mode="after")
    def validate_validity_bounds(self) -> "HotelSettingsSchema":
        if self.min_subscription_validity_days > self.max_subscription_validity_days:
            raise ValueError("min_subscription_validity_days cannot exceed max_subscription_validity_days")
        return self


class HotelResponse(BaseModel):
    id: UUID
    name: str
    slug: str
    description: Optional[str] = None
    owner_user_id: Optional[UUID] = None
    owner_name: Optional[str] = None
    owner_email: Optional[str] = None
    owner_phone: Optional[str] = None
    phone_number: Optional[str] = None
    email: Optional[str] = None
    address_line: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    pin_code: Optional[str] = None
    logo_url: Optional[str] = None
    images: List[str] = Field(default_factory=list)
    operating_hours: Dict[str, Any] = Field(default_factory=dict)
    status: HotelStatus
    rejection_reason: Optional[str] = None
    approved_at: Optional[datetime] = None
    is_active: bool
    is_publicly_bookable: bool
    created_at: datetime


class HotelOverviewResponse(BaseModel):
    hotel: HotelResponse
    your_role: HotelRole
    active_staff_count: int
    active_student_count: int
    published_meal_plans_count: int
    active_subscriptions_count: int


class HotelStatusActionRequest(BaseModel):
    reason: Optional[str] = Field(default=None, min_length=3, max_length=1000)


class HotelMembershipAssignRequest(BaseModel):
    user_id: UUID
    role: HotelRole
    is_active: bool = True


class HotelMembershipResponse(BaseModel):
    id: UUID
    user_id: UUID
    user_email: str
    user_full_name: Optional[str] = None
    hotel_id: UUID
    role: HotelRole
    is_active: bool
    created_at: datetime


class StaffInviteRequest(BaseModel):
    email: EmailStr
    role: Literal["HOTEL_MANAGER", "HOTEL_STAFF"]

    @field_validator("email")
    @classmethod
    def clean_email(cls, v: EmailStr) -> str:
        return normalize_email(str(v))


class StaffUpdateRequest(BaseModel):
    role: Optional[Literal["HOTEL_MANAGER", "HOTEL_STAFF"]] = None
    is_active: Optional[bool] = None


class HotelInvitationResponse(BaseModel):
    id: UUID
    hotel_id: UUID
    email: str
    role: HotelRole
    status: InvitationStatus
    created_at: datetime


class AuditLogResponse(BaseModel):
    id: UUID
    hotel_id: Optional[UUID] = None
    actor_user_id: Optional[UUID] = None
    actor_email: Optional[str] = None
    action: str
    resource_type: str
    resource_id: Optional[str] = None
    details: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class MealPlanCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    description: Optional[str] = Field(default=None, max_length=1000)
    price_paise: int = Field(..., gt=0)
    duration_days: int = Field(default=30, ge=1, le=365)
    meals_per_day: int = Field(default=2, ge=1, le=4)
    is_published: bool = True


class MealPlanResponse(BaseModel):
    id: UUID
    hotel_id: UUID
    name: str
    description: Optional[str] = None
    price_paise: int
    duration_days: int
    meals_per_day: int
    is_published: bool
    is_active: bool
    created_at: datetime


class DailyMenuCreateRequest(BaseModel):
    menu_date: date
    meal_type: str = Field(..., min_length=2, max_length=32)
    items_summary: str = Field(..., min_length=2, max_length=2000)


class DailyMenuResponse(BaseModel):
    id: UUID
    hotel_id: UUID
    menu_date: date
    meal_type: str
    items_summary: str
    is_active: bool
    created_at: datetime


class SubscriptionResponse(BaseModel):
    id: UUID
    hotel_id: UUID
    student_user_id: UUID
    meal_plan_id: UUID
    status: str
    meals_remaining: int
    starts_at: datetime
    ends_at: datetime


class AttendanceResponse(BaseModel):
    id: UUID
    hotel_id: UUID
    subscription_id: UUID
    student_user_id: UUID
    meal_type: str
    scanned_at: datetime


class PaymentResponse(BaseModel):
    id: UUID
    hotel_id: UUID
    subscription_id: Optional[UUID] = None
    student_user_id: Optional[UUID] = None
    amount_paise: int
    currency: str
    status: str
    reference: str
    created_at: datetime


class HotelReportResponse(BaseModel):
    hotel_id: UUID
    hotel_name: str
    total_students: int
    active_subscriptions: int
    total_attendance_scans: int
    total_menus: int
    total_revenue_paise: int


class PublicFoodOptionSummary(BaseModel):
    id: UUID
    name: str
    description: Optional[str] = None
    price_paise: int = 0
    is_vegetarian: bool = True
    image_url: Optional[str] = None
    is_available: bool = True


class PublicHotelSummary(BaseModel):
    id: UUID
    name: str
    slug: str
    description: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    pin_code: Optional[str] = None
    address_line: Optional[str] = None
    phone_number: Optional[str] = None
    logo_url: Optional[str] = None
    images: List[str] = Field(default_factory=list)
    operating_hours: Dict[str, Any] = Field(default_factory=dict)
    published_meal_plans_count: int = 0
    min_plan_price_paise: Optional[int] = None


class PublicHotelDetailResponse(PublicHotelSummary):
    email: Optional[str] = None
    meal_plans: List[MealPlanResponse] = Field(default_factory=list)
    food_options: List[PublicFoodOptionSummary] = Field(default_factory=list)
