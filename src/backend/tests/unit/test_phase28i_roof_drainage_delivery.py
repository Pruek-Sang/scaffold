"""Same explicit roof source must survive every actual document consumer."""
import asyncio
from copy import deepcopy
import json
import math
import uuid
import io
from zipfile import ZipFile

import fitz
import ezdxf
import pytest
from tests.helpers.report_roof_drainage import (
    _declare_hydraulic_source, _declared_conveyance, _add_physical_run_paths,
)
from ezdxf import bbox
from ezdxf.math import BoundingBox2d
from pypdf import PdfReader, PdfWriter
from pypdf.generic import ContentStream, NumberObject

from app.services.generators.base import DXFCompositionInput, GeneratorInput
from app.services.generators.drawing_set_model import _validate_site_roof_and_footings
from app.services.generators.geometry_loader import load_geometry
from app.services.generators.roof_plan_generator import RoofPlanGenerator
from app.services.generators.roof_drainage_model import validate_roof_drainage_layout
from tests.generators.test_batch_b_source_dims import _make_auxiliary_input
from tests.helpers.declared_trace_sources import real_trace_export
from tests.helpers.report_roof_drainage import (
    declare_notched_split_drainage, explicit_plan_layout, pdf_source_payload, verify_pdf_drainage,
)
from tests.unit.test_phase28i_roof_source_eligibility import actual as actual
from tests.unit.test_phase28i_roof_source_eligibility import roof_document, roof_score, saved, tags


@pytest.fixture
def plane(actual):
    manifest,bundle = actual
    model = json.loads(bundle[manifest["drawing_set"]["proofs"]["model"]])
    source = deepcopy(model["composition"]["roof"]["planes"][0])
    source["properties"]["drainage_layout"] = explicit_plan_layout(source)
    return source


def test_draft_eave_layout_uses_selected_outlets_and_frozen_faces(plane):
    from app.services.calculators.roof_drainage_draft import (
        freeze_eave_drainage,
        propose_eave_drainage,
        without_verified_eave_drainage,
    )

    reference = plane["properties"].pop("drainage_layout")
    before = deepcopy(plane)
    outlets = {row["id"].removeprefix("DP-"): (tuple(row["position_mm"]), row["diameter_mm"])
               for row in reference["outlets"]}
    draft = propose_eave_drainage(plane, outlets)
    assert plane == before
    assert draft["gutters"] == reference["gutters"]
    assert draft["outlets"] == reference["outlets"]
    assert draft["source_status"] == "derived_preliminary"
    candidate = deepcopy(plane)
    candidate["properties"]["drainage_layout"] = draft
    assert validate_roof_drainage_layout(candidate) is not None
    assert load_geometry(pdf_source_payload(candidate)).roof_planes[0].drainage_layout == draft
    face = next(iter(outlets))
    with pytest.raises(ValueError, match="outlets"):
        propose_eave_drainage(plane, {**outlets, face: ((-100000., -100000.), 90.)})
    with pytest.raises(ValueError, match="cannot be replaced"):
        propose_eave_drainage(candidate, outlets)
    stored = pdf_source_payload(plane)
    roof = stored["roof_planes"][0]
    roof.update(source="ai", status="preliminary", design_run_id=None)
    snapshot = {"ancillary_geometry": stored}
    frozen = freeze_eave_drainage(snapshot, {roof["id"]: outlets})
    # Round-trip through the same JSON representation used by a saved run.
    frozen = json.loads(json.dumps(frozen))
    assert without_verified_eave_drainage(frozen) == snapshot
    wrong_level = deepcopy(frozen)
    wrong_level["ancillary_geometry"]["roof_plane_boundary_vertices"][0]["z_m"] += .02
    with pytest.raises(ValueError, match="boundary differs"):
        without_verified_eave_drainage(wrong_level)
    frozen["ancillary_geometry"]["roof_planes"][0]["properties"]["drainage_layout"]["outlets"][0]["diameter_mm"] += 1
    with pytest.raises(ValueError, match="differs from its source"):
        without_verified_eave_drainage(frozen)
    roof["status"] = "verified"
    with pytest.raises(ValueError, match="protected roof"):
        freeze_eave_drainage(snapshot, {roof["id"]: outlets})


def test_pdf_source_adapter_preserves_explicit_layout_and_own_identity(plane):
    payload = pdf_source_payload(plane)
    before = deepcopy(payload)
    first = load_geometry(payload).roof_planes[0]
    assert getattr(first,"drainage_layout",None) == plane["properties"]["drainage_layout"], "ROOF_PDF_ADAPTER_DROPS_LAYOUT"
    assert first.roof_plane_id == str(plane["id"]), "ROOF_PDF_ADAPTER_DROPS_ID"
    first.drainage_layout["outlets"][0]["diameter_mm"] += 10
    assert payload == before
    assert load_geometry(payload).roof_planes[0].drainage_layout == plane["properties"]["drainage_layout"]


def test_eave_draft_binds_declared_hydraulics_to_new_layout_and_replays(plane, hydraulic_source):
    from app.services.calculators.roof_drainage_draft import (
        DRAFT_SCHEMA,
        freeze_eave_drainage,
        without_verified_eave_drainage,
    )

    layout = plane["properties"].pop("drainage_layout")
    plane["properties"].pop("drainage_hydraulics")
    outlets = {row["id"].removeprefix("DP-"): [row["position_mm"], row["diameter_mm"]]
               for row in layout["outlets"]}
    fields = ("rainfall_intensity_mm_h", "runoff_coeff", "basis_ref", "outlet_capacities")
    hydraulics = {key: deepcopy(hydraulic_source[key]) for key in fields}
    stored = pdf_source_payload(plane)
    roof = stored["roof_planes"][0]
    roof.update(source="ai", status="preliminary", design_run_id=None)
    snapshot = {"ancillary_geometry": stored}
    declaration = {roof["id"]: {"schema": DRAFT_SCHEMA, "outlets": outlets, "hydraulics": hydraulics}}
    frozen = json.loads(json.dumps(freeze_eave_drainage(snapshot, declaration)))
    props = frozen["ancillary_geometry"]["roof_planes"][0]["properties"]
    assert props["drainage_hydraulics"]["layout_sha256"] != hydraulic_source["layout_sha256"]
    report = load_geometry(frozen["ancillary_geometry"]).roof_planes[0].drainage_hydraulics
    assert report.rainfall_intensity_mm_h == 120.
    assert report.outlets[1].capacity_lpm == .5
    assert not report.outlets[1].meets_design_flow
    assert without_verified_eave_drainage(frozen) == snapshot
    props["drainage_hydraulics"]["rainfall_intensity_mm_h"] = 1.
    with pytest.raises(ValueError, match="differs from its source"):
        without_verified_eave_drainage(frozen)
    hydraulics["outlet_capacities"].pop()
    with pytest.raises(ValueError, match="missing ratings"):
        freeze_eave_drainage(snapshot, declaration)



@pytest.fixture
def hydraulic_source(plane):
    return _declare_hydraulic_source(plane)



