"""What an admin changes must show on the customer's open page, without a delay."""

import pytest
from sqlalchemy import update

from app.modules.providers.models import Provider
from customer_site import api
from tests.customer_site.visitor import (
    book_visit,
    bookings,
    choose_monday,
    click,
    enter_code,
    fill_in,
    free_days,
    log_in,
    text,
)
from tests.helpers import ADMIN, MONDAY


@pytest.fixture
def change_service(client, service):
    def _change(**changes):
        response = client.patch(f"{ADMIN}/services/{service['id']}", json=changes)
        assert response.status_code == 200, response.text

    return _change


@pytest.fixture
def ready_page(page, client, create_service):
    """Everything is filled in, and only the last click is missing."""
    create_service(name="Drain cleaning")
    page.run()
    click(page, "Choose Tap repair")
    choose_monday(page, "09:30")
    enter_code(page, client)
    fill_in(page)
    return page


def test_a_service_that_is_switched_off_disappears_at_once(page, create_service, change_service):
    create_service(name="Drain cleaning")
    page.run()
    assert "Choose Tap repair" in text(page)

    change_service(is_active=False)
    page.run()
    assert "Tap repair" not in text(page)
    assert "Choose Drain cleaning" in text(page)

    change_service(is_active=True)
    page.run()
    assert "Choose Tap repair" in text(page)


def test_switching_off_a_category_hides_its_services(page, client, category):
    client.patch(f"{ADMIN}/categories/{category['id']}", json={"is_active": False})
    page.run()
    assert "Tap repair" not in text(page)


def test_the_chosen_service_is_switched_off(ready_page, client, change_service):
    change_service(is_active=False)
    ready_page.run()

    assert not ready_page.exception
    assert ready_page.warning[0].value.startswith("The service you chose is no longer offered")
    assert "Not chosen yet" in text(ready_page)

    click(ready_page, "Choose Drain cleaning")
    assert not ready_page.warning

    change_service(is_active=True)
    click(ready_page, "Change service")
    click(ready_page, "Choose Tap repair")
    choose_monday(ready_page, "09:30")
    assert ready_page.text_input(key="book_name").value == "Test Customer"  # still there


def test_it_is_switched_off_just_before_the_last_click(ready_page, client, change_service):
    change_service(is_active=False)
    click(ready_page, "Book this visit")
    assert "Nothing was booked" in text(ready_page)
    assert bookings(client) == []


def test_it_is_switched_off_between_two_requests(page, monkeypatch, change_service):
    """The list still had the service, but its free times are already gone."""
    old_list = api.list_services()
    monkeypatch.setattr(api, "list_services", lambda: old_list)
    change_service(is_active=False)
    click(page, "Choose Tap repair")
    assert "no longer offered" in text(page)


def test_nobody_books_at_a_price_they_have_not_seen(ready_page, client, change_service):
    change_service(price="999.00")
    click(ready_page, "Book this visit")
    assert "This service was just changed. Nothing was booked." in text(ready_page)
    assert "₹999" in text(ready_page)
    assert bookings(client) == []

    click(ready_page, "Book this visit")
    assert "Your visit is confirmed." in text(ready_page)
    assert bookings(client)[0]["price"] == "999.00"


def test_a_booked_visit_stays_when_its_service_is_switched_off(page, client, change_service):
    book_visit(page, client)
    change_service(is_active=False)
    log_in(page, client)
    assert "Tap repair" in text(page)

    click(page, "Open BK-")
    page.pills(key="change_kind").set_value("move").run()
    assert free_days(page)  # moving still works, see test_new_time.py
    page.pills(key="change_kind").set_value("cancel").run()
    click(page, "Cancel my visit")
    assert "Your visit is cancelled." in text(page)


def test_the_admin_writes_the_headline_and_the_contact_details(page, client):
    assert "Need help?" not in text(page)
    texts = {
        "booking_headline": "We fix <everything>",
        "booking_intro": "Pick a time.",
        "contact_phone": "+91 98765 00000",
        "contact_email": "help@example.com",
    }
    assert client.patch(f"{ADMIN}/settings", json=texts).status_code == 200
    page.run()

    shown = text(page)
    assert "We fix &lt;everything&gt;" in shown
    assert "Pick a time." in shown
    assert 'href="tel:+919876500000"' in shown
    assert 'href="mailto:help@example.com"' in shown


def test_both_sides_show_the_same_status_and_provider(
    page, client, db, create_provider, service, set_hours, make_late
):
    book_visit(page, client)
    [booking] = bookings(client)
    assert (booking["status"], booking["provider"]["name"]) == ("confirmed", "Test Provider")
    assert "Confirmed" in text(page)
    assert "Test Provider" in text(page)
    log_in(page, client)
    assert "9:30 AM with Test Provider" in text(page)

    # Somebody else takes the job: the customer's open page follows.
    second = create_provider(name="Second", email="second@example.com", service_ids=[service["id"]])
    # A name from before the rules for names.
    db.execute(update(Provider).where(Provider.id == second["id"]).values(name="Second <Provider>"))
    db.commit()
    set_hours(second, {"weekday": "monday", "start_time": "09:00", "end_time": "12:00"})
    url = f"{ADMIN}/bookings/{booking['reference']}"
    changed = client.post(f"{url}/assign", json={"provider_id": second["id"]}).json()
    assert changed["status"] == "confirmed"
    page.run()
    assert "with Second &lt;Provider&gt;" in text(page)

    make_late(booking)
    client.post(f"{url}/status", json={"status": "in_progress"})
    page.run()
    assert "In progress" in text(page)

    click(page, "Open BK-")
    assert "Second &lt;Provider&gt;" in text(page)


def test_a_cancelled_visit_has_no_provider(page, client):
    book_visit(page, client)
    [booking] = bookings(client)
    url = f"{ADMIN}/bookings/{booking['reference']}/status"
    client.post(url, json={"status": "cancelled"})
    log_in(page, client)
    assert "Cancelled" in text(page)
    assert "Test Provider" not in text(page)


def test_the_customer_cannot_look_further_ahead_than_the_admin_allows(page, client):
    def later():
        [button] = [button for button in page.button if button.label == "Later"]
        return button

    client.patch(f"{ADMIN}/settings", json={"booking_days_ahead": 8})
    click(page, "Choose ")
    assert not later().disabled

    click(page, "Later")
    assert later().disabled
    assert len(free_days(page)) == 2  # days 7 and 8

    # The admin shortens the period while this page is open.
    client.patch(f"{ADMIN}/settings", json={"booking_days_ahead": 1})
    page.run()
    assert not page.exception, page.exception
    assert later().disabled
    assert MONDAY not in free_days(page)
