import json
import os
import socket
import ssl
from pathlib import Path
from urllib.request import HTTPSHandler, HTTPRedirectHandler, ProxyHandler, build_opener

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from server.services.auth import require_session
from server.services.store import database_path, transaction
from shared.network import private_ipv4

router = APIRouter(prefix="/settings", dependencies=[Depends(require_session)])
TLS_PORT = 3443


class ServerAddress(BaseModel):
    address: str = Field(max_length=15)


def validate_address(address: str) -> str:
    try:
        return str(private_ipv4(address.strip()))
    except ValueError as error:
        raise HTTPException(422, "Informe um IPv4 privado válido.") from error


@router.get("/server")
def get_server() -> dict[str, str | int]:
    with transaction() as db:
        row = db.execute("SELECT value FROM settings WHERE key='server_ip'").fetchone()
    return {"address": row["value"] if row else "", "port": TLS_PORT}


@router.put("/server")
def save_server(data: ServerAddress) -> dict[str, str | int]:
    address = validate_address(data.address)
    with transaction() as db:
        db.execute(
            """INSERT INTO settings VALUES ('server_ip',?)
               ON CONFLICT(key) DO UPDATE SET value=excluded.value""",
            (address,),
        )
    return {"address": address, "port": TLS_PORT}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


@router.post("/test")
def test_connection(data: ServerAddress) -> dict[str, str]:
    address = validate_address(data.address)
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.bind((address, 0))
    except OSError as error:
        raise HTTPException(422, "O IP informado não pertence a este computador.") from error

    default_certificate = database_path().parent.parent / "security" / "servidor.pem"
    certificate = Path(os.environ.get("TASKONE_LAN_CERTIFICATE", default_certificate))
    if not certificate.is_file():
        raise HTTPException(503, "Certificado público da API TLS não configurado.")
    try:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_verify_locations(cafile=str(certificate))
        opener = build_opener(ProxyHandler({}), NoRedirect(), HTTPSHandler(context=context))
        with opener.open(f"https://{address}:{TLS_PORT}/api/v1/health", timeout=3) as response:
            if json.loads(response.read(512)) != {"status": "ok"}:
                raise ValueError("Resposta inesperada.")
    except (OSError, ValueError) as error:
        raise HTTPException(503, "A API TLS não respondeu com um certificado válido.") from error
    return {"message": "API TLS conectada. Certificado validado."}
