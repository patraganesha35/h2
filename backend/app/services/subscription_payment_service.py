import hashlib
import json
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.logging import get_logger
from app.core.security import ensure_utc, utcnow
from app.core.tenancy import ensure_tenant_match, set_rls_bypass, set_tenant_context
from app.models.hotel import Hotel, HotelMembership, HotelRole, HotelStatus
from app.models.tenant import (
    BillingModel,
    MealPlan,
    PaymentOrder,
    PaymentOrderStatus,
    PaymentRecord,
    PaymentStatus,
    RefundRecord,
    RefundStatus,
    Subscription,
    SubscriptionStatus,
    WebhookEvent,
)
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.subscription_payment import (
    CheckoutOrderResponse,
    ManualPaymentCreateRequest,
    PaymentLedgerResponse,
    PaymentOrderResponse,
    ReconciliationResponse,
    RefundCreateRequest,
    RefundResponse,
    StudentPaymentHistoryItem,
    SubscriptionDetailResponse,
    SubscriptionOrderCreateRequest,
    VerifyCheckoutPaymentRequest,
)
from app.services import credit_service
from app.services.hotel_service import record_audit_log
from app.services.payment_provider import get_payment_provider

logger = get_logger(__name__)


def _count_eligible_days(start_date: date, duration_days: int, eligible_days: List[str]) -> int:
    allowed = {d.strip().lower() for d in (eligible_days or [])}
    if not allowed:
        return duration_days
    count = 0
    for offset in range(duration_days):
        day_name = (start_date + timedelta(days=offset)).strftime("%A").lower()
        if day_name in allowed:
            count += 1
    return count


def calculate_plan_credits(plan: MealPlan, start_date: date) -> int:
    if plan.billing_model == BillingModel.FIXED_CREDIT:
        return max(1, int(plan.included_credits or 0))
    eligible_count = _count_eligible_days(start_date, plan.duration_days, list(plan.eligible_days or []))
    return max(1, eligible_count * max(1, int(plan.meals_per_day or 1)))


def _build_plan_snapshot(plan: MealPlan) -> Dict[str, Any]:
    return {
        "id": str(plan.id),
        "name": plan.name,
        "description": plan.description,
        "price_paise": plan.price_paise,
        "plan_type": plan.plan_type.value if hasattr(plan.plan_type, "value") else str(plan.plan_type),
        "billing_model": plan.billing_model.value if hasattr(plan.billing_model, "value") else str(plan.billing_model),
        "included_meal_types": list(plan.included_meal_types or []),
        "included_credits": plan.included_credits,
        "eligible_days": list(plan.eligible_days or []),
        "duration_days": plan.duration_days,
        "meals_per_day": plan.meals_per_day,
        "credit_expiry_policy": plan.credit_expiry_policy.value if hasattr(plan.credit_expiry_policy, "value") else str(plan.credit_expiry_policy),
        "credit_grace_days": plan.credit_grace_days,
        "rollover_policy": plan.rollover_policy.value if hasattr(plan.rollover_policy, "value") else str(plan.rollover_policy),
        "max_rollover_credits": plan.max_rollover_credits,
        "cancellation_deadline_hours": plan.cancellation_deadline_hours,
        "meal_selection_policy": plan.meal_selection_policy.value if hasattr(plan.meal_selection_policy, "value") else str(plan.meal_selection_policy),
    }


def serialize_order(order: PaymentOrder) -> PaymentOrderResponse:
    return PaymentOrderResponse(
        id=order.id,
        hotel_id=order.hotel_id,
        subscription_id=order.subscription_id,
        student_user_id=order.student_user_id,
        provider=order.provider,
        provider_order_id=order.provider_order_id,
        amount_paise=order.amount_paise,
        currency=order.currency,
        status=order.status,
        receipt=order.receipt,
        created_at=order.created_at,
    )


def serialize_payment(
    payment: PaymentRecord,
    *,
    student_email: Optional[str] = None,
    recorded_by_email: Optional[str] = None,
) -> PaymentLedgerResponse:
    return PaymentLedgerResponse(
        id=payment.id,
        hotel_id=payment.hotel_id,
        subscription_id=payment.subscription_id,
        payment_order_id=payment.payment_order_id,
        student_user_id=payment.student_user_id,
        student_email=student_email,
        provider=payment.provider,
        provider_order_id=payment.provider_order_id,
        provider_payment_id=payment.provider_payment_id,
        amount_paise=payment.amount_paise,
        currency=payment.currency,
        status=payment.status,
        payment_method=payment.payment_method,
        is_manual=payment.is_manual,
        recorded_by_user_id=payment.recorded_by_user_id,
        recorded_by_email=recorded_by_email,
        reference=payment.reference,
        failure_reason=payment.failure_reason,
        created_at=payment.created_at,
    )


def serialize_refund(refund: RefundRecord) -> RefundResponse:
    return RefundResponse(
        id=refund.id,
        hotel_id=refund.hotel_id,
        payment_id=refund.payment_id,
        subscription_id=refund.subscription_id,
        provider=refund.provider,
        provider_refund_id=refund.provider_refund_id,
        amount_paise=refund.amount_paise,
        currency=refund.currency,
        status=refund.status,
        reason=refund.reason,
        initiated_by_user_id=refund.initiated_by_user_id,
        created_at=refund.created_at,
    )


