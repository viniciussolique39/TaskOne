"""Ambiente do Alembic (migrações versionadas do banco do servidor)."""

from __future__ import annotations

from alembic import context
from sqlalchemy import Connection

from server.models import Base

target_metadata = Base.metadata


def _run(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        render_as_batch=True,  # ALTER TABLE seguro no SQLite
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connection = context.config.attributes.get("connection")
    if connection is not None:
        _run(connection)
        return
    from server.database.session import get_engine

    with get_engine().connect() as new_connection:
        _run(new_connection)


if context.is_offline_mode():
    raise RuntimeError("O TaskOne não utiliza migrações em modo offline.")
run_migrations_online()
