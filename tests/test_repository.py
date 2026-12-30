import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

import app.models  # noqa: F401  (registers every table on Base.metadata)
from app.core.security import current_user_id
from app.database import Base
from app.models import User
from app.models.base import BaseModel
from app.core.exceptions import NotFoundError
from app.repositories.base import BaseRepository
from app.repositories.user import UserRepository


@pytest.fixture
def repo():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        yield UserRepository(db)


def make(repo, name, email, password="secret"):
    user = User(name=name, email=email)
    user.set_password(password)
    repo.db.add(user)
    repo.db.flush()
    return user


def test_password_hash(repo):
    user = make(repo, "An", "an@x.com")
    assert user.password_hash != "secret"
    assert user.check_password("secret")
    assert not user.check_password("wrong")
    assert not User(password_hash="garbage").check_password("secret")


def test_audit_columns(repo):
    token = current_user_id.set(7)
    try:
        user = make(repo, "An", "an@x.com")
        assert user.created_by == 7 and user.updated_by == 7
        current_user_id.set(9)
        repo.update(user, {"name": "An 2"})
        assert user.created_by == 7 and user.updated_by == 9
    finally:
        current_user_id.reset(token)


def test_crud_and_lookup(repo):
    user = make(repo, "An", "an@x.com")
    assert repo.get_or_404(user.id) is user
    assert repo.get_by_email("an@x.com") is user
    assert repo.count(is_active=True) == 1
    repo.delete(user)
    with pytest.raises(NotFoundError):
        repo.get_or_404(user.id)


def test_soft_delete(repo):
    token = current_user_id.set(3)
    try:
        user = make(repo, "An", "an@x.com")
        make(repo, "Binh", "binh@x.com")
        repo.delete(user)
    finally:
        current_user_id.reset(token)

    assert user.del_flag == 1 and user.deleted_by == 3 and user.deleted_at is not None
    repo.db.expire_all()  # also check what the database returns, not the identity map
    assert repo.get(user.id) is None
    assert repo.get_by_email("an@x.com") is None
    assert repo.count() == 1
    assert repo.paginate().total == 1
    assert repo.get(user.id, include_deleted=True) is not None

    repo.restore(user.id)
    assert repo.count() == 2 and user.del_flag == 0

    repo.force_delete(user)
    assert repo.get(user.id, include_deleted=True) is None


def test_rejects_protected_keys(repo):
    user = make(repo, "An", "an@x.com")
    repo.update(user, {"nmae": "Manh"})  # unknown key: ignored, not an error
    assert user.name == "An"
    with pytest.raises(ValueError, match="del_flag"):
        repo.update(user, {"del_flag": 1})
    with pytest.raises(ValueError, match="created_by"):
        repo.create({"name": "B", "email": "b@x.com", "password_hash": "h", "created_by": 99})
    assert repo.get(user.id) is user


class Plain(BaseModel):
    """A model without SoftDeleteMixin."""

    __tablename__ = "plain_test"


class PlainRepository(BaseRepository[Plain]):
    model = Plain


def test_restore_needs_soft_delete(repo):
    with pytest.raises(TypeError):
        PlainRepository(repo.db).restore(1)


def test_deleted_at_uses_database_clock(repo):
    user = make(repo, "An", "an@x.com")
    statements = []
    listener = lambda conn, cursor, sql, *args: statements.append(sql)  # noqa: E731
    event.listen(repo.db.get_bind(), "before_cursor_execute", listener)
    try:
        repo.delete(user)
    finally:
        event.remove(repo.db.get_bind(), "before_cursor_execute", listener)

    update = next(sql for sql in statements if sql.startswith("UPDATE users"))
    assert "deleted_at=CURRENT_TIMESTAMP" in update.replace(" ", "")
    assert user.deleted_at is not None  # reloaded from the database


def test_paginate(repo):
    for i in range(5):
        make(repo, f"user{i % 2}", f"u{i}@x.com")

    page = repo.paginate(page=1, size=2, sort="name", direction="asc")
    assert page.total == 5
    assert [u.email for u in page.items] == ["u0@x.com", "u2@x.com"]  # tie on name broken by id

    # Unknown sort column falls back to id instead of reaching ORDER BY.
    assert repo.paginate(sort="password_hash").items[0].email == "u4@x.com"
    assert repo.paginate(params={"name": "user1"}).total == 2
