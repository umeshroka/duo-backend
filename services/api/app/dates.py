"""Dates in answers, written the way the Express app writes them."""

from datetime import datetime, timezone


def js_date(value: datetime) -> str:
    """A date as JavaScript writes it in JSON: UTC, milliseconds, ending in Z."""
    utc = value.astimezone(timezone.utc)
    return utc.strftime("%Y-%m-%dT%H:%M:%S.") + f"{utc.microsecond // 1000:03d}Z"
