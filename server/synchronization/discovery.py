"""Anúncio do servidor na rede local via Zeroconf (mDNS/DNS-SD)."""

from __future__ import annotations

import socket

from loguru import logger

from server.core.network import primary_address
from shared.constants import APP_VERSION, SYNC_PROTOCOL_VERSION

SERVICE_TYPE = "_taskone._tcp.local."
_zeroconf = None


def start_advertising(port: int) -> None:
    global _zeroconf
    if _zeroconf is not None:
        return
    try:
        from zeroconf import ServiceInfo, Zeroconf

        address = primary_address()
        info = ServiceInfo(
            SERVICE_TYPE,
            f"TaskOne-{socket.gethostname()}.{SERVICE_TYPE}",
            addresses=[socket.inet_aton(address)],
            port=port,
            properties={"version": APP_VERSION, "protocol": str(SYNC_PROTOCOL_VERSION)},
        )
        _zeroconf = Zeroconf()
        _zeroconf.register_service(info)
        logger.info("Servidor anunciado na rede local ({}:{})", address, port)
    except (
        Exception
    ):  # A descoberta é opcional: o pareamento por QR/IP continua disponível.
        logger.warning("Não foi possível anunciar o servidor via Zeroconf")


def stop_advertising() -> None:
    global _zeroconf
    if _zeroconf is not None:
        _zeroconf.unregister_all_services()
        _zeroconf.close()
        _zeroconf = None