@pytest.mark.parametrize(("capacity", "status"), [(None, None), (1., False), (10000., True)])
def test_separate_terminal_runs_are_combined_at_shared_receiver(plane, hydraulic_source, capacity, status):
    source = _declared_conveyance(plane)
    source["runs"].pop()
    for run in source["runs"]:
        del run["next_run_id"]
        run["receiver_ref"] = "UNIT RECEIVER ST-1"
    hydraulic_source["conveyance"] = source
    if capacity is not None:
        source["receiver_ratings"] = [
            {"id": "UNIT RECEIVER ST-1", "capacity_lpm": capacity, "capacity_ref": "UNIT RECEIVER RATING"},
        ]
    report = load_geometry(pdf_source_payload(plane)).roof_planes[0].drainage_hydraulics
    (receiver,) = report.conveyance.receivers
    assert receiver.receiver_ref == "UNIT RECEIVER ST-1"
    assert receiver.terminal_run_ids == ("DROP-1", "DROP-2")
    assert receiver.design_flow_lpm == pytest.approx(sum(row.design_flow_lpm for row in report.outlets))
    assert receiver.capacity_lpm == capacity
    assert receiver.meets_design_flow is status


@pytest.mark.parametrize(("drop", "valid"), [(80., True), (-80., False), (0., False), (1., False)])
def test_gutter_grade_must_fall_toward_actual_terminal_outlet(plane, hydraulic_source, drop, valid):
    source = _declared_conveyance(plane)
    layout = plane["properties"]["drainage_layout"]
    source["gutter_grades"] = [
        {"id": gutter["id"], "outlet_id": outlet["id"], "endpoint_z_mm": [5800. + drop, 5800.],
         "minimum_slope": .003, "basis_ref": "Analytic grade check, not site criteria"}
        for gutter, outlet in zip(layout["gutters"], layout["outlets"], strict=True)
    ]
    hydraulic_source["conveyance"] = source
    if not valid:
        with pytest.raises(ValueError, match="minimum slope toward outlet"):
            load_geometry(pdf_source_payload(plane))
        return
    report = load_geometry(pdf_source_payload(plane)).roof_planes[0].drainage_hydraulics
    grades = {grade.gutter_id: grade for grade in report.conveyance.gutter_grades}
    for gutter, outlet in zip(layout["gutters"], layout["outlets"], strict=True):
        grade = grades[gutter["id"]]
        assert grade.outlet_id == outlet["id"]
        assert grade.slope == pytest.approx(drop / math.dist(*gutter["points_mm"]))



def test_hydraulic_evidence_separates_missing_sources_from_capacity_shortfalls(plane, hydraulic_source):
    from app.services.generators.roof_drainage_model import roof_hydraulic_evidence

    layout = plane["properties"]["drainage_layout"]
    source = _declared_conveyance(plane)
    hydraulic_source["conveyance"] = source
    source["gutter_grades"] = [
        {"id": gutter["id"], "outlet_id": outlet["id"], "endpoint_z_mm": [5880., 5800.],
         "minimum_slope": .003, "basis_ref": "Analytic gutter grade"}
        for gutter, outlet in zip(layout["gutters"], layout["outlets"], strict=True)
    ]
    source["vertical_drops"] = [
        {**link, "bottom_z_mm": 200., "basis_ref": "Analytic lower connection"}
        for link in source["outlet_links"]
    ]
    _add_physical_run_paths(source, layout)

    def evidence():
        report = load_geometry(pdf_source_payload(plane)).roof_planes[0].drainage_hydraulics
        return roof_hydraulic_evidence(report)

    incomplete = evidence()
    assert incomplete["missing"] == {"receiver_ratings": ["UNIT RECEIVER ST-1"],
                                     "run_slopes": ["OUT-0", "OUT-1"]}
    assert not incomplete["passes"]

    rating = {"id": "UNIT RECEIVER ST-1", "capacity_lpm": 1000., "capacity_ref": "Analytic receiver"}
    source["receiver_ratings"] = [rating]
    for route in source["run_paths"]:
        if route["id"].startswith("OUT-"):
            route.update(minimum_slope=.001, minimum_slope_basis_ref="Analytic run grade")
    for row in (*source["runs"], *source["gutter_ratings"], *hydraulic_source["outlet_capacities"]):
        row["capacity_lpm"] = 1000.
    assert evidence() == {"scope": "declared_connected_hydraulics", "missing": {}, "shortfalls": {}, "passes": True}

    from app.services.generators.roof_drainage_model import plane_roof_gap_codes

    geometry_gaps = plane["properties"]["solved_geometry"]["gaps"]
    assert "ROOF_DRAINAGE_NEEDS_ENGINEER_INPUT" in geometry_gaps
    assert set(plane_roof_gap_codes(plane, geometry_gaps)) == set(geometry_gaps) - {"ROOF_DRAINAGE_NEEDS_ENGINEER_INPUT"}

    rating["capacity_lpm"] = 1.
    assert set(plane_roof_gap_codes(plane, geometry_gaps)) == set(geometry_gaps)
    shortfall = evidence()
    assert shortfall["missing"] == {}
    assert shortfall["shortfalls"] == {"receivers": ["UNIT RECEIVER ST-1"]}
    assert not shortfall["passes"]


@pytest.mark.parametrize(("change", "message"), [
    (None, None), ("off_edge", "lies off the gutter"), ("wrong_fascia", "does not coincide"),
    ("height", "outside its fascia face"), ("spacing", "spacing exceeds"),
    ("end", "unsupported gutter end"), ("missing", "every source gutter needs"),
])
def test_bracket_checks_use_frozen_fascia_and_real_stations(plane, hydraulic_source, change, message):
    from app.services.calculators.roof_geometry import build_roof_edge_trim
    from tests.helpers.report_roof_drainage import analytic_fascia_fixings

    props = plane["properties"]
    props["edge_trim"] = build_roof_edge_trim(props["solved_geometry"], fascia_drop_mm=200.,
                                              source_status="explicit_design_input")
    declarations = analytic_fascia_fixings(props["drainage_layout"], props["edge_trim"])
    first, second = declarations
    hydraulic_source["conveyance"] = {**_declared_conveyance(plane), "gutter_fixings": declarations}
    if change == "off_edge":
        first["points_mm"][0][1] += 900
        first["points_mm"][0][0] += 900
    elif change == "wrong_fascia":
        first["fascia_id"] = second["fascia_id"]
    elif change == "height":
        first["points_mm"][0][2] += 300
    elif change == "spacing":
        first["points_mm"].pop(1)
    elif change == "end":
        first["maximum_end_mm"] = 80.
    elif change == "missing":
        declarations.pop()
    if message is not None:
        with pytest.raises(ValueError, match=message):
            load_geometry(pdf_source_payload(plane))
        return
    report = load_geometry(pdf_source_payload(plane)).roof_planes[0].drainage_hydraulics
    findings = {row.gutter_id: row for row in report.conveyance.gutter_fixings}
    for declaration in declarations:
        found = findings[declaration["id"]]
        assert found.fascia_id == declaration["fascia_id"]
        assert found.fascia_checksum == props["edge_trim"]["checksum"]
        assert found.observed_end_mm == pytest.approx(100.)
        assert found.observed_spacing_mm == pytest.approx(
            max(math.dist(first, second) for first, second in zip(declaration["points_mm"], declaration["points_mm"][1:]))
        )


