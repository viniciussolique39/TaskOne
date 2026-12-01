import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from server.app import create_api_app
from server.database.session import session_scope
from server.models import AuditEvent, SyncConflict, Task
from server.services import task_service
from server.synchronization import device_service, sync_service
from tests.synchronization.helpers import FakeDevice, upsert


@pytest.fixture()
def device(actor):
    client = TestClient(create_api_app())
    return FakeDevice(client, actor)


def _count(model) -> int:
    with session_scope() as session:
        return session.scalar(select(func.count(model.id)))


def test_same_operation_sent_100_times(device):
    record_id = str(uuid.uuid4())
    op = upsert(
        "tasks",
        record_id,
        {"title": "Offline", "priority": "medium", "status": "pending"},
    )
    for _ in range(100):
        status, body = device.push([op])
        assert status == 200
        assert body["results"][0]["status"] == "applied"
    assert _count(Task) == 1
    with session_scope() as session:
        events = session.scalar(
            select(func.count(AuditEvent.id)).where(AuditEvent.record_id == record_id)
        )
    assert events == 1


def test_create_with_same_uuid_different_ops_never_duplicates(device):
    record_id = str(uuid.uuid4())
    for _ in range(5):
        device.push(
            [upsert("tasks", record_id, {"title": "Mesma", "status": "pending"})]
        )
    assert _count(Task) == 1


def test_field_level_merge_and_conflict(device, actor):
    record_id = str(uuid.uuid4())
    device.push(
        [
            upsert(
                "tasks",
                record_id,
                {"title": "Base", "priority": "low", "status": "pending"},
            )
        ]
    )
    with session_scope() as session:
        task_service.update_task(
            session, actor, record_id, {"priority": "high", "title": "Servidor"}
        )
    # Celular altera campo independente (description) e um conflitante (title).
    status, body = device.push(
        [
            upsert(
                "tasks",
                record_id,
                {"description": "Detalhes", "title": "Celular"},
                base={"description": None, "title": "Base"},
            )
        ]
    )
    result = body["results"][0]
    assert result["status"] == "conflict" and result["conflicts"] == ["title"]
    with session_scope() as session:
        task = session.get(Task, record_id)
        assert task.title == "Servidor"  # nada sobrescrito silenciosamente
        assert task.description == "Detalhes"  # alteração independente conciliada
        assert task.priority == "high"
        conflict = session.scalar(select(SyncConflict))
        sync_service.resolve_conflict(session, actor, conflict.id, "client")
    with session_scope() as session:
        assert session.get(Task, record_id).title == "Celular"
        assert not sync_service.open_conflicts(session)


def test_offline_delete_and_no_resurrection(device, actor):
    record_id = str(uuid.uuid4())
    device.push([upsert("tasks", record_id, {"title": "Apagar", "status": "pending"})])
    delete_op = {
        "op_id": str(uuid.uuid4()),
        "entity": "tasks",
        "record_id": record_id,
        "type": "delete",
    }
    device.push([delete_op])
    device.push([delete_op])
    # Cópia antiga envia atualização: não deve restaurar o registro.
    device.push([upsert("tasks", record_id, {"notes": "velho"}, base={"notes": None})])
    with session_scope() as session:
        assert session.get(Task, record_id).deleted_at is not None
    restore = {
        "op_id": str(uuid.uuid4()),
        "entity": "tasks",
        "record_id": record_id,
        "type": "restore",
    }
    device.push([restore])
    with session_scope() as session:
        task = session.get(Task, record_id)
        assert task.deleted_at is None and task.id == record_id


def test_pull_incremental(device, actor):
    with session_scope() as session:
        for index in range(3):
            task_service.create_task(session, actor, {"title": f"T{index}"})
    status, first = device.pull(0)
    assert status == 200
    titles = [c["record"]["title"] for c in first["changes"] if c["entity"] == "tasks"]
    assert sorted(titles) == ["T0", "T1", "T2"]
    status, second = device.pull(first["next_seq"])
    assert second["changes"] == []


def test_replay_is_rejected(device):
    from shared.protocol import crypto

    envelope = crypto.seal_sync_request(
        device.secret, device.device_id, "POST", "/api/sync/pull", {"since": 0}
    )
    assert device.call("/api/sync/pull", {}, envelope)[0] == 200
    assert device.call("/api/sync/pull", {}, envelope)[0] == 401


def test_tampered_request_rejected(device):
    from shared.protocol import crypto

    envelope = crypto.seal_sync_request(
        device.secret, device.device_id, "POST", "/api/sync/pull", {"since": 0}
    )
    # Reaproveitar envelope de pull em outra rota invalida a autenticação (AAD).
    assert device.call("/api/sync/push", {}, envelope)[0] == 401
    envelope = crypto.seal_sync_request(
        device.secret, device.device_id, "POST", "/api/sync/pull", {"since": 0}
    )
    envelope["ciphertext"] = envelope["ciphertext"][:-4] + "AAAA"
    assert device.call("/api/sync/pull", {}, envelope)[0] == 401


def test_revoked_device_is_blocked(device, actor):
    with session_scope() as session:
        device_service.revoke_device(session, actor, device.device_id)
    status, _ = device.pull(0)
    assert status == 401


def test_invalid_operations_rejected(device):
    record_id = str(uuid.uuid4())
    status, body = device.push(
        [
            upsert("tasks", record_id, {"title": "x", "password_hash": "x"}),
            upsert("users", record_id, {"name": "x"}),
            upsert("tasks", "nao-uuid", {"title": "x"}),
            upsert("tasks", record_id, {"title": "x", "priority": "invalida"}),
        ]
    )
    assert [r["status"] for r in body["results"]] == ["rejected"] * 4
    assert _count(Task) == 0


def test_pairing_with_wrong_code_fails(actor):
    from shared.protocol import crypto

    client = TestClient(create_api_app())
    info = client.get("/api/server-info").json()
    pairing = crypto.PairingClient(crypto.b64d(info["public_key"]), "ERRADO00")
    envelope = pairing.seal_request(
        {"username": "teste", "password": "x", "protocol": 1}
    )
    assert client.post("/api/pairing", json=envelope).status_code == 401
