"""HTTP endpoints for emails and their templates. Admin only."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.config import get_settings
from app.core.database import DbSession
from app.core.schemas import CONFLICT, NOT_FOUND, Page, Pagination, PathId
from app.modules.admins.dependencies import CurrentAdmin
from app.modules.notifications.models import EmailKind, EmailStatus
from app.modules.notifications.schemas import (
    EmailAdmin,
    EmailDelivery,
    EmailTemplateAdmin,
    EmailTemplateUpdate,
)
from app.modules.notifications.service import NotificationService

admin_router = APIRouter(prefix="/admin", tags=["Admin: Emails"])


def get_notification_service(db: DbSession) -> NotificationService:
    return NotificationService(db)


Notifications = Annotated[NotificationService, Depends(get_notification_service)]


@admin_router.get("/emails", response_model=Page[EmailAdmin])
def list_emails(
    notifications: Notifications,
    admin: CurrentAdmin,
    page: Pagination,
    status: EmailStatus | None = None,
    booking_reference: Annotated[str | None, Query(max_length=20)] = None,
    recipient: Annotated[
        str | None, Query(max_length=254, description="Part of the email address")
    ] = None,
) -> dict:
    """The outbox, newest first. With local delivery, this is your test inbox."""
    items, total = notifications.list_emails(
        status=status,
        booking_reference=booking_reference,
        recipient=recipient,
        show_codes=admin.role.full_access,
        limit=page.limit,
        offset=page.offset,
    )
    return {"items": items, "total": total, "limit": page.limit, "offset": page.offset}


@admin_router.get("/email-delivery", response_model=EmailDelivery)
def get_email_delivery() -> EmailDelivery:
    """Are emails really sent, or only kept in the local test inbox?"""
    return EmailDelivery(mode=get_settings().email_delivery)


@admin_router.post(
    "/emails/{email_id}/retry", response_model=EmailAdmin, responses={**NOT_FOUND, **CONFLICT}
)
def retry_email(email_id: PathId, notifications: Notifications, admin: CurrentAdmin) -> EmailAdmin:
    """Send a failed email again."""
    return notifications.retry_email(email_id, show_codes=admin.role.full_access)


@admin_router.get("/email-templates", response_model=list[EmailTemplateAdmin])
def list_templates(notifications: Notifications) -> list[EmailTemplateAdmin]:
    """The wording of every email, with the placeholders each one can use."""
    return notifications.list_templates()


@admin_router.patch("/email-templates/{kind}", response_model=EmailTemplateAdmin)
def update_template(
    kind: EmailKind, data: EmailTemplateUpdate, notifications: Notifications, admin: CurrentAdmin
) -> EmailTemplateAdmin:
    """Change the wording, or switch an email off with `is_active`.

    The emails that contain a code can only be changed with full access.
    """
    return notifications.update_template(kind, data, may_change_codes=admin.role.full_access)
