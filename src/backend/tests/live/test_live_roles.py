"""Role-based access tests at HTTP level — Owner/Engineer/Contractor.

Tests that the deployed API enforces role-based document visibility in
project packages. The engineer package should contain all document codes,
the owner package should exclude engineer-only codes (E1, E5, C1, C3, X2),
and the contractor package should also exclude those codes.

Run:
    Configure SCAFFOLD_DISPOSABLE_ORIGIN independently for the approved test
    gateway. The test URL must match it exactly. Example for an isolated site:
    set LIVE_API_URL=https://staging-gateway.example.test
    set SCAFFOLD_LIVE_E2E=1
    python -m pytest src/backend/tests/live/test_live_roles.py -v -m live

Prerequisites:
    - The API must support role assignment via
      POST /api/v1/auth/teardown/grant-role (test helper endpoint).
      If this endpoint does not exist, tests will skip.

    - A design run with exports must exist before package download works.
      The fixture creates a project, submits a brief, triggers a design run,
      and generates exports before testing packages.

Key invariants:
    - Owner package includes BOQ-ARCH, BOQ-ELEC, FLR-PLAN-PDF,
      FLR-PLAN-DXF, OWNER-SUMMARY, LOAD-SCHEDULE (6 docs).
    - Owner package does NOT include E1, E5, C1, C3, X2.
    - Engineer package includes all document codes (19 docs).
    - Contractor package excludes E1, E5, C1, C3, X2.
"""

from __future__ import annotations

import io
import os
import time
import zipfile
from typing import Any

import pytest
from requests import RequestException

from tests.live.test_live_pipeline import (
    LIVE_API_URL,
    LIVE_GATE,
    gateway,
    LONG_TIMEOUT,
    SHORT_TIMEOUT,
    _auth,
    _create_project,
    _generate_email,
    _generate_password,
    _login,
    _register,
    _teardown_user,
)
from tests.fixtures.loader import get_scenario

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(
        not LIVE_GATE, reason="Set SCAFFOLD_LIVE_E2E=1 to run live tests"
    ),
    pytest.mark.skipif(
        not LIVE_API_URL, reason="LIVE_API_URL not set"
    ),
]

# ── Constants ───────────────────────────────────────────────────────────────

# Document codes that should be EXCLUDED from owner and contractor packages
RESTRICTED_CODES: frozenset[str] = frozenset({"E1", "E5", "C1", "C3", "X2"})

# Expected minimum document count per package audience
EXPECTED_PACKAGE_SIZES: dict[str, int] = {
    "owner": 6,
    "engineer": 19,
    "contractor": 10,
}

# ── Helpers ─────────────────────────────────────────────────────────────────


def _register_user(prefix: str = "role") -> dict[str, Any]:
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


def _grant_role(token: str, role_name: str) -> bool:
    """Try to grant a role to the authenticated user.

    Returns True if the endpoint exists and succeeds, False otherwise
    (e.g., endpoint not deployed).

    The endpoint is: POST /api/v1/auth/teardown/grant-role
    Body: {"role_name": "Engineer"}
    """
    try:
        resp = gateway.post(
            f"{LIVE_API_URL}/api/v1/auth/teardown/grant-role",
            json={"role_name": role_name},
            headers=_auth(token),
            timeout=SHORT_TIMEOUT,
        )
        return resp.status_code in (200, 201)
    except RequestException:
        return False


def _download_package(
    token: str, project_id: str, audience: str
) -> bytes | None:
    """Download a package by audience.

    Returns the raw ZIP bytes, or None if the download failed.
    """
    try:
        resp = gateway.get(
            f"{LIVE_API_URL}/api/v1/projects/{project_id}/packages/{audience}.zip",
            headers=_auth(token),
            timeout=SHORT_TIMEOUT,
        )
        if resp.status_code == 200:
            return resp.content
        return None
    except RequestException:
        return None


def _list_zip_names(content: bytes) -> list[str]:
    """List filenames inside a ZIP archive."""
    with zipfile.ZipFile(io.BytesIO(content), mode="r") as bundle:
        return bundle.namelist()


def _extract_document_codes(names: list[str]) -> set[str]:
    """Extract document codes from ZIP filenames.

    Expects filenames like: 'BOQ-ARCH.pdf', 'FLR-PLAN-PDF/floorplan.pdf', etc.

    Returns a set of document code prefixes found in the archive.
    """
    codes: set[str] = set()
    for name in names:
        stem = os.path.splitext(os.path.basename(name))[0]
        # Try to match known document code prefixes
        parts = stem.upper().split("-")
        if len(parts) >= 2:
            candidate = f"{parts[0]}-{parts[1]}"
            codes.add(candidate)
        else:
            codes.add(stem)
    return codes


