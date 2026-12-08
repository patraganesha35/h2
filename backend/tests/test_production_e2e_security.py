from datetime import date, timedelta
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, settings
from app.core.security import hash_password
from app.models.hotel import Hotel, HotelStatus
from app.models.tenant import CreditAccount, CreditTransaction, CreditTransactionType
from app.models.user import User
from app.services.payment_provider import get_payment_provider


@pytest.mark.asyncio
async def test_phase12_complete_15_step_e2e_journey(
    async_client: AsyncClient, db_session: AsyncSession, monkeypatch
):
    """
    Complete end-to-end verification across all 15 Phase 12 workflows:
    1. Student registration + Email OTP verification
    2. Hotel registration + Email OTP verification
    3. Hotel approval
    4. Hotel creates food item, menu, and meal plan
    5. Student purchases subscription
    6. Payment verification
    7. Credit issuance
    8. Student cancels a meal
    9. Credit restoration
    10. Hotel generates permanent QR session
    11. Student scans QR
    12. Attendance is recorded
    13. Credit is deducted
    14. Hotel views attendance
    15. Student views meal & attendance history
    """
    from app.services import notification_service

    otp_map: dict[str, str] = {}

    async def _cap_otp(*, to_email: str, full_name: str, otp_code: str, expire_minutes: int):
        otp_map[to_email] = otp_code

    monkeypatch.setattr(notification_service, "send_registration_otp_email", _cap_otp)

    # Seed SUPER_ADMIN
    admin = User(
        full_name="Phase 12 Root Admin",
        email="admin.e2e@mealpass.com",
        phone_number="+919950000001",
        hashed_password=hash_password("StrongAdminPass123!"),
        is_active=True,
        is_superuser=True,
    )
    db_session.add(admin)
    await db_session.commit()
    await db_session.refresh(admin)

    admin_login = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "admin.e2e@mealpass.com", "password": "StrongAdminPass123!"},
    )
    assert admin_login.status_code == 200
    admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

    # Step 1: Student registration + Email OTP verification
    stu_init = await async_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "E2E Student",
            "email": "student.e2e@campus.edu",
            "phone_number": "+919950000002",
            "password": "StudentPass123!",
            "password_confirmation": "StudentPass123!",
            "accept_terms": True,
        },
    )
    assert stu_init.status_code == 202, stu_init.text
    stu_reg = await async_client.post(
        "/api/v1/auth/register/verify-otp",
        json={"email": "student.e2e@campus.edu", "otp": otp_map["student.e2e@campus.edu"]},
    )
    assert stu_reg.status_code == 201, stu_reg.text
    stu_login = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "student.e2e@campus.edu", "password": "StudentPass123!"},
    )
    assert stu_login.status_code == 200
    stu_headers = {"Authorization": f"Bearer {stu_login.json()['access_token']}"}

    # Step 2: Hotel owner registration + Email OTP + hotel onboarding application
    owner_init = await async_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "E2E Hotel Owner",
            "email": "owner.e2e@dining.in",
            "phone_number": "+919950000003",
            "password": "OwnerPass123!",
            "password_confirmation": "OwnerPass123!",
            "account_type": "HOTEL_OWNER",
            "accept_terms": True,
        },
    )
    assert owner_init.status_code == 202, owner_init.text
    owner_reg = await async_client.post(
        "/api/v1/auth/register/verify-otp",
        json={"email": "owner.e2e@dining.in", "otp": otp_map["owner.e2e@dining.in"]},
    )
    assert owner_reg.status_code == 201, owner_reg.text
    owner_login = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "owner.e2e@dining.in", "password": "OwnerPass123!"},
    )
    assert owner_login.status_code == 200
    owner_headers = {"Authorization": f"Bearer {owner_login.json()['access_token']}"}

    onboard_res = await async_client.post(
        "/api/v1/hotels/onboard",
        json={
            "name": "Phase 12 E2E Dining Hall",
            "owner_name": "E2E Hotel Owner",
            "owner_email": "owner.e2e@dining.in",
            "owner_phone": "+919950000003",
            "phone_number": "+919950000003",
            "email": "contact@e2edining.in",
            "address_line": "100 Main Campus Rd",
            "city": "Pune",
            "state": "Maharashtra",
            "pin_code": "411001",
            "description": "End-to-end verified campus kitchen",
            "operating_hours": {
                d: {"open": "00:00", "close": "23:59", "is_closed": False}
                for d in ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
            },
        },
        headers=owner_headers,
    )
    assert onboard_res.status_code == 201, onboard_res.text
    hotel_id = onboard_res.json()["id"]
    assert onboard_res.json()["status"] == "PENDING"

    # Step 3: Hotel approval by SUPER_ADMIN + deterministic UTC service windows
    approve_res = await async_client.post(
        f"/api/v1/admin/hotels/{hotel_id}/approve",
        headers=admin_headers,
    )
    assert approve_res.status_code == 200, approve_res.text
    assert approve_res.json()["status"] == "APPROVED"

    settings_res = await async_client.put(
        f"/api/v1/hotels/{hotel_id}/settings",
        json={
            "auto_accept_subscribers": True,
            "payout_account_label": "E2E Dining",
            "payout_upi_or_bank": "e2e@upi",
            "notifications_enabled": True,
            "timezone": "UTC",
            "meal_service_windows": {
                "LUNCH": {"service_start": "12:00", "service_end": "14:30", "deadline_hours_before": 2},
                "DINNER": {"service_start": "00:00", "service_end": "23:59", "deadline_hours_before": 0},
            },
            "service_days": ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"],
        },
        headers=owner_headers,
    )
    assert settings_res.status_code == 200, settings_res.text

    # Step 4: Hotel creates food item, publishes daily menus, and creates meal plan
    food_res = await async_client.post(
        f"/api/v1/hotels/{hotel_id}/food-items",
        json={
            "name": "Special Veg Thali",
            "description": "Balanced daily meal",
            "price_paise": 12000,
            "is_vegetarian": True,
            "is_available": True,
            "available_meal_types": ["LUNCH", "DINNER"],
        },
        headers=owner_headers,
    )
    assert food_res.status_code == 201, food_res.text
    food_id = food_res.json()["id"]

    today = date.today()
    dinner_menu_res = await async_client.put(
        f"/api/v1/hotels/{hotel_id}/menus/daily",
        json={
            "menu_date": today.isoformat(),
            "meal_type": "DINNER",
            "title": "Tonight Dinner Thali",
            "is_published": True,
            "items": [{"food_item_id": food_id, "is_available": True}],
        },
        headers=owner_headers,
    )
    assert dinner_menu_res.status_code == 200, dinner_menu_res.text

    plan_res = await async_client.post(
        f"/api/v1/hotels/{hotel_id}/plans",
        json={
            "name": "E2E Monthly 15 Meals",
            "description": "15 flexible credits",
            "price_paise": 150000,
            "plan_type": "MONTHLY",
            "billing_model": "FIXED_CREDIT",
            "included_meal_types": ["LUNCH", "DINNER"],
            "included_credits": 15,
            "eligible_days": ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"],
            "duration_days": 30,
            "meals_per_day": 2,
            "cancellation_deadline_hours": 2,
            "meal_selection_policy": "DAILY_SELECTION",
            "is_published": True,
        },
        headers=owner_headers,
    )
    assert plan_res.status_code == 201, plan_res.text
    plan_id = plan_res.json()["id"]

    # Step 5: Student purchases subscription
    order_res = await async_client.post(
        "/api/v1/subscriptions/orders",
        json={
            "hotel_id": hotel_id,
            "meal_plan_id": plan_id,
            "start_date": today.isoformat(),
            "confirm_terms": True,
        },
        headers=stu_headers,
    )
    assert order_res.status_code == 201, order_res.text
    sub_id = order_res.json()["subscription"]["id"]
    prov_order_id = order_res.json()["payment_order"]["provider_order_id"]

    # Step 6: Payment verification
    provider = get_payment_provider()
    pay_id = f"pay_e2e_{uuid4().hex[:8]}"
    sig = provider.sign_checkout_payload(prov_order_id, pay_id)
    verify_res = await async_client.post(
        f"/api/v1/subscriptions/{sub_id}/verify-payment",
        json={
            "razorpay_order_id": prov_order_id,
            "razorpay_payment_id": pay_id,
            "razorpay_signature": sig,
        },
        headers=stu_headers,
    )
    assert verify_res.status_code == 200, verify_res.text
    assert verify_res.json()["status"] == "ACTIVE"

    # Step 7: Credit issuance
    wallet_before = await async_client.get("/api/v1/credits/wallet", headers=stu_headers)
    assert wallet_before.status_code == 200
    assert wallet_before.json()["total_available_credits"] == 15

    # Step 8 & 9: Student books upcoming LUNCH slot (day+2, safely before deadline), cancels it, and restores credit
    future_lunch_date = today + timedelta(days=2)
    book_res = await async_client.post(
        "/api/v1/credits/upcoming-meals/book",
        json={
            "subscription_id": sub_id,
            "meal_date": future_lunch_date.isoformat(),
            "meal_type": "LUNCH",
        },
        headers=stu_headers,
    )
    assert book_res.status_code == 200, book_res.text
    assert book_res.json()["status"] == "RESERVED"

    wallet_reserved = await async_client.get("/api/v1/credits/wallet", headers=stu_headers)
    assert wallet_reserved.json()["total_available_credits"] == 14
    assert wallet_reserved.json()["total_reserved_credits"] == 1

    cancel_res = await async_client.post(
        "/api/v1/credits/cancellations",
        json={
            "subscription_id": sub_id,
            "meal_date": future_lunch_date.isoformat(),
            "meal_type": "LUNCH",
            "reason": "Attending afternoon lab off-campus",
        },
        headers=stu_headers,
    )
    assert cancel_res.status_code == 200, cancel_res.text
    assert cancel_res.json()["credits_restored"] == 1
    assert cancel_res.json()["new_available_balance"] == 15

    wallet_restored = await async_client.get("/api/v1/credits/wallet", headers=stu_headers)
    assert wallet_restored.json()["total_available_credits"] == 15
    assert wallet_restored.json()["total_reserved_credits"] == 0

    # Step 10: Hotel generates / inspects permanent QR code
    qr_res = await async_client.get(f"/api/v1/hotels/{hotel_id}/qr", headers=owner_headers)
    assert qr_res.status_code == 200, qr_res.text
    qr_token = qr_res.json()["qr_token"]
    assert qr_res.json()["is_active"] is True

    # Step 11: Student scans permanent QR
    scan_res = await async_client.post(
        "/api/v1/attendance/scan",
        json={"qr_input": qr_token},
        headers=stu_headers,
    )
    assert scan_res.status_code == 200, scan_res.text
    assert scan_res.json()["hotel_id"] == hotel_id
    dinner_opt = next(
        s for s in scan_res.json()["subscriptions"][0]["eligible_services"] if s["meal_type"] == "DINNER"
    )
    assert dinner_opt["eligible_to_check_in"] is True

    # Step 12 & 13: Student checks in -> attendance recorded & 1 credit deducted
    checkin_res = await async_client.post(
        "/api/v1/attendance/check-in",
        json={
            "qr_input": qr_token,
            "subscription_id": sub_id,
            "meal_type": "DINNER",
            "idempotency_key": f"e2e-checkin-{uuid4().hex}",
        },
        headers=stu_headers,
    )
    assert checkin_res.status_code == 200, checkin_res.text
    assert checkin_res.json()["credits_remaining"] == 14

    wallet_after = await async_client.get("/api/v1/credits/wallet", headers=stu_headers)
    assert wallet_after.json()["total_available_credits"] == 14
    assert wallet_after.json()["total_consumed_credits"] == 1

    # Step 14: Hotel views attendance
    hotel_att = await async_client.get(
        f"/api/v1/hotels/{hotel_id}/dashboard/attendance/history",
        headers=owner_headers,
    )
    assert hotel_att.status_code == 200, hotel_att.text
    assert any(
        item["subscription_id"] == sub_id and item["meal_type"] == "DINNER"
        for item in hotel_att.json()["items"]
    )

    # Step 15: Student views attendance & meal credit ledger history
    stu_att = await async_client.get("/api/v1/attendance/history", headers=stu_headers)
    assert stu_att.status_code == 200, stu_att.text
    assert len(stu_att.json()["items"]) == 1
    assert stu_att.json()["items"][0]["meal_type"] == "DINNER"
    assert "Special Veg Thali" in stu_att.json()["items"][0]["food_served"]

    stu_ledger = await async_client.get(f"/api/v1/credits/accounts/{sub_id}", headers=stu_headers)
    assert stu_ledger.status_code == 200
    assert stu_ledger.json()["account"]["is_reconciled"] is True
    assert stu_ledger.json()["account"]["current_balance"] == 14
    tx_types = [t["transaction_type"] for t in stu_ledger.json()["transactions"]]
    assert CreditTransactionType.INITIAL_CREDIT.value in tx_types
    assert CreditTransactionType.MEAL_CONSUMED.value in tx_types


