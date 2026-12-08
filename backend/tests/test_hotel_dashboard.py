from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rate_limit import scan_rate_limiter
from app.core.security import hash_password
from app.models.hotel import Hotel, HotelMembership, HotelRole, HotelStatus
from app.models.tenant import (
    HotelQrCode,
    MealPlan,
    MealSelectionPolicy,
    PlanType,
    Subscription,
)
from app.models.user import User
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


async def _setup_approved_hotel(
    client: AsyncClient,
    db: AsyncSession,
    *,
    admin_token: str,
    owner: User,
    name: str,
    slug: str,
) -> tuple[Hotel, str]:
    windows = {
        "BREAKFAST": {"service_start": "00:00", "service_end": "23:59", "deadline_hours_before": 0},
        "LUNCH": {"service_start": "00:00", "service_end": "23:59", "deadline_hours_before": 0},
        "DINNER": {"service_start": "00:00", "service_end": "23:59", "deadline_hours_before": 0},
    }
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
            "service_days": [
                "monday",
                "tuesday",
                "wednesday",
                "thursday",
                "friday",
                "saturday",
                "sunday",
            ],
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


async def _enroll_student_with_subscription(
    client: AsyncClient,
    db: AsyncSession,
    *,
    hotel: Hotel,
    student_token: str,
    credits: int = 20,
    price_paise: int = 240000,
    duration_days: int = 30,
) -> str:
    plan = MealPlan(
        hotel_id=hotel.id,
        name=f"SaaS Plan {uuid4().hex[:4]}",
        description="Monthly meal pass",
        price_paise=price_paise,
        plan_type=PlanType.MONTHLY,
        billing_model="FIXED_CREDIT",
        included_meal_types=["BREAKFAST", "LUNCH", "DINNER"],
        included_credits=credits,
        eligible_days=[
            "monday",
            "tuesday",
            "wednesday",
            "thursday",
            "friday",
            "saturday",
            "sunday",
        ],
        duration_days=duration_days,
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
    pay_id = f"pay_p8_{uuid4().hex[:8]}"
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
async def test_phase8_overview_metrics_students_directory_and_rbac_differences(
    async_client: AsyncClient, db_session: AsyncSession
):
    _, admin_token = await _create_user_and_login(
        async_client,
        db_session,
        email="admin.p8.ov@mealpass.com",
        phone="+919910001001",
        full_name="Admin P8",
        is_superuser=True,
    )
    owner_a, owner_a_token = await _create_user_and_login(
        async_client,
        db_session,
        email="owner.a.p8@mealpass.com",
        phone="+919910001002",
        full_name="Owner Alpha",
    )
    manager_a, manager_a_token = await _create_user_and_login(
        async_client,
        db_session,
        email="manager.a.p8@mealpass.com",
        phone="+919910001003",
        full_name="Manager Alpha",
    )
    staff_a, staff_a_token = await _create_user_and_login(
        async_client,
        db_session,
        email="staff.a.p8@mealpass.com",
        phone="+919910001004",
        full_name="Staff Alpha",
    )
    owner_b, owner_b_token = await _create_user_and_login(
        async_client,
        db_session,
        email="owner.b.p8@mealpass.com",
        phone="+919910001005",
        full_name="Owner Beta",
    )
    student_1, student_1_token = await _create_user_and_login(
        async_client,
        db_session,
        email="aarav.p8@mealpass.com",
        phone="+919910001006",
        full_name="Aarav Sharma",
    )
    student_2, student_2_token = await _create_user_and_login(
        async_client,
        db_session,
        email="diya.p8@mealpass.com",
        phone="+919910001007",
        full_name="Diya Patel",
    )

    hotel_a, qr_a = await _setup_approved_hotel(
        async_client,
        db_session,
        admin_token=admin_token,
        owner=owner_a,
        name="Alpha Mess & Kitchen",
        slug=f"alpha-mess-{uuid4().hex[:6]}",
    )
    hotel_b, _ = await _setup_approved_hotel(
        async_client,
        db_session,
        admin_token=admin_token,
        owner=owner_b,
        name="Beta Canteen",
        slug=f"beta-canteen-{uuid4().hex[:6]}",
    )

    db_session.add(
        HotelMembership(user_id=manager_a.id, hotel_id=hotel_a.id, role=HotelRole.HOTEL_MANAGER)
    )
    db_session.add(
        HotelMembership(user_id=staff_a.id, hotel_id=hotel_a.id, role=HotelRole.HOTEL_STAFF)
    )
    await db_session.commit()

    sub_1_id = await _enroll_student_with_subscription(
        async_client,
        db_session,
        hotel=hotel_a,
        student_token=student_1_token,
        credits=20,
        price_paise=250000,
        duration_days=30,
    )
    # Expiring soon student subscription (5 days)
    await _enroll_student_with_subscription(
        async_client,
        db_session,
        hotel=hotel_a,
        student_token=student_2_token,
        credits=10,
        price_paise=90000,
        duration_days=5,
    )

    # Check in student_1 once via permanent QR
    checkin_res = await async_client.post(
        "/api/v1/attendance/check-in",
        json={
            "qr_input": qr_a,
            "subscription_id": sub_1_id,
            "meal_type": "LUNCH",
            "idempotency_key": f"p8-ov-{uuid4().hex[:10]}",
        },
        headers={"Authorization": f"Bearer {student_1_token}"},
    )
    assert checkin_res.status_code == 200, checkin_res.text

    # Owner sees real overview metrics + monthly_revenue_paise
    ov_owner = await async_client.get(
        f"/api/v1/hotels/{hotel_a.id}/dashboard/overview",
        headers={"Authorization": f"Bearer {owner_a_token}"},
    )
    assert ov_owner.status_code == 200, ov_owner.text
    ov_data = ov_owner.json()
    assert ov_data["total_active_students"] == 2
    assert ov_data["todays_checked_in"] == 1
    assert ov_data["active_subscriptions"] == 2
    assert ov_data["expiring_subscriptions"] == 1
    assert ov_data["monthly_revenue_paise"] == 340000
    assert len(ov_data["daily_trend"]) == 7
    assert len(ov_data["expiring_soon_items"]) == 1
    assert ov_data["expiring_soon_items"][0]["student_name"] == "Diya Patel"

    # Staff sees operational KPIs, but monthly_revenue_paise is masked as None
    ov_staff = await async_client.get(
        f"/api/v1/hotels/{hotel_a.id}/dashboard/overview",
        headers={"Authorization": f"Bearer {staff_a_token}"},
    )
    assert ov_staff.status_code == 200, ov_staff.text
    assert ov_staff.json()["total_active_students"] == 2
    assert ov_staff.json()["monthly_revenue_paise"] is None

    # Tenant isolation: Hotel B owner cannot view Hotel A overview
    ov_cross = await async_client.get(
        f"/api/v1/hotels/{hotel_a.id}/dashboard/overview",
        headers={"Authorization": f"Bearer {owner_b_token}"},
    )
    assert ov_cross.status_code == 403

    # Students directory search & filter
    stu_all = await async_client.get(
        f"/api/v1/hotels/{hotel_a.id}/dashboard/students",
        params={"q": "Aarav"},
        headers={"Authorization": f"Bearer {staff_a_token}"},
    )
    assert stu_all.status_code == 200
    assert stu_all.json()["total"] == 1
    assert stu_all.json()["items"][0]["available_credits"] == 19

    stu_expiring = await async_client.get(
        f"/api/v1/hotels/{hotel_a.id}/dashboard/students",
        params={"status_filter": "expiring"},
        headers={"Authorization": f"Bearer {owner_a_token}"},
    )
    assert stu_expiring.status_code == 200
    assert stu_expiring.json()["total"] == 1
    assert stu_expiring.json()["items"][0]["full_name"] == "Diya Patel"

    # Student profile detail: Owner sees attendance_history; Staff does not
    detail_owner = await async_client.get(
        f"/api/v1/hotels/{hotel_a.id}/dashboard/students/{student_1.id}",
        headers={"Authorization": f"Bearer {owner_a_token}"},
    )
    assert detail_owner.status_code == 200
    d_owner = detail_owner.json()
    assert d_owner["total_checkins"] == 1
    assert len(d_owner["attendance_history"]) == 1
    assert len(d_owner["credit_history"]) >= 2

    detail_staff = await async_client.get(
        f"/api/v1/hotels/{hotel_a.id}/dashboard/students/{student_1.id}",
        headers={"Authorization": f"Bearer {staff_a_token}"},
    )
    assert detail_staff.status_code == 200
    d_staff = detail_staff.json()
    assert d_staff["total_checkins"] is None
    assert d_staff["attendance_history"] == []

    # Subscriptions table: Owner & Manager allowed, Staff rejected with 403
    subs_mgr = await async_client.get(
        f"/api/v1/hotels/{hotel_a.id}/dashboard/subscriptions",
        params={"q": "Diya"},
        headers={"Authorization": f"Bearer {manager_a_token}"},
    )
    assert subs_mgr.status_code == 200
    assert subs_mgr.json()["total"] == 1

    subs_staff = await async_client.get(
        f"/api/v1/hotels/{hotel_a.id}/dashboard/subscriptions",
        headers={"Authorization": f"Bearer {staff_a_token}"},
    )
    assert subs_staff.status_code == 403


@pytest.mark.asyncio
async def test_phase8_attendance_history_csv_excel_export_and_comprehensive_reports(
    async_client: AsyncClient, db_session: AsyncSession
):
    _, admin_token = await _create_user_and_login(
        async_client,
        db_session,
        email="admin.p8.rep@mealpass.com",
        phone="+919910002001",
        full_name="Admin P8 Rep",
        is_superuser=True,
    )
    owner, owner_token = await _create_user_and_login(
        async_client,
        db_session,
        email="owner.p8.rep@mealpass.com",
        phone="+919910002002",
        full_name="Owner Reports",
    )
    manager, manager_token = await _create_user_and_login(
        async_client,
        db_session,
        email="manager.p8.rep@mealpass.com",
        phone="+919910002003",
        full_name="Manager Reports",
    )
    staff, staff_token = await _create_user_and_login(
        async_client,
        db_session,
        email="staff.p8.rep@mealpass.com",
        phone="+919910002004",
        full_name="Staff Reports",
    )
    other_owner, other_owner_token = await _create_user_and_login(
        async_client,
        db_session,
        email="other.p8.rep@mealpass.com",
        phone="+919910002005",
        full_name="Other Owner",
    )
    student, student_token = await _create_user_and_login(
        async_client,
        db_session,
        email="rohan.p8.rep@mealpass.com",
        phone="+919910002006",
        full_name="Rohan Kulkarni",
    )

    hotel, qr_token = await _setup_approved_hotel(
        async_client,
        db_session,
        admin_token=admin_token,
        owner=owner,
        name="Campus Spice Mess",
        slug=f"campus-spice-{uuid4().hex[:6]}",
    )
    db_session.add(
        HotelMembership(user_id=manager.id, hotel_id=hotel.id, role=HotelRole.HOTEL_MANAGER)
    )
    db_session.add(
        HotelMembership(user_id=staff.id, hotel_id=hotel.id, role=HotelRole.HOTEL_STAFF)
    )
    await db_session.commit()

    sub_id = await _enroll_student_with_subscription(
        async_client,
        db_session,
        hotel=hotel,
        student_token=student_token,
        credits=15,
        price_paise=180000,
    )

    # Check in once for BREAKFAST and once for DINNER
    for meal in ("BREAKFAST", "DINNER"):
        r = await async_client.post(
            "/api/v1/attendance/check-in",
            json={
                "qr_input": qr_token,
                "subscription_id": sub_id,
                "meal_type": meal,
                "idempotency_key": f"p8-rep-{meal}-{uuid4().hex[:8]}",
            },
            headers={"Authorization": f"Bearer {student_token}"},
        )
        assert r.status_code == 200, r.text

    # Owner attendance history with meal filter + search
    hist_res = await async_client.get(
        f"/api/v1/hotels/{hotel.id}/dashboard/attendance/history",
        params={"meal_type": "DINNER", "q": "Rohan"},
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert hist_res.status_code == 200, hist_res.text
    hist_data = hist_res.json()
    assert hist_data["total"] == 1
    assert hist_data["items"][0]["meal_type"] == "DINNER"
    assert hist_data["items"][0]["student_name"] == "Rohan Kulkarni"

    # Manager & Staff cannot access attendance history (owner-only)
    assert (
        await async_client.get(
            f"/api/v1/hotels/{hotel.id}/dashboard/attendance/history",
            headers={"Authorization": f"Bearer {manager_token}"},
        )
    ).status_code == 403
    assert (
        await async_client.get(
            f"/api/v1/hotels/{hotel.id}/dashboard/attendance/history",
            headers={"Authorization": f"Bearer {staff_token}"},
        )
    ).status_code == 403

    # Export CSV & Excel (owner-only)
    csv_res = await async_client.get(
        f"/api/v1/hotels/{hotel.id}/dashboard/attendance/export",
        params={"format": "csv"},
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.headers["content-type"]
    assert "Rohan Kulkarni" in csv_res.text
    assert "BREAKFAST" in csv_res.text
    assert "DINNER" in csv_res.text

    xls_res = await async_client.get(
        f"/api/v1/hotels/{hotel.id}/dashboard/attendance/export",
        params={"format": "excel"},
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert xls_res.status_code == 200
    assert "application/vnd.ms-excel" in xls_res.headers["content-type"]
    assert "Rohan Kulkarni" in xls_res.text

    assert (
        await async_client.get(
            f"/api/v1/hotels/{hotel.id}/dashboard/attendance/export",
            params={"format": "csv"},
            headers={"Authorization": f"Bearer {staff_token}"},
        )
    ).status_code == 403

    # Comprehensive reports (all 6 datasets) - owner only
    rep_res = await async_client.get(
        f"/api/v1/hotels/{hotel.id}/dashboard/reports",
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert rep_res.status_code == 200, rep_res.text
    rep = rep_res.json()
    assert len(rep["daily_attendance"]) >= 1
    assert len(rep["monthly_attendance"]) >= 1
    assert len(rep["meal_consumption"]) >= 1
    assert rep["subscriptions"]["total_subscriptions"] == 1
    assert rep["subscriptions"]["active_count"] == 1
    assert rep["payments"]["online_captured_paise"] == 180000
    assert rep["payments"]["net_revenue_paise"] == 180000
    assert rep["credits"]["total_initial_issued"] == 15
    assert rep["credits"]["total_consumed"] == 2
    assert rep["credits"]["total_outstanding_balance"] == 13

    # Staff, Manager & cross-hotel Owner blocked from reports
    for tok in (staff_token, manager_token, other_owner_token):
        r_denied = await async_client.get(
            f"/api/v1/hotels/{hotel.id}/dashboard/reports",
            headers={"Authorization": f"Bearer {tok}"},
        )
        assert r_denied.status_code == 403
