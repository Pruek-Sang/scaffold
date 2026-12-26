"""Live API pipeline test — no browser, just HTTP.

Hits a deployed SCAFFOLD gateway end-to-end: register, login, create project,
submit brief, run design, generate exports, and verify PDF/XLSX content.

Run:
    Configure SCAFFOLD_DISPOSABLE_ORIGIN independently for the approved test
    gateway. The test URL must match it exactly. Example for an isolated site:
    set LIVE_API_URL=https://staging-gateway.example.test
    set SCAFFOLD_LIVE_E2E=1
    python -m pytest src/backend/tests/live/test_live_pipeline.py -v -m live

Environment:
    LIVE_API_URL       — Base URL of the deployed API (required).
    SCAFFOLD_DISPOSABLE_ORIGIN — Approved isolated HTTPS origin (required).
    SCAFFOLD_LIVE_E2E  — Must equal "1" to enable these tests.
    SCAFFOLD_TEST_EMAIL_DOMAIN — Override throwaway email domain
                         (default: @throwaway.scaffold.dev).

Cleanup:
    Each test user is soft-deleted via POST /api/v1/auth/teardown/me
    in a best-effort try/except block during fixture teardown.

    If the teardown endpoint is not deployed, test artifacts (users, projects,
    specs, design runs, exports) may remain in the database. This is acceptable
    for ephemeral test tenants but should be noted for shared environments.

    Record residue for the test tenant owner if teardown fails.
"""

from __future__ import annotations

import io
import os
import secrets
import string
import time
from typing import Any

import pytest

from tests.fixtures.loader import get_scenario
from tests.helpers.disposable_gateway import DisposableGateway

# ── Environment gates ───────────────────────────────────────────────────────

LIVE_API_URL: str = os.environ.get("LIVE_API_URL", "").rstrip("/")
LIVE_GATE: bool = os.environ.get("SCAFFOLD_LIVE_E2E") == "1"
TEST_EMAIL_DOMAIN: str = os.environ.get(
    "SCAFFOLD_TEST_EMAIL_DOMAIN", "@throwaway.scaffold.dev"
)

gateway = DisposableGateway(LIVE_API_URL, TEST_EMAIL_DOMAIN)

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(
        not LIVE_GATE, reason="Set SCAFFOLD_LIVE_E2E=1 to run live E2E tests"
    ),
    pytest.mark.skipif(
        not LIVE_API_URL, reason="LIVE_API_URL not set"
    ),
]

# ── Timeouts ────────────────────────────────────────────────────────────────

SHORT_TIMEOUT: int = 30  # Quick ops: auth, project CRUD, simple GET
LONG_TIMEOUT: int = 120  # AI/brief/export generation ops

# ── Helpers ─────────────────────────────────────────────────────────────────


def _generate_email(prefix: str = "test") -> str:
    """Generate a unique throwaway email for live test registration."""
    suffix = secrets.token_hex(8)
    return f"{prefix}-{suffix}{TEST_EMAIL_DOMAIN}"


def _generate_password(length: int = 16) -> str:
    """Generate a strong random password with required character classes."""
    alphabet = string.ascii_letters + string.digits + "!@#$%^&*"
    # Guarantee at least one of each required class
    mandatory = [
        secrets.choice(string.ascii_lowercase),
        secrets.choice(string.ascii_uppercase),
        secrets.choice(string.digits),
        secrets.choice("!@#$%^&*"),
    ]
    remaining = [secrets.choice(alphabet) for _ in range(max(0, length - 4))]
    combined = mandatory + remaining
    secrets.SystemRandom().shuffle(combined)
    return "".join(combined)


def _register(
    email: str | None = None,
    password: str | None = None,
) -> dict[str, Any]:
    """Register a new user. Returns the JSON response body."""
    payload = {
        "email": email or _generate_email(),
        "password": password or _generate_password(),
        "display_name": f"Live Test {secrets.token_hex(4)}",
    }
    resp = gateway.post(
        f"{LIVE_API_URL}/api/v1/auth/register",
        json=payload,
        timeout=SHORT_TIMEOUT,
    )
    assert resp.status_code == 201, (
        f"Register failed: {resp.status_code} {resp.text[:500]}"
    )
    body: dict[str, Any] = resp.json()
    body["_password"] = payload["password"]
    body["_email"] = payload["email"]
    return body


