"""Ajustes: perfil, segurança, aparência, dispositivos, sincronização,
backups, exportação, diagnóstico e informações do sistema."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import qrcode
import qrcode.image.svg
from nicegui import events, ui

from server.core.config import get_settings
from server.core.exceptions import TaskOneError
from server.core.network import lan_addresses, primary_address
from server.database.session import session_scope
from server.models import Device, User
from server.models.base import new_uuid
from server.services import (
    auth_service,
    backup_service,
    diagnostics_service,
    settings_service,
)
from server.services.task_service import TaskFilter
from server.synchronization import device_service, sync_service
from server.web import formatting
from server.web.components import kit
from server.web.layouts.shell import shell
from server.web.session import CurrentUser, require_user
from shared.constants import (
    APP_NAME,
    APP_SLOGAN,
    APP_VERSION,
    ENTITY_LABELS,
    SYNC_PROTOCOL_VERSION,
)

ACCENTS = (
    "#2563EB",
    "#4F46E5",
    "#7C3AED",
    "#0D9488",
    "#16A34A",
    "#EA580C",
    "#DB2777",
    "#18181B",
)
TABS = (
    ("profile", "Perfil", "person"),
    ("security", "Segurança", "lock"),
    ("appearance", "Aparência", "palette"),
    ("notifications", "Notificações", "notifications"),
    ("devices", "Dispositivos", "smartphone"),
    ("sync", "Sincronização", "sync"),
    ("backups", "Backups", "backup"),
    ("export", "Exportação", "ios_share"),
    ("diagnostics", "Diagnóstico", "monitor_heart"),
    ("about", "Sobre", "info"),
)


def _card(title: str, subtitle: str | None = None) -> ui.element:
    card = ui.element("div").classes("t1-card t1-card-pad w-full mt-4 t1-fade-in")
    with card:
        ui.label(title).classes("t1-title")
        if subtitle:
            ui.label(subtitle).classes("t1-subtitle mt-0.5 mb-4")
    return card


# --------------------------------------------------------------------------
# Seções
# --------------------------------------------------------------------------


def _user(session: Any, user_id: str) -> User:
    account = session.get(User, user_id)
    if account is None:
        raise TaskOneError("Usuário não encontrado.")
    return account


def _profile(user: CurrentUser) -> None:
    with _card("Perfil", "Informações exibidas no portal e no aplicativo"):
        name = (
            ui.input("Nome", value=user.name)
            .props("outlined")
            .classes("w-full max-w-md")
        )
        ui.input("Usuário", value=user.username).props("outlined readonly").classes(
            "w-full max-w-md mt-3"
        )

        def save() -> None:
            def action() -> None:
                with session_scope() as session:
                    auth_service.update_profile(
                        session, _user(session, user.id), name.value
                    )

            kit.guard(action, "Perfil atualizado")

        kit.primary_button("Salvar", save).classes("mt-4")


def _security(user: CurrentUser) -> None:
    with _card(
        "Alterar senha", "Todas as sessões abertas serão encerradas após a alteração"
    ):
        current = ui.input(
            "Senha atual", password=True, password_toggle_button=True
        ).props("outlined")
        new = ui.input("Nova senha", password=True, password_toggle_button=True).props(
            "outlined"
        )
        confirm = ui.input(
            "Confirmar nova senha", password=True, password_toggle_button=True
        ).props("outlined")
        for field in (current, new, confirm):
            field.classes("w-full max-w-md mt-2")

        def save() -> None:
            def action() -> None:
                with session_scope() as session:
                    auth_service.change_password(
                        session,
                        _user(session, user.id),
                        current.value,
                        new.value,
                        confirm.value,
                    )

            if kit.guard(action, "Senha alterada"):
                ui.navigate.to("/login")

        kit.primary_button("Alterar senha", save).classes("mt-4")
    with _card("Tentativas de acesso recentes"):
        with session_scope() as session:
            attempts = auth_service.recent_attempts(session, 15)
        for attempt in attempts:
            with ui.row().classes("w-full items-center gap-3 py-1.5 no-wrap"):
                ui.icon("check_circle" if attempt.success else "error").style(
                    f"color: var({'--t1-success' if attempt.success else '--t1-danger'})"
                )
                ui.label(f"{attempt.username} · {attempt.origin.upper()}").classes(
                    "flex-1 text-[14px]"
                )
                ui.label(attempt.client_address or "").classes(
                    "t1-caption t1-mono t1-hide-mobile"
                )
                ui.label(formatting.date_time(attempt.created_at)).classes(
                    "t1-caption t1-num"
                )
        if not attempts:
            ui.label("Nenhuma tentativa registrada.").classes("t1-subtitle")
        ui.label(
            "Após 5 falhas consecutivas o acesso é bloqueado por 15 minutos. Sessões sem "
            "“manter conectado” expiram após 30 minutos de inatividade."
        ).classes("t1-caption mt-3")


def _appearance(user: CurrentUser) -> None:
    with _card("Aparência", "Tema e cor de destaque"):

        def set_theme(event: Any) -> None:
            _save_appearance(user, theme=event.value)

        ui.toggle(
            {"auto": "Automático", "light": "Claro", "dark": "Escuro"},
            value=user.theme,
            on_change=set_theme,
        ).props("no-caps unelevated toggle-color=primary")
        ui.label("Cor de destaque").classes("t1-caption mt-5 mb-2")
        with ui.row().classes("gap-3"):
            for color in ACCENTS:
                ring = (
                    f"box-shadow: 0 0 0 2px var(--t1-surface), 0 0 0 4px {color};"
                    if color == user.accent
                    else ""
                )
                swatch = (
                    ui.element("div")
                    .classes("cursor-pointer")
                    .style(
                        f"width:30px;height:30px;border-radius:50%;background:{color};{ring}"
                    )
                )
                swatch.on("click", lambda c=color: _save_appearance(user, accent=c))


def _save_appearance(
    user: CurrentUser, theme: str | None = None, accent: str | None = None
) -> None:
    with session_scope() as session:
        current = settings_service.get(session, "appearance")
        value = {
            **current,
            **({"theme": theme} if theme else {}),
            **({"accent": accent} if accent else {}),
        }
        settings_service.put(session, user.actor, "appearance", value)
    ui.navigate.reload()


def _notifications(user: CurrentUser) -> None:
    with session_scope() as session:
        config = settings_service.get(session, "notifications")
    with _card("Notificações", "Lembretes locais — nenhum serviço externo é utilizado"):

        def toggle(event: Any) -> None:
            with session_scope() as session:
                settings_service.put(
                    session,
                    user.actor,
                    "notifications",
                    {**config, "enabled": event.value},
                )
            kit.notify_ok("Preferência salva")

        ui.switch(
            "Exibir notificações de lembretes no Windows",
            value=config.get("enabled", True),
            on_change=toggle,
        )
        ui.label(
            "As notificações do Windows são exibidas pelo agente TaskOne na bandeja do sistema "
            "(iniciado com a sessão do usuário). No Android, o aplicativo agenda notificações "
            "locais que funcionam sem conexão com o servidor."
        ).classes("t1-caption mt-3")


def _qr_svg(payload: str) -> str:
    image = qrcode.make(
        payload, image_factory=qrcode.image.svg.SvgPathImage, box_size=9, border=2
    )
    buffer = io.BytesIO()
    image.save(buffer)
    return buffer.getvalue().decode("utf-8")


def _devices(user: CurrentUser) -> None:
    port = get_settings().port

    def pair() -> None:
        url = f"http://{primary_address()}:{port}"
        with session_scope() as session:
            offer = device_service.create_pairing_code(session, user.actor, url)
        dialog, body, foot = kit.dialog_card(
            "Vincular aplicativo Android", "t1-dialog-sm"
        )
        with body:
            ui.label(
                "No aplicativo, informe o endereço e o código abaixo "
                "(ou toque em “Procurar na rede”)."
            ).classes("t1-subtitle")
            with ui.element("div").classes("w-full flex justify-center my-4"):
                ui.html(_qr_svg(offer.qr_payload)).classes(
                    "w-56 h-56 bg-white rounded-xl p-2"
                )
            with ui.element("div").classes("t1-kv"):
                ui.label("Endereço")
                ui.label(url).classes("t1-mono")
                ui.label("Código")
                ui.label(offer.code).classes("t1-mono font-semibold text-[15px]")
                ui.label("Impressão digital")
                ui.label(offer.fingerprint).classes("t1-mono")
                ui.label("Validade")
                ui.label("10 minutos, uso único")
            ui.label(
                "O QR Code contém apenas o endereço, o código temporário e a chave "
                "pública do servidor. Confira se a impressão digital exibida no "
                "celular é idêntica à acima."
            ).classes("t1-caption mt-3")
        with foot:
            kit.primary_button(
                "Concluído", lambda: (dialog.close(), devices_list.refresh())
            )
        dialog.open()

    async def revoke(device: Device) -> None:
        if await kit.confirm(
            f"Revogar “{device.name}”?",
            "O dispositivo não poderá mais sincronizar. Os dados locais dele não são apagados "
            "remotamente; se estiver offline, a revogação só terá efeito na próxima conexão.",
            "Revogar",
            danger=True,
        ):
            with session_scope() as session:
                device_service.revoke_device(session, user.actor, device.id)
            kit.notify_ok("Dispositivo revogado")
            devices_list.refresh()

    def rename(device: Device) -> None:
        dialog, body, foot = kit.dialog_card("Renomear dispositivo", "t1-dialog-sm")
        with body:
            name = (
                ui.input("Nome", value=device.name)
                .props("outlined autofocus")
                .classes("w-full")
            )

        def save() -> None:
            def action() -> None:
                with session_scope() as session:
                    device_service.rename_device(
                        session, user.actor, device.id, name.value
                    )

            if kit.guard(action, "Dispositivo renomeado"):
                dialog.close()
                devices_list.refresh()

        with foot:
            kit.ghost_button("Cancelar", dialog.close)
            kit.primary_button("Salvar", save)
        dialog.open()

    @ui.refreshable
    def devices_list() -> None:
        with session_scope() as session:
            devices = device_service.list_devices(session)
        if not devices:
            kit.empty_state(
                "smartphone",
                "Nenhum dispositivo vinculado",
                "Vincule o aplicativo Android pelo QR Code.",
            )
            return
        for device in devices:
            with ui.element("div").classes("t1-row-item px-0"):
                ui.icon("smartphone").classes("text-[22px] t1-muted")
                with ui.column().classes("gap-0 flex-1 min-w-0"):
                    ui.label(device.name).classes("text-[14.5px] font-medium")
                    ui.label(
                        f"App {device.app_version or '—'} · protocolo {device.protocol_version or '—'} · "
                        f"última sincronização {formatting.time_ago(device.last_sync_at)}"
                    ).classes("t1-caption")
                if device.revoked_at:
                    kit.badge("Revogado", "danger")
                else:
                    kit.badge("Ativo", "success")
                    kit.icon_button("edit", lambda d=device: rename(d), "Renomear")
                    kit.icon_button("block", lambda d=device: revoke(d), "Revogar")

    with _card(
        "Dispositivos vinculados",
        "Aparelhos autorizados a sincronizar com este servidor",
    ):
        kit.primary_button("Vincular dispositivo", pair, icon="qr_code_2").classes(
            "mb-3"
        )
        devices_list()
    with _card("Servidor principal"):
        identity = device_service.server_identity()
        with ui.element("div").classes("t1-kv"):
            ui.label("Endereços na rede")
            ui.label(
                ", ".join(f"http://{ip}:{port}" for ip in lan_addresses())
                or "Nenhuma rede privada detectada"
            )
            ui.label("Impressão digital")
            ui.label(identity["fingerprint"]).classes("t1-mono")
            ui.label("Protocolo")
            ui.label(str(identity["protocol"]))


def _sync(user: CurrentUser) -> None:
    @ui.refreshable
    def conflicts() -> None:
        with session_scope() as session:
            items = sync_service.open_conflicts(session)
        if not items:
            ui.label("Nenhum conflito pendente.").classes("t1-subtitle")
            return
        for conflict in items:
            with (
                ui.element("div")
                .classes("t1-card t1-card-pad w-full mt-2")
                .style("box-shadow:none")
            ):
                ui.label(
                    f"{ENTITY_LABELS.get(conflict.entity, conflict.entity)} · campo “{conflict.field}”"
                ).classes("font-semibold text-[14px]")
                with ui.element("div").classes("t1-kv mt-2"):
                    ui.label("Valor no servidor")
                    ui.label(str(conflict.server_value))
                    ui.label("Valor no celular")
                    ui.label(str(conflict.client_value))
                    ui.label("Valor original")
                    ui.label(str(conflict.base_value))
                with ui.row().classes("gap-2 mt-3"):
                    kit.soft_button(
                        "Manter do servidor", lambda c=conflict: resolve(c.id, "server")
                    ).props("dense")
                    kit.primary_button(
                        "Usar do celular", lambda c=conflict: resolve(c.id, "client")
                    ).props("dense")

    def resolve(conflict_id: str, choice: str) -> None:
        with session_scope() as session:
            sync_service.resolve_conflict(session, user.actor, conflict_id, choice)
        kit.notify_ok("Conflito resolvido — ambas as versões ficam no histórico")
        conflicts.refresh()

    with session_scope() as session:
        devices = device_service.list_devices(session)
        from server.models import SyncCheckpoint

        checkpoints = {c.device_id: c for c in session.query(SyncCheckpoint).all()}
        config = settings_service.get(session, "sync")
    with _card(
        "Central de sincronização",
        f"Protocolo v{SYNC_PROTOCOL_VERSION} · sincronização incremental e cifrada",
    ):
        if not devices:
            ui.label("Nenhum dispositivo vinculado.").classes("t1-subtitle")
        for device in devices:
            checkpoint = checkpoints.get(device.id)
            with ui.element("div").classes("t1-kv mb-4"):
                ui.label("Dispositivo")
                ui.label(device.name + (" (revogado)" if device.revoked_at else ""))
                ui.label("Última sincronização")
                ui.label(formatting.date_time(device.last_sync_at))
                ui.label("Operações recebidas")
                ui.label(str(checkpoint.sent_total if checkpoint else 0))
                ui.label("Registros enviados")
                ui.label(str(checkpoint.received_total if checkpoint else 0))

        def toggle(event: Any) -> None:
            with session_scope() as session:
                settings_service.put(
                    session, user.actor, "sync", {**config, "auto": event.value}
                )

        ui.switch(
            "Permitir sincronização automática dos aparelhos",
            value=config.get("auto", True),
            on_change=toggle,
        )
        ui.label(
            "A sincronização é iniciada pelo aplicativo (ao abrir, após alterações, manualmente ou em "
            "segundo plano quando o Android permitir)."
        ).classes("t1-caption mt-1")
    with _card(
        "Conflitos", "Alterações simultâneas no mesmo campo aguardando sua decisão"
    ):
        conflicts()


def _backups(user: CurrentUser) -> None:
    with session_scope() as session:
        config = settings_service.get(session, "backup")

    def create() -> None:
        button.props("loading")
        try:
            with session_scope() as session:
                backup_service.create_backup(session, "manual", user.actor)
            kit.notify_ok("Backup criado e verificado")
        finally:
            button.props(remove="loading")
        backups_list.refresh()

    def download(filename: str) -> None:
        path = backup_service.backup_path(filename)
        ui.download(path.read_bytes(), filename, "application/zip")

    async def remove(backup_id: str) -> None:
        if await kit.confirm(
            "Excluir backup?",
            "O arquivo será removido do disco.",
            "Excluir",
            danger=True,
        ):
            with session_scope() as session:
                backup_service.delete_backup(session, user.actor, backup_id)
            backups_list.refresh()

    async def restore_from(path: Path, recovery_key: str | None = None) -> None:
        if not await kit.confirm(
            "Restaurar este backup?",
            "O estado atual será salvo em um backup de segurança antes da restauração. "
            "Os aparelhos farão uma ressincronização completa na próxima conexão.",
            "Restaurar",
            danger=True,
        ):
            return
        try:
            safety = backup_service.restore_backup(path, user.actor, recovery_key)
        except TaskOneError as exc:
            kit.notify_error(str(exc))
            return
        kit.notify_ok(f"Backup restaurado. Backup de segurança: {safety.filename}")
        ui.navigate.to("/login")

    @ui.refreshable
    def backups_list() -> None:
        with session_scope() as session:
            backups = backup_service.list_backups(session)
        if not backups:
            ui.label("Nenhum backup disponível.").classes("t1-subtitle")
            return
        kinds = {
            "manual": "Manual",
            "daily": "Diário",
            "pre_update": "Antes de atualizar",
            "pre_uninstall": "Antes de desinstalar",
            "pre_restore": "Segurança (restauração)",
        }
        for backup in backups:
            with ui.element("div").classes("t1-row-item px-0"):
                ui.icon("lock").classes("t1-muted text-[20px]")
                with ui.column().classes("gap-0 flex-1 min-w-0"):
                    ui.label(formatting.date_time(backup.created_at)).classes(
                        "text-[14.5px] font-medium"
                    )
                    ui.label(
                        f"{kinds.get(backup.kind, backup.kind)} · "
                        f"{formatting.human_size(backup.size_bytes)} · v{backup.app_version}"
                    ).classes("t1-caption")
                kit.badge(
                    "Verificado" if backup.verified_at else "Não verificado",
                    "success" if backup.verified_at else "warning",
                )
                kit.icon_button(
                    "download", lambda f=backup.filename: download(f), "Exportar"
                )
                kit.icon_button(
                    "settings_backup_restore",
                    lambda f=backup.filename: restore_from(
                        backup_service.backup_path(f)
                    ),
                    "Restaurar",
                )
                kit.icon_button(
                    "delete_outline", lambda b=backup.id: remove(b), "Excluir"
                )

    with _card(
        "Central de backups",
        "Cópias consistentes, criptografadas (AES-256-GCM) e verificadas",
    ):
        button = kit.primary_button("Criar backup agora", create, icon="backup")
        ui.element("div").classes("h-3")
        backups_list()
    with _card("Backup automático"):

        def save(**changes: Any) -> None:
            config.update(changes)
            with session_scope() as session:
                settings_service.put(session, user.actor, "backup", dict(config))
            kit.notify_ok("Preferência salva")

        ui.switch(
            "Backup automático diário",
            value=config.get("daily", True),
            on_change=lambda e: save(daily=e.value),
        )
        with ui.row().classes("gap-3 mt-3"):
            ui.number(
                "Horário (0–23)",
                value=config.get("hour", 3),
                min=0,
                max=23,
                format="%d",
                on_change=lambda e: save(hour=int(e.value or 0)),
            ).props("outlined dense").classes("w-40")
            ui.number(
                "Manter últimos",
                value=config.get("retention", 30),
                min=1,
                max=365,
                format="%d",
                on_change=lambda e: save(retention=int(e.value or 30)),
            ).props("outlined dense").classes("w-40")
        ui.label(
            "Backups manuais e de segurança nunca são removidos automaticamente."
        ).classes("t1-caption mt-2")
    with _card("Restaurar de arquivo", "Use um arquivo .t1bak exportado anteriormente"):
        key = ui.input(
            "Chave de recuperação (somente para backups de outra instalação)"
        ).props("outlined dense")
        key.classes("w-full max-w-md")

        async def uploaded(event: events.UploadEventArguments) -> None:
            target = (
                get_settings().temporary_dir
                / f"upload-{new_uuid()}{backup_service.EXTENSION}"
            )
            target.write_bytes(await event.file.read())
            try:
                await restore_from(target, key.value or None)
            finally:
                target.unlink(missing_ok=True)

        ui.upload(
            on_upload=uploaded, auto_upload=True, max_file_size=2 * 1024 * 1024 * 1024
        ).props('flat bordered accept=".t1bak"').classes("w-full max-w-md mt-3")
    ui.label(
        "Sincronização não substitui backup: mantenha cópias exportadas em outro local."
    ).classes("t1-caption mt-3")


def _export(user: CurrentUser) -> None:
    from server.web.pages.review_pages import export_menu

    with _card(
        "Exportação de informações",
        "Inclui todas as tarefas, inclusive concluídas e arquivadas",
    ):
        export_menu(
            lambda: TaskFilter(view="all", include_archived=True),
            "Exportar todas as tarefas",
        )
        ui.label(
            "Os arquivos incluem a identificação do TaskOne, data de geração e filtros utilizados."
        ).classes("t1-caption mt-3")


def _diagnostics(user: CurrentUser) -> None:
    with session_scope() as session:
        data = diagnostics_service.collect(session)

    def export() -> None:
        with session_scope() as session:
            report = diagnostics_service.sanitized_report(session)
        ui.download(report, "TaskOne-diagnostico.json", "application/json")

    integrity_ok = data["database_integrity"] == "ok"
    rows = (
        ("Serviço Windows", data["service"]),
        ("Servidor", data["server"]),
        ("API", data["api"]),
        ("Porta", str(data["port"])),
        ("Versão instalada", data["version"]),
        (
            "Versão do banco",
            f"{data['database_revision']} (esperada {data['database_expected_revision']})",
        ),
        (
            "Integridade do SQLite",
            "Íntegro" if integrity_ok else data["database_integrity"],
        ),
        ("Tamanho do banco", formatting.human_size(data["database_size"])),
        ("Memória do processo", f"{data['memory_mb']} MB"),
        ("CPU do processo", f"{data['cpu_percent']}%"),
        (
            "Espaço disponível",
            f"{formatting.human_size(data['disk_free'])} de {formatting.human_size(data['disk_total'])}",
        ),
        (
            "Dispositivos vinculados",
            f"{data['devices_active']} ativo(s) de {data['devices_total']}",
        ),
        ("Última sincronização", formatting.date_time(data["last_sync"])),
        ("Operações processadas", str(data["processed_operations"])),
        ("Conflitos pendentes", str(data["open_conflicts"])),
        ("Inconsistências", ", ".join(data["inconsistencies"]) or "Nenhuma"),
        ("Último backup", formatting.date_time(data["last_backup"])),
        ("Falhas recentes", str(len(data["recent_failures"]))),
    )
    with _card("Diagnóstico", "Estado técnico do servidor e do banco de dados"):
        with ui.row().classes("gap-2 mb-4"):
            kit.badge(
                "Banco íntegro" if integrity_ok else "Banco com problemas",
                "success" if integrity_ok else "danger",
            )
            kit.badge(
                "Sem conflitos"
                if not data["open_conflicts"]
                else f"{data['open_conflicts']} conflito(s)",
                "success" if not data["open_conflicts"] else "warning",
            )
        with ui.element("div").classes("t1-kv"):
            for label, value in rows:
                ui.label(label)
                ui.label(value)
        with ui.row().classes("gap-2 mt-5"):
            kit.soft_button("Atualizar", ui.navigate.reload, icon="refresh")
            kit.primary_button("Exportar relatório técnico", export, icon="download")
        ui.label(
            "O relatório exportado é sanitizado: não contém tarefas, nomes, credenciais ou caminhos."
        ).classes("t1-caption mt-3")


def _about(user: CurrentUser) -> None:
    with _card(APP_NAME, APP_SLOGAN), ui.element("div").classes("t1-kv"):
        ui.label("Versão")
        ui.label(APP_VERSION)
        ui.label("Protocolo de sincronização")
        ui.label(str(SYNC_PROTOCOL_VERSION))
        ui.label("Diretório de dados")
        ui.label(str(get_settings().data_dir)).classes("t1-mono")
        ui.label("Telemetria")
        ui.label("Nenhuma — nenhum dado é enviado a serviços externos")


SECTIONS = {
    "profile": _profile,
    "security": _security,
    "appearance": _appearance,
    "notifications": _notifications,
    "devices": _devices,
    "sync": _sync,
    "backups": _backups,
    "export": _export,
    "diagnostics": _diagnostics,
    "about": _about,
}


@ui.page("/ajustes", title=f"{APP_NAME} · Ajustes")
def settings_page(secao: str = "profile") -> None:
    user = require_user()
    if user is None:
        return
    section = secao if secao in SECTIONS else "profile"
    with shell(user, "settings"):
        kit.page_header("Ajustes", "Preferências, segurança e manutenção")
        with ui.element("div").classes("flex gap-6 w-full mt-6 max-md:flex-col"):
            with ui.column().classes(
                "gap-0 w-52 shrink-0 max-md:w-full max-md:flex-row max-md:flex-wrap"
            ):
                for key, label, icon in TABS:
                    with ui.link(target=f"/ajustes?secao={key}").classes(
                        "t1-nav-item m-0 mb-0.5" + (" active" if key == section else "")
                    ):
                        ui.icon(icon)
                        ui.label(label)
            with ui.column().classes("flex-1 min-w-0 gap-0 -mt-4"):
                SECTIONS[section](user)
