"""A source gap closes only when the same Run proves the missing link."""
from copy import deepcopy
import io
import json
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

import pytest

from app.services.calculators.roof_geometry import build_roof_edge_trim, solve_rectangular_roof
from app.services.generators import source_gap_evidence as evidence
from app.services.generators.cad_package_contract import build_cad_package_contract
from app.services.generators.sanitary_schedule_presentation import build_sanitary_schedule_presentation

RUN = "11111111-1111-4111-8111-111111111111"
RULE = "https://example.invalid/pipe-rule#page=101"


def _plane():
    solved = solve_rectangular_roof(
        footprint_mm=[(0., 0.), (6000., 0.), (6000., 5000.), (0., 5000.)], roof_type="hip_roof",
        slope_deg=25., eave_elevation_mm=3000., overhang_mm=500.)
    trim = build_roof_edge_trim(solved, fascia_drop_mm=200., source_status="profile_default")
    return {"id": "roof-1", "properties": {
        "solved_geometry": solved, "edge_trim": trim,
        "gaps": sorted([*solved["gaps"], *trim["gaps"], evidence.FOOTPRINT])}}


def _route(key, kind, points, dn, fixture=None):
    return {"source_route_id": key, "route_type": kind, "material": "PVC", "diameter_mm": dn, "fixture_id": fixture,
            "vertices": [dict(zip(("x_mm", "y_mm", "z_mm"), p, strict=True)) for p in points],
            "source_ref": {"persisted_source_ref": {"source_model_hash": "m1"}}}


def _case():
    """One sink drains to a stack outlet, which ends at the declared tank."""
    plane = _plane()
    routes = [_route("DRAIN-01", "drainage", [(0., 0., 0.), (0., 0., -200.), (3000., 0., -260.)], 50., "FX-1"),
              _route("STACK-OUT-01", "drainage", [(3000., 0., -260.), (6000., 0., -290.)], 100.)]
    lengths = {"DRAIN-01": 3.201, "STACK-OUT-01": 3.0}
    rates = {"DRAIN-01": "SAN-PVC-2", "STACK-OUT-01": "SAN-PVC-4"}
    items = [{"ref": key, "group": "pipe", "status": "PROVISIONAL", "unit": "m", "code": rates[key], "source": "book",
              "quantity": lengths[key], "unit_price_thb": 110.5, "rule": RULE} for key in lengths]
    items.append({"ref": "fascia.roof-1", "group": "roof", "status": "PROVISIONAL", "unit": "m", "code": "ARCH-FASCIA-8",
                  "source": "book", "version": "v1", "unit_price_thb": 165.,
                  "quantity": plane["properties"]["edge_trim"]["quantities"]["fascia_length_m"]})
    rows = [{"segment_id": r["source_route_id"], "system": "soil" if r["diameter_mm"] == 100 else "drain",
             "material": "PVC", "diameter_mm": int(r["diameter_mm"]), "length_basis": "source_xyz_centerline",
             "missing_z": 0, "length_m": lengths[r["source_route_id"]]} for r in routes]
    data = SimpleNamespace(
        design_run_id=RUN, calc_results={"sanitary": {"route_measurements": {
            "model_hash": "m1", "rows": rows, "designed_terminal": {"x_m": 6., "y_m": 0.}}}},
        spec_json={"boq_budget": {"run": RUN, "items": items}, "architecture_geometry": {
            "design_run_id": RUN, "ancillary_geometry": {"roof_planes": [deepcopy(plane)]}}})
    payload = {"lineage": {"design_run_id": RUN}, "validation": {"errors": []}, "composition": {
        "roof": {"planes": [plane]}, "routes": routes, "fixtures": [{"fixture_id": "FX-1", "x_mm": 0., "y_mm": 0.}]}}
    return data, payload


def test_complete_evidence_closes_both_links_and_keeps_their_assumptions():
    data, payload = _case()
    before = json.dumps([data.spec_json, data.calc_results, payload], sort_keys=True)
    review = evidence.review_source_gaps(data, payload)
    assert review.codes == {evidence.FASCIA_PRICE, evidence.ROUTE_TAKEOFF} and not review.withheld
    pipe = review.get(evidence.ROUTE_TAKEOFF).to_payload()
    assert pipe["evidence"]["route_count"] == 2 and pipe["evidence"]["length_m"] == pytest.approx(6.201)
    assert pipe["evidence"]["endpoints"] == {"fixture": 1, "pipe": 2, "terminal": 1}
    assert pipe["assumptions"][0] | {"reason": ""} == {
        "name": "pipe_material_allowance", "status": "ASSUMED", "value": 10, "unit": "%", "source": RULE,
        "reason": "", "brief_path": None}
    rate = review.get(evidence.FASCIA_PRICE).to_payload()["assumptions"][0]
    assert (rate["status"], rate["value"], rate["unit"]) == ("PROVISIONAL", 165., "THB/m")
    assert all(row.remaining for row in review.resolved)
    assert json.dumps([data.spec_json, data.calc_results, payload], sort_keys=True) == before


