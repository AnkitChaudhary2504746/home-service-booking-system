"""Serves one customer for the length of one message: understands it, and takes the right step."""

import logging
import re
import unicodedata
from collections.abc import Callable

from assistant.agent import Agent
from assistant.backend import LoginEnded
from assistant.booking import MENU, BookVisit, describe_choice, outdated
from assistant.context import Context
from assistant.details import PROBLEM, MyDetails, own_number
from assistant.gemini import AiFailed
from assistant.login import (
    ONLY_DIGITS,
    NotLoggedIn,
    find_code,
    find_email,
    hide_secrets,
)
from assistant.replies import Choice, Reply
from assistant.tools import BOOKING_ID, Show
from assistant.visits import MyVisits

logger = logging.getLogger("uvicorn.error")

# Each question to the AI costs money, so nobody may ask without end. Tapping is always possible.
MAX_QUESTIONS = 40
TOO_MANY_QUESTIONS = "You have asked a lot. I can answer again in an hour, but you can still tap:"
AI_IS_DOWN = "Sorry, I can't answer that right now. You can still tap what you need:"
SKIN_TONES = re.compile("[\U0001f3fb-\U0001f3ff]")


def simplify(text: str) -> str:
    """ "Yes, please!" becomes "yes please"."""
    words = SKIN_TONES.sub("", text).casefold().split()
    letters = (
        "".join(c for c in word if unicodedata.category(c)[0] not in "PSC") for word in words
    )
    return " ".join(word for word in letters if word) or " ".join(words)


def _words(*texts: str) -> set[str]:
    return {simplify(text) for text in texts}


# What a whole message means, without asking the AI.
GREETINGS = _words(
    *("hi", "hii", "hiii", "hello", "helo", "hey", "hi there", "hello there", "good morning"),
    *("good afternoon", "good evening", "namaste", "namaskar", "start", "menu", "main menu"),
    *("help", "नमस्ते", "नमस्कार", "નમસ્તે", "હેલો"),
)
YES = _words(
    *("yes", "y", "yes please", "yeah", "yep", "ok", "okay", "sure", "confirm", "book it", "👍"),
    *("haan", "han", "haa", "ha", "ji", "ji haan", "haan ji", "theek hai", "thik hai", "kar do"),
    *("हाँ", "हां", "जी", "जी हाँ", "ठीक है", "હા", "હા જી", "બરાબર"),
)
NO = _words("no", "n", "no thanks", "nope", "nahi", "nahin", "na", "नहीं", "ना", "ના", "👎")
STOP = _words("stop", "cancel", "exit", "quit", "back", "ruko", "band karo", "रुको")


