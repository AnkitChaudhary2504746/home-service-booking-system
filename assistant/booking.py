"""Booking a visit, in the same steps as on the booking page: the service, the time, the login, the
details, and a summary that the customer has to confirm."""

import secrets

from assistant.backend import Booking, NotFound, Refused, Service
from assistant.chats import Visit
from assistant.context import Context
from assistant.details import PERSON, PROBLEM, ask, find_missing, read
from assistant.replies import MAX_ROWS, Choice, Reply, one_line
from assistant.tickets import describe, describe_briefly
from assistant.times import NothingFree, TimePicker, day_and_clock, suggest
from customer_site import checks
from customer_site.formatting import duration, long_day, money
from customer_site.wording import sentence

WHICH_SERVICE = "What do you need?"
NOT_OFFERED = "This service is no longer offered. Please choose another one."
CHANGED = "This service was just changed. Nothing was booked. Please check your visit again."
OUTDATED = "This button does not work any more, so nothing was changed. You can start again here:"
MY_BOOKINGS = Choice("bookings|upcoming|0|see", "My bookings")
MENU = (Choice("services|0", "Book a visit"), MY_BOOKINGS, Choice("more", "More"))
# A title in a list is short. A longer name is written once more in the line below it.
LONGEST_TITLE = 24


def describe_choice(visit: Visit) -> str:
    return f"*{visit.service.name}*\n{day_and_clock(visit.starts_at)}"


def outdated() -> Reply:
    """Buttons stay in the chat for ever. Each one only works for what was shown with it."""
    return Reply(OUTDATED, MENU)


