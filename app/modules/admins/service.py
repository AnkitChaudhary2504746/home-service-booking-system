"""Business rules for admin accounts and login. Knows nothing about HTTP."""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from pydantic import TypeAdapter, ValidationError
from sqlalchemy.orm import Session

from app.core.database import commit_or_conflict
from app.core.exceptions import ConflictError, ForbiddenError, NotAuthenticatedError, NotFoundError
from app.core.schemas import EmailAddress
from app.modules.admins.models import UNIQUE_ADMIN_EMAIL_INDEX, Admin
from app.modules.admins.repository import AdminRepository
from app.modules.admins.schemas import (
    MAX_PASSWORD_LENGTH,
    AdminCreate,
    AdminToken,
    AdminUpdate,
    PasswordChange,
)
from app.modules.admins.security import (
    TokenData,
    check_password,
    create_token,
    hash_password,
    read_token,
)

CONFLICT_MESSAGES = {UNIQUE_ADMIN_EMAIL_INDEX: "An admin with this email already exists"}

TOKEN_VALID_FOR = timedelta(hours=8)
MAX_FAILED_LOGINS = 5
LOGIN_PAUSE = timedelta(minutes=5)

# One message for every reason, so it does not reveal which emails belong to an admin.
LOGIN_FAILED = "Wrong email or password. After 5 wrong attempts, wait 5 minutes."

_email = TypeAdapter(EmailAddress)


class AdminService:
    def __init__(self, db: Session) -> None:
        self._db = db
        self._admins = AdminRepository(db)

    # Login

    def log_in(self, email: str, password: str) -> AdminToken:
        admin = self._find_for_login(email)
        now = datetime.now(UTC)
        paused = bool(admin and admin.login_paused_until and admin.login_paused_until > now)
        correct = check_password(
            password[: MAX_PASSWORD_LENGTH + 1], admin.password_hash if admin else None
        )
        if admin is None or not admin.is_active or paused:
            raise NotAuthenticatedError(LOGIN_FAILED)
        if not correct:
            admin.failed_logins += 1
            if admin.failed_logins >= MAX_FAILED_LOGINS:
                admin.failed_logins = 0
                admin.login_paused_until = now + LOGIN_PAUSE
            self._db.commit()
            raise NotAuthenticatedError(LOGIN_FAILED)

        self._forget_failed_logins(admin)
        token = self._create_token(admin)
        self._db.commit()
        return token

    def authenticate(self, token: str | None) -> Admin:
        """Who sent this request? Checked on every admin request."""
        data = read_token(token) if token else None
        admin = self._admins.get(data.admin_id) if data else None
        if admin is None or not admin.is_active or admin.token_version != data.token_version:
            raise NotAuthenticatedError("Please log in")
        return admin

    def change_own_password(self, admin_id: int, data: PasswordChange) -> AdminToken:
        """Ends every other session. The new token keeps the current one going."""
        admin = self._lock_admin(admin_id)
        if not check_password(data.current_password.get_secret_value(), admin.password_hash):
            raise ForbiddenError("The current password is wrong")
        self._set_password(admin, data.new_password.get_secret_value())
        token = self._create_token(admin)
        self._db.commit()
        return token

    # Accounts

    def create_admin(self, data: AdminCreate) -> Admin:
        admin = Admin(
            name=data.name,
            email=data.email,
            password_hash=hash_password(data.password.get_secret_value()),
        )
        self._admins.add(admin)
        commit_or_conflict(self._db, CONFLICT_MESSAGES)
        return admin

    def update_admin(self, admin_id: int, data: AdminUpdate, *, changed_by: int) -> Admin:
        admin = self._lock_admin(admin_id)
        if admin.id == changed_by:
            if data.is_active is False:
                raise ConflictError("You cannot deactivate your own account")
            if data.password is not None:
                raise ConflictError("Use /admin/me/password to change your own password")

        if data.name is not None:
            admin.name = data.name
        if data.is_active is not None:
            admin.is_active = data.is_active
        if data.password is not None:
            self._set_password(admin, data.password.get_secret_value())
        self._db.commit()
        return admin

    def reset_password(self, email: str, password: str) -> bool:
        """For the command on the server. Also reactivates the account and ends any pause."""
        admin = self._admins.get_by_email_for_update(email)
        if admin is None:
            return False
        self._set_password(admin, password)
        admin.is_active = True
        self._db.commit()
        return True

    def list_admins(self, *, limit: int, offset: int) -> tuple[Sequence[Admin], int]:
        return self._admins.list(limit=limit, offset=offset)

    # Helpers

    def _find_for_login(self, email: str) -> Admin | None:
        try:
            return self._admins.get_by_email_for_update(_email.validate_python(email))
        except ValidationError:
            return None

    def _lock_admin(self, admin_id: int) -> Admin:
        admin = self._admins.get_for_update(admin_id)
        if admin is None:
            raise NotFoundError("Admin not found")
        return admin

    def _set_password(self, admin: Admin, password: str) -> None:
        admin.password_hash = hash_password(password)
        admin.token_version += 1
        self._forget_failed_logins(admin)

    @staticmethod
    def _forget_failed_logins(admin: Admin) -> None:
        admin.failed_logins = 0
        admin.login_paused_until = None

    @staticmethod
    def _create_token(admin: Admin) -> AdminToken:
        expires_at = datetime.now(UTC) + TOKEN_VALID_FOR
        data = TokenData(admin_id=admin.id, token_version=admin.token_version)
        return AdminToken(access_token=create_token(data, expires_at), expires_at=expires_at)
