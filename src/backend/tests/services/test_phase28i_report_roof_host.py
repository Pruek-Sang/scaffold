"""Nullable and actual-existing-floor roof inputs through real snapshot/mapper."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path

import pytest

from tests.helpers.report_architectural_cad import recorded_architecture_composition
from tests.helpers.report_roof_cad import render_actual_roof, verify_roof_source
from tests.helpers.report_roof_host import roof_host_readback


@pytest.fixture
def recorded_input():
    path = Path(__file__).resolve().parents[1] / "fixtures/phase28i_report_20261016_recorded_input.json"
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == "a9b119ff1ebf86ca1ee500abd9fc3bdef14fd16cba1bfd8472dc8c7b00615915"
    return json.loads(raw)


@pytest.mark.parametrize("assign_host", [False, True])
@pytest.mark.parametrize("audit", ["snapshot_and_geometry", "export_identity"])
def test_actual_roof_floor_identity_is_not_lost(recorded_input, tmp_path: Path, assign_host: bool, audit: str):
    original = deepcopy(recorded_input)
    variant = deepcopy(recorded_input)
    architecture = variant["runtime_snapshot"]["architecture_geometry"]
    floor = max(architecture["floors"], key=lambda row: row["floor_number"])
    roofs = architecture["ancillary_geometry"]["roof_planes"]
    assert len(roofs) == 1
    roofs[0]["floor_id"] = floor["id"] if assign_host else None
    composition = recorded_architecture_composition(variant)
    rows = roof_host_readback(architecture, composition)
    assert composition.roof is not None
    document = render_actual_roof(composition.roof, tmp_path)
    geometry = verify_roof_source(document, composition.roof)
    assert recorded_input == original
    (tmp_path / "source-variant.json").write_text(json.dumps(variant, sort_keys=True), encoding="utf-8")
    (tmp_path / "roof-host-readback.json").write_text(json.dumps({
        "scope": "EXPLICIT_RECORDED_INPUT_VARIATION_NOT_HISTORICAL_OR_ENGINEER_APPROVAL",
        "assign_host": assign_host, "audit": audit, "host_identity": rows,
        "roof_geometry": geometry}, indent=2), encoding="utf-8")
    if audit == "export_identity":
        missing = [row for row in rows if not row["host_identity_retained"]]
        assert missing == [], f"R16-A301-1: actual roof source host FK disappears before drawing model: {missing}"


@pytest.mark.parametrize("corruption", ["wrong_host", "missing", "duplicate"])
def test_roof_host_reader_rejects_altered_actual_output(recorded_input, corruption: str):
    variant = deepcopy(recorded_input)
    architecture = variant["runtime_snapshot"]["architecture_geometry"]
    floors = sorted(architecture["floors"], key=lambda row: row["floor_number"])
    architecture["ancillary_geometry"]["roof_planes"][0]["floor_id"] = floors[-1]["id"]
    composition = recorded_architecture_composition(variant)
    assert composition.roof is not None
    if corruption == "wrong_host":
        composition.roof.planes[0]["floor_id"] = floors[0]["id"]
        rows = roof_host_readback(architecture, composition)
        assert len(rows) == 1 and rows[0]["host_identity_retained"] is False
        assert rows[0]["export_field_present"] is True
        assert rows[0]["expected_source_floor_id"] == floors[-1]["id"]
        assert rows[0]["exported_floor_id"] == floors[0]["id"]
    else:
        if corruption == "missing":
            composition.roof.planes.clear()
        else:
            composition.roof.planes.append(deepcopy(composition.roof.planes[0]))
        with pytest.raises(AssertionError, match="R16-ROOF_HOST_INVENTORY"):
            roof_host_readback(architecture, composition)


def test_null_roof_host_extension_preserves_legacy_hash_but_real_fk_is_hashed(recorded_input):
    from app.services.generators.drawing_set_model import _canonical_composition_payload, drawing_set_semantic_hash

    composition = recorded_architecture_composition(recorded_input)
    payload = _canonical_composition_payload(composition)
    for plane in payload["roof"]["planes"]:
        plane.pop("floor_id", None)
    def digest(value):
        return drawing_set_semantic_hash(schema="scaffold.drawing_set_model/1",
            source_status="derived_preliminary", composition=value)
    original = digest(payload)
    with_null = deepcopy(payload)
    with_null["roof"]["planes"][0]["floor_id"] = None
    assert digest(with_null) == original, "NULL_ROOF_HOST_BREAKS_LEGACY_SEMANTIC_HASH"
    with_host = deepcopy(payload)
    with_host["roof"]["planes"][0]["floor_id"] = str(composition.floors[-1].floor_id)
    assert digest(with_host) != original
    changed_host = deepcopy(with_host)
    changed_host["roof"]["planes"][0]["floor_id"] = str(composition.floors[0].floor_id)
    assert digest(changed_host) != digest(with_host)


def test_roof_host_foreign_fk_is_rejected_before_drawing(recorded_input):
    from app.services.generators.drawing_set_model import _validate_site_roof_and_footings

    composition = recorded_architecture_composition(recorded_input)
    plane = composition.roof.planes[0]
    plane["floor_id"] = "00000000-0000-0000-0000-000000000000"
    issues = []
    wall_ids = {str(wall["id"]) for floor in composition.floors for wall in floor.wall_segments}
    _validate_site_roof_and_footings(composition, wall_ids, issues)
    failures = [issue for issue in issues if issue.code == "roof_floor_missing"]
    assert len(failures) == 1, "UNKNOWN_ROOF_HOST_FK_ACCEPTED"
    assert failures[0].source_path == "dxf_composition.roof.planes[0].floor_id"
    assert failures[0].entity_id == str(plane["id"])
