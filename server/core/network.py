"""Descoberta de endereços locais (nunca fixados no código)."""

from __future__ import annotations

import ipaddress
import socket

import psutil


def lan_addresses() -> list[str]:
    """Endereços IPv4 privados das interfaces ativas."""
    found: list[str] = []
    for addresses in psutil.net_if_addrs().values():
        for address in addresses:
            if address.family != socket.AF_INET:
                continue
            ip = ipaddress.ip_address(address.address)
            if ip.is_private and not ip.is_loopback and not ip.is_link_local:
                found.append(address.address)
    return sorted(set(found))


def primary_address() -> str:
    """Endereço usado na rota padrão (sem enviar pacotes)."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("10.255.255.255", 1))
            address = probe.getsockname()[0]
        except OSError:
            address = "127.0.0.1"
    candidates = lan_addresses()
    if address in candidates or not candidates:
        return address
    return candidates[0]
