"""Repositório local: CRUD offline com fila de sincronização (Outbox Pattern).

Cada alteração local é gravada na mesma transação que:

1. altera o registro de negócio;
2. enfileira a operação em ``sync_outbox`` com ``op_id`` (UUID) próprio;
3. registra o evento em ``audit_local``.

Assim, nenhuma alteração fica sem operação correspondente, e nenhuma
operação é perdida se o aplicativo for encerrado.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

from mobile.database.connection import LocalDatabase
from shared.business_rules.duplicates import Candidate, SimilarMatch, find_similar
from shared.business_rules.recurrence import (
    RecurrenceSpec,
    occurrence_id,
    occurrences_between,
)
from shared.constants import PRIORITY_ORDER, TITLE_MAX_LENGTH, Priority, TaskStatus
from shared.protocol.sync import OP_DELETE, OP_RESTORE, OP_UPSERT, SYNC_FIELDS

TASK_TAG_NAMESPACE = uuid.UUID("0b8e5f1a-3c47-4d6e-9f02-6a1d2c3b4e5f")
OPEN = (TaskStatus.PENDING, TaskStatus.IN_PROGRESS)
RECURRENCE_HORIZON_DAYS = 30


class StoreError(Exception):
    """Erro de validação apresentável ao usuário."""


def now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _normalize(entity: str, values: dict[str, Any]) -> dict[str, Any]:
    allowed = set(SYNC_FIELDS[entity])
    unknown = set(values) - allowed
    if unknown:
        raise StoreError(f"Campos inválidos: {', '.join(sorted(unknown))}")
    clean = dict(values)
    for key in ("is_favorite", "in_inbox", "done"):
        if key in clean:
            clean[key] = bool(clean[key])
    if "title" in clean:
        title = (clean["title"] or "").strip()
        if not title:
            raise StoreError("Informe o título.")
        if len(title) > TITLE_MAX_LENGTH:
            raise StoreError(f"O título deve ter até {TITLE_MAX_LENGTH} caracteres.")
        clean["title"] = title
    if "priority" in clean and clean["priority"] not in {p.value for p in Priority}:
        raise StoreError("Prioridade inválida.")
    return clean


def _to_db(value: Any) -> Any:
    if isinstance(value, bool):
        return int(value)
    return value


def _row_dict(entity: str, row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    for key in ("is_favorite", "in_inbox", "done"):
        if key in data and data[key] is not None:
            data[key] = bool(data[key])
    return data


def _check_entity(entity: str) -> None:
    """Somente nomes de tabela da lista fixa entram em SQL dinâmico."""
    if entity not in SYNC_FIELDS:
        raise StoreError("Entidade inválida.")


class LocalStore:
    def __init__(self, db: LocalDatabase, device_id: str | None = None) -> None:
        self.db = db
        self.device_id = device_id

    # ------------------------------------------------------------------
    # Núcleo genérico
    # ------------------------------------------------------------------

    def get(self, entity: str, record_id: str) -> dict[str, Any] | None:
        _check_entity(entity)
        rows = self.db.query(f"SELECT * FROM {entity} WHERE id = ?", (record_id,))  # noqa: S608  # nosec B608
        return _row_dict(entity, rows[0]) if rows else None

    def _enqueue(
        self,
        cursor: sqlite3.Cursor,
        entity: str,
        record_id: str,
        op_type: str,
        changes: dict[str, Any],
        base: dict[str, Any],
        summary: str,
        operation: str,
    ) -> str:
        op_id = str(uuid.uuid4())
        created = now_iso()
        cursor.execute(
            "INSERT INTO sync_outbox (op_id, entity, record_id, type, changes, base, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                op_id,
                entity,
                record_id,
                op_type,
                json.dumps(changes),
                json.dumps(base),
                created,
            ),
        )
        cursor.execute(
            "INSERT INTO audit_local (id, entity, record_id, operation, summary, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (op_id, entity, record_id, operation, summary[:255], created),
        )
        return op_id

    def create(
        self,
        entity: str,
        values: dict[str, Any],
        record_id: str | None = None,
        summary: str = "",
        cursor: sqlite3.Cursor | None = None,
    ) -> str:
        """Cria registro. UUID repetido não gera duplicidade (idempotente)."""
        record_id = record_id or str(uuid.uuid4())
        if self.get(entity, record_id) is not None:
            return record_id
        clean = _normalize(entity, values)
        stamp = now_iso()
        columns = [
            "id",
            "version",
            "created_at",
            "updated_at",
            "origin_device_id",
            *clean,
        ]
        params = [
            record_id,
            0,
            stamp,
            stamp,
            self.device_id,
            *(_to_db(v) for v in clean.values()),
        ]
        placeholders = ", ".join("?" for _ in columns)
        quoted = ", ".join(f'"{c}"' for c in columns)

        def run(cur: sqlite3.Cursor) -> None:
            # Nome da entidade vem da lista fixa SYNC_FIELDS; valores parametrizados.
            sql = f"INSERT INTO {entity} ({quoted}) VALUES ({placeholders})"  # noqa: S608  # nosec B608
            cur.execute(sql, params)
            self._enqueue(
                cur,
                entity,
                record_id,
                OP_UPSERT,
                clean,
                {},
                summary or str(clean.get("title") or clean.get("name") or ""),
                "create",
            )

        if cursor is not None:
            run(cursor)
        else:
            with self.db.transaction() as own:
                run(own)
        return record_id

    def update(
        self,
        entity: str,
        record_id: str,
        changes: dict[str, Any],
        operation: str = "update",
        cursor: sqlite3.Cursor | None = None,
    ) -> None:
        current = self.get(entity, record_id)
        if current is None:
            raise StoreError("Registro não encontrado.")
        clean = _normalize(entity, changes)
        effective = {k: v for k, v in clean.items() if current.get(k) != v}
        if not effective:
            return
        base = {k: current.get(k) for k in effective}
        assignments = ", ".join(f'"{k}" = ?' for k in effective)
        params = [*(_to_db(v) for v in effective.values()), now_iso(), record_id]

        def run(cur: sqlite3.Cursor) -> None:
            sql = f"UPDATE {entity} SET {assignments}, updated_at = ? WHERE id = ?"  # noqa: S608  # nosec B608
            cur.execute(sql, params)
            self._enqueue(
                cur,
                entity,
                record_id,
                OP_UPSERT,
                effective,
                base,
                str(current.get("title") or current.get("name") or ""),
                operation,
            )

        if cursor is not None:
            run(cursor)
        else:
            with self.db.transaction() as own:
                run(own)

    def delete(self, entity: str, record_id: str) -> None:
        current = self.get(entity, record_id)
        if current is None or current.get("deleted_at"):
            return
        with self.db.transaction() as cursor:
            cursor.execute(
                f"UPDATE {entity} SET deleted_at = ?, updated_at = ? WHERE id = ?",  # noqa: S608  # nosec B608
                (now_iso(), now_iso(), record_id),
            )
            self._enqueue(
                cursor,
                entity,
                record_id,
                OP_DELETE,
                {},
                {},
                str(current.get("title") or current.get("name") or ""),
                "delete",
            )

    def restore(self, entity: str, record_id: str) -> None:
        current = self.get(entity, record_id)
        if current is None or not current.get("deleted_at"):
            return
        with self.db.transaction() as cursor:
            cursor.execute(
                f"UPDATE {entity} SET deleted_at = NULL, updated_at = ? WHERE id = ?",  # noqa: S608  # nosec B608
                (now_iso(), record_id),
            )
            self._enqueue(
                cursor,
                entity,
                record_id,
                OP_RESTORE,
                {},
                {},
                str(current.get("title") or current.get("name") or ""),
                "restore",
            )

    # ------------------------------------------------------------------
    # Tarefas
    # ------------------------------------------------------------------

    def create_task(self, values: dict[str, Any], record_id: str | None = None) -> str:
        data = {"priority": Priority.MEDIUM, "status": TaskStatus.PENDING, **values}
        if not any(data.get(k) for k in ("project_id", "category_id", "due_date")):
            data.setdefault("in_inbox", True)
        return self.create("tasks", data, record_id)

    def complete_task(self, task_id: str) -> None:
        self.update(
            "tasks",
            task_id,
            {"status": TaskStatus.DONE, "completed_at": now_iso(), "in_inbox": False},
            operation="complete",
        )

    def reopen_task(self, task_id: str) -> None:
        self.update(
            "tasks",
            task_id,
            {"status": TaskStatus.PENDING, "completed_at": None},
            operation="reopen",
        )

    def move_task(self, task_id: str, status: str) -> None:
        changes: dict[str, Any] = {"status": status}
        changes["completed_at"] = now_iso() if status == TaskStatus.DONE else None
        self.update("tasks", task_id, changes, operation="move")

    def tasks(
        self,
        view: str = "all",
        search: str | None = None,
        today: date | None = None,
        limit: int = 300,
    ) -> list[dict[str, Any]]:
        reference = (today or date.today()).isoformat()
        where = ["deleted_at IS NULL"]
        params: list[Any] = []
        open_sql = "status IN ('pending', 'in_progress')"
        if view == "today":
            where += ["due_date = ?", open_sql]
            params.append(reference)
        elif view == "overdue":
            where += ["due_date < ?", open_sql]
            params.append(reference)
        elif view == "upcoming":
            limit_day = ((today or date.today()) + timedelta(days=7)).isoformat()
            where += ["due_date > ?", "due_date <= ?", open_sql]
            params += [reference, limit_day]
        elif view == "inbox":
            where += ["in_inbox = 1", open_sql]
        elif view == "completed":
            where.append("status = 'done'")
        elif view == "open":
            where.append(open_sql)
        else:
            where.append("status != 'archived'")
        if search:
            where.append("(title LIKE ? OR description LIKE ?)")
            params += [f"%{search}%", f"%{search}%"]
        sql = f"SELECT * FROM tasks WHERE {' AND '.join(where)} LIMIT ?"  # noqa: S608  # nosec B608
        rows = [_row_dict("tasks", r) for r in self.db.query(sql, (*params, limit))]
        rows.sort(
            key=lambda t: (
                t["due_date"] is None,
                t["due_date"] or "",
                t["due_time"] or "",
                PRIORITY_ORDER.get(t["priority"], 9),
            )
        )
        if view == "completed":
            rows.sort(key=lambda t: t.get("completed_at") or "", reverse=True)
        return rows

    def tasks_between(self, start: str, end: str) -> list[dict[str, Any]]:
        rows = self.db.query(
            "SELECT * FROM tasks WHERE deleted_at IS NULL AND status != 'archived' "
            "AND due_date BETWEEN ? AND ? ORDER BY due_date, due_time",
            (start, end),
        )
        return [_row_dict("tasks", r) for r in rows]

    def similar(
        self, title: str, due_date: str | None, project_id: str | None
    ) -> list[SimilarMatch]:
        rows = self.tasks("open", limit=2000)
        candidates = [
            Candidate(
                t["id"],
                t["title"],
                t["due_date"],
                t["due_time"],
                t["project_id"],
                t["category_id"],
            )
            for t in rows
        ]
        return find_similar(title, due_date, project_id, None, candidates)

    def trash(self) -> list[dict[str, Any]]:
        rows = self.db.query(
            "SELECT * FROM tasks WHERE deleted_at IS NOT NULL ORDER BY deleted_at DESC"
        )
        return [_row_dict("tasks", r) for r in rows]

    def subtasks(self, task_id: str) -> list[dict[str, Any]]:
        rows = self.db.query(
            "SELECT * FROM subtasks WHERE task_id = ? AND deleted_at IS NULL ORDER BY position",
            (task_id,),
        )
        return [_row_dict("subtasks", r) for r in rows]

    def projects(self) -> list[dict[str, Any]]:
        rows = self.db.query(
            "SELECT * FROM projects WHERE deleted_at IS NULL AND archived_at IS NULL ORDER BY name"
        )
        return [dict(r) for r in rows]

    def categories(self) -> list[dict[str, Any]]:
        return [
            dict(r)
            for r in self.db.query(
                "SELECT * FROM categories WHERE deleted_at IS NULL ORDER BY name"
            )
        ]

    def task_tag_id(self, task_id: str, tag_id: str) -> str:
        return str(uuid.uuid5(TASK_TAG_NAMESPACE, f"{task_id}:{tag_id}"))

    # ------------------------------------------------------------------
    # Recorrência (mesmos UUIDs determinísticos do servidor)
    # ------------------------------------------------------------------

    def generate_occurrences(self, today: date | None = None) -> int:
        reference = today or date.today()
        horizon = reference + timedelta(days=RECURRENCE_HORIZON_DAYS)
        created = 0
        for rule in self.db.query(
            "SELECT * FROM recurrence_rules WHERE deleted_at IS NULL"
        ):
            template = self.get("tasks", rule["task_id"])
            if template is None or template.get("deleted_at"):
                continue
            spec = RecurrenceSpec(
                rule["frequency"],
                int(rule["interval"] or 1),
                date.fromisoformat(rule["start_date"]),
                date.fromisoformat(rule["end_date"]) if rule["end_date"] else None,
                rule["count"],
                tuple(int(x) for x in rule["weekdays"].split(","))
                if rule["weekdays"]
                else (),
            )
            for day in occurrences_between(spec, reference, horizon):
                iso = day.isoformat()
                if iso == template.get("occurrence_date"):
                    continue
                exists = self.db.scalar(
                    "SELECT 1 FROM tasks WHERE recurrence_rule_id = ? AND occurrence_date = ?",
                    (rule["id"], iso),
                )
                if exists:
                    continue
                self.create(
                    "tasks",
                    {
                        "title": template["title"],
                        "description": template.get("description"),
                        "project_id": template.get("project_id"),
                        "category_id": template.get("category_id"),
                        "priority": template["priority"],
                        "status": TaskStatus.PENDING,
                        "due_date": iso,
                        "due_time": template.get("due_time"),
                        "recurrence_rule_id": rule["id"],
                        "occurrence_date": iso,
                    },
                    record_id=occurrence_id(rule["id"], day),
                )
                created += 1
        return created

    # ------------------------------------------------------------------
    # Fila e histórico
    # ------------------------------------------------------------------

    def pending_count(self) -> int:
        return int(
            str(
                self.db.scalar(
                    "SELECT COUNT(*) FROM sync_outbox WHERE status = 'pending'"
                )
            )
            or 0
        )

    def failed_operations(self) -> list[dict[str, Any]]:
        return [
            dict(r)
            for r in self.db.query(
                "SELECT * FROM sync_outbox WHERE status = 'rejected' ORDER BY seq"
            )
        ]

    def history(self, limit: int = 100) -> list[dict[str, Any]]:
        return [
            dict(r)
            for r in self.db.query(
                "SELECT * FROM audit_local ORDER BY created_at DESC LIMIT ?", (limit,)
            )
        ]
