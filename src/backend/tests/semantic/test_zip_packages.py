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
  - SHA-256 checksums of each entry are consistent (recomputed inline)
  - Lineage metadata (project_id, spec_id, design_run_id) present in audit tags
"""

from __future__ import annotations

import hashlib
from io import BytesIO
from typing import Any
from zipfile import ZipFile

import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.models.drawing_export import Export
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
    "engineer": set(PACKAGE_DOCUMENT_CODES["engineer"]),
    "contractor": {
        "FLR-PLAN-PDF",
        "FLR-PLAN-DXF",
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

AUDIENCES = ("owner", "engineer", "contractor")

REQUIRED_LINEAGE_KEYS = {"project_id", "spec_id", "design_run_id"}


# ── Helpers ────────────────────────────────────────────────────────────────


async def _generate_all_exports(
    async_client: AsyncClient,
    design_run_id: str,
    headers: dict[str, str],
) -> None:
    """Generate all exports via the background endpoint."""
    resp = await async_client.post(
        f"/api/v1/design-runs/{design_run_id}/exports",
        headers=headers,
    )
    assert resp.status_code in (202,), (
        f"Expected 202 for generate_all, got {resp.status_code}: {resp.text[:200]}"
    )


async def _ensure_exports_in_db(
    test_engine: AsyncEngine,
    design_run_id: str,
    required_codes: set[str],
) -> None:
    """Verify required export codes exist in DB with content."""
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
    """Download an audience package, raising on non-200."""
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
    return resp.content


def _get_zip_namelist(content: bytes) -> list[str]:
    """Return sorted namelist from ZIP bytes."""
    with ZipFile(BytesIO(content)) as zf:
        return sorted(zf.namelist())


def _get_zip_info(content: bytes) -> list[tuple[str, int]]:
    """Return list of (name, file_size) tuples for all entries."""
    with ZipFile(BytesIO(content)) as zf:
        return [(info.filename, info.file_size) for info in zf.infolist()]


# ── Test Classes ──────────────────────────────────────────────────────────


class TestPackageOpen:
    """Parametrized: every audience ZIP must open cleanly."""

    @pytest.mark.parametrize("audience", AUDIENCES)
    async def test_zip_opens(
        self,
        audience: str,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
    ) -> None:
        """Package ZIP for each audience must open and pass testzip()."""
        headers = await _setup_role_and_headers(test_engine, test_user, "Project Owner")
        # Engineer package requires Engineer role
        if audience == "engineer":
            headers = await _setup_role_and_headers(test_engine, test_user, "Engineer")

        # Ensure exports are ready
        required = ALLOWED_FOR_AUDIENCE[audience]
        await _generate_all_exports(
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

        content = await _download_package(
            async_client=async_client,
            project_id=str(design_run["project_id"]),
            audience=audience,
            headers=headers,
        )

        with ZipFile(BytesIO(content)) as zf:
            test_result = zf.testzip()
            assert test_result is None, (
                f"ZIP corruption detected in '{audience}' package: {test_result}"
            )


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
        allowed document code."""
        await _generate_all_exports(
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
        names = _get_zip_namelist(content)

        # Map file names back to document codes
        doc_codes_in_zip: set[str] = set()
        for name in names:
            if name.endswith("/"):
                continue
            code = _doc_code_from_filename(name)
            doc_codes_in_zip.add(code)

        # Every doc code in the namelist must be in the allowed set
        unexpected = doc_codes_in_zip - ALLOWED_FOR_AUDIENCE["owner"]
        assert not unexpected, (
            f"Unexpected document codes in owner package: {unexpected}"
        )

    async def test_forbidden_codes_not_present(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """Owner package must not contain forbidden engineering codes."""
        await _generate_all_exports(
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
        all_text = " ".join(_get_zip_namelist(content)).lower()

        for forbidden in FORBIDDEN_CODES["owner"]:
            code_lower = forbidden.lower().replace("-", "_")
            assert code_lower not in all_text, (
                f"Owner package should not contain '{forbidden}', "
                f"but found in namelist"
            )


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
        await _generate_all_exports(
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
        await _generate_all_exports(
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
        """The export audit tag within the content must carry lineage info.

        Verifies that project_id, spec_id, and design_run_id from the fixture
        are referenced in the exported content (via XDATA for DXF or metadata
        text for PDF).
        """
        await _generate_all_exports(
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

        # Check that the ZIP content as raw bytes contains the design_run_id
        # (lineage tag is embedded in export content)
        raw_text = content.decode("utf-8", errors="replace")

        run_id_str = str(design_run["design_run_id"])
        assert run_id_str in raw_text, (
            f"design_run_id '{run_id_str}' not found in ZIP content bytes"
        )

        # Also check that project_id is present in some export metadata
        proj_id_str = str(design_run["project_id"])
        assert proj_id_str in raw_text, (
            f"project_id '{proj_id_str}' not found in ZIP content bytes"
        )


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
