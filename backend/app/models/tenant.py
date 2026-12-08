import enum
import uuid
from datetime import date, datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    event,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, utcnow


class PlanType(str, enum.Enum):
    WEEKLY = "WEEKLY"
    MONTHLY = "MONTHLY"
    CUSTOM = "CUSTOM"


class BillingModel(str, enum.Enum):
    FIXED_CREDIT = "FIXED_CREDIT"
    CALENDAR_BASED = "CALENDAR_BASED"


class CreditExpiryPolicy(str, enum.Enum):
    EXPIRE_ON_END = "EXPIRE_ON_END"
    EXPIRE_AFTER_GRACE_DAYS = "EXPIRE_AFTER_GRACE_DAYS"
    CARRY_FORWARD_LIMITED = "CARRY_FORWARD_LIMITED"


class RolloverPolicy(str, enum.Enum):
    NO_ROLLOVER = "NO_ROLLOVER"
    PARTIAL_ROLLOVER = "PARTIAL_ROLLOVER"
    FULL_ROLLOVER = "FULL_ROLLOVER"


class MealSelectionPolicy(str, enum.Enum):
    DAILY_SELECTION = "DAILY_SELECTION"
    WEEKLY_SELECTION = "WEEKLY_SELECTION"
    FIXED_HOTEL_MENU = "FIXED_HOTEL_MENU"
    HYBRID_SELECTION = "HYBRID_SELECTION"


class MealSelectionStatus(str, enum.Enum):
    SELECTED = "SELECTED"
    CANCELLED = "CANCELLED"


class SubscriptionStatus(str, enum.Enum):
    PENDING_PAYMENT = "PENDING_PAYMENT"
    ACTIVE = "ACTIVE"
    EXPIRED = "EXPIRED"
    CANCELLED = "CANCELLED"
    SUSPENDED = "SUSPENDED"
    REFUNDED = "REFUNDED"


class PaymentOrderStatus(str, enum.Enum):
    CREATED = "CREATED"
    ATTEMPTED = "ATTEMPTED"
    PAID = "PAID"
    FAILED = "FAILED"
    REFUNDED = "REFUNDED"


class PaymentStatus(str, enum.Enum):
    CAPTURED = "CAPTURED"
    FAILED = "FAILED"
    RECORDED_OFFLINE = "RECORDED_OFFLINE"
    PAID = "PAID"


class RefundStatus(str, enum.Enum):
    PROCESSED = "PROCESSED"
    FAILED = "FAILED"


class CreditTransactionType(str, enum.Enum):
    INITIAL_CREDIT = "INITIAL_CREDIT"
    MEAL_CONSUMED = "MEAL_CONSUMED"
    MEAL_CANCELLED = "MEAL_CANCELLED"
    HOTEL_CLOSED = "HOTEL_CLOSED"
    ADMIN_ADJUSTMENT = "ADMIN_ADJUSTMENT"
    REFUND_ADJUSTMENT = "REFUND_ADJUSTMENT"
    EXPIRY = "EXPIRY"


class CreditAccountStatus(str, enum.Enum):
    ACTIVE = "ACTIVE"
    EXPIRED = "EXPIRED"
    CLOSED = "CLOSED"
    REFUNDED = "REFUNDED"


class MealReservationStatus(str, enum.Enum):
    RESERVED = "RESERVED"
    CONSUMED = "CONSUMED"
    CANCELLED = "CANCELLED"
    HOTEL_CLOSED = "HOTEL_CLOSED"


DEFAULT_MEAL_TYPES = [
    ("BREAKFAST", "Breakfast", "07:30", "10:00", 1),
    ("LUNCH", "Lunch", "12:00", "14:30", 2),
    ("EVENING_SNACKS", "Evening Snacks", "16:30", "18:30", 3),
    ("DINNER", "Dinner", "19:30", "22:00", 4),
]