def _login(email: str, password: str) -> dict[str, Any]:
    """Login and return the JSON response with access_token."""
    resp = gateway.post(
        f"{LIVE_API_URL}/api/v1/auth/login",
        json={"email": email, "password": password},
        timeout=SHORT_TIMEOUT,
    )
    assert resp.status_code == 200, (
        f"Login failed: {resp.status_code} {resp.text[:500]}"
    )
    return resp.json()


def _auth(token: str) -> dict[str, str]:
    """Return Authorization header dict."""
    return {"Authorization": f"Bearer {token}"}


def _create_project(token: str, name: str | None = None) -> dict[str, Any]:
    """Create a project and return the response body."""
    payload: dict[str, Any] = {
        "name": name or f"Live Pipeline {secrets.token_hex(4)}",
        "code": f"LIVE-{secrets.token_hex(4).upper()}",
        "status": "draft",
    }
    resp = gateway.post(
        f"{LIVE_API_URL}/api/v1/projects",
        json=payload,
        headers=_auth(token),
        timeout=SHORT_TIMEOUT,
    )
    assert resp.status_code == 201, (
        f"Create project failed: {resp.status_code} {resp.text[:500]}"
    )
    return resp.json()


def _teardown_user(token: str) -> None:
    """Best-effort teardown: try to soft-delete the current user."""
    try:
        gateway.post(
            f"{LIVE_API_URL}/api/v1/auth/teardown/me",
            headers=_auth(token),
            timeout=SHORT_TIMEOUT,
        )
    except Exception:
        pass  # Teardown endpoint may not exist in all deployments


# ── Scenario helpers ────────────────────────────────────────────────────────


def _scenario_a_brief() -> str:
    """Return Scenario A brief text."""
    scenario = get_scenario("A")
    return scenario.brief_en


def _complete_state_contract_brief() -> str:
    """Return a complete Scenario-A-style brief for no-skip live pipeline checks."""

    return (
        "2 floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 12 m "
        "depth 16 m facing north north aligns with front budget 2.5 million "
        "4 people parking 1 car architecture electrical sanitary structural "
        "BOQ engineer confirm later"
    )


def _submit_brief(token: str, project_id: str, brief_text: str) -> dict[str, Any]:
    """Submit a brief turn and return the response body.

    Expects spec_generated=True on first meaningful turn.
    """
    resp = gateway.post(
        f"{LIVE_API_URL}/api/v1/brief/projects/{project_id}/turns",
        json={
            "input": {
                "content": brief_text,
                "type": "text",
            },
        },
        headers=_auth(token),
        timeout=LONG_TIMEOUT,
    )
    assert resp.status_code == 201, (
        f"Brief turn failed: {resp.status_code} {resp.text[:500]}"
    )
    return resp.json()


def _trigger_design_run(token: str, project_id: str, spec_id: str) -> dict[str, Any]:
    """Create and execute a design run for the given spec.

    Returns the design run response (expected status 'completed').
    """
    resp = gateway.post(
        f"{LIVE_API_URL}/api/v1/projects/{project_id}/design-runs",
        json={"spec_id": spec_id},
        headers=_auth(token),
        timeout=LONG_TIMEOUT,
    )
    assert resp.status_code in (200, 201), (
        f"Design run failed: {resp.status_code} {resp.text[:500]}"
    )
    return resp.json()


def _generate_export(
    token: str, design_run_id: str, doc_code: str
) -> dict[str, Any]:
    """Generate a single export document synchronously."""
    resp = gateway.post(
        f"{LIVE_API_URL}/api/v1/design-runs/{design_run_id}/exports/{doc_code}",
        headers=_auth(token),
        timeout=LONG_TIMEOUT,
    )
    assert resp.status_code in (200, 201), (
        f"Export generation failed: {resp.status_code} {resp.text[:500]}"
    )
    return resp.json()


def _download_export(token: str, export_id: str) -> bytes:
    """Download an export by ID, return raw bytes."""
    resp = gateway.get(
        f"{LIVE_API_URL}/api/v1/exports/{export_id}/download",
        headers=_auth(token),
        timeout=SHORT_TIMEOUT,
    )
    assert resp.status_code == 200, (
        f"Export download failed: {resp.status_code} {resp.text[:500]}"
    )
    return resp.content


