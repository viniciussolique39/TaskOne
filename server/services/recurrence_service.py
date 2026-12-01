"""Regras de recorrência e geração idempotente de ocorrências."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from server.core.exceptions import ValidationError
from server.models import RecurrenceRule, Task
from server.services import records, task_service, validators
from server.services.context import Actor
from shared.business_rules.recurrence import (
    RecurrenceSpec,
    occurrence_id,
    occurrences_between,
)
from shared.constants import Frequency, TaskStatus

GENERATION_HORIZON_DAYS = 30
MAX_INTERVAL = 365


def _spec(rule: RecurrenceRule) -> RecurrenceSpec:
    weekdays = tuple(int(x) for x in rule.weekdays.split(",")) if rule.weekdays else ()
    return RecurrenceSpec(
        frequency=rule.frequency,
        interval=rule.interval,
        start_date=date.fromisoformat(rule.start_date),
        end_date=date.fromisoformat(rule.end_date) if rule.end_date else None,
        count=rule.count,
        weekdays=weekdays,
    )


def _clean(data: dict[str, Any]) -> dict[str, Any]:
    frequency = data.get("frequency")
    if frequency not in {f.value for f in Frequency}:
        raise ValidationError("Frequência inválida.")
    interval = int(data.get("interval") or 1)
    if not 1 <= interval <= MAX_INTERVAL:
        raise ValidationError("Intervalo inválido.")
    weekdays = data.get("weekdays") or []
    if any(not 0 <= int(day) <= 6 for day in weekdays):
        raise ValidationError("Dia da semana inválido.")
    start = validators.iso_date(data.get("start_date"))
    if not start:
        raise ValidationError("Informe a data inicial da recorrência.")
    end = validators.iso_date(data.get("end_date"))
    if end and end < start:
        raise ValidationError("A data final deve ser posterior à inicial.")
    count = data.get("count")
    return {
        "frequency": frequency,
        "interval": interval,
        "weekdays": ",".join(str(int(d)) for d in sorted(set(weekdays))) or None,
        "start_date": start,
        "end_date": end,
        "count": int(count) if count else None,
    }


def rule_for_task(session: Session, task: Task) -> RecurrenceRule | None:
    if not task.recurrence_rule_id:
        return None
    rule = session.get(RecurrenceRule, task.recurrence_rule_id)
    if rule is None or rule.deleted_at is not None:
        return None
    return rule


def set_recurrence(
    session: Session, actor: Actor, task_id: str, data: dict[str, Any]
) -> RecurrenceRule:
    """Cria ou atualiza a regra; a tarefa vira a primeira ocorrência."""
    task = records.get_or_404(session, Task, task_id)
    values = _clean(data)
    rule = rule_for_task(session, task)
    if rule is None:
        rule = records.create(
            session, actor, RecurrenceRule, {"task_id": task.id, **values}
        )
        records.modify(
            session,
            actor,
            task,
            {
                "recurrence_rule_id": rule.id,
                "occurrence_date": values["start_date"],
                "due_date": task.due_date or values["start_date"],
            },
            summary=task.title,
        )
    else:
        records.modify(session, actor, rule, values)
    generate_occurrences(session, actor)
    return rule


def remove_recurrence(session: Session, actor: Actor, task_id: str) -> None:
    task = records.get_or_404(session, Task, task_id)
    rule = rule_for_task(session, task)
    if rule is not None:
        records.soft_delete(session, actor, rule)


def generate_occurrences(
    session: Session, actor: Actor, until: date | None = None, today: date | None = None
) -> int:
    """Gera ocorrências futuras até o horizonte. Idempotente por construção.

    O UUID da ocorrência é determinístico (regra + data). Se a ocorrência já
    existir — inclusive excluída logicamente — ela não é recriada.
    """
    reference = today or date.today()
    horizon = until or reference + timedelta(days=GENERATION_HORIZON_DAYS)
    created = 0
    rules = session.scalars(
        select(RecurrenceRule).where(RecurrenceRule.deleted_at.is_(None))
    )
    for rule in list(rules):
        template = session.get(Task, rule.task_id)
        if template is None or template.deleted_at is not None:
            continue
        for day in occurrences_between(_spec(rule), reference, horizon):
            iso = day.isoformat()
            if iso == template.occurrence_date:
                continue
            exists = session.scalar(
                select(Task.id).where(
                    Task.recurrence_rule_id == rule.id, Task.occurrence_date == iso
                )
            )
            if exists or session.get(Task, occurrence_id(rule.id, day)):
                continue
            records.create(
                session,
                actor,
                Task,
                {
                    "title": template.title,
                    "description": template.description,
                    "category_id": template.category_id,
                    "project_id": template.project_id,
                    "priority": template.priority,
                    "due_date": iso,
                    "due_time": template.due_time,
                    "status": TaskStatus.PENDING,
                    "recurrence_rule_id": rule.id,
                    "occurrence_date": iso,
                },
                record_id=occurrence_id(rule.id, day),
                summary=f"{template.title} ({iso})",
            )
            tag_ids = task_service.active_tag_ids(session, template.id)
            if tag_ids:
                task_service.set_task_tags(
                    session, actor, occurrence_id(rule.id, day), tag_ids
                )
            created += 1
    return created
