import asyncio
from datetime import date, datetime, timedelta, timezone
from uuid import UUID

import pytest
from fastapi import HTTPException
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.core.timezone_utils import resolve_timezone
from app.models.hotel import Hotel, HotelMembership, HotelRole, HotelStatus
from app.models.tenant import (
    CreditAccount,
    CreditExpiryPolicy,
    CreditTransaction,
    CreditTransactionType,
    MealCancellation,
    MealPlan,
    MealSelectionPolicy,
    PlanType,
    RolloverPolicy,
    Subscription,
    SubscriptionStatus,
)
from app.models.user import User
from app.schemas.credit import MealBookRequest, MealCancelRequest
from app.services import credit_service
from app.services.payment_provider import get_payment_provider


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
    assert res.status_code == 200, res.text
    return user, res.json()["access_token"]


async def _seed_hotel_plan_and_active_sub(
    client: AsyncClient,
    db: AsyncSession,
    *,
    credits: int = 20,
    expiry_policy: CreditExpiryPolicy = CreditExpiryPolicy.EXPIRE_ON_END,
    grace_days: int = 0,
    rollover_policy: RolloverPolicy = RolloverPolicy.NO_ROLLOVER,
    max_rollover: int = 0,
    suffix: str = "1",
) -> tuple[Hotel, User, str, User, str, MealPlan, str]:
    owner, owner_token = await _create_user_and_login(
        client,
        db,
        email=f"owner.credit.{suffix}@mealpass.edu",
        phone=f"+919600001{suffix.zfill(3)}",
        full_name=f"Owner {suffix}",
    )
    hotel = Hotel(
        name=f"Credit Mess {suffix}",
        slug=f"credit-mess-{suffix}",
        status=HotelStatus.APPROVED,
        settings={
            "auto_accept_subscribers": True,
            "payout_account_label": "",
            "payout_upi_or_bank": "",
            "notifications_enabled": True,
            "timezone": "Asia/Kolkata",
            "meal_service_windows": {
                "BREAKFAST": {"service_start": "08:00", "service_end": "10:00", "deadline_hours_before": 3},
                "LUNCH": {"service_start": "13:00", "service_end": "14:30", "deadline_hours_before": 3},
                "EVENING_SNACKS": {"service_start": "17:00", "service_end": "18:30", "deadline_hours_before": 2},
                "DINNER": {"service_start": "20:00", "service_end": "22:00", "deadline_hours_before": 3},
            },
            "default_credit_expiry_policy": expiry_policy.value,
            "default_credit_grace_days": grace_days,
            "default_rollover_policy": rollover_policy.value,
            "default_max_rollover_credits": max_rollover,
            "service_days": ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"],
            "min_subscription_validity_days": 1,
            "max_subscription_validity_days": 365,
        },
    )
    db.add(hotel)
    await db.commit()
    await db.refresh(hotel)

    db.add(HotelMembership(user_id=owner.id, hotel_id=hotel.id, role=HotelRole.HOTEL_OWNER))

    plan = MealPlan(
        hotel_id=hotel.id,
        name=f"20-Credit Monthly Plan {suffix}",
        description="20 meal credits with configurable rollover",
        price_paise=250000,
        plan_type=PlanType.MONTHLY,
        billing_model="FIXED_CREDIT",
        included_meal_types=["BREAKFAST", "LUNCH", "DINNER"],
        included_credits=credits,
        eligible_days=["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"],
        duration_days=30,
        meals_per_day=2,
        credit_expiry_policy=expiry_policy,
        credit_grace_days=grace_days,
        rollover_policy=rollover_policy,
        max_rollover_credits=max_rollover,
        cancellation_deadline_hours=3,
        meal_selection_policy=MealSelectionPolicy.DAILY_SELECTION,
        is_published=True,
        is_active=True,
    )
    db.add(plan)
    await db.commit()
    await db.refresh(plan)

    student, student_token = await _create_user_and_login(
        client,
        db,
        email=f"stud.credit.{suffix}@mealpass.edu",
        phone=f"+919600002{suffix.zfill(3)}",
        full_name=f"Student {suffix}",
    )
    stud_headers = {"Authorization": f"Bearer {student_token}"}

    order_res = await client.post(
        "/api/v1/subscriptions/orders",
        json={
            "hotel_id": str(hotel.id),
            "meal_plan_id": str(plan.id),
            "start_date": date.today().isoformat(),
            "confirm_terms": True,
        },
        headers=stud_headers,
    )
    assert order_res.status_code == 201, order_res.text
    sub_id = order_res.json()["subscription"]["id"]
    order_id = order_res.json()["payment_order"]["provider_order_id"]

    provider = get_payment_provider()
    pay_id = f"pay_credit_{suffix}"
    sig = provider.sign_checkout_payload(order_id, pay_id)
    verify_res = await client.post(
        f"/api/v1/subscriptions/{sub_id}/verify-payment",
        json={
            "razorpay_order_id": order_id,
            "razorpay_payment_id": pay_id,
            "razorpay_signature": sig,
        },
        headers=stud_headers,
    )
    assert verify_res.status_code == 200, verify_res.text
    return hotel, owner, owner_token, student, student_token, plan, sub_id


