import re
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.modules.bookings.models import NO_OVERLAP_CONSTRAINT, Booking
from tests.helpers import ADMIN, MONDAY, TUESDAY, period

URL = f"{ADMIN}/bookings"


@pytest.fixture(autouse=True)
def working_provider(provider, set_hours):
    set_hours(provider, period("monday", "09:00", "13:00"), period("tuesday", "09:00", "13:00"))
    return provider


@pytest.fixture
def second_provider(create_provider, service, set_hours):
    second = create_provider(
        name="Second Provider", email="second@example.com", service_ids=[service["id"]]
    )
    set_hours(second, period("monday", "09:00", "13:00"))
    return second


def admin_view(client, booking):
    return client.get(f"{ADMIN}/bookings/{booking['reference']}").json()


def test_booking_is_created_with_id_provider_and_history(client, book, service, provider):
    booking = book()

    assert re.fullmatch(r"BK-\d{4}-\d{5}", booking["reference"])
    assert booking["status"] == "confirmed"
    assert booking["starts_at"] == f"{MONDAY}T10:00:00+05:30"
    assert booking["ends_at"] == f"{MONDAY}T11:00:00+05:30"
    assert booking["price"] == service["price"]
    # Customers see who is coming, but not how to reach them.
    assert booking["provider_name"] == "Test Provider"
    assert "provider" not in booking
    assert "provider@example.com" not in str(booking)

    detail = admin_view(client, booking)
    assert detail["provider"] == {"id": provider["id"], "name": provider["name"]}
    assert detail["customer"]["email"] == "customer@example.com"
    assert [(e["action"], e["status"]) for e in detail["history"]] == [("created", "confirmed")]


def test_booking_ids_count_up(book):
    first = book(starts_at=f"{MONDAY}T09:00")
    second = book(starts_at=f"{MONDAY}T10:00")

    assert int(second["reference"][-5:]) == int(first["reference"][-5:]) + 1


def test_booked_time_disappears_from_the_free_slots(service, book, slots):
    assert "10:00" in slots(service)

    book(starts_at=f"{MONDAY}T10:00")

    assert slots(service) == ["09:00", "11:00", "11:30", "12:00"]


def test_taken_time_is_refused_with_the_closest_free_times(client, book, booking_form):
    book(starts_at=f"{MONDAY}T10:00")

    # 10:30 overlaps the 10:00-11:00 booking even though the start times differ.
    response = client.post(
        URL, json={**booking_form, "email": "other@example.com", "starts_at": f"{MONDAY}T10:30"}
    )

    assert response.status_code == 409
    assert response.json() == {
        "detail": "This time is not available",
        "suggested_times": [f"{MONDAY}T{t}:00+05:30" for t in ("09:00", "11:00", "11:30", "12:00")],
    }


def test_full_day_suggests_the_next_day(client, booking_form, provider, add_time_off):
    add_time_off(provider, f"{MONDAY}T00:00", f"{TUESDAY}T00:00")

    suggested = client.post(URL, json=booking_form).json()["suggested_times"]

    assert len(suggested) == 5
    assert all(time.startswith(str(TUESDAY)) for time in suggested)


@pytest.mark.parametrize(
    "starts_at",
    [
        f"{MONDAY}T08:00",  # before work
        f"{MONDAY}T12:30",  # would finish after work
        f"{MONDAY}T10:10",  # not a slot start time
        f"{MONDAY + timedelta(days=2)}T10:00",  # day off
        "2020-01-06T10:00",  # in the past
    ],
)
def test_unavailable_times_are_refused(client, booking_form, starts_at):
    response = client.post(URL, json={**booking_form, "starts_at": starts_at})

    assert response.status_code == 409
    now = datetime.now(UTC)
    assert all(datetime.fromisoformat(t) > now for t in response.json()["suggested_times"])


def test_time_with_a_zone_means_the_same_moment(book):
    assert book(starts_at=f"{MONDAY}T04:30Z")["starts_at"] == f"{MONDAY}T10:00:00+05:30"


def test_the_least_busy_provider_gets_the_job(client, book, provider, second_provider):
    def provider_of(booking):
        return admin_view(client, booking)["provider"]["id"]

    assert provider_of(book(starts_at=f"{MONDAY}T09:00")) == provider["id"]
    assert provider_of(book(starts_at=f"{MONDAY}T11:00")) == second_provider["id"]
    # Same time as an existing booking: only the other provider is free.
    assert (
        provider_of(book(starts_at=f"{MONDAY}T11:00", email="other@example.com")) == provider["id"]
    )


def test_sending_the_same_form_twice_creates_one_booking(
    client, book, booking_form, second_provider
):
    book()

    response = client.post(URL, json=booking_form)

    assert response.status_code == 409
    assert "already booked" in response.json()["detail"]
    assert client.get(f"{ADMIN}/bookings").json()["total"] == 1


