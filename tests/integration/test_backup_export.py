import json
import zipfile

import pytest
from sqlalchemy import func, select

from server.core.exceptions import ValidationError
from server.database.session import session_scope
from server.models import AuditEvent, Task
from server.services import (
    attachment_service,
    backup_service,
    diagnostics_service,
    export_service,
    task_service,
)
from server.services.task_service import TaskFilter


def _task(actor, title="Tarefa"):
    with session_scope() as session:
        return task_service.create_task(
            session, actor, {"title": title, "due_date": "2026-12-01"}
        ).id


def test_backup_is_encrypted_and_verified(actor, data_dir):
    _task(actor, "Segredo pessoal")
    info = backup_service.create_backup(None, "manual", actor)
    raw = info.path.read_bytes()
    assert b"Segredo pessoal" not in raw
    with zipfile.ZipFile(info.path) as archive:
        manifest = json.loads(archive.read("manifest.json"))
    assert manifest["wrapped_key"] is not None
    assert backup_service.verify_file(info.path)


def test_restore_round_trip(actor, data_dir):
    task_id = _task(actor, "Antes do backup")
    info = backup_service.create_backup(None, "manual", actor)
    with session_scope() as session:
        task_service.delete_task(session, actor, task_id)
        task_service.create_task(session, actor, {"title": "Depois do backup"})
    safety = backup_service.restore_backup(info.path, actor)
    assert safety.path.exists()
    with session_scope() as session:
        titles = sorted(t.title for t in session.scalars(select(Task)))
        assert titles == ["Antes do backup"]
        assert session.get(Task, task_id).deleted_at is None
        restores = session.scalar(
            select(func.count(AuditEvent.id)).where(
                AuditEvent.operation == "backup_restore"
            )
        )
        assert restores == 1
        assert backup_service.sync_epoch(session) != "initial"


def test_tampered_backup_rejected(actor, data_dir):
    info = backup_service.create_backup(None, "manual", actor)
    data = bytearray(info.path.read_bytes())
    data[-200] ^= 0xFF
    info.path.write_bytes(bytes(data))
    with pytest.raises(ValidationError):
        backup_service.restore_backup(info.path, actor)


def test_backup_from_other_installation_requires_recovery_key(actor, account, data_dir):
    info = backup_service.create_backup(None, "manual", actor)
    backup_service._key_path().write_bytes(b"x" * 32)  # simula outra instalação
    with pytest.raises(ValidationError):
        backup_service.restore_backup(info.path, actor)
    assert backup_service.verify_file(info.path, account.recovery_key)


def test_exports(actor, data_dir):
    _task(actor, "=CMD()")
    with session_scope() as session:
        for name, exporter in export_service.EXPORTERS.items():
            result = exporter(session, TaskFilter(view="all"))
            assert result.content, name
        csv_text = export_service.to_csv(session, TaskFilter()).content.decode("utf-8")
        assert "'=CMD()" in csv_text  # proteção contra injeção de fórmula
        assert export_service.to_pdf(session, TaskFilter()).content.startswith(b"%PDF")
        assert (
            b"BEGIN:VCALENDAR" in export_service.to_ics(session, TaskFilter()).content
        )


def test_attachment_validation(actor, data_dir):
    task_id = _task(actor)
    with session_scope() as session:
        with pytest.raises(ValidationError):
            attachment_service.add_attachment(
                session, actor, task_id, "virus.exe", b"x"
            )
        attachment = attachment_service.add_attachment(
            session, actor, task_id, "../../etc/nota.txt", b"ola"
        )
        assert attachment.filename == "nota.txt"
        assert (
            attachment_service.storage_path(attachment.stored_name).parent
            == data_dir / "attachments"
        )
        _, content = attachment_service.read_attachment(session, attachment.id)
        assert content == b"ola"


def test_diagnostics_report_is_sanitized(actor, data_dir):
    _task(actor, "Consulta médica sigilosa")
    with session_scope() as session:
        report = diagnostics_service.sanitized_report(session).decode()
        assert "sigilosa" not in report
        assert json.loads(report)["database_integrity"] == "ok"
