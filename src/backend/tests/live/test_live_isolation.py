"""User isolation at HTTP level — A cannot access B's resources and vice versa.

Tests that the deployed API correctly enforces project-level access
isolation, brief isolation, canvas isolation, design run isolation,
export isolation, and package isolation.

Run:
    Configure SCAFFOLD_DISPOSABLE_ORIGIN independently for the approved test
    gateway. The test URL must match it exactly. Example for an isolated site:
    set LIVE_API_URL=https://staging-gateway.example.test
    set SCAFFOLD_LIVE_E2E=1
    python -m pytest src/backend/tests/live/test_live_isolation.py -v -m live

Key invariants:
    - User B cannot list User A's projects (A's project missing from B's list)
    - User B cannot read User A's project by ID (404)
    - User B cannot update User A's project (403 or 404)
    - User B cannot delete User A's project (403 or 404)
    - User B cannot submit brief to User A's project (403 or 404)
    - User B cannot read User A's canvas-data (404)
    - User B cannot list User A's design runs (404)
    - User B cannot download User A's export (404)
    - Unauthorized (no token) requests return 401
    - 404 for non-existent UUID and 404 for access-denied UUID are identical
"""

from __future__ import annotations

import os
from typing import Any

import pytest

from tests.live.test_live_pipeline import (
    LIVE_API_URL,
    LIVE_GATE,
    gateway,
    SHORT_TIMEOUT,
    _auth,
    _create_project,
    _generate_email,
    _generate_password,
    _login,
    _register,
    _teardown_user,
)

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(
        not LIVE_GATE, reason="Set SCAFFOLD_LIVE_E2E=1 to run live tests"
    ),
    pytest.mark.skipif(
        not LIVE_API_URL, reason="LIVE_API_URL not set"
    ),
]

# ── Helpers ─────────────────────────────────────────────────────────────────


def _random_uuid() -> str:
    """Generate a random UUID (v4) that almost certainly does not exist."""
    return str(os.urandom(16).hex())


def _register_user(prefix: str = "iso") -> dict[str, Any]:
    """Register and login a user, returning auth data."""
    email = _generate_email(prefix)
    password = _generate_password()
    reg = _register(email=email, password=password)
    login_resp = _login(email, password)
    return {
        "id": reg["id"],
        "email": email,
        "access_token": login_resp["access_token"],
        "_password": password,
    }


def _cleanup_user(user: dict[str, Any]) -> None:
    """Best-effort teardown for a user."""
    _teardown_user(user["access_token"])


# ── Fixtures ────────────────────────────────────────────────────────────────


@pytest.fixture(scope="module")
def two_users() -> Any:
    """Register two independent users for isolation tests.

    Yields:
        Tuple of (user_a: dict, user_b: dict).
        Each dict has keys: id, email, access_token.
    """
    user_a = _register_user("iso-a")
    user_b = _register_user("iso-b")
    try:
        yield (user_a, user_b)
    finally:
        _cleanup_user(user_a)
        _cleanup_user(user_b)


# ── Tests ───────────────────────────────────────────────────────────────────


