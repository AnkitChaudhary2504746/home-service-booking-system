"""Booking a whole visit on WhatsApp, with the real API."""

import httpx
import pytest

from assistant.booking import OUTDATED
from assistant.conversation import NO_ANSWER, SORRY
from customer_site.formatting import long_day, short_day
from tests.assistant.conftest import EMAIL, PROFILE
from tests.assistant.fakes import Phone, calls, says
from tests.helpers import ADMIN, MONDAY, TUESDAY, period

WHEN = f"{long_day(MONDAY)} {MONDAY.year} at 10:00 AM"


@pytest.fixture
def bookings(client):
    """What the admins see."""
    return lambda: client.get(f"{ADMIN}/bookings").json()["items"]


# The whole way


def test_a_new_customer_does_everything_on_whatsapp(phone, working, newest_code, bookings, emails):
    assert "Hello! This is" in phone.write("Hi!")
    assert phone.tap("Book a visit") == "What do you need?"
    [service] = phone.screen.choices
    assert (service.section, service.about) == ("General", "₹499 · 1 hour · Fix a leaking tap.")

    assert "₹499, takes about 1 hour" in phone.tap("Tap repair")
    assert phone.tap(short_day(MONDAY)).endswith(f"At what time on {long_day(MONDAY)}?")
    assert phone.titles == ["9:00 AM", "9:30 AM", "10:00 AM", "10:30 AM", "11:00 AM"]

    # Only now an account is needed.
    asked = phone.tap("10:00 AM")
    assert WHEN in asked
    assert "You need an account to book. What you chose stays." in asked
    assert f"We sent a code with 6 digits to {EMAIL}" in phone.write(EMAIL)
    asked = phone.write(newest_code())
    assert asked.startswith("You are logged in now.")
    assert asked.endswith("What is your full name?")

    assert "What is your mobile number?" in phone.write("New Person")
    assert "What is the full address?" in phone.tap("Use this number")
    assert "What is the problem?" in phone.write("9 Example Street\nAhmedabad")
    summary = phone.write("The kitchen tap is leaking.")
    for fact in (
        *("Tap repair", "₹499", WHEN, "New Person", "+919876500001", EMAIL),
        *("9 Example Street, Ahmedabad", "The kitchen tap is leaking."),
    ):
        assert fact in summary
    assert bookings() == []  # Nothing is saved yet.

    booked = phone.tap("Book this visit")
    [booking] = bookings()
    assert booked.startswith("✅ *Your visit is confirmed.*")
    assert f"Booking ID: *{booking['reference']}*" in booked
    assert f"We also sent the Booking ID and all details to {EMAIL}." in booked
    assert (booking["status"], booking["contact_name"], booking["address"]) == (
        "confirmed",
        "New Person",
        "9 Example Street, Ahmedabad",
    )
    [email] = [email for email in emails() if email["kind"] == "booking_created"]
    assert email["recipient"] == EMAIL
    assert booking["reference"] in email["body"]


def test_who_was_here_before_only_says_what_is_wrong(phone, working, known):
    phone.write("menu")
    phone.tap("Book a visit")
    phone.tap("Tap repair")
    phone.tap(short_day(MONDAY))
    asked = phone.tap("10:00 AM")
    assert asked == (
        f"*Tap repair*\n{WHEN}\n\nWhat is the problem? Please tell us what is wrong, and where."
    )
    summary = phone.write("It is leaking.")
    assert all(detail in summary for detail in PROFILE.values())


# Confirming


@pytest.mark.parametrize("words", ["yes", "Yes, please!", "OK", "haan", "हाँ", "👍🏽"])
def test_a_typed_yes_books_too(at_summary, bookings, words):
    assert "confirmed" in at_summary.write(words)
    assert len(bookings()) == 1


