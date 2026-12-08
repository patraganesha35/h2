import json
from datetime import date, datetime, timedelta, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.models.hotel import Hotel, HotelMembership, HotelRole, HotelStatus
from app.models.tenant import (
    BillingModel,
    CreditExpiryPolicy,
    MealPlan,
    MealSelectionPolicy,
    PaymentRecord,
    PlanType,
    RefundRecord,
    RolloverPolicy,
    Subscription,
    SubscriptionStatus,
)
from app.models.user import User
from app.services.payment_provider import ProviderPaymentDetails, get_payment_provider


async def _create_user_and_login(
    client: AsyncClient,
    db: AsyncSession,
    *,
    email: str,
    phone: str,
    full_name: str,
) -> tuple[User, str]:
    user = User(
        full_name=full_name,
        email=email,
        phone_number=phone,
        hashed_password=hash_password("StrongPass123"),
        is_active=True,
        is_superuser=False,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    res = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPass123"},
    )
    assert res.status_code == 200
    return user, res.json()["access_token"]


async def _seed_hotel_and_plans(db: AsyncSession) -> tuple[Hotel, User, str | None, MealPlan, MealPlan]:
    hotel = Hotel(
        name="Campus Feast Mess",
        slug="campus-feast-mess",
        status=HotelStatus.APPROVED,
    )
    db.add(hotel)
    await db.commit()
    await db.refresh(hotel)

    calendar_plan = MealPlan(
        hotel_id=hotel.id,
        name="Monthly Mess Calendar",
        description="30-day Lunch and Dinner plan",
        price_paise=300000,
        duration_days=30,
        meals_per_day=2,
        plan_type=PlanType.MONTHLY,
        billing_model=BillingModel.CALENDAR_BASED,
        included_meal_types=["LUNCH", "DINNER"],
        included_credits=60,
        eligible_days=["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"],
        credit_expiry_policy=CreditExpiryPolicy.EXPIRE_ON_END,
        rollover_policy=RolloverPolicy.NO_ROLLOVER,
        cancellation_deadline_hours=3,
        meal_selection_policy=MealSelectionPolicy.DAILY_SELECTION,
        is_published=True,
        is_active=True,
    )
    credit_plan = MealPlan(
        hotel_id=hotel.id,
        name="20-Meal Flex Pack",
        description="Use 20 meals over 45 days",
        price_paise=160000,
        duration_days=45,
        meals_per_day=2,
        plan_type=PlanType.CUSTOM,
        billing_model=BillingModel.FIXED_CREDIT,
        included_meal_types=["BREAKFAST", "LUNCH"],
        included_credits=20,
        eligible_days=["monday", "tuesday", "wednesday", "thursday", "friday"],
        credit_expiry_policy=CreditExpiryPolicy.EXPIRE_AFTER_GRACE_DAYS,
        credit_grace_days=5,
        rollover_policy=RolloverPolicy.PARTIAL_ROLLOVER,
        max_rollover_credits=5,
        cancellation_deadline_hours=2,
        meal_selection_policy=MealSelectionPolicy.HYBRID_SELECTION,
        is_published=True,
        is_active=True,
    )
    owner = User(
        full_name="Feast Owner",
        email="owner.feast@mealpass.edu",
        phone_number="+919700000001",
        hashed_password=hash_password("StrongPass123"),
        is_active=True,
    )
    db.add_all([calendar_plan, credit_plan, owner])
    await db.commit()
    await db.refresh(calendar_plan)
    await db.refresh(credit_plan)
    await db.refresh(owner)

    db.add(
        HotelMembership(
            user_id=owner.id,
            hotel_id=hotel.id,
            role=HotelRole.HOTEL_OWNER,
        )
    )
    await db.commit()
    return hotel, owner, None, calendar_plan, credit_plan


