from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from app.core.config import settings

engine = create_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine)

class Base(DeclarativeBase):
    pass

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@contextmanager
def transaction(db: Session):
    """Laravel's DB::transaction(): commit on success, roll back on any exception.

    Nested calls become savepoints, so only the outermost one commits. A service can open one
    around its own writes and still be called inside a bigger one without committing early.
    """
    depth = db.info.get("tx_depth", 0)
    db.info["tx_depth"] = depth + 1
    try:
        if depth: # make sure that not committing in inner transactions
            with db.begin_nested():  # an exception rolls back to the savepoint, then propagates
                yield db
        else:
            try:
                yield db
                db.commit()
            except BaseException:
                db.rollback()
                raise
    finally:
        db.info["tx_depth"] = depth
