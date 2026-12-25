"""add customer logins

Revision ID: e3b86f1d5a27
Revises: d9570a2c3ff0
Create Date: 2026-12-25 12:05:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "e3b86f1d5a27"
down_revision = "d9570a2c3ff0"
branch_labels = None
depends_on = None

# Starting wording. Admins change it on the admin page.
SUBJECT = "Your login code for {company}"
BODY = """Hello,

Your login code is {code}. It works once, for {valid_minutes} minutes.

If you did not ask for this code, you can ignore this email. Do not share the code with anyone.

{company}"""


def upgrade() -> None:
    op.create_table(
        "customer_logins",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("code_hash", sa.String(length=64), nullable=False),
        sa.Column("code_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("failed_attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=True),
        sa.Column("token_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_customer_logins")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_customer_logins_token_hash")),
    )
    op.create_index(op.f("ix_customer_logins_email"), "customer_logins", ["email"])
    op.execute(
        sa.text(
            "INSERT INTO email_templates (kind, subject, body) VALUES ('login_code', :s, :b)"
        ).bindparams(s=SUBJECT, b=BODY)
    )


def downgrade() -> None:
    # The older version does not know this kind of email.
    op.execute("DELETE FROM emails WHERE kind = 'login_code'")
    op.execute("DELETE FROM email_templates WHERE kind = 'login_code'")
    op.drop_index(op.f("ix_customer_logins_email"), table_name="customer_logins")
    op.drop_table("customer_logins")
