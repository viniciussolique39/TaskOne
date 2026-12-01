"""Testes de segurança: segredos, logs, agente local e injeções."""

import logging

from fastapi.testclient import TestClient
from sqlalchemy import select, text

from server.app import create_api_app
from server.core.config import get_settings
from server.database.session import session_scope
from server.models import AuditEvent, Task, User
from server.services import auth_service, task_service
from server.services.task_service import TaskFilter
from tests.conftest import TEST_PASSWORD


def test_no_secrets_in_audit(account):
    with session_scope() as session:
        auth_service.login(session, "teste", TEST_PASSWORD)
        dump = " ".join(
            f"{e.before} {e.after} {e.summary}"
            for e in session.scalars(select(AuditEvent))
        )
        user = session.scalar(select(User))
    assert TEST_PASSWORD not in dump
    assert user.password_hash not in dump
    assert account.recovery_key not in dump


def test_sql_injection_in_search_is_inert(actor):
    with session_scope() as session:
        task_service.create_task(session, actor, {"title": "Normal"})
        tasks, _ = task_service.query_tasks(
            session, TaskFilter(search="'; DROP TABLE tasks; --")
        )
        assert tasks == []
        assert session.execute(text("SELECT COUNT(*) FROM tasks")).scalar() == 1


def test_script_tags_are_stored_as_plain_text(actor):
    payload = "<script>alert(1)</script>"
    with session_scope() as session:
        task = task_service.create_task(session, actor, {"title": payload})
        assert (
            session.get(Task, task.id).title == payload
        )  # exibido como texto (ui.label)


def test_agent_endpoint_requires_token(data_dir):
    client = TestClient(create_api_app())
    assert client.post("/api/agent/due-reminders").status_code == 403
    bad = client.post("/api/agent/due-reminders", headers={"X-TaskOne-Agent": "errado"})
    assert bad.status_code == 403


def test_agent_endpoint_rejects_non_localhost(data_dir):
    token = (get_settings().data_dir / "config" / "agent.token").read_text().strip()
    client = TestClient(create_api_app(), client=("192.168.0.50", 5000))
    response = client.post(
        "/api/agent/due-reminders", headers={"X-TaskOne-Agent": token}
    )
    assert response.status_code == 403
    local = TestClient(create_api_app(), client=("127.0.0.1", 5000))
    assert (
        local.post(
            "/api/agent/due-reminders", headers={"X-TaskOne-Agent": token}
        ).status_code
        == 200
    )


def test_log_sanitizer_masks_secrets():
    from server.core.logging import _SECRET_PATTERN

    message = 'login password="segredo123" token=abc'
    masked = _SECRET_PATTERN.sub(r"\1\2\3***", message)
    assert "segredo123" not in masked and "abc" not in masked


def test_security_dir_permissions(data_dir):
    import os
    import stat

    if os.name == "posix":
        mode = stat.S_IMODE(os.stat(get_settings().security_dir).st_mode)
        assert mode == 0o700


def test_api_docs_not_exposed(data_dir):
    client = TestClient(create_api_app())
    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 404
    logging.getLogger().info("ok")


def test_no_sensitive_files_tracked():
    """Garante que bancos, chaves e sessões locais nunca são versionados."""
    import subprocess
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    tracked = subprocess.run(  # noqa: S603
        ["git", "ls-files"],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,  # noqa: S607
    ).stdout.splitlines()
    forbidden = (".db", ".key", ".pem", ".jks", ".keystore", ".t1bak", ".env")
    assert not [f for f in tracked if f.endswith(forbidden)]
    assert not [f for f in tracked if f.startswith((".nicegui/", "data/", "backups/"))]
