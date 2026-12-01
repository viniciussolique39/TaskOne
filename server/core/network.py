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


def port_in_use(port: int, host: str = "0.0.0.0") -> bool:  # nosec B104
    """Verifica se a porta já está ocupada por outro programa."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):  # Windows
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            probe.bind((host, port))
        except OSError:
            return True
    return False


def process_on_port(port: int) -> str | None:
    """Nome e PID do processo que escuta na porta, quando disponível."""
    try:
        for connection in psutil.net_connections(kind="tcp"):
            if (
                connection.laddr
                and connection.laddr.port == port
                and connection.status == psutil.CONN_LISTEN
                and connection.pid
            ):
                return f"{psutil.Process(connection.pid).name()} (PID {connection.pid})"
    except (psutil.Error, OSError):
        return None
    return None
