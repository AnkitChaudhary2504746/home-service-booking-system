"""Checks an answer before the customer gets it: no price, time or Booking ID may be invented.

The AI is told to use only what the tools return. This makes sure of it: every price and time in an
answer must have come from our backend, for this very message.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from decimal import Decimal

from babel.numbers import get_currency_symbol

# Other ways to write a currency.
ALSO_WRITTEN = {"INR": ("Rs.", "Rs", "rupees", "rupee", "रुपये", "रुपए", "रु", "રૂપિયા", "રૂ")}
NUMBER = r"\d[\d,]*(?:\.\d+)?"
TIME = re.compile(
    # "10 am", "10:30 AM", "10.30 p.m."
    r"(?<![\d:.])(\d{1,2})(?:[:.](\d{2}))?\s*([ap])\.?\s?m\b"
    # "14:30"
    r"|(?<![\d:.])(\d{1,2}):(\d{2})(?!\d)",
    re.IGNORECASE,
)
BOOKING_ID = re.compile(r"\bBK-\d+(?:-\d+)?", re.IGNORECASE)

Clock = tuple[int, int]


@dataclass
class Facts:
    """What our backend said while one message was being answered."""

    currency: str
    prices: set[Decimal] = field(default_factory=set)
    times: set[Clock] = field(default_factory=set)
    knows_times: bool = False  # Free times were looked up, even if there were none.


def find_invented(answer: str, question: str, facts: Facts) -> list[str]:
    """Everything in the answer that our backend did not say, as it is written there.

    What the customer wrote may be repeated ("₹300 is not right"), but only after looking it up.
    """
    prices, times = set(facts.prices), set(facts.times)
    if facts.prices:
        prices |= {price for _, price in _prices(question, facts.currency)}
    if facts.knows_times:
        times |= {time for _, options in _times(question) for time in options}
    ids = {found.upper() for found in BOOKING_ID.findall(question)}
    return [
        *(text for text, price in _prices(answer, facts.currency) if price not in prices),
        *(text for text, options in _times(answer) if not times.intersection(options)),
        *(found for found in BOOKING_ID.findall(answer) if found.upper() not in ids),
    ]


def _prices(text: str, currency: str) -> Iterator[tuple[str, Decimal]]:
    symbol = get_currency_symbol(currency, "en_IN")
    signs = "|".join(
        re.escape(sign) for sign in (symbol, currency, *ALSO_WRITTEN.get(currency, ()))
    )
    pattern = rf"(?:{signs})\s*({NUMBER})|({NUMBER})\s*(?:{signs})"
    for match in re.finditer(pattern, text, re.IGNORECASE):
        number = match[1] or match[2]
        yield match[0], Decimal(number.replace(",", ""))


def _times(text: str) -> Iterator[tuple[str, set[Clock]]]:
    """Each time with what it can mean: "10:00" can be the morning or the evening."""
    for match in TIME.finditer(text):
        hour, minute = int(match[1] or match[4]), int(match[2] or match[5] or 0)
        if hour > 23 or minute > 59:
            continue
        if match[3]:
            afternoon = match[3].lower() == "p"
            yield match[0], {(hour % 12 + 12 * afternoon, minute)}
        else:
            yield match[0], {(hour, minute), ((hour + 12) % 24, minute)}
