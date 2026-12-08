from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class NotificationDeliveryResponse(BaseModel):
    id: UUID
    notification_id: UUID
    channel: str
    recipient_address: Optional[str] = None
    status: str
    attempt_count: int
    max_attempts: int
    scheduled_for: datetime
    next_retry_at: Optional[datetime] = None
    sent_at: Optional[datetime] = None
    last_error: Optional[str] = None
    created_at: datetime


class NotificationResponse(BaseModel):
    id: UUID
    user_id: UUID
    hotel_id: Optional[UUID] = None
    event_type: str
    title: str
    body: str
    payload: Dict[str, Any] = Field(default_factory=dict)
    is_read: bool
    read_at: Optional[datetime] = None
    created_at: datetime
    deliveries: List[NotificationDeliveryResponse] = Field(default_factory=list)


class NotificationListResponse(BaseModel):
    items: List[NotificationResponse]
    total: int
    unread_count: int
    page: int
    page_size: int
    pages: int


class PushSubscriptionKeys(BaseModel):
    p256dh: str = Field(default="", max_length=512)
    auth: str = Field(default="", max_length=512)


class PushSubscriptionCreateRequest(BaseModel):
    endpoint: str = Field(..., min_length=8, max_length=1024)
    keys: PushSubscriptionKeys = Field(default_factory=PushSubscriptionKeys)


class PushSubscriptionResponse(BaseModel):
    id: UUID
    user_id: UUID
    endpoint: str
    is_active: bool
    created_at: datetime


class PushConfigResponse(BaseModel):
    vapid_public_key: str
    whatsapp_enabled: bool


class BackgroundJobRunResponse(BaseModel):
    id: UUID
    job_name: str
    job_key: Optional[str] = None
    hotel_id: Optional[UUID] = None
    status: str
    attempt_count: int
    max_attempts: int
    result_summary: Dict[str, Any] = Field(default_factory=dict)
    error_message: Optional[str] = None
    started_at: datetime
    finished_at: Optional[datetime] = None
    created_at: datetime


class GeneratedReportSummaryResponse(BaseModel):
    id: UUID
    hotel_id: UUID
    report_month: str
    report_type: str
    summary_payload: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