class Desk:
    def __init__(
        self, context: Context, agent: Agent, text: str, on_thinking: Callable[[], None]
    ) -> None:
        """`on_thinking` is called when an answer takes longer, because the AI is needed."""
        self._context = context
        self._business = context.business
        self._chat = context.chat
        self._login = context.login
        self._agent = agent
        self._text = text
        self._on_thinking = on_thinking
        self.doing = ""  # the action that is being carried out
        self._book = BookVisit(context)
        self._visits = MyVisits(context)
        self._details = MyDetails(context)

    # What the customer tapped

    def tap(self, action: str) -> Reply:
        """Old messages stay in the chat, so the action can be from long ago."""
        self.doing = action
        try:
            return self._with_login(_after_login(action), lambda: self._do(action))
        except ValueError:
            logger.warning("A tap on WhatsApp could not be understood")
            return outdated()

    def _do(self, action: str) -> Reply:
        match action.split("|"):
            case ["menu"]:
                return self._show_menu()
            case ["more"]:
                return self._show_more()
            case ["contact"]:
                return self._show_contact()
            # Book a visit
            case ["services", start]:
                return self._book.show_services(int(start))
            case ["book", service_id, *steps]:
                return self._book.choose(int(service_id), steps)
            case ["visit"]:
                return self._book.go_on()
            case ["change"]:
                return self._book.choose_change()
            case ["edit", field]:
                return self._book.edit(field)
            case ["confirm", key]:
                return self._book.confirm(key)
            case ["stop"]:
                return self._stop()
            # My bookings
            case ["bookings", period, start, want]:
                return self._visits.show(period, int(start), want)
            case ["booking", reference]:
                return self._visits.open(_check(reference))
            case ["move", reference, *steps]:
                return self._visits.move(_check(reference), steps)
            case ["moveyes", key]:
                return self._visits.confirm_move(key)
            case ["cancel", reference]:
                return self._visits.cancel(_check(reference))
            case ["cancelyes", key]:
                return self._visits.confirm_cancel(key)
            case ["keep"]:
                return self._visits.keep()
            # My details
            case ["details"]:
                return self._details.show()
            case ["detail", field]:
                return self._details.edit(field)
            case ["number", form]:
                return self._answer(form, "mobile_number", own_number(self._context) or "")
            # The login
            case ["login"]:
                return self._log_in()
            case ["again"] if not self._login.is_active:
                return self._login.send_again()
            case ["again"]:
                return self._log_in()
            case ["logout"]:
                self._login.end()
                return Reply("You are logged out.", MENU)
        raise ValueError("no such action")

    # What the customer typed

    def read(self) -> tuple[str, Reply]:
        """Returns what the AI may remember of the message, and our reply."""
        text, last, words = self._text, self._chat.last, simplify(self._text)
        if words in GREETINGS:
            return text, self._show_menu()
        if last and last.yes and words in YES:
            return text, self.tap(last.yes)
        if last and last.no and words in NO:
            return text, self.tap(last.no)
        if last and last.asks == "reason" and words == "cancel":
            return text, last  # It can mean both, so only the buttons count.
        if words in STOP and (self._chat.visit or self._chat.change or (last and last.asks)):
            return text, self._stop()
        if BOOKING_ID.fullmatch(text.strip().upper()):
            return text, self.tap(f"booking|{text.strip().upper()}")
        if last and last.asks and (taken := self._take(last.asks)):
            return taken
        return _make_safe(text), self._ask_ai()

    def _take(self, asks: str) -> tuple[str, Reply] | None:
        """The answer to our question. None if the message is something else, for the AI."""
        text = self._text
        if asks in ("email", "code"):
            return self._take_login(asks)
        if "?" in text:
            return None
        if asks == "reason":
            return "(the reason)", self._with_login("menu", lambda: self._visits.take_reason(text))
        form, field = asks.split("|")
        if field == "mobile_number" and sum(c.isdigit() for c in text) < 4:
            return None
        said = _make_safe(text) if field == PROBLEM else f"(the {field.replace('_', ' ')})"
        return said, self._answer(form, field, text)

    def _take_login(self, asks: str) -> tuple[str, Reply] | None:
        if email := find_email(self._text):
            return "(the email address)", self._login.send_code(email)
        if self._chat.login_email:
            if code := find_code(self._text):
                refused = self._login.try_code(code)
                return "(the code)", refused or self._go_on_after_login()
            if ONLY_DIGITS.fullmatch(self._text):
                return "(a code)", self._login.refuse_code()
        if asks == "email" and "@" in self._text:
            return "(the email address)", self._login.refuse_email()
        return None

    def _answer(self, form: str, field: str, text: str) -> Reply:
        """Something that the customer typed about a visit, or about themselves."""
        if form == "visit":
            return self._with_login("visit", lambda: self._book.take(field, text))
        return self._with_login("details", lambda: self._details.take(field, text))

    def _ask_ai(self) -> Reply:
        last = self._chat.last if self._chat.last and self._chat.last.is_open else None
        if self._chat.questions.count() > MAX_QUESTIONS:
            return last.again(TOO_MANY_QUESTIONS) if last else Reply(TOO_MANY_QUESTIONS, MENU)
        self._on_thinking()
        try:
            answer = self._agent.ask(_make_safe(self._text), self._context)
        except AiFailed as exc:
            logger.error("The AI gave no answer: %s", exc)
            return last.again(AI_IS_DOWN) if last else Reply(AI_IS_DOWN, MENU)
        if isinstance(answer, Show):
            return self.tap(answer.action)
        if last is None or self._is_about_something_else(answer, last):
            return answer
        return last.again(answer.text)  # Our question is still open.

    def _is_about_something_else(self, answer: Reply, last: Reply) -> bool:
        """A service that they are not booking. Then its own button is more useful."""
        visit = self._chat.visit
        current = f"book|{visit.service.id}" if visit else ""
        return not last.asks and answer.yes.startswith("book|") and answer.yes != current

    # The login

    def _with_login(self, then: str, step: Callable[[], Reply]) -> Reply:
        """Take a step. If it needs a login, ask for it, and go on with `then` afterwards."""
        try:
            return step()
        except NotLoggedIn:
            pass
        except LoginEnded:
            self._login.forget()
        self._chat.after_login = then
        if email := find_email(self._text):  # Sent together with the wish.
            return self._login.send_code(email)
        if then.split("|")[0] not in ("book", "visit"):
            return self._login.ask_email("Please log in first.")
        visit = self._chat.visit
        reply = self._login.ask_email("You need an account to book. What you chose stays.")
        return reply.after(describe_choice(visit)) if visit and visit.starts_at else reply

    def _log_in(self) -> Reply:
        if self._login.is_active:
            return Reply("You are already logged in.", MENU)
        if email := find_email(self._text):
            return self._login.send_code(email)
        return self._login.ask_email("Let us log you in.")

    def _go_on_after_login(self) -> Reply:
        then, self._chat.after_login = self._chat.after_login or "menu", ""
        return self.tap(then).after("You are logged in now.")

    # Small screens

    def _show_menu(self) -> Reply:
        return Reply(
            f"Hello! This is *{self._business.company_name}*. {self._business.booking_intro}\n\n"
            'Tap a button, or just write what is wrong, such as "My tap is leaking".',
            MENU,
        )

    def _show_more(self) -> Reply:
        login = ("logout", "Log out") if self._login.is_active else ("login", "Log in")
        return Reply(
            "What else can I do for you?",
            (
                Choice("details", "My details"),
                Choice(*login),
                Choice("contact", "Contact us"),
            ),
        )

    def _show_contact(self) -> Reply:
        ways = {"Phone": self._business.contact_phone, "Email": self._business.contact_email}
        lines = [f"{name}: {value}" for name, value in ways.items() if value]
        if not lines:
            return Reply("Sorry, we have no contact details here yet.", MENU)
        return Reply("\n".join(["You can reach us here:", *lines]), MENU)

    def _stop(self) -> Reply:
        self._chat.visit = self._chat.change = self._chat.problem = None
        self._chat.after_login = ""
        return Reply("Okay, I have stopped. Nothing was booked or changed.", MENU)


def _after_login(action: str) -> str:
    """What to go on with after a login. Whatever was confirmed before it is asked again."""
    match action.split("|"):
        case ["confirm" | "edit" | "change", *_]:
            return "visit"
        case ["moveyes" | "cancelyes", *_]:
            return "bookings|upcoming|0|see"
    return action


def _check(reference: str) -> str:
    if not BOOKING_ID.fullmatch(reference):
        raise ValueError("not a Booking ID")
    return reference


def _make_safe(text: str) -> str:
    """Some things are secret, and only we may speak for the system."""
    return hide_secrets(text).replace("[From the system", "(From the system")
