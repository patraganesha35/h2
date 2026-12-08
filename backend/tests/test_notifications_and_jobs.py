from datetime import date, datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rate_limit import scan_rate_limiter
from app.core.security import hash_password
from app.models.hotel import Hotel, HotelMembership, HotelRole, HotelStatus
from app.models.notification import (
    DeliveryStatus,
    Notification,
    NotificationChannel,
    NotificationDelivery,
    NotificationEventType,
)
from app.models.tenant import (
    FoodItem,
    HotelQrCode,
    MealPlan,
    MealSelectionPolicy,
    PlanType,
    Subscription,
    SubscriptionStatus,
)
from app.models.user import User
from app.services import job_service, notification_service
from app.services.payment_provider import get_payment_provider


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    scan_rate_limiter.reset()
    yield
    scan_rate_limiter.reset()


@pytest.mark.asyncio
async def test_phase10_all_notification_events_push_retries_and_resilience(
    async_client: AsyncClient, db_session: AsyncSession, monkeypatch
):
    admin = User(
        full_name="Admin P10",
        email="admin.p10@mealpass.com",
        phone_number="+919930001001",
        hashed_password=hash_password("StrongPass123"),
        is_active=True,
        is_superuser=True,
    )
    owner = User(
        full_name="Owner P10",
        email="owner.p10@mealpass.com",
        phone_number="+919930001002",
        hashed_password=hash_password("StrongPass123"),
        is_active=True,
    )
    db_session.add_all([admin, owner])
    await db_session.commit()
    await db_session.refresh(admin)
    await db_session.refresh(owner)

    admin_token = (
        await async_client.post(
            "/api/v1/auth/login",
            json={"email": "admin.p10@mealpass.com", "password": "StrongPass123"},
        )
    ).json()["access_token"]
    owner_token = (
        await async_client.post(
            "/api/v1/auth/login",
            json={"email": "owner.p10@mealpass.com", "password": "StrongPass123"},
        )
    ).json()["access_token"]
    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    owner_headers = {"Authorization": f"Bearer {owner_token}"}

    hotel = Hotel(
        name="Emerald Campus Dining",
        slug=f"emerald-p10-{uuid4().hex[:6]}",
        status=HotelStatus.PENDING,
        owner_user_id=owner.id,
        settings={
            "auto_accept_subscribers": True,
            "payout_account_label": "Emerald",
            "payout_upi_or_bank": "emerald@upi",
            "notifications_enabled": True,
            "timezone": "UTC",
            "meal_service_windows": {
                "BREAKFAST": {"service_start": "00:00", "service_end": "23:59", "deadline_hours_before": 0},
                "LUNCH": {"service_start": "00:00", "service_end": "23:59", "deadline_hours_before": 0},
                "DINNER": {"service_start": "00:00", "service_end": "23:59", "deadline_hours_before": 1},
            },
            "service_days": ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"],
        },
    )
    db_session.add(hotel)
    await db_session.commit()
    await db_session.refresh(hotel)
    db_session.add(HotelMembership(user_id=owner.id, hotel_id=hotel.id, role=HotelRole.HOTEL_OWNER))
    await db_session.commit()

    assert (
        await async_client.post(f"/api/v1/admin/hotels/{hotel.id}/approve", headers=admin_headers)
    ).status_code == 200

    qr_row = (
        await db_session.execute(
            select(HotelQrCode).where(
                HotelQrCode.hotel_id == hotel.id, HotelQrCode.is_active.is_(True)
            )
        )
    ).scalar_one()

    food = FoodItem(
        hotel_id=hotel.id,
        name="Dal Tadka Bowl",
        description="Lentils and basmati rice",
        price_paise=8000,
        is_vegetarian=True,
        is_available=True,
        available_meal_types=["LUNCH", "DINNER"],
        is_archived=False,
    )
    plan = MealPlan(
        hotel_id=hotel.id,
        name="Monthly Standard P10",
        description="20 meal credits",
        price_paise=180000,
        plan_type=PlanType.MONTHLY,
        billing_model="FIXED_CREDIT",
        included_meal_types=["BREAKFAST", "LUNCH", "DINNER"],
        included_credits=20,
        eligible_days=["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"],
        duration_days=30,
        meals_per_day=2,
        cancellation_deadline_hours=1,
        meal_selection_policy=MealSelectionPolicy.DAILY_SELECTION,
        is_published=True,
        is_active=True,
    )
    db_session.add_all([food, plan])
    await db_session.commit()
    await db_session.refresh(food)
    await db_session.refresh(plan)

    # 1. Account Registration -> Email OTP -> ACCOUNT_REGISTRATION event
    otp_box: dict[str, str] = {}

    async def _cap_otp(*, to_email: str, full_name: str, otp_code: str, expire_minutes: int):
        otp_box["code"] = otp_code

    monkeypatch.setattr(notification_service, "send_registration_otp_email", _cap_otp)
    reg_init = await async_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Neha Deshmukh",
            "email": "neha.p10@mealpass.com",
            "phone_number": "+919930001050",
            "password": "StrongPass123!",
            "password_confirmation": "StrongPass123!",
            "accept_terms": True,
        },
    )
    assert reg_init.status_code == 202, reg_init.text
    reg_res = await async_client.post(
        "/api/v1/auth/register/verify-otp",
        json={"email": "neha.p10@mealpass.com", "otp": otp_box["code"]},
    )
    assert reg_res.status_code == 201, reg_res.text

    login_res = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "neha.p10@mealpass.com", "password": "StrongPass123!"},
    )
    stu_token = login_res.json()["access_token"]
    stu_headers = {"Authorization": f"Bearer {stu_token}"}

    # Register browser push subscription for student
    push_reg = await async_client.post(
        "/api/v1/notifications/push-subscriptions",
        json={
            "endpoint": "https://fcm.googleapis.com/fcm/send/p10-test-endpoint",
            "keys": {"p256dh": "test-p256", "auth": "test-auth"},
        },
        headers=stu_headers,
    )
    assert push_reg.status_code == 201, push_reg.text

    # 2. Subscription Purchase + Payment Confirmation + Subscription Renewal (2nd purchase)
    provider = get_payment_provider()
    today_utc = date.today()
    sub_ids: list[str] = []
    for idx in range(2):
        order_res = await async_client.post(
            "/api/v1/subscriptions/orders",
            json={
                "hotel_id": str(hotel.id),
                "meal_plan_id": str(plan.id),
                "start_date": today_utc.isoformat(),
                "confirm_terms": True,
            },
            headers=stu_headers,
        )
        assert order_res.status_code == 201, order_res.text
        sub_id = order_res.json()["subscription"]["id"]
        sub_ids.append(sub_id)
        prov_order_id = order_res.json()["payment_order"]["provider_order_id"]
        pay_id = f"pay_p10_{idx}_{uuid4().hex[:6]}"
        sig = provider.sign_checkout_payload(prov_order_id, pay_id)
        ver = await async_client.post(
            f"/api/v1/subscriptions/{sub_id}/verify-payment",
            json={
                "razorpay_order_id": prov_order_id,
                "razorpay_payment_id": pay_id,
                "razorpay_signature": sig,
            },
            headers=stu_headers,
        )
        assert ver.status_code == 200, ver.text

    # 3. Weekly Menu Publication -> WEEKLY_MENU_PUBLICATION
    wk_res = await async_client.post(
        f"/api/v1/hotels/{hotel.id}/menus/weekly",
        json={
            "start_date": today_utc.isoformat(),
            "slots": [
                {
                    "day_offset": 0,
                    "meal_type": "LUNCH",
                    "title": "Weekday Bowl",
                    "is_published": True,
                    "items": [{"food_item_id": str(food.id), "is_available": True}],
                }
            ],
        },
        headers=owner_headers,
    )
    assert wk_res.status_code == 201, wk_res.text

    # 4. Successful Attendance -> SUCCESSFUL_ATTENDANCE
    # Verify attendance STILL succeeds even if notification service experiences a failure!
    checkin_res = await async_client.post(
        "/api/v1/attendance/check-in",
        json={
            "qr_input": qr_row.qr_token,
            "subscription_id": sub_ids[0],
            "meal_type": "LUNCH",
            "idempotency_key": f"p10-att-{uuid4().hex[:8]}",
        },
        headers=stu_headers,
    )
    assert checkin_res.status_code == 200, checkin_res.text

    async def _boom(*_args, **_kwargs):
        raise RuntimeError("Simulated SMTP/Redis outage")

    monkeypatch.setattr(notification_service, "emit_notification", _boom)
    resilient_checkin = await async_client.post(
        "/api/v1/attendance/check-in",
        json={
            "qr_input": qr_row.qr_token,
            "subscription_id": sub_ids[0],
            "meal_type": "BREAKFAST",
            "idempotency_key": f"p10-att2-{uuid4().hex[:8]}",
        },
        headers=stu_headers,
    )
    assert resilient_checkin.status_code == 200, resilient_checkin.text
    monkeypatch.undo()

    # 5. Meal Cancellation + Credit Restoration -> MEAL_CANCELLATION + CREDIT_RESTORATION
    future_date = (today_utc + timedelta(days=2)).isoformat()
    canc_res = await async_client.post(
        "/api/v1/credits/cancellations",
        json={
            "subscription_id": sub_ids[0],
            "meal_date": future_date,
            "meal_type": "DINNER",
            "reason": "Evening study group",
        },
        headers=stu_headers,
    )
    assert canc_res.status_code == 200, canc_res.text

    # 6. Hotel Closure -> HOTEL_CLOSURE
    closure_res = await async_client.post(
        f"/api/v1/hotels/{hotel.id}/credits/closures",
        json={
            "closure_date": (today_utc + timedelta(days=4)).isoformat(),
            "meal_type": "DINNER",
            "reason": "Maintenance shutdown",
        },
        headers=owner_headers,
    )
    assert closure_res.status_code == 201, closure_res.text

    # 7. Subscription Expiry Reminder via background job (set sub 2 ends_at = now + 2 days)
    sub2_row = (
        await db_session.execute(select(Subscription).where(Subscription.id == UUID(sub_ids[1])))
    ).scalar_one()
    sub2_row.ends_at = datetime.now(timezone.utc) + timedelta(days=2)
    await db_session.commit()

    exp_job = await async_client.post(
        "/api/v1/admin/jobs/run/expiry_reminders",
        headers=admin_headers,
    )
    assert exp_job.status_code == 200, exp_job.text
    assert exp_job.json()["status"] == "SUCCEEDED"
    assert exp_job.json()["result_summary"]["reminders_emitted"] == 1

    # Duplicate run prevention check (without allow_duplicate): should not re-emit
    exp_job_dup = await async_client.post(
        "/api/v1/admin/jobs/run/expiry_reminders",
        headers=admin_headers,
    )
    assert exp_job_dup.status_code == 200
    assert exp_job_dup.json()["result_summary"].get("duplicate_prevented") is True

    # Verify student received ALL 10 event types via /api/v1/notifications
    notif_res = await async_client.get(
        "/api/v1/notifications",
        params={"page_size": 50},
        headers=stu_headers,
    )
    assert notif_res.status_code == 200
    notif_data = notif_res.json()
    received_types = {n["event_type"] for n in notif_data["items"]}
    expected_10 = {
        NotificationEventType.ACCOUNT_REGISTRATION.value,
        NotificationEventType.SUBSCRIPTION_PURCHASE.value,
        NotificationEventType.PAYMENT_CONFIRMATION.value,
        NotificationEventType.SUBSCRIPTION_EXPIRY_REMINDER.value,
        NotificationEventType.MEAL_CANCELLATION.value,
        NotificationEventType.CREDIT_RESTORATION.value,
        NotificationEventType.SUCCESSFUL_ATTENDANCE.value,
        NotificationEventType.WEEKLY_MENU_PUBLICATION.value,
        NotificationEventType.HOTEL_CLOSURE.value,
        NotificationEventType.SUBSCRIPTION_RENEWAL.value,
    }
    assert expected_10.issubset(received_types), f"Missing: {expected_10 - received_types}"

    # Verify multi-channel deliveries (IN_APP, EMAIL, PUSH) exist
    channels_seen = {
        d["channel"] for n in notif_data["items"] for d in n["deliveries"] if d["status"] == "SENT"
    }
    assert {"IN_APP", "EMAIL", "PUSH"}.issubset(channels_seen)

    # Mark one & mark all read
    first_id = notif_data["items"][0]["id"]
    assert (
        await async_client.post(f"/api/v1/notifications/{first_id}/read", headers=stu_headers)
    ).json()["is_read"] is True
    assert (
        await async_client.post("/api/v1/notifications/read-all", headers=stu_headers)
    ).status_code == 200
    assert (await async_client.get("/api/v1/notifications", headers=stu_headers)).json()["unread_count"] == 0

    # 8. Delivery retry & error logging verification
    student_user = (
        await db_session.execute(select(User).where(User.email == "neha.p10@mealpass.com"))
    ).scalar_one()
    queued_notif = await notification_service.emit_notification(
        db_session,
        user_id=student_user.id,
        event_type=NotificationEventType.SUBSCRIPTION_EXPIRY_REMINDER.value,
        title="Scheduled Retry Test",
        body="Testing retry behavior",
        dedup_key=f"retry-test-{uuid4().hex[:8]}",
        channels=[NotificationChannel.IN_APP.value, NotificationChannel.EMAIL.value],
        dispatch_immediately=False,
    )
    assert queued_notif is not None

    async def _fail_email(*_args):
        raise ConnectionError("Temporary SMTP 421")

    res_retry = await notification_service.dispatch_pending_deliveries(
        db_session, email_sender=_fail_email
    )
    assert res_retry["retrying"] == 1
    email_deliv = (
        await db_session.execute(
            select(NotificationDelivery).where(
                NotificationDelivery.notification_id == queued_notif.id,
                NotificationDelivery.channel == NotificationChannel.EMAIL.value,
            )
        )
    ).scalar_one()
    assert email_deliv.status == DeliveryStatus.RETRYING.value
    assert email_deliv.attempt_count == 1
    assert "Temporary SMTP 421" in (email_deliv.last_error or "")

    # Advance clock past backoff & succeed on retry
    res_ok = await notification_service.dispatch_pending_deliveries(
        db_session, now_utc=datetime.now(timezone.utc) + timedelta(minutes=5)
    )
    assert res_ok["sent"] >= 1
    await db_session.refresh(email_deliv)
    assert email_deliv.status == DeliveryStatus.SENT.value
    assert email_deliv.attempt_count == 2


