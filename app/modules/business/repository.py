"""Database queries for the business settings."""

from sqlalchemy.orm import Session

from app.modules.business.models import SETTINGS_ID, BusinessSettings


class BusinessSettingsRepository:
    def __init__(self, db: Session) -> None:
        self._db = db
        self._settings: BusinessSettings | None = None

    def get(self) -> BusinessSettings:
        # The session forgets what nobody holds on to. Kept here, the settings are read from the
        # database once for each request, and not every time somebody needs the time zone.
        # The migration creates the row, so a missing one is a broken database, not a 404.
        self._settings = self._db.get_one(BusinessSettings, SETTINGS_ID)
        return self._settings