def test_returning_customer_is_reused_but_never_overwritten(client, book):
    book(starts_at=f"{MONDAY}T09:00")
    booking = book(
        starts_at=f"{MONDAY}T11:00",
        email="CUSTOMER@example.com",
        name="Someone Else",
        address="99 Other Street",
    )

    customers = client.get(f"{ADMIN}/customers").json()
    assert customers["total"] == 1
    assert customers["items"][0]["name"] == "Test Customer"
    assert customers["items"][0]["address"] == "12 Example Street"
    # The booking itself keeps what was typed in the form.
    assert booking["contact_name"] == "Someone Else"
    assert booking["address"] == "99 Other Street"
    history = client.get(
        f"{ADMIN}/bookings", params={"customer_id": customers["items"][0]["id"]}
    ).json()
    assert history["total"] == 2


def test_later_price_change_does_not_affect_the_booking(client, book, service):
    booking = book()

    client.patch(f"{ADMIN}/services/{service['id']}", json={"price": "999.00"})

    assert admin_view(client, booking)["price"] == service["price"]


def test_inactive_service_cannot_be_booked(client, booking_form, service):
    client.patch(f"{ADMIN}/services/{service['id']}", json={"is_active": False})

    assert client.post(URL, json=booking_form).status_code == 404


@pytest.mark.parametrize(
    "change",
    [
        {"name": ""},
        {"email": "x"},
        {"mobile_number": "1"},
        {"issue_description": " "},
        {"address": ""},
        {"starts_at": "soon"},
        {"starts_at": None},
        {"service_id": 0},
        {"provider_id": 1},
    ],
)
def test_invalid_form_is_rejected(client, booking_form, change):
    assert client.post(URL, json={**booking_form, **change}).status_code == 422


def test_customers_cannot_read_a_booking_by_id_alone(client, book):
    assert client.get(f"/api/v1/bookings/{book()['reference']}").status_code == 401


def test_database_itself_refuses_overlapping_bookings(book, db):
    """Even if the Python checks were wrong, a double booking could not be saved."""
    book()
    first = db.scalars(select(Booking)).one()
    copied = {
        column.name: getattr(first, column.name)
        for column in Booking.__table__.columns
        if column.name not in {"id", "reference", "starts_at", "created_at", "updated_at"}
    }
    db.add(
        Booking(
            **copied, reference="BK-2000-00001", starts_at=first.starts_at + timedelta(minutes=30)
        )
    )

    with pytest.raises(IntegrityError, match=NO_OVERLAP_CONSTRAINT):
        db.flush()


# Not too far ahead


@pytest.fixture
def last_day(client):
    """The admin allows bookings until the test Monday, and not a day longer."""
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    settings = {"booking_days_ahead": (MONDAY - today).days}
    assert client.patch(f"{ADMIN}/settings", json=settings).status_code == 200
    return MONDAY


def test_the_last_day_can_be_booked_but_not_the_day_after(
    client, book, booking_form, service, slots, last_day
):
    assert slots(service, last_day)
    assert slots(service, TUESDAY) == []
    book(starts_at=f"{last_day}T09:00")

    response = client.post(URL, json={**booking_form, "starts_at": f"{TUESDAY}T09:00"})

    assert response.status_code == 409
    assert f"until {last_day.day} {last_day:%B %Y}" in response.json()["detail"]
    assert client.get(f"{ADMIN}/bookings").json()["total"] == 1


def test_a_visit_in_2090_is_refused_without_any_setting(client, booking_form):
    response = client.post(URL, json={**booking_form, "starts_at": "2090-01-02T10:00"})

    assert response.status_code == 409


def test_nobody_can_move_a_visit_too_far_ahead(client, book, last_day):
    booking = book()

    response = client.post(
        f"{ADMIN}/bookings/{booking['reference']}/reschedule",
        json={"starts_at": f"{TUESDAY}T10:00"},
    )

    assert response.status_code == 409
    assert "can be booked until" in response.json()["detail"]


def test_suggested_times_are_never_too_far_ahead(client, book, booking_form, last_day):
    for hour in ("09", "10", "11", "12"):
        book(starts_at=f"{last_day}T{hour}:00", email=f"c{hour}@example.com")

    response = client.post(URL, json=booking_form)

    assert response.status_code == 409
    assert response.json()["suggested_times"] == []  # Tuesday is free, but too far ahead


def test_a_shorter_period_leaves_existing_bookings_alone(client, book):
    booking = book(starts_at=f"{TUESDAY}T09:00")
    client.patch(f"{ADMIN}/settings", json={"booking_days_ahead": 1})

    view = admin_view(client, booking)

    assert (view["status"], view["needs_new_time"]) == ("confirmed", False)