def test_an_older_run_without_a_budget_keeps_its_original_warnings():
    data, payload = _case()
    del data.spec_json["boq_budget"]
    review = evidence.review_source_gaps(data, payload)
    assert not review.resolved and not review.narrowed and not review.withheld


def _pipe(rows, key, field="ref"):
    return next(row for row in rows if row[field] == key)


@pytest.mark.parametrize(("damage", "reason"), [
    ("boq_quantity", "register 3.201 m, BOQ 3.202 m"), ("boq_missing", "DRAIN-01: no BOQ row"),
    ("boq_rate", "for another pipe"), ("boq_price", "no usable provisional rate"), ("moved", "CAD 3.2104 m"),
    ("no_z", "no XYZ level"), ("extra_route", "differ on 1 pipes"), ("twice", "duplicate identity"),
    ("model", "another sanitary model"), ("size", "size or material"), ("system", "system vent"),
    ("terminal", "STACK-OUT-01: the end meets"), ("fixture", "DRAIN-01: the start meets"),
    ("schematic", "no complete XYZ length"),
])
def test_contradictory_pipe_evidence_keeps_the_warning_and_names_the_item(damage, reason):
    data, payload = _case()
    items = data.spec_json["boq_budget"]["items"]
    register = data.calc_results["sanitary"]["route_measurements"]
    routes, fixtures = payload["composition"]["routes"], payload["composition"]["fixtures"]
    if damage == "boq_quantity":
        _pipe(items, "DRAIN-01")["quantity"] = 3.202
    elif damage == "boq_missing":
        items.remove(_pipe(items, "DRAIN-01"))
    elif damage == "boq_rate":
        _pipe(items, "DRAIN-01")["code"] = "SAN-PVC-4"
    elif damage == "boq_price":
        _pipe(items, "DRAIN-01")["unit_price_thb"] = float("nan")
    elif damage == "moved":
        routes[0]["vertices"][1]["z_mm"] = -210.
    elif damage == "no_z":
        routes[0]["vertices"][0]["z_mm"] = None
    elif damage == "extra_route":
        routes.append(dict(routes[0], source_route_id="DRAIN-02"))
    elif damage == "twice":
        routes.append(deepcopy(routes[0]))
    elif damage == "model":
        register["model_hash"] = "m2"
    elif damage == "size":
        routes[0]["diameter_mm"] = 100.
    elif damage == "system":
        routes[0]["route_type"] = "vent"
    elif damage == "terminal":
        del register["designed_terminal"]
    elif damage == "fixture":
        fixtures[0]["x_mm"] = 500.
    else:
        register["rows"][0]["length_basis"] = "schematic_riser"
    review = evidence.review_source_gaps(data, payload)
    assert evidence.ROUTE_TAKEOFF not in review.codes and evidence.FASCIA_PRICE in review.codes
    assert reason in review.withheld[evidence.ROUTE_TAKEOFF]
    assert review.withheld[evidence.ROUTE_TAKEOFF][:60] in review.narrowed[evidence.ROUTE_TAKEOFF]


_NOT_A_NUMBER = [True, None, "110.5", float("nan"), float("inf"), float("-inf")]


@pytest.mark.parametrize("price", [*_NOT_A_NUMBER, 0, 0., -110.5])
def test_a_pipe_rate_must_be_a_finite_positive_number(price):
    data, payload = _case()
    _pipe(data.spec_json["boq_budget"]["items"], "DRAIN-01")["unit_price_thb"] = price
    review = evidence.review_source_gaps(data, payload)
    assert evidence.ROUTE_TAKEOFF not in review.codes
    assert "DRAIN-01: no usable provisional rate" in review.withheld[evidence.ROUTE_TAKEOFF]


@pytest.mark.parametrize("axis", ["x_mm", "y_mm", "z_mm"])
@pytest.mark.parametrize("value", _NOT_A_NUMBER)
def test_a_pipe_vertex_needs_three_finite_numbers(axis, value):
    data, payload = _case()
    payload["composition"]["routes"][0]["vertices"][1][axis] = value
    review = evidence.review_source_gaps(data, payload)
    assert evidence.ROUTE_TAKEOFF not in review.codes
    assert "DRAIN-01: a vertex has no XYZ level" in review.withheld[evidence.ROUTE_TAKEOFF]


