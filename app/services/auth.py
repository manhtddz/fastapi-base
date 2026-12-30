import hmac
import re
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import hash_token
from app.database import transaction
from app.models.access_token import AccessToken
from app.models.user import User
from app.repositories.user import UserRepository

_TOKEN_ID = re.compile(r"\d{1,18}")  # ASCII digits that fit a BIGINT; anything else is not our token


def _utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


class TokenService:
    """Sanctum-style opaque tokens: the client holds "<id>|<random>", the DB holds sha256(random)."""

    def __init__(self, db: Session):
        self.db = db

    def create(self, user: User, name: str) -> str:
        plain = secrets.token_urlsafe(32)
        minutes = settings.token_expire_minutes
        token = AccessToken(
            user_id=user.id,
            name=name,
            token=hash_token(plain),
            expires_at=_utcnow() + timedelta(minutes=minutes) if minutes is not None else None,
        )
        with transaction(self.db):
            self.db.add(token)
            self.db.flush()
            token_id = token.id
        return f"{token_id}|{plain}"  # shown once: only its hash is kept

    def authenticate(self, raw: str) -> tuple[int, User] | None:
        """(token id, user) for a valid token, None otherwise. Touches last_used_at, as Sanctum does."""
        token_id, sep, plain = raw.partition("|")
        if not sep or not _TOKEN_ID.fullmatch(token_id):
            return None
        token = self.db.get(AccessToken, int(token_id))
        if token is None or not hmac.compare_digest(token.token, hash_token(plain)):
            return None
        if token.expires_at is not None and token.expires_at <= _utcnow():
            return None
        user_id = token.user_id
        # ponytail: one UPDATE per request, as Sanctum; skip it while last_used_at is recent if writes hurt.
        with transaction(self.db):
            token.last_used_at = func.now()
        user = UserRepository(self.db).get(user_id)  # loaded after the commit, so its attributes are fresh
        if user is None or not user.is_active:
            return None
        return int(token_id), user

    def revoke(self, token_id: int) -> None:
        with transaction(self.db):
            self.db.execute(delete(AccessToken).where(AccessToken.id == token_id))
