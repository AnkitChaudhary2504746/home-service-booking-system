"""The Streamlit page, clicked through like a customer, against the real backend."""

import re
from datetime import datetime, timedelta

import httpx
import pytest

from tests.customer_site.visitor import (
    EMAIL,
    book_visit,
    bookings,
    choose_monday,
    click,
    emailed_code,
    fill_in,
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
    book_visit(page)

    [booking] = bookings(client)
    assert booking["reference"] in text(page)
    assert booking["starts_at"].startswith(f"{MONDAY}T09:30")
    assert booking["customer"]["email"] == EMAIL
    assert "Your visit is confirmed." in text(page)


def test_the_form_is_empty_for_the_next_person(page, client):
    book_visit(page)
    click(page, "Book another visit")

    assert page.text_input(key="book_email").value == ""
    assert "Not chosen yet" in text(page)


def test_a_service_and_a_time_are_needed(page, client):
    click(page, "Book this visit")
    assert "Please choose a service first." in text(page)

    click(page, "Choose Tap repair")
    click(page, "Book this visit")
    assert "Please choose a time first." in text(page)
    assert bookings(client) == []


def test_wrong_details_are_marked_and_the_rest_is_kept(page, client):
    click(page, "Choose Tap repair")
    choose_monday(page, "09:30")
    fill_in(page, email="not-an-address", mobile_number="12", name="x" * 200)
    click(page, "Book this visit")

    shown = text(page)
    assert "Please enter a valid email address" in shown
    assert "7 to 15 digits" in shown
    assert "This is too long" in shown
    assert "Please enter the full address" not in shown
    assert page.text_input(key="book_address").value == "12 Example Street, Ahmedabad"
    assert bookings(client) == []


def test_a_time_that_was_just_taken_offers_others(page, client, booking_form):
    click(page, "Choose Tap repair")
    choose_monday(page, "09:30")
    fill_in(page)
    other = {
        **booking_form,
        "email": "faster@example.com",
        "starts_at": f"{MONDAY}T09:30:00",
    }
    assert client.post("/api/v1/bookings", json=other).status_code == 201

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
    assert "No free times in these 7 days" in text(page)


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
    assert client.post("/api/v1/bookings", json=other).status_code == 201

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
