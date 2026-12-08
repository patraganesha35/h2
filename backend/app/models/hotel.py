import enum
import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any, Dict, List, Optional
from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, TimestampMixin, utcnow

if TYPE_CHECKING:
    from app.models.user import User


class HotelRole(str, enum.Enum):
    """Hotel-scoped membership roles."""
    HOTEL_OWNER = "HOTEL_OWNER"
    HOTEL_MANAGER = "HOTEL_MANAGER"
    HOTEL_STAFF = "HOTEL_STAFF"
    STUDENT = "STUDENT"


class HotelStatus(str, enum.Enum):
    """Platform onboarding and lifecycle status for partner hotels."""
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    SUSPENDED = "SUSPENDED"


class InvitationStatus(str, enum.Enum):
    PENDING = "PENDING"
    ACCEPTED = "ACCEPTED"
    REVOKED = "REVOKED"


def default_operating_hours() -> Dict[str, Any]:
    return {
        day: {"open": "07:30", "close": "22:00", "is_closed": False}
        for day in [
            "monday",
            "tuesday",
            "wednesday",
            "thursday",
            "friday",
            "saturday",
            "sunday",
        ]
    }


def default_meal_service_windows() -> Dict[str, Any]:
    return {
        "BREAKFAST": {"service_start": "08:00", "service_end": "10:00", "deadline_hours_before": 3},
        "LUNCH": {"service_start": "13:00", "service_end": "14:30", "deadline_hours_before": 3},
        "EVENING_SNACKS": {"service_start": "17:00", "service_end": "18:30", "deadline_hours_before": 2},
        "DINNER": {"service_start": "20:00", "service_end": "22:00", "deadline_hours_before": 3},
    }


def default_hotel_settings() -> Dict[str, Any]:
    return {
        "auto_accept_subscribers": True,
        "payout_account_label": "",
        "payout_upi_or_bank": "",
        "notifications_enabled": True,
        "timezone": "Asia/Kolkata",
        "meal_service_windows": default_meal_service_windows(),
        "default_credit_expiry_policy": "EXPIRE_ON_END",
        "default_credit_grace_days": 0,
        "default_rollover_policy": "NO_ROLLOVER",
        "default_max_rollover_credits": 0,
        "service_days": [
            "monday",
            "tuesday",
            "wednesday",
            "thursday",
            "friday",
            "saturday",
            "sunday",
        ],
        "min_subscription_validity_days": 1,
        "max_subscription_validity_days": 365,
    }


class Hotel(Base, TimestampMixin):
    """Partner dining hall / mess / hotel tenant."""
    __tablename__ = "hotels"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(120), unique=True, index=True, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Owner details collected during onboarding
    owner_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    owner_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    owner_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    owner_phone: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)

    # Hotel contact & address
    phone_number: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    address_line: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    city: Mapped[Optional[str]] = mapped_column(String(120), index=True, nullable=True)
    state: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    pin_code: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)

    # Branding, operating hours, and owner-only settings
    logo_url: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)
    images: Mapped[List[str]] = mapped_column(JSON, nullable=False, default=list)
    operating_hours: Mapped[Dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
        default=default_operating_hours,
    )
    settings: Mapped[Dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
        default=default_hotel_settings,
    )

    # Governance status
    status: Mapped[HotelStatus] = mapped_column(
        Enum(HotelStatus, name="hotel_status", native_enum=False, length=32),
        nullable=False,
        default=HotelStatus.PENDING,
        index=True,
    )
    rejection_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    memberships: Mapped[List["HotelMembership"]] = relationship(
        "HotelMembership",
        back_populates="hotel",
        cascade="all, delete-orphan",
    )

    @property
    def is_publicly_bookable(self) -> bool:
        return self.is_active and self.status == HotelStatus.APPROVED

    def __repr__(self) -> str:
        return f"<Hotel id={self.id} slug={self.slug} status={self.status.value}>"


class HotelMembership(Base, TimestampMixin):
    """Associates a global User with a Hotel under a specific hotel-scoped role."""
    __tablename__ = "hotel_memberships"
    __table_args__ = (
        UniqueConstraint("user_id", "hotel_id", name="uq_hotel_memberships_user_hotel"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    hotel_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hotels.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role: Mapped[HotelRole] = mapped_column(
        Enum(HotelRole, name="hotel_role", native_enum=False, length=32),
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    user: Mapped["User"] = relationship("User", back_populates="memberships")
    hotel: Mapped["Hotel"] = relationship("Hotel", back_populates="memberships")

    def __repr__(self) -> str:
        return f"<HotelMembership user_id={self.user_id} hotel_id={self.hotel_id} role={self.role.value}>"


class HotelInvitation(Base, TimestampMixin):
    """Tracks owner-issued staff/manager invitations for a hotel."""
    __tablename__ = "hotel_invitations"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        index=True,
    )
    hotel_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hotels.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    invited_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    email: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    role: Mapped[HotelRole] = mapped_column(
        Enum(HotelRole, name="hotel_role", native_enum=False, length=32),
        nullable=False,
    )
    status: Mapped[InvitationStatus] = mapped_column(
        Enum(InvitationStatus, name="invitation_status", native_enum=False, length=32),
        nullable=False,
        default=InvitationStatus.PENDING,
    )
    accepted_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


class AuditLog(Base):
    """Immutable audit log for hotel-scoped and platform governance events."""
    __tablename__ = "audit_logs"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        index=True,
    )
    hotel_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hotels.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    actor_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    action: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    resource_type: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    details: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        nullable=False,
        index=True,
    )