async def sync_subscription_expiry(db: AsyncSession, subscription: Subscription) -> bool:
    """Transition an ACTIVE subscription whose end timestamp has passed to EXPIRED and run credit expiry/rollover."""
    expired_now, _, _ = await credit_service.apply_expiry_and_rollover_for_subscription(db, subscription)
    return expired_now


async def build_subscription_detail(
    db: AsyncSession,
    subscription: Subscription,
) -> SubscriptionDetailResponse:
    hotel = (await db.execute(select(Hotel).where(Hotel.id == subscription.hotel_id))).scalar_one_or_none()
    orders = (
        await db.execute(
            select(PaymentOrder)
            .where(PaymentOrder.subscription_id == subscription.id)
            .order_by(PaymentOrder.created_at.desc())
        )
    ).scalars().all()
    payments = (
        await db.execute(
            select(PaymentRecord)
            .where(PaymentRecord.subscription_id == subscription.id)
            .order_by(PaymentRecord.created_at.desc())
        )
    ).scalars().all()

    now = utcnow()
    starts = ensure_utc(subscription.starts_at)
    ends = ensure_utc(subscription.ends_at)
    is_usable = (
        subscription.status == SubscriptionStatus.ACTIVE.value
        and starts <= now < ends
        and subscription.meals_remaining > 0
    )

    return SubscriptionDetailResponse(
        id=subscription.id,
        hotel_id=subscription.hotel_id,
        hotel_name=hotel.name if hotel else None,
        student_user_id=subscription.student_user_id,
        meal_plan_id=subscription.meal_plan_id,
        status=subscription.status,
        total_credits=subscription.total_credits,
        meals_remaining=subscription.meals_remaining,
        credits_issued=subscription.credits_issued,
        credits_issued_at=subscription.credits_issued_at,
        amount_paise=subscription.amount_paise,
        currency=subscription.currency,
        plan_snapshot=dict(subscription.plan_snapshot or {}),
        starts_at=subscription.starts_at,
        ends_at=subscription.ends_at,
        activated_at=subscription.activated_at,
        cancelled_at=subscription.cancelled_at,
        cancellation_reason=subscription.cancellation_reason,
        is_currently_usable=is_usable,
        latest_order=serialize_order(orders[0]) if orders else None,
        payments=[serialize_payment(p) for p in payments],
        created_at=subscription.created_at,
    )


async def _ensure_student_membership(db: AsyncSession, user_id: UUID, hotel_id: UUID) -> None:
    existing = (
        await db.execute(
            select(HotelMembership).where(
                HotelMembership.user_id == user_id,
                HotelMembership.hotel_id == hotel_id,
            )
        )
    ).scalar_one_or_none()
    if existing is None:
        db.add(
            HotelMembership(
                user_id=user_id,
                hotel_id=hotel_id,
                role=HotelRole.STUDENT,
                is_active=True,
            )
        )
    elif not existing.is_active and existing.role == HotelRole.STUDENT:
        existing.is_active = True


async def _activate_subscription_and_issue_credits_once(
    db: AsyncSession,
    subscription: Subscription,
) -> None:
    """
    Idempotently activate a subscription and issue its meal credits at most once.
    Must be called only after verified online payment or authorized offline payment.
    """
    now = utcnow()
    if ensure_utc(subscription.ends_at) <= now:
        subscription.status = SubscriptionStatus.EXPIRED.value
    elif subscription.status == SubscriptionStatus.PENDING_PAYMENT.value:
        subscription.status = SubscriptionStatus.ACTIVE.value
        if subscription.activated_at is None:
            subscription.activated_at = now

    if not subscription.credits_issued:
        subscription.meals_remaining = subscription.total_credits
        subscription.credits_issued = True
        subscription.credits_issued_at = now

    await credit_service.ensure_credit_account_and_initial_credits(db, subscription)
    await _ensure_student_membership(db, subscription.student_user_id, subscription.hotel_id)


