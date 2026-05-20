"""Live artifact smoke test — minimal end-to-end artifact generation pipeline (Track A6).

Tests the full pipeline end-to-end against the deployed live API:
  1. Register a unique test user
  2. Login and get JWT token
  3. Create a project
  4. Submit a brief turn (golden Thai residential brief)
  5. Extract spec_id from brief response and create a design run synchronously
  6. Request an XLSX export via the single-doc generation endpoint
  7. Download the export
  8. Validate Content-Type, Content-Disposition, and file size

Design run executes synchronously (POST /api/v1/projects/{project_id}/design-runs
returns the completed run directly), so no polling is needed.

Run:   pytest scratch/test_live_artifact_smoke.py -v
Envs:  LIVE_API_URL (set in CD workflow post-deploy-smoke job)
"""

from __future__ import annotations

import json as _json
import os
import uuid
import zipfile
from io import BytesIO
from typing import Any

import httpx
import pytest

LIVE_API_URL = os.environ.get("LIVE_API_URL", "")

pytestmark = pytest.mark.skipif(
    not LIVE_API_URL,
    reason="LIVE_API_URL not set — skipping live artifact smoke tests",
)

# ── Constants ──────────────────────────────────────────────────────────────────

TIMEOUT_REGISTER_LOGIN: int = 15
TIMEOUT_BRIEF: int = 120  # Brief turn can be slow due to AI/RAG calls
TIMEOUT_DESIGN_RUN: int = 300  # Design run executes synchronously but may take time
TIMEOUT_DOWNLOAD: int = 30

GOLDEN_BRIEF: str = (
    "บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ ที่ดิน 50 ตร.ว. "
    "หันหน้าทิศเหนือ งบ 2.5 ล้าน อยู่ 4 คน จอดรถ 1 คัน"
)


# ── Helpers ────────────────────────────────────────────────────────────────────


def _make_user_email() -> str:
    """Generate a unique test user email with timestamp for traceability."""
    return f"ci-artifact-{uuid.uuid4().hex[:12]}@scaffold-ci.example.com"


def _make_project_name() -> str:
    """Generate a unique project name."""
    return f"Artifact Smoke {uuid.uuid4().hex[:8]}"


def _make_project_code() -> str:
    """Generate a unique project code."""
    return f"AS-{uuid.uuid4().hex[:6].upper()}"


async def _register_user(client: httpx.AsyncClient) -> dict[str, Any]:
    """Register a throw-away user and return user data."""
    payload = {
        "email": _make_user_email(),
        "password": "ArtifactTest!2026",
        "display_name": "CI Artifact Smoke",
    }
    resp = await client.post("/api/v1/auth/register", json=payload)
    assert resp.status_code in (200, 201), (
        f"Registration failed: HTTP {resp.status_code} "
        f"{resp.text[:300]}"
    )
    return resp.json()


async def _login_user(client: httpx.AsyncClient, email: str, password: str) -> str:
    """Login and return the JWT access token."""
    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert resp.status_code == 200, (
        f"Login failed: HTTP {resp.status_code} {resp.text[:300]}"
    )
    token: str = resp.json()["access_token"]
    return token


async def _create_project(
    client: httpx.AsyncClient, owner_id: str, headers: dict[str, str]
) -> str:
    """Create a project and return its ID."""
    payload = {
        "owner_id": owner_id,
        "name": _make_project_name(),
        "code": _make_project_code(),
    }
    resp = await client.post("/api/v1/projects", json=payload, headers=headers)
    assert resp.status_code in (200, 201), (
        f"Project creation failed: HTTP {resp.status_code} {resp.text[:300]}"
    )
    project_id: str = resp.json()["id"]
    return project_id