@pytest.mark.asyncio
async def test_phase10_background_jobs_extended_reports_and_csv_excel_exports(
    async_client: AsyncClient, db_session: AsyncSession
):
    admin = User(
        full_name="Admin Jobs",
        email="admin.jobs.p10@mealpass.com",
        phone_number="+919930002001",
        hashed_password=hash_password("StrongPass123"),
        is_active=True,
        is_superuser=True,
    )
    owner = User(
        full_name="Owner Reports P10",
        email="owner.rep.p10@mealpass.com",
        phone_number="+919930002002",
        hashed_password=hash_password("StrongPass123"),
        is_active=True,
    )
    staff = User(
        full_name="Staff Reports P10",
        email="staff.rep.p10@mealpass.com",
        phone_number="+919930002003",
        hashed_password=hash_password("StrongPass123"),
        is_active=True,
    )
    db_session.add_all([admin, owner, staff])
    await db_session.commit()
    await db_session.refresh(admin)
    await db_session.refresh(owner)
    await db_session.refresh(staff)

    admin_token = (
        await async_client.post(
            "/api/v1/auth/login",
            json={"email": "admin.jobs.p10@mealpass.com", "password": "StrongPass123"},
        )
    ).json()["access_token"]
    owner_token = (
        await async_client.post(
            "/api/v1/auth/login",
            json={"email": "owner.rep.p10@mealpass.com", "password": "StrongPass123"},
        )
    ).json()["access_token"]
    staff_token = (
        await async_client.post(
            "/api/v1/auth/login",
            json={"email": "staff.rep.p10@mealpass.com", "password": "StrongPass123"},
        )
    ).json()["access_token"]
    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    owner_headers = {"Authorization": f"Bearer {owner_token}"}
    staff_headers = {"Authorization": f"Bearer {staff_token}"}

    hotel = Hotel(
        name="Apex Hostel Kitchen",
        slug=f"apex-p10-{uuid4().hex[:6]}",
        status=HotelStatus.APPROVED,
        is_active=True,
        owner_user_id=owner.id,
        settings={"timezone": "UTC"},
    )
    db_session.add(hotel)
    await db_session.commit()
    await db_session.refresh(hotel)
    db_session.add(HotelMembership(user_id=owner.id, hotel_id=hotel.id, role=HotelRole.HOTEL_OWNER))
    db_session.add(HotelMembership(user_id=staff.id, hotel_id=hotel.id, role=HotelRole.HOTEL_STAFF))
    await db_session.commit()

    # Run remaining automation jobs via Admin endpoints
    for job_name in (
        "daily_meal_prep_summaries",
        "qr_session_cleanup",
        "scheduled_notifications",
        "monthly_report_generation",
        "payment_reconciliation",
    ):
        res = await async_client.post(f"/api/v1/admin/jobs/run/{job_name}", headers=admin_headers)
        assert res.status_code == 200, res.text
        assert res.json()["status"] == "SUCCEEDED"

    # Non-admin blocked from jobs
    assert (
        await async_client.post("/api/v1/admin/jobs/run/qr_session_cleanup", headers=staff_headers)
    ).status_code == 403
    runs_res = await async_client.get("/api/v1/admin/jobs/runs", headers=admin_headers)
    assert runs_res.status_code == 200
    assert len(runs_res.json()) >= 5

    # Generated monthly report snapshot persisted & readable by Owner
    gen_res = await async_client.get(
        f"/api/v1/hotels/{hotel.id}/dashboard/reports/generated",
        headers=owner_headers,
    )
    assert gen_res.status_code == 200
    assert len(gen_res.json()) == 1

    # Extended reports + CSV & Excel downloads (Owner only)
    rep = await async_client.get(
        f"/api/v1/hotels/{hotel.id}/dashboard/reports",
        headers=owner_headers,
    )
    assert rep.status_code == 200
    r_json = rep.json()
    assert "weekly_meal_consumption" in r_json
    assert "unused_meal_credits" in r_json
    assert "cancellation_statistics" in r_json

    csv_dl = await async_client.get(
        f"/api/v1/hotels/{hotel.id}/dashboard/reports/export",
        params={"format": "csv"},
        headers=owner_headers,
    )
    assert csv_dl.status_code == 200
    assert "text/csv" in csv_dl.headers["content-type"]
    assert "Unused Meal Credits" in csv_dl.text
    assert "Cancellation Statistics" in csv_dl.text

    xls_dl = await async_client.get(
        f"/api/v1/hotels/{hotel.id}/dashboard/reports/export",
        params={"format": "excel"},
        headers=owner_headers,
    )
    assert xls_dl.status_code == 200
    assert "application/vnd.ms-excel" in xls_dl.headers["content-type"]
    assert "Unused Meal Credits" in xls_dl.text

    assert (
        await async_client.get(
            f"/api/v1/hotels/{hotel.id}/dashboard/reports/export",
            params={"format": "csv"},
            headers=staff_headers,
        )
    ).status_code == 403