@pytest.mark.asyncio
async def test_credit_account_ledger_immutability_adjustments_closure_and_refund(
    async_client: AsyncClient, db_session: AsyncSession
):
    hotel, owner, owner_token, student, student_token, _, sub_id = await _seed_hotel_plan_and_active_sub(
        async_client, db_session, credits=20, suffix="ledger1"
    )
    stud_headers = {"Authorization": f"Bearer {student_token}"}
    owner_headers = {"Authorization": f"Bearer {owner_token}"}

    # Verify wallet & INITIAL_CREDIT (+20)
    wallet_res = await async_client.get("/api/v1/credits/wallet", headers=stud_headers)
    assert wallet_res.status_code == 200
    wallet = wallet_res.json()
    assert wallet["total_available_credits"] == 20
    assert len(wallet["accounts"]) == 1
    assert wallet["accounts"][0]["current_balance"] == 20
    assert wallet["accounts"][0]["is_reconciled"] is True
    assert wallet["recent_transactions"][0]["transaction_type"] == "INITIAL_CREDIT"
    assert wallet["recent_transactions"][0]["amount"] == 20

    # Historical CreditTransaction records cannot be updated or deleted
    hotel_id_str = str(hotel.id)
    tx_row = (
        await db_session.execute(
            select(CreditTransaction).where(CreditTransaction.hotel_id == hotel.id)
        )
    ).scalar_one()
    with pytest.raises(ValueError, match="immutable"):
        tx_row.amount = 999
        await db_session.flush()
    await db_session.rollback()

    # Manual owner ADMIN_ADJUSTMENT (+3 bonus credits)
    adj_plus = await async_client.post(
        f"/api/v1/hotels/{hotel_id_str}/credits/accounts/{sub_id}/adjust",
        json={"amount": 3, "description": "Compensation bonus meals"},
        headers=owner_headers,
    )
    assert adj_plus.status_code == 200
    assert adj_plus.json()["account"]["current_balance"] == 23

    # Over-deduction below 0 rejected
    too_negative = await async_client.post(
        f"/api/v1/hotels/{hotel_id_str}/credits/accounts/{sub_id}/adjust",
        json={"amount": -100, "description": "Invalid debit"},
        headers=owner_headers,
    )
    assert too_negative.status_code == 400

    # Hotel closure compensation (+1 HOTEL_CLOSED), duplicate closure blocked
    tomorrow = date.today() + timedelta(days=1)
    closure_res = await async_client.post(
        f"/api/v1/hotels/{hotel_id_str}/credits/closures",
        json={"closure_date": tomorrow.isoformat(), "meal_type": "LUNCH", "reason": "Campus holiday"},
        headers=owner_headers,
    )
    assert closure_res.status_code == 201
    assert closure_res.json()["compensated_accounts"] == 1

    dup_closure = await async_client.post(
        f"/api/v1/hotels/{hotel_id_str}/credits/closures",
        json={"closure_date": tomorrow.isoformat(), "meal_type": "LUNCH", "reason": "Duplicate"},
        headers=owner_headers,
    )
    assert dup_closure.status_code == 409

    # Expected meal count on closed slot must be 0
    exp_res = await async_client.get(
        f"/api/v1/hotels/{hotel_id_str}/credits/expected-meals",
        params={"target_date": tomorrow.isoformat()},
        headers=owner_headers,
    )
    assert exp_res.status_code == 200
    lunch_item = next(i for i in exp_res.json() if i["meal_type"] == "LUNCH")
    assert lunch_item["is_hotel_closed"] is True
    assert lunch_item["expected_meal_count"] == 0

    # Issuing payment refund triggers REFUND_ADJUSTMENT (-24) -> balance 0
    payments_res = await async_client.get(
        f"/api/v1/hotels/{hotel_id_str}/payments", headers=owner_headers
    )
    pay_id = payments_res.json()["items"][0]["id"]
    refund_res = await async_client.post(
        f"/api/v1/hotels/{hotel_id_str}/payments/{pay_id}/refund",
        json={"reason": "Student withdrew admission"},
        headers=owner_headers,
    )
    assert refund_res.status_code == 201

    acct_after = await async_client.get(f"/api/v1/credits/accounts/{sub_id}", headers=stud_headers)
    assert acct_after.status_code == 200
    assert acct_after.json()["account"]["status"] == "REFUNDED"
    assert acct_after.json()["account"]["current_balance"] == 0
    tx_types = [t["transaction_type"] for t in acct_after.json()["transactions"]]
    assert "REFUND_ADJUSTMENT" in tx_types
    assert "HOTEL_CLOSED" in tx_types
    assert "ADMIN_ADJUSTMENT" in tx_types
    assert "INITIAL_CREDIT" in tx_types


