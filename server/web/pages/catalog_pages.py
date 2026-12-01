"""Listas e projetos, categorias e etiquetas."""

from __future__ import annotations

from typing import Any

from nicegui import ui

from server.database.session import session_scope
from server.models import Category, Project, Tag
from server.services import catalog_service
from server.web.components import kit
from server.web.layouts.shell import shell
from server.web.session import CurrentUser, require_user
from shared.constants import APP_NAME, DEFAULT_COLOR

PALETTE = (
    "#2563EB",
    "#7C3AED",
    "#DB2777",
    "#DC2626",
    "#EA580C",
    "#D97706",
    "#16A34A",
    "#0D9488",
    "#0891B2",
    "#52525B",
)
MODEL_LABELS = {Project: "lista", Category: "categoria", Tag: "etiqueta"}


def _color_picker(value: str) -> dict[str, str]:
    state = {"color": value}

    @ui.refreshable
    def swatches() -> None:
        with ui.row().classes("gap-2 mt-1"):
            for color in PALETTE:
                ring = (
                    "box-shadow: 0 0 0 2px var(--t1-surface), 0 0 0 4px " + color
                    if color == state["color"]
                    else ""
                )
                swatch = (
                    ui.element("div")
                    .classes("cursor-pointer")
                    .style(
                        f"width:26px;height:26px;border-radius:8px;background:{color};{ring}"
                    )
                )
                swatch.on(
                    "click", lambda c=color: (state.update(color=c), swatches.refresh())
                )

    ui.label("Cor").classes("t1-caption mt-4")
    swatches()
    return state


def open_item_dialog(
    user: CurrentUser, model: Any, on_saved: Any, item: Any | None = None
) -> None:
    label = MODEL_LABELS[model]
    dialog, body, foot = kit.dialog_card(
        f"{'Editar' if item else 'Nova'} {label}", "t1-dialog-sm"
    )
    with body:
        name = (
            ui.input("Nome", value=item.name if item else "")
            .props("outlined autofocus")
            .classes("w-full")
        )
        description = kind = None
        if model is Project:
            kind = ui.toggle(
                {"list": "Lista", "project": "Projeto"},
                value=item.kind if item else "list",
            )
            kind.props("no-caps unelevated dense toggle-color=primary").classes("mt-3")
            description = ui.textarea(
                "Descrição", value=(item.description or "") if item else ""
            )
            description.props("outlined autogrow").classes("w-full mt-3")
        color = _color_picker(item.color if item else DEFAULT_COLOR)

    def save() -> None:
        def action() -> None:
            with session_scope() as session:
                extra = {}
                if description is not None and kind is not None:
                    extra = {"description": description.value, "kind": kind.value}
                if item:
                    catalog_service.update_item(
                        session,
                        user.actor,
                        model,
                        item.id,
                        name.value,
                        color["color"],
                        **extra,
                    )
                else:
                    catalog_service.create_item(
                        session, user.actor, model, name.value, color["color"], **extra
                    )

        if kit.guard(action, "Salvo"):
            dialog.close()
            on_saved()

    with foot:
        kit.ghost_button("Cancelar", dialog.close)
        kit.primary_button("Salvar", save)
    name.on("keydown.enter", save)
    dialog.open()


