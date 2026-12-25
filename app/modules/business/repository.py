"""Database queries for the business settings."""

from sqlalchemy.orm import Session

from app.modules.business.models import SETTINGS_ID, BusinessSettings


class BusinessSettingsRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def get(self) -> BusinessSettings:
        # The migration creates the row, so a missing one is a broken database, not a 404.
        return self._db.get_one(BusinessSettings, SETTINGS_ID)