@pytest.mark.parametrize("words", ["No", "nahi", "stop", "Cancel"])
def test_a_typed_no_books_nothing(at_summary, bookings, words):
    assert "Nothing was booked" in at_summary.write(words)
    summary = at_summary.messages[-2]
    assert OUTDATED in at_summary.tap("Book this visit", summary)
    assert bookings() == []


def test_two_taps_book_once(at_summary, bookings):
    summary = at_summary.screen
    at_summary.tap("Book this visit")
    assert OUTDATED in at_summary.tap("Book this visit", summary)
    assert len(bookings()) == 1


def test_a_yes_only_counts_right_after_the_summary(at_summary, ai, bookings):
    at_summary.tap("Change something")
    ai.script = [says("What do you want to change?")]
    at_summary.write("yes")
    assert bookings() == []


def test_only_the_newest_summary_can_be_confirmed(at_summary, bookings):
    """Otherwise, the customer would agree to something else than what is booked."""
    old = at_summary.screen
    at_summary.tap("Change something")
    at_summary.tap("Address")
    assert "34 Other Road" in at_summary.write("34 Other Road, Surat")
    assert OUTDATED in at_summary.tap("Book this visit", old)
    assert bookings() == []
    at_summary.tap("Book this visit", at_summary.messages[-2])
    assert bookings()[0]["address"] == "34 Other Road, Surat"


def test_the_summary_works_again_after_a_question_in_between(at_summary, ai, bookings):
    ai.script = [calls("list_services"), says("Tap repair takes 1 hour.")]
    answer = at_summary.write("How long does it take?")
    assert answer.startswith("Tap repair takes 1 hour.")
    assert answer.endswith("Do you want to book the visit that I have shown you?")
    at_summary.tap("Book this visit")
    assert len(bookings()) == 1


# Something changed in the meantime


def test_a_new_price_has_to_be_confirmed_again(at_summary, client, service, bookings):
    client.patch(f"{ADMIN}/services/{service['id']}", json={"price": "599.00"})
    summary = at_summary.tap("Book this visit")
    assert "This service was just changed. Nothing was booked." in summary
    assert "₹599" in summary
    assert bookings() == []
    at_summary.tap("Book this visit")
    assert bookings()[0]["price"] == "599.00"


def test_if_somebody_was_faster_other_times_are_offered(at_summary, book, bookings):
    book(starts_at=f"{MONDAY}T10:00", email="other@example.com")
    assert "Somebody just took this time" in at_summary.tap("Book this visit")
    assert at_summary.titles == [
        f"{short_day(MONDAY)}, 9:00\N{NO-BREAK SPACE}AM",
        f"{short_day(MONDAY)}, 11:00\N{NO-BREAK SPACE}AM",
        "Another day",
    ]
    summary = at_summary.tap(at_summary.titles[1])
    assert "at 11:00 AM" in summary
    assert "The kitchen tap is leaking." in summary  # Nobody has to type it again.
    assert "confirmed" in at_summary.tap("Book this visit")


def test_a_time_that_is_gone_can_not_even_be_chosen(phone, working, known, book):
    phone.write("hi")
    phone.tap("Book a visit")
    phone.tap("Tap repair")
    phone.tap(short_day(MONDAY))
    book(starts_at=f"{MONDAY}T10:00", email="other@example.com")
    assert "10:00 AM is not free." in phone.tap("10:00 AM")
    assert phone.titles == ["9:00 AM", "11:00 AM"]


@pytest.mark.parametrize("step", ["service", "summary"])
def test_a_service_that_was_switched_off(at_summary, client, service, create_service, step):
    create_service(name="Pipe repair")
    client.patch(f"{ADMIN}/services/{service['id']}", json={"is_active": False})
    if step == "service":
        answer = at_summary.tap("Tap repair", at_summary.messages[1])
    else:
        answer = at_summary.tap("Book this visit")
    assert "This service is no longer offered." in answer
    assert at_summary.titles == ["Pipe repair"]


