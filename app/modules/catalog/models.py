"""Database tables for the service catalog."""

from datetime import timedelta
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Index, Numeric, String, Text, func, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin

UNIQUE_CATEGORY_NAME_INDEX = "uq_categories_name_lower"
UNIQUE_SERVICE_NAME_INDEX = "uq_services_name_lower"


class Category(TimestampMixin, Base):
    """A group of services, such as "Plumbing". Admins manage the list."""

    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50))
    is_active: Mapped[bool] = mapped_column(server_default=true())


class Service(TimestampMixin, Base):
    """A home service the company sells, such as "Tap repair"."""

    __tablename__ = "services"
    __table_args__ = (
        CheckConstraint("price > 0", name="price_positive"),
        CheckConstraint("duration_minutes > 0", name="duration_positive"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(Text)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"), index=True)
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    duration_minutes: Mapped[int]
    is_active: Mapped[bool] = mapped_column(server_default=true())

    # Loaded in the same query as the service, so a list never runs one query per row.
    category: Mapped[Category] = relationship(lazy="joined", innerjoin=True)

    @property
    def duration(self) -> timedelta:
        return timedelta(minutes=self.duration_minutes)


# "Tap Repair" and "tap repair" count as the same name.
Index(UNIQUE_CATEGORY_NAME_INDEX, func.lower(Category.name), unique=True)
Index(UNIQUE_SERVICE_NAME_INDEX, func.lower(Service.name), unique=True)
