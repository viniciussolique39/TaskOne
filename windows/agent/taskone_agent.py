"""Agente de notificações do TaskOne (sessão do usuário no Windows).

O serviço do Windows roda em segundo plano, sem acesso à área de trabalho.
Este agente fica na bandeja do sistema (pystray), consulta o servidor local
(somente ``127.0.0.1``, com token local) e exibe notificações (winotify).
"""

from __future__ import annotations

import os
import threading
import time
import webbrowser
from pathlib import Path

import httpx

POLL_SECONDS = 30
PORT = int(os.environ.get("TASKONE_PORT", "3000"))
BASE_URL = f"http://127.0.0.1:{PORT}"
TOKEN_PATH = (
    Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData"))
    / "TaskOne"
    / "config"
    / "agent.token"
)
SEEN_LIMIT = 500


def _token() -> str | None:
    try:
        return TOKEN_PATH.read_text(encoding="utf-8").strip()
    except OSError:
        return None


def _notify(title: str, message: str) -> None:
    from winotify import Notification

    toast = Notification(app_id="TaskOne", title=title, msg=message, duration="short")
    toast.add_actions(
        label="Abrir TaskOne", launch=f"http://localhost:{PORT}/lembretes"
    )
    toast.show()


def poll_forever(stop: threading.Event) -> None:
    seen: list[str] = []  # evita notificação duplicada no mesmo aparelho
    while not stop.is_set():
        token = _token()
        if token:
            try:
                response = httpx.post(
                    f"{BASE_URL}/api/agent/due-reminders",
                    headers={"X-TaskOne-Agent": token},
                    timeout=10,
                )
                if response.status_code == 200:
                    for item in response.json().get("reminders", []):
                        if item["id"] in seen:
                            continue
                        seen.append(item["id"])
                        del seen[:-SEEN_LIMIT]
                        _notify("Lembrete", item["title"])
            except httpx.HTTPError:
                pass  # servidor indisponível: tenta novamente no próximo ciclo
        stop.wait(POLL_SECONDS)


def main() -> None:
    import pystray
    from PIL import Image, ImageDraw

    stop = threading.Event()
    image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((0, 0, 63, 63), radius=18, fill=(37, 99, 235, 255))
    draw.line((18, 34, 28, 44, 46, 22), fill="white", width=6, joint="curve")

    def open_portal() -> None:
        webbrowser.open(f"http://localhost:{PORT}")

    def quit_agent(icon: pystray.Icon) -> None:
        stop.set()
        icon.stop()

    menu = pystray.Menu(
        pystray.MenuItem("Abrir TaskOne", lambda: open_portal(), default=True),
        pystray.MenuItem("Sair", quit_agent),
    )
    threading.Thread(target=poll_forever, args=(stop,), daemon=True).start()
    pystray.Icon("TaskOne", image, "TaskOne", menu).run()
    time.sleep(0.1)


if __name__ == "__main__":
    main()
