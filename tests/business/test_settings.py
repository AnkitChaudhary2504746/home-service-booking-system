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
        {"booking_days_ahead": 0},
        {"booking_days_ahead": 731},
        {"country_code": "91"},
        {"country_code": "+0"},
        {"country_code": '+1"}</style>'},
        {"mobile_digits": 3},
        {"mobile_digits": 13},
        {"contact_phone": "123"},
        {"company_name": "Two\nlines"},
        {"currency": "RUPEES"},
        {"currency": "12A"},
        {"booking_headline": " "},
        {"contact_phone": "call me"},
        {"contact_email": "not-an-address"},
        {"unknown": 1},
    ],
)
def test_invalid_settings_are_rejected(client, change):
    assert client.patch(URL, json=change).status_code == 422


def test_everyone_can_read_what_the_booking_page_needs(client, visitor):
    client.patch(URL, json={"company_name": "Fix It", "currency": "EUR"})

    response = visitor.get("/api/v1/business")

    assert response.status_code == 200
    assert set(response.json()) == {
        "company_name",
        "timezone",
        "currency",
        "customer_change_notice_minutes",
        "booking_days_ahead",
        "country_code",
        "mobile_digits",
        "booking_headline",
        "booking_intro",
        "contact_phone",
        "contact_email",
    }
    assert response.json()["company_name"] == "Fix It"


def test_contact_details_can_be_entered_and_removed(client):
    details = {"contact_phone": " +91 98765 00000 ", "contact_email": "Help@Example.com"}
    saved = client.patch(URL, json=details).json()
    assert saved["contact_phone"] == "+91 98765 00000"
    assert saved["contact_email"].lower() == "help@example.com"

    saved = client.patch(URL, json={"contact_phone": "", "contact_email": ""}).json()
    assert (saved["contact_phone"], saved["contact_email"]) == ("", "")
