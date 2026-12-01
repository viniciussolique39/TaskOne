"""Modelos ORM do TaskOne."""

from typing import Any

from server.models.base import Base
from server.models.entities import (
    Attachment,
    Category,
    FocusSession,
    Project,
    RecurrenceRule,
    Reminder,
    Subtask,
    Tag,
    Task,
    TaskTag,
)
from server.models.system import (
    AuditEvent,
    AuthAttempt,
    Backup,
    Device,
    PairingCode,
    Setting,
    SyncCheckpoint,
    SyncConflict,
    SyncNonce,
    SyncOperation,
    SyncState,
    User,
    WebSession,
)

# Modelos sincronizáveis (todos herdam ``SyncMixin``).
SYNC_MODELS: dict[str, Any] = {
    "projects": Project,
    "categories": Category,
    "tags": Tag,
    "tasks": Task,
    "subtasks": Subtask,
    "task_tags": TaskTag,
    "reminders": Reminder,
    "recurrence_rules": RecurrenceRule,
    "focus_sessions": FocusSession,
}

__all__ = [
    "SYNC_MODELS",
    "Attachment",
    "AuditEvent",
    "AuthAttempt",
    "Backup",
    "Base",
    "Category",
    "Device",
    "FocusSession",
    "PairingCode",
    "Project",
    "RecurrenceRule",
    "Reminder",
    "Setting",
    "Subtask",
    "SyncCheckpoint",
    "SyncConflict",
    "SyncNonce",
    "SyncOperation",
    "SyncState",
    "Tag",
    "Task",
    "TaskTag",
    "User",
    "WebSession",
]
