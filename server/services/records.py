"""Operações genéricas sobre entidades sincronizáveis.

Toda alteração passa por aqui para garantir, de forma uniforme:

* incremento da ``version`` do registro;
* novo ``sync_seq`` global (base da sincronização incremental);
* evento de auditoria com estado anterior e posterior;
* exclusão lógica (``deleted_at``) e restauração preservando o UUID.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, TypeVar

from sqlalchemy import update
from sqlalchemy.orm import Session

from server.core.exceptions import NotFoundError
from server.models import SYNC_MODELS, SyncState
from server.models.base import SyncMixin, UTCDateTime, utcnow
from server.services import audit
from server.services.context import Actor
from shared.constants import Operation
from shared.protocol.sync import SYNC_FIELDS

ModelT = TypeVar("ModelT", bound=SyncMixin)

TECHNICAL_FIELDS = (
    "id",
    "version",
    "sync_seq",
    "created_at",
    "updated_at",
    "deleted_at",
    "origin_device_id",
)


def next_seq(session: Session) -> int:
    result = session.execute(
        update(SyncState)
        .where(SyncState.id == 1)
        .values(last_seq=SyncState.last_seq + 1)
        .returning(SyncState.last_seq)
    ).scalar_one_or_none()
    if result is None:
        session.add(SyncState(id=1, last_seq=1))
        session.flush()
        return 1
    return int(result)


def current_seq(session: Session) -> int:
    state = session.get(SyncState, 1)
    return state.last_seq if state else 0


def to_json_value(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return value


def is_datetime_field(model: type[SyncMixin], name: str) -> bool:
    column = model.__table__.columns.get(name)  # type: ignore[attr-defined]
    return column is not None and isinstance(column.type, UTCDateTime)


def from_json_value(model: type[SyncMixin], name: str, value: Any) -> Any:
    if value is not None and is_datetime_field(model, name) and isinstance(value, str):
        return datetime.fromisoformat(value)
    return value


def entity_name(obj: SyncMixin) -> str:
    return obj.__tablename__  # type: ignore[attr-defined,no-any-return]


def serialize(obj: SyncMixin) -> dict[str, Any]:
    entity = entity_name(obj)
    fields = TECHNICAL_FIELDS + SYNC_FIELDS.get(entity, ())
    return {name: to_json_value(getattr(obj, name)) for name in fields}


def get_or_404[ModelT: SyncMixin](
    session: Session, model: type[ModelT], record_id: str
) -> ModelT:
    obj = session.get(model, record_id)
    if obj is None:
        raise NotFoundError("Registro não encontrado.")
    return obj


def _stamp(session: Session, obj: SyncMixin, actor: Actor, bump: bool = True) -> None:
    if bump:
        obj.version = (obj.version or 0) + 1
    obj.sync_seq = next_seq(session)
    obj.updated_at = utcnow()
    obj.updated_by_device_id = actor.device_id


def create[ModelT: SyncMixin](
    session: Session,
    actor: Actor,
    model: type[ModelT],
    values: dict[str, Any],
    record_id: str | None = None,
    operation_id: str | None = None,
    summary: str | None = None,
) -> ModelT:
    """Cria o registro. Se o UUID já existir, devolve o existente (idempotente)."""
    if record_id is not None:
        existing = session.get(model, record_id)
        if existing is not None:
            return existing
    obj = model(**values)
    if record_id is not None:
        obj.id = record_id
    obj.version = 1
    obj.origin_device_id = actor.device_id
    obj.created_at = utcnow()
    _stamp(session, obj, actor, bump=False)
    session.add(obj)
    session.flush()
    after = serialize(obj)
    audit.record_event(
        session,
        actor,
        entity_name(obj),
        Operation.CREATE,
        obj.id,
        after=after,
        operation_id=operation_id,
        record_version=obj.version,
        summary=summary,
    )
    return obj


def modify[ModelT: SyncMixin](
    session: Session,
    actor: Actor,
    obj: ModelT,
    changes: dict[str, Any],
    operation: str = Operation.UPDATE,
    operation_id: str | None = None,
    summary: str | None = None,
) -> ModelT:
    """Aplica alterações. Sem mudança efetiva, nada é gravado."""
    before = serialize(obj)
    effective = {k: v for k, v in changes.items() if getattr(obj, k) != v}
    if not effective:
        return obj
    for name, value in effective.items():
        setattr(obj, name, value)
    _stamp(session, obj, actor)
    session.flush()
    audit.record_event(
        session,
        actor,
        entity_name(obj),
        operation,
        obj.id,
        before=before,
        after=serialize(obj),
        operation_id=operation_id,
        record_version=obj.version,
        summary=summary,
    )
    return obj


def soft_delete[ModelT: SyncMixin](
    session: Session,
    actor: Actor,
    obj: ModelT,
    operation_id: str | None = None,
    summary: str | None = None,
) -> ModelT:
    if obj.deleted_at is not None:
        return obj
    before = serialize(obj)
    obj.deleted_at = utcnow()
    _stamp(session, obj, actor)
    session.flush()
    audit.record_event(
        session,
        actor,
        entity_name(obj),
        Operation.DELETE,
        obj.id,
        before=before,
        after=serialize(obj),
        operation_id=operation_id,
        record_version=obj.version,
        summary=summary,
    )
    return obj


def restore[ModelT: SyncMixin](
    session: Session,
    actor: Actor,
    obj: ModelT,
    operation_id: str | None = None,
    summary: str | None = None,
) -> ModelT:
    """Restaura preservando o UUID original (nunca recria o registro)."""
    if obj.deleted_at is None:
        return obj
    before = serialize(obj)
    obj.deleted_at = None
    _stamp(session, obj, actor)
    session.flush()
    audit.record_event(
        session,
        actor,
        entity_name(obj),
        Operation.RESTORE,
        obj.id,
        before=before,
        after=serialize(obj),
        operation_id=operation_id,
        record_version=obj.version,
        summary=summary,
    )
    return obj


def model_for(entity: str) -> type[SyncMixin]:
    try:
        return SYNC_MODELS[entity]  # type: ignore[return-value]
    except KeyError as exc:
        raise NotFoundError(f"Entidade desconhecida: {entity}") from exc
