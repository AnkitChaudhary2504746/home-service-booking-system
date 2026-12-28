"""The Streamlit page, clicked through like a customer, against the real backend."""

import re
from datetime import UTC, datetime, timedelta

import httpx
import pytest
import streamlit as st
from sqlalchemy import update

from app.modules.accounts.models import CustomerLogin
from customer_site import calendar_file, login_cookie
from customer_site.formatting import short_day
from customer_site.views.book import PERSON
from tests.customer_site.visitor import (
    EMAIL,
    book_visit,
    bookings,
    choose_monday,
    click,
    emailed_code,
    enter_code,
    fill_in,
    free_days,
    go_to,
    log_in,
    text,
)
from tests.helpers import ADMIN, MONDAY, TUESDAY

# Booking


def test_the_page_shows_what_the_admin_entered(client, page):
    client.patch(f"{ADMIN}/settings", json={"company_name": "Fix <It>", "currency": "EUR"})
    page.run()

    assert "Fix &lt;It&gt;" in text(page)
    assert "Fix a leaking tap." in text(page)
    assert "€499" in text(page)


def test_book_a_visit(page, client):
    book_visit(page, client)

    [booking] = bookings(client)
    assert booking["reference"] in text(page)
    assert booking["starts_at"].startswith(f"{MONDAY}T09:30")
    assert booking["customer"]["email"] == EMAIL
    assert "Your visit is confirmed." in text(page)


def test_the_form_is_empty_for_the_next_person(page, client):
    book_visit(page, client)
    click(page, "Book another visit")

    assert "Not chosen yet" in text(page)
    click(page, "Choose Tap repair")
    choose_monday(page, "11:00")
    assert page.text_area(key="book_issue_description").value == ""
    # Only the details of the account are there again.
    assert "Test Customer" in text(page)


# One step at a time


def test_a_finished_step_folds_and_can_be_opened_again(page):
    assert "1 hour" in text(page)
    assert free_days(page) == []

    click(page, "Choose Tap repair")
    assert "Choose Tap repair" not in text(page)
    assert free_days(page)

    choose_monday(page, "09:30")
    assert free_days(page) == []
    assert f"{short_day(MONDAY)}, 9:30 AM" in text(page)

    click(page, "Change time")
    choose_monday(page, "11:00")
    assert f"{short_day(MONDAY)}, 11:00 AM" in text(page)


def test_a_step_has_the_same_boxes_in_every_state(page):
    """If a box turned from a list into a line, the browser would show the old list in the new line
    until the whole page is there. A customer sees that as a jump."""

    def boxes():
        [steps] = [box for box in _boxes(page.main) if box.proto.id.endswith("-steps")]
        return [
            [_direction(step), *[_direction(box) for box in step.children.values()]]
            for step in steps.children.values()
        ]

    first = boxes()
    assert first == [["VERTICAL", "HORIZONTAL", "VERTICAL"]] * 3
    click(page, "Choose Tap repair")
    assert boxes() == first
    choose_monday(page, "09:30")
    assert boxes() == first


def _boxes(block):
    for child in getattr(block, "children", {}).values():
        if child.type == "flex_container":
            yield child
        yield from _boxes(child)


def _direction(box):
    container = box.proto.flex_container
    return container.Direction.Name(container.direction)


def test_only_another_service_needs_a_new_time(page, create_service, provider, client):
    other = create_service(name="Drain cleaning")
    ids = [service["id"] for service in provider["services"]] + [other["id"]]
    client.patch(f"{ADMIN}/providers/{provider['id']}", json={"service_ids": ids})
    page.run()
    click(page, "Choose Tap repair")
    choose_monday(page, "09:30")

    click(page, "Change service")
    click(page, "Keep Tap repair")
    assert "9:30 AM" in text(page)

    click(page, "Change service")
    click(page, "Choose Drain cleaning")
    assert free_days(page)  # the time has to be chosen again


