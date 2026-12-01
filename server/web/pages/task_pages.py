"""Páginas Hoje, Caixa de entrada, Todas as tarefas e Concluídas."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Any

from nicegui import ui

from server.core.exceptions import TaskOneError
from server.database.session import session_scope
from server.models import Category, Project, Tag
from server.services import catalog_service, task_service
from server.services.task_service import TaskFilter
from server.web import formatting
from server.web.components import kit
from server.web.components.task_list import task_rows
from server.web.layouts.shell import shell
from server.web.session import CurrentUser, require_user
from shared.constants import APP_NAME, PRIORITY_LABELS, STATUS_LABELS

PAGE_SIZE = 50


def quick_add(
    user: CurrentUser, placeholder: str, defaults: dict[str, Any], on_done: Any
) -> None:
    """Cadastro rápido: Enter cria a tarefa. UUID por envio evita duplicidade."""
    state = {"record_id": str(uuid.uuid4())}
    with ui.element("div").classes("t1-quick w-full mt-6"):
        ui.icon("add").classes("text-[20px]").style("color: var(--t1-primary)")
        field = (
            ui.input(placeholder=placeholder)
            .props("borderless dense")
            .classes("flex-1")
        )

        def submit() -> None:
            text = (field.value or "").strip()
            if not text:
                return
            try:
                with session_scope() as session:
                    task_service.create_task(
                        session,
                        user.actor,
                        {"title": text, **defaults},
                        record_id=state["record_id"],
                    )
            except TaskOneError as exc:
                kit.notify_error(str(exc))
                return
            state["record_id"] = str(uuid.uuid4())
            field.value = ""
            on_done()

        field.on("keydown.enter", submit)
        ui.label("Enter ↵").classes("t1-caption t1-hide-mobile pr-2")


def _filter_bar(state: dict[str, Any], on_change: Any, extended: bool = False) -> None:
    with session_scope() as session:
        projects = {p.id: p.name for p in catalog_service.list_items(session, Project)}
        categories = {
            c.id: c.name for c in catalog_service.list_items(session, Category)
        }
        tags = {t.id: t.name for t in catalog_service.list_items(session, Tag)}

    def bind(key: str) -> Any:
        def handler(event: Any) -> None:
            state[key] = event.value or None
            on_change()

        return handler

    with ui.row().classes("w-full gap-2 items-center mt-6"):
        if extended:
            kit.search_input("Pesquisar", state.get("search"), bind("search")).classes(
                "w-56 max-sm:w-full"
            )
        if not state.get("project_locked"):
            ui.select(
                projects,
                label="Lista",
                value=state.get("project_id"),
                clearable=True,
                on_change=bind("project_id"),
            ).props("outlined dense options-dense").classes("w-40")
        ui.select(
            categories,
            label="Categoria",
            value=state.get("category_id"),
            clearable=True,
            on_change=bind("category_id"),
        ).props("outlined dense options-dense").classes("w-40")
        ui.select(
            tags,
            label="Etiqueta",
            value=state.get("tag_id"),
            clearable=True,
            on_change=bind("tag_id"),
        ).props("outlined dense options-dense").classes("w-36")
        ui.select(
            dict(PRIORITY_LABELS),
            label="Prioridade",
            value=state.get("priority"),
            clearable=True,
            on_change=bind("priority"),
        ).props("outlined dense options-dense").classes("w-36")
        if extended:
            ui.select(
                {k: v for k, v in STATUS_LABELS.items()},
                label="Status",
                value=state.get("status"),
                clearable=True,
                on_change=bind("status"),
            ).props("outlined dense options-dense").classes("w-36")
            ui.space()
            ui.select(
                {
                    "due": "Vencimento",
                    "priority": "Prioridade",
                    "created": "Mais recentes",
                    "title": "Título",
                },
                label="Ordenar por",
                value=state.get("sort", "due"),
                on_change=bind("sort"),
            ).props("outlined dense options-dense").classes("w-40")


def _flt(state: dict[str, Any], **kwargs: Any) -> TaskFilter:
    keys = ("search", "project_id", "category_id", "tag_id", "priority", "status")
    values: dict[str, Any] = {k: state.get(k) for k in keys}
    values.update(kwargs)
    return TaskFilter(**values)


@ui.page("/", title=f"{APP_NAME} · Hoje")
def today_page() -> None:
    user = require_user()
    if user is None:
        return
    state: dict[str, Any] = {}

    @ui.refreshable
    def content() -> None:
        with session_scope() as session:
            overdue, _ = task_service.query_tasks(
                session, _flt(state, view="overdue", limit=200)
            )
            today_tasks, _ = task_service.query_tasks(
                session, _flt(state, view="today", limit=200)
            )
            upcoming, _ = task_service.query_tasks(
                session, _flt(state, view="upcoming", limit=100)
            )
            done_today, _ = task_service.query_tasks(
                session,
                _flt(state, view="completed_today", sort="completed", limit=100),
            )
        total = len(overdue) + len(today_tasks) + len(done_today)
        percent = (len(done_today) / total * 100) if total else 0
        with ui.element("div").classes("t1-card t1-card-pad w-full mt-6 t1-fade-in"):
            with ui.row().classes("w-full items-center justify-between no-wrap"):
                with ui.column().classes("gap-0"):
                    ui.label("Progresso do dia").classes("t1-caption")
                    ui.label(
                        f"{len(done_today)} de {total} concluídas"
                        if total
                        else "Nada agendado para hoje"
                    ).classes("text-[15px] font-semibold mt-0.5")
                ui.label(f"{percent:.0f}%").classes("t1-stat-value").style(
                    "color: var(--t1-primary)"
                )
            ui.element("div").classes("h-3")
            kit.progress(percent)

        if not (overdue or today_tasks or upcoming or done_today):
            kit.empty_state(
                "wb_sunny",
                "Seu dia está livre",
                "Adicione uma tarefa acima ou aproveite o tempo livre.",
            )
            return
        if overdue:
            kit.section_head("Atrasadas", len(overdue))
            task_rows(user, overdue, content.refresh)
        kit.section_head("Hoje", len(today_tasks))
        if today_tasks:
            task_rows(user, today_tasks, content.refresh)
        else:
            ui.label("Nenhuma tarefa pendente para hoje.").classes("t1-subtitle px-1")
        if upcoming:
            kit.section_head("Próximos 7 dias", len(upcoming))
            task_rows(user, upcoming, content.refresh)
        if done_today:
            with (
                ui.expansion(f"Concluídas hoje · {len(done_today)}")
                .classes("w-full mt-6")
                .props("dense")
            ):
                task_rows(user, done_today, content.refresh)

    with shell(
        user,
        "today",
        on_change=lambda: content.refresh(),
        new_task_defaults={"due_date": date.today().isoformat()},
    ):
        kit.page_header("Hoje", formatting.long_date(date.today()))
        quick_add(
            user,
            "Adicionar tarefa para hoje",
            {"due_date": date.today().isoformat()},
            lambda: content.refresh(),
        )
        _filter_bar(state, lambda: content.refresh())
        content()


@ui.page("/caixa-de-entrada", title=f"{APP_NAME} · Caixa de entrada")
def inbox_page() -> None:
    user = require_user()
    if user is None:
        return

    @ui.refreshable
    def content() -> None:
        with session_scope() as session:
            tasks, total = task_service.query_tasks(
                session, TaskFilter(view="inbox", sort="created", limit=200)
            )
        if not tasks:
            kit.empty_state(
                "inbox",
                "Caixa de entrada vazia",
                "Capture ideias rapidamente e organize depois.",
            )
            return
        kit.section_head("Para organizar", total)
        task_rows(user, tasks, content.refresh)
        ui.label(
            "Abra uma tarefa para definir lista, categoria, data e prioridade."
        ).classes("t1-caption mt-3 px-1")

    with shell(
        user,
        "inbox",
        on_change=lambda: content.refresh(),
        new_task_defaults={"in_inbox": True},
    ):
        kit.page_header("Caixa de entrada", "Tudo o que ainda não foi organizado")
        quick_add(
            user,
            "Capturar uma ideia ou tarefa",
            {"in_inbox": True},
            lambda: content.refresh(),
        )
        content()


@ui.page("/tarefas", title=f"{APP_NAME} · Tarefas")
def tasks_page(q: str | None = None, lista: str | None = None) -> None:
    user = require_user()
    if user is None:
        return
    state: dict[str, Any] = {
        "search": q,
        "project_id": lista,
        "project_locked": bool(lista),
        "limit": PAGE_SIZE,
    }
    project_name, project_color = None, None
    if lista:
        with session_scope() as session:
            project = session.get(Project, lista)
            if project is not None:
                project_name, project_color = project.name, project.color

    @ui.refreshable
    def content() -> None:
        flt = _flt(state, sort=state.get("sort") or "due", limit=state["limit"])
        with session_scope() as session:
            tasks, total = task_service.query_tasks(session, flt)
            progress = (
                catalog_service.project_progress(session, lista) if lista else None
            )
        if progress and progress[1]:
            with ui.element("div").classes("t1-card t1-card-pad w-full mt-6"):
                with ui.row().classes("w-full justify-between"):
                    ui.label("Progresso").classes("t1-caption")
                    ui.label(f"{progress[0]} de {progress[1]}").classes(
                        "t1-caption t1-num"
                    )
                ui.element("div").classes("h-2")
                kit.progress(progress[0] / progress[1] * 100)
        if not tasks:
            kit.empty_state(
                "search_off" if state.get("search") else "checklist",
                "Nenhuma tarefa encontrada",
                "Ajuste os filtros ou crie uma nova tarefa.",
            )
            return
        kit.section_head("Tarefas", total)
        task_rows(user, tasks, content.refresh, show_project=not lista)
        if total > len(tasks):

            def more() -> None:
                state["limit"] += PAGE_SIZE
                content.refresh()

            with ui.row().classes("w-full justify-center mt-4"):
                kit.soft_button(f"Carregar mais ({total - len(tasks)})", more)

    active = f"project:{lista}" if lista else "tasks"
    defaults = {"project_id": lista} if lista else None
    with shell(
        user, active, on_change=lambda: content.refresh(), new_task_defaults=defaults
    ):
        if project_name:
            with ui.row().classes("items-center gap-3"):
                ui.element("span").classes("t1-swatch").style(
                    f"background:{project_color};width:18px;height:18px"
                )
                kit.page_header(project_name, "Lista")
            quick_add(
                user,
                f"Adicionar em {project_name}",
                {"project_id": lista},
                lambda: content.refresh(),
            )
        else:
            kit.page_header("Todas as tarefas", "Pesquise, filtre e organize")
        _filter_bar(state, lambda: content.refresh(), extended=True)
        content()


@ui.page("/concluidas", title=f"{APP_NAME} · Concluídas")
def completed_page() -> None:
    user = require_user()
    if user is None:
        return
    state: dict[str, Any] = {"limit": PAGE_SIZE}

    @ui.refreshable
    def content() -> None:
        with session_scope() as session:
            tasks, total = task_service.query_tasks(
                session,
                _flt(state, view="completed", sort="completed", limit=state["limit"]),
            )
        if not tasks:
            kit.empty_state(
                "task_alt",
                "Nenhuma tarefa concluída",
                "As tarefas finalizadas aparecerão aqui.",
            )
            return
        kit.section_head("Concluídas", total)
        task_rows(user, tasks, content.refresh)
        if total > len(tasks):

            def more() -> None:
                state["limit"] += PAGE_SIZE
                content.refresh()

            with ui.row().classes("w-full justify-center mt-4"):
                kit.soft_button("Carregar mais", more)

    with shell(user, "completed", on_change=lambda: content.refresh()):
        kit.page_header("Concluídas", "Toque no círculo para reabrir uma tarefa")
        with ui.row().classes("w-full mt-6"):

            def on_search(event: Any) -> None:
                state["search"] = event.value or None
                content.refresh()

            kit.search_input("Pesquisar concluídas", on_change=on_search).classes(
                "w-72 max-sm:w-full"
            )
        content()
