"""count wrong passwords per visitor, and no longer on the account

Revision ID: c93e5f17a8d2
Revises: a4c7d2e9f015
Create Date: 2026-12-28 13:00:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "c93e5f17a8d2"
down_revision = "a4c7d2e9f015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # The counts are now in visitor_requests. Nothing is lost: a pause lasted only 5 minutes.
    op.drop_column("admins", "login_paused_until")
    op.drop_column("admins", "failed_logins")


def downgrade() -> None:
    op.add_column(
        "admins", sa.Column("failed_logins", sa.Integer(), server_default="0", nullable=False)
    )
    op.add_column("admins", sa.Column("login_paused_until", sa.DateTime(timezone=True)))
