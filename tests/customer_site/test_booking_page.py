"""The Streamlit page, clicked through like a customer, against the real backend."""

import re
from datetime import UTC, datetime, timedelta

import httpx
import pytest
import streamlit as st
from sqlalchemy import update

from app.modules.accounts.models import CustomerLogin
from customer_site import login_cookie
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
    go_to,
    log_in,
    text,
)
from tests.helpers import ADMIN, MONDAY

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

    assert page.text_area(key="book_issue_description").value == ""
    assert "Not chosen yet" in text(page)
    # Only the details of the account are filled in again.
    assert page.text_input(key="book_name").value == "Test Customer"


# Without an account


def test_a_visitor_sees_times_and_prices_but_cannot_book(page, client):
    click(page, "Choose Tap repair")
    choose_monday(page, "09:30")

    assert "₹499" in text(page)
    assert "3. Log in or register" in text(page)
    assert "Book this visit" not in [button.label for button in page.button]
    assert not [field for field in page.text_input if field.key.startswith("book_")]
    assert bookings(client) == []


def test_the_choice_stays_while_logging_in_on_the_same_page(page, client):
    click(page, "Choose Tap repair")
    choose_monday(page, "09:30")
    enter_code(page, client, "new@example.com")

    assert "3. Where, and who?" in text(page)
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
    assert "3. Log in or register" in text(page)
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
    go_to(page, "My details")
    assert "Welcome! Who are you?" in text(page)
    assert [page.text_input(key=f"profile_{name}").value for name in PERSON] == ["", "", ""]


def test_a_service_and_a_time_are_needed(page, client):
    enter_code(page, client)
    click(page, "Book this visit")
    assert "Please choose a service first." in text(page)

    click(page, "Choose Tap repair")
    click(page, "Book this visit")
    assert "Please choose a time first." in text(page)
    assert bookings(client) == []


def test_wrong_details_are_marked_and_the_rest_is_kept(page, client):
    click(page, "Choose Tap repair")
    choose_monday(page, "09:30")
    enter_code(page, client)
    fill_in(page, mobile_number="12", name="x" * 200)
    click(page, "Book this visit")

    shown = text(page)
    assert "7 to 15 digits" in shown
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
