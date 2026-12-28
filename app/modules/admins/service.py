"""Business rules for admin accounts and login. Knows nothing about HTTP."""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from pydantic import TypeAdapter, ValidationError
from sqlalchemy.orm import Session

from app.core.database import commit_or_conflict
from app.core.exceptions import ConflictError, ForbiddenError, NotAuthenticatedError, NotFoundError
from app.core.rate_limits import Limit, RateLimiter, forget_for_everybody, keyed_hash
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
from app.modules.roles.service import RoleService

CONFLICT_MESSAGES = {UNIQUE_ADMIN_EMAIL_INDEX: "An admin with this email already exists"}

TOKEN_VALID_FOR = timedelta(hours=8)
PASSWORD_TRIES = 5
PASSWORD_TRIES_PER = timedelta(minutes=5)

# One message for every reason, so it does not reveal which emails belong to an admin.
LOGIN_FAILED = "Wrong email or password. After 5 wrong attempts, wait 5 minutes."

_email = TypeAdapter(EmailAddress)


def _password_tries(email: str) -> Limit:
    """Each account has a count of its own, for each visitor."""
    account = keyed_hash(email.lower())[:20]
    return Limit(f"password:{account}", PASSWORD_TRIES, PASSWORD_TRIES_PER)


class AdminService:
    def __init__(self, db: Session) -> None:
        self._db = db
        self._admins = AdminRepository(db)
        self._roles = RoleService(db)

    # Login

    def log_in(self, email: str, password: str, visitor: RateLimiter) -> AdminToken:
        """Wrong passwords count for this visitor only, so a stranger cannot lock an admin out.

        They count for every email address, also for one without an account. So being refused
        does not reveal which addresses belong to an admin.
        """
        valid_email = self._read_email(email)
        tries = _password_tries(valid_email or email)
        # Counted before the check, so that many attempts at the same moment do not slip through.
        visitor.count(tries)
        admin = self._admins.get_by_email(valid_email) if valid_email else None
        correct = check_password(
            password[: MAX_PASSWORD_LENGTH + 1], admin.password_hash if admin else None
        )
        if admin is None or not admin.is_active or not correct:
            raise NotAuthenticatedError(LOGIN_FAILED)

        visitor.forget(tries)
        token = self._create_token(admin)
        self._db.commit()
        return token

    def authenticate(self, token: str | None) -> Admin:
        """Who sent this request? Checked on every admin request."""
        data = read_token(token) if token else None
        admin = self._admins.get(data.admin_id) if data else None
        if (
            admin is None
            or not admin.is_active
            or admin.token_version != data.token_version
            or self._admins.has_ended(data.token_id)
        ):
            raise NotAuthenticatedError("Please log in")
        return admin

    def log_out(self, token: str) -> None:
        """End this one login at once, also if somebody copied its token."""
        if data := read_token(token):
            now = datetime.now(UTC)
            self._admins.end_login(data.token_id, forget_after=now + TOKEN_VALID_FOR, now=now)
            self._db.commit()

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
            role=self._roles.get_role(data.role_id),
            password_hash=hash_password(data.password.get_secret_value()),
        )
        self._admins.add(admin)
        commit_or_conflict(self._db, CONFLICT_MESSAGES)
        return admin

    def update_admin(self, admin_id: int, data: AdminUpdate, *, changed_by: int) -> Admin:
        if data.role_id is not None or data.is_active is False:
            self._require_full_access(changed_by)
        admin = self._lock_admin(admin_id)
        if admin.id == changed_by:
            if data.is_active is False:
                raise ConflictError("You cannot deactivate your own account")
            if data.role_id not in {None, admin.role_id}:
                raise ConflictError("You cannot change your own role")
            if data.password is not None:
                raise ConflictError("Use /admin/me/password to change your own password")

        if data.name is not None:
            admin.name = data.name
        if data.role_id is not None:
            admin.role = self._roles.get_role(data.role_id)
        if data.is_active is not None:
            admin.is_active = data.is_active
        if data.password is not None:
            self._set_password(admin, data.password.get_secret_value())
        self._db.commit()
        return admin

    def reset_password(self, email: str, password: str) -> bool:
        """For the command on the server. Also reactivates the account and ends any wait."""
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

    def _require_full_access(self, admin_id: int) -> None:
        """Make sure that somebody with full access always remains.

        Nobody can demote themselves. Two people could still demote each other in the same moment,
        so these changes wait for each other here, and the second one is refused.
        """
        role = self._roles.get_full_access_role(lock=True)
        admin = self._lock_admin(admin_id)
        self._db.refresh(admin)
        if admin.role_id != role.id or not admin.is_active:
            raise ForbiddenError("Your role does not allow this")

    @staticmethod
    def _read_email(email: str) -> str | None:
        """The address as it is saved, so that writing it differently gives no extra attempts."""
        try:
            return _email.validate_python(email)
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
        forget_for_everybody(self._db, _password_tries(admin.email))

    @staticmethod
    def _create_token(admin: Admin) -> AdminToken:
        expires_at = datetime.now(UTC) + TOKEN_VALID_FOR
        data = TokenData(admin_id=admin.id, token_version=admin.token_version)
        return AdminToken(access_token=create_token(data, expires_at), expires_at=expires_at)
