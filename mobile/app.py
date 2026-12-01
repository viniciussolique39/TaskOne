"""Aplicativo TaskOne para Android (Flet) — interface própria e offline-first."""

from __future__ import annotations

import threading
import time
import uuid
from datetime import date, timedelta
from typing import Any

import flet as ft

from mobile import config
from mobile.components import widgets as w
from mobile.database.connection import LocalDatabase
from mobile.services import auth
from mobile.services.store import LocalStore, StoreError
from mobile.synchronization.client import SyncClient, SyncError, fetch_server_info, pair
from mobile.themes import theme
from shared.constants import (
    APP_NAME,
    APP_SLOGAN,
    APP_VERSION,
    PRIORITY_LABELS,
    SYNC_PROTOCOL_VERSION,
)

AUTO_SYNC_SECONDS = 60
TABS = (
    ("today", "Hoje", ft.Icons.WB_SUNNY_OUTLINED, ft.Icons.WB_SUNNY),
    ("tasks", "Tarefas", ft.Icons.CHECKLIST_OUTLINED, ft.Icons.CHECKLIST),
    ("agenda", "Agenda", ft.Icons.CALENDAR_MONTH_OUTLINED, ft.Icons.CALENDAR_MONTH),
    ("sync", "Sincronizar", ft.Icons.SYNC_OUTLINED, ft.Icons.SYNC),
    ("settings", "Ajustes", ft.Icons.TUNE_OUTLINED, ft.Icons.TUNE),
)


