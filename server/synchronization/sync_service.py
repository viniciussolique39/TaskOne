"""Processamento de envio (push) e recebimento (pull) da sincronização.

Garantias:

* **Idempotência**: cada operação possui ``op_id`` (UUID). Operações já
  processadas são registradas em ``sync_operations``; reenvios devolvem o
  mesmo resultado sem alterar dados nem gerar eventos duplicados.
* **Atomicidade por operação**: cada operação roda em um *savepoint*; uma
  falha rejeita somente aquela operação, e nada é confirmado antes da
  persistência efetiva.
* **Sem sobrescrita silenciosa**: conciliação por campo (three-way merge).
  Campos em conflito preservam o valor do servidor e geram registro em
  ``sync_conflicts`` para decisão do usuário.
* **Sem ressurreição**: atualização de registro excluído não o restaura;
  apenas uma operação ``restore`` explícita faz isso.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from server.core.exceptions import TaskOneError, ValidationError
from server.models import (
    SYNC_MODELS,
    Device,
    SyncCheckpoint,
    SyncConflict,
    SyncOperation,
)
from server.models.base import SyncMixin, utcnow
from server.services import audit, records, validators
from server.services.context import Actor
from shared.business_rules.merge import merge_fields
from shared.constants import Operation, Origin
from shared.protocol.sync import (
    OP_DELETE,
    OP_RESTORE,
    OP_UPSERT,
    PULL_PAGE_SIZE,
    PUSH_MAX_OPERATIONS,
    RESULT_APPLIED,
    RESULT_CONFLICT,
    RESULT_REJECTED,
    SYNC_FIELDS,
    VALID_OPS,
)


@dataclass(frozen=True)
class IncomingOperation:
    op_id: str
    entity: str
    record_id: str
    op_type: str
    base: dict[str, Any]
    changes: dict[str, Any]


def _is_uuid(value: Any) -> bool:
    try:
        uuid.UUID(str(value))
    except ValueError:
        return False
    return True


def parse_operation(raw: dict[str, Any]) -> IncomingOperation:
    """Valida a estrutura da operação recebida (nunca confia no cliente)."""
    if not isinstance(raw, dict):
        raise ValidationError("Operação inválida.")
    op_id, record_id = raw.get("op_id"), raw.get("record_id")
    entity, op_type = raw.get("entity"), raw.get("type")
    if not _is_uuid(op_id) or not _is_uuid(record_id):
        raise ValidationError("Identificador inválido.")
    if entity not in SYNC_FIELDS:
        raise ValidationError("Entidade inválida.")
    if op_type not in VALID_OPS:
        raise ValidationError("Tipo de operação inválido.")
    changes = raw.get("changes") or {}
    base = raw.get("base") or {}
    if not isinstance(changes, dict) or not isinstance(base, dict):
        raise ValidationError("Conteúdo inválido.")
    allowed = set(SYNC_FIELDS[entity])
    unknown = (set(changes) | set(base)) - allowed
    if unknown:
        raise ValidationError(f"Campos não permitidos: {', '.join(sorted(unknown))}")
    return IncomingOperation(
        str(op_id), str(entity), str(record_id), str(op_type), base, changes
    )


def _validate_values(
    entity: str, model: type[SyncMixin], changes: dict[str, Any]
) -> dict[str, Any]:
    values = {
        name: records.from_json_value(model, name, value)
        for name, value in changes.items()
    }
    if entity == "tasks":
        if "title" in values:
            values["title"] = validators.title(values["title"])
        for key in ("start_date", "due_date", "occurrence_date"):
            if key in values:
                values[key] = validators.iso_date(values[key])
        if "due_time" in values:
            values["due_time"] = validators.hhmm(values["due_time"])
    elif entity in ("projects", "categories", "tags"):
        if "name" in values:
            values["name"] = validators.name(values["name"])
        if "color" in values:
            values["color"] = validators.color(values["color"])
    elif entity in ("subtasks", "reminders") and "title" in values:
        values["title"] = validators.title(values["title"])
    return values


def _apply_upsert(
    session: Session, actor: Actor, device: Device, op: IncomingOperation
) -> dict[str, Any]:
    model = records.model_for(op.entity)
    values = _validate_values(op.entity, model, op.changes)
    obj = session.get(model, op.record_id)
    if obj is None:
        obj = records.create(
            session, actor, model, values, record_id=op.record_id, operation_id=op.op_id
        )
        return {"status": RESULT_APPLIED, "version": obj.version}

    current = records.serialize(obj)
    base = {k: op.base[k] for k in op.base}
    incoming = {k: records.to_json_value(v) for k, v in values.items()}
    merged = merge_fields(current, base, incoming)
    if merged.applied:
        apply_values = {k: values[k] for k in merged.applied}
        records.modify(session, actor, obj, apply_values, operation_id=op.op_id)
    conflicts = []
    for field_name, (
        base_value,
        server_value,
        client_value,
    ) in merged.conflicts.items():
        conflict = SyncConflict(
            op_id=op.op_id,
            device_id=device.id,
            entity=op.entity,
            record_id=op.record_id,
            field=field_name,
            base_value=base_value,
            server_value=server_value,
            client_value=client_value,
        )
        session.add(conflict)
        conflicts.append(field_name)
    if conflicts:
        session.flush()
        return {
            "status": RESULT_CONFLICT,
            "version": obj.version,
            "conflicts": conflicts,
        }
    return {"status": RESULT_APPLIED, "version": obj.version}


def _apply(
    session: Session, actor: Actor, device: Device, op: IncomingOperation
) -> dict[str, Any]:
    if op.op_type == OP_UPSERT:
        return _apply_upsert(session, actor, device, op)
    model = records.model_for(op.entity)
    obj = session.get(model, op.record_id)
    if obj is None:
        return {"status": RESULT_REJECTED, "error": "Registro inexistente."}
    if op.op_type == OP_DELETE:
        records.soft_delete(session, actor, obj, operation_id=op.op_id)
    elif op.op_type == OP_RESTORE:
        records.restore(session, actor, obj, operation_id=op.op_id)
    return {"status": RESULT_APPLIED, "version": obj.version}


def push(
    session: Session, device: Device, user_id: str | None, raw_ops: list[Any]
) -> list[dict[str, Any]]:
    if not isinstance(raw_ops, list) or len(raw_ops) > PUSH_MAX_OPERATIONS:
        raise ValidationError("Lote de operações inválido.")
    actor = Actor(user_id=user_id, device_id=device.id, origin=Origin.APK)
    results: list[dict[str, Any]] = []
    for raw in raw_ops:
        op_id = raw.get("op_id") if isinstance(raw, dict) else None
        try:
            op = parse_operation(raw)
        except TaskOneError as exc:
            results.append(
                {"op_id": op_id, "status": RESULT_REJECTED, "error": str(exc)}
            )
            continue
        previous = session.get(SyncOperation, op.op_id)
        if previous is not None:
            results.append({**previous.result, "op_id": op.op_id, "duplicate": True})
            continue
        try:
            with session.begin_nested():
                result = _apply(session, actor, device, op)
        except (TaskOneError, IntegrityError, ValueError) as exc:
            message = (
                str(exc)
                if isinstance(exc, TaskOneError)
                else "Violação de integridade."
            )
            result = {"status": RESULT_REJECTED, "error": message}
        session.add(
            SyncOperation(
                op_id=op.op_id,
                device_id=device.id,
                entity=op.entity,
                record_id=op.record_id,
                op_type=op.op_type,
                result=result,
            )
        )
        session.flush()
        results.append({**result, "op_id": op.op_id})
    checkpoint = _checkpoint(session, device.id)
    checkpoint.last_push_at = utcnow()
    checkpoint.sent_total += len(raw_ops)
    return results


def _checkpoint(session: Session, device_id: str) -> SyncCheckpoint:
    checkpoint = session.get(SyncCheckpoint, device_id)
    if checkpoint is None:
        checkpoint = SyncCheckpoint(device_id=device_id, last_pulled_seq=0)
        session.add(checkpoint)
        session.flush()
    return checkpoint


def pull(
    session: Session, device: Device, since_seq: int, limit: int = PULL_PAGE_SIZE
) -> dict[str, Any]:
    """Alterações com ``sync_seq`` maior que o checkpoint informado."""
    since = max(int(since_seq), 0)
    limit = max(1, min(int(limit), PULL_PAGE_SIZE))
    batch: list[tuple[int, str, dict[str, Any]]] = []
    for entity, model in SYNC_MODELS.items():
        rows = session.scalars(
            select(model)
            .where(model.sync_seq > since)
            .order_by(model.sync_seq)
            .limit(limit)
        )
        batch.extend((row.sync_seq, entity, records.serialize(row)) for row in rows)
    batch.sort(key=lambda item: item[0])
    page = batch[:limit]
    next_seq = page[-1][0] if page else since
    checkpoint = _checkpoint(session, device.id)
    checkpoint.last_pulled_seq = max(checkpoint.last_pulled_seq, since)
    checkpoint.last_pull_at = utcnow()
    checkpoint.received_total += len(page)
    device.last_sync_at = utcnow()
    return {
        "changes": [{"entity": entity, "record": record} for _, entity, record in page],
        "next_seq": next_seq,
        "has_more": len(batch) > limit,
        "server_seq": records.current_seq(session),
    }


# --------------------------------------------------------------------------
# Conflitos
# --------------------------------------------------------------------------


def open_conflicts(session: Session) -> list[SyncConflict]:
    query = select(SyncConflict).where(SyncConflict.resolved_at.is_(None))
    return list(session.scalars(query.order_by(SyncConflict.created_at)))


def resolve_conflict(
    session: Session, actor: Actor, conflict_id: str, choice: str
) -> None:
    """``choice``: 'server' mantém o valor atual; 'client' aplica o recebido."""
    if choice not in ("server", "client"):
        raise ValidationError("Escolha inválida.")
    conflict = session.get(SyncConflict, conflict_id)
    if conflict is None or conflict.resolved_at is not None:
        return
    model = records.model_for(conflict.entity)
    obj = session.get(model, conflict.record_id)
    if obj is not None and choice == "client":
        value = records.from_json_value(model, conflict.field, conflict.client_value)
        records.modify(
            session,
            actor,
            obj,
            {conflict.field: value},
            operation=Operation.CONFLICT_RESOLVE,
        )
    conflict.resolved_at = utcnow()
    conflict.resolution = choice
    audit.record_event(
        session,
        actor,
        conflict.entity,
        Operation.CONFLICT_RESOLVE,
        conflict.record_id,
        before={"field": conflict.field, "server": conflict.server_value},
        after={
            "field": conflict.field,
            "client": conflict.client_value,
            "choice": choice,
        },
        summary=f"Conflito em '{conflict.field}' resolvido ({choice})",
    )
