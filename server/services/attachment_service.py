"""Anexos de tarefas com validação de tipo, tamanho e caminho."""

from __future__ import annotations

import hashlib
import mimetypes
import uuid
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from server.core.config import MAX_ATTACHMENT_BYTES, get_settings
from server.core.exceptions import ValidationError
from server.models import Attachment, Task
from server.services import records
from server.services.context import Actor

ALLOWED_EXTENSIONS = frozenset(
    {
        ".pdf",
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".webp",
        ".txt",
        ".md",
        ".csv",
        ".docx",
        ".xlsx",
        ".pptx",
        ".odt",
        ".ods",
        ".zip",
    }
)
MAX_FILENAME = 255


def _safe_filename(name: str) -> str:
    """Remove componentes de caminho (proteção contra *path traversal*)."""
    clean = Path(name.replace("\\", "/")).name.strip()
    if not clean or clean in (".", ".."):
        raise ValidationError("Nome de arquivo inválido.")
    return clean[:MAX_FILENAME]


def storage_path(stored_name: str) -> Path:
    base = get_settings().attachments_dir.resolve()
    path = (base / stored_name).resolve()
    if base not in path.parents:
        raise ValidationError("Caminho de anexo inválido.")
    return path


def add_attachment(
    session: Session, actor: Actor, task_id: str, filename: str, content: bytes
) -> Attachment:
    records.get_or_404(session, Task, task_id)
    name = _safe_filename(filename)
    extension = Path(name).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise ValidationError("Tipo de arquivo não permitido.")
    if not content:
        raise ValidationError("Arquivo vazio.")
    if len(content) > MAX_ATTACHMENT_BYTES:
        raise ValidationError("Arquivo maior que o limite permitido (20 MB).")
    digest = hashlib.sha256(content).hexdigest()
    stored_name = f"{uuid.uuid4().hex}{extension}"
    path = storage_path(stored_name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    mime = mimetypes.guess_type(name)[0] or "application/octet-stream"
    return records.create(
        session,
        actor,
        Attachment,
        {
            "task_id": task_id,
            "filename": name,
            "stored_name": stored_name,
            "mime_type": mime,
            "size_bytes": len(content),
            "sha256": digest,
        },
        summary=name,
    )


def list_attachments(session: Session, task_id: str) -> list[Attachment]:
    query = select(Attachment).where(
        Attachment.task_id == task_id, Attachment.deleted_at.is_(None)
    )
    return list(session.scalars(query.order_by(Attachment.created_at)))


def read_attachment(session: Session, attachment_id: str) -> tuple[Attachment, bytes]:
    attachment = records.get_or_404(session, Attachment, attachment_id)
    data = storage_path(attachment.stored_name).read_bytes()
    if hashlib.sha256(data).hexdigest() != attachment.sha256:
        raise ValidationError(
            "O anexo está corrompido (falha na verificação de integridade)."
        )
    return attachment, data


def delete_attachment(session: Session, actor: Actor, attachment_id: str) -> None:
    """Exclusão lógica: o arquivo é mantido para permitir restauração."""
    attachment = records.get_or_404(session, Attachment, attachment_id)
    records.soft_delete(session, actor, attachment, summary=attachment.filename)
