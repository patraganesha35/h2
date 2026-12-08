from datetime import timedelta
from uuid import UUID

import pytest
from httpx import AsyncClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import create_access_token, hash_password
from app.models.auth import EmailOtpChallenge, PasswordResetToken, PendingRegistration
from app.models.user import User
from app.services import notification_service


async def register_test_user(
    client: AsyncClient,
    *,
    full_name: str = "Aarav Sharma",
    email: str = "aarav@mealpass.edu",
    phone_number: str = "+919876543210",
    password: str = "StrongPass123",
    password_confirmation: str = "StrongPass123",
):
    captured_otp: dict[str, str] = {}
    original_send = notification_service.send_registration_otp_email

    async def _capture_otp(*, to_email: str, full_name: str, otp_code: str, expire_minutes: int):
        captured_otp["code"] = otp_code

    notification_service.send_registration_otp_email = _capture_otp  # type: ignore[assignment]
    try:
        init_res = await client.post(
            "/api/v1/auth/register",
            json={
                "full_name": full_name,
                "email": email,
                "phone_number": phone_number,
                "password": password,
                "password_confirmation": password_confirmation,
                "accept_terms": True,
            },
        )
        if init_res.status_code != 202:
            return init_res
        otp_code = captured_otp["code"]
        assert len(otp_code) == 6 and otp_code.isdigit()
        assert otp_code not in init_res.text
        return await client.post(
            "/api/v1/auth/register/verify-otp",
            json={"email": email, "otp": otp_code},
        )
    finally:
        notification_service.send_registration_otp_email = original_send  # type: ignore[assignment]


@pytest.mark.asyncio
async def test_successful_registration_and_argon2id_hash(
    async_client: AsyncClient, db_session: AsyncSession, monkeypatch
):
    captured: dict[str, str] = {}

    async def _capture(*, to_email: str, full_name: str, otp_code: str, expire_minutes: int):
        captured["otp"] = otp_code

    monkeypatch.setattr(notification_service, "send_registration_otp_email", _capture)

    init_res = await async_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Aarav Sharma",
            "email": "  Aarav.Student@MealPass.edu ",
            "phone_number": "+91 98765-43210",
            "password": "StrongPass123",
            "password_confirmation": "StrongPass123",
            "account_type": "STUDENT",
            "accept_terms": True,
        },
    )
    assert init_res.status_code == 202, init_res.text
    init_data = init_res.json()
    assert init_data["status"] == "otp_sent"
    assert "@" in init_data["email_masked"]
    assert captured["otp"] not in init_res.text

    # No active User row exists before Email OTP verification
    pre_verify_user = (
        await db_session.execute(
            select(User).where(User.email == "aarav.student@mealpass.edu")
        )
    ).scalar_one_or_none()
    assert pre_verify_user is None

    # Challenge stores salted hash, never plain OTP
    challenge = (
        await db_session.execute(
            select(EmailOtpChallenge).where(EmailOtpChallenge.email == "aarav.student@mealpass.edu")
        )
    ).scalar_one()
    assert challenge.otp_hash != captured["otp"]
    assert len(challenge.otp_hash) == 64

    response = await async_client.post(
        "/api/v1/auth/register/verify-otp",
        json={"email": "aarav.student@mealpass.edu", "otp": captured["otp"]},
    )
    assert response.status_code == 201
    data = response.json()
    assert data["email"] == "aarav.student@mealpass.edu"
    assert data["phone_number"] == "+919876543210"
    assert data["full_name"] == "Aarav Sharma"
    assert data["is_active"] is True
    assert data["email_verified"] is True
    assert data["is_superuser"] is False
    assert "hashed_password" not in data

    user = (
        await db_session.execute(
            select(User).where(User.email == "aarav.student@mealpass.edu")
        )
    ).scalar_one()
    assert user.hashed_password.startswith("$argon2id$")


