"""The one clock the CRM reads.

Everything written after the campaign code (contacts, bookings, conversations, calls) asks
here for "now", so the tests can freeze it in one place (tests/conftest.py sets `_frozen`).
The campaign code keeps its own `ToolContext.now_local`; nothing here changes that.
"""

from __future__ import annotations

from datetime import datetime, timezone

_frozen: datetime | None = None


def now_utc() -> datetime:
    """Timezone-aware UTC now, or the frozen instant under test."""
    if _frozen is not None:
        return _frozen.astimezone(timezone.utc)
    return datetime.now(timezone.utc)


def iso(value: datetime | str | None) -> str | None:
    """A timestamp as a UTC ISO-8601 string, the one format the CRM stores and returns."""
    if value is None:
        return None
    if isinstance(value, str):
        value = parse(value)
    if value.tzinfo is None:
        raise ValueError(f"naive datetime {value!r}: the CRM only stores aware times")
    return value.astimezone(timezone.utc).isoformat()


def parse(value: str | datetime) -> datetime:
    """Parse an ISO timestamp (with offset) into an aware datetime."""
    if isinstance(value, datetime):
        return value
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError(f"timestamp without an offset: {value!r}")
    return dt
