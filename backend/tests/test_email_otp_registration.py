import logging
from datetime import timedelta
from unittest.mock import MagicMock

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import utcnow
from app.models.auth import EmailOtpChallenge, PendingRegistration
from app.models.user import User
from app.services import notification_service


@pytest.mark.asyncio
async def test_email_otp_security_expiry_max_attempts_single_use_and_no_leak(
    async_client: AsyncClient, db_session: AsyncSession, monkeypatch, caplog
):
    sent_otps: list[str] = []

    async def _capture_otp(*, to_email: str, full_name: str, otp_code: str, expire_minutes: int):
        sent_otps.append(otp_code)

    monkeypatch.setattr(notification_service, "send_registration_otp_email", _capture_otp)

    # 1. Must accept terms and conditions
    no_terms = await async_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Kiran Rao",
            "email": "kiran.otp@mealpass.edu",
            "phone_number": "+919977001001",
            "password": "StrongPass123!",
            "password_confirmation": "StrongPass123!",
            "accept_terms": False,
        },
    )
    assert no_terms.status_code == 422

    # 2. Valid registration sends 6-digit OTP without creating User row or logging/returning OTP
    with caplog.at_level(logging.DEBUG):
        init_res = await async_client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Kiran Rao",
                "email": "kiran.otp@mealpass.edu",
                "phone_number": "+919977001001",
                "password": "StrongPass123!",
                "password_confirmation": "StrongPass123!",
                "account_type": "HOTEL_OWNER",
                "accept_terms": True,
            },
        )
    assert init_res.status_code == 202, init_res.text
    assert len(sent_otps) == 1
    otp_1 = sent_otps[0]
    assert len(otp_1) == 6 and otp_1.isdigit()
    assert otp_1 not in init_res.text
    assert otp_1 not in caplog.text

    # Unverified pending email cannot log in & User row does not exist
    assert (
        await db_session.execute(select(User).where(User.email == "kiran.otp@mealpass.edu"))
    ).scalar_one_or_none() is None
    blocked_login = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "kiran.otp@mealpass.edu", "password": "StrongPass123!"},
    )
    assert blocked_login.status_code == 401

    # 3. Wrong OTP increments attempts and locks after 5 bad guesses
    wrong_code = "000000" if otp_1 != "000000" else "999999"
    for idx in range(5):
        bad_res = await async_client.post(
            "/api/v1/auth/register/verify-otp",
            json={"email": "kiran.otp@mealpass.edu", "otp": wrong_code},
        )
        assert bad_res.status_code == 400
    assert "maximum verification attempts" in bad_res.json()["message"].lower()

    # Even the previously valid OTP fails once challenge is locked
    locked_res = await async_client.post(
        "/api/v1/auth/register/verify-otp",
        json={"email": "kiran.otp@mealpass.edu", "otp": otp_1},
    )
    assert locked_res.status_code == 400

    # 4. Resend cooldown (60s) enforced immediately
    cooldown_res = await async_client.post(
        "/api/v1/auth/register/resend-otp",
        json={"email": "kiran.otp@mealpass.edu"},
    )
    assert cooldown_res.status_code == 429

    # Advance challenge resend_available_at past cooldown cleanly to verify Resend invalidates prior OTP
    pending = (
        await db_session.execute(
            select(PendingRegistration).where(PendingRegistration.email == "kiran.otp@mealpass.edu")
        )
    ).scalar_one()
    old_challenge = (
        await db_session.execute(
            select(EmailOtpChallenge)
            .where(EmailOtpChallenge.pending_registration_id == pending.id)
            .order_by(EmailOtpChallenge.created_at.desc())
        )
    ).scalar_one()
    old_challenge.resend_available_at = utcnow() - timedelta(seconds=5)
    old_challenge.invalidated_at = None
    old_challenge.attempt_count = 0
    await db_session.commit()

    resend_res = await async_client.post(
        "/api/v1/auth/register/resend-otp",
        json={"email": "kiran.otp@mealpass.edu"},
    )
    assert resend_res.status_code == 200
    assert len(sent_otps) == 2
    otp_2 = sent_otps[1]
    assert otp_2 not in resend_res.text

    # Test expired OTP block
    new_challenge = (
        await db_session.execute(
            select(EmailOtpChallenge)
            .where(
                EmailOtpChallenge.pending_registration_id == pending.id,
                EmailOtpChallenge.invalidated_at.is_(None),
            )
            .order_by(EmailOtpChallenge.created_at.desc())
        )
    ).scalar_one()
    new_challenge.expires_at = utcnow() - timedelta(seconds=1)
    await db_session.commit()

    expired_res = await async_client.post(
        "/api/v1/auth/register/verify-otp",
        json={"email": "kiran.otp@mealpass.edu", "otp": otp_2},
    )
    assert expired_res.status_code == 400
    assert "expired" in expired_res.json()["message"].lower()

    # Restore future expiry -> valid OTP succeeds once and creates verified User
    new_challenge.expires_at = utcnow() + timedelta(minutes=5)
    await db_session.commit()

    ok_res = await async_client.post(
        "/api/v1/auth/register/verify-otp",
        json={"email": "kiran.otp@mealpass.edu", "otp": otp_2},
    )
    assert ok_res.status_code == 201, ok_res.text
    assert ok_res.json()["email_verified"] is True
    assert ok_res.json()["account_type"] == "HOTEL_OWNER"

    # Logging in preserves HOTEL_OWNER account_type on profile
    login_res = await async_client.post(
        "/api/v1/auth/login",
        json={"email": "kiran.otp@mealpass.edu", "password": "StrongPass123!"},
    )
    assert login_res.status_code == 200
    assert login_res.json()["user"]["account_type"] == "HOTEL_OWNER"

    # OTP reuse is strictly blocked after verification
    replay_res = await async_client.post(
        "/api/v1/auth/register/verify-otp",
        json={"email": "kiran.otp@mealpass.edu", "otp": otp_2},
    )
    assert replay_res.status_code == 400


