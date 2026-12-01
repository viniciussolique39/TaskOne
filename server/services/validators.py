"""Validação de entradas de negócio (independente da interface)."""

from __future__ import annotations

import re
from datetime import date, datetime

from server.core.exceptions import ValidationError
from shared.constants import (
    COLOR_PATTERN,
    DESCRIPTION_MAX_LENGTH,
    NAME_MAX_LENGTH,
    TITLE_MAX_LENGTH,
    Priority,
    TaskStatus,
)

_COLOR = re.compile(COLOR_PATTERN)
_TIME = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def title(value: str | None, label: str = "título") -> str:
    text = (value or "").strip()
    if not text:
        raise ValidationError(f"Informe o {label}.")
    if len(text) > TITLE_MAX_LENGTH:
        raise ValidationError(f"O {label} deve ter até {TITLE_MAX_LENGTH} caracteres.")
    return text


def name(value: str | None) -> str:
    text = (value or "").strip()
    if not text:
        raise ValidationError("Informe o nome.")
    if len(text) > NAME_MAX_LENGTH:
        raise ValidationError(f"O nome deve ter até {NAME_MAX_LENGTH} caracteres.")
    return text


def long_text(value: str | None) -> str | None:
    text = (value or "").strip()
    if len(text) > DESCRIPTION_MAX_LENGTH:
        raise ValidationError(
            f"O texto deve ter até {DESCRIPTION_MAX_LENGTH} caracteres."
        )
    return text or None


def color(value: str | None) -> str:
    if not value or not _COLOR.match(value):
        raise ValidationError("Cor inválida. Use o formato #RRGGBB.")
    return value.upper()


def iso_date(value: str | date | None) -> str | None:
    if value in (None, ""):
        return None
    if isinstance(value, date):
        return value.isoformat()
    try:
        return date.fromisoformat(str(value)).isoformat()
    except ValueError as exc:
        raise ValidationError("Data inválida.") from exc


def hhmm(value: str | None) -> str | None:
    if not value:
        return None
    if not _TIME.match(value):
        raise ValidationError("Horário inválido. Use HH:MM.")
    return value


def priority(value: str | None) -> str:
    if value not in {p.value for p in Priority}:
        raise ValidationError("Prioridade inválida.")
    return str(value)


def status(value: str | None) -> str:
    if value not in {s.value for s in TaskStatus}:
        raise ValidationError("Status inválido.")
    return str(value)


def aware_datetime(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.astimezone()
    return value
