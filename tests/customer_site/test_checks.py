"""Fields say what is wrong as soon as the customer leaves them."""

import pytest
from sqlalchemy import update

from app.modules.customers.models import Customer
from customer_site import api, checks
from tests.customer_site.visitor import (
    book_visit,
    bookings,
    choose_monday,
    click,
    emailed_code,
    enter_code,
    go_to,
    log_in,
    text,
)
from tests.helpers import ADMIN

DIGITS = "Please enter the 10 digits after +91."


@pytest.fixture
def form(page, client):
    """A new customer at the last step of the booking form."""
    click(page, "Choose Tap repair")
    choose_monday(page, "09:30")
    enter_code(page, client, "new@example.com")
    return page


def test_a_wrong_field_is_marked_when_the_customer_leaves_it(form):
    assert DIGITS not in text(form)
    form.text_input(key="book_mobile_number").set_value("98765").run()
    assert DIGITS in text(form)
    assert "Please enter the full address." not in text(form)  # they were not there yet

    form.text_input(key="book_mobile_number").set_value("9876500001").run()
    assert DIGITS not in text(form)


def test_nothing_is_sent_while_something_is_wrong(form, client, monkeypatch):
    monkeypatch.setattr(api, "create_booking", lambda *_: pytest.fail("It was sent"))
    click(form, "Book this visit")

    shown = text(form)
    assert "correct the fields marked in the form" in shown
    assert "with letters only" in shown
    assert DIGITS in shown
    assert "Please enter the full address." in shown
    assert "what is wrong." in shown
    assert bookings(client) == []


def test_the_backend_gets_the_whole_number(page, client):
    book_visit(page, client)
    [booking] = bookings(client)
    assert booking["contact_mobile_number"] == "+919876500001"


def test_a_message_does_not_move_the_other_fields(form):
    """Otherwise the browser would lose what the customer is typing in the next one."""
    details = [box for box in _boxes(form.main) if box.proto.id.endswith("-details")][0]
    before = len(details.children)
    form.text_input(key="book_address").set_value("12").run()
    assert "Please enter the full address." in text(form)
    details = [box for box in _boxes(form.main) if box.proto.id.endswith("-details")][0]
    assert len(details.children) == before


def _boxes(block):
    for child in getattr(block, "children", {}).values():
        if child.type == "flex_container":
            yield child
        yield from _boxes(child)


def test_a_customer_with_an_old_number_is_asked_for_the_right_one(page, client, db, book):
    book()
    db.execute(update(Customer).values(mobile_number="898989898989"))
    db.commit()
    log_in(page, client)
    go_to(page, "Book a visit")
    click(page, "Choose Tap repair")
    choose_monday(page, "11:00")

    assert DIGITS in text(page)
    page.text_input(key="book_mobile_number").set_value("9876500002")
    page.text_area(key="book_issue_description").set_value("The tap is leaking.")
    click(page, "Book this visit")
    assert "Your visit is confirmed." in text(page)


def test_the_country_code_is_a_setting(form, client):
    client.patch(f"{ADMIN}/settings", json={"country_code": "+971", "mobile_digits": 9})
    form.text_input(key="book_mobile_number").set_value("9876500001").run()
    assert "Please enter the 9 digits after +971." in text(form)
    assert '--country-code: "+971"' in text(form)


def test_a_wrong_email_or_an_incomplete_code_is_not_sent(page, client, monkeypatch):
    go_to(page, "Log in")
    page.text_input(key="login_email").set_value("name@example")
    click(page, "Email me a code")
    assert checks.WRONG_EMAIL in text(page)
    assert client.get(f"{ADMIN}/emails").json()["total"] == 0

    page.text_input(key="login_email").set_value("name@example.com")
    click(page, "Email me a code")
    for _ in range(6):  # Six wrong codes would block even the right one.
        page.text_input(key="login_code").set_value("12345")
        click(page, "Log in")
        assert checks.WRONG_CODE in text(page)
    page.text_input(key="login_code").set_value(emailed_code(client))
    click(page, "Log in")
    assert "Welcome! Who are you?" in text(page)


@pytest.mark.parametrize(
    ("typed", "digits"),
    [
        ("98765 00001", "9876500001"),
        ("+91 98765-00001", "9876500001"),
        ("919876500001", "9876500001"),
        ("098765 00001", "9876500001"),
        ("9187654321", "9187654321"),
        ("", ""),
    ],
)
def test_mobile_digits(client, typed, digits):
    business = api.Business(**client.get("/api/v1/business").json())
    assert checks.mobile_digits(typed, business) == digits
    assert checks.full_mobile(typed, business) == (f"+91{digits}" if digits else "")


@pytest.mark.parametrize("email", ["name@example.com", "a.b+c@mail.example.co.in"])
def test_right_emails(email):
    assert checks.is_email(email)


@pytest.mark.parametrize("email", ["name", "name@example", "a@b..com", "a b@example.com", ""])
def test_wrong_emails(email):
    assert not checks.is_email(email)
