from datetime import timedelta

import pytest

from tests.helpers import ADMIN, MONDAY, TUESDAY, period

# Working hours


def test_schedule_is_saved_sorted_and_replaced_as_a_whole(client, provider, set_hours):
    url = f"{ADMIN}/providers/{provider['id']}/working-hours"
    assert client.get(url).json() == {"working_hours": []}

    set_hours(
        provider,
        period("tuesday", "09:00", "17:00"),
        period("monday", "14:00", "18:00"),
        period("monday", "09:00", "13:00"),
    )
    saved = client.get(url).json()["working_hours"]
    assert [(p["weekday"], p["start_time"]) for p in saved] == [
        ("monday", "09:00:00"),
        ("monday", "14:00:00"),
        ("tuesday", "09:00:00"),
    ]

    set_hours(provider, period("friday", "10:00", "12:00"))
    assert [p["weekday"] for p in client.get(url).json()["working_hours"]] == ["friday"]


@pytest.mark.parametrize(
    "periods",
    [
        [period("monday", "18:00", "09:00")],
        [period("monday", "09:00", "09:00")],
        [period("monday", "09:00", "13:00"), period("monday", "12:00", "18:00")],
        [period("monday", "09:00", "13:00"), period("monday", "13:00", "18:00")],
        [period("funday", "09:00", "13:00")],
        [period("monday", "09:00:30", "13:00")],
        [period("monday", "09:00Z", "13:00Z")],
        [period("monday", "09:00Z", "13:00")],
    ],
)
def test_invalid_schedule_is_rejected(client, provider, periods):
    response = client.put(
        f"{ADMIN}/providers/{provider['id']}/working-hours", json={"working_hours": periods}
    )

    assert response.status_code == 422


# Time off


def test_time_off_uses_business_time_zone_and_can_be_removed(client, provider, add_time_off):
    url = f"{ADMIN}/providers/{provider['id']}/time-off"

    created = add_time_off(provider, f"{MONDAY}T10:00", f"{MONDAY}T12:00", reason=" Doctor ")

    assert created["starts_at"] == f"{MONDAY}T10:00:00+05:30"
    assert created["reason"] == "Doctor"
    assert created.pop("jobs") == []
    assert client.get(url).json()["items"] == [{**created, "open_jobs": []}]
    assert client.delete(f"{url}/{created['id']}").status_code == 204
    assert client.get(url).json()["total"] == 0
    assert client.delete(f"{url}/{created['id']}").status_code == 404


def test_past_time_off_is_hidden_unless_asked_for(client, provider, add_time_off):
    add_time_off(provider, "2020-01-01T00:00", "2020-01-02T00:00")
    url = f"{ADMIN}/providers/{provider['id']}/time-off"

    assert client.get(url).json()["total"] == 0
    assert client.get(url, params={"include_past": True}).json()["total"] == 1


@pytest.mark.parametrize(
    ("starts_at", "ends_at"),
    [
        ("2027-01-05T00:00", "2027-01-04T00:00"),
        ("2027-01-04T00:00", "2027-01-04T00:00"),
        ("2027-01-04T10:00", "2027-01-04T04:30Z"),  # the same moment in two time zones
        ("0001-01-01T00:00", "2027-01-04T00:00"),
        ("tomorrow", "2027-01-04T00:00"),
    ],
)
def test_invalid_time_off_is_rejected(client, provider, starts_at, ends_at):
    response = client.post(
        f"{ADMIN}/providers/{provider['id']}/time-off",
        json={"starts_at": starts_at, "ends_at": ends_at},
    )

    assert response.status_code == 422


def test_time_off_cannot_be_removed_through_another_provider(
    client, provider, create_provider, add_time_off
):
    other = create_provider(email="other@example.com")
    created = add_time_off(provider, f"{MONDAY}T10:00", f"{MONDAY}T12:00")

    response = client.delete(f"{ADMIN}/providers/{other['id']}/time-off/{created['id']}")

    assert response.status_code == 404


# Free slots


def test_slots_follow_working_hours(service, provider, set_hours, slots):
    assert slots(service) == []

    set_hours(provider, period("monday", "09:00", "11:00"), period("monday", "14:00", "15:00"))

    assert slots(service) == ["09:00", "09:30", "10:00", "14:00"]
    assert slots(service, TUESDAY) == []


