"""add currency

Revision ID: d9570a2c3ff0
Revises: 29b875f221b0
Create Date: 2026-12-24 17:41:57.767073
"""

import sqlalchemy as sa
from alembic import op

revision = "d9570a2c3ff0"
down_revision = "29b875f221b0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # The settings row already exists, so it needs a value. After that, admins decide.
    op.add_column(
        "business_settings",
        sa.Column("currency", sa.String(3), nullable=False, server_default="INR"),
    )
    op.alter_column("business_settings", "currency", server_default=None)


def downgrade() -> None:
    op.drop_column("business_settings", "currency")
