"""Cliente de pareamento e sincronização do aplicativo.

Fluxo (seção 15.1): identificar servidor → validar identidade (impressão
digital) → autenticar dispositivo → verificar versões → enviar operações
pendentes → confirmar → receber alterações → atualizar banco local →
atualizar checkpoint → registrar resultado.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Protocol

import httpx

from mobile.database.connection import LocalDatabase
from mobile.services.store import LocalStore, now_iso
from shared.constants import APP_VERSION, SYNC_PROTOCOL_VERSION
from shared.protocol import crypto
from shared.protocol.sync import ENTITY_ORDER, OP_UPSERT, SYNC_FIELDS

PUSH_BATCH = 200
TIMEOUT_SECONDS = 15.0
BOOLEAN_FIELDS = ("is_favorite", "in_inbox", "done")


class SyncError(Exception):
    pass


class Transport(Protocol):
    def get(self, url: str, **kwargs: Any) -> Any: ...

    def post(self, url: str, **kwargs: Any) -> Any: ...


@dataclass
class SyncReport:
    sent: int = 0
    received: int = 0
    conflicts: int = 0
    rejected: int = 0
    finished_at: str = ""
    errors: list[str] = field(default_factory=list)


# --------------------------------------------------------------------------
# Pareamento
# --------------------------------------------------------------------------


def parse_qr(payload: str) -> dict[str, str]:
    """Lê o conteúdo do QR Code gerado pelo portal (sem segredos permanentes)."""
    try:
        data = json.loads(payload)
        return {
            "url": str(data["url"]).rstrip("/"),
            "code": str(data["code"]),
            "pk": str(data["pk"]),
        }
    except (ValueError, KeyError, TypeError) as exc:
        raise SyncError("QR Code inválido.") from exc


def fetch_server_info(transport: Transport, url: str) -> dict[str, Any]:
    response = transport.get(
        f"{url.rstrip('/')}/api/server-info", timeout=TIMEOUT_SECONDS
    )
    if response.status_code != 200:
        raise SyncError("Servidor TaskOne não encontrado neste endereço.")
    return response.json()


def pair(
    db: LocalDatabase,
    transport: Transport,
    url: str,
    code: str,
    username: str,
    password: str,
    device_name: str,
    expected_public_key: str | None = None,
) -> dict[str, Any]:
    """Executa o pareamento e grava as credenciais do dispositivo localmente."""
    url = url.rstrip("/")
    info = fetch_server_info(transport, url)
    if expected_public_key and info["public_key"] != expected_public_key:
        raise SyncError(
            "A identidade do servidor não confere com o QR Code. Pareamento cancelado."
        )
    client = crypto.PairingClient(crypto.b64d(info["public_key"]), code)
    envelope = client.seal_request(
        {
            "username": username,
            "password": password,
            "device_name": device_name,
            "app_version": APP_VERSION,
            "protocol": SYNC_PROTOCOL_VERSION,
        }
    )
    response = transport.post(
        f"{url}/api/pairing", json=envelope, timeout=TIMEOUT_SECONDS
    )
    if response.status_code != 200:
        detail = _detail(response)
        raise SyncError(detail or "Falha no pareamento.")
    data = client.open_response(response.json())
    with db.transaction() as cursor:
        for key, value in (
            ("server_url", url),
            ("server_public_key", info["public_key"]),
            ("server_fingerprint", info["fingerprint"]),
            ("device_id", data["device_id"]),
            ("device_secret", data["device_secret"]),
            ("user_name", data["user"]["name"]),
            ("username", data["user"]["username"]),
            ("offline_verifier", crypto.make_offline_verifier(password)),
            ("paired_at", now_iso()),
            ("checkpoint", "0"),
        ):
            db.set_meta(key, value, cursor)
    return data


def _detail(response: Any) -> str | None:
    try:
        return str(response.json().get("detail"))
    except Exception:
        return None


# --------------------------------------------------------------------------
# Sincronização
# --------------------------------------------------------------------------


class SyncClient:
    def __init__(self, db: LocalDatabase, transport: Transport | None = None) -> None:
        self.db = db
        self.transport = transport or httpx.Client(timeout=TIMEOUT_SECONDS)
        self.url = db.get_meta("server_url")
        self.device_id = db.get_meta("device_id")
        secret = db.get_meta("device_secret")
        if not (self.url and self.device_id and secret):
            raise SyncError("Dispositivo não pareado.")
        self.secret = crypto.b64d(secret)
        self.store = LocalStore(db, self.device_id)

    def _call(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        envelope = crypto.seal_sync_request(
            self.secret, str(self.device_id), "POST", path, payload
        )
        try:
            response = self.transport.post(
                f"{self.url}{path}", json=envelope, timeout=TIMEOUT_SECONDS
            )
        except httpx.HTTPError as exc:
            raise SyncError("Servidor indisponível.") from exc
        if response.status_code == 401:
            raise SyncError(_detail(response) or "Dispositivo não autorizado.")
        if response.status_code == 503:
            raise SyncError("Servidor em manutenção.")
        if response.status_code != 200:
            raise SyncError(
                _detail(response) or f"Erro {response.status_code} no servidor."
            )
        return crypto.open_sync_response(
            self.secret, envelope["nonce"], response.json()
        )

    def handshake(self) -> dict[str, Any]:
        data = self._call(
            "/api/sync/handshake",
            {"protocol": SYNC_PROTOCOL_VERSION, "app_version": APP_VERSION},
        )
        if not data.get("compatible"):
            raise SyncError(
                "Versão incompatível com o servidor. Os dados locais foram preservados."
            )
        epoch = str(data.get("sync_epoch") or "initial")
        stored = self.db.get_meta("sync_epoch")
        if stored is not None and stored != epoch:
            self._reset_after_server_restore()
        self.db.set_meta("sync_epoch", epoch)
        return data

    def _reset_after_server_restore(self) -> None:
        """Servidor restaurado de backup: reenviar estado local e baixar tudo."""
        with self.db.transaction() as cursor:
            for entity in ENTITY_ORDER:
                for row in self.db.query(f"SELECT * FROM {entity}"):  # noqa: S608  # nosec B608
                    changes = {k: _value(k, row[k]) for k in SYNC_FIELDS[entity]}
                    self.store._enqueue(
                        cursor,
                        entity,
                        row["id"],
                        OP_UPSERT,
                        changes,
                        {},
                        "ressincronização",
                        "sync",
                    )
            self.db.set_meta("checkpoint", "0", cursor)

    def push(self, report: SyncReport) -> None:
        while True:
            rows = self.db.query(
                "SELECT * FROM sync_outbox WHERE status = 'pending' ORDER BY seq LIMIT ?",
                (PUSH_BATCH,),
            )
            if not rows:
                return
            operations = [
                {
                    "op_id": r["op_id"],
                    "entity": r["entity"],
                    "record_id": r["record_id"],
                    "type": r["type"],
                    "changes": json.loads(r["changes"]),
                    "base": json.loads(r["base"]),
                }
                for r in rows
            ]
            data = self._call("/api/sync/push", {"operations": operations})
            results = {r.get("op_id"): r for r in data.get("results", [])}
            # Somente após a confirmação do servidor as operações saem da fila.
            with self.db.transaction() as cursor:
                for row in rows:
                    result = results.get(row["op_id"])
                    if result is None:
                        cursor.execute(
                            "UPDATE sync_outbox SET attempts = attempts + 1 WHERE op_id = ?",
                            (row["op_id"],),
                        )
                        continue
                    status = result.get("status")
                    if status == "rejected":
                        report.rejected += 1
                        cursor.execute(
                            "UPDATE sync_outbox SET status = 'rejected', error = ? WHERE op_id = ?",
                            (str(result.get("error", ""))[:255], row["op_id"]),
                        )
                        continue
                    if status == "conflict":
                        report.conflicts += 1
                    cursor.execute(
                        "DELETE FROM sync_outbox WHERE op_id = ?", (row["op_id"],)
                    )
                    cursor.execute(
                        "UPDATE audit_local SET sync_status = 'synced' WHERE id = ?",
                        (row["op_id"],),
                    )
                    report.sent += 1
            if len(rows) < PUSH_BATCH:
                return

    def pull(self, report: SyncReport) -> None:
        while True:
            since = int(self.db.get_meta("checkpoint", "0") or 0)
            data = self._call("/api/sync/pull", {"since": since})
            with self.db.transaction() as cursor:
                for change in data.get("changes", []):
                    self._apply(cursor, change["entity"], change["record"])
                    report.received += 1
                # Checkpoint avança na mesma transação dos dados (retomada segura).
                self.db.set_meta("checkpoint", str(data.get("next_seq", since)), cursor)
            if not data.get("has_more"):
                return

    def _apply(self, cursor: Any, entity: str, record: dict[str, Any]) -> None:
        if entity not in SYNC_FIELDS:
            return
        pending_fields: set[str] = set()
        pending_delete = False
        for row in cursor.execute(
            "SELECT type, changes FROM sync_outbox WHERE entity = ? AND record_id = ? AND status = 'pending'",
            (entity, record["id"]),
        ).fetchall():
            pending_fields |= set(json.loads(row[1]))
            pending_delete = pending_delete or row[0] != OP_UPSERT
        values = {
            k: _value(k, record.get(k))
            for k in SYNC_FIELDS[entity]
            if k not in pending_fields
        }
        technical = {
            "version": record.get("version", 0),
            "created_at": record.get("created_at") or now_iso(),
            "updated_at": record.get("updated_at") or now_iso(),
            "origin_device_id": record.get("origin_device_id"),
        }
        if not pending_delete:
            technical["deleted_at"] = record.get("deleted_at")
        # ``entity`` foi validada contra SYNC_FIELDS; valores parametrizados.
        select_sql = f"SELECT version FROM {entity} WHERE id = ?"  # noqa: S608  # nosec B608
        exists = cursor.execute(select_sql, (record["id"],)).fetchone()
        if exists is None:
            columns = {"id": record["id"], **technical, **values}
            quoted = ", ".join(f'"{c}"' for c in columns)
            marks = ", ".join("?" for _ in columns)
            insert_sql = f"INSERT INTO {entity} ({quoted}) VALUES ({marks})"  # noqa: S608  # nosec B608
            cursor.execute(insert_sql, tuple(columns.values()))
            return
        if int(exists[0] or 0) > int(record.get("version", 0)):
            return  # versão local mais nova já recebida
        columns = {**technical, **values}
        assignments = ", ".join(f'"{c}" = ?' for c in columns)
        cursor.execute(
            f"UPDATE {entity} SET {assignments} WHERE id = ?",  # noqa: S608  # nosec B608
            (*columns.values(), record["id"]),
        )

    def synchronize(self) -> SyncReport:
        report = SyncReport()
        self.handshake()
        self.store.generate_occurrences()
        self.push(report)
        self.pull(report)
        report.finished_at = datetime.now(UTC).isoformat()
        self.db.set_meta("last_sync", report.finished_at)
        self.db.set_meta("last_report", json.dumps(report.__dict__))
        return report


def _value(name: str, value: Any) -> Any:
    if name in BOOLEAN_FIELDS and value is not None:
        return int(bool(value))
    return value
