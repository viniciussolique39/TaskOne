"""Pareamento, autenticação e revogação de dispositivos."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from server.core import security
from server.core.config import PAIRING_CODE_TTL_MINUTES
from server.core.exceptions import AuthenticationError, TaskOneError, ValidationError
from server.models import Device, PairingCode, SyncCheckpoint, SyncNonce
from server.models.base import utcnow
from server.services import audit, auth_service
from server.services.context import Actor
from shared.constants import (
    APP_VERSION,
    MIN_COMPATIBLE_PROTOCOL,
    SYNC_PROTOCOL_VERSION,
    Operation,
    Origin,
)
from shared.protocol import crypto

DEVICE_SECRET_BYTES = 32
MAX_ACTIVE_CODES = 5


@dataclass(frozen=True)
class PairingOffer:
    code: str
    expires_at_iso: str
    qr_payload: str
    fingerprint: str


def server_identity() -> dict[str, Any]:
    public = security.server_public_key()
    return {
        "name": "TaskOne",
        "version": APP_VERSION,
        "protocol": SYNC_PROTOCOL_VERSION,
        "min_protocol": MIN_COMPATIBLE_PROTOCOL,
        "public_key": crypto.b64e(public),
        "fingerprint": crypto.fingerprint(public),
    }


def create_pairing_code(
    session: Session, actor: Actor, server_url: str
) -> PairingOffer:
    """Gera código temporário. O QR Code não contém senhas nem segredos permanentes."""
    now = utcnow()
    session.execute(delete(PairingCode).where(PairingCode.expires_at < now))
    code = security.new_pairing_code()
    expires = now + timedelta(minutes=PAIRING_CODE_TTL_MINUTES)
    session.add(
        PairingCode(
            code_encrypted=security.encrypt_secret(code.encode(), "pairing"),
            expires_at=expires,
        )
    )
    identity = server_identity()
    payload = json.dumps(
        {"v": 1, "url": server_url, "code": code, "pk": identity["public_key"]},
        separators=(",", ":"),
    )
    audit.record_event(
        session,
        actor,
        "devices",
        Operation.PAIRING,
        None,
        summary="Código de pareamento gerado",
    )
    return PairingOffer(code, expires.isoformat(), payload, identity["fingerprint"])


def _active_codes(session: Session) -> list[tuple[PairingCode, str]]:
    query = (
        select(PairingCode)
        .where(PairingCode.used_at.is_(None), PairingCode.expires_at > utcnow())
        .order_by(PairingCode.created_at.desc())
        .limit(MAX_ACTIVE_CODES)
    )
    return [
        (row, security.decrypt_secret(row.code_encrypted, "pairing").decode())
        for row in session.scalars(query)
    ]


def pair_device(
    session: Session, envelope: dict[str, Any], client: str | None
) -> dict[str, str]:
    """Conclui o pareamento e devolve resposta cifrada com o segredo do aparelho."""
    try:
        pairing = crypto.PairingServerSession(security.server_private_key(), envelope)
    except crypto.CryptoError as exc:
        raise AuthenticationError("Requisição de pareamento inválida.") from exc
    matched: PairingCode | None = None
    payload: dict[str, Any] | None = None
    for row, code in _active_codes(session):
        payload = pairing.try_open(code)
        if payload is not None:
            matched = row
            break
    if matched is None or payload is None:
        raise AuthenticationError("Código de pareamento inválido ou expirado.")
    protocol = int(payload.get("protocol", 0))
    if protocol < MIN_COMPATIBLE_PROTOCOL:
        raise ValidationError("Versão do aplicativo incompatível. Atualize o APK.")
    user = auth_service.verify_credentials(
        session,
        str(payload.get("username", "")),
        str(payload.get("password", "")),
        origin=Origin.APK,
        client=client,
    )
    secret = os.urandom(DEVICE_SECRET_BYTES)
    device_name = str(payload.get("device_name") or "Android")[:80]
    device = Device(
        name=device_name,
        kind="android",
        secret_encrypted=security.encrypt_secret(secret, "device"),
        public_key=envelope.get("device_public_key"),
        app_version=str(payload.get("app_version", ""))[:20],
        protocol_version=protocol,
        last_seen_at=utcnow(),
    )
    session.add(device)
    session.flush()
    session.add(SyncCheckpoint(device_id=device.id, last_pulled_seq=0))
    matched.used_at = utcnow()
    matched.device_id = device.id
    audit.record_event(
        session,
        Actor(user.id, device.id, Origin.APK),
        "devices",
        Operation.PAIRING,
        device.id,
        after={"name": device.name, "app_version": device.app_version},
        summary=f"Dispositivo '{device.name}' vinculado",
    )
    return pairing.seal_response(
        {
            "device_id": device.id,
            "device_secret": crypto.b64e(secret),
            "user": {"id": user.id, "name": user.name, "username": user.username},
            "server_device_id": auth_service.server_device(session).id,
            "protocol": SYNC_PROTOCOL_VERSION,
            "server_version": APP_VERSION,
        }
    )


def device_secret(device: Device) -> bytes:
    if not device.secret_encrypted:
        raise AuthenticationError("Dispositivo sem credencial.")
    return security.decrypt_secret(device.secret_encrypted, "device")


def authenticate_request(
    session: Session, method: str, path: str, envelope: dict[str, Any]
) -> tuple[Device, dict[str, Any], bytes]:
    """Autentica, decifra e bloqueia repetição de uma requisição de sync."""
    device_id = str(envelope.get("device_id", ""))
    device = session.get(Device, device_id)
    if device is None or device.is_server:
        raise AuthenticationError("Dispositivo não autorizado.")
    if device.revoked_at is not None:
        raise AuthenticationError("Dispositivo revogado.")
    secret = device_secret(device)
    try:
        payload = crypto.open_sync_request(secret, method, path, envelope)
    except crypto.CryptoError as exc:
        raise AuthenticationError(str(exc)) from exc
    window = timedelta(seconds=crypto.TIMESTAMP_WINDOW_SECONDS * 2)
    session.execute(delete(SyncNonce).where(SyncNonce.created_at < utcnow() - window))
    try:
        with session.begin_nested():
            session.add(SyncNonce(nonce=str(envelope["nonce"]), device_id=device.id))
    except IntegrityError as exc:
        raise AuthenticationError("Requisição repetida rejeitada.") from exc
    device.last_seen_at = utcnow()
    return device, payload, secret


def list_devices(session: Session) -> list[Device]:
    query = select(Device).where(Device.is_server.is_(False))
    return list(session.scalars(query.order_by(Device.created_at.desc())))


def rename_device(session: Session, actor: Actor, device_id: str, name: str) -> None:
    device = session.get(Device, device_id)
    if device is None or device.is_server:
        raise TaskOneError("Dispositivo não encontrado.")
    clean = name.strip()[:80]
    if not clean:
        raise ValidationError("Informe o nome do dispositivo.")
    before = {"name": device.name}
    device.name = clean
    audit.record_event(
        session,
        actor,
        "devices",
        Operation.DEVICE_RENAME,
        device.id,
        before=before,
        after={"name": clean},
    )


def revoke_device(session: Session, actor: Actor, device_id: str) -> None:
    """Revoga e descarta o segredo: novas comunicações são recusadas."""
    device = session.get(Device, device_id)
    if device is None or device.is_server or device.revoked_at is not None:
        return
    device.revoked_at = utcnow()
    device.secret_encrypted = None
    audit.record_event(
        session,
        actor,
        "devices",
        Operation.DEVICE_REVOKE,
        device.id,
        summary=f"Dispositivo '{device.name}' revogado",
    )
