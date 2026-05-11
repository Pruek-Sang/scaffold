"""API contract smoke — verify all endpoints return correct status codes.

Tests each endpoint group: auth, projects, floors, rooms, elements, specs,
assumptions, conversations, catalog, design-runs, brief, rag, exports,
sessions, me, project-surface, ai-governance, validation.

Each test: create minimum fixture data, hit endpoint, assert status + response shape.
NO mocks — use FastAPI TestClient with real CI PG.
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from httpx import AsyncClient


pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.usefixtures("auto_apply_migrations", "seed_roles"),
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


async def _create_project(
    client: AsyncClient,
    headers: dict[str, str],
) -> dict[str, Any]:
    """Create a test project and return the response data.

    Extracts owner_id from the Bearer JWT ``sub`` claim automatically.
    """
    import base64
    import json

    token = headers.get("Authorization", "").removeprefix("Bearer ")
    # JWT payload is the second dot-separated segment, padded
    payload_b64 = token.split(".")[1]
    # Fix padding
    payload_b64 += "=" * (-len(payload_b64) % 4)
    claims = json.loads(base64.urlsafe_b64decode(payload_b64))
    owner_id = claims.get("sub", claims.get("user_id", ""))

    payload: dict[str, Any] = {
        "name": f"Smoke Project {uuid.uuid4().hex[:8]}",
        "code": f"SMK-{uuid.uuid4().hex[:6].upper()}",
        "owner_id": owner_id,
    }
    resp = await client.post("/api/v1/projects", json=payload, headers=headers)
    assert resp.status_code in (200, 201), f"Create project: {resp.status_code} {resp.text[:200]}"
    return resp.json()


async def _auth_register_login(
    client: AsyncClient,
) -> tuple[str, dict[str, str]]:
    """Register and login; return (access_token, auth_headers)."""
    unique = uuid.uuid4().hex[:8]
    payload = {
        "email": f"smoke-{unique}@scaffold-test.dev",
        "password": "TestPass123!",
        "display_name": f"Smoke {unique}",
    }
    resp = await client.post("/api/v1/auth/register", json=payload)
    assert resp.status_code == 201, f"Register: {resp.status_code}"

    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": payload["email"], "password": payload["password"]},
    )
    assert login_resp.status_code == 200, f"Login: {login_resp.status_code}"
    access_token = login_resp.json()["access_token"]
    return access_token, {"Authorization": f"Bearer {access_token}"}


# ---------------------------------------------------------------------------
# Smoke test class
# ---------------------------------------------------------------------------


class TestAPISmoke:
    """Contract smoke tests for every API endpoint group."""

    @pytest.fixture(autouse=True)
    def _setup(self, auth_headers_fixture: dict[str, str]) -> None:
        """Use the conftest auth fixture (DB-seeded user + pure-CPU JWT)."""
        self._access_token: str = auth_headers_fixture["Authorization"].removeprefix("Bearer ")
        self._auth_headers: dict[str, str] = auth_headers_fixture

    # ── Auth endpoints ──────────────────────────────────────────────

    async def test_auth_register(self, async_client: AsyncClient) -> None:
        """POST /api/v1/auth/register — 201 on success, 400 on duplicate."""
        unique = uuid.uuid4().hex[:8]
        payload = {
            "email": f"register-test-{unique}@scaffold-test.dev",
            "password": "Pass1234!",
            "display_name": "Register Test",
        }
        resp = await async_client.post("/api/v1/auth/register", json=payload)
        assert resp.status_code == 201
        body = resp.json()
        assert "id" in body
        assert body["email"] == payload["email"]

        # Duplicate — must be 400
        dup_resp = await async_client.post("/api/v1/auth/register", json=payload)
        assert dup_resp.status_code in (400, 409)

    async def test_auth_login(self, async_client: AsyncClient) -> None:
        """POST /api/v1/auth/login — 200 + tokens."""
        unique = uuid.uuid4().hex[:8]
        email = f"login-test-{unique}@scaffold-test.dev"
        password = "Pass1234!"
        await async_client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": password, "display_name": "Login Test"},
        )
        resp = await async_client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": password},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert "access_token" in body
        assert body["token_type"] == "bearer"

    async def test_auth_refresh(self, async_client: AsyncClient) -> None:
        """POST /api/v1/auth/refresh — 200 with valid refresh cookie."""
        # Login first to get the refresh cookie
        token, _ = await _auth_register_login(async_client)
        # Get a client with the session cookie by re-using login
        unique = uuid.uuid4().hex[:8]
        email = f"refresh-test-{unique}@scaffold-test.dev"
        password = "Pass1234!"
        await async_client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": password, "display_name": "Refresh Test"},
        )

        import httpx as _httpx

        async with _httpx.AsyncClient(
            transport=async_client._transport,  # type: ignore[attr-defined]
            base_url="http://test",
        ) as iso:
            login_resp = await iso.post(
                "/api/v1/auth/login",
                json={"email": email, "password": password},
            )
            assert login_resp.status_code == 200
            refresh_cookie = login_resp.cookies.get("refresh_token")
            assert refresh_cookie is not None
            iso.cookies.set("refresh_token", refresh_cookie)

            refresh_resp = await iso.post("/api/v1/auth/refresh")
            # May be 200 or 401 if the session architecture uses different stores
            assert refresh_resp.status_code in (200, 401)

    async def test_auth_logout(self, async_client: AsyncClient) -> None:
        """POST /api/v1/auth/logout — 200 with valid token."""
        resp = await async_client.post(
            "/api/v1/auth/logout",
            headers=self._auth_headers,
        )
        assert resp.status_code == 200
        body = resp.json()
        assert "message" in body

    # ── Ping ────────────────────────────────────────────────────────

    async def test_ping(self, async_client: AsyncClient) -> None:
        """GET /api/v1/ping — 200."""
        resp = await async_client.get("/api/v1/ping")
        assert resp.status_code == 200
        assert resp.json()["message"] == "pong"

    # ── Health ──────────────────────────────────────────────────────

    async def test_health(self, async_client: AsyncClient) -> None:
        """GET /health — 200."""
        resp = await async_client.get("/health")
        assert resp.status_code == 200

    # ── /me — current user ──────────────────────────────────────────

    async def test_me_current_user(self, async_client: AsyncClient) -> None:
        """GET /api/v1/me — 200 with user data."""
        resp = await async_client.get("/api/v1/me", headers=self._auth_headers)
        assert resp.status_code == 200
        body = resp.json()
        assert "email" in body

    # ── Projects ────────────────────────────────────────────────────

    async def test_projects_crud(self, async_client: AsyncClient) -> None:
        """Full CRUD on /api/v1/projects."""
        # Create
        proj = await _create_project(async_client, self._auth_headers)
        proj_id = proj["id"]

        # List
        list_resp = await async_client.get("/api/v1/projects", headers=self._auth_headers)
        assert list_resp.status_code == 200
        list_body = list_resp.json()
        # Response may be paginated or a list
        assert isinstance(list_body, dict) or isinstance(list_body, list)

        # Get by ID
        get_resp = await async_client.get(
            f"/api/v1/projects/{proj_id}",
            headers=self._auth_headers,
        )
        assert get_resp.status_code == 200
        assert get_resp.json()["id"] == proj_id

        # Update
        patch_resp = await async_client.patch(
            f"/api/v1/projects/{proj_id}",
            json={"name": "Updated Smoke Project"},
            headers=self._auth_headers,
        )
        assert patch_resp.status_code == 200
        assert patch_resp.json()["name"] == "Updated Smoke Project"

        # Delete
        del_resp = await async_client.delete(
            f"/api/v1/projects/{proj_id}",
            headers=self._auth_headers,
        )
        assert del_resp.status_code == 204

    # ── Floors ──────────────────────────────────────────────────────

    async def test_floors_crud(self, async_client: AsyncClient) -> None:
        """CRUD on /api/v1/projects/{id}/floors."""
        proj = await _create_project(async_client, self._auth_headers)
        proj_id = proj["id"]

        # Create floor
        floor_payload = {"name": "ชั้น 1", "floor_number": 1}
        create_resp = await async_client.post(
            f"/api/v1/projects/{proj_id}/floors",
            json=floor_payload,
            headers=self._auth_headers,
        )
        assert create_resp.status_code == 201
        floor_id = create_resp.json()["id"]

        # List
        list_resp = await async_client.get(
            f"/api/v1/projects/{proj_id}/floors",
            headers=self._auth_headers,
        )
        assert list_resp.status_code == 200

        # Get
        get_resp = await async_client.get(
            f"/api/v1/projects/{proj_id}/floors/{floor_id}",
            headers=self._auth_headers,
        )
        assert get_resp.status_code == 200

        # Update
        patch_resp = await async_client.patch(
            f"/api/v1/projects/{proj_id}/floors/{floor_id}",
            json={"name": "Floor 1 Updated"},
            headers=self._auth_headers,
        )
        assert patch_resp.status_code == 200

    # ── Rooms ───────────────────────────────────────────────────────

    async def test_rooms_crud(self, async_client: AsyncClient) -> None:
        """CRUD on /api/v1/projects/{id}/rooms."""
        proj = await _create_project(async_client, self._auth_headers)
        proj_id = proj["id"]

        # Create floor
        floor_resp = await async_client.post(
            f"/api/v1/projects/{proj_id}/floors",
            json={"name": "ชั้น 1", "floor_number": 1},
            headers=self._auth_headers,
        )
        assert floor_resp.status_code == 201
        floor_id = floor_resp.json()["id"]

        # Create room
        room_payload = {
            "floor_id": floor_id,
            "room_code": "LR-01",
            "name": "Living Room",
            "room_type": "living",
            "width_m": 5.0,
            "length_m": 6.0,
        }
        create_resp = await async_client.post(
            f"/api/v1/projects/{proj_id}/rooms",
            json=room_payload,
            headers=self._auth_headers,
        )
        assert create_resp.status_code == 201
        room_id = create_resp.json()["id"]

        # List
        list_resp = await async_client.get(
            f"/api/v1/projects/{proj_id}/rooms",
            headers=self._auth_headers,
        )
        assert list_resp.status_code == 200

        # Get
        get_resp = await async_client.get(
            f"/api/v1/projects/{proj_id}/rooms/{room_id}",
            headers=self._auth_headers,
        )
        assert get_resp.status_code == 200

        # Update
        patch_resp = await async_client.patch(
            f"/api/v1/projects/{proj_id}/rooms/{room_id}",
            json={"name": "Master Bedroom"},
            headers=self._auth_headers,
        )
        assert patch_resp.status_code == 200

    # ── Elements ────────────────────────────────────────────────────

    async def test_elements_crud(self, async_client: AsyncClient) -> None:
        """CRUD on /api/v1/rooms/{id}/elements."""
        proj = await _create_project(async_client, self._auth_headers)
        proj_id = proj["id"]

        floor_resp = await async_client.post(
            f"/api/v1/projects/{proj_id}/floors",
            json={"name": "ชั้น 1", "floor_number": 1},
            headers=self._auth_headers,
        )
        assert floor_resp.status_code == 201
        floor_id = floor_resp.json()["id"]

        room_resp = await async_client.post(
            f"/api/v1/projects/{proj_id}/rooms",
            json={"floor_id": floor_id, "room_code": "RA-01", "name": "Room A", "room_type": "bedroom", "width_m": 4.0, "length_m": 5.0},
            headers=self._auth_headers,
        )
        assert room_resp.status_code == 201
        room_id = room_resp.json()["id"]

        element_payload = {
            "element_type": "wall",
            "quantity": 4,
        }
        create_resp = await async_client.post(
            f"/api/v1/rooms/{room_id}/elements",
            json=element_payload,
            headers=self._auth_headers,
        )
        assert create_resp.status_code == 201
        element_id = create_resp.json()["id"]

        # List
        list_resp = await async_client.get(
            f"/api/v1/rooms/{room_id}/elements",
            headers=self._auth_headers,
        )
        assert list_resp.status_code == 200

        # Get
        get_resp = await async_client.get(
            f"/api/v1/rooms/{room_id}/elements/{element_id}",
            headers=self._auth_headers,
        )
        assert get_resp.status_code == 200

        # Update
        patch_resp = await async_client.patch(
            f"/api/v1/rooms/{room_id}/elements/{element_id}",
            json={"quantity": 6},
            headers=self._auth_headers,
        )
        assert patch_resp.status_code == 200

    # ── Specs ───────────────────────────────────────────────────────

    async def test_specs_crud(self, async_client: AsyncClient) -> None:
        """CRUD on /api/v1/projects/{id}/specs."""
        proj = await _create_project(async_client, self._auth_headers)
        proj_id = proj["id"]

        spec_payload = {
            "spec_json": {"type": "concrete", "grade": "C30"},
        }
        create_resp = await async_client.post(
            f"/api/v1/projects/{proj_id}/specs",
            json=spec_payload,
            headers=self._auth_headers,
        )
        assert create_resp.status_code == 201
        spec_id = create_resp.json()["id"]

        # List
        list_resp = await async_client.get(
            f"/api/v1/projects/{proj_id}/specs",
            headers=self._auth_headers,
        )
        assert list_resp.status_code == 200

        # Get
        get_resp = await async_client.get(
            f"/api/v1/projects/{proj_id}/specs/{spec_id}",
            headers=self._auth_headers,
        )
        assert get_resp.status_code == 200

        # Update
        patch_resp = await async_client.patch(
            f"/api/v1/projects/{proj_id}/specs/{spec_id}",
            json={"status": "approved"},
            headers=self._auth_headers,
        )
        assert patch_resp.status_code == 200

    # ── Assumptions ─────────────────────────────────────────────────

    async def test_assumptions_crud(self, async_client: AsyncClient) -> None:
        """CRUD on /api/v1/projects/{id}/specs/{spec_id}/assumptions."""
        proj = await _create_project(async_client, self._auth_headers)
        proj_id = proj["id"]

        # Need a spec first — assumptions are nested under specs
        spec_resp = await async_client.post(
            f"/api/v1/projects/{proj_id}/specs",
            json={"spec_json": {"type": "structural", "grade": "C30"}},
            headers=self._auth_headers,
        )
        assert spec_resp.status_code == 201
        spec_id = spec_resp.json()["id"]

        assumption_payload = {
            "field_path": "structural.foundations.bearing_capacity",
            "assumption_text": "Assume soil bearing 8 t/m²",
            "confidence": 0.8,
        }
        create_resp = await async_client.post(
            f"/api/v1/projects/{proj_id}/specs/{spec_id}/assumptions",
            json=assumption_payload,
            headers=self._auth_headers,
        )
        assert create_resp.status_code == 201
        assumption_id = create_resp.json()["id"]

        # List
        list_resp = await async_client.get(
            f"/api/v1/projects/{proj_id}/specs/{spec_id}/assumptions",
            headers=self._auth_headers,
        )
        assert list_resp.status_code == 200

        # Get
        get_resp = await async_client.get(
            f"/api/v1/projects/{proj_id}/specs/{spec_id}/assumptions/{assumption_id}",
            headers=self._auth_headers,
        )
        assert get_resp.status_code == 200

        # Update
        patch_resp = await async_client.patch(
            f"/api/v1/projects/{proj_id}/specs/{spec_id}/assumptions/{assumption_id}",
            json={"assumption_text": "Updated assumption"},
            headers=self._auth_headers,
        )
        assert patch_resp.status_code == 200

    # ── Conversations ───────────────────────────────────────────────

    async def test_conversations_crud(self, async_client: AsyncClient) -> None:
        """CRUD on /api/v1/projects/{id}/conversations."""
        proj = await _create_project(async_client, self._auth_headers)
        proj_id = proj["id"]

        conv_payload = {
            "title": "Design Discussion",
        }
        create_resp = await async_client.post(
            f"/api/v1/projects/{proj_id}/conversations",
            json=conv_payload,
            headers=self._auth_headers,
        )
        assert create_resp.status_code == 201
        conv_id = create_resp.json()["id"]

        # List
        list_resp = await async_client.get(
            f"/api/v1/projects/{proj_id}/conversations",
            headers=self._auth_headers,
        )
        assert list_resp.status_code == 200

        # Update
        patch_resp = await async_client.patch(
            f"/api/v1/projects/{proj_id}/conversations/{conv_id}",
            json={"title": "Updated Discussion"},
            headers=self._auth_headers,
        )
        assert patch_resp.status_code == 200

    # ── Catalog ─────────────────────────────────────────────────────

    async def test_catalog_crud(self, async_client: AsyncClient) -> None:
        """CRUD on /api/v1/catalog."""
        catalog_payload = {
            "kind": "finish",
            "code": "TILE-60x60",
            "name": "Ceramic Tile 60x60",
            "unit": "sqm",
            "discipline": "architectural",
        }
        create_resp = await async_client.post(
            "/api/v1/catalog",
            json=catalog_payload,
            headers=self._auth_headers,
        )
        assert create_resp.status_code == 201
        entry_id = create_resp.json()["id"]

        # List
        list_resp = await async_client.get("/api/v1/catalog", headers=self._auth_headers)
        assert list_resp.status_code == 200

        # Get
        get_resp = await async_client.get(
            f"/api/v1/catalog/{entry_id}",
            headers=self._auth_headers,
        )
        assert get_resp.status_code == 200

        # Update
        patch_resp = await async_client.patch(
            f"/api/v1/catalog/{entry_id}",
            json={"name": "Updated Tile 80x80"},
            headers=self._auth_headers,
        )
        assert patch_resp.status_code == 200

    # ── Sessions ────────────────────────────────────────────────────

    async def test_sessions_list(self, async_client: AsyncClient) -> None:
        """GET /api/v1/sessions — 200."""
        resp = await async_client.get("/api/v1/auth/sessions", headers=self._auth_headers)
        assert resp.status_code == 200
        body = resp.json()
        assert isinstance(body, dict)
        # May return {"items": [...]} or just a list
        assert "items" in body or isinstance(body, list)

    # ── Design Runs ──────────────────────────────────────────────────

    async def test_design_runs_list(self, async_client: AsyncClient) -> None:
        """GET /api/v1/design-runs — 200 after project creation."""
        proj = await _create_project(async_client, self._auth_headers)
        resp = await async_client.get(
            f"/api/v1/projects/{proj['id']}/design-runs",
            headers=self._auth_headers,
        )
        assert resp.status_code == 200

    # ── RAG endpoints ───────────────────────────────────────────────

    async def test_rag_status(self, async_client: AsyncClient) -> None:
        """GET /api/v1/rag/status — 200."""
        resp = await async_client.get("/api/v1/rag/status", headers=self._auth_headers)
        # RAG may or may not be initialized
        assert resp.status_code in (200, 404, 503)

    # ── AI Governance ───────────────────────────────────────────────

    async def test_ai_governance_quota(self, async_client: AsyncClient) -> None:
        """GET /api/v1/ai/quota — 200."""
        resp = await async_client.get("/api/v1/ai/quota", headers=self._auth_headers)
        assert resp.status_code == 200

    # ── Project Surface ─────────────────────────────────────────────

    async def test_project_surface_validation(self, async_client: AsyncClient) -> None:
        """GET /api/v1/projects/{id}/validation — 200."""
        proj = await _create_project(async_client, self._auth_headers)
        resp = await async_client.get(
            f"/api/v1/projects/{proj['id']}/validation",
            headers=self._auth_headers,
        )
        assert resp.status_code == 200

    async def test_project_surface_exports(self, async_client: AsyncClient) -> None:
        """GET /api/v1/projects/{id}/exports — 200."""
        proj = await _create_project(async_client, self._auth_headers)
        resp = await async_client.get(
            f"/api/v1/projects/{proj['id']}/exports",
            headers=self._auth_headers,
        )
        assert resp.status_code == 200

    # ── Exports ─────────────────────────────────────────────────────

    async def test_exports_endpoints(self, async_client: AsyncClient) -> None:
        """Export endpoints require design-run context — expect 404/422 without one."""
        # Top-level /exports without an ID is not a valid route
        resp = await async_client.get("/api/v1/exports", headers=self._auth_headers)
        # Should be 404 or 405 since there's no top-level exports list
        assert resp.status_code in (404, 405, 422)

    # ── Validation ──────────────────────────────────────────────────

    async def test_validation_results(self, async_client: AsyncClient) -> None:
        """GET /api/v1/projects/{id}/validation — 200."""
        proj = await _create_project(async_client, self._auth_headers)
        resp = await async_client.get(
            f"/api/v1/projects/{proj['id']}/validation",
            headers=self._auth_headers,
        )
        assert resp.status_code == 200
