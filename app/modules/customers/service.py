"""Business rules for customers. Knows nothing about HTTP."""

from collections.abc import Sequence

from sqlalchemy.orm import Session

from app.core.database import commit_or_conflict
from app.core.exceptions import NotFoundError
from app.modules.customers.models import UNIQUE_CUSTOMER_EMAIL_INDEX, Customer
from app.modules.customers.repository import CustomerRepository
from app.modules.customers.schemas import CustomerCreate, CustomerUpdate

CONFLICT_MESSAGES = {UNIQUE_CUSTOMER_EMAIL_INDEX: "A customer with this email already exists"}


class CustomerService:
    def __init__(self, db: Session) -> None:
        self._db = db
        self._customers = CustomerRepository(db)

    def create_customer(self, data: CustomerCreate) -> Customer:
        customer = Customer(**data.model_dump())
        self._customers.add(customer)
        self._commit()
        return customer

    def find_or_add(self, data: CustomerCreate) -> Customer:
        """Used by the public booking form, as part of saving the booking.

        An existing customer is returned unchanged: the form is open to everyone, so it
        must not be able to overwrite somebody's details.
        """
        self._customers.add_if_new(**data.model_dump())
        return self._customers.get_by_email(data.email)

    def update_customer(self, customer_id: int, data: CustomerUpdate) -> Customer:
        customer = self.get_customer(customer_id)
        for field, value in data.model_dump(exclude_unset=True).items():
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

    def _commit(self) -> None:
        commit_or_conflict(self._db, CONFLICT_MESSAGES)