@pytest.mark.parametrize("damage", ["length", "other_roof", "edge"])
def test_fascia_needs_the_same_roof_edge_length_and_rate(damage):
    data, payload = _case()
    row = _pipe(data.spec_json["boq_budget"]["items"], "fascia.roof-1")
    if damage == "length":
        row["quantity"] += .001
    elif damage == "other_roof":
        row["ref"] = "fascia.roof-2"
    else:
        payload["composition"]["roof"]["planes"][0]["properties"]["edge_trim"]["checksum"] = "changed"
    review = evidence.review_source_gaps(data, payload)
    assert review.codes == {evidence.ROUTE_TAKEOFF} and set(review.withheld) == {evidence.FASCIA_PRICE}


def test_evidence_never_crosses_runs_or_survives_an_invalid_drawing():
    data, payload = _case()
    data.spec_json["boq_budget"]["run"] = "another"
    review = evidence.review_source_gaps(data, payload)
    assert not review.codes and set(review.withheld) == {evidence.FASCIA_PRICE, evidence.ROUTE_TAKEOFF}
    data, payload = _case()
    payload["validation"]["errors"] = [{"code": "sanitary_route_parity"}]
    assert not evidence.review_source_gaps(data, payload).codes
    payload["lineage"]["design_run_id"] = "another"
    with pytest.raises(ValueError, match="belongs to run another"):
        evidence.review_source_gaps(data, payload)


def test_a_roof_draft_refines_the_explanation_but_never_closes_review_items(monkeypatch):
    design = {
        "drafted": ["fascia", "footprint", "soffit"],
        "soffit": {"code": "ARCH-SOFFIT-V3", "board_mm": 4., "frame_mm": 25., "underside_mm": 2800.},
        "fascia": {"code": "ARCH-FASCIA-8", "board_mm": 16., "height_mm": 200.},
        "footprint": {"corners_mm": [[0, 0], [1, 0], [1, 1], [0, 1]]}}
    designs = {"roof-1": design}
    monkeypatch.setattr("app.services.calculators.roof_draft_design.read_draft_design",
                        lambda plane: designs.get(plane["id"]))
    data, payload = _case()
    planes = payload["composition"]["roof"]["planes"]
    del data.spec_json["boq_budget"]
    review = evidence.review_source_gaps(data, payload)
    assert not review.codes
    for code in (evidence.SOFFIT, evidence.FOOTPRINT):
        assert "DRAFT" in review.narrowed[code] and "Verify" in review.narrowed[code]
        assert not review.get(code)
    assert "fixings and wind uplift need engineer input" in review.narrowed[evidence.FASCIA_FIXING]
    assert "ROOF_STRUCTURE_NEEDS_ENGINEER_INPUT" not in {*review.codes, *review.narrowed}
    # The second roof declares the soffit gap but has no draft. One solved roof cannot answer for both.
    planes.append({"id": "roof-2", "properties": {"gaps": [evidence.SOFFIT]}})
    partial = evidence.review_source_gaps(data, payload)
    assert not partial.codes
    assert evidence.SOFFIT not in partial.narrowed and evidence.FOOTPRINT in partial.narrowed
    design["drafted"].remove("footprint")
    missing = evidence.review_source_gaps(data, payload)
    assert not missing.codes and evidence.FOOTPRINT not in missing.narrowed


def test_measured_headroom_shortens_the_stair_warning_without_closing_it(monkeypatch):
    data, payload = _case()
    payload["composition"]["stair_shafts"] = [{"id": "S1", "properties": {
        "stair_geometry": {"geometry_sha256": "g", "headroom": {"minimum_mm": 1900.}}}}]
    data.spec_json["hip_stair_clearance"] = {"frozen": True}
    result = {"status": "PASS", "gaps": [], "shaft_id": "S1", "geometry_sha256": "g", "lowest": {"clear_mm": 2650.9}}
    monkeypatch.setattr("app.services.hip_preliminary.read_stair_clearance", lambda spec, run: result)
    review = evidence.review_source_gaps(data, payload)
    assert "2650 mm against 1900 mm" in review.narrowed[evidence.STAIR_DETAIL]
    assert "guard/finish" in review.narrowed[evidence.STAIR_DETAIL] and evidence.STAIR_DETAIL not in review.codes
    for change in ({"status": "FAIL"}, {"geometry_sha256": "old"}, {"gaps": ["STAIR_ROOF_COVERAGE"]}):
        monkeypatch.setattr("app.services.hip_preliminary.read_stair_clearance", lambda spec, run, c=change: result | c)
        assert evidence.STAIR_DETAIL not in evidence.review_source_gaps(data, payload).narrowed


