import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.models.hotel import Hotel, HotelMembership, HotelRole
from app.models.user import User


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
        hashed_password=hash_password("TestPass123"),
        is_active=True,
        is_superuser=is_superuser,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    res = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "TestPass123"},
    )
    assert res.status_code == 200
    return user, res.json()["access_token"]


@pytest.mark.asyncio
async def test_unauthorized_and_platform_admin_access(
    async_client: AsyncClient, db_session: AsyncSession
):
    # Unauthenticated access returns 401
    assert (await async_client.get("/api/v1/auth/me")).status_code == 401
    assert (await async_client.get("/api/v1/admin/overview")).status_code == 401

    _, regular_token = await _create_user_and_login(
        async_client,
        db_session,
        email="regular@mealpass.edu",
        phone="+919700000001",
        full_name="Regular User",
        is_superuser=False,
    )
    _, admin_token = await _create_user_and_login(
        async_client,
        db_session,
        email="superadmin@mealpass.edu",
        phone="+919700000002",
        full_name="Super Admin",
        is_superuser=True,
    )

    # Non-admin gets 403 on admin routes
    assert (
        await async_client.get(
            "/api/v1/admin/overview",
            headers={"Authorization": f"Bearer {regular_token}"},
        )
    ).status_code == 403

    # SUPER_ADMIN succeeds
    admin_res = await async_client.get(
        "/api/v1/admin/overview",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert admin_res.status_code == 200
    assert admin_res.json()["total_users"] >= 2


@pytest.mark.asyncio
async def test_cross_hotel_access_and_different_roles_at_different_hotels(
    async_client: AsyncClient, db_session: AsyncSession
):
    # Create two hotels
    hotel_a = Hotel(name="Annapurna Mess", slug="annapurna-mess")
    hotel_b = Hotel(name="Saffron Dining", slug="saffron-dining")
    db_session.add_all([hotel_a, hotel_b])
    await db_session.commit()
    await db_session.refresh(hotel_a)
    await db_session.refresh(hotel_b)

    # Multi-role user: HOTEL_OWNER at Hotel A, STUDENT at Hotel B
    multi_user, multi_token = await _create_user_and_login(
        async_client,
        db_session,
        email="multi@mealpass.edu",
        phone="+919711111111",
        full_name="Multi Role User",
    )
    # Manager at Hotel A only
    manager_user, manager_token = await _create_user_and_login(
        async_client,
        db_session,
        email="manager@mealpass.edu",
        phone="+919722222222",
        full_name="Hotel A Manager",
    )
    # Staff at Hotel B only
    staff_user, staff_token = await _create_user_and_login(
        async_client,
        db_session,
        email="staff@mealpass.edu",
        phone="+919733333333",
        full_name="Hotel B Staff",
    )
    # Outsider with no memberships
    _, outsider_token = await _create_user_and_login(
        async_client,
        db_session,
        email="outsider@mealpass.edu",
        phone="+919744444444",
        full_name="Outsider User",
    )

    db_session.add_all(
        [
            HotelMembership(
                user_id=multi_user.id, hotel_id=hotel_a.id, role=HotelRole.HOTEL_OWNER
            ),
            HotelMembership(
                user_id=multi_user.id, hotel_id=hotel_b.id, role=HotelRole.STUDENT
            ),
            HotelMembership(
                user_id=manager_user.id, hotel_id=hotel_a.id, role=HotelRole.HOTEL_MANAGER
            ),
            HotelMembership(
                user_id=staff_user.id, hotel_id=hotel_b.id, role=HotelRole.HOTEL_STAFF
            ),
        ]
    )
    await db_session.commit()

    multi_headers = {"Authorization": f"Bearer {multi_token}"}
    manager_headers = {"Authorization": f"Bearer {manager_token}"}
    staff_headers = {"Authorization": f"Bearer {staff_token}"}
    outsider_headers = {"Authorization": f"Bearer {outsider_token}"}

    # 1. Multi-role user is HOTEL_OWNER at Hotel A
    assert (await async_client.get(f"/api/v1/hotels/{hotel_a.id}", headers=multi_headers)).status_code == 200
    assert (await async_client.get(f"/api/v1/hotels/{hotel_a.id}/owner-panel", headers=multi_headers)).status_code == 200
    assert (await async_client.get(f"/api/v1/hotels/{hotel_a.id}/manager-panel", headers=multi_headers)).status_code == 200
    assert (await async_client.get(f"/api/v1/hotels/{hotel_a.id}/staff-panel", headers=multi_headers)).status_code == 200
    # Owner is NOT a STUDENT at Hotel A
    assert (await async_client.get(f"/api/v1/hotels/{hotel_a.id}/student-panel", headers=multi_headers)).status_code == 403

    # 2. Same user is STUDENT at Hotel B (different role at different hotel!)
    assert (await async_client.get(f"/api/v1/hotels/{hotel_b.id}", headers=multi_headers)).status_code == 200
    assert (await async_client.get(f"/api/v1/hotels/{hotel_b.id}/student-panel", headers=multi_headers)).status_code == 200
    assert (await async_client.get("/api/v1/hotels/student-access", headers=multi_headers)).status_code == 200
    # Must be FORBIDDEN from management/staff routes at Hotel B
    assert (await async_client.get(f"/api/v1/hotels/{hotel_b.id}/owner-panel", headers=multi_headers)).status_code == 403
    assert (await async_client.get(f"/api/v1/hotels/{hotel_b.id}/manager-panel", headers=multi_headers)).status_code == 403
    assert (await async_client.get(f"/api/v1/hotels/{hotel_b.id}/staff-panel", headers=multi_headers)).status_code == 403

    # 3. Manager at Hotel A: can access manager/staff/member at Hotel A, forbidden on owner at Hotel A, forbidden on Hotel B
    assert (await async_client.get(f"/api/v1/hotels/{hotel_a.id}/manager-panel", headers=manager_headers)).status_code == 200
    assert (await async_client.get(f"/api/v1/hotels/{hotel_a.id}/staff-panel", headers=manager_headers)).status_code == 200
    assert (await async_client.get(f"/api/v1/hotels/{hotel_a.id}/owner-panel", headers=manager_headers)).status_code == 403
    assert (await async_client.get(f"/api/v1/hotels/{hotel_b.id}", headers=manager_headers)).status_code == 403
    assert (await async_client.get(f"/api/v1/hotels/{hotel_b.id}/manager-panel", headers=manager_headers)).status_code == 403

    # 4. Staff at Hotel B: can access staff/member at Hotel B, forbidden on manager/owner/student at B, forbidden on A
    assert (await async_client.get(f"/api/v1/hotels/{hotel_b.id}/staff-panel", headers=staff_headers)).status_code == 200
    assert (await async_client.get(f"/api/v1/hotels/{hotel_b.id}/manager-panel", headers=staff_headers)).status_code == 403
    assert (await async_client.get(f"/api/v1/hotels/{hotel_b.id}/owner-panel", headers=staff_headers)).status_code == 403
    assert (await async_client.get(f"/api/v1/hotels/{hotel_a.id}/staff-panel", headers=staff_headers)).status_code == 403

    # 5. Outsider has no access to either hotel or student-access
    assert (await async_client.get(f"/api/v1/hotels/{hotel_a.id}", headers=outsider_headers)).status_code == 403
    assert (await async_client.get(f"/api/v1/hotels/{hotel_b.id}", headers=outsider_headers)).status_code == 403
    assert (await async_client.get("/api/v1/hotels/student-access", headers=outsider_headers)).status_code == 403
