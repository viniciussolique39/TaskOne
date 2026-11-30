from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch
from uuid import uuid4

from httpx import ASGITransport, AsyncClient

from server.main import app


class WorkspaceTests(IsolatedAsyncioTestCase):
    async def test_setup_login_and_item_lifecycle(self) -> None:
        with TemporaryDirectory() as directory, patch.dict(
            "os.environ", {"TASKONE_DATABASE": str(Path(directory) / "taskone.db")}
        ):
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://localhost/api/v1/"
            ) as client:
                self.assertEqual((await client.get("items/tarefa")).status_code, 401)
                login = {"username": "teste", "password": "senha longa de teste"}
                setup = await client.post("account/setup", json={**login, "name": "Teste"})
                self.assertEqual(setup.status_code, 201, setup.text)
                self.assertEqual(
                    (await client.post("account/setup", json={**login, "name": "Outro"}))
                    .status_code, 409,
                )
                self.assertEqual(
                    (await client.post("account/login", json=login)).status_code, 200
                )
                profile = (await client.get("account/session")).json()
                self.assertEqual(profile["name"], "Teste")
                self.assertEqual((await client.put("settings/server", json={
                    "address": "8.8.8.8",
                })).status_code, 422)
                self.assertEqual((await client.put("settings/server", json={
                    "address": "192.168.1.50",
                })).status_code, 200)
                self.assertEqual((await client.get("settings/server")).json(), {
                    "address": "192.168.1.50", "port": 3443,
                })
                form = {"title": "Primeira tarefa", "operation_id": str(uuid4())}
                created = await client.post("items/tarefa", json=form)
                self.assertEqual(created.status_code, 201, created.text)
                item = created.json()
                for _ in range(100):
                    repeated = await client.post("items/tarefa", json=form)
                    self.assertEqual(repeated.json(), item)
                self.assertEqual(len((await client.get("items/tarefa")).json()), 1)
                summary = (await client.get("items-summary?today=2026-11-30")).json()
                self.assertEqual(summary["navigation"]["/tarefas"], 1)
                self.assertEqual(summary["navigation"]["/"], 1)
                resource = f"items/tarefa/{item['id']}"
                update = {"title": "Editada", "status": "concluida", "version": 1}
                changed = await client.put(resource, json=update)
                self.assertEqual(changed.status_code, 200)
                self.assertEqual((await client.put(resource, json=update)).status_code, 409)
                self.assertEqual((await client.patch(
                    resource + "/trash", json={"version": 2, "deleted": True}
                )).status_code, 200)
                self.assertEqual((await client.get("items/tarefa")).json(), [])
                restored = await client.patch(
                    resource + "/trash", json={"version": 3, "deleted": False}
                )
                self.assertEqual(restored.json()["id"], item["id"])
                history = (await client.get("history")).json()
                self.assertEqual(sum(row["action"] == "cadastro" for row in history), 1)
                self.assertEqual(
                    (await client.post("account/logout", headers={"Origin": "http://evil.test"}))
                    .status_code, 403,
                )
                self.assertEqual((await client.post("account/logout")).status_code, 200)
                self.assertEqual((await client.get("items/tarefa")).status_code, 401)
                recovered = await client.post("account/recover", json={
                    **login, "password": "nova senha segura", "recovery": setup.json()["recovery"]
                })
                self.assertEqual(recovered.status_code, 200)
                self.assertNotEqual(recovered.json()["recovery"], setup.json()["recovery"])
