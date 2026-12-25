"""Business rules for the company-wide settings."""

from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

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

    def update_settings(self, data: BusinessSettingsUpdate) -> BusinessSettings:
        settings = self._settings.get()
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(settings, field, value)
        self._db.commit()
        return settings
