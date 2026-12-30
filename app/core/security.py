import hashlib
import hmac
import secrets
from contextvars import ContextVar

# Id of the logged-in user for the current request; BaseModel stamps it into created_by/updated_by.
# Set it in an *async* auth dependency: a sync one runs in a worker thread and the value never reaches the endpoint.
current_user_id: ContextVar[int | None] = ContextVar("current_user_id", default=None)


def get_current_user_id() -> int | None:
    return current_user_id.get()


_SCRYPT = {"n": 2**14, "r": 8, "p": 1}


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, **_SCRYPT)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, hashed: str) -> bool:
    try:
        _, salt, digest = hashed.split("$")
        expected = bytes.fromhex(digest)
        actual = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), **_SCRYPT)
    except ValueError:
        return False
    return hmac.compare_digest(actual, expected)


def hash_token(plain: str) -> str:
    # Plain sha256 is enough here, unlike passwords: the token is 256 random bits, nothing to brute-force.
    return hashlib.sha256(plain.encode()).hexdigest()
