"""What happens to jobs when their provider takes time off or is deactivated."""

import re

import pytest
from sqlalchemy import text

from tests.helpers import ADMIN, MONDAY, TUESDAY, period

URL = f"{ADMIN}/bookings"
ASKED = "booking_new_time_needed"
ALL_CLEAR = "booking_time_stays"
NEW_NAME = "booking_provider_changed"


def kinds(emails):
    return [email["kind"] for email in emails()]


@pytest.fixture(autouse=True)
def working_provider(provider, set_hours):
    set_hours(provider, period("monday", "09:00", "18:00"), period("tuesday", "09:00", "18:00"))


@pytest.fixture
def add_colleague(create_provider, service, set_hours):
    """Another provider for the same service."""

    def _add(name="Colleague", start="09:00", end="18:00"):
        colleague = create_provider(
            name=name, email=f"{name.lower()}@example.com", service_ids=[service["id"]]
        )
        set_hours(colleague, period("monday", start, end))
        return colleague

    return _add


@pytest.fixture
def take_monday_off(add_time_off, provider):
    return lambda: add_time_off(provider, f"{MONDAY}T00:00", f"{TUESDAY}T00:00")


@pytest.fixture
def detail(client):
    return lambda booking: client.get(f"{URL}/{booking['reference']}").json()


def test_a_free_colleague_takes_over_at_the_same_time(
    book, add_colleague, take_monday_off, detail, emails
):
    booking = book()
    add_colleague()

    [job] = take_monday_off()["jobs"]

    assert (job["reference"], job["new_provider"]) == (booking["reference"], "Colleague")
    after = detail(booking)
    assert after["provider"]["name"] == "Colleague"
    assert after["starts_at"] == booking["starts_at"]
    assert after["needs_new_time"] is False
    assert after["history"][-1]["note"] == "Test Provider cannot come at this time"
    # The time stays, but somebody else comes than the customer was told.
    assert kinds(emails) == ["booking_created", NEW_NAME]
    assert "Colleague" in emails()[-1]["body"]


def test_if_nobody_is_free_the_customer_is_asked(client, book, take_monday_off, detail, emails):
    booking = book()

    time_off = take_monday_off()

    assert time_off["jobs"][0]["new_provider"] is None
    after = detail(booking)
    assert after["needs_new_time"] is True
    assert after["provider"]["name"] == "Test Provider"
    assert after["history"][-1]["action"] == "new_time_requested"
    email = emails()[-1]
    assert (email["kind"], email["recipient"]) == (ASKED, "customer@example.com")
    assert booking["reference"] in email["subject"]
    assert "10:00 AM" in email["body"]

    found = client.get(URL, params={"needs_new_time": True}).json()
    assert [item["reference"] for item in found["items"]] == [booking["reference"]]
    assert client.get(URL, params={"needs_new_time": False}).json()["total"] == 0


def test_each_job_is_decided_on_its_own(book, add_colleague, take_monday_off):
    first = book()
    later = book(starts_at=f"{MONDAY}T11:00", email="other@example.com")
    add_colleague(end="11:00")  # works long enough for the first job only

    jobs = {job["reference"]: job["new_provider"] for job in take_monday_off()["jobs"]}

    assert jobs == {first["reference"]: "Colleague", later["reference"]: None}


def test_the_work_is_shared_and_the_preview_tells_the_truth(
    client, book, provider, add_colleague, add_time_off
):
    jobs = [
        book(starts_at=f"{MONDAY}T{hour}:00", email=f"c{hour}@example.com")
        for hour in ("09", "11", "13", "15")
    ]
    add_colleague("Asha")
    add_colleague("Bina", end="12:00")
    body = {"starts_at": f"{MONDAY}T00:00", "ends_at": f"{TUESDAY}T00:00"}
    url = f"{ADMIN}/providers/{provider['id']}/time-off"

    preview = client.post(f"{url}/preview", json=body)

    assert preview.status_code == 200, preview.text
    assert client.get(url).json()["total"] == 0
    kept = client.get(URL, params={"provider_id": provider["id"]}).json()
    assert kept["total"] == len(jobs)

    assert add_time_off(provider, **body)["jobs"] == preview.json()
    names = [job["new_provider"] for job in preview.json()]
    assert names == ["Asha", "Bina", "Asha", "Asha"]


