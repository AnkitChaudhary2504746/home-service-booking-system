"""Create an admin with full access, or reset a forgotten password. Run it on the server:

python -m app.modules.admins.cli
"""

from getpass import getpass

from pydantic import TypeAdapter, ValidationError

from app.core.database import SessionLocal
from app.core.exceptions import ConflictError
from app.core.schemas import EmailAddress, PersonName
from app.modules.admins.schemas import MIN_PASSWORD_LENGTH, AdminCreate, NewPassword
from app.modules.admins.service import AdminService
from app.modules.roles.service import RoleService


def _ask[ValueT](question: str, kind: type[ValueT], *, secret: bool = False) -> ValueT:
    """Repeat the question until the answer is valid."""
    while True:
        answer = getpass(question) if secret else input(question)
        try:
            return TypeAdapter(kind).validate_python(answer)
        except ValidationError as exc:
            print(f"  Not valid: {exc.errors()[0]['msg']}")


def _ask_new_password() -> str:
    while True:
        question = f"Password (at least {MIN_PASSWORD_LENGTH} characters, not shown): "
        password = _ask(question, NewPassword, secret=True).get_secret_value()
        if getpass("Same password again: ") == password:
            return password
        print("  The passwords are different. Please try again.")


def main() -> None:
    email = _ask("Admin email: ", EmailAddress)
    name = _ask("Name: ", PersonName)
    password = _ask_new_password()
    with SessionLocal() as db:
        admins = AdminService(db)
        try:
            role = RoleService(db).get_full_access_role()
            admins.create_admin(
                AdminCreate(name=name, email=email, role_id=role.id, password=password)
            )
            print(f"{role.name} {email} created. You can log in now.")
        except ConflictError:
            answer = input(f"{email} already exists. Set this new password? [y/N] ")
            if answer.strip().lower() == "y" and admins.reset_password(email, password):
                print("Password changed. Earlier sessions are logged out.")
            else:
                print("Nothing changed.")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nStopped. Nothing changed.")
