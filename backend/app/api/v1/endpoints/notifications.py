from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.database import get_db
from app.models.user import User
from app.schemas.notification import (
    NotificationListResponse,
    NotificationResponse,
    PushConfigResponse,
    PushSubscriptionCreateRequest,
    PushSubscriptionResponse,
)
from app.services import notification_service

router = APIRouter()


@router.get(
    "",
    response_model=NotificationListResponse,
    summary="List authenticated user's in-app notifications with unread counter & delivery status",
)
async def list_my_notifications(
    unread_only: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NotificationListResponse:
    return await notification_service.list_user_notifications(
        db,
        user=current_user,
        unread_only=unread_only,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/{notification_id}/read",
    response_model=NotificationResponse,
    summary="Mark a single notification as read",
)
async def mark_notification_read(
    notification_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NotificationResponse:
    return await notification_service.mark_notification_read(
        db,
        user=current_user,
        notification_id=notification_id,
    )


@router.post(
    "/read-all",
    summary="Mark all unread notifications as read for current user",
)
async def mark_all_notifications_read(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    updated = await notification_service.mark_all_notifications_read(db, user=current_user)
    return {"marked_read": updated}


@router.get(
    "/push-config",
    response_model=PushConfigResponse,
    summary="Get browser Web Push public VAPID key and optional channel flags",
)
async def get_push_configuration() -> PushConfigResponse:
    return PushConfigResponse(
        vapid_public_key=settings.VAPID_PUBLIC_KEY,
        whatsapp_enabled=settings.WHATSAPP_ENABLED,
    )


@router.post(
    "/push-subscriptions",
    response_model=PushSubscriptionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register or refresh browser Web Push subscription for current user",
)
async def register_push_subscription(
    payload: PushSubscriptionCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PushSubscriptionResponse:
    ua: Optional[str] = request.headers.get("user-agent")
    return await notification_service.register_push_subscription(
        db,
        user=current_user,
        payload=payload,
        user_agent=ua,
    )


@router.delete(
    "/push-subscriptions",
    summary="Unsubscribe browser Web Push endpoint for current user",
)
async def remove_push_subscription(
    endpoint: str = Query(..., min_length=8),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    deactivated = await notification_service.deactivate_push_subscription(
        db, user=current_user, endpoint=endpoint
    )
    if not deactivated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Push subscription not found")
    return {"deactivated": True}
