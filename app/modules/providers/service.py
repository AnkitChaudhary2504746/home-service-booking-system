"""Business rules for providers. Knows nothing about HTTP."""

from collections.abc import Sequence

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import commit_or_conflict
from app.core.exceptions import NotFoundError
from app.modules.business.service import BusinessSettingsService
from app.modules.catalog.service import CatalogService
from app.modules.providers.models import UNIQUE_PROVIDER_EMAIL_INDEX, Provider
from app.modules.providers.repository import ProviderRepository
from app.modules.providers.schemas import ProviderCreate, ProviderUpdate

CONFLICT_MESSAGES = {UNIQUE_PROVIDER_EMAIL_INDEX: "A provider with this email already exists"}


class ProviderService:
    def __init__(self, db: Session) -> None:
        self._db = db
        self._providers = ProviderRepository(db)
        self._catalog = CatalogService(db)
        self._business = BusinessSettingsService(db)

    def create_provider(self, data: ProviderCreate) -> Provider:
        details = data.model_dump(exclude={"service_ids"})
        details["mobile_number"] = self._business.read_mobile_number(data.mobile_number)
        services = self._catalog.get_services(data.service_ids)
        provider = Provider(**details, services=services)
        self._providers.add(provider)
        self._commit()
        return provider

    def update_provider(self, provider_id: int, data: ProviderUpdate) -> Provider:
        provider = self.lock_provider(provider_id)
        details = data.model_dump(exclude_unset=True, exclude={"service_ids"})
        if data.mobile_number is not None:
            details["mobile_number"] = self._business.read_mobile_number(data.mobile_number)
        for field, value in details.items():
            setattr(provider, field, value)
        if data.service_ids is not None:
            provider.services = self._catalog.get_services(data.service_ids)
            # The links live in another table, so this row's timestamp needs a push.
            provider.updated_at = func.now()
        self._commit()
        return provider

    def get_provider(self, provider_id: int) -> Provider:
        provider = self._providers.get(provider_id)
        if provider is None:
            raise NotFoundError("Provider not found")
        return provider

    def lock_provider(self, provider_id: int) -> Provider:
        """Make other changes to this provider wait until the current one is saved."""
        provider = self._providers.get_for_update(provider_id)
        if provider is None:
            raise NotFoundError("Provider not found")
        return provider

    def list_active(self) -> Sequence[Provider]:
        return self._providers.list_active()

    def list_active_for_service(self, service_id: int, *, lock: bool = False) -> Sequence[Provider]:
        """With `lock`, other bookings for these providers wait until this one is saved."""
        return self._providers.list_active_for_service(service_id, lock=lock)

    def list_providers(
        self,
        *,
        service_id: int | None = None,
        category_id: int | None = None,
        is_active: bool | None = None,
        search: str | None = None,
        limit: int,
        offset: int,
    ) -> tuple[Sequence[Provider], int]:
        return self._providers.list(
            service_id=service_id,
            category_id=category_id,
            is_active=is_active,
            search=search,
            limit=limit,
            offset=offset,
        )

    def _commit(self) -> None:
        commit_or_conflict(self._db, CONFLICT_MESSAGES)
