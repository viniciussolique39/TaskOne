"""Inicialização do banco: diretórios, migrações e dados técnicos mínimos.

Nenhum dado pessoal, tarefa fictícia ou credencial é criado (RN-006).
"""

from __future__ import annotations

from sqlalchemy import text

from server.core.config import get_settings
from server.database.migrate import upgrade_database
from server.database.session import get_engine, session_scope
from server.services import auth_service


def initialize_database() -> None:
    get_settings().ensure_directories()
    engine = get_engine()
    upgrade_database(engine)
    with session_scope() as session:
        auth_service.server_device(session)
    ensure_agent_token()


def ensure_agent_token() -> None:
    """Token local do agente de notificações (lido apenas em localhost)."""
    import secrets

    path = get_settings().data_dir / "config" / "agent.token"
    if not path.exists():
        path.write_text(secrets.token_urlsafe(32), encoding="utf-8")


def integrity_check() -> str:
    with get_engine().connect() as connection:
        return str(connection.execute(text("PRAGMA integrity_check")).scalar())
