"""The provider is away and nobody else is free, so the customer chooses a new time."""

import pytest

from tests.customer_site.visitor import book_visit, bookings, choose, click, free_days, log_in, text
from tests.helpers import ADMIN, MONDAY, TUESDAY


@pytest.fixture
def send_provider_away(client, provider, add_time_off):
    # However close it is, this visit may be moved: we are the ones who cannot come.
    client.patch(f"{ADMIN}/settings", json={"customer_change_notice_minutes": 43_200})
    return lambda: add_time_off(provider, f"{MONDAY}T00:00", f"{TUESDAY}T00:00")


def test_the_customer_chooses_a_new_time(my_booking, client, send_provider_away):
    send_provider_away()
    my_booking.run()

    assert "New time needed" in text(my_booking)
    assert "we can't come at this time any more" in my_booking.warning[0].value
    assert "Test Provider" not in text(my_booking)

    # The free times are open already.
    choose(my_booking, TUESDAY, "10:00")
    assert MONDAY not in free_days(my_booking)
    click(my_booking, "Move to")

    assert "Your visit is moved." in text(my_booking)
    assert not my_booking.warning
    [booking] = bookings(client)
    assert booking["starts_at"].startswith(f"{TUESDAY}T10:00")
    assert booking["needs_new_time"] is False


def test_the_customer_can_cancel_instead(my_booking, client, send_provider_away):
    send_provider_away()
    my_booking.run()
    my_booking.pills(key="change_kind").set_value("cancel").run()
    click(my_booking, "Cancel my visit")
    assert "Your visit is cancelled." in text(my_booking)
    assert bookings(client)[0]["status"] == "cancelled"


def test_the_list_points_to_the_visit(page, client, send_provider_away):
    book_visit(page, client)
    log_in(page, client)
    assert not page.warning

    send_provider_away()
    page.run()
    assert "Please open it" in page.warning[0].value
    assert "New time needed" in text(page)


def test_nobody_is_left_for_the_service(my_booking, client, provider):
    client.patch(f"{ADMIN}/providers/{provider['id']}", json={"is_active": False})
    my_booking.run()

    assert "we will contact you" in my_booking.warning[0].value
    assert "On hold" in text(my_booking)
    # No empty calendar to search through, only the choice that really exists.
    assert my_booking.pills(key="change_kind").options == ["Cancel it"]
    assert free_days(my_booking) == []

    my_booking.pills(key="change_kind").set_value("cancel").run()
    click(my_booking, "Cancel my visit")
    assert "Your visit is cancelled." in text(my_booking)


def test_it_happens_while_the_customer_is_choosing(my_booking, client, provider):
    my_booking.pills(key="change_kind").set_value("move").run()
    client.patch(f"{ADMIN}/providers/{provider['id']}", json={"is_active": False})
    my_booking.run()
    assert not my_booking.exception
    assert "we will contact you" in my_booking.warning[0].value


def test_a_visit_for_a_switched_off_service_can_still_move(my_booking, client, service):
    client.patch(f"{ADMIN}/services/{service['id']}", json={"is_active": False})
    my_booking.run()
    my_booking.pills(key="change_kind").set_value("move").run()
    choose(my_booking, TUESDAY, "10:00")
    click(my_booking, "Move to")
    assert "Your visit is moved." in text(my_booking)
