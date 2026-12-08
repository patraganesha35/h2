import asyncio
from datetime import date, datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.rate_limit import scan_rate_limiter
from app.core.security import hash_password
from app.core.timezone_utils import resolve_timezone
from app.models.hotel import AuditLog, Hotel, HotelMembership, HotelRole, HotelStatus
from app.models.tenant import (
    AttendanceRecord,
    CreditTransaction,
    CreditTransactionType,
    HotelQrCode,
    MealPlan,
    MealSelectionPolicy,
    PlanType,
    Subscription,
)
from app.models.user import User
from app.schemas.attendance import CheckInRequest
from app.schemas.credit import AdminCreditAdjustmentRequest, MealCancelRequest
from app.services import attendance_service, credit_service
from app.services.payment_provider import get_payment_provider


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    scan_rate_limiter.reset()
    yield
    scan_rate_limiter.reset()


async def _create_user_and_login(
    client: AsyncClient,
    db: AsyncSession,
    *,
    email: str,
    phone: str,
    full_name: str,
    is_superuser: bool = False,
) -> tuple[User, str]:
    user = User(
        full_name=full_name,
        email=email,
        phone_number=phone,
        hashed_password=hash_password("StrongPass123"),
        is_active=True,
        is_superuser=is_superuser,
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


async def _approve_hotel_and_get_qr(
    client: AsyncClient,
    db: AsyncSession,
    *,
    admin_token: str,
    owner: User,
    name: str,
    slug: str,
    all_day_meal: bool = True,
) -> tuple[Hotel, str]:
    # Configure 00:00 - 23:59 service window on LUNCH/DINNER when testing live HTTP endpoints
    windows = (
        {
            "BREAKFAST": {"service_start": "00:00", "service_end": "23:59", "deadline_hours_before": 0},
            "LUNCH": {"service_start": "00:00", "service_end": "23:59", "deadline_hours_before": 0},
            "DINNER": {"service_start": "00:00", "service_end": "23:59", "deadline_hours_before": 0},
        }
        if all_day_meal
        else {
            "BREAKFAST": {"service_start": "08:00", "service_end": "10:00", "deadline_hours_before": 3},
            "LUNCH": {"service_start": "13:00", "service_end": "14:30", "deadline_hours_before": 3},
            "DINNER": {"service_start": "20:00", "service_end": "22:00", "deadline_hours_before": 3},
        }
    )

    hotel = Hotel(
        name=name,
        slug=slug,
        status=HotelStatus.PENDING,
        owner_user_id=owner.id,
        settings={
            "auto_accept_subscribers": True,
            "payout_account_label": "",
            "payout_upi_or_bank": "",
            "notifications_enabled": True,
            "timezone": "Asia/Kolkata",
            "meal_service_windows": windows,
            "service_days": ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"],
        },
    )
    db.add(hotel)
    await db.commit()
    await db.refresh(hotel)

    db.add(HotelMembership(user_id=owner.id, hotel_id=hotel.id, role=HotelRole.HOTEL_OWNER))
    await db.commit()

    res = await client.post(
        f"/api/v1/admin/hotels/{hotel.id}/approve",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert res.status_code == 200, res.text

    qr_row = (
        await db.execute(
            select(HotelQrCode).where(
                HotelQrCode.hotel_id == hotel.id,
                HotelQrCode.is_active.is_(True),
            )
        )
    ).scalar_one()
    await db.refresh(hotel)
    return hotel, qr_row.qr_token


async def _buy_and_activate_subscription(
    client: AsyncClient,
    db: AsyncSession,
    *,
    hotel: Hotel,
    student_token: str,
    credits: int = 20,
    included_meals: list[str] | None = None,
) -> str:
    plan = MealPlan(
        hotel_id=hotel.id,
        name=f"Permanent QR Test Plan {hotel.slug}",
        description="Test plan",
        price_paise=200000,
        plan_type=PlanType.MONTHLY,
        billing_model="FIXED_CREDIT",
        included_meal_types=included_meals or ["BREAKFAST", "LUNCH", "DINNER"],
        included_credits=credits,
        eligible_days=["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"],
        duration_days=30,
        meals_per_day=2,
        cancellation_deadline_hours=3,
        meal_selection_policy=MealSelectionPolicy.DAILY_SELECTION,
        is_published=True,
        is_active=True,
    )
    db.add(plan)
    await db.commit()
    await db.refresh(plan)

    headers = {"Authorization": f"Bearer {student_token}"}
    order_res = await client.post(
        "/api/v1/subscriptions/orders",
        json={
            "hotel_id": str(hotel.id),
            "meal_plan_id": str(plan.id),
            "start_date": date.today().isoformat(),
            "confirm_terms": True,
        },
        headers=headers,
    )
    assert order_res.status_code == 201, order_res.text
    sub_id = order_res.json()["subscription"]["id"]
    prov_order_id = order_res.json()["payment_order"]["provider_order_id"]

    provider = get_payment_provider()
    pay_id = f"pay_qr_{uuid4().hex[:8]}"
    sig = provider.sign_checkout_payload(prov_order_id, pay_id)
    verify = await client.post(
        f"/api/v1/subscriptions/{sub_id}/verify-payment",
        json={
            "razorpay_order_id": prov_order_id,
            "razorpay_payment_id": pay_id,
            "razorpay_signature": sig,
        },
        headers=headers,
    )
    assert verify.status_code == 200, verify.text
    return sub_id


@pytest.mark.asyncio
async def test_permanent_qr_lifecycle_valid_checkin_idempotent_retry_and_duplicate_block(
    async_client: AsyncClient, db_session: AsyncSession
):
    _, admin_token = await _create_user_and_login(
        async_client,
        db_session,
        email="superadmin.qr@mealpass.edu",
        phone="+919510000001",
        full_name="Super Admin",
        is_superuser=True,
    )
    owner, owner_token = await _create_user_and_login(
        async_client,
        db_session,
        email="owner.qr1@mealpass.edu",
        phone="+919510000002",
        full_name="Owner One",
    )
    student, student_token = await _create_user_and_login(
        async_client,
        db_session,
        email="student.qr1@mealpass.edu",
        phone="+919510000003",
        full_name="Aarav Student",
    )
    owner_headers = {"Authorization": f"Bearer {owner_token}"}
    stud_headers = {"Authorization": f"Bearer {student_token}"}

    hotel, qr_token = await _approve_hotel_and_get_qr(
        async_client,
        db_session,
        admin_token=admin_token,
        owner=owner,
        name="Emerald Dining Hall",
        slug="emerald-dining",
    )
    assert qr_token.startswith("mp_qr_")
    # QR never contains student, subscription, or sensitive info
    assert str(student.id) not in qr_token
    assert str(hotel.id) not in qr_token

    # Permanent QR remains identical on repeated owner fetches (no rotation)
    qr_1 = (await async_client.get(f"/api/v1/hotels/{hotel.id}/qr", headers=owner_headers)).json()
    qr_2 = (await async_client.get(f"/api/v1/hotels/{hotel.id}/qr", headers=owner_headers)).json()
    assert qr_1["qr_token"] == qr_token
    assert qr_2["qr_token"] == qr_token
    assert "<svg" in qr_1["svg_markup"]

    # Student without active subscription scans -> gets 0 eligible subscriptions
    scan_empty = await async_client.post(
        "/api/v1/attendance/scan",
        json={"qr_input": qr_1["scan_url"]},
        headers=stud_headers,
    )
    assert scan_empty.status_code == 200
    assert scan_empty.json()["subscriptions"] == []

    # Invalid QR rejected (404)
    bad_scan = await async_client.post(
        "/api/v1/attendance/scan",
        json={"qr_input": "mp_qr_nonexistent_invalid_999"},
        headers=stud_headers,
    )
    assert bad_scan.status_code == 404

    # Activate subscription with 20 credits
    sub_id = await _buy_and_activate_subscription(
        async_client,
        db_session,
        hotel=hotel,
        student_token=student_token,
        credits=20,
    )

    # Scan valid QR -> sees active owned subscription + open LUNCH service
    scan_ok = await async_client.post(
        "/api/v1/attendance/scan",
        json={"qr_input": qr_1["scan_url"]},
        headers=stud_headers,
    )
    assert scan_ok.status_code == 200
    assert len(scan_ok.json()["subscriptions"]) == 1
    assert scan_ok.json()["subscriptions"][0]["available_credits"] == 20

    # Atomic check-in with network-retry idempotency key
    retry_key = f"retry-{uuid4().hex}"
    checkin_ok = await async_client.post(
        "/api/v1/attendance/check-in",
        json={
            "qr_input": qr_token,
            "subscription_id": sub_id,
            "meal_type": "LUNCH",
            "idempotency_key": retry_key,
        },
        headers=stud_headers,
    )
    assert checkin_ok.status_code == 200, checkin_ok.text
    assert checkin_ok.json()["status"] == "CHECKED_IN"
    assert checkin_ok.json()["credits_remaining"] == 19
    assert checkin_ok.json()["idempotent_replay"] is False

    # Network failure & retry with SAME idempotency_key returns existing confirmation without double deduction
    retry_res = await async_client.post(
        "/api/v1/attendance/check-in",
        json={
            "qr_input": qr_token,
            "subscription_id": sub_id,
            "meal_type": "LUNCH",
            "idempotency_key": retry_key,
        },
        headers=stud_headers,
    )
    assert retry_res.status_code == 200
    assert retry_res.json()["idempotent_replay"] is True
    assert retry_res.json()["attendance_id"] == checkin_ok.json()["attendance_id"]
    assert retry_res.json()["credits_remaining"] == 19

    # Duplicate scan with a NEW idempotency_key must fail 409 ALREADY_CHECKED_IN without deducting credits
    dup_res = await async_client.post(
        "/api/v1/attendance/check-in",
        json={
            "qr_input": qr_token,
            "subscription_id": sub_id,
            "meal_type": "LUNCH",
            "idempotency_key": f"new-{uuid4().hex}",
        },
        headers=stud_headers,
    )
    assert dup_res.status_code == 409
    assert "ALREADY_CHECKED_IN" in dup_res.json()["message"]

    # Owner summary shows student name, timestamp, meal breakdown & 1 checked-in
    summary = (
        await async_client.get(f"/api/v1/hotels/{hotel.id}/attendance/summary", headers=owner_headers)
    ).json()
    assert summary["total_checked_in"] == 1
    assert summary["recent_attendance"][0]["student_name"] == "Aarav Student"
    assert summary["recent_attendance"][0]["meal_type"] == "LUNCH"

    # Revoke & replace QR -> old QR returns 410 GONE, new QR v2 works cleanly for DINNER
    replace_res = await async_client.post(
        f"/api/v1/hotels/{hotel.id}/qr/revoke-replace",
        json={"reason": "Printed poster replaced"},
        headers=owner_headers,
    )
    assert replace_res.status_code == 200
    new_token = replace_res.json()["qr_token"]
    assert replace_res.json()["version"] == 2
    assert new_token != qr_token

    old_scan = await async_client.post(
        "/api/v1/attendance/scan",
        json={"qr_input": qr_token},
        headers=stud_headers,
    )
    assert old_scan.status_code == 410

    dinner_ok = await async_client.post(
        "/api/v1/attendance/check-in",
        json={
            "qr_input": new_token,
            "subscription_id": sub_id,
            "meal_type": "DINNER",
            "idempotency_key": f"din-{uuid4().hex}",
        },
        headers=stud_headers,
    )
    assert dinner_ok.status_code == 200
    assert dinner_ok.json()["credits_remaining"] == 18

    # Audit log recorded QR replacement
    audits = (
        await db_session.execute(
            select(AuditLog).where(
                AuditLog.hotel_id == hotel.id,
                AuditLog.action == "hotel_qr.revoked_and_replaced",
            )
        )
    ).scalars().all()
    assert len(audits) == 1


@pytest.mark.asyncio
async def test_suspended_hotel_closed_service_cross_hotel_cancelled_and_zero_credit_blocks(
    async_client: AsyncClient, db_session: AsyncSession
):
    _, admin_token = await _create_user_and_login(
        async_client,
        db_session,
        email="superadmin.qr2@mealpass.edu",
        phone="+919520000001",
        full_name="Super Admin 2",
        is_superuser=True,
    )
    owner_a, owner_a_token = await _create_user_and_login(
        async_client,
        db_session,
        email="owner.a.qr2@mealpass.edu",
        phone="+919520000002",
        full_name="Owner A2",
    )
    owner_b, owner_b_token = await _create_user_and_login(
        async_client,
        db_session,
        email="owner.b.qr2@mealpass.edu",
        phone="+919520000003",
        full_name="Owner B2",
    )
    staff_a, staff_a_token = await _create_user_and_login(
        async_client,
        db_session,
        email="staff.a.qr2@mealpass.edu",
        phone="+919520000004",
        full_name="Staff A2",
    )
    student, student_token = await _create_user_and_login(
        async_client,
        db_session,
        email="student.qr2@mealpass.edu",
        phone="+919520000005",
        full_name="Priya Student",
    )

    hotel_a, qr_a = await _approve_hotel_and_get_qr(
        async_client, db_session, admin_token=admin_token, owner=owner_a, name="Hotel Alpha", slug="alpha-qr"
    )
    hotel_b, qr_b = await _approve_hotel_and_get_qr(
        async_client, db_session, admin_token=admin_token, owner=owner_b, name="Hotel Beta", slug="beta-qr"
    )
    db_session.add(HotelMembership(user_id=staff_a.id, hotel_id=hotel_a.id, role=HotelRole.HOTEL_STAFF))
    await db_session.commit()

    sub_a = await _buy_and_activate_subscription(
        async_client, db_session, hotel=hotel_a, student_token=student_token, credits=5
    )

    stud_headers = {"Authorization": f"Bearer {student_token}"}
    owner_a_headers = {"Authorization": f"Bearer {owner_a_token}"}
    owner_b_headers = {"Authorization": f"Bearer {owner_b_token}"}
    staff_headers = {"Authorization": f"Bearer {staff_a_token}"}

    # Cross-hotel subscription rejected when scanning Hotel B QR with Hotel A subscription
    cross_checkin = await async_client.post(
        "/api/v1/attendance/check-in",
        json={
            "qr_input": qr_b,
            "subscription_id": sub_a,
            "meal_type": "LUNCH",
            "idempotency_key": f"cross-{uuid4().hex}",
        },
        headers=stud_headers,
    )
    assert cross_checkin.status_code == 400

    # Staff cannot access owner-only QR/attendance controls, and Hotel B owner cannot access Hotel A attendance
    assert (await async_client.get(f"/api/v1/hotels/{hotel_a.id}/qr", headers=staff_headers)).status_code == 403
    assert (await async_client.get(f"/api/v1/hotels/{hotel_a.id}/attendance/summary", headers=staff_headers)).status_code == 403
    assert (await async_client.get(f"/api/v1/hotels/{hotel_a.id}/attendance", headers=staff_headers)).status_code == 403
    assert (await async_client.get(f"/api/v1/hotels/{hotel_a.id}/attendance/summary", headers=owner_b_headers)).status_code == 403
    assert (await async_client.get(f"/api/v1/hotels/{hotel_a.id}/attendance", headers=owner_b_headers)).status_code == 403

    # Owner closes LUNCH attendance -> check-in rejected
    close_res = await async_client.put(
        f"/api/v1/hotels/{hotel_a.id}/attendance/services/LUNCH",
        json={"is_open": False},
        headers=owner_a_headers,
    )
    assert close_res.status_code == 200
    assert close_res.json()["is_open"] is False

    closed_checkin = await async_client.post(
        "/api/v1/attendance/check-in",
        json={
            "qr_input": qr_a,
            "subscription_id": sub_a,
            "meal_type": "LUNCH",
            "idempotency_key": f"closed-{uuid4().hex}",
        },
        headers=stud_headers,
    )
    assert closed_checkin.status_code == 400
    assert "closed" in closed_checkin.json()["message"].lower()

    # Reopen LUNCH and test cancelled meal block via service helper (strictly before deadline)
    await async_client.put(
        f"/api/v1/hotels/{hotel_a.id}/attendance/services/LUNCH",
        json={"is_open": True},
        headers=owner_a_headers,
    )
    future_date = date.today() + timedelta(days=1)
    ist = resolve_timezone("Asia/Kolkata")
    hotel_a.settings = {
        **(hotel_a.settings or {}),
        "meal_service_windows": {
            "BREAKFAST": {"service_start": "08:00", "service_end": "10:00", "deadline_hours_before": 3},
            "LUNCH": {"service_start": "13:00", "service_end": "14:30", "deadline_hours_before": 3},
            "DINNER": {"service_start": "20:00", "service_end": "22:00", "deadline_hours_before": 3},
        },
    }
    await db_session.commit()

    await credit_service.cancel_upcoming_meal(
        db_session,
        student_user=student,
        payload=MealCancelRequest(subscription_id=UUID(sub_a), meal_date=future_date, meal_type="LUNCH"),
        now_utc=datetime(future_date.year, future_date.month, future_date.day, 9, 0, tzinfo=ist).astimezone(timezone.utc),
    )

    with pytest.raises(HTTPException) as canc_exc:
        await attendance_service.check_in_with_permanent_qr(
            db_session,
            student_user=student,
            payload=CheckInRequest(
                qr_input=qr_a,
                subscription_id=UUID(sub_a),
                meal_type="LUNCH",
                idempotency_key=f"canc-{uuid4().hex}",
            ),
            now_utc=datetime(future_date.year, future_date.month, future_date.day, 13, 30, tzinfo=ist).astimezone(timezone.utc),
        )
    assert canc_exc.value.status_code == 400
    assert "cancelled" in canc_exc.value.detail.lower()

    # Drain credits to 0 via owner adjustment -> check-in rejected for insufficient credits
    await credit_service.admin_adjust_credits(
        db_session,
        hotel=hotel_a,
        actor=owner_a,
        subscription_id=UUID(sub_a),
        payload=AdminCreditAdjustmentRequest(amount=-5, description="Drain to zero"),
    )
    with pytest.raises(HTTPException) as zero_exc:
        await attendance_service.check_in_with_permanent_qr(
            db_session,
            student_user=student,
            payload=CheckInRequest(
                qr_input=qr_a,
                subscription_id=UUID(sub_a),
                meal_type="DINNER",
                idempotency_key=f"zero-{uuid4().hex}",
            ),
            now_utc=datetime(future_date.year, future_date.month, future_date.day, 20, 30, tzinfo=ist).astimezone(timezone.utc),
        )
    assert zero_exc.value.status_code == 400
    assert "Insufficient" in zero_exc.value.detail

    # Suspended hotel rejects permanent QR scan
    susp_res = await async_client.post(
        f"/api/v1/admin/hotels/{hotel_a.id}/suspend",
        json={"reason": "Hygiene inspection"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert susp_res.status_code == 200

    scan_susp = await async_client.post(
        "/api/v1/attendance/scan",
        json={"qr_input": qr_a},
        headers=stud_headers,
    )
    assert scan_susp.status_code == 403


@pytest.mark.asyncio
async def test_simultaneous_scans_and_rate_limiting(
    async_client: AsyncClient, db_session: AsyncSession
):
    _, admin_token = await _create_user_and_login(
        async_client,
        db_session,
        email="superadmin.qr3@mealpass.edu",
        phone="+919530000001",
        full_name="Super Admin 3",
        is_superuser=True,
    )
    owner, _ = await _create_user_and_login(
        async_client,
        db_session,
        email="owner.qr3@mealpass.edu",
        phone="+919530000002",
        full_name="Owner 3",
    )
    _, student_token = await _create_user_and_login(
        async_client,
        db_session,
        email="student.qr3@mealpass.edu",
        phone="+919530000003",
        full_name="Concurrent Student",
    )
    hotel, qr_token = await _approve_hotel_and_get_qr(
        async_client, db_session, admin_token=admin_token, owner=owner, name="Race Hall", slug="race-hall"
    )
    sub_id = await _buy_and_activate_subscription(
        async_client, db_session, hotel=hotel, student_token=student_token, credits=10
    )
    stud_headers = {"Authorization": f"Bearer {student_token}"}

    async def _do_scan_checkin():
        return await async_client.post(
            "/api/v1/attendance/check-in",
            json={
                "qr_input": qr_token,
                "subscription_id": sub_id,
                "meal_type": "LUNCH",
                "idempotency_key": f"sim-{uuid4().hex}",
            },
            headers=stud_headers,
        )

    responses = await asyncio.gather(*[_do_scan_checkin() for _ in range(5)])
    codes = [r.status_code for r in responses]
    assert codes.count(200) == 1
    assert codes.count(409) == 4

    att_count = (
        await db_session.execute(
            select(func.count(AttendanceRecord.id)).where(
                AttendanceRecord.subscription_id == UUID(sub_id)
            )
        )
    ).scalar()
    assert att_count == 1

    # Exactly 1 MEAL_CONSUMED (-1) deducted (balance 10 -> 9)
    sub_row = (
        await db_session.execute(select(Subscription).where(Subscription.id == UUID(sub_id)))
    ).scalar_one()
    assert sub_row.meals_remaining == 9

    consumed_txs = (
        await db_session.execute(
            select(func.count(CreditTransaction.id)).where(
                CreditTransaction.hotel_id == hotel.id,
                CreditTransaction.transaction_type == CreditTransactionType.MEAL_CONSUMED.value,
            )
        )
    ).scalar()
    assert consumed_txs == 1

    # Verify rate limiting blocks excessive scan bursts (429)
    orig_limit = settings.SCAN_RATE_LIMIT_PER_MINUTE
    settings.SCAN_RATE_LIMIT_PER_MINUTE = 3
    scan_rate_limiter.reset()
    try:
        for _ in range(3):
            ok_s = await async_client.post(
                "/api/v1/attendance/scan",
                json={"qr_input": qr_token},
                headers=stud_headers,
            )
            assert ok_s.status_code == 200
        limited_s = await async_client.post(
            "/api/v1/attendance/scan",
            json={"qr_input": qr_token},
            headers=stud_headers,
        )
        assert limited_s.status_code == 429
    finally:
        settings.SCAN_RATE_LIMIT_PER_MINUTE = orig_limit
        scan_rate_limiter.reset()
