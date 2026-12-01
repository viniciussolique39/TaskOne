"""Definições do protocolo de sincronização compartilhadas."""

from __future__ import annotations

# Campos sincronizáveis por entidade. Campos técnicos (id, version, sync_seq,
# created_at, updated_at, deleted_at, origin_device_id) são tratados à parte.
SYNC_FIELDS: dict[str, tuple[str, ...]] = {
    "projects": ("name", "description", "color", "kind", "position", "archived_at"),
    "categories": ("name", "color"),
    "tags": ("name", "color"),
    "tasks": (
        "title",
        "description",
        "notes",
        "category_id",
        "project_id",
        "priority",
        "status",
        "start_date",
        "due_date",
        "due_time",
        "is_favorite",
        "in_inbox",
        "completed_at",
        "archived_at",
        "recurrence_rule_id",
        "occurrence_date",
        "position",
    ),
    "subtasks": ("task_id", "title", "done", "position"),
    "task_tags": ("task_id", "tag_id"),
    "reminders": ("task_id", "title", "remind_at", "snoozed_until", "dismissed_at"),
    "recurrence_rules": (
        "task_id",
        "frequency",
        "interval",
        "weekdays",
        "start_date",
        "end_date",
        "count",
    ),
    "focus_sessions": (
        "task_id",
        "kind",
        "planned_minutes",
        "started_at",
        "ended_at",
        "elapsed_seconds",
        "status",
    ),
}

# Ordem de aplicação respeitando chaves estrangeiras.
ENTITY_ORDER: tuple[str, ...] = (
    "projects",
    "categories",
    "tags",
    "tasks",
    "recurrence_rules",
    "subtasks",
    "task_tags",
    "reminders",
    "focus_sessions",
)

OP_UPSERT = "upsert"
OP_DELETE = "delete"
OP_RESTORE = "restore"
VALID_OPS = (OP_UPSERT, OP_DELETE, OP_RESTORE)

RESULT_APPLIED = "applied"
RESULT_DUPLICATE = "duplicate"
RESULT_CONFLICT = "conflict"
RESULT_REJECTED = "rejected"

PULL_PAGE_SIZE = 500
PUSH_MAX_OPERATIONS = 500
