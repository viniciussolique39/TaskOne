import sqlite3
from contextlib import closing
from datetime import UTC, datetime

from server.services.store import database_path


def main() -> None:
    source = database_path()
    if not source.is_file():
        print("Ainda não há banco para fazer backup.")
        return

    backups = source.parent.parent / "backups"
    backups.mkdir(parents=True, exist_ok=True)
    filename = datetime.now(UTC).strftime("taskone-%Y%m%dT%H%M%S%fZ.sqlite3")
    target = backups / filename
    with (
        closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as live,
        closing(sqlite3.connect(target)) as copy,
    ):
        live.backup(copy)
        if copy.execute("PRAGMA integrity_check").fetchone() != ("ok",):
            raise RuntimeError("O backup não passou na verificação de integridade.")
    print(f"Backup verificado: {target}")


if __name__ == "__main__":
    main()
