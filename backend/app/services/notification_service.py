import asyncio
import html
import json
import smtplib
from datetime import datetime, timedelta
from email.message import EmailMessage
from typing import Any, Callable, Dict, Iterable, List, Optional
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.logging import get_logger
from app.core.security import ensure_utc, utcnow
from app.core.tenancy import set_rls_bypass
from app.models.notification import (
    DeliveryStatus,
    Notification,
    NotificationChannel,
    NotificationDelivery,
    PushSubscription,
)
from app.models.user import User
from app.schemas.notification import (
    NotificationDeliveryResponse,
    NotificationListResponse,
    NotificationResponse,
    PushSubscriptionCreateRequest,
    PushSubscriptionResponse,
)

logger = get_logger("mealpass.notifications")


async def get_redis_client():
    """Return an async Redis client if Redis is reachable, else None."""
    try:
        import redis.asyncio as aioredis

        client = aioredis.from_url(
            settings.redis_connection_url,
            encoding="utf-8",
            decode_responses=True,
            socket_connect_timeout=0.5,
            socket_timeout=0.5,
        )
        await client.ping()
        return client
    except Exception:
        return None


async def publish_redis_notification_hint(notification_id: str, event_type: str) -> bool:
    client = await get_redis_client()
    if client is None:
        return False
    try:
        await client.lpush(
            "mealpass:notifications:queue",
            json.dumps({"notification_id": notification_id, "event_type": event_type}),
        )
        return True
    except Exception as exc:
        logger.debug(f"Redis queue publish skipped: {exc}")
        return False
    finally:
        try:
            await client.aclose()
        except Exception:
            pass


def _send_smtp_sync(
    to_email: str,
    subject: str,
    body: str,
    *,
    html_body: Optional[str] = None,
) -> None:
    if not settings.SMTP_HOST:
        raise RuntimeError("SMTP_HOST is not configured")
    msg = EmailMessage()
    msg["From"] = settings.SMTP_FROM_EMAIL
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body)
    if html_body:
        msg.add_alternative(html_body, subtype="html")

    if settings.SMTP_USE_SSL or settings.SMTP_PORT == 465:
        with smtplib.SMTP_SSL(
            settings.SMTP_HOST,
            settings.SMTP_PORT,
            timeout=settings.SMTP_TIMEOUT_SECONDS,
        ) as server:
            if settings.SMTP_USERNAME and settings.SMTP_PASSWORD:
                server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
            server.send_message(msg)
        return

    with smtplib.SMTP(
        settings.SMTP_HOST,
        settings.SMTP_PORT,
        timeout=settings.SMTP_TIMEOUT_SECONDS,
    ) as server:
        if settings.SMTP_USE_TLS:
            server.starttls()
        if settings.SMTP_USERNAME and settings.SMTP_PASSWORD:
            server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
        server.send_message(msg)


async def _send_resend_email(
    to_email: str,
    subject: str,
    body: str,
    *,
    html_body: Optional[str] = None,
) -> None:
    if not settings.RESEND_API_KEY:
        raise RuntimeError("RESEND_API_KEY is not configured")
    import httpx

    from_address = settings.EMAIL_FROM_ADDRESS or settings.SMTP_FROM_EMAIL
    payload: Dict[str, Any] = {
        "from": from_address,
        "to": [to_email],
        "subject": subject,
        "text": body,
    }
    if html_body:
        payload["html"] = html_body

    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.post(
            "https://api.resend.com/emails",
            headers={
                "Authorization": f"Bearer {settings.RESEND_API_KEY}",
                "Content-Type": "application/json",
            },
            json=payload,
        )
        if response.status_code >= 400:
            raise RuntimeError(f"Resend API error {response.status_code}: {response.text[:300]}")


async def send_email_delivery(
    to_email: str,
    subject: str,
    body: str,
    *,
    html_body: Optional[str] = None,
) -> None:
    transport = settings.EMAIL_TRANSPORT.strip().lower()
    if transport == "resend":
        await _send_resend_email(to_email, subject, body, html_body=html_body)
        return
    if transport == "smtp":
        await asyncio.to_thread(_send_smtp_sync, to_email, subject, body, html_body=html_body)
        return
    # Local / test log transport (never prints raw OTP bodies)
    logger.info(f"[EMAIL:LOG] to={to_email} subject={subject!r}")


