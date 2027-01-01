"""What the AI can do: look something up, or open one of our screens for the customer.

It has no access to anything itself. A screen is a message with a list or buttons, and only the
customer can tap them. So the AI can start a booking, but never make, move or cancel one.
"""

import json
import re
from dataclasses import dataclass
from datetime import date, time
from typing import Any

from assistant.backend import Backend, NotFound, Service
from assistant.context import Context
from assistant.facts import Facts
from assistant.times import plain_clock
from customer_site.formatting import duration, long_day, money

BOOKING_ID = re.compile(r"BK-\d{4}-\d{5,10}")

SERVICE_ID = {"type": "integer", "description": "The id of the service, from list_services"}
DAY = {"type": "string", "description": "The day as YYYY-MM-DD"}
TIME = {"type": "string", "description": "The start time as HH:MM, with 24 hours. Needs a day"}
REFERENCE = {
    "type": "string",
    "description": "The Booking ID, such as BK-2026-00125. Leave it out if you do not know it",
}


def _tool(name: str, description: str, *required: str, **properties: dict) -> dict[str, Any]:
    parameters = {"type": "object", "properties": properties, "required": list(required)}
    if not required:
        del parameters["required"]
    return {
        "type": "function",
        "name": name,
        "description": description,
        "parameters": parameters,
    }


TOOLS = [
    # Look something up. The result goes to the AI.
    _tool(
        "list_services",
        "Looks up all home services that the company offers now, with ids, descriptions, prices "
        "and how long a visit takes. Use it for questions about services and prices, and to find "
        "the service that solves a problem.",
    ),
    _tool(
        "get_free_times",
        "Looks up the free start times of one service on one day. Use it only for questions. If "
        "the customer wants to book, use book_visit instead.",
        "service_id",
        "day",
        service_id=SERVICE_ID,
        day=DAY,
    ),
    # Open a screen. The customer sees it, and the AI writes nothing.
    _tool(
        "show_services",
        "Shows the customer a list of all services to choose from. Use it if they ask what you "
        "offer, or want to book but have not said what.",
    ),
    _tool(
        "book_visit",
        "Starts or continues a booking: shows the free days, the free times, or what is still "
        "missing. Use it if the customer wants to book a service, agrees to your recommendation, "
        "or names another day or time. Add everything they have already said.",
        "service_id",
        service_id=SERVICE_ID,
        day=DAY,
        time=TIME,
        problem={
            "type": "string",
            "description": "What is wrong at home, in the customer's own words, if they said it",
        },
    ),
    _tool(
        "show_bookings",
        "Shows the customer's own bookings, or one of them. Use it for every question about a "
        "booking: when it is, who comes, its status.",
        booking_id=REFERENCE,
    ),
    _tool(
        "move_booking",
        "Shows free times to move a booking to. Use it if the customer wants another day or time "
        "for a visit that is already booked.",
        booking_id=REFERENCE,
        day=DAY,
        time=TIME,
    ),
    _tool(
        "cancel_booking",
        "Asks the customer to confirm that a booking is cancelled.",
        booking_id=REFERENCE,
    ),
    _tool(
        "show_my_details", "Shows the customer's name, mobile number and address to change them."
    ),
    _tool("log_in", "Starts the login with a code sent by email."),
    _tool("send_code_again", "Sends a new login code. Use it if the customer says none arrived."),
    _tool("log_out", "Ends the login of this customer. Use it only if they ask for it."),
    _tool("show_menu", "Shows what the customer can do here. Use it for greetings and if unsure."),
    _tool(
        "show_contact", "Shows how to reach the company. Use it if they want to talk to a person."
    ),
]
SCREENS = {
    "show_services": "services|0",
    "show_my_details": "details",
    "log_in": "login",
    "send_code_again": "again",
    "log_out": "logout",
    "show_menu": "menu",
    "show_contact": "contact",
}


@dataclass(frozen=True)
class Show:
    """The AI wants the customer to see one of our screens."""

    action: str


class Mistake(Exception):
    """Of the AI. It is explained to it, so that it can correct it."""


