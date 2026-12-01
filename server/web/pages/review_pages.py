"""Relatórios, Histórico e Lixeira."""

from __future__ import annotations

from datetime import date, datetime, time
from typing import Any

from nicegui import ui

from server.database.session import session_scope
from server.models import Category, Device, Project, Reminder, Subtask, Tag, Task
from server.services import audit, export_service, records, report_service, task_service
from server.services.task_service import TaskFilter
from server.web import formatting
from server.web.components import kit
from server.web.layouts.shell import shell
from server.web.session import require_user
from shared.constants import APP_NAME, ENTITY_LABELS, OPERATION_LABELS

HISTORY_PAGE = 40
CHART_TEXT = "#71717A"
CHART_GRID = "rgba(113,113,122,0.15)"


def export_menu(flt_factory: Any, label: str = "Exportar") -> None:
    def run(fmt: str) -> None:
        with session_scope() as session:
            result = export_service.EXPORTERS[fmt](session, flt_factory())
        ui.download(result.content, result.filename, result.media_type)
        kit.notify_ok(f"Arquivo {fmt.upper()} gerado")

    with kit.soft_button(label, icon="ios_share"), ui.menu().props("auto-close"):
        for fmt, text in (
            ("pdf", "PDF"),
            ("xlsx", "Excel"),
            ("csv", "CSV"),
            ("json", "JSON"),
            ("ics", "Calendário (ICS)"),
        ):
            ui.menu_item(text, lambda f=fmt: run(f))


@ui.page("/relatorios", title=f"{APP_NAME} · Relatórios")
def reports_page() -> None:
    user = require_user()
    if user is None:
        return
    state = {"period": "week"}

    @ui.refreshable
    def content() -> None:
        start, end = report_service.period_bounds(state["period"])
        with session_scope() as session:
            summary = report_service.summary(session, start, end)
            per_day = (
                report_service.completed_per_day(session, start, end)
                if state["period"] != "day"
                else []
            )
            by_category = report_service.by_category(session)
            by_project = report_service.by_project(session)
        with ui.row().classes("w-full gap-3 mt-6 t1-fade-in"):
            kit.stat(str(summary.total), "Cadastradas no período", "add_task")
            kit.stat(str(summary.done), "Concluídas no período", "task_alt")
            kit.stat(str(summary.pending), "Pendentes (total)", "pending_actions")
            kit.stat(str(summary.overdue), "Atrasadas", "running_with_errors")
        with ui.row().classes("w-full gap-3 mt-3"):
            kit.stat(
                f"{summary.completion_rate:.0f}%", "Taxa de conclusão", "donut_large"
            )
            kit.stat(str(summary.focus_sessions), "Sessões de foco", "timer")
            hours, minutes = divmod(summary.focus_minutes, 60)
            kit.stat(f"{hours}h{minutes:02d}", "Tempo em foco", "schedule")
        if per_day:
            kit.section_head("Concluídas por dia")
            with ui.element("div").classes("t1-card t1-card-pad w-full"):
                labels = [
                    f"{date.fromisoformat(d).day:02d}/{date.fromisoformat(d).month:02d}"
                    for d, _ in per_day
                ]
                ui.echart(
                    {
                        "grid": {"left": 30, "right": 10, "top": 20, "bottom": 30},
                        "tooltip": {"trigger": "axis"},
                        "xAxis": {
                            "type": "category",
                            "data": labels,
                            "axisLine": {"lineStyle": {"color": CHART_GRID}},
                            "axisLabel": {"color": CHART_TEXT},
                            "axisTick": {"show": False},
                        },
                        "yAxis": {
                            "type": "value",
                            "minInterval": 1,
                            "splitLine": {"lineStyle": {"color": CHART_GRID}},
                            "axisLabel": {"color": CHART_TEXT},
                        },
                        "series": [
                            {
                                "type": "bar",
                                "data": [v for _, v in per_day],
                                "barMaxWidth": 28,
                                "itemStyle": {
                                    "color": user.accent,
                                    "borderRadius": [6, 6, 0, 0],
                                },
                            }
                        ],
                    }
                ).classes("w-full h-64")
        with ui.element("div").classes("grid grid-cols-1 md:grid-cols-2 gap-4 w-full"):
            for title, rows in (
                ("Por categoria", by_category),
                ("Por lista/projeto", by_project),
            ):
                with ui.column().classes("gap-0 w-full"):
                    kit.section_head(title)
                    with ui.element("div").classes("t1-card w-full overflow-hidden"):
                        if not rows:
                            ui.label("Sem dados.").classes("t1-subtitle px-4 py-5")
                        for name, total, done in rows:
                            with ui.element("div").classes(
                                "t1-row-item flex-col items-stretch gap-2"
                            ):
                                with ui.row().classes("w-full justify-between"):
                                    ui.label(name).classes("text-[14px] font-medium")
                                    ui.label(f"{done}/{total}").classes(
                                        "t1-caption t1-num"
                                    )
                                kit.progress(done / total * 100 if total else 0)

    def set_period(event: Any) -> None:
        state["period"] = event.value
        content.refresh()

    def current_filter() -> TaskFilter:
        start, end = report_service.period_bounds(state["period"])
        return TaskFilter(
            view="all",
            include_archived=True,
            date_from=start.isoformat(),
            date_to=end.isoformat(),
        )

    with shell(user, "reports"):
        with kit.page_header("Relatórios", "Acompanhe sua produtividade"):
            export_menu(current_filter)
        ui.toggle(
            {"day": "Hoje", "week": "Semana", "month": "Mês"},
            value="week",
            on_change=set_period,
        ).props("no-caps unelevated dense toggle-color=primary").classes("mt-6")
        content()


