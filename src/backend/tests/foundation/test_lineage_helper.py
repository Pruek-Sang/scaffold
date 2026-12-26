"""Current tests for File 01 lineage helper behavior."""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable
from pathlib import Path

import pytest

from app.services.review_packet.lineage_writer import write_lineage
from tests.fixtures.loader import get_scenario
from tests.helpers.lineage import AUDIT_TAG_PATTERN, LineageBuilder


pytestmark = [pytest.mark.current, pytest.mark.golden_fast]


def test_lineage_builder_captures_brief_run_and_export_ids() -> None:
    project_id = uuid.uuid4()
    spec_id = uuid.uuid4()
    run_id = uuid.uuid4()
    export_id = uuid.uuid4()

    lineage = LineageBuilder()
    lineage.capture_brief_response(
        {"project_id": str(project_id), "spec_id": str(spec_id), "spec_version": 3},
        project_id=str(project_id),
    )
    lineage.capture_design_run({"id": str(run_id), "project_id": str(project_id), "spec_id": str(spec_id)})
    lineage.capture_export({"id": str(export_id), "project_id": str(project_id), "design_run_id": str(run_id)})

    lineage.assert_complete()
    assert lineage.record.project_id == str(project_id)
    assert lineage.record.spec_id == str(spec_id)
    assert lineage.record.spec_version == 3
    assert lineage.record.design_run_id == str(run_id)
    assert lineage.record.export_id == str(export_id)


def test_lineage_builder_rejects_mismatched_spec_id() -> None:
    lineage = LineageBuilder()
    project_id = str(uuid.uuid4())
    lineage.capture_brief_response(
        {"project_id": project_id, "spec_id": str(uuid.uuid4()), "spec_version": 1},
        project_id=project_id,
    )

    with pytest.raises(AssertionError, match="spec_id mismatch"):
        lineage.capture_design_run({"id": str(uuid.uuid4()), "project_id": lineage.record.project_id,
                                    "spec_id": str(uuid.uuid4())})
    assert lineage.record.design_run_id is None


@pytest.mark.parametrize("key", ["project_id", "spec_id", "design_run_id"])
@pytest.mark.parametrize("missing", [True, False])
def test_lineage_rejects_foreign_or_missing_links_without_recording_them(key: str, missing: bool) -> None:
    project, spec, run, export = (str(uuid.uuid4()) for _ in range(4))
    lineage = LineageBuilder()
    lineage.capture_brief_response({"project_id": project, "spec_id": spec}, project_id=project)
    design = {"id": run, "project_id": project, "spec_id": spec}
    if key == "design_run_id":
        lineage.capture_design_run(design)
        data = {"id": export, "project_id": project, "design_run_id": run}
        capture = lineage.capture_export
    else:
        data = design
        capture = lineage.capture_design_run
    if missing:
        del data[key]
    else:
        data[key] = str(uuid.uuid4())
    before = lineage.record.to_dict()
    with pytest.raises(AssertionError, match=key):
        capture(data)
    assert lineage.record.to_dict() == before


@pytest.mark.parametrize("stage", ["brief", "export"])
@pytest.mark.parametrize("problem", ["missing", "empty", "foreign"])
def test_brief_and_export_require_matching_project_without_mutating_lineage(stage: str, problem: str) -> None:
    project, spec, run, export = (str(uuid.uuid4()) for _ in range(4))
    lineage = LineageBuilder()
    lineage.capture_brief_response({"project_id": project, "spec_id": spec}, project_id=project)
    lineage.capture_design_run({"id": run, "project_id": project, "spec_id": spec})
    lineage.capture_export({"id": export, "project_id": project, "design_run_id": run})
    lineage.build_audit_tag()
    before = lineage.record.to_dict()
    data = ({"spec_id": str(uuid.uuid4())} if stage == "brief"
            else {"id": str(uuid.uuid4()), "design_run_id": run})
    if problem != "missing":
        data["project_id"] = "" if problem == "empty" else str(uuid.uuid4())
    with pytest.raises(AssertionError, match="project_id"):
        if stage == "brief":
            lineage.capture_brief_response(data, project_id=project)
        else:
            lineage.capture_export(data)
    assert lineage.record.to_dict() == before


def test_switching_run_or_brief_clears_previous_export_and_tag() -> None:
    project, spec, run, export = (str(uuid.uuid4()) for _ in range(4))
    lineage = LineageBuilder()
    lineage.capture_brief_response({"project_id": project, "spec_id": spec}, project_id=project)
    lineage.capture_design_run({"id": run, "project_id": project, "spec_id": spec})
    with pytest.raises(AssertionError, match="project_id"):
        lineage.capture_export({"id": export, "project_id": str(uuid.uuid4()), "design_run_id": run})
    lineage.capture_export({"id": export, "project_id": project, "design_run_id": run})
    lineage.build_audit_tag()
    lineage.capture_design_run({"id": str(uuid.uuid4()), "project_id": project, "spec_id": spec})
    assert lineage.record.export_id is None and lineage.record.audit_tag is None
    lineage.capture_brief_response({"project_id": project, "spec_id": str(uuid.uuid4())}, project_id=project)
    assert lineage.record.design_run_id is None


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


@pytest.mark.parametrize("scenario_id", list("ABCDEF"))
def test_repeatable_lineage_packet_for_seeded_scenario(
    scenario_id: str, tmp_path: Path, deterministic_clock: Callable[[], str], deterministic_uuids
) -> None:
    """Rebuild a packet with a reset fixture and check a changed-seed control."""
    scenario = get_scenario(scenario_id)

    def replay(directory: str, seed: int) -> bytes:
        ids = type(deterministic_uuids)()
        for _ in range(seed):
            ids()
        project, spec, run, export = (str(ids()) for _ in range(4))
        builder = LineageBuilder()
        builder.capture_brief_response({"project_id": project, "spec_id": spec}, project_id=project)
        builder.capture_design_run({"id": run, "project_id": project, "spec_id": spec})
        builder.capture_export({"id": export, "project_id": project, "design_run_id": run})
        builder.build_audit_tag(project_code=scenario.id)
        packet = builder.build_lineage_evidence(clock=deterministic_clock)
        return write_lineage(tmp_path / directory, packet).read_bytes()

    seed = 4 * (ord(scenario.id) - ord("A"))
    first = replay("first", seed)
    record = json.loads(first)
    assert record["complete"] and record["timestamp"] == "2026-05-20T00:00:00Z"
    assert record["audit_tag"] == (
        f"SCAFFOLD-RUN:{scenario.id}:v1:run-{record['design_run_id']}:exp-{record['export_id']}"
    )
    assert first == replay("again", seed)
    assert first != replay("changed", seed + 4)
