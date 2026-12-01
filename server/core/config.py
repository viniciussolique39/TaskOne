"""Configuração do servidor e resolução dinâmica de diretórios.

Os diretórios de dados ficam separados do código-fonte:

* Windows: ``%PROGRAMDATA%\\TaskOne``;
* outros sistemas (desenvolvimento): ``~/.local/share/TaskOne``;
* ou o caminho definido em ``TASKONE_DATA_DIR``.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from shared.constants import DEFAULT_PORT

DATA_SUBDIRECTORIES = (
    "database",
    "backups",
    "logs",
    "attachments",
    "config",
    "security",
    "temporary",
)

SESSION_TTL_HOURS = 12
REMEMBER_TTL_DAYS = 30
INACTIVITY_LOCK_MINUTES = 30
MAX_LOGIN_ATTEMPTS = 5
LOCKOUT_MINUTES = 15
PAIRING_CODE_TTL_MINUTES = 10
MAX_ATTACHMENT_BYTES = 20 * 1024 * 1024
BACKUP_RETENTION_DEFAULT = 30


def _default_data_dir() -> Path:
    override = os.environ.get("TASKONE_DATA_DIR")
    if override:
        return Path(override).expanduser().resolve()
    if sys.platform == "win32":
        base = os.environ.get("PROGRAMDATA", r"C:\ProgramData")
        return Path(base) / "TaskOne"
    xdg = os.environ.get("XDG_DATA_HOME")
    base_path = Path(xdg) if xdg else Path.home() / ".local" / "share"
    return base_path / "TaskOne"


@dataclass(frozen=True)
class Settings:
    data_dir: Path = field(default_factory=_default_data_dir)
    # Escuta em todas as interfaces para permitir o acesso pela rede local;
    # o firewall restringe a porta à rede privada (Instalar.bat).
    host: str = field(
        default_factory=lambda: os.environ.get("TASKONE_HOST", "0.0.0.0")  # nosec B104
    )
    port: int = field(
        default_factory=lambda: int(os.environ.get("TASKONE_PORT", DEFAULT_PORT))
    )

    @property
    def database_path(self) -> Path:
        return self.data_dir / "database" / "taskone.db"

    @property
    def database_url(self) -> str:
        return f"sqlite:///{self.database_path.as_posix()}"

    @property
    def backups_dir(self) -> Path:
        return self.data_dir / "backups"

    @property
    def logs_dir(self) -> Path:
        return self.data_dir / "logs"

    @property
    def attachments_dir(self) -> Path:
        return self.data_dir / "attachments"

    @property
    def security_dir(self) -> Path:
        return self.data_dir / "security"

    @property
    def temporary_dir(self) -> Path:
        return self.data_dir / "temporary"

    def ensure_directories(self) -> None:
        for name in DATA_SUBDIRECTORIES:
            path = self.data_dir / name
            path.mkdir(parents=True, exist_ok=True)
        _restrict_permissions(self.security_dir)


def _restrict_permissions(path: Path) -> None:
    """Restringe o diretório de segredos ao proprietário (POSIX).

    No Windows, as ACLs são configuradas pelo ``Instalar.bat``.
    """
    if os.name == "posix":
        os.chmod(path, 0o700)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