@pytest.mark.asyncio
async def test_cancellation_deadlines_timezone_consumed_block_and_expected_count(
    async_client: AsyncClient, db_session: AsyncSession
):
    hotel, _, owner_token, student, student_token, _, sub_id = await _seed_hotel_plan_and_active_sub(
        async_client, db_session, credits=20, suffix="deadlines"
    )
    stud_headers = {"Authorization": f"Bearer {student_token}"}
    owner_headers = {"Authorization": f"Bearer {owner_token}"}
    ist = resolve_timezone("Asia/Kolkata")
    sub_uuid = UUID(sub_id)

    target_date = date.today() + timedelta(days=2)
    other_date = date.today() + timedelta(days=3)

    # 1) Book target_date LUNCH -> reserved=1, available=19
    await credit_service.book_upcoming_meal(
        db_session,
        student_user=student,
        payload=MealBookRequest(subscription_id=sub_uuid, meal_date=target_date, meal_type="LUNCH"),
        now_utc=datetime.combine(target_date, datetime.min.time(), tzinfo=ist).replace(hour=8, minute=0).astimezone(timezone.utc),
    )

    exp_before = await credit_service.compute_expected_meal_count(db_session, hotel, target_date, "LUNCH")
    assert exp_before.expected_meal_count == 1

    # 2) Cancel strictly at 09:59:59 IST (Lunch at 13:00, Deadline at 10:00 IST -> APPROVED)
    before_deadline_ist = datetime(
        target_date.year, target_date.month, target_date.day, 9, 59, 59, tzinfo=ist
    )
    cancel_ok = await credit_service.cancel_upcoming_meal(
        db_session,
        student_user=student,
        payload=MealCancelRequest(
            subscription_id=sub_uuid,
            meal_date=target_date,
            meal_type="LUNCH",
            reason="Attending lab outside campus",
        ),
        now_utc=before_deadline_ist.astimezone(timezone.utc),
    )
    assert cancel_ok.status == "CANCELLED"
    assert cancel_ok.credits_restored == 1
    assert cancel_ok.new_available_balance == 20
    assert cancel_ok.expected_meal_count == 0

    # 3) Duplicate cancellation rejected (409)
    with pytest.raises(HTTPException) as dup_exc:
        await credit_service.cancel_upcoming_meal(
            db_session,
            student_user=student,
            payload=MealCancelRequest(subscription_id=sub_uuid, meal_date=target_date, meal_type="LUNCH"),
            now_utc=before_deadline_ist.astimezone(timezone.utc),
        )
    assert dup_exc.value.status_code == 409

    # 4) Exact deadline boundary 10:00:00 IST & 10:05:00 IST rejected with deadline explanation
    at_deadline_ist = datetime(
        other_date.year, other_date.month, other_date.day, 10, 0, 0, tzinfo=ist
    )
    with pytest.raises(HTTPException) as late_exc:
        await credit_service.cancel_upcoming_meal(
            db_session,
            student_user=student,
            payload=MealCancelRequest(subscription_id=sub_uuid, meal_date=other_date, meal_type="LUNCH"),
            now_utc=at_deadline_ist.astimezone(timezone.utc),
        )
    assert late_exc.value.status_code == 400
    assert "10:00" in late_exc.value.detail
    assert "Asia/Kolkata" in late_exc.value.detail

    # 5) After service completion (15:00 IST > 14:30 service_end) rejected
    after_service_ist = datetime(
        other_date.year, other_date.month, other_date.day, 15, 0, 0, tzinfo=ist
    )
    with pytest.raises(HTTPException) as post_exc:
        await credit_service.cancel_upcoming_meal(
            db_session,
            student_user=student,
            payload=MealCancelRequest(subscription_id=sub_uuid, meal_date=other_date, meal_type="LUNCH"),
            now_utc=after_service_ist.astimezone(timezone.utc),
        )
    assert post_exc.value.status_code == 400
    assert "already completed" in post_exc.value.detail

    # 6) Deduct meal as MEAL_CONSUMED, then prevent cancelling already-consumed meal
    consume_res = await async_client.post(
        f"/api/v1/hotels/{hotel.id}/credits/accounts/{sub_id}/deduct",
        json={"meal_date": other_date.isoformat(), "meal_type": "DINNER"},
        headers=owner_headers,
    )
    assert consume_res.status_code == 200
    assert consume_res.json()["account"]["current_balance"] == 19

    before_dinner_deadline_ist = datetime(
        other_date.year, other_date.month, other_date.day, 15, 0, 0, tzinfo=ist
    )
    with pytest.raises(HTTPException) as consumed_exc:
        await credit_service.cancel_upcoming_meal(
            db_session,
            student_user=student,
            payload=MealCancelRequest(subscription_id=sub_uuid, meal_date=other_date, meal_type="DINNER"),
            now_utc=before_dinner_deadline_ist.astimezone(timezone.utc),
        )
    assert consumed_exc.value.status_code == 409
    assert "already-consumed" in consumed_exc.value.detail

    # Student upcoming meals API reflects cancellation
    upcoming_res = await async_client.get("/api/v1/credits/upcoming-meals", headers=stud_headers)
    assert upcoming_res.status_code == 200
    assert len(upcoming_res.json()) > 0