async def _submit_brief_turn(
    client: httpx.AsyncClient,
    project_id: str,
    headers: dict[str, str],
) -> dict[str, Any]:
    """Submit a golden brief turn and return the response body."""
    payload = {
        "conversation_id": None,
        "input": {
            "type": "text",
            "content": GOLDEN_BRIEF,
        },
    }
    # Explicit UTF-8 encoding to avoid httpx/Windows corrupting Thai text
    body_bytes: bytes = _json.dumps(payload, ensure_ascii=False).encode("utf-8")
    utf8_headers: dict[str, str] = {
        **headers,
        "Content-Type": "application/json; charset=utf-8",
    }
    resp = await client.post(
        f"/api/v1/brief/projects/{project_id}/turns",
        content=body_bytes,
        headers=utf8_headers,
    )
    assert resp.status_code in (200, 201), (
        f"Brief turn failed: HTTP {resp.status_code} {resp.text[:500]}"
    )
    return resp.json()


async def _create_design_run(
    client: httpx.AsyncClient,
    project_id: str,
    spec_id: str,
    headers: dict[str, str],
) -> dict[str, Any]:
    """Create and execute a design run synchronously.

    POST /api/v1/projects/{project_id}/design-runs
    Body: {"spec_id": "...", "price_book_id": null}

    Returns the completed DesignRunResponse directly (synchronous execution).
    """
    payload: dict[str, Any] = {
        "spec_id": spec_id,
        "price_book_id": None,
    }
    resp = await client.post(
        f"/api/v1/projects/{project_id}/design-runs",
        json=payload,
        headers=headers,
    )
    assert resp.status_code in (200, 201), (
        f"Design run creation failed: HTTP {resp.status_code} "
        f"{resp.text[:500]}"
    )
    return resp.json()


async def _generate_single_export(
    client: httpx.AsyncClient,
    design_run_id: str,
    doc_code: str,
    headers: dict[str, str],
) -> dict[str, Any]:
    """Generate a single document synchronously POST /design-runs/{id}/exports/{doc_code}."""
    resp = await client.post(
        f"/api/v1/design-runs/{design_run_id}/exports/{doc_code}",
        headers=headers,
    )
    # Synchronous generation returns 200 on success
    assert resp.status_code == 200, (
        f"Single export generation failed: HTTP {resp.status_code} "
        f"{resp.text[:500]}"
    )
    return resp.json()


async def _list_exports(
    client: httpx.AsyncClient,
    design_run_id: str,
    headers: dict[str, str],
) -> list[dict[str, Any]]:
    """List all exports for a design run GET /design-runs/{id}/exports."""
    resp = await client.get(
        f"/api/v1/design-runs/{design_run_id}/exports",
        headers=headers,
    )
    assert resp.status_code == 200, (
        f"List exports failed: HTTP {resp.status_code} {resp.text[:300]}"
    )
    data = resp.json()
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        return data.get("exports", data.get("data", []))
    return []


async def _download_export(
    client: httpx.AsyncClient,
    export_id: str,
    headers: dict[str, str],
) -> httpx.Response:
    """Download an export by ID.

    Assumes the export download endpoint is GET /api/v1/exports/{export_id}/download.
    """
    resp = await client.get(
        f"/api/v1/exports/{export_id}/download",
        headers=headers,
    )
    return resp


def _unwrap_mapping_value(value: Any) -> Any:
    """Return a scalar from either raw mapping values or Property-like dicts."""
    if isinstance(value, dict):
        if value.get("_missing") is True:
            return None
        if "value" in value:
            return value["value"]
    return value


def _lookup_mapping_value(mapping: dict[str, Any], *paths: str) -> Any:
    """Look up a value across accepted current/legacy mapping paths."""
    for path in paths:
        current: Any = mapping
        found = True
        for part in path.split("."):
            if isinstance(current, dict) and part in current:
                current = current[part]
            else:
                found = False
                break
        if found:
            value = _unwrap_mapping_value(current)
            if value is not None:
                return value
    return None