async def create_subscription_order(
    db: AsyncSession,
    student_user: User,
    payload: SubscriptionOrderCreateRequest,
) -> CheckoutOrderResponse:
    if payload.start_date < date.today():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Subscription start date cannot be in the past",
        )

    await set_rls_bypass(db, True)
    hotel = (
        await db.execute(
            select(Hotel).where(
                Hotel.id == payload.hotel_id,
                Hotel.is_active.is_(True),
                Hotel.status == HotelStatus.APPROVED,
            )
        )
    ).scalar_one_or_none()
    if hotel is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Approved hotel not found",
        )

    plan = (
        await db.execute(
            select(MealPlan).where(
                MealPlan.id == payload.meal_plan_id,
                MealPlan.hotel_id == hotel.id,
                MealPlan.is_published.is_(True),
                MealPlan.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()
    if plan is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Published meal plan not found for this hotel",
        )

    await set_tenant_context(db, hotel.id)

    settings_dict = credit_service.get_effective_hotel_settings(hotel)
    min_days = int(settings_dict.get("min_subscription_validity_days", 1) or 1)
    max_days = int(settings_dict.get("max_subscription_validity_days", 365) or 365)
    if plan.duration_days < min_days or plan.duration_days > max_days:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Plan validity ({plan.duration_days} days) falls outside hotel policy ({min_days}-{max_days} days)",
        )

    starts_at = datetime.combine(payload.start_date, time.min, tzinfo=timezone.utc)
    ends_at = starts_at + timedelta(days=plan.duration_days)
    total_credits = calculate_plan_credits(plan, payload.start_date)

    subscription = Subscription(
        hotel_id=hotel.id,
        student_user_id=student_user.id,
        meal_plan_id=plan.id,
        status=SubscriptionStatus.PENDING_PAYMENT.value,
        total_credits=total_credits,
        meals_remaining=0,
        credits_issued=False,
        amount_paise=plan.price_paise,
        currency="INR",
        plan_snapshot=_build_plan_snapshot(plan),
        starts_at=starts_at,
        ends_at=ends_at,
    )
    db.add(subscription)
    await db.flush()

    receipt = f"mp_{subscription.id.hex[:24]}"
    provider = get_payment_provider()
    provider_order = await provider.create_order(
        amount_paise=plan.price_paise,
        currency="INR",
        receipt=receipt,
        notes={
            "hotel_id": str(hotel.id),
            "subscription_id": str(subscription.id),
            "student_user_id": str(student_user.id),
            "meal_plan_id": str(plan.id),
        },
    )

    order = PaymentOrder(
        hotel_id=hotel.id,
        subscription_id=subscription.id,
        student_user_id=student_user.id,
        provider=provider_order.provider,
        provider_order_id=provider_order.provider_order_id,
        amount_paise=provider_order.amount_paise,
        currency=provider_order.currency,
        status=PaymentOrderStatus.CREATED.value,
        receipt=provider_order.receipt,
        notes={"plan_name": plan.name},
    )
    db.add(order)

    record_audit_log(
        db,
        hotel_id=hotel.id,
        actor_user_id=student_user.id,
        action="subscription.order_created",
        resource_type="subscription",
        resource_id=str(subscription.id),
        details={
            "meal_plan_id": str(plan.id),
            "amount_paise": plan.price_paise,
            "provider_order_id": order.provider_order_id,
        },
    )
    await db.commit()
    await db.refresh(subscription)
    await db.refresh(order)

    sub_detail = await build_subscription_detail(db, subscription)

    prior_subs_count = int(
        (
            await db.execute(
                select(func.count(Subscription.id)).where(
                    Subscription.student_user_id == student_user.id,
                    Subscription.hotel_id == hotel.id,
                    Subscription.id != subscription.id,
                )
            )
        ).scalar()
        or 0
    )
    from app.models.notification import NotificationEventType
    from app.services import notification_service

    await notification_service.emit_notification_safe(
        db,
        user_id=student_user.id,
        hotel_id=hotel.id,
        event_type=NotificationEventType.SUBSCRIPTION_PURCHASE.value,
        title=f"Subscription order created — {plan.name}",
        body=(
            f"Order for {plan.name} at {hotel.name} (₹{plan.price_paise / 100:.2f}) created. "
            "Complete payment verification to activate your meal credits."
        ),
        payload={"subscription_id": str(subscription.id), "is_renewal": prior_subs_count > 0},
        dedup_key=f"sub_purchase:{subscription.id}",
    )

    return CheckoutOrderResponse(
        subscription=sub_detail,
        payment_order=serialize_order(order),
        razorpay_key_id=settings.RAZORPAY_KEY_ID,
        razorpay_mode=settings.RAZORPAY_MODE,
    )


async def _record_captured_payment_and_activate(
    db: AsyncSession,
    *,
    order: PaymentOrder,
    subscription: Subscription,
    provider_payment_id: str,
    amount_paise: int,
    payment_method: str,
    actor_user_id: Optional[UUID],
    source: str,
) -> bool:
    """
    Idempotently append an immutable CAPTURED payment record and activate the subscription.
    Returns True if a new ledger entry was inserted, False if already recorded.
    """
    existing = (
        await db.execute(
            select(PaymentRecord).where(PaymentRecord.provider_payment_id == provider_payment_id)
        )
    ).scalar_one_or_none()

    inserted = False
    if existing is None:
        db.add(
            PaymentRecord(
                hotel_id=subscription.hotel_id,
                subscription_id=subscription.id,
                payment_order_id=order.id,
                student_user_id=subscription.student_user_id,
                provider=order.provider,
                provider_order_id=order.provider_order_id,
                provider_payment_id=provider_payment_id,
                amount_paise=amount_paise,
                currency=order.currency,
                status=PaymentStatus.CAPTURED.value,
                payment_method=payment_method.upper(),
                is_manual=False,
                reference=provider_payment_id,
                metadata_json={"source": source},
            )
        )
        inserted = True

    order.status = PaymentOrderStatus.PAID.value
    await _activate_subscription_and_issue_credits_once(db, subscription)

    record_audit_log(
        db,
        hotel_id=subscription.hotel_id,
        actor_user_id=actor_user_id,
        action="payment.captured_and_subscription_activated",
        resource_type="subscription",
        resource_id=str(subscription.id),
        details={
            "provider_payment_id": provider_payment_id,
            "amount_paise": amount_paise,
            "source": source,
            "credits_issued": subscription.total_credits,
        },
    )
    return inserted


async def _record_failed_payment(
    db: AsyncSession,
    *,
    order: PaymentOrder,
    subscription: Subscription,
    provider_payment_id: str,
    amount_paise: int,
    payment_method: str,
    failure_reason: str,
    actor_user_id: Optional[UUID],
    source: str,
) -> None:
    existing = (
        await db.execute(
            select(PaymentRecord).where(PaymentRecord.provider_payment_id == provider_payment_id)
        )
    ).scalar_one_or_none()
    if existing is None:
        db.add(
            PaymentRecord(
                hotel_id=subscription.hotel_id,
                subscription_id=subscription.id,
                payment_order_id=order.id,
                student_user_id=subscription.student_user_id,
                provider=order.provider,
                provider_order_id=order.provider_order_id,
                provider_payment_id=provider_payment_id,
                amount_paise=amount_paise,
                currency=order.currency,
                status=PaymentStatus.FAILED.value,
                payment_method=payment_method.upper(),
                is_manual=False,
                reference=provider_payment_id,
                failure_reason=failure_reason,
                metadata_json={"source": source},
            )
        )
    if order.status != PaymentOrderStatus.PAID.value:
        order.status = PaymentOrderStatus.FAILED.value

    record_audit_log(
        db,
        hotel_id=subscription.hotel_id,
        actor_user_id=actor_user_id,
        action="payment.failed",
        resource_type="payment_order",
        resource_id=str(order.id),
        details={
            "provider_payment_id": provider_payment_id,
            "reason": failure_reason,
            "source": source,
        },
    )


async def verify_checkout_payment(
    db: AsyncSession,
    student_user: User,
    subscription_id: UUID,
    payload: VerifyCheckoutPaymentRequest,
) -> SubscriptionDetailResponse:
    await set_rls_bypass(db, True)
    subscription = (
        await db.execute(select(Subscription).where(Subscription.id == subscription_id))
    ).scalar_one_or_none()
    if subscription is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subscription not found")
    if subscription.student_user_id != student_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for this subscription")

    await set_tenant_context(db, subscription.hotel_id)

    order = (
        await db.execute(
            select(PaymentOrder).where(
                PaymentOrder.subscription_id == subscription.id,
                PaymentOrder.provider_order_id == payload.razorpay_order_id,
            )
        )
    ).scalar_one_or_none()
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment order not found")

    provider = get_payment_provider()
    if not provider.verify_checkout_signature(
        provider_order_id=payload.razorpay_order_id,
        provider_payment_id=payload.razorpay_payment_id,
        signature=payload.razorpay_signature,
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid payment signature; payment cannot be verified",
        )

    # Double-check payment status with provider server-side (never trust client alone)
    details = await provider.fetch_payment_status(
        payload.razorpay_payment_id,
        fallback_order_id=order.provider_order_id,
        fallback_amount_paise=order.amount_paise,
    )
    if details.status == "failed":
        await _record_failed_payment(
            db,
            order=order,
            subscription=subscription,
            provider_payment_id=payload.razorpay_payment_id,
            amount_paise=details.amount_paise or order.amount_paise,
            payment_method=details.method,
            failure_reason=details.failure_reason or "Payment failed at gateway",
            actor_user_id=student_user.id,
            source="checkout_verify",
        )
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=details.failure_reason or "Payment failed; subscription remains pending",
        )

    if details.status not in ("captured", "authorized"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Payment not completed (provider status: {details.status})",
        )
    if details.amount_paise < subscription.amount_paise:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Paid amount is less than subscription amount",
        )

    await _record_captured_payment_and_activate(
        db,
        order=order,
        subscription=subscription,
        provider_payment_id=payload.razorpay_payment_id,
        amount_paise=details.amount_paise,
        payment_method=details.method or payload.payment_method,
        actor_user_id=student_user.id,
        source="checkout_verify",
    )
    await db.commit()
    await db.refresh(subscription)

    sub_id_val = subscription.id
    hotel_id_val = subscription.hotel_id
    student_id_val = subscription.student_user_id
    amt_val = subscription.amount_paise
    credits_val = subscription.total_credits
    plan_name_val = str((subscription.plan_snapshot or {}).get("name") or "Meal Plan")
    prior_active_cnt = int(
        (
            await db.execute(
                select(func.count(Subscription.id)).where(
                    Subscription.student_user_id == student_id_val,
                    Subscription.hotel_id == hotel_id_val,
                    Subscription.id != sub_id_val,
                    Subscription.credits_issued.is_(True),
                )
            )
        ).scalar()
        or 0
    )
    detail_resp = await build_subscription_detail(db, subscription)

    from app.models.notification import NotificationEventType
    from app.services import notification_service

    await notification_service.emit_notification_safe(
        db,
        user_id=student_id_val,
        hotel_id=hotel_id_val,
        event_type=NotificationEventType.PAYMENT_CONFIRMATION.value,
        title=f"Payment Confirmed — {plan_name_val}",
        body=(
            f"Your payment of ₹{amt_val / 100:.2f} for {plan_name_val} is verified. "
            f"{credits_val} meal credits are now active in your wallet."
        ),
        payload={"subscription_id": str(sub_id_val), "payment_id": payload.razorpay_payment_id},
        dedup_key=f"pay_confirm:{sub_id_val}:{payload.razorpay_payment_id}",
    )
    if prior_active_cnt > 0:
        await notification_service.emit_notification_safe(
            db,
            user_id=student_id_val,
            hotel_id=hotel_id_val,
            event_type=NotificationEventType.SUBSCRIPTION_RENEWAL.value,
            title=f"Subscription Renewed — {plan_name_val}",
            body=f"Your recurring dining pass ({plan_name_val}) has been renewed with {credits_val} meal credits.",
            payload={"subscription_id": str(sub_id_val)},
            dedup_key=f"sub_renew:{sub_id_val}",
        )

    return detail_resp


