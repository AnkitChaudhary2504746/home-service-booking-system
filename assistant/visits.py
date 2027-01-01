"""The customer's own bookings: see them, move them, cancel them."""

import secrets

from assistant.backend import Booking, NotFound, Refused
from assistant.booking import MY_BOOKINGS, outdated
from assistant.chats import Change
from assistant.context import Context
from assistant.replies import Choice, Reply, one_line
from assistant.tickets import describe, describe_briefly
from assistant.times import NothingFree, TimePicker, day_and_clock, suggest
from customer_site.formatting import day_and_time, duration
from customer_site.wording import (
    CHOOSE_NEW_TIME,
    ENDED,
    NOBODY_LEFT,
    sentence,
    status_label,
)

# Two more rows have a place below them.
PAGE_SIZE = 8
LONGEST_REASON = 400
CONTACT = Choice("contact", "Contact us")


class MyVisits:
    """Every list says what the customer wants to do with the visit: "see", "move" or "cancel"."""

    def __init__(self, context: Context) -> None:
        self._backend = context.backend
        self._business = context.business
        self._chat = context.chat
        self._login = context.login

    # See

    def show(self, period: str, start: int, want: str) -> Reply:
        if period not in ("upcoming", "past") or want not in ("see", "move", "cancel"):
            raise ValueError("no such list")
        token = self._login.token
        bookings, total = self._backend.list_my_bookings(
            token, period, limit=PAGE_SIZE, offset=start
        )
        intro = ""
        if want != "see" and bookings:
            possible = [b for b in bookings if (b.can_move if want == "move" else b.can_change)]
            if len(possible) == 1 and total <= PAGE_SIZE:
                reference = possible[0].reference
                return self.move(reference, []) if want == "move" else self.cancel(reference)
            if possible:
                bookings = possible
            else:
                intro = f"It is too late to {want} a visit here. Please contact us."
                want = "see"

        verb = "booking" if want == "see" else want
        choices = [
            Choice(f"{verb}|{booking.reference}", booking.service.name, self._about(booking))
            for booking in bookings
        ]
        if start + PAGE_SIZE < total:
            action = f"bookings|{period}|{start + PAGE_SIZE}|{want}"
            choices.append(Choice(action, "More visits", section="More"))
        if period == "upcoming" and want == "see":
            past = self._backend.list_my_bookings(token, "past", limit=1)[1]
            if past:
                about = f"{past} visit{'s' * (past != 1)}"
                choices.append(Choice("bookings|past|0|see", "Past and cancelled", about, "More"))
        if not bookings:
            return self._show_none(period, choices)
        listed = "; ".join(describe_briefly(booking) for booking in bookings)
        return Reply(
            self._title(period, want, bookings),
            tuple(choices),
            menu="Choose a visit",
            note=f"(The customer's {period} visits were shown in a list: {listed}.)",
        ).after(intro)

    def open(self, reference: str) -> Reply:
        try:
            booking = self._backend.get_my_booking(self._login.token, reference)
        except NotFound:
            return self._not_found(reference)
        return self._show_one(booking)

    # Move

    def move(self, reference: str, steps: list[str]) -> Reply:
        """The customer wants another time, and then chose a day or a time."""
        token = self._login.token
        try:
            booking = self._backend.get_my_booking(token, reference)
            if not booking.can_move:
                return self._show_one(booking)
            picker = TimePicker(
                self._business,
                lambda first, limit: self._backend.list_days_to_move(
                    token, reference, first, limit
                ),
                lambda day: self._backend.list_times_to_move(token, reference, day),
                f"move|{reference}",
            )
            now = f"Move *{booking.service.name}*\nNow: {day_and_clock(booking.starts_at)}"
            picked = picker.pick(steps, now)
        except NotFound:
            return self._not_found(reference)
        except NothingFree:
            return Reply("We are sorry: there are no other free times for this visit.", (CONTACT,))
        except Refused:  # It was started or finished a moment ago.
            return self.open(reference)
        if isinstance(picked, Reply):
            return picked
        self._chat.change = Change(secrets.token_hex(4), reference, starts_at=picked)
        yes = f"moveyes|{self._chat.change.key}"
        return Reply(
            f"*Move this visit?*\n\n{booking.service.name}\n"
            f"From: {day_and_clock(booking.starts_at)}\n"
            f"To: *{day_and_clock(picked)}*",
            (
                Choice(yes, "Yes, move it"),
                Choice(f"move|{reference}", "Choose another time"),
                Choice("keep", "No, keep it"),
            ),
            yes=yes,
            no="keep",
            repeat="Do you want to move the visit to the new time?",
            note=f"(Asked to confirm the move of {reference} to {day_and_clock(picked)}. It is "
            "not moved yet.)",
        )

    def confirm_move(self, key: str) -> Reply:
        change = self._find_change(key)
        if change is None or change.starts_at is None:
            return outdated()
        try:
            booking = self._backend.move_booking(
                self._login.token, change.reference, change.starts_at
            )
        except NotFound:
            return self._not_found(change.reference)
        except Refused as exc:
            if exc.suggested_times:
                return suggest(exc.suggested_times, f"move|{change.reference}")
            return self.open(change.reference).after(sentence(str(exc)))
        return self._done(
            booking, "✅ *Your visit is moved.* We sent you an email with the new time."
        )

    # Cancel

    def cancel(self, reference: str) -> Reply:
        try:
            booking = self._backend.get_my_booking(self._login.token, reference)
        except NotFound:
            return self._not_found(reference)
        if not booking.can_change:
            return self._show_one(booking)
        self._chat.change = Change(secrets.token_hex(4), reference)
        return self._ask_to_cancel(booking, self._chat.change)

    def take_reason(self, text: str) -> Reply:
        """Why they cancel. They still have to confirm it."""
        change = self._chat.change
        if change is None or change.starts_at:
            return outdated()
        change.reason = text.strip()[:LONGEST_REASON]
        try:
            booking = self._backend.get_my_booking(self._login.token, change.reference)
        except NotFound:
            return self._not_found(change.reference)
        return self._ask_to_cancel(booking, change)

    def confirm_cancel(self, key: str) -> Reply:
        change = self._find_change(key)
        if change is None or change.starts_at:
            return outdated()
        try:
            booking = self._backend.cancel_booking(
                self._login.token, change.reference, change.reason
            )
        except NotFound:
            return self._not_found(change.reference)
        except Refused as exc:
            return self.open(change.reference).after(sentence(str(exc)))
        return self._done(booking, "*Your visit is cancelled.* We sent you an email to confirm it.")

    def keep(self) -> Reply:
        self._chat.change = None
        return Reply("Okay, your visit stays as it is.", (MY_BOOKINGS,))

    # Helpers

    def _find_change(self, key: str) -> Change | None:
        change = self._chat.change
        return change if change and key == change.key else None

    def _about(self, booking: Booking) -> str:
        when = day_and_time(booking.starts_at)
        return f"{when} · {status_label(booking)} · {booking.reference}"

    def _title(self, period: str, want: str, bookings: list[Booking]) -> str:
        if want != "see":
            return f"Which visit do you want to {want}?"
        if period == "past":
            return "These are your past and cancelled visits."
        if any(booking.needs_new_time for booking in bookings):
            return (
                "These are your visits. We can't come at the time of one of them. "
                "Please open it to see what you can do."
            )
        return "These are your visits. Open one to see, move or cancel it."

    @staticmethod
    def _show_none(period: str, more: list[Choice]) -> Reply:
        text = "You have no visits planned." if period == "upcoming" else "There is none here."
        return Reply(text, (Choice("services|0", "Book a visit"), *more[:1]))

    def _show_one(self, booking: Booking) -> Reply:
        text, reference = describe(booking, self._business), booking.reference
        choices = []
        if booking.status not in ENDED and not booking.can_change:
            text += "\n\nIt is too late to change this visit here. Please contact us."
            choices.append(CONTACT)
        elif booking.can_change:
            notice = self._business.customer_change_notice_minutes
            if booking.needs_new_time:
                text += f"\n\n{CHOOSE_NEW_TIME if booking.can_move else NOBODY_LEFT}"
            elif notice:
                text += f"\n\nYou can move or cancel it until {duration(notice)} before it starts."
            if booking.can_move:
                choices.append(Choice(f"move|{reference}", "Move it"))
            choices.append(Choice(f"cancel|{reference}", "Cancel it"))
        return Reply(
            text,
            (*choices, Choice(MY_BOOKINGS.action, "All my bookings")),
            note=f"(A visit was shown, with buttons to move or cancel it if that is possible. "
            f"{describe_briefly(booking)})",
        )

    @staticmethod
    def _ask_to_cancel(booking: Booking, change: Change) -> Reply:
        yes = f"cancelyes|{change.key}"
        if change.reason:
            reason = f"Your reason: {one_line(change.reason)}"
        else:
            reason = "If you like, write me the reason first."
        return Reply(
            f"*Cancel this visit?*\n\n{booking.service.name}\n"
            f"{day_and_clock(booking.starts_at)}\n\n"
            f"Your time becomes free for others. This cannot be undone.\n\n{reason}",
            (Choice(yes, "Yes, cancel it"), Choice("keep", "No, keep it")),
            asks="reason",
            yes=yes,
            no="keep",
            repeat="Do you want to cancel the visit?",
            note=f"(Asked to confirm that {booking.reference} is cancelled. It is not cancelled "
            "yet.)",
        )

    def _done(self, booking: Booking, text: str) -> Reply:
        self._chat.change = None
        return Reply(
            f"{text}\n\n{describe(booking, self._business)}",
            (MY_BOOKINGS, Choice("services|0", "Book a visit")),
            note=f"(Done: {describe_briefly(booking)})",
        )

    @staticmethod
    def _not_found(reference: str) -> Reply:
        return Reply(f"I can't find {reference} among your bookings.", (MY_BOOKINGS,))