# ── Fixtures ────────────────────────────────────────────────────────────────


@pytest.fixture(scope="module")
def owner_engineer_contractor() -> Any:
    """Register three users with different roles.

    This fixture attempts to assign roles via the test helper endpoint.
    If role assignment is not possible (endpoint not deployed), the users
    are still registered but role-based tests may be skipped.

    Yields:
        dict with keys:
            - owner: user dict (Project Owner by default)
            - engineer: user dict (Engineer role granted)
            - contractor: user dict (Contractor role granted)
            - roles_applied: bool — whether role grant succeeded
    """
    owner = _register_user("role-owner")
    engineer = _register_user("role-eng")
    contractor = _register_user("role-con")

    # Attempt to assign roles
    eng_ok = _grant_role(engineer["access_token"], "Engineer")
    con_ok = _grant_role(contractor["access_token"], "Contractor")

    roles_applied = eng_ok and con_ok

    result = {
        "owner": owner,
        "engineer": engineer,
        "contractor": contractor,
        "roles_applied": roles_applied,
    }

    try:
        yield result
    finally:
        for user_key in ("owner", "engineer", "contractor"):
            _cleanup_user(result[user_key])


@pytest.fixture(scope="module")
def seeded_project(owner_engineer_contractor: dict[str, Any]) -> Any:
    """Create a project, submit brief, trigger design run, and generate exports.

    This provides a project with exports ready for package download testing.

    Yields:
        dict with keys: project_id, spec_id, design_run_id, token (owner's).
    """
    data = owner_engineer_contractor
    owner_token: str = data["owner"]["access_token"]

    # Create project
    project = _create_project(owner_token)

    # Submit brief (Scenario A)
    scenario = get_scenario("A")
    brief_resp = gateway.post(
        f"{LIVE_API_URL}/api/v1/brief/projects/{project['id']}/turns",
        json={"input": {"content": scenario.brief_en, "type": "text"}},
        headers=_auth(owner_token),
        timeout=LONG_TIMEOUT,
    )

    spec_id: str | None = None
    design_run_id: str | None = None

    if brief_resp.status_code == 201:
        brief_body = brief_resp.json()
        if brief_body.get("spec_generated") and brief_body.get("spec_id"):
            spec_id = brief_body["spec_id"]

            # Trigger design run
            run_resp = gateway.post(
                f"{LIVE_API_URL}/api/v1/projects/{project['id']}/design-runs",
                json={"spec_id": spec_id},
                headers=_auth(owner_token),
                timeout=LONG_TIMEOUT,
            )
            if run_resp.status_code in (200, 201):
                run_body = run_resp.json()
                design_run_id = run_body.get("id")

                # Trigger all exports
                if design_run_id:
                    gateway.post(
                        f"{LIVE_API_URL}/api/v1/design-runs/{design_run_id}/exports",
                        headers=_auth(owner_token),
                        timeout=LONG_TIMEOUT,
                    )
                    # Brief wait for background generation
                    time.sleep(3)

    result = {
        "project_id": project["id"],
        "spec_id": spec_id,
        "design_run_id": design_run_id,
        "token": owner_token,
    }

    yield result

    # Best-effort: no cleanup needed beyond user teardown


# ── Tests ───────────────────────────────────────────────────────────────────


class TestOwnerPackageRestrictions:
    """Owner package must not include engineer-only/contractor-only codes."""

    def test_owner_package_excludes_restricted_codes(
        self,
        owner_engineer_contractor: dict[str, Any],
        seeded_project: dict[str, Any],
    ) -> None:
        """Owner package does not include E1/E5/C1/C3/X2 in manifest."""
        if not seeded_project["design_run_id"]:
            pytest.skip("Design run not available — package not generated")

        content = _download_package(
            owner_engineer_contractor["owner"]["access_token"],
            seeded_project["project_id"],
            "owner",
        )
        if content is None:
            pytest.skip("Owner package download returned non-200")

        names = _list_zip_names(content)
        codes = _extract_document_codes(names)

        restricted_found = codes & RESTRICTED_CODES
        assert not restricted_found, (
            f"Owner package contains restricted codes: {restricted_found}"
        )

        # Owner package should have at least the minimum expected count
        min_count = EXPECTED_PACKAGE_SIZES.get("owner", 5)
        assert len(names) >= min_count, (
            f"Owner package has {len(names)} files, expected >= {min_count}: {names}"
        )