@pytest.mark.asyncio
async def test_registration_password_confirmation_mismatch(async_client: AsyncClient):
    response = await register_test_user(
        async_client,
        password="StrongPass123",
        password_confirmation="DifferentPass123",
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_duplicate_email_and_phone_rejected(async_client: AsyncClient):
    first = await register_test_user(
        async_client,
        email="dup@mealpass.edu",
        phone_number="+919999900001",
    )
    assert first.status_code == 201

    dup_email = await register_test_user(
        async_client,
        email="DUP@mealpass.edu",
        phone_number="+919999900002",
    )
    assert dup_email.status_code == 409
    assert "unable to complete registration" in dup_email.json()["message"].lower()

    dup_phone = await register_test_user(
        async_client,
        email="other@mealpass.edu",
        phone_number="+91 99999-00001",
    )
    assert dup_phone.status_code == 409
    # Non-enumerating error matches email conflict identically
    assert dup_phone.json()["message"] == dup_email.json()["message"]


@pytest.mark.asyncio
async def test_login_invalid_credentials_and_inactive_user(
    async_client: AsyncClient, db_session: AsyncSession
):
    await register_test_user(async_client, email="login@mealpass.edu", phone_number="+919811111111")

    wrong_pw = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "login@mealpass.edu", "password": "WrongPassword99"},
    )
    assert wrong_pw.status_code == 401

    unknown = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@mealpass.edu", "password": "StrongPass123"},
    )
    assert unknown.status_code == 401

    user = (
        await db_session.execute(select(User).where(User.email == "login@mealpass.edu"))
    ).scalar_one()
    user.is_active = False
    await db_session.commit()

    inactive = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "login@mealpass.edu", "password": "StrongPass123"},
    )
    assert inactive.status_code == 401


@pytest.mark.asyncio
async def test_login_me_and_expired_access_token(async_client: AsyncClient):
    reg = await register_test_user(
        async_client, email="active@mealpass.edu", phone_number="+919822222222"
    )
    assert reg.status_code == 201

    login_res = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "active@mealpass.edu", "password": "StrongPass123"},
    )
    assert login_res.status_code == 200
    body = login_res.json()
    access_token = body["access_token"]
    assert body["csrf_token"]
    assert settings.REFRESH_COOKIE_NAME in async_client.cookies
    assert settings.CSRF_COOKIE_NAME in async_client.cookies

    me_res = await async_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert me_res.status_code == 200
    assert me_res.json()["email"] == "active@mealpass.edu"

    # Build an expired access token for the same user & session
    import jwt

    decoded = jwt.decode(
        access_token,
        settings.SECRET_KEY,
        algorithms=[settings.JWT_ALGORITHM],
    )
    expired_token, _ = create_access_token(
        user_id=UUID(decoded["sub"]),
        session_id=UUID(decoded["sid"]),
        is_superuser=False,
        expires_delta=timedelta(seconds=-10),
    )
    expired_res = await async_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {expired_token}"},
    )
    assert expired_res.status_code == 401
    assert "expired" in expired_res.json()["message"].lower()


@pytest.mark.asyncio
async def test_refresh_token_rotation_csrf_and_reuse_detection(async_client: AsyncClient):
    await register_test_user(
        async_client, email="rotate@mealpass.edu", phone_number="+919833333333"
    )
    login_res = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "rotate@mealpass.edu", "password": "StrongPass123"},
    )
    assert login_res.status_code == 200
    old_refresh = async_client.cookies.get(settings.REFRESH_COOKIE_NAME)
    csrf_1 = login_res.json()["csrf_token"]
    access_1 = login_res.json()["access_token"]

    # Missing CSRF header -> 403 Forbidden
    no_csrf = await async_client.post("/api/v1/auth/refresh")
    assert no_csrf.status_code == 403

    # Valid refresh rotates refresh token and issues new access & CSRF tokens
    refresh_res = await async_client.post(
        "/api/v1/auth/refresh",
        headers={settings.CSRF_HEADER_NAME: csrf_1},
    )
    assert refresh_res.status_code == 200
    new_refresh = async_client.cookies.get(settings.REFRESH_COOKIE_NAME)
    access_2 = refresh_res.json()["access_token"]
    csrf_2 = refresh_res.json()["csrf_token"]
    assert new_refresh and new_refresh != old_refresh
    assert access_2 != access_1

    # Reusing the OLD refresh token triggers reuse detection & revokes the session!
    async_client.cookies.set(settings.REFRESH_COOKIE_NAME, old_refresh)
    async_client.cookies.set(settings.CSRF_COOKIE_NAME, csrf_2)
    reuse_res = await async_client.post(
        "/api/v1/auth/refresh",
        headers={settings.CSRF_HEADER_NAME: csrf_2},
    )
    assert reuse_res.status_code == 401

    # Even the previously valid access token from the compromised session is now rejected
    after_reuse_me = await async_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {access_2}"},
    )
    assert after_reuse_me.status_code == 401


