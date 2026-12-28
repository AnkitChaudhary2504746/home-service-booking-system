"""HTTP endpoints for login and admin accounts."""

from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.security import OAuth2PasswordRequestForm

from app.core.database import DbSession
from app.core.rate_limits import ADMIN_LOGIN, TOO_MANY_REQUESTS, Limits
from app.core.schemas import CONFLICT, NOT_FOUND, ErrorResponse, Page, Pagination, PathId
from app.modules.admins.dependencies import AdminLoginToken, CurrentAdmin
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
# For everybody who is logged in: their own account.
own_router = APIRouter(prefix="/admin/me", tags=["Admin: My account"])
admin_router = APIRouter(prefix="/admin/admins", tags=["Admin: Accounts"])


def get_admin_service(db: DbSession) -> AdminService:
    return AdminService(db)


Admins = Annotated[AdminService, Depends(get_admin_service)]


@public_router.post(
    "/login", response_model=AdminToken, responses={**LOGIN_FAILED, **TOO_MANY_REQUESTS}
)
def log_in(
    form: Annotated[OAuth2PasswordRequestForm, Depends()], admins: Admins, limits: Limits
) -> AdminToken:
    """Log in with your email as `username`. In these docs, use the Authorize button instead."""
    limits.count(ADMIN_LOGIN)
    return admins.log_in(form.username, form.password, limits)


@own_router.get("", response_model=AdminAccount)
def get_me(admin: CurrentAdmin) -> Admin:
    """Who am I, and what does my role allow?"""
    return admin


@own_router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def log_out(token: AdminLoginToken, admins: Admins) -> None:
    """The token stops working at once. Logins on other devices stay."""
    admins.log_out(token)


@own_router.post("/password", response_model=AdminToken, responses=WRONG_PASSWORD)
def change_my_password(data: PasswordChange, admin: CurrentAdmin, admins: Admins) -> AdminToken:
    """Logs you out everywhere else. Use the returned token from now on."""
    return admins.change_own_password(admin.id, data)


@admin_router.post(
    "",
    response_model=AdminAccount,
    status_code=status.HTTP_201_CREATED,
    responses={**NOT_FOUND, **CONFLICT},
)
def create_admin(data: AdminCreate, admins: Admins) -> Admin:
    return admins.create_admin(data)


@admin_router.get("", response_model=Page[AdminAccount])
def list_admins(admins: Admins, page: Pagination) -> dict:
    items, total = admins.list_admins(limit=page.limit, offset=page.offset)
    return {"items": items, "total": total, "limit": page.limit, "offset": page.offset}


@admin_router.patch("/{admin_id}", response_model=AdminAccount, responses={**NOT_FOUND, **CONFLICT})
def update_admin(admin_id: PathId, data: AdminUpdate, admin: CurrentAdmin, admins: Admins) -> Admin:
    """Rename, change the role, activate, deactivate, or set a new password.

    A new role counts at once. The last two end their sessions.
    """
    return admins.update_admin(admin_id, data, changed_by=admin.id)
