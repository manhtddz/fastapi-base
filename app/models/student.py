from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import BaseModel, SoftDeleteMixin


class Student(SoftDeleteMixin, BaseModel):
    __tablename__ = "students"

    name: Mapped[str] = mapped_column(String(255))
    age: Mapped[int]
    email: Mapped[str] = mapped_column(String(255))
    phone: Mapped[str] = mapped_column(String(255))
    address: Mapped[str] = mapped_column(String(255))
