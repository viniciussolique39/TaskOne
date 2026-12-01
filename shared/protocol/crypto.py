"""Proteção criptográfica do pareamento e da sincronização sobre HTTP local.

O transporte é HTTP (requisito do projeto), portanto o conteúdo sensível é
protegido na camada de aplicação com primitivas consolidadas da biblioteca
``cryptography`` — nenhum algoritmo próprio é criado:

* Pareamento: X25519 (ECDH) entre uma chave efêmera do aparelho e a chave
  estática do servidor, cuja impressão digital vai no QR Code. A chave de
  sessão é derivada por HKDF-SHA256 usando o código de pareamento temporário
  como *salt*, o que autentica o aparelho perante o servidor. O conteúdo é
  cifrado com AES-256-GCM.
* Sincronização: cada requisição é cifrada e autenticada com AES-256-GCM
  usando uma chave derivada (HKDF) do segredo exclusivo do dispositivo. Os
  metadados (método, rota, dispositivo, horário e *nonce*) entram como dados
  associados (AAD), impedindo adulteração. O servidor rejeita *nonces*
  repetidos e horários fora da janela permitida (proteção contra replay).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
from dataclasses import dataclass
from typing import Any

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import (
    X25519PrivateKey,
    X25519PublicKey,
)
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

PAIRING_INFO = b"taskone-pairing-v1"
SYNC_INFO = b"taskone-sync-v1"
NONCE_SIZE = 12
KEY_SIZE = 32
TIMESTAMP_WINDOW_SECONDS = 300


class CryptoError(Exception):
    """Falha de autenticação, integridade ou formato de mensagem."""


def b64e(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def b64d(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    try:
        return base64.urlsafe_b64decode(text + padding)
    except (ValueError, TypeError) as exc:
        raise CryptoError("Codificação inválida.") from exc


def _hkdf(secret: bytes, salt: bytes | None, info: bytes) -> bytes:
    return HKDF(
        algorithm=hashes.SHA256(), length=KEY_SIZE, salt=salt, info=info
    ).derive(secret)


# --------------------------------------------------------------------------
# Chaves do servidor
# --------------------------------------------------------------------------


def generate_private_key() -> X25519PrivateKey:
    return X25519PrivateKey.generate()


def private_key_to_bytes(key: X25519PrivateKey) -> bytes:
    return key.private_bytes(
        serialization.Encoding.Raw,
        serialization.PrivateFormat.Raw,
        serialization.NoEncryption(),
    )


def private_key_from_bytes(data: bytes) -> X25519PrivateKey:
    return X25519PrivateKey.from_private_bytes(data)


def public_key_bytes(key: X25519PrivateKey) -> bytes:
    return key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )


def fingerprint(public_key: bytes) -> str:
    """Impressão digital legível da chave pública (para conferência visual)."""
    digest = hashlib.sha256(public_key).hexdigest()[:24].upper()
    return "-".join(digest[i : i + 4] for i in range(0, len(digest), 4))


# --------------------------------------------------------------------------
# Pareamento
# --------------------------------------------------------------------------


def _pairing_key(shared: bytes, pairing_code: str) -> bytes:
    salt = hashlib.sha256(pairing_code.strip().upper().encode("utf-8")).digest()
    return _hkdf(shared, salt, PAIRING_INFO)


def _seal(key: bytes, payload: dict[str, Any], aad: bytes) -> dict[str, str]:
    nonce = os.urandom(NONCE_SIZE)
    plaintext = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    ciphertext = AESGCM(key).encrypt(nonce, plaintext, aad)
    return {"nonce": b64e(nonce), "ciphertext": b64e(ciphertext)}


def _open(key: bytes, envelope: dict[str, str], aad: bytes) -> dict[str, Any]:
    try:
        nonce = b64d(envelope["nonce"])
        ciphertext = b64d(envelope["ciphertext"])
        plaintext = AESGCM(key).decrypt(nonce, ciphertext, aad)
        data = json.loads(plaintext)
    except (KeyError, ValueError, TypeError) as exc:
        raise CryptoError("Mensagem inválida.") from exc
    except Exception as exc:  # InvalidTag e afins
        raise CryptoError("Falha de autenticação da mensagem.") from exc
    if not isinstance(data, dict):
        raise CryptoError("Conteúdo inválido.")
    return data


@dataclass
class PairingClient:
    """Lado do aplicativo no pareamento."""

    server_public_key: bytes
    pairing_code: str

    def __post_init__(self) -> None:
        self._private = X25519PrivateKey.generate()
        self.device_public_key = public_key_bytes(self._private)
        shared = self._private.exchange(
            X25519PublicKey.from_public_bytes(self.server_public_key)
        )
        self._key = _pairing_key(shared, self.pairing_code)
        self._aad = self.device_public_key + self.server_public_key

    def seal_request(self, payload: dict[str, Any]) -> dict[str, str]:
        envelope = _seal(self._key, payload, self._aad + b"|req")
        envelope["device_public_key"] = b64e(self.device_public_key)
        return envelope

    def open_response(self, envelope: dict[str, str]) -> dict[str, Any]:
        return _open(self._key, envelope, self._aad + b"|resp")


class PairingServerSession:
    """Lado do servidor no pareamento."""

    def __init__(self, server_private: X25519PrivateKey, envelope: dict[str, str]):
        self._private = server_private
        self._server_public = public_key_bytes(server_private)
        try:
            self._device_public = b64d(envelope["device_public_key"])
            device_key = X25519PublicKey.from_public_bytes(self._device_public)
        except (KeyError, ValueError) as exc:
            raise CryptoError("Chave do dispositivo inválida.") from exc
        self._shared = self._private.exchange(device_key)
        self._envelope = envelope
        self._aad = self._device_public + self._server_public
        self._key: bytes | None = None

    def try_open(self, pairing_code: str) -> dict[str, Any] | None:
        """Tenta abrir a requisição com um código; ``None`` se não confere."""
        key = _pairing_key(self._shared, pairing_code)
        try:
            data = _open(key, self._envelope, self._aad + b"|req")
        except CryptoError:
            return None
        self._key = key
        return data

    def seal_response(self, payload: dict[str, Any]) -> dict[str, str]:
        if self._key is None:
            raise CryptoError("Sessão de pareamento não autenticada.")
        return _seal(self._key, payload, self._aad + b"|resp")


# --------------------------------------------------------------------------
# Sincronização
# --------------------------------------------------------------------------


def sync_key(device_secret: bytes) -> bytes:
    return _hkdf(device_secret, None, SYNC_INFO)


def _sync_aad(method: str, path: str, device_id: str, ts: int, nonce: str) -> bytes:
    return f"{method.upper()}|{path}|{device_id}|{ts}|{nonce}".encode("utf-8")


def seal_sync_request(
    device_secret: bytes,
    device_id: str,
    method: str,
    path: str,
    payload: dict[str, Any],
    now: float | None = None,
) -> dict[str, Any]:
    ts = int(now if now is not None else time.time())
    nonce = os.urandom(NONCE_SIZE)
    nonce_text = b64e(nonce)
    plaintext = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    aad = _sync_aad(method, path, device_id, ts, nonce_text)
    ciphertext = AESGCM(sync_key(device_secret)).encrypt(nonce, plaintext, aad)
    return {
        "device_id": device_id,
        "ts": ts,
        "nonce": nonce_text,
        "ciphertext": b64e(ciphertext),
    }


def open_sync_request(
    device_secret: bytes,
    method: str,
    path: str,
    envelope: dict[str, Any],
    now: float | None = None,
) -> dict[str, Any]:
    """Valida e decifra uma requisição. A checagem do *nonce* fica com o chamador."""
    try:
        device_id = str(envelope["device_id"])
        ts = int(envelope["ts"])
        nonce_text = str(envelope["nonce"])
        ciphertext = b64d(str(envelope["ciphertext"]))
    except (KeyError, ValueError, TypeError) as exc:
        raise CryptoError("Envelope inválido.") from exc
    current = now if now is not None else time.time()
    if abs(current - ts) > TIMESTAMP_WINDOW_SECONDS:
        raise CryptoError("Horário da requisição fora da janela permitida.")
    nonce = b64d(nonce_text)
    if len(nonce) != NONCE_SIZE:
        raise CryptoError("Nonce inválido.")
    aad = _sync_aad(method, path, device_id, ts, nonce_text)
    try:
        plaintext = AESGCM(sync_key(device_secret)).decrypt(nonce, ciphertext, aad)
        data = json.loads(plaintext)
    except Exception as exc:
        raise CryptoError("Falha de autenticação da requisição.") from exc
    if not isinstance(data, dict):
        raise CryptoError("Conteúdo inválido.")
    return data


def seal_sync_response(
    device_secret: bytes, request_nonce: str, payload: dict[str, Any]
) -> dict[str, str]:
    aad = f"resp|{request_nonce}".encode("utf-8")
    return _seal(sync_key(device_secret), payload, aad)


def open_sync_response(
    device_secret: bytes, request_nonce: str, envelope: dict[str, str]
) -> dict[str, Any]:
    aad = f"resp|{request_nonce}".encode("utf-8")
    return _open(sync_key(device_secret), envelope, aad)


# --------------------------------------------------------------------------
# Verificador de senha offline (APK)
# --------------------------------------------------------------------------

SCRYPT_N = 2**15
SCRYPT_R = 8
SCRYPT_P = 1


def make_offline_verifier(password: str) -> str:
    """Gera verificador scrypt (stdlib) para login offline no aparelho."""
    salt = os.urandom(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        maxmem=64 * 1024 * 1024,
        dklen=32,
    )
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${b64e(salt)}${b64e(digest)}"


def check_offline_verifier(password: str, verifier: str) -> bool:
    try:
        _, n, r, p, salt, expected = verifier.split("$")
        digest = hashlib.scrypt(
            password.encode("utf-8"),
            salt=b64d(salt),
            n=int(n),
            r=int(r),
            p=int(p),
            maxmem=64 * 1024 * 1024,
            dklen=32,
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(digest, b64d(expected))