def test_the_customer_can_move_it_even_shortly_before(client, db, book, take_monday_off):
    booking = book()
    client.patch(f"{ADMIN}/settings", json={"customer_change_notice_minutes": 43_200})
    client.post("/api/v1/me/login-code", json={"email": "customer@example.com"})
    body = db.scalar(text("SELECT body FROM emails WHERE kind = 'login_code'"))
    code = re.search(r"\b\d{6}\b", body).group()
    login = {"email": "customer@example.com", "code": code}
    token = client.post("/api/v1/me/login", json=login).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    url = f"/api/v1/me/bookings/{booking['reference']}"
    assert client.get(url, headers=headers).json()["can_change"] is False

    take_monday_off()
    seen = client.get(url, headers=headers).json()
    assert (seen["can_change"], seen["needs_new_time"]) == (True, True)
    assert seen["provider_name"] is None  # they cannot come, so do not promise it

    new_time = {"starts_at": f"{TUESDAY}T10:00"}
    moved = client.post(f"{url}/reschedule", json=new_time, headers=headers)
    assert moved.status_code == 200, moved.text
    assert (moved.json()["can_change"], moved.json()["needs_new_time"]) == (False, False)
    assert moved.json()["provider_name"] == "Test Provider"


def test_trying_again_finds_a_new_colleague_and_asks_only_once(
    client, book, provider, add_colleague, take_monday_off, detail, emails
):
    booking = book()
    take_monday_off()
    url = f"{ADMIN}/providers/{provider['id']}"
    assert client.get(f"{url}/time-off").json()["items"][0]["open_jobs"] == [booking["reference"]]

    again = client.post(f"{url}/solve-jobs").json()
    assert again[0]["new_provider"] is None
    assert len(emails(status="queued")) == 2  # the confirmation, and one question

    add_colleague()
    assert client.post(f"{url}/solve-jobs").json()[0]["new_provider"] == "Colleague"
    assert detail(booking)["needs_new_time"] is False
    assert client.get(f"{url}/time-off").json()["items"][0]["open_jobs"] == []
    assert client.post(f"{url}/solve-jobs").json() == []
    assert client.post(f"{ADMIN}/providers/999999/solve-jobs").status_code == 404


def test_removing_the_time_off_makes_everything_fine_again(
    client, book, provider, take_monday_off, detail
):
    booking = book()
    time_off = take_monday_off()
    client.delete(f"{ADMIN}/providers/{provider['id']}/time-off/{time_off['id']}")
    assert detail(booking)["needs_new_time"] is False


def test_only_open_jobs_in_the_future_are_touched(
    client, db, book, provider, add_time_off, emails, detail, make_late
):
    cancelled, started, past = (
        book(starts_at=f"{MONDAY}T{hour}:00", email=f"c{hour}@example.com")
        for hour in ("09", "11", "13")
    )
    client.post(f"{URL}/{cancelled['reference']}/status", json={"status": "cancelled"})
    make_late(started)
    client.post(f"{URL}/{started['reference']}/status", json={"status": "in_progress"})
    db.execute(
        text(
            "UPDATE bookings SET starts_at = now() - interval '3 days', "
            "ends_at = now() - interval '3 days' + interval '1 hour' WHERE reference = :r"
        ),
        {"r": past["reference"]},
    )
    db.commit()
    before = len(emails())

    time_off = add_time_off(provider, "2026-01-01T00:00", f"{TUESDAY}T00:00")

    assert time_off["jobs"] == []
    assert len(emails()) == before
    assert detail(started)["needs_new_time"] is False
    assert detail(cancelled)["needs_new_time"] is False


