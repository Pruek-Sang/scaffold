"""Read Civil V2 BOQ quantities and costs across the issued document set."""

from __future__ import annotations

import io
import math
from copy import deepcopy

import openpyxl
import pymupdf
import pytest

from app.core.money import THAI_BOQ_DEFAULT_VAT_RATE, line_total_thb, sum_thb
from app.services.calculators.quantity_evidence import (
    CIVIL_V2_QUANTITY_PREFIX,
    QuantityEvidenceError,
    resolve_quantity_evidence,
    verify_quantity_evidence_manifest,
)
from app.services.generators.base import GeneratorInput
from app.services.generators.boq_generator import BOQGenerator
from app.services.generators.owner_summary_generator import OwnerSummaryGenerator, _row_is_priced
from app.services.generators.thai_boq_forms import DIRECT_COST, HOUSE, PR4
from tests.unit.civil.test_civil_v2_documents_readback import _combined_footing_input, _make_v2_input


def _attach_v2_boq(source: GeneratorInput | None = None) -> GeneratorInput:
    if source is None:
        source = _make_v2_input()[0]
    source.calc_results["architecture"] = {
        "rooms": source.rooms or [{"id": "living", "name": "Living Room", "area_m2": 25, "floor_number": 1}],
        "floor_count": 2,
    }
    source.calc_results["boq"] = resolve_quantity_evidence(source.calc_results, source.spec_json)
    unpriced = []
    for item in source.calc_results["boq"]["items"]:
        if item["unit"] == "kg":
            unpriced.append({
                "quantity_evidence_id": item["quantity_evidence_id"], "quantity": item["quantity"],
                "unit": item["unit"], "section": item["section"], "catalog_code": item["catalog_code"],
                "source_ids": item["quantity_source_ids"], "price_status": "UNPRICED",
                "finding": "Matching reinforcement rate is missing from the frozen price book.",
            })
            continue
        rate = {"m3": 3029.00, "m2": 529.00}[item["unit"]] if item["discipline"] == "civil" else 450.00
        amount = line_total_thb(item["quantity"], rate)
        source.boq_items.append({
            **item, "unit_price_thb": rate, "total_price_thb": amount,
            "price_snapshot": {
                "price_source_status": "VERIFIED", "unit_price": rate,
                "quantity_source_ids": item.get("quantity_source_ids", ["living"]),
                "catalog_resolution": {"code_hint": item["catalog_code"]},
            },
        })
    source.spec_json["preliminary_boq_parameter_register"] = unpriced
    return source


