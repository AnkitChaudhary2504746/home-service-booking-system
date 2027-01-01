"""Alembic setup: connects migrations to the app's database and tables."""

from alembic import context

from app.core import rate_limits  # noqa: F401
from app.core.database import Base, engine

# Importing the models registers their tables with Base.metadata.
from app.modules.accounts import models as account_models  # noqa: F401
from app.modules.admins import models as admin_models  # noqa: F401
from app.modules.availability import models as availability_models  # noqa: F401
from app.modules.bookings import models as booking_models  # noqa: F401
from app.modules.business import models as business_models  # noqa: F401
from app.modules.catalog import models as catalog_models  # noqa: F401
from app.modules.customers import models as customer_models  # noqa: F401
from app.modules.notifications import models as notification_models  # noqa: F401
from app.modules.providers import models as provider_models  # noqa: F401
from app.modules.self_service import models as self_service_models  # noqa: F401
from assistant import logins  # noqa: F401

if context.is_offline_mode():
    raise SystemExit("Offline migrations are not supported; run against a database.")

with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
