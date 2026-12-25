"""Filling in email templates. Plain Python: no database and no HTTP."""

import re
from collections.abc import Mapping

from app.modules.notifications.models import EmailKind

_BOOKING_PLACEHOLDERS = (
    "company",
    "customer_name",
    "booking_id",
    "service",
    "provider",
    "date",
    "time",
    "address",
    "price",
    "currency",
    "status",
)

# What an admin may use in each kind of email.
PLACEHOLDERS: dict[EmailKind, tuple[str, ...]] = {
    EmailKind.BOOKING_CREATED: _BOOKING_PLACEHOLDERS,
    EmailKind.BOOKING_RESCHEDULED: _BOOKING_PLACEHOLDERS,
    EmailKind.BOOKING_CANCELLED: _BOOKING_PLACEHOLDERS,
    EmailKind.BOOKING_STATUS_CHANGED: _BOOKING_PLACEHOLDERS,
    EmailKind.BOOKING_NEW_TIME_NEEDED: _BOOKING_PLACEHOLDERS,
    EmailKind.BOOKING_TIME_STAYS: _BOOKING_PLACEHOLDERS,
    EmailKind.BOOKING_PROVIDER_CHANGED: _BOOKING_PLACEHOLDERS,
    EmailKind.ACCESS_CODE: ("company", "customer_name", "booking_id", "code", "valid_minutes"),
    EmailKind.LOGIN_CODE: ("company", "code", "valid_minutes"),
}

_PLACEHOLDER = re.compile(r"\{([^{}]*)\}")


def find_unknown_placeholders(kind: EmailKind, text: str) -> list[str]:
    return sorted(set(_PLACEHOLDER.findall(text)) - set(PLACEHOLDERS[kind]))


def fill_in(text: str, values: Mapping[str, str]) -> str:
    """Replace each {placeholder} once.

    The values come from customers, so text inside them is never treated as a placeholder.
    """
    return _PLACEHOLDER.sub(lambda match: values[match.group(1)], text)
