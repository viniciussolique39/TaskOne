"""Fixtures comuns: cada teste usa um diretório de dados isolado."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from server.core import config
from server.database import session as db_session
from server.database.bootstrap import initialize_database
from server.services import auth_service
from server.services.context import Actor

TEST_PASSWORD = "senhaForte123"


@pytest.fixture()
def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    monkeypatch.setenv("TASKONE_DATA_DIR", str(tmp_path / "data"))
    config.get_settings.cache_clear()
    db_session.reset_engine_cache()
    initialize_database()
    yield tmp_path / "data"
    db_session.reset_engine_cache()
    config.get_settings.cache_clear()


@pytest.fixture()
def session(data_dir: Path) -> Iterator[Session]:
    with db_session.session_scope() as active:
        yield active


@pytest.fixture()
def account(data_dir: Path) -> auth_service.SetupResult:
    with db_session.session_scope() as active:
        return auth_service.setup_account(
            active, "Pessoa Teste", "teste", TEST_PASSWORD, TEST_PASSWORD
        )


@pytest.fixture()
def actor(account: auth_service.SetupResult) -> Actor:
    with db_session.session_scope() as active:
        return auth_service.web_actor(active, account.user_id)