@pytest.mark.asyncio
async def test_civil_v2_boq_readback_matches_canonical_and_preserves_unpriced_rebar() -> None:
    source = _attach_v2_boq()
    summary = source.calc_results["civil"]["civil_v2"]["rebar_takeoff"]["summary"]
    concrete = await BOQGenerator("BOQ-CONC").generate(source)
    workbook = openpyxl.load_workbook(io.BytesIO(concrete.content), data_only=True)
    try:
        rows = [row for row in workbook["BOQ-CONC"].values if type(row[0]) is int]
        assert round(sum(row[4] for row in rows if row[5] == "m3"), 4) == summary["total_net_concrete_m3"]
        assert round(sum(row[4] for row in rows if row[5] == "kg"), 2) == summary["total_rebar_kg"]
        formwork, = [row for row in rows if row[3] == "grade_beam_formwork"]
        assert formwork[4:7] == (summary["formwork_by_category_m2"]["grade_beam"], "m2", 529.00)
        assert formwork[7] == line_total_thb(formwork[4], 529.00)
        assert sum(row[3] == "concrete" for row in rows) <= 2
        assert {row[3] for row in rows if row[5] == "kg"} == {"rebar_deformed", "rebar_round"}
        assert all(row[6] is None and row[7] == "รอราคา" and row[8] == "UNPRICED" for row in rows if row[5] == "kg")
        thai_rows = [row for row in workbook[PR4].values if type(row[0]) is int]
        assert round(sum(row[2] for row in thai_rows if row[3] == "กก."), 2) == summary["total_rebar_kg"]
        assert all(cell.data_type != "e" for sheet in workbook for row in sheet for cell in row)
    finally:
        workbook.close()

    architecture = await BOQGenerator("BOQ-ARCH").generate(source)
    workbook = openpyxl.load_workbook(io.BytesIO(architecture.content), data_only=True)
    try:
        expected_direct = sum_thb(row["total_price_thb"] for row in source.boq_items)
        expected_full = sum_thb((expected_direct, line_total_thb(expected_direct, THAI_BOQ_DEFAULT_VAT_RATE)))
        house = {row[1]: row[4] for row in workbook[HOUSE].values}
        assert house[DIRECT_COST] == expected_direct
        assert house["รวมเฉพาะรายการที่มีราคา"] == expected_full
    finally:
        workbook.close()
    owner = await OwnerSummaryGenerator().generate(source)
    with pymupdf.open(stream=owner.content, filetype="pdf") as pdf:
        text = " ".join(" ".join(page.get_text().split()) for page in pdf)
    assert f"Priced BOQ Subtotal {expected_direct:,.2f}" in text
    assert f"Priced Subtotal Incl. VAT {expected_full:,.2f}" in text
    # The count names what it holds. Rows waiting for a rate stay in their own line.
    assert f"รายการ BOQ ที่มีราคา · Priced BOQ Items {len(source.boq_items)} " in text
    assert "· BOQ Items" not in text
    assert "Unpriced Items" in text
    priced = source.boq_items[0]
    assert _row_is_priced(priced)
    assert not _row_is_priced({**priced, "total_price_thb": 0})
    assert not _row_is_priced({**priced, "price_status": "NEEDS_RATE"})
    assert "Grand Total" not in text and "Total Including VAT" not in text
    assert "measured structural BOQ lines pending source-backed unit rates" in text


def test_civil_v2_manifest_checks_member_quantities_and_v1_retains_legacy_slab() -> None:
    source = _attach_v2_boq()
    manifest = source.calc_results["boq"]["quantity_evidence_manifest"]
    assert not verify_quantity_evidence_manifest(manifest)
    edited = deepcopy(manifest)
    entry = next(row for row in edited["entries"] if row["evidence_id"].startswith(CIVIL_V2_QUANTITY_PREFIX))
    entry["outputs"]["quantity"] += 0.001
    assert f"{entry['evidence_id']} quantity does not reconcile" in verify_quantity_evidence_manifest(edited)

    legacy = deepcopy(source.calc_results)
    legacy.pop("boq")
    legacy["civil"].pop("civil_v2")
    result = resolve_quantity_evidence(legacy, source.spec_json)
    assert [item["quantity_evidence_id"] for item in result["items"] if item["discipline"] == "civil"] == [
        "boq.concrete.floor_slab",
    ]


@pytest.mark.asyncio
async def test_missing_or_changed_run_price_decision_cannot_export_a_false_parity() -> None:
    source = _attach_v2_boq()
    source.boq_items[1]["quantity"] += 0.01
    with pytest.raises(QuantityEvidenceError, match="differs from Civil V2 takeoff"):
        await BOQGenerator("BOQ-CONC").generate(source)


