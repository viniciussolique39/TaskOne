import socket
import ssl
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from mobile.transport import certificate_context, local_api_client
from scripts.gerar_certificado import generate

SERVER_IP = "192.168.1.50"


def serve_handshake(listener: socket.socket, context: ssl.SSLContext) -> bool:
    connection, _ = listener.accept()
    with connection:
        connection.settimeout(3)
        try:
            with context.wrap_socket(connection, server_side=True) as secured:
                return secured.recv(1) == b"T"
        except ssl.SSLError:
            return False


class LocalTLSTests(TestCase):
    def test_connection_requires_trusted_certificate_and_matching_ip(self) -> None:
        with TemporaryDirectory() as directory:
            trusted = Path(directory) / "trusted"
            untrusted = Path(directory) / "untrusted"
            generate(SERVER_IP, trusted)
            generate(SERVER_IP, untrusted)
            server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            server_context.load_cert_chain(
                trusted / "servidor.pem", trusted / "servidor.key"
            )
            cases = (
                (trusted, SERVER_IP, True),
                (trusted, "192.168.1.51", False),
                (untrusted, SERVER_IP, False),
            )
            for identity, hostname, accepted in cases:
                with self.subTest(identity=identity.name, hostname=hostname):
                    context = certificate_context(identity / "servidor.pem")
                    with socket.socket() as listener, ThreadPoolExecutor() as pool:
                        listener.bind(("127.0.0.1", 0))
                        listener.listen()
                        listener.settimeout(3)
                        server = pool.submit(serve_handshake, listener, server_context)
                        with socket.create_connection(listener.getsockname(), 3) as raw:
                            if accepted:
                                with context.wrap_socket(
                                    raw, server_hostname=hostname
                                ) as secured:
                                    secured.sendall(b"T")
                            else:
                                with self.assertRaises(ssl.SSLCertVerificationError):
                                    context.wrap_socket(raw, server_hostname=hostname)
                        self.assertEqual(server.result(timeout=4), accepted)

    def test_client_targets_the_private_address_using_https(self) -> None:
        with TemporaryDirectory() as directory:
            identity = Path(directory) / "identity"
            generate(SERVER_IP, identity)
            certificate = identity / "servidor.pem"
            with local_api_client(SERVER_IP, 3443, certificate) as client:
                self.assertEqual(str(client.base_url), "https://192.168.1.50:3443")
            with self.assertRaises(ValueError):
                local_api_client("203.0.113.50", 3443, certificate)
