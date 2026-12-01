"""Central de diagnóstico e relatório técnico sanitizado."""

from __future__ import annotations

import json
import os
import platform
import shutil
import sys
from datetime import datetime
from typing import Any

import psutil
from sqlalchemy import Connection, func, select, text
from sqlalchemy.orm import Session

from server.core.config import get_settings
from server.database.migrate import current_revision, head_revision
from server.models import AuditEvent, Backup, Device, SyncConflict, SyncOperation
from server.services import backup_service
from shared.constants import APP_VERSION, SYNC_PROTOCOL_VERSION


def _service_status() -> str:
    """Estado do serviço Windows (quando aplicável)."""
    if sys.platform != "win32":
        return "Não aplicável (execução fora do Windows)"
    try:
        service = psutil.win_service_get("TaskOne")  # type: ignore[attr-defined]
        return str(service.status())
    except Exception:
        return "Não instalado como serviço"


def collect(session: Session) -> dict[str, Any]:
    settings = get_settings()
    process = psutil.Process(os.getpid())
    disk = shutil.disk_usage(settings.data_dir)
    db_size = (
        settings.database_path.stat().st_size if settings.database_path.exists() else 0
    )
    devices = session.scalars(select(Device).where(Device.is_server.is_(False))).all()
    last_backup = session.scalar(
        select(Backup)
        .where(Backup.deleted_at.is_(None))
        .order_by(Backup.created_at.desc())
    )
    failures = session.scalars(
        select(AuditEvent)
        .where(AuditEvent.result != "success")
        .order_by(AuditEvent.created_at.desc())
        .limit(10)
    ).all()
    # Reutiliza a conexão da sessão: uma segunda conexão aguardaria a trava.
    connection = session.connection()
    revision = current_revision(connection)
    integrity = str(connection.execute(text("PRAGMA integrity_check")).scalar())
    return {
        "generated_at": datetime.now().astimezone().isoformat(),
        "version": APP_VERSION,
        "protocol": SYNC_PROTOCOL_VERSION,
        "service": _service_status(),
        "server": "Em execução",
        "api": "Disponível",
        "port": settings.port,
        "python": platform.python_version(),
        "platform": f"{platform.system()} {platform.release()}",
        "database_revision": revision,
        "database_expected_revision": head_revision(),
        "database_integrity": integrity,
        "database_size": db_size,
        "memory_mb": round(process.memory_info().rss / 1024 / 1024, 1),
        "cpu_percent": process.cpu_percent(interval=0.1),
        "disk_free": disk.free,
        "disk_total": disk.total,
        "devices_total": len(devices),
        "devices_active": sum(1 for d in devices if d.revoked_at is None),
        "last_sync": max(
            (d.last_sync_at for d in devices if d.last_sync_at), default=None
        ),
        "processed_operations": session.scalar(select(func.count(SyncOperation.op_id)))
        or 0,
        "open_conflicts": session.scalar(
            select(func.count(SyncConflict.id)).where(
                SyncConflict.resolved_at.is_(None)
            )
        )
        or 0,
        "last_backup": last_backup.created_at if last_backup else None,
        "last_backup_verified": bool(last_backup and last_backup.verified_at),
        "sync_epoch": backup_service.sync_epoch(session),
        "recent_failures": [
            {
                "when": f.created_at.isoformat(),
                "entity": f.entity,
                "operation": f.operation,
            }
            for f in failures
        ],
        "inconsistencies": _inconsistencies(connection),
    }


def _inconsistencies(connection: Connection) -> list[str]:
    problems: list[str] = []
    rows = connection.execute(text("PRAGMA foreign_key_check")).fetchall()
    if rows:
        problems.append(f"{len(rows)} referência(s) inválida(s) entre tabelas")
    duplicates = connection.execute(
        text(
            "SELECT COUNT(*) FROM (SELECT recurrence_rule_id, occurrence_date FROM tasks "
            "WHERE recurrence_rule_id IS NOT NULL GROUP BY 1, 2 HAVING COUNT(*) > 1)"
        )
    ).scalar()
    if duplicates:
        problems.append(f"{duplicates} ocorrência(s) recorrente(s) duplicada(s)")
    return problems


def sanitized_report(session: Session) -> bytes:
    """Relatório técnico sem dados pessoais, nomes de dispositivos ou caminhos."""
    data = collect(session)
    data.pop("sync_epoch", None)
    for key in ("last_sync", "last_backup"):
        if isinstance(data.get(key), datetime):
            data[key] = data[key].isoformat()
    return json.dumps(data, ensure_ascii=False, indent=2, default=str).encode("utf-8")
