import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from pydantic import BaseModel, EmailStr

from app.core.exceptions import (
    AppError,
    FieldError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
    register_exception_handlers,
)

app = FastAPI()
register_exception_handlers(app)
ERRORS = {"app": AppError, "unauthorized": UnauthorizedError, "forbidden": ForbiddenError, "not_found": NotFoundError}


@app.get("/raise/{name}")
def raise_error(name: str, message: str | None = None):
    raise ERRORS[name](message)


client = TestClient(app)


@pytest.mark.parametrize(
    "name, status, detail",
    [
        ("app", 400, "Bad request"),
        ("unauthorized", 401, "Not authenticated"),
        ("forbidden", 403, "Permission denied"),
        ("not_found", 404, "Not found"),
    ],
)
def test_default_message(name, status, detail):
    r = client.get(f"/raise/{name}")
    assert r.status_code == status
    assert r.json() == {"detail": detail}


class Body(BaseModel):
    email: EmailStr


@app.post("/pydantic")
def pydantic_422(body: Body):
    pass


@app.post("/field")
def field_422():
    raise FieldError("email", "Email already registered", type="unique", input="an@x.com")


def test_field_error_has_pydantic_422_shape():
    ours = client.post("/field")
    theirs = client.post("/pydantic", json={"email": "not-an-email"})
    assert ours.status_code == theirs.status_code == 422
    assert ours.json() == {
        "detail": [{"type": "unique", "loc": ["body", "email"], "msg": "Email already registered", "input": "an@x.com"}]
    }
    # Same keys and same loc as Pydantic's own error, so one client handler covers both.
    theirs_error = theirs.json()["detail"][0]
    assert theirs_error["loc"] == ["body", "email"]
    assert {"type", "loc", "msg", "input"} <= theirs_error.keys()


def test_custom_message_and_401_header():
    r = client.get("/raise/app", params={"message": "Order already delivered"})
    assert r.json() == {"detail": "Order already delivered"}
    assert client.get("/raise/unauthorized").headers["WWW-Authenticate"] == "Bearer"
