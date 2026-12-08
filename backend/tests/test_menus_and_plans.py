from datetime import date, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.models.hotel import Hotel, HotelMembership, HotelRole, HotelStatus
from app.models.tenant import DailyMenu
from app.models.user import User


async def _setup_user_and_login(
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


@pytest.mark.asyncio
async def test_food_items_meal_types_and_image_upload(
    async_client: AsyncClient, db_session: AsyncSession
):
    owner, owner_token = await _setup_user_and_login(
        async_client,
        db_session,
        email="chef.owner@mealpass.edu",
        phone="+919500000001",
        full_name="Chef Owner",
    )
    hotel = Hotel(name="Spice Garden Mess", slug="spice-garden", status=HotelStatus.APPROVED)
    db_session.add(hotel)
    await db_session.commit()
    await db_session.refresh(hotel)

    db_session.add(
        HotelMembership(user_id=owner.id, hotel_id=hotel.id, role=HotelRole.HOTEL_OWNER)
    )
    await db_session.commit()

    headers = {"Authorization": f"Bearer {owner_token}"}

    # Default meal types auto-seeded
    mt_res = await async_client.get(f"/api/v1/hotels/{hotel.id}/meal-types", headers=headers)
    assert mt_res.status_code == 200
    codes = {mt["code"] for mt in mt_res.json()}
    assert {"BREAKFAST", "LUNCH", "EVENING_SNACKS", "DINNER"}.issubset(codes)

    # Custom meal type creation + duplicate check
    custom_mt = await async_client.post(
        f"/api/v1/hotels/{hotel.id}/meal-types",
        json={
            "code": "LATE_NIGHT",
            "name": "Late Night Tiffin",
            "default_start_time": "22:30",
            "default_end_time": "23:45",
        },
        headers=headers,
    )
    assert custom_mt.status_code == 201
    assert custom_mt.json()["code"] == "LATE_NIGHT"

    dup_mt = await async_client.post(
        f"/api/v1/hotels/{hotel.id}/meal-types",
        json={"code": "LATE_NIGHT", "name": "Duplicate"},
        headers=headers,
    )
    assert dup_mt.status_code == 409

    # Upload valid PNG image & reject invalid MIME
    png_bytes = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
    up_ok = await async_client.post(
        f"/api/v1/hotels/{hotel.id}/uploads/image",
        files={"file": ("paneer.png", png_bytes, "image/png")},
        headers=headers,
    )
    assert up_ok.status_code == 201
    uploaded_url = up_ok.json()["image_url"]
    assert uploaded_url.startswith(f"/uploads/hotels/{hotel.id}/")

    up_bad = await async_client.post(
        f"/api/v1/hotels/{hotel.id}/uploads/image",
        files={"file": ("notes.txt", b"hello", "text/plain")},
        headers=headers,
    )
    assert up_bad.status_code == 400

    # Create, edit, archive, and restore food item
    create_food = await async_client.post(
        f"/api/v1/hotels/{hotel.id}/food-items",
        json={
            "name": "Paneer Thali",
            "description": "Paneer curry, dal, 3 rotis, rice",
            "image_url": uploaded_url,
            "price_paise": 12000,
            "is_vegetarian": True,
            "is_available": True,
            "availability_notes": "Mon-Sat",
            "available_meal_types": ["LUNCH", "DINNER"],
        },
        headers=headers,
    )
    assert create_food.status_code == 201
    food_id = create_food.json()["id"]

    edit_food = await async_client.patch(
        f"/api/v1/hotels/{hotel.id}/food-items/{food_id}",
        json={"price_paise": 13500, "is_vegetarian": True},
        headers=headers,
    )
    assert edit_food.status_code == 200
    assert edit_food.json()["price_paise"] == 13500

    arch_food = await async_client.post(
        f"/api/v1/hotels/{hotel.id}/food-items/{food_id}/archive",
        headers=headers,
    )
    assert arch_food.status_code == 200
    assert arch_food.json()["is_archived"] is True

    # Excluded from default active listing unless include_archived=true
    active_list = (
        await async_client.get(f"/api/v1/hotels/{hotel.id}/food-items", headers=headers)
    ).json()
    assert active_list["total"] == 0

    all_list = (
        await async_client.get(
            f"/api/v1/hotels/{hotel.id}/food-items?include_archived=true",
            headers=headers,
        )
    ).json()
    assert all_list["total"] == 1


@pytest.mark.asyncio
async def test_menus_date_boundaries_weekly_and_historical_accuracy(
    async_client: AsyncClient, db_session: AsyncSession
):
    owner, owner_token = await _setup_user_and_login(
        async_client,
        db_session,
        email="menu.owner@mealpass.edu",
        phone="+919510000001",
        full_name="Menu Owner",
    )
    hotel = Hotel(name="Campus Feast", slug="campus-feast", status=HotelStatus.APPROVED)
    db_session.add(hotel)
    await db_session.commit()
    await db_session.refresh(hotel)

    db_session.add(
        HotelMembership(user_id=owner.id, hotel_id=hotel.id, role=HotelRole.HOTEL_OWNER)
    )
    await db_session.commit()
    headers = {"Authorization": f"Bearer {owner_token}"}

    # Create two food items
    f1 = (
        await async_client.post(
            f"/api/v1/hotels/{hotel.id}/food-items",
            json={"name": "Masala Dosa", "price_paise": 7000, "is_vegetarian": True},
            headers=headers,
        )
    ).json()
    f2 = (
        await async_client.post(
            f"/api/v1/hotels/{hotel.id}/food-items",
            json={"name": "Chicken Biryani", "price_paise": 16000, "is_vegetarian": False},
            headers=headers,
        )
    ).json()

    today = date.today()
    yesterday = today - timedelta(days=1)
    tomorrow = today + timedelta(days=1)

    # Past date creation MUST be rejected
    past_res = await async_client.put(
        f"/api/v1/hotels/{hotel.id}/menus/daily",
        json={
            "menu_date": str(yesterday),
            "meal_type": "BREAKFAST",
            "is_published": True,
            "items": [{"food_item_id": f1["id"], "is_available": True}],
        },
        headers=headers,
    )
    assert past_res.status_code == 400

    # Publish today's lunch menu with multiple items + customization
    today_res = await async_client.put(
        f"/api/v1/hotels/{hotel.id}/menus/daily",
        json={
            "menu_date": str(today),
            "meal_type": "LUNCH",
            "title": "Midday Special",
            "is_published": True,
            "items": [
                {
                    "food_item_id": f1["id"],
                    "is_available": True,
                    "max_portions": 50,
                    "customization_options": [
                        {
                            "name": "Chutney",
                            "choices": ["Coconut", "Tomato"],
                            "required": False,
                            "max_select": 1,
                        }
                    ],
                },
                {"food_item_id": f2["id"], "is_available": True, "max_portions": 30},
            ],
        },
        headers=headers,
    )
    assert today_res.status_code == 200
    assert len(today_res.json()["items"]) == 2

    # Edit underlying food item price & name AND archive it -> published menu snapshot retains historical values!
    await async_client.patch(
        f"/api/v1/hotels/{hotel.id}/food-items/{f1['id']}",
        json={"name": "Ghee Roast Dosa", "price_paise": 11000},
        headers=headers,
    )
    await async_client.post(
        f"/api/v1/hotels/{hotel.id}/food-items/{f1['id']}/archive",
        headers=headers,
    )

    calendar_today = (
        await async_client.get(
            f"/api/v1/hotels/{hotel.id}/menus/calendar?start_date={today}&end_date={today}",
            headers=headers,
        )
    ).json()
    assert len(calendar_today) == 1
    snapshot_names = {mi["item_name"]: mi["price_paise"] for mi in calendar_today[0]["items"]}
    assert snapshot_names["Masala Dosa"] == 7000

    # Seed a past published menu directly and confirm is_locked=True & edits fail
    past_menu = DailyMenu(
        hotel_id=hotel.id,
        menu_date=yesterday,
        meal_type="DINNER",
        items_summary="Historical Dal Khichdi",
        is_published=True,
    )
    db_session.add(past_menu)
    await db_session.commit()

    past_cal = (
        await async_client.get(
            f"/api/v1/hotels/{hotel.id}/menus/calendar?start_date={yesterday}&end_date={yesterday}",
            headers=headers,
        )
    ).json()
    assert past_cal[0]["is_locked"] is True

    # Create weekly menus starting tomorrow
    weekly_res = await async_client.post(
        f"/api/v1/hotels/{hotel.id}/menus/weekly",
        json={
            "start_date": str(tomorrow),
            "slots": [
                {
                    "day_offset": 0,
                    "meal_type": "DINNER",
                    "items": [{"food_item_id": f2["id"], "is_available": True}],
                },
                {
                    "day_offset": 1,
                    "meal_type": "DINNER",
                    "items": [{"food_item_id": f2["id"], "is_available": True}],
                },
            ],
        },
        headers=headers,
    )
    assert weekly_res.status_code == 201
    assert len(weekly_res.json()) == 2

    # Edit future menu succeeds
    edit_future = await async_client.put(
        f"/api/v1/hotels/{hotel.id}/menus/daily",
        json={
            "menu_date": str(tomorrow),
            "meal_type": "DINNER",
            "title": "Updated Future Dinner",
            "items": [{"food_item_id": f2["id"], "is_available": False}],
        },
        headers=headers,
    )
    assert edit_future.status_code == 200
    assert edit_future.json()["title"] == "Updated Future Dinner"


@pytest.mark.asyncio
async def test_meal_plans_validation_and_meal_selection_availability(
    async_client: AsyncClient, db_session: AsyncSession
):
    owner, owner_token = await _setup_user_and_login(
        async_client,
        db_session,
        email="plan.owner@mealpass.edu",
        phone="+919520000001",
        full_name="Plan Owner",
    )
    student, student_token = await _setup_user_and_login(
        async_client,
        db_session,
        email="plan.student@mealpass.edu",
        phone="+919520000002",
        full_name="Plan Student",
    )
    hotel = Hotel(name="Plan & Select Mess", slug="plan-select-mess", status=HotelStatus.APPROVED)
    db_session.add(hotel)
    await db_session.commit()
    await db_session.refresh(hotel)

    db_session.add_all(
        [
            HotelMembership(user_id=owner.id, hotel_id=hotel.id, role=HotelRole.HOTEL_OWNER),
            HotelMembership(user_id=student.id, hotel_id=hotel.id, role=HotelRole.STUDENT),
        ]
    )
    await db_session.commit()

    owner_headers = {"Authorization": f"Bearer {owner_token}"}
    student_headers = {"Authorization": f"Bearer {student_token}"}

    # Valid Monthly Fixed-Credit Plan
    monthly_plan = await async_client.post(
        f"/api/v1/hotels/{hotel.id}/plans",
        json={
            "name": "Monthly Flexi 60",
            "description": "60 meals valid for 30 days with grace period.",
            "price_paise": 320000,
            "plan_type": "MONTHLY",
            "billing_model": "FIXED_CREDIT",
            "included_meal_types": ["BREAKFAST", "LUNCH", "DINNER"],
            "included_credits": 60,
            "eligible_days": [],
            "duration_days": 30,
            "meals_per_day": 2,
            "credit_expiry_policy": "EXPIRE_AFTER_GRACE_DAYS",
            "credit_grace_days": 5,
            "rollover_policy": "PARTIAL_ROLLOVER",
            "max_rollover_credits": 10,
            "cancellation_deadline_hours": 6,
            "meal_selection_policy": "HYBRID_SELECTION",
            "is_published": True,
        },
        headers=owner_headers,
    )
    assert monthly_plan.status_code == 201
    assert monthly_plan.json()["meal_selection_policy"] == "HYBRID_SELECTION"

    # Valid Weekly Calendar-Based Plan
    weekly_plan = await async_client.post(
        f"/api/v1/hotels/{hotel.id}/plans",
        json={
            "name": "Weekday Lunch Pass",
            "description": "Monday to Friday lunch calendar plan.",
            "price_paise": 90000,
            "plan_type": "WEEKLY",
            "billing_model": "CALENDAR_BASED",
            "included_meal_types": ["LUNCH"],
            "eligible_days": ["monday", "tuesday", "wednesday", "thursday", "friday"],
            "duration_days": 7,
            "meals_per_day": 1,
            "credit_expiry_policy": "EXPIRE_ON_END",
            "credit_grace_days": 0,
            "rollover_policy": "NO_ROLLOVER",
            "max_rollover_credits": 0,
            "cancellation_deadline_hours": 3,
            "meal_selection_policy": "FIXED_HOTEL_MENU",
            "is_published": True,
        },
        headers=owner_headers,
    )
    assert weekly_plan.status_code == 201

    # Validation errors: weekly plan with 30 days, fixed credit missing credits, partial rollover missing cap, invalid meal type
    bad_weekly = await async_client.post(
        f"/api/v1/hotels/{hotel.id}/plans",
        json={
            "name": "Bad Weekly",
            "description": "Invalid duration",
            "price_paise": 50000,
            "plan_type": "WEEKLY",
            "billing_model": "FIXED_CREDIT",
            "included_meal_types": ["LUNCH"],
            "included_credits": 10,
            "duration_days": 30,
        },
        headers=owner_headers,
    )
    assert bad_weekly.status_code == 422

    bad_rollover = await async_client.post(
        f"/api/v1/hotels/{hotel.id}/plans",
        json={
            "name": "Bad Rollover",
            "description": "Partial rollover requires max_rollover_credits > 0",
            "price_paise": 100000,
            "plan_type": "CUSTOM",
            "billing_model": "FIXED_CREDIT",
            "included_meal_types": ["LUNCH"],
            "included_credits": 15,
            "duration_days": 15,
            "rollover_policy": "PARTIAL_ROLLOVER",
            "max_rollover_credits": 0,
        },
        headers=owner_headers,
    )
    assert bad_rollover.status_code == 422

    bad_meal_type = await async_client.post(
        f"/api/v1/hotels/{hotel.id}/plans",
        json={
            "name": "Unknown Meal Type",
            "description": "Includes nonexistent meal type",
            "price_paise": 100000,
            "plan_type": "CUSTOM",
            "billing_model": "FIXED_CREDIT",
            "included_meal_types": ["NON_EXISTENT_TYPE"],
            "included_credits": 15,
            "duration_days": 15,
        },
        headers=owner_headers,
    )
    assert bad_meal_type.status_code == 400

    # Meal selection & unavailable meal prevention
    avail_food = (
        await async_client.post(
            f"/api/v1/hotels/{hotel.id}/food-items",
            json={"name": "Veg Pulao", "price_paise": 9000, "is_available": True},
            headers=owner_headers,
        )
    ).json()
    unavail_food = (
        await async_client.post(
            f"/api/v1/hotels/{hotel.id}/food-items",
            json={"name": "Special Sweets", "price_paise": 6000, "is_available": True},
            headers=owner_headers,
        )
    ).json()

    tomorrow = date.today() + timedelta(days=1)
    menu = (
        await async_client.put(
            f"/api/v1/hotels/{hotel.id}/menus/daily",
            json={
                "menu_date": str(tomorrow),
                "meal_type": "LUNCH",
                "is_published": True,
                "items": [
                    {
                        "food_item_id": avail_food["id"],
                        "is_available": True,
                        "max_portions": 1,
                        "customization_options": [
                            {
                                "name": "Spice Level",
                                "choices": ["Mild", "Spicy"],
                                "required": True,
                                "max_select": 1,
                            }
                        ],
                    },
                    {"food_item_id": unavail_food["id"], "is_available": False},
                ],
            },
            headers=owner_headers,
        )
    ).json()

    avail_menu_item = next(i for i in menu["items"] if i["food_item_id"] == avail_food["id"])
    unavail_menu_item = next(i for i in menu["items"] if i["food_item_id"] == unavail_food["id"])

    # Selecting unavailable item MUST fail with 409
    blocked_unavail = await async_client.post(
        f"/api/v1/hotels/{hotel.id}/meal-selections",
        json={
            "menu_id": menu["id"],
            "menu_item_id": unavail_menu_item["id"],
            "selection_mode": "DAILY_SELECTION",
            "selected_customizations": {},
        },
        headers=student_headers,
    )
    assert blocked_unavail.status_code == 409

    # Missing required customization fails with 422
    missing_custom = await async_client.post(
        f"/api/v1/hotels/{hotel.id}/meal-selections",
        json={
            "menu_id": menu["id"],
            "menu_item_id": avail_menu_item["id"],
            "selection_mode": "DAILY_SELECTION",
            "selected_customizations": {},
        },
        headers=student_headers,
    )
    assert missing_custom.status_code == 422

    # Valid selection succeeds and consumes the 1 remaining portion
    ok_select = await async_client.post(
        f"/api/v1/hotels/{hotel.id}/meal-selections",
        json={
            "menu_id": menu["id"],
            "menu_item_id": avail_menu_item["id"],
            "selection_mode": "DAILY_SELECTION",
            "selected_customizations": {"Spice Level": "Mild"},
        },
        headers=student_headers,
    )
    assert ok_select.status_code == 201

    # Next student attempt on the sold-out item fails with 409
    sold_out = await async_client.post(
        f"/api/v1/hotels/{hotel.id}/meal-selections",
        json={
            "menu_id": menu["id"],
            "menu_item_id": avail_menu_item["id"],
            "selection_mode": "DAILY_SELECTION",
            "selected_customizations": {"Spice Level": "Spicy"},
        },
        headers=student_headers,
    )
    assert sold_out.status_code == 409

    # Fixed hotel menu selection succeeds without menu_item_id
    fixed_select = await async_client.post(
        f"/api/v1/hotels/{hotel.id}/meal-selections",
        json={
            "menu_id": menu["id"],
            "selection_mode": "FIXED_HOTEL_MENU",
            "selected_customizations": {},
        },
        headers=student_headers,
    )
    assert fixed_select.status_code == 201

    # Public discovery menus & plans endpoints work for approved hotel
    pub_menus = await async_client.get(f"/api/v1/discover/hotels/{hotel.id}/menus")
    assert pub_menus.status_code == 200
    assert len(pub_menus.json()) == 1
    pub_plans = await async_client.get(f"/api/v1/discover/hotels/{hotel.id}/plans")
    assert pub_plans.status_code == 200
    assert len(pub_plans.json()) == 2


@pytest.mark.asyncio
async def test_phase4_tenant_isolation_food_menus_and_plans(
    async_client: AsyncClient, db_session: AsyncSession
):
    owner_a, token_a = await _setup_user_and_login(
        async_client,
        db_session,
        email="p4.owner.a@mealpass.edu",
        phone="+919530000001",
        full_name="P4 Owner A",
    )
    owner_b, token_b = await _setup_user_and_login(
        async_client,
        db_session,
        email="p4.owner.b@mealpass.edu",
        phone="+919530000002",
        full_name="P4 Owner B",
    )
    hotel_a = Hotel(name="P4 Hotel A", slug="p4-hotel-a", status=HotelStatus.APPROVED)
    hotel_b = Hotel(name="P4 Hotel B", slug="p4-hotel-b", status=HotelStatus.PENDING)
    db_session.add_all([hotel_a, hotel_b])
    await db_session.commit()
    await db_session.refresh(hotel_a)
    await db_session.refresh(hotel_b)

    db_session.add_all(
        [
            HotelMembership(user_id=owner_a.id, hotel_id=hotel_a.id, role=HotelRole.HOTEL_OWNER),
            HotelMembership(user_id=owner_b.id, hotel_id=hotel_b.id, role=HotelRole.HOTEL_OWNER),
        ]
    )
    await db_session.commit()

    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    food_b = (
        await async_client.post(
            f"/api/v1/hotels/{hotel_b.id}/food-items",
            json={"name": "Hotel B Secret Dish", "price_paise": 15000},
            headers=headers_b,
        )
    ).json()

    # Cross-hotel requests by Owner A to Hotel B MUST return 403
    for path in [
        f"/api/v1/hotels/{hotel_b.id}/food-items",
        f"/api/v1/hotels/{hotel_b.id}/meal-types",
        f"/api/v1/hotels/{hotel_b.id}/menus/calendar",
        f"/api/v1/hotels/{hotel_b.id}/plans",
        f"/api/v1/hotels/{hotel_b.id}/meal-selections",
    ]:
        assert (await async_client.get(path, headers=headers_a)).status_code == 403

    # Owner A cannot embed Hotel B's food_item_id inside Hotel A's menu (404)
    cross_menu = await async_client.put(
        f"/api/v1/hotels/{hotel_a.id}/menus/daily",
        json={
            "menu_date": str(date.today() + timedelta(days=1)),
            "meal_type": "LUNCH",
            "items": [{"food_item_id": food_b["id"], "is_available": True}],
        },
        headers=headers_a,
    )
    assert cross_menu.status_code == 404

    # Pending Hotel B's menus & plans are NOT exposed on public discovery (404)
    assert (await async_client.get(f"/api/v1/discover/hotels/{hotel_b.id}/menus")).status_code == 404
    assert (await async_client.get(f"/api/v1/discover/hotels/{hotel_b.id}/plans")).status_code == 404