async def process_razorpay_webhook(
    db: AsyncSession,
    *,
    raw_body: bytes,
    signature: Optional[str],
    event_id_header: Optional[str],
) -> Dict[str, Any]:
    provider = get_payment_provider()
    if not signature or not provider.verify_webhook_signature(raw_body=raw_body, signature=signature):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid webhook signature",
        )

    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Malformed webhook JSON")

    payload_hash = hashlib.sha256(raw_body).hexdigest()
    event_id = (event_id_header or payload.get("id") or f"rwh_{payload_hash}").strip()
    event_type = str(payload.get("event") or "unknown")

    await set_rls_bypass(db, True)
    existing_event = (
        await db.execute(select(WebhookEvent).where(WebhookEvent.event_id == event_id))
    ).scalar_one_or_none()
    if existing_event is not None:
        return {"status": "duplicate_ignored", "event_id": event_id, "event_type": event_type}

    payment_entity = (
        payload.get("payload", {}).get("payment", {}).get("entity", {})
        if isinstance(payload.get("payload"), dict)
        else {}
    )
    order_entity = (
        payload.get("payload", {}).get("order", {}).get("entity", {})
        if isinstance(payload.get("payload"), dict)
        else {}
    )
    refund_entity = (
        payload.get("payload", {}).get("refund", {}).get("entity", {})
        if isinstance(payload.get("payload"), dict)
        else {}
    )

    provider_order_id = payment_entity.get("order_id") or order_entity.get("id")
    provider_payment_id = payment_entity.get("id") or refund_entity.get("payment_id")

    resolved_hotel_id: Optional[UUID] = None
    processing_status = "PROCESSED"

    if event_type in ("payment.captured", "order.paid") and provider_order_id:
        order = (
            await db.execute(
                select(PaymentOrder).where(PaymentOrder.provider_order_id == provider_order_id)
            )
        ).scalar_one_or_none()
        if order is None:
            processing_status = "IGNORED"
        else:
            resolved_hotel_id = order.hotel_id
            subscription = (
                await db.execute(select(Subscription).where(Subscription.id == order.subscription_id))
            ).scalar_one_or_none()
            if subscription is not None:
                pay_id = provider_payment_id or f"pay_wh_{order.provider_order_id}"
                amount = int(payment_entity.get("amount") or order.amount_paise)
                method = str(payment_entity.get("method") or "ONLINE").upper()
                if amount >= subscription.amount_paise:
                    await _record_captured_payment_and_activate(
                        db,
                        order=order,
                        subscription=subscription,
                        provider_payment_id=pay_id,
                        amount_paise=amount,
                        payment_method=method,
                        actor_user_id=None,
                        source=f"webhook:{event_type}",
                    )
                else:
                    processing_status = "FAILED"
            else:
                processing_status = "IGNORED"

    elif event_type == "payment.failed" and provider_order_id:
        order = (
            await db.execute(
                select(PaymentOrder).where(PaymentOrder.provider_order_id == provider_order_id)
            )
        ).scalar_one_or_none()
        if order is None:
            processing_status = "IGNORED"
        else:
            resolved_hotel_id = order.hotel_id
            subscription = (
                await db.execute(select(Subscription).where(Subscription.id == order.subscription_id))
            ).scalar_one_or_none()
            if subscription is not None:
                pay_id = provider_payment_id or f"pay_fail_{uuid4().hex[:12]}"
                amount = int(payment_entity.get("amount") or order.amount_paise)
                method = str(payment_entity.get("method") or "ONLINE").upper()
                reason = str(
                    payment_entity.get("error_description")
                    or payment_entity.get("error_reason")
                    or "Payment failed"
                )
                await _record_failed_payment(
                    db,
                    order=order,
                    subscription=subscription,
                    provider_payment_id=pay_id,
                    amount_paise=amount,
                    payment_method=method,
                    failure_reason=reason,
                    actor_user_id=None,
                    source=f"webhook:{event_type}",
                )

    elif event_type in ("refund.processed", "refund.created") and provider_payment_id:
        payment = (
            await db.execute(
                select(PaymentRecord).where(PaymentRecord.provider_payment_id == provider_payment_id)
            )
        ).scalar_one_or_none()
        if payment is None:
            processing_status = "IGNORED"
        else:
            resolved_hotel_id = payment.hotel_id
            rfnd_id = str(refund_entity.get("id") or f"rfnd_wh_{uuid4().hex[:12]}")
            existing_refund = (
                await db.execute(select(RefundRecord).where(RefundRecord.provider_refund_id == rfnd_id))
            ).scalar_one_or_none()
            if existing_refund is None:
                refund_amt = int(refund_entity.get("amount") or payment.amount_paise)
                db.add(
                    RefundRecord(
                        hotel_id=payment.hotel_id,
                        payment_id=payment.id,
                        subscription_id=payment.subscription_id,
                        provider=payment.provider,
                        provider_refund_id=rfnd_id,
                        amount_paise=refund_amt,
                        currency=payment.currency,
                        status=RefundStatus.PROCESSED.value,
                        reason="Webhook refund processed",
                    )
                )
                if payment.subscription_id:
                    sub = (
                        await db.execute(
                            select(Subscription).where(Subscription.id == payment.subscription_id)
                        )
                    ).scalar_one_or_none()
                    if sub is not None:
                        sub.status = SubscriptionStatus.REFUNDED.value
                        await credit_service.apply_refund_credit_adjustment(
                            db,
                            subscription=sub,
                            refund_id=rfnd.id if "rfnd" in locals() else uuid4(),
                            reason="Webhook refund processed",
                        )
    else:
        processing_status = "IGNORED"

    db.add(
        WebhookEvent(
            provider="RAZORPAY",
            event_id=event_id,
            event_type=event_type,
            payload_hash=payload_hash,
            hotel_id=resolved_hotel_id,
            processing_status=processing_status,
            raw_payload=payload,
        )
    )
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        return {"status": "duplicate_ignored", "event_id": event_id, "event_type": event_type}

    return {"status": processing_status.lower(), "event_id": event_id, "event_type": event_type}


