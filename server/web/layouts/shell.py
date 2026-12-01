"""Estrutura principal do portal: menu lateral recolhível e cabeçalho."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

from nicegui import ui

from server.database.session import session_scope
from server.models import Project
from server.services import catalog_service, task_service
from server.services.task_service import TaskFilter
from server.web import session as web_session
from server.web.components import kit
from server.web.session import CurrentUser
from shared.constants import APP_NAME

NAV_GROUPS: tuple[tuple[str, tuple[tuple[str, str, str], ...]], ...] = (
    (
        "Planejar",
        (
            ("today", "Hoje", "wb_sunny"),
            ("inbox", "Caixa de entrada", "inbox"),
            ("tasks", "Todas as tarefas", "checklist"),
            ("calendar", "Calendário", "calendar_month"),
            ("kanban", "Kanban", "view_kanban"),
        ),
    ),
    (
        "Organizar",
        (
            ("projects", "Listas e projetos", "folder_open"),
            ("catalog", "Categorias e etiquetas", "sell"),
            ("reminders", "Lembretes", "notifications_none"),
            ("focus", "Modo foco", "timer"),
        ),
    ),
    (
        "Revisar",
        (
            ("completed", "Concluídas", "task_alt"),
            ("reports", "Relatórios", "insights"),
            ("history", "Histórico", "history"),
            ("trash", "Lixeira", "delete_outline"),
        ),
    ),
)

ROUTES = {
    "today": "/",
    "inbox": "/caixa-de-entrada",
    "tasks": "/tarefas",
    "calendar": "/calendario",
    "kanban": "/kanban",
    "projects": "/listas",
    "catalog": "/categorias",
    "reminders": "/lembretes",
    "focus": "/foco",
    "completed": "/concluidas",
    "reports": "/relatorios",
    "history": "/historico",
    "trash": "/lixeira",
    "settings": "/ajustes",
}


def apply_theme(user: CurrentUser) -> None:
    mode = {"light": False, "dark": True}.get(user.theme)
    ui.dark_mode(mode)
    ui.colors(primary=user.accent)
    ui.add_css(f":root, body.body--dark {{ --t1-primary: {user.accent}; }}")


def _counts() -> dict[str, int]:
    with session_scope() as session:
        return {
            "today": task_service.count_tasks(session, TaskFilter(view="today"))
            + task_service.count_tasks(session, TaskFilter(view="overdue")),
            "inbox": task_service.count_tasks(session, TaskFilter(view="inbox")),
        }


def _nav_item(
    key: str, label: str, icon: str, active: str, count: int | None = None
) -> None:
    classes = "t1-nav-item" + (" active" if key == active else "")
    with ui.link(target=ROUTES[key]).classes(classes):
        ui.icon(icon)
        ui.label(label)
        if count:
            ui.label(str(count)).classes("t1-nav-count")


def _projects() -> list[tuple[str, str, str]]:
    with session_scope() as session:
        return [
            (p.id, p.name, p.color)
            for p in catalog_service.list_items(session, Project)
        ]


def _drawer(user: CurrentUser, active: str) -> ui.left_drawer:
    # Ocupa toda a altura (cantos superior e inferior); recolhe abaixo de 900 px.
    drawer = ui.left_drawer(fixed=True, top_corner=True, bottom_corner=True)
    drawer.classes("t1-drawer").props("width=256 breakpoint=900")
    counts = _counts()
    with drawer:
        with ui.element("div").classes("t1-brand"):
            with ui.element("div").classes("t1-logo"):
                ui.icon("check").classes("text-[18px]")
            ui.label(APP_NAME).classes("t1-brand-name")
        for group, items in NAV_GROUPS:
            ui.label(group).classes("t1-overline t1-nav-section")
            for key, label, icon in items:
                _nav_item(key, label, icon, active, counts.get(key))
        projects = _projects()
        if projects:
            ui.label("Listas").classes("t1-overline t1-nav-section")
            for project_id, name, color in projects[:8]:
                is_active = active == f"project:{project_id}"
                with ui.link(target=f"/tarefas?lista={project_id}").classes(
                    "t1-nav-item" + (" active" if is_active else "")
                ):
                    ui.element("span").classes("t1-nav-dot").style(
                        f"background:{color}"
                    )
                    ui.label(name).classes("truncate")
        ui.element("div").classes("h-4")
        _nav_item("settings", "Ajustes", "tune", active)
        with ui.element("div").classes("t1-user"):
            initials = "".join(part[0] for part in user.name.split()[:2]).upper()
            ui.label(initials).classes("t1-avatar")
            with ui.column().classes("gap-0 min-w-0 flex-1"):
                ui.label(user.name).classes("text-[13px] font-semibold truncate")
                ui.label(f"@{user.username}").classes("t1-caption truncate")

            def logout() -> None:
                web_session.sign_out()
                ui.navigate.to("/login")

            kit.icon_button("logout", logout, "Sair")
    return drawer


@contextmanager
def shell(
    user: CurrentUser,
    active: str,
    on_change: Callable[[], Any] | None = None,
    wide: bool = False,
    new_task_defaults: dict[str, Any] | None = None,
) -> Iterator[ui.element]:
    """Monta o layout e devolve o contêiner principal da página."""
    from server.web.components.task_form import open_task_dialog

    apply_theme(user)
    drawer = _drawer(user, active)

    def new_task() -> None:
        open_task_dialog(user, defaults=new_task_defaults, on_saved=on_change)

    def search(event: Any) -> None:
        text = (event.sender.value or "").strip()
        if text:
            ui.navigate.to(f"/tarefas?q={text}")

    with ui.header(elevated=False).classes("t1-header"):
        with ui.row().classes("w-full items-center no-wrap gap-2 px-2 py-1"):
            kit.icon_button("menu", drawer.toggle, "Menu")
            ui.space()
            kit.search_input("Pesquisar tarefas", on_enter=search).classes(
                "w-[260px] t1-hide-mobile"
            )
            kit.primary_button("Nova tarefa", new_task, icon="add").props(
                "dense"
            ).classes("px-3")

    def shortcut(event: Any) -> None:
        # Atalho "N" abre o cadastro (ignorado durante a digitação em campos).
        if event.key == "n" and event.action.keydown and not event.modifiers.ctrl:
            new_task()

    ui.keyboard(on_key=shortcut, ignore=["input", "textarea", "select", "button"])
    container = ui.element("div").classes("t1-main" + (" wide" if wide else ""))
    with container:
        yield container