@pytest.mark.parametrize("path", ["time-off", "time-off/preview"])
def test_a_wrong_period_and_an_unknown_provider_are_refused(client, provider, path):
    backwards = {"starts_at": f"{TUESDAY}T00:00", "ends_at": f"{MONDAY}T00:00"}
    url = f"{ADMIN}/providers/{provider['id']}/{path}"
    assert client.post(url, json=backwards).status_code == 422
    right = {"starts_at": f"{MONDAY}T00:00", "ends_at": f"{TUESDAY}T00:00"}
    assert client.post(f"{ADMIN}/providers/999999/{path}", json=right).status_code == 404


# Deactivation


@pytest.fixture
def deactivate(client, provider):
    def _deactivate(is_active=False):
        url = f"{ADMIN}/providers/{provider['id']}"
        response = client.patch(url, json={"is_active": is_active})
        assert response.status_code == 200, response.text
        assert response.json()["is_active"] is is_active

    return _deactivate


def test_deactivating_hands_over_every_job(
    client, book, provider, add_colleague, deactivate, detail, emails
):
    given = book()
    asked = book(starts_at=f"{TUESDAY}T10:00", email="tuesday@example.com")
    add_colleague()  # works on Mondays only
    url = f"{ADMIN}/providers/{provider['id']}/preview"

    preview = client.post(url, json={"is_active": False}).json()
    assert [(job["reference"], job["new_provider"]) for job in preview] == [
        (given["reference"], "Colleague"),
        (asked["reference"], None),
    ]
    assert detail(given)["provider"]["name"] == "Test Provider"

    deactivate()

    assert detail(given)["provider"]["name"] == "Colleague"
    assert detail(given)["needs_new_time"] is False
    assert detail(asked)["needs_new_time"] is True
    assert [e["recipient"] for e in emails() if e["kind"] == ASKED] == ["tuesday@example.com"]


def test_activating_again_brings_the_jobs_back(book, deactivate, detail):
    booking = book()
    deactivate()
    assert detail(booking)["needs_new_time"] is True
    deactivate(is_active=True)
    assert detail(booking)["needs_new_time"] is False


def test_old_jobs_of_a_deactivated_provider_are_not_reopened(client, db, book, deactivate, detail):
    booking = book()
    db.execute(
        text(
            "UPDATE bookings SET starts_at = now() - interval '3 days', "
            "ends_at = now() - interval '3 days' + interval '1 hour'"
        )
    )
    db.commit()
    deactivate()
    assert detail(booking)["needs_new_time"] is False


def test_other_changes_to_a_provider_leave_the_jobs_alone(client, book, provider, detail):
    booking = book()
    client.patch(f"{ADMIN}/providers/{provider['id']}", json={"name": "New Name"})
    after = detail(booking)
    assert (after["provider"]["name"], after["needs_new_time"]) == ("New Name", False)
    assert client.post(f"{ADMIN}/providers/999999/preview", json={}).status_code == 404


# Nobody left, and customers who must not be forgotten


def test_nobody_is_asked_to_choose_from_no_times(client, book, provider, detail, emails):
    booking = book()
    url = f"{ADMIN}/providers/{provider['id']}"
    stop = {"is_active": False}
    assert client.post(f"{url}/preview", json=stop).json()[0]["outcome"] == "nobody"

    client.patch(url, json=stop)

    after = detail(booking)
    assert (after["needs_new_time"], after["customer_asked"]) == (True, False)
    assert ASKED not in kinds(emails)
    assert client.post(f"{url}/solve-jobs").json()[0]["outcome"] == "nobody"


