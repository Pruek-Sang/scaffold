"""Actual gable source must not acquire fake hips to satisfy a presence gate."""
from copy import deepcopy
from hashlib import sha256
import io
import json
import math
from pathlib import Path
from zipfile import ZipFile

import ezdxf
import pytest

from app.services.generators.cad_font_readback import verify_cad_font_package
from app.services.generators.drawing_set_model import drawing_set_semantic_hash
from app.services.generators.drawing_sheet_scorecard import build_auxiliary_sheet_scorecards


FIXTURE = Path(__file__).parents[1] / "fixtures/phase28i_actual_source_replay_20261105.zip"


@pytest.fixture(scope="module")
def actual():
    raw = FIXTURE.read_bytes()
    assert sha256(raw).hexdigest() == "a073948d54147bca351994786ff71a3d756701d257e9ec5da0dbbbe39010090b"
    verify_cad_font_package(raw)
    with ZipFile(io.BytesIO(raw)) as archive:
        bundle = {name: archive.read(name) for name in archive.namelist()}
    return json.loads(bundle["manifest.json"]), bundle


def roof_score(manifest, bundle):
    report = build_auxiliary_sheet_scorecards(manifest, bundle)
    score, = [s for s in report["scorecards"] if s["layout_name"] == "ROOF-PLAN"]
    criterion, = [c for c in score["criteria"] if c["name"] == "ridge_and_hip_geometry"]
    return report, score, criterion


def roof_document(manifest, bundle):
    floor, = [f for f in manifest["floors"] if any(s["model_kind"] == "roof_plan" for s in f["auxiliary_sheets"])]
    return floor["dxf_file"], ezdxf.read(io.StringIO(bundle[floor["dxf_file"]].decode()))


def tags(entity):
    return [str(t.value) for t in entity.get_xdata("SCAFFOLD") if t.code == 1000] if entity.has_xdata("SCAFFOLD") else []


def saved(bundle, name, document):
    stream = io.StringIO()
    document.write(stream)
    return {**bundle, name: stream.getvalue().encode()}


def test_actual_gable_has_complete_source_edges_without_a_hip(actual):
    manifest, bundle = actual
    model = json.loads(bundle[manifest["drawing_set"]["proofs"]["model"]])
    plane, = model["composition"]["roof"]["planes"]
    solved = plane["properties"]["solved_geometry"]
    assert plane["roof_type_code"] == "gable_roof" and solved["roof_family"] == "gable"
    assert {k: len(solved[k]) for k in ("ridges", "hips", "eaves", "verges")} == {"ridges": 1, "hips": 0, "eaves": 2, "verges": 4}
    report, score, criterion = roof_score(manifest, bundle)
    assert criterion["pass"] is True, criterion
    assert score["local_verdict"] == report["local_verdict"] == "FAIL"
    assert "unresolved_source_markers" in score["hard_failures"]
    assert "ROOF_DRAINAGE_NEEDS_DATA" in score["marker_counts"]
    assert "ROOF_STRUCTURE_NEEDS_DATA" in score["marker_counts"]


@pytest.mark.parametrize("mutation", ["extra_hip", "missing_ridge", "duplicate_ridge", "wrong_plane", "wrong_hash", "shift", "hide", "nonplot", "viewport_freeze", "boundary_scale"])
def test_actual_source_edge_inventory_rejects_forged_or_wrong_geometry(actual, mutation):
    manifest, bundle = actual
    name, document = roof_document(manifest, bundle)
    ridge, = [e for e in document.modelspace() if "ROOF_RIDGE" in tags(e)]
    if mutation == "extra_hip":
        copy = ridge.copy()
        copy.set_xdata("SCAFFOLD", [(t.code, "ROOF_HIP" if t.value == "ROOF_RIDGE" else t.value) for t in ridge.get_xdata("SCAFFOLD")])
        document.modelspace().add_entity(copy)
    elif mutation == "missing_ridge":
        document.modelspace().delete_entity(ridge)
    elif mutation == "duplicate_ridge":
        document.modelspace().add_entity(ridge.copy())
    elif mutation in {"wrong_plane", "wrong_hash"}:
        key = "roof_plane_id" if mutation == "wrong_plane" else "geometry_sha256"
        ridge.set_xdata("SCAFFOLD", [(t.code, key+"=invalid" if str(t.value).startswith(key+"=") else t.value) for t in ridge.get_xdata("SCAFFOLD")])
    elif mutation == "shift":
        ridge.translate(1., 0., 0.)
    elif mutation == "hide":
        ridge.dxf.invisible = 1
    elif mutation == "nonplot":
        document.layers.get(ridge.dxf.layer).dxf.plot = 0
    elif mutation == "viewport_freeze":
        viewport, = [v for v in document.layout("ROOF-PLAN").query("VIEWPORT") if int(v.dxf.id) > 1]
        viewport.frozen_layers = [*viewport.frozen_layers, ridge.dxf.layer]
    else:
        boundary, = [e for e in document.modelspace() if "ROOF_PLANE" in tags(e)]
        boundary.scale(1.001, 1., 1.)
    _, _, criterion = roof_score(manifest, saved(bundle, name, document))
    assert criterion["pass"] is False, (mutation, criterion)


@pytest.mark.parametrize("delta", [(100000., -50000.), (-100000., 50000.)])
def test_only_rigid_presentation_translation_preserves_the_source_inventory(actual, delta):
    manifest, bundle = actual
    name, document = roof_document(manifest, bundle)
    for entity in document.modelspace():
        if "sheet_layout=ROOF-PLAN" in tags(entity):
            entity.translate(*delta, 0.)
    _, _, criterion = roof_score(manifest, saved(bundle, name, document))
    assert criterion["pass"] is True, criterion


@pytest.mark.parametrize("mutation", ["missing", "byte_hash", "semantic_hash", "lineage", "solved_hash", "malformed_edge"])
def test_roof_applicability_never_trusts_missing_or_unbound_source(actual, mutation):
    original, source = actual
    manifest, bundle = deepcopy(original), dict(source)
    path = manifest["drawing_set"]["proofs"]["model"]
    if mutation == "missing":
        del bundle[path]
    elif mutation == "byte_hash":
        bundle[path] += b" "
    else:
        model = json.loads(bundle[path])
        if mutation == "lineage":
            model["lineage"]["spec_id"] = "foreign-spec"
        elif mutation == "semantic_hash":
            model["model_hash"] = "0"*64
        else:
            solved = model["composition"]["roof"]["planes"][0]["properties"]["solved_geometry"]
            if mutation == "solved_hash":
                solved["geometry_sha256"] = "0"*64
            else:
                solved["ridges"] = [[[math.nan, 0., 1.], [0., 0., 1.]]]
                payload = {k: v for k, v in solved.items() if k != "geometry_sha256"}
                solved["geometry_sha256"] = sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
            model["model_hash"] = drawing_set_semantic_hash(schema=model["schema"], source_status=model["source_status"], composition=model["composition"])
            manifest["drawing_set"]["model_hash"] = model["model_hash"]
        bundle[path] = json.dumps(model).encode()
        manifest["drawing_set"]["proof_hashes"]["model"] = sha256(bundle[path]).hexdigest()
    report, _, criterion = roof_score(manifest, bundle)
    assert criterion["pass"] is False
    assert any("CAD_ROOF_SOURCE" in text for text in report["errors"]), report["errors"]
