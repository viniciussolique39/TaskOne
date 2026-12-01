"""Listas/projetos, categorias e etiquetas."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from server.core.exceptions import ValidationError
from server.models import Category, Project, Tag, Task
from server.models.base import utcnow
from server.services import records, validators
from server.services.context import Actor
from shared.constants import DEFAULT_COLOR, Operation, TaskStatus

CatalogModel = type[Project] | type[Category] | type[Tag]


def _ensure_unique_name(
    session: Session, model: CatalogModel, value: str, exclude_id: str | None = None
) -> None:
    query = select(model.id).where(
        func.lower(model.name) == value.lower(), model.deleted_at.is_(None)
    )
    if exclude_id:
        query = query.where(model.id != exclude_id)
    if session.scalar(query) is not None:
        raise ValidationError("Já existe um item ativo com esse nome.")


def list_items(
    session: Session, model: CatalogModel, include_archived: bool = False
) -> list[Any]:
    query = select(model).where(model.deleted_at.is_(None))
    if model is Project:
        if not include_archived:
            query = query.where(Project.archived_at.is_(None))
        query = query.order_by(Project.position, Project.name)
    else:
        query = query.order_by(model.name)
    return list(session.scalars(query))


def create_item(
    session: Session,
    actor: Actor,
    model: CatalogModel,
    name: str,
    color: str = DEFAULT_COLOR,
    description: str | None = None,
    kind: str = "list",
    record_id: str | None = None,
) -> Any:
    clean_name = validators.name(name)
    if record_id and session.get(model, record_id):
        return session.get(model, record_id)
    _ensure_unique_name(session, model, clean_name)
    values: dict[str, Any] = {"name": clean_name, "color": validators.color(color)}
    if model is Project:
        if kind not in ("list", "project"):
            raise ValidationError("Tipo inválido.")
        values["description"] = validators.long_text(description)
        values["kind"] = kind
    return records.create(
        session, actor, model, values, record_id=record_id, summary=clean_name
    )


def update_item(
    session: Session,
    actor: Actor,
    model: CatalogModel,
    record_id: str,
    name: str,
    color: str,
    description: str | None = None,
    kind: str | None = None,
) -> Any:
    obj = records.get_or_404(session, model, record_id)
    clean_name = validators.name(name)
    _ensure_unique_name(session, model, clean_name, exclude_id=record_id)
    changes: dict[str, Any] = {"name": clean_name, "color": validators.color(color)}
    if model is Project:
        changes["description"] = validators.long_text(description)
        if kind in ("list", "project"):
            changes["kind"] = kind
    return records.modify(session, actor, obj, changes, summary=clean_name)


def delete_item(
    session: Session, actor: Actor, model: CatalogModel, record_id: str
) -> None:
    obj = records.get_or_404(session, model, record_id)
    records.soft_delete(session, actor, obj, summary=obj.name)


def restore_item(
    session: Session, actor: Actor, model: CatalogModel, record_id: str
) -> None:
    obj = records.get_or_404(session, model, record_id)
    _ensure_unique_name(session, model, obj.name, exclude_id=record_id)
    records.restore(session, actor, obj, summary=obj.name)


def set_project_archived(
    session: Session, actor: Actor, record_id: str, archived: bool
) -> None:
    project = records.get_or_404(session, Project, record_id)
    operation = Operation.ARCHIVE if archived else Operation.UNARCHIVE
    records.modify(
        session,
        actor,
        project,
        {"archived_at": utcnow() if archived else None},
        operation=operation,
        summary=project.name,
    )


def project_progress(session: Session, project_id: str) -> tuple[int, int]:
    """Retorna (concluídas, total) das tarefas ativas do projeto."""
    base = select(func.count(Task.id)).where(
        Task.project_id == project_id,
        Task.deleted_at.is_(None),
        Task.status != TaskStatus.ARCHIVED,
    )
    total = session.scalar(base) or 0
    done = session.scalar(base.where(Task.status == TaskStatus.DONE)) or 0
    return done, total