def test_a_login_that_ended_is_asked_for_again(at_summary, client, known, newest_code, bookings):
    """Somebody else may log in next. So only the service and the time stay, like on the page."""
    client.post("/api/v1/me/logout", headers=known)
    assert "You need an account to book." in at_summary.tap("Book this visit")
    at_summary.write("other@example.com")
    answer = at_summary.write(newest_code())
    assert "What is your full name?" in answer
    assert "Test Customer" not in answer
    assert at_summary.conversation._chats.get("IN.1").visit.starts_at.day == MONDAY.day
    assert bookings() == []


# Changing the visit before it is booked


@pytest.mark.parametrize(
    ("what", "typed"),
    [
        ("Name", "Mother Customer"),
        ("Address", "34 Example Road, Surat"),
        ("Problem", "It is the bathroom tap."),
    ],
)
def test_one_detail_can_be_changed(at_summary, client, known, what, typed):
    at_summary.tap("Change something")
    at_summary.tap(what)
    assert typed in at_summary.write(typed)
    at_summary.tap("Book this visit")
    # Only for this visit, such as one at the home of their parents.
    assert client.get("/api/v1/me", headers=known).json()["profile"] == PROFILE


def test_the_time_can_be_changed(at_summary):
    at_summary.tap("Change something")
    at_summary.tap("Day and time")
    at_summary.tap(short_day(TUESDAY))
    summary = at_summary.tap("2:30 PM")
    assert f"{long_day(TUESDAY)} {TUESDAY.year} at 2:30 PM" in summary
    assert "The kitchen tap is leaking." in summary


def test_another_service_needs_another_problem(at_summary, client, create_service, working):
    other = create_service(name="Pipe repair", price="899.00")
    ids = [*(s["id"] for s in working["services"]), other["id"]]
    client.patch(f"{ADMIN}/providers/{working['id']}", json={"service_ids": ids})
    at_summary.tap("Change something")
    at_summary.tap("Service")
    at_summary.tap("Pipe repair")
    at_summary.tap(short_day(MONDAY))
    assert "What is the problem?" in at_summary.tap("9:00 AM")
    summary = at_summary.write("A pipe is broken.")
    assert "₹899" in summary
    assert "leaking" not in summary


# What people type


def test_mistakes_are_explained_at_once(phone, working, log_in):
    log_in()
    phone.write("hi")
    phone.tap("Book a visit")
    phone.tap("Tap repair")
    phone.tap(short_day(MONDAY))
    phone.tap("10:00 AM")
    assert "with letters only" in phone.write("12345")
    assert "What is your mobile number?" in phone.write("New Person")
    assert "Please enter the 10 digits after +91." in phone.write("98765")
    assert "What is the full address?" in phone.write("98765 00009")
    assert "Please enter the full address." in phone.write("x")
    phone.write("9 Example Street")
    assert "+919876500009" in phone.write("It leaks")


def test_what_only_the_backend_refuses_is_asked_again(phone, working, log_in, bookings):
    log_in()
    phone.write("hi")
    phone.tap("Book a visit")
    phone.tap("Tap repair")
    phone.tap(short_day(MONDAY))
    phone.tap("10:00 AM")
    phone.write("New Person ★")  # Only the backend knows that this sign is not allowed.
    phone.tap("Use this number")
    phone.write("9 Example Street")
    phone.write("It leaks")
    assert "with letters only" in phone.tap("Book this visit")
    phone.write("New Person")
    phone.tap("Book this visit")
    assert bookings()[0]["contact_name"] == "New Person"


@pytest.mark.parametrize("number", [None, "15551234567", "6581234567"])
def test_only_a_number_that_we_can_save_is_offered(new_conversation, working, log_in, number):
    phone = Phone(new_conversation(), number=number)
    log_in()
    phone.write("hi")
    phone.tap("Book a visit")
    phone.tap("Tap repair")
    phone.tap(short_day(MONDAY))
    phone.tap("10:00 AM")
    phone.write("New Person")
    assert phone.titles == []


