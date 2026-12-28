"""add how many days ahead a visit can be booked

Revision ID: f2d81b6c49ae
Revises: 7a3e5c81d9f4
Create Date: 2026-12-28 11:10:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "f2d81b6c49ae"
down_revision = "7a3e5c81d9f4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # The settings row already exists, so it needs a value. After that, admins decide.
    op.add_column(
        "business_settings",
        sa.Column("booking_days_ahead", sa.Integer(), nullable=False, server_default="90"),
    )
    op.alter_column("business_settings", "booking_days_ahead", server_default=None)
    op.create_check_constraint(
        op.f("ck_business_settings_booking_days_ahead_positive"),
        "business_settings",
        "booking_days_ahead > 0",
    )


def downgrade() -> None:
    op.drop_column("business_settings", "booking_days_ahead")
