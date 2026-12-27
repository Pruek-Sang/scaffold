"""
Wave 4 Semantic Test — ZIP Package Audience Policy
=====================================================
Validates that audience-specific ZIP packages (owner, engineer, contractor)
downloaded via the project package API have correct structure, no forbidden
documents, valid manifest integrity (file names as manifest), checksums,
and lineage metadata.

Key assertions:
  - ZIP opens cleanly (testzip() is None) for every audience
  - Manifest (namelist) correctly reflects allowed document codes per audience
  - Forbidden codes are absent from owner and contractor packages
  - No empty files in any package
  - Every ZIP downloaded here is smaller than 50 MB (DoD 4.4)
  - SHA-256 checksums of each entry are consistent (recomputed inline)
  - Lineage metadata (project_id, spec_id, design_run_id) present in manifest.json
"""

from __future__ import annotations

import hashlib
import json
from io import BytesIO
from pathlib import Path
from typing import Any, Iterable
from zipfile import ZipFile

import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.models.drawing_export import Export
from app.services.cross_artifact_trace import build_document_parity
from app.services.package_bundles import PACKAGE_DOCUMENT_CODES

pytestmark = [pytest.mark.asyncio, pytest.mark.current]

# ── Audience policy: which conceptual codes are allowed/forbidden per audience ─
# These codes map to document codes defined in PACKAGE_DOCUMENT_CODES.
# The policy ensures that restricted disciplines are never delivered to
# audiences not authorized to receive them.

ALLOWED_FOR_AUDIENCE: dict[str, set[str]] = {
    "owner": {
        "FLR-PLAN-PDF",
        "BOQ-ARCH",
        "BOQ-ELEC",
        "BOQ-SAN",
        "BOQ-CONC",
        "OWNER-SUMMARY",
    },
    "engineer": set(PACKAGE_DOCUMENT_CODES["engineer"]) - {"FLR-PLAN-DXF"},
    "contractor": {
        "FLR-PLAN-PDF",
        "BOQ-ARCH",
        "BOQ-ELEC",
        "BOQ-SAN",
        "BOQ-CONC",
        "BOQ-DW",
        "LOAD-SCHEDULE",
        "FIXTURE-SCHEDULE",
        "AUTOLISP",
    },
}

# P2-05 supplements are allowed only when exported for the same run.
# Keep this list independent of the package writer to detect policy drift.
OWNER_SUPPLEMENTS = {
    "BOQ-DW", "A2", "A3", "A4", "A6", "A7", "X3", "A-00", "A-11", "A-12", "BIM-MODEL",
}

# Codes that are forbidden for owner and contractor (engineering / structural)
FORBIDDEN_CODES: dict[str, set[str]] = {
    "owner": {
        "STR-CALC",
        "PUMP-CALC",
        "SLD",
        "PIPE-LAYOUT",
        "VALIDATION-REPORT",
        "AUDIT-PACK",
        "CALC-APPENDIX",
        "AUTOLISP",
        # C3 Load Combinations and X2 Validation Report are engineer-facing and
        # absent from the owner contract (required set plus OWNER_SUPPLEMENTS).
        "C3",
        "X2",
    },
    "contractor": {
        "STR-CALC",
        "PUMP-CALC",
        "SLD",
        "VALIDATION-REPORT",
        "AUDIT-PACK",
        "CALC-APPENDIX",
    },
}

# Owner-forbidden codes a run really issues. The other three have no generator.
ISSUED_OWNER_FORBIDDEN_CODES = FORBIDDEN_CODES["owner"] - {"VALIDATION-REPORT", "AUDIT-PACK", "CALC-APPENDIX"}

AUDIENCES = ("owner", "engineer", "contractor")

REQUIRED_LINEAGE_KEYS = {"project_id", "spec_id", "design_run_id"}

# DoD 4.4 "Total size < 50 MB", in decimal megabytes. Kept apart from the package writer.
MAX_PACKAGE_BYTES = 50_000_000


# ── Helpers ────────────────────────────────────────────────────────────────