def _gable_case(width_mm=200, **civil_overrides):
    """Keep the Civil grid fixed while changing the clearance at the rafter seats."""
    from app.services.calculators.civil_v2 import run_civil_v2_pipeline
    from app.services.calculators.roof_draft_design import with_draft_design
    from app.services.calculators.roof_geometry import build_roof_edge_trim, solve_rectangular_roof
    from tests.unit.civil.test_civil_v2_benchmarks import _synthetic_two_storey_house

    geometry = _synthetic_two_storey_house()
    solved = solve_rectangular_roof(
        footprint_mm=[(0., 0.), (7200., 0.), (7200., 5200.), (0., 5200.)],
        roof_type="gable", slope_deg=22., eave_elevation_mm=6200., overhang_mm=800.,
        gable_ridge_axis="X",
    )
    trim = build_roof_edge_trim(solved, fascia_drop_mm=200., source_status="profile_default")
    anc = geometry["ancillary_geometry"]
    anc["columns"] = [
        dict(id=f"{x}-{y}", floor_id=geometry["floors"][-1]["id"], x_m=x, y_m=y,
             section_width_m=width_mm / 1000, section_depth_m=width_mm / 1000, height_m=2.8)
        for x in (0., 3.6, 7.2) for y in (0., 3., 5.2)
    ]
    anc["roof_planes"] = [
        dict(id="gable-test", plane_label="test roof", source="ai", status="preliminary",
             properties=dict(solved_geometry=solved, edge_trim=trim))
    ]
    geometry = with_draft_design(geometry, ["gable-test"])
    assert not geometry["roof_draft_design_basis"]["unresolved"]
    out = run_civil_v2_pipeline(
        spec={"civil": {"parking_slab_mode": "slab_on_ground", "soil_bearing_kpa": 80., **civil_overrides}},
        architecture_geometry=geometry, roof_wind_pressure_kn_m2=0.72,
    )
    return out["civil_v2"], out["updated_geometry"]


def test_roof_purlin_check_tracks_support_spacing_changes_under_unchanged_column_grid():
    cases = [_gable_case(width) for width in (200, 300)]
    assert cases[0][0]["framing"]["x_axes_m"] == cases[1][0]["framing"]["x_axes_m"]
    gaps = []
    for civil, geometry in cases:
        plane, = geometry["ancillary_geometry"]["roof_planes"]
        drawn = plane["properties"]["structure_layout"]["members"]
        rafters = sorted({m["axis_mm"][0][0] for m in drawn if m["id"].startswith("RF-")})
        gap = max(b - a for a, b in zip(rafters, rafters[1:]))
        gaps.append(gap)
        p = civil["roof_purlin_check"]
        rows = {row["role"]: row for row in p.get("checks", [])}
        span = rows["purlin"]["support_span_mm"] if rows else p["span_m"] * 1000
        assert span == pytest.approx(gap, abs=0.001), ("support span in mm", span, gap)
        assert rows.keys() == {"purlin", "purlin_verge"}
        assert rows["purlin_verge"]["checked_length_mm"] > span
        lengths = [math.dist(*m["axis_mm"]) for m in drawn if m["id"].startswith("PL-")]
        assert rows["purlin"]["member_axis_length_range_mm"] == pytest.approx([min(lengths), max(lengths)])
        assert rows["purlin"]["deflection"]["limit_mm"] == pytest.approx(gap / 180, abs=0.001)
        assert p["wind_reference_kn_m2"] == 0.72
        assert rows["purlin"]["loads"]["wind_uplift_kpa"] == 0.90
        assert p["status"] == "NEEDS_EVIDENCE" and p["construction_release"] is False
    assert gaps[0] != gaps[1]


def test_explicit_purlin_request_cannot_silently_replace_the_drawn_section():
    civil, geometry = _gable_case(roof_purlin_section="C150x50x20x2.3")
    p = civil["roof_purlin_check"]
    assert p["requested_section"] == "C150x50x20x2.3"
    plane, = geometry["ancillary_geometry"]["roof_planes"]
    assert p["section_conflict_planes"] == [plane["id"]]
    assert all(row["section_name"] != p["requested_section"] for row in p["checks"])
    assert p["screen_within_limits"] is None and p["passed"] is None
    assert any(p["requested_section"] in reason for reason in p["missing_evidence"])


