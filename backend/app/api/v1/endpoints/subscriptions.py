from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.database import get_db
from app.models.user import User
from app.schemas.subscription_payment import (
    CancelSubscriptionRequest,
    CheckoutOrderResponse,
    StudentPaymentHistoryItem,
    SubscriptionDetailResponse,
    SubscriptionOrderCreateRequest,
    VerifyCheckoutPaymentRequest,
)
from app.services import subscription_payment_service

router = APIRouter()


@router.post(
    "/orders",
    response_model=CheckoutOrderResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a pending subscription and server-side Razorpay test order",
)
async def create_subscription_order(
    payload: SubscriptionOrderCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CheckoutOrderResponse:
    return await subscription_payment_service.create_subscription_order(
        db,
        student_user=current_user,
        payload=payload,
    )


@router.get(
    "/my",
    response_model=List[SubscriptionDetailResponse],
    summary="List all subscriptions for the authenticated student",
)
async def list_my_subscriptions(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[SubscriptionDetailResponse]:
    return await subscription_payment_service.list_student_subscriptions(db, current_user)


@router.get(
    "/my-payments",
    response_model=List[StudentPaymentHistoryItem],
    summary="List all payment records and refunds for the authenticated student",
)
async def list_my_payments(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[StudentPaymentHistoryItem]:
    return await subscription_payment_service.list_student_payments(db, current_user)


@router.get(
    "/{subscription_id}",
    response_model=SubscriptionDetailResponse,
    summary="Get subscription status, credits, and immutable payment history",
)
async def get_subscription_detail(
    subscription_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SubscriptionDetailResponse:
    return await subscription_payment_service.get_student_subscription_detail(
        db,
        student_user=current_user,
        subscription_id=subscription_id,
    )


@router.post(
    "/{subscription_id}/verify-payment",
    response_model=SubscriptionDetailResponse,
    summary="Verify Razorpay checkout signature server-side and activate subscription",
)
async def verify_subscription_payment(
    subscription_id: UUID,
    payload: VerifyCheckoutPaymentRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SubscriptionDetailResponse:
    return await subscription_payment_service.verify_checkout_payment(
        db,
        student_user=current_user,
        subscription_id=subscription_id,
        payload=payload,
    )


@router.post(
    "/{subscription_id}/sandbox-simulate-payment",
    response_model=SubscriptionDetailResponse,
    summary="Development-only helper completing sandbox_local payment via server-side HMAC verification",
)
async def sandbox_simulate_payment(
    subscription_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SubscriptionDetailResponse:
    if (
        settings.ENVIRONMENT.strip().lower() != "development"
        or settings.RAZORPAY_MODE.strip().lower() != "sandbox_local"
        or settings.ALLOW_LIVE_PAYMENTS
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Sandbox payment simulation is disabled outside local sandbox_local development",
        )
    detail = await subscription_payment_service.get_student_subscription_detail(
        db,
        student_user=current_user,
        subscription_id=subscription_id,
    )
    latest_order = detail.latest_order
    if latest_order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No payment order found for this subscription",
        )
    from uuid import uuid4
    from app.services.payment_provider import get_payment_provider

    provider = get_payment_provider()
    pay_id = f"pay_local_{uuid4().hex[:10]}"
    sig = provider.sign_checkout_payload(latest_order.provider_order_id, pay_id)
    return await subscription_payment_service.verify_checkout_payment(
        db,
        student_user=current_user,
        subscription_id=subscription_id,
        payload=VerifyCheckoutPaymentRequest(
            razorpay_order_id=latest_order.provider_order_id,
            razorpay_payment_id=pay_id,
            razorpay_signature=sig,
            payment_method="ONLINE",
        ),
    )


@router.post(
    "/{subscription_id}/cancel",
    response_model=SubscriptionDetailResponse,
    summary="Cancel a student subscription",
)
async def cancel_subscription(
    subscription_id: UUID,
    payload: CancelSubscriptionRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SubscriptionDetailResponse:
    return await subscription_payment_service.cancel_student_subscription(
        db,
        student_user=current_user,
        subscription_id=subscription_id,
        reason=payload.reason,
    )


@router.post(
    "/webhooks/razorpay",
    status_code=status.HTTP_200_OK,
    summary="Signed and idempotent Razorpay test-mode webhook endpoint",
)
async def razorpay_webhook(
    request: Request,
    x_razorpay_signature: Optional[str] = Header(default=None),
    x_razorpay_event_id: Optional[str] = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict:
    raw_body = await request.body()
    return await subscription_payment_service.process_razorpay_webhook(
        db,
        raw_body=raw_body,
        signature=x_razorpay_signature,
        event_id_header=x_razorpay_event_id,
    )
