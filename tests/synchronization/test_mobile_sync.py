"""Sincronização ponta a ponta: aplicativo (banco local) <-> servidor."""

import sqlite3
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from mobile.database.connection import LocalDatabase
from mobile.services.store import LocalStore
from mobile.synchronization.client import SyncClient, SyncError, pair, parse_qr
from server.app import create_api_app
from server.database.session import session_scope
from server.models import AuditEvent, SyncConflict, Task
from server.services import task_service
from server.synchronization import device_service
from shared.protocol import crypto
from tests.conftest import TEST_PASSWORD

URL = "http://testserver"


@pytest.fixture()
def phone(actor, tmp_path):
    client = TestClient(create_api_app())
    with session_scope() as session:
        offer = device_service.create_pairing_code(session, actor, URL)
    qr = parse_qr(offer.qr_payload)
    db = LocalDatabase(tmp_path / "phone.db")
    pair(
        db,
        client,
        qr["url"],
        qr["code"],
        "teste",
        TEST_PASSWORD,
        "Celular",
        expected_public_key=qr["pk"],
    )
    return db, client


def _server_count(model=Task) -> int:
    with session_scope() as session:
        return session.scalar(
            select(func.count(model.id)).where(model.deleted_at.is_(None))
        )


def test_offline_login_verifier(phone):
    db, _ = phone
    verifier = db.get_meta("offline_verifier")
    assert crypto.check_offline_verifier(TEST_PASSWORD, verifier)
    assert not crypto.check_offline_verifier("errada", verifier)
    assert TEST_PASSWORD not in verifier


def test_offline_changes_are_queued_and_synced(phone):
    db, client = phone
    store = LocalStore(db, db.get_meta("device_id"))
    task_id = store.create_task(
        {"title": "Criada offline", "due_date": date.today().isoformat()}
    )
    store.update("tasks", task_id, {"priority": "high"})
    store.complete_task(task_id)
    assert store.pending_count() == 3
    report = SyncClient(db, client).synchronize()
    assert report.sent == 3 and report.rejected == 0
    assert store.pending_count() == 0
    with session_scope() as session:
        task = session.get(Task, task_id)
        assert task.status == "done" and task.priority == "high"
        origins = {
            e.origin
            for e in session.scalars(
                select(AuditEvent).where(AuditEvent.record_id == task_id)
            )
        }
        assert origins == {"apk"}


def test_queue_survives_app_restart(phone, tmp_path):
    db, client = phone
    LocalStore(db, db.get_meta("device_id")).create_task({"title": "Antes de fechar"})
    db.close()
    reopened = LocalDatabase(tmp_path / "phone.db")
    assert LocalStore(reopened).pending_count() == 1
    SyncClient(reopened, client).synchronize()
    assert _server_count() == 1


def test_interrupted_push_is_retried_without_duplicates(phone):
    db, client = phone
    store = LocalStore(db, db.get_meta("device_id"))
    store.create_task({"title": "Rede instável"})

    class DropResponse:
        """Servidor processa, mas a resposta se perde no caminho."""

        def __init__(self, inner):
            self.inner = inner
            self.dropped = False

        def get(self, url, **kwargs):
            return self.inner.get(url, **kwargs)

        def post(self, url, **kwargs):
            response = self.inner.post(url, **kwargs)
            if url.endswith("/push") and not self.dropped:
                self.dropped = True
                import httpx

                raise httpx.ReadError("conexão interrompida")
            return response

    with pytest.raises(SyncError):
        SyncClient(db, DropResponse(client)).synchronize()
    assert store.pending_count() == 1  # nada removido sem confirmação
    for _ in range(3):
        SyncClient(db, client).synchronize()
    assert _server_count() == 1
    with session_scope() as session:
        assert (
            session.scalar(
                select(func.count(AuditEvent.id)).where(
                    AuditEvent.operation == "create", AuditEvent.entity == "tasks"
                )
            )
            == 1
        )