@pytest.mark.parametrize(("change", "message"), [
    (None, None), ("shortfall", None), ("disconnected", "does not reach"),
    ("crest", "rated head"), ("uphill", "must fall continuously"),
    ("primary", "separate connection"), ("off_gutter", "on its gutter"),
    ("missing", "every gutter needs"),
])
def test_overflow_is_rated_for_full_gutter_flow_and_bound_to_independent_receiver(
    plane, hydraulic_source, change, message,
):
    from app.services.generators.roof_drainage_model import roof_hydraulic_evidence
    from tests.helpers.report_roof_drainage import analytic_overflow

    layout = plane["properties"]["drainage_layout"]
    conveyance = _declared_conveyance(plane)
    conveyance["gutter_grades"] = [
        {"id": gutter["id"], "outlet_id": outlet["id"], "endpoint_z_mm": [5880., 5800.],
         "minimum_slope": .003, "basis_ref": "Analytical gutter grade"}
        for gutter, outlet in zip(layout["gutters"], layout["outlets"], strict=True)
    ]
    conveyance["vertical_drops"] = [
        {**link, "bottom_z_mm": 200., "basis_ref": "Analytical lower connection"}
        for link in conveyance["outlet_links"]
    ]
    _add_physical_run_paths(conveyance, layout)
    routes, receivers = analytic_overflow(layout, conveyance)
    conveyance.update(overflow_routes=routes, overflow_receivers=receivers)
    hydraulic_source["conveyance"] = conveyance
    if change == "shortfall":
        receivers[0]["capacity_lpm"] = .5
    elif change == "disconnected":
        receivers[0]["point_mm"][0] += 100
    elif change == "crest":
        routes[0]["maximum_water_z_mm"] -= 25
    elif change == "uphill":
        routes[0]["points_mm"].insert(1, [1000., 2000., 9999.])
    elif change == "primary":
        receivers[0]["id"] = conveyance["receiver_points"][0]["id"]
    elif change == "off_gutter":
        for i in (0, 1):
            routes[0]["points_mm"][0][i] += 100
    elif change == "missing":
        routes.pop()
        receivers.pop()
    if message is not None:
        with pytest.raises(ValueError, match=message):
            load_geometry(pdf_source_payload(plane))
        return
    report = load_geometry(pdf_source_payload(plane)).roof_planes[0].drainage_hydraulics
    by_gutter = {row.gutter_id: row for row in report.conveyance.overflow_checks}
    for route, outlet in zip(routes, report.outlets, strict=True):
        item = by_gutter[route["gutter_id"]]
        assert item.points_mm[-1] == tuple(route["points_mm"][-1])
        assert item.available_head_mm == pytest.approx(40.)
        assert item.design_flow_lpm == pytest.approx(outlet.design_flow_lpm)
    expected_shortfall = [routes[0]["gutter_id"]] if change == "shortfall" else []
    assert roof_hydraulic_evidence(report)["shortfalls"].get("overflow", []) == expected_shortfall


@pytest.mark.parametrize("defect", [None, "wrong_run", "uphill", "missing", "physical", "disconnected", "shallow_segment", "missing_slope_basis"])
def test_vertical_drop_connects_to_derived_eave_datum(plane, hydraulic_source, defect):
    source = _declared_conveyance(plane)
    layout = plane["properties"]["drainage_layout"]
    source["gutter_grades"] = [
        {"id": gutter["id"], "outlet_id": outlet["id"], "endpoint_z_mm": [5880., 5800.],
         "minimum_slope": .003, "basis_ref": "Analytic grade"}
        for gutter, outlet in zip(layout["gutters"], layout["outlets"], strict=True)
    ]
    drops = [{**link, "bottom_z_mm": 200., "basis_ref": "Analytic lower connection"}
             for link in source["outlet_links"]]
    source["vertical_drops"] = drops
    hydraulic_source["conveyance"] = source
    if defect == "wrong_run":
        drops[0]["run_id"] = "COMMON"
    elif defect == "uphill":
        drops[0]["bottom_z_mm"] = 5900.
    elif defect == "missing":
        drops.pop()
    elif defect in {"physical", "disconnected", "shallow_segment", "missing_slope_basis"}:
        _add_physical_run_paths(source, layout)
        if defect == "physical":
            for path in source["run_paths"]:
                if path["id"].startswith("OUT-"):
                    start, end = path["points_mm"]
                    path["minimum_slope"] = (start[2] - end[2]) / math.dist(start[:2], end[:2]) / 2
                    path["minimum_slope_basis_ref"] = "Analytic segment control"
        if defect == "disconnected":
            source["run_paths"][-1]["points_mm"][-1][0] += 10.
            with pytest.raises(ValueError, match="disconnected downstream endpoint"):
                load_geometry(pdf_source_payload(plane))
            return
        if defect in {"shallow_segment", "missing_slope_basis"}:
            path = source["run_paths"][-1]
            start, end = path["points_mm"]
            point = [(start[0] + end[0]) / 2, (start[1] + end[1]) / 2, start[2] - 0.001]
            path["points_mm"].insert(1, point)
            path["minimum_slope"] = (start[2] - end[2]) / math.dist(start[:2], end[:2]) / 2
            message = "minimum_slope_basis_ref" if defect == "missing_slope_basis" else "below its declared minimum slope"
            if defect == "shallow_segment":
                path["minimum_slope_basis_ref"] = "Analytic segment control"
            with pytest.raises(ValueError, match=message):
                load_geometry(pdf_source_payload(plane))
            return
    if defect in {"wrong_run", "uphill", "missing"}:
        with pytest.raises(ValueError, match="conveyance.vertical_drops"):
            load_geometry(pdf_source_payload(plane))
        return
    report = load_geometry(pdf_source_payload(plane)).roof_planes[0].drainage_hydraulics
    if defect == "physical":
        assert dict(report.conveyance.run_paths_mm)["OUT-0"][-1] == (4000., 4000., 0.)
    assert len(report.conveyance.vertical_drops) == len(layout["outlets"])
    for drop, outlet in zip(report.conveyance.vertical_drops, sorted(layout["outlets"], key=lambda r: r["id"]), strict=True):
        assert drop.outlet_id == outlet["id"]
        assert drop.position_mm == tuple(outlet["position_mm"])
        assert (drop.top_z_mm, drop.bottom_z_mm) == (5800., 200.)


def test_hydraulics_checks_rated_gutters_and_combined_discharge(plane, hydraulic_source):
    source = _declared_conveyance(plane)
    hydraulic_source["conveyance"] = source
    report = load_geometry(pdf_source_payload(plane)).roof_planes[0].drainage_hydraulics
    assert getattr(report, "conveyance", None) is not None, "SHARED_ROOF_RUN_CAPACITY_IGNORED"
    vertices = plane["vertices"]
    width, depth = [max(p[i] for p in vertices)-min(p[i] for p in vertices) for i in (0, 1)]
    flow_lpm = width*depth/2_000_000*1.5
    assert [(g.id, g.capacity_lpm) for g in report.conveyance.gutters] == [
        (row["id"], 100) for row in source["gutter_ratings"]]
    assert all(g.design_flow_lpm == pytest.approx(flow_lpm) for g in report.conveyance.gutters)
    runs = {row.id: row for row in report.conveyance.runs}
    assert set(runs) == {"DROP-1", "DROP-2", "COMMON"}
    assert runs["DROP-1"].design_flow_lpm == runs["DROP-2"].design_flow_lpm == pytest.approx(flow_lpm)
    assert runs["COMMON"].design_flow_lpm == pytest.approx(2*flow_lpm)
    assert runs["COMMON"].capacity_lpm == 50 and not runs["COMMON"].meets_design_flow
    assert runs["COMMON"].receiver_ref == "UNIT RECEIVER ST-1"
    assert report.outlets[1].capacity_lpm == .5  # Not an upstream cap on design flow.


