"""Relatórios de produtividade (consultas agregadas)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from server.models import Category, FocusSession, Project, Task
from shared.constants import TaskStatus

OPEN = (TaskStatus.PENDING, TaskStatus.IN_PROGRESS)


@dataclass(frozen=True)
class Summary:
    total: int
    done: int
    pending: int
    overdue: int
    completion_rate: float
    focus_minutes: int
    focus_sessions: int


def summary(
    session: Session, start: date, end: date, today: date | None = None
) -> Summary:
    """Indicadores do período (por data de criação/conclusão)."""
    reference = (today or date.today()).isoformat()
    active = Task.deleted_at.is_(None)
    created = func.date(Task.created_at).between(start.isoformat(), end.isoformat())
    total = session.scalar(select(func.count(Task.id)).where(active, created)) or 0
    done = (
        session.scalar(
            select(func.count(Task.id)).where(
                active,
                Task.status == TaskStatus.DONE,
                func.date(Task.completed_at).between(
                    start.isoformat(), end.isoformat()
                ),
            )
        )
        or 0
    )
    pending = (
        session.scalar(select(func.count(Task.id)).where(active, Task.status.in_(OPEN)))
        or 0
    )
    overdue = (
        session.scalar(
            select(func.count(Task.id)).where(
                active, Task.status.in_(OPEN), Task.due_date < reference
            )
        )
        or 0
    )
    focus_filter = (
        FocusSession.deleted_at.is_(None),
        FocusSession.kind == "focus",
        FocusSession.status == "completed",
        func.date(FocusSession.started_at).between(start.isoformat(), end.isoformat()),
    )
    seconds = session.scalar(
        select(func.coalesce(func.sum(FocusSession.elapsed_seconds), 0)).where(
            *focus_filter
        )
    )
    sessions_count = session.scalar(
        select(func.count(FocusSession.id)).where(*focus_filter)
    )
    rate = (done / total * 100) if total else 0.0
    return Summary(
        total=total,
        done=done,
        pending=pending,
        overdue=overdue,
        completion_rate=round(rate, 1),
        focus_minutes=int(seconds or 0) // 60,
        focus_sessions=int(sessions_count or 0),
    )


def completed_per_day(
    session: Session, start: date, end: date
) -> list[tuple[str, int]]:
    day = func.date(Task.completed_at)
    rows: dict[str, int] = dict(
        session.execute(  # type: ignore[arg-type]
            select(day, func.count(Task.id))
            .where(
                Task.deleted_at.is_(None),
                Task.status == TaskStatus.DONE,
                day.between(start.isoformat(), end.isoformat()),
            )
            .group_by(day)
        ).all()
    )
    result = []
    current = start
    while current <= end:
        iso = current.isoformat()
        result.append((iso, int(rows.get(iso, 0))))
        current += timedelta(days=1)
    return result


def _grouped(
    session: Session, column, model, label_column
) -> list[tuple[str, int, int]]:  # noqa: ANN001
    query = (
        select(
            func.coalesce(label_column, "Sem classificação"),
            func.count(Task.id),
            func.sum(func.iif(Task.status == TaskStatus.DONE, 1, 0)),
        )
        .select_from(Task)
        .outerjoin(model, model.id == column)
        .where(Task.deleted_at.is_(None), Task.status != TaskStatus.ARCHIVED)
        .group_by(label_column)
        .order_by(func.count(Task.id).desc())
    )
    return [
        (str(name), int(total), int(done or 0))
        for name, total, done in session.execute(query)
    ]


def by_category(session: Session) -> list[tuple[str, int, int]]:
    return _grouped(session, Task.category_id, Category, Category.name)


def by_project(session: Session) -> list[tuple[str, int, int]]:
    return _grouped(session, Task.project_id, Project, Project.name)


def period_bounds(kind: str, today: date | None = None) -> tuple[date, date]:
    reference = today or date.today()
    if kind == "day":
        return reference, reference
    if kind == "week":
        start = reference - timedelta(days=reference.weekday())
        return start, start + timedelta(days=6)
    if kind == "month":
        start = reference.replace(day=1)
        next_month = (start + timedelta(days=32)).replace(day=1)
        return start, next_month - timedelta(days=1)
    raise ValueError("Período inválido.")
