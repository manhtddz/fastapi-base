from typing import Any, Generic, Literal

from sqlalchemy.orm import Session

from app.database import transaction
from app.repositories.base import BaseRepository, ModelT, Page
from app.schemas.base import BaseSchema


class BaseService(Generic[ModelT]):
    """Business rules for one model, on top of its repository.

    Each public write runs in transaction(): alone it commits, inside a caller's transaction() it is a
    savepoint and the caller commits. Repositories only flush.
    """

    repository_class: type[BaseRepository[ModelT]]

    def __init__(self, db: Session):
        self.db = db
        self.repo = self.repository_class(db)

    def paginate(
        self,
        page: int = 1,
        size: int = 20,
        sort: str = "id",
        direction: Literal["asc", "desc"] = "desc",
        params: dict[str, Any] | None = None,
    ) -> Page[ModelT]:
        return self.repo.paginate(page, size, sort, direction, params)

    def get(self, id: int) -> ModelT:
        return self.repo.get_or_404(id)

    def create(self, data: BaseSchema) -> ModelT:
        with transaction(self.db):
            values = self._before_create(data.model_dump())
            obj = self.repo.create(values)
        return self._fresh(obj)

    def update(self, id: int, data: BaseSchema) -> ModelT:
        with transaction(self.db):
            obj = self.get(id)
            # exclude_unset: a field the client left out keeps its value instead of becoming None.
            values = self._before_update(obj, data.model_dump(exclude_unset=True))
            self.repo.update(obj, values)
        return self._fresh(obj)

    def delete(self, id: int) -> None:
        with transaction(self.db):
            self.repo.delete(self.get(id))

    def _fresh(self, obj: ModelT) -> ModelT:
        # Load the values the database wrote (created_at, updated_at...) while the session is still open,
        # so the response can read them after get_db() has closed it.
        self.db.refresh(obj)
        return obj

    def _before_create(self, values: dict[str, Any]) -> dict[str, Any]:
        """Override to check business rules or reshape values before INSERT. Raise AppError to refuse."""
        return values

    def _before_update(self, obj: ModelT, values: dict[str, Any]) -> dict[str, Any]:
        """Override to check business rules or reshape values before UPDATE. Raise AppError to refuse."""
        return values
