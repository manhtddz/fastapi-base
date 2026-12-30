import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

import app.models  # noqa: F401  (registers every table on Base.metadata)
from app.core.exceptions import FieldError, NotFoundError
from app.database import Base, transaction
from app.schemas.user import UserCreate, UserOut, UserUpdate
from app.services.user import UserService


@pytest.fixture
def make_session():
    # autocommit=False: pysqlite then opens a real transaction, so savepoints nest as on MySQL.
    engine = create_engine("sqlite://", connect_args={"autocommit": False})
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)


def test_create_commits_and_hashes(make_session):
    with make_session() as db:
        user = UserService(db).create(UserCreate(name="An", email="an@x.com", password="12345678"))

    # Session closed, as after get_db(): the response still reads every column.
    out = UserOut.model_validate(user)
    assert out.email == "an@x.com" and out.created_at is not None
    assert user.check_password("12345678")

    with make_session() as db:  # a new session sees it: it was committed
        assert UserService(db).get(user.id).name == "An"


def test_update_keeps_fields_left_out(make_session):
    with make_session() as db:
        service = UserService(db)
        user = service.create(UserCreate(name="An", email="an@x.com", password="12345678"))
        service.update(user.id, UserUpdate(password="newpassword"))
        assert user.name == "An" and user.email == "an@x.com"
        assert user.check_password("newpassword")


def test_email_unique_among_live_users_only(make_session):
    with make_session() as db:
        service = UserService(db)
        user = service.create(UserCreate(name="An", email="an@x.com", password="12345678"))
        with pytest.raises(FieldError, match="Email already registered"):
            service.create(UserCreate(name="Binh", email="an@x.com", password="12345678"))
        service.delete(user.id)
        again = service.create(UserCreate(name="Binh", email="an@x.com", password="12345678"))
        assert again.id != user.id


def test_nested_services_commit_once(make_session):
    with make_session() as db:
        service = UserService(db)
        with pytest.raises(RuntimeError):
            with transaction(db):
                service.create(UserCreate(name="An", email="an@x.com", password="12345678"))  # savepoint only
                service.create(UserCreate(name="Binh", email="b@x.com", password="12345678"))
                raise RuntimeError("fails after both writes")
    with make_session() as db:
        assert UserService(db).paginate().total == 0  # the outer rollback took both writes


def test_inner_failure_rolls_back_to_savepoint(make_session):
    with make_session() as db:
        service = UserService(db)
        with transaction(db):
            service.create(UserCreate(name="An", email="an@x.com", password="12345678"))
            with pytest.raises(FieldError):  # caught: the outer transaction goes on
                service.create(UserCreate(name="Dup", email="an@x.com", password="12345678"))
    with make_session() as db:
        assert [u.name for u in UserService(db).paginate().items] == ["An"]


def test_delete_then_get_is_404(make_session):
    with make_session() as db:
        service = UserService(db)
        user = service.create(UserCreate(name="An", email="an@x.com", password="12345678"))
        service.delete(user.id)
        with pytest.raises(NotFoundError):
            service.get(user.id)
        assert service.paginate().total == 0
