"""Small helpers shared by the tests."""

from datetime import UTC, date, datetime, timedelta

ADMIN = "/api/v1/admin"
ADMIN_EMAIL = "admin@example.com"
ADMIN_PASSWORD = "only-for-automated-tests"


def next_monday() -> date:
    """A Monday at least a week away, so no slot is ever in the past."""
    day = datetime.now(UTC).date() + timedelta(days=8)
    return day + timedelta(days=-day.weekday() % 7)


MONDAY = next_monday()
TUESDAY = MONDAY + timedelta(days=1)


def period(weekday, start, end):
    return {"weekday": weekday, "start_time": start, "end_time": end}