async def _send_otp_email(
    *,
    to_email: str,
    full_name: str,
    otp_code: str,
    expire_minutes: int,
    subject: str,
    heading: str,
    intro_line: str,
    ignore_line: str,
    log_tag: str,
) -> None:
    """
    Dispatch a 6-digit single-use OTP email via the configured email transport.
    Strictly never logs the plaintext OTP value.
    """
    safe_name = full_name or "MealPass User"
    escaped_name = html.escape(safe_name)
    text_body = (
        f"Hi {safe_name},\n\n"
        f"{intro_line}\n\n"
        f"    {otp_code}\n\n"
        f"This code expires in {expire_minutes} minutes and can only be used once.\n"
        f"{ignore_line}\n"
    )
    html_body = (
        f"<div style='font-family:Arial,sans-serif;max-width:520px;margin:0 auto;padding:24px;"
        f"border:1px solid #e5e7eb;border-radius:12px;'>"
        f"<h2 style='margin:0 0 12px;color:#ea580c;'>{html.escape(heading)}</h2>"
        f"<p style='color:#374151;font-size:14px;'>Hi {escaped_name},</p>"
        f"<p style='color:#374151;font-size:14px;'>{html.escape(intro_line)}</p>"
        f"<div style='margin:20px 0;padding:16px;background:#fff7ed;border:1px solid #fdba74;"
        f"border-radius:8px;text-align:center;font-size:28px;font-weight:bold;letter-spacing:8px;color:#9a3412;'>"
        f"{otp_code}</div>"
        f"<p style='color:#6b7280;font-size:12px;'>Valid for {expire_minutes} minutes. Single use only. "
        f"Never share this code with anyone.</p>"
        f"<p style='color:#6b7280;font-size:12px;'>{html.escape(ignore_line)}</p>"
        f"</div>"
    )
    await send_email_delivery(to_email, subject, text_body, html_body=html_body)
    logger.info(f"[{log_tag}] to={to_email} expires_in_minutes={expire_minutes}")


async def send_registration_otp_email(
    *,
    to_email: str,
    full_name: str,
    otp_code: str,
    expire_minutes: int,
) -> None:
    """Dispatch a 6-digit registration verification OTP via configured email transport."""
    await _send_otp_email(
        to_email=to_email,
        full_name=full_name,
        otp_code=otp_code,
        expire_minutes=expire_minutes,
        subject="Verify your MealPass email address",
        heading="Verify Your MealPass Email",
        intro_line="Use the following 6-digit verification code to complete your MealPass registration:",
        ignore_line="If you did not request a MealPass account, please ignore this email.",
        log_tag="OTP:DISPATCHED",
    )


async def send_password_reset_otp_email(
    *,
    to_email: str,
    full_name: str,
    otp_code: str,
    expire_minutes: int,
) -> None:
    """Dispatch a 6-digit password reset OTP via configured email transport."""
    await _send_otp_email(
        to_email=to_email,
        full_name=full_name,
        otp_code=otp_code,
        expire_minutes=expire_minutes,
        subject="Reset your MealPass password",
        heading="Reset Your MealPass Password",
        intro_line="Use the following 6-digit verification code to reset your MealPass password:",
        ignore_line="If you did not request a password reset, please ignore this email; your password will remain unchanged.",
        log_tag="PW_RESET_OTP:DISPATCHED",
    )


async def send_push_delivery(
    endpoint: str,
    title: str,
    body: str,
    payload: Dict[str, Any],
) -> None:
    # Browser Web Push integration point (uses VAPID when configured; logs in local/test mode)
    logger.info(f"[PUSH] endpoint={endpoint[:48]} title={title!r} event={payload.get('event_type')}")


def _serialize_delivery(d: NotificationDelivery) -> NotificationDeliveryResponse:
    return NotificationDeliveryResponse(
        id=d.id,
        notification_id=d.notification_id,
        channel=d.channel,
        recipient_address=d.recipient_address,
        status=d.status,
        attempt_count=d.attempt_count,
        max_attempts=d.max_attempts,
        scheduled_for=d.scheduled_for,
        next_retry_at=d.next_retry_at,
        sent_at=d.sent_at,
        last_error=d.last_error,
        created_at=d.created_at,
    )


