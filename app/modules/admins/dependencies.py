"""The check that protects every admin endpoint."""

from typing import Annotated

from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer

from app.core.database import DbSession
from app.modules.admins.models import Admin
from app.modules.admins.service import AdminService

# Adds the email and password form to the "Authorize" button in the API docs.
oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl="/api/v1/auth/login",
    auto_error=False,
    scheme_name="Admin login",
    description="Enter your email as the username. Leave client_id and client_secret empty.",
)


def require_admin(db: DbSession, token: Annotated[str | None, Depends(oauth2_scheme)]) -> Admin:
    return AdminService(db).authenticate(token)


CurrentAdmin = Annotated[Admin, Depends(require_admin)]
