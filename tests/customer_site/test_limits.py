"""What a customer sees after too many attempts, and how the backend tells customers apart."""

import pytest
from sqlalchemy import update

from app.core.rate_limits import VisitorRequests
from customer_site import api
from tests.customer_site.visitor import book_visit, choose_monday, click, fill_in, go_to, text


@pytest.fixture
def use_up(db):
    """Pretend that this visitor already did everything too often."""

    def _use_up():
        db.execute(update(VisitorRequests).values(count=1000))
        db.commit()

    return _use_up


def ask_for_login_code(page):
    go_to(page, "Log in")
    page.text_input(key="login_email").set_value("customer@example.com")
    click(page, "Email me a code")


def test_too_many_codes_are_explained(page, use_up):
    ask_for_login_code(page)
    use_up()
    click(page, "Send a new code")
    assert "Too many attempts. Please try again in 60 minutes." in text(page)


def test_too_many_tries_do_not_look_like_a_wrong_code(page, use_up):
    ask_for_login_code(page)
    page.text_input(key="login_code").set_value("000000")
    click(page, "Log in")
    assert "wrong or has expired" in text(page)

    use_up()
    click(page, "Log in")
    assert "Too many attempts" in text(page)
    assert "wrong or has expired" not in text(page)


def test_too_many_bookings_are_explained(page, client, use_up):
    book_visit(page, client)
    use_up()
    click(page, "Book another visit")
    click(page, "Choose Tap repair")
    choose_monday(page, "11:00")
    fill_in(page)
    click(page, "Book this visit")
    assert "Too many attempts" in text(page)


def test_customers_are_told_apart_by_their_own_address(client, monkeypatch):
    """All of them come through the server of this page, so it has to pass their address on."""
    sent = []
    real = client.request
    monkeypatch.setattr(api, "get_client", lambda: client)
    monkeypatch.setattr(
        client, "request", lambda *args, **kw: sent.append(kw["headers"]) or real(*args, **kw)
    )

    monkeypatch.setattr(api, "_visitor_address", lambda: "203.0.113.7")
    api.get_business()
    monkeypatch.setattr(api, "_visitor_address", lambda: None)
    api.get_business()

    assert sent == [{"X-Forwarded-For": "203.0.113.7"}, {}]