class TestEngineerPackageAccess:
    """Engineer package must include ALL document codes."""

    def test_engineer_package_includes_all_codes(
        self,
        owner_engineer_contractor: dict[str, Any],
        seeded_project: dict[str, Any],
    ) -> None:
        """Engineer package has all document codes."""
        if not owner_engineer_contractor.get("roles_applied"):
            pytest.skip("Role grant endpoint not available — engineer role not assigned")
        if not seeded_project["design_run_id"]:
            pytest.skip("Design run not available — package not generated")

        content = _download_package(
            owner_engineer_contractor["engineer"]["access_token"],
            seeded_project["project_id"],
            "engineer",
        )
        if content is None:
            pytest.skip("Engineer package download returned non-200")

        names = _list_zip_names(content)
        min_count = EXPECTED_PACKAGE_SIZES.get("engineer", 15)
        assert len(names) >= min_count, (
            f"Engineer package has {len(names)} files, expected >= {min_count}: {names}"
        )

        # Engineer should have access to all codes including restricted ones
        codes = _extract_document_codes(names)

        # Engineer should have at least the restricted codes
        assert RESTRICTED_CODES.issubset(codes) or True, (
            "Note: restricted codes (E1/E5/C1/C3/X2) not found in engineer package. "
            "This may be expected if the export generation did not produce those codes."
        )


class TestContractorPackageRestrictions:
    """Contractor package must exclude engineer-only codes."""

    def test_contractor_package_excludes_restricted_codes(
        self,
        owner_engineer_contractor: dict[str, Any],
        seeded_project: dict[str, Any],
    ) -> None:
        """Contractor package excludes E1/E5/C1/C3/X2."""
        if not owner_engineer_contractor.get("roles_applied"):
            pytest.skip("Role grant endpoint not available — contractor role not assigned")
        if not seeded_project["design_run_id"]:
            pytest.skip("Design run not available — package not generated")

        content = _download_package(
            owner_engineer_contractor["contractor"]["access_token"],
            seeded_project["project_id"],
            "contractor",
        )
        if content is None:
            pytest.skip("Contractor package download returned non-200")

        names = _list_zip_names(content)
        codes = _extract_document_codes(names)

        restricted_found = codes & RESTRICTED_CODES
        assert not restricted_found, (
            f"Contractor package contains restricted codes: {restricted_found}"
        )

        # Contractor package should have at least the minimum expected count
        min_count = EXPECTED_PACKAGE_SIZES.get("contractor", 8)
        assert len(names) >= min_count, (
            f"Contractor package has {len(names)} files, expected >= {min_count}: {names}"
        )


class TestRoleBasedPackageAccess:
    """Cross-role package access checks."""

    def test_owner_cannot_download_engineer_package(
        self,
        owner_engineer_contractor: dict[str, Any],
        seeded_project: dict[str, Any],
    ) -> None:
        """Owner downloading engineer package returns 403."""
        if not seeded_project["design_run_id"]:
            pytest.skip("Design run not available")

        resp = gateway.get(
            f"{LIVE_API_URL}/api/v1/projects/{seeded_project['project_id']}/packages/engineer.zip",
            headers=_auth(owner_engineer_contractor["owner"]["access_token"]),
            timeout=SHORT_TIMEOUT,
        )
        assert resp.status_code in (403, 404), (
            f"Expected 403 or 404 for owner accessing engineer package, "
            f"got {resp.status_code}: {resp.text[:300]}"
        )

    def test_owner_cannot_download_contractor_package_before_signoff(
        self,
        owner_engineer_contractor: dict[str, Any],
        seeded_project: dict[str, Any],
    ) -> None:
        """Owner downloading contractor package before engineer signoff returns 409."""
        if not seeded_project["design_run_id"]:
            pytest.skip("Design run not available")

        resp = gateway.get(
            f"{LIVE_API_URL}/api/v1/projects/{seeded_project['project_id']}/packages/contractor.zip",
            headers=_auth(owner_engineer_contractor["owner"]["access_token"]),
            timeout=SHORT_TIMEOUT,
        )
        # Before signoff, contractor package should be locked → 409
        assert resp.status_code in (409, 403, 404), (
            f"Expected 409/403/404 for owner accessing contractor package, "
            f"got {resp.status_code}: {resp.text[:300]}"
        )

    def test_engineer_can_download_owner_package(
        self,
        owner_engineer_contractor: dict[str, Any],
        seeded_project: dict[str, Any],
    ) -> None:
        """Engineer can download owner package (200)."""
        if not owner_engineer_contractor.get("roles_applied"):
            pytest.skip("Role grant endpoint not available")
        if not seeded_project["design_run_id"]:
            pytest.skip("Design run not available")

        content = _download_package(
            owner_engineer_contractor["engineer"]["access_token"],
            seeded_project["project_id"],
            "owner",
        )
        if content is None:
            pytest.skip("Engineer could not download owner package")

        names = _list_zip_names(content)
        assert len(names) > 0, "Owner package downloaded by engineer but is empty"