def _assert_number(value: Any, expected: float, label: str) -> None:
    assert value is not None, f"{label} missing from brief mapping"
    try:
        actual = float(value)
    except (TypeError, ValueError) as exc:
        raise AssertionError(f"{label} is not numeric: {value!r}") from exc
    assert actual == expected, f"{label}={actual!r}, expected {expected!r}"


def _assert_golden_brief_mapping(mapping: dict[str, Any]) -> None:
    """Prove the live NLP output contains the fields needed for export lineage."""
    _assert_number(
        _lookup_mapping_value(mapping, "program.floor_count", "floor_count"),
        2,
        "floor_count",
    )
    _assert_number(
        _lookup_mapping_value(mapping, "program.bedroom_count", "bedroom_count"),
        3,
        "bedroom_count",
    )
    _assert_number(
        _lookup_mapping_value(mapping, "program.bathroom_count", "bathroom_count"),
        2,
        "bathroom_count",
    )
    _assert_number(
        _lookup_mapping_value(mapping, "site.land_area_sqw", "land_area_sqw"),
        50,
        "land_area_sqw",
    )
    _assert_number(
        _lookup_mapping_value(mapping, "program.budget_million_thb", "budget_million_thb", "budget.million_thb"),
        2.5,
        "budget_million_thb",
    )
    _assert_number(
        _lookup_mapping_value(mapping, "program.occupant_count", "occupant_count"),
        4,
        "occupant_count",
    )
    _assert_number(
        _lookup_mapping_value(mapping, "program.parking_count", "parking_count"),
        1,
        "parking_count",
    )
    orientation = _lookup_mapping_value(
        mapping, "site.front_orientation", "front_orientation"
    )
    assert orientation is not None, "front_orientation missing from brief mapping"
    assert "north" in str(orientation).lower(), (
        f"front_orientation={orientation!r}, expected north"
    )


def _assert_xlsx_package_opens(body: bytes) -> None:
    """XLSX is a ZIP package; verify it is openable, not just PK-prefixed bytes."""
    try:
        with zipfile.ZipFile(BytesIO(body)) as workbook_zip:
            names = set(workbook_zip.namelist())
            assert "[Content_Types].xml" in names, "XLSX missing [Content_Types].xml"
            assert "xl/workbook.xml" in names, "XLSX missing xl/workbook.xml"
            assert any(name.startswith("xl/worksheets/") for name in names), (
                "XLSX missing worksheet XML files"
            )
    except zipfile.BadZipFile as exc:
        raise AssertionError("Downloaded XLSX is not an openable ZIP package") from exc