class Toolbox:
    """Runs the tools for one message, and notes in `facts` what the backend said."""

    def __init__(self, context: Context) -> None:
        self._backend: Backend = context.backend
        self._business = context.business
        self._chat = context.chat
        self.facts = Facts(currency=context.business.currency)
        self.services: list[Service] = []  # the ones that the AI has looked up

    def run(self, name: str, arguments: dict[str, Any] | None) -> str | Show:
        """The result as JSON, or the screen to show."""
        given = arguments or {}
        try:
            result = self._run(name, given)
        except Mistake as exc:
            result = {"error": str(exc)}
        return result if isinstance(result, Show) else json.dumps(result, ensure_ascii=False)

    def _run(self, name: str, given: dict[str, Any]) -> dict[str, Any] | Show:
        match name:
            case "list_services":
                return self._list_services()
            case "get_free_times":
                return self._get_free_times(given)
            case "book_visit":
                return self._book_visit(given)
            case "show_bookings":
                return self._open("booking", "see", given)
            case "move_booking":
                return self._open("move", "move", given)
            case "cancel_booking":
                return self._open("cancel", "cancel", given)
        if name in SCREENS:
            return Show(SCREENS[name])
        raise Mistake(f"There is no tool called {name}")

    # Look something up

    def _list_services(self) -> dict[str, Any]:
        self.services = self._backend.list_services()
        self.facts.prices |= {service.price for service in self.services}
        return {
            "services": [
                {
                    "id": service.id,
                    "name": service.name,
                    "category": service.category.name,
                    "description": service.description,
                    "price": money(service.price, self._business.currency),
                    "length_of_visit": duration(service.duration_minutes),
                }
                for service in self.services
            ]
        }

    def _get_free_times(self, given: dict[str, Any]) -> dict[str, Any]:
        service, day = self._read_service(given), self._read_day(given)
        if day is None:
            raise Mistake("day is missing")
        times = self._backend.list_free_times(service.id, day)
        self.services = [service]
        self.facts.prices.add(service.price)
        self.facts.times |= {(moment.hour, moment.minute) for moment in times}
        self.facts.knows_times = True
        return {
            "service": service.name,
            "price": money(service.price, self._business.currency),
            "day": f"{long_day(day)} {day.year}",
            "free_start_times": [plain_clock(moment) for moment in times],
        }

    # Open a screen

    def _book_visit(self, given: dict[str, Any]) -> Show:
        service = self._read_service(given)
        when = self._read_when(given)
        visit = self._chat.visit
        goes_on = visit is not None and visit.service.id == service.id
        if problem := str(given.get("problem") or "").strip()[:2000]:
            self._chat.problem = (service.id, problem)
            if goes_on:
                visit.problem, visit.key = problem, ""
        if goes_on and visit.starts_at and not when:
            return Show("visit")  # The service and the time are chosen. Ask for the rest.
        return Show(f"book|{service.id}{when}")

    def _open(self, verb: str, want: str, given: dict[str, Any]) -> Show:
        when = self._read_when(given) if verb == "move" else ""
        reference = str(given.get("booking_id") or "").strip().upper()
        if not reference:
            return Show(f"bookings|upcoming|0|{want}")
        if not BOOKING_ID.fullmatch(reference):
            raise Mistake(
                "A Booking ID looks like BK-2026-00125. Leave it out if you do not know it"
            )
        return Show(f"{verb}|{reference}{when}")

    # What the AI has filled in

    def _read_service(self, given: dict[str, Any]) -> Service:
        try:
            return self._backend.get_service(int(given["service_id"]))
        except (KeyError, TypeError, ValueError):
            raise Mistake("service_id must be a whole number") from None
        except NotFound:
            raise Mistake("There is no such service. Take the id from list_services") from None

    def _read_day(self, given: dict[str, Any]) -> date | None:
        if not given.get("day"):
            return None
        try:
            day = date.fromisoformat(given["day"])
        except (TypeError, ValueError):
            raise Mistake("day must be YYYY-MM-DD") from None
        first, last = self._business.today, self._business.last_day
        if not first <= day <= last:
            raise Mistake(f"Visits are possible from {first} to {last}")
        return day

    def _read_when(self, given: dict[str, Any]) -> str:
        """The day and the time as the last part of an action."""
        day = self._read_day(given)
        if not given.get("time"):
            return f"|day|{day}" if day else ""
        if day is None:
            raise Mistake("time needs a day")
        try:
            clock = time.fromisoformat(given["time"])
        except (TypeError, ValueError):
            raise Mistake("time must be HH:MM, such as 14:30") from None
        return f"|time|{day}T{clock:%H:%M}"
