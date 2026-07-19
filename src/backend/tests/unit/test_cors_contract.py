"""Browser-visible response header contract for cross-origin downloads."""

import pytest
from httpx import ASGITransport, AsyncClient

from main import create_application


@pytest.mark.asyncio
async def test_cors_exposes_export_filename_and_size_headers() -> None:
    app = create_application()

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get(
            "/health",
            headers={"Origin": "https://scaffold-web-portal.example.com"},
        )

    assert response.status_code == 200
    exposed = {
        header.strip().lower()
        for header in response.headers["access-control-expose-headers"].split(",")
    }
    assert {"content-disposition", "content-length"} <= exposed
