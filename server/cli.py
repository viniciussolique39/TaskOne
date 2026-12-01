"""Linha de comando do servidor (usada pelo serviço e pelos instaladores).

Uso:
    TaskOne.exe                    inicia o servidor (padrão)
    TaskOne.exe --migrate          aplica migrações pendentes
    TaskOne.exe --backup KIND      cria backup (manual, pre_update, pre_uninstall)
    TaskOne.exe --check            verifica integridade do banco (código 0 = íntegro)
    TaskOne.exe --version          exibe a versão
"""

from __future__ import annotations

import argparse
import sys

from shared.constants import APP_VERSION

BACKUP_KINDS = ("manual", "pre_update", "pre_uninstall")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="TaskOne", description="Servidor TaskOne")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--migrate", action="store_true", help="aplica migrações")
    group.add_argument("--backup", choices=BACKUP_KINDS, help="cria backup consistente")
    group.add_argument("--check", action="store_true", help="verifica integridade")
    group.add_argument("--version", action="store_true", help="exibe a versão")
    args = parser.parse_args(argv)

    if args.version:
        print(APP_VERSION)
        return 0
    if args.migrate or args.backup or args.check:
        from server.database.bootstrap import initialize_database, integrity_check

        initialize_database()
        if args.backup:
            from server.services import backup_service

            info = backup_service.create_backup(None, args.backup)
            print(info.path)
            return 0
        if args.check:
            result = integrity_check()
            print(result)
            return 0 if result == "ok" else 1
        print("Migrações aplicadas.")
        return 0

    from server.main import run

    run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
