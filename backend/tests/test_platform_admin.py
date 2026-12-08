from datetime import date, timedelta
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.models.hotel import AuditLog, Hotel, HotelMembership, HotelRole, HotelStatus
from app.models.platform import PlatformInvoicePayment
from app.models.tenant import (
    CreditAccount,
    CreditTransaction,
    CreditTransactionType,
    MealPlan,
    MealSelectionPolicy,
    PaymentRecord,
    PaymentStatus,
    PlanType,
    Subscription,
)
from app.models.user import User
from app.services.payment_provider import get_payment_provider


async def _create_user_and_login(
    async_client: AsyncClient,
    db_session: AsyncSession,
    *,
    full_name: str,
    email: str,
    phone_number: str,
    password: str = "StrongPass123",
    is_superuser: bool = False,
) -> tuple[User, str]:
    user = User(
        full_name=full_name,
        email=email,
        phone_number=phone_number,
        hashed_password=hash_password(password),
        is_active=True,
        is_superuser=is_superuser,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)

    res = await async_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert res.status_code == 200, res.text
    return user, res.json()["access_token"]


@pytest.mark.asyncio
async def test_phase11_platform_admin_permissions_403_enforcement(
    async_client: AsyncClient, db_session: AsyncSession
):
    admin, admin_token = await _create_user_and_login(
        async_client,
        db_session,
        full_name="Platform Super Admin",
        email="super.rbac@mealpass.com",
        phone_number="+919940001001",
        is_superuser=True,
    )
    owner, owner_token = await _create_user_and_login(
        async_client,
        db_session,
        full_name="Owner User",
        email="owner.rbac@hotel.in",
        phone_number="+919940001002",
    )
    manager, manager_token = await _create_user_and_login(
        async_client,
        db_session,
        full_name="Manager User",
        email="manager.rbac@hotel.in",
        phone_number="+919940001003",
    )
    staff, staff_token = await _create_user_and_login(
        async_client,
        db_session,
        full_name="Staff User",
        email="staff.rbac@hotel.in",
        phone_number="+919940001004",
    )
    student, student_token = await _create_user_and_login(
        async_client,
        db_session,
        full_name="Student User",
        email="student.rbac@campus.edu",
        phone_number="+919940001005",
    )

    hotel = Hotel(
        name="RBAC Dining Hall",
        slug=f"rbac-hall-{uuid4().hex[:6]}",
        status=HotelStatus.PENDING,
        owner_user_id=owner.id,
    )
    db_session.add(hotel)
    await db_session.commit()
    await db_session.refresh(hotel)

    db_session.add_all(
        [
            HotelMembership(user_id=owner.id, hotel_id=hotel.id, role=HotelRole.HOTEL_OWNER),
            HotelMembership(user_id=manager.id, hotel_id=hotel.id, role=HotelRole.HOTEL_MANAGER),
            HotelMembership(user_id=staff.id, hotel_id=hotel.id, role=HotelRole.HOTEL_STAFF),
            HotelMembership(user_id=student.id, hotel_id=hotel.id, role=HotelRole.STUDENT),
        ]
    )
    await db_session.commit()

    # Admin seeds platform plans cleanly and approves hotel
    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    plans_res = await async_client.get("/api/v1/admin/platform-plans", headers=admin_headers)
    assert plans_res.status_code == 200
    first_plan_id = plans_res.json()[0]["id"]

    fake_sub_id = str(uuid4())
    protected_requests = [
        ("GET", "/api/v1/admin/overview", None),
        ("GET", "/api/v1/admin/users", None),
        ("GET", "/api/v1/admin/hotels", None),
        ("GET", f"/api/v1/admin/hotels/{hotel.id}/profile", None),
        ("POST", f"/api/v1/admin/hotels/{hotel.id}/approve", None),
        ("POST", f"/api/v1/admin/hotels/{hotel.id}/reject", {"reason": "Nope"}),
        ("POST", f"/api/v1/admin/hotels/{hotel.id}/suspend", {"reason": "Policy"}),
        ("POST", f"/api/v1/admin/hotels/{hotel.id}/reactivate", {"reason": "Fixed"}),
        (
            "POST",
            f"/api/v1/admin/users/{student.id}/status",
            {"is_active": False, "reason": "Abuse"},
        ),
        ("GET", "/api/v1/admin/platform-plans", None),
        (
            "POST",
            "/api/v1/admin/platform-plans",
            {
                "code": "FORBIDDEN_TEST",
                "name": "Forbidden Tier",
                "monthly_price_paise": 1000,
                "annual_price_paise": 10000,
                "max_students": 10,
                "max_staff": 2,
                "max_meal_plans": 1,
                "features": [],
            },
        ),
        ("PATCH", f"/api/v1/admin/platform-plans/{first_plan_id}", {"name": "Hacked"}),
        ("GET", "/api/v1/admin/hotel-subscriptions", None),
        (
            "POST",
            f"/api/v1/admin/hotels/{hotel.id}/platform-subscription",
            {"platform_plan_id": first_plan_id, "billing_cycle": "MONTHLY"},
        ),
        ("PATCH", f"/api/v1/admin/hotel-subscriptions/{fake_sub_id}", {"status": "CANCELLED"}),
        (
            "POST",
            f"/api/v1/admin/hotels/{hotel.id}/audited-credit-adjustment",
            {"subscription_id": str(uuid4()), "amount": 1, "reason": "Unauthorized edit"},
        ),
        ("GET", "/api/v1/admin/monitoring", None),
        ("GET", "/api/v1/admin/audit-logs", None),
    ]

    # Unauthenticated must return 401
    unauth_res = await async_client.get("/api/v1/admin/monitoring")
    assert unauth_res.status_code == 401

    # Non-SUPER_ADMIN roles must ALL receive 403 Forbidden
    for role_label, tok in [
        ("STUDENT", student_token),
        ("HOTEL_OWNER", owner_token),
        ("HOTEL_MANAGER", manager_token),
        ("HOTEL_STAFF", staff_token),
    ]:
        headers = {"Authorization": f"Bearer {tok}"}
        for method, path, body in protected_requests:
            resp = await async_client.request(method, path, json=body, headers=headers)
            assert resp.status_code == 403, f"{role_label} expected 403 on {method} {path}, got {resp.status_code}"