class MealTypeConfig(Base, TimestampMixin):
    """Hotel-scoped meal types (standard defaults plus custom meal types)."""
    __tablename__ = "meal_types"
    __table_args__ = (
        UniqueConstraint("hotel_id", "code", name="uq_meal_types_hotel_code"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    hotel_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hotels.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    code: Mapped[str] = mapped_column(String(48), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    default_start_time: Mapped[Optional[str]] = mapped_column(String(8), nullable=True)
    default_end_time: Mapped[Optional[str]] = mapped_column(String(8), nullable=True)
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class FoodItem(Base, TimestampMixin):
    """Tenant-scoped food item catalog managed by hotel owners and managers."""
    __tablename__ = "food_items"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    hotel_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hotels.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    image_url: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)
    price_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_vegetarian: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    availability_notes: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    available_meal_types: Mapped[List[str]] = mapped_column(JSON, nullable=False, default=list)
    is_archived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)


class MealPlan(Base, TimestampMixin):
    """Tenant-scoped meal subscription plan published by a partner hotel."""
    __tablename__ = "meal_plans"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    hotel_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hotels.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    price_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    plan_type: Mapped[PlanType] = mapped_column(
        Enum(PlanType, name="plan_type", native_enum=False, length=32),
        nullable=False,
        default=PlanType.MONTHLY,
    )
    billing_model: Mapped[BillingModel] = mapped_column(
        Enum(BillingModel, name="billing_model", native_enum=False, length=32),
        nullable=False,
        default=BillingModel.FIXED_CREDIT,
    )
    included_meal_types: Mapped[List[str]] = mapped_column(
        JSON,
        nullable=False,
        default=lambda: ["LUNCH", "DINNER"],
    )
    included_credits: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, default=60)
    eligible_days: Mapped[List[str]] = mapped_column(
        JSON,
        nullable=False,
        default=lambda: [
            "monday",
            "tuesday",
            "wednesday",
            "thursday",
            "friday",
            "saturday",
            "sunday",
        ],
    )
    duration_days: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    meals_per_day: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    credit_expiry_policy: Mapped[CreditExpiryPolicy] = mapped_column(
        Enum(CreditExpiryPolicy, name="credit_expiry_policy", native_enum=False, length=32),
        nullable=False,
        default=CreditExpiryPolicy.EXPIRE_ON_END,
    )
    credit_grace_days: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rollover_policy: Mapped[RolloverPolicy] = mapped_column(
        Enum(RolloverPolicy, name="rollover_policy", native_enum=False, length=32),
        nullable=False,
        default=RolloverPolicy.NO_ROLLOVER,
    )
    max_rollover_credits: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cancellation_deadline_hours: Mapped[int] = mapped_column(Integer, nullable=False, default=4)
    meal_selection_policy: Mapped[MealSelectionPolicy] = mapped_column(
        Enum(MealSelectionPolicy, name="meal_selection_policy", native_enum=False, length=32),
        nullable=False,
        default=MealSelectionPolicy.DAILY_SELECTION,
    )
    is_published: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class DailyMenu(Base, TimestampMixin):
    """Tenant-scoped daily dining menu published by a hotel."""
    __tablename__ = "menus"
    __table_args__ = (
        UniqueConstraint("hotel_id", "menu_date", "meal_type", name="uq_menus_hotel_date_meal_type"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    hotel_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hotels.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    meal_type_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("meal_types.id", ondelete="SET NULL"),
        nullable=True,
    )
    menu_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    meal_type: Mapped[str] = mapped_column(String(48), nullable=False)
    title: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    items_summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_published: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    published_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    selection_deadline: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    customization_config: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    menu_items: Mapped[List["MenuItem"]] = relationship(
        "MenuItem",
        back_populates="menu",
        cascade="all, delete-orphan",
        order_by="MenuItem.sort_order.asc()",
    )


class MenuItem(Base, TimestampMixin):
    """
    Menu line-item linking a FoodItem to a DailyMenu with immutable snapshot fields
    so past published menus preserve historical accuracy even if the catalog item changes.
    """
    __tablename__ = "menu_items"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    hotel_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hotels.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    menu_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("menus.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    food_item_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("food_items.id", ondelete="SET NULL"),
        nullable=True,
    )
    # Historical snapshots
    item_name: Mapped[str] = mapped_column(String(150), nullable=False)
    item_description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    price_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_vegetarian: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    image_url: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)

    # Slot-specific availability & optional customization
    is_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    max_portions: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    portions_remaining: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    customization_options: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    menu: Mapped["DailyMenu"] = relationship("DailyMenu", back_populates="menu_items")


