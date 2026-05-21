"""API-driven scenario runner for golden and live-adjacent tests."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from httpx import AsyncClient

from tests.fixtures.loader import Scenario
from tests.helpers.lineage import LineageBuilder, LineageRecord


@dataclass(frozen=True)
class ScenarioRunResult:
    """IDs and response payloads produced by one scenario run."""

    scenario_id: str
    lineage: LineageRecord
    brief_response: dict[str, Any]
    design_run_response: dict[str, Any]
    export_response: dict[str, Any] | None


@dataclass(frozen=True)
class ScenarioExportsResult:
    """Export results for a set of document codes produced by one scenario run."""

    scenario_id: str
    lineage: LineageRecord
    brief_response: dict[str, Any]
    design_run_response: dict[str, Any]
    exports: dict[str, dict[str, Any]] = field(default_factory=dict)


async def run_scenario_end_to_end(
    *,
    client: AsyncClient,
    scenario: Scenario,
    project_id: str,
    headers: dict[str, str],
    export_code: str | None = "OWNER-SUMMARY",
) -> ScenarioRunResult:
    """Run brief, design-run, and optional export calls for one scenario."""

    lineage = LineageBuilder()
    brief_response = await client.post(
        f"/api/v1/brief/projects/{project_id}/turns",
        json={"message": scenario.brief_en},
        headers=headers,
    )
    assert brief_response.status_code == 200, brief_response.text[:500]
    brief_body = brief_response.json()
    lineage.capture_brief_response(brief_body, project_id=project_id)

    design_run_response = await client.post(
        f"/api/v1/projects/{project_id}/design-runs",
        json={"spec_id": lineage.record.spec_id},
        headers=headers,
    )
    assert design_run_response.status_code in (200, 201), design_run_response.text[:500]
    design_run_body = design_run_response.json()
    lineage.capture_design_run(design_run_body)

    export_body: dict[str, Any] | None = None
    if export_code is not None:
        export_response = await client.post(
            f"/api/v1/design-runs/{lineage.record.design_run_id}/exports/{export_code}",
            headers=headers,
        )
        assert export_response.status_code in (200, 201), export_response.text[:500]
        export_body = export_response.json()
        lineage.capture_export(export_body)

    return ScenarioRunResult(
        scenario_id=scenario.id,
        lineage=lineage.record,
        brief_response=brief_body,
        design_run_response=design_run_body,
        export_response=export_body,
    )


async def run_scenario_exports(
    *,
    client: AsyncClient,
    scenario: Scenario,
    project_id: str,
    headers: dict[str, str],
    export_codes: tuple[str, ...] = ("OWNER-SUMMARY",),
) -> ScenarioExportsResult:
    """Run brief, design-run, and create ALL exports for a scenario's document codes.

    Creates each export via POST and captures the returned export metadata
    (id, status). Does NOT download actual file bytes — use
    download_and_validate_exports() for that.

    Returns a ScenarioExportsResult with export metadata for each document code.
    """
    lineage = LineageBuilder()
    brief_response = await client.post(
        f"/api/v1/brief/projects/{project_id}/turns",
        json={"message": scenario.brief_en},
        headers=headers,
    )
    assert brief_response.status_code == 200, brief_response.text[:500]
    brief_body = brief_response.json()
    lineage.capture_brief_response(brief_body, project_id=project_id)

    design_run_response = await client.post(
        f"/api/v1/projects/{project_id}/design-runs",
        json={"spec_id": lineage.record.spec_id},
        headers=headers,
    )
    assert design_run_response.status_code in (200, 201), design_run_response.text[:500]
    design_run_body = design_run_response.json()
    lineage.capture_design_run(design_run_body)

    exports: dict[str, dict[str, Any]] = {}
    for code in export_codes:
        export_response = await client.post(
            f"/api/v1/design-runs/{lineage.record.design_run_id}/exports/{code}",
            headers=headers,
        )
        if export_response.status_code not in (200, 201):
            exports[code] = {"status": "error", "status_code": export_response.status_code}
            continue
        export_body = export_response.json()
        lineage.capture_export(export_body)
        exports[code] = {
            "status": "ok",
            "status_code": export_response.status_code,
            "id": str(export_body.get("id") or export_body.get("export_id", "")),
            "body": export_body,
        }

    return ScenarioExportsResult(
        scenario_id=scenario.id,
        lineage=lineage.record,
        brief_response=brief_body,
        design_run_response=design_run_body,
        exports=exports,
    )


# ── File-open proof helpers ──────────────────────────────────────────────


def assert_pdf_magic(data: bytes) -> None:
    """Assert that bytes start with PDF magic bytes (%PDF)."""
    assert data[:4] == b"%PDF", (
        f"Expected PDF magic bytes b'%PDF' at offset 0, got {data[:8]!r}"
    )


def assert_xlsx_magic(data: bytes) -> None:
    """Assert that bytes start with PK ZIP header (XLSX is a ZIP)."""
    assert data[:2] == b"PK", (
        f"Expected PK ZIP header at offset 0, got {data[:4]!r}"
    )


def assert_dxf_header(data: bytes) -> None:
    """Assert that bytes contain DXF section markers or AC1024 header."""
    first_256 = data[:256].decode("utf-8", errors="replace")
    has_ac1024 = "AC1024" in first_256 or "AC10" in first_256
    has_section = "SECTION" in first_256
    assert has_ac1024 or has_section, (
        f"Expected DXF AC1024 header or SECTION marker in first 256 bytes, "
        f"got: {first_256[:100]!r}"
    )


def assert_zip_opens(data: bytes) -> list[str]:
    """Assert that bytes are a valid ZIP archive; return namelist."""
    import io
    import zipfile

    with zipfile.ZipFile(io.BytesIO(data), mode="r") as zf:
        assert zf.testzip() is None, (
            "ZIP archive is corrupt (testzip returned non-None)"
        )
        return zf.namelist()


async def download_and_validate_exports(
    *,
    client: AsyncClient,
    headers: dict[str, str],
    exports_result: ScenarioExportsResult,
) -> dict[str, bytes]:
    """Download actual file bytes for each successfully created export.

    Takes a ScenarioExportsResult (from run_scenario_exports), downloads each
    export via GET /api/v1/exports/{id}/download, validates it has content,
    and returns a dict mapping document code -> downloaded bytes.

    The caller can then apply file-open proof helpers like assert_pdf_magic(),
    assert_xlsx_magic(), assert_dxf_header(), or assert_zip_opens() on the
    returned bytes.
    """
    downloaded: dict[str, bytes] = {}
    for code, export_info in exports_result.exports.items():
        if export_info.get("status") != "ok":
            continue
        export_id = export_info.get("id")
        if not export_id:
            continue
        download_response = await client.get(
            f"/api/v1/exports/{export_id}/download",
            headers=headers,
        )
        assert download_response.status_code == 200, (
            f"Download {code} (id={export_id}) failed: "
            f"{download_response.status_code} {download_response.text[:200]}"
        )
        data = download_response.content
        assert len(data) > 0, f"Downloaded {code} bytes are empty"
        downloaded[code] = data
    return downloaded
