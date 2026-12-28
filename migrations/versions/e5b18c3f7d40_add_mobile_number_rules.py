"""add the country code and the length of mobile numbers

Revision ID: e5b18c3f7d40
Revises: c93e5f17a8d2
Create Date: 2026-12-28 16:00:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "e5b18c3f7d40"
down_revision = "c93e5f17a8d2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # The settings row already exists, so it needs values. After that, admins decide.
    op.add_column(
        "business_settings",
        sa.Column("country_code", sa.String(5), nullable=False, server_default="+91"),
    )
    op.add_column(
        "business_settings",
        sa.Column("mobile_digits", sa.Integer(), nullable=False, server_default="10"),
    )
    op.alter_column("business_settings", "country_code", server_default=None)
    op.alter_column("business_settings", "mobile_digits", server_default=None)
    op.create_check_constraint(
        op.f("ck_business_settings_mobile_digits_sensible"),
        "business_settings",
        "mobile_digits BETWEEN 4 AND 12",
    )
    # Only the code was missing here. Numbers of another length stay as they are: nobody but the
    # customer knows the right one. The page asks for it the next time somebody edits them.
    for table in ("customers", "providers"):
        op.execute(
            f"UPDATE {table} SET mobile_number = '+91' || mobile_number "
            "WHERE mobile_number ~ '^[0-9]{10}$'"
        )


def downgrade() -> None:
    op.drop_column("business_settings", "mobile_digits")
    op.drop_column("business_settings", "country_code")
