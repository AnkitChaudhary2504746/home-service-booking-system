"""HTTP endpoints for providers. Admin only: customers never see provider contact details."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.core.database import DbSession
from app.core.schemas import CONFLICT, NOT_FOUND, Page, Pagination, PathId, QueryId
from app.modules.availability.schemas import JobHandover
from app.modules.bookings.absence import AbsencePlanner
from app.modules.providers.models import Provider
from app.modules.providers.schemas import ProviderAdmin, ProviderCreate, ProviderUpdate
from app.modules.providers.service import ProviderService

admin_router = APIRouter(prefix="/admin/providers", tags=["Admin: Providers"])


def get_provider_service(db: DbSession) -> ProviderService:
    return ProviderService(db)


def get_absence_planner(db: DbSession) -> AbsencePlanner:
    return AbsencePlanner(db)


Providers = Annotated[ProviderService, Depends(get_provider_service)]
Planner = Annotated[AbsencePlanner, Depends(get_absence_planner)]


@admin_router.post(
    "",
    response_model=ProviderAdmin,
    status_code=status.HTTP_201_CREATED,
    responses={**NOT_FOUND, **CONFLICT},
)
def create_provider(data: ProviderCreate, providers: Providers) -> Provider:
    return providers.create_provider(data)


@admin_router.get("", response_model=Page[ProviderAdmin])
def list_providers(
    providers: Providers,
    page: Pagination,
    service_id: QueryId | None = None,
    category_id: QueryId | None = None,
    is_active: bool | None = None,
    search: Annotated[
        str | None, Query(max_length=100, description="Part of the provider name")
    ] = None,
) -> dict:
    items, total = providers.list_providers(
        service_id=service_id,
        category_id=category_id,
        is_active=is_active,
        search=search,
        limit=page.limit,
        offset=page.offset,
    )
    return {"items": items, "total": total, "limit": page.limit, "offset": page.offset}


@admin_router.get("/{provider_id}", response_model=ProviderAdmin, responses=NOT_FOUND)
def get_provider(provider_id: PathId, providers: Providers) -> Provider:
    return providers.get_provider(provider_id)


@admin_router.patch(
    "/{provider_id}", response_model=ProviderAdmin, responses={**NOT_FOUND, **CONFLICT}
)
def update_provider(provider_id: PathId, data: ProviderUpdate, planner: Planner) -> Provider:
    """Change any field. `service_ids` and `skills` replace the whole current list.

    With `is_active: false`, or without a service they have a job for, those jobs go to a provider
    who is free at the same time. If nobody is, the customer gets an email and chooses a new time.
    """
    return planner.update_provider(provider_id, data)


@admin_router.post("/{provider_id}/preview", response_model=list[JobHandover], responses=NOT_FOUND)
def preview_update(
    provider_id: PathId, data: ProviderUpdate, planner: Planner
) -> list[JobHandover]:
    """What would this change do to the jobs of the provider? Saves nothing."""
    return planner.preview_update(provider_id, data)


@admin_router.post(
    "/{provider_id}/solve-jobs", response_model=list[JobHandover], responses=NOT_FOUND
)
def solve_jobs(provider_id: PathId, planner: Planner) -> list[JobHandover]:
    """Look again for somebody who is free for the jobs that this provider cannot do."""
    return planner.settle(provider_id)