@pytest.mark.asyncio
async def test_logout_and_session_revocation(async_client: AsyncClient):
    await register_test_user(
        async_client, email="logout@mealpass.edu", phone_number="+919844444444"
    )
    login_1 = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "logout@mealpass.edu", "password": "StrongPass123"},
    )
    token_1 = login_1.json()["access_token"]
    csrf_1 = login_1.json()["csrf_token"]

    # Second concurrent session
    login_2 = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "logout@mealpass.edu", "password": "StrongPass123"},
    )
    token_2 = login_2.json()["access_token"]
    csrf_2 = login_2.json()["csrf_token"]

    sessions_res = await async_client.get(
        "/api/v1/auth/sessions",
        headers={"Authorization": f"Bearer {token_2}"},
    )
    assert sessions_res.status_code == 200
    sessions = sessions_res.json()
    assert len(sessions) == 2

    # Revoke session 1 specifically from session 2
    other_session_id = next(s["id"] for s in sessions if not s["is_current"])
    revoke_res = await async_client.delete(
        f"/api/v1/auth/sessions/{other_session_id}",
        headers={"Authorization": f"Bearer {token_2}"},
    )
    assert revoke_res.status_code == 200

    # Session 1 access token is immediately invalidated
    s1_me = await async_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token_1}"},
    )
    assert s1_me.status_code == 401

    # Session 2 still works until logout
    s2_me = await async_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token_2}"},
    )
    assert s2_me.status_code == 200

    # Logout session 2 with CSRF
    logout_res = await async_client.post(
        "/api/v1/auth/logout",
        headers={
            "Authorization": f"Bearer {token_2}",
            settings.CSRF_HEADER_NAME: csrf_2,
        },
    )
    assert logout_res.status_code == 200

    # Session 2 access token is now revoked as well
    s2_after_logout = await async_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token_2}"},
    )
    assert s2_after_logout.status_code == 401

    # Refresh after logout fails (cookie cleared / revoked)
    refresh_after = await async_client.post(
        "/api/v1/auth/refresh",
        headers={settings.CSRF_HEADER_NAME: csrf_1},
    )
    assert refresh_after.status_code in (401, 403)


