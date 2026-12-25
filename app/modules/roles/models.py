"""Database table for roles: what a group of people may see and change."""

from enum import StrEnum

from sqlalchemy import Index, String, false, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin

UNIQUE_ROLE_NAME_INDEX = "uq_roles_name_lower"


class Area(StrEnum):
    """The parts of the admin side. Every admin endpoint belongs to one of them.

    People and roles are missing on purpose: only full access opens them. Whoever could change
    roles could give themselves every other permission.
    """

    BOOKINGS = "bookings"
    CUSTOMERS = "customers"
    PROVIDERS = "providers"
    SERVICES = "services"
    EMAILS = "emails"
    SETTINGS = "settings"


class Access(StrEnum):
    NONE = "none"
    VIEW = "view"
    MANAGE = "manage"  # includes viewing


class Role(TimestampMixin, Base):
    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50))
    # The one role that may do everything, now and in areas that are added later.
    full_access: Mapped[bool] = mapped_column(server_default=false())
    # Such as {"bookings": "manage"}. An area that is missing is closed.
    permissions: Mapped[dict[str, str]] = mapped_column(JSONB, server_default=text("'{}'"))

    def allows(self, area: Area, needed: Access) -> bool:
        granted = self.permissions.get(area, Access.NONE)
        return self.full_access or granted in {needed, Access.MANAGE}


Index(UNIQUE_ROLE_NAME_INDEX, func.lower(Role.name), unique=True)
Index("uq_roles_one_full_access", Role.full_access, unique=True, postgresql_where=Role.full_access)