@pytest.fixture(scope="module")
def drawing():
    path = Path(__file__).parents[1] / "fixtures/phase28i_floor_plate_api_one_floor_20261106.zip"
    with ZipFile(io.BytesIO(path.read_bytes())) as archive:
        return json.loads(archive.read("proofs/drawing_set_model.json"))


def test_the_contract_drops_only_closed_codes_and_never_upgrades_a_status(drawing):
    before = deepcopy(drawing)
    base = build_cad_package_contract(drawing, sanitary_presentation=build_sanitary_schedule_presentation(drawing))
    closed = evidence.ResolvedGap(evidence.ROUTE_TAKEOFF, "P-SANITARY.dxf", "p", "b", {})
    host = "SANITARY_FIXTURE_HOST_SOURCE_GAP"
    review = evidence.SourceGapReview(drawing["lineage"]["design_run_id"], (closed,), {host: "Shorter message."})
    package = build_cad_package_contract(
        drawing, sanitary_presentation=build_sanitary_schedule_presentation(drawing), gap_review=review)
    codes = lambda p: {gap.code for file in p.files for gap in file.gaps}  # noqa: E731
    assert evidence.ROUTE_TAKEOFF in codes(base) and codes(base) - codes(package) == {evidence.ROUTE_TAKEOFF}
    messages = {gap.code: gap.message for file in package.files for gap in file.gaps}
    assert messages[host] == "Shorter message."
    assert not any(evidence.ROUTE_TAKEOFF in sheet.gap_codes for file in package.files for sheet in file.sheets)
    assert not any(evidence.ROUTE_TAKEOFF == row.gap_code for file in package.files
                   for sheet in file.sheets for row in sheet.basis_note_rows)
    assert [f.final_status for f in package.files] == [f.final_status for f in base.files]
    old = {s.sheet_id: s.source_status for f in base.files for s in f.sheets}
    assert all(old[s.sheet_id] == s.source_status for f in package.files for s in f.sheets if s.sheet_id in old)
    assert drawing == before
    with pytest.raises(ValueError, match="different design run"):
        build_cad_package_contract(drawing, gap_review=evidence.SourceGapReview("another", (closed,)))


def test_a_closed_takeoff_keeps_the_schedule_text_that_the_package_reader_requires(monkeypatch):
    """The ledger may close a code. P-602 must still print the note that the saved package is checked against."""
    from app.services.generators import dxf_generator
    from app.services.generators.base import DXFRouteInput
    from tests.generators.test_batch_b_source_dims import _make_auxiliary_input
    from tests.helpers.declared_trace_sources import declared_trace_id, real_trace_export

    source = _make_auxiliary_input()
    identity = str(declared_trace_id("batch-b", "route:drain"))
    source.dxf_composition.routes = [DXFRouteInput.from_dict({
        "route_id": identity, "route_type": "drainage", "floor_number": 1, "diameter_mm": 50., "material": "PVC",
        "vertices": [{"x_mm": 1200., "y_mm": 1200., "z_mm": -100.}, {"x_mm": 3000., "y_mm": 1200., "z_mm": -120.}],
        "source_status": "preliminary", "direction_label": "OUT",
        "source_ref": {"source_table": "declared_unit_routes", "source_id": identity, "display_id": "L01-DR-01"}})]

    def package(*closed):
        monkeypatch.setattr(dxf_generator, "review_source_gaps", lambda _data, payload: evidence.SourceGapReview(
            str(payload["lineage"]["design_run_id"]), closed))
        with ZipFile(io.BytesIO(real_trace_export(source, fresh=True))) as archive:
            ledger = json.loads(archive.read("proofs/engineering_gaps.json"))
            truth = json.loads(archive.read("proofs/cad_discipline_truth.json"))
        schedule = [row for row in truth["checks"] if "pipe_route_schedule" in row["check"]]
        assert schedule
        return {row["code"] for row in ledger["gaps"]}, all(row["pass"] for row in schedule)

    assert evidence.ROUTE_TAKEOFF in package()[0]
    codes, readable = package(evidence.ResolvedGap(
        evidence.ROUTE_TAKEOFF, "P-SANITARY.dxf", "routes", "unit", {"route_count": 1, "length_m": 1.8}))
    assert evidence.ROUTE_TAKEOFF not in codes and readable