def _list_exports(token: str, design_run_id: str) -> list[dict[str, Any]]:
    """List all exports for a design run."""
    resp = gateway.get(
        f"{LIVE_API_URL}/api/v1/design-runs/{design_run_id}/exports",
        headers=_auth(token),
        timeout=SHORT_TIMEOUT,
    )
    assert resp.status_code == 200, (
        f"List exports failed: {resp.status_code} {resp.text[:500]}"
    )
    return resp.json()


# ── Fixtures ────────────────────────────────────────────────────────────────


@pytest.fixture(scope="module")
def fresh_user() -> Any:
    """Register a new user for the test module.

    Yields:
        dict with keys: id, email, access_token (+ _password, _email).
    """
    email = _generate_email("pipeline")
    password = _generate_password()
    reg = _register(email=email, password=password)
    login_resp = _login(email, password)
    token: str = login_resp["access_token"]
    yield {
        "id": reg["id"],
        "email": email,
        "access_token": token,
        "_password": password,
    }
    _teardown_user(token)


# ── Tests ───────────────────────────────────────────────────────────────────


class TestLiveHealth:
    """Basic health checks against the deployed gateway."""

    def test_live_health_check(self) -> None:
        """GET /health returns 200 with status 'alive'."""
        resp = gateway.get(f"{LIVE_API_URL}/health", timeout=SHORT_TIMEOUT)
        assert resp.status_code == 200, resp.text[:300]
        body = resp.json()
        assert body.get("status") == "alive", f"Unexpected health body: {body}"

    def test_live_ping(self) -> None:
        """GET /api/v1/ping returns 200."""
        resp = gateway.get(f"{LIVE_API_URL}/api/v1/ping", timeout=SHORT_TIMEOUT)
        assert resp.status_code == 200, resp.text[:300]
        body = resp.json()
        assert "pong" in str(body), f"Unexpected ping body: {body}"


class TestLiveAuth:
    """Registration and login flow."""

    def test_live_register_and_login(self) -> None:
        """Register a new user, login, and verify access_token is returned."""
        email = _generate_email("auth")
        password = _generate_password()
        reg = _register(email=email, password=password)
        assert "id" in reg, f"Register response missing 'id': {reg}"
        assert reg.get("email") == email

        login_resp = _login(email, password)
        assert "access_token" in login_resp, f"Login response missing token: {login_resp}"
        assert login_resp.get("token_type") == "bearer"
        assert login_resp.get("expires_in", 0) > 0


class TestLiveProject:
    """Project CRUD via API."""

    def test_live_create_project(self, fresh_user: dict[str, Any]) -> None:
        """Create a project and verify it appears in the project list."""
        token: str = fresh_user["access_token"]
        project = _create_project(token)

        assert "id" in project, f"Project missing 'id': {project}"
        assert project.get("status") == "draft", (
            f"Expected draft, got {project.get('status')}"
        )

        # Verify it appears in the list
        resp = gateway.get(
            f"{LIVE_API_URL}/api/v1/projects",
            headers=_auth(token),
            timeout=SHORT_TIMEOUT,
        )
        assert resp.status_code == 200, resp.text[:300]
        projects = resp.json()
        items = projects.get("items", projects if isinstance(projects, list) else [])
        project_ids = [p["id"] for p in items if isinstance(p, dict)]
        assert project["id"] in project_ids, (
            f"Created project {project['id']} not found in list"
        )


class TestLiveBrief:
    """Brief submission and spec generation."""

    def test_live_brief_submit(self, fresh_user: dict[str, Any]) -> None:
        """Submit Scenario A brief and verify spec is generated."""
        token: str = fresh_user["access_token"]
        project = _create_project(token)
        brief_text = _complete_state_contract_brief()

        result = _submit_brief(token, project["id"], brief_text)

        assert result.get("mapping_run_id"), f"Brief response missing mapping_run_id: {result}"
        assert result.get("spec_generated") is True, result
        assert result.get("spec_id"), result
        assert result.get("unresolved") == [], result
        mapping = result.get("mapping", {})
        assert mapping.get("site", {}).get("plot_width_m") == 12.0
        assert mapping.get("site", {}).get("plot_depth_m") == 16.0
        assert mapping.get("site", {}).get("lot_dimension_status") == "user_provided"
        assert mapping.get("engineering", {}).get("engineer_ack") is True
        assert (
            mapping.get("engineering", {}).get("engineer_confirmation_status")
            == "accepted"
        )


