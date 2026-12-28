"""How prices, times and texts are written on the page."""

import re
from datetime import date, datetime, timedelta
from decimal import Decimal

from babel.numbers import format_currency, get_currency_symbol


def money(amount: Decimal, currency: str) -> str:
    """ "₹499" or "₹499.50": decimals only when they say something."""
    digits = "#,##,##0" if amount == amount.to_integral_value() else "#,##,##0.00"
    # Currencies without a sign of their own need a space: "AED 499".
    space = "\N{NO-BREAK SPACE}" if get_currency_symbol(currency, "en_IN") == currency else ""
    pattern = f"¤{space}{digits}"
    return format_currency(amount, currency, pattern, locale="en_IN", currency_digits=False)


def duration(length: timedelta | int) -> str:
    """ "1 hour 30 min", from a time span or a number of minutes."""
    minutes = length if isinstance(length, int) else int(length.total_seconds() // 60)
    days, minutes = divmod(minutes, 24 * 60)
    hours, minutes = divmod(minutes, 60)
    parts = [
        f"{days} day{'s' * (days != 1)}" if days else "",
        f"{hours} hour{'s' * (hours != 1)}" if hours else "",
        f"{minutes} min" if minutes else "",
    ]
    return " ".join(part for part in parts if part)


def short_day(day: date) -> str:
    return f"{day:%a} {day.day} {day:%b}"


def long_day(day: date) -> str:
    return f"{day:%A}, {day.day} {day:%B}"


def clock(moment: datetime) -> str:
    """ "10:00 AM", never broken into two lines."""
    return f"{moment:%I:%M\N{NO-BREAK SPACE}%p}".lstrip("0")


def day_and_time(moment: datetime) -> str:
    return f"{short_day(moment)}, {clock(moment)}"


def plain(text: str) -> str:
    """Labels understand Markdown. Names typed by an admin must not turn into formatting."""
    return re.sub(r"([\\`*_{}\[\]()#+\-.!|~$:<>])", r"\\\1", text)
