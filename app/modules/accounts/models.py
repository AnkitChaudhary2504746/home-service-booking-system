"""Database table for customer logins."""

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.access_codes import AccessCodeMixin
from app.core.database import Base


class CustomerLogin(AccessCodeMixin, Base):
    """A login code for one email address, which may belong to somebody who is new here."""

    __tablename__ = "customer_logins"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), index=True)