@pytest.mark.asyncio
async def test_subscription_order_validation_and_date_expiry_rules(
    async_client: AsyncClient, db_session: AsyncSession
):
    hotel, _, _, calendar_plan, credit_plan = await _seed_hotel_and_plans(db_session)
    student, student_token = await _create_user_and_login(
        async_client,
        db_session,
        email="stud.rules@mealpass.edu",
        phone="+919700000002",
        full_name="Rules Student",
    )
    headers = {"Authorization": f"Bearer {student_token}"}
    today = date.today()

    # Unconfirmed terms rejected (422 Pydantic validation)
    bad_terms = await async_client.post(
        "/api/v1/subscriptions/orders",
        json={
            "hotel_id": str(hotel.id),
            "meal_plan_id": str(calendar_plan.id),
            "start_date": today.isoformat(),
            "confirm_terms": False,
        },
        headers=headers,
    )
    assert bad_terms.status_code == 422

    # Past start_date rejected
    past_start = await async_client.post(
        "/api/v1/subscriptions/orders",
        json={
            "hotel_id": str(hotel.id),
            "meal_plan_id": str(calendar_plan.id),
            "start_date": (today - timedelta(days=1)).isoformat(),
            "confirm_terms": True,
        },
        headers=headers,
    )
    assert past_start.status_code == 400

    # Unapproved hotel rejected
    pending_hotel = Hotel(
        name="Unapproved Mess",
        slug="unapproved-mess",
        status=HotelStatus.PENDING,
    )
    db_session.add(pending_hotel)
    await db_session.commit()
    await db_session.refresh(pending_hotel)

    unapproved_plan = MealPlan(
        hotel_id=pending_hotel.id,
        name="Pending Plan",
        price_paise=100000,
        duration_days=15,
        meals_per_day=1,
        is_published=True,
        is_active=True,
    )
    db_session.add(unapproved_plan)
    await db_session.commit()
    await db_session.refresh(unapproved_plan)

    unapproved_res = await async_client.post(
        "/api/v1/subscriptions/orders",
        json={
            "hotel_id": str(pending_hotel.id),
            "meal_plan_id": str(unapproved_plan.id),
            "start_date": today.isoformat(),
            "confirm_terms": True,
        },
        headers=headers,
    )
    assert unapproved_res.status_code == 404

    # Valid CALENDAR_BASED order starts as PENDING_PAYMENT with 0 issued credits
    order_res = await async_client.post(
        "/api/v1/subscriptions/orders",
        json={
            "hotel_id": str(hotel.id),
            "meal_plan_id": str(calendar_plan.id),
            "start_date": today.isoformat(),
            "confirm_terms": True,
        },
        headers=headers,
    )
    assert order_res.status_code == 201
    body = order_res.json()
    sub = body["subscription"]
    assert sub["status"] == "PENDING_PAYMENT"
    assert sub["total_credits"] == 60
    assert sub["meals_remaining"] == 0
    assert sub["credits_issued"] is False
    assert body["razorpay_key_id"].startswith("rzp_test_")
    assert body["payment_order"]["amount_paise"] == 300000

    # Future start date + FIXED_CREDIT plan: after verified payment, ACTIVE but not currently usable before start date
    future_date = today + timedelta(days=5)
    future_res = await async_client.post(
        "/api/v1/subscriptions/orders",
        json={
            "hotel_id": str(hotel.id),
            "meal_plan_id": str(credit_plan.id),
            "start_date": future_date.isoformat(),
            "confirm_terms": True,
        },
        headers=headers,
    )
    assert future_res.status_code == 201
    f_body = future_res.json()
    assert f_body["subscription"]["total_credits"] == 20

    provider = get_payment_provider()
    f_order_id = f_body["payment_order"]["provider_order_id"]
    f_pay_id = "pay_test_future_001"
    sig = provider.sign_checkout_payload(f_order_id, f_pay_id)
    verify_future = await async_client.post(
        f"/api/v1/subscriptions/{f_body['subscription']['id']}/verify-payment",
        json={
            "razorpay_order_id": f_order_id,
            "razorpay_payment_id": f_pay_id,
            "razorpay_signature": sig,
        },
        headers=headers,
    )
    assert verify_future.status_code == 200
    assert verify_future.json()["status"] == "ACTIVE"
    assert verify_future.json()["is_currently_usable"] is False

    # Date-based expiry sync: an ACTIVE subscription whose ends_at is in the past automatically transitions to EXPIRED
    expired_sub = Subscription(
        hotel_id=hotel.id,
        student_user_id=student.id,
        meal_plan_id=calendar_plan.id,
        status=SubscriptionStatus.ACTIVE,
        total_credits=30,
        meals_remaining=12,
        credits_issued=True,
        amount_paise=150000,
        starts_at=datetime.now(timezone.utc) - timedelta(days=31),
        ends_at=datetime.now(timezone.utc) - timedelta(days=1),
    )
    db_session.add(expired_sub)
    await db_session.commit()
    await db_session.refresh(expired_sub)

    get_exp = await async_client.get(f"/api/v1/subscriptions/{expired_sub.id}", headers=headers)
    assert get_exp.status_code == 200
    assert get_exp.json()["status"] == "EXPIRED"
    assert get_exp.json()["is_currently_usable"] is False


