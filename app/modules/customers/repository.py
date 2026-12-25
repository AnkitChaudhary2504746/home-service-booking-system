"""Database queries for customers. No business rules here."""

from collections.abc import Sequence

from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.modules.customers.models import Customer


class CustomerRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def add(self, customer: Customer) -> None:
        self._db.add(customer)

    def add_if_new(self, **details: str) -> None:
        """Insert the customer, or do nothing if the email is already registered."""
        self._db.execute(insert(Customer).values(**details).on_conflict_do_nothing())

    def get(self, customer_id: int) -> Customer | None:
        return self._db.get(Customer, customer_id)

    def get_by_email(self, email: str) -> Customer | None:
        return self._db.scalar(select(Customer).where(func.lower(Customer.email) == email.lower()))

    def list(
        self, *, search: str | None, limit: int, offset: int
    ) -> tuple[Sequence[Customer], int]:
        """Return one page of matching customers and the total number of matches."""
        filters = []
        if search:
            filters.append(
                or_(
                    Customer.name.icontains(search, autoescape=True),
                    Customer.email.icontains(search, autoescape=True),
                    Customer.mobile_number.icontains(search, autoescape=True),
                )
            )

        total = self._db.scalar(select(func.count()).select_from(Customer).where(*filters)) or 0
        customers = self._db.scalars(
            select(Customer)
            .where(*filters)
            .order_by(func.lower(Customer.name), Customer.id)
            .limit(limit)
            .offset(offset)
        ).all()
        return customers, total
