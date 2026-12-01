"""Primitivas de segurança do servidor.

* Senhas: Argon2id (argon2-cffi), com salt individual embutido no hash.
* Tokens: ``secrets.token_urlsafe``; apenas o SHA-256 é armazenado.
* Segredos em repouso (ex.: segredo de dispositivo): AES-256-GCM com chave
  mestra local guardada em ``security/`` (fora do repositório).
"""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from pathlib import Path

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from server.core.config import get_settings
from shared.protocol import crypto

_hasher = PasswordHasher()  # Argon2id com parâmetros recomendados (RFC 9106)

MIN_PASSWORD_LENGTH = 8
RECOVERY_KEY_GROUPS = 6
RECOVERY_KEY_GROUP_SIZE = 5
_RECOVERY_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
PAIRING_CODE_LENGTH = 8


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


def validate_password_strength(password: str) -> str | None:
    """Retorna uma mensagem de erro ou ``None`` se a senha for aceitável."""
    if len(password) < MIN_PASSWORD_LENGTH:
        return f"A senha deve ter pelo menos {MIN_PASSWORD_LENGTH} caracteres."
    if password.isdigit() or password.isalpha():
        return "Use letras e números (ou símbolos) na senha."
    return None


def new_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def constant_time_equals(left: str, right: str) -> bool:
    return hmac.compare_digest(left.encode("utf-8"), right.encode("utf-8"))


def new_recovery_key() -> str:
    groups = [
        "".join(
            secrets.choice(_RECOVERY_ALPHABET) for _ in range(RECOVERY_KEY_GROUP_SIZE)
        )
        for _ in range(RECOVERY_KEY_GROUPS)
    ]
    return "-".join(groups)


def normalize_recovery_key(value: str) -> str:
    return "".join(ch for ch in value.upper() if ch.isalnum())


def new_pairing_code() -> str:
    return "".join(
        secrets.choice(_RECOVERY_ALPHABET) for _ in range(PAIRING_CODE_LENGTH)
    )


# --------------------------------------------------------------------------
# Chaves locais
# --------------------------------------------------------------------------


def _read_or_create(path: Path, factory) -> bytes:  # noqa: ANN001
    if path.exists():
        return path.read_bytes()
    path.parent.mkdir(parents=True, exist_ok=True)
    data = factory()
    temp = path.with_suffix(".new")
    temp.write_bytes(data)
    if os.name == "posix":
        os.chmod(temp, 0o600)
    os.replace(temp, path)
    return data


def master_key() -> bytes:
    path = get_settings().security_dir / "master.key"
    return _read_or_create(path, lambda: AESGCM.generate_key(bit_length=256))


def server_private_key():  # noqa: ANN201
    path = get_settings().security_dir / "server_x25519.key"
    raw = _read_or_create(
        path, lambda: crypto.private_key_to_bytes(crypto.generate_private_key())
    )
    return crypto.private_key_from_bytes(raw)


def server_public_key() -> bytes:
    return crypto.public_key_bytes(server_private_key())


def encrypt_secret(plaintext: bytes, context: str) -> str:
    nonce = os.urandom(crypto.NONCE_SIZE)
    data = AESGCM(master_key()).encrypt(nonce, plaintext, context.encode("utf-8"))
    return f"{crypto.b64e(nonce)}.{crypto.b64e(data)}"


def decrypt_secret(token: str, context: str) -> bytes:
    nonce_text, data_text = token.split(".", 1)
    return AESGCM(master_key()).decrypt(
        crypto.b64d(nonce_text), crypto.b64d(data_text), context.encode("utf-8")
    )
