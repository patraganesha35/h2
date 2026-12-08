from datetime import date, timedelta
from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rate_limit import scan_rate_limiter
from app.core.security import hash_password
from app.models.hotel import Hotel, HotelMembership, HotelRole, HotelStatus
from app.models.tenant import (
    DailyMenu,
    FoodItem,
    HotelQrCode,
    MealPlan,
    MealSelectionPolicy,
    MenuItem,
    PlanType,
)
from app.models.user import User
from app.services.payment_provider import get_payment_provider


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    scan_rate_limiter.reset()
    yield
    scan_rate_limiter.reset()


@pytest.mark.asyncio
async def test_phase9_complete_student_journey_registration_to_checkin_history_and_payments(
    async_client: AsyncClient, db_session: AsyncSession
):
    # 1. Seed admin + approved partner hotel + owner + food options + menu + plan + permanent QR
    admin = User(
        full_name="Platform Admin P9",
        email="admin.p9@mealpass.com",
        phone_number="+919920001001",
        hashed_password=hash_password("StrongPass123"),
        is_active=True,
        is_superuser=True,
    )
    owner = User(
        full_name="Hostel Mess Owner",
        email="owner.p9@mealpass.com",
        phone_number="+919920001002",
        hashed_password=hash_password("StrongPass123"),
        is_active=True,
    )
    other_student = User(
        full_name="Other Student",
        email="other.p9@mealpass.com",
        phone_number="+919920001003",
        hashed_password=hash_password("StrongPass123"),
        is_active=True,
    )
    db_session.add_all([admin, owner, other_student])
    await db_session.commit()
    await db_session.refresh(admin)
    await db_session.refresh(owner)
    await db_session.refresh(other_student)

    admin_login = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "admin.p9@mealpass.com", "password": "StrongPass123"},
    )
    assert admin_login.status_code == 200
    admin_token = admin_login.json()["access_token"]

    hotel = Hotel(
        name="Campus Harvest Kitchen",
        slug=f"campus-harvest-{uuid4().hex[:6]}",
        description="Fresh hygienic student dining hall",
        city="Pune",
        state="Maharashtra",
        pin_code="411004",
        address_line="42 FC Road, Shivajinagar",
        phone_number="+919920001099",
        images=["https://cdn.example.com/harvest-hall.jpg"],
        status=HotelStatus.PENDING,
        owner_user_id=owner.id,
        settings={
            "auto_accept_subscribers": True,
            "payout_account_label": "Harvest",
            "payout_upi_or_bank": "harvest@upi",
            "notifications_enabled": True,
            "timezone": "UTC",
            "meal_service_windows": {
                "BREAKFAST": {
                    "service_start": "00:00",
                    "service_end": "23:59",
                    "deadline_hours_before": 0,
                },
                "LUNCH": {
                    "service_start": "00:00",
                    "service_end": "23:59",
                    "deadline_hours_before": 0,
                },
                "DINNER": {
                    "service_start": "00:00",
                    "service_end": "23:59",
                    "deadline_hours_before": 1,
                },
            },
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
    db_session.add(hotel)
    await db_session.commit()
    await db_session.refresh(hotel)

    db_session.add(HotelMembership(user_id=owner.id, hotel_id=hotel.id, role=HotelRole.HOTEL_OWNER))
    await db_session.commit()

    approve_res = await async_client.post(
        f"/api/v1/admin/hotels/{hotel.id}/approve",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert approve_res.status_code == 200, approve_res.text

    qr_row = (
        await db_session.execute(
            select(HotelQrCode).where(
                HotelQrCode.hotel_id == hotel.id,
                HotelQrCode.is_active.is_(True),
            )
        )
    ).scalar_one()

    food_1 = FoodItem(
        hotel_id=hotel.id,
        name="Paneer Butter Masala",
        description="Creamy tomato paneer curry",
        price_paise=11000,
        is_vegetarian=True,
        is_available=True,
        available_meal_types=["LUNCH", "DINNER"],
        is_archived=False,
    )
    food_2 = FoodItem(
        hotel_id=hotel.id,
        name="Jeera Rice",
        description="Aromatic cumin basmati rice",
        price_paise=6000,
        is_vegetarian=True,
        is_available=True,
        available_meal_types=["LUNCH", "DINNER"],
        is_archived=False,
    )
    db_session.add_all([food_1, food_2])
    await db_session.flush()

    today_utc = date.today()
    lunch_menu = DailyMenu(
        hotel_id=hotel.id,
        menu_date=today_utc,
        meal_type="LUNCH",
        title="Special Veg Thali",
        items_summary="Paneer Butter Masala, Jeera Rice",
        is_published=True,
        is_active=True,
    )
    db_session.add(lunch_menu)
    await db_session.flush()

    menu_item_1 = MenuItem(
        hotel_id=hotel.id,
        menu_id=lunch_menu.id,
        food_item_id=food_1.id,
        item_name=food_1.name,
        price_paise=food_1.price_paise,
        is_vegetarian=True,
        is_available=True,
        sort_order=1,
    )
    menu_item_2 = MenuItem(
        hotel_id=hotel.id,
        menu_id=lunch_menu.id,
        food_item_id=food_2.id,
        item_name=food_2.name,
        price_paise=food_2.price_paise,
        is_vegetarian=True,
        is_available=True,
        sort_order=2,
    )
    db_session.add_all([menu_item_1, menu_item_2])

    plan = MealPlan(
        hotel_id=hotel.id,
        name="Monthly 20-Meal Flexi",
        description="Ideal for campus students",
        price_paise=220000,
        plan_type=PlanType.MONTHLY,
        billing_model="FIXED_CREDIT",
        included_meal_types=["BREAKFAST", "LUNCH", "DINNER"],
        included_credits=20,
        eligible_days=[
            "monday",
            "tuesday",
            "wednesday",
            "thursday",
            "friday",
            "saturday",
            "sunday",
        ],
        duration_days=30,
        meals_per_day=2,
        cancellation_deadline_hours=1,
        meal_selection_policy=MealSelectionPolicy.DAILY_SELECTION,
        is_published=True,
        is_active=True,
    )
    db_session.add(plan)
    await db_session.commit()

    # 2. Student Registration (with Email OTP) & Login
    from app.services import notification_service

    otp_box: dict[str, str] = {}
    orig_send = notification_service.send_registration_otp_email

    async def _cap_otp(*, to_email: str, full_name: str, otp_code: str, expire_minutes: int):
        otp_box["code"] = otp_code

    notification_service.send_registration_otp_email = _cap_otp  # type: ignore[assignment]
    try:
        reg_init = await async_client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Aarav Kulkarni",
                "email": "aarav.p9@mealpass.com",
                "phone_number": "+919920001050",
                "password": "StudentPass123!",
                "password_confirmation": "StudentPass123!",
                "accept_terms": True,
            },
        )
        assert reg_init.status_code == 202, reg_init.text
        reg_res = await async_client.post(
            "/api/v1/auth/register/verify-otp",
            json={"email": "aarav.p9@mealpass.com", "otp": otp_box["code"]},
        )
    finally:
        notification_service.send_registration_otp_email = orig_send  # type: ignore[assignment]
    assert reg_res.status_code == 201, reg_res.text

    login_res = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "aarav.p9@mealpass.com", "password": "StudentPass123!"},
    )
    assert login_res.status_code == 200, login_res.text
    student_headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

    # 3. Explore Hotels (with min_plan_price_paise & food_options & photos)
    browse_res = await async_client.get("/api/v1/discover/hotels", params={"q": "Harvest"})
    assert browse_res.status_code == 200
    assert browse_res.json()["total"] == 1
    assert browse_res.json()["items"][0]["min_plan_price_paise"] == 220000

    detail_res = await async_client.get(f"/api/v1/discover/hotels/{hotel.id}")
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["min_plan_price_paise"] == 220000
    assert len(detail["images"]) == 1
    food_names = {f["name"] for f in detail["food_options"]}
    assert food_names == {"Paneer Butter Masala", "Jeera Rice"}

    # 4. Subscription Checkout & Server-Side Payment Verification
    order_res = await async_client.post(
        "/api/v1/subscriptions/orders",
        json={
            "hotel_id": str(hotel.id),
            "meal_plan_id": str(plan.id),
            "start_date": today_utc.isoformat(),
            "confirm_terms": True,
        },
        headers=student_headers,
    )
    assert order_res.status_code == 201, order_res.text
    sub_id = order_res.json()["subscription"]["id"]
    order_id = order_res.json()["payment_order"]["provider_order_id"]

    provider = get_payment_provider()
    pay_id = f"pay_p9_{uuid4().hex[:8]}"
    sig = provider.sign_checkout_payload(order_id, pay_id)
    verify_res = await async_client.post(
        f"/api/v1/subscriptions/{sub_id}/verify-payment",
        json={
            "razorpay_order_id": order_id,
            "razorpay_payment_id": pay_id,
            "razorpay_signature": sig,
        },
        headers=student_headers,
    )
    assert verify_res.status_code == 200, verify_res.text
    assert verify_res.json()["status"] == "ACTIVE"

    # 5. Select dish on Daily Menu & check upcoming meals
    sel_res = await async_client.post(
        f"/api/v1/hotels/{hotel.id}/meal-selections",
        json={
            "menu_id": str(lunch_menu.id),
            "menu_item_id": str(menu_item_1.id),
            "selection_mode": "DAILY_SELECTION",
            "selected_customizations": {},
        },
        headers=student_headers,
    )
    assert sel_res.status_code == 201, sel_res.text

    upcoming_res = await async_client.get(
        "/api/v1/credits/upcoming-meals",
        params={"days_ahead": 7},
        headers=student_headers,
    )
    assert upcoming_res.status_code == 200
    assert len(upcoming_res.json()) > 0

    # 6. Scan Permanent Hotel QR & Atomic Check-In for LUNCH today (20 -> 19 credits)
    scan_res = await async_client.post(
        "/api/v1/attendance/scan",
        json={"qr_input": qr_row.qr_token},
        headers=student_headers,
    )
    assert scan_res.status_code == 200, scan_res.text
    assert len(scan_res.json()["subscriptions"]) == 1

    checkin_res = await async_client.post(
        "/api/v1/attendance/check-in",
        json={
            "qr_input": qr_row.qr_token,
            "subscription_id": sub_id,
            "meal_type": "LUNCH",
            "idempotency_key": f"p9-e2e-{uuid4().hex[:10]}",
        },
        headers=student_headers,
    )
    assert checkin_res.status_code == 200, checkin_res.text
    assert checkin_res.json()["status"] == "CHECKED_IN"

    # 7. Cancel a future meal slot before deadline (restores 1 credit: 19 -> 20)
    future_date = (today_utc + timedelta(days=2)).isoformat()
    cancel_res = await async_client.post(
        "/api/v1/credits/cancellations",
        json={
            "subscription_id": sub_id,
            "meal_date": future_date,
            "meal_type": "DINNER",
            "reason": "Attending evening seminar",
        },
        headers=student_headers,
    )
    assert cancel_res.status_code == 200, cancel_res.text
    assert cancel_res.json()["credits_restored"] == 1

    # 8. Check Meal Wallet with consumed/restored/expired breakdown
    wallet_res = await async_client.get("/api/v1/credits/wallet", headers=student_headers)
    assert wallet_res.status_code == 200, wallet_res.text
    w = wallet_res.json()
    assert w["total_consumed_credits"] == 1
    assert w["total_restored_credits"] == 1
    assert w["total_expired_credits"] == 0
    assert w["total_available_credits"] == 20

    # 8. Check Student Attendance History enriched with Food Served
    att_res = await async_client.get("/api/v1/attendance/history", headers=student_headers)
    assert att_res.status_code == 200, att_res.text
    att_data = att_res.json()
    assert att_data["total"] == 1
    att_item = att_data["items"][0]
    assert att_item["hotel_name"] == "Campus Harvest Kitchen"
    assert att_item["meal_type"] == "LUNCH"
    assert att_item["status"] == "CHECKED_IN"
    assert set(att_item["food_served"]) == {"Paneer Butter Masala", "Jeera Rice"}

    # 9. Check Student Payments History
    pay_hist_res = await async_client.get("/api/v1/subscriptions/my-payments", headers=student_headers)
    assert pay_hist_res.status_code == 200, pay_hist_res.text
    pays = pay_hist_res.json()
    assert len(pays) == 1
    assert pays[0]["hotel_name"] == "Campus Harvest Kitchen"
    assert pays[0]["plan_name"] == "Monthly 20-Meal Flexi"
    assert pays[0]["amount_paise"] == 220000
    assert pays[0]["status"] == "CAPTURED"

    # 10. Verify another student cannot see Aarav's attendance or payments
    other_login = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "other.p9@mealpass.com", "password": "StrongPass123"},
    )
    other_headers = {"Authorization": f"Bearer {other_login.json()['access_token']}"}
    assert (
        await async_client.get("/api/v1/attendance/history", headers=other_headers)
    ).json()["total"] == 0
    assert (
        await async_client.get("/api/v1/subscriptions/my-payments", headers=other_headers)
    ).json() == []
