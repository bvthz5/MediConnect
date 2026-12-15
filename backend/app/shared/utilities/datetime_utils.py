"""UTC datetime and hospital timezone conversion utilities.

Database Design v2.0 mandates:
- All database timestamps are stored in UTC (DATETIME2(3)).
- Working hours use local hospital TIME(0) with timezone defined in HospitalConfiguration.
"""

from datetime import UTC, datetime
from zoneinfo import ZoneInfo


def utc_now() -> datetime:
    """Return timezone-aware current UTC datetime."""
    return datetime.now(UTC)


def to_hospital_timezone(dt: datetime, tz_name: str = "Asia/Kolkata") -> datetime:
    """Convert a UTC or aware datetime into the configured hospital timezone."""
    aware = dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt
    return aware.astimezone(ZoneInfo(tz_name))
