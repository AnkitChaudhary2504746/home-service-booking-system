"""Database table for the business settings."""

from sqlalchemy import CheckConstraint, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin

SETTINGS_ID = 1


class BusinessSettings(TimestampMixin, Base):
    """Company-wide settings that admins can change. The table always has exactly one row."""

    __tablename__ = "business_settings"
    __table_args__ = (
        CheckConstraint(f"id = {SETTINGS_ID}", name="single_row"),
        CheckConstraint("slot_interval_minutes > 0", name="slot_interval_positive"),
        CheckConstraint("customer_change_notice_minutes >= 0", name="change_notice_not_negative"),
        CheckConstraint("booking_days_ahead > 0", name="booking_days_ahead_positive"),
        CheckConstraint("mobile_digits BETWEEN 4 AND 12", name="mobile_digits_sensible"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    company_name: Mapped[str] = mapped_column(String(100))
    timezone: Mapped[str] = mapped_column(String(64))
    currency: Mapped[str] = mapped_column(String(3))
    slot_interval_minutes: Mapped[int]
    customer_change_notice_minutes: Mapped[int]
    booking_days_ahead: Mapped[int]
    # Every mobile number is the country code and this many digits, such as +91 and 10.
    country_code: Mapped[str] = mapped_column(String(5))
    mobile_digits: Mapped[int]
    # The first words on the booking page.
    booking_headline: Mapped[str] = mapped_column(String(100))
    booking_intro: Mapped[str] = mapped_column(String(300))
    # Shown to customers who need help. Empty means: not shown.
    contact_phone: Mapped[str] = mapped_column(String(30))
    contact_email: Mapped[str] = mapped_column(String(254))
