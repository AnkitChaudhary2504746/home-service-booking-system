"""add booking page texts and contact details

Revision ID: 5c1f7a90be34
Revises: e3b86f1d5a27
Create Date: 2026-12-25 12:20:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "5c1f7a90be34"
down_revision = "e3b86f1d5a27"
branch_labels = None
depends_on = None

# Starting values for the settings row that already exists. After that, admins decide.
COLUMNS = {
    "booking_headline": (100, "Something needs fixing? Pick a time."),
    "booking_intro": (300, "Choose a service, see the times that are really free, and book."),
    "contact_phone": (30, ""),
    "contact_email": (254, ""),
}


def upgrade() -> None:
    for name, (length, value) in COLUMNS.items():
        op.add_column(
            "business_settings",
            sa.Column(name, sa.String(length), nullable=False, server_default=value),
        )
        op.alter_column("business_settings", name, server_default=None)


def downgrade() -> None:
    for name in reversed(COLUMNS):
        op.drop_column("business_settings", name)