def test_a_time_that_is_taken_meanwhile_is_not_kept(page, client, booking_form):
    click(page, "Choose Tap repair")
    choose_monday(page, "09:30")
    other = {**booking_form, "email": "faster@example.com", "starts_at": f"{MONDAY}T09:30:00"}
    assert client.post(f"{ADMIN}/bookings", json=other).status_code == 201

    page.run()

    assert "was just taken" in page.warning[0].value
    assert "Log in or register" in text(page)
    assert free_days(page)


def test_full_days_are_shown_but_cannot_be_chosen(page, provider, add_time_off):
    add_time_off(provider, f"{MONDAY}T00:00:00", f"{TUESDAY}T00:00:00")
    click(page, "Choose Tap repair")
    while not [b for b in page.button if b.key == f"book_tile_{MONDAY}"]:
        click(page, "Later")
    assert page.button(key=f"book_tile_{MONDAY}").disabled
    assert free_days(page) != []


def test_the_visit_can_be_added_to_a_calendar(client, page):
    book_visit(page, client)
    booked = page.session_state["booked"].model_copy(
        update={"address": "Flat 2, Tower A;\nEND:VCALENDAR", "reference": "BK-2026-00007"}
    )

    file = calendar_file.create(booked, "Fix, It")

    lines = file.split("\r\n")
    assert f"DTSTART:{MONDAY:%Y%m%d}T040000Z" in lines  # 9:30 in India
    assert "SUMMARY:Tap repair\\, Fix\\, It" in lines
    assert "LOCATION:Flat 2\\, Tower A\\;\\nEND:VCALENDAR" in lines
    assert lines.count("END:VCALENDAR") == 1
    assert all(len(line.encode()) <= 75 for line in lines)


# Without an account


def test_a_visitor_sees_times_and_prices_but_cannot_book(page, client):
    click(page, "Choose Tap repair")
    choose_monday(page, "09:30")

    assert "₹499" in text(page)
    assert "Log in or register" in text(page)
    assert "Book this visit" not in [button.label for button in page.button]
    assert not [field for field in page.text_input if field.key.startswith("book_")]
    assert bookings(client) == []


def test_the_choice_stays_while_logging_in_on_the_same_page(page, client):
    click(page, "Choose Tap repair")
    choose_monday(page, "09:30")
    enter_code(page, client, "new@example.com")

    assert "Where, and who?" in text(page)
    assert "Not chosen yet" not in text(page)
    fill_in(page)
    click(page, "Book this visit")
    assert "Your visit is confirmed." in text(page)
    [booking] = bookings(client)
    assert booking["customer"]["email"] == "new@example.com"
    assert booking["starts_at"].startswith(f"{MONDAY}T09:30")


def test_the_form_keeps_its_place_after_the_login(page, client, monkeypatch):
    """The cookie is written by an element that is only there once. If it moved the others, the
    browser would build the form again and lose what the customer is typing at that moment."""
    monkeypatch.setattr(login_cookie, "write", lambda token: st.html("<i>cookie</i>"))
    click(page, "Choose Tap repair")
    choose_monday(page, "09:30")
    enter_code(page, client)
    just_logged_in = len(page.main.children)

    page.run()

    assert len(page.main.children) == just_logged_in


def test_the_choice_stays_while_logging_in_on_the_other_page(page, client):
    click(page, "Choose Tap repair")
    choose_monday(page, "09:30")
    log_in(page, client)
    go_to(page, "Book a visit")
    assert "Not chosen yet" not in text(page)


def test_a_login_that_ended_elsewhere_books_nothing(page, client, db):
    click(page, "Choose Tap repair")
    choose_monday(page, "09:30")
    enter_code(page, client)
    fill_in(page)
    db.execute(update(CustomerLogin).values(token_expires_at=datetime.now(UTC)))
    db.commit()

    click(page, "Book this visit")

    assert bookings(client) == []
    assert "Your login has ended." in text(page)
    assert "Log in or register" in text(page)
    assert "Not chosen yet" not in text(page)


