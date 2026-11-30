import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path, PureWindowsPath

from fastapi import FastAPI

PROJECT_DIRECTORY = Path(__file__).parent.parent
IS_WINDOWS = os.name == "nt"


def require_windows_c(project_directory: PureWindowsPath) -> None:
    if not project_directory.is_absolute() or project_directory.drive.casefold() != "c:":
        raise RuntimeError(
            "No Windows, o TaskOne deve ser executado a partir do disco C:. "
            "Extraia ou mova a pasta do projeto para C:\\TaskOne e tente novamente. "
            f"Pasta detectada: {project_directory}"
        )


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    if IS_WINDOWS:
        require_windows_c(PureWindowsPath(PROJECT_DIRECTORY.resolve(strict=True)))
    yield
