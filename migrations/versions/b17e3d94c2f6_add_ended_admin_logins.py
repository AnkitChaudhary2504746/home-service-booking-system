"""add ended admin logins

Revision ID: b17e3d94c2f6
Revises: 8d42c6e07b19
Create Date: 2026-12-25 17:00:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "b17e3d94c2f6"
down_revision = "8d42c6e07b19"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ended_admin_logins",
        sa.Column("token_id", sa.String(length=32), nullable=False),
        sa.Column("forget_after", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("token_id", name=op.f("pk_ended_admin_logins")),
    )


def downgrade() -> None:
    op.drop_table("ended_admin_logins")