@pytest.fixture
def split_roof():
    from app.services.calculators.roof_geometry import solve_declared_gable_roof

    solved = solve_declared_gable_roof(
        footprint_mm=[(2500., 3500.), (8000., 3500.), (8000., 12000.), (6500., 12000.),
                      (6500., 6500.), (4000., 6500.), (4000., 12000.), (2500., 12000.)],
        roof_type="gable_roof", slope_deg=10., eave_elevation_mm=5800., overhang_mm=0.,
    )
    plane = {"id": str(uuid.uuid4()), "label": "Split test gable", "material": "concrete_tile",
             "roof_type_code": "gable_roof", "vertices": [point[:2] for point in solved["boundary_mm"]],
             "properties": {"solved_geometry": solved, "gaps": solved["gaps"]}}
    layout, hydraulic = declare_notched_split_drainage(plane)
    return plane, layout, hydraulic


def test_split_catchments_bind_areas_and_combined_run(split_roof):
    plane, layout, hydraulic = split_roof
    hydraulic["conveyance"] = {
        "gutter_ratings": [
            {"id": row["id"], "capacity_lpm": 20., "capacity_ref": "DECLARED TEST GUTTER"}
            for row in layout["gutters"]
        ],
        "outlet_links": [{"outlet_id": row["id"], "run_id": "COMMON"} for row in layout["outlets"]],
        "runs": [{"id": "COMMON", "capacity_lpm": 24., "capacity_ref": "DECLARED TEST DISCHARGE",
                  "receiver_ref": "DECLARED TEST RECEIVER"}],
    }
    report = load_geometry(pdf_source_payload(plane)).roof_planes[0].drainage_hydraulics
    assert {item.outlet_id: item.catchment_area_m2 for item in report.outlets} == {
        "DP-W-LOW": 4.125, "DP-W-UP": 12.375, "DP-E-LOW": 4.125, "DP-E-UP": 12.375,
    }
    assert [item.design_flow_lpm for item in report.outlets] == pytest.approx([3.3, 9.9, 3.3, 9.9])
    assert [item.design_flow_lpm for item in report.conveyance.gutters] == pytest.approx([3.3, 9.9, 3.3, 9.9])
    (run,) = report.conveyance.runs
    assert run.design_flow_lpm == pytest.approx(26.4)
    assert run.capacity_lpm == 24. and not run.meets_design_flow


@pytest.mark.parametrize(("defect", "error"), [
    ("uncovered", r"flow_paths.*does not cover"),
    ("overlap", r"catchment_mm.*overlaps"),
    ("outside", r"catchment_mm.*outside"),
    ("bad_ring", r"catchment_mm.*simple polygon"),
    ("wrong_path", r"points_mm.*leaves the declared catchment"),
    ("wrong_receiver", r"points_mm.*leaves the declared catchment"),
    ("old_schema", r"catchment_mm.*requires layout version 2"),
])
def test_split_catchment_rejects_invalid_ownership(split_roof, defect, error):
    plane, layout, _ = split_roof
    low, upper = layout["flow_paths"][:2]
    if defect == "uncovered":
        upper["catchment_mm"][0][1] = upper["catchment_mm"][1][1] = 5100.
    elif defect == "overlap":
        upper["catchment_mm"][0][1] = upper["catchment_mm"][1][1] = 4900.
    elif defect == "outside":
        low["catchment_mm"][1][0] += 25.
    elif defect == "bad_ring":
        ring = low["catchment_mm"]
        ring[1], ring[2] = ring[2], ring[1]
    elif defect == "wrong_path":
        low["points_mm"].insert(1, [3000., 5700.])
    elif defect == "wrong_receiver":
        low["gutter_id"], low["outlet_id"] = upper["gutter_id"], upper["outlet_id"]
        low["points_mm"][-1] = upper["points_mm"][-1]
    else:
        layout["schema"] = "scaffold.roof_drainage_layout/1"
    with pytest.raises(ValueError, match=f"ROOF_DRAINAGE_SOURCE.*{error}"):
        validate_roof_drainage_layout(plane)


@pytest.mark.parametrize(("corruption", "error"), [
    ("missing_gutter", "gutter_ratings"),
    ("missing_outlet", "outlet_links"),
    ("foreign_run", "next_run_id"),
    ("cycle", "cycle"),
    ("missing_receiver", "receiver_ref"),
    ("unreachable", "unreachable"),
])
def test_hydraulics_rejects_invalid_conveyance_at_saved_source_boundary(plane, hydraulic_source, corruption, error):
    source = _declared_conveyance(plane)
    hydraulic_source["conveyance"] = source
    if corruption == "missing_gutter":
        source["gutter_ratings"].pop()
    elif corruption == "missing_outlet":
        source["outlet_links"].pop()
    elif corruption == "foreign_run":
        source["runs"][0]["next_run_id"] = "NOT-IN-SOURCE"
    elif corruption == "cycle":
        source["runs"][0]["next_run_id"] = "DROP-2"
        source["runs"][1]["next_run_id"] = "DROP-1"
    elif corruption == "missing_receiver":
        del source["runs"][2]["receiver_ref"]
    else:
        source["runs"].append({**source["runs"][2], "id": "UNCONNECTED"})
    with pytest.raises(ValueError, match=f"ROOF_HYDRAULIC_SOURCE.*{error}"):
        load_geometry(pdf_source_payload(plane))


@pytest.mark.parametrize(("defect", "field"), [
    ("unknown", "id"), ("duplicate", "id"), ("no_reference", "capacity_ref"),
    ("nonfinite", "capacity_lpm"),
])
def test_receiver_ratings_reject_unbound_or_invalid_source(plane, hydraulic_source, defect, field):
    source = _declared_conveyance(plane)
    rating = {"id": "UNIT RECEIVER ST-1", "capacity_lpm": 55., "capacity_ref": "UNIT SCHEDULE"}
    source["receiver_ratings"] = [rating]
    if defect == "unknown":
        rating["id"] = "OTHER RECEIVER"
    elif defect == "duplicate":
        source["receiver_ratings"].append(dict(rating))
    elif defect == "no_reference":
        rating["capacity_ref"] = " "
    else:
        rating["capacity_lpm"] = float("inf")
    hydraulic_source["conveyance"] = source
    with pytest.raises(ValueError, match=rf"ROOF_HYDRAULIC_SOURCE.*receiver_ratings\[\d+\]\.{field}"):
        load_geometry(pdf_source_payload(plane))