def test_a_question_in_between_does_not_lose_the_step(phone, working, ai):
    phone.write("hi")
    phone.tap("Book a visit")
    phone.tap("Tap repair")
    phone.tap(short_day(MONDAY))
    phone.tap("10:00 AM")
    ai.script = [says("So that only you can see and change your visits.")]
    answer = phone.write("Why do you need my email?")
    assert answer == (
        "So that only you can see and change your visits.\n\n"
        "To go on, please send me your email address."
    )
    assert "We sent a code" in phone.write(EMAIL)


def test_what_is_private_never_reaches_the_ai(phone, working, newest_code, ai, caplog):
    phone.write("hi")
    phone.tap("Book a visit")
    phone.tap("Tap repair")
    phone.tap(short_day(MONDAY))
    phone.tap("10:00 AM")
    phone.write(EMAIL)
    code = newest_code()
    phone.write(code)
    phone.write("Secret Person")
    phone.write("98765 00007")
    phone.write("7 Secret Street")
    phone.write("It leaks")
    ai.script = [says("We come on time.")]
    phone.write("Are you punctual?")
    phone.tap("Book this visit")
    ai.script = [says("You are welcome.")]
    phone.write("Thank you so much")
    assert "The visit was booked." in ai.seen
    for secret in (EMAIL, code, "Secret", "00007"):
        assert secret not in ai.seen
        assert secret not in caplog.text


# Lists


def test_a_long_list_of_services_has_pages(phone, create_service):
    for number in range(1, 13):
        create_service(name=f"Service {number:02}")
    phone.write("hi")
    phone.tap("Book a visit")
    assert phone.titles == [f"Service {number:02}" for number in range(1, 10)] + ["More services"]
    phone.tap("More services")
    assert phone.titles == ["Service 10", "Service 11", "Service 12"]


def test_days_and_times_have_pages(phone, service, provider, set_hours):
    set_hours(provider, period("monday", "08:00", "20:00"), period("tuesday", "08:00", "20:00"))
    phone.write("hi")
    phone.tap("Book a visit")
    phone.tap("Tap repair")
    assert (len(phone.titles), phone.titles[-1]) == (10, "Later days")
    seen = phone.titles[:-1]
    phone.tap("Later days")
    assert not set(seen) & set(phone.titles)
    phone.tap(phone.titles[0])
    assert (phone.titles[0], phone.titles[-1]) == ("8:00 AM", "Later times")
    assert [choice.section for choice in phone.screen.choices][7:] == [
        "Morning",
        "Afternoon",
        "More",
    ]
    phone.tap("Later times")
    assert phone.titles[0] == "12:30 PM"
    phone.tap("Later times")
    assert phone.titles[-1] == "7:00 PM"


def test_a_service_without_free_times(phone, service, provider):
    phone.write("hi")
    phone.tap("Book a visit")
    assert "has no free times until" in phone.tap("Tap repair")
    assert phone.titles == ["Other service", "Contact us"]


def test_nothing_to_book(phone, client):
    phone.write("hi")
    assert "nothing to book at the moment" in phone.tap("Book a visit")


# How much it asks the backend


@pytest.fixture
def asked_backend(phone, monkeypatch):
    """The requests for the newest message."""
    http, requests = phone.conversation._backend._http, []
    real = http.request

    def request(method, url, **more):
        requests.append(
            f"{method} {url.removeprefix('/api/v1')} {more.get('params') or ''}".strip()
        )
        return real(method, url, **more)

    monkeypatch.setattr(http, "request", request)

    def _asked_backend(step):
        requests.clear()
        step()
        return [*requests]

    return _asked_backend


def test_a_list_of_days_needs_one_request_and_not_one_for_each_day(
    phone, working, service, asked_backend
):
    path = f"GET /services/{service['id']}"
    phone.write("hi")
    phone.tap("Book a visit")
    asked = asked_backend(lambda: phone.tap("Tap repair"))
    assert [request.split(" {")[0] for request in asked] == [
        "GET /business",
        path,
        f"{path}/available-days",
    ]
    assert len(asked_backend(lambda: phone.tap(short_day(MONDAY)))) == 3


