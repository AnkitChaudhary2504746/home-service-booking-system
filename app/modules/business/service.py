"""Business rules for the company-wide settings."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.core.exceptions import InvalidFieldError
from app.modules.business.models import BusinessSettings
from app.modules.business.repository import BusinessSettingsRepository
from app.modules.business.schemas import BusinessSettingsUpdate


class BusinessSettingsService:
    def __init__(self, db: Session) -> None:
        self._db = db
        self._settings = BusinessSettingsRepository(db)

    def get_settings(self) -> BusinessSettings:
        return self._settings.get()

    def get_timezone(self) -> ZoneInfo:
        return ZoneInfo(self.get_settings().timezone)

    def get_today(self) -> date:
        return datetime.now(self.get_timezone()).date()

    def get_last_bookable_day(self) -> date:
        return self.get_today() + timedelta(days=self.get_settings().booking_days_ahead)

    def read_mobile_number(self, number: str) -> str:
        """ "9876543210", "09876543210" and "919876543210" all become "+919876543210".

        `number` consists of digits, with or without a "+": the schema has checked that.
        """
        settings = self.get_settings()
        code, length = settings.country_code, settings.mobile_digits
        digits = number.removeprefix(code)
        if digits == number:  # The code is missing, or written without its "+".
            for prefix in (code.removeprefix("+"), "0"):
                if number.startswith(prefix) and len(number) == len(prefix) + length:
                    digits = number.removeprefix(prefix)
                    break
        if len(digits) != length or not digits.isdigit():
            raise InvalidFieldError("mobile_number", f"must be {code} and {length} digits")
        return code + digits

    def update_settings(self, data: BusinessSettingsUpdate) -> BusinessSettings:
        settings = self._settings.get()
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(settings, field, value)
        self._db.commit()
        return settings
