from tests.helpers import ADMIN, MONDAY, TUESDAY, period


def test_provider_days_show_hours_and_time_off(
    client, create_provider, provider, set_hours, add_time_off
):
    set_hours(provider, period("monday", "09:00", "13:00"), period("monday", "14:00", "18:00"))
    add_time_off(provider, f"{MONDAY}T15:00", f"{MONDAY}T16:00", reason="Dentist")
    create_provider(name="Away", email="away@example.com", is_active=False)
    create_provider(name="New", email="new@example.com")

    def days(day):
        response = client.get(f"{ADMIN}/provider-days", params={"date": str(day)})
        assert response.status_code == 200, response.text
        return response.json()

    new, working = days(MONDAY)
    assert (new["name"], new["has_weekly_hours"], new["working"]) == ("New", False, [])
    assert [(p["starts_at"][11:16], p["ends_at"][11:16]) for p in working["working"]] == [
        ("09:00", "13:00"),
        ("14:00", "18:00"),
    ]
    assert working["time_off"][0]["starts_at"] == f"{MONDAY}T15:00:00+05:30"
    assert working["time_off"][0]["reason"] == "Dentist"

    _, day_off = days(TUESDAY)
    assert (day_off["has_weekly_hours"], day_off["working"], day_off["time_off"]) == (True, [], [])