def _write_hydraulic_pair(tmp_path_factory, *, conveyance=False, rated_receiver=False, physical=False):
    source = _make_auxiliary_input()
    plane, = source.dxf_composition.roof.planes
    hydraulic = _declare_hydraulic_source(plane)
    if conveyance:
        hydraulic["conveyance"] = _declared_conveyance(plane)
    if rated_receiver:
        hydraulic["conveyance"]["receiver_ratings"] = [
            {"id": "UNIT RECEIVER ST-1", "capacity_lpm": 55., "capacity_ref": "UNIT RECEIVER SCHEDULE"},
        ]
        layout = plane["properties"]["drainage_layout"]
        hydraulic["conveyance"]["gutter_grades"] = [
            {"id": gutter["id"], "outlet_id": outlet["id"], "endpoint_z_mm": [5880., 5800.],
             "minimum_slope": .003, "basis_ref": "Analytic grade check, not site criteria"}
            for gutter, outlet in zip(layout["gutters"], layout["outlets"], strict=True)
        ]
        hydraulic["conveyance"]["vertical_drops"] = [
            {**link, "bottom_z_mm": 200., "basis_ref": "Analytic lower connection"}
            for link in hydraulic["conveyance"]["outlet_links"]
        ]
        if physical:
            _add_physical_run_paths(hydraulic["conveyance"], layout)
            for path in hydraulic["conveyance"]["run_paths"]:
                if path["id"].startswith("OUT-"):
                    start, end = path["points_mm"]
                    path["minimum_slope"] = (start[2] - end[2]) / math.dist(start[:2], end[:2]) / 2
                    path["minimum_slope_basis_ref"] = "Analytic saved-route grade"
    before = deepcopy(plane)
    root = tmp_path_factory.mktemp("hydraulic-drawing-pair")
    package = root / "hydraulic-roof.zip"
    package.write_bytes(real_trace_export(source, fresh=True))
    with ZipFile(package) as archive:
        bundle = {name: archive.read(name) for name in archive.namelist()}
    source.geometry_data = load_geometry(pdf_source_payload(plane))
    pdf = root / "hydraulic-roof.pdf"
    pdf.write_bytes(asyncio.run(RoofPlanGenerator().generate(source)).content)
    assert plane == before
    # This test gable has two equal projected catchments.
    vertices = plane["vertices"]
    width, depth = [max(p[i] for p in vertices) - min(p[i] for p in vertices) for i in (0, 1)]
    area = width * depth / 2_000_000
    lines = ["OUTLET CAPACITY CHECK | RAIN 120 mm/h | RUNOFF 0.75"]
    for rating, status in zip(hydraulic["outlet_capacities"], ("SUFFICIENT", "SHORTFALL"), strict=True):
        lines.append(f"{rating['outlet_id']} | AREA {area:.9g} m2 | DESIGN {area * 1.5:.9g} L/min"
                     f" | RATED {rating['capacity_lpm']:.9g} L/min | {status}")
    return plane, json.loads(bundle["manifest.json"]), bundle, pdf, lines


@pytest.fixture(scope="module")
def hydraulic_drawing_pair(tmp_path_factory):
    return _write_hydraulic_pair(tmp_path_factory)


@pytest.mark.parametrize("paper_height,side_fits", [(202, True), (100, False)])
def test_two_roof_reports_reflow_as_a_group_without_overlap(paper_height, side_fits):
    from app.services.generators.discipline_dxf_package import _fit_frozen_roof_notes

    doc = ezdxf.new()
    doc.appids.new("SCAFFOLD")
    model = doc.modelspace()
    reports = []
    other_ink = []
    for index, left in enumerate((0, 8000)):
        source_tags = [(1000, f"roof_plane_id=R{index}"), (1000, f"geometry_sha256=HASH{index}")]
        outline = model.add_lwpolyline(
            [(left, 0), (left + 6000, 0), (left + 6000, 8000), (left, 8000)], close=True,
        )
        outline.set_xdata("SCAFFOLD", [(1000, "ROOF_PLANE"), *source_tags])
        other_ink.append(outline)
        for marker in ("ROOF_NOTE", "ROOF_AREA", "ROOF_DRAINAGE_NEEDS_DATA",
                       "ROOF_STRUCTURE_NEEDS_DATA", "ROOF_MATERIAL_NOTE"):
            label = model.add_text(marker.replace("_", " "))
            label.set_xdata("SCAFFOLD", [(1000, marker), *source_tags])
            other_ink.append(label)
        lines = [f"R{index} RUN {row} | DESIGN 50 L/min | RATED 100 L/min | SUFFICIENT" for row in range(16)]
        report = model.add_mtext(r"\P".join(lines))
        report.set_xdata("SCAFFOLD", [(1000, "ROOF_OUTLET_CAPACITY"), *source_tags])
        reports.append((report, lines))

    scale = 100
    _fit_frozen_roof_notes(list(model), scale, (400, paper_height))
    boxes = [bbox.extents([report], fast=False) for report, _ in reports]
    for report, lines in reports:
        assert report.plain_text(split=True) == lines
        assert report.dxf.char_height == 3 * scale
    if side_fits:
        ink_bounds = bbox.extents(other_ink, fast=False)
        assert all(box.extmin.x >= ink_bounds.extmax.x + 2.999 * scale for box in boxes), (ink_bounds, boxes)
    else:
        assert [report.dxf.insert.x for report, _ in reports] == [0, 8000]
        assert [report.dxf.width for report, _ in reports] == [280 * scale] * 2
    assert boxes[0].extmin.y - boxes[1].extmax.y >= scale


def _assert_pdf_note(document, expected):
    """Find one record even when it wraps at the edge of the notes column."""
    matches = []
    for page in document:
        spans = [span for block in page.get_text("dict")["blocks"]
                 for line in block.get("lines", []) for span in line["spans"]]
        for index, start in enumerate(spans):
            text = start["text"].strip()
            record = [start]
            for following in spans[index + 1:]:
                if not text or not expected.startswith(text + " "):
                    break
                x, y = following["origin"]
                if abs(x - start["origin"][0]) > .1 or not 0 < y - record[-1]["origin"][1] <= 20:
                    break
                text += " " + following["text"].strip()
                record.append(following)
            if text == expected:
                matches.append((page, spans, record))
    assert len(matches) == 1, ("PDF_HYDRAULIC_NUMBERS_MISSING_OR_CHANGED", expected)
    page, spans, record = matches[0]
    for span in record:
        bounds = fitz.Rect(span["bbox"])
        assert page.rect.contains(bounds) and span["size"] >= 10.0
        assert span["color"] <= 0x222222
        assert all((bounds & fitz.Rect(other["bbox"])).get_area() <= .1 for other in spans if other is not span)


def _assert_hydraulic_overview(raw, plane):
    # The 8650 x 6150 mm fixture fits the wide A3 viewport at 1:50.
    # Check plotted source vectors and the physical 0–5 m bar independently.
    assert verify_pdf_drainage(raw, plane)["scale"] == 50
    mm = 72 / 25.4
    with fitz.open(stream=raw, filetype="pdf") as document:
        page = document[0]
        assert (page.rect.width / mm, page.rect.height / mm) == pytest.approx((420, 297), abs=.01)
        bars = sorted(
            (path["rect"] for path in page.get_drawings()
             if len(path["items"]) == 1 and path["items"][0][0] == "re"
             and abs(path["rect"].height / mm - 3.2) < .01),
            key=lambda rect: rect.x0,
        )
        assert len(bars) == 5, "A7_SCALE_BAR_COUNT"
        for index, rect in enumerate(bars):
            assert page.rect.contains(rect)
            assert rect.y0 == pytest.approx(bars[0].y0, abs=.01)
            assert (rect.x0 - bars[0].x0) / mm == pytest.approx(20 * index, abs=.01)
            assert rect.width / mm == pytest.approx(20, abs=.01), "A7_SCALE_BAR_WIDTH"