@ui.page("/listas", title=f"{APP_NAME} · Listas e projetos")
def projects_page() -> None:
    user = require_user()
    if user is None:
        return
    state = {"archived": False}

    def act(action: Any, *args: Any, message: str) -> None:
        if kit.guard(lambda: _run(action, *args), message):
            grid.refresh()

    def _run(action: Any, *args: Any) -> None:
        with session_scope() as session:
            action(session, user.actor, *args)

    async def remove(project: Project) -> None:
        if await kit.confirm(
            f"Excluir “{project.name}”?",
            "A lista irá para a lixeira. As tarefas são mantidas e podem ser reorganizadas.",
            "Excluir",
            danger=True,
        ):
            act(
                catalog_service.delete_item,
                Project,
                project.id,
                message="Lista movida para a lixeira",
            )

    @ui.refreshable
    def grid() -> None:
        with session_scope() as session:
            projects = catalog_service.list_items(
                session, Project, include_archived=True
            )
            projects = [p for p in projects if bool(p.archived_at) == state["archived"]]
            progress = {
                p.id: catalog_service.project_progress(session, p.id) for p in projects
            }
        if not projects:
            kit.empty_state(
                "folder_open",
                "Nenhuma lista" + (" arquivada" if state["archived"] else ""),
                "Crie listas e projetos para agrupar suas tarefas.",
            )
            return
        with ui.element("div").classes(
            "grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 w-full mt-6 t1-fade-in"
        ):
            for project in projects:
                done, total = progress[project.id]
                card = ui.element("div").classes(
                    "t1-card t1-card-pad cursor-pointer hover:shadow-md transition"
                )
                card.on(
                    "click",
                    lambda pid=project.id: ui.navigate.to(f"/tarefas?lista={pid}"),
                )
                with card:
                    with ui.row().classes("w-full items-center no-wrap gap-3"):
                        with (
                            ui.element("div")
                            .classes("grid place-items-center")
                            .style(
                                f"width:36px;height:36px;border-radius:10px;background:{project.color}1A;color:{project.color}"
                            )
                        ):
                            ui.icon(
                                "folder" if project.kind == "project" else "list"
                            ).classes("text-[20px]")
                        with ui.column().classes("gap-0 flex-1 min-w-0"):
                            ui.label(project.name).classes("font-semibold truncate")
                            ui.label(
                                "Projeto" if project.kind == "project" else "Lista"
                            ).classes("t1-caption")
                        with (
                            kit.icon_button("more_horiz").on(
                                "click.stop", lambda: None
                            ),
                            ui.menu().props("auto-close"),
                        ):
                            ui.menu_item(
                                "Editar",
                                lambda p=project: open_item_dialog(
                                    user, Project, grid.refresh, p
                                ),
                            )
                            ui.menu_item(
                                "Desarquivar" if project.archived_at else "Arquivar",
                                lambda p=project: act(
                                    catalog_service.set_project_archived,
                                    p.id,
                                    not bool(p.archived_at),
                                    message="Atualizado",
                                ),
                            )
                            ui.separator()
                            ui.menu_item(
                                "Excluir", lambda p=project: remove(p)
                            ).classes("text-red-600")
                    if project.description:
                        ui.label(project.description).classes(
                            "t1-subtitle mt-3 line-clamp-2"
                        )
                    with ui.row().classes("w-full justify-between mt-4"):
                        ui.label(f"{done} de {total} concluídas").classes(
                            "t1-caption t1-num"
                        )
                        ui.label(
                            f"{(done / total * 100) if total else 0:.0f}%"
                        ).classes("t1-caption t1-num")
                    ui.element("div").classes("h-2")
                    kit.progress(done / total * 100 if total else 0)

    def toggle(event: Any) -> None:
        state["archived"] = event.value == "archived"
        grid.refresh()

    with shell(user, "projects", on_change=lambda: grid.refresh()):
        with kit.page_header(
            "Listas e projetos", "Agrupe tarefas e acompanhe o progresso"
        ):
            kit.primary_button(
                "Nova lista",
                lambda: open_item_dialog(user, Project, grid.refresh),
                icon="add",
            )
        ui.toggle(
            {"active": "Ativas", "archived": "Arquivadas"},
            value="active",
            on_change=toggle,
        ).props("no-caps unelevated dense toggle-color=primary").classes("mt-6")
        grid()


@ui.page("/categorias", title=f"{APP_NAME} · Categorias e etiquetas")
def catalog_page() -> None:
    user = require_user()
    if user is None:
        return

    def panel(model: Any, title: str, icon: str, empty: str) -> None:
        @ui.refreshable
        def items() -> None:
            with session_scope() as session:
                rows = catalog_service.list_items(session, model)
            if not rows:
                ui.label(empty).classes("t1-subtitle px-4 py-6")
                return
            for row in rows:
                with ui.element("div").classes("t1-row-item"):
                    ui.element("span").classes("t1-swatch").style(
                        f"background:{row.color}"
                    )
                    ui.label(("#" if model is Tag else "") + row.name).classes(
                        "flex-1 text-[14.5px] font-medium"
                    )
                    kit.icon_button(
                        "edit",
                        lambda r=row: open_item_dialog(user, model, items.refresh, r),
                        "Editar",
                    )
                    kit.icon_button(
                        "delete_outline", lambda r=row: remove(r), "Excluir"
                    )

        async def remove(row: Any) -> None:
            if await kit.confirm(
                f"Excluir “{row.name}”?",
                "O item irá para a lixeira e pode ser restaurado.",
                "Excluir",
                danger=True,
            ):
                with session_scope() as session:
                    catalog_service.delete_item(session, user.actor, model, row.id)
                kit.notify_ok("Movido para a lixeira")
                items.refresh()

        with ui.element("div").classes("t1-card w-full overflow-hidden"):
            with (
                ui.row()
                .classes("w-full items-center px-4 py-3 no-wrap")
                .style("border-bottom: 1px solid var(--t1-border)")
            ):
                ui.icon(icon).classes("t1-muted text-[20px]")
                ui.label(title).classes("t1-title flex-1")
                kit.soft_button(
                    "Adicionar",
                    lambda: open_item_dialog(user, model, items.refresh),
                    icon="add",
                ).props("dense")
            items()

    with shell(user, "catalog"):
        kit.page_header(
            "Categorias e etiquetas", "Classifique suas tarefas do seu jeito"
        )
        with ui.element("div").classes(
            "grid grid-cols-1 md:grid-cols-2 gap-4 w-full mt-6 t1-fade-in"
        ):
            panel(
                Category,
                "Categorias",
                "category",
                "Nenhuma categoria. Ex.: Pessoal, Trabalho, Estudos.",
            )
            panel(
                Tag,
                "Etiquetas",
                "sell",
                "Nenhuma etiqueta. Ex.: rápida, aguardando, ideia.",
            )