def test_the_next_person_in_the_same_tab_sees_nothing_of_the_last_one(page, client, book, db):
    """The login ends while they book, and then somebody else logs in at the same computer."""
    book(starts_at=f"{MONDAY}T11:00", address="1 Secret Street")
    log_in(page, client)
    go_to(page, "My details")
    go_to(page, "Book a visit")
    click(page, "Choose Tap repair")
    choose_monday(page, "09:30")
    page.text_area(key="book_issue_description").set_value("My secret problem").run()
    db.execute(update(CustomerLogin).values(token_expires_at=datetime.now(UTC)))
    db.commit()
    click(page, "Book this visit")
    assert "Your login has ended." in text(page)

    enter_code(page, client, "next@example.com")

    assert page.text_area(key="book_issue_description").value == ""
    assert page.text_input(key="book_address").value == ""
    assert "1 Secret Street" not in text(page)
    go_to(page, "My details")
    assert "Welcome! Who are you?" in text(page)
    assert [page.text_input(key=f"profile_{name}").value for name in PERSON] == ["", "", ""]


def test_the_visit_can_only_be_booked_after_the_other_steps(page, client):
    log_in(page, client)
    go_to(page, "Book a visit")
    for step in ("Tap repair", "a time"):
        assert "Book this visit" not in [button.label for button in page.button]
        click(page, f"Choose {step}") if step == "Tap repair" else choose_monday(page, "09:30")
    assert "Book this visit" in [button.label for button in page.button]


def test_wrong_details_are_marked_and_the_rest_is_kept(page, client):
    click(page, "Choose Tap repair")
    choose_monday(page, "09:30")
    enter_code(page, client)
    fill_in(page, mobile_number="12", name="x" * 200)
    click(page, "Book this visit")

    shown = text(page)
    assert "Please enter the 10 digits after +91." in shown
    assert "This is too long" in shown
    assert "Please enter the full address" not in shown
    assert page.text_input(key="book_address").value == "12 Example Street, Ahmedabad"
    assert bookings(client) == []


def test_a_time_that_was_just_taken_offers_others(page, client, booking_form):
    click(page, "Choose Tap repair")
    choose_monday(page, "09:30")
    enter_code(page, client)
    fill_in(page)
    other = {
        **booking_form,
        "email": "faster@example.com",
        "starts_at": f"{MONDAY}T09:30:00",
    }
    assert client.post(f"{ADMIN}/bookings", json=other).status_code == 201

    click(page, "Book this visit")
    assert "Somebody just took this time" in text(page)

    [first, *_] = [b for b in page.button if b.key.startswith("book_suggestion_")]
    first.click().run()
    assert "Somebody just took this time" not in text(page)
    click(page, "Book this visit")
    assert "Your visit is confirmed." in text(page)
    assert len(bookings(client)) == 2


def test_no_free_times(page, client, provider, add_time_off):
    add_time_off(
        provider,
        f"{datetime.now().date() - timedelta(days=1)}T00:00:00",
        f"{MONDAY + timedelta(days=60)}T00:00:00",
    )
    click(page, "Choose Tap repair")
    assert "No free times on these days" in text(page)


def test_nothing_to_book(page, client, service):
    client.patch(f"{ADMIN}/services/{service['id']}", json={"is_active": False})
    page.run()
    assert "nothing to book" in text(page)


# One booking


def test_open_a_booking_with_the_emailed_code(my_booking, client):
    [booking] = bookings(client)
    shown = text(my_booking)
    assert booking["reference"] in shown
    assert "The tap is leaking." in shown
    assert "Confirmed" in shown
    assert "Test Provider" in shown
    assert "provider@example.com" not in shown  # the name is enough


def test_a_wrong_code_opens_nothing(code_page, client):
    code_page.text_input(key="one_code").set_value(
        "000000" if emailed_code(client, "access_code") != "000000" else "111111"
    )
    click(code_page, "Open my booking")

    assert "wrong or has expired" in text(code_page)
    assert "The tap is leaking." not in text(code_page)


