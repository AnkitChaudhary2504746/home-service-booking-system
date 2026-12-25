"""Database queries for providers. No business rules here."""

from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.catalog.models import Service
from app.modules.providers.models import Provider


class ProviderRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def add(self, provider: Provider) -> None:
        self._db.add(provider)

    def get(self, provider_id: int) -> Provider | None:
        return self._db.get(Provider, provider_id)

    def get_for_update(self, provider_id: int) -> Provider | None:
        """Lock the provider, so simultaneous edits wait for each other."""
        return self._db.get(Provider, provider_id, with_for_update=True)

    def list_active(self) -> Sequence[Provider]:
        return self._db.scalars(
            select(Provider)
            .where(Provider.is_active)
            .order_by(func.lower(Provider.name), Provider.id)
        ).all()

    def list_active_for_service(self, service_id: int, *, lock: bool) -> Sequence[Provider]:
        query = (
            select(Provider)
            .where(Provider.is_active, Provider.services.any(Service.id == service_id))
            .order_by(Provider.id)
        )
        if lock:
            # Always locking in id order means two requests can never block each other forever.
            query = query.with_for_update()
        return self._db.scalars(query).all()

    def list(
        self,
        *,
        service_id: int | None,
        category_id: int | None,
        is_active: bool | None,
        search: str | None,
        limit: int,
        offset: int,
    ) -> tuple[Sequence[Provider], int]:
        """Return one page of matching providers and the total number of matches."""
        filters = []
        if service_id is not None:
            filters.append(Provider.services.any(Service.id == service_id))
        if category_id is not None:
            filters.append(Provider.services.any(Service.category_id == category_id))
        if is_active is not None:
            filters.append(Provider.is_active == is_active)
        if search:
            filters.append(Provider.name.icontains(search, autoescape=True))

        total = self._db.scalar(select(func.count()).select_from(Provider).where(*filters)) or 0
        providers = self._db.scalars(
            select(Provider)
            .where(*filters)
            .order_by(func.lower(Provider.name), Provider.id)
            .limit(limit)
            .offset(offset)
        ).all()
        return providers, total
