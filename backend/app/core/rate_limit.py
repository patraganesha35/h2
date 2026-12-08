import time
from collections import defaultdict, deque
from threading import Lock
from typing import Deque, Dict

from fastapi import HTTPException, Request, status


class SlidingWindowRateLimiter:
    """Thread-safe sliding-window in-memory rate limiter for scan, check-in, and auth endpoints."""

    def __init__(self) -> None:
        self._buckets: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, key: str, *, limit: int, window_seconds: int = 60, detail: str | None = None) -> None:
        if limit <= 0:
            return
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            q = self._buckets[key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= limit:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=detail
                    or "Too many requests from this client. Please wait a moment and try again.",
                )
            q.append(now)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


scan_rate_limiter = SlidingWindowRateLimiter()
auth_rate_limiter = SlidingWindowRateLimiter()
otp_rate_limiter = SlidingWindowRateLimiter()


def enforce_scan_rate_limit(request: Request, *, scope: str, user_id: str, limit: int) -> None:
    client_ip = request.client.host if request.client else "unknown"
    scan_rate_limiter.check(
        f"{scope}:{user_id}:{client_ip}",
        limit=limit,
        window_seconds=60,
        detail="Too many QR scan or check-in requests. Please wait a moment and try again.",
    )


def enforce_auth_rate_limit(request: Request, *, scope: str, identifier: str, limit: int) -> None:
    client_ip = request.client.host if request.client else "unknown"
    clean_id = identifier.strip().lower()[:120]
    auth_rate_limiter.check(
        f"{scope}:{clean_id}:{client_ip}",
        limit=limit,
        window_seconds=60,
        detail="Too many authentication attempts. Please wait a minute before retrying.",
    )


def enforce_otp_generation_rate_limit(request: Request, *, email: str, limit_per_hour: int) -> None:
    client_ip = request.client.host if request.client else "unknown"
    clean_email = email.strip().lower()[:120]
    # Limit OTP generation independently per email and per client IP address
    otp_rate_limiter.check(
        f"otp_email:{clean_email}",
        limit=limit_per_hour,
        window_seconds=3600,
        detail="Too many verification code requests for this email. Please wait before trying again.",
    )
    otp_rate_limiter.check(
        f"otp_ip:{client_ip}",
        limit=max(limit_per_hour * 2, limit_per_hour),
        window_seconds=3600,
        detail="Too many verification code requests from this IP address. Please wait before trying again.",
    )
