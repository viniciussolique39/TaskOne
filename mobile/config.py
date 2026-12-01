"""Diretório de dados do aplicativo (armazenamento privado no Android)."""

from __future__ import annotations

import os
from pathlib import Path


def data_dir() -> Path:
    # No APK, o Flet define FLET_APP_STORAGE_DATA para o armazenamento privado do app.
    base = os.environ.get("FLET_APP_STORAGE_DATA") or os.environ.get(
        "TASKONE_MOBILE_DATA"
    )
    path = Path(base) if base else Path.home() / ".taskone-mobile"
    path.mkdir(parents=True, exist_ok=True)
    return path


def database_path() -> Path:
    return data_dir() / "taskone-local.db"
