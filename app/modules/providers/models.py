"""Database tables for service providers."""

from sqlalchemy import Column, ForeignKey, Index, String, Table, func, text, true
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin
from app.modules.catalog.models import Category, Service

UNIQUE_PROVIDER_EMAIL_INDEX = "uq_providers_email_lower"

# One row for each service a provider offers.
provider_services = Table(
    "provider_services",
    Base.metadata,
    Column("provider_id", ForeignKey("providers.id"), primary_key=True),
    Column("service_id", ForeignKey("services.id"), primary_key=True, index=True),
)


class Provider(TimestampMixin, Base):
    """A person who carries out services, such as a plumber."""

    __tablename__ = "providers"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(254))
    mobile_number: Mapped[str] = mapped_column(String(16))
    skills: Mapped[list[str]] = mapped_column(ARRAY(String(50)), server_default=text("'{}'"))
    is_active: Mapped[bool] = mapped_column(server_default=true())

    # "selectin" loads the services of a whole page of providers in one extra query.
    services: Mapped[list[Service]] = relationship(
        secondary=provider_services, lazy="selectin", order_by=func.lower(Service.name)
    )

    @property
    def categories(self) -> list[Category]:
        """Worked out from the services, so the two can never disagree."""
        unique = {service.category.id: service.category for service in self.services}
        return sorted(unique.values(), key=lambda category: category.name.lower())


Index(UNIQUE_PROVIDER_EMAIL_INDEX, func.lower(Provider.email), unique=True)