class BookVisit:
    """Nothing is saved until the customer has seen a summary and confirmed exactly this one."""

    def __init__(self, context: Context) -> None:
        self._context = context
        self._backend = context.backend
        self._business = context.business
        self._chat = context.chat
        self._login = context.login

    # 1. The service

    def show_services(self, start: int = 0) -> Reply:
        services = sorted(
            self._backend.list_services(),
            key=lambda service: (service.category.name.lower(), service.name.lower()),
        )
        if not services:
            return Reply("There is nothing to book at the moment. Please come back later.")
        left = services[start:] or services
        shown = left if len(left) <= MAX_ROWS else left[: MAX_ROWS - 1]
        choices = [
            Choice(f"book|{service.id}", service.name, self._about(service), service.category.name)
            for service in shown
        ]
        if len(shown) < len(left):
            following = len(services) - len(left) + len(shown)
            choices.append(Choice(f"services|{following}", "More services", section="More"))
        return Reply(
            WHICH_SERVICE,
            tuple(choices),
            menu="Choose a service",
            repeat=WHICH_SERVICE,
            note="(The services were shown in a list to choose from.)",
        )

    # 2. The time

    def choose(self, service_id: int, steps: list[str]) -> Reply:
        """The customer chose a service, and then a day or a time for it."""
        try:
            service = self._backend.get_service(service_id)
            visit = self._find_visit(service)
            picker = TimePicker(
                self._business,
                lambda first, limit: self._backend.list_free_days(service.id, first, limit),
                lambda day: self._backend.list_free_times(service.id, day),
                f"book|{service.id}",
            )
            picked = picker.pick(steps, self._headline(service, with_description=not steps))
        except NotFound:
            return self.show_services().after(NOT_OFFERED)
        except NothingFree:
            last_day = long_day(self._business.last_day)
            return Reply(
                f"We are sorry: *{service.name}* has no free times until {last_day}.",
                (Choice("services|0", "Other service"), Choice("contact", "Contact us")),
            )
        if isinstance(picked, Reply):
            return picked
        visit.service, visit.starts_at, visit.key = service, picked, ""
        reply = self.go_on()
        # A summary contains it anyway.
        return reply if reply.yes else reply.after(describe_choice(visit))

    # 3. The customer

    def go_on(self) -> Reply:
        """Ask for the next thing that is missing. When nothing is, show the summary."""
        visit = self._chat.visit
        if visit is None:
            return self.show_services()
        if visit.starts_at is None:
            return self.choose(visit.service.id, [])
        token = self._login.token
        if not visit.person:
            account = self._backend.get_account(token)
            visit.email = account.email
            visit.person = account.profile.model_dump() if account.profile else {}
        if missing := find_missing(visit.person, self._business):
            return ask(self._context, "visit", missing)
        if not visit.problem:
            return ask(self._context, "visit", PROBLEM)
        return self._summarize(visit)

    def take(self, field: str, text: str) -> Reply:
        """An answer that the customer typed."""
        visit = self._chat.visit
        if visit is None:
            return outdated()
        value, wrong = read(field, text, self._business)
        if wrong:
            return ask(self._context, "visit", field, wrong)
        visit.key = ""
        if field == PROBLEM:
            visit.problem = value
        else:
            visit.person[field] = value
        return self.go_on()

    def choose_change(self) -> Reply:
        visit = self._chat.visit
        if visit is None:
            return outdated()
        return Reply(
            "What do you want to change?",
            (
                Choice("services|0", "Service"),
                Choice(f"book|{visit.service.id}", "Day and time"),
                Choice("edit|name", "Name"),
                Choice("edit|mobile_number", "Mobile number"),
                Choice("edit|address", "Address"),
                Choice(f"edit|{PROBLEM}", "Problem"),
            ),
            menu="Choose",
            repeat="What do you want to change?",
        )

    def edit(self, field: str) -> Reply:
        """Only for this visit: it can be at somebody else's home."""
        return ask(self._context, "visit", field) if self._chat.visit else outdated()

    # 4. Confirm

    def confirm(self, key: str) -> Reply:
        visit = self._chat.visit
        if visit is None or not key or key != visit.key:
            return outdated()
        token = self._login.token
        try:
            # The customer agrees to the price in the summary, so it must still be the right one.
            service = self._backend.get_service(visit.service.id)
            if service != visit.service:
                visit.service = service
                return self._summarize(visit).after(CHANGED)
            form = {
                **visit.person,
                "service_id": service.id,
                PROBLEM: visit.problem,
                "starts_at": visit.starts_at.isoformat(),
            }
            booking = self._backend.create_booking(token, form, self._context.customer)
        except NotFound:
            return self.show_services().after(NOT_OFFERED)
        except Refused as exc:
            return self._explain(visit, exc)
        self._chat.visit = self._chat.problem = None
        return self._confirmation(booking, visit.email)

    # Helpers

    def _find_visit(self, service: Service) -> Visit:
        """The one they are booking. Another service keeps who they are, but not the problem."""
        visit = self._chat.visit
        if visit is None or visit.service.id != service.id:
            person, email = (visit.person, visit.email) if visit else ({}, "")
            visit = self._chat.visit = Visit(service, person=person, email=email)
        if not visit.problem and self._chat.problem and self._chat.problem[0] == service.id:
            visit.problem = self._chat.problem[1]
        return visit

    def _about(self, service: Service) -> str:
        parts = [
            service.name if len(service.name) > LONGEST_TITLE else "",
            money(service.price, self._business.currency),
            duration(service.duration_minutes),
            one_line(service.description),
        ]
        return " · ".join(part for part in parts if part)

    def _headline(self, service: Service, *, with_description: bool) -> str:
        price = money(service.price, self._business.currency)
        text = f"*{service.name}*\n{price}, takes about {duration(service.duration_minutes)}"
        return f"{text}\n{service.description}" if with_description else text

    def _summarize(self, visit: Visit) -> Reply:
        visit.key = secrets.token_hex(4)
        confirm, person = f"confirm|{visit.key}", visit.person
        when = day_and_clock(visit.starts_at)
        return Reply(
            "*Please check your visit*\n\n"
            f"{self._headline(visit.service, with_description=False)}\n"
            f"{when}\n\n"
            f"Name: {one_line(person['name'])}\n"
            f"Mobile number: {person['mobile_number']}\n"
            f"Address: {one_line(person['address'])}\n"
            f"Problem: {one_line(visit.problem)}\n\n"
            f"We send your Booking ID here and to {visit.email}.",
            (
                Choice(confirm, "Book this visit"),
                Choice("change", "Change something"),
                Choice("stop", "Do not book"),
            ),
            yes=confirm,
            no="stop",
            repeat="Do you want to book the visit that I have shown you?",
            note=f"(A summary was shown: {visit.service.name}, {when}. It is not booked yet. The "
            "customer has to tap a button to book it.)",
        )

    def _explain(self, visit: Visit, exc: Refused) -> Reply:
        """Why the backend did not book it, and what the customer can do."""
        if exc.suggested_times:
            visit.starts_at, visit.key = None, ""
            return suggest(exc.suggested_times, f"book|{visit.service.id}")
        for field in (*PERSON, PROBLEM):
            if field in exc.fields:
                hint = checks.hint(field, self._business)
                return ask(self._context, "visit", field, hint)
        return Reply(
            sentence(str(exc)),
            (Choice(f"book|{visit.service.id}", "Choose another time"), MY_BOOKINGS),
        )

    def _confirmation(self, booking: Booking, email: str) -> Reply:
        notice = self._business.customer_change_notice_minutes
        until = f"until {duration(notice)} before it starts" if notice else "until it starts"
        return Reply(
            f"✅ *Your visit is confirmed.*\n\n{describe(booking, self._business)}\n\n"
            f"We also sent the Booking ID and all details to {email}. Plans change? You can move "
            f"or cancel the visit here, {until}.",
            (MY_BOOKINGS, Choice("services|0", "Book another visit")),
            note=f"(The visit was booked. {describe_briefly(booking)})",
        )
