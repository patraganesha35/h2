import enum
import uuid
from datetime import datetime
from typing import List, Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class PlatformPlanCode(str, enum.Enum):
    FREE = "FREE"
    BASIC = "BASIC"
    GROWTH = "GROWTH"
    BUSINESS = "BUSINESS"
    ENTERPRISE = "ENTERPRISE"


class PlatformBillingCycle(str, enum.Enum):
    MONTHLY = "MONTHLY"
    ANNUAL = "ANNUAL"


class HotelPlatformSubStatus(str, enum.Enum):
    ACTIVE = "ACTIVE"
    TRIALING = "TRIALING"
    PAST_DUE = "PAST_DUE"
    CANCELLED = "CANCELLED"
    EXPIRED = "EXPIRED"


class PlatformInvoiceStatus(str, enum.Enum):
    PAID = "PAID"
    FAILED = "FAILED"
    REFUNDED = "REFUNDED"


DEFAULT_PLATFORM_PLANS = [
    {
        "code": PlatformPlanCode.FREE.value,
        "name": "Free Starter",
        "description": "Entry tier for small campus messes onboarding onto MealPass.",
        "monthly_price_paise": 0,
        "annual_price_paise": 0,
        "max_students": 50,
        "max_staff": 2,
        "max_meal_plans": 2,
        "features": ["Permanent Hotel QR", "Up to 50 active students", "Basic attendance"],
        "sort_order": 1,
    },
    {
        "code": PlatformPlanCode.BASIC.value,
        "name": "Basic Dining",
        "description": "Essential subscription & menu management for growing campus kitchens.",
        "monthly_price_paise": 149900,
        "annual_price_paise": 1499000,
        "max_students": 200,
        "max_staff": 5,
        "max_meal_plans": 5,
        "features": ["Up to 200 students", "Razorpay & offline ledger", "CSV attendance export"],
        "sort_order": 2,
    },
    {
        "code": PlatformPlanCode.GROWTH.value,
        "name": "Growth Mess",
        "description": "Full automation, weekly menus, credit ledger & analytics for busy hostels.",
        "monthly_price_paise": 399900,
        "annual_price_paise": 3999000,
        "max_students": 750,
        "max_staff": 15,
        "max_meal_plans": 15,
        "features": ["Up to 750 students", "Automated expiry reminders", "Full SaaS reports"],
        "sort_order": 3,
    },
    {
        "code": PlatformPlanCode.BUSINESS.value,
        "name": "Business Campus",
        "description": "High-volume dining halls with multi-manager RBAC and Excel/CSV exports.",
        "monthly_price_paise": 799900,
        "annual_price_paise": 7999000,
        "max_students": 2500,
        "max_staff": 40,
        "max_meal_plans": 40,
        "features": ["Up to 2,500 students", "Priority email/push alerts", "Custom meal types"],
        "sort_order": 4,
    },
    {
        "code": PlatformPlanCode.ENTERPRISE.value,
        "name": "Enterprise Chain",
        "description": "Unlimited campus kitchens, dedicated SLA, and platform audit governance.",
        "monthly_price_paise": 1999900,
        "annual_price_paise": 19999000,
        "max_students": 50000,
        "max_staff": 250,
        "max_meal_plans": 200,
        "features": ["Unlimited dining capacity", "Dedicated onboarding", "Full audit suite"],
        "sort_order": 5,
    },
]


class PlatformPlan(Base, TimestampMixin):
    """MealPass SaaS billing plans sold to partner hotels (isolated from student meal_plans)."""
    __tablename__ = "platform_plans"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    code: Mapped[str] = mapped_column(String(32), nullable=False, unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    monthly_price_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    annual_price_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_students: Mapped[int] = mapped_column(Integer, nullable=False, default=50)
    max_staff: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    max_meal_plans: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    features: Mapped[List[str]] = mapped_column(JSON, nullable=False, default=list)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class HotelPlatformSubscription(Base, TimestampMixin):
    """Partner hotel's SaaS subscription to MealPass platform (strictly separate from student subscriptions)."""
    __tablename__ = "hotel_platform_subscriptions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    hotel_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hotels.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    platform_plan_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("platform_plans.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    billing_cycle: Mapped[str] = mapped_column(
        String(24), nullable=False, default=PlatformBillingCycle.MONTHLY.value
    )
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=HotelPlatformSubStatus.ACTIVE.value, index=True
    )
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    auto_renew: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    assigned_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


class PlatformInvoicePayment(Base, TimestampMixin):
    """Immutable MealPass SaaS billing ledger paid by hotels (strictly separate from student payments)."""
    __tablename__ = "platform_invoice_payments"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    hotel_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hotels.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    hotel_platform_subscription_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hotel_platform_subscriptions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="INR")
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=PlatformInvoiceStatus.PAID.value, index=True
    )
    payment_method: Mapped[str] = mapped_column(String(32), nullable=False, default="INVOICE")
    reference: Mapped[str] = mapped_column(String(200), nullable=False)
    recorded_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    paid_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
