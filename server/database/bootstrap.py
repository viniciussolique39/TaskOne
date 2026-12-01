"""Inicialização do banco: diretórios, migrações e dados técnicos mínimos.

Nenhum dado pessoal, tarefa fictícia ou credencial é criado (RN-006).
"""

from __future__ import annotations

import os
import sqlite3
from datetime import datetime
from pathlib import Path

from loguru import logger
from sqlalchemy import text

from server.core.config import get_settings
from server.database.migrate import alembic_config, upgrade_database
from server.database.session import get_engine, reset_engine_cache, session_scope
from server.services import auth_service

DB_SUFFIXES = ("", "-wal", "-shm")


def _known_revisions() -> set[str]:
    from alembic.script import ScriptDirectory

    script = ScriptDirectory.from_config(alembic_config())
    return {rev.revision for rev in script.walk_revisions()}


def is_foreign_database(path: Path) -> bool:
    """Banco existente que não foi criado por esta versão do TaskOne.

    Ocorre, por exemplo, com bancos de protótipos anteriores: possuem tabelas,
    mas não têm a tabela de versão do Alembic (ou têm uma revisão desconhecida).
    Aplicar as migrações sobre eles falharia ("table ... already exists").
    """
    if not path.exists() or path.stat().st_size == 0:
        return False
    connection = sqlite3.connect(path)
    try:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' "
                "AND name NOT LIKE 'sqlite_%'"
            )
        }
        if not tables:
            return False
        if "alembic_version" not in tables:
            return True
        revisions = {
            row[0]
            for row in connection.execute("SELECT version_num FROM alembic_version")
        }
    finally:
        connection.close()
    return not revisions <= _known_revisions()


def preserve_foreign_database(path: Path) -> Path:
    """Move o banco incompatível (e seus arquivos WAL/SHM) para ``backups/legado``.

    Nada é apagado (RN-007): o arquivo original fica intacto para consulta ou
    importação manual, e um banco novo é criado no lugar.
    """
    target_dir = get_settings().backups_dir / "legado"
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = target_dir / f"{path.stem}-legado-{stamp}{path.suffix}"
    for suffix in DB_SUFFIXES:
        source = Path(f"{path}{suffix}")
        if source.exists():
            os.replace(source, Path(f"{target}{suffix}"))
    logger.warning(
        "Banco de dados de outra versão encontrado e preservado em {}. "
        "Um banco novo foi criado.",
        target,
    )
    return target


def initialize_database() -> None:
    settings = get_settings()
    settings.ensure_directories()
    if is_foreign_database(settings.database_path):
        reset_engine_cache()  # libera conexões antes de mover o arquivo
        preserve_foreign_database(settings.database_path)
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