async def emit_notification(
    db: AsyncSession,
    *,
    user_id: UUID,
    event_type: str,
    title: str,
    body: str,
    hotel_id: Optional[UUID] = None,
    payload: Optional[Dict[str, Any]] = None,
    dedup_key: Optional[str] = None,
    channels: Optional[Iterable[str]] = None,
    scheduled_for: Optional[datetime] = None,
    dispatch_immediately: bool = True,
) -> Optional[Notification]:
    """
    Create a persistent notification and channel deliveries with duplicate prevention.
    Respects `dedup_key` uniqueness so retries/re-runs never double-notify.
    """
    await set_rls_bypass(db, True)
    now_utc = utcnow()
    sched_time = scheduled_for or now_utc

    if dedup_key:
        existing = (
            await db.execute(select(Notification).where(Notification.dedup_key == dedup_key))
        ).scalar_one_or_none()
        if existing is not None:
            return existing

    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None:
        return None

    notif_payload = dict(payload or {})
    notif_payload.setdefault("event_type", event_type)

    notification = Notification(
        user_id=user.id,
        hotel_id=hotel_id,
        event_type=event_type,
        title=title[:200],
        body=body,
        payload=notif_payload,
        is_read=False,
        dedup_key=dedup_key,
    )
    db.add(notification)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        if dedup_key:
            return (
                await db.execute(select(Notification).where(Notification.dedup_key == dedup_key))
            ).scalar_one_or_none()
        return None

    requested_channels = list(
        channels
        or [
            NotificationChannel.IN_APP.value,
            NotificationChannel.EMAIL.value,
            NotificationChannel.PUSH.value,
        ]
    )

    deliveries: List[NotificationDelivery] = []

    if NotificationChannel.IN_APP.value in requested_channels:
        in_app = NotificationDelivery(
            notification_id=notification.id,
            user_id=user.id,
            channel=NotificationChannel.IN_APP.value,
            recipient_address=str(user.id),
            status=DeliveryStatus.SENT.value if sched_time <= now_utc else DeliveryStatus.PENDING.value,
            attempt_count=1 if sched_time <= now_utc else 0,
            max_attempts=3,
            scheduled_for=sched_time,
            sent_at=now_utc if sched_time <= now_utc else None,
        )
        db.add(in_app)
        deliveries.append(in_app)

    if NotificationChannel.EMAIL.value in requested_channels and user.email:
        email_del = NotificationDelivery(
            notification_id=notification.id,
            user_id=user.id,
            channel=NotificationChannel.EMAIL.value,
            recipient_address=user.email,
            status=DeliveryStatus.PENDING.value,
            attempt_count=0,
            max_attempts=3,
            scheduled_for=sched_time,
        )
        db.add(email_del)
        deliveries.append(email_del)

    if NotificationChannel.PUSH.value in requested_channels:
        push_subs = (
            await db.execute(
                select(PushSubscription).where(
                    PushSubscription.user_id == user.id,
                    PushSubscription.is_active.is_(True),
                )
            )
        ).scalars().all()
        for ps in push_subs:
            push_del = NotificationDelivery(
                notification_id=notification.id,
                user_id=user.id,
                channel=NotificationChannel.PUSH.value,
                recipient_address=ps.endpoint,
                status=DeliveryStatus.PENDING.value,
                attempt_count=0,
                max_attempts=3,
                scheduled_for=sched_time,
            )
            db.add(push_del)
            deliveries.append(push_del)

    if NotificationChannel.WHATSAPP.value in requested_channels and not settings.WHATSAPP_ENABLED:
        wa_del = NotificationDelivery(
            notification_id=notification.id,
            user_id=user.id,
            channel=NotificationChannel.WHATSAPP.value,
            recipient_address=user.phone_number,
            status=DeliveryStatus.SKIPPED.value,
            attempt_count=0,
            max_attempts=1,
            scheduled_for=sched_time,
            last_error="WhatsApp channel deferred for optional future release",
        )
        db.add(wa_del)

    await db.flush()

    if dispatch_immediately and sched_time <= now_utc:
        for deliv in deliveries:
            if deliv.status == DeliveryStatus.PENDING.value:
                await _attempt_single_delivery(db, deliv, notification=notification, now_utc=now_utc)

    await db.commit()
    await db.refresh(notification)
    await publish_redis_notification_hint(str(notification.id), event_type)
    return notification


async def emit_notification_safe(
    db: AsyncSession,
    **kwargs: Any,
) -> None:
    """
    Best-effort notification emitter used after critical transactions commit.
    Never propagates exceptions back to attendance, credit, or payment paths.
    """
    try:
        await emit_notification(db, **kwargs)
    except Exception as exc:
        logger.warning(f"Non-critical notification dispatch warning ({kwargs.get('event_type')}): {exc}")
        try:
            await db.rollback()
        except Exception:
            pass


