"""add the email that asks a customer for a new time

Revision ID: c4a90d6b81f3
Revises: b17e3d94c2f6
Create Date: 2026-12-25 18:30:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "c4a90d6b81f3"
down_revision = "b17e3d94c2f6"
branch_labels = None
depends_on = None

# Starting wording. Admins change it on the admin page.
SUBJECT = "Please choose a new time for your booking {booking_id}"
BODY = """Hello {customer_name},

We are sorry: we cannot come on {date} at {time} for your {service}.

Please choose a new time that suits you: open our booking page, log in with this email address, \
and open booking {booking_id}. You can also cancel the visit there.

Booking ID: {booking_id}
Address: {address}

{company}"""


def upgrade() -> None:
    op.execute(
        sa.text(
            "INSERT INTO email_templates (kind, subject, body) "
            "VALUES ('booking_new_time_needed', :s, :b)"
        ).bindparams(s=SUBJECT, b=BODY)
    )


def downgrade() -> None:
    # The older version does not know this kind of email, nor this line of the history.
    op.execute("DELETE FROM emails WHERE kind = 'booking_new_time_needed'")
    op.execute("DELETE FROM email_templates WHERE kind = 'booking_new_time_needed'")
    op.execute("DELETE FROM booking_events WHERE action = 'new_time_requested'")
