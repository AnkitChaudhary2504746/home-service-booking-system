"""Database table for admins."""

from datetime import datetime

from sqlalchemy import DateTime, Index, String, func, true
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin

UNIQUE_ADMIN_EMAIL_INDEX = "uq_admins_email_lower"


class Admin(TimestampMixin, Base):
    """A person who runs the business side of the system."""

    __tablename__ = "admins"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(254))
    password_hash: Mapped[str] = mapped_column(String(200))
    is_active: Mapped[bool] = mapped_column(server_default=true())

    # Part of every token. Increasing it makes all earlier tokens of this admin invalid.
    token_version: Mapped[int] = mapped_column(server_default="1")

    failed_logins: Mapped[int] = mapped_column(server_default="0")
    login_paused_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


Index(UNIQUE_ADMIN_EMAIL_INDEX, func.lower(Admin.email), unique=True)