@pytest.mark.asyncio
async def test_successful_checkout_and_no_double_credits_with_webhooks(
    async_client: AsyncClient, db_session: AsyncSession
):
    hotel, _, _, calendar_plan, _ = await _seed_hotel_and_plans(db_session)
    student, student_token = await _create_user_and_login(
        async_client,
        db_session,
        email="stud.success@mealpass.edu",
        phone="+919700000003",
        full_name="Success Student",
    )
    headers = {"Authorization": f"Bearer {student_token}"}

    order_res = await async_client.post(
        "/api/v1/subscriptions/orders",
        json={
            "hotel_id": str(hotel.id),
            "meal_plan_id": str(calendar_plan.id),
            "start_date": date.today().isoformat(),
            "confirm_terms": True,
        },
        headers=headers,
    )
    assert order_res.status_code == 201
    sub_id = order_res.json()["subscription"]["id"]
    provider_order_id = order_res.json()["payment_order"]["provider_order_id"]

    # Never trust client-side tampered signature
    tampered = await async_client.post(
        f"/api/v1/subscriptions/{sub_id}/verify-payment",
        json={
            "razorpay_order_id": provider_order_id,
            "razorpay_payment_id": "pay_test_fake_001",
            "razorpay_signature": "deadbeef" * 8,
        },
        headers=headers,
    )
    assert tampered.status_code == 400

    # Verify subscription is still PENDING_PAYMENT with 0 credits
    still_pending = await async_client.get(f"/api/v1/subscriptions/{sub_id}", headers=headers)
    assert still_pending.json()["status"] == "PENDING_PAYMENT"
    assert still_pending.json()["meals_remaining"] == 0

    # Valid server-verified payment activates ACTIVE & issues credits once
    provider = get_payment_provider()
    pay_id = "pay_test_valid_001"
    valid_sig = provider.sign_checkout_payload(provider_order_id, pay_id)

    ok_res = await async_client.post(
        f"/api/v1/subscriptions/{sub_id}/verify-payment",
        json={
            "razorpay_order_id": provider_order_id,
            "razorpay_payment_id": pay_id,
            "razorpay_signature": valid_sig,
        },
        headers=headers,
    )
    assert ok_res.status_code == 200
    sub_data = ok_res.json()
    assert sub_data["status"] == "ACTIVE"
    assert sub_data["credits_issued"] is True
    assert sub_data["meals_remaining"] == 60
    assert sub_data["is_currently_usable"] is True
    assert len(sub_data["payments"]) == 1
    assert sub_data["payments"][0]["status"] == "CAPTURED"

    # Calling verify-payment again is idempotent and does NOT double-credit or duplicate ledger row
    repeat_verify = await async_client.post(
        f"/api/v1/subscriptions/{sub_id}/verify-payment",
        json={
            "razorpay_order_id": provider_order_id,
            "razorpay_payment_id": pay_id,
            "razorpay_signature": valid_sig,
        },
        headers=headers,
    )
    assert repeat_verify.status_code == 200
    assert repeat_verify.json()["meals_remaining"] == 60
    assert len(repeat_verify.json()["payments"]) == 1

    # Sending a signed payment.captured webhook after verify-payment also does NOT double-credit
    wh_payload = json.dumps(
        {
            "event": "payment.captured",
            "payload": {
                "payment": {
                    "entity": {
                        "id": pay_id,
                        "order_id": provider_order_id,
                        "amount": 300000,
                        "currency": "INR",
                        "method": "upi",
                        "status": "captured",
                    }
                }
            },
        }
    ).encode("utf-8")
    wh_sig = provider.sign_webhook_payload(wh_payload)

    wh_1 = await async_client.post(
        "/api/v1/subscriptions/webhooks/razorpay",
        content=wh_payload,
        headers={
            "X-Razorpay-Signature": wh_sig,
            "X-Razorpay-Event-Id": "evt_capture_001",
            "Content-Type": "application/json",
        },
    )
    assert wh_1.status_code == 200
    assert wh_1.json()["status"] == "processed"

    # Duplicate webhook event is idempotently ignored
    wh_2 = await async_client.post(
        "/api/v1/subscriptions/webhooks/razorpay",
        content=wh_payload,
        headers={
            "X-Razorpay-Signature": wh_sig,
            "X-Razorpay-Event-Id": "evt_capture_001",
            "Content-Type": "application/json",
        },
    )
    assert wh_2.status_code == 200
    assert wh_2.json()["status"] == "duplicate_ignored"

    # Credits remain exactly 60, and STUDENT hotel membership was auto-provisioned
    final_sub = await async_client.get(f"/api/v1/subscriptions/{sub_id}", headers=headers)
    assert final_sub.json()["meals_remaining"] == 60
    assert len(final_sub.json()["payments"]) == 1

    membership = (
        await db_session.execute(
            select(HotelMembership).where(
                HotelMembership.user_id == student.id,
                HotelMembership.hotel_id == hotel.id,
            )
        )
    ).scalar_one_or_none()
    assert membership is not None
    assert membership.role == HotelRole.STUDENT


