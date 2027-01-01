"""Calls to our backend. Everything we say about services and bookings comes from here."""

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any, Self
from zoneinfo import ZoneInfo

import httpx
from pydantic import BaseModel

from app.core.rate_limits import keyed_hash


class BackendUnavailable(Exception):
    """The backend cannot be reached or has a problem of its own. Nothing was changed."""


class NoAnswer(BackendUnavailable):
    """We asked for a change, but do not know whether the backend made it."""


class NotFound(Exception):
    """The backend does not know it, or customers can no longer choose it."""


class LoginEnded(Exception):
    """The access token of this customer does not work any more."""


class Refused(Exception):
    """The backend says no to a customer, and why."""

    def __init__(self, status: int, body: dict[str, Any]) -> None:
        detail = body.get("detail")
        self.is_limit = status == 429  # too many attempts
        # Wrong input comes as a list, with the name of each field.
        self.fields = [str(e["loc"][-1]) for e in detail] if isinstance(detail, list) else []
        self.suggested_times = [
            datetime.fromisoformat(value) for value in body.get("suggested_times", [])
        ]
        super().__init__(detail if isinstance(detail, str) else "Please check your details")


class Business(BaseModel):
    company_name: str
    timezone: str
    currency: str
    booking_days_ahead: int
    customer_change_notice_minutes: int
    country_code: str
    mobile_digits: int
    booking_intro: str
    contact_phone: str
    contact_email: str

    @property
    def now(self) -> datetime:
        return datetime.now(ZoneInfo(self.timezone))

    @property
    def today(self) -> date:
        return self.now.date()

    @property
    def last_day(self) -> date:
        """The last day on which a visit can be booked."""
        return self.today + timedelta(days=self.booking_days_ahead)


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
    profile: Profile | None  # empty until a new customer has given their details