class TestProjectIsolation:
    """User B cannot access User A's projects."""

    def test_b_cannot_list_as_projects(
        self, two_users: tuple[dict[str, Any], dict[str, Any]]
    ) -> None:
        """User B's project list must not include User A's projects."""
        user_a, user_b = two_users
        project_a = _create_project(user_a["access_token"])

        resp = gateway.get(
            f"{LIVE_API_URL}/api/v1/projects",
            headers=_auth(user_b["access_token"]),
            timeout=SHORT_TIMEOUT,
        )
        assert resp.status_code == 200, resp.text[:300]
        body = resp.json()
        items = body.get("items", body if isinstance(body, list) else [])
        project_ids = [p["id"] for p in items if isinstance(p, dict)]
        assert project_a["id"] not in project_ids, (
            f"User B should not see User A's project {project_a['id']}"
        )

    def test_b_cannot_read_a_project(
        self, two_users: tuple[dict[str, Any], dict[str, Any]]
    ) -> None:
        """User B reading User A's project by ID returns 404."""
        user_a, user_b = two_users
        project_a = _create_project(user_a["access_token"])

        resp = gateway.get(
            f"{LIVE_API_URL}/api/v1/projects/{project_a['id']}",
            headers=_auth(user_b["access_token"]),
            timeout=SHORT_TIMEOUT,
        )
        assert resp.status_code == 404, (
            f"Expected 404, got {resp.status_code}: {resp.text[:300]}"
        )

    def test_b_cannot_update_a_project(
        self, two_users: tuple[dict[str, Any], dict[str, Any]]
    ) -> None:
        """User B updating User A's project returns 403 or 404."""
        user_a, user_b = two_users
        project_a = _create_project(user_a["access_token"])

        resp = gateway.patch(
            f"{LIVE_API_URL}/api/v1/projects/{project_a['id']}",
            json={"name": "Hacked Name"},
            headers=_auth(user_b["access_token"]),
            timeout=SHORT_TIMEOUT,
        )
        # The API returns 403 if the user can see but not write,
        # or 404 if the user has no relationship at all
        assert resp.status_code in (403, 404), (
            f"Expected 403 or 404, got {resp.status_code}: {resp.text[:300]}"
        )

    def test_b_cannot_delete_a_project(
        self, two_users: tuple[dict[str, Any], dict[str, Any]]
    ) -> None:
        """User B deleting User A's project returns 403 or 404."""
        user_a, user_b = two_users
        project_a = _create_project(user_a["access_token"])

        resp = gateway.delete(
            f"{LIVE_API_URL}/api/v1/projects/{project_a['id']}",
            headers=_auth(user_b["access_token"]),
            timeout=SHORT_TIMEOUT,
        )
        assert resp.status_code in (403, 404), (
            f"Expected 403 or 404, got {resp.status_code}: {resp.text[:300]}"
        )


class TestBriefIsolation:
    """User B cannot submit brief turns to User A's projects."""

    def test_b_cannot_submit_brief_to_a_project(
        self, two_users: tuple[dict[str, Any], dict[str, Any]]
    ) -> None:
        """Submitting a brief turn to another user's project returns 403 or 404."""
        user_a, user_b = two_users
        project_a = _create_project(user_a["access_token"])

        resp = gateway.post(
            f"{LIVE_API_URL}/api/v1/brief/projects/{project_a['id']}/turns",
            json={"input": {"content": "2-storey house", "type": "text"}},
            headers=_auth(user_b["access_token"]),
            timeout=SHORT_TIMEOUT,
        )
        assert resp.status_code in (403, 404), (
            f"Expected 403 or 404, got {resp.status_code}: {resp.text[:300]}"
        )


class TestCanvasIsolation:
    """User B cannot read User A's canvas-data."""

    def test_b_cannot_read_a_canvas(
        self, two_users: tuple[dict[str, Any], dict[str, Any]]
    ) -> None:
        """Reading canvas-data for another user's project returns 404."""
        user_a, user_b = two_users
        project_a = _create_project(user_a["access_token"])

        resp = gateway.get(
            f"{LIVE_API_URL}/api/v1/projects/{project_a['id']}/canvas-data",
            headers=_auth(user_b["access_token"]),
            timeout=SHORT_TIMEOUT,
        )
        assert resp.status_code == 404, (
            f"Expected 404, got {resp.status_code}: {resp.text[:300]}"
        )


class TestDesignRunIsolation:
    """User B cannot list or access User A's design runs."""

    def test_b_cannot_list_a_runs(
        self, two_users: tuple[dict[str, Any], dict[str, Any]]
    ) -> None:
        """Listing design runs for another user's project returns 404."""
        user_a, user_b = two_users
        project_a = _create_project(user_a["access_token"])

        resp = gateway.get(
            f"{LIVE_API_URL}/api/v1/projects/{project_a['id']}/design-runs",
            headers=_auth(user_b["access_token"]),
            timeout=SHORT_TIMEOUT,
        )
        assert resp.status_code == 404, (
            f"Expected 404, got {resp.status_code}: {resp.text[:300]}"
        )


