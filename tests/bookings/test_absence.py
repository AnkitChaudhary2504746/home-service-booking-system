"""What happens to jobs when their provider takes time off or is deactivated."""

import re

import pytest
from sqlalchemy import text

from tests.helpers import ADMIN, MONDAY, TUESDAY, period

URL = f"{ADMIN}/bookings"
ASKED = "booking_new_time_needed"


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
    # For the customer nothing changes, so they get no email about it.
    assert [email["kind"] for email in emails()] == ["booking_created"]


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
    assert "Test Provider" not in str(seen)

    new_time = {"starts_at": f"{TUESDAY}T10:00"}
    moved = client.post(f"{url}/reschedule", json=new_time, headers=headers)
    assert moved.status_code == 200, moved.text
    assert (moved.json()["can_change"], moved.json()["needs_new_time"]) == (False, False)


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
    client, db, book, provider, add_time_off, emails, detail
):
    cancelled, started, past = (
        book(starts_at=f"{MONDAY}T{hour}:00", email=f"c{hour}@example.com")
        for hour in ("09", "11", "13")
    )
    client.post(f"{URL}/{cancelled['reference']}/status", json={"status": "cancelled"})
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
    url = f"{ADMIN}/providers/{provider['id']}/deactivation-preview"

    preview = client.get(url).json()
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
    assert client.get(f"{ADMIN}/providers/999999/deactivation-preview").status_code == 404
