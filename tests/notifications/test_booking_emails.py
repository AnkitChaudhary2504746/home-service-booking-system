import pytest

from tests.helpers import ADMIN, MONDAY, TUESDAY, period


@pytest.fixture(autouse=True)
def working_provider(provider, set_hours):
    set_hours(provider, period("monday", "09:00", "13:00"), period("tuesday", "09:00", "13:00"))
    return provider


@pytest.fixture
def act(client):
    def _act(booking, action, body, expected=200):
        url = f"{ADMIN}/bookings/{booking['reference']}/{action}"
        response = client.post(url, json=body)
        assert response.status_code == expected, response.text

    return _act


def test_confirmation_contains_the_booking_details(book, emails):
    booking = book()

    [email] = emails()

    assert email["kind"] == "booking_created"
    assert email["recipient"] == "customer@example.com"
    assert email["status"] == "queued"
    assert booking["reference"] in email["subject"]
    date = f"Monday, {MONDAY.day} {MONDAY:%B %Y}"
    for detail in (booking["reference"], "Tap repair", date, "10:00 AM", "Test Provider"):
        assert detail in email["body"]
    assert "{" not in email["subject"] + email["body"]


def test_each_change_sends_its_own_email(book, act, emails, make_late):
    booking = book()
    act(booking, "reschedule", {"starts_at": f"{TUESDAY}T09:00", "note": "internal note"})
    make_late(booking)
    act(booking, "status", {"status": "in_progress"})
    act(booking, "status", {"status": "confirmed"})
    act(booking, "status", {"status": "cancelled"})

    sent = emails()

    assert [e["kind"] for e in sent] == [
        "booking_created",
        "booking_rescheduled",
        "booking_status_changed",
        "booking_status_changed",
        "booking_cancelled",
    ]
    assert "Tuesday" in sent[1]["body"]
    assert "9:00 AM" in sent[1]["body"]
    assert "in progress" in sent[2]["subject"]
    assert not any("internal note" in e["body"] for e in sent)
    assert not any("{" in e["subject"] + e["body"] for e in sent)


def test_refused_bookings_and_changes_send_nothing(client, book, booking_form, act, emails):
    booking = book()
    assert client.post(f"{ADMIN}/bookings", json=booking_form).status_code == 409
    act(booking, "status", {"status": "completed"}, expected=409)
    act(booking, "reschedule", {"starts_at": f"{MONDAY}T20:00"}, expected=409)

    assert len(emails()) == 1


def test_the_customer_is_told_when_somebody_else_comes(
    book, act, emails, create_provider, service, set_hours
):
    second = create_provider(
        name="Second Provider", email="second@example.com", service_ids=[service["id"]]
    )
    set_hours(second, period("monday", "09:00", "13:00"))
    booking = book()

    act(booking, "assign", {"provider_id": second["id"]})
    act(booking, "assign", {"provider_id": second["id"]})  # the same one again is no news

    _, changed = emails()
    assert changed["kind"] == "booking_provider_changed"
    assert "Second Provider comes" in changed["subject"]
    assert "10:00 AM" in changed["body"]
    assert "second@example.com" not in changed["body"]


def test_customer_text_cannot_break_the_email(client, book, emails):
    template = f"{ADMIN}/email-templates/booking_created"
    assert client.patch(template, json={"subject": "Visit at {address}"}).status_code == 200
    book(address="{price}\r\nBcc: other@example.com")

    [email] = emails()

    assert "\n" not in email["subject"]
    assert "{price}" in email["body"]  # shown as typed, not treated as a placeholder


# Templates


def test_admin_can_change_wording_and_switch_an_email_off(client, book, act, emails):
    url = f"{ADMIN}/email-templates"
    client.patch(f"{ADMIN}/settings", json={"company_name": "Acme Repairs"})
    changed = client.patch(
        f"{url}/booking_created", json={"subject": "{company}: {service} for ₹{price}"}
    )
    assert changed.status_code == 200
    client.patch(f"{url}/booking_cancelled", json={"is_active": False})

    act(book(), "status", {"status": "cancelled"})

    [email] = emails()
    assert email["subject"] == "Acme Repairs: Tap repair for ₹499.00"


@pytest.mark.parametrize(
    ("kind", "change"),
    [
        ("booking_created", {"body": "Hello {custmer_name}"}),
        ("booking_created", {"body": "Your code is {code}"}),
        ("booking_created", {"subject": ""}),
        ("booking_created", {"subject": "two\nlines"}),
        ("booking_created", {"subject": None}),
        ("access_code", {"body": "Hello"}),
        ("access_code", {"subject": "Code {code}"}),
        ("access_code", {"is_active": False}),
        ("login_code", {"body": "Hello"}),
        ("login_code", {"body": "{code} for {booking_id}"}),
        ("login_code", {"is_active": False}),
        ("unknown_kind", {"subject": "Hi"}),
    ],
)
def test_broken_templates_are_refused(client, kind, change):
    assert client.patch(f"{ADMIN}/email-templates/{kind}", json=change).status_code == 422


def test_templates_list_their_placeholders(client):
    templates = {t["kind"]: t for t in client.get(f"{ADMIN}/email-templates").json()}

    assert len(templates) == 9
    assert "code" in templates["access_code"]["placeholders"]
    assert "code" not in templates["booking_created"]["placeholders"]


def test_the_currency_can_be_used_in_an_email(client, book, emails):
    client.patch("/api/v1/admin/settings", json={"currency": "EUR"})
    client.patch(
        "/api/v1/admin/email-templates/booking_created",
        json={"subject": "{service} for {currency} {price}"},
    )
    book()
    assert emails()[0]["subject"] == "Tap repair for EUR 499.00"