@pytest.mark.parametrize("tamper", [
    "wrong-plane-id", "wrong-member-id", "wrong-fy", "wrong-fu", "dropped-check",
    "missing-schema", "unknown-schema", "missing-payload", "grid-bay", "wind-reference",
    "column-width", "drawn-axis", "missing-version",
])
def test_purlin_evidence_rejects_drift(tamper):
    from app.services.calculators.roof_draft_design import verify_roof_purlin_check
    from app.services.generators.structural_calc_generator import (
        StructuralCalcGenerator, StructuralCalculationEvidenceError,
    )

    civil, geometry = _gable_case()
    p = civil["roof_purlin_check"]
    row = p["checks"][0]
    if tamper == "wrong-plane-id":
        row["roof_plane_id"] = "other"
    elif tamper == "wrong-member-id":
        row["member_ids"][0] = "other"
    elif tamper == "wrong-fy":
        row["material"]["fy_mpa"] = 450.
    elif tamper == "wrong-fu":
        row["material"]["fu_mpa"] = 480.
    elif tamper == "dropped-check":
        p["checks"].pop()
    elif tamper == "missing-schema":
        del p["schema"]
    elif tamper == "unknown-schema":
        p["schema"] = "unknown"
    elif tamper == "missing-payload":
        del civil["roof_purlin_check"]
    elif tamper == "grid-bay":
        p["grid_reference"]["x_bay_spans_m"][0] /= 2
    elif tamper == "wind-reference":
        p["wind_reference_kn_m2"] = 1.2
    elif tamper == "column-width":
        geometry["ancillary_geometry"]["columns"][0]["section_width_m"] += 0.1
    elif tamper == "drawn-axis":
        props = geometry["ancillary_geometry"]["roof_planes"][0]["properties"]
        props["structure_layout"]["members"][0]["axis_mm"][0][0] += 100
    else:
        del civil["roof_purlin_check_version"]
    with pytest.raises(ValueError, match="ROOF_PURLIN_CHECK"):
        verify_roof_purlin_check(civil, geometry)
    report = StructuralCalcGenerator()
    with pytest.raises(StructuralCalculationEvidenceError, match="ROOF_PURLIN_CHECK"):
        report._append_civil_v2_summary([], report._build_styles(), civil, architecture_geometry=geometry)


def test_purlin_replay_distinguishes_old_grid_records_from_missing_member_evidence():
    from reportlab.platypus import SimpleDocTemplate

    from app.services.calculators.civil_v2.cz_purlin_dsm import check_cz_purlin_dsm_and_ec3
    from app.services.calculators.roof_draft_design import verify_roof_purlin_check
    from app.services.generators.structural_calc_generator import StructuralCalcGenerator

    data, civil = _make_v2_input()
    geometry = data.spec_json["architecture_geometry"]
    pending = verify_roof_purlin_check(civil, geometry)
    assert not pending["checks"] and pending["screen_within_limits"] is None
    assert pending["missing_evidence"] and pending["passed"] is None
    civil.pop("roof_purlin_check_version")
    civil["roof_purlin_check"] = check_cz_purlin_dsm_and_ec3(
        section_name="C150x50x20x2.3", span_m=3.6, spacing_m=1.0, wind_uplift_kpa=0.84,
    )
    assert verify_roof_purlin_check(civil, geometry) is None
    buf = io.BytesIO()
    report = StructuralCalcGenerator()
    story = []
    report._append_civil_v2_summary(story, report._build_styles(), civil, architecture_geometry=geometry)
    SimpleDocTemplate(buf).build(story)
    with pymupdf.open(stream=buf.getvalue(), filetype="pdf") as doc:
        assert "C150x50x20x2.3 @ L=3.6m" in " ".join(" ".join(page.get_text().split()) for page in doc)