async def list_student_subscriptions(
    db: AsyncSession,
    student_user: User,
) -> List[SubscriptionDetailResponse]:
    await set_rls_bypass(db, True)
    subs = (
        await db.execute(
            select(Subscription)
            .where(Subscription.student_user_id == student_user.id)
            .order_by(Subscription.created_at.desc())
        )
    ).scalars().all()

    dirty = False
    for sub in subs:
        if await sync_subscription_expiry(db, sub):
            dirty = True
    if dirty:
        await db.commit()

    return [await build_subscription_detail(db, s) for s in subs]


async def list_student_payments(
    db: AsyncSession,
    student_user: User,
) -> List[StudentPaymentHistoryItem]:
    await set_rls_bypass(db, True)
    rows = (
        await db.execute(
            select(PaymentRecord, Hotel.name, Subscription)
            .join(Hotel, Hotel.id == PaymentRecord.hotel_id)
            .outerjoin(Subscription, Subscription.id == PaymentRecord.subscription_id)
            .where(PaymentRecord.student_user_id == student_user.id)
            .order_by(PaymentRecord.created_at.desc())
        )
    ).all()

    payment_ids = [p.id for p, _, _ in rows]
    refunds_by_payment: Dict[UUID, List[RefundResponse]] = {}
    if payment_ids:
        refund_rows = (
            await db.execute(
                select(RefundRecord)
                .where(RefundRecord.payment_id.in_(payment_ids))
                .order_by(RefundRecord.created_at.desc())
            )
        ).scalars().all()
        for r in refund_rows:
            refunds_by_payment.setdefault(r.payment_id, []).append(
                RefundResponse(
                    id=r.id,
                    hotel_id=r.hotel_id,
                    payment_id=r.payment_id,
                    subscription_id=r.subscription_id,
                    provider=r.provider,
                    provider_refund_id=r.provider_refund_id,
                    amount_paise=r.amount_paise,
                    currency=r.currency,
                    status=r.status,
                    reason=r.reason,
                    initiated_by_user_id=r.initiated_by_user_id,
                    created_at=r.created_at,
                )
            )

    items: List[StudentPaymentHistoryItem] = []
    for pay, h_name, sub in rows:
        plan_name = None
        if sub is not None and isinstance(sub.plan_snapshot, dict):
            plan_name = sub.plan_snapshot.get("name")
        items.append(
            StudentPaymentHistoryItem(
                id=pay.id,
                hotel_id=pay.hotel_id,
                hotel_name=h_name,
                subscription_id=pay.subscription_id,
                plan_name=plan_name,
                provider=pay.provider,
                provider_order_id=pay.provider_order_id,
                provider_payment_id=pay.provider_payment_id,
                payment_method=pay.payment_method,
                amount_paise=pay.amount_paise,
                currency=pay.currency,
                status=pay.status,
                is_manual=pay.is_manual,
                reference=pay.reference,
                failure_reason=pay.failure_reason,
                refunds=refunds_by_payment.get(pay.id, []),
                created_at=pay.created_at,
            )
        )
    return items


