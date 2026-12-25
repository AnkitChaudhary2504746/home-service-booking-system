"""Database tables for bookings, their history and the Booking ID counter."""

from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
    CheckConstraint,
    ColumnElement,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    and_,
    exists,
    func,
    not_,
    or_,
    text,
)
from sqlalchemy.dialects.postgresql import ExcludeConstraint
from sqlalchemy.orm import Mapped, aliased, column_property, mapped_column, relationship

from app.core.database import Base, TimestampMixin, text_enum
from app.modules.availability.models import TimeOff
from app.modules.catalog.models import Service
from app.modules.customers.models import Customer
from app.modules.providers.models import Provider

NO_OVERLAP_CONSTRAINT = "ex_bookings_provider_no_overlap"
NO_DUPLICATE_INDEX = "uq_bookings_customer_service_start"


class BookingStatus(StrEnum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    ASSIGNED = "assigned"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


# The job has not started, so the booking can still be moved, reassigned or cancelled.
OPEN = {BookingStatus.PENDING, BookingStatus.CONFIRMED, BookingStatus.ASSIGNED}


class BookingAction(StrEnum):
    CREATED = "created"
    STATUS_CHANGED = "status_changed"
    RESCHEDULED = "rescheduled"
    PROVIDER_CHANGED = "provider_changed"
    NEW_TIME_REQUESTED = "new_time_requested"


def _is_inactive(provider_id: ColumnElement[int]) -> ColumnElement[bool]:
    # A name of its own, because queries for bookings already read the providers table.
    provider = aliased(Provider)
    return (
        exists()
        .where(provider.id == provider_id, not_(provider.is_active))
        .correlate_except(provider)
    )


class Booking(TimestampMixin, Base):
    __tablename__ = "bookings"
    __table_args__ = (
        CheckConstraint("ends_at > starts_at", name="end_after_start"),
        # The guarantee against double booking: PostgreSQL refuses to save a booking whose
        # time overlaps another active booking of the same provider.
        ExcludeConstraint(
            (text("provider_id"), "="),
            (text("tstzrange(starts_at, ends_at)"), "&&"),
            where=text("status <> 'cancelled'"),
            using="gist",
            name=NO_OVERLAP_CONSTRAINT,
        ),
        # Submitting the same form twice must not create two bookings.
        Index(
            NO_DUPLICATE_INDEX,
            "customer_id",
            "service_id",
            "starts_at",
            unique=True,
            postgresql_where=text("status <> 'cancelled'"),
        ),
        Index("ix_bookings_starts_at", "starts_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    reference: Mapped[str] = mapped_column(String(20), unique=True)
    status: Mapped[BookingStatus] = mapped_column(text_enum(BookingStatus, length=20))

    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"))
    service_id: Mapped[int] = mapped_column(ForeignKey("services.id"), index=True)
    provider_id: Mapped[int] = mapped_column(ForeignKey("providers.id"))

    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    # Copied when the booking is made, so later changes elsewhere do not rewrite it.
    contact_name: Mapped[str] = mapped_column(String(100))
    contact_mobile_number: Mapped[str] = mapped_column(String(16))
    address: Mapped[str] = mapped_column(String(500))
    issue_description: Mapped[str] = mapped_column(Text)
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))

    customer: Mapped[Customer] = relationship(lazy="joined", innerjoin=True)
    service: Mapped[Service] = relationship(lazy="joined", innerjoin=True)
    provider: Mapped[Provider] = relationship(lazy="joined", innerjoin=True)
    history: Mapped[list["BookingEvent"]] = relationship(order_by="BookingEvent.id")

    # Its provider cannot come: they are away then, or not active any more. Worked out by the
    # database and never stored, so it is always true. It ends when the booking moves or gets
    # another provider, when the time off is removed, or when the provider is active again.
    needs_new_time: Mapped[bool] = column_property(
        and_(
            status.in_(OPEN),
            or_(
                exists()
                .where(
                    TimeOff.provider_id == provider_id,
                    TimeOff.starts_at < ends_at,
                    TimeOff.ends_at > starts_at,
                )
                .correlate_except(TimeOff),
                # Only visits to come: an old job that nobody closed is not a broken promise.
                and_(starts_at > func.now(), _is_inactive(provider_id)),
            ),
        )
    )


class BookingEvent(Base):
    """One line of a booking's history: what happened, and how the booking looked afterwards."""

    __tablename__ = "booking_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id"), index=True)
    action: Mapped[BookingAction] = mapped_column(text_enum(BookingAction, length=30))
    status: Mapped[BookingStatus] = mapped_column(text_enum(BookingStatus, length=20))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    provider_id: Mapped[int] = mapped_column(ForeignKey("providers.id"))
    note: Mapped[str] = mapped_column(String(500), server_default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    provider: Mapped[Provider] = relationship(lazy="joined", innerjoin=True)


class BookingCounter(Base):
    """The last Booking ID number used in each year."""

    __tablename__ = "booking_counters"

    year: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    last_number: Mapped[int]
