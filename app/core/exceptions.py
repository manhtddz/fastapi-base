import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.core.logging import one_line
from app.core.security import current_user_id

logger = logging.getLogger(__name__)


class AppError(Exception):
    """Base for errors the client should see. Raise it (or a subclass) anywhere; the handler turns it into JSON.

    AppError itself is a broken business rule (400), e.g. cancelling an order that was already delivered.
    """

    status_code = 400
    message = "Bad request"
    headers: dict[str, str] | None = None

    def __init__(self, message: str | None = None):
        super().__init__(message or self.message)

    def detail(self) -> Any:
        return str(self)


class UnauthorizedError(AppError):
    """Not logged in, or the token is wrong or expired."""

    status_code = 401
    message = "Not authenticated"
    headers = {"WWW-Authenticate": "Bearer"}  # required on a 401 by RFC 9110


class ForbiddenError(AppError):
    """Logged in, but not allowed to do this."""

    status_code = 403
    message = "Permission denied"


class NotFoundError(AppError):
    status_code = 404
    message = "Not found"


class FieldError(AppError):
    """A field rule that needs the database (unique, exists), checked in a service.

    Answered as a 422 in the shape Pydantic uses, so the client shows it under the field like any other 422.
    """

    status_code = 422

    def __init__(self, field: str, message: str, type: str = "value_error", input: Any = None):
        super().__init__(message)
        self.field, self.type, self.input = field, type, input

    def detail(self) -> Any:
        return [{"type": self.type, "loc": ["body", self.field], "msg": str(self), "input": self.input}]


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        # Same {"detail": ...} shape as FastAPI's own HTTPException and 422 responses.
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail()}, headers=exc.headers)

    @app.exception_handler(Exception)
    def handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
        # Path only, no query string: it may carry tokens. Header values are client input, kept to one line.
        logger.error(
            "%s %s | ip=%s | user=%s | ua=%s",
            request.method,
            one_line(request.url.path),
            request.client.host if request.client else "-",
            current_user_id.get(),
            one_line(request.headers.get("user-agent", "-")),
            exc_info=exc,
        )
        # The details stay in the log: a stack trace in the response would show the client our internals.
        return JSONResponse(status_code=500, content={"detail": "Internal server error"})
