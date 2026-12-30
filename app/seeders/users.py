import secrets

from sqlalchemy.orm import Session

from app.core.config import settings
from app.schemas.user import UserCreate
from app.services.user import UserService


def run(db: Session) -> None:
    """The first admin. Safe to run again: skipped when the email already exists."""
    service = UserService(db)
    email = settings.seed_admin_email
    if service.repo.get_by_email(email) is not None:
        return
    # No default password: a known one would be a known way in. Without SEED_ADMIN_PASSWORD, print a random one.
    password = settings.seed_admin_password or secrets.token_urlsafe(12)
    service.create(UserCreate(name="Admin", email=email, password=password))
    if not settings.seed_admin_password:
        print(f"Admin created: {email} / {password}")
