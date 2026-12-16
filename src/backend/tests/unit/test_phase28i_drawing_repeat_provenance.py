"""Actual repeated API inputs: physical semantics and raw provenance stay distinct."""
from copy import deepcopy
from dataclasses import asdict
from hashlib import sha256
import io
import json
from pathlib import Path
from zipfile import ZipFile

import pytest

from app.services.generators.base import GeneratorInput
from app.services.generators.drawing_set_model import (
    DrawingSetModelError, build_drawing_set_model, drawing_set_semantic_hash,
)
from app.services.mep_design_basis import hash_mep_design_basis


@pytest.fixture
def archive():
    body = (Path(__file__).parents[1] / "fixtures/phase28i_drawing_repeat_actual_20261117.zip").read_bytes()
    assert sha256(body).hexdigest() == "f6bccbc5ddbfb0c07eee887af5ee2ec0d80d46d1c8371ad799e274b86986d4a4"
    with ZipFile(io.BytesIO(body)) as bundle:
        assert bundle.namelist() == ["actual-inputs.json"]
        raw = bundle.read("actual-inputs.json")
    assert sha256(raw).hexdigest() == "87a338f912b6ee6b9e0dba9eed5397ef6c752d30ac3403cea858a94db67f58e3"
    record = json.loads(raw)
    assert record["scope"] == "ACTUAL_API_PG_SAME_SPEC_DRAWING_MODELS_NOT_RENDERED_OR_CLOUD"
    assert len(record["all_semantic_differences"]) == 78
    return record


@pytest.fixture
def actual(archive):
    """Bind the single stack to the archived outlet without moving any entity."""
    from app.services.generators.mep_dxf_mapper import synchronize_dxf_composition_with_mep
    from app.services.house_source_ledger import _ledger_hash

    replay = deepcopy(archive)
    for row in replay["inputs"]:
        ledger = row["house_ledger"]
        sanitary = ledger["sanitary"]
        assert not sanitary["riser_zones"]
        routes = {r["route_id"]: r for r in sanitary["pipe_routes"]}
        assert len(routes) == len(sanitary["pipe_routes"]) == 37
        stack = routes["STACK-OUT-01"]
        axis = stack["points"][0]
        for name, route in routes.items():
            if name == "STACK-OUT-01":
                continue
            index, dx, dy = {"VENT": (-1, 0., 1.), "SUPPLY": (0, 3., .65),
                             "DRAIN": (-1, 0., 0.), "SOIL": (-1, 0., 0.)}[name.split("-")[0]]
            point = route["points"][index]
            assert route["floor_number"] == stack["floor_number"] == 1
            assert (point["x_m"] - axis["x_m"], point["y_m"] - axis["y_m"]) == pytest.approx((dx, dy))
        assert row["house_manifest"]["ledger_hash"] == ledger["ledger_hash"]
        sanitary["riser_zones"].append({
            "floor_number": 1, "zone_id": "STACK-F01", "discipline": "sanitary",
            "source_ref": deepcopy(stack["source_ref"]), **axis,
        })
        row["house_manifest"]["ledger_hash"] = ledger["ledger_hash"] = _ledger_hash(ledger)
        source = GeneratorInput.from_dict(row)
        before = asdict(source.dxf_composition)
        after = asdict(synchronize_dxf_composition_with_mep(source))
        assert {key for key in before if before[key] != after[key]} == {"fixtures", "routes"}
        for key, field, count in (("fixtures", "fixture_id", 13), ("routes", "route_id", 37)):
            by_id = {item[field]: item for item in after[key]}
            assert len(by_id) == len(before[key]) == len(after[key]) == count
            for old in before[key]:
                current = by_id[old[field]]
                assert {k for k in current if old[k] != current[k]} == {"source_ref"}
                # Synchronizing an already mapped source wraps the existing
                # reference. Keep that original reference at its original depth.
                original, refreshed = old["source_ref"], current["source_ref"]
                assert refreshed["persisted_source_ref"] == original
                assert {k for k in refreshed if original[k] != refreshed[k]} == {"persisted_source_ref", "source_model_hash"}
            hashes = {str(entity): item["source_ref"]["source_model_hash"] for entity, item in by_id.items()}
            for old in row["dxf_composition"][key]:
                old["source_ref"]["source_model_hash"] = hashes[old[field]]
    return replay


def test_historical_implicit_stack_does_not_connect_to_a_relocated_terminal(archive):
    for row in archive["inputs"]:
        with pytest.raises(DrawingSetModelError, match="fixture routes disconnected from system terminal"):
            build_drawing_set_model(GeneratorInput.from_dict(row))


def models(actual):
    return [build_drawing_set_model(GeneratorInput.from_dict(row)).to_payload() for row in actual["inputs"]]


def digest(model):
    return drawing_set_semantic_hash(schema=model["schema"], source_status=model["source_status"], composition=model["composition"])


