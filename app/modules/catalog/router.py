"""HTTP endpoints for the catalog. Thin on purpose: read the request, call the service layer."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.core.database import DbSession
from app.core.schemas import CONFLICT, NOT_FOUND, Page, Pagination, PathId, QueryId
from app.modules.catalog.models import Category, Service
from app.modules.catalog.schemas import (
    CategoryAdmin,
    CategoryCreate,
    CategoryPublic,
    CategoryUpdate,
    ServiceAdmin,
    ServiceCreate,
    ServicePublic,
    ServiceUpdate,
)
from app.modules.catalog.service import CatalogService

ADMIN_CATEGORIES = "Admin: Categories"
ADMIN_SERVICES = "Admin: Services"

admin_router = APIRouter(prefix="/admin")
public_router = APIRouter(tags=["Customer: Catalog"])


def get_catalog_service(db: DbSession) -> CatalogService:
    return CatalogService(db)


Catalog = Annotated[CatalogService, Depends(get_catalog_service)]
SearchQuery = Annotated[str | None, Query(max_length=100, description="Part of the service name")]


# Admin: categories


@admin_router.post(
    "/categories",
    tags=[ADMIN_CATEGORIES],
    response_model=CategoryAdmin,
    status_code=status.HTTP_201_CREATED,
    responses=CONFLICT,
)
def create_category(data: CategoryCreate, catalog: Catalog) -> Category:
    return catalog.create_category(data)


@admin_router.get("/categories", tags=[ADMIN_CATEGORIES], response_model=Page[CategoryAdmin])
def list_all_categories(catalog: Catalog, page: Pagination, is_active: bool | None = None) -> dict:
    items, total = catalog.list_categories(
        is_active=is_active, limit=page.limit, offset=page.offset
    )
    return {"items": items, "total": total, "limit": page.limit, "offset": page.offset}


@admin_router.patch(
    "/categories/{category_id}",
    tags=[ADMIN_CATEGORIES],
    response_model=CategoryAdmin,
    responses={**NOT_FOUND, **CONFLICT},
)
def update_category(category_id: PathId, data: CategoryUpdate, catalog: Catalog) -> Category:
    """Rename, activate or deactivate. Deactivating hides all of its services from customers."""
    return catalog.update_category(category_id, data)


# Admin: services


@admin_router.post(
    "/services",
    tags=[ADMIN_SERVICES],
    response_model=ServiceAdmin,
    status_code=status.HTTP_201_CREATED,
    responses={**NOT_FOUND, **CONFLICT},
)
def create_service(data: ServiceCreate, catalog: Catalog) -> Service:
    return catalog.create_service(data)


@admin_router.get("/services", tags=[ADMIN_SERVICES], response_model=Page[ServiceAdmin])
def list_all_services(
    catalog: Catalog,
    page: Pagination,
    category_id: QueryId | None = None,
    is_active: bool | None = None,
    search: SearchQuery = None,
) -> dict:
    items, total = catalog.list_services(
        category_id=category_id,
        is_active=is_active,
        search=search,
        limit=page.limit,
        offset=page.offset,
    )
    return {"items": items, "total": total, "limit": page.limit, "offset": page.offset}


@admin_router.get(
    "/services/{service_id}",
    tags=[ADMIN_SERVICES],
    response_model=ServiceAdmin,
    responses=NOT_FOUND,
)
def get_service(service_id: PathId, catalog: Catalog) -> Service:
    return catalog.get_service(service_id)


@admin_router.patch(
    "/services/{service_id}",
    tags=[ADMIN_SERVICES],
    response_model=ServiceAdmin,
    responses={**NOT_FOUND, **CONFLICT},
)
def update_service(service_id: PathId, data: ServiceUpdate, catalog: Catalog) -> Service:
    """Change any field. Send `is_active` to activate or deactivate the service."""
    return catalog.update_service(service_id, data)


# Customer


@public_router.get("/categories", response_model=Page[CategoryPublic])
def list_available_categories(catalog: Catalog, page: Pagination) -> dict:
    items, total = catalog.list_categories(is_active=True, limit=page.limit, offset=page.offset)
    return {"items": items, "total": total, "limit": page.limit, "offset": page.offset}


@public_router.get("/services", response_model=Page[ServicePublic])
def list_available_services(
    catalog: Catalog,
    page: Pagination,
    category_id: QueryId | None = None,
    search: SearchQuery = None,
) -> dict:
    items, total = catalog.list_available_services(
        category_id=category_id, search=search, limit=page.limit, offset=page.offset
    )
    return {"items": items, "total": total, "limit": page.limit, "offset": page.offset}


@public_router.get("/services/{service_id}", response_model=ServicePublic, responses=NOT_FOUND)
def get_available_service(service_id: PathId, catalog: Catalog) -> Service:
    return catalog.get_available_service(service_id)