def test_the_customer_is_asked_as_soon_as_somebody_does_the_service(
    client, book, provider, add_colleague, detail, emails
):
    booking = book()
    url = f"{ADMIN}/providers/{provider['id']}"
    client.patch(url, json={"is_active": False})

    add_colleague(end="09:30")  # does the service, but not at the time of the booking
    assert client.post(f"{url}/solve-jobs").json()[0]["outcome"] == "asked"
    assert detail(booking)["customer_asked"] is True
    assert kinds(emails).count(ASKED) == 1


def test_a_customer_who_was_asked_gets_the_all_clear(
    client, book, provider, take_monday_off, detail, emails
):
    booking = book()
    time_off = take_monday_off()
    remove = f"{ADMIN}/providers/{provider['id']}/time-off/{time_off['id']}"

    client.delete(remove)

    assert kinds(emails) == ["booking_created", ASKED, ALL_CLEAR]
    assert "10:00 AM" in emails()[-1]["body"]
    after = detail(booking)
    assert (after["needs_new_time"], after["customer_asked"]) == (False, False)
    assert after["history"][-1]["action"] == "new_time_not_needed"


def test_the_customer_is_asked_again_for_new_time_off(
    client, book, provider, take_monday_off, detail, emails
):
    booking = book()
    time_off = take_monday_off()
    client.delete(f"{ADMIN}/providers/{provider['id']}/time-off/{time_off['id']}")
    take_monday_off()
    assert kinds(emails) == ["booking_created", ASKED, ALL_CLEAR, ASKED]
    assert detail(booking)["customer_asked"] is True


def test_the_all_clear_is_only_for_those_who_were_asked(
    client, book, provider, add_time_off, add_colleague, emails
):
    book()
    add_colleague()
    time_off = add_time_off(provider, f"{MONDAY}T00:00", f"{TUESDAY}T00:00")
    client.delete(f"{ADMIN}/providers/{provider['id']}/time-off/{time_off['id']}")
    client.patch(f"{ADMIN}/providers/{provider['id']}", json={"is_active": True})
    assert kinds(emails) == ["booking_created", NEW_NAME]


@pytest.mark.parametrize("by_hand", [True, False])
def test_a_colleague_found_later_also_gives_the_all_clear(
    client, book, provider, take_monday_off, add_colleague, detail, emails, by_hand
):
    booking = book()
    take_monday_off()
    colleague = add_colleague()

    if by_hand:
        body = {"provider_id": colleague["id"]}
        assert client.post(f"{URL}/{booking['reference']}/assign", json=body).status_code == 200
    else:
        client.post(f"{ADMIN}/providers/{provider['id']}/solve-jobs")

    assert kinds(emails) == ["booking_created", ASKED, ALL_CLEAR]
    assert detail(booking)["customer_asked"] is False


def test_another_status_does_not_ask_twice(client, book, provider, take_monday_off, emails):
    booking = book()
    take_monday_off()
    client.post(f"{URL}/{booking['reference']}/status", json={"status": "confirmed"})
    client.post(f"{ADMIN}/providers/{provider['id']}/solve-jobs")
    assert kinds(emails).count(ASKED) == 1


def test_if_the_email_is_off_the_admin_has_to_call(
    client, book, provider, take_monday_off, detail, emails
):
    template = f"{ADMIN}/email-templates/{ASKED}"
    client.patch(template, json={"is_active": False})
    booking = book()

    assert take_monday_off()["jobs"][0]["outcome"] == "call"
    assert detail(booking)["customer_asked"] is False
    assert detail(booking)["history"][-1]["action"] == "created"

    client.patch(template, json={"is_active": True})
    solved = client.post(f"{ADMIN}/providers/{provider['id']}/solve-jobs").json()
    assert solved[0]["outcome"] == "asked"
    assert kinds(emails)[-1] == ASKED


# Shorter hours, and services they no longer do


