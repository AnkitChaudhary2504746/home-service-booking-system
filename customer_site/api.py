"""Calls to the backend. The only file that knows its addresses and its errors."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

import httpx
import streamlit as st
from pydantic import BaseModel

from customer_site.config import get_settings


class Unavailable(Exception):
    """The backend cannot be reached or has a problem of its own."""


class NoAnswer(Unavailable):
    """The request was sent, but we do not know whether the backend carried it out."""


class ApiError(Exception):
    """The backend refused the request and says why."""

    def __init__(self, status: int, body: dict[str, Any]) -> None:
        detail = body.get("detail", "")
        self.status = status
        self.message = detail if isinstance(detail, str) else "Please check your details."
        # Invalid input comes as a list: which field, and what kind of mistake.
        self.fields: dict[str, str] = (
            {} if isinstance(detail, str) else {str(e["loc"][-1]): e["type"] for e in detail}
        )
        self.suggested_times = [
            datetime.fromisoformat(value) for value in body.get("suggested_times", [])
        ]
        super().__init__(self.message)


class Business(BaseModel):
    company_name: str
    timezone: str
    currency: str
    customer_change_notice_minutes: int
    booking_days_ahead: int
    country_code: str
    mobile_digits: int
    booking_headline: str
    booking_intro: str
    contact_phone: str
    contact_email: str


class Named(BaseModel):
    id: int
    name: str


class Service(Named):
    description: str
    category: Named
    price: Decimal
    duration_minutes: int


class Booking(BaseModel):
    reference: str
    status: str
    service: Named
    starts_at: datetime
    ends_at: datetime
    address: str
    issue_description: str
    price: Decimal
    provider_name: str | None  # empty while nobody can come
    can_change: bool
    can_move: bool  # false if nobody does this service any more
    needs_new_time: bool  # we cannot come at this time any more


class Profile(BaseModel):
    name: str
    mobile_number: str
    address: str


class Account(BaseModel):
    email: str
    profile: Profile | None


# What everyone may see. Never remembered here: a service that an admin switches off must be gone
# at once.


def get_business() -> Business:
    return Business(**_call("GET", "/business"))


def list_services() -> list[Service]:
    services: list[Service] = []
    while True:
        page = _call("GET", "/services", params={"limit": 100, "offset": len(services)})
        services += [Service(**item) for item in page["items"]]
        if not page["items"] or len(services) >= page["total"]:
            return services


def list_free_times(service_id: int, day: date) -> list[datetime]:
    return _list_slots(f"/services/{service_id}", day)


class BookingAccess:
    """Bookings a customer may see and change, and the token that proves it."""

    def __init__(self, path: str, token: str) -> None:
        self._path = path
        self._token = token

    def get(self, reference: str) -> Booking:
        return Booking(**_call("GET", f"{self._path}/{reference}", token=self._token))

    def list_free_times(self, reference: str, day: date) -> list[datetime]:
        """Times to which this booking can move."""
        return _list_slots(f"{self._path}/{reference}", day, self._token)

    def move(self, reference: str, starts_at: datetime) -> Booking:
        return self._change(reference, "reschedule", {"starts_at": starts_at.isoformat()})

    def cancel(self, reference: str, reason: str) -> Booking:
        return self._change(reference, "cancel", {"reason": reason})

    def _change(self, reference: str, action: str, body: dict[str, str]) -> Booking:
        path = f"{self._path}/{reference}/{action}"
        return Booking(**_call("POST", path, json=body, token=self._token))


# One booking, opened with its Booking ID and an emailed code.


def request_booking_code(reference: str, email: str) -> None:
    _call("POST", f"/bookings/{reference}/access-code", json={"email": email})


def open_booking(reference: str, email: str, code: str) -> BookingAccess:
    body = {"email": email, "code": code}
    answer = _call("POST", f"/bookings/{reference}/access-token", json=body)
    return BookingAccess("/bookings", answer["access_token"])


# Everything of a customer who is logged in.


def request_login_code(email: str) -> None:
    _call("POST", "/me/login-code", json={"email": email})


def log_in(email: str, code: str) -> str:
    """Swap the emailed code for an access token."""
    return _call("POST", "/me/login", json={"email": email, "code": code})["access_token"]


def log_out(token: str) -> None:
    _call("POST", "/me/logout", token=token)


def get_account(token: str) -> Account:
    return Account(**_call("GET", "/me", token=token))


def save_profile(token: str, details: dict[str, str]) -> Account:
    return Account(**_call("PUT", "/me/profile", json=details, token=token))


def create_booking(token: str, form: dict[str, Any]) -> Booking:
    return Booking(**_call("POST", "/me/bookings", json=form, token=token))


def list_my_bookings(token: str, period: str, limit: int) -> tuple[list[Booking], int]:
    """The first `limit` bookings that are "upcoming" or "past", and how many there are."""
    params = {"period": period, "limit": limit}
    page = _call("GET", "/me/bookings", params=params, token=token)
    return [Booking(**item) for item in page["items"]], page["total"]


def my_bookings(token: str) -> BookingAccess:
    return BookingAccess("/me/bookings", token)


@st.cache_resource(show_spinner=False)
def get_client() -> httpx.Client:
    """One client for all visitors, so that connections are reused."""
    return httpx.Client(base_url=get_settings().base_url, timeout=15)


def _list_slots(path: str, day: date, token: str | None = None) -> list[datetime]:
    answer = _call("GET", f"{path}/available-slots", params={"date": str(day)}, token=token)
    return [datetime.fromisoformat(slot["starts_at"]) for slot in answer["slots"]]


def _visitor_address() -> str | None:
    """The backend limits how often one visitor may book or ask for a code.

    Without this, all customers would look like one: this server. None on the same computer.
    """
    return st.context.ip_address


def _call(method: str, path: str, *, token: str | None = None, **request: Any) -> Any:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    if address := _visitor_address():
        headers["X-Forwarded-For"] = address
    # Reading changes nothing, so only the other requests can leave a doubt.
    no_answer = Unavailable if method == "GET" else NoAnswer
    try:
        response = get_client().request(method, f"/api/v1{path}", headers=headers, **request)
    except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
        raise Unavailable from exc
    except httpx.TransportError as exc:
        raise no_answer from exc
    if response.status_code >= 500:
        raise no_answer
    if not response.is_success:
        raise ApiError(response.status_code, response.json())
    return response.json() if response.content else None
