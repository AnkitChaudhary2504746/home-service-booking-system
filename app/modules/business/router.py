"""HTTP endpoints for the business settings."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.database import DbSession
from app.modules.business.models import BusinessSettings
from app.modules.business.schemas import (
    BusinessPublic,
    BusinessSettingsAdmin,
    BusinessSettingsUpdate,
)
from app.modules.business.service import BusinessSettingsService

public_router = APIRouter(prefix="/business", tags=["Customer: Company"])
admin_router = APIRouter(prefix="/admin/settings", tags=["Admin: Settings"])
# Every admin screen needs the time zone and the currency, whatever the role allows.
shared_router = APIRouter(prefix="/admin/settings", tags=["Admin: Settings"])


def get_settings_service(db: DbSession) -> BusinessSettingsService:
    return BusinessSettingsService(db)


Settings = Annotated[BusinessSettingsService, Depends(get_settings_service)]


@public_router.get("", response_model=BusinessPublic)
def get_business(settings: Settings) -> BusinessSettings:
    """Everything about the company that the booking page shows."""
    return settings.get_settings()


@shared_router.get("", response_model=BusinessSettingsAdmin)
def get_settings(settings: Settings) -> BusinessSettings:
    return settings.get_settings()


@admin_router.patch("", response_model=BusinessSettingsAdmin)
def update_settings(data: BusinessSettingsUpdate, settings: Settings) -> BusinessSettings:
    return settings.update_settings(data)