class Backend:
    """Nothing is remembered for long: what an admin changes counts for the very next message.

    `customer` is a WhatsApp ID. The backend limits how often one visitor may try something, and
    without it, all customers on WhatsApp would look like one.
    """

    def __init__(self, http: httpx.Client) -> None:
        self._http = http
        self._answers: dict[str, Any] | None = None

    def for_one_message(self) -> Self:
        """Asks nothing twice while one message is answered. Use a new one for the next message."""
        copy = type(self)(self._http)
        copy._answers = {}
        return copy

    # What everyone may see

    def get_business(self) -> Business:
        return Business(**self._call("GET", "/business"))

    def list_services(self) -> list[Service]:
        services: list[Service] = []
        while True:
            params = {"limit": 100, "offset": len(services)}
            page = self._call("GET", "/services", params=params)
            services += [Service(**item) for item in page["items"]]
            if not page["items"] or len(services) >= page["total"]:
                return services

    def get_service(self, service_id: int) -> Service:
        return Service(**self._call("GET", f"/services/{service_id}"))

    def list_free_days(self, service_id: int, first: date, limit: int) -> list[tuple[date, int]]:
        """The next days with free times, each with the number of its free times."""
        return self._list_days(f"/services/{service_id}", first, limit)

    def list_free_times(self, service_id: int, day: date) -> list[datetime]:
        return self._list_times(f"/services/{service_id}", day)

    # Logging in

    def request_login_code(self, email: str, customer: str) -> None:
        self._call("POST", "/me/login-code", customer=customer, json={"email": email})

    def log_in(self, email: str, code: str, customer: str) -> tuple[str, datetime]:
        """Swap the emailed code for an access token and the time when it ends."""
        body = {"email": email, "code": code}
        answer = self._call("POST", "/me/login", customer=customer, json=body)
        return answer["access_token"], datetime.fromisoformat(answer["expires_at"])

    def log_out(self, token: str) -> None:
        self._call("POST", "/me/logout", token=token)

    # Everything of a customer who is logged in

    def get_account(self, token: str) -> Account:
        return Account(**self._call("GET", "/me", token=token))

    def save_profile(self, token: str, details: dict[str, str]) -> None:
        self._call("PUT", "/me/profile", token=token, json=details)

    def create_booking(self, token: str, form: dict[str, Any], customer: str) -> Booking:
        answer = self._call("POST", "/me/bookings", token=token, customer=customer, json=form)
        return Booking(**answer)

    def list_my_bookings(
        self, token: str, period: str, *, limit: int, offset: int = 0
    ) -> tuple[list[Booking], int]:
        """Some of the "upcoming" or "past" bookings, and how many there are in total."""
        params = {"period": period, "limit": limit, "offset": offset}
        page = self._call("GET", "/me/bookings", token=token, params=params)
        return [Booking(**item) for item in page["items"]], page["total"]

    def get_my_booking(self, token: str, reference: str) -> Booking:
        return Booking(**self._call("GET", f"/me/bookings/{reference}", token=token))

    def list_days_to_move(
        self, token: str, reference: str, first: date, limit: int
    ) -> list[tuple[date, int]]:
        return self._list_days(f"/me/bookings/{reference}", first, limit, token)

    def list_times_to_move(self, token: str, reference: str, day: date) -> list[datetime]:
        return self._list_times(f"/me/bookings/{reference}", day, token)

    def move_booking(self, token: str, reference: str, starts_at: datetime) -> Booking:
        body = {"starts_at": starts_at.isoformat()}
        path = f"/me/bookings/{reference}/reschedule"
        return Booking(**self._call("POST", path, token=token, json=body))

    def cancel_booking(self, token: str, reference: str, reason: str) -> Booking:
        path = f"/me/bookings/{reference}/cancel"
        return Booking(**self._call("POST", path, token=token, json={"reason": reason}))

    # Helpers

    def _list_days(
        self, path: str, first: date, limit: int, token: str | None = None
    ) -> list[tuple[date, int]]:
        params = {"from": str(first), "limit": limit}
        answer = self._call("GET", f"{path}/available-days", token=token, params=params)
        return [(date.fromisoformat(d["date"]), d["free_times"]) for d in answer["days"]]

    def _list_times(self, path: str, day: date, token: str | None = None) -> list[datetime]:
        params = {"date": str(day)}
        answer = self._call("GET", f"{path}/available-slots", token=token, params=params)
        return [datetime.fromisoformat(slot["starts_at"]) for slot in answer["slots"]]

    def _call(
        self,
        method: str,
        path: str,
        *,
        token: str | None = None,
        customer: str | None = None,
        **more: Any,
    ) -> Any:
        if self._answers is None:
            return self._send(method, path, token, customer, more)
        if method != "GET":
            self._answers.clear()  # It can change everything that we know.
            return self._send(method, path, token, customer, more)
        question = f"{path} {token} {more}"
        if question not in self._answers:
            self._answers[question] = self._send(method, path, token, customer, more)
        return self._answers[question]

    def _send(
        self, method: str, path: str, token: str | None, customer: str | None, more: dict[str, Any]
    ) -> Any:
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        if customer:
            # Scrambled, because it ends up in the log of the backend.
            headers["X-Forwarded-For"] = f"whatsapp-{keyed_hash(customer)[:16]}"
        # Reading changes nothing, so only the other requests can leave a doubt.
        no_answer = BackendUnavailable if method == "GET" else NoAnswer
        try:
            response = self._http.request(method, f"/api/v1{path}", headers=headers, **more)
        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
            raise BackendUnavailable(type(exc).__name__) from exc
        except httpx.HTTPError as exc:
            raise no_answer(type(exc).__name__) from exc
        status = response.status_code
        if status >= 500:
            raise no_answer(f"status {status}")
        if status == 401:
            raise LoginEnded
        if status == 404 or (status == 422 and method == "GET"):
            raise NotFound(path)
        if not response.is_success:
            raise Refused(status, response.json())
        return response.json() if response.content else None