def test_hydraulic_overview_rejects_shortened_scale_bar(hydraulic_drawing_pair):
    plane, _, _, pdf, _ = hydraulic_drawing_pair
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(pdf.read_bytes())))
    page = writer.pages[0]
    stream = ContentStream(page.get_contents(), writer)
    mm = 72 / 25.4
    segments = [args for args, op in stream.operations if op == b"re"
                and abs(float(args[2]) / mm - 20) < .01 and abs(float(args[3]) / mm - 3.2) < .01]
    assert len(segments) == 5
    segments[0][2] = NumberObject(40)
    page.replace_contents(stream)
    target = io.BytesIO()
    writer.write(target)
    with pytest.raises(AssertionError, match="A7_SCALE_BAR_WIDTH"):
        _assert_hydraulic_overview(target.getvalue(), plane)


def test_physical_run_readback_matches_cad_and_a7(tmp_path_factory):
    plane, manifest, bundle, pdf, _ = _write_hydraulic_pair(
        tmp_path_factory, conveyance=True, rated_receiver=True, physical=True,
    )
    raw = plane["properties"]["drainage_hydraulics"]["conveyance"]["run_paths"]
    _, doc = roof_document(manifest, bundle)
    note, = [row for row in doc.modelspace() if "ROOF_OUTLET_CAPACITY" in tags(row)]
    _, _, criterion = roof_score(manifest, bundle)
    assert criterion["pass"], criterion
    checks = criterion["evidence"]["planes"][str(plane["id"])]["conveyance_checks"]
    assert checks["run_paths_mm"] == {row["id"]: row["points_mm"] for row in raw}
    assert checks["run_slope_checks"] == {
        row["id"]: {
            "minimum_slope": row["minimum_slope"],
            "lowest_segment_slope": 2 * row["minimum_slope"],
            "basis_ref": row["minimum_slope_basis_ref"],
        }
        for row in raw if row["id"].startswith("OUT-")
    }
    _assert_hydraulic_overview(pdf.read_bytes(), plane)
    with fitz.open(pdf) as document:
        for row in raw:
            if not row["id"].startswith("OUT-"):
                continue
            length = math.dist(*row["points_mm"])
            expected = f"PATH {row['id']} | LENGTH {length:.9g} mm | Z 200 TO 0 mm"
            assert note.plain_text(split=True).count(expected) == 1
            _assert_pdf_note(document, expected)


@pytest.mark.parametrize("rated_receiver", [False, True])
def test_shared_run_shortfall_is_readable_in_saved_conveyance_cad_and_pdf(tmp_path_factory, rated_receiver):
    plane, manifest, bundle, pdf, _ = _write_hydraulic_pair(
        tmp_path_factory, conveyance=True, rated_receiver=rated_receiver,
    )
    name, doc = roof_document(manifest, bundle)
    note, = [row for row in doc.modelspace() if "ROOF_OUTLET_CAPACITY" in tags(row)]
    roof = plane["vertices"]
    a, b = [max(p[i] for p in roof)-min(p[i] for p in roof) for i in (0, 1)]
    expected = f"RUN COMMON | DESIGN {a*b/1_000_000*1.5:.9g} L/min | RATED 50 L/min | SHORTFALL"
    receiver = f"RECEIVER UNIT RECEIVER ST-1 | DESIGN {a*b/1_000_000*1.5:.9g} L/min | RATED 55 L/min | SHORTFALL"
    assert note.plain_text(split=True).count(expected) == 1
    assert note.plain_text(split=True).count(receiver) == int(rated_receiver)
    layout = plane["properties"]["drainage_layout"]
    grade_lines = [
        f"GRADE {gutter['id']} TO {outlet['id']} | FALL {8000 / math.dist(*gutter['points_mm']):.6g}% | MIN 0.3%"
        for gutter, outlet in zip(layout["gutters"], layout["outlets"], strict=True)
    ]
    assert all(note.plain_text(split=True).count(line) == int(rated_receiver) for line in grade_lines)
    drop_lines = [
        f"DROP {outlet['id']} / DROP-{index} | TOP 5800 mm | BOTTOM 200 mm"
        for index, outlet in enumerate(layout["outlets"], 1)
    ]
    assert all(note.plain_text(split=True).count(line) == int(rated_receiver) for line in drop_lines)
    _, scorecard, criterion = roof_score(manifest, bundle)
    assert criterion["pass"], criterion
    checks = criterion["evidence"]["planes"][str(plane["id"])]["conveyance_checks"]
    assert checks["runs"]["COMMON"] == "shortfall"
    if rated_receiver:
        assert checks["receivers"] == {"UNIT RECEIVER ST-1": {
            "terminal_run_ids": ["COMMON"], "design_flow_lpm": pytest.approx(a*b/1_000_000*1.5),
            "capacity_lpm": 55., "capacity_ref": "UNIT RECEIVER SCHEDULE", "status": "shortfall",
        }}
        assert checks["gutter_grades"] == {
            gutter["id"]: {
                "outlet_id": outlet["id"], "high_z_mm": 5880., "outlet_z_mm": 5800.,
                "plan_length_mm": pytest.approx(math.dist(*gutter["points_mm"])),
                "slope": pytest.approx(80. / math.dist(*gutter["points_mm"])), "minimum_slope": .003,
                "basis_ref": "Analytic grade check, not site criteria",
            }
            for gutter, outlet in zip(layout["gutters"], layout["outlets"], strict=True)
        }
    else:
        assert "receivers" not in checks
        assert "gutter_grades" not in checks
        assert "vertical_drops" not in checks
    assert scorecard["marker_counts"]["ROOF_DRAINAGE_NEEDS_DATA"] == 1
    _assert_hydraulic_overview(pdf.read_bytes(), plane)
    with fitz.open(pdf) as document:
        assert len(document) == 1, "A7 hydraulic notes fit the adaptive overview at the required text size"
        for text in (expected, receiver, *grade_lines, *drop_lines) if rated_receiver else (expected,):
            _assert_pdf_note(document, text)
        assert any("ROOF DRAINAGE NEEDS ENGINEER INPUT" in page.get_text() for page in document)
    if rated_receiver:
        altered = receiver.replace("RATED 55 L/min | SHORTFALL", "RATED 999 L/min | SUFFICIENT")
        note.text = note.text.replace(receiver, altered)
        assert altered in note.plain_text(split=True)
        _, _, changed = roof_score(manifest, saved(bundle, name, doc))
        assert not changed["pass"]
        assert f"roof_hydraulic_note:{plane['id']}:printed_values" in changed["evidence"]["errors"]


