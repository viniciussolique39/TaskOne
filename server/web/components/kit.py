"""Componentes visuais reutilizáveis do portal WEB."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from nicegui import ui


def primary_button(
    text: str, on_click: Callable[..., Any] | None = None, icon: str | None = None
) -> ui.button:
    button = ui.button(text, on_click=on_click, icon=icon, color=None)
    return button.props("unelevated no-caps").classes("t1-btn-primary")


def ghost_button(
    text: str, on_click: Callable[..., Any] | None = None, icon: str | None = None
) -> ui.button:
    return (
        ui.button(text, on_click=on_click, icon=icon, color=None)
        .props("flat no-caps")
        .classes("t1-btn-ghost")
    )


def soft_button(
    text: str, on_click: Callable[..., Any] | None = None, icon: str | None = None
) -> ui.button:
    button = ui.button(text, on_click=on_click, icon=icon, color=None)
    return button.props("unelevated no-caps").classes("t1-btn-soft")


def icon_button(
    icon: str, on_click: Callable[..., Any] | None = None, tooltip: str | None = None
) -> ui.button:
    button = (
        ui.button(icon=icon, on_click=on_click, color=None)
        .props("flat round dense size=sm")
        .classes("t1-icon-btn")
    )
    if tooltip:
        button.tooltip(tooltip)
    return button


def search_input(
    placeholder: str,
    value: str | None = None,
    on_change: Callable[..., Any] | None = None,
    on_enter: Callable[..., Any] | None = None,
) -> ui.input:
    field = ui.input(placeholder=placeholder, value=value or "")
    field.props('outlined dense clearable debounce=300 aria-label="Pesquisar"')
    with field.add_slot("prepend"):
        ui.icon("search").classes("text-[18px] t1-muted")
    if on_change:
        field.on_value_change(on_change)
    if on_enter:
        field.on("keydown.enter", on_enter)
    return field


def page_header(title: str, subtitle: str | None = None) -> ui.row:
    row = ui.row().classes("w-full items-end justify-between gap-4 t1-fade-in")
    with row, ui.column().classes("gap-1"):
        ui.label(title).classes("t1-display")
        if subtitle:
            ui.label(subtitle).classes("t1-subtitle")
    return row


def section_head(title: str, count: int | None = None) -> None:
    with ui.element("div").classes("t1-section-head"):
        ui.label(title).classes("t1-title")
        if count is not None:
            ui.label(str(count)).classes("t1-count")


def empty_state(icon: str, title: str, text: str) -> None:
    with ui.element("div").classes("t1-empty t1-fade-in"):
        with ui.element("div").classes("t1-empty-icon"):
            ui.icon(icon)
        ui.label(title).classes("t1-empty-title")
        ui.label(text).classes("text-sm mt-1")


def badge(text: str, tone: str = "neutral") -> ui.label:
    return ui.label(text).classes(f"t1-badge {tone}")


def stat(value: str, label: str, icon: str | None = None, tone: str = "") -> None:
    with ui.element("div").classes("t1-card t1-stat flex-1 min-w-[150px]"):
        with ui.row().classes("items-center justify-between w-full no-wrap"):
            ui.label(value).classes(f"t1-stat-value {tone}")
            if icon:
                ui.icon(icon).classes("text-[20px] t1-muted")
        ui.label(label).classes("t1-stat-label")


def progress(percent: float) -> None:
    clamped = max(0.0, min(percent, 100.0))
    with ui.element("div").classes("t1-progress w-full"):
        ui.element("div").style(f"width: {clamped:.0f}%")


async def confirm(
    title: str, message: str, confirm_text: str = "Confirmar", danger: bool = False
) -> bool:
    with ui.dialog() as dialog, ui.card().classes("t1-dialog t1-dialog-sm"):
        with ui.element("div").classes("t1-dialog-head"):
            ui.label(title).classes("t1-title")
        with ui.element("div").classes("t1-dialog-body"):
            ui.label(message).classes("t1-subtitle")
        with ui.element("div").classes("t1-dialog-foot w-full"):
            ghost_button("Cancelar", lambda: dialog.submit(False))
            button = ui.button(
                confirm_text, on_click=lambda: dialog.submit(True), color=None
            ).props("unelevated no-caps")
            button.classes("t1-btn-danger" if danger else "t1-btn-primary")
    result = await dialog
    dialog.delete()
    return bool(result)


def notify_ok(message: str) -> None:
    ui.notify(message, type="positive", position="bottom", timeout=2200)


def notify_error(message: str) -> None:
    ui.notify(message, type="negative", position="bottom", timeout=4000)


def dialog_card(title: str, size: str = "") -> tuple[ui.dialog, ui.element, ui.element]:
    """Cria diálogo padrão e devolve (diálogo, corpo, rodapé)."""
    dialog = ui.dialog()
    with dialog, ui.card().classes(f"t1-dialog {size}"):
        with ui.element("div").classes("t1-dialog-head"):
            ui.label(title).classes("t1-title")
        body = ui.element("div").classes("t1-dialog-body w-full")
        foot = ui.element("div").classes("t1-dialog-foot w-full")
    return dialog, body, foot


def guard(action: Callable[[], Any], success: str | None = None) -> bool:
    """Executa ação de negócio exibindo erros de validação de forma amigável."""
    from server.core.exceptions import TaskOneError

    try:
        action()
    except TaskOneError as exc:
        notify_error(str(exc))
        return False
    if success:
        notify_ok(success)
    return True