@pytest.mark.asyncio
async def test_simultaneous_cancellation_requests_prevent_double_restoration(
    async_client: AsyncClient, db_session: AsyncSession
):
    _, _, _, _, student_token, _, sub_id = await _seed_hotel_plan_and_active_sub(
        async_client, db_session, credits=20, suffix="race"
    )
    stud_headers = {"Authorization": f"Bearer {student_token}"}

    # Cancel a future dinner slot via 5 simultaneous HTTP requests
    meal_date = (date.today() + timedelta(days=4)).isoformat()

    book_res = await async_client.post(
        "/api/v1/credits/upcoming-meals/book",
        json={"subscription_id": sub_id, "meal_date": meal_date, "meal_type": "DINNER"},
        headers=stud_headers,
    )
    assert book_res.status_code == 200

    async def _send_cancel():
        return await async_client.post(
            "/api/v1/credits/cancellations",
            json={"subscription_id": sub_id, "meal_date": meal_date, "meal_type": "DINNER"},
            headers=stud_headers,
        )

    responses = await asyncio.gather(*[_send_cancel() for _ in range(5)])
    statuses = [r.status_code for r in responses]
    assert statuses.count(200) == 1
    assert statuses.count(409) == 4

    sub_uuid = UUID(sub_id)
    cancel_rows = (
        await db_session.execute(
            select(func.count(MealCancellation.id)).where(MealCancellation.subscription_id == sub_uuid)
        )
    ).scalar()
    assert cancel_rows == 1

    cancel_txs = (
        await db_session.execute(
            select(func.count(CreditTransaction.id))
            .join(CreditAccount, CreditAccount.id == CreditTransaction.account_id)
            .where(
                CreditAccount.subscription_id == sub_uuid,
                CreditTransaction.transaction_type == CreditTransactionType.MEAL_CANCELLED.value,
            )
        )
    ).scalar()
    assert cancel_txs == 1

    wallet = (await async_client.get("/api/v1/credits/wallet", headers=stud_headers)).json()
    assert wallet["total_available_credits"] == 20
    assert wallet["total_reserved_credits"] == 0


