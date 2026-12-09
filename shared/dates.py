"""One application calendar for runtime dates and publication timestamps."""

import os
from datetime import date, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def research_timezone() -> ZoneInfo:
    """Read the shared IANA timezone without silently falling back on errors."""
    try:
        return ZoneInfo(os.getenv("RESEARCH_TIMEZONE", "America/Los_Angeles"))
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError(
            "RESEARCH_TIMEZONE must name an available IANA timezone."
        ) from exc


def research_today() -> date:
    """Use the research calendar rather than the machine's local date."""
    return datetime.now(research_timezone()).date()


def publication_date(value: str | date | datetime | None) -> date | None:
    """Convert aware instants before dropping time; preserve date-only values.

    A timestamp without an offset is ambiguous. Reject it instead of guessing
    UTC or local time. A genuine calendar date does not represent an instant.
    """
    if value is None:
        return None
    if isinstance(value, str):
        try:
            return date.fromisoformat(value)
        except ValueError:
            value = datetime.fromisoformat(value)
    if isinstance(value, datetime):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Publication timestamps must include a timezone offset.")
        return value.astimezone(research_timezone()).date()
    if isinstance(value, date):
        return value
    raise ValueError(
        "Publication dates must be ISO dates or timezone-aware timestamps."
    )
