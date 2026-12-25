"""Database table for the codes that let customers manage one booking without an account."""

from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.core.access_codes import AccessCodeMixin
from app.core.database import Base


class BookingAccess(AccessCodeMixin, Base):
    """A code for one booking."""

    __tablename__ = "booking_access"

    id: Mapped[int] = mapped_column(primary_key=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id"), index=True)
