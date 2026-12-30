from app.models.student import Student
from app.repositories.student import StudentRepository
from app.services.base import BaseService


class StudentService(BaseService[Student]):
    """No rules beyond the base CRUD yet: override _before_create/_before_update when one appears."""

    repository_class = StudentRepository