@pytest.mark.asyncio
async def test_webhook_signature_rejection_and_failed_payment_flow(
    async_client: AsyncClient, db_session: AsyncSession
):
    hotel, _, _, calendar_plan, _ = await _seed_hotel_and_plans(db_session)
    _, student_token = await _create_user_and_login(
        async_client,
        db_session,
        email="stud.fail@mealpass.edu",
        phone="+919700000004",
        full_name="Fail Student",
    )
    headers = {"Authorization": f"Bearer {student_token}"}

    order_res = await async_client.post(
        "/api/v1/subscriptions/orders",
        json={
            "hotel_id": str(hotel.id),
            "meal_plan_id": str(calendar_plan.id),
            "start_date": date.today().isoformat(),
            "confirm_terms": True,
        },
        headers=headers,
    )
    sub_id = order_res.json()["subscription"]["id"]
    provider_order_id = order_res.json()["payment_order"]["provider_order_id"]

    # Simulated failure during checkout verification keeps subscription PENDING_PAYMENT & logs immutable FAILED record
    provider = get_payment_provider()
    fail_pay_id = "pay_test_fail_card_001"
    fail_sig = provider.sign_checkout_payload(provider_order_id, fail_pay_id)
    fail_checkout = await async_client.post(
        f"/api/v1/subscriptions/{sub_id}/verify-payment",
        json={
            "razorpay_order_id": provider_order_id,
            "razorpay_payment_id": fail_pay_id,
            "razorpay_signature": fail_sig,
        },
        headers=headers,
    )
    assert fail_checkout.status_code == 402

    # Invalid webhook signature must fail 401
    bad_wh = await async_client.post(
        "/api/v1/subscriptions/webhooks/razorpay",
        content=b'{"event":"payment.failed"}',
        headers={"X-Razorpay-Signature": "invalid-sig"},
    )
    assert bad_wh.status_code == 401

    # Valid payment.failed webhook logs FAILED payment and never activates subscription
    fail_wh_body = json.dumps(
        {
            "event": "payment.failed",
            "payload": {
                "payment": {
                    "entity": {
                        "id": "pay_wh_failed_002",
                        "order_id": provider_order_id,
                        "amount": 300000,
                        "currency": "INR",
                        "method": "card",
                        "status": "failed",
                        "error_description": "Insufficient balance in test account",
                    }
                }
            },
        }
    ).encode("utf-8")
    fail_wh_sig = provider.sign_webhook_payload(fail_wh_body)
    ok_fail_wh = await async_client.post(
        "/api/v1/subscriptions/webhooks/razorpay",
        content=fail_wh_body,
        headers={
            "X-Razorpay-Signature": fail_wh_sig,
            "X-Razorpay-Event-Id": "evt_fail_002",
        },
    )
    assert ok_fail_wh.status_code == 200
    assert ok_fail_wh.json()["status"] == "processed"

    sub_after = await async_client.get(f"/api/v1/subscriptions/{sub_id}", headers=headers)
    data = sub_after.json()
    assert data["status"] == "PENDING_PAYMENT"
    assert data["credits_issued"] is False
    assert data["meals_remaining"] == 0
    assert len(data["payments"]) == 2
    assert all(p["status"] == "FAILED" for p in data["payments"])


