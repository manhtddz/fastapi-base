import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401  (registers every table on Base.metadata)
from app.core.config import settings
from app.database import Base, get_db
from app.main import app
from app.models.access_token import AccessToken
from app.models.student import Student


@pytest.fixture
def client():
    # One shared in-memory connection: sync routes run in worker threads, and each new connection
    # to "sqlite://" would be a new, empty database.
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False, "autocommit": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    make_session = sessionmaker(bind=engine)

    def override_get_db():
        with make_session() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    c = TestClient(app)
    c.make_session = make_session
    # Log in as a real user, so every test also runs through the auth dependency.
    c.post("/api/v1/auth/register", json=ADMIN)
    token = c.post("/api/v1/auth/login", json={"email": ADMIN["email"], "password": ADMIN["password"]}).json()
    c.headers["Authorization"] = f"Bearer {token['access_token']}"
    yield c
    app.dependency_overrides.clear()


ADMIN = {"name": "Root", "email": "root@x.com", "password": "rootroot"}


USER = {"name": "An", "email": "an@x.com", "password": "12345678"}
STUDENT = {"name": "Binh", "age": 20, "email": "binh@x.com", "phone": "0900000000", "address": "Ha Noi"}


def test_user_crud(client):
    r = client.post("/api/v1/users", json=USER)
    assert r.status_code == 201
    user = r.json()
    assert "password" not in user and "password_hash" not in user
    url = f"/api/v1/users/{user['id']}"

    assert client.get(url).json()["email"] == "an@x.com"

    r = client.patch(url, json={"name": "An 2"})
    assert r.status_code == 200 and r.json()["name"] == "An 2" and r.json()["email"] == "an@x.com"

    assert client.delete(url).status_code == 204
    assert client.get(url).status_code == 404
    assert client.patch(url, json={"name": "x"}).status_code == 404


def test_user_errors(client):
    client.post("/api/v1/users", json=USER)

    dup = client.post("/api/v1/users", json={**USER, "name": "Other"})
    assert dup.status_code == 422
    assert dup.json()["detail"][0]["loc"] == ["body", "email"]

    bad = client.post("/api/v1/users", json={"name": "x", "email": "not-email", "password": "1"})
    assert bad.status_code == 422
    assert {e["loc"][1] for e in bad.json()["detail"]} == {"email", "password"}

    user_id = client.get("/api/v1/users").json()["items"][0]["id"]
    null = client.patch(f"/api/v1/users/{user_id}", json={"name": None})
    assert null.status_code == 422  # explicit null on a NOT NULL column: refused, not a 500


def test_user_list_paging_sort_filter(client):
    for i, name in enumerate(["Cuong", "An", "Binh"]):
        client.post("/api/v1/users", json={**USER, "name": name, "email": f"u{i}@x.com"})

    page = client.get("/api/v1/users", params={"size": 2, "sort": "name", "direction": "asc"}).json()
    assert page["total"] == 4 and page["page"] == 1 and page["size"] == 2
    assert [u["name"] for u in page["items"]] == ["An", "Binh"]

    assert client.get("/api/v1/users", params={"name": "uon"}).json()["total"] == 1
    assert client.get("/api/v1/users", params={"size": 101}).status_code == 422
    assert client.get("/api/v1/users", params={"direction": "up"}).status_code == 422


def test_student_crud(client):
    r = client.post("/api/v1/students", json=STUDENT)
    assert r.status_code == 201
    url = f"/api/v1/students/{r.json()['id']}"

    r = client.patch(url, json={"age": 21})
    assert r.json()["age"] == 21 and r.json()["name"] == "Binh"

    assert client.post("/api/v1/students", json={**STUDENT, "age": -1}).status_code == 422
    assert client.delete(url).status_code == 204
    assert client.get(url).status_code == 404


def test_student_list_age_filter(client):
    for age in (18, 20, 25):
        client.post("/api/v1/students", json={**STUDENT, "age": age})

    r = client.get("/api/v1/students", params={"min_age": 19, "max_age": 24}).json()
    assert r["total"] == 1 and r["items"][0]["age"] == 20


