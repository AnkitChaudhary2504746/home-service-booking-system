"""A booked visit as a text, like the job ticket on the booking page."""

from assistant.backend import Booking, Business
from assistant.replies import one_line
from assistant.times import day_and_clock
from customer_site.formatting import duration, money
from customer_site.wording import status_label


def describe(booking: Booking, business: Business) -> str:
    lines = [
        f"*{booking.service.name}*",
        day_and_clock(booking.starts_at),
        f"Booking ID: *{booking.reference}*",
        f"Status: {status_label(booking)}",
        f"Takes about: {duration(booking.ends_at - booking.starts_at)}",
        f"Price: {money(booking.price, business.currency)}",
    ]
    if booking.provider_name and booking.status != "cancelled":
        lines.append(f"Provider: {booking.provider_name}")
    lines.append(f"Address: {one_line(booking.address)}")
    lines.append(f"Problem: {one_line(booking.issue_description)}")
    return "\n".join(lines)


def describe_briefly(booking: Booking) -> str:
    """Without anything about the customer, so that the AI may know it."""
    return (
        f"{booking.reference}: {booking.service.name}, {day_and_clock(booking.starts_at)}, "
        f"{status_label(booking).lower()}"
    )
