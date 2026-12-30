"""Seeders, as Laravel's database/seeders. Run all: python -m app.seeders  One: python -m app.seeders users"""

from sqlalchemy.orm import Session

from app.database import transaction
from app.seeders import students, users

# Run order, as DatabaseSeeder::run(): a seeder may need rows from the ones before it.
SEEDERS = {"users": users.run, "students": students.run}


def seed(db: Session, names: list[str] | None = None) -> None:
    """Run the named seeders (all when empty) in one transaction: one failure leaves the DB untouched."""
    unknown = set(names or ()) - SEEDERS.keys()
    if unknown:
        raise ValueError(f"Unknown seeder: {', '.join(sorted(unknown))}. Choose from: {', '.join(SEEDERS)}")
    with transaction(db):
        for name, run in SEEDERS.items():
            if not names or name in names:
                run(db)
                print(f"Seeded {name}")