class MealSelection(Base, TimestampMixin):
    """Preparation model for student meal selections with availability and policy enforcement."""
    __tablename__ = "meal_selections"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    hotel_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hotels.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    student_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    subscription_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("subscriptions.id", ondelete="SET NULL"),
        nullable=True,
    )
    menu_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("menus.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    menu_item_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("menu_items.id", ondelete="SET NULL"),
        nullable=True,
    )
    selection_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    meal_type: Mapped[str] = mapped_column(String(48), nullable=False)
    selection_mode: Mapped[MealSelectionPolicy] = mapped_column(
        Enum(MealSelectionPolicy, name="meal_selection_policy", native_enum=False, length=32),
        nullable=False,
        default=MealSelectionPolicy.DAILY_SELECTION,
    )
    selected_customizations: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    status: Mapped[MealSelectionStatus] = mapped_column(
        Enum(MealSelectionStatus, name="meal_selection_status", native_enum=False, length=32),
        nullable=False,
        default=MealSelectionStatus.SELECTED,
    )


class Subscription(Base, TimestampMixin):
    """Tenant-scoped student meal subscription at a specific hotel."""
    __tablename__ = "subscriptions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    hotel_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hotels.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    student_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    meal_plan_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("meal_plans.id", ondelete="CASCADE"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=SubscriptionStatus.PENDING_PAYMENT.value,
        index=True,
    )
    total_credits: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    meals_remaining: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    credits_issued: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    credits_issued_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="INR")
    plan_snapshot: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    activated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    cancellation_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class PaymentOrder(Base, TimestampMixin):
    """Server-side payment provider order linked to a subscription purchase."""
    __tablename__ = "payment_orders"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    hotel_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hotels.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    subscription_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("subscriptions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    student_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False, default="RAZORPAY")
    provider_order_id: Mapped[str] = mapped_column(String(120), unique=True, index=True, nullable=False)
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="INR")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default=PaymentOrderStatus.CREATED.value)
    receipt: Mapped[str] = mapped_column(String(120), nullable=False)
    notes: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)