@pytest.mark.asyncio
async def test_manual_payments_refunds_reconciliation_and_tenant_isolation(
    async_client: AsyncClient, db_session: AsyncSession
):
    hotel_a, owner_a, _, plan_a, _ = await _seed_hotel_and_plans(db_session)

    # Log in Owner A
    owner_login = await async_client.post(
        "/api/v1/auth/login",
        json={"email": owner_a.email, "password": "StrongPass123"},
    )
    assert owner_login.status_code == 200, owner_login.text
    owner_a_token = owner_login.json()["access_token"]
    owner_a_headers = {"Authorization": f"Bearer {owner_a_token}"}

    # Staff & Manager at Hotel A cannot touch owner-only payment/refund/reconcile endpoints
    staff_a, staff_a_token = await _create_user_and_login(
        async_client,
        db_session,
        email="staff.a@mealpass.edu",
        phone="+919700000005",
        full_name="Staff A",
    )
    db_session.add(
        HotelMembership(
            user_id=staff_a.id,
            hotel_id=hotel_a.id,
            role=HotelRole.HOTEL_STAFF,
        )
    )
    await db_session.commit()
    staff_headers = {"Authorization": f"Bearer {staff_a_token}"}

    student, student_token = await _create_user_and_login(
        async_client,
        db_session,
        email="stud.manual@mealpass.edu",
        phone="+919700000006",
        full_name="Manual Student",
    )
    student_headers = {"Authorization": f"Bearer {student_token}"}

    # Student creates order at Hotel A
    order_res = await async_client.post(
        "/api/v1/subscriptions/orders",
        json={
            "hotel_id": str(hotel_a.id),
            "meal_plan_id": str(plan_a.id),
            "start_date": date.today().isoformat(),
            "confirm_terms": True,
        },
        headers=student_headers,
    )
    sub_id = order_res.json()["subscription"]["id"]
    order_provider_id = order_res.json()["payment_order"]["provider_order_id"]

    # Staff cannot record manual payment (403)
    forbidden_manual = await async_client.post(
        f"/api/v1/hotels/{hotel_a.id}/payments/manual",
        json={
            "subscription_id": sub_id,
            "amount_paise": 300000,
            "payment_method": "CASH",
            "reference": "RCPT-STAFF-FAIL",
        },
        headers=staff_headers,
    )
    assert forbidden_manual.status_code == 403

    # Owner cannot activate with underpayment (400)
    underpay = await async_client.post(
        f"/api/v1/hotels/{hotel_a.id}/payments/manual",
        json={
            "subscription_id": sub_id,
            "amount_paise": 10000,
            "payment_method": "CASH",
            "reference": "RCPT-PARTIAL",
        },
        headers=owner_a_headers,
    )
    assert underpay.status_code == 400

    # Owner A records full CASH offline payment -> activates subscription + records recorded_by_user_id
    manual_ok = await async_client.post(
        f"/api/v1/hotels/{hotel_a.id}/payments/manual",
        json={
            "subscription_id": sub_id,
            "amount_paise": 300000,
            "payment_method": "CASH",
            "reference": "CASH-DESK-2026-001",
            "notes": "Paid at mess counter",
        },
        headers=owner_a_headers,
    )
    assert manual_ok.status_code == 201
    manual_data = manual_ok.json()
    assert manual_data["is_manual"] is True
    assert manual_data["status"] == "RECORDED_OFFLINE"
    assert manual_data["recorded_by_user_id"] == str(owner_a.id)
    assert manual_data["payment_method"] == "CASH"
    payment_id = manual_data["id"]

    sub_active = await async_client.get(f"/api/v1/subscriptions/{sub_id}", headers=student_headers)
    assert sub_active.json()["status"] == "ACTIVE"
    assert sub_active.json()["meals_remaining"] == 60

    # Over-refund blocked
    over_refund = await async_client.post(
        f"/api/v1/hotels/{hotel_a.id}/payments/{payment_id}/refund",
        json={"amount_paise": 400000, "reason": "Too big"},
        headers=owner_a_headers,
    )
    assert over_refund.status_code == 400

    # Owner A issues full refund -> creates immutable RefundRecord and marks subscription REFUNDED with 0 meals
    refund_ok = await async_client.post(
        f"/api/v1/hotels/{hotel_a.id}/payments/{payment_id}/refund",
        json={"amount_paise": 300000, "reason": "Student transferred hostel"},
        headers=owner_a_headers,
    )
    assert refund_ok.status_code == 201
    assert refund_ok.json()["status"] == "PROCESSED"
    assert refund_ok.json()["amount_paise"] == 300000

    sub_refunded = await async_client.get(f"/api/v1/subscriptions/{sub_id}", headers=student_headers)
    assert sub_refunded.json()["status"] == "REFUNDED"
    assert sub_refunded.json()["meals_remaining"] == 0

    # Create a second pending order and simulate missed webhook capture detected via reconcile
    order2_res = await async_client.post(
        "/api/v1/subscriptions/orders",
        json={
            "hotel_id": str(hotel_a.id),
            "meal_plan_id": str(plan_a.id),
            "start_date": date.today().isoformat(),
            "confirm_terms": True,
        },
        headers=student_headers,
    )
    sub2_id = order2_res.json()["subscription"]["id"]
    order2_provider_id = order2_res.json()["payment_order"]["provider_order_id"]

    provider = get_payment_provider()
    provider.register_sandbox_payment(
        ProviderPaymentDetails(
            provider_payment_id="pay_reconciled_001",
            provider_order_id=order2_provider_id,
            amount_paise=300000,
            currency="INR",
            status="captured",
            method="UPI",
        )
    )

    reconcile_res = await async_client.post(
        f"/api/v1/hotels/{hotel_a.id}/payments/reconcile",
        headers=owner_a_headers,
    )
    assert reconcile_res.status_code == 200
    assert reconcile_res.json()["reconciled_paid"] >= 1

    sub2_after = await async_client.get(f"/api/v1/subscriptions/{sub2_id}", headers=student_headers)
    assert sub2_after.json()["status"] == "ACTIVE"
    assert sub2_after.json()["meals_remaining"] == 60

    # Tenant isolation: Hotel B owner cannot inspect/manual-record/refund/reconcile Hotel A payments
    hotel_b = Hotel(name="Hotel B", slug="hotel-b-payments", status=HotelStatus.APPROVED)
    owner_b, owner_b_token = await _create_user_and_login(
        async_client,
        db_session,
        email="owner.b.pay@mealpass.edu",
        phone="+919700000007",
        full_name="Owner B",
    )
    db_session.add(hotel_b)
    await db_session.commit()
    await db_session.refresh(hotel_b)
    db_session.add(
        HotelMembership(
            user_id=owner_b.id,
            hotel_id=hotel_b.id,
            role=HotelRole.HOTEL_OWNER,
        )
    )
    await db_session.commit()

    owner_b_headers = {"Authorization": f"Bearer {owner_b_token}"}
    cross_list = await async_client.get(
        f"/api/v1/hotels/{hotel_a.id}/payments",
        headers=owner_b_headers,
    )
    assert cross_list.status_code == 403

    cross_refunds = await async_client.get(
        f"/api/v1/hotels/{hotel_a.id}/refunds",
        headers=owner_b_headers,
    )
    assert cross_refunds.status_code == 403

    # Verify unused order_provider_id check / immutable records count
    db_payments = (
        await db_session.execute(
            select(PaymentRecord).where(PaymentRecord.hotel_id == hotel_a.id)
        )
    ).scalars().all()
    assert len(db_payments) >= 2
    db_refunds = (
        await db_session.execute(
            select(RefundRecord).where(RefundRecord.hotel_id == hotel_a.id)
        )
    ).scalars().all()
    assert len(db_refunds) == 1
