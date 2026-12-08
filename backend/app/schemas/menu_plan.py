import re
from datetime import date, datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from app.models.tenant import (
    BillingModel,
    CreditExpiryPolicy,
    MealSelectionPolicy,
    MealSelectionStatus,
    PlanType,
    RolloverPolicy,
)

_TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
_CODE_RE = re.compile(r"^[A-Z0-9_]{2,48}$")
_VALID_WEEKDAYS = {
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
}


class MealTypeCreateRequest(BaseModel):
    code: str = Field(..., min_length=2, max_length=48)
    name: str = Field(..., min_length=2, max_length=100)
    default_start_time: Optional[str] = None
    default_end_time: Optional[str] = None
    display_order: int = Field(default=10, ge=0, le=1000)

    @field_validator("code")
    @classmethod
    def normalize_code(cls, v: str) -> str:
        cleaned = re.sub(r"[^A-Z0-9]+", "_", v.strip().upper()).strip("_")
        if not _CODE_RE.match(cleaned):
            raise ValueError("Meal type code must be 2-48 alphanumeric/underscore characters")
        return cleaned

    @field_validator("default_start_time", "default_end_time")
    @classmethod
    def validate_time(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not v.strip():
            return None
        if not _TIME_RE.match(v.strip()):
            raise ValueError("Time must be in 24-hour HH:MM format")
        return v.strip()


class MealTypeUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=100)
    default_start_time: Optional[str] = None
    default_end_time: Optional[str] = None
    display_order: Optional[int] = Field(default=None, ge=0, le=1000)
    is_active: Optional[bool] = None

    @field_validator("default_start_time", "default_end_time")
    @classmethod
    def validate_time(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not v.strip():
            return None
        if not _TIME_RE.match(v.strip()):
            raise ValueError("Time must be in 24-hour HH:MM format")
        return v.strip()


class MealTypeResponse(BaseModel):
    id: UUID
    hotel_id: UUID
    code: str
    name: str
    is_default: bool
    default_start_time: Optional[str] = None
    default_end_time: Optional[str] = None
    display_order: int
    is_active: bool


class FoodItemCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    description: Optional[str] = Field(default=None, max_length=2000)
    image_url: Optional[str] = Field(default=None, max_length=1024)
    price_paise: int = Field(default=0, ge=0)
    is_vegetarian: bool = True
    is_available: bool = True
    availability_notes: Optional[str] = Field(default=None, max_length=255)
    available_meal_types: List[str] = Field(default_factory=list)

    @field_validator("available_meal_types")
    @classmethod
    def normalize_meal_types(cls, v: List[str]) -> List[str]:
        return [item.strip().upper() for item in v if item.strip()]


class FoodItemUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    description: Optional[str] = Field(default=None, max_length=2000)
    image_url: Optional[str] = Field(default=None, max_length=1024)
    price_paise: Optional[int] = Field(default=None, ge=0)
    is_vegetarian: Optional[bool] = None
    is_available: Optional[bool] = None
    availability_notes: Optional[str] = Field(default=None, max_length=255)
    available_meal_types: Optional[List[str]] = None

    @field_validator("available_meal_types")
    @classmethod
    def normalize_meal_types(cls, v: Optional[List[str]]) -> Optional[List[str]]:
        if v is None:
            return None
        return [item.strip().upper() for item in v if item.strip()]


class FoodItemResponse(BaseModel):
    id: UUID
    hotel_id: UUID
    name: str
    description: Optional[str] = None
    image_url: Optional[str] = None
    price_paise: int
    is_vegetarian: bool
    is_available: bool
    availability_notes: Optional[str] = None
    available_meal_types: List[str] = Field(default_factory=list)
    is_archived: bool
    created_at: datetime
    updated_at: datetime


class ImageUploadResponse(BaseModel):
    image_url: str
    filename: str
    content_type: str
    size_bytes: int


class CustomizationOptionSchema(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    choices: List[str] = Field(..., min_length=1, max_length=20)
    required: bool = False
    max_select: int = Field(default=1, ge=1, le=5)


class MenuItemInputSchema(BaseModel):
    food_item_id: UUID
    is_available: bool = True
    max_portions: Optional[int] = Field(default=None, ge=1, le=5000)
    customization_options: List[CustomizationOptionSchema] = Field(default_factory=list)
    sort_order: int = Field(default=0, ge=0)


class MenuItemResponse(BaseModel):
    id: UUID
    hotel_id: UUID
    menu_id: UUID
    food_item_id: Optional[UUID] = None
    item_name: str
    item_description: Optional[str] = None
    price_paise: int
    is_vegetarian: bool
    image_url: Optional[str] = None
    is_available: bool
    max_portions: Optional[int] = None
    portions_remaining: Optional[int] = None
    customization_options: List[Dict[str, Any]] = Field(default_factory=list)
    sort_order: int


class DailyMenuUpsertRequest(BaseModel):
    menu_date: date
    meal_type: str = Field(..., min_length=2, max_length=48)
    title: Optional[str] = Field(default=None, max_length=150)
    notes: Optional[str] = Field(default=None, max_length=1500)
    is_published: bool = True
    selection_deadline: Optional[datetime] = None
    customization_config: Dict[str, Any] = Field(default_factory=dict)
    items: List[MenuItemInputSchema] = Field(..., min_length=1)

    @field_validator("meal_type")
    @classmethod
    def clean_meal_type(cls, v: str) -> str:
        return re.sub(r"[^A-Z0-9]+", "_", v.strip().upper()).strip("_")


class WeeklyMenuDaySlotRequest(BaseModel):
    day_offset: int = Field(..., ge=0, le=6)
    meal_type: str = Field(..., min_length=2, max_length=48)
    title: Optional[str] = Field(default=None, max_length=150)
    notes: Optional[str] = Field(default=None, max_length=1500)
    is_published: bool = True
    items: List[MenuItemInputSchema] = Field(..., min_length=1)

    @field_validator("meal_type")
    @classmethod
    def clean_meal_type(cls, v: str) -> str:
        return re.sub(r"[^A-Z0-9]+", "_", v.strip().upper()).strip("_")


class WeeklyMenuCreateRequest(BaseModel):
    start_date: date
    slots: List[WeeklyMenuDaySlotRequest] = Field(..., min_length=1, max_length=42)


class DailyMenuDetailResponse(BaseModel):
    id: UUID
    hotel_id: UUID
    meal_type_id: Optional[UUID] = None
    menu_date: date
    meal_type: str
    title: Optional[str] = None
    items_summary: str
    notes: Optional[str] = None
    is_published: bool
    published_at: Optional[datetime] = None
    selection_deadline: Optional[datetime] = None
    customization_config: Dict[str, Any] = Field(default_factory=dict)
    is_active: bool
    is_locked: bool
    items: List[MenuItemResponse] = Field(default_factory=list)
    created_at: datetime


class MealPlanCreateV4Request(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    description: str = Field(..., min_length=5, max_length=2000)
    price_paise: int = Field(..., gt=0)
    plan_type: PlanType = PlanType.MONTHLY
    billing_model: BillingModel = BillingModel.FIXED_CREDIT
    included_meal_types: List[str] = Field(..., min_length=1)
    included_credits: Optional[int] = Field(default=None, ge=1)
    eligible_days: List[str] = Field(default_factory=list)
    duration_days: int = Field(..., ge=1, le=365)
    meals_per_day: int = Field(default=2, ge=1, le=6)
    credit_expiry_policy: CreditExpiryPolicy = CreditExpiryPolicy.EXPIRE_ON_END
    credit_grace_days: int = Field(default=0, ge=0, le=90)
    rollover_policy: RolloverPolicy = RolloverPolicy.NO_ROLLOVER
    max_rollover_credits: int = Field(default=0, ge=0, le=500)
    cancellation_deadline_hours: int = Field(default=4, ge=0, le=168)
    meal_selection_policy: MealSelectionPolicy = MealSelectionPolicy.DAILY_SELECTION
    is_published: bool = True

    @field_validator("included_meal_types")
    @classmethod
    def clean_meal_types(cls, v: List[str]) -> List[str]:
        cleaned = list(dict.fromkeys(m.strip().upper() for m in v if m.strip()))
        if not cleaned:
            raise ValueError("At least one included meal type is required")
        return cleaned

    @field_validator("eligible_days")
    @classmethod
    def clean_days(cls, v: List[str]) -> List[str]:
        cleaned: List[str] = []
        for day in v:
            norm = day.strip().lower()
            if norm not in _VALID_WEEKDAYS:
                raise ValueError(f"Invalid weekday: {day}")
            if norm not in cleaned:
                cleaned.append(norm)
        return cleaned

    @model_validator(mode="after")
    def validate_plan_rules(self) -> "MealPlanCreateV4Request":
        if self.plan_type == PlanType.WEEKLY and not (5 <= self.duration_days <= 7):
            raise ValueError("Weekly plans must have a subscription validity of 5 to 7 days")
        if self.plan_type == PlanType.MONTHLY and not (28 <= self.duration_days <= 31):
            raise ValueError("Monthly plans must have a subscription validity of 28 to 31 days")

        if self.billing_model == BillingModel.FIXED_CREDIT:
            if not self.included_credits or self.included_credits < 1:
                raise ValueError("Fixed-credit plans must specify included_credits >= 1")
            if not self.eligible_days:
                self.eligible_days = [
                    "monday",
                    "tuesday",
                    "wednesday",
                    "thursday",
                    "friday",
                    "saturday",
                    "sunday",
                ]
        elif self.billing_model == BillingModel.CALENDAR_BASED:
            if not self.eligible_days:
                raise ValueError("Calendar-based plans must specify at least one eligible service day")

        if self.credit_expiry_policy == CreditExpiryPolicy.EXPIRE_ON_END and self.credit_grace_days != 0:
            raise ValueError("credit_grace_days must be 0 when credit_expiry_policy is EXPIRE_ON_END")
        if self.credit_expiry_policy == CreditExpiryPolicy.EXPIRE_AFTER_GRACE_DAYS and self.credit_grace_days < 1:
            raise ValueError("credit_grace_days must be >= 1 when credit_expiry_policy is EXPIRE_AFTER_GRACE_DAYS")

        if self.rollover_policy == RolloverPolicy.NO_ROLLOVER and self.max_rollover_credits != 0:
            raise ValueError("max_rollover_credits must be 0 when rollover_policy is NO_ROLLOVER")
        if self.rollover_policy == RolloverPolicy.PARTIAL_ROLLOVER and self.max_rollover_credits < 1:
            raise ValueError("max_rollover_credits must be >= 1 when rollover_policy is PARTIAL_ROLLOVER")

        return self


class MealPlanV4Response(BaseModel):
    id: UUID
    hotel_id: UUID
    name: str
    description: Optional[str] = None
    price_paise: int
    plan_type: PlanType
    billing_model: BillingModel
    included_meal_types: List[str]
    included_credits: Optional[int] = None
    eligible_days: List[str]
    duration_days: int
    meals_per_day: int
    credit_expiry_policy: CreditExpiryPolicy
    credit_grace_days: int
    rollover_policy: RolloverPolicy
    max_rollover_credits: int
    cancellation_deadline_hours: int
    meal_selection_policy: MealSelectionPolicy
    is_published: bool
    is_active: bool
    created_at: datetime


class MealSelectionCreateRequest(BaseModel):
    menu_id: UUID
    menu_item_id: Optional[UUID] = None
    selection_mode: MealSelectionPolicy = MealSelectionPolicy.DAILY_SELECTION
    selected_customizations: Dict[str, Any] = Field(default_factory=dict)
    subscription_id: Optional[UUID] = None


class MealSelectionResponse(BaseModel):
    id: UUID
    hotel_id: UUID
    student_user_id: UUID
    subscription_id: Optional[UUID] = None
    menu_id: UUID
    menu_item_id: Optional[UUID] = None
    selection_date: date
    meal_type: str
    selection_mode: MealSelectionPolicy
    selected_customizations: Dict[str, Any]
    status: MealSelectionStatus
    created_at: datetime
