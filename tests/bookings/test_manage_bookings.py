from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import update

from app.modules.bookings.models import Booking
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


@pytest.fixture
def act(client):
    """Call an action such as "status" on a booking and check the expected result."""

    def _act(booking, action, body, expected=200):
        response = client.post(f"{URL}/{booking['reference']}/{action}", json=body)
        assert response.status_code == expected, response.text
        return response.json()

    return _act


# Status


def test_normal_life_of_a_booking_is_recorded(book, act, make_late):
    booking = book()
    make_late(booking)

    act(booking, "status", {"status": "pending", "note": "Called the customer"})
    act(booking, "status", {"status": "confirmed"})
    act(booking, "status", {"status": "in_progress"})
    detail = act(booking, "status", {"status": "completed"})

    assert detail["status"] == "completed"
    assert [e["status"] for e in detail["history"]] == [
        "confirmed",
        "pending",
        "confirmed",
        "in_progress",
        "completed",
    ]
    assert detail["history"][1]["note"] == "Called the customer"


@pytest.mark.parametrize(
    ("path", "refused"),
    [
        ([], "completed"),
        ([], "confirmed"),
        (["pending"], "in_progress"),
        (["in_progress"], "cancelled"),
        (["in_progress", "completed"], "confirmed"),
        (["cancelled"], "confirmed"),
    ],
)
def test_impossible_status_changes_are_refused(book, act, make_late, path, refused):
    booking = book()
    make_late(booking)
    for status in path:
        act(booking, "status", {"status": status})

    act(booking, "status", {"status": refused}, expected=409)


def test_cancelling_frees_the_slot(service, book, act, slots):
    booking = book()
    assert "10:00" not in slots(service)

    act(booking, "status", {"status": "cancelled"})

    assert "10:00" in slots(service)
    assert book()["reference"] != booking["reference"]


# Reschedule


def test_reschedule_moves_the_booking_and_frees_the_old_time(service, book, act, slots, provider):
    booking = book()

    detail = act(booking, "reschedule", {"starts_at": f"{TUESDAY}T09:00", "note": "By phone"})

    assert detail["starts_at"] == f"{TUESDAY}T09:00:00+05:30"
    assert detail["ends_at"] == f"{TUESDAY}T10:00:00+05:30"
    assert detail["provider"]["id"] == provider["id"]
    assert [(e["action"], e["starts_at"][:10]) for e in detail["history"]] == [
        ("created", str(MONDAY)),
        ("rescheduled", str(TUESDAY)),
    ]
    assert "10:00" in slots(service)
    assert "09:00" not in slots(service, TUESDAY)


def test_booking_can_move_to_a_time_that_overlaps_itself(book, act):
    detail = act(book(), "reschedule", {"starts_at": f"{MONDAY}T10:30"})

    assert detail["starts_at"] == f"{MONDAY}T10:30:00+05:30"


def test_reschedule_to_a_taken_time_changes_nothing(client, book, act):
    booking = book(starts_at=f"{MONDAY}T09:00")
    book(starts_at=f"{MONDAY}T11:00", email="other@example.com")

    refused = act(booking, "reschedule", {"starts_at": f"{MONDAY}T11:00"}, expected=409)

    assert refused["suggested_times"]
    detail = client.get(f"{URL}/{booking['reference']}").json()
    assert detail["starts_at"] == booking["starts_at"]
    assert len(detail["history"]) == 1


def test_reschedule_switches_provider_only_when_needed(book, act, second_provider):
    booking = book(starts_at=f"{MONDAY}T09:00")
    book(starts_at=f"{MONDAY}T11:00", email="a@example.com")  # second provider
    book(starts_at=f"{MONDAY}T11:00", email="b@example.com")  # first provider
    act(booking, "reschedule", {"starts_at": f"{MONDAY}T11:00"}, expected=409)

    detail = act(booking, "reschedule", {"starts_at": f"{MONDAY}T12:00"})
    assert detail["provider"]["name"] == "Test Provider"


def test_reschedule_onto_the_customers_own_duplicate_is_a_clear_conflict(
    book, act, second_provider
):
    book(starts_at=f"{MONDAY}T09:00")
    other = book(starts_at=f"{MONDAY}T11:00")

    refused = act(other, "reschedule", {"starts_at": f"{MONDAY}T09:00"}, expected=409)

    assert "already booked" in refused["detail"]


def test_reschedule_keeps_the_booked_length_and_works_for_inactive_services(
    client, service, book, act
):
    booking = book()
    client.patch(
        f"{ADMIN}/services/{service['id']}", json={"duration_minutes": 120, "is_active": False}
    )

    detail = act(booking, "reschedule", {"starts_at": f"{TUESDAY}T12:00"})

    assert detail["ends_at"] == f"{TUESDAY}T13:00:00+05:30"


@pytest.mark.parametrize("path", [["in_progress"], ["in_progress", "completed"], ["cancelled"]])
def test_started_or_closed_bookings_cannot_be_moved(book, act, provider, make_late, path):
    booking = book()
    make_late(booking)
    for status in path:
        act(booking, "status", {"status": status})

    act(booking, "reschedule", {"starts_at": f"{TUESDAY}T09:00"}, expected=409)
    act(booking, "assign", {"provider_id": provider["id"]}, expected=409)


# Assign


def test_admin_can_choose_another_free_provider(book, act, second_provider):
    booking = book()
    act(booking, "status", {"status": "pending"})

    detail = act(booking, "assign", {"provider_id": second_provider["id"]})

    assert detail["provider"]["id"] == second_provider["id"]
    assert detail["status"] == "pending"  # another provider does not confirm anything
    assert detail["history"][-1]["action"] == "provider_changed"


