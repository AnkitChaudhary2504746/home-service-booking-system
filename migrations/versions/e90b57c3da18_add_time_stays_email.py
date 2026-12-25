"""add the email that tells a customer that their time stays

Revision ID: e90b57c3da18
Revises: c4a90d6b81f3
Create Date: 2026-12-25 20:00:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "e90b57c3da18"
down_revision = "c4a90d6b81f3"
branch_labels = None
depends_on = None

# Starting wording. Admins change it on the admin page.
SUBJECT = "Your visit {booking_id} takes place as planned"
BODY = """Hello {customer_name},

Good news: we asked you to choose a new time, but we can come as planned after all.

Service: {service}
Date: {date}
Time: {time}
Address: {address}

You do not need to do anything.

{company}"""


def upgrade() -> None:
    op.execute(
        sa.text(
            "INSERT INTO email_templates (kind, subject, body) "
            "VALUES ('booking_time_stays', :s, :b)"
        ).bindparams(s=SUBJECT, b=BODY)
    )


def downgrade() -> None:
    # The older version does not know this kind of email, nor this line of the history.
    op.execute("DELETE FROM emails WHERE kind = 'booking_time_stays'")
    op.execute("DELETE FROM email_templates WHERE kind = 'booking_time_stays'")
    op.execute("DELETE FROM booking_events WHERE action = 'new_time_not_needed'")