OPERATION_ICONS = {
    "create": ("add_circle_outline", "--t1-success"),
    "update": ("edit", "--t1-primary"),
    "delete": ("delete_outline", "--t1-danger"),
    "restore": ("restore_from_trash", "--t1-success"),
    "complete": ("task_alt", "--t1-success"),
    "reopen": ("replay", "--t1-warning"),
    "archive": ("inventory_2", "--t1-muted"),
    "move": ("open_with", "--t1-primary"),
    "login": ("login", "--t1-muted"),
    "login_failed": ("gpp_maybe", "--t1-danger"),
    "pairing": ("phonelink", "--t1-primary"),
    "sync": ("sync", "--t1-primary"),
    "backup": ("backup", "--t1-muted"),
}


@ui.page("/historico", title=f"{APP_NAME} · Histórico")
def history_page() -> None:
    user = require_user()
    if user is None:
        return
    state: dict[str, Any] = {"limit": HISTORY_PAGE}
    with session_scope() as session:
        devices = {d.id: d.name for d in session.query(Device).all()}

    def show_details(event: Any) -> None:
        dialog, body, foot = kit.dialog_card(
            OPERATION_LABELS.get(event.operation, event.operation)
        )
        with body:
            with ui.element("div").classes("t1-kv"):
                for key, value in (
                    ("Registro", ENTITY_LABELS.get(event.entity, event.entity)),
                    ("Identificador", event.record_id or "—"),
                    ("Data e hora", formatting.date_time(event.created_at)),
                    ("Origem", (event.origin or "").upper()),
                    ("Dispositivo", devices.get(event.device_id or "", "—")),
                    ("Versão do registro", str(event.record_version or "—")),
                    ("Resultado", event.result),
                    ("Sincronização", event.sync_status),
                    ("Operação", event.operation_id or "—"),
                ):
                    ui.label(key)
                    ui.label(value).classes(
                        "t1-mono" if key in ("Identificador", "Operação") else ""
                    )
            fields = event.changed_fields or []
            if fields:
                ui.label("Campos alterados").classes("t1-overline mt-6 mb-2")
                rows = [
                    {
                        "field": f,
                        "before": _fmt((event.before or {}).get(f)),
                        "after": _fmt((event.after or {}).get(f)),
                    }
                    for f in fields
                ]
                ui.table(
                    columns=[
                        {
                            "name": "field",
                            "label": "Campo",
                            "field": "field",
                            "align": "left",
                        },
                        {
                            "name": "before",
                            "label": "Antes",
                            "field": "before",
                            "align": "left",
                        },
                        {
                            "name": "after",
                            "label": "Depois",
                            "field": "after",
                            "align": "left",
                        },
                    ],
                    rows=rows,
                    row_key="field",
                ).props("flat dense wrap-cells").classes("w-full")
        with foot:
            kit.primary_button("Fechar", dialog.close)
        dialog.open()

    @ui.refreshable
    def content() -> None:
        start = (
            datetime.combine(date.fromisoformat(state["from"]), time.min).astimezone()
            if state.get("from")
            else None
        )
        end = (
            datetime.combine(date.fromisoformat(state["to"]), time.max).astimezone()
            if state.get("to")
            else None
        )
        with session_scope() as session:
            events, total = audit.list_events(
                session,
                entity=state.get("entity"),
                operation=state.get("operation"),
                record_id=(state.get("record") or "").strip() or None,
                device_id=state.get("device"),
                origin=state.get("origin"),
                sync_status=state.get("sync"),
                start=start,
                end=end,
                limit=state["limit"],
            )
        if not events:
            kit.empty_state(
                "history", "Nenhum evento encontrado", "Ajuste os filtros de consulta."
            )
            return
        kit.section_head("Eventos", total)
        with ui.element("div").classes("t1-card w-full overflow-hidden t1-fade-in"):
            for event in events:
                icon, color = OPERATION_ICONS.get(
                    event.operation, ("radio_button_checked", "--t1-muted")
                )
                row = ui.element("div").classes(
                    "t1-row-item cursor-pointer hover:bg-[var(--t1-surface-2)]"
                )
                row.on("click", lambda e=event: show_details(e))
                with row:
                    ui.icon(icon).classes("text-[20px]").style(f"color: var({color})")
                    with ui.column().classes("gap-0 flex-1 min-w-0"):
                        title = OPERATION_LABELS.get(event.operation, event.operation)
                        entity = ENTITY_LABELS.get(event.entity, event.entity)
                        ui.label(f"{title} · {entity}").classes(
                            "text-[14px] font-medium"
                        )
                        detail = event.summary or ""
                        if event.changed_fields and event.operation == "update":
                            detail += f" — {', '.join(event.changed_fields)}"
                        if detail:
                            ui.label(detail).classes("t1-caption truncate")
                    kit.badge(
                        (event.origin or "").upper(),
                        "info" if event.origin == "apk" else "neutral",
                    )
                    if event.result != "success":
                        kit.badge("Falha", "danger")
                    ui.label(formatting.date_time(event.created_at)).classes(
                        "t1-caption t1-num t1-hide-mobile w-32 text-right"
                    )
        if total > len(events):

            def more() -> None:
                state["limit"] += HISTORY_PAGE
                content.refresh()

            with ui.row().classes("w-full justify-center mt-4"):
                kit.soft_button("Carregar mais", more)

    def bind(key: str) -> Any:
        def handler(event: Any) -> None:
            state[key] = event.value or None
            state["limit"] = HISTORY_PAGE
            content.refresh()

        return handler

    with shell(user, "history"):
        kit.page_header("Histórico", "Registro permanente de todas as operações")
        with ui.row().classes("w-full gap-2 mt-6 items-center"):
            ui.input("De", on_change=bind("from")).props(
                "outlined dense type=date stack-label"
            ).classes("w-40")
            ui.input("Até", on_change=bind("to")).props(
                "outlined dense type=date stack-label"
            ).classes("w-40")
            ui.select(
                dict(OPERATION_LABELS),
                label="Operação",
                clearable=True,
                on_change=bind("operation"),
            ).props("outlined dense options-dense").classes("w-44")
            ui.select(
                dict(ENTITY_LABELS),
                label="Registro",
                clearable=True,
                on_change=bind("entity"),
            ).props("outlined dense options-dense").classes("w-40")
            ui.select(
                {"web": "WEB", "apk": "APK", "system": "Sistema"},
                label="Origem",
                clearable=True,
                on_change=bind("origin"),
            ).props("outlined dense").classes("w-32")
            ui.select(
                devices, label="Dispositivo", clearable=True, on_change=bind("device")
            ).props("outlined dense options-dense").classes("w-44")
            ui.select(
                {"local": "Local", "synced": "Sincronizado"},
                label="Sincronização",
                clearable=True,
                on_change=bind("sync"),
            ).props("outlined dense").classes("w-40")
            ui.input("ID do registro", on_change=bind("record")).props(
                "outlined dense debounce=400"
            ).classes("w-56")
        content()


