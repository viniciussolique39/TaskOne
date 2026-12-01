"""Inicialização sobre bancos existentes de outras versões."""

import sqlite3

from sqlalchemy import select

from server.core import config
from server.database import session as db_session
from server.database.bootstrap import initialize_database, is_foreign_database
from server.models import AuditEvent


def _prepare(tmp_path, monkeypatch):
    monkeypatch.setenv("TASKONE_DATA_DIR", str(tmp_path / "data"))
    config.get_settings.cache_clear()
    db_session.reset_engine_cache()
    settings = config.get_settings()
    settings.ensure_directories()
    return settings


def test_foreign_database_is_preserved_and_replaced(tmp_path, monkeypatch):
    settings = _prepare(tmp_path, monkeypatch)
    legacy = sqlite3.connect(settings.database_path)
    legacy.execute("CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT)")
    legacy.execute("INSERT INTO settings VALUES ('dado', 'antigo')")
    legacy.commit()
    legacy.close()
    assert is_foreign_database(settings.database_path)

    initialize_database()  # antes falhava com "table settings already exists"

    preserved = list((settings.backups_dir / "legado").glob("taskone-legado-*.db"))
    assert len(preserved) == 1
    copy = sqlite3.connect(preserved[0])
    assert copy.execute("SELECT value FROM settings").fetchone() == ("antigo",)
    copy.close()
    with db_session.session_scope() as session:
        session.scalars(select(AuditEvent)).all()  # banco novo funcional
    assert not is_foreign_database(settings.database_path)
    db_session.reset_engine_cache()
    config.get_settings.cache_clear()


def test_own_database_is_kept_on_restart(tmp_path, monkeypatch):
    settings = _prepare(tmp_path, monkeypatch)
    initialize_database()
    db_session.reset_engine_cache()
    initialize_database()
    assert not (settings.backups_dir / "legado").exists()
    db_session.reset_engine_cache()
    config.get_settings.cache_clear()


def test_port_in_use_detection():
    import socket

    from server.core.network import port_in_use

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen()
        port = busy.getsockname()[1]
        assert port_in_use(port, "127.0.0.1")
    assert not port_in_use(port, "127.0.0.1")
