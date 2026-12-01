"""Integração da autenticação com o armazenamento de sessão do NiceGUI."""

from __future__ import annotations

from dataclasses import dataclass

from nicegui import app, ui

from server.database.session import session_scope
from server.services import auth_service, settings_service
from server.services.context import Actor

TOKEN_KEY = "taskone_token"  # noqa: S105  # nosec B105 - nome da chave


@dataclass(frozen=True)
class CurrentUser:
    id: str
    name: str
    username: str
    actor: Actor
    theme: str
    accent: str


def current_user() -> CurrentUser | None:
    token = app.storage.user.get(TOKEN_KEY)
    with session_scope() as session:
        user = auth_service.validate_session(session, token)
        if user is None:
            return None
        appearance = settings_service.get(session, "appearance")
        return CurrentUser(
            id=user.id,
            name=user.name,
            username=user.username,
            actor=auth_service.web_actor(session, user.id),
            theme=appearance.get("theme", "auto"),
            accent=appearance.get("accent", "#2563EB"),
        )


def require_user() -> CurrentUser | None:
    """Retorna o usuário autenticado ou redireciona para o login."""
    with session_scope() as session:
        configured = auth_service.is_configured(session)
    if not configured:
        ui.navigate.to("/configuracao-inicial")
        return None
    user = current_user()
    if user is None:
        app.storage.user.pop(TOKEN_KEY, None)
        ui.navigate.to("/login")
        return None
    return user


def sign_in(token: str) -> None:
    app.storage.user[TOKEN_KEY] = token


def sign_out() -> None:
    token = app.storage.user.pop(TOKEN_KEY, None)
    with session_scope() as session:
        auth_service.logout(session, token)
