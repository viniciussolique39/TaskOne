from datetime import date, timedelta

import pytest
from sqlalchemy import select

from server.core.exceptions import ValidationError
from server.database.session import session_scope
from server.models import Category, FocusSession, Project, Setting, Tag
from server.models.base import utcnow
from server.services import (
    catalog_service,
    focus_service,
    reminder_service,
    report_service,
    settings_service,
    task_service,
)


def test_focus_lifecycle(actor):
    with session_scope() as session:
        focus = focus_service.start(session, actor, 25)
        with pytest.raises(ValidationError):
            focus_service.start(session, actor, 25)  # apenas uma sessão ativa
        focus_service.pause(session, actor, focus.id)
        assert session.get(FocusSession, focus.id).status == "paused"
        focus_service.resume(session, actor, focus.id)
        focus_service.finish(session, actor, focus.id)
        assert session.get(FocusSession, focus.id).status == "completed"
        assert focus_service.active_session(session) is None
        cancelled = focus_service.start(session, actor, 5, kind="break")
        focus_service.finish(session, actor, cancelled.id, cancelled=True)
        assert [f.status for f in focus_service.history(session)] == [
            "cancelled",
            "completed",
        ]
    with pytest.raises(ValidationError), session_scope() as session:
        focus_service.start(session, actor, 0)


def test_reminders_due_snooze_and_dismiss(actor):
    with session_scope() as session:
        past = reminder_service.create_reminder(
            session, actor, "Agora", utcnow() - timedelta(minutes=1)
        )
        reminder_service.create_reminder(
            session, actor, "Depois", utcnow() + timedelta(hours=2)
        )
        due = reminder_service.due_reminders(session)
        assert [r.title for r in due] == ["Agora"]
        reminder_service.mark_notified(session, due[0])
        assert (
            reminder_service.due_reminders(session) == []
        )  # sem notificação duplicada
        reminder_service.snooze(session, actor, past.id, 10)
        assert reminder_service.due_reminders(session) == []
        later = utcnow() + timedelta(minutes=11)
        assert [r.title for r in reminder_service.due_reminders(session, later)] == [
            "Agora"
        ]
        reminder_service.dismiss(session, actor, past.id)
        assert [r.title for r in reminder_service.list_reminders(session)] == ["Depois"]
        with pytest.raises(ValidationError):
            reminder_service.snooze(session, actor, past.id, 0)


def test_reports(actor):
    today = date.today()
    with session_scope() as session:
        work = catalog_service.create_item(
            session, actor, Category, "Trabalho", "#2563EB"
        )
        first = task_service.create_task(
            session, actor, {"title": "A", "category_id": work.id}
        )
        task_service.create_task(
            session,
            actor,
            {"title": "B", "due_date": (today - timedelta(days=2)).isoformat()},
        )
        task_service.complete_task(session, actor, first.id)
        start, end = report_service.period_bounds("week", today)
        summary = report_service.summary(session, start, end, today)
        assert (summary.total, summary.done, summary.pending, summary.overdue) == (
            2,
            1,
            1,
            1,
        )
        assert summary.completion_rate == 50.0
        per_day = dict(report_service.completed_per_day(session, start, end))
        assert per_day[today.isoformat()] == 1 and len(per_day) == 7
        assert ("Trabalho", 1, 1) in report_service.by_category(session)
    assert report_service.period_bounds("month", date(2026, 2, 10)) == (
        date(2026, 2, 1),
        date(2026, 2, 28),
    )


def test_settings_are_audited(actor):
    with session_scope() as session:
        assert settings_service.get(session, "appearance")["theme"] == "auto"
        settings_service.put(
            session, actor, "appearance", {"theme": "dark", "accent": "#16A34A"}
        )
        settings_service.put(
            session, actor, "appearance", {"theme": "dark", "accent": "#16A34A"}
        )
        assert settings_service.get(session, "appearance")["theme"] == "dark"
        assert (
            session.scalar(select(Setting).where(Setting.key == "appearance"))
            is not None
        )
        from server.models import AuditEvent

        changes = session.scalars(
            select(AuditEvent).where(AuditEvent.operation == "settings_change")
        ).all()
        assert len(changes) == 1


def test_catalog_crud_restore_and_archive(actor):
    with session_scope() as session:
        project = catalog_service.create_item(
            session, actor, Project, "Casa", "#16A34A", kind="project"
        )
        catalog_service.update_item(
            session, actor, Project, project.id, "Casa nova", "#DC2626", "Reforma"
        )
        catalog_service.set_project_archived(session, actor, project.id, True)
        assert catalog_service.list_items(session, Project) == []
        assert (
            len(catalog_service.list_items(session, Project, include_archived=True))
            == 1
        )
        catalog_service.set_project_archived(session, actor, project.id, False)
        tag = catalog_service.create_item(session, actor, Tag, "rápida", "#2563EB")
        catalog_service.delete_item(session, actor, Tag, tag.id)
        assert catalog_service.list_items(session, Tag) == []
        catalog_service.restore_item(session, actor, Tag, tag.id)
        assert [t.id for t in catalog_service.list_items(session, Tag)] == [tag.id]
        with pytest.raises(ValidationError):
            catalog_service.create_item(session, actor, Tag, "x", "azul")


def test_filters_and_inbox(actor):
    today = date.today().isoformat()
    with session_scope() as session:
        inbox = task_service.create_task(session, actor, {"title": "Ideia solta"})
        assert inbox.in_inbox
        task_service.update_task(session, actor, inbox.id, {"due_date": today})
        assert not inbox.in_inbox  # organizada sai da caixa de entrada
        task_service.create_task(
            session,
            actor,
            {"title": "Urgente", "priority": "urgent", "due_date": today},
        )
        flt = task_service.TaskFilter(view="today", priority="urgent")
        assert [t.title for t in task_service.query_tasks(session, flt)[0]] == [
            "Urgente"
        ]
        ordered = task_service.query_tasks(
            session, task_service.TaskFilter(sort="priority")
        )[0]
        assert ordered[0].title == "Urgente"
        moved = task_service.move_task(session, actor, inbox.id, "in_progress")
        assert moved.status == "in_progress"