@pytest.mark.asyncio
async def test_phase11_overview_hotel_lifecycle_billing_monitoring_and_audited_adjustment(
    async_client: AsyncClient, db_session: AsyncSession
):
    admin, admin_token = await _create_user_and_login(
        async_client,
        db_session,
        full_name="Global Super Admin",
        email="admin.p11@mealpass.com",
        phone_number="+919940002001",
        is_superuser=True,
    )
    owner, owner_token = await _create_user_and_login(
        async_client,
        db_session,
        full_name="Sapphire Owner",
        email="owner.p11@hotel.in",
        phone_number="+919940002002",
    )
    student, stu_token = await _create_user_and_login(
        async_client,
        db_session,
        full_name="Aarav Student",
        email="aarav.p11@campus.edu",
        phone_number="+919940002003",
    )

    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    stu_headers = {"Authorization": f"Bearer {stu_token}"}

    # Two hotels: hotel_primary (to approve -> suspend -> reactivate) & hotel_reject (to reject)
    hotel_primary = Hotel(
        name="Sapphire Dining Hall",
        slug=f"sapphire-p11-{uuid4().hex[:6]}",
        city="Pune",
        state="MH",
        status=HotelStatus.PENDING,
        owner_user_id=owner.id,
        settings={
            "auto_accept_subscribers": True,
            "payout_account_label": "Sapphire",
            "payout_upi_or_bank": "sapphire@upi",
            "notifications_enabled": True,
            "timezone": "UTC",
            "meal_service_windows": {
                "LUNCH": {"service_start": "12:00", "service_end": "15:00", "deadline_hours_before": 1},
            },
            "service_days": ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"],
        },
    )
    hotel_reject = Hotel(
        name="Rejected Canteen",
        slug=f"rejected-p11-{uuid4().hex[:6]}",
        status=HotelStatus.PENDING,
        owner_user_id=owner.id,
    )
    db_session.add_all([hotel_primary, hotel_reject])
    await db_session.commit()
    await db_session.refresh(hotel_primary)
    await db_session.refresh(hotel_reject)

    db_session.add(HotelMembership(user_id=owner.id, hotel_id=hotel_primary.id, role=HotelRole.HOTEL_OWNER))
    await db_session.commit()

    # 1. Approve primary hotel, reject secondary hotel
    app_res = await async_client.post(
        f"/api/v1/admin/hotels/{hotel_primary.id}/approve",
        headers=admin_headers,
    )
    assert app_res.status_code == 200, app_res.text

    rej_res = await async_client.post(
        f"/api/v1/admin/hotels/{hotel_reject.id}/reject",
        json={"reason": "Missing FSSAI certificate"},
        headers=admin_headers,
    )
    assert rej_res.status_code == 200, rej_res.text
    assert rej_res.json()["status"] == "REJECTED"

    # Suspend & verify hidden from public discovery, then reactivate & verify visible again
    susp_res = await async_client.post(
        f"/api/v1/admin/hotels/{hotel_primary.id}/suspend",
        json={"reason": "Routine kitchen inspection"},
        headers=admin_headers,
    )
    assert susp_res.status_code == 200
    assert susp_res.json()["status"] == "SUSPENDED"

    pub_while_susp = await async_client.get("/api/v1/discover/hotels")
    assert pub_while_susp.status_code == 200
    assert all(h["id"] != str(hotel_primary.id) for h in pub_while_susp.json()["items"])

    reac_res = await async_client.post(
        f"/api/v1/admin/hotels/{hotel_primary.id}/reactivate",
        json={"reason": "Inspection passed cleanly"},
        headers=admin_headers,
    )
    assert reac_res.status_code == 200, reac_res.text
    assert reac_res.json()["status"] == "APPROVED"

    pub_after_reac = await async_client.get("/api/v1/discover/hotels")
    assert pub_after_reac.status_code == 200
    assert any(h["id"] == str(hotel_primary.id) for h in pub_after_reac.json()["items"])

    # 2. Platform Billing — 5 default plans (FREE, BASIC, GROWTH, BUSINESS, ENTERPRISE)
    plans_res = await async_client.get("/api/v1/admin/platform-plans", headers=admin_headers)
    assert plans_res.status_code == 200
    plans = plans_res.json()
    codes = [p["code"] for p in plans]
    for required_code in ["FREE", "BASIC", "GROWTH", "BUSINESS", "ENTERPRISE"]:
        assert required_code in codes

    growth_plan = next(p for p in plans if p["code"] == "GROWTH")
    patch_plan_res = await async_client.patch(
        f"/api/v1/admin/platform-plans/{growth_plan['id']}",
        json={"monthly_price_paise": 279900, "max_students": 350},
        headers=admin_headers,
    )
    assert patch_plan_res.status_code == 200
    assert patch_plan_res.json()["monthly_price_paise"] == 279900
    assert patch_plan_res.json()["max_students"] == 350

    custom_plan_res = await async_client.post(
        "/api/v1/admin/platform-plans",
        json={
            "code": "UNIVERSITY_CUSTOM",
            "name": "University Custom",
            "description": "Tailored multi-building campus tier",
            "monthly_price_paise": 1999900,
            "annual_price_paise": 19999000,
            "max_students": 15000,
            "max_staff": 200,
            "max_meal_plans": 100,
            "features": ["Custom SLA"],
        },
        headers=admin_headers,
    )
    assert custom_plan_res.status_code == 201, custom_plan_res.text

    assign_sub_res = await async_client.post(
        f"/api/v1/admin/hotels/{hotel_primary.id}/platform-subscription",
        json={
            "platform_plan_id": growth_plan["id"],
            "billing_cycle": "MONTHLY",
            "record_payment": True,
            "payment_method": "INVOICE",
            "payment_reference": "INV-SAAS-2026-001",
            "notes": "Onboarded to Growth SaaS tier",
        },
        headers=admin_headers,
    )
    assert assign_sub_res.status_code == 201, assign_sub_res.text
    platform_sub = assign_sub_res.json()
    assert platform_sub["amount_paise"] == 279900
    assert platform_sub["plan_code"] == "GROWTH"

    # Confirm Hotel SaaS billing created NO student subscription records
    student_subs_count_before = (
        await db_session.execute(select(Subscription))
    ).scalars().all()
    assert len(student_subs_count_before) == 0

    update_sub_res = await async_client.patch(
        f"/api/v1/admin/hotel-subscriptions/{platform_sub['id']}",
        json={"extend_days": 15, "notes": "Complimentary +15d extension"},
        headers=admin_headers,
    )
    assert update_sub_res.status_code == 200
    assert update_sub_res.json()["notes"] == "Complimentary +15d extension"

    list_subs_res = await async_client.get("/api/v1/admin/hotel-subscriptions", headers=admin_headers)
    assert list_subs_res.status_code == 200
    assert len(list_subs_res.json()) == 1

    # 3. Student subscription purchase + failed student payment + bad login + audited credit adjustment
    meal_plan = MealPlan(
        hotel_id=hotel_primary.id,
        name="Monthly Mess Pass",
        description="20 meal credits",
        price_paise=150000,
        plan_type=PlanType.MONTHLY,
        billing_model="FIXED_CREDIT",
        included_meal_types=["LUNCH", "DINNER"],
        included_credits=20,
        eligible_days=["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"],
        duration_days=30,
        meals_per_day=2,
        cancellation_deadline_hours=2,
        meal_selection_policy=MealSelectionPolicy.DAILY_SELECTION,
        is_published=True,
        is_active=True,
    )
    db_session.add(meal_plan)
    await db_session.commit()
    await db_session.refresh(meal_plan)

    provider = get_payment_provider()
    order_res = await async_client.post(
        "/api/v1/subscriptions/orders",
        json={
            "hotel_id": str(hotel_primary.id),
            "meal_plan_id": str(meal_plan.id),
            "start_date": date.today().isoformat(),
            "confirm_terms": True,
        },
        headers=stu_headers,
    )
    assert order_res.status_code == 201, order_res.text
    stu_sub_id = order_res.json()["subscription"]["id"]
    prov_order_id = order_res.json()["payment_order"]["provider_order_id"]
    pay_id = f"pay_p11_{uuid4().hex[:6]}"
    sig = provider.sign_checkout_payload(prov_order_id, pay_id)
    ver_res = await async_client.post(
        f"/api/v1/subscriptions/{stu_sub_id}/verify-payment",
        json={
            "razorpay_order_id": prov_order_id,
            "razorpay_payment_id": pay_id,
            "razorpay_signature": sig,
        },
        headers=stu_headers,
    )
    assert ver_res.status_code == 200, ver_res.text

    # Record a failed payment & failed login event so monitoring surfaces both
    db_session.add(
        PaymentRecord(
            hotel_id=hotel_primary.id,
            subscription_id=UUID(stu_sub_id),
            student_user_id=student.id,
            provider="RAZORPAY",
            amount_paise=150000,
            currency="INR",
            status=PaymentStatus.FAILED.value,
            payment_method="ONLINE",
            reference="pay_fail_p11_001",
            failure_reason="UPI bank timeout",
        )
    )
    await db_session.commit()

    bad_login = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "aarav.p11@campus.edu", "password": "WrongPassword999"},
    )
    assert bad_login.status_code == 401

    # Missing short reason must fail validation (422)
    bad_adj = await async_client.post(
        f"/api/v1/admin/hotels/{hotel_primary.id}/audited-credit-adjustment",
        json={"subscription_id": stu_sub_id, "amount": 2, "reason": "ok"},
        headers=admin_headers,
    )
    assert bad_adj.status_code == 422

    # Valid audited credit adjustment appends immutable transaction without mutating INITIAL_CREDIT
    adj_res = await async_client.post(
        f"/api/v1/admin/hotels/{hotel_primary.id}/audited-credit-adjustment",
        json={
            "subscription_id": stu_sub_id,
            "amount": 2,
            "reason": "Compensation for dining hall water outage",
        },
        headers=admin_headers,
    )
    assert adj_res.status_code == 200, adj_res.text
    assert adj_res.json()["new_balance"] == 22

    txns = (
        await db_session.execute(
            select(CreditTransaction)
            .join(CreditAccount, CreditAccount.id == CreditTransaction.account_id)
            .where(CreditAccount.subscription_id == UUID(stu_sub_id))
            .order_by(CreditTransaction.created_at.asc())
        )
    ).scalars().all()
    assert len(txns) == 2
    assert txns[0].transaction_type == CreditTransactionType.INITIAL_CREDIT.value
    assert txns[0].amount == 20
    assert txns[1].transaction_type == CreditTransactionType.ADMIN_ADJUSTMENT.value
    assert txns[1].amount == 2
    assert "SUPER_ADMIN AUDITED ADJUSTMENT" in txns[1].description

    # 4. Hotel profile inspection
    prof_res = await async_client.get(
        f"/api/v1/admin/hotels/{hotel_primary.id}/profile",
        headers=admin_headers,
    )
    assert prof_res.status_code == 200, prof_res.text
    profile = prof_res.json()
    assert profile["staff_count"] >= 1
    assert profile["published_meal_plans_count"] == 1
    assert profile["active_student_subscriptions_count"] == 1
    assert profile["has_active_permanent_qr"] is True
    assert profile["platform_subscription"]["plan_code"] == "GROWTH"

    # 5. Suspend student user & verify active login blocked, then reactivate
    susp_user_res = await async_client.post(
        f"/api/v1/admin/users/{student.id}/status",
        json={"is_active": False, "reason": "Temporary ID verification hold"},
        headers=admin_headers,
    )
    assert susp_user_res.status_code == 200
    assert susp_user_res.json()["is_active"] is False

    blocked_login = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "aarav.p11@campus.edu", "password": "StrongPass123"},
    )
    assert blocked_login.status_code == 401

    # 6. Verify Overview separates Platform Revenue (279900 paise) vs Student Food GMV (150000 paise)
    ov_res = await async_client.get("/api/v1/admin/overview", headers=admin_headers)
    assert ov_res.status_code == 200, ov_res.text
    ov = ov_res.json()
    assert ov["total_hotels"] == 2
    assert ov["approved_hotels"] == 1
    assert ov["rejected_hotels"] == 1
    assert ov["pending_hotels"] == 0
    assert ov["active_subscriptions"] == 1
    assert ov["active_hotel_platform_subscriptions"] == 1
    assert ov["platform_revenue_paise"] == 279900
    assert ov["student_food_gmv_paise"] == 150000
    assert len(ov["monthly_growth"]) == 6

    # 7. Verify Monitoring snapshot captures all 6 sections
    mon_res = await async_client.get("/api/v1/admin/monitoring", headers=admin_headers)
    assert mon_res.status_code == 200, mon_res.text
    mon = mon_res.json()
    assert len(mon["platform_activity"]) >= 3
    assert any(a["action"] == "admin.hotel_reactivated" for a in mon["hotel_onboarding_activity"])
    assert any(se["category"] == "auth.login_failed" for se in mon["security_events"])
    assert any(se["category"] == "admin.user_suspended" for se in mon["security_events"])
    assert len(mon["failed_payment_events"]) == 1
    assert mon["failed_payment_events"][0]["source"] == "STUDENT_PAYMENT"
    assert any(sa["account_type"] == "USER" and sa["id"] == str(student.id) for sa in mon["suspended_accounts"])
    assert mon["system_health"]["database_connected"] is True

    # Reactivate user cleanly
    reac_user_res = await async_client.post(
        f"/api/v1/admin/users/{student.id}/status",
        json={"is_active": True, "reason": "Verification completed"},
        headers=admin_headers,
    )
    assert reac_user_res.status_code == 200
    assert reac_user_res.json()["is_active"] is True