async def get_student_subscription_detail(
    db: AsyncSession,
    student_user: User,
    subscription_id: UUID,
) -> SubscriptionDetailResponse:
    await set_rls_bypass(db, True)
    sub = (
        await db.execute(select(Subscription).where(Subscription.id == subscription_id))
    ).scalar_one_or_none()
    if sub is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subscription not found")
    if sub.student_user_id != student_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for this subscription")

    if await sync_subscription_expiry(db, sub):
        await db.commit()

    return await build_subscription_detail(db, sub)


async def cancel_student_subscription(
    db: AsyncSession,
    student_user: User,
    subscription_id: UUID,
    reason: str,
) -> SubscriptionDetailResponse:
    await set_rls_bypass(db, True)
    sub = (
        await db.execute(select(Subscription).where(Subscription.id == subscription_id))
    ).scalar_one_or_none()
    if sub is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subscription not found")
    if sub.student_user_id != student_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for this subscription")

    if sub.status not in (SubscriptionStatus.PENDING_PAYMENT.value, SubscriptionStatus.ACTIVE.value):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot cancel subscription in status {sub.status}",
        )

    sub.status = SubscriptionStatus.CANCELLED.value
    sub.cancelled_at = utcnow()
    sub.cancellation_reason = reason.strip()
    sub.meals_remaining = 0

    record_audit_log(
        db,
        hotel_id=sub.hotel_id,
        actor_user_id=student_user.id,
        action="subscription.cancelled",
        resource_type="subscription",
        resource_id=str(sub.id),
        details={"reason": sub.cancellation_reason},
    )
    await db.commit()
    await db.refresh(sub)
    return await build_subscription_detail(db, sub)


