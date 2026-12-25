"""add roles

Revision ID: 8d42c6e07b19
Revises: 5c1f7a90be34
Create Date: 2026-12-25 15:30:00.000000
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "8d42c6e07b19"
down_revision = "5c1f7a90be34"
branch_labels = None
depends_on = None

# The first two roles. Admins change the second one, and add others, on the admin page.
ADMIN = {"name": "Admin", "full_access": True, "permissions": {}}
HR = {
    "name": "HR",
    "full_access": False,
    "permissions": {
        "bookings": "manage",
        "customers": "manage",
        "providers": "manage",
        "services": "view",
        "emails": "view",
        "settings": "none",
    },
}


def upgrade() -> None:
    roles = op.create_table(
        "roles",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("full_access", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("permissions", JSONB(), server_default=sa.text("'{}'"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_roles")),
    )
    op.create_index("uq_roles_name_lower", "roles", [sa.literal_column("lower(name)")], unique=True)
    op.create_index(
        "uq_roles_one_full_access",
        "roles",
        ["full_access"],
        unique=True,
        postgresql_where=sa.text("full_access"),
    )
    op.bulk_insert(roles, [ADMIN, HR])

    # Everybody who has an account today keeps full access.
    op.add_column("admins", sa.Column("role_id", sa.Integer(), nullable=True))
    op.execute("UPDATE admins SET role_id = (SELECT id FROM roles WHERE full_access)")
    op.alter_column("admins", "role_id", nullable=False)
    op.create_foreign_key(op.f("fk_admins_role_id_roles"), "admins", "roles", ["role_id"], ["id"])
    op.create_index(op.f("ix_admins_role_id"), "admins", ["role_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_admins_role_id"), table_name="admins")
    op.drop_constraint(op.f("fk_admins_role_id_roles"), "admins", type_="foreignkey")
    op.drop_column("admins", "role_id")
    op.drop_table("roles")