@pytest.mark.asyncio
async def test_password_reset_workflow_revokes_sessions(
    async_client: AsyncClient, db_session: AsyncSession, monkeypatch
):
    await register_test_user(
        async_client, email="reset@mealpass.edu", phone_number="+919855555555"
    )
    login_res = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "reset@mealpass.edu", "password": "StrongPass123"},
    )
    old_access = login_res.json()["access_token"]

    # Capture generated 6-digit OTP via email dispatcher
    sent_otps: list[tuple[str, str]] = []

    async def _capture_reset_otp(
        *, to_email: str, full_name: str, otp_code: str, expire_minutes: int
    ):
        sent_otps.append((to_email, otp_code))

    monkeypatch.setattr(notification_service, "send_password_reset_otp_email", _capture_reset_otp)

    # Unknown email returns uniform 200 without sending any email
    unknown_res = await async_client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "nobody@mealpass.edu"},
    )
    assert unknown_res.status_code == 200
    assert len(sent_otps) == 0

    req_res = await async_client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "reset@mealpass.edu"},
    )
    assert req_res.status_code == 200
    assert "token" not in req_res.json()
    assert len(sent_otps) == 1
    assert sent_otps[0][0] == "reset@mealpass.edu"
    reset_otp = sent_otps[0][1]
    assert len(reset_otp) == 6 and reset_otp.isdigit()
    assert reset_otp not in req_res.text

    # Wrong OTP is rejected before resetting password
    wrong_otp = "000000" if reset_otp != "000000" else "999999"
    bad_confirm = await async_client.post(
        "/api/v1/auth/password-reset/confirm",
        json={
            "email": "reset@mealpass.edu",
            "otp": wrong_otp,
            "new_password": "NewStrongPass999",
            "new_password_confirmation": "NewStrongPass999",
        },
    )
    assert bad_confirm.status_code == 400
    assert "remaining" in bad_confirm.json()["message"].lower()

    # Confirm password reset with valid 6-digit OTP
    confirm_res = await async_client.post(
        "/api/v1/auth/password-reset/confirm",
        json={
            "email": "reset@mealpass.edu",
            "otp": reset_otp,
            "new_password": "NewStrongPass999",
            "new_password_confirmation": "NewStrongPass999",
        },
    )
    assert confirm_res.status_code == 200

    # Existing access token must be revoked after password reset
    old_me = await async_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {old_access}"},
    )
    assert old_me.status_code == 401

    # Reset OTP cannot be reused
    reuse_reset = await async_client.post(
        "/api/v1/auth/password-reset/confirm",
        json={
            "email": "reset@mealpass.edu",
            "otp": reset_otp,
            "new_password": "AnotherPass999",
            "new_password_confirmation": "AnotherPass999",
        },
    )
    assert reuse_reset.status_code == 400

    # Old password fails, new password succeeds
    old_login = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "reset@mealpass.edu", "password": "StrongPass123"},
    )
    assert old_login.status_code == 401

    new_login = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "reset@mealpass.edu", "password": "NewStrongPass999"},
    )
    assert new_login.status_code == 200


@pytest.mark.asyncio
async def test_password_reset_otp_lockout_cooldown_resend_and_expiry(
    async_client: AsyncClient, db_session: AsyncSession, monkeypatch
):
    from app.core.security import utcnow

    await register_test_user(
        async_client, email="otp.reset.sec@mealpass.edu", phone_number="+919855555556"
    )
    sent_otps: list[str] = []

    async def _capture_reset_otp(
        *, to_email: str, full_name: str, otp_code: str, expire_minutes: int
    ):
        sent_otps.append(otp_code)

    monkeypatch.setattr(notification_service, "send_password_reset_otp_email", _capture_reset_otp)

    r1 = await async_client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "otp.reset.sec@mealpass.edu"},
    )
    assert r1.status_code == 200
    assert len(sent_otps) == 1
    otp_1 = sent_otps[0]

    # 5 wrong attempts lock the OTP challenge
    wrong_otp = "111111" if otp_1 != "111111" else "222222"
    for _ in range(5):
        bad = await async_client.post(
            "/api/v1/auth/password-reset/confirm",
            json={
                "email": "otp.reset.sec@mealpass.edu",
                "otp": wrong_otp,
                "new_password": "NewStrongPass999",
                "new_password_confirmation": "NewStrongPass999",
            },
        )
        assert bad.status_code == 400
    assert "maximum verification attempts" in bad.json()["message"].lower()

    # Cooldown blocks immediate resend (429)
    cooldown_res = await async_client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "otp.reset.sec@mealpass.edu"},
    )
    assert cooldown_res.status_code == 429

    # Advance cooldown and verify resend issues a fresh OTP
    user = (
        await db_session.execute(select(User).where(User.email == "otp.reset.sec@mealpass.edu"))
    ).scalar_one()
    old_token = (
        await db_session.execute(
            select(PasswordResetToken)
            .where(PasswordResetToken.user_id == user.id)
            .order_by(PasswordResetToken.created_at.desc())
        )
    ).scalars().first()
    assert old_token is not None
    old_token.resend_available_at = utcnow() - timedelta(seconds=5)
    await db_session.commit()

    r2 = await async_client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "otp.reset.sec@mealpass.edu"},
    )
    assert r2.status_code == 200
    assert len(sent_otps) == 2
    otp_2 = sent_otps[1]

    # Expired OTP is rejected
    active_token = (
        await db_session.execute(
            select(PasswordResetToken)
            .where(
                PasswordResetToken.user_id == user.id,
                PasswordResetToken.invalidated_at.is_(None),
            )
            .order_by(PasswordResetToken.created_at.desc())
        )
    ).scalar_one()
    active_token.expires_at = utcnow() - timedelta(seconds=1)
    await db_session.commit()

    expired_res = await async_client.post(
        "/api/v1/auth/password-reset/confirm",
        json={
            "email": "otp.reset.sec@mealpass.edu",
            "otp": otp_2,
            "new_password": "NewStrongPass999",
            "new_password_confirmation": "NewStrongPass999",
        },
    )
    assert expired_res.status_code == 400
    assert "expired" in expired_res.json()["message"].lower()

    # Restore valid expiry and verify reset succeeds and allows login with new password
    active_token.expires_at = utcnow() + timedelta(minutes=5)
    await db_session.commit()

    confirm_ok = await async_client.post(
        "/api/v1/auth/password-reset/confirm",
        json={
            "email": "otp.reset.sec@mealpass.edu",
            "otp": otp_2,
            "new_password": "NewStrongPass999",
            "new_password_confirmation": "NewStrongPass999",
        },
    )
    assert confirm_ok.status_code == 200

    new_login = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "otp.reset.sec@mealpass.edu", "password": "NewStrongPass999"},
    )
    assert new_login.status_code == 200