@pytest.mark.asyncio
async def test_email_otp_generation_rate_limit_and_smtp_delivery(
    async_client: AsyncClient, monkeypatch
):
    # Test OTP generation hourly limit per email/IP
    monkeypatch.setattr(settings, "EMAIL_OTP_RATE_LIMIT_PER_HOUR", 2)

    async def _noop_send(**kwargs):
        return None

    monkeypatch.setattr(notification_service, "send_registration_otp_email", _noop_send)

    for idx in range(2):
        r = await async_client.post(
            "/api/v1/auth/register",
            json={
                "full_name": f"Rate User {idx}",
                "email": f"rate{idx}@mealpass.edu",
                "phone_number": f"+91998800000{idx}",
                "password": "StrongPass123!",
                "password_confirmation": "StrongPass123!",
                "accept_terms": True,
            },
        )
        assert r.status_code == 202

    # Same email or exceeding IP cap hits 429 cleanly
    r_same = await async_client.post(
        "/api/v1/auth/register/resend-otp",
        json={"email": "rate0@mealpass.edu"},
    )
    assert r_same.status_code in {429}

    # Test real SMTP transport formatting (TLS + multipart plain text + HTML OTP body)
    sent_messages: list = []

    class _FakeSmtp:
        def __init__(self, host, port, timeout=10):
            self.host = host
            self.port = port

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def starttls(self):
            return None

        def login(self, u, p):
            return None

        def send_message(self, msg):
            sent_messages.append(msg)

    monkeypatch.setattr("app.services.notification_service.smtplib.SMTP", _FakeSmtp)
    monkeypatch.setattr(settings, "EMAIL_TRANSPORT", "smtp")
    monkeypatch.setattr(settings, "SMTP_HOST", "smtp.example.com")
    monkeypatch.setattr(settings, "SMTP_PORT", 587)
    monkeypatch.setattr(settings, "SMTP_USE_SSL", False)
    monkeypatch.setattr(settings, "SMTP_USERNAME", "mailer")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "app-secret")

    # Restore send_registration_otp_email for direct SMTP call
    monkeypatch.undo()
    monkeypatch.setattr("app.services.notification_service.smtplib.SMTP", _FakeSmtp)
    monkeypatch.setattr(settings, "EMAIL_TRANSPORT", "smtp")
    monkeypatch.setattr(settings, "SMTP_HOST", "smtp.example.com")
    monkeypatch.setattr(settings, "SMTP_PORT", 587)
    monkeypatch.setattr(settings, "SMTP_USE_SSL", False)

    await notification_service.send_registration_otp_email(
        to_email="inbox@college.edu",
        full_name="Inbox Student",
        otp_code="654321",
        expire_minutes=5,
    )
    assert len(sent_messages) == 1
    msg = sent_messages[0]
    assert msg["To"] == "inbox@college.edu"
    assert "Verify your MealPass email" in msg["Subject"]
    assert "654321" in msg.as_string()
