"""Database queries for the catalog. No business rules here."""

from collections.abc import Collection, Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.catalog.models import Category, Service


class CategoryRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def add(self, category: Category) -> None:
        self._db.add(category)

    def get(self, category_id: int) -> Category | None:
        return self._db.get(Category, category_id)

    def list(
        self, *, is_active: bool | None, limit: int, offset: int
    ) -> tuple[Sequence[Category], int]:
        """Return one page of matching categories and the total number of matches."""
        filters = []
        if is_active is not None:
            filters.append(Category.is_active == is_active)

        total = self._db.scalar(select(func.count()).select_from(Category).where(*filters)) or 0
        categories = self._db.scalars(
            select(Category)
            .where(*filters)
            .order_by(func.lower(Category.name))
            .limit(limit)
            .offset(offset)
        ).all()
        return categories, total


class ServiceRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def add(self, service: Service) -> None:
        self._db.add(service)

    def get(self, service_id: int) -> Service | None:
        return self._db.get(Service, service_id)

    def get_many(self, service_ids: Collection[int]) -> Sequence[Service]:
        return self._db.scalars(select(Service).where(Service.id.in_(service_ids))).all()

    def list(
        self,
        *,
        category_id: int | None,
        is_active: bool | None,
        category_is_active: bool | None,
        search: str | None,
        limit: int,
        offset: int,
    ) -> tuple[Sequence[Service], int]:
        """Return one page of matching services and the total number of matches."""
        filters = []
        if category_id is not None:
            filters.append(Service.category_id == category_id)
        if is_active is not None:
            filters.append(Service.is_active == is_active)
        if category_is_active is not None:
            filters.append(Service.category.has(Category.is_active == category_is_active))
        if search:
            filters.append(Service.name.icontains(search, autoescape=True))

        total = self._db.scalar(select(func.count()).select_from(Service).where(*filters)) or 0
        services = self._db.scalars(
            select(Service)
            .where(*filters)
            .order_by(func.lower(Service.name))
            .limit(limit)
            .offset(offset)
        ).all()
        return services, total
