import hashlib
import hmac
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional, Tuple

import jwt
from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.config import settings

# Explicit Argon2id configuration (OWASP-aligned baseline)
_password_hasher = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=4,
    hash_len=32,
    salt_len=16,
    type=Type.ID,
)

# Pre-computed Argon2id hash used to equalize timing when an email is unknown
_DUMMY_HASH = _password_hasher.hash("MealPassDummyTimingGuard!123")

_PHONE_CLEAN_RE = re.compile(r"[\s\-().]+")
_PHONE_VALID_RE = re.compile(r"^\+?\d{10,15}$")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def ensure_utc(dt: datetime) -> datetime:
    """Normalize naive datetimes (e.g. SQLite) to UTC-aware datetimes."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _password_hasher.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against an Argon2id hash."""
    try:
        return _password_hasher.verify(hashed_password, plain_password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def verify_dummy_password(plain_password: str) -> None:
    """Run Argon2id verification against a dummy hash to mitigate timing enumeration."""
    verify_password(plain_password, _DUMMY_HASH)


def password_needs_rehash(hashed_password: str) -> bool:
    return _password_hasher.check_needs_rehash(hashed_password)


def normalize_email(email: str) -> str:
    return email.strip().lower()


def normalize_phone(phone: str) -> str:
    """Strip common formatting characters and validate E.164-like digit length."""
    cleaned = _PHONE_CLEAN_RE.sub("", phone.strip())
    if not _PHONE_VALID_RE.match(cleaned):
        raise ValueError("Phone number must contain 10 to 15 digits (optional leading +)")
    return cleaned


def validate_password_strength(password: str) -> str:
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters long")
    if len(password) > 128:
        raise ValueError("Password must not exceed 128 characters")
    if not any(c.isalpha() for c in password) or not any(c.isdigit() for c in password):
        raise ValueError("Password must include at least one letter and one number")
    return password


def generate_opaque_token(nbytes: int = 48) -> str:
    return secrets.token_urlsafe(nbytes)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_numeric_otp(length: int = 6) -> str:
    """Generate a cryptographically random numeric OTP using Python's secrets module."""
    upper = 10 ** length
    return f"{secrets.randbelow(upper):0{length}d}"


def generate_otp_salt() -> str:
    return secrets.token_hex(16)


def hash_otp(otp: str, *, email: str, salt: str) -> str:
    """Compute keyed HMAC-SHA256 hash of a numeric OTP (never stores or logs plaintext OTP)."""
    normalized = normalize_email(email)
    message = f"{normalized}:{salt}:{otp.strip()}".encode("utf-8")
    return hmac.new(settings.SECRET_KEY.encode("utf-8"), message, hashlib.sha256).hexdigest()


def verify_otp_hash(otp: str, *, email: str, salt: str, expected_hash: str) -> bool:
    computed = hash_otp(otp, email=email, salt=salt)
    return hmac.compare_digest(computed, expected_hash)


def mask_email(email: str) -> str:
    """Mask local part of an email address for UI display (e.g. a****v@gmail.com)."""
    clean = normalize_email(email)
    if "@" not in clean:
        return "***"
    local, domain = clean.split("@", 1)
    if len(local) <= 1:
        masked_local = "*"
    elif len(local) == 2:
        masked_local = f"{local[0]}*"
    else:
        masked_local = f"{local[0]}{'*' * min(5, len(local) - 2)}{local[-1]}"
    return f"{masked_local}@{domain}"


def verify_csrf_token(cookie_token: Optional[str], header_token: Optional[str]) -> bool:
    if not cookie_token or not header_token:
        return False
    return hmac.compare_digest(cookie_token, header_token)


def create_access_token(
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    is_superuser: bool,
    expires_delta: Optional[timedelta] = None,
) -> Tuple[str, datetime]:
    now = utcnow()
    delta = expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    expires_at = now + delta
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "sid": str(session_id),
        "jti": str(uuid.uuid4()),
        "type": "access",
        "is_superuser": is_superuser,
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    token = jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return token, expires_at


def decode_access_token(token: str) -> dict[str, Any]:
    payload = jwt.decode(
        token,
        settings.SECRET_KEY,
        algorithms=[settings.JWT_ALGORITHM],
        options={"require": ["sub", "sid", "exp", "type"]},
    )
    if payload.get("type") != "access":
        raise jwt.InvalidTokenError("Invalid token type")
    return payload
