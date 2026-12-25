"""The provider is away and nobody else is free, so the customer chooses a new time."""

from datetime import datetime

import pytest

from customer_site.formatting import short_day
from tests.customer_site.visitor import book_visit, bookings, click, day_choice, log_in, text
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

    # The free times are open already.
    while short_day(TUESDAY) not in day_choice(my_booking).options:
        click(my_booking, "Later")
    assert short_day(MONDAY) not in day_choice(my_booking).options
    day_choice(my_booking).set_value(TUESDAY).run()
    [times] = [pills for pills in my_booking.pills if pills.label.startswith("Free times")]
    times.set_value(datetime.fromisoformat(f"{TUESDAY}T10:00:00+05:30")).run()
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
    book_visit(page)
    log_in(page, client)
    assert not page.warning

    send_provider_away()
    page.run()
    assert "choose a new time" in page.warning[0].value
    assert "New time needed" in text(page)
