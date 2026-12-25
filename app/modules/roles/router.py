"""HTTP endpoints for roles. Only for people with full access, see main.py."""

from collections.abc import Sequence
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.database import DbSession
from app.core.schemas import CONFLICT, NOT_FOUND, PathId
from app.modules.roles.models import Role
from app.modules.roles.schemas import RoleAdmin, RoleCreate, RoleUpdate
from app.modules.roles.service import RoleService

admin_router = APIRouter(prefix="/admin/roles", tags=["Admin: Roles"])


def get_role_service(db: DbSession) -> RoleService:
    return RoleService(db)


Roles = Annotated[RoleService, Depends(get_role_service)]


@admin_router.get("", response_model=list[RoleAdmin])
def list_roles(roles: Roles) -> Sequence[Role]:
    return roles.list_roles()


@admin_router.post(
    "", response_model=RoleAdmin, status_code=status.HTTP_201_CREATED, responses=CONFLICT
)
def create_role(data: RoleCreate, roles: Roles) -> Role:
    return roles.create_role(data)


@admin_router.patch("/{role_id}", response_model=RoleAdmin, responses={**NOT_FOUND, **CONFLICT})
def update_role(role_id: PathId, data: RoleUpdate, roles: Roles) -> Role:
    """Rename a role, or replace all of its permissions. It counts at once for everybody."""
    return roles.update_role(role_id, data)


@admin_router.delete(
    "/{role_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={**NOT_FOUND, **CONFLICT},
)
def delete_role(role_id: PathId, roles: Roles) -> None:
    """Only possible when nobody has this role any more."""
    roles.delete_role(role_id)
