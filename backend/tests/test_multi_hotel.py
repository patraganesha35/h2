from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.core.tenancy import get_active_tenant_id, set_rls_bypass, set_tenant_context
from app.models.hotel import (
    Hotel,
    HotelMembership,
    HotelRole,
    HotelStatus,
    default_operating_hours,
)
from app.models.tenant import (
    AttendanceRecord,
    DailyMenu,
    MealPlan,
    PaymentRecord,
    Subscription,
)
from app.models.user import User


async def _create_and_login(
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
    assert res.status_code == 200
    return user, res.json()["access_token"]


def _sample_onboard_payload(name: str = "Annapurna Mess", city: str = "Pune") -> dict:
    return {
        "name": name,
        "owner_name": "Rajesh Gupta",
        "owner_email": "rajesh@annapurna.in",
        "owner_phone": "+919800000001",
        "phone_number": "+919800000002",
        "email": "contact@annapurna.in",
        "address_line": "14 Campus Road, Sector 3",
        "city": city,
        "state": "Maharashtra",
        "pin_code": "411001",
        "description": "Fresh campus dining with hygienic lunch and dinner plans.",
        "logo_url": "https://cdn.mealpass.local/annapurna/logo.png",
        "images": [
            "https://cdn.mealpass.local/annapurna/hall-1.jpg",
            "https://cdn.mealpass.local/annapurna/hall-2.jpg",
        ],
        "operating_hours": default_operating_hours(),
    }


@pytest.mark.asyncio
async def test_hotel_onboarding_lifecycle_and_approval_gating(
    async_client: AsyncClient, db_session: AsyncSession
):
    owner, owner_token = await _create_and_login(
        async_client,
        db_session,
        email="owner.onboard@mealpass.edu",
        phone="+919600000001",
        full_name="Rajesh Gupta",
    )
    _, admin_token = await _create_and_login(
        async_client,
        db_session,
        email="admin.onboard@mealpass.edu",
        phone="+919600000002",
        full_name="Platform Admin",
        is_superuser=True,
    )

    onboard_res = await async_client.post(
        "/api/v1/hotels/onboard",
        json=_sample_onboard_payload("Annapurna Campus Mess", "Pune"),
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert onboard_res.status_code == 201
    hotel = onboard_res.json()
    hotel_id = hotel["id"]
    assert hotel["status"] == "PENDING"
    assert hotel["is_publicly_bookable"] is False
    assert hotel["owner_user_id"] == str(owner.id)
    assert hotel["pin_code"] == "411001"

    # Pending hotel MUST NOT be visible in student discovery
    browse_pending = await async_client.get("/api/v1/discover/hotels")
    assert browse_pending.status_code == 200
    assert all(item["id"] != hotel_id for item in browse_pending.json()["items"])
    assert (await async_client.get(f"/api/v1/discover/hotels/{hotel_id}")).status_code == 404

    # Non-admin cannot approve
    non_admin_approve = await async_client.post(
        f"/api/v1/admin/hotels/{hotel_id}/approve",
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert non_admin_approve.status_code == 403

    # Admin approves hotel -> becomes publicly discoverable
    approve_res = await async_client.post(
        f"/api/v1/admin/hotels/{hotel_id}/approve",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert approve_res.status_code == 200
    assert approve_res.json()["status"] == "APPROVED"
    assert approve_res.json()["is_publicly_bookable"] is True

    browse_approved = await async_client.get("/api/v1/discover/hotels")
    assert any(item["id"] == hotel_id for item in browse_approved.json()["items"])
    assert (await async_client.get(f"/api/v1/discover/hotels/{hotel_id}")).status_code == 200

    # Suspending removes it from public discovery immediately
    suspend_res = await async_client.post(
        f"/api/v1/admin/hotels/{hotel_id}/suspend",
        json={"reason": "Health inspection audit"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert suspend_res.status_code == 200
    assert suspend_res.json()["status"] == "SUSPENDED"
    assert (await async_client.get(f"/api/v1/discover/hotels/{hotel_id}")).status_code == 404

    # Second hotel rejected
    second_res = await async_client.post(
        "/api/v1/hotels/onboard",
        json=_sample_onboard_payload("Rejected Mess", "Mumbai"),
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    second_id = second_res.json()["id"]
    reject_res = await async_client.post(
        f"/api/v1/admin/hotels/{second_id}/reject",
        json={"reason": "Invalid FSSAI license"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert reject_res.status_code == 200
    assert reject_res.json()["status"] == "REJECTED"
    assert (await async_client.get(f"/api/v1/discover/hotels/{second_id}")).status_code == 404


@pytest.mark.asyncio
async def test_student_discovery_search_city_filter_pagination_and_plans(
    async_client: AsyncClient, db_session: AsyncSession
):
    h1 = Hotel(
        name="Annapurna Grand Mess",
        slug="annapurna-grand",
        city="Pune",
        state="Maharashtra",
        pin_code="411004",
        address_line="FC Road",
        status=HotelStatus.APPROVED,
        operating_hours=default_operating_hours(),
    )
    h2 = Hotel(
        name="Saffron Campus Kitchen",
        slug="saffron-campus",
        city="Pune",
        state="Maharashtra",
        pin_code="411005",
        address_line="JM Road",
        status=HotelStatus.APPROVED,
        operating_hours=default_operating_hours(),
    )
    h3 = Hotel(
        name="Bombay Tiffin House",
        slug="bombay-tiffin",
        city="Mumbai",
        state="Maharashtra",
        pin_code="400001",
        address_line="Fort",
        status=HotelStatus.APPROVED,
        operating_hours=default_operating_hours(),
    )
    h_pending = Hotel(
        name="Unapproved Pune Mess",
        slug="unapproved-pune",
        city="Pune",
        status=HotelStatus.PENDING,
        operating_hours=default_operating_hours(),
    )
    db_session.add_all([h1, h2, h3, h_pending])
    await db_session.commit()
    await db_session.refresh(h1)

    db_session.add_all(
        [
            MealPlan(
                hotel_id=h1.id,
                name="30-Day Lunch + Dinner",
                description="Full campus meal pass",
                price_paise=350000,
                duration_days=30,
                meals_per_day=2,
                is_published=True,
                is_active=True,
            ),
            MealPlan(
                hotel_id=h1.id,
                name="Draft Hidden Plan",
                price_paise=100000,
                is_published=False,
                is_active=True,
            ),
        ]
    )
    await db_session.commit()

    # Pagination
    p1 = (await async_client.get("/api/v1/discover/hotels?page=1&page_size=2")).json()
    assert p1["total"] == 3
    assert p1["pages"] == 2
    assert len(p1["items"]) == 2

    p2 = (await async_client.get("/api/v1/discover/hotels?page=2&page_size=2")).json()
    assert len(p2["items"]) == 1

    # Filter by city (excludes unapproved Pune hotel)
    pune_res = (await async_client.get("/api/v1/discover/hotels?city=pune")).json()
    assert pune_res["total"] == 2
    assert {item["slug"] for item in pune_res["items"]} == {"annapurna-grand", "saffron-campus"}

    # Search by name
    search_res = (await async_client.get("/api/v1/discover/hotels?q=saffron")).json()
    assert search_res["total"] == 1
    assert search_res["items"][0]["slug"] == "saffron-campus"

    # Distinct cities
    cities = (await async_client.get("/api/v1/discover/hotels/cities")).json()
    assert cities == ["Mumbai", "Pune"]

    # Profile detail exposes operating hours and published meal plans only
    detail = (await async_client.get(f"/api/v1/discover/hotels/{h1.id}")).json()
    assert detail["name"] == "Annapurna Grand Mess"
    assert "monday" in detail["operating_hours"]
    assert len(detail["meal_plans"]) == 1
    assert detail["meal_plans"][0]["name"] == "30-Day Lunch + Dinner"


@pytest.mark.asyncio
async def test_owner_dashboard_staff_management_and_permissions(
    async_client: AsyncClient, db_session: AsyncSession
):
    owner, owner_token = await _create_and_login(
        async_client,
        db_session,
        email="owner.staff@mealpass.edu",
        phone="+919610000001",
        full_name="Owner One",
    )
    staff_user, staff_token = await _create_and_login(
        async_client,
        db_session,
        email="staff.existing@mealpass.edu",
        phone="+919610000002",
        full_name="Existing Staff",
    )

    hotel_res = await async_client.post(
        "/api/v1/hotels/onboard",
        json=_sample_onboard_payload("Owner Control Mess", "Pune"),
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    hotel_id = hotel_res.json()["id"]
    owner_headers = {"Authorization": f"Bearer {owner_token}"}
    staff_headers = {"Authorization": f"Bearer {staff_token}"}

    # Edit profile & operating hours
    prof_res = await async_client.patch(
        f"/api/v1/hotels/{hotel_id}/profile",
        json={"city": "Bengaluru", "description": "Updated clean dining hall description."},
        headers=owner_headers,
    )
    assert prof_res.status_code == 200
    assert prof_res.json()["city"] == "Bengaluru"

    hours = default_operating_hours()
    hours["sunday"]["is_closed"] = True
    hours_res = await async_client.put(
        f"/api/v1/hotels/{hotel_id}/operating-hours",
        json={"operating_hours": hours},
        headers=owner_headers,
    )
    assert hours_res.status_code == 200
    assert hours_res.json()["operating_hours"]["sunday"]["is_closed"] is True

    # Update owner-only settings
    settings_res = await async_client.put(
        f"/api/v1/hotels/{hotel_id}/settings",
        json={
            "auto_accept_subscribers": False,
            "timezone": "Asia/Kolkata",
            "payout_account_label": "HDFC Campus",
            "payout_upi_or_bank": "hdfc@upi",
            "notifications_enabled": True,
        },
        headers=owner_headers,
    )
    assert settings_res.status_code == 200
    assert settings_res.json()["payout_account_label"] == "HDFC Campus"

    # Invite existing user as HOTEL_STAFF
    inv_existing = await async_client.post(
        f"/api/v1/hotels/{hotel_id}/staff/invite",
        json={"email": "staff.existing@mealpass.edu", "role": "HOTEL_STAFF"},
        headers=owner_headers,
    )
    assert inv_existing.status_code == 201
    assert inv_existing.json()["status"] == "ACCEPTED"

    # Staff can view overview, but CANNOT access owner-only settings or payments or reports
    assert (await async_client.get(f"/api/v1/hotels/{hotel_id}/overview", headers=staff_headers)).status_code == 200
    assert (await async_client.get(f"/api/v1/hotels/{hotel_id}/settings", headers=staff_headers)).status_code == 403
    assert (await async_client.put(
        f"/api/v1/hotels/{hotel_id}/settings",
        json={
            "auto_accept_subscribers": True,
            "payout_account_label": "Hack",
            "payout_upi_or_bank": "hack@upi",
            "notifications_enabled": True,
        },
        headers=staff_headers,
    )).status_code == 403
    assert (await async_client.get(f"/api/v1/hotels/{hotel_id}/payments", headers=staff_headers)).status_code == 403
    assert (await async_client.get(f"/api/v1/hotels/{hotel_id}/reports", headers=staff_headers)).status_code == 403

    # Owner promotes staff to HOTEL_MANAGER; manager still cannot access owner-only settings/payments
    staff_rows = (await async_client.get(f"/api/v1/hotels/{hotel_id}/staff", headers=owner_headers)).json()
    staff_membership_id = next(s["id"] for s in staff_rows if s["user_id"] == str(staff_user.id))
    promote_res = await async_client.patch(
        f"/api/v1/hotels/{hotel_id}/staff/{staff_membership_id}",
        json={"role": "HOTEL_MANAGER"},
        headers=owner_headers,
    )
    assert promote_res.status_code == 200
    assert promote_res.json()["role"] == "HOTEL_MANAGER"
    assert (await async_client.get(f"/api/v1/hotels/{hotel_id}/settings", headers=staff_headers)).status_code == 403
    assert (await async_client.get(f"/api/v1/hotels/{hotel_id}/payments", headers=staff_headers)).status_code == 403

    # Owner deactivates staff -> access revoked immediately
    deact_res = await async_client.delete(
        f"/api/v1/hotels/{hotel_id}/staff/{staff_membership_id}",
        headers=owner_headers,
    )
    assert deact_res.status_code == 200
    assert deact_res.json()["is_active"] is False
    assert (await async_client.get(f"/api/v1/hotels/{hotel_id}/overview", headers=staff_headers)).status_code == 403

    # Invite a future user -> PENDING invitation fulfilled on registration
    inv_future = await async_client.post(
        f"/api/v1/hotels/{hotel_id}/staff/invite",
        json={"email": "future.staff@mealpass.edu", "role": "HOTEL_STAFF"},
        headers=owner_headers,
    )
    assert inv_future.status_code == 201
    assert inv_future.json()["status"] == "PENDING"

    from app.services import notification_service

    otp_box: dict[str, str] = {}
    orig_otp_send = notification_service.send_registration_otp_email

    async def _cap_otp(*, to_email: str, full_name: str, otp_code: str, expire_minutes: int):
        otp_box["code"] = otp_code

    notification_service.send_registration_otp_email = _cap_otp  # type: ignore[assignment]
    try:
        reg_init = await async_client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Future Staff",
                "email": "future.staff@mealpass.edu",
                "phone_number": "+919610000099",
                "password": "StrongPass123",
                "password_confirmation": "StrongPass123",
                "accept_terms": True,
            },
        )
        assert reg_init.status_code == 202
        reg_future = await async_client.post(
            "/api/v1/auth/register/verify-otp",
            json={"email": "future.staff@mealpass.edu", "otp": otp_box["code"]},
        )
    finally:
        notification_service.send_registration_otp_email = orig_otp_send  # type: ignore[assignment]
    assert reg_future.status_code == 201
    memberships = reg_future.json()["memberships"]
    assert len(memberships) == 1
    assert memberships[0]["hotel_id"] == hotel_id
    assert memberships[0]["role"] == "HOTEL_STAFF"

    # Owner reviews staff activity audit logs
    activity = (await async_client.get(f"/api/v1/hotels/{hotel_id}/staff/activity", headers=owner_headers)).json()
    assert activity["total"] >= 5
    actions = {item["action"] for item in activity["items"]}
    assert "staff.invited_and_assigned" in actions
    assert "staff.membership_updated" in actions
    assert "hotel.settings_updated" in actions


@pytest.mark.asyncio
async def test_strict_tenant_isolation_hotel_a_cannot_access_hotel_b_resources(
    async_client: AsyncClient, db_session: AsyncSession
):
    owner_a, token_a = await _create_and_login(
        async_client,
        db_session,
        email="owner.a@mealpass.edu",
        phone="+919620000001",
        full_name="Owner A",
    )
    owner_b, token_b = await _create_and_login(
        async_client,
        db_session,
        email="owner.b@mealpass.edu",
        phone="+919620000002",
        full_name="Owner B",
    )
    student_a, _ = await _create_and_login(
        async_client,
        db_session,
        email="student.a@mealpass.edu",
        phone="+919620000003",
        full_name="Student A",
    )
    student_b, _ = await _create_and_login(
        async_client,
        db_session,
        email="student.b@mealpass.edu",
        phone="+919620000004",
        full_name="Student B",
    )

    hotel_a = Hotel(name="Hotel Alpha", slug="hotel-alpha", status=HotelStatus.APPROVED)
    hotel_b = Hotel(name="Hotel Beta", slug="hotel-beta", status=HotelStatus.APPROVED)
    db_session.add_all([hotel_a, hotel_b])
    await db_session.commit()
    await db_session.refresh(hotel_a)
    await db_session.refresh(hotel_b)

    db_session.add_all(
        [
            HotelMembership(user_id=owner_a.id, hotel_id=hotel_a.id, role=HotelRole.HOTEL_OWNER),
            HotelMembership(user_id=owner_b.id, hotel_id=hotel_b.id, role=HotelRole.HOTEL_OWNER),
            HotelMembership(user_id=student_a.id, hotel_id=hotel_a.id, role=HotelRole.STUDENT),
            HotelMembership(user_id=student_b.id, hotel_id=hotel_b.id, role=HotelRole.STUDENT),
        ]
    )

    plan_a = MealPlan(hotel_id=hotel_a.id, name="Plan A", price_paise=200000)
    plan_b = MealPlan(hotel_id=hotel_b.id, name="Plan B", price_paise=400000)
    db_session.add_all([plan_a, plan_b])
    await db_session.flush()

    now = datetime.now(timezone.utc)
    sub_a = Subscription(
        hotel_id=hotel_a.id,
        student_user_id=student_a.id,
        meal_plan_id=plan_a.id,
        status="ACTIVE",
        meals_remaining=40,
        starts_at=now,
        ends_at=now + timedelta(days=30),
    )
    sub_b = Subscription(
        hotel_id=hotel_b.id,
        student_user_id=student_b.id,
        meal_plan_id=plan_b.id,
        status="ACTIVE",
        meals_remaining=55,
        starts_at=now,
        ends_at=now + timedelta(days=30),
    )
    db_session.add_all([sub_a, sub_b])
    await db_session.flush()

    menu_a = DailyMenu(
        hotel_id=hotel_a.id,
        menu_date=date.today(),
        meal_type="LUNCH",
        items_summary="Menu Alpha Dal Rice",
    )
    menu_b = DailyMenu(
        hotel_id=hotel_b.id,
        menu_date=date.today(),
        meal_type="DINNER",
        items_summary="Menu Beta Paneer",
    )
    db_session.add_all([menu_a, menu_b])

    att_a = AttendanceRecord(
        hotel_id=hotel_a.id,
        subscription_id=sub_a.id,
        student_user_id=student_a.id,
        meal_type="LUNCH",
    )
    att_b = AttendanceRecord(
        hotel_id=hotel_b.id,
        subscription_id=sub_b.id,
        student_user_id=student_b.id,
        meal_type="DINNER",
    )
    db_session.add_all([att_a, att_b])

    pay_a = PaymentRecord(
        hotel_id=hotel_a.id,
        subscription_id=sub_a.id,
        student_user_id=student_a.id,
        amount_paise=200000,
        reference="PAY-A-001",
    )
    pay_b = PaymentRecord(
        hotel_id=hotel_b.id,
        subscription_id=sub_b.id,
        student_user_id=student_b.id,
        amount_paise=400000,
        reference="PAY-B-999",
    )
    db_session.add_all([pay_a, pay_b])
    await db_session.commit()

    headers_a = {"Authorization": f"Bearer {token_a}"}

    # 1. Cross-hotel direct requests by Hotel A Owner to Hotel B MUST fail with 403 Forbidden
    for path in [
        f"/api/v1/hotels/{hotel_b.id}/students",
        f"/api/v1/hotels/{hotel_b.id}/subscriptions",
        f"/api/v1/hotels/{hotel_b.id}/attendance",
        f"/api/v1/hotels/{hotel_b.id}/menus",
        f"/api/v1/hotels/{hotel_b.id}/payments",
        f"/api/v1/hotels/{hotel_b.id}/reports",
    ]:
        res = await async_client.get(path, headers=headers_a)
        assert res.status_code == 403, f"Expected 403 on {path}, got {res.status_code}"

    # 2. IDOR attempts using Hotel A's path with Hotel B's resource UUIDs MUST fail with 404
    assert (
        await async_client.get(
            f"/api/v1/hotels/{hotel_a.id}/subscriptions/{sub_b.id}", headers=headers_a
        )
    ).status_code == 404
    assert (
        await async_client.get(
            f"/api/v1/hotels/{hotel_a.id}/menus/{menu_b.id}", headers=headers_a
        )
    ).status_code == 404
    assert (
        await async_client.get(
            f"/api/v1/hotels/{hotel_a.id}/payments/{pay_b.id}", headers=headers_a
        )
    ).status_code == 404

    # 3. Hotel A's own queries MUST ONLY return Hotel A's records (never Hotel B's)
    students_a = (
        await async_client.get(f"/api/v1/hotels/{hotel_a.id}/students", headers=headers_a)
    ).json()
    assert students_a["total"] == 1
    assert students_a["items"][0]["user_email"] == "student.a@mealpass.edu"

    subs_a = (
        await async_client.get(f"/api/v1/hotels/{hotel_a.id}/subscriptions", headers=headers_a)
    ).json()
    assert subs_a["total"] == 1
    assert subs_a["items"][0]["id"] == str(sub_a.id)

    att_res_a = (
        await async_client.get(f"/api/v1/hotels/{hotel_a.id}/attendance", headers=headers_a)
    ).json()
    assert att_res_a["total"] == 1
    assert att_res_a["items"][0]["student_user_id"] == str(student_a.id)

    menus_res_a = (
        await async_client.get(f"/api/v1/hotels/{hotel_a.id}/menus", headers=headers_a)
    ).json()
    assert menus_res_a["total"] == 1
    assert menus_res_a["items"][0]["items_summary"] == "Menu Alpha Dal Rice"

    pays_res_a = (
        await async_client.get(f"/api/v1/hotels/{hotel_a.id}/payments", headers=headers_a)
    ).json()
    assert pays_res_a["total"] == 1
    assert pays_res_a["items"][0]["reference"] == "PAY-A-001"

    report_a = (
        await async_client.get(f"/api/v1/hotels/{hotel_a.id}/reports", headers=headers_a)
    ).json()
    assert report_a["hotel_id"] == str(hotel_a.id)
    assert report_a["total_students"] == 1
    assert report_a["active_subscriptions"] == 1
    assert report_a["total_attendance_scans"] == 1
    assert report_a["total_menus"] == 1
    assert report_a["total_revenue_paise"] == 200000

    # 4. Verify tenancy helper context management
    tenant_uuid = uuid4()
    await set_tenant_context(db_session, tenant_uuid)
    assert get_active_tenant_id(db_session) == tenant_uuid
    assert db_session.info.get("bypass_rls") is False
    await set_rls_bypass(db_session, True)
    assert db_session.info.get("bypass_rls") is True
