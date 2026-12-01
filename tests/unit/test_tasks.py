import uuid
from datetime import date, timedelta

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DatabaseError

from server.core.exceptions import ValidationError
from server.database.session import session_scope
from server.models import AuditEvent, Category, Tag, Task, TaskTag
from server.services import catalog_service, recurrence_service, task_service
from server.services.task_service import TaskFilter


def _create(actor, **data):
    with session_scope() as session:
        return task_service.create_task(session, actor, {"title": "Tarefa", **data}).id


def test_create_query_update(actor):
    today = date.today().isoformat()
    task_id = _create(actor, title="Pagar contas", due_date=today, priority="high")
    with session_scope() as session:
        tasks, total = task_service.query_tasks(session, TaskFilter(view="today"))
        assert total == 1 and tasks[0].id == task_id
        task_service.update_task(
            session, actor, task_id, {"title": "Pagar contas de luz"}
        )
    with session_scope() as session:
        task = session.get(Task, task_id)
        assert task.title == "Pagar contas de luz"
        assert task.version == 2
        events = session.scalars(
            select(AuditEvent).where(AuditEvent.record_id == task_id)
        ).all()
        assert [e.operation for e in events] == ["create", "update"]
        assert events[1].changed_fields == ["title"]
        assert events[1].before["title"] == "Pagar contas"


def test_repeated_submission_does_not_duplicate(actor):
    record_id = str(uuid.uuid4())
    with session_scope() as session:
        for _ in range(10):
            task_service.create_task(
                session, actor, {"title": "Única"}, record_id=record_id
            )
    with session_scope() as session:
        assert session.scalar(select(func.count(Task.id))) == 1
        assert (
            session.scalar(
                select(func.count(AuditEvent.id)).where(
                    AuditEvent.record_id == record_id
                )
            )
            == 1
        )


def test_complete_reopen_archive(actor):
    task_id = _create(actor)
    with session_scope() as session:
        task_service.complete_task(session, actor, task_id)
        task_service.complete_task(session, actor, task_id)  # idempotente
    with session_scope() as session:
        task = session.get(Task, task_id)
        assert task.status == "done" and task.completed_at is not None
        assert task.version == 2
        task_service.reopen_task(session, actor, task_id)
        assert session.get(Task, task_id).status == "pending"
        task_service.archive_task(session, actor, task_id)
        assert session.get(Task, task_id).status == "archived"


def test_soft_delete_and_restore_keeps_uuid(actor):
    task_id = _create(actor, title="Excluir")
    with session_scope() as session:
        task_service.delete_task(session, actor, task_id)
    with session_scope() as session:
        _, total = task_service.query_tasks(session, TaskFilter())
        assert total == 0
        assert [t.id for t in task_service.trash(session)] == [task_id]
        task_service.restore_task(session, actor, task_id)
    with session_scope() as session:
        assert session.get(Task, task_id).deleted_at is None
        assert session.scalar(select(func.count(Task.id))) == 1


def test_duplicate_intentional_generates_new_uuid(actor):
    task_id = _create(actor, title="Original")
    with session_scope() as session:
        tag = catalog_service.create_item(session, actor, Tag, "Urgente", "#DC2626")
        task_service.set_task_tags(session, actor, task_id, [tag.id])
        task_service.add_subtask(session, actor, task_id, "Passo 1")
        copy = task_service.duplicate_task(session, actor, task_id)
        assert copy.id != task_id
        assert task_service.active_tag_ids(session, copy.id) == [tag.id]
        assert len(task_service.list_subtasks(session, copy.id)) == 1


def test_similar_warning(actor):
    _create(actor, title="Comprar leite e pão")
    with session_scope() as session:
        matches = task_service.find_similar_tasks(session, "comprar pão e leite")
        assert matches and matches[0].score >= 85
        assert not task_service.find_similar_tasks(session, "Estudar matemática")


def test_tags_idempotent(actor):
    task_id = _create(actor)
    with session_scope() as session:
        tag = catalog_service.create_item(session, actor, Tag, "Casa", "#16A34A")
        for _ in range(3):
            task_service.set_task_tags(session, actor, task_id, [tag.id])
        task_service.set_task_tags(session, actor, task_id, [])
        task_service.set_task_tags(session, actor, task_id, [tag.id])
        assert session.scalar(select(func.count(TaskTag.id))) == 1
        assert task_service.active_tag_ids(session, task_id) == [tag.id]


def test_validation(actor):
    with pytest.raises(ValidationError), session_scope() as session:
        task_service.create_task(session, actor, {"title": "  "})
    with pytest.raises(ValidationError), session_scope() as session:
        task_service.create_task(session, actor, {"title": "x", "due_time": "25:00"})
    with pytest.raises(ValidationError), session_scope() as session:
        task_service.create_task(session, actor, {"title": "x", "priority": "x"})


def test_catalog_unique_names(actor):
    with session_scope() as session:
        catalog_service.create_item(session, actor, Category, "Trabalho", "#2563EB")
    with pytest.raises(ValidationError), session_scope() as session:
        catalog_service.create_item(session, actor, Category, "trabalho", "#2563EB")


def test_audit_is_immutable(actor):
    _create(actor)
    with pytest.raises(DatabaseError), session_scope() as session:
        session.execute(text("UPDATE audit_events SET summary = 'x'"))
    with pytest.raises(DatabaseError), session_scope() as session:
        session.execute(text("DELETE FROM audit_events"))


def test_recurrence_generation_is_idempotent(actor):
    today = date.today()
    task_id = _create(actor, title="Academia", due_date=today.isoformat())
    with session_scope() as session:
        recurrence_service.set_recurrence(
            session,
            actor,
            task_id,
            {"frequency": "daily", "interval": 1, "start_date": today.isoformat()},
        )
    with session_scope() as session:
        first = session.scalar(select(func.count(Task.id)))
        for _ in range(5):
            assert recurrence_service.generate_occurrences(session, actor) == 0
        assert session.scalar(select(func.count(Task.id))) == first
        assert first == recurrence_service.GENERATION_HORIZON_DAYS + 1


def test_deleted_occurrence_is_not_recreated(actor):
    today = date.today()
    task_id = _create(actor, title="Ler", due_date=today.isoformat())
    with session_scope() as session:
        rule = recurrence_service.set_recurrence(
            session,
            actor,
            task_id,
            {"frequency": "weekly", "start_date": today.isoformat()},
        )
        from shared.business_rules.recurrence import occurrence_id

        next_id = occurrence_id(rule.id, today + timedelta(days=7))
        task_service.delete_task(session, actor, next_id)
        recurrence_service.generate_occurrences(session, actor)
        assert session.get(Task, next_id).deleted_at is not None
