"""API REST local utilizada pelo aplicativo Android.

Todas as rotas de sincronização recebem e devolvem envelopes cifrados
(AES-256-GCM). Erros são respondidos sem detalhes internos.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request
from loguru import logger

from server.core.exceptions import AuthenticationError, TaskOneError
from server.database.session import session_scope
from server.services import auth_service, backup_service
from server.synchronization import device_service, sync_service
from shared.constants import (
    APP_VERSION,
    MIN_COMPATIBLE_PROTOCOL,
    SYNC_PROTOCOL_VERSION,
    Operation,
)
from shared.protocol import crypto

router = APIRouter(prefix="/api")


def _client(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.get("/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "version": APP_VERSION, "protocol": SYNC_PROTOCOL_VERSION}


@router.get("/server-info")
def server_info() -> dict[str, Any]:
    with session_scope() as session:
        configured = auth_service.is_configured(session)
    return {**device_service.server_identity(), "configured": configured}


@router.post("/pairing")
def pairing(envelope: dict[str, Any], request: Request) -> dict[str, str]:
    try:
        with session_scope() as session:
            return device_service.pair_device(session, envelope, _client(request))
    except AuthenticationError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except TaskOneError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _secure_call(request: Request, envelope: dict[str, Any], handler) -> dict[str, str]:  # noqa: ANN001
    path = request.url.path
    if backup_service.MAINTENANCE.is_set():
        raise HTTPException(
            status_code=503, detail="Servidor em manutenção. Tente novamente."
        )
    try:
        with session_scope() as session:
            device, payload, secret = device_service.authenticate_request(
                session, request.method, path, envelope
            )
            result = handler(session, device, payload)
            return crypto.seal_sync_response(secret, str(envelope["nonce"]), result)
    except AuthenticationError as exc:
        logger.warning("Requisição de sincronização recusada: {}", exc)
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except TaskOneError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/sync/handshake")
def handshake(envelope: dict[str, Any], request: Request) -> dict[str, str]:
    def handler(session, device, payload):  # noqa: ANN001, ANN202
        protocol = int(payload.get("protocol", 0))
        device.app_version = str(payload.get("app_version", device.app_version or ""))[
            :20
        ]
        device.protocol_version = protocol
        user = auth_service.get_user(session)
        return {
            "compatible": protocol >= MIN_COMPATIBLE_PROTOCOL,
            "protocol": SYNC_PROTOCOL_VERSION,
            "server_version": APP_VERSION,
            "user": {"name": user.name, "username": user.username} if user else None,
            "sync_epoch": backup_service.sync_epoch(session),
        }

    return _secure_call(request, envelope, handler)


@router.post("/sync/push")
def push(envelope: dict[str, Any], request: Request) -> dict[str, str]:
    def handler(session, device, payload):  # noqa: ANN001, ANN202
        user = auth_service.get_user(session)
        results = sync_service.push(
            session, device, user.id if user else None, payload.get("operations", [])
        )
        _log_sync(session, device, user, f"{len(results)} operação(ões) recebida(s)")
        return {"results": results}

    return _secure_call(request, envelope, handler)


@router.post("/sync/pull")
def pull(envelope: dict[str, Any], request: Request) -> dict[str, str]:
    def handler(session, device, payload):  # noqa: ANN001, ANN202
        return sync_service.pull(
            session,
            device,
            int(payload.get("since", 0)),
            int(payload.get("limit", 500)),
        )

    return _secure_call(request, envelope, handler)


def _log_sync(session, device, user, summary: str) -> None:  # noqa: ANN001
    from server.services import audit
    from server.services.context import Actor

    audit.record_event(
        session,
        Actor(user.id if user else None, device.id, "apk"),
        "system",
        Operation.SYNC,
        device.id,
        summary=summary,
        sync_status="synced",
    )


# --------------------------------------------------------------------------
# Agente local de notificações (Windows)
# --------------------------------------------------------------------------


def _agent_token_valid(request: Request) -> bool:
    from server.core import security
    from server.core.config import get_settings

    if request.client is None or request.client.host not in ("127.0.0.1", "::1"):
        return False
    path = get_settings().data_dir / "config" / "agent.token"
    provided = request.headers.get("X-TaskOne-Agent", "")
    if not path.exists() or not provided:
        return False
    return security.constant_time_equals(path.read_text("utf-8").strip(), provided)


@router.post("/agent/due-reminders")
def agent_due_reminders(request: Request) -> dict[str, Any]:
    """Entrega lembretes vencidos ao agente local (somente localhost + token)."""
    if not _agent_token_valid(request):
        raise HTTPException(status_code=403, detail="Acesso negado.")
    from server.services import reminder_service

    with session_scope() as session:
        due = reminder_service.due_reminders(session)
        items = [{"id": r.id, "title": r.title, "task_id": r.task_id} for r in due]
        for reminder in due:
            reminder_service.mark_notified(session, reminder)
    return {"reminders": items}