class TaskOneApp:
    def __init__(self, page: ft.Page) -> None:
        self.page = page
        self.db = LocalDatabase(config.database_path())
        self.store = LocalStore(self.db, self.db.get_meta("device_id"))
        self.tab = "today"
        self.search = ""
        self.syncing = threading.Lock()
        self.sync_status = "Aguardando"
        page.title = APP_NAME
        page.padding = 0
        page.spacing = 0
        theme.apply(page, self.db.get_meta("theme", "auto") or "auto")

    # ------------------------------------------------------------------
    # Utilidades
    # ------------------------------------------------------------------

    @property
    def colors(self) -> dict[str, str]:
        return theme.palette(self.page)

    def toast(self, message: str, error: bool = False) -> None:
        self.page.show_dialog(
            ft.SnackBar(
                ft.Text(message, color=ft.Colors.WHITE),
                bgcolor=theme.DANGER if error else "#18181B",
                behavior=ft.SnackBarBehavior.FLOATING,
                shape=ft.RoundedRectangleBorder(radius=12),
            )
        )

    def _field(self, label: str, **kwargs: Any) -> ft.TextField:
        return ft.TextField(
            label=label,
            border_radius=ft.BorderRadius.all(12),
            border_color=self.colors["border"],
            focused_border_color=theme.PRIMARY,
            **kwargs,
        )

    def _primary(
        self, text: str, on_click: Any, icon: ft.IconData | None = None
    ) -> ft.FilledButton:
        return ft.FilledButton(
            content=text,
            icon=icon,
            on_click=on_click,
            height=48,
            style=ft.ButtonStyle(
                shape=ft.RoundedRectangleBorder(radius=12), bgcolor=theme.PRIMARY
            ),
        )

    # ------------------------------------------------------------------
    # Fluxo inicial
    # ------------------------------------------------------------------

    def start(self) -> None:
        if auth.is_paired(self.db):
            self.show_login()
        else:
            self.show_pairing()

    def _auth_frame(self, controls: list[ft.Control]) -> None:
        colors = self.colors
        self.page.navigation_bar = None
        self.page.floating_action_button = None
        logo = ft.Container(
            ft.Icon(ft.Icons.CHECK, color=ft.Colors.WHITE, size=28),
            width=56,
            height=56,
            border_radius=ft.BorderRadius.all(16),
            bgcolor=theme.PRIMARY,
            alignment=ft.Alignment.CENTER,
        )
        self.page.controls.clear()
        title = ft.Text(
            APP_NAME,
            size=28,
            weight=ft.FontWeight.W_700,
            color=colors["text"],
            text_align=ft.TextAlign.CENTER,
        )
        version = ft.Text(
            f"Versão {APP_VERSION}",
            size=12,
            color=colors["muted"],
            text_align=ft.TextAlign.CENTER,
        )
        self.page.add(
            ft.SafeArea(
                ft.Container(
                    ft.Column(
                        [
                            ft.Row([logo], alignment=ft.MainAxisAlignment.CENTER),
                            title,
                            *controls,
                            version,
                        ],
                        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                        spacing=14,
                        scroll=ft.ScrollMode.AUTO,
                    ),
                    padding=ft.Padding.symmetric(horizontal=24, vertical=32),
                    expand=True,
                ),
                expand=True,
            )
        )
        self.page.update()

    def show_pairing(self) -> None:
        colors = self.colors
        url = self._field(
            "Endereço do servidor",
            hint_text="http://192.168.0.10:3000",
            keyboard_type=ft.KeyboardType.URL,
            value=self.db.get_meta("server_url") or "",
        )
        code = self._field(
            "Código de pareamento", capitalization=ft.TextCapitalization.CHARACTERS
        )
        username = self._field("Usuário", autocorrect=False)
        password = self._field("Senha", password=True, can_reveal_password=True)
        name = self._field("Nome deste aparelho", value="Meu Android")
        status = ft.Text(
            "", size=13, color=theme.DANGER, text_align=ft.TextAlign.CENTER
        )

        def find(_: Any) -> None:
            status.value = "Procurando servidor na rede…"
            status.color = colors["muted"]
            self.page.update()

            def worker() -> None:
                from mobile.services.discovery import discover

                servers = discover()
                if servers:
                    url.value = servers[0]
                    status.value = "Servidor encontrado."
                else:
                    status.value = "Nenhum servidor encontrado. Informe o endereço exibido no portal."
                self.page.update()

            self.page.run_thread(worker)

        def fail(message: str) -> None:
            status.value = message
            status.color = theme.DANGER
            button.disabled = False
            self.page.update()

        def do_pair(public_key: str) -> None:
            import httpx

            try:
                with httpx.Client() as client:
                    pair(
                        self.db,
                        client,
                        url.value or "",
                        code.value or "",
                        username.value or "",
                        password.value or "",
                        name.value or "Android",
                        expected_public_key=public_key,
                    )
            except SyncError as exc:
                fail(str(exc))
                return
            except Exception:  # noqa: BLE001 - falha de rede apresentada ao usuário
                fail("Não foi possível conectar ao servidor.")
                return
            self.store = LocalStore(self.db, self.db.get_meta("device_id"))
            self.toast("Aparelho vinculado. Sincronizando…")
            self.open_main()
            self.sync_now()

        def submit(_: Any) -> None:
            """Exibe a impressão digital do servidor antes de enviar a senha."""
            import httpx

            button.disabled = True
            status.value = "Conectando…"
            status.color = colors["muted"]
            self.page.update()
            try:
                with httpx.Client() as client:
                    info = fetch_server_info(client, url.value or "")
            except Exception:  # noqa: BLE001 - endereço inválido ou servidor offline
                fail("Servidor TaskOne não encontrado neste endereço.")
                return

            def confirm(_: Any) -> None:
                self.page.pop_dialog()
                status.value = "Pareando…"
                self.page.update()
                do_pair(info["public_key"])

            def cancel(_: Any) -> None:
                self.page.pop_dialog()
                fail("Pareamento cancelado.")

            self.page.show_dialog(
                ft.AlertDialog(
                    modal=True,
                    title=ft.Text("Confirme o servidor"),
                    content=ft.Column(
                        [
                            ft.Text(
                                "A impressão digital deve ser idêntica à do portal:"
                            ),
                            ft.Text(
                                info["fingerprint"], size=16, weight=ft.FontWeight.W_700
                            ),
                        ],
                        tight=True,
                    ),
                    actions=[
                        ft.TextButton(content="Cancelar", on_click=cancel),
                        ft.FilledButton(content="Confere", on_click=confirm),
                    ],
                )
            )

        button = self._primary("Vincular aparelho", submit, ft.Icons.LINK)
        self._auth_frame(
            [
                ft.Text(
                    "Conecte-se ao servidor TaskOne na mesma rede Wi-Fi.",
                    size=14,
                    color=colors["muted"],
                    text_align=ft.TextAlign.CENTER,
                ),
                ft.Text(
                    "No portal: Ajustes › Dispositivos › Vincular dispositivo.",
                    size=12,
                    color=colors["muted"],
                    text_align=ft.TextAlign.CENTER,
                ),
                url,
                ft.Row(
                    [
                        ft.TextButton(
                            content="Procurar na rede",
                            icon=ft.Icons.WIFI_FIND,
                            on_click=find,
                        )
                    ],
                    alignment=ft.MainAxisAlignment.CENTER,
                ),
                code,
                username,
                password,
                name,
                status,
                ft.Container(button, width=float("inf")),
            ]
        )

    def show_login(self) -> None:
        colors = self.colors
        password = self._field(
            "Senha", password=True, can_reveal_password=True, autofocus=True
        )
        error = ft.Text("", color=theme.DANGER, size=13)

        def submit(_: Any) -> None:
            try:
                auth.login(self.db, password.value or "")
            except auth.LocalAuthError as exc:
                error.value = str(exc)
                password.value = ""
                self.page.update()
                return
            self.open_main()
            self.sync_now(silent=True)

        password.on_submit = submit
        self._auth_frame(
            [
                ft.Text(
                    APP_SLOGAN,
                    size=14,
                    color=colors["muted"],
                    text_align=ft.TextAlign.CENTER,
                ),
                ft.Text(
                    f"Olá, {self.db.get_meta('user_name') or ''}",
                    size=16,
                    weight=ft.FontWeight.W_600,
                    color=colors["text"],
                    text_align=ft.TextAlign.CENTER,
                ),
                password,
                error,
                ft.Container(self._primary("Entrar", submit), width=float("inf")),
                ft.Text(
                    "Funciona offline. A biometria ainda não está disponível nesta versão.",
                    size=12,
                    color=colors["muted"],
                    text_align=ft.TextAlign.CENTER,
                ),
            ]
        )

    # ------------------------------------------------------------------
    # Estrutura principal
    # ------------------------------------------------------------------

    def open_main(self) -> None:
        def change(event: Any) -> None:
            self.tab = TABS[int(event.control.selected_index)][0]
            self.render()

        self.page.navigation_bar = ft.NavigationBar(
            destinations=[
                ft.NavigationBarDestination(icon=i, selected_icon=s, label=label)
                for _, label, i, s in TABS
            ],
            selected_index=[t[0] for t in TABS].index(self.tab),
            on_change=change,
            label_behavior=ft.NavigationBarLabelBehavior.ALWAYS_SHOW,
            border=ft.Border.only(top=ft.BorderSide(1, self.colors["border"])),
        )
        self.page.floating_action_button = ft.FloatingActionButton(
            icon=ft.Icons.ADD,
            bgcolor=theme.PRIMARY,
            foreground_color=ft.Colors.WHITE,
            shape=ft.RoundedRectangleBorder(radius=16),
            on_click=lambda _: self.open_task(None),
        )
        self.page.run_thread(self._auto_sync_loop)
        self.render()

    def render(self) -> None:
        builders = {
            "today": self.view_today,
            "tasks": self.view_tasks,
            "agenda": self.view_agenda,
            "sync": self.view_sync,
            "settings": self.view_settings,
        }
        fab = self.page.floating_action_button
        if fab is not None:
            fab.visible = self.tab in ("today", "tasks", "agenda")
        content = builders[self.tab]()
        self.page.controls.clear()
        self.page.add(
            ft.SafeArea(
                ft.Column(content, scroll=ft.ScrollMode.AUTO, spacing=0, expand=True),
                expand=True,
            )
        )
        self.page.update()

    def _toggle(self, task: dict[str, Any]) -> None:
        if task["status"] == "done":
            self.store.reopen_task(task["id"])
        else:
            self.store.complete_task(task["id"])
            self.toast("Tarefa concluída")
        self.after_change()

    def after_change(self) -> None:
        self.render()
        self.sync_now(silent=True)

    # ------------------------------------------------------------------
    # Telas
    # ------------------------------------------------------------------

    def view_today(self) -> list[ft.Control]:
        c = self.colors
        overdue = self.store.tasks("overdue")
        today = self.store.tasks("today")
        upcoming = self.store.tasks("upcoming")
        done_today = [
            t
            for t in self.store.tasks("completed", limit=200)
            if (t.get("completed_at") or "")[:10] == date.today().isoformat()
        ]
        total = len(overdue) + len(today) + len(done_today)
        weekday = (
            "Segunda",
            "Terça",
            "Quarta",
            "Quinta",
            "Sexta",
            "Sábado",
            "Domingo",
        )[date.today().weekday()]
        controls: list[ft.Control] = [
            w.header(
                "Hoje",
                f"{weekday}-feira, {date.today().strftime('%d/%m')}".replace(
                    "Sábado-feira", "Sábado"
                ).replace("Domingo-feira", "Domingo"),
                c,
            ),
            w.progress_card(len(done_today), total, c),
        ]
        if not (overdue or today or upcoming):
            controls.append(
                w.empty(
                    ft.Icons.WB_SUNNY_OUTLINED,
                    "Seu dia está livre",
                    "Toque em + para adicionar.",
                    c,
                )
            )
        for title, items in (
            ("Atrasadas", overdue),
            ("Hoje", today),
            ("Próximos 7 dias", upcoming),
        ):
            if items:
                controls += [
                    w.section(title, len(items), c),
                    w.task_list(items, c, self._toggle, self.open_task),
                ]
        controls.append(ft.Container(height=96))
        return controls

    def view_tasks(self) -> list[ft.Control]:
        c = self.colors
        search = ft.TextField(
            hint_text="Pesquisar",
            value=self.search,
            prefix_icon=ft.Icons.SEARCH,
            dense=True,
            border_radius=ft.BorderRadius.all(12),
            border_color=c["border"],
            filled=True,
            fill_color=c["surface"],
        )

        def on_search(event: Any) -> None:
            self.search = event.control.value
            self.render()

        search.on_submit = on_search
        tasks = self.store.tasks("open", search=self.search or None)
        controls: list[ft.Control] = [
            w.header("Tarefas", f"{len(tasks)} pendente(s)", c),
            ft.Container(
                search, padding=ft.Padding.symmetric(horizontal=16, vertical=8)
            ),
        ]
        inbox = [t for t in tasks if t.get("in_inbox")]
        others = [t for t in tasks if not t.get("in_inbox")]
        if not tasks:
            controls.append(
                w.empty(
                    ft.Icons.CHECKLIST,
                    "Nenhuma tarefa",
                    "Crie tarefas mesmo sem conexão.",
                    c,
                )
            )
        if inbox:
            controls += [
                w.section("Caixa de entrada", len(inbox), c),
                w.task_list(inbox, c, self._toggle, self.open_task),
            ]
        if others:
            controls += [
                w.section("Organizadas", len(others), c),
                w.task_list(others, c, self._toggle, self.open_task),
            ]
        completed = self.store.tasks("completed", limit=20)
        if completed:
            controls += [
                w.section("Concluídas recentemente", None, c),
                w.task_list(completed, c, self._toggle, self.open_task),
            ]
        controls.append(ft.Container(height=96))
        return controls

    def view_agenda(self) -> list[ft.Control]:
        c = self.colors
        start = date.today()
        end = start + timedelta(days=13)
        tasks = self.store.tasks_between(start.isoformat(), end.isoformat())
        controls: list[ft.Control] = [w.header("Agenda", "Próximos 14 dias", c)]
        if not tasks:
            controls.append(
                w.empty(
                    ft.Icons.EVENT_AVAILABLE,
                    "Agenda livre",
                    "Nenhuma tarefa com data definida.",
                    c,
                )
            )
        current = start
        while current <= end:
            items = [t for t in tasks if t["due_date"] == current.isoformat()]
            if items:
                label, _ = w.relative_day(current.isoformat())
                controls += [
                    w.section(label, len(items), c),
                    w.task_list(items, c, self._toggle, self.open_task),
                ]
            current += timedelta(days=1)
        controls.append(ft.Container(height=96))
        return controls

    def view_sync(self) -> list[ft.Control]:
        c = self.colors
        pending = self.store.pending_count()
        failed = self.store.failed_operations()
        import json

        last = json.loads(self.db.get_meta("last_report") or "{}")
        rows = (
            ("Status", self.sync_status),
            ("Servidor vinculado", self.db.get_meta("server_url") or "—"),
            ("Impressão digital", self.db.get_meta("server_fingerprint") or "—"),
            ("Última sincronização", _fmt_iso(self.db.get_meta("last_sync"))),
            (
                "Próxima tentativa",
                f"em até {AUTO_SYNC_SECONDS} s (com o app aberto)"
                if self._auto()
                else "Manual",
            ),
            ("Operações pendentes", str(pending)),
            ("Enviadas na última", str(last.get("sent", 0))),
            ("Recebidas na última", str(last.get("received", 0))),
            ("Conflitos na última", str(last.get("conflicts", 0))),
            ("Falhas", str(len(failed))),
            ("Protocolo", f"v{SYNC_PROTOCOL_VERSION}"),
        )
        table = ft.Column(
            [
                ft.Container(
                    ft.Row(
                        [
                            ft.Text(k, size=13, color=c["muted"], expand=True),
                            ft.Text(
                                v,
                                size=13,
                                color=c["text"],
                                text_align=ft.TextAlign.RIGHT,
                                expand=True,
                            ),
                        ]
                    ),
                    padding=ft.Padding.symmetric(horizontal=18, vertical=11),
                    border=ft.Border.only(bottom=ft.BorderSide(1, c["border"])),
                )
                for k, v in rows
            ],
            spacing=0,
        )

        def toggle_auto(event: Any) -> None:
            self.db.set_meta("auto_sync", "1" if event.control.value else "0")

        controls: list[ft.Control] = [
            w.header("Sincronização", "Somente pela sua rede local, sem nuvem", c),
            ft.Container(
                self._primary(
                    "Sincronizar agora", lambda _: self.sync_now(), ft.Icons.SYNC
                ),
                padding=ft.Padding.symmetric(horizontal=16, vertical=8),
            ),
            ft.Container(
                w.card(table, c),
                padding=ft.Padding.symmetric(horizontal=16, vertical=8),
            ),
            ft.Container(
                ft.Switch(
                    label="Sincronização automática",
                    value=self._auto(),
                    on_change=toggle_auto,
                ),
                padding=ft.Padding.symmetric(horizontal=20),
            ),
        ]
        if failed:
            controls.append(
                w.section("Operações recusadas pelo servidor", len(failed), c)
            )
            controls.append(
                ft.Container(
                    w.card(
                        ft.Column(
                            [
                                ft.ListTile(
                                    title=ft.Text(f"{f['entity']} · {f['type']}"),
                                    subtitle=ft.Text(f.get("error") or ""),
                                )
                                for f in failed[:20]
                            ],
                            spacing=0,
                        ),
                        c,
                    ),
                    padding=ft.Padding.symmetric(horizontal=16),
                )
            )
        controls.append(
            ft.Container(
                ft.Text(
                    "Conflitos são resolvidos no portal WEB (Ajustes › Sincronização). "
                    "Nenhuma alteração é sobrescrita silenciosamente.",
                    size=12,
                    color=c["muted"],
                ),
                padding=20,
            )
        )
        return controls

    def view_settings(self) -> list[ft.Control]:
        c = self.colors

        def set_theme(event: Any) -> None:
            mode = next(iter(event.control.selected))
            self.db.set_meta("theme", mode)
            theme.apply(self.page, mode)
            self.open_main()

        def restore(task_id: str) -> None:
            self.store.restore("tasks", task_id)
            self.toast("Tarefa restaurada")
            self.after_change()

        trash = self.store.trash()[:20]
        history = self.store.history(15)
        controls: list[ft.Control] = [
            w.header(
                "Ajustes",
                f"{self.db.get_meta('user_name') or ''} · @{self.db.get_meta('username') or ''}",
                c,
            ),
            w.section("Aparência", None, c),
            ft.Container(
                ft.SegmentedButton(
                    segments=[
                        ft.Segment(value="auto", label=ft.Text("Automático")),
                        ft.Segment(value="light", label=ft.Text("Claro")),
                        ft.Segment(value="dark", label=ft.Text("Escuro")),
                    ],
                    selected=[self.db.get_meta("theme", "auto") or "auto"],
                    on_change=set_theme,
                ),
                padding=ft.Padding.symmetric(horizontal=16),
            ),
            w.section("Lixeira", len(trash), c),
        ]
        if trash:
            controls.append(
                ft.Container(
                    w.card(
                        ft.Column(
                            [
                                ft.ListTile(
                                    title=ft.Text(t["title"]),
                                    trailing=ft.TextButton(
                                        content="Restaurar",
                                        on_click=lambda _, tid=t["id"]: restore(tid),
                                    ),
                                )
                                for t in trash
                            ],
                            spacing=0,
                        ),
                        c,
                    ),
                    padding=ft.Padding.symmetric(horizontal=16),
                )
            )
        else:
            controls.append(
                ft.Container(
                    ft.Text("Vazia.", color=c["muted"]),
                    padding=ft.Padding.only(left=22),
                )
            )
        controls.append(w.section("Histórico deste aparelho", None, c))
        controls.append(
            ft.Container(
                w.card(
                    ft.Column(
                        [
                            ft.ListTile(
                                title=ft.Text(
                                    f"{h['operation']} · {h['entity']}", size=14
                                ),
                                subtitle=ft.Text(
                                    f"{h['summary'] or ''} · {_fmt_iso(h['created_at'])}",
                                    size=12,
                                ),
                                trailing=ft.Icon(
                                    ft.Icons.CLOUD_DONE
                                    if h["sync_status"] == "synced"
                                    else ft.Icons.CLOUD_UPLOAD,
                                    size=18,
                                    color=c["muted"],
                                ),
                                dense=True,
                            )
                            for h in history
                        ],
                        spacing=0,
                    ),
                    c,
                ),
                padding=ft.Padding.symmetric(horizontal=16),
            )
        )
        controls += [
            w.section("Sobre", None, c),
            ft.Container(
                ft.Text(
                    f"{APP_NAME} {APP_VERSION} · banco local íntegro: {self.db.integrity()}",
                    size=13,
                    color=c["muted"],
                ),
                padding=ft.Padding.only(left=22, bottom=8),
            ),
            ft.Container(
                ft.OutlinedButton(
                    content="Bloquear",
                    icon=ft.Icons.LOCK,
                    on_click=lambda _: self.show_login(),
                ),
                padding=ft.Padding.symmetric(horizontal=16, vertical=8),
            ),
            ft.Container(height=40),
        ]
        return controls

    # ------------------------------------------------------------------
    # Cadastro e edição
    # ------------------------------------------------------------------

    def open_task(self, task: dict[str, Any] | None) -> None:
        c = self.colors
        editing = task is not None
        record_id = task["id"] if task else str(uuid.uuid4())  # UUID gerado na abertura
        defaults = (
            {"due_date": date.today().isoformat()}
            if self.tab == "today" and not editing
            else {}
        )
        data = {**defaults, **(task or {})}
        title = self._field(
            "Título", value=data.get("title", ""), autofocus=not editing
        )
        description = self._field(
            "Descrição",
            value=data.get("description") or "",
            multiline=True,
            min_lines=2,
        )
        due = {"value": data.get("due_date")}
        due_label = ft.Text(_date_label(due["value"]), size=14, color=c["text"])
        priority = ft.SegmentedButton(
            segments=[
                ft.Segment(value=k, label=ft.Text(v, size=12))
                for k, v in PRIORITY_LABELS.items()
            ],
            selected=[data.get("priority") or "medium"],
            show_selected_icon=False,
            style=ft.ButtonStyle(padding=ft.Padding.symmetric(horizontal=2)),
        )
        projects = self.store.projects()
        project = (
            ft.Dropdown(
                label="Lista",
                value=data.get("project_id"),
                border_radius=ft.BorderRadius.all(12),
                options=[
                    ft.DropdownOption(key=p["id"], text=p["name"]) for p in projects
                ],
                expand=True,
            )
            if projects
            else None
        )
        warning = ft.Text("", color=theme.WARNING, size=13)
        state = {"confirmed": False}

        def pick_date(_: Any) -> None:
            def chosen(event: Any) -> None:
                value = event.control.value
                due["value"] = (
                    value.date().isoformat()
                    if hasattr(value, "date")
                    else str(value)[:10]
                )
                due_label.value = _date_label(due["value"])
                self.page.update()

            self.page.show_dialog(
                ft.DatePicker(on_change=chosen, help_text="Vencimento")
            )

        def clear_date(_: Any) -> None:
            due["value"] = None
            due_label.value = _date_label(None)
            self.page.update()

        def save(_: Any) -> None:
            values = {
                "title": title.value,
                "description": description.value or None,
                "due_date": due["value"],
                "priority": next(iter(priority.selected)),
            }
            if project is not None:
                values["project_id"] = project.value
            try:
                if editing:
                    self.store.update("tasks", record_id, values)
                else:
                    if not state["confirmed"]:
                        matches = self.store.similar(
                            values["title"] or "",
                            values["due_date"],
                            values.get("project_id"),
                        )
                        if matches:
                            state["confirmed"] = True
                            warning.value = (
                                f"Possível duplicidade: “{matches[0].title}”. "
                                "Toque em Salvar para confirmar."
                            )
                            self.page.update()
                            return
                    self.store.create_task(values, record_id=record_id)
            except StoreError as exc:
                warning.value = str(exc)
                warning.color = theme.DANGER
                self.page.update()
                return
            self.page.pop_dialog()
            self.toast("Tarefa salva")
            self.after_change()

        def delete(_: Any) -> None:
            self.store.delete("tasks", record_id)
            self.page.pop_dialog()
            self.toast("Tarefa movida para a lixeira")
            self.after_change()

        actions: list[ft.Control] = []
        if editing:
            actions.append(
                ft.TextButton(
                    content="Excluir",
                    on_click=delete,
                    style=ft.ButtonStyle(color=theme.DANGER),
                )
            )
        actions += [
            ft.TextButton(
                content="Cancelar", on_click=lambda _: self.page.pop_dialog()
            ),
            ft.FilledButton(
                content="Salvar",
                on_click=save,
                style=ft.ButtonStyle(bgcolor=theme.PRIMARY),
            ),
        ]
        date_row = ft.Row(
            [
                ft.Icon(ft.Icons.EVENT, color=c["muted"], size=20),
                due_label,
                ft.TextButton(content="Alterar", on_click=pick_date),
                ft.IconButton(ft.Icons.CLOSE, icon_size=18, on_click=clear_date),
            ],
            spacing=6,
        )
        subtasks: list[ft.Control] = []
        if editing:
            for sub in self.store.subtasks(record_id):
                subtasks.append(
                    ft.Checkbox(
                        label=sub["title"],
                        value=sub["done"],
                        on_change=lambda e, sid=sub["id"]: self.store.update(
                            "subtasks", sid, {"done": e.control.value}
                        ),
                    )
                )
        body = ft.Column(
            [
                title,
                description,
                date_row,
                ft.Text("Prioridade", size=12, color=c["muted"]),
                priority,
                *([project] if project else []),
                *subtasks,
                warning,
            ],
            tight=True,
            spacing=12,
            width=420,
        )
        self.page.show_dialog(
            ft.AlertDialog(
                title=ft.Text(
                    "Editar tarefa" if editing else "Nova tarefa",
                    weight=ft.FontWeight.W_600,
                ),
                content=body,
                actions=actions,
                shape=ft.RoundedRectangleBorder(radius=20),
                bgcolor=c["surface"],
                scrollable=True,
            )
        )

    # ------------------------------------------------------------------
    # Sincronização
    # ------------------------------------------------------------------

    def _auto(self) -> bool:
        return (self.db.get_meta("auto_sync", "1") or "1") == "1"

    def _auto_sync_loop(self) -> None:
        while True:
            time.sleep(AUTO_SYNC_SECONDS)
            if self._auto():
                self.sync_now(silent=True)

    def sync_now(self, silent: bool = False) -> None:
        def worker() -> None:
            if not self.syncing.acquire(blocking=False):
                return
            try:
                self.sync_status = "Sincronizando…"
                import httpx

                with httpx.Client() as client:
                    report = SyncClient(self.db, client).synchronize()
                self.sync_status = "Conectado"
                if not silent:
                    self.toast(
                        f"Sincronizado: {report.sent} enviada(s), {report.received} recebida(s)"
                    )
            except SyncError as exc:
                self.sync_status = f"Offline — {exc}"
                if not silent:
                    self.toast(str(exc), error=True)
            except Exception:  # noqa: BLE001 - rede indisponível não pode derrubar o app
                self.sync_status = "Offline — servidor indisponível"
                if not silent:
                    self.toast(
                        "Servidor indisponível. Suas alterações estão salvas no aparelho.",
                        error=True,
                    )
            finally:
                self.syncing.release()
            if self.tab == "sync" or not silent:
                self.render()

        self.page.run_thread(worker)


def _date_label(iso: str | None) -> str:
    if not iso:
        return "Sem data"
    label, _ = w.relative_day(iso)
    return label


def _fmt_iso(value: str | None) -> str:
    if not value:
        return "Nunca"
    from datetime import datetime

    return datetime.fromisoformat(value).astimezone().strftime("%d/%m/%Y %H:%M")


def main(page: ft.Page) -> None:
    TaskOneApp(page).start()