@pytest.mark.asyncio
async def test_expiry_rollover_reconciliation_and_transaction_rollback(
    async_client: AsyncClient, db_session: AsyncSession
):
    # Partial rollover: 8 remaining credits, max_rollover_credits = 5 -> keep 5, expire 3
    hotel, owner, owner_token, _, student_token, _, sub_id = await _seed_hotel_plan_and_active_sub(
        async_client,
        db_session,
        credits=8,
        expiry_policy=CreditExpiryPolicy.EXPIRE_ON_END,
        rollover_policy=RolloverPolicy.PARTIAL_ROLLOVER,
        max_rollover=5,
        suffix="roll",
    )
    owner_headers = {"Authorization": f"Bearer {owner_token}"}
    stud_headers = {"Authorization": f"Bearer {student_token}"}

    # Verify rollback consistency: simulate mid-transaction failure after ledger add
    sub_uuid = UUID(sub_id)
    hotel_id_str = str(hotel.id)
    account = (
        await db_session.execute(select(CreditAccount).where(CreditAccount.subscription_id == sub_uuid))
    ).scalar_one()
    sub = (
        await db_session.execute(select(Subscription).where(Subscription.id == sub_uuid))
    ).scalar_one()

    tx_count_before = (
        await db_session.execute(
            select(func.count(CreditTransaction.id)).where(CreditTransaction.account_id == account.id)
        )
    ).scalar()
    assert account.current_balance == 8

    try:
        await credit_service._append_ledger_tx(
            db_session,
            account=account,
            subscription=sub,
            amount=-2,
            transaction_type=CreditTransactionType.MEAL_CONSUMED,
            description="Simulated partial work before crash",
        )
        raise RuntimeError("Simulated DB crash before commit")
    except RuntimeError:
        await db_session.rollback()

    account_reloaded = (
        await db_session.execute(select(CreditAccount).where(CreditAccount.subscription_id == sub_uuid))
    ).scalar_one()
    tx_count_after = (
        await db_session.execute(
            select(func.count(CreditTransaction.id)).where(CreditTransaction.account_id == account_reloaded.id)
        )
    ).scalar()
    assert account_reloaded.current_balance == 8
    assert tx_count_after == tx_count_before

    # Test balance reconciliation on simulated drift
    account_reloaded.current_balance = 99
    sub_reloaded = (
        await db_session.execute(select(Subscription).where(Subscription.id == sub_uuid))
    ).scalar_one()
    sub_reloaded.meals_remaining = 99
    await db_session.commit()

    rec_res = await async_client.post(
        f"/api/v1/hotels/{hotel_id_str}/credits/accounts/{sub_id}/reconcile",
        headers=owner_headers,
    )
    assert rec_res.status_code == 200
    assert rec_res.json()["was_adjusted"] is True
    assert rec_res.json()["reconciled_balance"] == 8

    # Move ends_at into the past and trigger hotel expiry -> 5 rolled over, 3 expired
    sub_reloaded = (
        await db_session.execute(select(Subscription).where(Subscription.id == sub_uuid))
    ).scalar_one()
    sub_reloaded.ends_at = datetime.now(timezone.utc) - timedelta(days=1)
    await db_session.commit()

    exp_run = await async_client.post(
        f"/api/v1/hotels/{hotel_id_str}/credits/run-expiry",
        headers=owner_headers,
    )
    assert exp_run.status_code == 200
    assert exp_run.json()["expired_accounts"] == 1
    assert exp_run.json()["total_credits_expired"] == 3
    assert exp_run.json()["total_rollover_preserved"] == 5

    acct_detail = (
        await async_client.get(f"/api/v1/credits/accounts/{sub_id}", headers=stud_headers)
    ).json()
    assert acct_detail["account"]["status"] == SubscriptionStatus.EXPIRED.value
    assert acct_detail["account"]["rollover_credits"] == 5
    assert acct_detail["account"]["current_balance"] == 5
    assert acct_detail["account"]["is_reconciled"] is True
    assert any(t["transaction_type"] == "EXPIRY" and t["amount"] == -3 for t in acct_detail["transactions"])