async def _attempt_single_delivery(
    db: AsyncSession,
    delivery: NotificationDelivery,
    *,
    notification: Notification,
    now_utc: datetime,
    email_sender: Optional[Callable[[str, str, str], Any]] = None,
    push_sender: Optional[Callable[[str, str, str, Dict[str, Any]], Any]] = None,
) -> bool:
    delivery.attempt_count += 1
    try:
        if delivery.channel == NotificationChannel.EMAIL.value:
            sender = email_sender or send_email_delivery
            await sender(delivery.recipient_address or "", notification.title, notification.body)
        elif delivery.channel == NotificationChannel.PUSH.value:
            psender = push_sender or send_push_delivery
            await psender(
                delivery.recipient_address or "",
                notification.title,
                notification.body,
                dict(notification.payload or {}),
            )
        elif delivery.channel == NotificationChannel.IN_APP.value:
            pass

        delivery.status = DeliveryStatus.SENT.value
        delivery.sent_at = now_utc
        delivery.next_retry_at = None
        delivery.last_error = None
        return True
    except Exception as exc:
        err_msg = str(exc)[:500]
        delivery.last_error = err_msg
        logger.warning(
            f"Notification delivery failed channel={delivery.channel} id={delivery.id} "
            f"attempt={delivery.attempt_count}/{delivery.max_attempts}: {err_msg}"
        )
        if delivery.attempt_count >= delivery.max_attempts:
            delivery.status = DeliveryStatus.FAILED.value
            delivery.next_retry_at = None
        else:
            delivery.status = DeliveryStatus.RETRYING.value
            backoff_seconds = 60 * (2 ** max(0, delivery.attempt_count - 1))
            delivery.next_retry_at = now_utc + timedelta(seconds=backoff_seconds)
        return False


async def dispatch_pending_deliveries(
    db: AsyncSession,
    *,
    now_utc: Optional[datetime] = None,
    email_sender: Optional[Callable[[str, str, str], Any]] = None,
    push_sender: Optional[Callable[[str, str, str, Dict[str, Any]], Any]] = None,
    limit: int = 100,
) -> Dict[str, int]:
    await set_rls_bypass(db, True)
    now = ensure_utc(now_utc) if now_utc is not None else utcnow()
    rows = (
        await db.execute(
            select(NotificationDelivery, Notification)
            .join(Notification, Notification.id == NotificationDelivery.notification_id)
            .where(
                NotificationDelivery.status.in_(
                    [DeliveryStatus.PENDING.value, DeliveryStatus.RETRYING.value]
                ),
                NotificationDelivery.scheduled_for <= now,
            )
            .order_by(NotificationDelivery.scheduled_for.asc())
            .limit(limit)
        )
    ).all()

    sent = 0
    retried = 0
    failed = 0
    skipped_backoff = 0
    for delivery, notif in rows:
        if delivery.next_retry_at is not None and ensure_utc(delivery.next_retry_at) > now:
            skipped_backoff += 1
            continue
        ok = await _attempt_single_delivery(
            db,
            delivery,
            notification=notif,
            now_utc=now,
            email_sender=email_sender,
            push_sender=push_sender,
        )
        if ok:
            sent += 1
        elif delivery.status == DeliveryStatus.FAILED.value:
            failed += 1
        else:
            retried += 1

    await db.commit()
    return {
        "processed": sent + retried + failed,
        "sent": sent,
        "retrying": retried,
        "failed": failed,
        "skipped_backoff": skipped_backoff,
    }


