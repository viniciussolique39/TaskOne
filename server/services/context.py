"""Contexto do autor de uma operação (usuário, dispositivo e origem)."""

from __future__ import annotations

from dataclasses import dataclass

from shared.constants import Origin


@dataclass(frozen=True)
class Actor:
    user_id: str | None
    device_id: str | None
    origin: str = Origin.WEB


SYSTEM_ACTOR = Actor(user_id=None, device_id=None, origin=Origin.SYSTEM)
