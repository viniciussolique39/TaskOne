"""Componentes visuais reutilizáveis do aplicativo."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from typing import Any

import flet as ft

from mobile.themes import theme
from shared.constants import PRIORITY_LABELS

WEEKDAYS = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")
MONTHS = (
    "jan",
    "fev",
    "mar",
    "abr",
    "mai",
    "jun",
    "jul",
    "ago",
    "set",
    "out",
    "nov",
    "dez",
)


def relative_day(iso: str | None) -> tuple[str, str | None]:
    if not iso:
        return "", None
    day = date.fromisoformat(iso)
    delta = (day - date.today()).days
    if delta == 0:
        return "Hoje", theme.PRIMARY
    if delta == 1:
        return "Amanhã", None
    if delta < 0:
        return (
            "Ontem" if delta == -1 else f"{day.day} {MONTHS[day.month - 1]}"
        ), theme.DANGER
    return f"{WEEKDAYS[day.weekday()]}, {day.day} {MONTHS[day.month - 1]}", None


def card(content: ft.Control, colors: dict[str, str], padding: int = 0) -> ft.Container:
    return ft.Container(
        content=content,
        bgcolor=colors["surface"],
        border=ft.Border.all(1, colors["border"]),
        border_radius=ft.BorderRadius.all(16),
        padding=padding,
        clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
    )


def header(
    title: str,
    subtitle: str | None,
    colors: dict[str, str],
    trailing: ft.Control | None = None,
) -> ft.Control:
    title_controls: list[ft.Control] = [
        ft.Text(title, size=28, weight=ft.FontWeight.W_700, color=colors["text"])
    ]
    texts = ft.Column(
        title_controls
        + ([ft.Text(subtitle, size=14, color=colors["muted"])] if subtitle else []),
        spacing=2,
        expand=True,
    )
    return ft.Container(
        content=ft.Row(
            [texts] + ([trailing] if trailing else []),
            vertical_alignment=ft.CrossAxisAlignment.END,
        ),
        padding=ft.Padding.only(left=20, right=20, top=16, bottom=8),
    )


def section(title: str, count: int | None, colors: dict[str, str]) -> ft.Control:
    items: list[ft.Control] = [
        ft.Text(title, size=16, weight=ft.FontWeight.W_600, color=colors["text"])
    ]
    if count is not None:
        items.append(ft.Text(str(count), size=12, color=colors["muted"]))
    return ft.Container(
        ft.Row(items, spacing=8),
        padding=ft.Padding.only(left=22, right=20, top=18, bottom=8),
    )


def empty(
    icon: ft.IconData, title: str, text: str, colors: dict[str, str]
) -> ft.Control:
    return ft.Container(
        ft.Column(
            [
                ft.Container(
                    ft.Icon(icon, size=28, color=colors["muted"]),
                    width=56,
                    height=56,
                    border_radius=ft.BorderRadius.all(16),
                    bgcolor=colors["hover"],
                    alignment=ft.Alignment.CENTER,
                ),
                ft.Text(
                    title, size=15, weight=ft.FontWeight.W_600, color=colors["text"]
                ),
                ft.Text(
                    text, size=13, color=colors["muted"], text_align=ft.TextAlign.CENTER
                ),
            ],
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=8,
        ),
        padding=ft.Padding.symmetric(vertical=48, horizontal=24),
        alignment=ft.Alignment.CENTER,
    )


def task_tile(
    task: dict[str, Any],
    colors: dict[str, str],
    on_toggle: Callable[[dict[str, Any]], Any],
    on_open: Callable[[dict[str, Any]], Any],
    last: bool = False,
) -> ft.Control:
    done = task["status"] == "done"
    priority_color = theme.PRIORITY_COLORS.get(task["priority"], colors["muted"])
    check = ft.Container(
        content=ft.Icon(ft.Icons.CHECK, size=14, color=ft.Colors.WHITE)
        if done
        else None,
        width=22,
        height=22,
        border_radius=ft.BorderRadius.all(11),
        border=ft.Border.all(
            1.6,
            theme.SUCCESS
            if done
            else (
                priority_color
                if task["priority"] in ("high", "urgent")
                else colors["border"]
            ),
        ),
        bgcolor=theme.SUCCESS if done else None,
        alignment=ft.Alignment.CENTER,
        on_click=lambda _: on_toggle(task),
        tooltip="Concluir" if not done else "Reabrir",
    )
    meta: list[ft.Control] = []
    label, color = relative_day(task.get("due_date"))
    if label:
        text = label + (f" · {task['due_time']}" if task.get("due_time") else "")
        meta.append(_meta(ft.Icons.EVENT, text, None if done else color, colors))
    if task["priority"] in ("high", "urgent") and not done:
        meta.append(
            _meta(
                ft.Icons.FLAG, PRIORITY_LABELS[task["priority"]], priority_color, colors
            )
        )
    if task.get("recurrence_rule_id"):
        meta.append(ft.Icon(ft.Icons.REPEAT, size=14, color=colors["muted"]))
    body = ft.Column(
        [
            ft.Text(
                task["title"],
                size=15,
                weight=ft.FontWeight.W_500,
                color=colors["muted"] if done else colors["text"],
                style=ft.TextStyle(decoration=ft.TextDecoration.LINE_THROUGH)
                if done
                else None,
            ),
        ]
        + ([ft.Row(meta, spacing=12, wrap=True)] if meta else []),
        spacing=3,
        expand=True,
    )
    return ft.Container(
        content=ft.Row(
            [check, body], spacing=14, vertical_alignment=ft.CrossAxisAlignment.START
        ),
        padding=ft.Padding.symmetric(horizontal=16, vertical=13),
        border=None
        if last
        else ft.Border.only(bottom=ft.BorderSide(1, colors["border"])),
        on_click=lambda _: on_open(task),
    )


def _meta(
    icon: ft.IconData, text: str, color: str | None, colors: dict[str, str]
) -> ft.Control:
    tone = color or colors["muted"]
    return ft.Row(
        [ft.Icon(icon, size=14, color=tone), ft.Text(text, size=12.5, color=tone)],
        spacing=4,
        tight=True,
    )


def task_list(
    tasks: list[dict[str, Any]], colors: dict[str, str], on_toggle: Any, on_open: Any
) -> ft.Control:
    tiles = [
        task_tile(t, colors, on_toggle, on_open, last=i == len(tasks) - 1)
        for i, t in enumerate(tasks)
    ]
    return ft.Container(
        card(ft.Column(tiles, spacing=0), colors),
        padding=ft.Padding.symmetric(horizontal=16),
    )


def progress_card(done: int, total: int, colors: dict[str, str]) -> ft.Control:
    percent = done / total if total else 0
    return ft.Container(
        card(
            ft.Column(
                [
                    ft.Row(
                        [
                            ft.Column(
                                [
                                    ft.Text(
                                        "Progresso do dia",
                                        size=12,
                                        color=colors["muted"],
                                    ),
                                    ft.Text(
                                        f"{done} de {total} concluídas"
                                        if total
                                        else "Nada agendado para hoje",
                                        size=15,
                                        weight=ft.FontWeight.W_600,
                                        color=colors["text"],
                                    ),
                                ],
                                spacing=2,
                                expand=True,
                            ),
                            ft.Text(
                                f"{percent * 100:.0f}%",
                                size=24,
                                weight=ft.FontWeight.W_700,
                                color=theme.PRIMARY,
                            ),
                        ]
                    ),
                    ft.ProgressBar(
                        value=percent,
                        color=theme.PRIMARY,
                        bgcolor=colors["hover"],
                        bar_height=6,
                        border_radius=ft.BorderRadius.all(6),
                    ),
                ],
                spacing=12,
            ),
            colors,
            padding=18,
        ),
        padding=ft.Padding.symmetric(horizontal=16, vertical=8),
    )
