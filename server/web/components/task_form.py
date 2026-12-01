"""Diálogo de cadastro e edição de tarefas."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import date, datetime
from typing import Any

from nicegui import events, ui

from server.core.exceptions import TaskOneError
from server.database.session import session_scope
from server.models import Category, Project, Tag, Task
from server.services import (
    attachment_service,
    catalog_service,
    recurrence_service,
    reminder_service,
    task_service,
)
from server.web import formatting
from server.web.components import kit
from server.web.session import CurrentUser
from shared.constants import (
    FREQUENCY_LABELS,
    PRIORITY_LABELS,
    STATUS_LABELS,
    TaskStatus,
)

ACCEPT = ",".join(sorted(attachment_service.ALLOWED_EXTENSIONS))
WEEKDAY_OPTIONS = {0: "Seg", 1: "Ter", 2: "Qua", 3: "Qui", 4: "Sex", 5: "Sáb", 6: "Dom"}


def _options(session: Any) -> tuple[dict[str, str], dict[str, str], dict[str, str]]:
    projects = {p.id: p.name for p in catalog_service.list_items(session, Project)}
    categories = {c.id: c.name for c in catalog_service.list_items(session, Category)}
    tags = {t.id: t.name for t in catalog_service.list_items(session, Tag)}
    return projects, categories, tags


def open_task_dialog(
    user: CurrentUser,
    task_id: str | None = None,
    defaults: dict[str, Any] | None = None,
    on_saved: Callable[[], Any] | None = None,
) -> None:
    """Abre o formulário. O UUID é gerado na abertura (proteção contra reenvio)."""
    record_id = task_id or str(uuid.uuid4())
    editing = task_id is not None
    with session_scope() as session:
        projects, categories, tags = _options(session)
        task = session.get(Task, task_id) if task_id else None
        tag_ids = task_service.active_tag_ids(session, task_id) if task_id else []
    if editing and task is None:
        kit.notify_error("Tarefa não encontrada.")
        return
    initial = {**(defaults or {})}
    if task is not None:
        initial = {name: getattr(task, name) for name in task_service.EDITABLE_FIELDS}
        initial["status"] = task.status

    dialog, body, foot = kit.dialog_card("Editar tarefa" if editing else "Nova tarefa")
    state: dict[str, Any] = {"confirmed_similar": False, "busy": False}

    with body:
        title = ui.input(
            placeholder="O que precisa ser feito?", value=initial.get("title", "")
        )
        title.props("borderless autofocus").classes("w-full t1-title-input")
        description = ui.textarea(
            placeholder="Descrição", value=initial.get("description") or ""
        )
        description.props("borderless autogrow").classes("w-full -mt-2 text-[14px]")
        ui.element("div").classes("t1-divider my-2")
        with ui.grid(columns=2).classes("w-full gap-3 max-sm:grid-cols-1"):
            project = ui.select(
                projects,
                label="Lista ou projeto",
                value=initial.get("project_id"),
                clearable=True,
            )
            project.props("outlined dense options-dense")
            category = ui.select(
                categories,
                label="Categoria",
                value=initial.get("category_id"),
                clearable=True,
            )
            category.props("outlined dense options-dense")
            start = ui.input("Início", value=initial.get("start_date") or "").props(
                "outlined dense type=date stack-label"
            )
            due = ui.input("Vencimento", value=initial.get("due_date") or "").props(
                "outlined dense type=date stack-label"
            )
            due_time = ui.input("Horário", value=initial.get("due_time") or "").props(
                "outlined dense type=time stack-label"
            )
            tag_select = ui.select(
                tags, label="Etiquetas", value=tag_ids, multiple=True, clearable=True
            )
            tag_select.props("outlined dense use-chips options-dense")
        ui.label("Prioridade").classes("t1-caption mt-4 mb-1")
        priority = ui.toggle(
            dict(PRIORITY_LABELS), value=initial.get("priority") or "medium"
        )
        priority.props("no-caps unelevated toggle-color=primary dense spread").classes(
            "w-full"
        )
        with ui.row().classes("w-full items-center justify-between mt-3"):
            favorite = ui.switch("Favorita", value=bool(initial.get("is_favorite")))
            status = None
            if editing:
                status = (
                    ui.select(
                        {k: v for k, v in STATUS_LABELS.items()},
                        value=initial.get("status"),
                        label="Status",
                    )
                    .props("outlined dense options-dense")
                    .classes("w-48")
                )
        with (
            ui.expansion("Observações", icon="sticky_note_2")
            .classes("w-full mt-2")
            .props("dense")
        ):
            notes = (
                ui.textarea(value=initial.get("notes") or "")
                .props("outlined autogrow")
                .classes("w-full")
            )
        if editing:
            _subtasks_section(user, record_id)
            _reminders_section(user, record_id, initial.get("title", ""))
            _recurrence_section(user, record_id, initial.get("due_date"))
            _attachments_section(user, record_id)
        warning = ui.element("div").classes("w-full")

    def collect() -> dict[str, Any]:
        return {
            "title": title.value,
            "description": description.value,
            "notes": notes.value,
            "project_id": project.value,
            "category_id": category.value,
            "priority": priority.value,
            "start_date": start.value or None,
            "due_date": due.value or None,
            "due_time": due_time.value or None,
            "is_favorite": favorite.value,
        }

    def show_similar(matches: list[Any]) -> None:
        warning.clear()
        with (
            warning,
            ui.element("div")
            .classes("t1-card t1-card-pad mt-3")
            .style(
                "border-color: var(--t1-warning); background: var(--t1-warning-soft)"
            ),
        ):
            with ui.row().classes("items-center gap-2 no-wrap"):
                ui.icon("content_copy").classes("text-[18px]").style(
                    "color: var(--t1-warning)"
                )
                ui.label("Possível tarefa duplicada").classes("font-semibold")
            for match in matches[:3]:
                ui.label(f"“{match.title}” — {match.score:.0f}% semelhante").classes(
                    "t1-caption ml-7"
                )
            ui.label("Clique em Salvar novamente para cadastrar mesmo assim.").classes(
                "t1-caption ml-7 mt-1"
            )

    def save() -> None:
        if state["busy"]:
            return
        state["busy"] = True
        save_button.props("loading")
        try:
            data = collect()
            with session_scope() as session:
                if editing:
                    task_service.update_task(session, user.actor, record_id, data)
                    if status is not None and status.value != initial.get("status"):
                        _apply_status(session, user, record_id, status.value)
                    task_service.set_task_tags(
                        session, user.actor, record_id, tag_select.value or []
                    )
                else:
                    if not state["confirmed_similar"]:
                        matches = task_service.find_similar_tasks(
                            session,
                            task_service.clean_task_values({"title": data["title"]})[
                                "title"
                            ],
                            data["due_date"],
                            data["project_id"],
                            data["category_id"],
                            data["due_time"],
                        )
                        if matches:
                            state["confirmed_similar"] = True
                            show_similar(matches)
                            return
                    task_service.create_task(
                        session,
                        user.actor,
                        data,
                        record_id=record_id,
                        tag_ids=tag_select.value or [],
                    )
        except TaskOneError as exc:
            kit.notify_error(str(exc))
            return
        finally:
            state["busy"] = False
            save_button.props(remove="loading")
        dialog.close()
        kit.notify_ok("Tarefa salva" if editing else "Tarefa criada")
        if on_saved:
            on_saved()

    async def remove() -> None:
        if await kit.confirm(
            "Excluir tarefa?",
            "Ela ficará disponível na lixeira para restauração.",
            "Excluir",
            danger=True,
        ):
            with session_scope() as session:
                task_service.delete_task(session, user.actor, record_id)
            dialog.close()
            kit.notify_ok("Tarefa movida para a lixeira")
            if on_saved:
                on_saved()

    with foot:
        if editing:
            kit.ghost_button("Excluir", remove, icon="delete_outline").classes(
                "mr-auto"
            ).style("color: var(--t1-danger) !important")
        kit.ghost_button("Cancelar", dialog.close)
        save_button = kit.primary_button("Salvar", save)
    title.on("keydown.enter", save)
    dialog.on("hide", dialog.delete)
    dialog.open()


def _apply_status(session: Any, user: CurrentUser, task_id: str, value: str) -> None:
    if value == TaskStatus.DONE:
        task_service.complete_task(session, user.actor, task_id)
    elif value == TaskStatus.ARCHIVED:
        task_service.archive_task(session, user.actor, task_id)
    else:
        task_service.move_task(session, user.actor, task_id, value)


def _subtasks_section(user: CurrentUser, task_id: str) -> None:
    ui.label("Subtarefas").classes("t1-overline mt-5 mb-1")

    @ui.refreshable
    def items() -> None:
        with session_scope() as session:
            subtasks = task_service.list_subtasks(session, task_id)
        for subtask in subtasks:
            with ui.row().classes("items-center w-full gap-2 no-wrap py-0.5"):
                ui.checkbox(
                    value=subtask.done,
                    on_change=lambda e, sid=subtask.id: _toggle_subtask(
                        user, sid, e.value
                    ),
                ).props("dense")
                ui.label(subtask.title).classes(
                    "flex-1 text-[14px]"
                    + (" line-through t1-muted" if subtask.done else "")
                )
                kit.icon_button(
                    "close",
                    lambda sid=subtask.id: _remove_subtask(user, sid, items.refresh),
                    "Remover",
                )

    items()
    new = (
        ui.input(placeholder="Adicionar subtarefa")
        .props("dense borderless")
        .classes("w-full")
    )

    def add() -> None:
        if not (new.value or "").strip():
            return
        if kit.guard(lambda: _add_subtask(user, task_id, new.value)):
            new.value = ""
            items.refresh()

    new.on("keydown.enter", add)
    with new.add_slot("prepend"):
        ui.icon("add").classes("text-[18px] t1-muted")


def _add_subtask(user: CurrentUser, task_id: str, title: str) -> None:
    with session_scope() as session:
        task_service.add_subtask(session, user.actor, task_id, title)


def _toggle_subtask(user: CurrentUser, subtask_id: str, done: bool) -> None:
    with session_scope() as session:
        task_service.update_subtask(session, user.actor, subtask_id, done=done)


def _remove_subtask(
    user: CurrentUser, subtask_id: str, refresh: Callable[[], Any]
) -> None:
    with session_scope() as session:
        task_service.delete_subtask(session, user.actor, subtask_id)
    refresh()


def _reminders_section(user: CurrentUser, task_id: str, title: str) -> None:
    ui.label("Lembretes").classes("t1-overline mt-5 mb-1")

    @ui.refreshable
    def items() -> None:
        with session_scope() as session:
            reminders = reminder_service.reminders_for_task(session, task_id)
        for reminder in reminders:
            with ui.row().classes("items-center w-full gap-2 no-wrap py-0.5"):
                ui.icon(
                    "notifications"
                    if not reminder.dismissed_at
                    else "notifications_off"
                ).classes("t1-muted")
                ui.label(formatting.date_time(reminder.remind_at)).classes(
                    "flex-1 text-[14px]"
                )
                kit.icon_button(
                    "close",
                    lambda rid=reminder.id: _remove_reminder(user, rid, items.refresh),
                    "Remover",
                )

    items()
    with ui.row().classes("items-center gap-2 w-full no-wrap"):
        day = (
            ui.input(value=date.today().isoformat())
            .props("dense outlined type=date")
            .classes("flex-1")
        )
        hour = ui.input(value="09:00").props("dense outlined type=time").classes("w-32")

        def add() -> None:
            try:
                moment = datetime.fromisoformat(
                    f"{day.value}T{hour.value}"
                ).astimezone()
            except ValueError:
                kit.notify_error("Data ou horário inválido.")
                return
            if kit.guard(lambda: _add_reminder(user, task_id, title, moment)):
                items.refresh()

        kit.soft_button("Adicionar", add, icon="add_alert").props("dense")


def _add_reminder(
    user: CurrentUser, task_id: str, title: str, moment: datetime
) -> None:
    with session_scope() as session:
        reminder_service.create_reminder(
            session, user.actor, title or "Lembrete", moment, task_id
        )


def _remove_reminder(
    user: CurrentUser, reminder_id: str, refresh: Callable[[], Any]
) -> None:
    with session_scope() as session:
        reminder_service.delete_reminder(session, user.actor, reminder_id)
    refresh()


def _recurrence_section(user: CurrentUser, task_id: str, due_date: str | None) -> None:
    with session_scope() as session:
        task = session.get(Task, task_id)
        rule = recurrence_service.rule_for_task(session, task) if task else None
    with (
        ui.expansion(
            "Recorrência"
            + (f" · {FREQUENCY_LABELS.get(rule.frequency, '')}" if rule else ""),
            icon="repeat",
        )
        .classes("w-full mt-4")
        .props("dense")
    ):
        with ui.grid(columns=2).classes("w-full gap-3 max-sm:grid-cols-1"):
            frequency = ui.select(
                dict(FREQUENCY_LABELS),
                label="Frequência",
                value=rule.frequency if rule else "weekly",
            )
            frequency.props("outlined dense")
            interval = ui.number(
                "A cada",
                value=rule.interval if rule else 1,
                min=1,
                max=365,
                format="%d",
            )
            interval.props("outlined dense")
            start = ui.input(
                "Início",
                value=(rule.start_date if rule else due_date)
                or date.today().isoformat(),
            )
            start.props("outlined dense type=date stack-label")
            end = ui.input(
                "Término (opcional)", value=(rule.end_date if rule else "") or ""
            )
            end.props("outlined dense type=date stack-label")
        weekdays = (
            ui.select(
                WEEKDAY_OPTIONS,
                label="Dias da semana (personalizada)",
                multiple=True,
                value=[int(d) for d in rule.weekdays.split(",")]
                if rule and rule.weekdays
                else [],
            )
            .props("outlined dense use-chips")
            .classes("w-full mt-3")
        )

        def save_rule() -> None:
            data = {
                "frequency": frequency.value,
                "interval": int(interval.value or 1),
                "start_date": start.value,
                "end_date": end.value or None,
                "weekdays": weekdays.value or [],
            }

            def action() -> None:
                with session_scope() as session:
                    recurrence_service.set_recurrence(
                        session, user.actor, task_id, data
                    )

            kit.guard(action, "Recorrência salva — próximas ocorrências geradas")

        def remove_rule() -> None:
            with session_scope() as session:
                recurrence_service.remove_recurrence(session, user.actor, task_id)
            kit.notify_ok("Recorrência removida")

        with ui.row().classes("gap-2 mt-3"):
            kit.soft_button("Salvar recorrência", save_rule, icon="event_repeat").props(
                "dense"
            )
            if rule:
                kit.ghost_button("Remover", remove_rule).props("dense")


def _attachments_section(user: CurrentUser, task_id: str) -> None:
    ui.label("Anexos").classes("t1-overline mt-5 mb-1")

    @ui.refreshable
    def items() -> None:
        with session_scope() as session:
            attachments = attachment_service.list_attachments(session, task_id)
        for attachment in attachments:
            with ui.row().classes("items-center w-full gap-2 no-wrap py-0.5"):
                ui.icon("attach_file").classes("t1-muted")
                ui.label(attachment.filename).classes("flex-1 text-[14px] truncate")
                ui.label(formatting.human_size(attachment.size_bytes)).classes(
                    "t1-caption"
                )
                kit.icon_button(
                    "download", lambda aid=attachment.id: _download(aid), "Baixar"
                )
                kit.icon_button(
                    "close",
                    lambda aid=attachment.id: _remove_attachment(
                        user, aid, items.refresh
                    ),
                    "Remover",
                )

    items()

    async def upload(event: events.UploadEventArguments) -> None:
        content = await event.file.read()
        if kit.guard(
            lambda: _store(user, task_id, event.file.name, content), "Anexo adicionado"
        ):
            items.refresh()

    ui.upload(on_upload=upload, auto_upload=True, max_file_size=20 * 1024 * 1024).props(
        f'flat bordered dense accept="{ACCEPT}"'
    ).classes("w-full")


def _store(user: CurrentUser, task_id: str, name: str, content: bytes) -> None:
    with session_scope() as session:
        attachment_service.add_attachment(session, user.actor, task_id, name, content)


def _download(attachment_id: str) -> None:
    try:
        with session_scope() as session:
            attachment, data = attachment_service.read_attachment(
                session, attachment_id
            )
            name = attachment.filename
    except TaskOneError as exc:
        kit.notify_error(str(exc))
        return
    ui.download(data, name)


def _remove_attachment(
    user: CurrentUser, attachment_id: str, refresh: Callable[[], Any]
) -> None:
    with session_scope() as session:
        attachment_service.delete_attachment(session, user.actor, attachment_id)
    refresh()