def test_health_and_openapi(client):
    assert client.get("/health").json() == {"status": "ok"}
    paths = client.get("/openapi.json").json()["paths"]
    assert set(paths) == {
        "/health",
        "/api/v1/auth/register",
        "/api/v1/auth/login",
        "/api/v1/auth/logout",
        "/api/v1/auth/me",
        "/api/v1/users",
        "/api/v1/users/{user_id}",
        "/api/v1/students",
        "/api/v1/students/{student_id}",
    }


def login(client, device="api", password=None):
    body = {"email": ADMIN["email"], "password": password or ADMIN["password"], "device_name": device}
    return {"Authorization": f"Bearer {client.post('/api/v1/auth/login', json=body).json()['access_token']}"}


def test_auth_required(client, monkeypatch):
    url = "/api/v1/students"
    anonymous = TestClient(app).get(url)
    assert anonymous.status_code == 401 and anonymous.json() == {"detail": "Not authenticated"}

    token_id, _, plain = client.headers["Authorization"].removeprefix("Bearer ").partition("|")
    monkeypatch.setattr(settings, "token_expire_minutes", -1)
    expired = login(client)["Authorization"]
    for header in (
        "Bearer nope",
        f"Bearer {token_id}|{plain}x",  # right id, wrong secret
        f"Bearer {int(token_id) + 100}|{plain}",  # unknown id
        f"Bearer \u00b2|{plain}".encode("latin-1"),  # non-ASCII digit: isdigit() says yes, int() raises
        f"Bearer {'9' * 30}|{plain}",  # bigger than a BIGINT
        expired,
        f"Basic {plain}",
    ):
        r = client.get(url, headers={"Authorization": header})
        assert r.status_code == 401, header
        assert r.headers["WWW-Authenticate"] == "Bearer"


def test_token_is_hashed_and_touched(client):
    token_id, _, plain = client.headers["Authorization"].removeprefix("Bearer ").partition("|")
    client.get("/api/v1/auth/me")
    with client.make_session() as db:
        row = db.get(AccessToken, int(token_id))
        assert row.token != plain and len(row.token) == 64
        assert row.last_used_at is not None and row.name == "api"


def test_logout_only_this_device(client):
    laptop = login(client, "laptop")
    assert client.post("/api/v1/auth/logout").status_code == 204
    assert client.get("/api/v1/auth/me").status_code == 401  # this device: out at once
    assert client.get("/api/v1/auth/me", headers=laptop).status_code == 200  # the other one: untouched


def test_password_change_logs_out_everywhere(client):
    laptop = login(client, "laptop")
    me = client.get("/api/v1/auth/me").json()
    assert client.patch(f"/api/v1/users/{me['id']}", json={"password": "newpass123"}).status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/auth/me", headers=laptop).status_code == 401
    assert client.get("/api/v1/auth/me", headers=login(client, password="newpass123")).status_code == 200


def test_login(client):
    me = client.get("/api/v1/auth/me").json()
    assert me["email"] == ADMIN["email"]

    bad = [{"email": ADMIN["email"], "password": "wrongpass"}, {"email": "nobody@x.com", "password": "rootroot"}]
    for body in bad:
        r = client.post("/api/v1/auth/login", json=body)
        assert r.status_code == 401 and r.json()["detail"] == "Invalid email or password"


def test_created_by_is_logged_in_user(client):
    admin_id = client.get("/api/v1/auth/me").json()["id"]
    student_id = client.post("/api/v1/students", json=STUDENT).json()["id"]
    with client.make_session() as db:
        assert db.get(Student, student_id).created_by == admin_id


def test_token_dies_with_user(client):
    me = client.get("/api/v1/auth/me").json()
    assert client.delete(f"/api/v1/users/{me['id']}").status_code == 204
    assert client.get("/api/v1/auth/me").status_code == 401  # token not expired, but the user is gone
    login = client.post("/api/v1/auth/login", json={"email": ADMIN["email"], "password": ADMIN["password"]})
    assert login.status_code == 401
