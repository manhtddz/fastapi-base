from fastapi import APIRouter, Depends, Request

from app.api.deps import CurrentUser, get_auth_user
from app.api.routes.users import Service
from app.schemas.auth import LoginIn, TokenOut
from app.schemas.user import UserCreate, UserOut
from app.services.auth import TokenService

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", status_code=201)
def register(data: UserCreate, service: Service) -> UserOut:
    return service.create(data)


@router.post("/login")
def login(data: LoginIn, service: Service) -> TokenOut:
    user = service.login(data.email, data.password)
    return TokenOut(access_token=TokenService(service.db).create(user, data.device_name))


@router.post("/logout", status_code=204, dependencies=[Depends(get_auth_user)])
def logout(request: Request, service: Service) -> None:
    # Only this device's token: the user's other logins stay valid.
    TokenService(service.db).revoke(request.state.token_id)


@router.get("/me")
def me(user: CurrentUser) -> UserOut:
    return user
