import argparse
from pathlib import Path

import uvicorn

from shared.network import private_ipv4


def main() -> None:
    parser = argparse.ArgumentParser(description="Executa os serviços locais do TaskOne.")
    modes = parser.add_subparsers(dest="mode", required=True)
    portal = modes.add_parser("portal", help="Executa a interface local.")
    portal.add_argument("--port", type=int, default=3000, choices=range(1, 65536),
                        metavar="PORTA")
    lan = modes.add_parser("lan", help="Executa a API TLS na porta 3443.")
    lan.add_argument("ip", help="IPv4 privado do servidor")
    lan.add_argument("identidade", type=Path, help="Diretório do certificado e da chave")
    args = parser.parse_args()

    if args.mode == "portal":
        uvicorn.run("server.main:app", host="127.0.0.1", port=args.port, proxy_headers=False)
        return

    try:
        host = str(private_ipv4(args.ip))
    except ValueError as error:
        lan.error(str(error))

    certificate = args.identidade / "servidor.pem"
    key = args.identidade / "servidor.key"
    if not certificate.is_file() or not key.is_file():
        lan.error("O diretório deve conter servidor.pem e servidor.key.")

    uvicorn.run(
        "server.api.lan:app",
        host=host,
        port=3443,
        proxy_headers=False,
        ssl_certfile=str(certificate),
        ssl_keyfile=str(key),
    )


if __name__ == "__main__":
    main()