@pytest.mark.parametrize("discipline_file", [False, True], ids=["auxiliary", "architecture"])
def test_hydraulic_notes_in_saved_cad_ink_and_viewport(hydraulic_drawing_pair, discipline_file):
    plane, manifest, bundle, _, expected = hydraulic_drawing_pair
    if discipline_file:
        doc = ezdxf.read(io.StringIO(bundle["A-ARCH.dxf"].decode()))
        layout_name = "A-301"
        sheet_tag = "cad_sheet_id=A-301"
    else:
        _, doc = roof_document(manifest, bundle)
        layout_name = "ROOF-PLAN"
        sheet_tag = "sheet_layout=ROOF-PLAN"
    audit = doc.audit()
    assert not audit.errors and not audit.fixes
    roof = [row for row in doc.modelspace() if sheet_tag in tags(row)]
    notes = [row for row in roof if "ROOF_OUTLET_CAPACITY" in tags(row)]
    assert len(notes) == 1, "CAD_HYDRAULIC_NOTES_NOT_PRINTED"
    note = notes[0]
    assert note.dxftype() == "MTEXT" and note.plain_text(split=True) == expected
    assert f"roof_plane_id={plane['id']}" in tags(note)
    assert "source_path=properties.drainage_hydraulics" in tags(note)
    viewport, = [item for item in doc.layout(layout_name).query("VIEWPORT") if int(item.dxf.id) > 1]
    model_per_paper = viewport.dxf.view_height / viewport.dxf.height
    assert note.dxf.char_height / model_per_paper >= 3
    title, = [row for row in doc.layout(layout_name).query("INSERT") if row.dxf.name == "SCAFFOLD-TITLEBLOCK"]
    scale, = [row.dxf.text for row in title.attribs if row.dxf.tag == "SCALE"]
    assert model_per_paper == pytest.approx(float(scale.split(":")[1]), rel=0, abs=1e-8)
    plane_ink, = [row for row in roof if "ROOF_PLANE" in tags(row)]
    assert bbox.extents([plane_ink]).size.x == pytest.approx(max(p[0] for p in plane["vertices"]) -
                                                            min(p[0] for p in plane["vertices"]))
    box = bbox.extents([note])
    transform = viewport.get_transformation_matrix()
    center = viewport.dxf.center
    for point in transform.transform_vertices(BoundingBox2d((box.extmin, box.extmax)).rect_vertices()):
        assert center.x - viewport.dxf.width/2 < point.x < center.x + viewport.dxf.width/2
        assert center.y - viewport.dxf.height/2 < point.y < center.y + viewport.dxf.height/2
    assert all(not box.has_overlap(bbox.extents([row])) for row in roof
               if row is not note and row.dxftype() in {"TEXT", "MTEXT", "DIMENSION", "LWPOLYLINE"})
    assert {"ROOF_DRAINAGE_NEEDS_DATA", "ROOF_STRUCTURE_NEEDS_DATA"} <= {
        marker for row in roof for marker in tags(row)}
    _, _, criterion = roof_score(manifest, bundle)
    assert criterion["pass"], criterion


@pytest.mark.parametrize(("mutation", "diagnostic"), [
    ("rewrite", "printed_values"),
    ("remove", "count"),
    ("hide", "binding_or_visibility"),
    ("crop", "paper_bounds_or_text_height"),
    ("shrink", "paper_bounds_or_text_height"),
])
def test_saved_cad_reader_rejects_capacity_ink_corruption(hydraulic_drawing_pair, mutation, diagnostic):
    _, manifest, bundle, _, _ = hydraulic_drawing_pair
    name, doc = roof_document(manifest, bundle)
    notes = [row for row in doc.modelspace() if "ROOF_OUTLET_CAPACITY" in tags(row)]
    assert len(notes) == 1, "CAD_HYDRAULIC_NOTES_NOT_PRINTED"
    note = notes[0]
    if mutation == "rewrite":
        note.text = note.text.replace("RATED 0.5", "RATED 999")
    elif mutation == "remove":
        doc.modelspace().delete_entity(note)
    elif mutation == "hide":
        note.dxf.invisible = 1
    elif mutation == "crop":
        note.translate(0.0, -100000.0, 0.0)
    else:
        note.dxf.char_height *= 0.5
    _, _, criterion = roof_score(manifest, saved(bundle, name, doc))
    assert not criterion["pass"], ("CAD_READER_ACCEPTS_ALTERED_OUTLET_REPORT", mutation)
    assert any("roof_hydraulic_note" in issue and issue.endswith(f":{diagnostic}")
               for issue in criterion["evidence"]["errors"]), criterion


def test_hydraulic_notes_are_readable_in_saved_pdf(hydraulic_drawing_pair):
    plane, _, _, pdf, expected = hydraulic_drawing_pair
    assert verify_pdf_drainage(pdf.read_bytes(), plane)["outlets"] == 2
    with fitz.open(pdf) as document:
        assert document.page_count == 1, "HYDRAULIC_REPORT_FITS_ON_THE_OVERVIEW"
        for text in (*expected, "ROOF DRAINAGE NEEDS ENGINEER INPUT", "ROOF STRUCTURE NEEDS ENGINEER INPUT"):
            _assert_pdf_note(document, text)


def test_hydraulic_source_is_bound_to_pdf_geometry_adapter(plane, hydraulic_source):
    payload = pdf_source_payload(plane)
    before = deepcopy(payload)
    roof = load_geometry(payload).roof_planes[0]
    hydraulic = getattr(roof, "drainage_hydraulics", None)
    assert hydraulic is not None, "ROOF_PDF_ADAPTER_DROPS_HYDRAULIC_SOURCE"
    assert hydraulic.layout_sha256 == hydraulic_source["layout_sha256"]
    assert hydraulic.roof_plane_id == str(plane["id"])
    assert hydraulic.basis_ref == hydraulic_source["basis_ref"]
    # The captured source is a gable; each face projects to half the footprint.
    vertices = plane["vertices"]
    width, depth = [max(p[i] for p in vertices) - min(p[i] for p in vertices) for i in (0, 1)]
    expected_area_m2 = width * depth / 2_000_000
    for check, source, passes in zip(
        hydraulic.outlets, hydraulic_source["outlet_capacities"], (True, False), strict=True
    ):
        assert check.outlet_id == source["outlet_id"]
        assert check.catchment_area_m2 == pytest.approx(expected_area_m2)
        assert check.design_flow_lpm == pytest.approx(expected_area_m2 * 1.5)
        assert check.capacity_lpm == source["capacity_lpm"]
        assert check.capacity_ref == source["capacity_ref"]
        assert check.meets_design_flow is passes
    assert payload == before


@pytest.mark.parametrize(("field", "replacement", "diagnostic"), [
    ("layout_sha256", "0" * 64, "layout_sha256"),
    ("roof_geometry_sha256", "0" * 64, "roof_geometry_sha256"),
    ("rainfall_intensity_mm_h", float("nan"), "rainfall_intensity_mm_h"),
    ("runoff_coeff", 1.01, "runoff_coeff"),
    ("basis_ref", "", "basis_ref"),
    ("outlet_capacities", [], "outlet_capacities"),
    ("outlet_capacities", [{"outlet_id": "unknown", "capacity_lpm": 1,
                            "capacity_ref": "unit-test rating"}], "outlet_id"),
])
def test_pdf_source_adapter_rejects_unbound_hydraulic_inputs(
    plane, hydraulic_source, field, replacement, diagnostic
):
    hydraulic_source[field] = replacement
    with pytest.raises(ValueError, match=f"ROOF_HYDRAULIC_SOURCE.*{diagnostic}"):
        load_geometry(pdf_source_payload(plane))


@pytest.mark.parametrize(("change", "field"), [
    ("missing_layout", "layout_sha256"),
    ("partial_ratings", "outlet_capacities"),
    ("duplicate_rating", "outlet_id"),
    ("non_numeric_rating", "capacity_lpm"),
    ("missing_rating_reference", "capacity_ref"),
])
def test_hydraulic_source_requires_complete_independent_ratings(plane, hydraulic_source, change, field):
    ratings = hydraulic_source["outlet_capacities"]
    if change == "missing_layout":
        del plane["properties"]["drainage_layout"]
    elif change == "partial_ratings":
        ratings.pop()
    elif change == "duplicate_rating":
        ratings[1]["outlet_id"] = ratings[0]["outlet_id"]
    elif change == "non_numeric_rating":
        ratings[0]["capacity_lpm"] = True
    else:
        del ratings[0]["capacity_ref"]
    with pytest.raises(ValueError, match=f"ROOF_HYDRAULIC_SOURCE.*{field}"):
        load_geometry(pdf_source_payload(plane))


