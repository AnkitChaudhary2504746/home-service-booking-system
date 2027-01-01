"""Words that customers read in more than one place: on the booking page and on WhatsApp."""

from typing import Protocol

# Until which hour each part of the day lasts.
PARTS_OF_DAY = {"Morning": 12, "Afternoon": 17, "Evening": 24}
# The same words as on the admin page, so that both sides talk about the same thing.
STATUS = {
    "pending": "Pending",
    "confirmed": "Confirmed",
    "assigned": "Confirmed",
    "in_progress": "In progress",
    "completed": "Completed",
    "cancelled": "Cancelled",
}
ENDED = {"completed", "cancelled"}
CHOOSE_NEW_TIME = (
    "We are sorry: we can't come at this time any more. "
    "Please choose a new time that suits you, or cancel the visit."
)
NOBODY_LEFT = (
    "We are sorry: we can't come at this time any more, and we have nobody else for this service "
    "at the moment. You don't need to do anything: we will contact you. "
    "If you don't want to wait, you can cancel the visit."
)


class SomeBooking(Protocol):
    status: str
    needs_new_time: bool
    can_move: bool


def status_label(booking: SomeBooking) -> str:
    if booking.needs_new_time:
        return "New time needed" if booking.can_move else "On hold"
    return STATUS.get(booking.status, booking.status)


def sentence(message: str) -> str:
    """The backend's messages have no full stop."""
    return f"{message}.".replace("..", ".")
