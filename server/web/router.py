from html import escape
from pathlib import Path
from string import Template

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

router = APIRouter(include_in_schema=False)
DIRECTORY = Path(__file__).parent
PAGE = Template((DIRECTORY / "portal.html").read_text(encoding="utf-8"))
LOGIN = (DIRECTORY / "login.html").read_text(encoding="utf-8")
SETTINGS = (DIRECTORY / "settings.html").read_text(encoding="utf-8")
WORKSPACE = '<section id="workspace" aria-label="Registros"></section>'
ICONS = ("☼", "⊙", "✓", "▱", "♧", "♜", "◷", "⚙")
VIEWS = {
    "/": ("Hoje", "Planeje suas prioridades para o dia."),
    "/tarefas": ("Todas as tarefas", "Cadastre e organize suas tarefas."),
    "/concluidas": ("Concluídas", "Consulte suas tarefas finalizadas."),
    "/cadastros": ("Cadastros", "Organize listas, projetos, categorias e etiquetas."),
    "/lembretes": ("Lembretes", "Consulte datas e compromissos que você cadastrou."),
    "/lixeira": ("Lixeira", "Restaure registros excluídos."),
    "/historico": ("Histórico", "Consulte as operações registradas."),
    "/ajustes": ("Ajustes", "Personalize sua experiência no TaskOne."),
}


def page(path: str) -> HTMLResponse:
    title, description = VIEWS[path]
    links = []
    for icon, (url, (label, _)) in zip(ICONS, VIEWS.items(), strict=True):
        current = ' aria-current="page"' if url == path else ""
        links.append(
            f'<a href="{url}"{current}><span aria-hidden="true" class="nav-icon">{icon}</span>'
            f'<span>{escape(label)}</span><span class="nav-count" hidden></span></a>'
        )

    panel = SETTINGS if path == "/ajustes" else WORKSPACE
    return HTMLResponse(
        PAGE.substitute(
            title=escape(title),
            description=escape(description),
            navigation="".join(links),
            panel=panel,
            login=LOGIN,
        )
    )


@router.get("/")
def today() -> HTMLResponse:
    return page("/")


@router.get("/tarefas")
def tasks() -> HTMLResponse:
    return page("/tarefas")


@router.get("/concluidas")
def completed() -> HTMLResponse:
    return page("/concluidas")


@router.get("/ajustes")
def settings() -> HTMLResponse:
    return page("/ajustes")


def register(path: str) -> None:
    def view() -> HTMLResponse:
        return page(path)

    router.add_api_route(path, view, methods=["GET"])


for route in ("/cadastros", "/lembretes", "/lixeira", "/historico"):
    register(route)
