"""Database table for customers."""

from sqlalchemy import Index, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin

UNIQUE_CUSTOMER_EMAIL_INDEX = "uq_customers_email_lower"


class Customer(TimestampMixin, Base):
    """A person who books services. The email identifies them, also when they log in."""

    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(254))
    mobile_number: Mapped[str] = mapped_column(String(16))
    address: Mapped[str] = mapped_column(String(500))


Index(UNIQUE_CUSTOMER_EMAIL_INDEX, func.lower(Customer.email), unique=True)