def test_nothing_is_asked_twice_for_one_message(phone, working, service, asked_backend, ai):
    """Here the AI checks the service, the time is not free, and then the day is shown."""
    when = {"day": str(MONDAY), "time": "15:00"}
    ai.script = [calls("list_services"), calls("book_visit", service_id=service["id"], **when)]
    asked = asked_backend(lambda: phone.write("tap repair on monday at 3"))
    assert "3:00 PM is not free." in phone.screen.text
    assert len(asked) == len(set(asked)) == 4


def test_every_message_gets_fresh_answers(phone, working, client, service, asked_backend):
    phone.write("hi")
    phone.tap("Book a visit")
    for price in ("599.00", "699.00"):
        client.patch(f"{ADMIN}/services/{service['id']}", json={"price": price})
        assert f"₹{price[:3]}" in phone.tap("Tap repair", phone.messages[1])


# Old messages and restarts


def test_lists_still_work_after_a_restart(at_summary, new_conversation, bookings):
    """A restart forgets the chat. But what was chosen is in the buttons themselves."""
    times, summary = at_summary.messages[3], at_summary.screen
    at_summary.conversation = new_conversation()
    assert OUTDATED in at_summary.tap("Book this visit", summary)
    assert "What is the problem?" in at_summary.tap("9:30 AM", times)
    at_summary.write("It leaks")
    at_summary.tap("Book this visit")
    assert len(bookings()) == 1


def test_a_list_from_long_ago(phone, working, service):
    answer = phone._send("Mon 7 Dec", f"book|{service['id']}|day|2026-12-07")
    assert "There are no free times on Monday, 7 December." in answer
    assert "On which day should we come?" in answer


@pytest.mark.parametrize(
    "action",
    [
        *("nonsense", "book|x", "book|ID|day|x", "book|ID|time|x", "book|ID|other", "edit|x"),
        *("booking|../profile", "move|x", "bookings|x|0|see", "services|x", "detail|x", "a|b|c"),
    ],
)
def test_an_action_that_we_never_sent_changes_nothing(at_summary, service, action, bookings):
    assert OUTDATED in at_summary._send("?", action.replace("ID", str(service["id"])))
    assert bookings() == []


# When something is down


class Broken(httpx.BaseTransport):
    def __init__(self, error):
        self.error = error

    def handle_request(self, request):
        raise self.error


@pytest.mark.parametrize(
    ("error", "answer"),
    [(httpx.ConnectError("down"), SORRY), (httpx.ReadTimeout("slow"), NO_ANSWER)],
)
def test_it_is_said_whether_a_booking_is_in_doubt(at_summary, monkeypatch, bookings, error, answer):
    """If the request was sent, it may have worked. Then nobody should simply book again."""
    real, summary = at_summary.conversation._backend._http.request, at_summary.screen

    def request(method, url, **more):
        if method == "POST":
            raise error
        return real(method, url, **more)

    monkeypatch.setattr(at_summary.conversation._backend._http, "request", request)
    assert at_summary.tap("Book this visit") == answer
    monkeypatch.undo()
    if answer == SORRY:
        at_summary.tap("Try again")
        assert len(bookings()) == 1
    else:
        assert at_summary.titles == ["My bookings"]
    assert summary.yes.startswith("confirm|")


def test_an_ok_to_an_error_books_nothing(at_summary, monkeypatch, ai, bookings):
    def request(*args, **more):
        raise httpx.ConnectError("down")

    monkeypatch.setattr(at_summary.conversation._backend._http, "request", request)
    assert at_summary.write("How long does it take?") == SORRY
    assert at_summary.titles == []
    monkeypatch.undo()
    ai.script = [says("Do you want to go on?")]
    at_summary.write("ok")
    assert bookings() == []
