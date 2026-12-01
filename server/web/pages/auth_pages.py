"""Configuração inicial, login e recuperação de senha."""

from __future__ import annotations

from nicegui import ui
from starlette.requests import Request

from server.core.exceptions import TaskOneError
from server.database.session import session_scope
from server.services import auth_service
from server.web import session as web_session
from server.web.components import kit
from shared.constants import APP_NAME, APP_SLOGAN, APP_VERSION


def _brand(subtitle: str) -> None:
    with ui.element("div").classes("t1-logo t1-auth-logo"):
        ui.icon("check")
    ui.label(APP_NAME).classes("t1-display text-center w-full")
    ui.label(subtitle).classes("t1-subtitle text-center w-full mb-6")


def _password(label: str) -> ui.input:
    return (
        ui.input(label, password=True, password_toggle_button=True)
        .props("outlined")
        .classes("w-full")
    )


def _footer() -> None:
    ui.label(f"Versão {APP_VERSION}").classes("t1-caption text-center w-full mt-6")


def _configured() -> bool:
    with session_scope() as session:
        return auth_service.is_configured(session)


@ui.page("/configuracao-inicial", title=f"{APP_NAME} · Configuração inicial")
def setup_page() -> None:
    ui.dark_mode(None)
    if _configured():
        ui.navigate.to("/login")
        return
    with ui.element("div").classes("t1-auth-wrap w-full"):
        card = ui.element("div").classes("t1-card t1-auth-card t1-fade-in")
    with card:
        _brand("Vamos configurar seu espaço pessoal.")
        name = ui.input("Seu nome").props("outlined autofocus").classes("w-full")
        username = ui.input("Nome de usuário").props("outlined").classes("w-full mt-3")
        password = _password("Senha").classes("mt-3")
        confirm = _password("Confirmar senha").classes("mt-3")
        ui.label("Mínimo de 8 caracteres, combinando letras e números.").classes(
            "t1-caption mt-2"
        )

        def create() -> None:
            button.props("loading")
            try:
                with session_scope() as session:
                    result = auth_service.setup_account(
                        session,
                        name.value,
                        username.value,
                        password.value,
                        confirm.value,
                    )
            except TaskOneError as exc:
                kit.notify_error(str(exc))
                button.props(remove="loading")
                return
            _show_recovery_key(card, result.recovery_key)

        button = kit.primary_button("Criar conta", create).classes("w-full mt-5 h-11")
        _footer()


def _show_recovery_key(card: ui.element, key: str) -> None:
    card.clear()
    with card:
        with (
            ui.element("div")
            .classes("t1-logo t1-auth-logo")
            .style("background: var(--t1-success)")
        ):
            ui.icon("key")
        ui.label("Guarde sua chave de recuperação").classes(
            "t1-title text-center w-full"
        )
        ui.label(
            "Ela é a única forma de redefinir sua senha sem perder dados. "
            "Anote em local seguro — ela não será exibida novamente."
        ).classes("t1-subtitle text-center w-full mt-1 mb-5")
        ui.label(key).classes("t1-key w-full")
        acknowledged = ui.checkbox("Guardei a chave em local seguro").classes("mt-4")
        go = kit.primary_button("Ir para o login", lambda: ui.navigate.to("/login"))
        go.classes("w-full mt-3 h-11").bind_enabled_from(acknowledged, "value")


@ui.page("/login", title=f"{APP_NAME} · Entrar")
def login_page(request: Request) -> None:
    ui.dark_mode(None)
    if not _configured():
        ui.navigate.to("/configuracao-inicial")
        return
    if web_session.current_user() is not None:
        ui.navigate.to("/")
        return
    with ui.element("div").classes("t1-auth-wrap w-full"):
        card = ui.element("div").classes("t1-card t1-auth-card t1-fade-in")
    with card:
        _brand(APP_SLOGAN)
        username = (
            ui.input("Usuário")
            .props("outlined autofocus autocomplete=username")
            .classes("w-full")
        )
        password = (
            _password("Senha").classes("mt-3").props("autocomplete=current-password")
        )
        with ui.row().classes("w-full items-center justify-between mt-2"):
            remember = ui.checkbox("Manter conectado").props("dense")
            ui.link("Esqueci a senha", "/recuperar-senha").classes(
                "text-[13px] text-primary no-underline"
            )
        error = (
            ui.label("")
            .classes("text-[13px] mt-3 w-full text-center")
            .style("color: var(--t1-danger)")
        )
        client = request.client.host if request.client else None

        def submit() -> None:
            if button.props.get("loading"):
                return
            button.props("loading")
            error.text = ""
            try:
                with session_scope() as session:
                    result = auth_service.login(
                        session,
                        username.value or "",
                        password.value or "",
                        bool(remember.value),
                        client,
                    )
            except TaskOneError as exc:
                error.text = str(exc)
                password.value = ""
                button.props(remove="loading")
                return
            web_session.sign_in(result.token)
            ui.navigate.to("/")

        password.on("keydown.enter", submit)
        button = kit.primary_button("Entrar", submit).classes("w-full mt-4 h-11")
        _footer()


@ui.page("/recuperar-senha", title=f"{APP_NAME} · Recuperar acesso")
def recover_page() -> None:
    ui.dark_mode(None)
    with ui.element("div").classes("t1-auth-wrap w-full"):
        card = ui.element("div").classes("t1-card t1-auth-card t1-fade-in")
    with card:
        _brand("Recupere o acesso com sua chave.")
        username = ui.input("Usuário").props("outlined").classes("w-full")
        key = (
            ui.input("Chave de recuperação")
            .props("outlined")
            .classes("w-full mt-3 t1-mono")
        )
        password = _password("Nova senha").classes("mt-3")
        confirm = _password("Confirmar nova senha").classes("mt-3")

        def submit() -> None:
            try:
                with session_scope() as session:
                    new_key = auth_service.recover_password(
                        session,
                        username.value or "",
                        key.value or "",
                        password.value or "",
                        confirm.value or "",
                    )
            except TaskOneError as exc:
                kit.notify_error(str(exc))
                return
            kit.notify_ok("Senha redefinida. Seus dados foram preservados.")
            _show_recovery_key(card, new_key)

        kit.primary_button("Redefinir senha", submit).classes("w-full mt-5 h-11")
        ui.link("Voltar ao login", "/login").classes(
            "block text-center w-full mt-4 text-[13px] no-underline"
        )
        _footer()
