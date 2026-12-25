"""Business rules for the catalog. Knows nothing about HTTP."""

from collections.abc import Collection, Sequence

from sqlalchemy.orm import Session

from app.core.database import commit_or_conflict
from app.core.exceptions import NotFoundError
from app.modules.catalog.models import (
    UNIQUE_CATEGORY_NAME_INDEX,
    UNIQUE_SERVICE_NAME_INDEX,
    Category,
    Service,
)
from app.modules.catalog.repository import CategoryRepository, ServiceRepository
from app.modules.catalog.schemas import (
    CategoryCreate,
    CategoryUpdate,
    ServiceCreate,
    ServiceUpdate,
)

CONFLICT_MESSAGES = {
    UNIQUE_CATEGORY_NAME_INDEX: "A category with this name already exists",
    UNIQUE_SERVICE_NAME_INDEX: "A service with this name already exists",
}


class CatalogService:
    def __init__(self, db: Session) -> None:
        self._db = db
        self._categories = CategoryRepository(db)
        self._services = ServiceRepository(db)

    # Categories

    def create_category(self, data: CategoryCreate) -> Category:
        category = Category(**data.model_dump())
        self._categories.add(category)
        self._commit()
        return category

    def update_category(self, category_id: int, data: CategoryUpdate) -> Category:
        category = self.get_category(category_id)
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(category, field, value)
        self._commit()
        return category

    def get_category(self, category_id: int) -> Category:
        category = self._categories.get(category_id)
        if category is None:
            raise NotFoundError("Category not found")
        return category

    def list_categories(
        self, *, is_active: bool | None = None, limit: int, offset: int
    ) -> tuple[Sequence[Category], int]:
        return self._categories.list(is_active=is_active, limit=limit, offset=offset)

    # Services

    def create_service(self, data: ServiceCreate) -> Service:
        self.get_category(data.category_id)
        service = Service(**data.model_dump())
        self._services.add(service)
        self._commit()
        return service

    def update_service(self, service_id: int, data: ServiceUpdate) -> Service:
        service = self.get_service(service_id)
        if data.category_id is not None:
            self.get_category(data.category_id)
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(service, field, value)
        self._commit()
        return service

    def get_service(self, service_id: int) -> Service:
        service = self._services.get(service_id)
        if service is None:
            raise NotFoundError("Service not found")
        return service

    def get_services(self, service_ids: Collection[int]) -> list[Service]:
        """Return all the given services, or fail if any of them does not exist."""
        services = self._services.get_many(service_ids)
        missing = set(service_ids) - {service.id for service in services}
        if missing:
            raise NotFoundError(f"Service not found: {', '.join(map(str, sorted(missing)))}")
        return list(services)

    def list_services(
        self,
        *,
        category_id: int | None = None,
        is_active: bool | None = None,
        search: str | None = None,
        limit: int,
        offset: int,
    ) -> tuple[Sequence[Service], int]:
        return self._services.list(
            category_id=category_id,
            is_active=is_active,
            category_is_active=None,
            search=search,
            limit=limit,
            offset=offset,
        )

    # What customers may see: the service and its category must both be active.

    def get_available_service(self, service_id: int) -> Service:
        service = self.get_service(service_id)
        if not (service.is_active and service.category.is_active):
            # Same answer as an unknown id, so customers cannot tell that it exists.
            raise NotFoundError("Service not found")
        return service

    def list_available_services(
        self,
        *,
        category_id: int | None = None,
        search: str | None = None,
        limit: int,
        offset: int,
    ) -> tuple[Sequence[Service], int]:
        return self._services.list(
            category_id=category_id,
            is_active=True,
            category_is_active=True,
            search=search,
            limit=limit,
            offset=offset,
        )

    def _commit(self) -> None:
        commit_or_conflict(self._db, CONFLICT_MESSAGES)
