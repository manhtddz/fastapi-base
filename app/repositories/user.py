from typing import Any

from sqlalchemy import Select

from app.models.user import User
from app.repositories.base import BaseRepository


class UserRepository(BaseRepository[User]):
    model = User
    sortable = ("id", "name", "email", "created_at")

    def get_by_email(self, email: str) -> User | None:
        return self.first_by(email=email)

    def _filter(self, stmt: Select, params: dict[str, Any]) -> Select:
        if params.get("name"):
            stmt = stmt.where(User.name.contains(params["name"]))
        return stmt
