"""Seeing, moving and cancelling booked visits on WhatsApp, with the real API."""

from datetime import timedelta

import pytest

from assistant.booking import OUTDATED
from customer_site.formatting import long_day, short_day
from tests.assistant.fakes import Phone, calls
from tests.helpers import ADMIN, MONDAY, TUESDAY

MOVED = f"{long_day(TUESDAY)} {TUESDAY.year} at 2:30 PM"


@pytest.fixture
def visit(working, known, book):
    """The customer has one visit."""
    return book(starts_at=f"{MONDAY}T10:00", issue_description="The tap is leaking.")


@pytest.fixture
def state(client):
    """What the admins see of a booking."""
    return lambda booking: client.get(f"{ADMIN}/bookings/{booking['reference']}").json()


def open_visit(phone):
    phone.write("hi")
    phone.tap("My bookings")
    return phone.tap("Tap repair")


# See


def test_visits_are_shown_after_the_login(phone, visit, client, known, newest_code, minutes_later):
    client.post("/api/v1/me/logout", headers=known)
    minutes_later()
    phone.write("hi")
    assert phone.tap("My bookings").startswith("Please log in first. There is no password")
    phone.write("customer@example.com")
    assert "These are your visits." in phone.write(newest_code())
    [choice] = phone.screen.choices
    assert choice.about == (
        f"{short_day(MONDAY)}, 10:00\N{NO-BREAK SPACE}AM · Confirmed · {visit['reference']}"
    )


def test_one_visit_with_everything_about_it(phone, visit):
    shown = open_visit(phone)
    for fact in (
        *("*Tap repair*", f"{long_day(MONDAY)} {MONDAY.year} at 10:00 AM", visit["reference"]),
        *("Status: Confirmed", "Takes about: 1 hour", "Price: ₹499", "Provider: Test Provider"),
        *("Address: 12 Example Street", "Problem: The tap is leaking.", "until 2 hours before"),
    ):
        assert fact in shown
    assert phone.titles == ["Move it", "Cancel it", "All my bookings"]


@pytest.mark.parametrize("typed", ["{}", " {}. ", "lower"])
def test_a_booking_id_opens_the_visit(phone, visit, typed):
    reference = visit["reference"]
    text = reference.lower() if typed == "lower" else typed.format(reference).replace(". ", " ")
    assert f"Booking ID: *{reference}*" in phone.write(text)


def test_nobody_sees_the_visit_of_somebody_else(new_conversation, visit, log_in, state):
    """Booking IDs count up, so anybody can guess one."""
    stranger = Phone(new_conversation(), customer="IN.2")
    log_in("IN.2", "stranger@example.com")
    reference = visit["reference"]
    answer = f"I can't find {reference} among your bookings."
    assert stranger.write(reference) == answer
    for action in (f"move|{reference}", f"cancel|{reference}"):
        assert stranger._send("?", action) == answer
    assert state(visit)["status"] == "confirmed"


def test_no_visits(phone, known):
    phone.write("hi")
    assert phone.tap("My bookings") == "You have no visits planned."
    assert phone.titles == ["Book a visit"]


def test_past_and_cancelled_visits_have_a_list_of_their_own(phone, visit):
    open_visit(phone)
    phone.tap("Cancel it")
    phone.tap("Yes, cancel it")
    assert phone.tap("My bookings") == "You have no visits planned."
    assert phone.tap("Past and cancelled") == "These are your past and cancelled visits."
    shown = phone.tap("Tap repair")
    assert "Status: Cancelled" in shown
    assert "Provider" not in shown
    assert phone.titles == ["All my bookings"]


def test_many_visits_have_pages(phone, working, known, book):
    for week in range(10):
        book(starts_at=f"{MONDAY + timedelta(weeks=week)}T10:00")
    phone.write("hi")
    phone.tap("My bookings")
    assert (len(phone.titles), phone.titles[-1]) == (9, "More visits")
    phone.tap("More visits")
    assert phone.titles == ["Tap repair", "Tap repair"]


# Move


def test_moving_a_visit(phone, visit, state, emails):
    open_visit(phone)
    assert "Move *Tap repair*\nNow: " in phone.tap("Move it")
    phone.tap(short_day(TUESDAY))
    question = phone.tap("2:30 PM")
    assert question.startswith("*Move this visit?*")
    assert f"To: *{MOVED}*" in question
    assert state(visit)["starts_at"].startswith(f"{MONDAY}T10:00")  # Not before they confirm.

    done = phone.tap("Yes, move it")
    assert done.startswith("✅ *Your visit is moved.*")
    assert MOVED in done
    assert state(visit)["starts_at"].startswith(f"{TUESDAY}T14:30")
    assert emails()[-1]["kind"] == "booking_rescheduled"


def test_a_visit_can_stay(phone, visit, state):
    open_visit(phone)
    phone.tap("Move it")
    phone.tap(short_day(TUESDAY))
    phone.tap("2:30 PM")
    question = phone.screen
    assert phone.write("no") == "Okay, your visit stays as it is."
    assert OUTDATED in phone.tap("Yes, move it", question)
    assert state(visit)["starts_at"].startswith(f"{MONDAY}T10:00")