async def record_manual_offline_payment(
    db: AsyncSession,
    hotel: Hotel,
    owner_user: User,
    payload: ManualPaymentCreateRequest,
) -> PaymentLedgerResponse:
    subscription: Optional[Subscription] = None
    student_id = payload.student_user_id

    if payload.subscription_id is not None:
        subscription = (
            await db.execute(
                select(Subscription).where(
                    Subscription.id == payload.subscription_id,
                    Subscription.hotel_id == hotel.id,
                )
            )
        ).scalar_one_or_none()
        if subscription is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Subscription not found in this hotel",
            )
        ensure_tenant_match(subscription.hotel_id, hotel.id)
        if subscription.status != SubscriptionStatus.PENDING_PAYMENT.value:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Subscription is already {subscription.status}",
            )
        if payload.amount_paise < subscription.amount_paise:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Manual payment amount is less than subscription price",
            )
        student_id = subscription.student_user_id

    payment = PaymentRecord(
        hotel_id=hotel.id,
        subscription_id=subscription.id if subscription else None,
        student_user_id=student_id,
        provider="MANUAL_OFFLINE",
        provider_payment_id=f"manual_{uuid4().hex[:16]}",
        amount_paise=payload.amount_paise,
        currency="INR",
        status=PaymentStatus.RECORDED_OFFLINE.value,
        payment_method=payload.payment_method,
        is_manual=True,
        recorded_by_user_id=owner_user.id,
        reference=payload.reference.strip(),
        metadata_json={"notes": payload.notes} if payload.notes else {},
    )
    db.add(payment)
    await db.flush()

    if subscription is not None:
        await _activate_subscription_and_issue_credits_once(db, subscription)

    record_audit_log(
        db,
        hotel_id=hotel.id,
        actor_user_id=owner_user.id,
        action="payment.manual_offline_recorded",
        resource_type="payment",
        resource_id=str(payment.id),
        details={
            "amount_paise": payload.amount_paise,
            "payment_method": payload.payment_method,
            "reference": payment.reference,
            "subscription_id": str(subscription.id) if subscription else None,
        },
    )
    await db.commit()
    await db.refresh(payment)
    serialized_pay = serialize_payment(payment, recorded_by_email=owner_user.email)

    if subscription is not None and student_id is not None:
        from app.models.notification import NotificationEventType
        from app.services import notification_service

        await notification_service.emit_notification_safe(
            db,
            user_id=student_id,
            hotel_id=hotel.id,
            event_type=NotificationEventType.PAYMENT_CONFIRMATION.value,
            title=f"Offline Payment Recorded — {hotel.name}",
            body=(
                f"A manual payment of ₹{payload.amount_paise / 100:.2f} ({payload.payment_method}) "
                f"was recorded by {hotel.name}. Your meal subscription is now active."
            ),
            payload={"payment_id": str(serialized_pay.id), "subscription_id": str(subscription.id)},
            dedup_key=f"pay_confirm_manual:{serialized_pay.id}",
        )

    return serialized_pay