def test_cad_handoff_rejects_hydraulics_stale_after_outlet_design_change(actual, plane, hydraulic_source):
    manifest, bundle = actual
    model = json.loads(bundle[manifest["drawing_set"]["proofs"]["model"]])
    composition = DXFCompositionInput.from_dict(model["composition"])
    composition.roof.planes = [plane]
    wall_ids = {str(wall["id"]) for floor in composition.floors for wall in floor.wall_segments}
    issues = []
    _validate_site_roof_and_footings(composition, wall_ids, issues)
    assert not [issue for issue in issues if issue.code.startswith("invalid_roof_")]

    plane["properties"]["drainage_layout"]["outlets"][0]["diameter_mm"] += 1
    assert validate_roof_drainage_layout(plane).layout_sha256 != hydraulic_source["layout_sha256"]
    issues = []
    _validate_site_roof_and_footings(composition, wall_ids, issues)
    failures = [issue for issue in issues if issue.code == "invalid_roof_hydraulic_source"]
    assert len(failures) == 1, "CAD_HANDOFF_ACCEPTS_STALE_OUTLET_RATING"
    assert failures[0].entity_id == str(plane["id"])
    assert failures[0].source_path == "dxf_composition.roof.planes[0].properties.drainage_hydraulics"
    assert "layout_sha256" in failures[0].message


@pytest.mark.asyncio
async def test_actual_pdf_vectors_use_same_explicit_mm_drainage_source(plane,tmp_path):
    geometry = load_geometry(pdf_source_payload(plane))
    before = deepcopy(geometry)
    result = await RoofPlanGenerator().generate(GeneratorInput(
        project_id=uuid.uuid4(), design_run_id=uuid.uuid4(), spec_version=1,
        project_code="DECLARED-ROOF-PLAN", project_name="Explicit source plan;not hydraulic design",
        geometry_data=geometry))
    (tmp_path/"explicit-source-roof.pdf").write_bytes(result.content)
    readback = verify_pdf_drainage(result.content,plane)
    assert readback["outlets"] == len(plane["properties"]["drainage_layout"]["outlets"])
    assert geometry == before


def test_contradictory_legacy_outlets_cannot_silently_choose_a_document_source(plane):
    plane["downspout_positions"] = [{"x_mm":999999.,"y_mm":999999.}]
    with pytest.raises(ValueError,match="ROOF_DRAINAGE_SOURCE.*legacy"):
        validate_roof_drainage_layout(plane)


@pytest.mark.parametrize("mutation",["schema","id","hash","point","null_layout"])
def test_pdf_loader_rejects_invalid_explicit_source_instead_of_drawing_legacy(plane,mutation):
    payload = pdf_source_payload(plane)
    props = payload["roof_planes"][0]["properties"]
    layout = props["drainage_layout"]
    if mutation=="null_layout":
        props["drainage_layout"]=None
    elif mutation=="schema":
        layout["schema"]="unknown"
    elif mutation=="id":
        layout["roof_plane_id"]="foreign"
    elif mutation=="hash":
        layout["roof_geometry_sha256"]="0"*64
    else:
        layout["flow_paths"][0]["points_mm"][0][0]=float("nan")
    with pytest.raises(ValueError,match="ROOF_DRAINAGE_SOURCE"):
        load_geometry(payload)


@pytest.mark.parametrize("units",["mm","m"])
def test_matching_nonempty_legacy_outlets_must_have_exact_same_inventory(plane,units):
    positions = [row["position_mm"] for row in plane["properties"]["drainage_layout"]["outlets"]]
    if units=="mm":
        plane["downspout_positions"]=[{"x_mm":x,"y_mm":y} for x,y in positions]
    else:
        plane["properties"]["downspout_positions"]=[{"x_m":x/1000,"y_m":y/1000} for x,y in positions]
    before = deepcopy(plane)
    assert validate_roof_drainage_layout(plane).outlets
    assert plane==before
    inventory = plane["downspout_positions"] if units=="mm" else plane["properties"]["downspout_positions"]
    inventory.append(deepcopy(inventory[0]))
    with pytest.raises(ValueError,match="ROOF_DRAINAGE_SOURCE.*legacy"):
        validate_roof_drainage_layout(plane)


def test_pdf_loader_does_not_silently_coerce_bad_legacy_coordinates(plane):
    payload = pdf_source_payload(plane)
    layout = payload["roof_planes"][0]["properties"]["drainage_layout"]
    # A coercible string would match after safe_float,but is not the supplied numeric source.
    payload["roof_planes"][0]["properties"]["downspout_positions"] = [
        {"x_m":str(row["position_mm"][0]/1000),"y_m":row["position_mm"][1]/1000}
        for row in layout["outlets"]]
    with pytest.raises(ValueError,match="ROOF_DRAINAGE_SOURCE.*legacy"):
        load_geometry(payload)


@pytest.mark.asyncio
@pytest.mark.parametrize("corruption",["removed","white"])
async def test_saved_pdf_reader_rejects_one_physically_removed_outlet(plane,tmp_path,corruption):
    result = await RoofPlanGenerator().generate(GeneratorInput(project_id=uuid.uuid4(),
        design_run_id=uuid.uuid4(),spec_version=1,project_code="DECLARED-NEGATIVE",project_name="Negative vector control",
        geometry_data=load_geometry(pdf_source_payload(plane))))
    assert verify_pdf_drainage(result.content,plane)["outlets"]>0
    reader=PdfReader(io.BytesIO(result.content))
    writer=PdfWriter(clone_from=reader)
    page=writer.pages[0]
    stream=ContentStream(page.get_contents(),writer)
    begin=None
    curves=0
    removed=False
    width = 1.0
    saved_widths = []
    for index,(operands,operator) in enumerate(stream.operations):
        if operator == b"q":
            saved_widths.append(width)
        elif operator == b"Q":
            width = saved_widths.pop()
        elif operator == b"w":
            width = float(operands[0])
        elif operator==b"n":
            begin=index
            curves=0
        elif operator==b"c":
            curves+=1
        elif operator==b"S" and begin is not None and curves==4 and abs(width - .25 * 72 / 25.4) < .002:
            if corruption=="removed":
                del stream.operations[begin:index+1]
            else:
                stream.operations[index+1:index+1]=[([],b"Q")]
                stream.operations[begin:begin]=[([],b"q"),([NumberObject(1)]*3,b"RG")]
            removed=True
            break
    assert removed,"NEGATIVE_MUST_REMOVE_AN_ACTUAL_CIRCLE_PATH"
    page.replace_contents(stream)
    target=io.BytesIO()
    writer.write(target)
    raw=target.getvalue()
    (tmp_path/f"outlet-{corruption}.pdf").write_bytes(raw)
    expected="OUTLETS" if corruption=="removed" else "VISIBLE"
    with pytest.raises(AssertionError,match="ROOF_PDF_DRAINAGE_"+expected):
        verify_pdf_drainage(raw,plane)