def test_unknown_details_get_the_same_answer(code_page):
    known = text(code_page)
    click(code_page, "Use another email")
    code_page.text_input(key="one_reference").set_value("bk-2026-99999")
    code_page.text_input(key="one_email").set_value("nobody@example.com")
    click(code_page, "Email me a code")

    [reference] = set(re.findall(r"BK-\d{4}-\d{5}", known))
    same = known.replace(reference, "BK-2026-99999").replace(EMAIL, "nobody@example.com")
    assert text(code_page) == same


def test_a_mistyped_booking_id_is_explained(code_page):
    click(code_page, "Use another email")
    code_page.text_input(key="one_reference").set_value("125")
    click(code_page, "Email me a code")
    assert "looks like BK-2026-00125" in text(code_page)


def test_move_a_booking(my_booking, client):
    my_booking.pills(key="change_kind").set_value("move").run()
    choose_monday(my_booking, "11:00")
    click(my_booking, "Move to")

    assert "Your visit is moved." in text(my_booking)
    assert bookings(client)[0]["starts_at"].startswith(f"{MONDAY}T11:00")


def test_moving_to_a_time_that_was_just_taken_offers_others(my_booking, client, booking_form):
    my_booking.pills(key="change_kind").set_value("move").run()
    choose_monday(my_booking, "11:00")
    other = {**booking_form, "email": "faster@example.com", "starts_at": f"{MONDAY}T11:00:00"}
    assert client.post(f"{ADMIN}/bookings", json=other).status_code == 201

    click(my_booking, "Move to")
    assert "Somebody just took this time" in text(my_booking)
    [first, *_] = [b for b in my_booking.button if b.key.startswith("move_suggestion_")]
    first.click().run()
    click(my_booking, "Move to")
    assert "Your visit is moved." in text(my_booking)


def test_cancel_a_booking(my_booking, client):
    my_booking.pills(key="change_kind").set_value("cancel").run()
    my_booking.text_area(key="change_reason").set_value("The tap is fixed.")
    click(my_booking, "Cancel my visit")

    assert "Your visit is cancelled." in text(my_booking)
    assert "This booking is cancelled." in text(my_booking)
    [booking] = bookings(client)
    assert booking["status"] == "cancelled"
    history = client.get(f"{ADMIN}/bookings/{booking['reference']}").json()["history"]
    assert "The tap is fixed." in str(history)


def test_too_late_to_change(my_booking, client):
    client.patch(f"{ADMIN}/settings", json={"customer_change_notice_minutes": 43_200})
    my_booking.run()

    assert "too late to change this visit" in text(my_booking)
    assert "Cancel it" not in text(my_booking)


def test_closing_the_page_forgets_the_booking(code_page, client):
    code_page.text_input(key="one_code").set_value(emailed_code(client, "access_code"))
    click(code_page, "Open my booking")
    click(code_page, "Close this page")

    assert "The tap is leaking." not in text(code_page)
    assert "one_access" not in code_page.session_state


# When the backend has problems


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (httpx.ConnectError("down"), "Nothing was booked"),
        (httpx.ReadTimeout("slow"), "check your email before you try again"),
    ],
)
def test_the_backend_does_not_answer_while_booking(page, client, monkeypatch, error, message):
    click(page, "Choose Tap repair")
    choose_monday(page, "09:30")
    enter_code(page, client)
    fill_in(page)

    def fail_to_post(method, *args, **kwargs):
        if method == "POST":
            raise error
        return httpx.Client.request(client, method, *args, **kwargs)

    monkeypatch.setattr(client, "request", fail_to_post)
    click(page, "Book this visit")
    assert message in text(page)
    assert page.text_input(key="book_name").value == "Test Customer"


def test_the_backend_is_down(page, client, monkeypatch):
    def fail(*args, **kwargs):
        raise httpx.ConnectError("down")

    monkeypatch.setattr(client, "request", fail)
    page.run()
    assert "can't show this page right now" in text(page)
    assert not page.exception