def test_shorter_hours_hand_over_the_jobs_outside_them(
    client, book, provider, add_colleague, detail
):
    inside = book(starts_at=f"{MONDAY}T09:00")
    late = book(starts_at=f"{MONDAY}T15:00", email="late@example.com")
    other_day = book(starts_at=f"{TUESDAY}T10:00", email="tuesday@example.com")
    add_colleague()
    url = f"{ADMIN}/providers/{provider['id']}/working-hours"
    shorter = {"working_hours": [period("monday", "09:00", "12:00")]}

    preview = client.post(f"{url}/preview", json=shorter)

    assert [(job["reference"], job["outcome"]) for job in preview.json()] == [
        (late["reference"], "given"),
        (other_day["reference"], "asked"),
    ]
    assert detail(late)["provider"]["name"] == "Test Provider"

    assert client.put(url, json=shorter).status_code == 200
    assert detail(inside)["provider"]["name"] == "Test Provider"
    assert detail(inside)["needs_new_time"] is False
    assert detail(late)["provider"]["name"] == "Colleague"
    assert detail(other_day)["needs_new_time"] is True

    # The usual hours again: that customer can keep the time.
    usual = [period("monday", "09:00", "18:00"), period("tuesday", "09:00", "18:00")]
    client.put(url, json={"working_hours": usual})
    assert detail(other_day)["needs_new_time"] is False


def test_longer_hours_change_nothing(client, book, provider, emails):
    book()
    longer = {"working_hours": [period("monday", "07:00", "20:00")]}
    url = f"{ADMIN}/providers/{provider['id']}/working-hours"
    assert client.post(f"{url}/preview", json=longer).json() == []
    client.put(url, json=longer)
    assert kinds(emails) == ["booking_created"]


def test_a_service_taken_away_hands_over_its_jobs(
    client, book, provider, add_colleague, create_service, detail
):
    booking = book()
    add_colleague()
    other = create_service(name="Drain cleaning")
    url = f"{ADMIN}/providers/{provider['id']}"
    change = {"service_ids": [other["id"]]}

    assert client.post(f"{url}/preview", json=change).json()[0]["new_provider"] == "Colleague"
    assert client.post(f"{url}/preview", json={"name": "New Name"}).json() == []
    client.patch(url, json=change)
    assert detail(booking)["provider"]["name"] == "Colleague"


# Other times for an existing booking


@pytest.fixture
def times(client):
    def _times(booking, day, url=URL, **options):
        response = client.get(
            f"{url}/{booking['reference']}/available-slots", params={"date": str(day)}, **options
        )
        assert response.status_code == 200, response.text
        return [slot["starts_at"][11:16] for slot in response.json()["slots"]]

    return _times


def test_a_booking_of_a_switched_off_service_can_still_move(client, book, service, times):
    booking = book()
    client.patch(f"{ADMIN}/services/{service['id']}", json={"is_active": False})
    offered = times(booking, TUESDAY)
    assert offered[0] == "09:00"
    body = {"starts_at": f"{TUESDAY}T{offered[0]}"}
    assert client.post(f"{URL}/{booking['reference']}/reschedule", json=body).status_code == 200


def test_every_offered_time_really_works(client, book, service, times):
    client.patch(f"{ADMIN}/services/{service['id']}", json={"duration_minutes": 120})
    booking = book()
    client.patch(f"{ADMIN}/services/{service['id']}", json={"duration_minutes": 30})

    offered = times(booking, MONDAY)

    assert "10:00" not in offered  # its own time
    assert "11:00" in offered  # overlaps only itself
    assert offered[-1] == "16:00"  # two hours before the end of work
    for time in offered:
        body = {"starts_at": f"{MONDAY}T{time}"}
        moved = client.post(f"{URL}/{booking['reference']}/reschedule", json=body)
        assert moved.status_code == 200, time


def test_a_closed_booking_has_no_other_times(client, book):
    booking = book()
    client.post(f"{URL}/{booking['reference']}/status", json={"status": "cancelled"})
    url = f"{URL}/{booking['reference']}/available-slots"
    assert client.get(url, params={"date": str(TUESDAY)}).status_code == 409
