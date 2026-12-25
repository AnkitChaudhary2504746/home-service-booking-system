"""Database queries for booking access. No business rules here."""

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.bookings.models import Booking
from app.modules.self_service.models import BookingAccess


class BookingAccessRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def add(self, access: BookingAccess) -> None:
        self._db.add(access)

    def list_since(self, booking_id: int, since: datetime) -> Sequence[BookingAccess]:
        """Codes created after a moment, newest first."""
        return self._db.scalars(
            select(BookingAccess)
            .where(BookingAccess.booking_id == booking_id, BookingAccess.created_at > since)
            .order_by(BookingAccess.id.desc())
        ).all()

    def get_latest(self, booking_id: int) -> BookingAccess | None:
        return self._db.scalar(
            select(BookingAccess)
            .where(BookingAccess.booking_id == booking_id)
            .order_by(BookingAccess.id.desc())
            .limit(1)
        )

    def find_token(self, reference: str, token_hash: str, now: datetime) -> BookingAccess | None:
        """The access for this booking with this token, if it has not expired."""
        return self._db.scalar(
            select(BookingAccess)
            .join(Booking, Booking.id == BookingAccess.booking_id)
            .where(
                Booking.reference == reference,
                BookingAccess.token_hash == token_hash,
                BookingAccess.token_expires_at > now,
            )
        )
