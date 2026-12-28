"""A visit as a calendar file (.ics), which phones and computers can open."""

from datetime import UTC, datetime

from customer_site.api import Booking


def create(booking: Booking, company: str) -> str:
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        f"PRODID:-//{_escape(company)}//Bookings//EN",
        "BEGIN:VEVENT",
        f"UID:{booking.reference}",
        f"DTSTAMP:{_moment(datetime.now(UTC))}",
        f"DTSTART:{_moment(booking.starts_at)}",
        f"DTEND:{_moment(booking.ends_at)}",
        f"SUMMARY:{_escape(f'{booking.service.name}, {company}')}",
        f"LOCATION:{_escape(booking.address)}",
        f"DESCRIPTION:{_escape(f'Booking ID: {booking.reference}')}",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    return "".join(f"{part}\r\n" for line in lines for part in _fold(line))


def _moment(value: datetime) -> str:
    return f"{value.astimezone(UTC):%Y%m%dT%H%M%SZ}"


def _escape(text: str) -> str:
    """Admins and customers typed these texts. None of them may start a new line of the file."""
    for character in "\\;,":
        text = text.replace(character, f"\\{character}")
    return "\\n".join(text.splitlines())


def _fold(line: str) -> list[str]:
    """The format allows 75 bytes in a line. Longer ones go on in the next, after a space."""
    parts, part = [], ""
    for character in line:
        if len((part + character).encode()) > 74:
            parts.append(part)
            part = " "
        part += character
    return [*parts, part]