def test_actual_same_spec_hash_excludes_only_validated_run_bound_provenance(actual):
    before = deepcopy(actual)
    left, right = models(actual)
    assert left["model_hash"] == right["model_hash"], "DRAWING_SAME_SOURCE_RUN_BOUND_PROOF_CHANGES_SEMANTICS"
    for source, model in zip(actual["inputs"], (left, right), strict=True):
        basis = source["mep_design_basis"]
        assert hash_mep_design_basis(basis) == basis["design_basis_hash"]
        proof = model["composition"]["electrical_snapshot_provenance"]
        assert proof == {"schema": "scaffold.drawing_electrical_snapshot/1", "design_basis_hash": basis["design_basis_hash"],
                         "design_run_id": source["design_run_id"], "device_count": 76}
        expected = {row["id"]: row["properties"]["lineage"] for row in source["dxf_composition"]["devices"] if row["properties"].get("lineage")}
        assert {row["id"]: row["properties"]["lineage"] for row in model["composition"]["devices"] if row["properties"].get("lineage")} == expected
    assert actual == before, "Hashing must never alter raw source or audit hashes"


@pytest.mark.parametrize("mutation", ["foreign_lineage", "missing_digest", "invalid_basis_body", "foreign_floor_proof"])
def test_actual_source_builder_rejects_corrupt_or_foreign_provenance(actual, mutation):
    raw = deepcopy(actual["inputs"][0])
    if mutation == "foreign_lineage":
        raw["dxf_composition"]["devices"][0]["properties"]["lineage"]["design_basis_hash"] = actual["inputs"][1]["mep_design_basis"]["design_basis_hash"]
    elif mutation == "missing_digest":
        raw["dxf_composition"]["devices"][0]["properties"]["lineage"].pop("design_basis_hash")
    elif mutation == "invalid_basis_body":
        raw["mep_design_basis"]["electrical"]["voltage"] += 1.
    elif mutation == "foreign_floor_proof":
        raw["mep_design_basis"]["electrical_spatial_source"]["floors"][0]["floor_plate_source"] = actual["inputs"][1]["mep_design_basis"]["electrical_spatial_source"]["floors"][0]["floor_plate_source"]
        raw["mep_design_basis"]["design_basis_hash"] = hash_mep_design_basis(raw["mep_design_basis"])
    with pytest.raises(DrawingSetModelError, match="electrical_snapshot_provenance"):
        build_drawing_set_model(GeneratorInput.from_dict(raw))


@pytest.mark.parametrize("mutation", ["basis", "run", "count", "schema", "missing_digest", "foreign_digest"])
def test_delivered_semantic_reader_rejects_provenance_tampering(actual, mutation):
    model = models(actual)[0]
    proof = model["composition"].get("electrical_snapshot_provenance")
    assert proof is not None, "DRAWING_MISSING_AUDITABLE_SNAPSHOT_BINDING"
    if mutation == "basis":
        proof["design_basis_hash"] = "0"*64
    elif mutation == "run":
        proof["design_run_id"] = actual["inputs"][1]["design_run_id"]
    elif mutation == "count":
        proof["device_count"] -= 1
    elif mutation == "schema":
        proof["schema"] = "unsupported"
    elif mutation == "missing_digest":
        model["composition"]["devices"][0]["properties"]["lineage"].pop("design_basis_hash")
    elif mutation == "foreign_digest":
        model["composition"]["devices"][0]["properties"]["lineage"]["design_basis_hash"] = actual["inputs"][1]["mep_design_basis"]["design_basis_hash"]
    with pytest.raises(DrawingSetModelError, match="electrical_snapshot_provenance"):
        digest(model)


@pytest.mark.parametrize("field,value", [("x_mm", 1.), ("load_va", 1.), ("wire_size_mm2", 1.), ("label", "changed label")])
def test_actual_physical_or_display_change_remains_in_hash(actual, field, value):
    model = models(actual)[0]
    model["composition"]["devices"][0][field] = value
    assert digest(model) != model["model_hash"], field


def test_other_basis_hash_properties_remain_semantic(actual):
    model = models(actual)[0]
    model["composition"]["devices"][0]["properties"]["design_basis_hash"] = "0"*64
    assert digest(model) != model["model_hash"], "GLOBAL_HASH_EXCLUSION_IS_FORBIDDEN"


def test_legacy_marker_free_models_keep_original_hash_interpretation(archive):
    from app.services.generators.drawing_set_model import (
        SCHEMA, _canonical_composition_payload, _composition_source_status,
    )

    # Hash the exact archived composition, including the old sanitary references.
    for raw, expected in zip(archive["inputs"], archive["legacy_model_hashes"], strict=True):
        original = GeneratorInput.from_dict(raw).dxf_composition
        model = dict(schema=SCHEMA, source_status=_composition_source_status(original),
                     composition=_canonical_composition_payload(original))
        assert "electrical_snapshot_provenance" not in model["composition"]
        assert digest(model) == expected, "LEGACY_MODEL_HASH_WAS_SILENTLY_REINTERPRETED"


