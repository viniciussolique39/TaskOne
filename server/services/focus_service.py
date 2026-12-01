"""Modo foco (Pomodoro): sessões com pausa, retomada e histórico."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from server.core.exceptions import ValidationError
from server.models import FocusSession, Setting
from server.models.base import utcnow
from server.services import records
from server.services.context import Actor
from shared.constants import Operation

DEFAULT_FOCUS_MINUTES = 25
DEFAULT_SHORT_BREAK = 5
DEFAULT_LONG_BREAK = 15
MAX_MINUTES = 240


def preferences(session: Session) -> dict[str, int]:
    setting = session.get(Setting, "focus")
    value = setting.value if setting and isinstance(setting.value, dict) else {}
    return {
        "focus": int(value.get("focus", DEFAULT_FOCUS_MINUTES)),
        "short_break": int(value.get("short_break", DEFAULT_SHORT_BREAK)),
        "long_break": int(value.get("long_break", DEFAULT_LONG_BREAK)),
    }


def active_session(session: Session) -> FocusSession | None:
    query = select(FocusSession).where(
        FocusSession.deleted_at.is_(None),
        FocusSession.status.in_(("running", "paused")),
    )
    return session.scalar(query.order_by(FocusSession.started_at.desc()))


def elapsed(focus: FocusSession) -> int:
    """Segundos decorridos, considerando o trecho em andamento."""
    total = focus.elapsed_seconds or 0
    if focus.status == "running":
        total += int((utcnow() - focus.updated_at).total_seconds())
    return max(total, 0)


def start(
    session: Session,
    actor: Actor,
    minutes: int,
    kind: str = "focus",
    task_id: str | None = None,
) -> FocusSession:
    if active_session(session) is not None:
        raise ValidationError("Já existe uma sessão de foco em andamento.")
    if not 1 <= minutes <= MAX_MINUTES:
        raise ValidationError("Duração inválida.")
    if kind not in ("focus", "break"):
        raise ValidationError("Tipo de sessão inválido.")
    return records.create(
        session,
        actor,
        FocusSession,
        {
            "task_id": task_id,
            "kind": kind,
            "planned_minutes": minutes,
            "started_at": utcnow(),
            "status": "running",
            "elapsed_seconds": 0,
        },
        summary=f"{kind} {minutes} min",
    )


def pause(session: Session, actor: Actor, focus_id: str) -> FocusSession:
    focus = records.get_or_404(session, FocusSession, focus_id)
    if focus.status != "running":
        return focus
    return records.modify(
        session, actor, focus, {"elapsed_seconds": elapsed(focus), "status": "paused"}
    )


def resume(session: Session, actor: Actor, focus_id: str) -> FocusSession:
    focus = records.get_or_404(session, FocusSession, focus_id)
    if focus.status != "paused":
        return focus
    # ``updated_at`` passa a ser a referência do trecho em andamento.
    return records.modify(session, actor, focus, {"status": "running"})


def finish(
    session: Session, actor: Actor, focus_id: str, cancelled: bool = False
) -> FocusSession:
    focus = records.get_or_404(session, FocusSession, focus_id)
    if focus.status in ("completed", "cancelled"):
        return focus
    return records.modify(
        session,
        actor,
        focus,
        {
            "elapsed_seconds": elapsed(focus),
            "ended_at": utcnow(),
            "status": "cancelled" if cancelled else "completed",
        },
        operation=Operation.UPDATE,
    )


def history(session: Session, limit: int = 30) -> list[FocusSession]:
    query = select(FocusSession).where(FocusSession.deleted_at.is_(None))
    return list(
        session.scalars(query.order_by(FocusSession.started_at.desc()).limit(limit))
    )
