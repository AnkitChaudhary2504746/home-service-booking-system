"""Database table for admins."""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, func, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin
from app.modules.roles.models import Role

UNIQUE_ADMIN_EMAIL_INDEX = "uq_admins_email_lower"


class Admin(TimestampMixin, Base):
    """A person who works on the business side. Their role says what they may do."""

    __tablename__ = "admins"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(254))
    password_hash: Mapped[str] = mapped_column(String(200))
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id"), index=True)
    is_active: Mapped[bool] = mapped_column(server_default=true())

    # Part of every token. Increasing it makes all earlier tokens of this admin invalid.
    token_version: Mapped[int] = mapped_column(server_default="1")

    failed_logins: Mapped[int] = mapped_column(server_default="0")
    login_paused_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    role: Mapped[Role] = relationship(lazy="selectin")


class EndedLogin(Base):
    """A token whose owner logged out before it expired. It must never work again."""

    __tablename__ = "ended_admin_logins"

    token_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    # By then the token has expired anyway, so the row can go.
    forget_after: Mapped[datetime] = mapped_column(DateTime(timezone=True))


Index(UNIQUE_ADMIN_EMAIL_INDEX, func.lower(Admin.email), unique=True)
