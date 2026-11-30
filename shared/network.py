from ipaddress import IPv4Address, IPv4Network

PRIVATE_NETWORKS = tuple(
    IPv4Network(cidr) for cidr in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
)


def private_ipv4(address: str) -> IPv4Address:
    ip = IPv4Address(address)
    if not any(ip in network for network in PRIVATE_NETWORKS):
        raise ValueError("Informe um endereço IPv4 privado da rede local.")
    return ip
