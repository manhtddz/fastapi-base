import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401  (registers every table on Base.metadata)
from app.core.config import settings
from app.database import Base
from app.seeders import seed
from app.services.student import StudentService
from app.services.user import UserService


@pytest.fixture
def make_session():
    engine = create_engine("sqlite://", connect_args={"autocommit": False})
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)


def test_seed_twice(make_session, monkeypatch, capsys):
    monkeypatch.setattr(settings, "seed_admin_password", None)
    for _ in range(2):
        with make_session() as db:
            seed(db)

    password = capsys.readouterr().out.split("Admin created: ")[1].split(" / ")[1].split()[0]
    with make_session() as db:
        users = UserService(db).paginate().items
        assert len(users) == 1 and users[0].check_password(password)  # admin once, with the printed password
        assert StudentService(db).paginate().total == 40  # students add up, as a factory seeder


def test_seed_one_and_unknown(make_session):
    with make_session() as db:
        seed(db, ["students"])
        assert UserService(db).paginate().total == 0
        with pytest.raises(ValueError, match="Unknown seeder: nope"):
            seed(db, ["nope"])
