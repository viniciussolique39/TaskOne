"""Calendário, Kanban, Lembretes e Modo foco."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from dateutil.relativedelta import relativedelta
from nicegui import ui

from server.database.session import session_scope
from server.models import Task
from server.services import (
    focus_service,
    reminder_service,
    settings_service,
    task_service,
)
from server.services.task_service import TaskFilter
from server.web import formatting
from server.web.components import kit
from server.web.components.task_form import open_task_dialog
from server.web.components.task_list import task_rows
from server.web.layouts.shell import shell
from server.web.session import require_user
from shared.constants import APP_NAME, PRIORITY_LABELS, TaskStatus

MAX_EVENTS_PER_CELL = 4
KANBAN_COLUMNS = (
    (TaskStatus.PENDING, "A fazer", "radio_button_unchecked", "var(--t1-muted)"),
    (TaskStatus.IN_PROGRESS, "Em andamento", "autorenew", "var(--t1-primary)"),
    (TaskStatus.DONE, "Concluído", "task_alt", "var(--t1-success)"),
)
KANBAN_DONE_LIMIT = 30


# --------------------------------------------------------------------------
# Calendário
# --------------------------------------------------------------------------


@ui.page("/calendario", title=f"{APP_NAME} · Calendário")
def calendar_page() -> None:
    user = require_user()
    if user is None:
        return
    state: dict[str, Any] = {"mode": "month", "anchor": date.today(), "drag": None}

    def shift(step: int) -> None:
        unit = {
            "day": relativedelta(days=step),
            "week": relativedelta(weeks=step),
            "month": relativedelta(months=step),
        }[state["mode"]]
        state["anchor"] = state["anchor"] + unit
        view.refresh()

    def go_today() -> None:
        state["anchor"] = date.today()
        view.refresh()

    def reschedule(day: date) -> None:
        task_id = state.get("drag")
        state["drag"] = None
        if not task_id:
            return
        with session_scope() as session:
            task_service.reschedule_task(session, user.actor, task_id, day.isoformat())
        kit.notify_ok(f"Tarefa movida para {day.strftime('%d/%m')}")
        view.refresh()

    def event_chip(task: Task) -> None:
        css = "t1-cal-event"
        if task.status == TaskStatus.DONE:
            css += " done"
        elif task.priority == "urgent":
            css += " urgent"
        chip = ui.label(
            (f"{task.due_time} " if task.due_time else "") + task.title
        ).classes(css)
        chip.props("draggable=true").tooltip(task.title)
        chip.on("dragstart", lambda tid=task.id: state.update(drag=tid))
        chip.on(
            "click.stop",
            lambda tid=task.id: open_task_dialog(
                user, task_id=tid, on_saved=view.refresh
            ),
        )

    def day_cell(day: date, tasks: list[Task], other: bool, tall: bool = False) -> None:
        css = (
            "t1-cal-cell"
            + (" other" if other else "")
            + (" today" if day == date.today() else "")
        )
        cell = ui.element("div").classes(css)
        if tall:
            cell.style("min-height: 420px")
        cell.on("dragover.prevent", lambda: None)
        cell.on("dragenter", lambda c=cell: c.classes(add="drag-over"))
        cell.on("dragleave", lambda c=cell: c.classes(remove="drag-over"))
        cell.on("drop", lambda d=day: reschedule(d))
        cell.on(
            "dblclick",
            lambda d=day: open_task_dialog(
                user, defaults={"due_date": d.isoformat()}, on_saved=view.refresh
            ),
        )
        with cell:
            ui.label(str(day.day)).classes("t1-cal-day")
            limit = len(tasks) if tall else MAX_EVENTS_PER_CELL
            for task in tasks[:limit]:
                event_chip(task)
            if len(tasks) > limit:
                ui.label(f"+{len(tasks) - limit} mais").classes("t1-caption px-1 mt-1")

    @ui.refreshable
    def view() -> None:
        anchor: date = state["anchor"]
        mode = state["mode"]
        if mode == "month":
            first = anchor.replace(day=1)
            start = formatting.week_start(first)
            last = (first + relativedelta(months=1)) - timedelta(days=1)
            end = formatting.week_start(last) + timedelta(days=6)
            title = f"{formatting.MONTHS[anchor.month - 1].capitalize()} {anchor.year}"
        elif mode == "week":
            start = formatting.week_start(anchor)
            end = start + timedelta(days=6)
            title = f"{start.strftime('%d/%m')} – {end.strftime('%d/%m/%Y')}"
        else:
            start = end = anchor
            title = formatting.long_date(anchor)
        with session_scope() as session:
            tasks = task_service.tasks_between(
                session, start.isoformat(), end.isoformat()
            )
        by_day: dict[str, list[Task]] = {}
        for task in tasks:
            by_day.setdefault(task.due_date or "", []).append(task)

        with ui.row().classes("w-full items-center gap-2 mt-6"):
            ui.label(title).classes("t1-title mr-2")
            kit.icon_button("chevron_left", lambda: shift(-1), "Anterior")
            kit.icon_button("chevron_right", lambda: shift(1), "Próximo")
            kit.soft_button("Hoje", go_today).props("dense").classes("px-3")
            ui.space()

            def set_mode(event: Any) -> None:
                state["mode"] = event.value
                view.refresh()

            ui.toggle(
                {"day": "Dia", "week": "Semana", "month": "Mês"},
                value=mode,
                on_change=set_mode,
            ).props("no-caps unelevated dense toggle-color=primary")
        if mode == "day":
            day_tasks = by_day.get(anchor.isoformat(), [])
            ui.element("div").classes("h-4")
            if day_tasks:
                task_rows(user, day_tasks, view.refresh)
            else:
                kit.empty_state(
                    "event_available",
                    "Nenhuma tarefa neste dia",
                    "Use “Nova tarefa” para agendar.",
                )
            return
        with (
            ui.element("div").classes("t1-card w-full mt-4 overflow-hidden t1-fade-in"),
            ui.element("div").classes("t1-cal"),
        ):
            for name in formatting.WEEKDAYS_SHORT:
                ui.label(name).classes("t1-cal-head")
            current = start
            while current <= end:
                day_cell(
                    current,
                    by_day.get(current.isoformat(), []),
                    other=mode == "month" and current.month != anchor.month,
                    tall=mode == "week",
                )
                current += timedelta(days=1)
        ui.label(
            "Arraste uma tarefa para outro dia para reagendar · clique duplo em um dia para criar."
        ).classes("t1-caption mt-3 px-1")

    with shell(user, "calendar", on_change=lambda: view.refresh(), wide=True):
        kit.page_header("Calendário", "Visualize e reorganize suas tarefas por data")
        view()


# --------------------------------------------------------------------------
# Kanban
# --------------------------------------------------------------------------


@ui.page("/kanban", title=f"{APP_NAME} · Kanban")
def kanban_page() -> None:
    user = require_user()
    if user is None:
        return
    state: dict[str, Any] = {"drag": None}

    def move(task_id: str | None, status: str) -> None:
        state["drag"] = None
        if not task_id:
            return
        with session_scope() as session:
            task = session.get(Task, task_id)
            if task is None or task.status == status:
                board.refresh()
                return
            task_service.move_task(session, user.actor, task_id, status)
        board.refresh()

    def card(task: Task) -> None:
        element = ui.element("div").classes("t1-kcard").props("draggable=true")
        element.on("dragstart", lambda tid=task.id: state.update(drag=tid))
        element.on(
            "click",
            lambda tid=task.id: open_task_dialog(
                user, task_id=tid, on_saved=board.refresh
            ),
        )
        with element:
            with ui.row().classes("w-full items-start no-wrap gap-2"):
                ui.label(task.title).classes(
                    "text-[14px] font-medium flex-1"
                    + (" line-through t1-muted" if task.status == "done" else "")
                )
                with kit.icon_button("more_horiz").on("click.stop", lambda: None):
                    with ui.menu().props("auto-close"):
                        for status, label, _, _ in KANBAN_COLUMNS:
                            if status != task.status:
                                ui.menu_item(
                                    f"Mover para {label}",
                                    lambda s=status, tid=task.id: move(tid, s),
                                )
            with ui.row().classes("items-center gap-3 mt-2 t1-task-meta"):
                if task.due_date:
                    label, css = formatting.relative_day(task.due_date)
                    with ui.element("span").classes(
                        f"t1-meta {css if task.status != 'done' else ''}"
                    ):
                        ui.icon("event")
                        ui.label(label)
                if task.priority in ("high", "urgent"):
                    with ui.element("span").classes(f"t1-meta t1-flag-{task.priority}"):
                        ui.icon("flag")
                        ui.label(PRIORITY_LABELS[task.priority])

    @ui.refreshable
    def board() -> None:
        with session_scope() as session:
            columns = {}
            for status, *_ in KANBAN_COLUMNS:
                sort = "completed" if status == TaskStatus.DONE else "priority"
                limit = KANBAN_DONE_LIMIT if status == TaskStatus.DONE else 500
                tasks, total = task_service.query_tasks(
                    session, TaskFilter(status=status, sort=sort, limit=limit)
                )
                columns[status] = (tasks, total)
        with ui.element("div").classes("t1-board w-full mt-6 t1-fade-in"):
            for status, label, icon, color in KANBAN_COLUMNS:
                tasks, total = columns[status]
                column = ui.element("div").classes("t1-column")
                column.on("dragover.prevent", lambda: None)
                column.on("dragenter", lambda c=column: c.classes(add="drag-over"))
                column.on("dragleave", lambda c=column: c.classes(remove="drag-over"))
                column.on("drop", lambda s=status: move(state.get("drag"), s))
                with column:
                    with ui.element("div").classes("t1-column-head"):
                        ui.icon(icon).classes("text-[18px]").style(f"color:{color}")
                        ui.label(label)
                        ui.label(str(total)).classes("t1-caption t1-num")
                    for task in tasks:
                        card(task)
                    if not tasks:
                        ui.label("Arraste tarefas para cá").classes(
                            "t1-caption text-center w-full py-6"
                        )

    with shell(user, "kanban", on_change=lambda: board.refresh(), wide=True):
        kit.page_header("Kanban", "Arraste os cartões entre as colunas")
        board()


# --------------------------------------------------------------------------
# Lembretes
# --------------------------------------------------------------------------


@ui.page("/lembretes", title=f"{APP_NAME} · Lembretes")
def reminders_page() -> None:
    user = require_user()
    if user is None:
        return
    state = {"history": False}

    def open_form(
        reminder_id: str | None = None, title: str = "", moment: datetime | None = None
    ) -> None:
        dialog, body, foot = kit.dialog_card(
            "Editar lembrete" if reminder_id else "Novo lembrete", "t1-dialog-sm"
        )
        local = (moment or datetime.now() + timedelta(hours=1)).astimezone()
        with body:
            name = (
                ui.input("Título", value=title)
                .props("outlined autofocus")
                .classes("w-full")
            )
            with ui.row().classes("w-full gap-3 mt-3 no-wrap"):
                day = ui.input("Data", value=local.date().isoformat()).props(
                    "outlined type=date stack-label"
                )
                day.classes("flex-1")
                hour = ui.input("Horário", value=local.strftime("%H:%M")).props(
                    "outlined type=time stack-label"
                )
                hour.classes("w-36")

        def save() -> None:
            try:
                when = datetime.fromisoformat(f"{day.value}T{hour.value}").astimezone()
            except ValueError:
                kit.notify_error("Data ou horário inválido.")
                return

            def action() -> None:
                with session_scope() as session:
                    if reminder_id:
                        reminder_service.update_reminder(
                            session, user.actor, reminder_id, name.value, when
                        )
                    else:
                        reminder_service.create_reminder(
                            session, user.actor, name.value, when
                        )

            if kit.guard(action, "Lembrete salvo"):
                dialog.close()
                content.refresh()

        with foot:
            kit.ghost_button("Cancelar", dialog.close)
            kit.primary_button("Salvar", save)
        dialog.open()

    def act(action: Any, *args: Any, message: str) -> None:
        with session_scope() as session:
            action(session, user.actor, *args)
        kit.notify_ok(message)
        content.refresh()

    @ui.refreshable
    def content() -> None:
        with session_scope() as session:
            reminders = reminder_service.list_reminders(
                session, include_done=state["history"]
            )
        if not reminders:
            kit.empty_state(
                "notifications_none",
                "Nenhum lembrete",
                "Crie lembretes avulsos ou dentro de uma tarefa.",
            )
            return
        now = datetime.now().astimezone()
        with ui.element("div").classes(
            "t1-card w-full mt-6 overflow-hidden t1-fade-in"
        ):
            for reminder in reminders:
                effective = reminder.snoozed_until or reminder.remind_at
                late = effective <= now and not reminder.dismissed_at
                with ui.element("div").classes("t1-row-item"):
                    ui.icon(
                        "notifications_active" if late else "notifications_none"
                    ).classes("text-[20px]").style(
                        f"color: var({'--t1-warning' if late else '--t1-muted'})"
                    )
                    with ui.column().classes("gap-0 flex-1 min-w-0"):
                        ui.label(reminder.title).classes(
                            "text-[14.5px] font-medium truncate"
                        )
                        sub = formatting.date_time(effective)
                        if reminder.snoozed_until:
                            sub += " · adiado"
                        if reminder.dismissed_at:
                            sub += " · concluído"
                        ui.label(sub).classes("t1-caption")
                    if not reminder.dismissed_at:
                        with kit.icon_button("snooze", tooltip="Adiar"):
                            with ui.menu().props("auto-close"):
                                for minutes, label in (
                                    (10, "10 minutos"),
                                    (60, "1 hora"),
                                    (1440, "Amanhã"),
                                ):
                                    ui.menu_item(
                                        label,
                                        lambda m=minutes, rid=reminder.id: act(
                                            reminder_service.snooze,
                                            rid,
                                            m,
                                            message="Lembrete adiado",
                                        ),
                                    )
                        kit.icon_button(
                            "done",
                            lambda rid=reminder.id: act(
                                reminder_service.dismiss,
                                rid,
                                message="Lembrete concluído",
                            ),
                            "Concluir",
                        )
                    kit.icon_button(
                        "edit",
                        lambda r=reminder: open_form(r.id, r.title, r.remind_at),
                        "Editar",
                    )
                    kit.icon_button(
                        "delete_outline",
                        lambda rid=reminder.id: act(
                            reminder_service.delete_reminder,
                            rid,
                            message="Lembrete excluído",
                        ),
                        "Excluir",
                    )

    def toggle_history(event: Any) -> None:
        state["history"] = event.value
        content.refresh()

    with shell(user, "reminders", on_change=lambda: content.refresh()):
        with kit.page_header(
            "Lembretes", "Notificações locais, sem depender da internet"
        ):
            kit.primary_button("Novo lembrete", lambda: open_form(), icon="add_alert")
        ui.switch("Mostrar histórico", on_change=toggle_history).classes("mt-4")
        content()


# --------------------------------------------------------------------------
# Modo foco
# --------------------------------------------------------------------------


@ui.page("/foco", title=f"{APP_NAME} · Modo foco")
def focus_page() -> None:
    user = require_user()
    if user is None:
        return
    with session_scope() as session:
        prefs = focus_service.preferences(session)
        open_tasks, _ = task_service.query_tasks(
            session, TaskFilter(view="all", status=None, limit=200)
        )
    task_options = {
        t.id: t.title for t in open_tasks if t.status in ("pending", "in_progress")
    }
    state: dict[str, Any] = {"kind": "focus", "minutes": prefs["focus"]}

    def act(action: Any, *args: Any) -> None:
        kit.guard(lambda: _run(action, *args))
        timer_view.refresh()
        history.refresh()

    def _run(action: Any, *args: Any) -> None:
        with session_scope() as session:
            action(session, user.actor, *args)

    @ui.refreshable
    def timer_view() -> None:
        with session_scope() as session:
            active = focus_service.active_session(session)
            elapsed = focus_service.elapsed(active) if active else 0
            linked_task = (
                session.get(Task, active.task_id) if active and active.task_id else None
            )
            linked = linked_task.title if linked_task else None
        planned = (active.planned_minutes if active else state["minutes"]) * 60
        remaining = max(planned - elapsed, 0)
        with ui.element("div").classes(
            "t1-card w-full mt-6 py-12 px-6 flex flex-col items-center t1-fade-in"
        ):
            kind = active.kind if active else state["kind"]
            kit.badge(
                "Foco" if kind == "focus" else "Intervalo",
                "info" if kind == "focus" else "success",
            )
            clock = ui.label(_mmss(remaining)).classes("t1-timer mt-5")
            if linked:
                ui.label(linked).classes("t1-subtitle mt-3")
            percent = (elapsed / planned * 100) if planned else 0
            with ui.element("div").classes("w-full max-w-md mt-6"):
                kit.progress(percent)
            with ui.row().classes("gap-2 mt-8"):
                if active is None:
                    kit.primary_button(
                        "Iniciar",
                        lambda: act(
                            focus_service.start,
                            state["minutes"],
                            state["kind"],
                            task_select.value,
                        ),
                        icon="play_arrow",
                    ).classes("px-6 h-11")
                elif active.status == "running":
                    kit.soft_button(
                        "Pausar",
                        lambda: act(focus_service.pause, active.id),
                        icon="pause",
                    ).classes("h-11")
                    kit.primary_button(
                        "Finalizar",
                        lambda: act(focus_service.finish, active.id),
                        icon="stop",
                    ).classes("h-11")
                else:
                    kit.primary_button(
                        "Retomar",
                        lambda: act(focus_service.resume, active.id),
                        icon="play_arrow",
                    ).classes("h-11")
                    kit.soft_button(
                        "Finalizar",
                        lambda: act(focus_service.finish, active.id),
                        icon="stop",
                    ).classes("h-11")
                if active is not None:
                    kit.ghost_button(
                        "Cancelar", lambda: act(focus_service.finish, active.id, True)
                    ).classes("h-11")

            if active is not None and active.status == "running":
                started = datetime.now()

                def tick() -> None:
                    passed = int((datetime.now() - started).total_seconds())
                    left = max(remaining - passed, 0)
                    clock.text = _mmss(left)
                    if left == 0:
                        ticker.deactivate()
                        act(focus_service.finish, active.id)
                        ui.notify(
                            "Sessão concluída! Hora de uma pausa.", type="positive"
                        )

                ticker = ui.timer(1.0, tick)

    def set_kind(event: Any) -> None:
        state["kind"] = "focus" if event.value == "focus" else "break"
        state["minutes"] = {
            "focus": prefs["focus"],
            "short": prefs["short_break"],
            "long": prefs["long_break"],
        }[event.value]
        timer_view.refresh()

    @ui.refreshable
    def history() -> None:
        with session_scope() as session:
            sessions = focus_service.history(session, limit=15)
        kit.section_head("Sessões anteriores", len(sessions))
        if not sessions:
            ui.label("Nenhuma sessão registrada ainda.").classes("t1-subtitle px-1")
            return
        tones = {
            "completed": ("Concluída", "success"),
            "cancelled": ("Cancelada", "neutral"),
            "running": ("Em andamento", "info"),
            "paused": ("Pausada", "warning"),
        }
        with ui.element("div").classes("t1-card w-full overflow-hidden"):
            for item in sessions:
                with ui.element("div").classes("t1-row-item"):
                    ui.icon("timer" if item.kind == "focus" else "coffee").classes(
                        "t1-muted text-[20px]"
                    )
                    with ui.column().classes("gap-0 flex-1"):
                        ui.label(
                            f"{'Foco' if item.kind == 'focus' else 'Intervalo'} · "
                            f"{item.elapsed_seconds // 60} de {item.planned_minutes} min"
                        ).classes("text-[14px] font-medium")
                        ui.label(formatting.date_time(item.started_at)).classes(
                            "t1-caption"
                        )
                    label, tone = tones.get(item.status, (item.status, "neutral"))
                    kit.badge(label, tone)

    def save_prefs() -> None:
        values = {
            "focus": int(focus_in.value or 25),
            "short_break": int(short_in.value or 5),
            "long_break": int(long_in.value or 15),
        }
        if not all(1 <= v <= focus_service.MAX_MINUTES for v in values.values()):
            kit.notify_error("Durações devem estar entre 1 e 240 minutos.")
            return
        with session_scope() as session:
            settings_service.put(session, user.actor, "focus", values)
        prefs.update(values)
        kit.notify_ok("Durações salvas")

    with shell(user, "focus"):
        kit.page_header("Modo foco", "Técnica Pomodoro para manter a concentração")
        with ui.row().classes("w-full items-center gap-3 mt-6"):
            ui.toggle(
                {
                    "focus": f"Foco · {prefs['focus']} min",
                    "short": f"Pausa curta · {prefs['short_break']} min",
                    "long": f"Pausa longa · {prefs['long_break']} min",
                },
                value="focus",
                on_change=set_kind,
            ).props("no-caps unelevated dense toggle-color=primary")
            ui.space()
            task_select = ui.select(
                task_options, label="Vincular tarefa", clearable=True, with_input=True
            )
            task_select.props("outlined dense options-dense").classes(
                "w-72 max-sm:w-full"
            )
        timer_view()
        with ui.expansion("Configurar durações", icon="tune").classes("w-full mt-4"):
            with ui.row().classes("gap-3 items-center"):
                focus_in = ui.number(
                    "Foco (min)", value=prefs["focus"], min=1, max=240, format="%d"
                ).props("outlined dense")
                short_in = ui.number(
                    "Pausa curta",
                    value=prefs["short_break"],
                    min=1,
                    max=240,
                    format="%d",
                ).props("outlined dense")
                long_in = ui.number(
                    "Pausa longa",
                    value=prefs["long_break"],
                    min=1,
                    max=240,
                    format="%d",
                ).props("outlined dense")
                kit.soft_button("Salvar", save_prefs)
        history()


def _mmss(seconds: int) -> str:
    return f"{seconds // 60:02d}:{seconds % 60:02d}"
