import ssl
from pathlib import Path

import httpx

from shared.network import private_ipv4


def local_api_client(address: str, port: int, certificate: Path) -> httpx.Client:
    """Confia no certificado importado diretamente do computador pareado."""
    ip = private_ipv4(address)
    if not 1 <= port <= 65535:
        raise ValueError("Porta inválida.")

    return httpx.Client(
        base_url=f"https://{ip}:{port}",
        verify=certificate_context(certificate),
        trust_env=False,
        follow_redirects=False,
        timeout=5,
    )


def certificate_context(certificate: Path) -> ssl.SSLContext:
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_verify_locations(cafile=str(certificate))
    return context
