from datetime import datetime, timedelta
from decimal import Decimal

import pytest

from customer_site.formatting import clock, day_and_time, duration, money, plain


@pytest.mark.parametrize(
    ("amount", "currency", "written"),
    [
        ("499.00", "INR", "₹499"),
        ("123456.50", "INR", "₹1,23,456.50"),
        ("20", "USD", "$20"),
        ("499", "AED", "AED\N{NO-BREAK SPACE}499"),
    ],
)
def test_money(amount, currency, written):
    assert money(Decimal(amount), currency) == written


@pytest.mark.parametrize(
    ("length", "written"),
    [(45, "45 min"), (60, "1 hour"), (150, "2 hours 30 min"), (timedelta(days=2), "2 days")],
)
def test_duration(length, written):
    assert duration(length) == written


def test_times():
    assert clock(datetime(2027, 1, 4, 9, 5)) == "9:05\N{NO-BREAK SPACE}AM"
    assert clock(datetime(2027, 1, 4, 0, 0)) == "12:00\N{NO-BREAK SPACE}AM"
    assert day_and_time(datetime(2027, 1, 4, 14, 30)) == "Mon 4 Jan, 2:30\N{NO-BREAK SPACE}PM"


def test_names_cannot_become_formatting():
    assert plain("*A/C* $5") == r"\*A/C\* \$5"
