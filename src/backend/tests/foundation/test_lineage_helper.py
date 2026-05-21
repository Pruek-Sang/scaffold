"""Current tests for File 01 lineage helper behavior."""

from __future__ import annotations

import uuid

import pytest

from tests.helpers.lineage import AUDIT_TAG_PATTERN, LineageBuilder


pytestmark = [pytest.mark.current, pytest.mark.golden_fast]


def test_lineage_builder_captures_brief_run_and_export_ids() -> None:
    project_id = uuid.uuid4()
    spec_id = uuid.uuid4()
    run_id = uuid.uuid4()
    export_id = uuid.uuid4()

    lineage = LineageBuilder()
    lineage.capture_brief_response(
        {"spec_id": str(spec_id), "spec_version": 3},
        project_id=str(project_id),
    )
    lineage.capture_design_run({"id": str(run_id), "spec_id": str(spec_id)})
    lineage.capture_export({"id": str(export_id), "design_run_id": str(run_id)})

    lineage.assert_complete()
    assert lineage.record.project_id == str(project_id)
    assert lineage.record.spec_id == str(spec_id)
    assert lineage.record.spec_version == 3
    assert lineage.record.design_run_id == str(run_id)
    assert lineage.record.export_id == str(export_id)


def test_lineage_builder_rejects_mismatched_spec_id() -> None:
    lineage = LineageBuilder()
    lineage.capture_brief_response(
        {"spec_id": str(uuid.uuid4()), "spec_version": 1},
        project_id=str(uuid.uuid4()),
    )

    with pytest.raises(AssertionError, match="spec_id mismatch"):
        lineage.capture_design_run({"id": str(uuid.uuid4()), "spec_id": str(uuid.uuid4())})


def test_audit_tag_pattern_supports_current_generator_shape() -> None:
    run_id = uuid.uuid4()
    tag = f"SCAFFOLD-RUN:SEM-001:v1:run-{run_id}"

    match = AUDIT_TAG_PATTERN.match(tag)

    assert match is not None
    assert match.group("project") == "SEM-001"
    assert match.group("spec_version") == "1"
    assert match.group("design_run_id") == str(run_id)


def test_audit_tag_pattern_supports_review_packet_export_id_extension() -> None:
    run_id = uuid.uuid4()
    export_id = uuid.uuid4()
    tag = f"SCAFFOLD-RUN:SEM-001:v1:run-{run_id}:exp-{export_id}"

    assert AUDIT_TAG_PATTERN.match(tag) is not None


def test_deterministic_uuid_fixture_is_reproducible(deterministic_uuids) -> None:
    assert str(deterministic_uuids()) == "00000000-0000-0000-0000-000000000001"
    assert str(deterministic_uuids()) == "00000000-0000-0000-0000-000000000002"


def test_deterministic_clock_fixture_is_stable(deterministic_clock) -> None:
    assert deterministic_clock() == "2026-05-20T00:00:00Z"
