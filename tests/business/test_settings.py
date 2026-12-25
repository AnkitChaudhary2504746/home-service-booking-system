import pytest

URL = "/api/v1/admin/settings"


def test_settings_exist_and_can_be_changed(client):
    assert client.get(URL).json()["slot_interval_minutes"] == 30

    response = client.patch(URL, json={"timezone": "Europe/London"})

    assert response.status_code == 200
    assert client.get(URL).json()["timezone"] == "Europe/London"
    assert client.get(URL).json()["slot_interval_minutes"] == 30


@pytest.mark.parametrize(
    "change",
    [
        {"timezone": "Mars/Base"},
        {"timezone": "../etc/passwd"},
        {"timezone": None},
        {"slot_interval_minutes": 0},
        {"customer_change_notice_minutes": -1},
        {"company_name": "Two\nlines"},
        {"currency": "RUPEES"},
        {"currency": "12A"},
        {"unknown": 1},
    ],
)
def test_invalid_settings_are_rejected(client, change):
    assert client.patch(URL, json=change).status_code == 422