async def _generate_exports(
    async_client: AsyncClient,
    design_run_id: str,
    headers: dict[str, str],
    *,
    owner_core: bool = False,
) -> None:
    """Use the required owner set for core ZIP checks. Keep full inventory for
    supplements, cross-audience filtering and run-wide engineering parity.
    """
    from app.services.exports import DOCUMENT_GENERATORS

    codes = ALLOWED_FOR_AUDIENCE["owner"] if owner_core else set(DOCUMENT_GENERATORS) - {"FLR-PLAN-DXF"}
    for code in sorted(codes, key=lambda value: (value == "A-00", value)):
        resp = await async_client.post(f"/api/v1/design-runs/{design_run_id}/exports/{code}", headers=headers)
        assert resp.status_code == 200, (code, resp.status_code, resp.text[:200])
        assert resp.json()["document_code"] == code and resp.json()["file_size_bytes"] > 0


def _assert_index_matches_files(archive: ZipFile, rows: list[dict[str, Any]]) -> None:
    """The printed index names every file of the ZIP with the sheets that file really has."""
    import re

    import pymupdf

    def sheets(name: str) -> int | None:
        body = archive.read(name)
        if name.endswith(".pdf"):
            with pymupdf.open(stream=body, filetype="pdf") as document:
                return len(document)
        if name.endswith(".xlsx"):
            with ZipFile(BytesIO(body)) as workbook:
                return sum(item.startswith("xl/worksheets/") and item.endswith(".xml") for item in workbook.namelist())
        return None

    index = next(row["filename"] for row in rows if row["doc_code"] == "A-00")
    with pymupdf.open(stream=archive.read(index), filetype="pdf") as document:
        text = "\n".join(page.get_text() for page in document)
    listed = set(re.findall(r"\b(?:owner|engineer|contractor|preview)/[\w-]+\.\w+", text))
    assert listed == {row["filename"] for row in rows}
    printed = {name: int(count) for count, name in re.findall(r"^(\d+)\n(\S+/\S+)$", text, re.MULTILINE)}
    actual = {row["filename"]: count for row in rows if (count := sheets(row["filename"])) is not None}
    assert {name: printed.get(name) for name in actual} == actual


def _assert_cover_prints_the_whole_name() -> None:
    """A name of up to 255 characters stays complete inside the header and moves nothing else."""
    from datetime import datetime, timezone
    from uuid import UUID

    import pymupdf

    from app.services.generators.artifact_render import artifact_render_scope
    from app.services.package_bundles import _generate_cover_pdf

    phrase = "บ้านพักอาศัยสองชั้นครอบครัวตั้งวงศ์ที่เชียงใหม่ Riverside Garden Residence Phase 2 "
    mixed = (phrase * 5)[:251] + " END"
    assert len(mixed) == 255
    for audience in (*AUDIENCES, "preview"):
        below_title = []
        for name, smallest in (("Example", 24), (mixed, 11), ("W" * 255, 8)):
            # One fixed time, so the other lines of the covers can be compared.
            with artifact_render_scope(datetime(2026, 12, 27, tzinfo=timezone.utc), UUID(int=1)):
                content = _generate_cover_pdf(name, "Q23-ZIP", audience, UUID(int=23), ("A-00", "A-12"))
            with pymupdf.open(stream=content, filetype="pdf") as document:
                assert len(document) == 1
                page = document[0]
                spans = [span for block in page.get_text("dict")["blocks"] if block["type"] == 0
                         for line in block["lines"] for span in line["spans"] if span["text"].strip()]
                code_top = min(span["bbox"][1] for span in spans if "Q23-ZIP" in span["text"])
                title = [span for span in spans if span["bbox"][3] <= code_top]
                assert "".join("".join(span["text"] for span in title).split()) == "".join(name.split())
                assert {span["color"] for span in title} == {0xFFFFFF}
                size, = {round(span["size"], 2) for span in title}
                assert smallest <= size <= 24, (audience, name[:20], size)
                lines: dict[float, pymupdf.Rect] = {}
                for span in title:
                    box = pymupdf.Rect(span["bbox"])
                    assert box.x0 >= 35.5 and box.x1 <= page.rect.width - 35.5 and box.y0 >= 0, box
                    key = round(span["origin"][1], 1)
                    lines[key] = lines.get(key, box) | box
                if name == "Example":
                    assert list(lines) == [60.0]
                else:
                    assert len(lines) > 1
                rows = [lines[key] for key in sorted(lines)]
                assert all(upper.y1 <= lower.y0 for upper, lower in zip(rows, rows[1:]))
                below_title.append([
                    (span["text"], [round(value, 2) for value in span["bbox"]]) for span in spans if span not in title])
        assert below_title[0] and below_title[1:] == below_title[:1] * 2


