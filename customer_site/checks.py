"""What is wrong with what a customer typed, in the customer's words.

The backend checks everything again and has the last word. These checks only say it sooner.
"""

import re
from typing import Protocol

CODE_DIGITS = 6
EMAIL = re.compile(r"[^\s@]+@[^\s@.]+(\.[^\s@.]+)*\.[^\s@.]{2,}")

WRONG_EMAIL = "Please enter a valid email address, such as you@example.com."
WRONG_CODE = f"The code has {CODE_DIGITS} digits. You find it in the email."
TOO_LONG = "This is too long. Please shorten it."
LONGEST = {"name": 100, "address": 500, "issue_description": 2000}


class Business(Protocol):
    """The settings that say what a mobile number looks like."""

    country_code: str
    mobile_digits: int


def is_email(text: str) -> bool:
    return EMAIL.fullmatch(text.strip()) is not None


def find_problem(name: str, text: str, business: Business) -> str | None:
    """`name` is the name of the field, `text` what is in it."""
    text = text.strip()
    if len(text) > LONGEST.get(name, 100):
        return TOO_LONG
    match name:
        case "name":
            letters = sum(character.isalpha() for character in text)
            is_right = letters >= 2 and not any(character.isdigit() for character in text)
        case "mobile_number":
            digits = mobile_digits(text, business)
            is_right = len(digits) == business.mobile_digits
        case "address":
            is_right = len(text) >= 5
        case _:
            is_right = bool(text)
    return None if is_right else hint(name, business)


def hint(name: str, business: Business) -> str:
    """What the field needs."""
    return {
        "name": "Please enter your full name, with letters only.",
        "mobile_number": f"Please enter the {business.mobile_digits} digits "
        f"after {business.country_code}.",
        "address": "Please enter the full address.",
        "issue_description": "Please tell us in a few words what is wrong.",
    }[name]


def mobile_digits(number: str, business: Business) -> str:
    """The digits after the country code. Also understands a pasted "+91 98765-43210", and the
    zero that people dial before a number inside the country."""
    digits = re.sub(r"\D", "", number)
    code = business.country_code.removeprefix("+")
    is_longer = len(digits) > business.mobile_digits and digits.startswith(code)
    has_code = number.strip().startswith(business.country_code) or is_longer
    if has_code:
        return digits.removeprefix(code)
    has_zero = len(digits) == business.mobile_digits + 1 and digits.startswith("0")
    return digits[1:] if has_zero else digits


def full_mobile(number: str, business: Business) -> str:
    """The whole number, the way the backend saves it."""
    digits = mobile_digits(number, business)
    return f"{business.country_code}{digits}" if digits else ""