def test_slots_follow_service_length_and_slot_interval(client, service, provider, set_hours, slots):
    set_hours(provider, period("monday", "09:00", "12:00"))

    client.patch(f"{ADMIN}/services/{service['id']}", json={"duration_minutes": 90})
    client.patch(f"{ADMIN}/settings", json={"slot_interval_minutes": 60})

    assert slots(service) == ["09:00", "10:00"]


def test_partial_and_multi_day_time_off_remove_slots(
    service, provider, set_hours, add_time_off, slots
):
    set_hours(provider, period("monday", "09:00", "12:00"), period("tuesday", "09:00", "12:00"))

    add_time_off(provider, f"{MONDAY}T10:00", f"{MONDAY}T11:00")
    assert slots(service) == ["09:00", "11:00"]

    add_time_off(provider, MONDAY - timedelta(days=3), f"{TUESDAY}T10:00")
    assert slots(service) == []
    assert slots(service, TUESDAY) == ["10:00", "10:30", "11:00"]


def test_same_time_from_two_providers_is_shown_once(
    service, provider, create_provider, set_hours, slots
):
    other = create_provider(email="other@example.com", service_ids=[service["id"]])
    set_hours(provider, period("monday", "09:00", "10:00"))
    set_hours(other, period("monday", "09:00", "10:30"))

    assert slots(service) == ["09:00", "09:30"]


def test_only_active_providers_who_offer_the_service_count(
    client, service, provider, create_provider, set_hours, slots
):
    set_hours(create_provider(email="other@example.com"), period("monday", "09:00", "10:00"))
    assert slots(service) == []

    set_hours(provider, period("monday", "09:00", "10:00"))
    assert slots(service) == ["09:00"]

    client.patch(f"{ADMIN}/providers/{provider['id']}", json={"is_active": False})
    assert slots(service) == []


def test_past_days_have_no_slots(service, provider, set_hours, slots):
    set_hours(provider, period("monday", "09:00", "10:00"))

    assert slots(service, MONDAY - timedelta(weeks=5)) == []


def test_customers_see_the_time_zone_but_not_the_provider(client, service, provider, set_hours):
    set_hours(provider, period("monday", "09:00", "10:00"))

    body = client.get(
        f"/api/v1/services/{service['id']}/available-slots", params={"date": str(MONDAY)}
    ).json()

    assert body == {
        "date": str(MONDAY),
        "timezone": "Asia/Kolkata",
        "slots": [
            {
                "starts_at": f"{MONDAY}T09:00:00+05:30",
                "ends_at": f"{MONDAY}T10:00:00+05:30",
            }
        ],
    }


def test_inactive_service_has_no_public_slots(client, service):
    client.patch(f"{ADMIN}/services/{service['id']}", json={"is_active": False})
    url = f"/api/v1/services/{service['id']}/available-slots"

    assert client.get(url, params={"date": str(MONDAY)}).status_code == 404


def test_admin_sees_who_is_free_at_an_exact_time(
    client, service, provider, create_provider, set_hours, add_time_off
):
    other = create_provider(name="Other", email="other@example.com", service_ids=[service["id"]])
    set_hours(provider, period("monday", "09:00", "12:00"))
    set_hours(other, period("monday", "09:00", "12:00"))
    add_time_off(other, f"{MONDAY}T09:00", f"{MONDAY}T10:00")

    def free_at(starts_at):
        response = client.get(
            f"{ADMIN}/services/{service['id']}/available-providers",
            params={"starts_at": starts_at},
        )
        assert response.status_code == 200, response.text
        return [p["name"] for p in response.json()]

    assert free_at(f"{MONDAY}T09:00") == ["Test Provider"]
    assert free_at(f"{MONDAY}T10:00") == ["Other", "Test Provider"]
    assert free_at(f"{MONDAY}T04:30Z") == ["Other", "Test Provider"]  # 10:00 in India
    assert free_at(f"{MONDAY}T10:10") == []  # not a slot start time
    assert free_at(f"{MONDAY}T11:30") == []  # would finish after working hours


@pytest.mark.parametrize("path", ["working-hours", "time-off"])
def test_unknown_provider_returns_404(client, path):
    assert client.get(f"{ADMIN}/providers/999999/{path}").status_code == 404
