"""HTTP endpoints for the business settings."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.database import DbSession
from app.modules.business.models import BusinessSettings
from app.modules.business.schemas import BusinessSettingsAdmin, BusinessSettingsUpdate
from app.modules.business.service import BusinessSettingsService

admin_router = APIRouter(prefix="/admin/settings", tags=["Admin: Settings"])


def get_settings_service(db: DbSession) -> BusinessSettingsService:
    return BusinessSettingsService(db)


Settings = Annotated[BusinessSettingsService, Depends(get_settings_service)]


@admin_router.get("", response_model=BusinessSettingsAdmin)
def get_settings(settings: Settings) -> BusinessSettings:
    return settings.get_settings()


@admin_router.patch("", response_model=BusinessSettingsAdmin)
def update_settings(data: BusinessSettingsUpdate, settings: Settings) -> BusinessSettings:
    return settings.update_settings(data)