def _fmt(value: Any) -> str:
    if value is None or value == "":
        return "—"
    if isinstance(value, bool):
        return "Sim" if value else "Não"
    return str(value)


TRASH_TABS = (
    ("tasks", "Tarefas", Task, "title"),
    ("projects", "Listas", Project, "name"),
    ("categories", "Categorias", Category, "name"),
    ("tags", "Etiquetas", Tag, "name"),
    ("subtasks", "Subtarefas", Subtask, "title"),
    ("reminders", "Lembretes", Reminder, "title"),
)


@ui.page("/lixeira", title=f"{APP_NAME} · Lixeira")
def trash_page() -> None:
    user = require_user()
    if user is None:
        return

    def restore(model: Any, record_id: str, refresh: Any) -> None:
        def action() -> None:
            with session_scope() as session:
                if model in (Project, Category, Tag):
                    from server.services import catalog_service

                    catalog_service.restore_item(session, user.actor, model, record_id)
                else:
                    records.restore(
                        session,
                        user.actor,
                        records.get_or_404(session, model, record_id),
                    )

        if kit.guard(action, "Restaurado com o identificador original"):
            refresh()

    def tab_content(model: Any, attribute: str) -> None:
        @ui.refreshable
        def items() -> None:
            with session_scope() as session:
                rows = task_service.trash(session, model)
            if not rows:
                kit.empty_state(
                    "delete_outline",
                    "Nada por aqui",
                    "Itens excluídos aparecem nesta lista.",
                )
                return
            with ui.element("div").classes("t1-card w-full overflow-hidden mt-4"):
                for row in rows:
                    with ui.element("div").classes("t1-row-item"):
                        ui.icon("delete_outline").classes("t1-muted text-[20px]")
                        with ui.column().classes("gap-0 flex-1 min-w-0"):
                            ui.label(getattr(row, attribute)).classes(
                                "text-[14.5px] font-medium truncate"
                            )
                            ui.label(
                                f"Excluído {formatting.time_ago(row.deleted_at)}"
                            ).classes("t1-caption")
                        kit.soft_button(
                            "Restaurar",
                            lambda r=row: restore(model, r.id, items.refresh),
                            icon="restore",
                        ).props("dense")

        items()

    with shell(user, "trash"):
        kit.page_header(
            "Lixeira", "Itens excluídos podem ser restaurados a qualquer momento"
        )
        with (
            ui.tabs()
            .classes("mt-4")
            .props("dense no-caps align=left inline-label") as tabs
        ):
            for key, label, _, _ in TRASH_TABS:
                ui.tab(key, label)
        with (
            ui.tab_panels(tabs, value="tasks")
            .classes("w-full bg-transparent")
            .props("animated")
        ):
            for key, _, model, attribute in TRASH_TABS:
                with ui.tab_panel(key).classes("p-0"):
                    tab_content(model, attribute)
        ui.label(
            "O histórico de auditoria é permanente e não é afetado pela lixeira."
        ).classes("t1-caption mt-4")
