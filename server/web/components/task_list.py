"""Exibição de tarefas em lista, com ações rápidas."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from nicegui import ui

from server.database.session import session_scope
from server.models import Category, Project, Task
from server.services import task_service
from server.web import formatting
from server.web.components import kit
from server.web.session import CurrentUser
from shared.constants import PRIORITY_LABELS, TaskStatus

PRIORITY_FLAG = {
    "urgent": "t1-flag-urgent",
    "high": "t1-flag-high",
    "medium": "t1-flag-medium",
}


def _lookups(session: Any) -> tuple[dict[str, Project], dict[str, Category]]:
    from sqlalchemy import select

    projects = {p.id: p for p in session.scalars(select(Project))}
    categories = {c.id: c for c in session.scalars(select(Category))}
    return projects, categories


def task_rows(
    user: CurrentUser,
    tasks: list[Task],
    on_change: Callable[[], Any],
    show_project: bool = True,
) -> None:
    """Renderiza um cartão com as tarefas informadas."""
    if not tasks:
        return
    with session_scope() as session:
        projects, categories = _lookups(session)
        tags = task_service.tags_for_tasks(session, [t.id for t in tasks])
        subtask_counts = {t.id: _subtask_progress(session, t.id) for t in tasks}
    with ui.element("div").classes("t1-card t1-task-list w-full t1-fade-in"):
        for task in tasks:
            _task_row(
                user,
                task,
                projects.get(task.project_id or ""),
                categories.get(task.category_id or ""),
                tags.get(task.id, []),
                subtask_counts[task.id],
                on_change,
                show_project,
            )


def _subtask_progress(session: Any, task_id: str) -> tuple[int, int]:
    items = task_service.list_subtasks(session, task_id)
    return sum(1 for s in items if s.done), len(items)


def _task_row(
    user: CurrentUser,
    task: Task,
    project: Project | None,
    category: Category | None,
    tags: list[Any],
    subtasks: tuple[int, int],
    on_change: Callable[[], Any],
    show_project: bool,
) -> None:
    from server.web.components.task_form import open_task_dialog

    done = task.status == TaskStatus.DONE

    def toggle() -> None:
        with session_scope() as session:
            if done:
                task_service.reopen_task(session, user.actor, task.id)
            else:
                task_service.complete_task(session, user.actor, task.id)
        if not done:
            kit.notify_ok("Tarefa concluída")
        on_change()

    def edit() -> None:
        open_task_dialog(user, task_id=task.id, on_saved=on_change)

    def run(action: Callable[[Any, Any, str], Any], message: str) -> None:
        with session_scope() as session:
            action(session, user.actor, task.id)
        kit.notify_ok(message)
        on_change()

    row = ui.element("div").classes("t1-task" + (" done" if done else ""))
    row.on("click", edit)
    with row:
        check = ui.element("div").classes(
            "t1-check" + (" checked" if done else f" p-{task.priority}")
        )
        check.on("click.stop", toggle)
        check.props(
            f"role=checkbox aria-checked={'true' if done else 'false'} tabindex=0"
        )
        with check:
            ui.icon("check")
        with ui.column().classes("gap-0 flex-1 min-w-0"):
            ui.label(task.title).classes("t1-task-title")
            with ui.element("div").classes("t1-task-meta"):
                _meta(task, project, category, tags, subtasks, show_project, done)
        with ui.row().classes("t1-task-actions items-center gap-0 no-wrap"):
            if task.is_favorite:
                ui.icon("star").classes("text-amber-500 text-[16px] mr-1")
            with kit.icon_button("more_horiz").on("click.stop", lambda: None):
                with ui.menu().props("auto-close"):
                    ui.menu_item("Editar", edit)
                    ui.menu_item(
                        "Duplicar",
                        lambda: run(task_service.duplicate_task, "Tarefa duplicada"),
                    )
                    if task.status != TaskStatus.ARCHIVED:
                        ui.menu_item(
                            "Arquivar",
                            lambda: run(task_service.archive_task, "Tarefa arquivada"),
                        )
                    ui.separator()
                    ui.menu_item(
                        "Excluir",
                        lambda: run(
                            task_service.delete_task, "Tarefa movida para a lixeira"
                        ),
                    ).classes("text-red-600")


def _meta(
    task: Task,
    project: Project | None,
    category: Category | None,
    tags: list[Any],
    subtasks: tuple[int, int],
    show_project: bool,
    done: bool,
) -> None:
    label, state = formatting.relative_day(task.due_date)
    if label:
        css = "t1-meta " + ("" if done else state)
        with ui.element("span").classes(css):
            ui.icon("event")
            ui.label(label + (f" · {task.due_time}" if task.due_time else ""))
    elif task.due_time:
        with ui.element("span").classes("t1-meta"):
            ui.icon("schedule")
            ui.label(task.due_time)
    if task.priority in PRIORITY_FLAG and not done:
        with ui.element("span").classes(f"t1-meta {PRIORITY_FLAG[task.priority]}"):
            ui.icon("flag")
            ui.label(PRIORITY_LABELS[task.priority])
    if task.status == TaskStatus.IN_PROGRESS:
        with ui.element("span").classes("t1-meta today"):
            ui.icon("autorenew")
            ui.label("Em andamento")
    if subtasks[1]:
        with ui.element("span").classes("t1-meta"):
            ui.icon("checklist")
            ui.label(f"{subtasks[0]}/{subtasks[1]}")
    if task.recurrence_rule_id:
        with ui.element("span").classes("t1-meta"):
            ui.icon("repeat")
    if show_project and project is not None:
        with ui.element("span").classes("t1-meta"):
            ui.element("span").classes("t1-swatch").style(
                f"background:{project.color};width:8px;height:8px;border-radius:50%"
            )
            ui.label(project.name)
    if category is not None:
        with ui.element("span").classes("t1-chip"):
            ui.element("span").classes("dot").style(f"background:{category.color}")
            ui.label(category.name)
    for tag in tags:
        with ui.element("span").classes("t1-chip"):
            ui.label(f"#{tag.name}")
