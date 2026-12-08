import asyncio
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal, ensure_local_sqlite_schema
from app.core.logging import get_logger
from app.core.security import hash_password, utcnow
from app.core.tenancy import set_rls_bypass
from app.models.auth import AdminCredential
from app.models.hotel import Hotel, HotelMembership, HotelRole, HotelStatus
from app.models.tenant import (
    DailyMenu,
    FoodItem,
    MealPlan,
    MealSelectionPolicy,
    MenuItem,
    PaymentRecord,
    PaymentStatus,
    PlanType,
    Subscription,
    SubscriptionStatus,
)
from app.models.user import User
from app.services import attendance_service, credit_service, menu_plan_service, platform_admin_service

logger = get_logger("mealpass.seed")


async def seed_local_demo_data(db: AsyncSession, *, only_if_empty: bool = True) -> dict:
    """
    Create realistic ready-to-test local development accounts and dining hall data:
      - SUPER_ADMIN: admin@mealpass.com / AdminPass123!
      - HOTEL_OWNER: owner@mealpass.com / OwnerPass123!
      - STUDENT:     student@mealpass.com / StudentPass123!
    Includes an APPROVED hotel with permanent QR, food catalog, today's menus,
    2 published meal plans, and an active 30-credit student pass.
    """
    await set_rls_bypass(db, True)
    existing_users = int((await db.execute(select(func.count(User.id)))).scalar() or 0)
    if only_if_empty and existing_users > 0:
        return {"seeded": False, "reason": "Database already contains users"}

    async def _get_or_create_user(email: str, name: str, phone: str, pw: str, is_super: bool = False) -> User:
        found = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
        if found is not None:
            return found
        u = User(
            full_name=name,
            email=email,
            phone_number=phone,
            hashed_password=hash_password(pw),
            is_active=True,
            email_verified=True,
            email_verified_at=utcnow(),
            is_superuser=is_super,
        )
        db.add(u)
        await db.flush()
        return u

    admin = await _get_or_create_user(
        "admin@mealpass.com", "MealPass Super Admin", "+919800000001", "AdminPass123!", is_super=True
    )
    existing_admin_cred = (
        await db.execute(select(AdminCredential).limit(1))
    ).scalar_one_or_none()
    if existing_admin_cred is None:
        db.add(
            AdminCredential(
                email="admin@mealpass.com",
                password="AdminPass123!",
                is_active=True,
            )
        )
        await db.flush()
    owner = await _get_or_create_user(
        "owner@mealpass.com", "Rajesh Hotel Owner", "+919800000002", "OwnerPass123!"
    )
    student = await _get_or_create_user(
        "student@mealpass.com", "Ananya Campus Student", "+919800000003", "StudentPass123!"
    )

    hotel = (
        await db.execute(select(Hotel).where(Hotel.slug == "campus-spice-hall"))
    ).scalar_one_or_none()

    if hotel is None:
        hotel = Hotel(
            name="Campus Spice Dining Hall",
            slug="campus-spice-hall",
            description="Verified partner campus mess serving fresh Breakfast, Lunch, Snacks, and Dinner daily.",
            owner_user_id=owner.id,
            phone_number="+919800000002",
            email="hello@campusspice.in",
            address_line="14 University Main Gate Road",
            city="Pune",
            state="Maharashtra",
            pin_code="411001",
            images=[],
            operating_hours={
                day: {"open": "06:30", "close": "23:00", "is_closed": False}
                for day in ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
            },
            settings={
                "auto_accept_subscribers": True,
                "payout_account_label": "Campus Spice HDFC",
                "payout_upi_or_bank": "campusspice@upi",
                "notifications_enabled": True,
                "timezone": "Asia/Kolkata",
                "meal_service_windows": {
                    # Wide local dev windows so counter QR scans work at any time of day
                    "BREAKFAST": {"service_start": "00:00", "service_end": "23:59", "deadline_hours_before": 1},
                    "LUNCH": {"service_start": "00:00", "service_end": "23:59", "deadline_hours_before": 1},
                    "EVENING_SNACKS": {"service_start": "00:00", "service_end": "23:59", "deadline_hours_before": 1},
                    "DINNER": {"service_start": "00:00", "service_end": "23:59", "deadline_hours_before": 1},
                },
                "service_days": [
                    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"
                ],
                "default_credit_expiry_policy": "EXPIRE_AFTER_GRACE_DAYS",
                "default_credit_grace_days": 5,
                "default_rollover_policy": "PARTIAL_ROLLOVER",
                "default_max_rollover_credits": 5,
            },
            status=HotelStatus.APPROVED,
            approved_at=utcnow(),
            approved_by_id=admin.id,
            is_active=True,
        )
        db.add(hotel)
        await db.flush()

    for user_obj, role in [(owner, HotelRole.HOTEL_OWNER), (student, HotelRole.STUDENT)]:
        mem = (
            await db.execute(
                select(HotelMembership).where(
                    HotelMembership.user_id == user_obj.id,
                    HotelMembership.hotel_id == hotel.id,
                )
            )
        ).scalar_one_or_none()
        if mem is None:
            db.add(HotelMembership(user_id=user_obj.id, hotel_id=hotel.id, role=role, is_active=True))

    await db.commit()
    await db.refresh(hotel)

    # Generate permanent static counter QR code for the hotel
    qr = await attendance_service.ensure_permanent_qr_for_hotel(
        db, hotel=hotel, actor_user_id=admin.id
    )
    await menu_plan_service.ensure_default_meal_types(db, hotel.id)
    await platform_admin_service.ensure_default_platform_plans(db)

    # Seed Food Items if missing
    food_items = (
        await db.execute(select(FoodItem).where(FoodItem.hotel_id == hotel.id))
    ).scalars().all()
    if not food_items:
        f1 = FoodItem(
            hotel_id=hotel.id,
            name="Paneer Butter Masala & 3 Rotis",
            description="Rich tomato paneer gravy, 3 whole-wheat rotis, jeera rice, salad",
            price_paise=11000,
            is_vegetarian=True,
            is_available=True,
            available_meal_types=["LUNCH", "DINNER"],
        )
        f2 = FoodItem(
            hotel_id=hotel.id,
            name="Masala Dosa & Filter Coffee",
            description="Crispy masala dosa with coconut chutney and sambar",
            price_paise=7000,
            is_vegetarian=True,
            is_available=True,
            available_meal_types=["BREAKFAST", "EVENING_SNACKS"],
        )
        f3 = FoodItem(
            hotel_id=hotel.id,
            name="Chicken Biryani Bowl",
            description="Aromatic basmati biryani served with raita",
            price_paise=14000,
            is_vegetarian=False,
            is_available=True,
            available_meal_types=["LUNCH", "DINNER"],
        )
        db.add_all([f1, f2, f3])
        await db.flush()
        food_items = [f1, f2, f3]

    # Seed today's menus across Breakfast, Lunch, Evening Snacks, Dinner
    today = date.today()
    for meal_code, title, food_pick in [
        ("BREAKFAST", "Fresh South Indian Breakfast", food_items[1]),
        ("LUNCH", "Campus Special Lunch", food_items[0]),
        ("EVENING_SNACKS", "Evening Tea & Snacks", food_items[1]),
        ("DINNER", "Hot Dinner Thali", food_items[0]),
    ]:
        existing_menu = (
            await db.execute(
                select(DailyMenu).where(
                    DailyMenu.hotel_id == hotel.id,
                    DailyMenu.menu_date == today,
                    DailyMenu.meal_type == meal_code,
                )
            )
        ).scalar_one_or_none()
        if existing_menu is None:
            dm = DailyMenu(
                hotel_id=hotel.id,
                menu_date=today,
                meal_type=meal_code,
                title=title,
                items_summary=food_pick.name,
                is_published=True,
                published_at=utcnow(),
                is_active=True,
            )
            db.add(dm)
            await db.flush()
            db.add(
                MenuItem(
                    hotel_id=hotel.id,
                    menu_id=dm.id,
                    food_item_id=food_pick.id,
                    item_name=food_pick.name,
                    item_description=food_pick.description,
                    price_paise=food_pick.price_paise,
                    is_vegetarian=food_pick.is_vegetarian,
                    is_available=True,
                    sort_order=1,
                )
            )

    # Seed Published Meal Plans
    plans = (
        await db.execute(select(MealPlan).where(MealPlan.hotel_id == hotel.id))
    ).scalars().all()
    if not plans:
        p1 = MealPlan(
            hotel_id=hotel.id,
            name="Monthly Everyday Dining Pass (30 Credits)",
            description="Scan hotel QR once per meal across Breakfast, Lunch, Snacks, or Dinner for 30 days.",
            price_paise=240000,
            plan_type=PlanType.MONTHLY,
            billing_model="FIXED_CREDIT",
            included_meal_types=["BREAKFAST", "LUNCH", "EVENING_SNACKS", "DINNER"],
            included_credits=30,
            eligible_days=["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"],
            duration_days=30,
            meals_per_day=3,
            cancellation_deadline_hours=1,
            meal_selection_policy=MealSelectionPolicy.DAILY_SELECTION,
            is_published=True,
            is_active=True,
        )
        p2 = MealPlan(
            hotel_id=hotel.id,
            name="Weekly 14-Meal Saver Pass",
            description="Great 7-day student trial covering 14 freshly cooked meals.",
            price_paise=110000,
            plan_type=PlanType.WEEKLY,
            billing_model="FIXED_CREDIT",
            included_meal_types=["BREAKFAST", "LUNCH", "DINNER"],
            included_credits=14,
            eligible_days=["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"],
            duration_days=7,
            meals_per_day=2,
            cancellation_deadline_hours=1,
            meal_selection_policy=MealSelectionPolicy.DAILY_SELECTION,
            is_published=True,
            is_active=True,
        )
        db.add_all([p1, p2])
        await db.flush()
        plans = [p1, p2]

    # Give demo student an immediate active subscription with 30 credits
    existing_sub = (
        await db.execute(
            select(Subscription).where(
                Subscription.student_user_id == student.id,
                Subscription.hotel_id == hotel.id,
            )
        )
    ).scalar_one_or_none()
    if existing_sub is None and plans:
        now = utcnow()
        chosen = plans[0]
        sub = Subscription(
            hotel_id=hotel.id,
            student_user_id=student.id,
            meal_plan_id=chosen.id,
            status=SubscriptionStatus.ACTIVE.value,
            total_credits=chosen.included_credits,
            meals_remaining=chosen.included_credits,
            credits_issued=True,
            credits_issued_at=now,
            amount_paise=chosen.price_paise,
            currency="INR",
            plan_snapshot={
                "name": chosen.name,
                "included_meal_types": chosen.included_meal_types,
                "eligible_days": chosen.eligible_days,
                "cancellation_deadline_hours": chosen.cancellation_deadline_hours,
                "credit_expiry_policy": chosen.credit_expiry_policy.value,
                "credit_grace_days": chosen.credit_grace_days,
                "rollover_policy": chosen.rollover_policy.value,
                "max_rollover_credits": chosen.max_rollover_credits,
            },
            starts_at=now - timedelta(hours=1),
            ends_at=now + timedelta(days=30),
            activated_at=now,
        )
        db.add(sub)
        await db.flush()
        db.add(
            PaymentRecord(
                hotel_id=hotel.id,
                subscription_id=sub.id,
                student_user_id=student.id,
                provider="MANUAL",
                amount_paise=chosen.price_paise,
                currency="INR",
                status=PaymentStatus.CAPTURED.value,
                payment_method="UPI",
                is_manual=True,
                recorded_by_user_id=owner.id,
                reference=f"SEED-{uuid4().hex[:8].upper()}",
            )
        )
        await credit_service.ensure_credit_account_and_initial_credits(db, sub, hotel=hotel)

    await db.commit()
    logger.info(
        f"Local demo seed complete: hotel='{hotel.name}', permanent_qr='{qr.qr_token}'"
    )
    return {
        "seeded": True,
        "hotel_name": hotel.name,
        "qr_token": qr.qr_token,
        "accounts": {
            "owner": "owner@mealpass.com / OwnerPass123!",
            "student": "student@mealpass.com / StudentPass123!",
            "admin": "admin@mealpass.com / AdminPass123!",
        },
    }


async def _run_cli() -> None:
    await ensure_local_sqlite_schema()
    async with AsyncSessionLocal() as db:
        result = await seed_local_demo_data(db, only_if_empty=False)
        print(result)


if __name__ == "__main__":
    asyncio.run(_run_cli())