async def issue_refund(
    db: AsyncSession,
    hotel: Hotel,
    owner_user: User,
    payment_id: UUID,
    payload: RefundCreateRequest,
) -> RefundResponse:
    payment = (
        await db.execute(
            select(PaymentRecord).where(
                PaymentRecord.id == payment_id,
                PaymentRecord.hotel_id == hotel.id,
            )
        )
    ).scalar_one_or_none()
    if payment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found")
    ensure_tenant_match(payment.hotel_id, hotel.id)

    if payment.status not in (
        PaymentStatus.CAPTURED.value,
        PaymentStatus.RECORDED_OFFLINE.value,
        PaymentStatus.PAID.value,
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot refund a payment with status {payment.status}",
        )

    already_refunded = (
        await db.execute(
            select(func.coalesce(func.sum(RefundRecord.amount_paise), 0)).where(
                RefundRecord.payment_id == payment.id,
                RefundRecord.status == RefundStatus.PROCESSED.value,
            )
        )
    ).scalar() or 0

    refund_amount = payload.amount_paise or (payment.amount_paise - int(already_refunded))
    if refund_amount <= 0 or int(already_refunded) + refund_amount > payment.amount_paise:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Refund amount exceeds remaining refundable payment balance",
        )

    if payment.is_manual or not payment.provider_payment_id:
        provider_refund_id = f"rfnd_manual_{uuid4().hex[:12]}"
    else:
        provider = get_payment_provider()
        res = await provider.create_refund(
            provider_payment_id=payment.provider_payment_id,
            amount_paise=refund_amount,
            notes={"hotel_id": str(hotel.id), "reason": payload.reason},
        )
        provider_refund_id = res.provider_refund_id

    refund = RefundRecord(
        hotel_id=hotel.id,
        payment_id=payment.id,
        subscription_id=payment.subscription_id,
        provider=payment.provider,
        provider_refund_id=provider_refund_id,
        amount_paise=refund_amount,
        currency=payment.currency,
        status=RefundStatus.PROCESSED.value,
        reason=payload.reason.strip(),
        initiated_by_user_id=owner_user.id,
    )
    db.add(refund)
    await db.flush()

    if payment.subscription_id is not None:
        sub = (
            await db.execute(
                select(Subscription).where(
                    Subscription.id == payment.subscription_id,
                    Subscription.hotel_id == hotel.id,
                )
            )
        ).scalar_one_or_none()
        if sub is not None:
            sub.status = SubscriptionStatus.REFUNDED.value
            await credit_service.apply_refund_credit_adjustment(
                db,
                subscription=sub,
                refund_id=refund.id,
                reason=refund.reason,
                actor_user_id=owner_user.id,
            )

    if payment.payment_order_id is not None and int(already_refunded) + refund_amount == payment.amount_paise:
        order = (
            await db.execute(select(PaymentOrder).where(PaymentOrder.id == payment.payment_order_id))
        ).scalar_one_or_none()
        if order is not None:
            order.status = PaymentOrderStatus.REFUNDED.value

    await db.flush()
    record_audit_log(
        db,
        hotel_id=hotel.id,
        actor_user_id=owner_user.id,
        action="payment.refund_issued",
        resource_type="refund",
        resource_id=str(refund.id),
        details={
            "payment_id": str(payment.id),
            "amount_paise": refund_amount,
            "reason": refund.reason,
        },
    )
    await db.commit()
    await db.refresh(refund)
    return serialize_refund(refund)


async def reconcile_hotel_payments(
    db: AsyncSession,
    hotel: Hotel,
    owner_user: User,
) -> ReconciliationResponse:
    orders = (
        await db.execute(
            select(PaymentOrder).where(
                PaymentOrder.hotel_id == hotel.id,
                PaymentOrder.status.in_(
                    [PaymentOrderStatus.CREATED.value, PaymentOrderStatus.ATTEMPTED.value]
                ),
            )
        )
    ).scalars().all()

    provider = get_payment_provider()
    reconciled_paid = 0
    reconciled_failed = 0
    unchanged = 0

    for order in orders:
        provider_payments = await provider.fetch_order_payments(order.provider_order_id)
        if not provider_payments:
            unchanged += 1
            continue

        captured = next((p for p in provider_payments if p.status == "captured"), None)
        sub = (
            await db.execute(
                select(Subscription).where(Subscription.id == order.subscription_id)
            )
        ).scalar_one_or_none()
        if sub is None:
            unchanged += 1
            continue

        if captured is not None and captured.amount_paise >= sub.amount_paise:
            await _record_captured_payment_and_activate(
                db,
                order=order,
                subscription=sub,
                provider_payment_id=captured.provider_payment_id,
                amount_paise=captured.amount_paise,
                payment_method=captured.method,
                actor_user_id=owner_user.id,
                source="reconciliation",
            )
            reconciled_paid += 1
            continue

        failed = next((p for p in provider_payments if p.status == "failed"), None)
        if failed is not None:
            await _record_failed_payment(
                db,
                order=order,
                subscription=sub,
                provider_payment_id=failed.provider_payment_id,
                amount_paise=failed.amount_paise or order.amount_paise,
                payment_method=failed.method,
                failure_reason=failed.failure_reason or "Failed during reconciliation",
                actor_user_id=owner_user.id,
                source="reconciliation",
            )
            reconciled_failed += 1
            continue

        unchanged += 1

    await db.commit()
    return ReconciliationResponse(
        checked=len(orders),
        reconciled_paid=reconciled_paid,
        reconciled_failed=reconciled_failed,
        unchanged=unchanged,
    )
