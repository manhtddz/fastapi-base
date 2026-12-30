from typing import Annotated, Any, Callable, TypeVar

from fastapi import Depends, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.exceptions import UnauthorizedError
from app.core.security import current_user_id
from app.database import get_db
from app.models.user import User
from app.services.auth import TokenService

# auto_error=False: a missing header comes back as None, so the 401 keeps our own error shape.
bearer = HTTPBearer(auto_error=False)

# One session per request: every dependency asking for DbSession in a request gets the same one.
DbSession = Annotated[Session, Depends(get_db)]

S = TypeVar("S")


def provide(service_cls: Callable[[Session], S]) -> Any:
    """Depends() that builds service_cls with the request's session: Annotated[XService, provide(XService)].

    Services stay plain classes taking a Session, so seeders and tests build them without FastAPI.
    """

    def dependency(db: DbSession) -> S:
        return service_cls(db)

    return Depends(dependency)


async def get_auth_user(
    request: Request,
    cred: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    db: DbSession,
) -> User:
    # async on purpose: it sets current_user_id in the request's own context.
    # A sync dependency runs in a worker thread on a copy of the context, and the value would be lost.
    # The DB lookup is blocking, so it goes to the threadpool instead of stalling the event loop.
    if cred is None:
        raise UnauthorizedError()
    found = await run_in_threadpool(TokenService(db).authenticate, cred.credentials)
    if found is None:
        raise UnauthorizedError("Invalid or expired token")
    request.state.token_id, user = found  # for logout, as Sanctum's currentAccessToken()
    current_user_id.set(user.id)
    return user


CurrentUser = Annotated[User, Depends(get_auth_user)]