class AttendanceRecord(Base):
    """Tenant-scoped meal scan attendance record linked atomically to permanent hotel QR & credit deduction."""
    __tablename__ = "attendance_records"
    __table_args__ = (
        UniqueConstraint("subscription_id", "service_date", "meal_type", name="uq_attendance_sub_date_meal"),
        UniqueConstraint("student_user_id", "idempotency_key", name="uq_attendance_student_idempotency"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    hotel_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hotels.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    subscription_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("subscriptions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    student_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    service_date: Mapped[date] = mapped_column(Date, nullable=False, default=date.today, index=True)
    meal_type: Mapped[str] = mapped_column(String(32), nullable=False)
    qr_code_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hotel_qr_codes.id", ondelete="SET NULL"),
        nullable=True,
    )
    credit_transaction_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("credit_transactions.id", ondelete="SET NULL"),
        nullable=True,
    )
    idempotency_key: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="CHECKED_IN")
    scanned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class HotelQrCode(Base):
    """
    Permanent opaque QR identifier for an approved hotel (one active permanent QR per hotel).
    Supports manual owner revocation and replacement while preserving historical audit trail.
    """
    __tablename__ = "hotel_qr_codes"
    __table_args__ = (
        Index(
            "uq_hotel_qr_one_active",
            "hotel_id",
            unique=True,
            sqlite_where=text("is_active = 1"),
            postgresql_where=text("is_active IS TRUE"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    hotel_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hotels.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    qr_token: Mapped[str] = mapped_column(String(96), unique=True, nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    created_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    revocation_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class MealServiceControl(Base, TimestampMixin):
    """Hotel owner switch to open or close attendance check-in for a specific date and meal service."""
    __tablename__ = "meal_service_controls"
    __table_args__ = (
        UniqueConstraint("hotel_id", "service_date", "meal_type", name="uq_service_control_hotel_date_meal"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    hotel_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hotels.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    service_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    meal_type: Mapped[str] = mapped_column(String(48), nullable=False)
    is_open: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    updated_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


class PaymentRecord(Base):
    """Immutable append-only payment ledger (captured online, failed attempts, and manual offline payments)."""
    __tablename__ = "payments"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    hotel_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hotels.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    subscription_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("subscriptions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    payment_order_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("payment_orders.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    student_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False, default="RAZORPAY")
    provider_order_id: Mapped[Optional[str]] = mapped_column(String(120), nullable=True, index=True)
    provider_payment_id: Mapped[Optional[str]] = mapped_column(String(120), unique=True, nullable=True, index=True)
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="INR")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default=PaymentStatus.CAPTURED.value)
    payment_method: Mapped[str] = mapped_column(String(32), nullable=False, default="ONLINE")
    is_manual: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    recorded_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reference: Mapped[str] = mapped_column(String(200), nullable=False)
    failure_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class RefundRecord(Base):
    """Immutable refund ledger entry linked to a PaymentRecord and Subscription."""
    __tablename__ = "refunds"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    hotel_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hotels.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    payment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("payments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    subscription_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("subscriptions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False, default="RAZORPAY")
    provider_refund_id: Mapped[Optional[str]] = mapped_column(String(120), unique=True, nullable=True)
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="INR")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default=RefundStatus.PROCESSED.value)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    initiated_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class WebhookEvent(Base):
    """Idempotent webhook processing log preventing duplicate webhook execution."""
    __tablename__ = "webhook_events"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    provider: Mapped[str] = mapped_column(String(32), nullable=False, default="RAZORPAY")
    event_id: Mapped[str] = mapped_column(String(160), unique=True, index=True, nullable=False)
    event_type: Mapped[str] = mapped_column(String(80), nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    hotel_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hotels.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    processing_status: Mapped[str] = mapped_column(String(32), nullable=False, default="PROCESSED")
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    raw_payload: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    processed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class CreditAccount(Base, TimestampMixin):
    """Per-subscription meal credit wallet tracking issued, consumed, reserved, and expired credits."""
    __tablename__ = "credit_accounts"
    __table_args__ = (
        CheckConstraint("current_balance >= 0", name="ck_credit_accounts_non_negative_balance"),
        CheckConstraint("reserved_credits >= 0", name="ck_credit_accounts_non_negative_reserved"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    hotel_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hotels.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    subscription_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("subscriptions.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    student_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    initial_credits: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    current_balance: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    reserved_credits: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rollover_credits: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default=CreditAccountStatus.ACTIVE.value, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    grace_ends_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_reconciled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class CreditTransaction(Base):
    """
    Immutable append-only credit ledger.
    Historical transactions MUST never be modified or deleted.
    """
    __tablename__ = "credit_transactions"
    __table_args__ = (
        UniqueConstraint("account_id", "idempotency_key", name="uq_credit_tx_account_idempotency"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    hotel_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hotels.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("credit_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    balance_after: Mapped[int] = mapped_column(Integer, nullable=False)
    transaction_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    reference_id: Mapped[Optional[str]] = mapped_column(String(160), nullable=True, index=True)
    idempotency_key: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    created_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


@event.listens_for(CreditTransaction, "before_update")
def _prevent_credit_tx_update(mapper, connection, target) -> None:
    raise ValueError("CreditTransaction records are immutable and cannot be updated")


@event.listens_for(CreditTransaction, "before_delete")
def _prevent_credit_tx_delete(mapper, connection, target) -> None:
    raise ValueError("CreditTransaction records are immutable and cannot be deleted")


class MealReservation(Base, TimestampMixin):
    """Tracks scheduled/consumed/cancelled meal slots for credit accounting and expected meal counts."""
    __tablename__ = "meal_reservations"
    __table_args__ = (
        UniqueConstraint("subscription_id", "meal_date", "meal_type", name="uq_meal_res_sub_date_type"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    hotel_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hotels.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    subscription_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("subscriptions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    credit_account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("credit_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    student_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    menu_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("menus.id", ondelete="SET NULL"),
        nullable=True,
    )
    meal_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    meal_type: Mapped[str] = mapped_column(String(48), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default=MealReservationStatus.RESERVED.value, index=True)
    credit_deducted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    consumed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class MealCancellation(Base):
    """
    Immutable record of an approved meal cancellation before hotel-local deadline.
    Unique constraint prevents duplicate cancellations and duplicate credit restorations.
    """
    __tablename__ = "meal_cancellations"
    __table_args__ = (
        UniqueConstraint("subscription_id", "meal_date", "meal_type", name="uq_meal_cancel_sub_date_type"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    hotel_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hotels.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    subscription_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("subscriptions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    credit_account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("credit_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    student_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    meal_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    meal_type: Mapped[str] = mapped_column(String(48), nullable=False)
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    credits_restored: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    credit_transaction_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("credit_transactions.id", ondelete="SET NULL"),
        nullable=True,
    )
    deadline_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    cancelled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class HotelClosure(Base):
    """Records a hotel-declared closure date/meal type for compensation credits."""
    __tablename__ = "hotel_closures"
    __table_args__ = (
        UniqueConstraint("hotel_id", "closure_date", "meal_type", name="uq_hotel_closure_date_meal_type"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    hotel_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hotels.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    closure_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    meal_type: Mapped[str] = mapped_column(String(48), nullable=False, default="ALL")
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    created_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
