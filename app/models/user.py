from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.security import hash_password, verify_password
from app.models.base import BaseModel, SoftDeleteMixin


class User(SoftDeleteMixin, BaseModel):
    __tablename__ = "users"

    name: Mapped[str] = mapped_column(String(255))
    # Not unique in the DB: a soft-deleted user keeps the row, and the email must be free to register again.
    # UserService checks it among live users instead.
    email: Mapped[str] = mapped_column(String(255), index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(default=True)

    def set_password(self, password: str) -> None:
        self.password_hash = hash_password(password)

    def check_password(self, password: str) -> bool:
        return verify_password(password, self.password_hash)
