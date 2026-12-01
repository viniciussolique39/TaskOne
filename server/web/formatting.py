"""Formatação de datas e textos em português do Brasil."""

from __future__ import annotations

from datetime import date, datetime, timedelta

WEEKDAYS_SHORT = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")
WEEKDAYS_LONG = (
    "segunda-feira",
    "terça-feira",
    "quarta-feira",
    "quinta-feira",
    "sexta-feira",
    "sábado",
    "domingo",
)
MONTHS = (
    "janeiro",
    "fevereiro",
    "março",
    "abril",
    "maio",
    "junho",
    "julho",
    "agosto",
    "setembro",
    "outubro",
    "novembro",
    "dezembro",
)
MONTHS_SHORT = tuple(m[:3] for m in MONTHS)


def long_date(day: date) -> str:
    return f"{WEEKDAYS_LONG[day.weekday()].capitalize()}, {day.day} de {MONTHS[day.month - 1]}"


def relative_day(iso: str | None, today: date | None = None) -> tuple[str, str]:
    """Retorna (rótulo, estado) — estado: overdue, today, future ou ''."""
    if not iso:
        return "", ""
    reference = today or date.today()
    day = date.fromisoformat(iso)
    delta = (day - reference).days
    if delta == 0:
        return "Hoje", "today"
    if delta == 1:
        return "Amanhã", "future"
    if delta == -1:
        return "Ontem", "overdue"
    label = f"{WEEKDAYS_SHORT[day.weekday()]}, {day.day} {MONTHS_SHORT[day.month - 1]}"
    if day.year != reference.year:
        label += f" {day.year}"
    if 1 < delta < 7:
        label = WEEKDAYS_LONG[day.weekday()].capitalize()
    return label, "overdue" if delta < 0 else "future"


def local(moment: datetime | None) -> datetime | None:
    return moment.astimezone() if moment else None


def date_time(moment: datetime | None) -> str:
    value = local(moment)
    if value is None:
        return "—"
    return value.strftime("%d/%m/%Y %H:%M")


def time_ago(moment: datetime | None) -> str:
    value = local(moment)
    if value is None:
        return "nunca"
    seconds = (datetime.now().astimezone() - value).total_seconds()
    if seconds < 60:
        return "agora"
    if seconds < 3600:
        return f"há {int(seconds // 60)} min"
    if seconds < 86400:
        return f"há {int(seconds // 3600)} h"
    if seconds < 86400 * 7:
        return f"há {int(seconds // 86400)} dia(s)"
    return value.strftime("%d/%m/%Y")


def human_size(size: int) -> str:
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024:
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} TB"


def week_start(day: date) -> date:
    return day - timedelta(days=day.weekday())
