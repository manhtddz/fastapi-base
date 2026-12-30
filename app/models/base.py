from datetime import datetime
from enum import IntEnum

from sqlalchemy import SmallInteger, event, func, text
from sqlalchemy.orm import Mapped, ORMExecuteState, Session, mapped_column, with_loader_criteria

from app.core.security import get_current_user_id
from app.database import Base


class BaseModel(Base):
    """Common columns for every table. Not mapped to a table itself.

    The defaults live on the columns, so they apply to ORM saves and to bulk update() statements alike.
    """

    __abstract__ = True

    id: Mapped[int] = mapped_column(primary_key=True, sort_order=-1)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    created_by: Mapped[int | None] = mapped_column(default=get_current_user_id)
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
    updated_by: Mapped[int | None] = mapped_column(default=get_current_user_id, onupdate=get_current_user_id)


class DelFlag(IntEnum):
    OFF = 0
    ON = 1


class SoftDeleteMixin:
    """Rows with del_flag = 1 are hidden from every ORM SELECT.

    Read them anyway with .execution_options(include_deleted=True).
    deleted_at / deleted_by only record who deleted the row and when; the filter reads del_flag.
    """

    del_flag: Mapped[int] = mapped_column(SmallInteger, default=DelFlag.OFF, server_default=text("0"))
    deleted_at: Mapped[datetime | None] = mapped_column(default=None)
    deleted_by: Mapped[int | None] = mapped_column(default=None)

    @property
    def is_deleted(self) -> bool:
        return self.del_flag == DelFlag.ON


@event.listens_for(Session, "do_orm_execute")
def _hide_soft_deleted(state: ORMExecuteState) -> None:
    if (
        state.is_select
        and not state.is_column_load
        and not state.is_relationship_load
        and not state.execution_options.get("include_deleted", False)
    ):
        state.statement = state.statement.options(
            with_loader_criteria(SoftDeleteMixin, lambda cls: cls.del_flag == DelFlag.OFF, include_aliases=True)
        )
