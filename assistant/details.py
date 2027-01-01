"""Questions about the customer, one at a time, and the customer's own saved details."""

from assistant.backend import Account, Business, Profile, Refused
from assistant.context import Context
from assistant.replies import Choice, Reply, one_line
from customer_site import checks
from customer_site.wording import sentence

PERSON = ("name", "mobile_number", "address")
PROBLEM = "issue_description"
QUESTIONS = {
    "name": "What is your full name?",
    "mobile_number": "What is your mobile number?",
    "address": "What is the full address? House, street, area and city, please.",
    PROBLEM: "What is the problem? Please tell us what is wrong, and where.",
}
WELCOME = "Welcome! Please tell me who you are. We ask this only one time."
SAVED = "Your details are saved. Visits you already booked keep their address."


def ask(context: Context, form: str, field: str, wrong: str = "") -> Reply:
    """Ask for one detail. `form` says what it is for: a "visit", or the customer's "account"."""
    if field not in QUESTIONS:
        raise ValueError("no such detail")
    question, choices = QUESTIONS[field], ()
    if field == "mobile_number":
        business = context.business
        question += f" Please send the {business.mobile_digits} digits after"
        question += f" {business.country_code}."
        if number := own_number(context):
            question += f"\n\nOr use the number you are writing from: {number}"
            choices = (Choice(f"number|{form}", "Use this number"),)
    return Reply(
        question,
        choices,
        asks=f"{form}|{field}",
        repeat=question,
        note=f"(Asked for: {field.replace('_', ' ')}.)",
    ).after(wrong)


def own_number(context: Context) -> str | None:
    """The number the customer writes from, if it is one that we can save."""
    code = context.business.country_code
    number = f"+{(context.phone or '').removeprefix('+')}"
    fits = len(number) == len(code) + context.business.mobile_digits
    return number if fits and number.startswith(code) else None


def read(field: str, text: str, business: Business) -> tuple[str, str | None]:
    """What the customer typed, the way it is saved, and what is wrong with it."""
    text = text.strip()
    wrong = checks.find_problem(field, text, business)
    if field == "mobile_number":
        return checks.full_mobile(text, business), wrong
    if field == PROBLEM:
        return text, wrong
    # One line, like in the fields of the booking page.
    lines = (line.strip(" ,") for line in text.splitlines())
    return ", ".join(line for line in lines if line), wrong


def find_missing(person: dict[str, str], business: Business) -> str | None:
    """The first detail that is missing, or that is not right any more."""
    for field in PERSON:
        if checks.find_problem(field, person.get(field, ""), business):
            return field
    return None


class MyDetails:
    """The details that we fill in for the customer when they book."""

    def __init__(self, context: Context) -> None:
        self._context = context
        self._backend = context.backend
        self._business = context.business
        self._chat = context.chat
        self._login = context.login

    def show(self) -> Reply:
        account = self._backend.get_account(self._login.token)
        self._chat.person = {}
        if account.profile is None:
            return ask(self._context, "account", "name", WELCOME)
        return self._describe(account)

    def edit(self, field: str) -> Reply:
        if field not in PERSON:
            raise ValueError("no such detail")
        self._login.require()
        return ask(self._context, "account", field)

    def take(self, field: str, text: str) -> Reply:
        token = self._login.token
        value, wrong = read(field, text, self._business)
        if wrong:
            return ask(self._context, "account", field, wrong)
        account = self._backend.get_account(token)
        saved = account.profile.model_dump() if account.profile else {}
        self._chat.person[field] = value
        person = {**saved, **self._chat.person}
        if missing := find_missing(person, self._business):
            return ask(self._context, "account", missing)
        try:
            self._backend.save_profile(token, person)
        except Refused as exc:
            for name in PERSON:
                if name in exc.fields:
                    hint = checks.hint(name, self._business)
                    return ask(self._context, "account", name, hint)
            return Reply(sentence(str(exc)))
        self._chat.person = {}
        if visit := self._chat.visit:
            visit.person, visit.key = {}, ""  # A visit they are booking starts with the new ones.
        account = Account(email=account.email, profile=Profile(**person))
        return self._describe(account).after(SAVED)

    @staticmethod
    def _describe(account: Account) -> Reply:
        profile = account.profile
        return Reply(
            f"*My details*\n"
            f"Name: {one_line(profile.name)}\n"
            f"Mobile number: {profile.mobile_number}\n"
            f"Address: {one_line(profile.address)}\n"
            f"Email: {account.email}\n\n"
            "We fill these in for you when you book a visit. The email address is your login, so "
            "it cannot be changed.",
            (
                Choice("detail|name", "Change name"),
                Choice("detail|mobile_number", "Change number"),
                Choice("detail|address", "Change address"),
            ),
            note="(The customer's own details were shown, with buttons to change them.)",
        )