def test_bidirectional_and_conflict(phone, actor):
    db, client = phone
    store = LocalStore(db, db.get_meta("device_id"))
    with session_scope() as session:
        task_id = task_service.create_task(session, actor, {"title": "Do servidor"}).id
    SyncClient(db, client).synchronize()
    assert store.get("tasks", task_id)["title"] == "Do servidor"
    # Edição simultânea: mesmo campo (conflito) e campos diferentes (conciliação).
    with session_scope() as session:
        task_service.update_task(
            session, actor, task_id, {"title": "Título WEB", "priority": "urgent"}
        )
    store.update(
        "tasks", task_id, {"title": "Título celular", "notes": "nota do celular"}
    )
    report = SyncClient(db, client).synchronize()
    assert report.conflicts == 1
    with session_scope() as session:
        task = session.get(Task, task_id)
        assert task.title == "Título WEB"
        assert task.notes == "nota do celular"
        assert task.priority == "urgent"
        assert session.scalar(select(func.count(SyncConflict.id))) == 1
    local = store.get("tasks", task_id)
    assert local["title"] == "Título WEB" and local["priority"] == "urgent"


def test_offline_delete_propagates_and_is_not_resurrected(phone, actor):
    db, client = phone
    store = LocalStore(db, db.get_meta("device_id"))
    with session_scope() as session:
        task_id = task_service.create_task(
            session, actor, {"title": "Excluir offline"}
        ).id
    SyncClient(db, client).synchronize()
    store.delete("tasks", task_id)
    SyncClient(db, client).synchronize()
    with session_scope() as session:
        assert session.get(Task, task_id).deleted_at is not None
        task_service.restore_task(session, actor, task_id)
    SyncClient(db, client).synchronize()
    assert store.get("tasks", task_id)["deleted_at"] is None


def test_recurrence_generated_on_both_sides_without_duplicates(phone, actor):
    from server.services import recurrence_service

    db, client = phone
    today = date.today().isoformat()
    with session_scope() as session:
        task_id = task_service.create_task(
            session, actor, {"title": "Hábito", "due_date": today}
        ).id
        recurrence_service.set_recurrence(
            session, actor, task_id, {"frequency": "daily", "start_date": today}
        )
        expected = session.scalar(select(func.count(Task.id)))
    client_sync = SyncClient(db, client)
    client_sync.synchronize()
    store = LocalStore(db, db.get_meta("device_id"))
    assert store.generate_occurrences() == 0
    client_sync.synchronize()
    assert _server_count() == expected
    local = db.scalar("SELECT COUNT(*) FROM tasks")
    assert local == expected


def test_revoked_device_keeps_local_data(phone, actor):
    db, client = phone
    LocalStore(db, db.get_meta("device_id")).create_task({"title": "Local"})
    with session_scope() as session:
        device_service.revoke_device(session, actor, db.get_meta("device_id"))
    with pytest.raises(SyncError):
        SyncClient(db, client).synchronize()
    assert db.scalar("SELECT COUNT(*) FROM tasks") == 1
    assert LocalStore(db).pending_count() == 1


def test_wrong_fingerprint_aborts_pairing(actor, tmp_path):
    client = TestClient(create_api_app())
    with session_scope() as session:
        offer = device_service.create_pairing_code(session, actor, URL)
    db = LocalDatabase(tmp_path / "x.db")
    fake = crypto.b64e(crypto.public_key_bytes(crypto.generate_private_key()))
    with pytest.raises(SyncError):
        pair(
            db,
            client,
            URL,
            offer.code,
            "teste",
            TEST_PASSWORD,
            "Celular",
            expected_public_key=fake,
        )


def test_local_audit_is_immutable(phone):
    db, _ = phone
    LocalStore(db).create_task({"title": "x"})
    with pytest.raises(sqlite3.DatabaseError):
        db.connection.execute("DELETE FROM audit_local")
