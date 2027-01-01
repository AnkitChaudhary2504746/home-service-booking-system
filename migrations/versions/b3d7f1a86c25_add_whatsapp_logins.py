"""add logins of WhatsApp customers

Revision ID: b3d7f1a86c25
Revises: e5b18c3f7d40
Create Date: 2027-01-01 16:45:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "b3d7f1a86c25"
down_revision = "e5b18c3f7d40"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Encrypts the tokens. Comes with PostgreSQL.
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")
    op.create_table(
        "whatsapp_logins",
        sa.Column("customer", sa.String(length=64), nullable=False),
        sa.Column("token", sa.LargeBinary(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("customer", name=op.f("pk_whatsapp_logins")),
    )
    op.create_index(op.f("ix_whatsapp_logins_expires_at"), "whatsapp_logins", ["expires_at"])


def downgrade() -> None:
    # The extension stays: something else may use it.
    op.drop_table("whatsapp_logins")
