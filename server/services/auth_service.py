"""Configuração inicial, autenticação, sessões e recuperação de senha."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import timedelta
from typing import NoReturn

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from server.core import security
from server.core.config import (
    INACTIVITY_LOCK_MINUTES,
    LOCKOUT_MINUTES,
    MAX_LOGIN_ATTEMPTS,
    REMEMBER_TTL_DAYS,
    SESSION_TTL_HOURS,
)
from server.core.exceptions import (
    AccountLockedError,
    AuthenticationError,
    ValidationError,
)
from server.models import AuthAttempt, Device, User, WebSession
from server.models.base import utcnow
from server.services import audit
from server.services.context import Actor
from shared.constants import APP_NAME, Operation, Origin

USERNAME_PATTERN = re.compile(r"^[a-zA-Z0-9_.-]{3,40}$")
GENERIC_LOGIN_ERROR = "Usuário ou senha inválidos."


@dataclass(frozen=True)
class SetupResult:
    user_id: str
    recovery_key: str


@dataclass(frozen=True)
class LoginResult:
    token: str
    user_id: str
    name: str


def is_configured(session: Session) -> bool:
    return (session.scalar(select(func.count(User.id))) or 0) > 0


def get_user(session: Session) -> User | None:
    return session.scalar(select(User).limit(1))


def server_device(session: Session) -> Device:
    """Dispositivo que representa o próprio servidor/portal WEB."""
    device = session.scalar(select(Device).where(Device.is_server.is_(True)))
    if device is None:
        device = Device(name=f"{APP_NAME} Servidor", kind="server", is_server=True)
        session.add(device)
        session.flush()
    return device


def web_actor(session: Session, user_id: str | None) -> Actor:
    return Actor(
        user_id=user_id, device_id=server_device(session).id, origin=Origin.WEB
    )


def _validate_new_account(
    name: str, username: str, password: str, confirm: str
) -> None:
    if not name.strip():
        raise ValidationError("Informe seu nome.")
    if len(name.strip()) > 80:
        raise ValidationError("O nome deve ter no máximo 80 caracteres.")
    if not USERNAME_PATTERN.match(username):
        raise ValidationError(
            "O usuário deve ter de 3 a 40 caracteres: letras, números, '.', '_' ou '-'."
        )
    if password != confirm:
        raise ValidationError("A confirmação de senha não confere.")
    problem = security.validate_password_strength(password)
    if problem:
        raise ValidationError(problem)


def setup_account(
    session: Session, name: str, username: str, password: str, confirm: str
) -> SetupResult:
    """Cria a conta única. Após a criação, o cadastro inicial é desabilitado."""
    if is_configured(session):
        raise ValidationError("O TaskOne já foi configurado.")
    _validate_new_account(name, username, password, confirm)
    recovery_key = security.new_recovery_key()
    user = User(
        name=name.strip(),
        username=username.strip().lower(),
        password_hash=security.hash_password(password),
        recovery_hash=security.hash_password(
            security.normalize_recovery_key(recovery_key)
        ),
    )
    session.add(user)
    session.flush()
    from server.services import backup_service

    backup_service.wrap_with_recovery_key(recovery_key)
    actor = web_actor(session, user.id)
    audit.record_event(
        session,
        actor,
        "users",
        Operation.SETUP,
        user.id,
        after={"name": user.name, "username": user.username},
        summary="Conta criada na configuração inicial",
    )
    return SetupResult(user_id=user.id, recovery_key=recovery_key)


def _register_attempt(
    session: Session,
    username: str,
    success: bool,
    reason: str | None,
    origin: str,
    client: str | None,
) -> None:
    session.add(
        AuthAttempt(
            username=username[:40],
            success=success,
            reason=reason,
            origin=origin,
            client_address=client,
        )
    )


def _fail(session: Session, error: Exception) -> NoReturn:
    """Persiste o registro da falha antes de propagar o erro."""
    session.commit()
    raise error


def verify_credentials(
    session: Session,
    username: str,
    password: str,
    origin: str = Origin.WEB,
    client: str | None = None,
) -> User:
    """Valida usuário e senha aplicando bloqueio temporário progressivo.

    As falhas são persistidas (``commit``) antes de a exceção ser lançada,
    para que o contador de tentativas não seja desfeito pelo rollback.
    """
    normalized = username.strip().lower()
    user = session.scalar(select(User).where(User.username == normalized))
    now = utcnow()
    if user is None:
        security.hash_password(password)  # tempo constante aproximado
        _register_attempt(session, normalized, False, "unknown_user", origin, client)
        _fail(session, AuthenticationError(GENERIC_LOGIN_ERROR))
    if user.locked_until and user.locked_until > now:
        _register_attempt(session, normalized, False, "locked", origin, client)
        minutes = max(1, int((user.locked_until - now).total_seconds() // 60) + 1)
        _fail(
            session,
            AccountLockedError(
                f"Muitas tentativas. Tente novamente em {minutes} minuto(s)."
            ),
        )
    if not security.verify_password(user.password_hash, password):
        user.failed_attempts += 1
        reason = "wrong_password"
        if user.failed_attempts >= MAX_LOGIN_ATTEMPTS:
            user.locked_until = now + timedelta(minutes=LOCKOUT_MINUTES)
            user.failed_attempts = 0
            reason = "locked_now"
        _register_attempt(session, normalized, False, reason, origin, client)
        audit.record_event(
            session,
            Actor(user.id, server_device(session).id, origin),
            "users",
            Operation.LOGIN_FAILED,
            user.id,
            summary=f"Falha de autenticação ({origin})",
            result="failure",
        )
        _fail(session, AuthenticationError(GENERIC_LOGIN_ERROR))
    if security.needs_rehash(user.password_hash):
        user.password_hash = security.hash_password(password)
    user.failed_attempts = 0
    user.locked_until = None
    _register_attempt(session, normalized, True, None, origin, client)
    return user


def login(
    session: Session,
    username: str,
    password: str,
    remember: bool = False,
    client: str | None = None,
) -> LoginResult:
    user = verify_credentials(session, username, password, Origin.WEB, client)
    token = security.new_token()
    now = utcnow()
    ttl = (
        timedelta(days=REMEMBER_TTL_DAYS)
        if remember
        else timedelta(hours=SESSION_TTL_HOURS)
    )
    session.add(
        WebSession(
            user_id=user.id,
            token_hash=security.hash_token(token),
            remember=remember,
            expires_at=now + ttl,
            last_activity_at=now,
            client_info=(client or "")[:200] or None,
        )
    )
    audit.record_event(
        session,
        web_actor(session, user.id),
        "users",
        Operation.LOGIN,
        user.id,
        summary="Login no portal WEB",
    )
    return LoginResult(token=token, user_id=user.id, name=user.name)


def validate_session(session: Session, token: str | None) -> User | None:
    """Valida a sessão e aplica expiração absoluta e por inatividade."""
    if not token:
        return None
    web_session = session.scalar(
        select(WebSession).where(WebSession.token_hash == security.hash_token(token))
    )
    now = utcnow()
    if web_session is None or web_session.revoked_at is not None:
        return None
    if web_session.expires_at <= now:
        web_session.revoked_at = now
        return None
    if not web_session.remember:
        idle_limit = web_session.last_activity_at + timedelta(
            minutes=INACTIVITY_LOCK_MINUTES
        )
        if idle_limit <= now:
            web_session.revoked_at = now
            return None
    user = session.get(User, web_session.user_id)
    if user is None or web_session.created_at < user.password_changed_at:
        web_session.revoked_at = now
        return None
    web_session.last_activity_at = now
    return user


def logout(session: Session, token: str | None) -> None:
    if not token:
        return
    web_session = session.scalar(
        select(WebSession).where(WebSession.token_hash == security.hash_token(token))
    )
    if web_session and web_session.revoked_at is None:
        web_session.revoked_at = utcnow()
        audit.record_event(
            session,
            web_actor(session, web_session.user_id),
            "users",
            Operation.LOGOUT,
            web_session.user_id,
            summary="Logout do portal WEB",
        )


def _revoke_all_sessions(session: Session, user_id: str) -> None:
    session.execute(
        update(WebSession)
        .where(WebSession.user_id == user_id, WebSession.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )


def change_password(
    session: Session, user: User, current: str, new: str, confirm: str
) -> None:
    if not security.verify_password(user.password_hash, current):
        raise AuthenticationError("A senha atual está incorreta.")
    if new != confirm:
        raise ValidationError("A confirmação de senha não confere.")
    problem = security.validate_password_strength(new)
    if problem:
        raise ValidationError(problem)
    user.password_hash = security.hash_password(new)
    user.password_changed_at = utcnow()
    user.updated_at = utcnow()
    _revoke_all_sessions(session, user.id)
    audit.record_event(
        session,
        web_actor(session, user.id),
        "users",
        Operation.PASSWORD_CHANGE,
        user.id,
        summary="Senha alterada",
    )


def recover_password(
    session: Session, username: str, recovery_key: str, new: str, confirm: str
) -> str:
    """Redefine a senha com a chave de recuperação e gera uma nova chave.

    Os dados existentes são preservados. A chave antiga deixa de valer.
    """
    user = session.scalar(select(User).where(User.username == username.strip().lower()))
    normalized = security.normalize_recovery_key(recovery_key)
    if user is None or not security.verify_password(user.recovery_hash, normalized):
        _register_attempt(session, username, False, "bad_recovery", Origin.WEB, None)
        _fail(
            session, AuthenticationError("Usuário ou chave de recuperação inválidos.")
        )
    if new != confirm:
        raise ValidationError("A confirmação de senha não confere.")
    problem = security.validate_password_strength(new)
    if problem:
        raise ValidationError(problem)
    new_key = security.new_recovery_key()
    from server.services import backup_service

    backup_service.wrap_with_recovery_key(new_key)
    user.password_hash = security.hash_password(new)
    user.recovery_hash = security.hash_password(
        security.normalize_recovery_key(new_key)
    )
    user.password_changed_at = utcnow()
    user.failed_attempts = 0
    user.locked_until = None
    _revoke_all_sessions(session, user.id)
    audit.record_event(
        session,
        web_actor(session, user.id),
        "users",
        Operation.PASSWORD_RECOVERY,
        user.id,
        summary="Senha redefinida com chave de recuperação",
    )
    return new_key


def update_profile(session: Session, user: User, name: str) -> None:
    if not name.strip() or len(name.strip()) > 80:
        raise ValidationError("Informe um nome com até 80 caracteres.")
    before = {"name": user.name}
    user.name = name.strip()
    user.updated_at = utcnow()
    audit.record_event(
        session,
        web_actor(session, user.id),
        "users",
        Operation.UPDATE,
        user.id,
        before=before,
        after={"name": user.name},
        summary="Perfil atualizado",
    )


def recent_attempts(session: Session, limit: int = 20) -> list[AuthAttempt]:
    return list(
        session.scalars(
            select(AuthAttempt).order_by(AuthAttempt.created_at.desc()).limit(limit)
        )
    )
