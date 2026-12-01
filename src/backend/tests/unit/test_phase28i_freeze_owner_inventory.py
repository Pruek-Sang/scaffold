"""Source manifests must include the actual readers executed by release tests."""
from __future__ import annotations

import hashlib
from pathlib import Path
import runpy

import pytest


ROOT = Path(__file__).resolve().parents[4]


@pytest.fixture(scope="module")
def actual_manifest_files() -> dict[str, str]:
    owner = runpy.run_path(str(ROOT / "scratch/freeze_phase28i_test_sources.py"))
    return owner["snapshot"]()["files"]


@pytest.mark.parametrize("source_owner", [
    "scratch/post_test_oracles/__init__.py",
    "scratch/test_live_file_open_artifacts.py",
    "src/deploy/infra/gcs_evidence_fallback.py",
    "src/deploy/test/test_gcs_evidence_fallback.py",
    "scratch/cad_quality_current_state_audit.py",
    "scratch/probe_phase28i_scale_audit_viewports.py",
])
def test_freeze_contains_actual_release_reader_and_transport_owners(
    actual_manifest_files: dict[str, str], source_owner: str,
) -> None:
    is_frozen = source_owner in actual_manifest_files
    assert is_frozen, f"UNFROZEN_RELEASE_TEST_OWNER:{source_owner}"
    assert actual_manifest_files[source_owner] == hashlib.sha256(
        (ROOT / source_owner).read_bytes()
    ).hexdigest(), f"RELEASE_TEST_OWNER_HASH_DISAGREES:{source_owner}"
