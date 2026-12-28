"""add limits per visitor

Revision ID: a4c7d2e9f015
Revises: f2d81b6c49ae
Create Date: 2026-12-28 12:00:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "a4c7d2e9f015"
down_revision = "f2d81b6c49ae"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "visitor_requests",
        sa.Column("action", sa.String(length=30), nullable=False),
        sa.Column("visitor", sa.String(length=64), nullable=False),
        sa.Column("count", sa.Integer(), nullable=False),
        sa.Column("resets_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("action", "visitor", name=op.f("pk_visitor_requests")),
    )
    op.create_index(op.f("ix_visitor_requests_resets_at"), "visitor_requests", ["resets_at"])


def downgrade() -> None:
    op.drop_table("visitor_requests")
