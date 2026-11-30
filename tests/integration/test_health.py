from unittest import IsolatedAsyncioTestCase

from httpx import ASGITransport, AsyncClient

from server.main import app


class HealthTests(IsolatedAsyncioTestCase):
    async def test_health_reports_liveness(self) -> None:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://localhost"
        ) as client:
            response = await client.get("/api/v1/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    async def test_api_schema_is_not_exposed(self) -> None:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://localhost"
        ) as client:
            response = await client.get("/openapi.json")

        self.assertEqual(response.status_code, 404)
