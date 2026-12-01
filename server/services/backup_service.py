"""Backups consistentes, criptografados e verificáveis.

Formato ``.t1bak`` (arquivo ZIP):

* ``manifest.json`` — versão, revisão do esquema, data, identificador da
  chave, chave do backup envelopada pela chave de recuperação e SHA-256 do
  conteúdo cifrado;
* ``payload.bin`` — ZIP interno (banco + anexos) cifrado com AES-256-GCM.

A cópia do banco usa a API de backup do SQLite (consistente mesmo durante
escritas). A chave de backup fica em ``security/backup.key``; uma cópia
envelopada pela chave de recuperação acompanha cada arquivo, permitindo
restaurar em outro computador informando a chave de recuperação.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import sqlite3
import threading
import zipfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlalchemy import select
from sqlalchemy.orm import Session

from server.core import security
from server.core.config import get_settings
from server.core.exceptions import ValidationError
from server.database import session as db_session
from server.database.migrate import alembic_config, head_revision
from server.models import Backup, Setting
from server.models.base import new_uuid, utcnow
from server.services import audit
from server.services.context import SYSTEM_ACTOR, Actor
from shared.constants import APP_VERSION, Operation
from shared.protocol import crypto

FORMAT_VERSION = 1
EXTENSION = ".t1bak"
MAINTENANCE = threading.Event()  # sinaliza restauração em andamento
_LOCK = threading.Lock()


@dataclass(frozen=True)
class BackupInfo:
    filename: str
    path: Path
    size: int
    sha256: str


# --------------------------------------------------------------------------
# Chaves
# --------------------------------------------------------------------------


def _key_path() -> Path:
    return get_settings().security_dir / "backup.key"


def _wrapped_path() -> Path:
    return get_settings().security_dir / "backup.key.wrapped"


def backup_key() -> bytes:
    path = _key_path()
    if not path.exists():
        path.write_bytes(AESGCM.generate_key(bit_length=256))
        if os.name == "posix":
            path.chmod(0o600)
    return path.read_bytes()


def key_id(key: bytes) -> str:
    return hashlib.sha256(b"taskone-backup-key" + key).hexdigest()[:16]


def _kek(recovery_key: str, salt: bytes) -> bytes:
    normalized = security.normalize_recovery_key(recovery_key).encode()
    return hashlib.scrypt(
        normalized, salt=salt, n=2**15, r=8, p=1, maxmem=64 * 1024 * 1024, dklen=32
    )


def wrap_with_recovery_key(recovery_key: str) -> None:
    """Envelopa a chave de backup com a chave de recuperação vigente."""
    salt, nonce = os.urandom(16), os.urandom(12)
    wrapped = AESGCM(_kek(recovery_key, salt)).encrypt(
        nonce, backup_key(), b"backup-key"
    )
    data = {
        "salt": crypto.b64e(salt),
        "nonce": crypto.b64e(nonce),
        "key": crypto.b64e(wrapped),
    }
    _wrapped_path().write_text(json.dumps(data), encoding="utf-8")


def _unwrap(wrapped: dict[str, str], recovery_key: str) -> bytes:
    try:
        kek = _kek(recovery_key, crypto.b64d(wrapped["salt"]))
        return AESGCM(kek).decrypt(
            crypto.b64d(wrapped["nonce"]), crypto.b64d(wrapped["key"]), b"backup-key"
        )
    except Exception as exc:
        raise ValidationError(
            "Chave de recuperação incorreta para este backup."
        ) from exc


# --------------------------------------------------------------------------
# Criação
# --------------------------------------------------------------------------


def _snapshot_database(target: Path) -> None:
    source_path = get_settings().database_path
    source = sqlite3.connect(source_path)
    destination = sqlite3.connect(target)
    try:
        with destination:
            source.backup(destination)
    finally:
        destination.close()
        source.close()


def _inner_archive(db_file: Path) -> bytes:
    buffer = io.BytesIO()
    attachments = get_settings().attachments_dir
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.write(db_file, "taskone.db")
        for file in sorted(attachments.glob("*")):
            if file.is_file():
                archive.write(file, f"attachments/{file.name}")
    return buffer.getvalue()


def create_backup(
    session: Session | None, kind: str, actor: Actor = SYSTEM_ACTOR
) -> BackupInfo:
    """Gera backup consistente. ``kind``: manual, daily, pre_update, pre_uninstall, pre_restore."""
    settings = get_settings()
    settings.ensure_directories()
    with _LOCK:
        stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
        filename = f"TaskOne-{stamp}-{kind}-{new_uuid()[:8]}{EXTENSION}"
        temp_db = settings.temporary_dir / f"{filename}.db"
        try:
            _snapshot_database(temp_db)
            inner = _inner_archive(temp_db)
        finally:
            temp_db.unlink(missing_ok=True)
        key = backup_key()
        nonce = os.urandom(12)
        payload = AESGCM(key).encrypt(nonce, inner, b"taskone-backup-v1")
        wrapped = (
            json.loads(_wrapped_path().read_text("utf-8"))
            if _wrapped_path().exists()
            else None
        )
        manifest: dict[str, Any] = {
            "format": FORMAT_VERSION,
            "app_version": APP_VERSION,
            "schema_revision": head_revision(),
            "created_at": utcnow().isoformat(),
            "kind": kind,
            "key_id": key_id(key),
            "wrapped_key": wrapped,
            "nonce": crypto.b64e(nonce),
            "payload_sha256": hashlib.sha256(payload).hexdigest(),
        }
        path = settings.backups_dir / filename
        temp_path = path.with_suffix(".partial")
        with zipfile.ZipFile(temp_path, "w", zipfile.ZIP_STORED) as archive:
            archive.writestr("manifest.json", json.dumps(manifest, indent=2))
            archive.writestr("payload.bin", payload)
        os.replace(temp_path, path)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        info = BackupInfo(filename, path, path.stat().st_size, digest)
    if session is not None:
        _register(session, info, kind, manifest["schema_revision"], actor)
    else:
        with db_session.session_scope() as own:
            _register(own, info, kind, manifest["schema_revision"], actor)
    return info


def _register(
    session: Session, info: BackupInfo, kind: str, revision: str | None, actor: Actor
) -> None:
    session.add(
        Backup(
            filename=info.filename,
            kind=kind,
            size_bytes=info.size,
            sha256=info.sha256,
            encrypted=True,
            schema_revision=revision,
            app_version=APP_VERSION,
            verified_at=utcnow() if verify_file(info.path) else None,
        )
    )
    audit.record_event(
        session,
        actor,
        "backups",
        Operation.BACKUP,
        None,
        after={"filename": info.filename, "kind": kind},
        summary=f"Backup {kind} criado",
    )


# --------------------------------------------------------------------------
# Verificação e restauração
# --------------------------------------------------------------------------


def _read(path: Path, recovery_key: str | None = None) -> tuple[dict, bytes]:
    """Valida o arquivo e devolve (manifesto, conteúdo interno decifrado)."""
    try:
        with zipfile.ZipFile(path) as archive:
            names = set(archive.namelist())
            if names != {"manifest.json", "payload.bin"}:
                raise ValidationError("Arquivo de backup com estrutura inválida.")
            manifest = json.loads(archive.read("manifest.json"))
            payload = archive.read("payload.bin")
    except (zipfile.BadZipFile, json.JSONDecodeError, KeyError) as exc:
        raise ValidationError("Arquivo de backup inválido ou corrompido.") from exc
    if manifest.get("format") != FORMAT_VERSION:
        raise ValidationError("Formato de backup incompatível.")
    if hashlib.sha256(payload).hexdigest() != manifest.get("payload_sha256"):
        raise ValidationError("Falha na verificação de integridade do backup.")
    key = backup_key()
    if manifest.get("key_id") != key_id(key):
        if not recovery_key or not manifest.get("wrapped_key"):
            raise ValidationError(
                "Este backup foi criado em outra instalação. Informe a chave de recuperação."
            )
        key = _unwrap(manifest["wrapped_key"], recovery_key)
    try:
        inner = AESGCM(key).decrypt(
            crypto.b64d(manifest["nonce"]), payload, b"taskone-backup-v1"
        )
    except Exception as exc:
        raise ValidationError("Não foi possível decifrar o backup.") from exc
    return manifest, inner


def verify_file(path: Path, recovery_key: str | None = None) -> bool:
    try:
        _, inner = _read(path, recovery_key)
        with zipfile.ZipFile(io.BytesIO(inner)) as archive:
            db_bytes = archive.read("taskone.db")
        temp = get_settings().temporary_dir / f"verify-{new_uuid()}.db"
        temp.write_bytes(db_bytes)
        try:
            connection = sqlite3.connect(temp)
            result = connection.execute("PRAGMA integrity_check").fetchone()[0]
            connection.close()
        finally:
            temp.unlink(missing_ok=True)
        return result == "ok"
    except (ValidationError, KeyError, sqlite3.Error, zipfile.BadZipFile):
        return False


def _known_revisions() -> set[str]:
    from alembic.script import ScriptDirectory

    script = ScriptDirectory.from_config(alembic_config())
    return {rev.revision for rev in script.walk_revisions()}


def restore_backup(
    path: Path, actor: Actor, recovery_key: str | None = None
) -> BackupInfo:
    """Restaura seguindo as etapas da seção 18 (validação → reconciliação)."""
    manifest, inner = _read(path, recovery_key)  # 1. valida
    if manifest.get("schema_revision") not in _known_revisions():  # 2. compatibilidade
        raise ValidationError(
            "Backup de uma versão mais nova do TaskOne. Atualize antes de restaurar."
        )
    settings = get_settings()
    extracted = settings.temporary_dir / f"restore-{new_uuid()}"
    extracted.mkdir(parents=True)
    with zipfile.ZipFile(io.BytesIO(inner)) as archive:
        for member in archive.namelist():
            if member != "taskone.db" and not member.startswith("attachments/"):
                raise ValidationError("Conteúdo inesperado no backup.")
            target = (extracted / member).resolve()
            if extracted.resolve() not in target.parents:
                raise ValidationError("Caminho inválido no backup.")
        archive.extractall(extracted)
    restored_db = extracted / "taskone.db"
    check = sqlite3.connect(restored_db)
    ok = check.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    check.close()
    if not ok:
        raise ValidationError("O banco contido no backup está corrompido.")

    safety = create_backup(None, "pre_restore", actor)  # 3. backup de segurança
    MAINTENANCE.set()  # 4. suspende operações conflitantes (sync responde 503)
    try:
        with _LOCK:
            db_session.reset_engine_cache()
            source = sqlite3.connect(restored_db)
            destination = sqlite3.connect(settings.database_path)
            try:
                with destination:
                    source.backup(destination)  # 5. restaura de forma consistente
            finally:
                source.close()
                destination.close()
            for file in (
                (extracted / "attachments").glob("*")
                if (extracted / "attachments").exists()
                else []
            ):
                os.replace(file, settings.attachments_dir / file.name)
            db_session.reset_engine_cache()
        from server.database.bootstrap import initialize_database, integrity_check

        initialize_database()  # aplica migrações se o backup for mais antigo
        if integrity_check() != "ok":  # 6. verifica integridade
            raise ValidationError("Falha na verificação pós-restauração.")
        with db_session.session_scope() as session:
            epoch = new_uuid()
            _set_epoch(
                session, epoch
            )  # 8. força ressincronização completa dos aparelhos
            audit.record_event(  # 7. registra a operação
                session,
                actor,
                "backups",
                Operation.BACKUP_RESTORE,
                None,
                after={
                    "restored_from": path.name,
                    "safety_backup": safety.filename,
                    "sync_epoch": epoch,
                },
                summary=f"Backup restaurado: {path.name}",
            )
    finally:
        MAINTENANCE.clear()
        for file in sorted(extracted.rglob("*"), reverse=True):
            file.unlink() if file.is_file() else file.rmdir()
        extracted.rmdir()
    return safety


def _set_epoch(session: Session, epoch: str) -> None:
    setting = session.get(Setting, "sync_epoch")
    if setting is None:
        session.add(Setting(key="sync_epoch", value=epoch))
    else:
        setting.value = epoch


def sync_epoch(session: Session) -> str:
    setting = session.get(Setting, "sync_epoch")
    return str(setting.value) if setting else "initial"


# --------------------------------------------------------------------------
# Consulta e retenção
# --------------------------------------------------------------------------


def list_backups(session: Session) -> list[Backup]:
    query = (
        select(Backup)
        .where(Backup.deleted_at.is_(None))
        .order_by(Backup.created_at.desc())
    )
    return [
        b
        for b in session.scalars(query)
        if (get_settings().backups_dir / b.filename).exists()
    ]


def backup_path(filename: str) -> Path:
    base = get_settings().backups_dir.resolve()
    path = (base / Path(filename).name).resolve()
    if base not in path.parents or path.suffix != EXTENSION:
        raise ValidationError("Arquivo de backup inválido.")
    return path


def apply_retention(session: Session, keep: int) -> int:
    """Mantém os ``keep`` backups automáticos mais recentes (manuais preservados)."""
    query = (
        select(Backup)
        .where(Backup.deleted_at.is_(None), Backup.kind == "daily")
        .order_by(Backup.created_at.desc())
    )
    removed = 0
    for backup in list(session.scalars(query))[max(keep, 1) :]:
        backup_path(backup.filename).unlink(missing_ok=True)
        backup.deleted_at = utcnow()
        removed += 1
    return removed


def delete_backup(session: Session, actor: Actor, backup_id: str) -> None:
    backup = session.get(Backup, backup_id)
    if backup is None or backup.deleted_at is not None:
        return
    backup_path(backup.filename).unlink(missing_ok=True)
    backup.deleted_at = utcnow()
    audit.record_event(
        session,
        actor,
        "backups",
        Operation.DELETE,
        backup.id,
        before={"filename": backup.filename},
        summary="Backup removido",
    )
