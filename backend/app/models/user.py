import uuid
from datetime import datetime
from typing import TYPE_CHECKING, List, Optional
from sqlalchemy import Boolean, DateTime, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.auth import AuthSession, PasswordResetToken
    from app.models.hotel import HotelMembership


class User(Base, TimestampMixin):
    """
    User Account Identity Model.

    In MealPass's multi-tenant architecture, this table represents global account
    identity. Hotel-specific permissions and memberships (Student, Hotel Staff,
    Hotel Manager, Hotel Owner across multiple hotels) are handled via
    HotelMembership relations.
    Platform-level administrators (SUPER_ADMIN) are identified via `is_superuser`.
    """
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        index=True,
    )
    email: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        index=True,
        nullable=False,
    )
    phone_number: Mapped[Optional[str]] = mapped_column(
        String(32),
        unique=True,
        index=True,
        nullable=True,
    )
    hashed_password: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    full_name: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
    )
    email_verified: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
    )
    email_verified_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    is_superuser: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
        comment="Platform-level SUPER_ADMIN permission",
    )
    account_type: Mapped[str] = mapped_column(
        String(32),
        default="STUDENT",
        server_default="STUDENT",
        nullable=False,
    )

    memberships: Mapped[List["HotelMembership"]] = relationship(
        "HotelMembership",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    sessions: Mapped[List["AuthSession"]] = relationship(
        "AuthSession",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    password_reset_tokens: Mapped[List["PasswordResetToken"]] = relationship(
        "PasswordResetToken",
        back_populates="user",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<User id={self.id} email={self.email} is_superuser={self.is_superuser}>"
