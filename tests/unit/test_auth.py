from datetime import timedelta

import pytest
from sqlalchemy import select

from server.core.exceptions import (
    AccountLockedError,
    AuthenticationError,
    ValidationError,
)
from server.database.session import session_scope
from server.models import AuditEvent, AuthAttempt, User, WebSession
from server.services import auth_service
from tests.conftest import TEST_PASSWORD


def test_first_access_creates_single_account(account):
    with session_scope() as session:
        user = session.scalar(select(User))
        assert user.username == "teste"
        assert user.password_hash.startswith("$argon2id$")
        assert TEST_PASSWORD not in user.password_hash
        assert auth_service.is_configured(session)
    with pytest.raises(ValidationError), session_scope() as session:
        auth_service.setup_account(
            session, "Outra", "outra", TEST_PASSWORD, TEST_PASSWORD
        )


def test_setup_validates_password(data_dir):
    with pytest.raises(ValidationError), session_scope() as session:
        auth_service.setup_account(session, "A", "abc", "curta", "curta")
    with pytest.raises(ValidationError), session_scope() as session:
        auth_service.setup_account(session, "A", "abc", "senha1234", "senha9999")


def test_login_and_session(account):
    with session_scope() as session:
        result = auth_service.login(session, "TESTE", TEST_PASSWORD)
    with session_scope() as session:
        user = auth_service.validate_session(session, result.token)
        assert user is not None and user.id == account.user_id
        stored = session.scalar(select(WebSession))
        assert stored.token_hash != result.token  # token nunca é salvo em texto puro


def test_wrong_password_is_registered_and_locks(account):
    for _ in range(5):
        with pytest.raises(AuthenticationError), session_scope() as session:
            auth_service.login(session, "teste", "errada123")
    with pytest.raises(AccountLockedError), session_scope() as session:
        auth_service.login(session, "teste", TEST_PASSWORD)
    with session_scope() as session:
        attempts = session.scalars(select(AuthAttempt)).all()
        assert len(attempts) == 6
        assert all(not attempt.success for attempt in attempts)
        events = session.scalars(
            select(AuditEvent).where(AuditEvent.operation == "login_failed")
        ).all()
        assert len(events) == 5
        for event in events:
            assert "errada123" not in str(event.after) + str(event.before)


def test_session_expiration_and_inactivity(account):
    with session_scope() as session:
        token = auth_service.login(session, "teste", TEST_PASSWORD).token
    with session_scope() as session:
        stored = session.scalar(select(WebSession))
        stored.last_activity_at = stored.last_activity_at - timedelta(hours=2)
    with session_scope() as session:
        assert auth_service.validate_session(session, token) is None


def test_logout_revokes(account):
    with session_scope() as session:
        token = auth_service.login(session, "teste", TEST_PASSWORD).token
    with session_scope() as session:
        auth_service.logout(session, token)
    with session_scope() as session:
        assert auth_service.validate_session(session, token) is None


def test_password_recovery_keeps_data_and_rotates_key(account):
    with session_scope() as session:
        token = auth_service.login(session, "teste", TEST_PASSWORD).token
    with session_scope() as session:
        new_key = auth_service.recover_password(
            session,
            "teste",
            account.recovery_key.lower(),
            "novaSenha456",
            "novaSenha456",
        )
    assert new_key != account.recovery_key
    with session_scope() as session:
        assert auth_service.validate_session(session, token) is None
        auth_service.login(session, "teste", "novaSenha456")
    with pytest.raises(AuthenticationError), session_scope() as session:
        auth_service.recover_password(
            session, "teste", account.recovery_key, "x1234567", "x1234567"
        )


def test_change_password(account):
    with session_scope() as session:
        user = session.scalar(select(User))
        with pytest.raises(AuthenticationError):
            auth_service.change_password(
                session, user, "errada", "nova12345", "nova12345"
            )
    with session_scope() as session:
        user = session.scalar(select(User))
        auth_service.change_password(
            session, user, TEST_PASSWORD, "nova12345", "nova12345"
        )
    with session_scope() as session:
        auth_service.login(session, "teste", "nova12345")
