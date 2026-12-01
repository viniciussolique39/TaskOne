"""Ponto de entrada do servidor TaskOne (API REST + portal WEB)."""

from __future__ import annotations

import os
import secrets
import sys
import threading
from pathlib import Path

from server.core.config import get_settings

# Sessões do navegador contêm tokens: ficam no diretório protegido de dados,
# nunca na pasta de trabalho (onde poderiam ir parar no versionamento).
# Precisa ser definido antes da importação do NiceGUI.
os.environ.setdefault(
    "NICEGUI_STORAGE_PATH", str(get_settings().security_dir / "web-sessions")
)

import uvicorn  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from loguru import logger  # noqa: E402
from nicegui import app as nicegui_app  # noqa: E402
from nicegui import ui  # noqa: E402

from server.app import create_api_app  # noqa: E402
from server.core.logging import configure_logging
from server.database.bootstrap import initialize_database
from shared.constants import APP_NAME, APP_VERSION

ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT / "assets"
STYLES = Path(__file__).resolve().parent / "web" / "styles" / "taskone.css"


def _storage_secret() -> str:
    """Segredo local para assinar o cookie de sessão do navegador."""
    path = get_settings().security_dir / "web_storage.key"
    if not path.exists():
        path.write_text(secrets.token_urlsafe(48), encoding="utf-8")
        path.chmod(0o600)
    return path.read_text(encoding="utf-8").strip()


def _register_pages() -> None:
    # A importação registra as rotas ``@ui.page``.
    from server.web.pages import (  # noqa: F401
        auth_pages,
        catalog_pages,
        planning_pages,
        review_pages,
        settings_pages,
        task_pages,
    )


def create_app() -> FastAPI:
    settings = get_settings()
    settings.ensure_directories()
    configure_logging()
    initialize_database()
    app = create_api_app()
    nicegui_app.add_static_files("/assets", ASSETS_DIR)
    ui.add_css(STYLES.read_text(encoding="utf-8"), shared=True)
    ui.add_head_html('<meta name="color-scheme" content="light dark">', shared=True)
    _register_pages()
    from server.notifications.scheduler import (
        start_background_jobs,
        stop_background_jobs,
    )
    from server.synchronization import discovery

    nicegui_app.on_startup(start_background_jobs)
    # O registro mDNS é bloqueante: roda fora do laço de eventos.
    nicegui_app.on_startup(
        lambda: threading.Thread(
            target=discovery.start_advertising, args=(settings.port,), daemon=True
        ).start()
    )
    nicegui_app.on_shutdown(stop_background_jobs)
    nicegui_app.on_shutdown(discovery.stop_advertising)
    ui.run_with(
        app,
        title=APP_NAME,
        favicon=ASSETS_DIR / "icons" / "favicon.svg",
        language="pt-BR",
        storage_secret=_storage_secret(),
        show_welcome_message=False,
        dark=None,
    )
    logger.info("{} {} iniciado em {}", APP_NAME, APP_VERSION, settings.data_dir)
    return app


PORT_IN_USE_MESSAGE = """
A porta {port} já está em uso{owner}.
O TaskOne não pode iniciar enquanto outro programa usar essa porta.

Possíveis soluções:
  1. Se uma versão anterior do TaskOne estiver instalada como serviço,
     pare-a (PowerShell como administrador):  Stop-Service TaskOne
  2. Descubra o processo:  netstat -ano | findstr :{port}
     e encerre-o:            taskkill /PID <número> /F
  3. Ou use outra porta nesta janela:  $env:TASKONE_PORT=3001
"""


def run() -> None:
    from server.core.network import port_in_use, process_on_port

    settings = get_settings()
    # Verifica antes de iniciar, para não deixar o banco e as rotinas ativos à toa.
    if port_in_use(settings.port, settings.host):
        owner = process_on_port(settings.port)
        print(
            PORT_IN_USE_MESSAGE.format(
                port=settings.port, owner=f" por {owner}" if owner else ""
            ),
            file=sys.stderr,
        )
        sys.exit(1)
    uvicorn.run(
        create_app(),
        host=settings.host,
        port=settings.port,
        log_level="warning",
        proxy_headers=False,
    )


if __name__ == "__main__":
    run()