class TestLiveDesignRun:
    """Design run execution."""

    def test_live_design_run(
        self, fresh_user: dict[str, Any]
    ) -> None:
        """Create a brief, generate spec, then execute a design run."""
        token: str = fresh_user["access_token"]
        project = _create_project(token)
        brief_text = _complete_state_contract_brief()
        brief_result = _submit_brief(token, project["id"], brief_text)

        assert brief_result.get("spec_generated") is True, brief_result

        spec_id: str = brief_result["spec_id"]
        run = _trigger_design_run(token, project["id"], spec_id)

        assert "id" in run, f"Design run missing 'id': {run}"
        # Run may be 'completed' or 'running' depending on synchronous execution
        assert run.get("status") in (
            "completed", "running", "processing",
        ), f"Unexpected run status: {run.get('status')}"


class TestLiveExport:
    """Export generation and download pipeline."""

    @pytest.fixture(scope="class")
    def pipeline_setup(
        self, fresh_user: dict[str, Any]
    ) -> Any:
        """Class-scoped fixture: creates project, brief, design run for exports."""
        token: str = fresh_user["access_token"]
        project = _create_project(token)
        brief_result = _submit_brief(
            token,
            project["id"],
            _complete_state_contract_brief(),
        )

        assert brief_result.get("spec_generated") is True, brief_result

        spec_id: str = brief_result["spec_id"]
        design_run = _trigger_design_run(token, project["id"], spec_id)

        # Wait briefly for background export generation if applicable
        time.sleep(2)

        return {
            "project_id": project["id"],
            "spec_id": spec_id,
            "design_run_id": design_run["id"],
            "token": token,
        }

    def test_live_export_generate(
        self, pipeline_setup: dict[str, Any]
    ) -> None:
        """Generate a BOQ-ARCH export and verify response."""
        result = _generate_export(
            pipeline_setup["token"],
            pipeline_setup["design_run_id"],
            "BOQ-ARCH",
        )
        assert "id" in result or "status" in result, (
            f"Export generation response unexpected: {result}"
        )

    def test_live_export_download(
        self, pipeline_setup: dict[str, Any]
    ) -> None:
        """Generate A1 (FLR-PLAN-PDF) export and download raw bytes."""
        # Generate the export first
        gen_result = _generate_export(
            pipeline_setup["token"],
            pipeline_setup["design_run_id"],
            "FLR-PLAN-PDF",
        )
        # If generation returns the export ID directly, use it
        candidate_ids: list[str] = []
        if "id" in gen_result:
            candidate_ids.append(gen_result["id"])
        elif "export_id" in gen_result:
            candidate_ids.append(gen_result["export_id"])

        # Fallback: list exports to find one
        if not candidate_ids:
            exports = _list_exports(
                pipeline_setup["token"],
                pipeline_setup["design_run_id"],
            )
            for exp in exports:
                if isinstance(exp, dict):
                    candidate_ids.append(exp["id"])

        assert candidate_ids, (
            f"No export IDs available from generation or listing: {gen_result}"
        )

        export_id = candidate_ids[0]
        content = _download_export(pipeline_setup["token"], export_id)
        assert len(content) > 1000, (
            f"Downloaded export too small: {len(content)} bytes"
        )

    def test_live_export_pdf_parse(
        self, pipeline_setup: dict[str, Any]
    ) -> None:
        """Download FLR-PLAN-PDF and verify it is a valid PDF with text."""
        gen_result = _generate_export(
            pipeline_setup["token"],
            pipeline_setup["design_run_id"],
            "FLR-PLAN-PDF",
        )

        candidate_ids = _resolve_export_ids(
            pipeline_setup, gen_result, "FLR-PLAN-PDF"
        )
        assert candidate_ids, "No exports found for FLR-PLAN-PDF"

        export_id = candidate_ids[0]
        content = _download_export(pipeline_setup["token"], export_id)

        # pypdf parse
        try:
            import pypdf
            reader = pypdf.PdfReader(io.BytesIO(content))
            assert len(reader.pages) >= 1, "PDF has no pages"
            text_content = ""
            for page in reader.pages:
                text_content += (page.extract_text() or "")
            assert len(text_content.strip()) > 0, "PDF has no extractable text"
        except ImportError:
            pytest.skip("pypdf not installed — can't parse PDF")

    def test_live_export_xlsx_parse(
        self, pipeline_setup: dict[str, Any]
    ) -> None:
        """Download BOQ-ARCH XLSX and verify it is a valid workbook."""
        gen_result = _generate_export(
            pipeline_setup["token"],
            pipeline_setup["design_run_id"],
            "BOQ-ARCH",
        )

        candidate_ids = _resolve_export_ids(
            pipeline_setup, gen_result, "BOQ-ARCH"
        )
        assert candidate_ids, "No exports found for BOQ-ARCH"

        export_id = candidate_ids[0]
        content = _download_export(pipeline_setup["token"], export_id)

        try:
            import openpyxl
            wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True)
            assert len(wb.sheetnames) >= 1, "XLSX has no sheets"
            wb.close()
        except ImportError:
            pytest.skip("openpyxl not installed — can't parse XLSX")

    def test_live_lineage_chain(
        self, pipeline_setup: dict[str, Any]
    ) -> None:
        """Verify the full lineage: project_id → spec_id → design_run_id → export_id."""
        lineage = pipeline_setup
        assert lineage["project_id"] is not None
        assert lineage["spec_id"] is not None
        assert lineage["design_run_id"] is not None

        # Verify spec belongs to project
        spec_resp = gateway.get(
            f"{LIVE_API_URL}/api/v1/projects/{lineage['project_id']}/specs",
            headers=_auth(lineage["token"]),
            timeout=SHORT_TIMEOUT,
        )
        assert spec_resp.status_code == 200, spec_resp.text[:300]
        specs = spec_resp.json()
        spec_ids = [
            s["id"] for s in (specs.get("items", specs) if isinstance(specs, dict) else specs)
            if isinstance(s, dict)
        ]
        assert lineage["spec_id"] in spec_ids, (
            f"Spec {lineage['spec_id']} not in project specs"
        )

        # Verify design run belongs to project
        runs_resp = gateway.get(
            f"{LIVE_API_URL}/api/v1/projects/{lineage['project_id']}/design-runs",
            headers=_auth(lineage["token"]),
            timeout=SHORT_TIMEOUT,
        )
        assert runs_resp.status_code == 200, runs_resp.text[:300]
        runs = runs_resp.json()
        run_list = runs.get("runs", runs if isinstance(runs, list) else [])
        run_ids = [r["id"] for r in run_list if isinstance(r, dict)]
        assert lineage["design_run_id"] in run_ids, (
            f"Design run {lineage['design_run_id']} not in project runs"
        )

        # Verify export exists for design run
        exports = _list_exports(lineage["token"], lineage["design_run_id"])
        assert len(exports) > 0, "No exports found for design run"
        export_id = exports[0]["id"] if isinstance(exports[0], dict) else exports[0]

        # Download the export to verify full chain
        content = _download_export(lineage["token"], export_id)
        assert len(content) > 0, "Export download returned empty content"


# ── Internal helpers ────────────────────────────────────────────────────────


def _resolve_export_ids(
    pipeline_setup: dict[str, Any],
    gen_result: dict[str, Any],
    doc_code: str,
) -> list[str]:
    """Resolve export IDs from generation result or fallback listing."""
    candidate_ids: list[str] = []
    if "id" in gen_result:
        candidate_ids.append(gen_result["id"])
    elif "export_id" in gen_result:
        candidate_ids.append(gen_result["export_id"])
    if not candidate_ids:
        exports = _list_exports(
            pipeline_setup["token"],
            pipeline_setup["design_run_id"],
        )
        for exp in exports:
            if isinstance(exp, dict):
                exp_doc = exp.get("export_metadata", exp).get("document_code", "")
                if doc_code in (exp_doc, exp.get("document_code", "")):
                    candidate_ids.append(exp["id"])
                elif not doc_code:
                    candidate_ids.append(exp["id"])
    return candidate_ids
