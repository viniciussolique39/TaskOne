"""Logs técnicos com rotação controlada e sanitização."""

from __future__ import annotations

import re
import sys

from loguru import logger

from server.core.config import get_settings

_SECRET_PATTERN = re.compile(
    r"(?i)(password|senha|token|secret|segredo|recovery|chave)(\"?\s*[:=]\s*)(\"?)[^\s,\"}]+"
)


def _sanitize(record) -> bool:  # noqa: ANN001
    record["message"] = _SECRET_PATTERN.sub(r"\1\2\3***", record["message"])
    return True


def configure_logging() -> None:
    settings = get_settings()
    logger.remove()
    logger.add(sys.stderr, level="INFO", filter=_sanitize)
    logger.add(
        settings.logs_dir / "taskone.log",
        level="INFO",
        rotation="5 MB",
        retention=10,
        compression="zip",
        encoding="utf-8",
        filter=_sanitize,
    )
