"""Application entry point: creates the app and connects each module to it."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI, status

from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.schemas import ErrorResponse
from app.modules.accounts.router import public_router as accounts_public_router
from app.modules.admins.dependencies import require_admin, require_full_access, requires
from app.modules.admins.router import admin_router as admins_admin_router
from app.modules.admins.router import own_router as admins_own_router
from app.modules.admins.router import public_router as admins_public_router
from app.modules.availability.router import admin_router as availability_admin_router
from app.modules.availability.router import assignment_router as availability_assignment_router
from app.modules.availability.router import public_router as availability_public_router
from app.modules.bookings.router import admin_router as bookings_admin_router
from app.modules.bookings.router import public_router as bookings_public_router
from app.modules.business.router import admin_router as business_admin_router
from app.modules.business.router import public_router as business_public_router
from app.modules.business.router import shared_router as business_shared_router
from app.modules.catalog.router import admin_router as catalog_admin_router
from app.modules.catalog.router import public_router as catalog_public_router
from app.modules.customers.router import admin_router as customers_admin_router
from app.modules.notifications.router import admin_router as notifications_admin_router
from app.modules.notifications.sender import get_sender
from app.modules.notifications.worker import EmailWorker
from app.modules.providers.router import admin_router as providers_admin_router
from app.modules.roles.models import Area
from app.modules.roles.router import admin_router as roles_admin_router
from app.modules.self_service.router import public_router as self_service_public_router
from app.web import add_web_pages

# Uvicorn's own logger, so the message looks like the rest of the startup output.
logger = logging.getLogger("uvicorn.error")

LOGIN_REQUIRED = {status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse}}
ROLE_REQUIRED = {status.HTTP_403_FORBIDDEN: {"model": ErrorResponse}}

# Which permission opens which endpoints. Reading needs "view", every change needs "manage".
ADMIN_AREAS = {
    Area.BOOKINGS: [bookings_admin_router, availability_assignment_router],
    Area.CUSTOMERS: [customers_admin_router],
    Area.PROVIDERS: [providers_admin_router, availability_admin_router],
    Area.SERVICES: [catalog_admin_router],
    Area.EMAILS: [notifications_admin_router],
    Area.SETTINGS: [business_admin_router],
}


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Code before `yield` runs when the server starts; code after it runs on shutdown."""
    settings = get_settings()
    logger.info("Admin page: %s/admin", settings.base_url)
    logger.info("API docs: %s%s", settings.base_url, app.docs_url)
    worker = EmailWorker(get_sender(settings)) if settings.email_worker_enabled else None
    if worker:
        worker.start()
    yield
    if worker:
        worker.stop()


def create_app() -> FastAPI:
    app = FastAPI(title=get_settings().app_name, version="0.1.0", lifespan=lifespan)
    register_exception_handlers(app)

    # Every admin router belongs in this one, which lets nobody in without a login.
    admin_api = APIRouter(dependencies=[Depends(require_admin)], responses=LOGIN_REQUIRED)
    # Everybody who is logged in.
    admin_api.include_router(admins_own_router)
    admin_api.include_router(business_shared_router)
    # Only roles with access to the area. A new router must be put into one of them.
    for area, routers in ADMIN_AREAS.items():
        for router in routers:
            admin_api.include_router(
                router, dependencies=[Depends(requires(area))], responses=ROLE_REQUIRED
            )
    # Only full access.
    for router in (admins_admin_router, roles_admin_router):
        admin_api.include_router(
            router, dependencies=[Depends(require_full_access)], responses=ROLE_REQUIRED
        )

    # Open to everyone.
    public_api = APIRouter()
    public_api.include_router(admins_public_router)
    public_api.include_router(business_public_router)
    public_api.include_router(catalog_public_router)
    public_api.include_router(availability_public_router)
    public_api.include_router(bookings_public_router)
    public_api.include_router(self_service_public_router)
    public_api.include_router(accounts_public_router)

    api = APIRouter(prefix="/api/v1")
    api.include_router(public_api)
    api.include_router(admin_api)
    app.include_router(api)

    add_web_pages(app)

    @app.get("/health", tags=["Health"])
    def health_check() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
