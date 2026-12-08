from datetime import timedelta, timezone, tzinfo
from typing import Dict
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

_FALLBACK_TIMEZONES: Dict[str, tzinfo] = {
    "UTC": timezone.utc,
    "Etc/UTC": timezone.utc,
    "Asia/Kolkata": timezone(timedelta(hours=5, minutes=30), name="IST"),
    "Asia/Calcutta": timezone(timedelta(hours=5, minutes=30), name="IST"),
    "Asia/Dubai": timezone(timedelta(hours=4), name="GST"),
    "Asia/Singapore": timezone(timedelta(hours=8), name="SGT"),
    "Europe/London": timezone(timedelta(hours=0), name="GMT"),
    "America/New_York": timezone(timedelta(hours=-5), name="EST"),
    "America/Los_Angeles": timezone(timedelta(hours=-8), name="PST"),
}


def resolve_timezone(tz_name: str) -> tzinfo:
    """Resolve an IANA timezone name, falling back cleanly when system tzdata is unavailable."""
    cleaned = (tz_name or "Asia/Kolkata").strip()
    try:
        return ZoneInfo(cleaned)
    except ZoneInfoNotFoundError:
        if cleaned in _FALLBACK_TIMEZONES:
            return _FALLBACK_TIMEZONES[cleaned]
        raise


def is_supported_timezone(tz_name: str) -> bool:
    try:
        resolve_timezone(tz_name)
        return True
    except ZoneInfoNotFoundError:
        return False