def test_service_gravity_includes_roof_live_once_for_each_column():
    from app.services.calculators.civil_v2 import run_civil_v2_pipeline
    from tests.unit.civil.test_civil_v2_benchmarks import _synthetic_two_storey_house

    result = run_civil_v2_pipeline(
        spec={}, architecture_geometry=_synthetic_two_storey_house(),
        roof_total_dead_kn=45., roof_total_live_kn=15.,
        roof_wind_down_kn=12., roof_wind_uplift_kn=24.,
    )
    framing = result["civil_v2"]["framing"]
    reactions = framing["column_reactions"]
    assert sum(row["roof_live_kn"] for row in reactions) == pytest.approx(15.)
    for row in reactions:
        expected = row["dead_kn"] + row["live_kn"] + row["roof_live_kn"]
        assert row["service_gravity_kn"] == pytest.approx(expected), row["column_label"]
    from app.services.calculators.civil_v2.framing_load_path import verify_roof_distribution

    actions = framing["roof_distribution"]["applied_kn"]
    assert actions["roof_live_kn"] == 15. and actions["dead_roof_equip_kn"] == 45.
    assert actions["wind_down_kn"] == 12. and actions["wind_uplift_kn"] == 24.
    assert framing["roof_distribution"]["member_reactions"] == "NEEDS_EVIDENCE"
    for key in actions:
        assert math.fsum(row["components"][key] for row in reactions) == pytest.approx(actions[key])
    lower, *_, higher = sorted(reactions, key=lambda row: row["roof_live_kn"])
    low, high = lower["roof_live_kn"], higher["roof_live_kn"]
    assert low < high
    for row, value in ((lower, high), (higher, low)):
        row["service_gravity_kn"] += value - row["roof_live_kn"]
        row["roof_live_kn"] = row["components"]["roof_live_kn"] = value
    assert math.fsum(row["roof_live_kn"] for row in reactions) == pytest.approx(15.)
    with pytest.raises(ValueError, match="roof distribution mismatch"):
        verify_roof_distribution(framing)


@pytest.mark.asyncio
async def test_auto_combined_footing_replaces_source_pads_in_boq():
    from tests.unit.civil.test_civil_v2_benchmarks import _combined_footing_scenario

    _, result = _combined_footing_scenario("X", "auto")
    await read_combined_boq(_combined_footing_input(result), "X")


async def read_combined_boq(source: GeneratorInput, axis: str) -> bytes:
    """Use the frozen civil calculation already consumed by C4 and STR-CALC."""
    civil = source.calc_results["civil"]["civil_v2"]
    _attach_v2_boq(source)
    pads = civil["foundations"]
    combined = [pad for pad in pads if pad["foundation_type"] == "combined"]
    assert combined and all(pad["long_axis"] == axis for pad in combined)
    if axis == "X":
        assert sum(pad.get("member_footing_codes") == ["F3", "F7"] for pad in combined) == 1
    removed = {key for pad in combined for key in pad.get("member_footing_codes", [])}
    takeoff = civil["rebar_takeoff"]
    for table in ("concrete_rows", "rebar_rows"):
        ids = [row["member_id"] for row in takeoff[table] if row["category"] == "footing"]
        assert removed.isdisjoint(ids)
        assert set(ids) == {pad["footing_code"] for pad in pads}
        for pad in combined:
            assert ids.count(pad["footing_code"]) == (1 if table == "concrete_rows" else 3)
    concrete = await BOQGenerator("BOQ-CONC").generate(source)
    workbook = openpyxl.load_workbook(io.BytesIO(concrete.content), data_only=True)
    try:
        rows = [row for row in workbook["BOQ-CONC"].values if type(row[0]) is int]
        for unit, table, field, digits in (("m3", "concrete_rows", "net_volume_m3", 4),
                                           ("kg", "rebar_rows", "weight_kg", 2)):
            actual = math.fsum(row[4] for row in rows if row[5] == unit)
            assert round(actual, digits) == round(math.fsum(row[field] for row in takeoff[table]), digits)
    finally:
        workbook.close()
    return concrete.content