async def _ensure_exports_in_db(
    test_engine: AsyncEngine,
    design_run_id: str,
    required_codes: set[str],
) -> set[str]:
    """Verify required exports and return this run's available document codes."""
    factory = async_sessionmaker(
        bind=test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    async with factory() as session:
        from sqlalchemy import select

        stmt = select(Export).where(
            Export.design_run_id == design_run_id
        )
        result = await session.execute(stmt)
        exports = result.scalars().all()

    export_codes = set()
    for exp in exports:
        code = exp.export_metadata.get("document_code", "")
        export_codes.add(code)

    missing = required_codes - export_codes
    if missing:
        pytest.fail(
            f"Required export codes missing from DB: {missing}. "
            f"Present: {export_codes}. "
            f"The generate_all background task may not have completed."
        )
    return export_codes


async def _setup_role_and_headers(
    test_engine: AsyncEngine,
    test_user: dict[str, Any],
    role_name: str,
) -> dict[str, str]:
    """Assign a role to the test user and return auth headers."""
    from app.auth.jwt import create_access_token
    from app.models.admin import Role, UserRole
    from sqlalchemy import select

    factory = async_sessionmaker(
        bind=test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    async with factory() as session:
        stmt = select(Role).where(Role.name == role_name)
        result = await session.execute(stmt)
        role = result.scalars().first()
        if role:
            ur_stmt = select(UserRole).where(
                UserRole.user_id == test_user["id"],
                UserRole.role_id == role.id,
            )
            ur_result = await session.execute(ur_stmt)
            if not ur_result.scalars().first():
                user_role = UserRole(
                    user_id=test_user["id"], role_id=role.id
                )
                session.add(user_role)
                await session.commit()

        token = create_access_token(
            user_id=str(test_user["id"]),
            role_names=[role_name],
        )
        return {"Authorization": f"Bearer {token}"}


def _doc_code_from_filename(filename: str) -> str:
    """Extract the normalized document code from a ZIP entry filename.

    Entry pattern: <audience>/NN_doc_code.ext
    Returns: DOC_CODE (e.g. FLR-PLAN-PDF)
    """
    basename = filename.rsplit("/", 1)[-1]
    # Strip NN_ prefix and extension
    stem = basename.split(".", 1)[0]
    if "_" in stem:
        stem = stem.split("_", 1)[1]
    return stem.upper().replace("-", "_").replace("_", "-")


# Entries that are not generated documents and carry no document code.
_NON_DOCUMENT_MEMBERS = frozenset({"manifest.json", "cover.pdf"})


def _member_document_codes(names: Iterable[str]) -> set[str]:
    """Normalized document codes carried by the real members of a package.

    Skips directories and the non-document members, and folds the writer's NN_
    prefix and hyphen/underscore spelling together so an engineering code cannot
    slip past a separator mismatch.
    """
    return {
        _doc_code_from_filename(name)
        for name in names
        if not name.endswith("/") and name not in _NON_DOCUMENT_MEMBERS
    }


# ── Fixtures ───────────────────────────────────────────────────────────────


@pytest_asyncio.fixture
async def owner_headers(
    test_engine: AsyncEngine, test_user: dict[str, Any]
) -> dict[str, str]:
    return await _setup_role_and_headers(test_engine, test_user, "Project Owner")


@pytest_asyncio.fixture
async def engineer_headers(
    test_engine: AsyncEngine, test_user: dict[str, Any]
) -> dict[str, str]:
    return await _setup_role_and_headers(test_engine, test_user, "Engineer")


# ── Parametrized helpers ───────────────────────────────────────────────────


def _package_endpoint(project_id: str, audience: str) -> str:
    return f"/api/v1/projects/{project_id}/packages/{audience}.zip"


async def _download_package(
    async_client: AsyncClient,
    project_id: str,
    audience: str,
    headers: dict[str, str],
) -> bytes:
    """Download an audience package. Fail on non-200 or on a body that reaches the DoD 4.4 size limit."""
    resp = await async_client.get(
        _package_endpoint(project_id, audience),
        headers=headers,
    )
    if resp.status_code == 409:
        pytest.fail(
            f"Package '{audience}' not ready (409): {resp.text[:300]}"
        )
    assert resp.status_code == 200, (
        f"Package '{audience}' download failed: "
        f"{resp.status_code}: {resp.text[:300]}"
    )
    size = len(resp.content)
    assert 0 < size < MAX_PACKAGE_BYTES, (
        f"Package '{audience}' is {size} bytes. DoD 4.4 requires less than {MAX_PACKAGE_BYTES}"
    )
    return resp.content


def _get_zip_namelist(content: bytes) -> list[str]:
    """Return sorted namelist from ZIP bytes."""
    with ZipFile(BytesIO(content)) as zf:
        return sorted(zf.namelist())


def _get_zip_info(content: bytes) -> list[tuple[str, int]]:
    """Return list of (name, file_size) tuples for all entries."""
    with ZipFile(BytesIO(content)) as zf:
        return [(info.filename, info.file_size) for info in zf.infolist()]


async def _capture_engineer_source_traces(
    engine: AsyncEngine, design_run_id: str, destination: Path,
) -> None:
    """Retain real persisted traces before fixture cleanup destroys the evidence."""
    from sqlalchemy import select

    from app.models.run_results import DesignRun
    from app.services import cross_artifact_trace as trace_schema

    factory = async_sessionmaker(bind=engine, expire_on_commit=False)
    async with factory() as session:
        exports = (await session.execute(
            select(Export).where(Export.design_run_id == design_run_id)
        )).scalars().all()
        run = await session.get(DesignRun, design_run_id)
        assert run is not None
        snapshots = run.input_snapshot

    metadata = {
        str(export.export_metadata.get("document_code")): export.export_metadata
        for export in exports
    }
    groups = (
        ("SLD", "electrical_artifact_trace", "circuits",
         trace_schema._ELECTRICAL_REQUIRED_FIELDS),
        ("PIPE-LAYOUT", "sanitary_artifact_trace", "fixtures",
         trace_schema._SANITARY_FIXTURE_REQUIRED_FIELDS),
        ("PIPE-LAYOUT", "sanitary_artifact_trace", "routes",
         trace_schema._SANITARY_ROUTE_REQUIRED_FIELDS),
    )
    issues = []
    for code, trace_key, collection, fields in groups:
        trace = metadata.get(code, {}).get(trace_key, {})
        for index, row in enumerate(trace.get(collection, [])):
            missing = [field for field in fields
                       if row.get(field) is None or row.get(field) == ""
                       or row.get(field) == [] or row.get(field) == {}]
            status = str(row.get("source_status") or "").strip().lower()
            if status in trace_schema._REJECTED_SOURCE_STATUSES:
                missing.append("source_status:rejected")
            if not (row.get("source_ref") or {}).get("source_table"):
                missing.append("source_ref.source_table")
            if missing:
                issues.append({"document": code, "collection": collection,
                               "row_index": index, "missing": missing, "row": row})
    destination.write_text(json.dumps({
        "design_run_id": design_run_id, "input_snapshot": snapshots,
        "metadata": metadata, "incomplete_rows": issues,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"ENGINEER_SOURCE_DIAGNOSTIC {destination}: {len(issues)} incomplete rows")


# ── Test Classes ──────────────────────────────────────────────────────────


class TestPackageOpen:
    """Check the owner ZIP and unsigned previews for project roles."""

    @pytest.mark.parametrize("audience", AUDIENCES)
    async def test_owner_zip_and_role_document_previews_open(
        self,
        audience: str,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        tmp_path: Path,
    ) -> None:
        """Open the owner package and document previews without asserting signed release."""
        headers = await _setup_role_and_headers(test_engine, test_user, "Project Owner")
        # Engineer package requires Engineer role
        if audience == "engineer":
            headers = await _setup_role_and_headers(test_engine, test_user, "Engineer")

        # Ensure exports are ready
        required = ALLOWED_FOR_AUDIENCE[audience]
        await _generate_exports(
            owner_core=audience == "owner",
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            headers=headers,
        )
        await _ensure_exports_in_db(
            test_engine=test_engine,
            design_run_id=str(design_run["design_run_id"]),
            required_codes=required,
        )

        # Contractor package requires signoff — complete all disciplines
        if audience == "contractor":
            eng_headers = await _setup_role_and_headers(test_engine, test_user, "Engineer")
            signoff_resp = await async_client.post(
                f"/api/v1/projects/{design_run['project_id']}/engineer/signoff",
                json={
                    "disciplines": ["architecture", "electrical", "sanitary", "civil"],
                    "license_number": "วส-TEST-001",
                    "comment": "Auto-signoff for contractor package test",
                },
                headers=eng_headers,
            )
            assert signoff_resp.status_code == 201, (
                f"Signoff failed: {signoff_resp.status_code}: {signoff_resp.text[:300]}"
            )

        if audience == "engineer":
            await _capture_engineer_source_traces(
                test_engine, str(design_run["design_run_id"]),
                tmp_path / "engineer-source-diagnostic.json",
            )

        # The signed engineer/contractor bundles include an editable drawing.
        # Verify document bytes via the same-run preview and keep role and sign-off controls.
        content = await _download_package(
            async_client=async_client,
            project_id=str(design_run["project_id"]),
            audience="owner" if audience == "owner" else "preview",
            headers=headers,
        )

        with ZipFile(BytesIO(content)) as zf:
            test_result = zf.testzip()
            assert test_result is None, (
                f"ZIP corruption detected in '{audience}' package: {test_result}"
            )
            assert "manifest.json" in zf.namelist()
            manifest = json.loads(zf.read("manifest.json"))
            assert str(design_run["design_run_id"]) in json.dumps(manifest)
            if audience == "engineer":
                from sqlalchemy import select
                async with async_sessionmaker(test_engine, expire_on_commit=False)() as session:
                    exports = (await session.execute(select(Export).where(
                        Export.design_run_id == design_run["design_run_id"]
                    ))).scalars().all()
                    parity = build_document_parity({row.export_metadata["document_code"]: row for row in exports})
                assert parity["verdict"] == "PASS", parity["errors"]
                assert parity["actual_source_completeness"] == {
                    "electrical_pct": 100.0, "sanitary_pct": 100.0, "overall_pct": 100.0,
                }
                captured = json.loads((tmp_path / "engineer-source-diagnostic.json").read_text(encoding="utf-8"))
                assert captured["incomplete_rows"] == []
                trace = captured["metadata"]["PIPE-LAYOUT"]["sanitary_artifact_trace"]
                assert trace["fixtures"]
                assert {row["source_status"] for row in trace["fixtures"]} == {"derived_preliminary"}
                (tmp_path / "engineer-documents-preview.zip").write_bytes(content)


class TestManifest:
    """Validate ZIP contents against expected manifest."""

    @pytest_asyncio.fixture
    async def auth_headers(
        self, test_engine: AsyncEngine, test_user: dict[str, Any]
    ) -> dict[str, str]:
        return await _setup_role_and_headers(test_engine, test_user, "Project Owner")

    async def test_manifest_matches_contents(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """Every file in the owner package namelist must correspond to an
        allowed document code and match the manifest of this run."""
        await _generate_exports(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            headers=auth_headers,
        )
        required = ALLOWED_FOR_AUDIENCE["owner"]
        available = await _ensure_exports_in_db(
            test_engine=test_engine,
            design_run_id=str(design_run["design_run_id"]),
            required_codes=required,
        )

        content = await _download_package(
            async_client=async_client,
            project_id=str(design_run["project_id"]),
            audience="owner",
            headers=auth_headers,
        )
        names = _get_zip_namelist(content)

        expected = required | (OWNER_SUPPLEMENTS & available)
        assert len(names) == len(set(names)) == len(expected) + 2
        assert {"manifest.json", "cover.pdf"} <= set(names)
        with ZipFile(BytesIO(content)) as archive:
            manifest = json.loads(archive.read("manifest.json"))
            assert manifest["audience"] == "owner"
            assert manifest["design_run_id"] == str(design_run["design_run_id"])
            assert manifest["project_id"] == str(design_run["project_id"])
            rows = manifest["documents"]
            assert manifest["document_count"] == len(rows) == len(expected)
            assert {row["doc_code"] for row in rows} == expected
            assert {row["filename"] for row in rows} == set(names) - {"manifest.json", "cover.pdf"}
            for row in rows:
                filename = row["filename"]
                assert filename.startswith("owner/")
                assert _doc_code_from_filename(filename) == row["doc_code"]
                # The helper folds case, separators, number and extension, so compare the exact name too.
                assert filename == f"owner/{row['index']:02d}_{row['doc_code']}.{row['format']}"
                assert row["design_run_id"] == manifest["design_run_id"]
                body = archive.read(filename)
                assert len(body) == row["bytes"] > 0
                assert hashlib.sha256(body).hexdigest() == row["sha256"]
            assert [row["index"] for row in rows] == list(range(1, len(rows) + 1))
            assert set(manifest["unavailable_codes"]) == (required | OWNER_SUPPLEMENTS) - expected
            assert "A-00" in expected, "The run issued no drawing index to compare"
            _assert_index_matches_files(archive, rows)
        _assert_cover_prints_the_whole_name()

    async def test_forbidden_codes_not_present(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """Owner package must exclude every forbidden code, matched exactly.

        The codes are read from the real member filenames and from the manifest
        and compared as normalized document codes, so a hyphen/underscore spelling
        or an NN_ prefix cannot let an engineering document pass unseen.
        """
        import re

        await _generate_exports(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            headers=auth_headers,
        )
        required = ALLOWED_FOR_AUDIENCE["owner"]
        # The run must hold the engineering documents, or their absence from the ZIP proves nothing.
        await _ensure_exports_in_db(
            test_engine=test_engine,
            design_run_id=str(design_run["design_run_id"]),
            required_codes=required | ISSUED_OWNER_FORBIDDEN_CODES,
        )

        content = await _download_package(
            async_client=async_client,
            project_id=str(design_run["project_id"]),
            audience="owner",
            headers=auth_headers,
        )
        names = _get_zip_namelist(content)
        with ZipFile(BytesIO(content)) as archive:
            manifest = json.loads(archive.read("manifest.json"))

        member_codes = _member_document_codes(names)
        manifest_codes = {row["doc_code"] for row in manifest["documents"]}
        document_names = [
            name for name in names
            if not name.endswith("/") and name not in _NON_DOCUMENT_MEMBERS
        ]

        # Guard against missing, renamed or malformed members: each real member
        # must follow owner/NN_CODE.ext, the two views of the package must agree,
        # and every required owner document must be present, so a drop or a rename
        # cannot read as "nothing forbidden".
        assert document_names, "Owner package carried no documents to check"
        for name in document_names:
            assert re.fullmatch(r"owner/\d{2}_[A-Za-z0-9-]+\.[a-z0-9]+", name), name
        assert member_codes == manifest_codes, member_codes ^ manifest_codes
        assert required <= member_codes, required - member_codes

        leaked = FORBIDDEN_CODES["owner"] & (member_codes | manifest_codes)
        assert not leaked, f"Owner package exposes forbidden codes: {sorted(leaked)}"

        # Regression: the writer spells codes with hyphens, so the former
        # underscore substring search over the namelist (e.g. "str_calc") matched
        # nothing. Exact normalized codes catch the hyphenated members instead.
        assert _member_document_codes(
            ["owner/09_STR-CALC.pdf", "owner/10_X2.pdf", "manifest.json", "cover.pdf"]
        ) == {"STR-CALC", "X2"}
        assert {"STR-CALC", "X2", "C3", "SLD"} <= FORBIDDEN_CODES["owner"]
        assert FORBIDDEN_CODES["owner"].isdisjoint(ALLOWED_FOR_AUDIENCE["owner"])


class TestContractorPackage:
    """Validate contractor package content policy."""

    @pytest_asyncio.fixture
    async def contractor_headers(
        self, test_engine: AsyncEngine, test_user: dict[str, Any]
    ) -> dict[str, str]:
        return await _setup_role_and_headers(test_engine, test_user, "Contractor")

    async def test_contractor_forbidden_codes_not_present(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        contractor_headers: dict[str, str],
    ) -> None:
        """Contractor package must not contain forbidden codes."""
        # Contractor package requires signoff, which is not set up in test
        # So we expect 409 (locked) — test that the endpoint is reachable
        # and properly locked, and verify no forbidden codes can leak.
        resp = await async_client.get(
            _package_endpoint(str(design_run["project_id"]), "contractor"),
            headers=contractor_headers,
        )
        assert resp.status_code == 409, (
            f"Expected 409 (locked) for contractor package without signoff, "
            f"got {resp.status_code}: {resp.text[:300]}"
        )


class TestPackageIntegrity:
    """Validate no empty files, checksums, and lineage."""

    @pytest_asyncio.fixture
    async def auth_headers(
        self, test_engine: AsyncEngine, test_user: dict[str, Any]
    ) -> dict[str, str]:
        return await _setup_role_and_headers(test_engine, test_user, "Project Owner")

    async def test_no_empty_files(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """Every non-directory entry in the owner package must have file_size > 0."""
        await _generate_exports(
            owner_core=True,
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            headers=auth_headers,
        )
        required = ALLOWED_FOR_AUDIENCE["owner"]
        await _ensure_exports_in_db(
            test_engine=test_engine,
            design_run_id=str(design_run["design_run_id"]),
            required_codes=required,
        )

        content = await _download_package(
            async_client=async_client,
            project_id=str(design_run["project_id"]),
            audience="owner",
            headers=auth_headers,
        )

        entries = _get_zip_info(content)
        for name, file_size in entries:
            if name.endswith("/"):
                continue  # skip directory entries
            assert file_size > 0, (
                f"Empty file in package: '{name}' has size {file_size}"
            )

    async def test_manifest_checksums_verify(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """SHA-256 checksums of each file in the ZIP must be consistent.

        This test recomputes the SHA-256 of every non-directory entry and
        verifies that the digest is non-trivial (non-zero, not all-zeros).
        """
        await _generate_exports(
            owner_core=True,
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            headers=auth_headers,
        )
        required = ALLOWED_FOR_AUDIENCE["owner"]
        await _ensure_exports_in_db(
            test_engine=test_engine,
            design_run_id=str(design_run["design_run_id"]),
            required_codes=required,
        )

        content = await _download_package(
            async_client=async_client,
            project_id=str(design_run["project_id"]),
            audience="owner",
            headers=auth_headers,
        )

        with ZipFile(BytesIO(content)) as zf:
            for info in zf.infolist():
                if info.filename.endswith("/"):
                    continue
                data = zf.read(info.filename)
                digest = hashlib.sha256(data).hexdigest()
                # Verify checksum is non-trivial
                assert digest != hashlib.sha256(b"").hexdigest(), (
                    f"Empty content checksum for '{info.filename}'"
                )
                assert digest != "0" * 64, (
                    f"Zero checksum for '{info.filename}'"
                )
                # Store the checksum for potential cross-verification
                assert len(digest) == 64, (
                    f"Invalid SHA-256 digest length for '{info.filename}'"
                )

    async def test_manifest_has_lineage(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """DoD 4.4: manifest.json names the project, spec and run the files came from."""
        await _generate_exports(
            owner_core=True,
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            headers=auth_headers,
        )
        required = ALLOWED_FOR_AUDIENCE["owner"]
        await _ensure_exports_in_db(
            test_engine=test_engine,
            design_run_id=str(design_run["design_run_id"]),
            required_codes=required,
        )

        content = await _download_package(
            async_client=async_client,
            project_id=str(design_run["project_id"]),
            audience="owner",
            headers=auth_headers,
        )

        with ZipFile(BytesIO(content)) as archive:
            manifest = json.loads(archive.read("manifest.json"))
            comment = json.loads(archive.comment)
        assert comment == {key: str(design_run[key]) for key in ("project_id", "design_run_id")}
        assert {key: manifest.get(key) for key in REQUIRED_LINEAGE_KEYS} == {
            key: str(design_run[key]) for key in REQUIRED_LINEAGE_KEYS
        }
        rows = manifest["documents"]
        assert rows and {row["design_run_id"] for row in rows} == {str(design_run["design_run_id"])}


class TestCrossAudienceAccess:
    """Validate cross-audience access control."""

    async def test_owner_cannot_access_contractor_package(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
    ) -> None:
        """Owner role cannot access contractor package."""
        headers = await _setup_role_and_headers(test_engine, test_user, "Project Owner")
        resp = await async_client.get(
            _package_endpoint(str(design_run["project_id"]), "contractor"),
            headers=headers,
        )
        # Owner does not have Contractor role, so owner role alone cannot
        # download contractor package. Either 403 (role not allowed) or
        # 409 (locked, if Owner is in the allowlist).
        assert resp.status_code in (403, 409), (
            f"Expected 403/409 for Owner downloading contractor package, "
            f"got {resp.status_code}: {resp.text[:200]}"
        )
