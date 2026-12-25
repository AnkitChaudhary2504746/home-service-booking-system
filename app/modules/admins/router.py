"""HTTP endpoints for login and admin accounts."""

from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.security import OAuth2PasswordRequestForm

from app.core.database import DbSession
from app.core.schemas import CONFLICT, NOT_FOUND, ErrorResponse, Page, Pagination, PathId
from app.modules.admins.dependencies import CurrentAdmin
from app.modules.admins.models import Admin
from app.modules.admins.schemas import (
    AdminAccount,
    AdminCreate,
    AdminToken,
    AdminUpdate,
    PasswordChange,
)
from app.modules.admins.service import AdminService

LOGIN_FAILED = {status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse}}
WRONG_PASSWORD = {status.HTTP_403_FORBIDDEN: {"model": ErrorResponse}}

public_router = APIRouter(prefix="/auth", tags=["Admin: Login"])
admin_router = APIRouter(prefix="/admin", tags=["Admin: Accounts"])


def get_admin_service(db: DbSession) -> AdminService:
    return AdminService(db)


Admins = Annotated[AdminService, Depends(get_admin_service)]


@public_router.post("/login", response_model=AdminToken, responses=LOGIN_FAILED)
def log_in(form: Annotated[OAuth2PasswordRequestForm, Depends()], admins: Admins) -> AdminToken:
    """Log in with your email as `username`. In these docs, use the Authorize button instead."""
    return admins.log_in(form.username, form.password)


@admin_router.get("/me", response_model=AdminAccount)
def get_me(admin: CurrentAdmin) -> Admin:
    return admin


@admin_router.post("/me/password", response_model=AdminToken, responses=WRONG_PASSWORD)
def change_my_password(data: PasswordChange, admin: CurrentAdmin, admins: Admins) -> AdminToken:
    """Logs you out everywhere else. Use the returned token from now on."""
    return admins.change_own_password(admin.id, data)


@admin_router.post(
    "/admins", response_model=AdminAccount, status_code=status.HTTP_201_CREATED, responses=CONFLICT
)
def create_admin(data: AdminCreate, admins: Admins) -> Admin:
    return admins.create_admin(data)


@admin_router.get("/admins", response_model=Page[AdminAccount])
def list_admins(admins: Admins, page: Pagination) -> dict:
    items, total = admins.list_admins(limit=page.limit, offset=page.offset)
    return {"items": items, "total": total, "limit": page.limit, "offset": page.offset}


@admin_router.patch(
    "/admins/{admin_id}", response_model=AdminAccount, responses={**NOT_FOUND, **CONFLICT}
)
def update_admin(admin_id: PathId, data: AdminUpdate, admin: CurrentAdmin, admins: Admins) -> Admin:
    """Rename, activate, deactivate, or set a new password. The last two end their sessions."""
    return admins.update_admin(admin_id, data, changed_by=admin.id)
