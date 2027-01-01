"""The next days with free times: one request instead of one for each day."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import event

from app.core.database import engine
from tests.helpers import ADMIN, MONDAY, TUESDAY, period

WEEK = timedelta(days=7)
DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


def today():
    return datetime.now(ZoneInfo("Asia/Kolkata")).date()


@pytest.fixture
def days(client):
    """Such as {"2027-01-04": 5}: each day with the number of its free times."""

    def _days(service, **params):
        params = {name.rstrip("_"): str(value) for name, value in params.items()}
        response = client.get(f"/api/v1/services/{service['id']}/available-days", params=params)
        assert response.status_code == 200, response.text
        return {day["date"]: day["free_times"] for day in response.json()["days"]}

    return _days


@pytest.fixture
def working(provider, set_hours):
    """Mondays with 5 start times, Tuesdays with 3."""
    set_hours(provider, period("monday", "09:00", "12:00"), period("tuesday", "14:00", "16:00"))
    return provider


def test_only_days_with_free_times(days, service, working):
    assert days(service, from_=MONDAY, limit=3) == {
        str(MONDAY): 5,
        str(TUESDAY): 3,
        str(MONDAY + WEEK): 5,
    }


def test_it_says_the_same_as_asking_for_every_single_day(
    days, slots, client, service, working, create_provider, set_hours, add_time_off, book
):
    """Two ways to ask must never give two answers. Here is everything that makes a difference."""
    other = create_provider(email="other@example.com", service_ids=[service["id"]])
    set_hours(other, period("monday", "10:00", "13:00"), period("friday", "09:00", "10:00"))
    add_time_off(working, f"{MONDAY}T11:00", f"{TUESDAY}T14:30")
    add_time_off(other, f"{MONDAY + WEEK}T00:00", f"{MONDAY + 2 * WEEK}T10:30")
    for starts_at in (f"{MONDAY}T09:00", f"{TUESDAY}T15:00", f"{MONDAY + 2 * WEEK}T10:00"):
        book(starts_at=starts_at)
    client.patch(f"{ADMIN}/settings", json={"booking_days_ahead": 40})

    found = days(service, limit=100)
    every_day = [today() + timedelta(days=number) for number in range(45)]
    one_by_one = {str(day): len(slots(service, day)) for day in every_day}
    assert found == {day: count for day, count in one_by_one.items() if count}
    assert len(found) > 10


def test_the_number_of_database_queries_does_not_grow_with_the_days(days, service, working, db):
    queries = []

    def count(connection, cursor, statement, *more):
        queries.append(statement)

    def ask(limit):
        db.expire_all()
        queries.clear()
        found = days(service, limit=limit)
        return len(found), len([q for q in queries if q.startswith("SELECT")])

    event.listen(engine, "before_cursor_execute", count)
    try:
        few_days, few_queries = ask(1)
        many_days, many_queries = ask(20)
    finally:
        event.remove(engine, "before_cursor_execute", count)
    assert (few_days, many_days) == (1, 20)
    assert many_queries == few_queries < 10


def test_it_starts_today_at_the_earliest(days, service, provider, set_hours):
    set_hours(provider, *[period(day, "00:00", "23:59") for day in DAYS])
    first = min(days(service, from_=date(2020, 1, 1), limit=2))
    assert first >= str(today())
    assert min(days(service)) == first


def test_it_ends_with_the_last_day_that_can_be_booked(days, client, service, working):
    ahead = (MONDAY - today()).days
    client.patch(f"{ADMIN}/settings", json={"booking_days_ahead": ahead})
    assert max(days(service, limit=100)) == str(MONDAY)
    assert days(service, from_=TUESDAY) == {}


def test_ten_days_if_nobody_says_how_many(days, service, working):
    assert len(days(service)) == 10


def test_nobody_free_means_no_days(days, service, provider):
    assert days(service) == {}


def test_a_service_that_was_switched_off(client, service, working):
    client.patch(f"{ADMIN}/services/{service['id']}", json={"is_active": False})
    assert client.get(f"/api/v1/services/{service['id']}/available-days").status_code == 404


@pytest.mark.parametrize(
    "params", [{"limit": 0}, {"limit": 101}, {"from": "x"}, {"from": "1999-01-01"}]
)
def test_wrong_input(client, service, params):
    url = f"/api/v1/services/{service['id']}/available-days"
    assert client.get(url, params=params).status_code == 422


def test_customers_see_the_time_zone(client, service, working):
    answer = client.get(f"/api/v1/services/{service['id']}/available-days").json()
    assert answer["timezone"] == "Asia/Kolkata"


# Moving a visit


@pytest.fixture
def my_days(client, login_as):
    def _my_days(booking, email="customer@example.com", **params):
        url = f"/api/v1/me/bookings/{booking['reference']}/available-days"
        return client.get(url, params=params, headers=login_as(email) if email else {})

    return _my_days


def test_the_visit_itself_does_not_take_up_time(my_days, book, service, working, client):
    """Its own time is no choice, but the times around it are."""
    booking = book(starts_at=f"{MONDAY}T10:00")
    answer = my_days(booking, **{"from": str(MONDAY), "limit": 2}).json()
    assert answer["days"] == [
        {"date": str(MONDAY), "free_times": 4},
        {"date": str(TUESDAY), "free_times": 3},
    ]


def test_a_day_with_only_its_own_time_is_no_choice(my_days, book, service, provider, set_hours):
    set_hours(provider, period("monday", "10:00", "11:00"))
    booking = book(starts_at=f"{MONDAY}T10:00")
    [first] = my_days(booking, **{"from": str(MONDAY), "limit": 1}).json()["days"]
    assert first["date"] == str(MONDAY + WEEK)


def test_only_for_the_customer_and_only_while_it_can_move(my_days, book, client, working):
    booking = book()
    assert my_days(booking, email=None).status_code == 401
    assert my_days(booking, email="other@example.com").status_code == 404
    url = f"{ADMIN}/bookings/{booking['reference']}/status"
    client.post(url, json={"status": "cancelled"})
    assert my_days(booking).status_code == 409
