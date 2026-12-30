import secrets
from typing import Any

from sqlalchemy import delete

from app.core.exceptions import FieldError, UnauthorizedError
from app.core.security import hash_password, verify_password
from app.models.access_token import AccessToken
from app.models.user import User
from app.repositories.user import UserRepository
from app.services.base import BaseService

# Checked against when the email is unknown, so a miss costs the same scrypt time as a wrong password
# and response time does not reveal which emails are registered.
_DUMMY_HASH = hash_password(secrets.token_hex())


class UserService(BaseService[User]):
    repository_class = UserRepository

    def login(self, email: str, password: str) -> User:
        user = self.repo.get_by_email(email)
        ok = verify_password(password, user.password_hash if user else _DUMMY_HASH)
        if user is None or not ok or not user.is_active:
            raise UnauthorizedError("Invalid email or password")  # one message: do not say which part was wrong
        return user

    def _before_create(self, values: dict[str, Any]) -> dict[str, Any]:
        self._check_email_free(values["email"])
        values["password_hash"] = hash_password(values.pop("password"))
        return values

    def _before_update(self, obj: User, values: dict[str, Any]) -> dict[str, Any]:
        if "email" in values and values["email"] != obj.email:
            self._check_email_free(values["email"])
        if "password" in values:
            values["password_hash"] = hash_password(values.pop("password"))
            # New password: every login, this one included, must sign in again. Committed with the update.
            self.db.execute(delete(AccessToken).where(AccessToken.user_id == obj.id))
        return values

    def _check_email_free(self, email: str) -> None:
        # Live users only (del_flag = 0): a deleted user's email can be taken again.
        # ponytail: no DB unique index, so two signups at the same instant can both pass. Add a
        # unique index on a generated column (email if del_flag = 0 else NULL) if that ever matters.
        if self.repo.get_by_email(email) is not None:
            raise FieldError("email", "Email already registered", type="unique", input=email)
