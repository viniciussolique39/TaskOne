from html import escape
from pathlib import Path
from string import Template

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

router = APIRouter(include_in_schema=False)
DIRECTORY = Path(__file__).parent
PAGE = Template((DIRECTORY / "portal.html").read_text(encoding="utf-8"))
LOGIN = (DIRECTORY / "login.html").read_text(encoding="utf-8")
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
    for url, (label, _) in VIEWS.items():
        current = ' aria-current="page"' if url == path else ""
        links.append(f'<a href="{url}"{current}>{escape(label)}</a>')

    if path == "/ajustes":
        panel = """
        <section class="panel settings">
          <h2>Aparência</h2>
          <label for="theme">Tema do portal</label>
          <select id="theme">
            <option value="auto">Automático</option>
            <option value="light">Claro</option>
            <option value="dark">Escuro</option>
          </select>
        </section>"""
    else:
        panel = '<section class="panel" id="workspace" aria-label="Registros"></section>'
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
