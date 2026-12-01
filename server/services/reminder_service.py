"""Lembretes locais com adiamento e histórico."""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from server.core.exceptions import ValidationError
from server.models import Reminder
from server.models.base import utcnow
from server.services import records, validators
from server.services.context import Actor

MAX_SNOOZE_MINUTES = 7 * 24 * 60


def list_reminders(session: Session, include_done: bool = False) -> list[Reminder]:
    query = select(Reminder).where(Reminder.deleted_at.is_(None))
    if not include_done:
        query = query.where(Reminder.dismissed_at.is_(None))
    return list(session.scalars(query.order_by(Reminder.remind_at)))


def reminders_for_task(session: Session, task_id: str) -> list[Reminder]:
    query = select(Reminder).where(
        Reminder.task_id == task_id, Reminder.deleted_at.is_(None)
    )
    return list(session.scalars(query.order_by(Reminder.remind_at)))


def create_reminder(
    session: Session,
    actor: Actor,
    title: str,
    remind_at: datetime,
    task_id: str | None = None,
    record_id: str | None = None,
) -> Reminder:
    return records.create(
        session,
        actor,
        Reminder,
        {
            "title": validators.title(title),
            "remind_at": validators.aware_datetime(remind_at),
            "task_id": task_id,
        },
        record_id=record_id,
        summary=title,
    )


def update_reminder(
    session: Session, actor: Actor, reminder_id: str, title: str, remind_at: datetime
) -> Reminder:
    reminder = records.get_or_404(session, Reminder, reminder_id)
    return records.modify(
        session,
        actor,
        reminder,
        {
            "title": validators.title(title),
            "remind_at": validators.aware_datetime(remind_at),
            "snoozed_until": None,
            "dismissed_at": None,
            "notified_at": None,
        },
        summary=title,
    )


def snooze(session: Session, actor: Actor, reminder_id: str, minutes: int) -> Reminder:
    if not 1 <= minutes <= MAX_SNOOZE_MINUTES:
        raise ValidationError("Tempo de adiamento inválido.")
    reminder = records.get_or_404(session, Reminder, reminder_id)
    return records.modify(
        session,
        actor,
        reminder,
        {"snoozed_until": utcnow() + timedelta(minutes=minutes), "notified_at": None},
        summary=f"{reminder.title} adiado {minutes} min",
    )


def dismiss(session: Session, actor: Actor, reminder_id: str) -> Reminder:
    reminder = records.get_or_404(session, Reminder, reminder_id)
    return records.modify(
        session, actor, reminder, {"dismissed_at": utcnow()}, summary=reminder.title
    )


def delete_reminder(session: Session, actor: Actor, reminder_id: str) -> None:
    reminder = records.get_or_404(session, Reminder, reminder_id)
    records.soft_delete(session, actor, reminder, summary=reminder.title)


def due_reminders(session: Session, now: datetime | None = None) -> list[Reminder]:
    """Lembretes vencidos ainda não notificados neste dispositivo."""
    moment = now or utcnow()
    query = select(Reminder).where(
        Reminder.deleted_at.is_(None),
        Reminder.dismissed_at.is_(None),
        Reminder.notified_at.is_(None),
        or_(
            Reminder.snoozed_until.is_(None) & (Reminder.remind_at <= moment),
            Reminder.snoozed_until <= moment,
        ),
    )
    return list(session.scalars(query))


def mark_notified(session: Session, reminder: Reminder) -> None:
    """Marca o disparo local (não gera versão: evita notificação duplicada)."""
    reminder.notified_at = utcnow()
