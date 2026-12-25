"""confirm bookings at once and tell customers who comes

Revision ID: 7a3e5c81d9f4
Revises: e90b57c3da18
Create Date: 2026-12-25 22:00:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "7a3e5c81d9f4"
down_revision = "e90b57c3da18"
branch_labels = None
depends_on = None

# Starting wording. Admins change it on the admin page.
SUBJECT = "{provider} comes to your visit {booking_id}"
BODY = """Hello {customer_name},

Somebody else does your job, but the time stays the same.

Provider: {provider}
Service: {service}
Date: {date}
Time: {time}
Address: {address}

You do not need to do anything.

{company}"""

WITH_DETAILS = "('booking_created', 'booking_rescheduled', 'booking_time_stays')"


def upgrade() -> None:
    op.execute(
        sa.text(
            "INSERT INTO email_templates (kind, subject, body) "
            "VALUES ('booking_provider_changed', :s, :b)"
        ).bindparams(s=SUBJECT, b=BODY)
    )
    # Also works for wording that an admin has changed, as long as it still has the line.
    op.execute(
        sa.text(
            "UPDATE email_templates SET body = replace(body, :time, :time_and_provider) "
            f"WHERE kind IN {WITH_DETAILS} AND position('{{provider}}' in body) = 0"
        ).bindparams(time="Time: {time}", time_and_provider="Time: {time}\nProvider: {provider}")
    )
    # "Assigned" only said that the system had chosen a provider. Now every booking has the status
    # that its customer was told from the beginning. This sends no emails.
    op.execute("UPDATE bookings SET status = 'confirmed' WHERE status = 'assigned'")


def downgrade() -> None:
    # The older version does not know this kind of email, nor this placeholder.
    op.execute("DELETE FROM emails WHERE kind = 'booking_provider_changed'")
    op.execute("DELETE FROM email_templates WHERE kind = 'booking_provider_changed'")
    op.execute(
        sa.text(
            "UPDATE email_templates SET "
            "body = replace(replace(body, :line, ''), '{provider}', ''), "
            "subject = replace(subject, '{provider}', '')"
        ).bindparams(line="\nProvider: {provider}")
    )