@pytest.mark.asyncio
async def test_phase12_security_audit_and_guardrails(
    async_client: AsyncClient, db_session: AsyncSession, monkeypatch
):
    # 1. Runtime security config validation catches unsafe production defaults & live key mistakes
    unsafe_prod = Settings(
        ENVIRONMENT="production",
        DEBUG=True,
        DATABASE_URL="sqlite+aiosqlite:///./bad.db",
        SECRET_KEY="change-this-to-a-secure-random-secret-key-in-production",
        RAZORPAY_WEBHOOK_SECRET="rzp_test_webhook_secret_change_in_ci",
        POSTGRES_PASSWORD="mealpass_secure_password",
        CORS_ORIGINS=["*", "https://app.mealpass.com"],
        COOKIE_SECURE=False,
        ALLOW_LIVE_PAYMENTS=True,
        RAZORPAY_MODE="sandbox_local",
    )
    violations = unsafe_prod.validate_runtime_security()
    assert len(violations) >= 7

    safe_prod = Settings(
        ENVIRONMENT="production",
        DEBUG=False,
        DATABASE_URL=None,
        SECRET_KEY="A" * 48,
        RAZORPAY_WEBHOOK_SECRET="prod_webhook_secret_very_random_123456",
        POSTGRES_PASSWORD="StrongDbPassword_998877",
        CORS_ORIGINS=["https://app.mealpass.com"],
        COOKIE_SECURE=True,
        ALLOW_LIVE_PAYMENTS=False,
    )
    assert safe_prod.validate_runtime_security() == []

    # 2. HTTP security headers & health/readiness probes
    health_res = await async_client.get("/api/v1/health")
    assert health_res.status_code == 200
    assert health_res.headers.get("x-content-type-options") == "nosniff"
    assert health_res.headers.get("x-frame-options") == "DENY"
    assert "camera=(self)" in (health_res.headers.get("permissions-policy") or "")
    assert health_res.headers.get("x-request-id")

    live_res = await async_client.get("/api/v1/health/live")
    assert live_res.status_code == 200
    assert live_res.json()["status"] == "alive"

    # Mock DB unreachable for /health/ready -> must return 503
    async def _db_down():
        return False

    from app.api.v1.endpoints import health as health_endpoint

    monkeypatch.setattr(health_endpoint, "check_database_connection", _db_down)
    ready_down = await async_client.get("/api/v1/health/ready")
    assert ready_down.status_code == 503

    async def _db_up():
        return True

    monkeypatch.setattr(health_endpoint, "check_database_connection", _db_up)
    ready_up = await async_client.get("/api/v1/health/ready")
    assert ready_up.status_code == 200

    # 3. Spoofed image upload (XSS/HTML payload pretending to be image/png) blocked by magic bytes check
    owner = User(
        full_name="Security Owner",
        email="sec.owner@dining.in",
        phone_number="+919950009001",
        hashed_password=hash_password("SecPass123!"),
        is_active=True,
    )
    db_session.add(owner)
    await db_session.commit()
    await db_session.refresh(owner)

    owner_login = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "sec.owner@dining.in", "password": "SecPass123!"},
    )
    assert owner_login.status_code == 200
    assert owner_login.headers.get("cache-control") == "no-store"
    owner_headers = {"Authorization": f"Bearer {owner_login.json()['access_token']}"}

    hotel = Hotel(
        name="Security Kitchen",
        slug=f"sec-kitchen-{uuid4().hex[:6]}",
        status=HotelStatus.APPROVED,
        owner_user_id=owner.id,
    )
    db_session.add(hotel)
    await db_session.commit()
    await db_session.refresh(hotel)

    from app.models.hotel import HotelMembership, HotelRole

    db_session.add(HotelMembership(user_id=owner.id, hotel_id=hotel.id, role=HotelRole.HOTEL_OWNER))
    await db_session.commit()

    spoof_res = await async_client.post(
        f"/api/v1/hotels/{hotel.id}/uploads/image",
        files={"file": ("xss.png", b"<script>alert(1)</script>", "image/png")},
        headers=owner_headers,
    )
    assert spoof_res.status_code == 400
    assert "magic" in spoof_res.text.lower() or "signature" in spoof_res.text.lower()

    # 4. SQL injection probes safely handled via parameterized SQLAlchemy queries
    sqli_discover = await async_client.get(
        "/api/v1/discover/hotels",
        params={"q": "x' OR '1'='1'; DROP TABLE hotels; --"},
    )
    assert sqli_discover.status_code == 200
    assert sqli_discover.json()["items"] == []

    sqli_login = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "admin' OR 1=1 --@mealpass.com", "password": "x"},
    )
    assert sqli_login.status_code in {401, 422}

    # 5. Password reset never leaks token in API payload & CSRF enforced on /auth/refresh
    reset_req = await async_client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "sec.owner@dining.in"},
    )
    assert reset_req.status_code == 200
    assert "token" not in reset_req.json()

    csrf_fail = await async_client.post("/api/v1/auth/refresh")
    assert csrf_fail.status_code == 403

    # 6. Brute-force rate limit enforcement on /auth/login (429 Too Many Requests)
    monkeypatch.setattr(settings, "AUTH_RATE_LIMIT_PER_MINUTE", 3)
    for idx in range(3):
        r = await async_client.post(
            "/api/v1/auth/login",
            json={"email": "bruteforce@mealpass.com", "password": f"Wrong{idx}"},
        )
        assert r.status_code == 401
    throttled = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "bruteforce@mealpass.com", "password": "Wrong4"},
    )
    assert throttled.status_code == 429
