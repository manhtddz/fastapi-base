import sys

from app.database import SessionLocal
from app.seeders import seed

if __name__ == "__main__":
    try:
        with SessionLocal() as db:
            seed(db, sys.argv[1:])
    except ValueError as exc:
        sys.exit(str(exc))
