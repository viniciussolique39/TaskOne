import hashlib
import secrets
import time

from cryptography.exceptions import InvalidKey
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id
from fastapi import HTTPException, Request

from server.services.store import transaction

COOKIE = "taskone_session"
SESSION_SECONDS = 12 * 3600
IDLE_SECONDS = 30 * 60


def key(salt: bytes) -> Argon2id:
    return Argon2id(salt=salt, length=32, iterations=3, lanes=1, memory_cost=65536)


def password_hash(password: str) -> str:
    return key(secrets.token_bytes(16)).derive_phc_encoded(password.encode())


def matches(password: str, encoded: str) -> bool:
    try:
        Argon2id.verify_phc_encoded(password.encode(), encoded)
    except (InvalidKey, ValueError):
        return False
    return True


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def require_session(request: Request) -> str:
    token = request.cookies.get(COOKIE)
    if not token:
        raise HTTPException(401, "Entre para continuar.")
    now = int(time.time())
    hashed = digest(token)
    with transaction() as db:
        result = db.execute(
            """UPDATE sessions SET last_seen=? WHERE digest=? AND expires>?
               AND last_seen>?""", (now, hashed, now, now - IDLE_SECONDS),
        )
        if result.rowcount != 1:
            raise HTTPException(401, "Sessão encerrada. Entre novamente.")
    return hashed
