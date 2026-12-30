from dataclasses import dataclass
from typing import Any, ClassVar, Generic, Literal, Sequence, TypeVar

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.core.security import get_current_user_id
from app.models.base import BaseModel, DelFlag, SoftDeleteMixin

ModelT = TypeVar("ModelT", bound=BaseModel)

# Written by BaseModel defaults and by delete()/restore(), never taken from callers.
PROTECTED_COLUMNS = frozenset(
    {"id", "created_at", "created_by", "updated_at", "updated_by", "del_flag", "deleted_at", "deleted_by"}
)


@dataclass
class Page(Generic[ModelT]):
    items: Sequence[ModelT]
    total: int
    page: int
    size: int


class BaseRepository(Generic[ModelT]):
    """Shared queries for one model.

    Writes only flush: the caller (service or request) commits once, so several repositories share one transaction.
    """

    model: type[ModelT]
    # Columns a client may sort by; anything else falls back to id.
    sortable: ClassVar[tuple[str, ...]] = ("id",)

    def __init__(self, db: Session):
        self.db = db

    @property
    def soft_deletes(self) -> bool:
        return issubclass(self.model, SoftDeleteMixin)

    def get(self, id: int, include_deleted: bool = False) -> ModelT | None:
        obj = self.db.get(self.model, id, execution_options={"include_deleted": include_deleted})
        # db.get() answers from the identity map without a SELECT, so the soft-delete filter never ran.
        if obj is not None and not include_deleted and getattr(obj, "is_deleted", False):
            return None
        return obj

    def get_or_404(self, id: int) -> ModelT:
        obj = self.get(id)
        if obj is None:
            raise NotFoundError(f"{self.model.__name__} {id} not found")
        return obj

    def get_many(self, ids: Sequence[int]) -> Sequence[ModelT]:
        return self.db.scalars(select(self.model).where(self.model.id.in_(ids))).all()

    def find_by(self, **filters: Any) -> Sequence[ModelT]:
        return self.db.scalars(select(self.model).filter_by(**filters)).all()

    def first_by(self, **filters: Any) -> ModelT | None:
        return self.db.scalars(select(self.model).filter_by(**filters).limit(1)).first()

    def count(self, **filters: Any) -> int:
        return self.db.scalar(select(func.count()).select_from(self.model).filter_by(**filters))

    def _check_keys(self, data: dict[str, Any]) -> None:
        """Refuse the columns only the base classes write: a client sending del_flag deleted the row.

        Still pass data through a Pydantic schema first; this is the last guard, not the whitelist.
        """
        protected = data.keys() & PROTECTED_COLUMNS
        if protected:
            raise ValueError(f"{sorted(protected)} are set by the repository, not by callers")

    def create(self, data: dict[str, Any]) -> ModelT:
        self._check_keys(data)
        obj = self.model(**data)
        self.db.add(obj)
        self.db.flush()
        return obj

    def update(self, obj: ModelT, data: dict[str, Any]) -> ModelT:
        self._check_keys(data)
        for key, value in data.items():
            setattr(obj, key, value)
        self.db.flush()
        return obj

    def delete(self, obj: ModelT) -> None:
        """Soft delete when the model has SoftDeleteMixin, else a real DELETE."""
        if not self.soft_deletes:
            return self.force_delete(obj)
        obj.del_flag = DelFlag.ON
        # Database clock, as created_at/updated_at use: the app server's clock may differ.
        obj.deleted_at = func.now()
        obj.deleted_by = get_current_user_id()
        self.db.flush()

    def force_delete(self, obj: ModelT) -> None:
        self.db.delete(obj)
        self.db.flush()

    def restore(self, id: int) -> ModelT:
        if not self.soft_deletes:
            raise TypeError(f"{self.model.__name__} has no SoftDeleteMixin: nothing to restore")
        obj = self.get(id, include_deleted=True)
        if obj is None:
            raise NotFoundError(f"{self.model.__name__} {id} not found")
        obj.del_flag = DelFlag.OFF
        obj.deleted_at = None
        obj.deleted_by = None
        self.db.flush()
        return obj

    def paginate(
        self,
        page: int = 1,
        size: int = 20,
        sort: str = "id",
        direction: Literal["asc", "desc"] = "desc",
        params: dict[str, Any] | None = None,
    ) -> Page[ModelT]:
        stmt = self._filter(select(self.model), params or {})
        total = self.db.scalar(select(func.count()).select_from(stmt.subquery()))

        column = getattr(self.model, sort if sort in self.sortable else "id")
        order = [column.asc() if direction == "asc" else column.desc()]
        # Tie-break on id: rows equal in the sort column have no fixed order, and paging repeated or lost them.
        if column is not self.model.id:
            order.append(self.model.id.asc() if direction == "asc" else self.model.id.desc())

        items = self.db.scalars(stmt.order_by(*order).offset((page - 1) * size).limit(size)).all()
        return Page(items=items, total=total, page=page, size=size)

    def _filter(self, stmt: Select, params: dict[str, Any]) -> Select:
        """Override to turn list params into WHERE clauses."""
        return stmt
