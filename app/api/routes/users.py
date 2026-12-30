from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.base import PageOut, PageParams
from app.schemas.user import UserCreate, UserOut, UserUpdate
from app.services.user import UserService

router = APIRouter(prefix="/users", tags=["users"])


def get_service(db: Session = Depends(get_db)) -> UserService:
    return UserService(db)


Service = Annotated[UserService, Depends(get_service)]


@router.get("")
def list_users(
    service: Service,
    paging: Annotated[PageParams, Query()],
    name: str | None = None,
) -> PageOut[UserOut]:
    return service.paginate(**paging.model_dump(), params={"name": name})


@router.post("", status_code=201)
def create_user(data: UserCreate, service: Service) -> UserOut:
    return service.create(data)


@router.get("/{user_id}")
def get_user(user_id: int, service: Service) -> UserOut:
    return service.get(user_id)


@router.patch("/{user_id}")
def update_user(user_id: int, data: UserUpdate, service: Service) -> UserOut:
    return service.update(user_id, data)


@router.delete("/{user_id}", status_code=204)
def delete_user(user_id: int, service: Service) -> None:
    service.delete(user_id)
