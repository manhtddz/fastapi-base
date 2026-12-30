from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")


class BaseSchema(BaseModel):
    """Base for every request/response schema.

    from_attributes: model_validate() can read an object's attributes (a SQLAlchemy row), not only a dict.
    """

    model_config = ConfigDict(from_attributes=True)


class PageParams(BaseSchema):
    """List query string shared by every list endpoint: ?page=1&size=20&sort=name&direction=asc"""

    page: int = Field(default=1, ge=1)
    size: int = Field(default=20, ge=1, le=100)
    sort: str = "id"
    direction: Literal["asc", "desc"] = "desc"


class PageOut(BaseSchema, Generic[T]):
    items: list[T]
    total: int
    page: int
    size: int
