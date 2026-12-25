"""add categories table

Replaces the fixed category text on each service with a link to a category row.
Categories already in use are carried over, so no service loses its category.

Revision ID: b7c2f5d81e04
Revises: de4268a9131a
Create Date: 2026-12-24
"""

import sqlalchemy as sa
from alembic import op

revision = "b7c2f5d81e04"
down_revision = "de4268a9131a"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "categories",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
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
        sa.PrimaryKeyConstraint("id", name="pk_categories"),
    )
    op.create_index("uq_categories_name_lower", "categories", [sa.text("lower(name)")], unique=True)

    # "ac_service" becomes "AC service", "plumbing" becomes "Plumbing".
    op.execute("""
        INSERT INTO categories (name)
        SELECT DISTINCT CASE category
            WHEN 'ac_service' THEN 'AC service'
            ELSE upper(left(category, 1)) || replace(substr(category, 2), '_', ' ')
        END
        FROM services
    """)

    op.add_column("services", sa.Column("category_id", sa.Integer(), nullable=True))
    op.execute("""
        UPDATE services SET category_id = categories.id
        FROM categories
        WHERE lower(categories.name) = replace(services.category, '_', ' ')
    """)
    op.alter_column("services", "category_id", nullable=False)
    op.create_foreign_key(
        "fk_services_category_id_categories", "services", "categories", ["category_id"], ["id"]
    )
    op.create_index("ix_services_category_id", "services", ["category_id"])
    op.drop_index("ix_services_category", table_name="services")
    op.drop_column("services", "category")


def downgrade() -> None:
    op.add_column("services", sa.Column("category", sa.String(length=50), nullable=True))
    op.execute("""
        UPDATE services SET category = replace(lower(categories.name), ' ', '_')
        FROM categories
        WHERE categories.id = services.category_id
    """)
    op.alter_column("services", "category", nullable=False)
    op.create_index("ix_services_category", "services", ["category"])
    op.drop_index("ix_services_category_id", table_name="services")
    op.drop_constraint("fk_services_category_id_categories", "services", type_="foreignkey")
    op.drop_column("services", "category_id")
    op.drop_index("uq_categories_name_lower", table_name="categories")
    op.drop_table("categories")
