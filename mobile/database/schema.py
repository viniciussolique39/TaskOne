"""Esquema SQLite local do aplicativo (banco independente do servidor).

As tabelas de negócio espelham os campos sincronizáveis definidos em
``shared.protocol.sync``. A fila ``sync_outbox`` é persistente: sobrevive ao
fechamento do aplicativo e à reinicialização do aparelho.
"""

from __future__ import annotations

from shared.protocol.sync import SYNC_FIELDS

SCHEMA_VERSION = 1

TECHNICAL_COLUMNS = (
    "id TEXT PRIMARY KEY",
    "version INTEGER NOT NULL DEFAULT 0",
    "created_at TEXT NOT NULL",
    "updated_at TEXT NOT NULL",
    "deleted_at TEXT",
    "origin_device_id TEXT",
)

COLUMN_TYPES: dict[str, str] = {
    "is_favorite": "INTEGER NOT NULL DEFAULT 0",
    "in_inbox": "INTEGER NOT NULL DEFAULT 0",
    "done": "INTEGER NOT NULL DEFAULT 0",
    "position": "INTEGER NOT NULL DEFAULT 0",
    "interval": "INTEGER NOT NULL DEFAULT 1",
    "count": "INTEGER",
    "planned_minutes": "INTEGER",
    "elapsed_seconds": "INTEGER NOT NULL DEFAULT 0",
}

EXTRA_TABLES = (
    """
    CREATE TABLE IF NOT EXISTS sync_outbox (
        seq INTEGER PRIMARY KEY AUTOINCREMENT,
        op_id TEXT NOT NULL UNIQUE,
        entity TEXT NOT NULL,
        record_id TEXT NOT NULL,
        type TEXT NOT NULL,
        changes TEXT NOT NULL,
        base TEXT NOT NULL,
        created_at TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending',
        attempts INTEGER NOT NULL DEFAULT 0,
        error TEXT
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_outbox_status ON sync_outbox (status, seq)",
    """
    CREATE TABLE IF NOT EXISTS meta (
        key TEXT PRIMARY KEY,
        value TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS audit_local (
        id TEXT PRIMARY KEY,
        entity TEXT NOT NULL,
        record_id TEXT,
        operation TEXT NOT NULL,
        summary TEXT,
        created_at TEXT NOT NULL,
        sync_status TEXT NOT NULL DEFAULT 'pending'
    )
    """,
    """
    CREATE TRIGGER IF NOT EXISTS audit_local_no_update BEFORE UPDATE OF
        id, entity, record_id, operation, summary, created_at ON audit_local
    BEGIN SELECT RAISE(ABORT, 'Histórico imutável'); END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS audit_local_no_delete BEFORE DELETE ON audit_local
    BEGIN SELECT RAISE(ABORT, 'Histórico imutável'); END
    """,
    "CREATE INDEX IF NOT EXISTS ix_tasks_due ON tasks (due_date)",
    """
    CREATE UNIQUE INDEX IF NOT EXISTS uq_tasks_occurrence
        ON tasks (recurrence_rule_id, occurrence_date)
        WHERE recurrence_rule_id IS NOT NULL
    """,
    "CREATE UNIQUE INDEX IF NOT EXISTS uq_task_tags_pair ON task_tags (task_id, tag_id)",
    """
    CREATE TABLE IF NOT EXISTS notified (
        reminder_id TEXT PRIMARY KEY,
        notified_at TEXT NOT NULL
    )
    """,
)


def entity_ddl(entity: str) -> str:
    columns = list(TECHNICAL_COLUMNS)
    for name in SYNC_FIELDS[entity]:
        columns.append(f'"{name}" {COLUMN_TYPES.get(name, "TEXT")}')
    body = ",\n    ".join(columns)
    return f"CREATE TABLE IF NOT EXISTS {entity} (\n    {body}\n)"


def all_statements() -> list[str]:
    return [entity_ddl(entity) for entity in SYNC_FIELDS] + list(EXTRA_TABLES)