def test_if_the_new_time_was_taken_others_are_offered(phone, visit, book, state):
    open_visit(phone)
    phone.tap("Move it")
    phone.tap(short_day(TUESDAY))
    phone.tap("2:30 PM")
    book(starts_at=f"{TUESDAY}T14:30", email="other@example.com")
    assert "Somebody just took this time" in phone.tap("Yes, move it")
    assert phone.titles[-1] == "Another day"
    phone.tap(phone.titles[0])
    phone.write("yes")
    assert not state(visit)["starts_at"].startswith(f"{MONDAY}T10:00")


# Cancel


def test_cancelling_with_a_reason(phone, visit, state, emails):
    open_visit(phone)
    question = phone.tap("Cancel it")
    assert "This cannot be undone." in question
    assert "Your reason: My neighbour has fixed it." in phone.write("My neighbour has fixed it.")
    assert state(visit)["status"] == "confirmed"  # A reason is not a yes.

    assert phone.tap("Yes, cancel it").startswith("*Your visit is cancelled.*")
    assert state(visit)["status"] == "cancelled"
    assert state(visit)["history"][-1]["note"] == "By the customer: My neighbour has fixed it."
    assert emails()[-1]["kind"] == "booking_cancelled"


@pytest.mark.parametrize(("typed", "status"), [("yes", "cancelled"), ("no", "confirmed")])
def test_cancelling_without_a_reason(phone, visit, state, typed, status):
    open_visit(phone)
    phone.tap("Cancel it")
    phone.write(typed)
    assert state(visit)["status"] == status


def test_the_word_cancel_can_mean_both_so_it_only_asks_again(phone, visit, state):
    open_visit(phone)
    question = phone.tap("Cancel it")
    assert phone.write("Cancel") == question
    assert state(visit)["status"] == "confirmed"


def test_two_taps_cancel_once(phone, visit, state):
    open_visit(phone)
    phone.tap("Cancel it")
    question = phone.screen
    phone.tap("Yes, cancel it")
    assert OUTDATED in phone.tap("Yes, cancel it", question)
    assert len(state(visit)["history"]) == 2


# When it is not possible


def test_too_late(phone, visit, make_late, db):
    make_late(visit)
    shown = open_visit(phone)
    assert "It is too late to change this visit here. Please contact us." in shown
    assert phone.titles == ["Contact us", "All my bookings"]
    reference = visit["reference"]
    for action in (f"move|{reference}", f"cancel|{reference}"):
        assert "It is too late to change this visit" in phone._send("?", action)


def test_the_last_moment_to_change_a_visit_can_pass_while_they_decide(
    phone, visit, make_late, state
):
    open_visit(phone)
    phone.tap("Cancel it")
    make_late(visit)
    answer = phone.tap("Yes, cancel it")
    assert "Changes are possible until 120 minutes before the booking starts." in answer
    assert state(visit)["status"] == "confirmed"


def test_if_we_cannot_come_the_customer_chooses_a_new_time(phone, visit, working, add_time_off):
    add_time_off(working, f"{MONDAY}T00:00", f"{MONDAY}T23:00")
    phone.write("hi")
    assert "We can't come at the time of one of them." in phone.tap("My bookings")
    shown = phone.tap("Tap repair")
    assert "Status: New time needed" in shown
    assert "We are sorry: we can't come at this time any more." in shown
    phone.tap("Move it")
    phone.tap(short_day(TUESDAY))
    phone.tap("2:30 PM")
    assert "Status: Confirmed" in phone.tap("Yes, move it")


# Started by the AI


@pytest.mark.parametrize("with_id", [True, False])
def test_the_ai_only_opens_the_question(phone, visit, ai, state, with_id):
    given = {"booking_id": visit["reference"]} if with_id else {}
    ai.script = [calls("cancel_booking", **given)]
    assert phone.write("please cancel my tap repair").startswith("*Cancel this visit?*")
    assert state(visit)["status"] == "confirmed"


def test_the_ai_understands_a_new_time(phone, visit, ai, state):
    given = {"booking_id": visit["reference"], "day": str(TUESDAY), "time": "14:30"}
    ai.script = [calls("move_booking", **given)]
    assert f"To: *{MOVED}*" in phone.write("can you come on tuesday at half past two instead")
    phone.write("yes")
    assert state(visit)["starts_at"].startswith(f"{TUESDAY}T14:30")


def test_with_several_visits_the_customer_says_which_one(phone, visit, book, ai):
    other = book(starts_at=f"{TUESDAY}T14:00")
    ai.script = [calls("cancel_booking")]
    assert phone.write("cancel my visit") == "Which visit do you want to cancel?"
    assert [c.action for c in phone.screen.choices] == [
        f"cancel|{visit['reference']}",
        f"cancel|{other['reference']}",
    ]


def test_if_it_is_too_late_for_all_of_them_it_says_so(phone, visit, make_late, ai):
    make_late(visit)
    ai.script = [calls("move_booking")]
    answer = phone.write("move my visit")
    assert answer.startswith("It is too late to move a visit here. Please contact us.")
    assert phone.screen.choices[0].action == f"booking|{visit['reference']}"