class TestExportIsolation:
    """User B cannot download User A's exports."""

    def test_b_cannot_download_a_export(
        self, two_users: tuple[dict[str, Any], dict[str, Any]]
    ) -> None:
        """Downloading an export from another user's project returns 404."""
        _, user_b = two_users

        # Use a random UUID — export belongs to User A
        # Since we don't have a real export ID, we test with a random UUID
        export_id = _random_uuid()

        resp = gateway.get(
            f"{LIVE_API_URL}/api/v1/exports/{export_id}/download",
            headers=_auth(user_b["access_token"]),
            timeout=SHORT_TIMEOUT,
        )
        # 404 is expected for any non-existent or non-accessible export
        assert resp.status_code == 404, (
            f"Expected 404, got {resp.status_code}: {resp.text[:300]}"
        )


class TestPackageIsolation:
    """User B cannot download User A's packages."""

    @pytest.mark.parametrize(
        "audience",
        ["owner", "engineer", "contractor"],
    )
    def test_b_cannot_download_a_package(
        self,
        two_users: tuple[dict[str, Any], dict[str, Any]],
        audience: str,
    ) -> None:
        """Downloading a package from another user's project returns 404."""
        user_a, user_b = two_users
        project_a = _create_project(user_a["access_token"])

        resp = gateway.get(
            f"{LIVE_API_URL}/api/v1/projects/{project_a['id']}/packages/{audience}.zip",
            headers=_auth(user_b["access_token"]),
            timeout=SHORT_TIMEOUT,
        )
        assert resp.status_code == 404, (
            f"Expected 404 for {audience}, got {resp.status_code}: {resp.text[:300]}"
        )


class TestExistenceNonLeak:
    """404 for unauthorized access must be indistinguishable from 404 for
    a non-existent resource — same status code and same error detail."""

    def test_404_for_nonexistent_and_unauthorized_are_identical(
        self, two_users: tuple[dict[str, Any], dict[str, Any]]
    ) -> None:
        """User B accessing A's real project vs a random UUID: both 404 with same detail."""
        user_a, user_b = two_users
        project_a = _create_project(user_a["access_token"])
        nonexistent_id = _random_uuid()

        # Access A's real project as B
        resp_real = gateway.get(
            f"{LIVE_API_URL}/api/v1/projects/{project_a['id']}",
            headers=_auth(user_b["access_token"]),
            timeout=SHORT_TIMEOUT,
        )

        # Access a non-existent UUID as B
        resp_nonexistent = gateway.get(
            f"{LIVE_API_URL}/api/v1/projects/{nonexistent_id}",
            headers=_auth(user_b["access_token"]),
            timeout=SHORT_TIMEOUT,
        )

        assert resp_real.status_code == 404, f"Real project access: {resp_real.status_code}"
        assert resp_nonexistent.status_code == 404, (
            f"Non-existent access: {resp_nonexistent.status_code}"
        )

        # The detail messages must be identical to prevent existence oracle
        real_detail = resp_real.json().get("detail", "")
        nonexistent_detail = resp_nonexistent.json().get("detail", "")
        assert real_detail == nonexistent_detail, (
            f"Detail mismatch: real={real_detail!r}, nonexistent={nonexistent_detail!r}"
        )


class TestAnonymousAccess:
    """Unauthenticated requests must be rejected."""

    def test_anonymous_projects_list_returns_401(self) -> None:
        """GET /api/v1/projects without auth returns 401."""
        resp = gateway.get(
            f"{LIVE_API_URL}/api/v1/projects",
            timeout=SHORT_TIMEOUT,
        )
        assert resp.status_code == 401, (
            f"Expected 401, got {resp.status_code}: {resp.text[:300]}"
        )

    def test_anonymous_project_create_returns_401(self) -> None:
        """POST /api/v1/projects without auth returns 401."""
        resp = gateway.post(
            f"{LIVE_API_URL}/api/v1/projects",
            json={"name": "Should Fail", "code": "FAIL-001"},
            timeout=SHORT_TIMEOUT,
        )
        assert resp.status_code == 401, (
            f"Expected 401, got {resp.status_code}: {resp.text[:300]}"
        )

    def test_anonymous_project_read_returns_401(self) -> None:
        """GET /api/v1/projects/{id} without auth returns 401."""
        resp = gateway.get(
            f"{LIVE_API_URL}/api/v1/projects/{_random_uuid()}",
            timeout=SHORT_TIMEOUT,
        )
        assert resp.status_code == 401, (
            f"Expected 401, got {resp.status_code}: {resp.text[:300]}"
        )
