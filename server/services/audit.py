"""Registro de eventos de auditoria (histórico permanente).

Os eventos nunca são alterados: a tabela possui gatilhos que abortam UPDATE e
DELETE. Segredos (senhas, tokens, chaves) nunca são incluídos — os campos
sensíveis são removidos por ``sanitize`` antes da gravação.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from server.models import AuditEvent
from server.services.context import Actor

SENSITIVE_KEYS = frozenset(
    {
        "password",
        "password_hash",
        "recovery_hash",
        "recovery_key",
        "token",
        "token_hash",
        "secret",
        "secret_encrypted",
        "device_secret",
        "code_encrypted",
        "pairing_code",
    }
)


def sanitize(data: dict[str, Any] | None) -> dict[str, Any] | None:
    if data is None:
        return None
    return {key: value for key, value in data.items() if key not in SENSITIVE_KEYS}


def changed_fields(
    before: dict[str, Any] | None, after: dict[str, Any] | None
) -> list[str]:
    before = before or {}
    after = after or {}
    keys = set(before) | set(after)
    ignored = {"version", "sync_seq", "updated_at", "updated_by_device_id"}
    return sorted(k for k in keys if k not in ignored and before.get(k) != after.get(k))


def record_event(
    session: Session,
    actor: Actor,
    entity: str,
    operation: str,
    record_id: str | None = None,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    operation_id: str | None = None,
    record_version: int | None = None,
    result: str = "success",
    sync_status: str = "local",
    summary: str | None = None,
) -> AuditEvent | None:
    """Grava um evento. Com ``operation_id`` repetido, nada é duplicado."""
    if operation_id is not None:
        existing = session.scalar(
            select(AuditEvent).where(AuditEvent.operation_id == operation_id)
        )
        if existing is not None:
            return existing
    clean_before = sanitize(before)
    clean_after = sanitize(after)
    event = AuditEvent(
        operation_id=operation_id,
        entity=entity,
        record_id=record_id,
        operation=operation,
        user_id=actor.user_id,
        device_id=actor.device_id,
        origin=actor.origin,
        before=clean_before,
        after=clean_after,
        changed_fields=changed_fields(clean_before, clean_after) or None,
        record_version=record_version,
        result=result,
        sync_status=sync_status,
        summary=(summary or "")[:255] or None,
    )
    session.add(event)
    session.flush()
    return event


def _filtered(
    query: Select[Any],
    entity: str | None,
    operation: str | None,
    record_id: str | None,
    device_id: str | None,
    origin: str | None,
    sync_status: str | None,
    start: datetime | None,
    end: datetime | None,
) -> Select[Any]:
    if entity:
        query = query.where(AuditEvent.entity == entity)
    if operation:
        query = query.where(AuditEvent.operation == operation)
    if record_id:
        query = query.where(AuditEvent.record_id == record_id)
    if device_id:
        query = query.where(AuditEvent.device_id == device_id)
    if origin:
        query = query.where(AuditEvent.origin == origin)
    if sync_status:
        query = query.where(AuditEvent.sync_status == sync_status)
    if start:
        query = query.where(AuditEvent.created_at >= start)
    if end:
        query = query.where(AuditEvent.created_at <= end)
    return query


def list_events(
    session: Session,
    *,
    entity: str | None = None,
    operation: str | None = None,
    record_id: str | None = None,
    device_id: str | None = None,
    origin: str | None = None,
    sync_status: str | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[AuditEvent], int]:
    args = (entity, operation, record_id, device_id, origin, sync_status, start, end)
    query = _filtered(select(AuditEvent), *args)
    total = session.scalar(_filtered(select(func.count(AuditEvent.id)), *args)) or 0
    rows = session.scalars(
        query.order_by(AuditEvent.created_at.desc()).limit(limit).offset(offset)
    ).all()
    return list(rows), total