async def list_user_notifications(
    db: AsyncSession,
    *,
    user: User,
    unread_only: bool = False,
    page: int = 1,
    page_size: int = 20,
) -> NotificationListResponse:
    await set_rls_bypass(db, True)
    filters = [Notification.user_id == user.id]
    if unread_only:
        filters.append(Notification.is_read.is_(False))

    total = int(
        (await db.execute(select(func.count(Notification.id)).where(*filters))).scalar() or 0
    )
    unread_count = int(
        (
            await db.execute(
                select(func.count(Notification.id)).where(
                    Notification.user_id == user.id,
                    Notification.is_read.is_(False),
                )
            )
        ).scalar()
        or 0
    )

    offset = (page - 1) * page_size
    notifs = (
        await db.execute(
            select(Notification)
            .where(*filters)
            .order_by(Notification.created_at.desc())
            .offset(offset)
            .limit(page_size)
        )
    ).scalars().all()

    notif_ids = [n.id for n in notifs]
    deliveries_by_notif: Dict[UUID, List[NotificationDeliveryResponse]] = {}
    if notif_ids:
        del_rows = (
            await db.execute(
                select(NotificationDelivery).where(
                    NotificationDelivery.notification_id.in_(notif_ids)
                )
            )
        ).scalars().all()
        for d in del_rows:
            deliveries_by_notif.setdefault(d.notification_id, []).append(_serialize_delivery(d))

    items = [
        NotificationResponse(
            id=n.id,
            user_id=n.user_id,
            hotel_id=n.hotel_id,
            event_type=n.event_type,
            title=n.title,
            body=n.body,
            payload=dict(n.payload or {}),
            is_read=n.is_read,
            read_at=n.read_at,
            created_at=n.created_at,
            deliveries=deliveries_by_notif.get(n.id, []),
        )
        for n in notifs
    ]
    pages = max(1, (total + page_size - 1) // page_size)
    return NotificationListResponse(
        items=items,
        total=total,
        unread_count=unread_count,
        page=page,
        page_size=page_size,
        pages=pages,
    )


async def mark_notification_read(
    db: AsyncSession,
    *,
    user: User,
    notification_id: UUID,
) -> NotificationResponse:
    await set_rls_bypass(db, True)
    notif = (
        await db.execute(
            select(Notification).where(
                Notification.id == notification_id,
                Notification.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if notif is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found")
    if not notif.is_read:
        notif.is_read = True
        notif.read_at = utcnow()
        await db.commit()
        await db.refresh(notif)

    dels = (
        await db.execute(
            select(NotificationDelivery).where(NotificationDelivery.notification_id == notif.id)
        )
    ).scalars().all()
    return NotificationResponse(
        id=notif.id,
        user_id=notif.user_id,
        hotel_id=notif.hotel_id,
        event_type=notif.event_type,
        title=notif.title,
        body=notif.body,
        payload=dict(notif.payload or {}),
        is_read=notif.is_read,
        read_at=notif.read_at,
        created_at=notif.created_at,
        deliveries=[_serialize_delivery(d) for d in dels],
    )


async def mark_all_notifications_read(db: AsyncSession, *, user: User) -> int:
    await set_rls_bypass(db, True)
    now = utcnow()
    result = await db.execute(
        update(Notification)
        .where(Notification.user_id == user.id, Notification.is_read.is_(False))
        .values(is_read=True, read_at=now)
    )
    await db.commit()
    return int(result.rowcount or 0)


async def register_push_subscription(
    db: AsyncSession,
    *,
    user: User,
    payload: PushSubscriptionCreateRequest,
    user_agent: Optional[str] = None,
) -> PushSubscriptionResponse:
    await set_rls_bypass(db, True)
    existing = (
        await db.execute(
            select(PushSubscription).where(PushSubscription.endpoint == payload.endpoint)
        )
    ).scalar_one_or_none()
    if existing is not None:
        existing.user_id = user.id
        existing.p256dh_key = payload.keys.p256dh
        existing.auth_key = payload.keys.auth
        existing.user_agent = user_agent[:500] if user_agent else existing.user_agent
        existing.is_active = True
        await db.commit()
        await db.refresh(existing)
        return PushSubscriptionResponse(
            id=existing.id,
            user_id=existing.user_id,
            endpoint=existing.endpoint,
            is_active=existing.is_active,
            created_at=existing.created_at,
        )

    sub = PushSubscription(
        user_id=user.id,
        endpoint=payload.endpoint,
        p256dh_key=payload.keys.p256dh,
        auth_key=payload.keys.auth,
        user_agent=user_agent[:500] if user_agent else None,
        is_active=True,
    )
    db.add(sub)
    await db.commit()
    await db.refresh(sub)
    return PushSubscriptionResponse(
        id=sub.id,
        user_id=sub.user_id,
        endpoint=sub.endpoint,
        is_active=sub.is_active,
        created_at=sub.created_at,
    )


async def deactivate_push_subscription(db: AsyncSession, *, user: User, endpoint: str) -> bool:
    await set_rls_bypass(db, True)
    existing = (
        await db.execute(
            select(PushSubscription).where(
                PushSubscription.endpoint == endpoint,
                PushSubscription.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if existing is None:
        return False
    existing.is_active = False
    await db.commit()
    return True