def test_unsuitable_providers_are_refused(client, book, act, create_provider, second_provider):
    booking = book()
    wrong_skill = create_provider(email="other@example.com")
    act(booking, "assign", {"provider_id": wrong_skill["id"]}, expected=409)
    act(booking, "assign", {"provider_id": 999999}, expected=404)

    book(email="b@example.com")  # goes to the second provider, who is now busy
    act(booking, "assign", {"provider_id": second_provider["id"]}, expected=409)


def test_assigning_works_after_the_slot_interval_changes(client, book, act, second_provider):
    booking = book(starts_at=f"{MONDAY}T10:30")
    client.patch(f"{ADMIN}/settings", json={"slot_interval_minutes": 60})

    act(booking, "assign", {"provider_id": second_provider["id"]})


# Deactivation


def test_deactivated_provider_keeps_bookings_but_gets_no_new_ones(client, book, service, slots):
    booking = book()
    provider_id = client.get(f"{URL}/{booking['reference']}").json()["provider"]["id"]

    client.patch(f"{ADMIN}/providers/{provider_id}", json={"is_active": False})

    assert client.get(URL, params={"provider_id": provider_id}).json()["total"] == 1
    assert slots(service) == []


# List


def test_list_filters(client, book, act, provider, service):
    monday = book(starts_at=f"{MONDAY}T09:00")
    tuesday = book(starts_at=f"{TUESDAY}T09:00", name="Another Person")
    act(tuesday, "status", {"status": "pending"})

    def listed(**params):
        response = client.get(URL, params=params)
        assert response.status_code == 200, response.text
        return [b["reference"] for b in response.json()["items"]]

    both = [monday["reference"], tuesday["reference"]]
    assert listed() == both
    assert listed(provider_id=provider["id"], service_id=service["id"]) == both
    assert listed(status="pending") == [tuesday["reference"]]
    assert listed(date_from=MONDAY, date_to=MONDAY) == [monday["reference"]]
    assert listed(date_from=MONDAY + timedelta(days=1)) == [tuesday["reference"]]
    assert listed(search="another") == [tuesday["reference"]]
    assert listed(search=monday["reference"].lower()) == [monday["reference"]]
    assert listed(limit=1, offset=1) == [tuesday["reference"]]


def test_unknown_and_malformed_booking_ids(client):
    assert client.get(f"{URL}/BK-2026-99999").status_code == 404
    assert client.get(f"{URL}/12").status_code == 422


def test_list_can_start_with_the_latest(client, provider, set_hours, book):
    set_hours(provider, period("monday", "09:00", "13:00"))
    early, late = book(starts_at=f"{MONDAY}T09:00"), book(starts_at=f"{MONDAY}T11:00")

    items = client.get(f"{ADMIN}/bookings", params={"newest_first": True}).json()["items"]

    assert [b["reference"] for b in items] == [late["reference"], early["reference"]]


# Late to start


def test_only_the_job_that_should_have_started_is_late(client, book, make_late):
    late = book(starts_at=f"{MONDAY}T09:00")
    to_come = book(starts_at=f"{MONDAY}T11:00")
    make_late(late)

    def listed(**params):
        items = client.get(URL, params=params).json()["items"]
        return {item["reference"]: item["is_late"] for item in items}

    assert listed() == {late["reference"]: True, to_come["reference"]: False}
    assert listed(is_late=True) == {late["reference"]: True}
    assert listed(is_late=False) == {to_come["reference"]: False}


@pytest.mark.parametrize("status", ["in_progress", "cancelled"])
def test_a_job_is_not_late_any_more_once_it_started_or_ended(client, book, act, make_late, status):
    booking = book()
    make_late(booking)
    assert client.get(f"{URL}/{booking['reference']}").json()["is_late"] is True

    assert act(booking, "status", {"status": status})["is_late"] is False


def test_a_late_job_that_moves_is_not_late_any_more(book, act, make_late):
    booking = book()
    make_late(booking)

    moved = act(booking, "reschedule", {"starts_at": f"{TUESDAY}T10:00"})

    assert moved["is_late"] is False


def test_customers_do_not_see_that_a_job_is_late(book):
    assert "is_late" not in book()


# Not before the day of the visit


def test_a_job_cannot_start_before_its_day(client, book, act):
    booking = book()

    refused = act(booking, "status", {"status": "in_progress"}, expected=409)

    assert f"{MONDAY.day} {MONDAY:%B %Y}" in refused["detail"]
    assert client.get(f"{URL}/{booking['reference']}").json()["status"] == "confirmed"


def test_a_job_that_was_started_too_early_can_only_go_back(db, book, act):
    """Such jobs can exist from before this rule."""
    booking = book()
    db.execute(update(Booking).values(status="in_progress"))
    db.commit()

    act(booking, "status", {"status": "completed"}, expected=409)

    assert act(booking, "status", {"status": "confirmed"})["status"] == "confirmed"


def test_a_job_can_start_earlier_on_its_own_day(db, book, act):
    """The provider may be early. The day is the one on the wall of the business, not in UTC."""
    booking = book()
    today = datetime.now(ZoneInfo("Asia/Kolkata")).replace(hour=23, minute=0, second=0)
    db.execute(update(Booking).values(starts_at=today, ends_at=today + timedelta(minutes=30)))
    db.commit()

    assert act(booking, "status", {"status": "in_progress"})["status"] == "in_progress"
