"""Logging in inside the chat: the customer sends an email address, gets a code there, and sends it.

Our code does this, not the AI. Email addresses and codes never reach the AI.
"""

import re

from assistant.backend import Backend, LoginEnded, Refused
from assistant.chats import Chat
from assistant.logins import Logins
from assistant.replies import Choice, Reply
from customer_site import checks
from customer_site.wording import sentence

EMAIL = re.compile(r"[\w.+'-]+@[\w-]+(?:\.[\w-]+)+")
CODE = re.compile(r"(?<!\d)(\d{3})[\s-]?(\d{3})(?!\d)")
ONLY_DIGITS = re.compile(r"[\d\s-]+")
# A code that comes when nobody expects it, such as after a restart. Not the end of a Booking ID.
SIX_DIGITS = re.compile(r"(?<!\d)(?<!bk-\d{4}-)\d{6}(?!\d)", re.IGNORECASE)

NO_PASSWORD = "There is no password: send me your email address, and we send a code there."
WRONG_CODE = "This code is wrong or has expired. Please send me the one from the newest email."
SEND_AGAIN = (
    "You can get a new code once a minute, and only the newest one works. "
    "Please look in the spam folder too."
)


class NotLoggedIn(Exception):
    """Only customers who are logged in can do this."""


class Login:
    """The login of one customer."""

    def __init__(self, backend: Backend, logins: Logins, customer: str, chat: Chat) -> None:
        self._backend = backend
        self._logins = logins
        self._customer = customer
        self._chat = chat

    @property
    def is_active(self) -> bool:
        return self._logins.get(self._customer) is not None

    @property
    def token(self) -> str:
        token = self._logins.get(self._customer)
        if token is None:
            raise NotLoggedIn
        return token

    def require(self) -> None:
        """Stop here if the customer is not logged in."""
        if not self.is_active:
            raise NotLoggedIn

    def ask_email(self, why: str) -> Reply:
        return Reply(
            why if why == checks.WRONG_EMAIL else f"{why} {NO_PASSWORD}",
            asks="email",
            repeat="To go on, please send me your email address.",
            note="(Asked for the email address, to log in.)",
        )

    def send_code(self, email: str) -> Reply:
        if not checks.is_email(email):
            return self.refuse_email()
        try:
            self._backend.request_login_code(email, self._customer)
        except Refused as exc:
            return self.ask_email(sentence(str(exc)) if exc.is_limit else checks.WRONG_EMAIL)
        self._chat.login_email = email
        return self._ask_code(
            f"We sent a code with {checks.CODE_DIGITS} digits to {email}. Please send it to me "
            "here. It works for 10 minutes.\n\n"
            "Nothing after a minute? Please look in the spam folder, or ask for a new code."
        )

    def send_again(self) -> Reply:
        if not self._chat.login_email:
            return self.ask_email("Please log in first.")
        reply = self.send_code(self._chat.login_email)
        return reply if reply.asks == "email" else self._ask_code(SEND_AGAIN)

    def try_code(self, code: str) -> Reply | None:
        """None means that the customer is logged in now."""
        try:
            token, expires_at = self._backend.log_in(self._chat.login_email, code, self._customer)
        except Refused as exc:
            return self._ask_code(sentence(str(exc)) if exc.is_limit else WRONG_CODE)
        self._logins.save(self._customer, token, expires_at)
        self._forget_details()
        return None

    def refuse_code(self) -> Reply:
        """What the customer sent cannot be a code. So it is not tried, and costs no attempt."""
        return self._ask_code(checks.WRONG_CODE)

    def refuse_email(self) -> Reply:
        return self.ask_email(checks.WRONG_EMAIL)

    def end(self) -> None:
        token = self._logins.get(self._customer)
        self.forget()
        self._chat.visit = self._chat.change = None
        if token is None:
            return
        try:
            self._backend.log_out(token)
        except LoginEnded:
            pass  # It had already ended.

    def forget(self) -> None:
        """The login does not work any more."""
        self._logins.delete(self._customer)
        self._forget_details()

    def _forget_details(self) -> None:
        """Somebody else may log in next. Only the chosen service and time stay."""
        self._chat.login_email = ""
        self._chat.person = {}
        if visit := self._chat.visit:
            visit.person, visit.email, visit.key = {}, "", ""

    @staticmethod
    def _ask_code(text: str) -> Reply:
        return Reply(
            text,
            (Choice("again", "Send a new code"), Choice("login", "Use another email")),
            asks="code",
            repeat=f"Please send me the {checks.CODE_DIGITS} digits from the email.",
            note="(Asked for the code that we sent to the customer's email address.)",
        )


def find_email(text: str) -> str | None:
    found = EMAIL.search(text)
    return found[0] if found else None


def find_code(text: str) -> str | None:
    found = CODE.search(text)
    return found[1] + found[2] if found else None


def hide_secrets(text: str) -> str:
    """What the AI may see of a message."""
    return SIX_DIGITS.sub("(6 digits)", EMAIL.sub("(email address)", text))