def test_building_actual_inputs_does_not_change_any_raw_field(actual):
    for raw in actual["inputs"]:
        source = GeneratorInput.from_dict(raw)
        before = asdict(source)
        build_drawing_set_model(source)
        assert asdict(source) == before


def test_quality_reader_reports_repacked_corrupt_binding_without_crashing(actual):
    from app.services.generators.cad_quality import _check_drawing_set_proofs

    model = models(actual)[0]
    # Unit proof-reader boundary: every geometry/value comes from actual API
    # input. This is not a fabricated CAD package or native/live acceptance.
    model["lineage"]["export_id"] = actual["inputs"][0]["design_run_id"]
    model["source_map"]["lineage"] = deepcopy(model["lineage"])

    def proof_bundle(payload):
        entries = {"model": payload, "validation": payload["validation"], "source_map": payload["source_map"]}
        paths = {name: f"proofs/{name}.json" for name in entries}
        bundle = {paths[name]: json.dumps(value).encode() for name, value in entries.items()}
        manifest = {**payload["lineage"], "drawing_set": {"schema": payload["schema"], "model_hash": payload["model_hash"],
                    "proofs": paths, "proof_hashes": {name: sha256(bundle[path]).hexdigest() for name, path in paths.items()}}}
        return manifest, bundle

    checks, errors = _check_drawing_set_proofs(*proof_bundle(model))
    assert checks and all(row["pass"] for row in checks) and errors == [], errors
    model["composition"]["devices"][0]["properties"]["lineage"]["design_basis_hash"] = "0"*64
    checks, errors = _check_drawing_set_proofs(*proof_bundle(model))
    assert {row["check"] for row in checks if not row["pass"]} == {"drawing_set_snapshot_provenance", "drawing_set_semantic_hash"}
    assert len(errors) == 2 and any("electrical_snapshot_provenance" in error for error in errors), errors


@pytest.mark.parametrize("mutation", ["missing_entry", "wrong_id", "duplicate", "missing_source"])
def test_actual_structural_columns_are_bound_to_all_source_map_entries(actual, mutation):
    from app.services.generators.cad_quality import _drawing_source_target_errors

    model = models(actual)[0]
    columns = model["composition"]["columns"]
    entries = model["source_map"]["entries"]
    assert len(columns) == 4
    assert _drawing_source_target_errors(model, entries) == [], "COLUMN_SOURCE_MAP_READER_OMITS_REAL_COLUMNS"
    selected = next(row for row in entries if row["entity_type"] == "structural_column")
    path = selected["source_path"]
    if mutation == "missing_entry":
        entries.remove(selected)
    elif mutation == "wrong_id":
        selected["entity_id"] = "foreign-column"
    elif mutation == "duplicate":
        entries.append(deepcopy(selected))
    else:
        index = int(path.split("[")[-1].rstrip("]"))
        columns[index]["id"] = "foreign-column"
    errors = _drawing_source_target_errors(model, entries)
    assert len(errors) == 1 and path in errors[0], errors


@pytest.mark.parametrize("mutation", ["missing_entry", "wrong_id", "duplicate"])
def test_explicit_drainage_on_actual_roof_has_exact_source_map_targets(actual, mutation):
    from app.services.generators.cad_quality import _drawing_source_target_errors
    from tests.helpers.report_roof_drainage import explicit_plan_layout

    raw = deepcopy(actual["inputs"][0])
    plane = raw["dxf_composition"]["roof"]["planes"][0]
    plane["properties"]["drainage_layout"] = explicit_plan_layout(plane)
    model = build_drawing_set_model(GeneratorInput.from_dict(raw)).to_payload()
    entries = model["source_map"]["entries"]
    assert _drawing_source_target_errors(model, entries) == [], "ROOF_DRAINAGE_SOURCE_MAP_READER_OMITS_DECLARED_ITEMS"
    expected = {(f"roof_drainage_{kind}", f"{plane['id']}:{item['id']}")
                for kind, key in (("gutter", "gutters"), ("outlet", "outlets"), ("flow_path", "flow_paths"))
                for item in plane["properties"]["drainage_layout"][key]}
    assert {(row["entity_type"], row["entity_id"]) for row in entries if row["entity_type"].startswith("roof_drainage_")} == expected
    selected = next(row for row in entries if row["entity_type"] == "roof_drainage_outlet")
    path = selected["source_path"]
    if mutation == "missing_entry":
        entries.remove(selected)
    elif mutation == "wrong_id":
        selected["entity_id"] = "foreign-outlet"
    else:
        entries.append(deepcopy(selected))
    errors = _drawing_source_target_errors(model, entries)
    assert len(errors) == 1 and path in errors[0], errors
