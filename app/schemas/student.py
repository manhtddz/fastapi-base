from datetime import datetime

from pydantic import EmailStr, Field

from app.schemas.base import BaseSchema


class StudentCreate(BaseSchema):
    name: str = Field(max_length=255)
    age: int = Field(ge=0, le=150)
    email: EmailStr
    phone: str = Field(max_length=255)
    address: str = Field(max_length=255)


class StudentUpdate(BaseSchema):
    """Partial update; see UserUpdate for why the fields are not "| None"."""

    name: str = Field(default=None, max_length=255)  # type: ignore[assignment]
    age: int = Field(default=None, ge=0, le=150)  # type: ignore[assignment]
    email: EmailStr = None  # type: ignore[assignment]
    phone: str = Field(default=None, max_length=255)  # type: ignore[assignment]
    address: str = Field(default=None, max_length=255)  # type: ignore[assignment]


class StudentOut(BaseSchema):
    id: int
    name: str
    age: int
    email: str
    phone: str
    address: str
    created_at: datetime
    updated_at: datetime
