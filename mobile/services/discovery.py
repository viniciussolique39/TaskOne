"""Descoberta do servidor na rede Wi-Fi via Zeroconf (quando suportado)."""

from __future__ import annotations

import socket
import time

SERVICE_TYPE = "_taskone._tcp.local."
BROWSE_SECONDS = 3.0


def discover() -> list[str]:
    """Retorna URLs de servidores TaskOne anunciados na rede local."""
    try:
        from zeroconf import ServiceBrowser, ServiceListener, Zeroconf
    except ImportError:
        return []
    found: list[str] = []

    class Listener(ServiceListener):
        def add_service(self, zc, type_, name):  # noqa: ANN001, ANN201
            info = zc.get_service_info(type_, name, timeout=1500)
            if info and info.addresses:
                found.append(
                    f"http://{socket.inet_ntoa(info.addresses[0])}:{info.port}"
                )

        def update_service(self, *_):  # noqa: ANN002, ANN201
            return None

        def remove_service(self, *_):  # noqa: ANN002, ANN201
            return None

    zeroconf = Zeroconf()
    try:
        ServiceBrowser(zeroconf, SERVICE_TYPE, Listener())
        time.sleep(BROWSE_SECONDS)
    finally:
        zeroconf.close()
    return sorted(set(found))
