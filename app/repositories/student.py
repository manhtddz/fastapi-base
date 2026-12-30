from typing import Any

from sqlalchemy import Select

from app.models.student import Student
from app.repositories.base import BaseRepository


class StudentRepository(BaseRepository[Student]):
    model = Student
    sortable = ("id", "name", "age", "created_at")

    def _filter(self, stmt: Select, params: dict[str, Any]) -> Select:
        if params.get("name"):
            stmt = stmt.where(Student.name.contains(params["name"]))
        if params.get("min_age") is not None:
            stmt = stmt.where(Student.age >= params["min_age"])
        if params.get("max_age") is not None:
            stmt = stmt.where(Student.age <= params["max_age"])
        return stmt
