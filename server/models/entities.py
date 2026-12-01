"""Entidades de negócio sincronizáveis."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from server.models.base import Base, SyncMixin, UTCDateTime
from shared.constants import DEFAULT_COLOR, Priority, TaskStatus


class Project(SyncMixin, Base):
    """Listas e projetos compartilham a mesma estrutura (campo ``kind``)."""

    __tablename__ = "projects"

    name: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    color: Mapped[str] = mapped_column(String(7), default=DEFAULT_COLOR)
    kind: Mapped[str] = mapped_column(String(10), default="list")
    position: Mapped[int] = mapped_column(Integer, default=0)
    archived_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    __table_args__ = (CheckConstraint("kind IN ('list', 'project')", name="kind"),)


class Category(SyncMixin, Base):
    __tablename__ = "categories"

    name: Mapped[str] = mapped_column(String(80), nullable=False)
    color: Mapped[str] = mapped_column(String(7), default=DEFAULT_COLOR)


class Tag(SyncMixin, Base):
    __tablename__ = "tags"

    name: Mapped[str] = mapped_column(String(80), nullable=False)
    color: Mapped[str] = mapped_column(String(7), default=DEFAULT_COLOR)


class Task(SyncMixin, Base):
    __tablename__ = "tasks"

    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)
    category_id: Mapped[str | None] = mapped_column(
        ForeignKey("categories.id", ondelete="SET NULL")
    )
    project_id: Mapped[str | None] = mapped_column(
        ForeignKey("projects.id", ondelete="SET NULL")
    )
    priority: Mapped[str] = mapped_column(String(10), default=Priority.MEDIUM)
    status: Mapped[str] = mapped_column(String(12), default=TaskStatus.PENDING)
    start_date: Mapped[str | None] = mapped_column(String(10))  # AAAA-MM-DD
    due_date: Mapped[str | None] = mapped_column(String(10), index=True)
    due_time: Mapped[str | None] = mapped_column(String(5))  # HH:MM
    is_favorite: Mapped[bool] = mapped_column(Boolean, default=False)
    in_inbox: Mapped[bool] = mapped_column(Boolean, default=False)
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    archived_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    # Sem FK para evitar ciclo com recurrence_rules.task_id.
    recurrence_rule_id: Mapped[str | None] = mapped_column(String(36), index=True)
    occurrence_date: Mapped[str | None] = mapped_column(String(10))
    position: Mapped[int] = mapped_column(Integer, default=0)

    __table_args__ = (
        CheckConstraint(
            "priority IN ('low', 'medium', 'high', 'urgent')", name="priority"
        ),
        CheckConstraint(
            "status IN ('pending', 'in_progress', 'done', 'archived')", name="status"
        ),
        # Uma única ocorrência por regra e data (prevenção de duplicidade).
        UniqueConstraint("recurrence_rule_id", "occurrence_date", name="occurrence"),
        Index("ix_tasks_status_deleted", "status", "deleted_at"),
    )


class Subtask(SyncMixin, Base):
    __tablename__ = "subtasks"

    task_id: Mapped[str] = mapped_column(
        ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    done: Mapped[bool] = mapped_column(Boolean, default=False)
    position: Mapped[int] = mapped_column(Integer, default=0)


class TaskTag(SyncMixin, Base):
    """Vínculo tarefa-etiqueta com UUID determinístico (uuid5 do par)."""

    __tablename__ = "task_tags"

    task_id: Mapped[str] = mapped_column(
        ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    tag_id: Mapped[str] = mapped_column(
        ForeignKey("tags.id", ondelete="CASCADE"), nullable=False, index=True
    )

    __table_args__ = (UniqueConstraint("task_id", "tag_id", name="pair"),)


class Reminder(SyncMixin, Base):
    __tablename__ = "reminders"

    task_id: Mapped[str | None] = mapped_column(
        ForeignKey("tasks.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    remind_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, index=True)
    snoozed_until: Mapped[datetime | None] = mapped_column(UTCDateTime)
    dismissed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    # Controle local de disparo (não sincronizado: cada aparelho notifica uma vez).
    notified_at: Mapped[datetime | None] = mapped_column(UTCDateTime)


class RecurrenceRule(SyncMixin, Base):
    __tablename__ = "recurrence_rules"

    task_id: Mapped[str] = mapped_column(
        ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    frequency: Mapped[str] = mapped_column(String(10), nullable=False)
    interval: Mapped[int] = mapped_column(Integer, default=1)
    weekdays: Mapped[str | None] = mapped_column(String(20))  # ex.: "0,2,4"
    start_date: Mapped[str] = mapped_column(String(10), nullable=False)
    end_date: Mapped[str | None] = mapped_column(String(10))
    count: Mapped[int | None] = mapped_column(Integer)

    __table_args__ = (
        CheckConstraint(
            "frequency IN ('daily', 'weekly', 'monthly', 'yearly')", name="frequency"
        ),
        CheckConstraint("interval >= 1", name="interval"),
    )


class FocusSession(SyncMixin, Base):
    __tablename__ = "focus_sessions"

    task_id: Mapped[str | None] = mapped_column(
        ForeignKey("tasks.id", ondelete="SET NULL"), index=True
    )
    kind: Mapped[str] = mapped_column(String(10), default="focus")
    planned_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    started_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    elapsed_seconds: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(12), default="running")

    __table_args__ = (
        CheckConstraint(
            "status IN ('running', 'paused', 'completed', 'cancelled')", name="status"
        ),
    )


class Attachment(SyncMixin, Base):
    __tablename__ = "attachments"

    task_id: Mapped[str] = mapped_column(
        ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_name: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
