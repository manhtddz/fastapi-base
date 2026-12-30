from datetime import datetime

from pydantic import EmailStr, Field

from app.schemas.base import BaseSchema


class UserCreate(BaseSchema):
    name: str = Field(max_length=255)
    email: EmailStr
    password: str = Field(min_length=8)


class UserUpdate(BaseSchema):
    """Partial update: send only the fields to change.

    Typed without "| None" on purpose: a field left out keeps its value, an explicit null is a 422
    (the columns are NOT NULL, so null used to reach the database and answer 500).
    """

    name: str = Field(default=None, max_length=255)  # type: ignore[assignment]
    email: EmailStr = None  # type: ignore[assignment]
    password: str = Field(default=None, min_length=8)  # type: ignore[assignment]


class UserOut(BaseSchema):
    id: int
    name: str
    email: str
    is_active: bool
    created_at: datetime
    updated_at: datetime
