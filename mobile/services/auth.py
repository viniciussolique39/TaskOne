"""Autenticação offline com bloqueio temporário local."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from mobile.database.connection import LocalDatabase
from shared.protocol import crypto

MAX_ATTEMPTS = 5
LOCK_MINUTES = 5


class LocalAuthError(Exception):
    pass


def is_paired(db: LocalDatabase) -> bool:
    return bool(db.get_meta("device_id") and db.get_meta("offline_verifier"))


def login(db: LocalDatabase, password: str) -> None:
    locked_until = db.get_meta("locked_until")
    now = datetime.now(UTC)
    if locked_until and datetime.fromisoformat(locked_until) > now:
        raise LocalAuthError("Muitas tentativas. Aguarde alguns minutos.")
    verifier = db.get_meta("offline_verifier") or ""
    if crypto.check_offline_verifier(password, verifier):
        db.set_meta("failed_attempts", "0")
        db.set_meta("locked_until", None)
        return
    attempts = int(db.get_meta("failed_attempts", "0") or 0) + 1
    if attempts >= MAX_ATTEMPTS:
        db.set_meta("locked_until", (now + timedelta(minutes=LOCK_MINUTES)).isoformat())
        attempts = 0
    db.set_meta("failed_attempts", str(attempts))
    raise LocalAuthError("Senha incorreta.")
