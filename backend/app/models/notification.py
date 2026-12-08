import enum
import uuid
from datetime import datetime
from typing import Any, Dict, Optional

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


class NotificationEventType(str, enum.Enum):
    ACCOUNT_REGISTRATION = "ACCOUNT_REGISTRATION"
    SUBSCRIPTION_PURCHASE = "SUBSCRIPTION_PURCHASE"
    PAYMENT_CONFIRMATION = "PAYMENT_CONFIRMATION"
    SUBSCRIPTION_EXPIRY_REMINDER = "SUBSCRIPTION_EXPIRY_REMINDER"
    MEAL_CANCELLATION = "MEAL_CANCELLATION"
    CREDIT_RESTORATION = "CREDIT_RESTORATION"
    SUCCESSFUL_ATTENDANCE = "SUCCESSFUL_ATTENDANCE"
    WEEKLY_MENU_PUBLICATION = "WEEKLY_MENU_PUBLICATION"
    HOTEL_CLOSURE = "HOTEL_CLOSURE"
    SUBSCRIPTION_RENEWAL = "SUBSCRIPTION_RENEWAL"
    DAILY_PREP_SUMMARY = "DAILY_PREP_SUMMARY"
    MONTHLY_REPORT_READY = "MONTHLY_REPORT_READY"


class NotificationChannel(str, enum.Enum):
    IN_APP = "IN_APP"
    EMAIL = "EMAIL"
    PUSH = "PUSH"
    WHATSAPP = "WHATSAPP"  # Reserved optional channel


class DeliveryStatus(str, enum.Enum):
    PENDING = "PENDING"
    RETRYING = "RETRYING"
    SENT = "SENT"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"


class JobRunStatus(str, enum.Enum):
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    RETRYING = "RETRYING"
    FAILED = "FAILED"


class Notification(Base, TimestampMixin):
    """Persistent in-app notification & event record with duplicate prevention key."""
    __tablename__ = "notifications"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    hotel_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hotels.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    payload: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    read_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    dedup_key: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, unique=True, index=True)


class NotificationDelivery(Base, TimestampMixin):
    """Channel-level delivery tracker with retries, error logging, and scheduling."""
    __tablename__ = "notification_deliveries"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    notification_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("notifications.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    channel: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    recipient_address: Mapped[Optional[str]] = mapped_column(String(320), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default=DeliveryStatus.PENDING.value, index=True)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    scheduled_for: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    next_retry_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class PushSubscription(Base, TimestampMixin):
    """Browser Web Push subscription bound to a MealPass user."""
    __tablename__ = "push_subscriptions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    endpoint: Mapped[str] = mapped_column(String(1024), nullable=False, unique=True)
    p256dh_key: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    auth_key: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    user_agent: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class BackgroundJobRun(Base, TimestampMixin):
    """Execution audit, retry count, error log, and duplicate-prevention table for scheduled jobs."""
    __tablename__ = "background_job_runs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    job_name: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    job_key: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, unique=True, index=True)
    hotel_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hotels.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False, default=JobRunStatus.RUNNING.value, index=True)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    result_summary: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class GeneratedReport(Base, TimestampMixin):
    """Persisted monthly analytical report snapshot generated by automation jobs."""
    __tablename__ = "generated_reports"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    hotel_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("hotels.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    report_month: Mapped[str] = mapped_column(String(7), nullable=False, index=True)
    report_type: Mapped[str] = mapped_column(String(48), nullable=False, default="MONTHLY_SUMMARY")
    summary_payload: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    generated_by_job_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("background_job_runs.id", ondelete="SET NULL"),
        nullable=True,
    )