# ── Tests ──────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_artifact_pipeline_xlsx_export() -> None:
    """End-to-end smoke test: register → login → project → brief → design-run → export → download → validate.

    This test validates that the deployed production pipeline can:
    1. Authenticate users (auth service working)
    2. Accept brief submissions (brief service working, RAG/citations available)
    3. Create a design run from the brief spec (generator pipeline working)
    4. Export to XLSX (exporter pipeline working)
    5. Deliver a downloadable file (storage/streaming working)

    The design run executes synchronously — POST /projects/{id}/design-runs
    returns the completed run directly, so no polling loop is needed.
    """
    async with httpx.AsyncClient(base_url=LIVE_API_URL, timeout=TIMEOUT_REGISTER_LOGIN) as client:
        # ── Step 1: Register ──────────────────────────────────────────────
        user_data: dict[str, Any] = await _register_user(client)
        user_id: str = user_data["id"]
        email: str = user_data["email"]
        assert user_id, f"Registration returned empty user ID. Response: {user_data}"

        # ── Step 2: Login ─────────────────────────────────────────────────
        token: str = await _login_user(client, email, "ArtifactTest!2026")
        headers: dict[str, str] = {"Authorization": f"Bearer {token}"}
        assert token, "Login returned empty access token."

    # ── Step 3: Create project ─────────────────────────────────────────────
    async with httpx.AsyncClient(base_url=LIVE_API_URL, timeout=TIMEOUT_REGISTER_LOGIN) as client:
        project_id: str = await _create_project(client, user_id, headers)
        assert project_id, f"Project creation returned empty ID."

    # ── Step 4: Submit brief turn ──────────────────────────────────────────
    async with httpx.AsyncClient(base_url=LIVE_API_URL, timeout=TIMEOUT_BRIEF) as client:
        brief_resp: dict[str, Any] = await _submit_brief_turn(client, project_id, headers)
        # Verify response has expected shape (mapping, mode, spec_id, etc.)
        mapping: dict[str, Any] = brief_resp.get("mapping", {})
        assert mapping, (
            f"Brief turn response missing 'mapping'. "
            f"Unstructured/empty response suggests brief pipeline failure. "
            f"Response keys: {list(brief_resp.keys())}"
        )
        _assert_golden_brief_mapping(mapping)
        mode: str = brief_resp.get("mode", "")
        assert mode, (
            f"Brief turn response missing 'mode'. "
            f"Response: {brief_resp}"
        )
        # Extract spec_id from the brief response or fetch from specs API
        spec_id: str | None = brief_resp.get("spec_id")
        if not spec_id:
            # Brief may return spec_id=None when spec generation is async.
            # Retry fetching specs with a short delay.
            import asyncio as _aio

            for _attempt in range(6):
                await _aio.sleep(2)
                specs_resp = await client.get(
                    f"/api/v1/projects/{project_id}/specs",
                    headers=headers,
                )
                if specs_resp.status_code != 200:
                    continue
                specs_body = specs_resp.json()
                specs_list: list[dict[str, Any]] = (
                    specs_body if isinstance(specs_body, list)
                    else specs_body.get("items", specs_body.get("data", []))
                )
                if specs_list:
                    spec_id = specs_list[0].get("id")
                    break
        assert spec_id, (
            f"Could not resolve spec_id after brief + retries. "
            f"Brief spec_id={brief_resp.get('spec_id')}, "
            f"spec_generated={brief_resp.get('spec_generated')}"
        )
        print(f"  [Artifact Smoke] Brief submitted, spec_id={spec_id}")

    # ── Step 5: Create and execute design run (synchronous) ────────────────
    async with httpx.AsyncClient(base_url=LIVE_API_URL, timeout=TIMEOUT_DESIGN_RUN) as client:
        design_run_resp: dict[str, Any] = await _create_design_run(
            client, project_id, spec_id, headers
        )
        design_run_id: str = design_run_resp.get("id", "")
        run_status: str = design_run_resp.get("status", "").lower()
        assert design_run_id, (
            f"Design run response missing 'id'. "
            f"Response: {design_run_resp}"
        )
        assert run_status == "completed", (
            f"Design run {design_run_id} has status '{run_status}', "
            f"expected 'completed'. Full response: {design_run_resp}"
        )
        result_summary: Any = design_run_resp.get("result_summary", {})
        print(f"  [Artifact Smoke] Design run {design_run_id} completed. "
              f"Result summary: {result_summary}")

    # ── Step 6: Generate XLSX export (synchronous single-document) ─────────
    # Use LOAD-SCHEDULE instead of OWNER-SUMMARY because OWNER-SUMMARY is a
    # PDF document. LOAD-SCHEDULE is an XLSX spreadsheet document.
    async with httpx.AsyncClient(base_url=LIVE_API_URL, timeout=TIMEOUT_BRIEF) as client:
        gen_result: dict[str, Any] = await _generate_single_export(
            client, design_run_id, "LOAD-SCHEDULE", headers
        )
        # The synchronous endpoint may return the export record or a status dict
        print(f"  [Artifact Smoke] Single export generation result keys: {list(gen_result.keys())}")

    # ── Step 7: List exports to find the export ID ─────────────────────────
    async with httpx.AsyncClient(base_url=LIVE_API_URL, timeout=TIMEOUT_REGISTER_LOGIN) as client:
        exports_list: list[dict[str, Any]] = await _list_exports(
            client, design_run_id, headers
        )
        assert exports_list, (
            f"No exports found for design run {design_run_id} after generation."
        )
        # Find the LOAD-SCHEDULE export (strict — no fallback)
        export_id: str = ""
        for exp in exports_list:
            doc_code: str = exp.get("doc_code", exp.get("document_code", "")).upper()
            if "LOAD-SCHEDULE" in doc_code:
                export_id = exp.get("id", "")
                break
        # No fallback — the LOAD-SCHEDULE export MUST be present.
        # If not found, the export generation failed for this document type.
        assert export_id, (
            f"LOAD-SCHEDULE export not found in exports list. "
            f"The requested document was not generated. "
            f"Available exports: {[e.get('doc_code', e.get('document_code', '')) for e in exports_list]}"
        )
        print(f"  [Artifact Smoke] Found export ID: {export_id}")

    # ── Step 8: Download the export ────────────────────────────────────────
    async with httpx.AsyncClient(base_url=LIVE_API_URL, timeout=TIMEOUT_DOWNLOAD) as client:
        download_resp: httpx.Response = await _download_export(client, export_id, headers)

    # ── Step 8: Validate download ──────────────────────────────────────────
    assert download_resp.status_code == 200, (
        f"Export download returned HTTP {download_resp.status_code}, expected 200. "
        f"Export ID: {export_id}. "
        f"Response: {download_resp.text[:300]}"
    )

    # Validate Content-Type — LOAD-SCHEDULE is an XLSX spreadsheet.
    # Only accept the official XLSX MIME type. Parse media type before ';' exactly.
    XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    content_type_raw: str = download_resp.headers.get("content-type", "")
    media_type: str = content_type_raw.split(";", 1)[0].strip().lower()
    assert media_type == XLSX_MIME, (
        f"Export download Content-Type media type is '{media_type}', "
        f"expected '{XLSX_MIME}'. Full header: '{content_type_raw}'. "
        f"Export ID: {export_id}"
    )

    # Validate XLSX binary signature — XLSX files are ZIP archives starting with "PK"
    body: bytes = download_resp.content
    assert len(body) > 0, (
        f"Export download returned empty body (0 bytes). "
        f"Export ID: {export_id}. "
        f"This suggests the file was not generated properly."
    )
    assert body[:2] == b"PK", (
        f"Export download does not start with ZIP magic bytes 'PK'. "
        f"First 4 bytes: {body[:4]!r}. "
        f"The file is not a valid XLSX (ZIP) archive. "
        f"Export ID: {export_id}"
    )
    _assert_xlsx_package_opens(body)

    # Validate Content-Disposition — must have "attachment" and a .xlsx filename
    content_disposition: str = download_resp.headers.get("content-disposition", "")
    assert "attachment" in content_disposition.lower(), (
        f"Export download Content-Disposition is '{content_disposition}', "
        f"expected 'attachment'. Export ID: {export_id}"
    )
    assert "filename=" in content_disposition, (
        f"Export download Content-Disposition lacks 'filename=' parameter. "
        f"Content-Disposition: '{content_disposition}'. Export ID: {export_id}"
    )
    # Parse filename robustly: split on ';' first, then extract filename value
    cd_params: list[str] = content_disposition.split(";")
    filename_value: str = ""
    for param in cd_params:
        param = param.strip()
        if param.lower().startswith("filename="):
            filename_value = param[len("filename="):].strip().strip('"')
            break
    assert filename_value, (
        f"Could not parse filename from Content-Disposition: '{content_disposition}'. "
        f"Export ID: {export_id}"
    )
    assert filename_value.lower().endswith(".xlsx"), (
        f"Export download filename is '{filename_value}', expected to end with '.xlsx'. "
        f"Export ID: {export_id}"
    )
    print(f"  [Artifact Smoke] Export {export_id}: "
          f"{len(body)} bytes downloaded, "
          f"Content-Type={content_type_raw}")
