"""Cliente de sincronização de teste (usa o mesmo protocolo do APK)."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi.testclient import TestClient

from server.database.session import session_scope
from server.services import auth_service
from server.synchronization import device_service
from shared.protocol import crypto
from tests.conftest import TEST_PASSWORD


class FakeDevice:
    def __init__(self, client: TestClient, actor) -> None:  # noqa: ANN001
        self.client = client
        with session_scope() as session:
            offer = device_service.create_pairing_code(session, actor, "http://test")
        info = client.get("/api/server-info").json()
        pairing = crypto.PairingClient(crypto.b64d(info["public_key"]), offer.code)
        envelope = pairing.seal_request(
            {
                "username": "teste",
                "password": TEST_PASSWORD,
                "device_name": "Celular de teste",
                "app_version": "0.4.0",
                "protocol": 1,
            }
        )
        response = client.post("/api/pairing", json=envelope)
        assert response.status_code == 200, response.text
        data = pairing.open_response(response.json())
        self.device_id = data["device_id"]
        self.secret = crypto.b64d(data["device_secret"])

    def call(self, path: str, payload: dict[str, Any], envelope: dict | None = None):  # noqa: ANN201
        sealed = envelope or crypto.seal_sync_request(
            self.secret, self.device_id, "POST", path, payload
        )
        response = self.client.post(path, json=sealed)
        if response.status_code != 200:
            return response.status_code, response.json()
        return 200, crypto.open_sync_response(
            self.secret, sealed["nonce"], response.json()
        )

    def push(self, operations: list[dict[str, Any]]):  # noqa: ANN201
        return self.call("/api/sync/push", {"operations": operations})

    def pull(self, since: int = 0):  # noqa: ANN201
        return self.call("/api/sync/pull", {"since": since})


def upsert(
    entity: str,
    record_id: str,
    changes: dict,
    base: dict | None = None,
    op_id: str | None = None,
) -> dict:
    return {
        "op_id": op_id or str(uuid.uuid4()),
        "entity": entity,
        "record_id": record_id,
        "type": "upsert",
        "changes": changes,
        "base": base or {},
    }


def server_user_id() -> str:
    with session_scope() as session:
        return auth_service.get_user(session).id