@pytest.mark.asyncio
async def test_direct_admin_credentials_table_login_and_admin_access(
    async_client: AsyncClient,
    db_session: AsyncSession,
):
    # Insert directly into admin_credentials using only email and password
    await db_session.execute(
        text("INSERT INTO admin_credentials (email, password) VALUES (:email, :password)"),
        {"email": "MyAdmin@gmail.com", "password": "DirectAdminPass!99"},
    )
    await db_session.commit()

    # Wrong password rejected
    bad_login = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "myadmin@gmail.com", "password": "WrongPassword123"},
    )
    assert bad_login.status_code == 401

    # Valid login via admin_credentials provisions SUPER_ADMIN access
    ok_login = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "myadmin@gmail.com", "password": "DirectAdminPass!99"},
    )
    assert ok_login.status_code == 200
    body = ok_login.json()
    assert body["user"]["email"] == "myadmin@gmail.com"
    assert body["user"]["is_superuser"] is True
    assert "SUPER_ADMIN" in body["user"]["platform_roles"]

    admin_res = await async_client.get(
        "/api/v1/admin/overview",
        headers={"Authorization": f"Bearer {body['access_token']}"},
    )
    assert admin_res.status_code == 200

    # Updating password directly in admin_credentials immediately takes effect
    await db_session.execute(
        text("UPDATE admin_credentials SET password = :pw WHERE email = :email"),
        {"pw": "UpdatedAdminPass!88", "email": "MyAdmin@gmail.com"},
    )
    await db_session.commit()

    old_pw_res = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "myadmin@gmail.com", "password": "DirectAdminPass!99"},
    )
    assert old_pw_res.status_code == 401

    new_pw_res = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "myadmin@gmail.com", "password": "UpdatedAdminPass!88"},
    )
    assert new_pw_res.status_code == 200

    # Disabling row in admin_credentials blocks login
    await db_session.execute(
        text("UPDATE admin_credentials SET is_active = false WHERE email = :email"),
        {"email": "MyAdmin@gmail.com"},
    )
    await db_session.commit()

    disabled_res = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "myadmin@gmail.com", "password": "UpdatedAdminPass!88"},
    )
    assert disabled_res.status_code == 401
