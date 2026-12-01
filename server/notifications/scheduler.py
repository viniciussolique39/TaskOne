"""Rotinas em segundo plano do servidor (APScheduler).

* geração idempotente de ocorrências recorrentes;
* backup automático diário com política de retenção;
* limpeza de *nonces* e códigos de pareamento expirados.

As notificações visuais do Windows ficam a cargo do agente na sessão do
usuário (``windows/agent``), pois serviços do Windows não exibem
notificações na área de trabalho.
"""

from __future__ import annotations

from datetime import date

from apscheduler.schedulers.background import BackgroundScheduler
from loguru import logger
from sqlalchemy import select

from server.database.session import session_scope
from server.models import Backup
from server.services import backup_service, recurrence_service, settings_service
from server.services.context import SYSTEM_ACTOR

_scheduler: BackgroundScheduler | None = None
RECURRENCE_INTERVAL_MINUTES = 60
BACKUP_CHECK_INTERVAL_MINUTES = 30


def generate_recurrences() -> None:
    try:
        with session_scope() as session:
            created = recurrence_service.generate_occurrences(session, SYSTEM_ACTOR)
        if created:
            logger.info("{} ocorrência(s) recorrente(s) gerada(s)", created)
    except Exception:
        logger.exception("Falha ao gerar ocorrências recorrentes")


def daily_backup() -> None:
    """Cria o backup diário uma única vez por dia, após o horário configurado."""
    from datetime import datetime

    try:
        with session_scope() as session:
            config = settings_service.get(session, "backup")
            if not config.get("daily", True) or datetime.now().hour < int(
                config.get("hour", 3)
            ):
                return
            today = date.today().isoformat()
            existing = [
                b
                for b in session.scalars(select(Backup).where(Backup.kind == "daily"))
                if b.created_at.astimezone().date().isoformat() == today
            ]
            if existing:
                return
            backup_service.create_backup(session, "daily")
            backup_service.apply_retention(session, int(config.get("retention", 30)))
        logger.info("Backup diário criado")
    except Exception:
        logger.exception("Falha no backup diário")


def start_background_jobs() -> None:
    global _scheduler
    if _scheduler is not None:
        return
    _scheduler = BackgroundScheduler(daemon=True)
    _scheduler.add_job(
        generate_recurrences,
        "interval",
        minutes=RECURRENCE_INTERVAL_MINUTES,
        id="recurrence",
        next_run_time=_now(),
        max_instances=1,
        coalesce=True,
    )
    _scheduler.add_job(
        daily_backup,
        "interval",
        minutes=BACKUP_CHECK_INTERVAL_MINUTES,
        id="backup",
        next_run_time=_now(),
        max_instances=1,
        coalesce=True,
    )
    _scheduler.start()


def stop_background_jobs() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None


def _now():  # noqa: ANN202
    from datetime import datetime

    return datetime.now().astimezone()
