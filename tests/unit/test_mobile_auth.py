import pytest

from mobile.database.connection import LocalDatabase
from mobile.services import auth
from mobile.services.store import LocalStore, StoreError
from shared.protocol import crypto


@pytest.fixture()
def db(tmp_path):
    database = LocalDatabase(tmp_path / "local.db")
    database.set_meta("device_id", "aparelho")
    database.set_meta("offline_verifier", crypto.make_offline_verifier("senha1234"))
    return database


def test_offline_login_and_lockout(db):
    auth.login(db, "senha1234")
    for _ in range(auth.MAX_ATTEMPTS):
        with pytest.raises(auth.LocalAuthError):
            auth.login(db, "errada")
    with pytest.raises(auth.LocalAuthError, match="Muitas tentativas"):
        auth.login(db, "senha1234")


def test_store_validation_and_idempotency(db):
    store = LocalStore(db, "aparelho")
    with pytest.raises(StoreError):
        store.create_task({"title": "   "})
    with pytest.raises(StoreError):
        store.create("users", {"name": "x"})
    task_id = store.create_task(
        {"title": "Uma vez"}, record_id="11111111-1111-1111-1111-111111111111"
    )
    store.create_task({"title": "Uma vez"}, record_id=task_id)
    assert db.scalar("SELECT COUNT(*) FROM tasks") == 1
    assert store.pending_count() == 1
    store.delete("tasks", task_id)
    store.restore("tasks", task_id)
    assert [
        o["type"] for o in db.query("SELECT type FROM sync_outbox ORDER BY seq")
    ] == ["upsert", "delete", "restore"]
    assert store.similar("uma vez", None, None)
