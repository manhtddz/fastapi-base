import random
import secrets

from sqlalchemy.orm import Session

from app.schemas.student import StudentCreate
from app.services.student import StudentService

# ponytail: fixed word lists instead of a Faker dependency; add Faker when demo data needs more variety.
LAST_NAMES = ["Nguyen", "Tran", "Le", "Pham", "Hoang", "Vu", "Dang", "Bui"]
FIRST_NAMES = ["An", "Binh", "Chi", "Dung", "Giang", "Hoa", "Khanh", "Linh", "Minh", "Nam"]
CITIES = ["Ha Noi", "Hai Phong", "Da Nang", "Hue", "Ho Chi Minh", "Can Tho"]


def run(db: Session, count: int = 20) -> None:
    """Demo students. Adds `count` more on every run, as a Laravel factory seeder does."""
    service = StudentService(db)
    for _ in range(count):
        service.create(
            StudentCreate(
                name=f"{random.choice(LAST_NAMES)} {random.choice(FIRST_NAMES)}",
                age=random.randint(18, 25),
                email=f"student.{secrets.token_hex(4)}@example.com",
                phone=f"09{random.randrange(10**8):08d}",
                address=random.choice(CITIES),
            )
        )
