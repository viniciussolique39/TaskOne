from html import escape
from pathlib import Path
from string import Template

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

router = APIRouter(include_in_schema=False)
DIRECTORY = Path(__file__).parent
PAGE = Template((DIRECTORY / "portal.html").read_text(encoding="utf-8"))
VIEWS = {
    "/": ("Hoje", "Planeje suas prioridades para o dia.", "Nenhuma tarefa para hoje"),
    "/tarefas": ("Todas as tarefas", "Consulte suas tarefas.", "Nenhuma tarefa cadastrada"),
    "/concluidas": ("Concluídas", "Consulte suas tarefas finalizadas.", "Nenhuma tarefa concluída"),
    "/ajustes": ("Ajustes", "Personalize sua experiência no TaskOne.", ""),
}


def page(path: str) -> HTMLResponse:
    title, description, empty = VIEWS[path]
    links = []
    for url, (label, _, _) in VIEWS.items():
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
        panel = f"""
        <section class="panel empty">
          <img src="/portal/assets/taskone.svg" alt="" width="48" height="48">
          <h2>{escape(empty)}</h2>
          <p>O cadastro de tarefas será habilitado em uma próxima versão.</p>
        </section>"""
    return HTMLResponse(
        PAGE.substitute(
            title=escape(title),
            description=escape(description),
            navigation="".join(links),
            panel=panel,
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
