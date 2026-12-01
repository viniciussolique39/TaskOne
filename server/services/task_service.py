"""Regras de negócio de tarefas, subtarefas e etiquetas."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from server.core.exceptions import ValidationError
from server.models import Subtask, Tag, Task, TaskTag
from server.models.base import utcnow
from server.services import records, validators
from server.services.context import Actor
from shared.business_rules.duplicates import Candidate, SimilarMatch, find_similar
from shared.constants import PRIORITY_ORDER, Operation, Priority, TaskStatus

TASK_TAG_NAMESPACE = uuid.UUID("0b8e5f1a-3c47-4d6e-9f02-6a1d2c3b4e5f")
UPCOMING_DAYS = 7
DEFAULT_PAGE_SIZE = 50
OPEN_STATUSES = (TaskStatus.PENDING, TaskStatus.IN_PROGRESS)

EDITABLE_FIELDS = (
    "title",
    "description",
    "notes",
    "category_id",
    "project_id",
    "priority",
    "start_date",
    "due_date",
    "due_time",
    "is_favorite",
)


def task_tag_id(task_id: str, tag_id: str) -> str:
    """UUID determinístico do vínculo, idêntico em todos os dispositivos."""
    return str(uuid.uuid5(TASK_TAG_NAMESPACE, f"{task_id}:{tag_id}"))


@dataclass
class TaskFilter:
    view: str = "all"  # all, today, overdue, upcoming, inbox, completed, favorites
    search: str | None = None
    project_id: str | None = None
    category_id: str | None = None
    tag_id: str | None = None
    priority: str | None = None
    status: str | None = None
    date_from: str | None = None
    date_to: str | None = None
    sort: str = "due"  # due, priority, created, title
    include_archived: bool = False
    limit: int = DEFAULT_PAGE_SIZE
    offset: int = 0
    reference_day: date = field(default_factory=date.today)


def clean_task_values(data: dict[str, Any]) -> dict[str, Any]:
    """Valida e normaliza os campos editáveis informados."""
    values: dict[str, Any] = {}
    if "title" in data:
        values["title"] = validators.title(data["title"])
    for key in ("description", "notes"):
        if key in data:
            values[key] = validators.long_text(data[key])
    for key in ("category_id", "project_id"):
        if key in data:
            values[key] = data[key] or None
    if "priority" in data:
        values["priority"] = validators.priority(data["priority"] or Priority.MEDIUM)
    for key in ("start_date", "due_date"):
        if key in data:
            values[key] = validators.iso_date(data[key])
    if "due_time" in data:
        values["due_time"] = validators.hhmm(data["due_time"])
    if "is_favorite" in data:
        values["is_favorite"] = bool(data["is_favorite"])
    start, due = values.get("start_date"), values.get("due_date")
    if start and due and start > due:
        raise ValidationError("A data de início não pode ser posterior ao vencimento.")
    return values


def _is_unorganized(values: dict[str, Any]) -> bool:
    return not any(values.get(k) for k in ("project_id", "category_id", "due_date"))


def find_similar_tasks(
    session: Session,
    title: str,
    due_date: str | None = None,
    project_id: str | None = None,
    category_id: str | None = None,
    due_time: str | None = None,
    exclude_id: str | None = None,
) -> list[SimilarMatch]:
    query = select(Task).where(
        Task.deleted_at.is_(None), Task.status.in_(OPEN_STATUSES)
    )
    if exclude_id:
        query = query.where(Task.id != exclude_id)
    candidates = [
        Candidate(t.id, t.title, t.due_date, t.due_time, t.project_id, t.category_id)
        for t in session.scalars(query)
    ]
    return find_similar(title, due_date, project_id, category_id, candidates, due_time)


def create_task(
    session: Session,
    actor: Actor,
    data: dict[str, Any],
    record_id: str | None = None,
    tag_ids: list[str] | None = None,
) -> Task:
    """Cria a tarefa. Com ``record_id`` repetido, devolve a existente.

    O ``record_id`` é gerado pela interface ao abrir o formulário; assim,
    cliques repetidos ou reenvios não criam registros duplicados.
    """
    if record_id:
        existing = session.get(Task, record_id)
        if existing is not None:
            return existing
    values = clean_task_values(data)
    if "title" not in values:
        raise ValidationError("Informe o título.")
    values.setdefault("priority", Priority.MEDIUM)
    values["status"] = TaskStatus.PENDING
    values["in_inbox"] = bool(data.get("in_inbox", _is_unorganized(values)))
    values["position"] = _next_position(session)
    task = records.create(
        session, actor, Task, values, record_id=record_id, summary=values["title"]
    )
    if tag_ids:
        set_task_tags(session, actor, task.id, tag_ids)
    return task


def _next_position(session: Session) -> int:
    return (
        int(session.scalar(select(func.coalesce(func.max(Task.position), 0))) or 0) + 1
    )


def update_task(
    session: Session, actor: Actor, task_id: str, data: dict[str, Any]
) -> Task:
    task = records.get_or_404(session, Task, task_id)
    values = clean_task_values({k: v for k, v in data.items() if k in EDITABLE_FIELDS})
    merged_start = values.get("start_date", task.start_date)
    merged_due = values.get("due_date", task.due_date)
    if merged_start and merged_due and merged_start > merged_due:
        raise ValidationError("A data de início não pode ser posterior ao vencimento.")
    if task.in_inbox and not _is_unorganized({**_organization(task), **values}):
        values["in_inbox"] = False
    return records.modify(session, actor, task, values, summary=task.title)


def _organization(task: Task) -> dict[str, Any]:
    return {
        "project_id": task.project_id,
        "category_id": task.category_id,
        "due_date": task.due_date,
    }


def complete_task(session: Session, actor: Actor, task_id: str) -> Task:
    task = records.get_or_404(session, Task, task_id)
    if task.status == TaskStatus.DONE:
        return task
    return records.modify(
        session,
        actor,
        task,
        {"status": TaskStatus.DONE, "completed_at": utcnow(), "in_inbox": False},
        operation=Operation.COMPLETE,
        summary=task.title,
    )


def reopen_task(session: Session, actor: Actor, task_id: str) -> Task:
    task = records.get_or_404(session, Task, task_id)
    if task.status in OPEN_STATUSES:
        return task
    return records.modify(
        session,
        actor,
        task,
        {"status": TaskStatus.PENDING, "completed_at": None, "archived_at": None},
        operation=Operation.REOPEN,
        summary=task.title,
    )


def archive_task(session: Session, actor: Actor, task_id: str) -> Task:
    task = records.get_or_404(session, Task, task_id)
    return records.modify(
        session,
        actor,
        task,
        {"status": TaskStatus.ARCHIVED, "archived_at": utcnow()},
        operation=Operation.ARCHIVE,
        summary=task.title,
    )


def move_task(
    session: Session,
    actor: Actor,
    task_id: str,
    status: str,
    position: int | None = None,
) -> Task:
    """Movimentação no Kanban: altera o registro existente e gera histórico."""
    task = records.get_or_404(session, Task, task_id)
    new_status = validators.status(status)
    changes: dict[str, Any] = {"status": new_status}
    if new_status == TaskStatus.DONE and task.status != TaskStatus.DONE:
        changes["completed_at"] = utcnow()
    elif new_status != TaskStatus.DONE:
        changes["completed_at"] = None
    if position is not None:
        changes["position"] = position
    return records.modify(
        session, actor, task, changes, operation=Operation.MOVE, summary=task.title
    )


def reschedule_task(
    session: Session, actor: Actor, task_id: str, new_date: str | None
) -> Task:
    return update_task(session, actor, task_id, {"due_date": new_date})


def delete_task(session: Session, actor: Actor, task_id: str) -> Task:
    task = records.get_or_404(session, Task, task_id)
    return records.soft_delete(session, actor, task, summary=task.title)


def restore_task(session: Session, actor: Actor, task_id: str) -> Task:
    task = records.get_or_404(session, Task, task_id)
    return records.restore(session, actor, task, summary=task.title)


def duplicate_task(session: Session, actor: Actor, task_id: str) -> Task:
    """Duplicação intencional: sempre gera um novo UUID."""
    source = records.get_or_404(session, Task, task_id)
    data = {name: getattr(source, name) for name in EDITABLE_FIELDS}
    copy = create_task(session, actor, data, tag_ids=active_tag_ids(session, source.id))
    for subtask in list_subtasks(session, source.id):
        add_subtask(session, actor, copy.id, subtask.title)
    return copy


# --------------------------------------------------------------------------
# Consultas
# --------------------------------------------------------------------------


def _apply_filter(query: Select[Any], flt: TaskFilter) -> Select[Any]:
    today = flt.reference_day.isoformat()
    query = query.where(Task.deleted_at.is_(None))
    view = flt.view
    if view == "today":
        query = query.where(Task.due_date == today, Task.status.in_(OPEN_STATUSES))
    elif view == "overdue":
        query = query.where(Task.due_date < today, Task.status.in_(OPEN_STATUSES))
    elif view == "upcoming":
        limit = (flt.reference_day + timedelta(days=UPCOMING_DAYS)).isoformat()
        query = query.where(
            Task.due_date > today,
            Task.due_date <= limit,
            Task.status.in_(OPEN_STATUSES),
        )
    elif view == "inbox":
        query = query.where(Task.in_inbox.is_(True), Task.status.in_(OPEN_STATUSES))
    elif view == "completed":
        query = query.where(Task.status == TaskStatus.DONE)
    elif view == "completed_today":
        query = query.where(
            Task.status == TaskStatus.DONE, func.date(Task.completed_at) == today
        )
    elif view == "favorites":
        query = query.where(Task.is_favorite.is_(True), Task.status.in_(OPEN_STATUSES))
    elif view == "archived":
        query = query.where(Task.status == TaskStatus.ARCHIVED)
    elif not flt.include_archived:
        query = query.where(Task.status != TaskStatus.ARCHIVED)

    if flt.search:
        pattern = f"%{flt.search.strip()}%"
        query = query.where(
            or_(
                Task.title.ilike(pattern),
                Task.description.ilike(pattern),
                Task.notes.ilike(pattern),
            )
        )
    if flt.project_id:
        query = query.where(Task.project_id == flt.project_id)
    if flt.category_id:
        query = query.where(Task.category_id == flt.category_id)
    if flt.priority:
        query = query.where(Task.priority == flt.priority)
    if flt.status:
        query = query.where(Task.status == flt.status)
    if flt.date_from:
        query = query.where(Task.due_date >= flt.date_from)
    if flt.date_to:
        query = query.where(Task.due_date <= flt.date_to)
    if flt.tag_id:
        query = query.where(
            Task.id.in_(
                select(TaskTag.task_id).where(
                    TaskTag.tag_id == flt.tag_id, TaskTag.deleted_at.is_(None)
                )
            )
        )
    return query


def _ordering(flt: TaskFilter) -> list[Any]:
    from sqlalchemy import case

    priority_rank = case(PRIORITY_ORDER, value=Task.priority, else_=9)
    if flt.sort == "priority":
        return [priority_rank, Task.due_date.is_(None), Task.due_date]
    if flt.sort == "created":
        return [Task.created_at.desc()]
    if flt.sort == "title":
        return [func.lower(Task.title)]
    if flt.sort == "completed":
        return [Task.completed_at.desc()]
    return [
        Task.due_date.is_(None),
        Task.due_date,
        Task.due_time.is_(None),
        Task.due_time,
        priority_rank,
    ]


def query_tasks(session: Session, flt: TaskFilter) -> tuple[list[Task], int]:
    base = _apply_filter(select(Task), flt)
    total = session.scalar(_apply_filter(select(func.count(Task.id)), flt)) or 0
    rows = session.scalars(
        base.order_by(*_ordering(flt)).limit(flt.limit).offset(flt.offset)
    )
    return list(rows), total


def count_tasks(session: Session, flt: TaskFilter) -> int:
    return session.scalar(_apply_filter(select(func.count(Task.id)), flt)) or 0


def tasks_between(session: Session, start: str, end: str) -> list[Task]:
    query = select(Task).where(
        Task.deleted_at.is_(None),
        Task.status != TaskStatus.ARCHIVED,
        Task.due_date >= start,
        Task.due_date <= end,
    )
    return list(session.scalars(query.order_by(Task.due_date, Task.due_time)))


def trash(session: Session, model: Any = Task) -> list[Any]:
    query = select(model).where(model.deleted_at.is_not(None))
    return list(session.scalars(query.order_by(model.deleted_at.desc())))


# --------------------------------------------------------------------------
# Subtarefas
# --------------------------------------------------------------------------


def list_subtasks(session: Session, task_id: str) -> list[Subtask]:
    query = select(Subtask).where(
        Subtask.task_id == task_id, Subtask.deleted_at.is_(None)
    )
    return list(session.scalars(query.order_by(Subtask.position, Subtask.created_at)))


def add_subtask(
    session: Session,
    actor: Actor,
    task_id: str,
    title: str,
    record_id: str | None = None,
) -> Subtask:
    records.get_or_404(session, Task, task_id)
    position = len(list_subtasks(session, task_id)) + 1
    return records.create(
        session,
        actor,
        Subtask,
        {"task_id": task_id, "title": validators.title(title), "position": position},
        record_id=record_id,
        summary=title,
    )


def update_subtask(
    session: Session,
    actor: Actor,
    subtask_id: str,
    title: str | None = None,
    done: bool | None = None,
) -> Subtask:
    subtask = records.get_or_404(session, Subtask, subtask_id)
    changes: dict[str, Any] = {}
    if title is not None:
        changes["title"] = validators.title(title)
    if done is not None:
        changes["done"] = done
    return records.modify(session, actor, subtask, changes, summary=subtask.title)


def delete_subtask(session: Session, actor: Actor, subtask_id: str) -> None:
    subtask = records.get_or_404(session, Subtask, subtask_id)
    records.soft_delete(session, actor, subtask, summary=subtask.title)


# --------------------------------------------------------------------------
# Etiquetas
# --------------------------------------------------------------------------


def active_tag_ids(session: Session, task_id: str) -> list[str]:
    query = select(TaskTag.tag_id).where(
        TaskTag.task_id == task_id, TaskTag.deleted_at.is_(None)
    )
    return list(session.scalars(query))


def tags_for_tasks(session: Session, task_ids: list[str]) -> dict[str, list[Tag]]:
    if not task_ids:
        return {}
    query = (
        select(TaskTag.task_id, Tag)
        .join(Tag, Tag.id == TaskTag.tag_id)
        .where(
            TaskTag.task_id.in_(task_ids),
            TaskTag.deleted_at.is_(None),
            Tag.deleted_at.is_(None),
        )
    )
    result: dict[str, list[Tag]] = {}
    for task_id, tag in session.execute(query):
        result.setdefault(task_id, []).append(tag)
    return result


def set_task_tags(
    session: Session, actor: Actor, task_id: str, tag_ids: list[str]
) -> None:
    """Sincroniza o conjunto de etiquetas da tarefa sem duplicar vínculos."""
    wanted = set(tag_ids)
    existing = {
        link.tag_id: link
        for link in session.scalars(select(TaskTag).where(TaskTag.task_id == task_id))
    }
    for tag_id in wanted:
        link = existing.get(tag_id)
        if link is None:
            if session.get(Tag, tag_id) is None:
                raise ValidationError("Etiqueta inexistente.")
            records.create(
                session,
                actor,
                TaskTag,
                {"task_id": task_id, "tag_id": tag_id},
                record_id=task_tag_id(task_id, tag_id),
            )
        elif link.deleted_at is not None:
            records.restore(session, actor, link)
    for tag_id, link in existing.items():
        if tag_id not in wanted and link.deleted_at is None:
            records.soft_delete(session, actor, link)
