"""Business rules for customers. Knows nothing about HTTP."""

from collections.abc import Sequence

from sqlalchemy.orm import Session

from app.core.database import commit_or_conflict
from app.core.exceptions import NotFoundError
from app.modules.business.service import BusinessSettingsService
from app.modules.customers.models import UNIQUE_CUSTOMER_EMAIL_INDEX, Customer
from app.modules.customers.repository import CustomerRepository
from app.modules.customers.schemas import CustomerCreate, CustomerUpdate

CONFLICT_MESSAGES = {UNIQUE_CUSTOMER_EMAIL_INDEX: "A customer with this email already exists"}


class CustomerService:
    def __init__(self, db: Session) -> None:
        self._db = db
        self._customers = CustomerRepository(db)
        self._business = BusinessSettingsService(db)

    def create_customer(self, data: CustomerCreate) -> Customer:
        customer = Customer(**self._read(data))
        self._customers.add(customer)
        self._commit()
        return customer

    def find_or_add(self, data: CustomerCreate) -> Customer:
        """Used when booking, as part of saving the booking.

        An existing customer is returned unchanged: a visit can be at another address, or be
        booked for somebody else in the family.
        """
        self._customers.add_if_new(**self._read(data))
        return self._customers.get_by_email(data.email)

    def update_customer(self, customer_id: int, data: CustomerUpdate) -> Customer:
        customer = self.get_customer(customer_id)
        for field, value in self._read(data).items():
            setattr(customer, field, value)
        self._commit()
        return customer

    def find_by_email(self, email: str) -> Customer | None:
        return self._customers.get_by_email(email)

    def get_customer(self, customer_id: int) -> Customer:
        customer = self._customers.get(customer_id)
        if customer is None:
            raise NotFoundError("Customer not found")
        return customer

    def list_customers(
        self, *, search: str | None = None, limit: int, offset: int
    ) -> tuple[Sequence[Customer], int]:
        return self._customers.list(search=search, limit=limit, offset=offset)

    def _read(self, data: CustomerCreate | CustomerUpdate) -> dict[str, str]:
        """What was sent, with the mobile number the way it is saved."""
        details = data.model_dump(exclude_unset=True)
        if "mobile_number" in details:
            details["mobile_number"] = self._business.read_mobile_number(details["mobile_number"])
        return details

    def _commit(self) -> None:
        commit_or_conflict(self._db, CONFLICT_MESSAGES)
