"""Contract test for _ACCEPTED_NEEDS_EVIDENCE_METADATA invariants.

This test validates that every accepted NEEDS_EVIDENCE code has complete,
non-expired metadata. It reads the metadata directly from the production
module (test_live_file_open_artifacts) and checks:

  - Every accepted code has a metadata entry.
  - Each entry has required fields: owner, accepted_at, expires_at, rationale, unblock.
  - expires_at is not past UTC midnight today.

This test does NOT require a live gateway or seed accounts. It is a static
contract test that runs in CI pre-deploy as a fast guardrail.

See: REVIEW_PACKET_CONTRACT.md §Evidence Matrix
     LIVE_ACCEPTANCE_TEST_PROTOCOL.md §File-Open Proof
"""

from __future__ import annotations

from datetime import datetime, timezone

# Import the metadata directly from the production test module.
# Using importlib.util.spec_from_file_location with __file__-relative path
# avoids any absolute/workspace sys.path dependency.
import importlib.util
import os

_MODULE_PATH = os.path.join(
    os.path.dirname(__file__),
    "test_live_file_open_artifacts.py",
)

spec = importlib.util.spec_from_file_location(
    "test_live_file_open_artifacts",
    _MODULE_PATH,
)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)  # type: ignore[union-attr]

_ACCEPTED_NEEDS_EVIDENCE_METADATA: dict[str, dict[str, str]] = (
    mod._ACCEPTED_NEEDS_EVIDENCE_METADATA  # type: ignore[attr-defined]
)
_ACCEPTED_NEEDS_EVIDENCE_SCOPE: set[str] = (
    mod._ACCEPTED_NEEDS_EVIDENCE_SCOPE()  # type: ignore[attr-defined]
)

REQUIRED_FIELDS = {"owner", "accepted_at", "expires_at", "rationale", "unblock"}
EXPECTED_ACCEPTED_CODES = {
    "mapping.floor_count",
    "A6",
    "A7",
    "X3",
    "owner.zip",
    "owner.zip/cover.pdf",
    "engineer.zip",
    "contractor.zip",
}


def test_accepted_scope_is_current_eight_item_contract() -> None:
    """Accepted scope must match the current eight explicitly approved gaps."""
    assert _ACCEPTED_NEEDS_EVIDENCE_SCOPE == EXPECTED_ACCEPTED_CODES


def test_accepted_scope_matches_metadata_keys() -> None:
    """Every key in the scope set must have a corresponding metadata entry."""
    for code in _ACCEPTED_NEEDS_EVIDENCE_SCOPE:
        assert code in _ACCEPTED_NEEDS_EVIDENCE_METADATA, (
            f"Accepted NEEDS_EVIDENCE code '{code}' is missing from "
            f"_ACCEPTED_NEEDS_EVIDENCE_METADATA"
        )


def test_metadata_has_no_extra_keys() -> None:
    """Every metadata key must be in the accepted scope set."""
    for code in _ACCEPTED_NEEDS_EVIDENCE_METADATA:
        assert code in _ACCEPTED_NEEDS_EVIDENCE_SCOPE, (
            f"Metadata key '{code}' is not in accepted scope set"
        )


def test_every_entry_has_required_fields() -> None:
    """Each metadata entry must have all required fields."""
    for code, meta in _ACCEPTED_NEEDS_EVIDENCE_METADATA.items():
        missing = REQUIRED_FIELDS - set(meta.keys())
        assert not missing, (
            f"Accepted NEEDS_EVIDENCE '{code}' is missing required fields: {missing}"
        )


def test_no_expired_entries() -> None:
    """No accepted NEEDS_EVIDENCE item may have an expires_at in the past."""
    now_utc = datetime.now(timezone.utc).date()
    for code, meta in _ACCEPTED_NEEDS_EVIDENCE_METADATA.items():
        expires_at = meta.get("expires_at", "")
        try:
            expires = datetime.strptime(expires_at, "%Y-%m-%d").date()
        except (ValueError, TypeError):
            assert False, (
                f"Accepted NEEDS_EVIDENCE '{code}' has invalid "
                f"expires_at format: {expires_at!r}"
            )
        assert expires >= now_utc, (
            f"Accepted NEEDS_EVIDENCE '{code}' expired on {expires_at} "
            f"(UTC now {now_utc}). Renew or remove from accepted scope."
        )


def test_accepted_at_uses_iso_date() -> None:
    """accepted_at must be an ISO date so age of exception is machine-checkable."""
    for code, meta in _ACCEPTED_NEEDS_EVIDENCE_METADATA.items():
        accepted_at = meta.get("accepted_at", "")
        try:
            datetime.strptime(accepted_at, "%Y-%m-%d").date()
        except (ValueError, TypeError):
            assert False, (
                f"Accepted NEEDS_EVIDENCE '{code}' has invalid "
                f"accepted_at format: {accepted_at!r}"
            )


def test_required_fields_are_non_empty_strings() -> None:
    """Every REQUIRED_FIELDS value for ALL metadata entries must be a non-empty string after .strip()."""
    for code, meta in _ACCEPTED_NEEDS_EVIDENCE_METADATA.items():
        for field in REQUIRED_FIELDS:
            val = meta.get(field)
            assert isinstance(val, str), (
                f"Accepted NEEDS_EVIDENCE '{code}' field '{field}' "
                f"is not a string: {val!r} ({type(val).__name__})"
            )
            assert val.strip(), (
                f"Accepted NEEDS_EVIDENCE '{code}' field '{field}' "
                f"is empty or whitespace-only after .strip(): {val!r}"
            )


def test_rationale_is_non_empty() -> None:
    """Every entry must have a non-empty rationale."""
    for code, meta in _ACCEPTED_NEEDS_EVIDENCE_METADATA.items():
        rationale = meta.get("rationale", "")
        assert rationale.strip(), (
            f"Accepted NEEDS_EVIDENCE '{code}' has empty rationale"
        )


def test_unblock_is_non_empty() -> None:
    """Every entry must have a non-empty unblock description."""
    for code, meta in _ACCEPTED_NEEDS_EVIDENCE_METADATA.items():
        unblock = meta.get("unblock", "")
        assert unblock.strip(), (
            f"Accepted NEEDS_EVIDENCE '{code}' has empty unblock field"
        )
