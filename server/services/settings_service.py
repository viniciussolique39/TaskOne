"""Configurações locais do servidor (tema, notificações, backup, foco)."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from server.core.config import BACKUP_RETENTION_DEFAULT
from server.models import Setting
from server.models.base import utcnow
from server.services import audit
from server.services.context import Actor
from shared.constants import Operation

DEFAULTS: dict[str, Any] = {
    "appearance": {"theme": "auto", "accent": "#2563EB"},
    "notifications": {"enabled": True},
    "backup": {"daily": True, "retention": BACKUP_RETENTION_DEFAULT, "hour": 3},
    "sync": {"auto": True},
}


def get(session: Session, key: str) -> Any:
    setting = session.get(Setting, key)
    default = DEFAULTS.get(key)
    if setting is None:
        return default
    if isinstance(default, dict) and isinstance(setting.value, dict):
        return {**default, **setting.value}
    return setting.value


def put(session: Session, actor: Actor, key: str, value: Any) -> None:
    setting = session.get(Setting, key)
    before = setting.value if setting else None
    if before == value:
        return
    if setting is None:
        session.add(Setting(key=key, value=value, updated_at=utcnow()))
    else:
        setting.value = value
        setting.updated_at = utcnow()
    audit.record_event(
        session,
        actor,
        "settings",
        Operation.SETTINGS_CHANGE,
        None,
        before={"key": key, "value": before},
        after={"key": key, "value": value},
        summary=f"Configuração '{key}' alterada",
    )
