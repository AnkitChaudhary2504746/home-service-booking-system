"""The checks that protect every admin endpoint."""

from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import OAuth2PasswordBearer

from app.core.database import DbSession
from app.core.exceptions import ForbiddenError
from app.modules.admins.models import Admin
from app.modules.admins.service import AdminService
from app.modules.roles.models import Access, Area

# Adds the email and password form to the "Authorize" button in the API docs.
oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl="/api/v1/auth/login",
    auto_error=False,
    scheme_name="Admin login",
    description="Enter your email as the username. Leave client_id and client_secret empty.",
)


AdminLoginToken = Annotated[str | None, Depends(oauth2_scheme)]


def require_admin(db: DbSession, token: AdminLoginToken) -> Admin:
    return AdminService(db).authenticate(token)


CurrentAdmin = Annotated[Admin, Depends(require_admin)]

NOT_ALLOWED = "Your role does not allow this"


def requires(area: Area) -> Callable[..., None]:
    """Reading needs "view" in this area, and every change needs "manage"."""

    def check(request: Request, admin: CurrentAdmin) -> None:
        needed = Access.VIEW if request.method in {"GET", "HEAD"} else Access.MANAGE
        if not admin.role.allows(area, needed):
            raise ForbiddenError(NOT_ALLOWED)

    return check


def require_full_access(admin: CurrentAdmin) -> None:
    if not admin.role.full_access:
        raise ForbiddenError(NOT_ALLOWED)
