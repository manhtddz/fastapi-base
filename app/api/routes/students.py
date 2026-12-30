from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.base import PageOut, PageParams
from app.schemas.student import StudentCreate, StudentOut, StudentUpdate
from app.services.student import StudentService

router = APIRouter(prefix="/students", tags=["students"])


def get_service(db: Session = Depends(get_db)) -> StudentService:
    return StudentService(db)


Service = Annotated[StudentService, Depends(get_service)]


@router.get("")
def list_students(
    service: Service,
    paging: Annotated[PageParams, Query()],
    name: str | None = None,
    min_age: int | None = None,
    max_age: int | None = None,
) -> PageOut[StudentOut]:
    return service.paginate(**paging.model_dump(), params={"name": name, "min_age": min_age, "max_age": max_age})


@router.post("", status_code=201)
def create_student(data: StudentCreate, service: Service) -> StudentOut:
    return service.create(data)


@router.get("/{student_id}")
def get_student(student_id: int, service: Service) -> StudentOut:
    return service.get(student_id)


@router.patch("/{student_id}")
def update_student(student_id: int, data: StudentUpdate, service: Service) -> StudentOut:
    return service.update(student_id, data)


@router.delete("/{student_id}", status_code=204)
def delete_student(student_id: int, service: Service) -> None:
    service.delete(student_id)
