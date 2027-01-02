"""Price sources, omissions and held quantities must remain distinct on a saved run."""
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest


@pytest.mark.parametrize("region,kpa", [
    ("central_bkk", 80), ("north", 120), ("northeast", 120), ("east", 100), ("west", 100), ("south", 90),
])
@pytest.mark.parametrize("panel", ["thai_standard_plugon", "full_rcbo_din_rail"])
def test_region_and_panel_are_draft_values_only(region, kpa, panel):
    from app.services.calculators.civil_v2.profile_v2 import resolve_civil_v2_profile
    from app.services.calculators.estimate_reference import preliminary_basis, regional_factors
    from app.services.mep_design_basis import apply_preliminary_panel

    choice = preliminary_basis(region, panel)
    assert choice["status"] == "REFERENCE_ONLY" and choice["spread_bearing_kpa"] == kpa
    assert (choice["region"]["material_factor"], choice["region"]["labor_factor"]) == regional_factors()[region]
    civil = {"regional_bearing_kpa": choice["spread_bearing_kpa"], "soil_report_verified": True}
    soil = resolve_civil_v2_profile({"civil": civil})["soil"]
    assert soil["allowable_bearing_kpa"] == kpa
    assert soil["soil_test_required"] and soil["source_status"] == "profile_assumed"
    civil.update(soil_bearing_kpa=153.5, soil_report_verified=False)
    custom = resolve_civil_v2_profile({"civil": civil})["soil"]
    assert custom["allowable_bearing_kpa"] == 153.5 and custom["source_status"] == "user_specified"
    branch = dict(breaker_type="RCBO", poles=1, requires_rcd=True, rcd_type="RCBO 30mA", breaker_a=6, ic_ka=6)
    data = {"phase_count": 1, "main_breaker_a": 50, "circuits": [dict(branch) for _ in range(11)]}
    apply_preliminary_panel(data, {"preliminary_panel": choice, "effective_rules": {"electrical": {}}})
    assert all(row == branch for row in data["circuits"])
    if panel == "full_rcbo_din_rail":
        assert data["preliminary_panel"]["remaining_ways"] == 1
        assert data["preliminary_panel"]["remaining_modules"] == 0
        assert data["panel_basis"]["bus_rating_a"] == 100
        assert data["service_equipment"]["main_breaker_type"] == "MCB"
        assert data["service_equipment"]["main_breaker_poles"] == 2
    else:
        assert data["preliminary_panel"]["status"] == "reference_only"
        assert "service_equipment" not in data


@pytest.mark.parametrize("mismatch", ["custom", "over_capacity", "wrong_device", "phase", "rating"])
def test_panel_does_not_replace_project_inputs_or_change_protection(mismatch):
    from app.services.calculators.estimate_reference import preliminary_basis
    from app.services.mep_design_basis import apply_preliminary_panel

    choice = preliminary_basis("north", "full_rcbo_din_rail")
    branch = dict(breaker_type="RCBO", poles=1, requires_rcd=True, rcd_type="RCBO 30mA", breaker_a=6, ic_ka=6)
    if mismatch == "wrong_device":
        branch["breaker_type"] = "MCB"
    el = {"phase_count": 3 if mismatch == "phase" else 1, "main_breaker_a": 63 if mismatch == "rating" else 50,
          "circuits": [dict(branch) for _ in range(12 if mismatch == "over_capacity" else 11)]}
    basis = {"preliminary_panel": choice, "effective_rules": {"electrical": {}}}
    if mismatch == "custom":
        basis["electrical"] = {"panel_basis": {"bus_rating_a": 125}}
    apply_preliminary_panel(el, basis)
    assert "panel_basis" not in el and "service_equipment" not in el
    assert el["preliminary_panel"]["reason"] and all(row == branch for row in el["circuits"])


def test_frozen_draft_data_isolated_and_request_rejects_unknown_profile():
    from pydantic import ValidationError
    from app.schemas.design_runs import CreateDesignRunRequest
    from app.services.calculators.estimate_reference import preliminary_basis

    choice = preliminary_basis("central_bkk", "full_rcbo_din_rail")
    choice["panel"]["dimensions_mm"]["width"] = 0
    assert preliminary_basis("central_bkk", "full_rcbo_din_rail")["panel"]["dimensions_mm"]["width"] > 0
    for field in ("region_code", "panel_profile"):
        with pytest.raises(ValidationError):
            CreateDesignRunRequest(spec_id=uuid4(), **{field: "invalid"})


def _roof_review():
    from app.services.calculators.roof_geometry import build_roof_edge_trim, solve_rectangular_roof

    solved = solve_rectangular_roof(
        footprint_mm=[(0, 0), (8000, 0), (8000, 6000), (0, 6000)],
        roof_type="gable", slope_deg=25, eave_elevation_mm=3000, overhang_mm=0,
    )
    trim = build_roof_edge_trim(solved, fascia_drop_mm=200, source_status="profile_default")
    data = sample()
    data.spec_json["takeoff_review_version"] = 1
    plane = {"id": "plane-a", "plane_label": "R1",
             "properties": {"solved_geometry": solved, "edge_trim": trim}}
    data.spec_json["architecture_geometry"] = {"ancillary_geometry": {"roof_planes": [plane]}}
    return data, plane


def test_measured_fascia_is_traceable_outside_the_price_total():
    import math
    from app.services.generators.estimate_review import _scope

    data, _ = _roof_review()
    from copy import deepcopy
    frozen = deepcopy(data.boq_items)
    review = _scope(data, data.calc_results["boq"]["items"])
    row, = [item for item in review if item["name"].startswith("เชิงชาย")]
    assert row["ref"] == "fascia.plane-a" and row["status"] == "REVIEW"
    assert row["quantity"] == pytest.approx(16 + 12 / math.cos(math.radians(25)))
    assert row["amount"] is None and row["unit"] == "m"
    del data.spec_json["takeoff_review_version"]
    old = _scope(data, data.calc_results["boq"]["items"])
    assert any(r["ref"] == "fascia" and r["quantity"] is None for r in old)
    assert data.boq_items == frozen


@pytest.mark.parametrize("change", ["missing", "modified", "duplicate", "foreign", "duplicate_geometry", "bad_trim", "bad_properties"])
def test_fascia_unbound_or_duplicate_quantities_are_never_counted(change):
    from app.services.generators.estimate_review import _scope

    data, plane = _roof_review()
    props = plane["properties"]
    if change == "missing":
        del props["edge_trim"]
    elif change == "bad_trim":
        props["edge_trim"] = "invalid"
    elif change == "bad_properties":
        plane["properties"] = ["invalid"]
    elif change == "modified":
        props["edge_trim"]["quantities"]["fascia_length_m"] = 10
    elif change == "foreign":
        props["solved_geometry"]["inputs"]["slope_deg"] = 22
    else:
        planes = data.spec_json["architecture_geometry"]["ancillary_geometry"]["roof_planes"]
        planes.append({**plane, "id": "another" if change == "duplicate_geometry" else plane["id"]})
    rows = [r for r in _scope(data, data.calc_results["boq"]["items"]) if r["name"].startswith("เชิงชาย")]
    assert rows and all(r["quantity"] is None and r["status"] == "UNMEASURED" for r in rows)


def test_partial_fitting_row_cannot_hide_other_routes():
    from app.services.generators.estimate_review import _scope

    data = sample()
    data.spec_json["takeoff_review_version"] = 1
    data.calc_results["sanitary"] = {"route_measurements": {"rows": [
        {"segment_id": "P-1", "missing_z": 2}, {"segment_id": "P-2", "missing_z": 1}]}}
    rows = _scope(data, [{"kind": "pipe_fitting", "quantity_source_ids": ["P-1"]}])
    assert any(r["ref"] == "pipe_fitting" and r["quantity"] is None for r in rows)
    assert any(r["ref"] == "pipe_support" and r["quantity"] is None for r in rows)


def _formwork_review_data():
    data = sample()
    data.spec_json["formwork_scope_version"] = 1
    members = [
        ("footing", "F1", 1.2), ("column", "C-A1", 2.24), ("grade_beam", "GB-01", 1.75),
        ("floor_beam", "B1", 2.4), ("suspended_slab", "S2", 5.4), ("slab_on_ground", "P1", 0),
    ]
    data.calc_results["civil"] = {"civil_v2": {
        "foundations": [{"footing_code": "F1", "formwork_area_m2": 1.2}],
        "rebar_takeoff": {
            "concrete_rows": [
                {"category": kind, "member_id": code, "formwork_m2": area, "floor_number": 1}
                for kind, code, area in members
            ],
            "summary": {"formwork_by_category_m2": {kind: area for kind, _, area in members}},
        },
    }}
    ref = "boq.civil_v2.formwork.grade_beam"
    data.calc_results["boq"]["items"].append({
        "quantity_evidence_id": ref, "discipline": "civil", "section": "grade_beam_formwork",
        "quantity": 1.75, "quantity_source_ids": ["GB-01:3"], "unit": "m2",
    })
    data.boq_items.append({
        **data.boq_items[0], "discipline": "civil", "quantity_evidence_id": ref,
        "description": "แบบหล่อคานคอดิน", "section": "grade_beam_formwork",
        "quantity": 1.75, "unit": "m2", "total_price_thb": Decimal("87.50"),
        "price_snapshot": {**data.boq_items[0]["price_snapshot"], "quantity_source_ids": ["GB-01:3"]},
    })
    return data


def test_formwork_reviews_members_without_pricing_twice_or_rewriting_old_runs():
    from app.services.generators.estimate_review import estimate_review

    data = _formwork_review_data()
    review = estimate_review(data)
    rows = {r["ref"]: r for r in review["scope"] if r["name"].startswith("แบบหล่อ")}
    assert len(rows) == 6
    assert all(r["amount"] is None for r in rows.values())
    assert rows["GB-01:3"]["status"] == "INCLUDED"
    assert rows["P1:6"]["status"] == "NOT_APPLICABLE"
    assert rows["P1:6"]["quantity"] == 0
    for key, expected in (("F1:1", 1.2), ("C-A1:2", 2.24), ("B1:4", 2.4), ("S2:5", 5.4)):
        assert rows[key]["status"] == "REVIEW"
        assert rows[key]["quantity"] == expected and rows[key]["unit"] == "m2"
        assert key.split(":")[0] in rows[key]["name"]
    del data.spec_json["formwork_scope_version"]
    old = estimate_review(data)
    assert review["subtotal_thb"] == old["subtotal_thb"] == 187.50
    assert review["scope_open_count"] == old["scope_open_count"] + 3
    assert not any(r["ref"] == "GB-01:3" for r in old["scope"])


@pytest.mark.parametrize("bad", [None, True, -2, float("nan"), float("inf"), 0])
def test_formwork_does_not_treat_missing_or_invalid_measurements_as_zero(bad):
    from app.services.generators.estimate_review import estimate_review

    data = _formwork_review_data()
    data.calc_results["civil"]["civil_v2"]["rebar_takeoff"]["concrete_rows"][1]["formwork_m2"] = bad
    row = next(r for r in estimate_review(data)["scope"] if r["ref"] == "C-A1:2")
    assert row["quantity"] is None and row["status"] == "UNMEASURED"


@pytest.mark.parametrize("change", ["missing_price", "wrong_members", "duplicate", "different_total", "wrong_unit", "missing_group",
                                    "missing_register", "ground_positive"])
def test_formwork_requires_traceable_quantity_before_claiming_coverage(change):
    from app.services.generators.estimate_review import estimate_review

    data = _formwork_review_data()
    takeoff = data.calc_results["civil"]["civil_v2"]["rebar_takeoff"]
    target = "GB-01:3"
    if change == "missing_price":
        data.boq_items.pop()
    elif change == "wrong_members":
        data.boq_items[-1]["price_snapshot"]["quantity_source_ids"] = ["other:3"]
    elif change == "duplicate":
        takeoff["concrete_rows"].append(dict(takeoff["concrete_rows"][2]))
    elif change == "different_total":
        takeoff["summary"]["formwork_by_category_m2"]["grade_beam"] = 2
    elif change == "wrong_unit":
        data.boq_items[-1]["unit"] = "m"
    elif change == "missing_group":
        takeoff["concrete_rows"].pop(2)
        target = "formwork.grade_beam"
    elif change == "missing_register":
        takeoff.clear()
        target = "formwork"
    else:
        target = "P1:6"
        takeoff["concrete_rows"][-1]["formwork_m2"] = 3
    row = next(r for r in estimate_review(data)["scope"] if r["ref"] == target)
    assert row["status"] in ("UNMEASURED", "REVIEW")
    assert row["amount"] is None


def test_frozen_comparisons_stay_outside_priced_amounts():
    from app.services.calculators.estimate_reference import comparison_snapshot, reference_for

    book = comparison_snapshot()
    assert not {"RCBO", "PUMP250", "AC9", "D03", "ROOF"}.intersection(book["rates"])
    source = dict(kind="rebar", catalog_code="CIV-REBAR-SD40-DB12",
                  quantity_evidence_id="rebar.12", unit="kg")
    held = dict(quantity_evidence_id="rebar.12", unit="kg", quantity=1.5)
    match = reference_for(book, held, source)
    assert match["amount"] == 51.24 and match["status"] == "REFERENCE_ONLY"
    assert reference_for(None, held, source) is None
    assert reference_for(book, dict(held, unit="tonne"), source) is None
    assert reference_for(book, held, dict(source, catalog_code="CIV-REBAR-SD50-DB12")) is None
    assert reference_for(book, held, dict(source, quantity_evidence_id="x")) is None
    assert reference_for(book, {"section": "plaster_paint", "unit": "m2", "quantity": 2}, None)["amount"] == 396
    assert reference_for(book, {"section": "roof_covering", "unit": "m2", "quantity": 2}, None) is None
    assert reference_for(book, {"section": "plaster_paint", "unit": "each", "quantity": 1}, None) is None
    assert reference_for(book, {"section": "plaster_paint", "unit": "m2", "quantity": 0}, None) is None
    book["rates"]["DB12"][1] = "0"
    assert comparison_snapshot()["rates"]["DB12"][1] == "30.56"


def test_draft_appliance_requires_matching_room_and_rating_and_keeps_the_load():
    from copy import deepcopy
    from app.services.calculators.estimate_reference import comparison_snapshot, draft_reference

    book = comparison_snapshot()
    spec = {"hvac": {key: {"value": value, "source": "system_default"} for key, value in [
        ("ac.refrigerant_default", "R32"), ("ac.type_default", "split_unit"), ("ac.duct_type", "none"),
    ]}}
    calc = {"hvac": {"ac_rooms": [{"room_id": "B", "ac_size": {"recommended_btu": 9000},
                                    "power": {"power_w": 900}}]}}
    held = dict(kind="air_conditioner", unit="each", quantity=1, discipline="electrical",
                section="connected_equipment", required_rating={"btu": 9000}, quantity_trace={"B": 1},
                quantity_evidence_id="ac1", price_status="UNPRICED", status="PRELIMINARY")
    source = dict(held, catalog_code="ELEC-AC-UNIT")
    before = deepcopy((spec, calc, held, source))
    result = draft_reference(book, held, source, spec, calc)
    assert result["amount"] == 9490 and result["labour"] is None
    assert "HSU-09VQEC05" in result["limit"] and "haier.com" in result["catalog_url"]
    assert (spec, calc, held, source) == before
    for delta in [dict(required_rating={"btu": 9300}), dict(required_rating={"btu": 9000, "eer": 11}),
                  dict(quantity_evidence_id="a"), dict(quantity_trace={"K": 1}), dict(unit="set")]:
        assert draft_reference(book, held, dict(source, **delta), spec, calc) is None
    assert draft_reference(book, held, source, dict(spec, engineer_overrides={"model": "X"}), calc) is None
    spec["hvac"]["ac.refrigerant_default"]["value"] = "R410A"
    assert draft_reference(book, held, source, spec, calc) is None
    assert draft_reference(book, held, source, before[0], {}) is None
    book["draft_choices"]["AC9"]["material"] = "0"
    assert draft_reference(book, held, source, before[0], calc) is None


def test_wet_door_reference_requires_unique_actual_preliminary_opening():
    from app.services.calculators.estimate_reference import comparison_snapshot, draft_reference

    book = comparison_snapshot()
    held = dict(kind="door", discipline="door_window", unit="each", quantity=1, section="doors",
                quantity_evidence_id="door1", price_status="UNPRICED", status="PRELIMINARY",
                description="D03 Door single_swing ห้องน้ำ บานกันชื้น UPVC/WPC รอยืนยันชนิด; 900x2000 mm (0.9 x 2 m)",
                source_ids=["D"], quantity_trace={"B": 1})
    source = dict(held, catalog_code="REQUIREMENT-WET-DOOR-D03", quantity_source_ids=["D"])
    opening = dict(id="D", room_id="B", connects_to_room_id="K", width_m=0.9, height_m=2,
                   status="preliminary", opening_type="door", opening_subtype="single_swing",
                   properties={"assembly_profile": {"source_status": "derived_preliminary",
                                                    "panel_count": 1, "glazed": False}})
    spec = dict(architecture_geometry={"openings": [opening]}, rooms=[dict(id="B", room_type="bathroom")])
    result = draft_reference(book, held, source, spec, {})
    assert (result["material"], result["labour"], result["amount"]) == (3580, 315, 3895)
    assert draft_reference(book, held, dict(source, quantity_source_ids=["X"]), spec, {}) is None
    for delta in [dict(width_m=0.8), dict(height_m=2.1), dict(catalog_ref="WPC"), dict(status="approved"),
                  dict(opening_subtype="sliding"), dict(room_id="L"), dict(properties={})]:
        spec["architecture_geometry"]["openings"] = [dict(opening, **delta)]
        assert draft_reference(book, held, source, spec, {}) is None
    spec["architecture_geometry"]["openings"] = [opening, opening]
    assert draft_reference(book, held, source, spec, {}) is None
    pair = dict(held, quantity=2, source_ids=["D", "E"], quantity_trace={"B": 2})
    raw = dict(source, quantity=2, quantity_source_ids=["D", "E"], quantity_trace={"B": 2})
    assert draft_reference(book, pair, raw, spec, {}) is None
    spec["architecture_geometry"]["openings"] = [opening, dict(opening, id="E")]
    assert draft_reference(book, pair, raw, spec, {})["amount"] == 7790
    spec["architecture_geometry"]["openings"][1]["width_m"] = 0.8
    assert draft_reference(book, pair, raw, spec, {}) is None


def test_eave_comparison_uses_net_horizontal_strip_only_for_one_verified_roof():
    from app.services.calculators.estimate_reference import comparison_snapshot, draft_reference
    from app.services.calculators.roof_geometry import build_roof_edge_trim, solve_rectangular_roof
    from app.services.generators.estimate_review import _scope
    from app.services.generators.estimate_scope import pending_finishes

    data, plane = _roof_review()
    book = comparison_snapshot()
    data.spec_json["estimate_reference_book"] = book
    plane.update(material="metal_sheet", status="preliminary", overhang_m=0.5)
    solved = solve_rectangular_roof(
        footprint_mm=[(0, 0), (7700, 0), (7700, 13000), (0, 13000)],
        roof_type="gable", slope_deg=25, eave_elevation_mm=3000, overhang_mm=500,
    )
    trim = build_roof_edge_trim(solved, fascia_drop_mm=200, source_status="profile_default")
    plane["properties"] = {"solved_geometry": solved, "edge_trim": trim}
    rows = _scope(data, [])
    fascia, = [r for r in rows if r["ref"].startswith("fascia")]
    soffit, = [r for r in rows if r["ref"].startswith("soffit")]
    assert fascia["comparison"]["amount"] == round(fascia["quantity"] * 152.25, 2)
    assert soffit["quantity"] == 21.7 and soffit["unit"] == "m2" and soffit["amount"] is None
    assert soffit["comparison"]["quantity"] == 31 and soffit["comparison"]["unit"] == "แผ่น"
    assert soffit["comparison"]["amount"] == 1798 and soffit["comparison"]["labour"] is None
    finish = dict(kind="Roof covering", label="R1", source_id="plane-a", material_ref="metal_sheet",
                  geometry_sha256=solved["geometry_sha256"], area_m2=solved["surface_area_m2"])
    def match(row):
        item, = pending_finishes(None, {"rows": [row]}, set())
        return draft_reference(book, item, None, data.spec_json, {})
    assert match(finish) is None
    finish["net_geometric_area_m2"] = finish["area_m2"]
    assert match(finish)["amount"] == round(round(finish["area_m2"], 3) * 309, 2)
    assert match(dict(finish, material_ref="metal_sheet_solar_ready")) is None
    assert match(dict(finish, geometry_sha256="tampered")) is None
    assert not any("comparison" in r for r in _scope(data, [{"kind": "soffit"}, {"kind": "fascia"}]))
    data.spec_json["architecture_geometry"]["ancillary_geometry"]["roof_planes"].append(dict(plane, id="b"))
    assert not any("comparison" in r for r in _scope(data, []))
    assert match(finish) is None
    data.spec_json["architecture_geometry"]["ancillary_geometry"]["roof_planes"].pop()
    del data.spec_json["estimate_reference_book"]
    assert not any("comparison" in r for r in _scope(data, []))
    data.spec_json["estimate_reference_book"] = book
    solved["plan_area_m2"] = 1
    assert not any("comparison" in r for r in _scope(data, []))
    assert match(finish) is None


def test_net_wall_default_never_replaces_declared_finishes_or_migrates_old_prices():
    from app.services.calculators.estimate_reference import comparison_snapshot, draft_reference, reference_for
    from app.services.generators.estimate_scope import pending_finishes

    face = dict(floor_number=1, face="Room side", net_area_m2=1.5,
                source_status="preliminary", price_status="UNPRICED", finish_code=None)
    plain, = pending_finishes({"rows": [face, face]}, None, set())
    mixed, = pending_finishes({"rows": [face, dict(face, finish_code="tile")]}, None, set())
    book = comparison_snapshot()
    legacy = dict(edition="TH-2026-12-12-v1", sha256=book["base_sha256"], rates=book["rates"],
                  sources=book["sources"], status="REFERENCE_ONLY")
    assert reference_for(legacy, plain, None)["amount"] == 594
    assert draft_reference(legacy, plain, None, {}, {}) is None
    assert draft_reference(book, plain, None, {}, {})["amount"] == 724.71
    assert draft_reference(book, mixed, None, {}, {}) is None
    assert reference_for(book, mixed, None) is None
    assert draft_reference(book, plain, None, {"engineer_overrides": {"paint": 0}}, {}) is None


@pytest.mark.parametrize("size, expected", [(20, 25.29), (25, 23.02)])
def test_extra_sd40_rates_are_per_kg_only_in_new_drafts(size, expected):
    from app.services.calculators.estimate_reference import comparison_snapshot, reference_for

    book = comparison_snapshot()
    raw = dict(kind="rebar", catalog_code=f"CIV-REBAR-SD40-DB{size}",
               quantity_evidence_id=f"boq.civil_v2.rebar.SD40.{size}", unit="kg", quantity=1)
    held = dict(quantity_evidence_id=raw["quantity_evidence_id"], unit="kg", quantity=1)
    assert reference_for(book, held, raw)["amount"] == expected
    assert reference_for(book, held, dict(raw, unit="tonne")) is None
    assert reference_for(book, held, dict(raw, quantity=2)) is None
    assert reference_for(book, held, dict(raw, catalog_code=f"CIV-REBAR-SD50-DB{size}")) is None
    assert reference_for(book, dict(held, quantity=0), raw) is None
    assert reference_for(dict(book, edition="TH-2026-12-13-v2"), held, raw) is None


def sample():
    return SimpleNamespace(
        design_run_id=uuid4(),
        spec_json={"preliminary_boq_parameter_register": [{
            "discipline": "electrical", "quantity_evidence_id": "rcbo1",
            "price_status": "UNPRICED", "description": "RCBO", "quantity": 1,
            "unit": "each", "finding": "รอยืนยันรุ่น", "kind": "branch_breaker",
        }]},
        calc_results={
            "boq": {"items": [
                {"quantity_evidence_id": "a", "quantity": 2, "unit": "m", "discipline": "electrical"},
                {"quantity_evidence_id": "rcbo1", "quantity": 1, "unit": "each", "discipline": "electrical"},
                {"quantity_evidence_id": "lost", "quantity": 1, "unit": "each", "discipline": "electrical"},
            ]},
            "sanitary": {"route_measurements": {"rows": [
                {"segment_id": "P-1", "length_m": 3.7, "missing_z": 2, "length_basis": "plan_projection_only"},
            ]}},
        },
        boq_items=[{
            "quantity_evidence_id": "a", "discipline": "electrical", "description": "สายไฟ",
            "unit": "m", "quantity": 2, "unit_price_thb": 50, "total_price_thb": Decimal("100.00"),
            "price_snapshot": {"price_book_id": "book1", "price_book_item_id": "rate1",
                               "price_source_status": "PROVISIONAL", "unit_price": 50,
                               "source_meta": {"supplier": "supplier", "captured_date": "2026-01-01",
                                               "region": "TH-BANGKOK", "vat_basis": "inc_vat_7"}},
        }],
    )


def test_unpriced_wall_joint_keeps_its_evidence_without_hiding_quantity_conflicts():
    from app.services.generators.estimate_review import estimate_review

    data = sample()
    row = data.calc_results["boq"]["items"][-1]
    row.update(discipline="architecture", section="wall_head_joint", description="รอยต่อหัวผนัง", unit="m")
    held = dict(quantity_evidence_id="lost", section=row["section"], unit="m", quantity=1,
                price_status="UNPRICED", finding="รอราคา")
    data.spec_json["preliminary_boq_parameter_register"].append(held)
    review = estimate_review(data)
    assert not review["unmatched_ids"] and not review["conflicts"] and review["priced_total_thb"] == 100
    joint, = [r for r in review["pending"] if r["ref"] == "lost"]
    assert joint["amount"] is None and joint["discipline"] == "architecture"
    held["quantity"] = 2
    assert estimate_review(data)["conflicts"] == ["lost"]


def test_pending_and_unmeasured_are_not_free_or_double_counted():
    from app.services.generators.estimate_review import _digest, estimate_review

    review = estimate_review(sample())
    assert review["priced_count"] == review["pending_count"] == 1
    assert review["pending"][0]["amount"] is None
    assert review["vat_thb"] == 0
    assert review["priced_total_thb"] == 100
    assert review["source_count"] == 3
    assert review["unmatched_ids"] == ["lost"]
    assert review["status"] == "INCOMPLETE"
    assert any(row["ref"] == "P-1" and row["quantity"] is None for row in review["scope"])
    assert review["prices"][0]["status"] == "PROVISIONAL"

    # A lost row names the discipline of its measured source, and no other scope row does.
    def lost(data):
        row, = [r for r in estimate_review(data)["scope"] if r["status"] == "MISSING"]
        assert row["ref"] == "lost" and row["amount"] is None
        return row

    data = sample()
    source = data.calc_results["boq"]["items"]
    assert lost(data)["discipline"] == "electrical"

    # Saved documents print the edition, so the added field must stay outside it.
    review = estimate_review(data)
    pending = [{k: v for k, v in r.items() if k != "price_class"} for r in review["pending"]]
    scope = [{k: v for k, v in r.items() if k != "discipline"} for r in review["scope"]]
    assert review["edition"] == _digest([
        review["run"], sorted(map(_digest, data.boq_items)), sorted(map(_digest, source)), pending, scope, None,
    ])
    assert all("discipline" not in r for r in review["scope"] if r["status"] != "MISSING")
    source.append(dict(source[-1]))
    assert lost(data)["discipline"] == "electrical"
    source[-1]["discipline"] = "civil"
    assert "discipline" not in lost(data)
    source.pop()
    del source[-1]["discipline"]
    assert "discipline" not in lost(data)


def test_edition_includes_frozen_evidence_but_not_row_order():
    from app.services.generators.estimate_review import estimate_review

    data = sample()
    first = estimate_review(data)
    data.calc_results["boq"]["items"].reverse()
    assert estimate_review(data)["edition"] == first["edition"]
    data.boq_items[0]["price_snapshot"]["price_book_id"] = "book2"
    assert estimate_review(data)["edition"] != first["edition"]
    data.boq_items[0]["price_snapshot"]["source_meta"]["vat_basis"] = "VAT_EXCLUDED"
    assert estimate_review(data)["vat_thb"] == 7.0


@pytest.mark.parametrize("change", ["duplicate", "changed_qty", "overlap", "swapped_unit"])
def test_cannot_mark_contradictory_lines_as_reconciled(change):
    from app.services.generators.estimate_review import estimate_review

    data = sample()
    if change == "duplicate":
        data.boq_items.append(dict(data.boq_items[0]))
    if change == "changed_qty":
        data.calc_results["boq"]["items"][0]["quantity"] = 3
    if change == "overlap":
        data.spec_json["preliminary_boq_parameter_register"][0]["quantity_evidence_id"] = "a"
    if change == "swapped_unit":
        data.calc_results["boq"]["items"][0]["unit"] = "roll"
    assert estimate_review(data)["conflicts"]


def test_shop_price_covers_only_an_unselected_bathroom_door_of_its_own_size():
    from app.services.calculators.boq_budget import _wet_doors
    from app.services.calculators.public_price_reference import wet_door_price_snapshot

    opening = dict(id="D", room_id="utility", connects_to_room_id="bath", width_m=0.8, height_m=2.0,
                   status="preliminary", opening_type="door", opening_subtype="single_swing",
                   properties={"assembly_profile": {"source_status": "derived_preliminary",
                                                    "panel_count": 1, "glazed": False}})
    row = dict(quantity_evidence_id="door4", catalog_code="REQUIREMENT-WET-DOOR-D04", unit="each", quantity=1,
               quantity_source_ids=["D"])
    spec = dict(architecture_geometry={"openings": [opening]}, rooms=[dict(id="bath", room_type="bathroom")])
    # Runs from before the price keep their own result.
    assert _wet_doors(spec, [row]) == set()
    spec["wet_door_price_reference"] = wet_door_price_snapshot()
    assert _wet_doors(spec, [row]) == {"door4"}
    for delta in (dict(width_m=0.9), dict(height_m=2.1), dict(catalog_ref="WPC"), dict(status="approved"),
                  dict(connects_to_room_id="hall"), dict(properties={})):
        changed = dict(spec, architecture_geometry={"openings": [dict(opening, **delta)]})
        assert _wet_doors(changed, [row]) == set(), delta
    for delta in (dict(quantity=2), dict(quantity_source_ids=["X"]), dict(catalog_code="ARCH-DOOR-GENERIC")):
        assert _wet_doors(spec, [dict(row, **delta)]) == set(), delta
    spec["wet_door_price_reference"]["material"] = 1
    with pytest.raises(ValueError, match="wet door"):
        _wet_doors(spec, [row])


@pytest.mark.parametrize("phases, amps, modules, circuits, total", [
    (3, 40, None, 24, "18727"), (1, 80, None, 18, "9100"), (3, 40, 72, 34, "18024.19"), (1, 80, 36, 16, "7864.55")],
    ids=["3p-plugon", "1p-plugon", "3p-din", "1p-din"])
def test_panel_price_needs_the_same_rating_and_room_for_every_circuit(phases, amps, modules, circuits, total):
    from app.services.calculators.boq_budget import _panel_rates
    from app.services.calculators.boq_selection import panel_selection
    from app.services.calculators.public_price_reference import panel_price_snapshot

    row = dict(quantity_evidence_id="panel", kind="distribution_panel", unit="set", quantity=1,
               **panel_selection({"phase_count": phases, "main_breaker_a": amps}))
    def panel(rows, size=modules):
        return {"circuits": rows, "panel_basis": {"module_capacity": size}}

    branches = [{"poles": 1}] * circuits
    # Runs from before the price keep their own result.
    assert _panel_rates({}, [row], panel(branches)) == {}
    spec = dict(panel_price_reference=panel_price_snapshot())
    price = _panel_rates(spec, [row], panel(branches))["panel"]
    assert price["material"] + price["labor"] == Decimal(total) and "ASSUMED" in price["note"] and price["url"]
    for bad in ([], [*branches, {"poles": 1}], [{"poles": 3}] * circuits, [{}]):
        assert _panel_rates(spec, [row], panel(bad)) == {}, len(bad)
    for delta in (dict(required_rating={"phase_count": phases, "main_breaker_a": amps + 10}), dict(quantity=2),
                  dict(unit="each"), dict(kind="pump"), dict(catalog_code="ELEC-MDB-3PH-80A")):
        assert _panel_rates(spec, [dict(row, **delta)], panel(branches)) == {}, delta
    # A Run that froze the first edition keeps its plug-on panel. So does a drawn enclosure of another size.
    first = panel_price_snapshot(1)
    few = [{"poles": 1}] * 13
    earlier = _panel_rates(dict(panel_price_reference=first), [row], panel(few))["panel"]
    assert earlier["version"] != price["version"] and "din_rates" not in first
    other = _panel_rates(spec, [row], panel(few, 24))["panel"]
    assert (other["material"], other["source"]) == (earlier["material"], earlier["source"])
    assert earlier["material"] + earlier["labor"] == {3: 18727, 1: 9100}[phases]
    spec["panel_price_reference"]["rates"][row["catalog_code"]]["material"] = 1
    with pytest.raises(ValueError, match="panel price"):
        _panel_rates(spec, [row], panel(branches))


def test_din_breaker_price_needs_the_exact_protection_and_keeps_regional_labour():
    from app.services.calculators.boq_budget import _breaker_rates
    from app.services.calculators.public_price_reference import breaker_price_snapshot

    protection = dict(type="RCBO 30mA", ic_ka=6, rating_a=6, poles=1, requires_rcd=True)
    rows = [dict(quantity_evidence_id=f"b{amps}", kind="branch_breaker", unit="each", quantity=1,
                 required_protection={**protection, "rating_a": amps}) for amps in (6, 10, 16, 20)]
    # Runs from before the price keep the regional rate.
    assert _breaker_rates({}, rows, Decimal(150)) == {}
    spec = dict(breaker_price_reference=breaker_price_snapshot())
    found = _breaker_rates(spec, rows, Decimal(150))
    assert found.keys() == {"b6", "b10", "b16"}, "No price is made up for a rating that the shop page does not cover"
    # Stored Runs carry decimals. The same amperes keep the price and a rating between two sizes finds none.
    stored = [dict(row, quantity_evidence_id=f"b{amps:g}", required_protection={**protection, "rating_a": amps})
              for row, amps in zip(rows, (6.0, 10.0, 16.0, 6.3), strict=True)]
    assert _breaker_rates(spec, stored, Decimal(150)) == found
    assert {(price["material"], price["labor"]) for price in found.values()} == {(Decimal("2428.04"), 150)}
    assert len({price["url"] for price in found.values()}) == 3
    for delta in (dict(ic_ka=10), dict(poles=2), dict(type="MCB"), dict(requires_rcd=False)):
        changed = dict(rows[0], required_protection={**protection, **delta})
        assert _breaker_rates(spec, [changed], Decimal(150)) == {}, delta
    spec["breaker_price_reference"]["rates"]["6"]["material"] = 1
    with pytest.raises(ValueError, match="breaker price"):
        _breaker_rates(spec, rows, Decimal(150))


@pytest.mark.parametrize("page, model, same", [("291915?lang=th", "TURBORA P3500", False),
                                               ("1329359", "Panasonic DH-3WL2TW", True)], ids=["catalogue", "drawn"])
def test_saved_workbook_names_the_heater_behind_its_own_price(page, model, same):
    from io import BytesIO

    from openpyxl import Workbook, load_workbook

    from app.services.calculators.equipment_selection import SHOWER_REFERENCE, heater_price_note
    from app.services.generators.estimate_review import _budget_rows, _price
    from app.services.generators.thai_boq_forms import PR4, add_thai_boq_forms

    url, rate = f"https://www.homepro.co.th/p/{page}", 2390 if same else 3290
    snapshot = {"catalog_presentation": {"code": "ELEC-WATER-HEATER"},
                "source_meta": {"supplier": "HomePro", "source_url": url, "vat_basis": "VAT_INCLUDED"}}
    item = dict(description="Water heater", discipline="electrical", section="equipment", quantity=1, unit="each",
                unit_price_thb=rate, total_price_thb=rate, quantity_evidence_id="heater", price_snapshot=snapshot)
    line = dict(name="ติดตั้งเครื่องทำน้ำอุ่น วงจร C-09", code="HEATER-INSTALL", quantity=1, unit="each", material_thb=1140,
                labor_thb=0, unit_price_thb=1140, total_price_thb=1140, vat_basis="VAT_INCLUDED", basis="ค่าติดตั้ง",
                source="HomePro", version="1", ref="heater_install.C-09", group="equipment", url=url)
    fan = dict(line, name="พัดลม", code="FAN", ref="fan")
    budget = dict(run="T", region="กรุงเทพฯ", items=[line, fan], unmatched=[], budget_total_thb=1, project_total_thb=1,
                  subtotal_thb=1, vat_thb=0)
    book = Workbook()
    add_thai_boq_forms(book, title="T", items=[item], all_items=[item], rooms={}, measured=[], whole_house=False,
                       header=dict(project_name="T", project_code="T", generated_at="2026-12-28"))
    _budget_rows(book, {"boq_budget": budget, "prices": [_price(item, {})]})
    saved = BytesIO()
    book.save(saved)
    book = load_workbook(BytesIO(saved.getvalue()))
    machine, = [row for row in book[PR4].values if type(row[0]) is int]
    install, other = list(book["งบประมาณทั้งหลัง"].values)[-2:]
    assert machine[4] == rate and install[7] == 1140
    for text in (machine[9], install[9]):
        assert model in text and SHOWER_REFERENCE in text and ("ตรงกับรุ่นในแบบ" in text) == same
        assert ("คนละรุ่น" in text) != same
    assert other[9] == "ค่าติดตั้ง"
    # An unknown page or another product gets no model name.
    assert heater_price_note("ELEC-WATER-HEATER", "https://www.homepro.co.th/p/2919150") == ""
    assert heater_price_note("ELEC-WATER-PUMP", url) == heater_price_note("ELEC-WATER-HEATER", None) == ""


def test_fan_price_needs_the_model_that_the_bill_and_the_circuit_name():
    from app.services.calculators.boq_budget import _fan_rates
    from app.services.calculators.public_price_reference import fan_price_snapshot
    from app.services.exhaust_fans import FAN

    row = dict(quantity_evidence_id="fan", kind="ventilation_fan", unit="each", quantity=2,
               required_rating={"power_w": FAN["power_w"], "model": FAN["model"]},
               quantity_source_refs=[{"source_field": "electrical.circuits[C-22].quantity"}])
    circuit = dict(circuit_id="C-22", load_type="ventilation_fan", quantity=2, unit_power_w=FAN["power_w"])
    # Runs from before the price keep their own result.
    assert _fan_rates({}, [row], [circuit]) == {}
    spec = dict(fan_price_reference=fan_price_snapshot())
    price = _fan_rates(spec, [row], [circuit])["fan"]
    assert (price["material"], price["labor"]) == (1060, 1425) and price["note"] and price["url"] == FAN["source"]
    for delta in (dict(quantity=3), dict(unit="set"), dict(kind="pump"), dict(quantity_source_refs=[]),
                  dict(required_rating={"power_w": 27.0, "model": "OTHER"})):
        assert _fan_rates(spec, [dict(row, **delta)], [circuit]) == {}, delta
    for delta in (dict(circuit_id="C-23"), dict(quantity=1), dict(unit_power_w=30), dict(load_type="pump")):
        assert _fan_rates(spec, [row], [dict(circuit, **delta)]) == {}, delta
    spec["fan_price_reference"]["material"] = 1
    with pytest.raises(ValueError, match="fan price"):
        _fan_rates(spec, [row], [circuit])


def test_measured_work_outside_the_bill_has_a_dated_rate_for_each_unit():
    from app.services.calculators.boq_budget import _unbilled_rate
    from app.services.calculators.civil_v2.profile_v2 import ASSUMED_PILE_SAFE_LOAD_KN
    from app.services.calculators.public_price_reference import masonry_price_snapshot, unbilled_price_snapshot

    book, asked = unbilled_price_snapshot(), []

    def regional(code):
        asked.append(code)
        return dict(code=code, material=Decimal(2), labor=Decimal(1))

    def rate(ref, quantity=1, spec=None):
        price, basis = _unbilled_rate(spec or {}, book, dict(ref=ref, quantity=quantity), regional, (Decimal(2), Decimal(1)))
        assert basis and price["material"] > 0 and price["labor"] >= 0
        return price

    # The pile of the rate is the pile that the draft assumes.
    assert book["pile"]["safe_load_kn"] == ASSUMED_PILE_SAFE_LOAD_KN
    # One driving charge for the site: a minimum, a rate per pile, then a ceiling.
    assert [round(rate("unbilled.pile", n)["labor"] * n) for n in (4, 15, 20, 90)] == [28800, 28800, 38400, 80500]
    for ref in ("unbilled.guard_bars", "unbilled.guard_glass", "unbilled.drive", "unbilled.site_chamber",
                "unbilled.terrace_seal", "unbilled.cladding", "unbilled.site_storm_chamber"):
        assert rate(ref)["url"].startswith("https://") and rate(ref)["version"] == book["version"]
    for ref in (*book["regional"], *book["site_pipes"]):
        rate(ref)
    assert asked == [*book["regional"].values(), *(row[2] for row in book["site_pipes"].values())]
    # A Run that froze the first edition still reads the rates it was issued with.
    first = unbilled_price_snapshot(1)
    assert first["version"] != book["version"] and "unbilled.porch" not in first["regional"]
    assert set(book["rates"]) - set(first["rates"]) == {
        "unbilled.terrace_seal", "unbilled.cladding", "unbilled.site_storm_chamber"}
    brick = rate("unbilled.gable_wall", spec={"masonry_price_reference": masonry_price_snapshot()})
    assert (brick["material"], brick["labor"]) == (1306, 195)


def test_equipment_lines_follow_the_run_and_leave_other_sizes_without_a_price():
    from app.services.calculators.boq_budget import _equipment_lines
    from app.services.calculators.public_price_reference import equipment_price_snapshot

    spec = {"equipment_price_reference": equipment_price_snapshot()}
    valves = [
        {"mark": "V-01", "kind": "วาล์ว", "dn_mm": 25, "pipe": "SW-02", "tank_allowance": False},
        {"mark": "V-02", "kind": "วาล์ว", "dn_mm": 25, "pipe": "SW-02", "tank_allowance": True},
        {"mark": "V-04", "kind": "วาล์ว", "dn_mm": 40, "pipe": "SW-04", "tank_allowance": False},
    ]
    unit = {"id": "CDU-a", "mark": "CU-01", "room_id": "a", "status": "derived_preliminary",
            "refrigerant": {"length_m": 6.5}}
    calc = {
        "electrical": {"circuits": [
            {"circuit_id": "C-09", "load_type": "water_heater", "unit_power_w": 3500, "quantity": 2},
            {"circuit_id": "C-10", "load_type": "water_heater", "unit_power_w": 6500, "quantity": 1},
            {"circuit_id": "C-11", "load_type": "lighting", "unit_power_w": 3500, "quantity": 1}]},
        "hvac": {"ac_rooms": [{"room_id": "a", "ac_size": {"recommended_btu": 12000.0}},
                              {"room_id": "b", "ac_size": {"recommended_btu": 9000}}],
                 "split_layout": {"units": [unit, {**unit, "id": "CDU-b", "mark": "CU-02", "room_id": "b",
                                                   "refrigerant": {"length_m": 3.2}},
                                            {"id": "CDU-c", "room_id": "c", "status": "needs_data"}]}},
    }
    lines, gaps = _equipment_lines(spec, calc, valves, ["GT-01"])
    assert {row["ref"]: (row["quantity"], float(price["material"] + price["labor"])) for row, price, _ in lines} == {
        "site_valve.V-01": (1, 266.5), "grease_trap.GT-01": (1, 2100), "heater_install.C-09": (2, 1140), "cooling.base.CDU-a": (1, 600),
        "cooling.pipe.CDU-a": (2.5, 900), "cooling.base.CDU-b": (1, 600)}
    # The tank allowance already pays for V-02.
    assert gaps == ["site_valve.V-04", "heater_install.C-10", "cooling.CDU-c"]
    assert _equipment_lines({}, calc, valves, ["GT-01"]) == ([], [])
    # A Run that froze an earlier book keeps it. The third and later name the model behind the catalogue price.
    for edition in (1, 2, 3, 4):
        earlier = _equipment_lines({"equipment_price_reference": equipment_price_snapshot(edition)}, calc, valves, ["GT-01"])
        assert [row["ref"] for row, *_ in earlier[0]] == [row["ref"] for row, *_ in lines]
        assert ("TURBORA" in equipment_price_snapshot(edition)["heater_install"]["note"]) == (edition >= 3)
    spec["equipment_price_reference"]["cooling"]["base"] = 1
    with pytest.raises(ValueError):
        _equipment_lines(spec, calc, valves, [])


def test_each_floor_use_has_its_own_dated_material_and_only_a_selected_one_is_priced():
    from app.services.calculators.boq_budget import _floor_rates
    from app.services.calculators.boq_selection import FLOOR_DEFAULTS, floor_selection
    from app.services.calculators.public_price_reference import floor_price_snapshot

    rooms = [dict(id=kind, room_type=kind) for kind in ("bedroom", "bathroom", "parking", "terrace")]

    def rows(choices):
        spec = dict(architecture={"floor_material_by_use": choices})
        return [dict(quantity_evidence_id=r["id"], kind="floor_finish", unit="m2", quantity=2, **floor_selection(r, spec))
                for r in rooms]

    chosen, spec = rows(FLOOR_DEFAULTS), dict(floor_price_reference=floor_price_snapshot())
    # Runs from before the price keep their own result.
    assert _floor_rates({}, chosen) == {}
    prices = _floor_rates(spec, chosen)
    assert {key: p["material"] + p["labor"] for key, p in prices.items()} == {
        "bedroom": 613, "bathroom": 674, "parking": 599, "terrace": 515}
    assert {p["use"]: code for code, p in spec["floor_price_reference"]["rates"].items()} == FLOOR_DEFAULTS
    assert "R10" in prices["bathroom"]["source"] and "R11" in prices["terrace"]["source"]
    assert not any(row.get("pricing_hold") for row in chosen)
    # No choice, or a material without a source, stays unpriced.
    assert _floor_rates(spec, rows({})) == {}
    assert set(_floor_rates(spec, rows({**FLOOR_DEFAULTS, "FL2": "OWNER-TILE"}))) == {"bedroom", "parking", "terrace"}
    assert _floor_rates(spec, [dict(chosen[0], unit="set"), dict(chosen[1], kind="concrete")]) == {}
    spec["floor_price_reference"]["rates"]["FLOOR-SPC-5MM"]["material"] = 1
    with pytest.raises(ValueError, match="floor price"):
        _floor_rates(spec, chosen)


def test_pending_d03_comparison_follows_bathroom_across_shared_wall():
    from app.services.calculators.estimate_reference import comparison_snapshot, draft_reference

    held = dict(kind="door", discipline="door_window", unit="each", quantity=1, section="doors",
                quantity_evidence_id="door1", price_status="UNPRICED", status="PRELIMINARY",
                description="D03 Door single_swing ห้องน้ำ บานกันชื้น UPVC/WPC รอยืนยันชนิด",
                source_ids=["D"], quantity_trace={"bath": 1})
    opening = dict(id="D", room_id="kitchen", connects_to_room_id="bath", width_m=0.9, height_m=2,
                   status="preliminary", opening_type="door", opening_subtype="single_swing",
                   properties={"assembly_profile": {"source_status": "derived_preliminary",
                                                    "panel_count": 1, "glazed": False}})
    source = dict(held, catalog_code="REQUIREMENT-WET-DOOR-D03", quantity_source_ids=["D"])
    spec = dict(architecture_geometry={"openings": [opening]}, rooms=[dict(id="bath", room_type="bathroom")])
    book = comparison_snapshot()
    assert draft_reference(book, held, source, spec, {})["key"] == "D03"
    for row in (held, source):
        row["quantity_trace"] = {"unrelated": 1}
    assert draft_reference(book, held, source, spec, {}) is None


def test_regional_draft_uses_separate_material_and_labour_and_never_fills_price():
    from app.services.calculators.estimate_reference import regional_snapshot, regional_reference

    spec = {"regional_cost_reference": regional_snapshot()}
    held = dict(section="plaster_paint", standard_wall_finish=True, wall_face="Exterior side",
                unit="m2", unpriced=True, quantity=112.47)
    choice = regional_reference(held, None, spec, {}, {"key": "WALL_BKK"})
    assert choice["status"] == "REFERENCE_ONLY" and choice["code"] == "ARCH-PLAST-EXT"
    assert choice["totals"]["central_bkk"] == 47237.40
    assert choice["totals"]["north"] == 44875.53
    assert len(choice["totals"]) == 6
    assert held["unpriced"] is True and "unit_price_thb" not in held
    for changed in (dict(unit="m"), dict(quantity=True), dict(quantity=float("nan")), dict(quantity=-1),
                    dict(wall_face="Unknown"), dict(standard_wall_finish=False), dict(unpriced=False)):
        assert regional_reference(dict(held, **changed), None, spec, {}, {"key": "WALL_BKK"}) is None
    assert regional_reference(held, None, {}, {}, {"key": "WALL_BKK"}) is None
    assert regional_reference(held, None, spec, {}, None) is None
    assert regional_reference(held, None, dict(spec, engineer_overrides={"keep": True}), {}, {"key": "WALL_BKK"}) is None
    spec["regional_cost_reference"]["sha256"] = "altered"
    assert regional_reference(held, None, spec, {}, {"key": "WALL_BKK"}) is None


def test_regional_breaker_comparison_needs_matching_source_circuit_and_protection():
    from copy import deepcopy
    from app.services.calculators.estimate_reference import regional_snapshot, regional_reference

    spec = {"regional_cost_reference": regional_snapshot()}
    circuit = dict(circuit_id="C-01", poles=1, breaker_a=6, ic_ka=6, rcd_type="RCBO 30mA", requires_rcd=True)
    calc = {"electrical": {"circuits": [circuit]}}
    held = dict(kind="branch_breaker", discipline="electrical", section="branch_protection",
                status="PRELIMINARY", price_status="UNPRICED", unit="each", quantity=1, unpriced=True,
                quantity_evidence_id="boq.electrical.branch_breaker.011",
                required_protection=dict(type="RCBO 30mA", ic_ka=6, rating_a=6, poles=1, requires_rcd=True),
                quantity_source_refs=[dict(source_field=f"electrical.circuits[C-01].{field}",
                                           source_table="bim.calc_results")
                                      for field in ("breaker_a", "ic_ka", "rcd_type")])
    src = dict(held, catalog_code="REQUIREMENT-C-01-1P-6A")
    before = deepcopy((src, held, spec, calc))
    ref = regional_reference(held, src, spec, calc, None)
    assert ref["code"] == "ELEC-RCBO-DIN" and ref["totals"]["central_bkk"] == 2050
    assert "1P+N" in ref["note"]
    assert (src, held, spec, calc) == before
    for change in (dict(price_status="APPROVED"), dict(quantity=2), dict(unit="set"), dict(model="confirmed"),
                   dict(required_protection={}), dict(quantity_source_refs=[])):
        assert regional_reference(dict(held, **change), src, spec, calc, None) is None
    for change in (dict(poles=2), dict(breaker_a=16), dict(ic_ka=10), dict(rcd_type="MCB"),
                   dict(requires_rcd=False), dict(circuit_id="C-02")):
        wrong = {"electrical": {"circuits": [dict(circuit, **change)]}}
        assert regional_reference(held, src, spec, wrong, None) is None
    calc["electrical"]["circuits"].append(circuit)
    assert regional_reference(held, src, spec, calc, None) is None


def test_regional_excel_sheet_is_optional_and_excluded_from_priced_forms():
    import openpyxl
    from app.services.calculators.estimate_reference import regional_reference, regional_snapshot
    from app.services.generators.estimate_review import _attach_regional_reference

    book = openpyxl.Workbook()
    source = dict(quantity=1, unit="m2", standard_wall_finish=True, wall_face="Room side", unpriced=True)
    ref = regional_reference(source, None, {"regional_cost_reference": regional_snapshot()}, {}, {"key": "WALL_BKK"})
    row = dict(name="ผนังด้านใน", quantity=1, amount=None, status="UNPRICED")
    review = dict(pending=[row], status="PRELIMINARY", edition="test", pending_count=1, conflicts=[], unmatched_ids=[])
    cache = {}
    _attach_regional_reference(book, review, cache)
    assert len(book.worksheets) == 1 and not cache
    row["regional_reference"] = ref
    _attach_regional_reference(book, dict(review, conflicts=["duplicate"]), cache)
    assert len(book.worksheets) == 1 and not cache
    _attach_regional_reference(book, review, cache)
    sheet = book["ราคากลาง 6 ภาค"]
    assert cache[sheet.title]["G7"] == cache[sheet.title]["G8"] == 380
    assert len(cache[sheet.title]) == 12
    assert "ตรวจราคา" in sheet["G8"].value and "$E7*G$5+$F7*G$6" in sheet["G7"].value
    assert row["amount"] is None and row["status"] == "UNPRICED"
    assert len(sheet.data_validations.dataValidation) == 2

@pytest.mark.parametrize("btu,key", [(9000, "09K"), (12000, "12K"), (18000, "18K")])
def test_regional_ac_requires_one_matching_room_circuit_wattage_and_rating(btu, key):
    from copy import deepcopy
    from app.services.calculators.estimate_reference import regional_reference, regional_snapshot

    spec = {"regional_cost_reference": regional_snapshot(),
            "hvac": {k: {"value": v, "source": "system_default"} for k, v in [
                ("ac.refrigerant_default", "R32"), ("ac.type_default", "split_unit"), ("ac.duct_type", "none"),
            ]}}
    ref = {"source_field": "electrical.circuits[C-01].quantity", "source_table": "bim.calc_results"}
    held = dict(kind="air_conditioner", unit="each", quantity=1, discipline="electrical",
                section="connected_equipment", required_rating={"btu": btu}, quantity_trace={"B": 1},
                quantity_source_refs=[ref], quantity_evidence_id="ac1", price_status="UNPRICED",
                status="PRELIMINARY", unpriced=True)
    source = dict(held, catalog_code="ELEC-AC-UNIT")
    room = {"room_id": "B", "ac_size": {"recommended_btu": btu}, "power": {"power_w": btu/10, "eer": 10},
            "circuit_load": {"power_w": btu/10}, "eer_basis": {"minimum": 11, "calculation": 10}}
    device = dict(quantity=1, type="air_conditioner", circuit_id="C-01", room_ids=["B"], power_w=btu/10)
    calc = {"hvac": {"ac_rooms": [room]}, "electrical": {"circuits": [device]}}
    old = deepcopy((held, source, spec, calc))
    ref = regional_reference(held, source, spec, calc, None)
    assert ref["code"] == f"HVAC-AC-{key}" and ref["status"] == "REFERENCE_ONLY"
    assert old == (held, source, spec, calc)
    for delta in ({"power_w": 91}, {"type": "pump"}, {"quantity": True}, {"room_ids": ["A"]}, {"circuit_id": "C-02"}):
        calc["electrical"]["circuits"] = [dict(device, **delta)]
        assert regional_reference(held, source, spec, calc, {"key": "AC9"}) is None
    calc["electrical"]["circuits"] = [device]
    room["ac_size"]["recommended_btu"] = 24000
    assert regional_reference(held, source, spec, calc, None) is None


def test_plug_on_does_not_substitute_din_or_promote_mcb_for_6a():
    from app.services.calculators import hip_panel
    from app.services.calculators.estimate_reference import preliminary_basis, regional_reference, regional_snapshot
    from app.services.calculators.public_price_reference import breaker_price_snapshot

    spec = {"regional_cost_reference": regional_snapshot(),
            "preliminary_basis": preliminary_basis("central_bkk", "thai_standard_plugon")}
    for amps in (6, 10, 16):
        circuit = dict(circuit_id="C-01", poles=1, breaker_type="RCBO", breaker_a=amps,
                       ic_ka=6, rcd_type="RCBO 30mA", requires_rcd=True)
        calc = {"electrical": {"circuits": [circuit]}}
        held = dict(kind="branch_breaker", discipline="electrical", section="branch_protection",
                    status="PRELIMINARY", price_status="UNPRICED", unit="each", quantity=1, unpriced=True,
                    quantity_evidence_id="boq.electrical.branch_breaker.011",
                    required_protection=dict(type="RCBO 30mA", ic_ka=6, rating_a=amps, poles=1, requires_rcd=True),
                    quantity_source_refs=[dict(source_field=f"electrical.circuits[C-01].{field}",
                                               source_table="bim.calc_results")
                                          for field in ("breaker_a", "ic_ka", "rcd_type")])
        source = dict(held, catalog_code=f"REQUIREMENT-C-01-1P-{amps}A")
        result = regional_reference(held, source, spec, calc, None)
        if amps == 6:
            assert result is None
        else:
            assert result["code"] == "ELEC-RCBO-QOVS"
            assert result["status"] == "REFERENCE_ONLY"
        # The three-phase load center takes the same plug-on family, never a DIN rail price. A Run from before the
        # breaker prices left all of its branches open, and it must replay to the same budget.
        center = dict(spec, preliminary_basis=preliminary_basis("central_bkk", "three_phase_load_center"))
        assert regional_reference(held, source, center, calc, None) is None
        center["breaker_price_reference"] = breaker_price_snapshot()
        match = regional_reference(held, source, center, calc, None)
        assert (match or {}).get("code") == (None if amps == 6 else "ELEC-RCBO-QOVS")
        # The panel that the two-storey sheets draw has a DIN rail, which takes every rating.
        rail = dict(spec, preliminary_basis=preliminary_basis("central_bkk", hip_panel.PROFILE))
        assert regional_reference(held, source, rail, calc, None)["code"] == "ELEC-RCBO-DIN"
        circuit["breaker_type"] = "MCB"
        assert regional_reference(held, source, spec, calc, None) is None


def _din_panel(loads):
    from app.services.calculators.estimate_reference import preliminary_basis

    choice = preliminary_basis("central_bkk", "full_rcbo_din_rail")
    rows = [dict(circuit_id=f"C-{i:02}", load_type=load, phase="L1", breaker_type="RCBO", poles=1,
                 requires_rcd=True, rcd_type="RCBO 30mA", breaker_a=6, ic_ka=6)
            for i, load in enumerate(loads, 1)]
    return (dict(phase_count=1, voltage_ln=230, main_breaker_a=50, circuits=rows),
            {"preliminary_panel": choice, "effective_rules": {"electrical": {}}})


def test_din_profile_reports_per_rail_envelope_without_assigning_physical_slots():
    from app.services.mep_design_basis import apply_preliminary_panel

    data, basis = _din_panel(["lighting"] * 2 + ["receptacle"] * 5 + ["water_heater"]
                             + ["air_conditioner"] * 2 + ["pump"])
    apply_preliminary_panel(data, basis)
    info = data["preliminary_panel"]
    check = info["rail_review"]
    assert check["upper_modules"] == 16 and check["lower_modules"] == 6
    assert check["unclassified"] == ["C-08"] and check["over_limit"] == ["upper"]
    assert info["remaining_modules"] == 0 and info["remaining_ways"] == 1
    assert "way_layout" not in data["panel_basis"]
    assert any("16/12" in w for w in data["warnings"])
    small, basis = _din_panel(["lighting", "pump"])
    apply_preliminary_panel(small, basis)
    check = small["preliminary_panel"]["rail_review"]
    assert check["upper_modules"] == 4 and check["lower_modules"] == 2
    assert check["over_limit"] == [] and check["unclassified"] == []
    assert "way_layout" not in small["panel_basis"]


@pytest.mark.parametrize("mutate", ["phase", "voltage", "branch", "duplicate", "empty", "explicit"])
def test_din_profile_preserves_conflicts_and_project_layout(mutate):
    from app.services.mep_design_basis import apply_preliminary_panel

    data, basis = _din_panel(["lighting", "receptacle"])
    if mutate == "phase":
        data["phase_count"] = True
    elif mutate == "voltage":
        data["voltage_ln"] = 220
    elif mutate == "branch":
        data["circuits"][0]["poles"] = True
    elif mutate == "duplicate":
        data["circuits"][1]["circuit_id"] = "C-01"
    elif mutate == "empty":
        data["circuits"] = []
    else:
        data["panel_basis"] = {"way_layout": {"circuit_slots": {"C-02": [1]}}}
    apply_preliminary_panel(data, basis)
    assert data["preliminary_panel"]["status"] == "reference_only"
    assert "rail_review" not in data["preliminary_panel"]
    assert "service_equipment" not in data
    if mutate == "explicit":
        assert data["panel_basis"] == {"way_layout": {"circuit_slots": {"C-02": [1]}}}


@pytest.mark.parametrize("change", ["satang", "identity", "snapshot_rate"])
def test_frozen_price_line_matches_extended_cost_and_evidence(change):
    from app.services.generators.estimate_review import estimate_review

    data = sample()
    row = data.boq_items[0]
    row["price_snapshot"]["quantity_evidence_id"] = "a"
    assert not estimate_review(data)["conflicts"]
    if change == "satang":
        row["total_price_thb"] = Decimal("100.01")
    elif change == "identity":
        row["price_snapshot"]["quantity_evidence_id"] = "other"
    else:
        row["price_snapshot"]["unit_price"] = 51
    assert estimate_review(data)["conflicts"] == ["a"]


@pytest.mark.parametrize("change", ["total", "unit", "rate", "quantity", "edition"])
def test_reference_cache_cannot_disagree_with_regional_price_source(change):
    import openpyxl
    from app.services.calculators.estimate_reference import preliminary_basis, regional_reference, regional_snapshot
    from app.services.generators.estimate_review import _attach_regional_reference

    src = dict(quantity=1, unit="m2", standard_wall_finish=True, wall_face="Room side", unpriced=True)
    spec = {"regional_cost_reference": regional_snapshot(),
            "preliminary_basis": preliminary_basis("north", "full_rcbo_din_rail")}
    ref = regional_reference(src, None, spec, {}, {"key": "WALL_BKK"})
    row = dict(name="ผนัง", quantity=1, amount=None, status="UNPRICED", regional_reference=ref)
    review = dict(pending=[row], status="PRELIMINARY", edition="test", pending_count=1, conflicts=[], unmatched_ids=[])
    if change == "edition":
        spec["preliminary_basis"]["region"]["labor_factor"] = 0
        assert regional_reference(src, None, spec, {}, {"key": "WALL_BKK"}) is None
        return
    if change == "total":
        ref["totals"]["north"] += 0.01
    if change == "unit":
        ref["unit"] = "kg"
    if change == "rate":
        ref["material"] += 1
    if change == "quantity":
        row["quantity"] = 2
    book, cache = openpyxl.Workbook(), {}
    with pytest.raises(ValueError, match="Regional"):
        _attach_regional_reference(book, review, cache)
    assert not cache and len(book.worksheets) == 1


@pytest.mark.parametrize("watts,head,rating", [(190, 18, 200), (208.7, 20, 250), (398.9, 24, 400)])
def test_draft_book_to_excel_isolated_from_payable_total(watts, head, rating):
    import openpyxl
    from app.services.calculators.estimate_reference import preliminary_basis, preliminary_price_data, regional_snapshot
    from app.services.generators.estimate_review import _attach_regional_reference, estimate_review

    data = sample()
    book = preliminary_price_data()
    assert len(book["rates"]) == 45 and len(book["factors"]) == 6
    data.spec_json.update(preliminary_price_book=book, regional_cost_reference=regional_snapshot(),
                          preliminary_basis=preliminary_basis("south", "three_phase_load_center"))
    item = data.spec_json["preliminary_boq_parameter_register"][0]
    item.update(kind="pump", section="connected_equipment", catalog_code="ELEC-WATER-PUMP",
                description="Pump", status="PRELIMINARY", required_rating={"power_w": watts},
                quantity_source_refs=[dict(source_table="bim.calc_results", source_field="electrical.circuits[C-01].quantity")])
    data.calc_results["boq"]["items"][1:] = [item.copy()]
    data.calc_results.update(electrical={"circuits": [dict(circuit_id="C-01", type="pump", power_w=watts, quantity=1)]},
                             sanitary={"pump_power_w": watts, "pump_basis": {"head_m": head}})
    review = estimate_review(data)
    draft = review["preliminary_estimate"]
    assert draft["status"] == "PRELIMINARY" and draft["lines"][0]["code"] == f"SAN-PUMP-{rating}"
    assert draft["regional_subtotals_thb"]["central_bkk"] == {200: 8500, 250: 9300, 400: 15506.30}[rating]
    assert review["subtotal_thb"] == 100 and review["pending"][0]["amount"] is None
    excel, cache = openpyxl.Workbook(), {}
    _attach_regional_reference(excel, review, cache)
    sheet = excel["ราคากลาง 6 ภาค"]
    assert cache[sheet.title]["L8"] == draft["subtotal_thb"] and "$E7" in sheet["L7"].value
    data.spec_json["preliminary_estimate"] = draft
    assert estimate_review(data)["preliminary_estimate"] == draft
    data.calc_results["sanitary"]["pump_basis"]["head_m"] = 25
    with pytest.raises(ValueError, match="frozen design run"):
        estimate_review(data)
    del data.spec_json["preliminary_estimate"]
    assert estimate_review(data)["preliminary_estimate"]["subtotal_thb"] is None
    book["rates"]["STR-DB12-SD40"]["material_thb"] = 1
    with pytest.raises(ValueError, match="snapshot"):
        estimate_review(data)


def test_draft_measured_concrete_requires_matching_grade_and_scope():
    from app.services.calculators.estimate_reference import preliminary_price_data, regional_reference, regional_snapshot

    spec = dict(preliminary_price_book=preliminary_price_data(), regional_cost_reference=regional_snapshot())
    source = dict(quantity_evidence_id="boq.civil_v2.concrete.footing", section="footing_concrete",
                  catalog_code="CIV-STRUCTURAL-CONCRETE-240-CYLINDER", kind="concrete", quantity=2, unit="m3")
    row = dict(source, unpriced=True)
    assert regional_reference(row, source, spec, {}, None)["totals"]["central_bkk"] == 5360
    for change in (dict(quantity=3), dict(catalog_code="CIV-STRUCTURAL-CONCRETE-280-CYLINDER"), dict(unit="m2")):
        assert regional_reference(row, dict(source, **change), spec, {}, None) is None


def test_draft_soil_and_three_phase_do_not_invent_site_or_breaker_data():
    from app.services.calculators.estimate_reference import preliminary_basis, regional_factors
    from app.services.calculators.civil_v2.profile_v2 import resolve_civil_v2_profile
    from app.services.mep_design_basis import apply_preliminary_panel
    from app.services.runtime_spec import apply_regional_soil

    for region in regional_factors():
        choice = preliminary_basis(region, "three_phase_load_center")
        spec = {}
        assert apply_regional_soil(spec, choice)
        profile = resolve_civil_v2_profile(spec)
        assert profile["framing_policy"]["foundation_mode"] == ("pile_cap" if region == "central_bkk" else "isolated")
        assert profile["soil"]["soil_test_required"]
        # Without a soil report no region goes above the value of the regulation.
        assert profile["soil"]["allowable_bearing_kpa"] == 50.0 <= choice["region"]["default_soil_bearing_kpa"]
        assert apply_regional_soil({"civil": {"soil_bearing_kpa": 200}}, choice) is None
    el = dict(phase_count=3, voltage_ll=400, voltage_ln=230, main_breaker_a=63,
              circuits=[dict(poles=3, circuit_id="C-01"), dict(poles=1, circuit_id="C-02")])
    basis = {"preliminary_panel": choice, "effective_rules": {"electrical": {}}}
    apply_preliminary_panel(el, basis)
    panel = el["preliminary_panel"]
    assert panel["remaining_ways"] == 20 and panel["factory_layout"] == "NEEDS_EVIDENCE"
    assert panel["model"] == "QO3-100EZ24G/SN" and panel["layout"] == "three_phase_main_breaker_24_ways"
    assert panel["main_protection"] == "NEEDS_EVIDENCE" and el["main_breaker_a"] == 63
    assert panel["mounting_center_height_m"] == 1.5 and panel["working_clearance_mm"]["depth"] == 1000
    assert "service_equipment" not in el and el["panel_basis"]["usable_ways"] == 24
    assert "way_layout" not in el.pop("panel_basis")
    el["main_breaker_a"] = 125
    apply_preliminary_panel(el, basis)
    assert el["preliminary_panel"]["status"] == "reference_only"


def test_schematic_riser_cannot_be_a_measured_axis_or_plan_quantity():
    from app.services.generators.estimate_review import _scope

    data = sample()
    data.calc_results["sanitary"]["route_measurements"].update(
        axis_binding="sha256/1", rows=[dict(segment_id="R1", missing_z=3, length_basis="schematic_riser")])
    row, = [r for r in _scope(data, []) if r["ref"] == "R1"]
    assert row["status"] == "UNMEASURED" and row["amount"] is row["quantity"] is None
    assert "สัญลักษณ์" in row["reason"]


def test_measured_pipe_length_is_listed_without_a_price():
    from app.services.generators.estimate_review import _scope

    data = sample()
    data.calc_results["sanitary"]["route_measurements"].update(rows=[
        dict(segment_id="P1", missing_z=0, length_m=4.25, length_basis="source_xyz_centerline"),
        dict(segment_id="P2", missing_z=1, length_m=4.25, length_basis="plan_projection_only")])
    rows = {row["ref"]: row for row in _scope(data, [])}
    assert (rows["P1"]["status"], rows["P1"]["quantity"], rows["P1"]["unit"]) == ("REVIEW", 4.25, "m")
    assert (rows["P2"]["status"], rows["P2"]["quantity"]) == ("UNMEASURED", None)
    assert rows["P1"]["amount"] is None


@pytest.mark.asyncio
async def test_separate_regional_catalog_when_db_book_is_absent_or_incomplete():
    from unittest.mock import AsyncMock, Mock

    from fastapi import HTTPException

    from app.api.catalog import preliminary_prices
    from app.services.calculators.estimate_reference import (
        load_preliminary_book, preliminary_price_data, resolve_preliminary_book,
    )

    result = Mock()
    db = Mock(execute=AsyncMock(return_value=result))
    result.mappings.return_value.all.return_value = []
    assert await load_preliminary_book(db) is None
    assert await resolve_preliminary_book(db, use_bundled=False) == (None, "unavailable")
    source = preliminary_price_data()
    for region, (mf, lf) in source["factors"].items():
        response = await preliminary_prices(region, db=db, current_user=Mock())
        assert response.origin == "bundled" and response.status == "PRELIMINARY"
        assert response.vat_basis == "VAT_EXCLUDED"
        assert len(response.items) == 45 and sum(r.addendum for r in response.items) == 1
        assert {r.code for r in response.items} == set(source["rates"])
        for item in response.items:
            original = source["rates"][item.code]
            assert item.unit == original["unit"] and item.source == original["source"]
            assert item.display_unit and item.name and item.code not in item.name
            mat = Decimal(str(original["material_thb"])) * Decimal(str(mf))
            lab = Decimal(str(original["labor_thb"])) * Decimal(str(lf))
            assert (Decimal(str(item.material_thb)), Decimal(str(item.labor_thb))) == (mat, lab)
            assert Decimal(str(item.total_thb)) == (mat + lab).quantize(Decimal("0.01"), rounding="ROUND_HALF_UP")
    for region, code, status in [("north", "STR-DB12", 404), ("invalid", None, 422), ("south", "", 404)]:
        with pytest.raises(HTTPException) as caught:
            await preliminary_prices(region, code=code, db=db, current_user=Mock())
        assert caught.value.status_code == status

    header = {key: value for key, value in source.items() if key != "rates"}
    rows = [
        dict(version=source["version"], is_active=False, code=code, unit=rate["unit"], currency="THB",
             unit_price=Decimal(str(rate["material_thb"])) + Decimal(str(rate["labor_thb"])),
             source_meta={**header, "rate": rate})
        for code, rate in source["rates"].items()
    ]
    result.mappings.return_value.all.return_value = rows
    selected = await preliminary_prices("north", code="STR-DB12-SD40", db=db, current_user=Mock())
    assert selected.origin == "database" and len(selected.items) == 1
    assert selected.items[0].code == "STR-DB12-SD40"
    for invalid in (rows[:-1], rows + rows[:1], [dict(rows[0], unit="kg"), *rows[1:]],
                    [dict(rows[0], unit_price=1), *rows[1:]], [dict(rows[0], is_active=True), *rows[1:]]):
        result.mappings.return_value.all.return_value = invalid
        with pytest.raises(HTTPException) as caught:
            await preliminary_prices("north", db=db, current_user=Mock())
        assert caught.value.status_code == 409
    db.commit.assert_not_called()


def test_missing_price_requires_matching_identity_unit_and_unpriced_status():
    from app.services.calculators.estimate_reference import preliminary_price_data, regional_reference, regional_snapshot

    book = preliminary_price_data()
    spec = dict(preliminary_price_book=book, regional_cost_reference=regional_snapshot())
    for code, rate in book["rates"].items():
        src = dict(catalog_code=code, kind="material", section="test", unit=rate["unit"],
                   quantity=2, quantity_evidence_id="takeoff." + code)
        held = dict(src, unpriced=True, unit_price_thb=None)
        assert regional_reference(held, src, spec, {}, None)["code"] == code
        for change in (dict(unit="unknown"), dict(unpriced=False), dict(unit_price_thb=0),
                       dict(catalog_code="another"), dict(kind="other"), dict(model="other"),
                       dict(required_rating={"poles": 3}), dict(quantity_evidence_id="another")):
            assert regional_reference(dict(held, **change), src, spec, {}, None) is None
        assert held["unit_price_thb"] is None and held["unpriced"]


@pytest.mark.asyncio
async def test_numeric_material_code_is_not_a_substring_or_an_integer():
    from unittest.mock import AsyncMock, Mock

    from app.api.catalog import list_catalog_entries
    from app.schemas.common import PaginationParams
    from app.schemas.filters import CatalogFilterParams, CatalogSortParams

    result = Mock()
    result.scalars.return_value.all.return_value = []
    db = Mock(execute=AsyncMock(return_value=result))
    page = await list_catalog_entries(
        filters=CatalogFilterParams(is_active=True), sort=CatalogSortParams(), code="0101010107200000",
        pagination=PaginationParams(), db=db, current_user=Mock(),
    )
    statement = db.execute.call_args.args[0].compile()
    assert "0101010107200000" in statement.params.values()
    assert " ILIKE " not in str(statement)
    assert "is_active" in str(db.execute.call_args.args[0].whereclause)
    assert page.total == 0 and page.items == []
    db.commit.assert_not_called()


@pytest.mark.asyncio
async def test_boq_elec_groups_interleaved_pending_items_without_duplicate_section_headers():
    import io
    import openpyxl

    from app.services.generators.base import GeneratorInput
    from app.services.generators.boq_generator import BOQGenerator

    boq_items = [
        {
            "description": "Cable C-01 - Lighting",
            "discipline": "electrical",
            "section": "wiring",
            "quantity": 20.0,
            "unit": "m",
            "unit_price_thb": 15.0,
            "total_price_thb": 300.0,
            "price_source_status": "VERIFIED",
            "price_snapshot": {
                "price_source_status": "VERIFIED",
                "unit_price": 15.0,
                "quantity_source_ids": ["c-01"],
            },
            "quantity_evidence_id": "boq.elec.c01",
            "quantity_trace": "c-01: 20.0",
        },
        {
            "description": "Water Heater Bathroom 1",
            "discipline": "electrical",
            "section": "connected_equipment",
            "quantity": 1.0,
            "unit": "each",
            "unit_price_thb": 3290.0,
            "total_price_thb": 3290.0,
            "price_source_status": "VERIFIED",
            "price_snapshot": {
                "price_source_status": "VERIFIED",
                "unit_price": 3290.0,
                "quantity_source_ids": ["wh-1"],
            },
            "quantity_evidence_id": "boq.elec.wh1",
            "quantity_trace": "wh-1: 1.0",
        },
    ]
    interleaved_pending = [
        {
            "discipline": "electrical",
            "section": "branch_protection",
            "description": "RCBO 6A C-01",
            "quantity": 1.0,
            "unit": "each",
            "price_status": "UNPRICED",
            "finding": "Pending catalog confirmation",
            "quantity_evidence_id": "boq.elec.rcbo.c01",
        },
        {
            "discipline": "electrical",
            "section": "connected_equipment",
            "description": "AC 9000 BTU C-14",
            "quantity": 1.0,
            "unit": "each",
            "price_status": "UNPRICED",
            "finding": "Pending catalog confirmation",
            "quantity_evidence_id": "boq.elec.ac.c14",
        },
        {
            "discipline": "electrical",
            "section": "branch_protection",
            "description": "RCBO 6A C-15",
            "quantity": 1.0,
            "unit": "each",
            "price_status": "UNPRICED",
            "finding": "Pending catalog confirmation",
            "quantity_evidence_id": "boq.elec.rcbo.c15",
        },
        {
            "discipline": "electrical",
            "section": "connected_equipment",
            "description": "Water Pump C-17",
            "quantity": 1.0,
            "unit": "each",
            "price_status": "UNPRICED",
            "finding": "Pending catalog confirmation",
            "quantity_evidence_id": "boq.elec.pump.c17",
        },
    ]
    gen_input = GeneratorInput(
        project_id=uuid4(),
        project_name="Section Grouping Guard",
        project_code="SG-01",
        spec_id=uuid4(),
        spec_version=1,
        design_run_id=uuid4(),
        spec_json={
            "lod_level": 200,
            "preliminary_boq_parameter_register": interleaved_pending,
        },
        rooms=[],
        calc_results={"boq": {"items": boq_items}},
        boq_items=boq_items,
    )
    result = await BOQGenerator("BOQ-ELEC").generate(gen_input)
    wb = openpyxl.load_workbook(io.BytesIO(result.content), data_only=True)
    ws = wb["BOQ-ELEC"]
    headers = [
        str(row[0] or "").strip()
        for row in ws.iter_rows(values_only=True)
        if row and str(row[0] or "").strip().startswith("---") and str(row[0] or "").strip().endswith("---")
    ]
    assert headers == ["--- wiring ---", "--- connected_equipment ---", "--- branch_protection ---"]
    assert len(headers) == len(set(headers))
    assert result.metadata["grand_total_thb"] == pytest.approx(3590.0)


@pytest.mark.asyncio
async def test_owner_summary_separates_pump_duty_from_project_price():
    from copy import deepcopy

    import pymupdf

    from app.services.calculators.estimate_reference import regional_snapshot
    from app.services.calculators.pump_duty import match_duty
    from app.services.generators.base import GeneratorInput, required_generator_lineage
    from app.services.generators.estimate_review import estimate_review
    from app.services.generators.owner_summary_generator import OwnerSummaryGenerator

    def compact(text):
        return "".join(text.split())

    old_reason = "รอรุ่นปั๊มที่ตรงกับโหลดและกราฟอัตราการไหลเทียบกับเฮด"
    confirm = "มีรุ่นเบื้องต้น รอยืนยันราคาโครงการ สเปก กราฟ Q-H และโหลดวงจร"
    for flow, design_w, cid, amps in ((60, 281.3, "C-07", 6), (75, 356.8, "C-23", 10), (None, 291.8, "C-09", 6)):
        data = GeneratorInput(project_id=uuid4(), spec_id=uuid4(), project_name="Pump review",
                              project_code="P", spec_version=1, **vars(sample()))
        data.spec_json.update(regional_cost_reference=regional_snapshot(),
                              architecture_geometry=required_generator_lineage(data))
        basis = {"head_m": 20}
        duty = match_duty(flow, 20) if flow else None
        watts = duty["input_w"] if duty else design_w
        circuit = dict(circuit_id=cid, type="pump", quantity=1, power_w=watts, load_va=amps * 230,
                       breaker_a=amps, poles=1, ic_ka=6, rcd_type="RCBO 30mA", requires_rcd=True)
        data.calc_results.update(electrical={"circuits": [circuit]},
                                 sanitary={"pump_power_w": design_w, "pump_basis": basis})

        def refs(*fields):
            return [dict(source_table="bim.calc_results", source_field=f"electrical.circuits[{cid}].{field}")
                    for field in fields]

        # A matched breaker makes the regional table and its unmatched pump row visible.
        register = data.spec_json["preliminary_boq_parameter_register"]
        breaker = register[0]
        breaker.update(section="branch_protection", status="PRELIMINARY", catalog_code=f"REQUIREMENT-{cid}-1P-{amps}A",
                       required_protection=dict(type="RCBO 30mA", ic_ka=6, rating_a=amps, poles=1, requires_rcd=True),
                       quantity_source_refs=refs("breaker_a", "ic_ka", "rcd_type"))
        register.append(dict(kind="pump", section="connected_equipment", discipline="electrical", unit="each",
                             catalog_code="ELEC-WATER-PUMP", quantity=1, quantity_evidence_id="pump",
                             description=f"เครื่องสูบน้ำ {watts:g} วัตต์ วงจร {cid}", finding="รอยืนยันราคา",
                             price_status="UNPRICED", status="PRELIMINARY", required_rating={"power_w": watts},
                             quantity_source_refs=refs("quantity")))
        data.calc_results["boq"]["items"][1:] = deepcopy(register)
        frozen = estimate_review(data)
        if duty:
            basis.update(calculation_peak_flow_lpm=flow, duty=duty)
        before = deepcopy(data)
        review = estimate_review(data)
        result = await OwnerSummaryGenerator().generate(data)
        assert data == before and review["edition"] == frozen["edition"]
        assert review["status"] == "PRELIMINARY" and review["pending_count"] == 2
        assert review["priced_total_thb"] == result.metadata["estimated_cost_thb"] == 100
        pump, = [p for p in review["pending"] if p["ref"] == "pump"]
        assert pump["status"] == "UNPRICED" and pump["amount"] is None
        with pymupdf.open(stream=result.content, filetype="pdf") as pdf:
            text = compact(" ".join(page.get_text() for page in pdf))
        assert compact(f"กำลังปั๊มคำนวณ ณ จุดออกแบบ: {design_w:.0f} W") in text
        assert compact(f"เครื่องสูบน้ำ {watts:g} วัตต์ วงจร {cid}") in text
        assert "อนุมัติติดตั้ง" not in text
        if duty:
            assert compact(f"ปั๊มรุ่นประมาณการ {duty['code']}") in text
            assert compact(f"กำลังไฟฟ้าเข้าสูงสุด (P1 max) {watts} W") in text
            assert compact("โหลดวงจร (VA)") in text
            assert compact(f"ราคาเผื่อเฉพาะเครื่อง {duty['material_thb']:,} บาท (PROVISIONAL)") in text
            assert compact("ไม่รวมค่าติดตั้ง") in text
            assert compact(confirm) in text and compact(old_reason) not in text
            mismatch = deepcopy(data)
            mismatch.calc_results["sanitary"]["pump_basis"]["duty"]["input_w"] += 1
            assert estimate_review(mismatch) == frozen
        else:
            assert compact(old_reason) in text and compact(confirm) not in text
            assert "ปั๊มรุ่นประมาณการ" not in text and "P1max" not in text


def test_review_only_pump_rate_preserves_the_frozen_edition_and_requires_matching_duty():
    from copy import deepcopy
    from app.services.calculators.estimate_reference import regional_snapshot
    from app.services.generators.estimate_review import estimate_review

    data = sample()
    data.spec_json.update(regional_cost_reference=regional_snapshot())
    held = data.spec_json["preliminary_boq_parameter_register"][0]
    held.update(kind="pump", section="connected_equipment", catalog_code="ELEC-WATER-PUMP",
                description="Pump", status="PRELIMINARY", required_rating={"power_w": 291.8},
                quantity_source_refs=[dict(source_table="bim.calc_results", source_field="electrical.circuits[C-01].quantity")])
    data.calc_results["boq"]["items"][1:] = [held.copy()]
    data.calc_results.update(electrical={"circuits": [dict(circuit_id="C-01", type="pump", power_w=291.8, quantity=1)]},
                             sanitary={"pump_power_w": 291.8, "pump_basis": {"head_m": 18}})
    before = deepcopy(data)
    original = estimate_review(data)
    result = estimate_review(data, include_supplement=True)
    ref = result.pop("supplemental_references")["rcbo1"]
    assert result == original and data == before
    assert ref["code"] == "SAN-PUMP-400" and ref["totals"]["central_bkk"] == 15506.30
    # A power-only supplementary comparison overstates the known WP-405R2 operating point.
    hip = deepcopy(data)
    hip.spec_json["hip_pump_review_version"] = 1
    for row in (hip.spec_json["preliminary_boq_parameter_register"][0], hip.calc_results["boq"]["items"][1]):
        row["required_rating"] = {"power_w": 332.4}
    hip.calc_results["electrical"]["circuits"][0]["power_w"] = 332.4
    hip.calc_results["sanitary"]["pump_power_w"] = 332.4
    duty = hip.calc_results["sanitary"]["pump_basis"]
    for head, flow in ((20, 71.165742), (20, 54.21), (14, 54.22), (14, None), (14, 0), (14, float("nan"))):
        duty.update(head_m=head, calculation_peak_flow_lpm=flow)
        screened = estimate_review(hip, include_supplement=True)
        assert "supplemental_references" not in screened
        assert screened["pending"][0]["amount"] is None and screened["priced_total_thb"] == 100
    duty.update(head_m=14, calculation_peak_flow_lpm=54.21)
    matching = estimate_review(hip, include_supplement=True)["supplemental_references"]["rcbo1"]
    assert matching["code"] == "SAN-PUMP-400" and matching["status"] == "REFERENCE_ONLY"
    assert ref["status"] == "REFERENCE_ONLY" and result["priced_total_thb"] == 100
    assert result["pending"][0]["amount"] is None
    data.calc_results["sanitary"]["pump_basis"]["head_m"] = 25
    assert "supplemental_references" not in estimate_review(data, include_supplement=True)
    data.calc_results["sanitary"]["pump_basis"]["head_m"] = 18
    for change in (dict(engineer_overrides={"keep": True}), dict(regional_cost_reference={"changed": True})):
        altered = deepcopy(data)
        altered.spec_json.update(change)
        assert "supplemental_references" not in estimate_review(altered, include_supplement=True)
    held["quantity"] = 2
    assert "supplemental_references" not in estimate_review(data, include_supplement=True)


def test_wall_joint_allowance_matches_the_seed_and_never_extrapolates_to_other_regions():
    import json
    from pathlib import Path

    from app.services.calculators.estimate_reference import regional_snapshot, review_supplement

    seed = Path(__file__).resolve().parents[3] / "database/seeds/geometry_type_catalog_seed_v1.json"
    from app.services.calculators.boq_budget import _masonry_allowance
    from app.services.calculators.public_price_reference import masonry_price_snapshot

    catalog = json.loads(seed.read_bytes())
    brick = masonry_price_snapshot()
    wall, = [w for w in catalog["wall_types"] if w["code"] == brick["code"]]
    assert wall["data"]["thickness_mm"] == brick["thickness_mm"]
    reference = wall["preliminary_rate"]
    for name, key in (("url", "source_url"), ("material", "material_thb"), ("labor", "labor_thb"),
                      ("unit", "unit"), ("region", "region"), ("captured_date", "captured_date"),
                      ("tax_basis", "vat_basis")):
        assert brick[name] == reference[key]
    solid = dict(id="wall", floor_id="floor", thickness_m=.15, is_structural=False)
    snapshot = dict(wall_type={"value": "brick_plaster"}, masonry_price_reference=brick,
                    architecture_geometry={"walls": [solid]})
    volume = dict(ref="wall_volume.floor", unit="m3", source_ids=["wall"])
    priced = _masonry_allowance(snapshot, volume, "central_bkk")
    assert priced["material"] + priced["labor"] == pytest.approx(Decimal(848) / Decimal(".15"))
    assert _masonry_allowance(snapshot, volume, "south") is None
    south = _masonry_allowance(snapshot, volume, "south", (Decimal("1.08"), Decimal("0.95")))
    assert south["material"] == pytest.approx(priced["material"] * Decimal("1.08"))
    assert south["labor"] == pytest.approx(priced["labor"] * Decimal("0.95"))
    assert _masonry_allowance(snapshot, dict(volume, unit="m2"), "central_bkk") is None
    assert _masonry_allowance(snapshot, dict(volume, source_ids=[]), "central_bkk") is None
    for change in (dict(thickness_m=.10), dict(is_structural=True), dict(wall_type_code="other")):
        revised = dict(snapshot, architecture_geometry={"walls": [dict(solid, **change)]})
        assert _masonry_allowance(revised, volume, "central_bkk") is None
    with pytest.raises(ValueError, match="masonry price"):
        _masonry_allowance(dict(snapshot, masonry_price_reference=dict(brick, material=0)), volume, "central_bkk")

    joint, = catalog["wall_head_joints"]
    rate = joint["preliminary_rate"]
    source = dict(quantity_evidence_id="boq.wall_head_joint.w1", quantity_source_ids=["w1"],
                  quantity_source_status="derived_preliminary", discipline="architecture", section="wall_head_joint",
                  kind="wall_head_joint", catalog_code=joint["code"], unit=joint["unit"], quantity=2.52)
    spec = {"regional_cost_reference": regional_snapshot()}
    held = dict(source, status="PRELIMINARY", price_status="UNPRICED", unpriced=True, source_ids=["w1"])
    ref = review_supplement(held, source, spec, {}, None)
    assert joint["data"]["faces"] == 2 and joint["data"]["nominal_gap_mm"] == 50
    assert ref["amount"] == 1503.94 and "totals" not in ref
    assert ref["material"] == rate["material_thb"] and ref["labour"] == rate["labor_thb"]
    assert ref["edition"] == rate["captured_date"] and rate["source_name_th"] in ref["source"]
    for change in (dict(unit="m2"), dict(source_ids=["w2"]), dict(quantity=1), dict(unit_price_thb=1),
                   dict(status="VERIFIED"), dict(unpriced=False), dict(catalog_code="other")):
        assert review_supplement(dict(held, **change), source, spec, {}, None) is None


@pytest.mark.parametrize("kind,category,section,code,unit,expected", [
    ("concrete", "column", "column_concrete", "CIV-STRUCTURAL-CONCRETE-240-CYLINDER", "m3", "STR-CONC-240"),
    ("formwork", "grade_beam", "grade_beam_formwork", None, "m2", "STR-FORMWORK"),
], ids=["concrete", "formwork"])
def test_hip_civil_v2_comparison_needs_the_same_measured_members(kind, category, section, code, unit, expected):
    from app.services.calculators.estimate_reference import regional_reference, regional_snapshot
    from app.services.calculators.preliminary_boq import GRADE_BEAM_FORMWORK_CODE

    snapshot = dict(regional_cost_reference=regional_snapshot())
    source = dict(quantity_evidence_id=f"boq.civil_v2.{kind}.{category}", discipline="civil",
                  kind=kind, catalog_code=code or GRADE_BEAM_FORMWORK_CODE, section=section,
                  unit=unit, quantity=2.25, quantity_source_ids=["A:1", "B:2"])
    held = dict(source, unpriced=True, source_ids=source["quantity_source_ids"])
    assert regional_reference(held, source, snapshot, {}, None) is None
    muji = dict(snapshot, muji_quantity_review_version=1)
    assert regional_reference(held, source, muji, {}, None)["code"] == expected
    assert regional_reference(dict(held, source_ids=["B:2"]), source, muji, {}, None) is None
    spec = dict(snapshot, hip_quantity_review_version=1)
    basis = regional_reference(held, source, spec, {}, None)
    assert basis["status"] == "REFERENCE_ONLY" and basis["code"] == expected
    assert basis["totals"]["central_bkk"] == 2.25 * (2680 if kind == "concrete" else 400)
    assert held.get("unit_price_thb") is None and held["unpriced"]
    for change in (dict(quantity=3), dict(catalog_code="CIV-STRUCTURAL-CONCRETE-280-CYLINDER"),
                   dict(unit="kg"), dict(section="roof"), dict(source_ids=["A:1"]), dict(unpriced=False),
                   dict(unit_price_thb=0), dict(quantity_evidence_id="boq.civil_v2.formwork.column")):
        assert regional_reference(dict(held, **change), source, spec, {}, None) is None
    for ids in ([], ["A:1", "A:1"], ["B:2", "A:1"]):
        assert regional_reference(held, dict(source, quantity_source_ids=ids), spec, {}, None) is None
    assert regional_reference(held, source, dict(spec, engineer_overrides={"keep": True}), {}, None) is None


def test_hip_wall_quantity_keeps_the_stair_enclosure_without_pricing_it_twice():
    from app.services.generators.base import required_generator_lineage
    from app.services.generators.estimate_review import _scope

    data = sample()
    data.project_id, data.spec_id = uuid4(), uuid4()
    wall = dict(id="a", room_id="a", floor_id="f", start_x_m=0, start_y_m=0, end_x_m=4, end_y_m=0,
                height_m=3, thickness_m=.15, adjacent_wall_segment_id="b")
    other = dict(wall, id="b", room_id="b", start_x_m=4, end_x_m=0, adjacent_wall_segment_id="a")
    stair = dict(wall, id="wall-stair-f", wall_type_code="stairwell_exterior_enclosure",
                 start_y_m=5, end_y_m=5, adjacent_wall_segment_id=None)
    door = dict(id="door", wall_segment_id="a", floor_id="f", room_id="a", width_m=1, height_m=2,
                position_along_wall_m=1, sill_height_m=0)
    frozen = dict(schema="scaffold.architecture_geometry_snapshot/2", **required_generator_lineage(data),
                  floors=[dict(id="f", floor_number=1)], rooms=[dict(id=r, floor_id="f") for r in ("a", "b")],
                  walls=[wall, other, stair], openings=[door])
    data.spec_json.update(hip_quantity_review_version=1, architecture_geometry=frozen)

    def volumes(source):
        return [r for r in _scope(data, source) if r["ref"].startswith("wall_volume.")]

    assert volumes([]) == []  # historical snapshots retain the original report
    data.spec_json["hip_envelope_takeoff_version"] = 1
    row, = volumes([])
    assert row["quantity"] == pytest.approx((4 * 3 * 2 - 2) * .15)
    assert row["status"] == "REVIEW" and row["unit"] == "m3" and row["amount"] is None
    assert row["source_ids"] == ["a", "b", "wall-stair-f"]
    assert not any(r["ref"] in row["source_ids"] for r in _scope(data, []))
    # The single-storey fixture has a separate stair scope entry, not a wall source.
    stairs, = [r for r in _scope(data, []) if r["ref"] == "stair"]
    assert stairs["status"] == "NOT_APPLICABLE" and stairs["amount"] is None
    assert not volumes([dict(kind="wall_type", quantity_source_ids=["wall-stair-f"])])
    stair["wall_type_code"] = "different_product"
    assert not volumes([])
    stair["wall_type_code"] = "stairwell_exterior_enclosure"
    for key in ("room_id", "floor_id"):
        owner = door.pop(key)
        assert not volumes([])
        door[key] = owner
    door["width_m"] = 5
    assert not volumes([])


def test_hip_sloping_area_needs_six_frozen_faces_and_the_same_export_boundary():
    from app.services.calculators.roof_geometry import build_roof_edge_trim, solve_declared_hip_roof
    from app.services.generators.base import required_generator_lineage
    from app.services.generators.estimate_review import _scope

    data, plane = _roof_review()
    data.project_id, data.spec_id = uuid4(), uuid4()
    body = data.spec_json["architecture_geometry"]
    body.update(required_generator_lineage(data))
    shape = [(7875., 3075.), (12425., 3075.), (12425., 13925.),
             (2075., 13925.), (2075., 8875.), (7875., 8875.)]
    solved = solve_declared_hip_roof(footprint_mm=shape, roof_type="hip_roof", slope_deg=25.,
                                     eave_elevation_mm=5368.665, overhang_mm=1000.)
    plane["properties"] = dict(solved_geometry=solved, edge_trim=build_roof_edge_trim(
        solved, fascia_drop_mm=200, source_status="profile_default"))
    boundary = [dict(roof_plane_id=plane["id"], vertex_order=i, x_m=x/1000, y_m=y/1000, z_m=z/1000)
                for i, (x, y, z) in enumerate(solved["boundary_mm"])]
    body["ancillary_geometry"]["roof_plane_boundary_vertices"] = boundary
    data.spec_json["hip_quantity_review_version"] = 1

    def roof_area():
        row, = [r for r in _scope(data, []) if r["ref"] == "roof_net"]
        return row

    assert roof_area()["quantity"] is None
    data.spec_json["hip_envelope_takeoff_version"] = 1
    row = roof_area()
    assert row["status"] == "REVIEW" and row["amount"] is None and row["unit"] == "m2"
    assert len(row["source_ids"]) == 6
    assert row["quantity"] == pytest.approx(solved["surface_area_m2"], abs=.000001)
    assert row["quantity"] > solved["plan_area_m2"]
    boundary[0]["x_m"] += .2
    assert roof_area()["quantity"] is None
    boundary[0]["x_m"] -= .2
    body["ancillary_geometry"]["roof_planes"].append(plane)
    assert roof_area()["quantity"] is None
    body["ancillary_geometry"]["roof_planes"].pop()
    solved["faces"][0]["surface_area_m2"] += 1
    assert roof_area()["quantity"] is None


def test_load_center_legacy_replay_accepts_only_the_exact_historical_snapshot():
    from copy import deepcopy
    from app.services.calculators.estimate_reference import preliminary_basis, matches_saved_basis

    current = preliminary_basis("central_bkk", "three_phase_load_center")
    assert matches_saved_basis(current)
    assert "www.se.com/" in current["panel"]["manufacturer_source"]
    old = deepcopy(current)
    old["panel"].pop("manufacturer_source")
    assert not matches_saved_basis(old)
    old["panel"]["panel_layout"] = "three_phase_main_lug_24_ways"
    assert matches_saved_basis(old)
    assert old["panel"]["panel_layout"] == "three_phase_main_lug_24_ways"
    old["panel"]["bus_rating_a"] = 125
    assert not matches_saved_basis(old)
    current["panel"]["dimensions_mm"]["width"] += 1
    assert not matches_saved_basis(current)
    assert not matches_saved_basis({"region": {}})


def test_muji_ceiling_reference_requires_the_bound_finish_and_frozen_rate():
    from app.services.calculators.estimate_reference import regional_reference, regional_snapshot

    for code, rate in (("ARCH-CEIL-GYP9", 415), ("ARCH-SOFFIT-V3", 500)):
        item = dict(quantity_evidence_id="boq.ceiling.c", discipline="architecture", section="ceiling_finish",
                    kind="ceiling_finish", catalog_code=code, unit="m2", quantity=2.5, quantity_source_ids=["c"])
        held = dict(item, source_ids=["c"], unpriced=True)
        old = {"regional_cost_reference": regional_snapshot()}
        spec = dict(old, muji_quantity_review_version=1,
                    architecture={"ceiling_finishes": [dict(finish_id="c", material_ref=code)]})
        assert regional_reference(held, item, old, {}, None) is None
        result = regional_reference(held, item, spec, {}, None)
        assert result["code"] == code and result["totals"]["central_bkk"] == rate * 2.5
        for change in (dict(source_ids=[]), dict(quantity=2), dict(unit="m"), dict(catalog_code="other"),
                       dict(quantity_evidence_id="boq.ceiling.x"), dict(unit_price_thb=0)):
            assert regional_reference(dict(held, **change), item, spec, {}, None) is None
        assert regional_reference(held, item, dict(spec, architecture={}), {}, None) is None
        assert regional_reference(held, dict(item, quantity_source_ids=["d"]), spec, {}, None) is None
        assert regional_reference(held, item, dict(spec, engineer_overrides={"x": True}), {}, None) is None


def test_muji_two_roofs_reject_overlap_changed_boundaries_and_borrowed_evidence():
    from app.services.calculators.estimate_reference import draft_reference, comparison_snapshot, muji_cover_surfaces
    from app.services.calculators.roof_geometry import (
        build_roof_edge_trim, solve_declared_mono_roof, solve_rectangular_roof,
    )

    def source(start, canopy_solver=solve_rectangular_roof):
        planes, vertices = [], []
        for label, left in (("R1", 0), ("R2-CARPORT", start)):
            solver = solve_rectangular_roof if label == "R1" else canopy_solver
            model = solver(
                footprint_mm=[(left, 0), (left + 5000, 0), (left + 5000, 4000), (left, 4000)],
                roof_type="gable" if left == 0 else "mono_pitch", slope_deg=12,
                eave_elevation_mm=3000, overhang_mm=0)
            trim = build_roof_edge_trim(model, fascia_drop_mm=200, source_status="profile_default")
            planes.append(dict(id=label, plane_label=label, floor_id="f", source_spec_id="s", status="preliminary",
                               material="metal_sheet", properties={"solved_geometry": model, "edge_trim": trim}))
            vertices.extend(dict(roof_plane_id=label, vertex_order=i, x_m=x/1000, y_m=y/1000, z_m=z/1000)
                            for i, (x, y, z) in enumerate(model["boundary_mm"]))
        return dict(spec_id="s", ancillary_geometry=dict(roof_planes=planes, roof_plane_boundary_vertices=vertices))

    geometry = source(5000)
    spec = dict(muji_quantity_review_version=1, architecture_geometry=geometry)
    assert muji_cover_surfaces(source(4999)) == {}
    surfaces = muji_cover_surfaces(geometry)
    assert set(surfaces) == {"R1", "R2-CARPORT"}
    model = surfaces["R1"]
    held = dict(section="roof_covering", source_id="R1", geometry_sha256=model["geometry_sha256"],
                net_geometric_area_m2=model["surface_area_m2"], quantity=round(model["surface_area_m2"], 3),
                unit="m2", unpriced=True, material_ref="metal_sheet")
    book = comparison_snapshot()
    assert draft_reference(book, held, None, spec, {})["key"] == "ROOF"
    assert draft_reference(book, dict(held, source_id="R2-CARPORT"), None, spec, {}) is None
    # The materialized carport has a declared mono-pitch polygon, even if it is rectangular.
    mixed = source(5000, solve_declared_mono_roof)
    assert not muji_cover_surfaces(source(4999, solve_declared_mono_roof))
    assert set(muji_cover_surfaces(mixed)) == {"R1", "R2-CARPORT"}
    mixed_spec = dict(spec, architecture_geometry=mixed)
    for key, roof in muji_cover_surfaces(mixed).items():
        line = dict(held, source_id=key, geometry_sha256=roof["geometry_sha256"],
                    net_geometric_area_m2=roof["surface_area_m2"], quantity=round(roof["surface_area_m2"], 3))
        assert draft_reference(book, line, None, mixed_spec, {})["key"] == "ROOF"
    mixed["ancillary_geometry"]["roof_planes"][1]["properties"]["solved_geometry"]["inputs"]["slope_deg"] = 5
    assert not muji_cover_surfaces(mixed)
    assert draft_reference(book, held, None, dict(spec, muji_quantity_review_version=0), {}) is None
    geometry["ancillary_geometry"]["roof_plane_boundary_vertices"][0]["x_m"] += 0.1
    assert not muji_cover_surfaces(geometry)
    assert draft_reference(book, held, None, spec, {}) is None


def test_hip_valley_drains_to_exterior_edges_and_rejects_altered_drops():
    from copy import deepcopy
    from shapely.geometry import LineString, Point, Polygon
    from app.services.calculators.roof_geometry import build_roof_edge_trim, solve_declared_hip_roof
    from app.services.calculators.roof_draft_drainage import with_hip_gutters
    from app.services.calculators.roof_drainage_draft import read_eave_hydraulic_evidence, without_verified_eave_drainage

    for hand in (1, -1):
        shape = [(hand*x, y) for x, y in ((7875., 3075.), (12425., 3075.), (12425., 13925.),
                                           (2075., 13925.), (2075., 8875.), (7875., 8875.))]
        roof = solve_declared_hip_roof(footprint_mm=shape, roof_type="hip_roof", slope_deg=25.,
                                       eave_elevation_mm=5368.665, overhang_mm=1000.)
        plane = dict(id="roof", plane_label="R1", status="preliminary", source="ai",
                     properties=dict(solved_geometry=roof, edge_trim=build_roof_edge_trim(
                         roof, fascia_drop_mm=200, source_status="profile_default")))
        points = [dict(roof_plane_id="roof", vertex_order=i, x_m=x/1000, y_m=y/1000, z_m=z/1000)
                  for i, (x, y, z) in enumerate(roof["boundary_mm"])]
        original = dict(ancillary_geometry=dict(roof_planes=[plane], roof_plane_boundary_vertices=points))
        frozen = with_hip_gutters(original)
        assert without_verified_eave_drainage(frozen) == original
        props = frozen["ancillary_geometry"]["roof_planes"][0]["properties"]
        layout = props["drainage_layout"]
        paths = {row["id"]: row["points_mm"] for row in props["drainage_hydraulics"]["conveyance"]["run_paths"]}
        # The front leader turns to the side wall, clear of the entry canopy and steps below its own eave.
        assert paths["RW-F1-B"][2][:2] == [hand*12675., 3075.] and paths["RW-F1-B"][3] == [hand*13825., 3075., -100.]
        assert paths["RW-F6-B"][2][:2] == [hand*7875., 2825.]
        assert len(layout["outlets"]) == len(layout["gutters"]) == 6
        assert {flow["roof_face_id"] for flow in layout["flow_paths"]} == {f["id"] for f in roof["faces"]}
        cover = Polygon([p[:2] for p in roof["boundary_mm"]])
        assert all(cover.disjoint(LineString(g["points_mm"])) for g in layout["gutters"])
        points_xy = [Point(row["position_mm"]) for row in layout["outlets"]]
        assert min(a.distance(b) for i, a in enumerate(points_xy) for b in points_xy[:i]) > 100
        evidence = read_eave_hydraulic_evidence(frozen)["roof"]
        assert not evidence["passes"] and not evidence["shortfalls"]
        assert len(evidence["missing"]["receiver_ratings"]) == 6
        assert with_hip_gutters(frozen) == frozen
        altered = deepcopy(frozen)
        net = altered["ancillary_geometry"]["roof_planes"][0]["properties"]["drainage_hydraulics"]["conveyance"]
        net["run_paths"][0]["points_mm"][0][2] -= 25
        with pytest.raises(ValueError):
            without_verified_eave_drainage(altered)
        plane["source"] = "user"
        assert with_hip_gutters(original) == original


@pytest.mark.asyncio
async def test_public_book_rejects_partial_import_drift_and_active_entries():
    from copy import deepcopy
    from unittest.mock import AsyncMock, MagicMock

    from app.services.calculators.public_price_reference import (
        public_rates, resolve_public_snapshot, _edition,
    )

    expected = _edition()
    entries = [
        dict(version=expected["version"], active=False, code=code, unit=row["rate"]["unit"],
             entry_active=False, kind="preliminary", name=row["name_th"], source_meta=row,
             currency="THB", unit_price=Decimal(str(row["rate"]["unit_price_thb"])))
        for code, row in expected["items"].items()
    ]
    result = MagicMock()
    db = SimpleNamespace(execute=AsyncMock(return_value=result))
    result.mappings.return_value.all.return_value = []
    bundled = await resolve_public_snapshot(db)
    assert bundled["origin"] == "bundled"
    result.mappings.return_value.all.return_value = list(reversed(entries))
    stored = await resolve_public_snapshot(db)
    assert stored["origin"] == "database" and stored["rates"] == bundled["rates"]
    assert len(public_rates(stored)) == len(entries) == 70
    altered = deepcopy(stored)
    altered["rates"]["TH70-C2066"] = 1
    with pytest.raises(ValueError):
        public_rates(altered)
    for invalid in (entries[1:], entries + [entries[0]], [
        {**entries[0], "source_meta": {**entries[0]["source_meta"], "payable": True}}, *entries[1:]
    ], *[[{**entries[0], **change}, *entries[1:]] for change in (
        dict(unit_price=Decimal("1")), dict(unit="kg"), dict(currency="USD"), dict(active=True),
        dict(entry_active=True), dict(version="stale"), dict(source_meta=None),
    )]):
        result.mappings.return_value.all.return_value = invalid
        with pytest.raises(ValueError):
            await resolve_public_snapshot(db)


def test_public_reference_does_not_promote_mismatched_circuits_or_joint_dimensions():
    from app.services.calculators.public_price_reference import comparable_codes

    protection = dict(rating_a=16, poles=1, ic_ka=6, type="RCBO 30mA", requires_rcd=True)
    row = dict(ref="breaker", quantity=1, unit="each", amount=None, status="UNPRICED",
               regional_reference={"code": "ELEC-RCBO-DIN"})
    assert comparable_codes(row, {"required_protection": protection}) == ["ALRO-16"]
    for change in (dict(rating_a=6), dict(rating_a=10), dict(poles=2), dict(ic_ka=10), dict(requires_rcd=False)):
        assert not comparable_codes(row, {"required_protection": {**protection, **change}})
    assert not comparable_codes({**row, "amount": 0}, {"required_protection": protection})
    assert not comparable_codes({**row, "unit": "kg"}, {"required_protection": protection})
    assert not comparable_codes({**row, "regional_reference": {"code": ["ELEC-RCBO-DIN"]}}, {})
    assert not comparable_codes({**row, "regional_reference": None}, {"kind": "wall_head_joint"})
    assert not comparable_codes({**row, "regional_reference": {"code": "STR-DB12-SD40"}}, {})


def test_public_pump_candidates_need_frozen_flow_head_and_load_and_never_enter_totals():
    from copy import deepcopy
    from app.services.calculators.estimate_reference import regional_snapshot
    from app.services.calculators.public_price_reference import bundled_snapshot
    from app.services.generators.estimate_review import estimate_review

    data = sample()
    data.spec_json["regional_cost_reference"] = regional_snapshot()
    held = data.spec_json["preliminary_boq_parameter_register"][0]
    held.update(kind="pump", section="connected_equipment", catalog_code="ELEC-WATER-PUMP",
                description="Pump", status="PRELIMINARY", required_rating={"power_w": 291.8},
                quantity_source_refs=[dict(source_table="bim.calc_results", source_field="electrical.circuits[C-01].quantity")])
    data.calc_results["boq"]["items"][1:] = [held.copy()]
    data.calc_results.update(electrical={"circuits": [dict(circuit_id="C-01", type="pump", power_w=291.8, quantity=1)]},
                             sanitary={"pump_power_w": 291.8, "pump_basis": {"head_m": 20, "calculation_peak_flow_lpm": 62.46}})
    legacy = estimate_review(data)
    assert "public_comparison" not in legacy
    data.spec_json["public_price_reference"] = bundled_snapshot()
    before = deepcopy(data)
    result = estimate_review(data)
    assert before == data
    assert result["public_comparison"]["matches"] == {"rcbo1": ["C2066"]}
    assert result["public_comparison"]["rates"]["C2066"]["price"] == 8600
    assert result["pending"][0]["amount"] is None and result["priced_total_thb"] == legacy["priced_total_thb"]
    assert result["edition"] != legacy["edition"]
    for change in (dict(head_m=30), dict(calculation_peak_flow_lpm=None), dict(calculation_peak_flow_lpm=0)):
        altered = deepcopy(data)
        altered.calc_results["sanitary"]["pump_basis"].update(change)
        assert not estimate_review(altered)["public_comparison"]["matches"]
    data.calc_results["sanitary"]["pump_power_w"] = 332.4
    assert not estimate_review(data)["public_comparison"]["matches"]


@pytest.mark.asyncio
async def test_boq_protection_uses_one_exact_priced_sku_from_selected_table(test_session):
    from datetime import date

    from app.models.catalog import CatalogEntry, PriceBook, PriceBookItem
    from app.services.design_runs import _rating_mismatch, _resolve_boq_catalog_price

    db = test_session
    spec = dict(type="RCBO 30mA", poles=1, rating_a=10, requires_rcd=True, ic_ka=6)
    line = dict(catalog_code="REQUIREMENT-C-02-1P-10A", discipline="electrical", kind="branch_breaker",
                section="branch_protection", unit="each", pricing_hold="match protection",
                required_protection=spec, quantity_evidence_id="boq.electrical.breaker.C-02")
    books = [PriceBook(name=str(uuid4()), version="v1", effective_from=date(2026, 1, 1), is_active=True)
             for _ in range(2)]
    db.add_all(books)
    meta = dict(supplier="Test", captured_date="2026-01-01", source_url="https://example.org/rcbo",
                region="TH-CENTRAL", vat_basis="VAT_INCLUDED", status="PROVISIONAL", unit="ea")

    async def add(book, data, price, unit="ea"):
        sku = CatalogEntry(code=f"SKU-{uuid4()}", name="Breaker", discipline="electrical", kind="branch_breaker",
                           data=data, unit=unit, is_active=True)
        row = PriceBookItem(price_book=book, catalog_entry=sku, unit_price=Decimal(price), currency="THB",
                            source_meta=meta.copy())
        db.add(row)
        await db.flush()
        return sku, row

    await add(books[1], spec, "200")
    await add(books[0], dict(spec, type="MCB"), "120")
    await add(books[0], dict(spec, type="RCBO 10mA"), "210")
    await add(books[0], spec, "250", "set")

    async def resolve(**changes):
        return await _resolve_boq_catalog_price(db, boq_entry=dict(line, **changes), price_book_id=books[0].id)

    # The selected book has only a 6 A match. A 10 A line must stay unpriced
    # in either order, even if another book has a 10 A SKU.
    six = dict(spec, rating_a=6)
    small, _ = await add(books[0], six, "900")
    six_line = dict(catalog_code="REQUIREMENT-C-01-1P-6A", required_protection=six,
                    quantity_evidence_id="boq.electrical.breaker.C-01")
    with pytest.raises(ValueError, match="no priced branch SKU"):
        await resolve()
    entry, rate, snapshot = await resolve(**six_line)
    assert entry.id == small.id and rate == 900
    assert _rating_mismatch(line, snapshot)
    assert not _rating_mismatch(dict(line, **six_line), snapshot)
    with pytest.raises(ValueError, match="no priced branch SKU"):
        await resolve()

    sku, row = await add(books[0], spec, "1175.75")
    entry, rate, frozen = await resolve()
    assert entry.id == sku.id and rate == 1175.75
    assert frozen["catalog_presentation"]["code"] == sku.code
    assert frozen["price_book_item_id"] == str(row.id) and frozen["price_book_id"] == str(books[0].id)
    assert frozen["price_source_status"] == "PROVISIONAL" and frozen["source_meta"]["vat_basis"] == "VAT_INCLUDED"
    assert not _rating_mismatch(line, frozen)
    for mismatch in (dict(type="MCB"), dict(poles=True), dict(ic_ka=None), dict(ic_ka=10),
                     dict(requires_rcd=1), dict(rating_a=16)):
        other = dict(spec, **mismatch)
        assert _rating_mismatch(dict(line, required_protection=other), frozen)
        with pytest.raises(ValueError):
            await resolve(required_protection=other)
    with pytest.raises(ValueError):
        await resolve(required_protection={})
    with pytest.raises(ValueError):
        await resolve(required_rating={"power_w": 40})
    for invalid in (dict(vat_basis="unknown"), dict(status="REFERENCE_ONLY"), dict(unit="set")):
        row.source_meta = dict(meta, **invalid)
        await db.flush()
        with pytest.raises(ValueError):
            await resolve()
    row.source_meta = meta.copy()
    await add(books[0], spec, "1150")
    with pytest.raises(ValueError, match="ambiguous"):
        await resolve()
    assert frozen["source_meta"] == meta


@pytest.mark.asyncio
async def test_catalog_price_lookup_reads_exact_table_code_and_book(test_session):
    from datetime import date

    from app.api import catalog
    from app.models.catalog import CatalogEntry, PriceBook, PriceBookItem
    from src.database.seeds.seed_catalog_price_v2 import seed_preliminary_price_book

    db = test_session
    assert await seed_preliminary_price_book(db) == 45
    code = "0" + str(uuid4().int)[:15]
    item = CatalogEntry(code=code, name="Test", kind="concrete_material", discipline="civil", unit="m³")
    books = [PriceBook(name=str(uuid4()), version=f"v{i}", effective_from=date(2026, 1, 1)) for i in range(2)]
    db.add_all([PriceBookItem(price_book=book, catalog_entry=item, unit_price=Decimal(2100 + i),
                              currency="THB", source_meta={"status": "unverified"}) for i, book in enumerate(books)])
    await db.flush()

    async def lookup(key, book=None):
        return await catalog.catalog_prices(code=key, price_book_id=book, db=db, current_user=None)

    assert await lookup(code[1:]) == [] and await lookup(code, uuid4()) == []
    assert len(await lookup(code)) == 2
    one, = await lookup(code, books[1].id)
    assert one.code == code and one.unit_price_thb == 2101 and one.version == "v1"
    assert one.price_book_id == books[1].id and one.catalog_entry_id == item.id
    assert one.status == "UNVERIFIED" and one.vat_basis is None
    ceiling, = await lookup("ARCH-CEIL-GYP9")
    assert ceiling.unit_price_thb == 415 and ceiling.unit == "m2" and ceiling.status == "PRELIMINARY"
    assert not ceiling.book_active and ceiling.vat_basis == "VAT_EXCLUDED"


@pytest.mark.asyncio
async def test_boq_database_draft_prices_exact_measured_finishes_once(test_session):
    from app.api.design_runs import get_boq
    from app.services.calculators.estimate_reference import (
        preliminary_basis, regional_snapshot, resolve_preliminary_book,
    )
    from app.services.generators.estimate_review import estimate_review
    from src.database.seeds.seed_catalog_price_v2 import seed_preliminary_price_book

    await seed_preliminary_price_book(test_session)
    rows = {}
    book, origin = await resolve_preliminary_book(test_session, use_bundled=False, row_ids=rows)
    assert origin == "database" and len(rows) == 45
    data = sample()
    code = "ARCH-CEIL-GYP9"
    ceiling = dict(quantity_evidence_id="boq.ceiling.c", discipline="architecture", section="ceiling_finish",
                   kind="ceiling_finish", catalog_code=code, unit="m2", quantity=2.5, quantity_source_ids=["c"],
                   description="Ceiling")
    data.calc_results["boq"]["items"][1:] = [ceiling]
    source = dict(code=code, price_source_sha256=book["sha256"], source_status="PROVISIONAL",
                  board_thickness_mm=9, environment="interior_humid", board="MoistBloc")
    data.spec_json.update(
        preliminary_price_book=book, preliminary_price_origin=origin, preliminary_price_rows=rows,
        preliminary_basis=preliminary_basis("central_bkk", "full_rcbo_din_rail"),
        regional_cost_reference=regional_snapshot(), hip_ceiling_review_version=1,
        architecture={"ceiling_finishes": [dict(finish_id="c", material_ref=code)]},
        preliminary_ceiling_parameter_register=[dict(finish_id="c", catalog_source=source, catalog_code=code,
                                                     net_finish_area_m2=2.5)],
        preliminary_boq_parameter_register=[dict(ceiling, source_ids=["c"], price_status="UNPRICED",
                                                 finding="No project rate")],
    )
    review = estimate_review(data)
    draft = review["preliminary_estimate"]
    estimate = draft["provisional"]
    assert estimate["subtotal_thb"] == 1037.50 and review["subtotal_thb"] == 100
    assert estimate["status"] == "PROVISIONAL" and estimate["vat_basis"] == "VAT_EXCLUDED"
    assert estimate["payable"] is False and estimate["price_book_id"] == book["id"]
    item, = estimate["items"]
    assert item["quantity_evidence_id"] == "boq.ceiling.c" and item["unit_price_thb"] == 415
    assert item["price_book_item_id"] == rows[code]["price_book_item_id"]
    run = SimpleNamespace(id=uuid4(), input_snapshot={"preliminary_estimate": draft})
    response = await get_boq(run=run, db=test_session, current_user=None)
    assert response.provisional_estimate == estimate and not response.items and response.grand_total_thb == 0
    for key, value in (("board", "other"), ("board_thickness_mm", 12), ("price_source_sha256", "other")):
        original = source[key]
        source[key] = value
        assert "provisional" not in estimate_review(data)["preliminary_estimate"]
        source[key] = original
    data.spec_json["preliminary_price_origin"] = "bundled"
    assert "provisional" not in estimate_review(data)["preliminary_estimate"]
    data.spec_json["preliminary_price_origin"] = origin
    data.spec_json["preliminary_boq_parameter_register"].clear()
    data.boq_items.append(dict(ceiling, unit_price_thb=420, total_price_thb=1050))
    priced = estimate_review(data)
    assert priced["subtotal_thb"] == 1150 and "provisional" not in priced["preliminary_estimate"]


def _exercise_optional_scope(data, review, quote):
    from copy import deepcopy
    from io import BytesIO
    from openpyxl import load_workbook
    from pydantic import ValidationError
    from app.services.calculators.optional_scope import OptionalDraft, optional_context, optional_review
    from app.services.generators.optional_boq import optional_workbook

    data = deepcopy(data)
    data.project_id, data.spec_id = uuid4(), uuid4()
    data.has_ev = True
    data.calc_results["solar"] = {"intent": "ready"}
    data.calc_results["electrical"] = {"coordination_devices": [{"id": "P-L01"}]}
    saved = dict(review, prices=[dict(ref="a", name="สายไฟ", amount=100)],
                 edition="frozen", run=str(data.design_run_id), status="PRELIMINARY",
                 subtotal_thb=100, included_thb=0, vat_thb=7, boq_budget=quote)
    identity = dict(run_id=data.design_run_id, spec_id=data.spec_id,
                    project_id=data.project_id, edition="frozen")
    original = deepcopy(saved)
    assert len(optional_context(data, saved)["scopes"]) == 10
    first = optional_review(data, saved, OptionalDraft(**identity, rows=[]))
    assert len(first.rows) == 10 and all(r.status == "PENDING" and r.amount_thb is None for r in first.rows)
    assert first.base_total_thb == first.combined_total_thb == quote["budget_total_thb"]

    def select(code, ref, **changes):
        return dict(dict(code=code, refs=ref, detail="=not_a_formula", decision="ADD", quantity=1,
                         rate=100, source="draft source", checked=True), **changes)

    rows = [
        select("FENCE", "north-1", quantity="2.005", rate="1.00"),
        select("YARD", "new-east", quantity=10),  # same area as roof, different identity
        select("LIGHT", "P-l01"),
        select("PV", "new", pv_stage="ready"),
        select("EV", "new-ev"),
        select("GATE", "pipe_fitting"),
        select("BACKUP", "battery-1", rate=None),
        select("DATA", "duct-x, duct-y"),
        select("CCTV", " Duct-x"),
        select("LPS", "rod-1", source=""),
    ]
    draft = OptionalDraft(**identity, rows=rows)
    result = optional_review(data, saved, draft)
    by_code = {item.code: item for item in result.rows}
    assert result.payable is False and result.status == "INCOMPLETE"
    assert result.additional_before_vat_thb == 1002.01
    assert by_code["FENCE"].amount_thb == 2.01 and by_code["YARD"].amount_thb == 1000
    assert result.combined_total_thb == pytest.approx(
        result.base_total_thb + 1002.01 + result.additional_vat_thb
    )
    for code in ("LIGHT", "DATA", "CCTV", "GATE", "EV", "PV"):
        assert by_code[code].status == "REVIEW" and by_code[code].amount_thb is None
    for code in ("BACKUP", "LPS"):
        assert by_code[code].quantity == 1 and by_code[code].status == "UNPRICED"
        assert by_code[code].amount_thb is None
    book = load_workbook(BytesIO(optional_workbook(result, saved)))
    assert book["งานเพิ่ม"]["F3"].data_type == "s" and book["งานเพิ่ม"]["F3"].value == "=not_a_formula"
    assert book["งานเพิ่ม"]["L3"].value == 2.01 and book["งานเพิ่ม"]["L12"].value is None
    assert book["สรุป"]["B13"].value == pytest.approx(result.combined_total_thb)

    # The base bill already paves the parking bay and the terrace, both 10 m2.
    bay, deck, spare = uuid4(), uuid4(), uuid4()
    paved = deepcopy(data)
    paved.calc_results["boq"]["items"] += [{
        "item_id": f"BOQ-ARCH-FLOOR-{key}", "kind": "floor_finish", "section": "floor_finish",
        "quantity_evidence_id": f"boq.floor_finish.{key}", "quantity": 10, "unit": "m2",
        "quantity_trace": {str(key): 10},
    } for key in (bay, deck)] + [{
        "item_id": "BOQ-ELECTRICAL-LIGHT-001", "kind": "light", "section": "lighting",
        "quantity_evidence_id": "boq.electrical.light.001", "quantity": 10, "unit": "each",
    }]
    paved.rooms = [{"id": bay, "name": "Parking", "room_type": "parking", "floor_number": 1}]
    paved.spec_json = {**paved.spec_json, "architecture_geometry": {"rooms": [
        {"id": str(bay), "room_code": "PARK-01", "name": "Parking", "room_type": "parking"},
        {"id": str(deck), "room_code": "TER-01", "name": "Front deck", "room_type": "terrace"},
        {"id": str(spare), "room_code": "PARK-02", "name": "Second bay", "room_type": "parking"},
    ]}}
    before = deepcopy(paved)

    def added(code, ref):
        answer = optional_review(paved, saved, OptionalDraft(**identity, rows=[select(code, ref, quantity=10)]))
        return answer, next(row for row in answer.rows if row.code == code)

    for ref in (f"boq.floor_finish.{bay}", f"BOQ-ARCH-FLOOR-{bay}", str(bay), str(bay).upper(), " park-01 ",
                "Parking", "carport", "ที่จอดรถ", "ที่จอดรถ (ชั้น 1)", "โรงรถ", "drive-east, PARK-01",
                str(deck), "TER-01", "Front deck", "เฉลียง",
                "FL3", " fl4 ", "ระเบียงและเฉลียง", "drive-east, FL3"):
        answer, line = added("YARD", ref)
        assert line.status == "REVIEW" and line.amount_thb is None and "ซ้ำกับงาน" in line.reason, ref
        assert answer.combined_total_thb == answer.base_total_thb == result.base_total_thb
    # An equal area is not a duplicate, and neither is a bay that the bill never measured.
    # A lamp may name the bay it lights, because paving and lighting are separate work.
    for code, ref in (("YARD", "drive-east"), ("YARD", "P-L01-apron"), ("YARD", "PARK-02"), ("LIGHT", "PARK-01")):
        answer, line = added(code, ref)
        assert line.status == "PROVISIONAL" and line.amount_thb == 1000, ref
        assert answer.base_total_thb == result.base_total_thb and answer.additional_before_vat_thb == 1000
    # A lamp that the bill already counts is not new work, by either of its bill references.
    for ref in ("BOQ-ELECTRICAL-LIGHT-001", "boq.electrical.light.001", "PARK-01, boq-electrical-light-001"):
        answer, line = added("LIGHT", ref)
        assert line.status == "REVIEW" and line.amount_thb is None and "ซ้ำกับงาน" in line.reason, ref
        assert answer.combined_total_thb == result.base_total_thb
    assert vars(paved) == vars(before)
    # Every room type of one BOQ floor group answers to the same common names, whatever the room is called.
    for bay_type, deck_type in (("garage", "balcony"), ("carport", "porch"), (" Garage ", "veranda")):
        paved = deepcopy(before)
        frozen_bay, frozen_deck, _ = paved.spec_json["architecture_geometry"]["rooms"]
        for room in (paved.rooms[0], frozen_bay):
            room.update(name="Bay A", room_type=bay_type)
        frozen_deck.update(name="Deck A", room_type=deck_type)
        for ref in ("Bay A", "PARK-01", "parking", "garage", "carport", "ที่จอดรถ", "โรงรถ", "FL3",
                    "Deck A", "ระเบียง", "เฉลียง", "FL4"):
            answer, line = added("YARD", ref)
            assert line.status == "REVIEW" and line.amount_thb is None and "ซ้ำกับงาน" in line.reason, (bay_type, ref)
            assert answer.combined_total_thb == result.base_total_thb
        # The same 10 m2 at another place is separate work, and so is the bay that the bill never measured.
        for ref in ("Bay B", "drive-east", "PARK-02"):
            answer, line = added("YARD", ref)
            assert line.status == "PROVISIONAL" and line.amount_thb == 1000, (bay_type, ref)
    # Without a measured bay, its common name and surface code are free.
    paved = deepcopy(before)
    paved.calc_results["boq"]["items"] = [
        row for row in paved.calc_results["boq"]["items"] if str(bay) not in (row.get("quantity_trace") or {})]
    assert added("YARD", "โรงรถ")[1].status == added("YARD", "FL3")[1].status == "PROVISIONAL"
    assert added("YARD", "FL4")[1].status == "REVIEW"
    assert saved == original
    for key in identity:
        other = {**identity, key: "stale" if key == "edition" else uuid4()}
        with pytest.raises(ValueError, match="source BOQ"):
            optional_review(data, saved, OptionalDraft(**other, rows=rows))
    for invalid in ([rows[0], rows[0]], [select("YARD", "yard", rate=-1)],
                    [select("GATE", "gate", quantity="0.5")], [select("OTHER", "unknown")]):
        with pytest.raises(ValidationError):
            OptionalDraft(**identity, rows=invalid)


@pytest.mark.asyncio
async def test_budget_prices_missing_work_once_without_repricing_the_project(test_session):
    from app.services.calculators.boq_budget import build_budget
    from app.services.calculators.estimate_reference import resolve_preliminary_book
    from app.services.calculators.public_price_reference import resolve_public_snapshot
    from src.database.seeds.seed_catalog_price_v2 import seed_preliminary_price_book, seed_public_price_book

    await seed_preliminary_price_book(test_session)
    await seed_public_price_book(test_session)
    await seed_public_price_book(test_session)
    public = await resolve_public_snapshot(test_session)
    assert public["origin"] == "database" and len(public["rates"]) == 70
    book, origin = await resolve_preliminary_book(test_session, use_bundled=False)
    data = sample()
    data.spec_json.update(public_price_reference=public, preliminary_price_book=book, preliminary_price_origin=origin)
    data.calc_results["sanitary"] = {"route_measurements": {"rows": [
        dict(segment_id="S", material="PPR", system="supply", diameter_mm=20, length_m=10),
    ]}}
    data.calc_results["boq"]["items"] = data.calc_results["boq"]["items"][:1]

    def work(ref, qty, unit, code=None):
        row = dict(ref=ref, name=ref, quantity=qty, unit=unit, status="REVIEW" if qty is not None else "UNMEASURED")
        if code:
            row.update(regional_reference={"code": code}, status="UNPRICED")
        return row

    review = dict(conflicts=[], unmatched_ids=[], priced_total_thb=107, prices=[{"ref": "a"}],
                  pending=[work("finish.roof.1", 10, "m2", "ARCH-ROOF-MS40")],
                  scope=[work("roof_net", 10, "m2"), work("roof_waste", None, None),
                         work("S", 10, "m"), work("pipe_fitting", None, None), work("pipe_support", None, None)])
    quote = build_budget(data, review)
    assert not quote["unmatched"] and not quote["payable"]
    items = {r["ref"]: r for r in quote["items"]}
    assert len(quote["items"]) == len(items) == 5 and "roof_net" not in items
    assert items["roof_waste"]["total_price_thb"] == 256
    assert items["pipe_fitting"]["total_price_thb"] == 312.46
    assert items["pipe_support"]["total_price_thb"] == 62.49
    assert quote["budget_total_thb"] == pytest.approx(107 + quote["subtotal_thb"] + quote["vat_thb"])
    from copy import deepcopy
    from app.services.price_review import verify_budget

    def verify(saved):
        return verify_budget(data, review, saved)

    verify(quote)
    verify({**quote, "items": list(reversed(quote["items"]))})
    _exercise_optional_scope(data, review, quote)

    # The note of the tank named one house until 24 December 2026. The Runs of that time keep their budget.
    water_run = deepcopy(data)
    water_run.calc_results["sanitary"]["tank"] = {"tank_unit_sizes_l": [1000]}
    water = build_budget(water_run, review)
    verify_budget(water_run, review, water)
    for change, accepted in (({"note": "MUJI ตรวจรุ่นและฐานรอง"}, True), ({"note": "HIP ตรวจรุ่นและฐานรอง"}, False),
                             ({"note": "MUJI ตรวจรุ่นและฐานรอง", "material_thb": 1.0}, False)):
        early = {**water, "items": [{**r, **change} if r["ref"] == "tank.1" else r for r in water["items"]]}
        assert early["items"] != water["items"]
        if accepted:
            verify_budget(water_run, review, early)
            continue
        with pytest.raises(ValueError, match="tank.1"):
            verify_budget(water_run, review, early)

    from app.services.calculators.public_price_reference import septic_price_snapshot

    from app.services.calculators.roof_draft_drainage import _pipe_capacity, _pipe_ref

    rain = deepcopy(data)
    run_spec = dict(capacity_lpm=_pipe_capacity(100), capacity_ref=_pipe_ref(100))
    paths = [dict(id="RW-down", next_run_id="RW-out", **run_spec),
             dict(id="RW-out", receiver_ref="pit", **run_spec)]
    network = dict(runs=paths, outlet_links=[dict(outlet_id="dp", run_id="RW-down")])
    outlet = dict(id="dp", diameter_mm=100)
    props = dict(drainage_layout=dict(outlets=[outlet]), drainage_hydraulics=dict(conveyance=network))
    rain.spec_json["architecture_geometry"] = dict(ancillary_geometry=dict(roof_planes=[dict(id="R", properties=props)]))
    rain_review = dict(review, scope=[work("rain.R.RW-down", 3, "m"), work("rain.R.RW-out", 1, "m")])
    assert {r["code"] for r in build_budget(rain, rain_review)["items"] if r["group"] == "drainage"} == {"B1113"}
    rain.spec_json["rain_pipe_price_version"] = 1
    for diameter in (100, 75, 100):
        outlet["diameter_mm"] = diameter
        rainfall = build_budget(rain, rain_review)
        lines = [r for r in rainfall["items"] if r["group"] == "drainage"]
        if diameter == 100:
            assert [r["code"] for r in lines] == ["SAN-PVC-4"] * 2
            assert [r["unit_price_thb"] for r in lines] == [299, 299]
        else:
            assert not lines and len(rainfall["unmatched"]) == 2
        paths.reverse()
    paths[1]["next_run_id"] = "RW-down"
    assert len(build_budget(rain, rain_review)["unmatched"]) == 2
    paths[1]["next_run_id"] = "absent"
    assert len(build_budget(rain, rain_review)["unmatched"]) == 2

    tank_run = deepcopy(data)
    tank_run.calc_results["sanitary"]["septic"] = {"tank_unit_sizes_l": [2000]}
    old = build_budget(tank_run, review)
    legacy, = [r for r in old["items"] if r["ref"] == "septic.1"]
    assert (legacy["code"], legacy["total_price_thb"]) == ("C2015", 11862.50)
    verify_budget(tank_run, review, old)
    tank_run.spec_json["septic_price_reference"] = septic_price_snapshot()
    current = build_budget(tank_run, review)
    exact, = [r for r in current["items"] if r["ref"] == "septic.1"]
    assert (exact["code"], exact["material_thb"], exact["labor_thb"]) == ("C2016", 10890, 2400)
    assert exact["vat_basis"] == "VAT_INCLUDED" and current["vat_thb"] == old["vat_thb"]
    assert current["budget_total_thb"] == pytest.approx(old["budget_total_thb"] + 1427.50)
    verify_budget(tank_run, review, current)
    with pytest.raises(ValueError, match="budget"):
        verify_budget(tank_run, review, old)
    for sizes in ([1500, 1200, 2500, 2000], [2000, 2500, 1200, 1500]):
        tank_run.calc_results["sanitary"]["septic"]["tank_unit_sizes_l"] = sizes
        units = [r for r in build_budget(tank_run, review)["items"] if r["ref"].startswith("septic.")]
        assert [r["code"] for r in units] == [
            {1200: "C2014", 1500: "C2015", 2000: "C2016", 2500: "C2017"}[size] for size in sizes]
        assert "ใหญ่กว่า" in units[sizes.index(1500)]["basis"]
    tank_run.spec_json["septic_price_reference"]["rates"]["C2016"]["labor"] = 0
    with pytest.raises(ValueError, match="septic price"):
        build_budget(tank_run, review)

    # A PDF, UI and workbook can all agree on a stale total. Replay the actual source rows.
    for broken in (quote["items"][:-1], quote["items"] + [quote["items"][0]],
                   [*quote["items"][:-1], quote["items"][0]]):
        with pytest.raises(ValueError, match="budget"):
            verify({**quote, "items": broken})
    for field, wrong in (("run", "foreign"), ("regional_sha256", "other"), ("vat_thb", 0),
                         ("budget_total_thb", 1), ("covered", []), ("payable", True)):
        with pytest.raises(ValueError, match="budget"):
            verify({**quote, field: wrong})
    for key in ("quantity", "unit_price_thb", "total_price_thb", "unit", "vat_basis", "code", "version"):
        corrupt = deepcopy(quote)
        corrupt["items"][0][key] = None
        with pytest.raises(ValueError, match="finish.roof.1"):
            verify(corrupt)
    verify(quote)
    from openpyxl import Workbook
    from app.services.generators.thai_boq_forms import PR4, add_thai_boq_forms

    def render(frozen, **overrides):
        workbook = Workbook()
        header = dict(project_name="Draft", project_code="T", generated_at="2026-12-21", run_id=quote["run"])
        row = dict(section="roof_covering", description="Metal sheet", quantity=10, unit="m2",
                   quantity_evidence_id="finish.roof.1", unpriced=True)
        add_thai_boq_forms(workbook, title="Draft", header=header, items=[], all_items=[], rooms={},
                           measured=[{**row, **overrides}], whole_house=False, budget=frozen)
        if frozen:
            assert workbook[PR4].column_dimensions["N"].hidden
        return next(r for r in workbook[PR4].values if type(r[0]) is int)

    linked = render(quote)
    roof = items["finish.roof.1"]
    assert linked[4] is linked[6] is None and "ราคาตั้งงบเบื้องต้น" in linked[9]
    assert roof["source"] in linked[9] and roof["version"] not in linked[9]
    assert linked[10:13] == (roof["unit_price_thb"], roof["total_price_thb"], roof["ref"])
    assert linked[13] == (f"PROVISIONAL · {roof['code']} · {roof['source']} · "
                          f"{roof['version']} · {roof['vat_basis']}")
    assert len(render(None)) == 10
    partial = {**quote, "status": "INCOMPLETE", "unmatched": ["branch.missing"]}
    assert render(partial)[10:] == linked[10:]
    for changed in ({"payable": True}, {"run": "foreign"}, {"unmatched": []},
                    {"unmatched": ["finish.roof.1"]}, {"unmatched": ["dup", "dup"]},
                    {"unmatched": [""]}, {"status": "PROVISIONAL"}):
        with pytest.raises(ValueError, match="source"):
            render({**partial, **changed})
    for damage in (dict(unit="each"), dict(quantity=11)):
        with pytest.raises(ValueError, match="finish.roof.1"):
            render(quote, **damage)
    with pytest.raises(ValueError, match="source"):
        render({**quote, "run": "foreign"})
    with pytest.raises(ValueError, match="Duplicate"):
        render({**quote, "items": [*quote["items"], roof]})

    from app.services.calculators.public_price_reference import breaker_price_snapshot

    # A Run that froze shop prices uses them for each rating it holds and leaves another rating open.
    # A Run from before them keeps the regional rate for every branch.
    shop, wired, branches = breaker_price_snapshot(), deepcopy(data), deepcopy(review)
    for amps in (6.0, 10.0, 16.0, 6.3):
        wired.calc_results["boq"]["items"].append(dict(
            quantity_evidence_id=f"b{amps}", kind="branch_breaker", unit="each", quantity=1,
            required_protection={**shop["protection"], "rating_a": amps}))
        branches["pending"].append(work(f"b{amps}", 1, "each", "ELEC-RCBO-DIN"))
    past = build_budget(wired, branches)
    assert not past["unmatched"]
    assert {r["version"] for r in past["items"] if r["code"] == shop["code"]} == {book["version"]}
    wired.spec_json["breaker_price_reference"] = shop
    now = build_budget(wired, branches)
    assert now["unmatched"] == ["b6.3"] and now["status"] == "INCOMPLETE"
    assert {r["ref"]: (r["material_thb"], r["version"], r["total_price_thb"]) for r in now["items"]
            if r["code"] == shop["code"]} == {
        r["ref"]: (2428.04, shop["version"], round(2428.04 + r["labor_thb"], 2)) for r in past["items"]
        if r["code"] == shop["code"] and r["ref"] != "b6.3"}

    review["scope"].append(work("unknown", 1, "each"))
    assert build_budget(data, review)["unmatched"] == ["unknown"]

    from app.services.calculators.boq_budget import resolve_scope

    scope = {"pending": [], "prices": [], "scope": [{
        "name": "Synthetic", "ref": "x", "status": "REVIEW", "quantity": 2, "unit": "each",
    }]}
    priced = {"ref": "x", "group": "pipe", "code": "a", "source": "fixture", "version": "1",
              "quantity": 2, "unit": "each", "total_price_thb": 20, "vat_basis": "VAT_EXCLUDED",
              "status": "PROVISIONAL"}
    book = {"items": [priced], "covered": [], "run": "demo", "budget_total_thb": 20}
    assert resolve_scope(scope, book)[0]["budget_state"] == "PROVISIONAL"
    for bad in ([], [priced, priced], [dict(priced, quantity=3)], [dict(priced, ref="y")]):
        with pytest.raises(ValueError, match="demo"):
            resolve_scope(scope, dict(book, items=bad))
    grade = "boq.civil_v2.formwork.grade_beam"
    grouped = {"pending": [], "scope": [dict(scope["scope"][0], unit="m2")],
               "prices": [{"ref": grade, "quantity": 2, "unit": "m2"}]}
    costed = dict(book, items=[], covered=[{"ref": "x", "basis": grade}])
    assert resolve_scope(grouped, costed)[0]["budget_state"] == "INCLUDED"
    grouped["prices"][0]["quantity"] = 2.001
    with pytest.raises(ValueError, match="formwork"):
        resolve_scope(grouped, costed)
    review["pending"].append(dict(review["pending"][0]))
    with pytest.raises(ValueError, match="duplicate"):
        build_budget(data, review)


def test_qty257_piles_priced_once_even_when_safe_load_differs_and_old_runs_stay_immutable():
    """QTY-257: 47 piles with non-152.2 kN safe load are priced automatically in v3 without double-counting or altering v1/v2."""
    from copy import deepcopy
    from app.services.calculators.boq_budget import build_budget
    from app.services.calculators.estimate_reference import preliminary_price_data
    from app.services.calculators.public_price_reference import bundled_snapshot, unbilled_price_snapshot
    from app.services.generators.unbilled_work import unbilled_work
    from app.services.price_review import verify_budget

    foundations = [
        {"footing_code": f"PC{i}", "pile_count": count, "pile_safe_load_kn": 196.1}
        for i, count in enumerate((6, 6, 5, 5, 5, 5, 5, 5, 5), 1)
    ]  # Total = 47 piles (reproducing Run 49bc3c2e IFC IfcPile count)
    assert sum(f["pile_count"] for f in foundations) == 47

    base = sample()
    base.dxf_composition = None
    base.spec_json.update(
        architecture_geometry={"floors": [], "walls": [], "openings": [], "ancillary_geometry": {}},
        public_price_reference=bundled_snapshot(),
        preliminary_price_book=preliminary_price_data(),
        preliminary_price_origin="bundled",
        unbilled_price_reference=unbilled_price_snapshot(2),
    )
    base.calc_results["civil"] = {"civil_v2": {"foundations": foundations}}
    base.calc_results["boq"]["items"] = base.calc_results["boq"]["items"][:1]

    # Legacy edition 2 keeps its exact prior behavior (excluded when safe_load_kn != 152.2).
    legacy_rows = unbilled_work(base)
    legacy_pile, = [r for r in legacy_rows if r["ref"] == "unbilled.pile"]
    assert legacy_pile["quantity"] == 47 and legacy_pile["status"] == "EXCLUDED"
    legacy_review = dict(conflicts=[], unmatched_ids=[], priced_total_thb=107, prices=[{"ref": "a"}],
                         pending=[], scope=legacy_rows)
    legacy_budget = build_budget(base, legacy_review)
    assert not any(r["ref"] == "unbilled.pile" for r in legacy_budget["items"])
    verify_budget(base, legacy_review, legacy_budget)

    # New edition 3 + comparable_pricing_version=1 prices all 47 piles once with capped driving charge.
    current = deepcopy(base)
    current.spec_json["unbilled_price_reference"] = unbilled_price_snapshot(3)
    current.spec_json["comparable_pricing_version"] = 1
    current_rows = unbilled_work(current)
    current_pile, = [r for r in current_rows if r["ref"] == "unbilled.pile"]
    assert current_pile["quantity"] == 47 and current_pile["status"] == "UNPRICED"
    assert "196.1" in current_pile["reason"]
    current_review = dict(conflicts=[], unmatched_ids=[], priced_total_thb=107, prices=[{"ref": "a"}],
                          pending=[], scope=current_rows)
    current_budget = build_budget(current, current_review)
    pile_line, = [r for r in current_budget["items"] if r["ref"] == "unbilled.pile"]
    assert pile_line["code"] == "PILE-I22-21" and pile_line["quantity"] == 47 and pile_line["unit"] == "pile"
    # 47 * 4410 material + 80500 capped driving = 287,770.00 THB (single driving mobilization, never repeated per footing).
    assert pile_line["total_price_thb"] == pytest.approx(47 * 4410 + 80500, abs=0.01)
    assert current_budget["pricing_summary"]["pile_reconciliation"]["foundations_pile_count"] == 47
    assert current_budget["pricing_summary"]["pile_reconciliation"]["unbilled_priced_count"] == 47
    verify_budget(current, current_review, current_budget)

    # Anti-double-count: if the project bill already carries piles, unbilled.pile is marked INCLUDED and never charged twice.
    billed = deepcopy(current)
    billed.boq_items.append({
        **billed.boq_items[0], "quantity_evidence_id": "boq.civil.pile.1", "discipline": "civil",
        "kind": "pile", "section": "pile", "unit": "pile", "quantity": 47,
    })
    billed_rows = unbilled_work(billed)
    included_pile, = [r for r in billed_rows if r["ref"] == "unbilled.pile"]
    assert included_pile["status"] == "INCLUDED" and "ไม่นับซ้ำ" in included_pile["reason"]
    billed_review = dict(conflicts=[], unmatched_ids=[], priced_total_thb=107, prices=[{"ref": "a"}],
                         pending=[], scope=billed_rows)
    billed_budget = build_budget(billed, billed_review)
    assert not any(r["ref"] == "unbilled.pile" for r in billed_budget["items"])


def test_ref29_ceiling_splits_cf1_dry_and_cf1m_humid_rates_without_mutating_legacy_runs():
    """REF29: dry rooms (CF1) use B2011 (364 THB/m2) and humid rooms (CF1-M) use B2013 (407 THB/m2)."""
    from app.services.calculators.boq_budget import _ceiling_rates, build_budget
    from app.services.calculators.estimate_reference import preliminary_price_data
    from app.services.calculators.public_price_reference import bundled_snapshot, ceiling_price_snapshot
    from app.services.price_review import verify_budget

    dry_row = dict(quantity_evidence_id="boq.ceiling.dry-1", kind="ceiling_finish", section="ceiling_finish",
                   catalog_code="ARCH-CEIL-GYP9", unit="m2", quantity=12.0, quantity_source_ids=["dry-1"],
                   room_ids=["r-bed"])
    wet_row = dict(quantity_evidence_id="boq.ceiling.wet-1", kind="ceiling_finish", section="ceiling_finish",
                   catalog_code="ARCH-CEIL-GYP9", unit="m2", quantity=5.0, quantity_source_ids=["wet-1"],
                   room_ids=["r-bath"])
    ext_row = dict(quantity_evidence_id="boq.ceiling.ext-1", kind="ceiling_finish", section="ceiling_finish",
                   catalog_code="ARCH-SOFFIT-V3", unit="m2", quantity=10.0, quantity_source_ids=["ext-1"],
                   room_ids=["r-park"])
    measured = [dry_row, wet_row, ext_row]

    # Legacy Runs without ceiling_price_reference return {} from _ceiling_rates.
    assert _ceiling_rates({}, measured) == {}

    spec = {
        "ceiling_price_reference": ceiling_price_snapshot(),
        "preliminary_ceiling_parameter_register": [
            {"finish_id": "dry-1", "room_id": "r-bed", "catalog_source": {"environment": "interior_dry"}},
            {"finish_id": "wet-1", "room_id": "r-bath", "catalog_source": {"environment": "interior_humid", "board": "MoistBloc"}},
            {"finish_id": "ext-1", "room_id": "r-park", "catalog_source": {"environment": "exterior_sheltered"}},
        ],
        "architecture_geometry": {"rooms": [
            {"id": "r-bed", "room_type": "bedroom"},
            {"id": "r-bath", "room_type": "bathroom"},
            {"id": "r-park", "room_type": "parking"},
        ], "floors": [], "walls": [], "openings": [], "ancillary_geometry": {}},
        "public_price_reference": bundled_snapshot(),
        "preliminary_price_book": preliminary_price_data(),
        "preliminary_price_origin": "bundled",
        "comparable_pricing_version": 1,
    }
    rates = _ceiling_rates(spec, measured)
    assert rates["boq.ceiling.dry-1"]["code"] == "CEIL-GYP9-STD"
    assert rates["boq.ceiling.dry-1"]["material"] + rates["boq.ceiling.dry-1"]["labor"] == 364
    assert rates["boq.ceiling.wet-1"]["code"] == "CEIL-GYP9-MOIST"
    assert rates["boq.ceiling.wet-1"]["material"] + rates["boq.ceiling.wet-1"]["labor"] == 407
    assert rates["boq.ceiling.ext-1"]["code"] == "CEIL-FC4-VENTED"
    assert rates["boq.ceiling.ext-1"]["material"] + rates["boq.ceiling.ext-1"]["labor"] == 354

    data = sample()
    data.spec_json.update(spec)
    data.calc_results["boq"]["items"] = [data.calc_results["boq"]["items"][0], *measured]
    review = dict(
        conflicts=[], unmatched_ids=[], priced_total_thb=107, prices=[{"ref": "a"}], scope=[],
        pending=[
            dict(ref="boq.ceiling.dry-1", name="ฝ้าเพดาน ห้องนอน", quantity=12.0, unit="m2", status="UNPRICED"),
            dict(ref="boq.ceiling.wet-1", name="ฝ้าเพดาน ห้องน้ำ", quantity=5.0, unit="m2", status="UNPRICED"),
            dict(ref="boq.ceiling.ext-1", name="ฝ้าโรงรถ", quantity=10.0, unit="m2", status="UNPRICED"),
        ],
    )
    budget = build_budget(data, review)
    assert not budget["unmatched"]
    by_ref = {r["ref"]: r for r in budget["items"]}
    assert by_ref["boq.ceiling.dry-1"]["total_price_thb"] == pytest.approx(12.0 * 364)
    assert by_ref["boq.ceiling.wet-1"]["total_price_thb"] == pytest.approx(5.0 * 407)
    assert by_ref["boq.ceiling.ext-1"]["total_price_thb"] == pytest.approx(10.0 * 354)
    split = budget["pricing_summary"]["ceiling_split"]
    assert split["dry_cf1"]["area_m2"] == 12.0 and split["humid_cf1m"]["area_m2"] == 5.0
    verify_budget(data, review, budget)


def test_auto_comparable_pricing_covers_missing_rates_and_rb_s01_eb_01_without_double_count():
    """Every payable item resolves automatically with provenance and zero gaps when comparable_pricing_version=1."""
    from app.services.calculators.boq_budget import _equipment_lines, build_budget
    from app.services.calculators.estimate_reference import preliminary_price_data
    from app.services.calculators.public_price_reference import (
        breaker_price_snapshot, bundled_snapshot, equipment_price_snapshot, floor_price_snapshot,
        unbilled_price_snapshot,
    )
    from app.services.generators.unbilled_work import unbilled_work
    from app.services.price_review import verify_budget

    data = sample()
    data.dxf_composition = None
    data.spec_json.update(
        comparable_pricing_version=1,
        public_price_reference=bundled_snapshot(),
        preliminary_price_book=preliminary_price_data(),
        preliminary_price_origin="bundled",
        breaker_price_reference=breaker_price_snapshot(),
        floor_price_reference=floor_price_snapshot(),
        equipment_price_reference=equipment_price_snapshot(),
        unbilled_price_reference=unbilled_price_snapshot(3),
        architecture_geometry={
            "floors": [], "walls": [], "openings": [],
            "rooms": [{"id": "r1", "room_type": "bedroom"}],
            "ancillary_geometry": {
                "roof_planes": [{
                    "id": "roof-1", "plane_label": "R1",
                    "properties": {
                        "solved_geometry": {
                            "roof_family": "gable",
                            "ridges": [[[0.0, 0.0, 4000.0], [8000.0, 0.0, 4000.0]]],
                            "hips": [], "valleys": [],
                        },
                        "draft_design": {
                            "steel_kg": 450.0,
                            "members": [
                                {"id": "RB-S01", "role": "ridge_side_beam", "section": "C200x75x20x2.3", "plies": 2, "length_mm": 7200.0},
                                {"id": "EB-01", "role": "canopy_edge_beam", "section": "C200x75x20x2.3", "plies": 2, "length_mm": 5596.0},
                            ],
                        },
                    },
                }],
            },
        },
    )
    measured_items = [
        data.calc_results["boq"]["items"][0],
        dict(quantity_evidence_id="b20", kind="branch_breaker", section="branch_protection", unit="each", quantity=1,
             required_protection={"type": "RCBO 30mA", "poles": 1, "ic_ka": 6, "requires_rcd": True, "rating_a": 20}),
        dict(quantity_evidence_id="fl-unset", kind="floor_finish", section="floor_finish", unit="m2", quantity=15.0,
             catalog_code="REQUIREMENT-FLOOR-FL1", quantity_trace={"r1": 15.0}),
        dict(quantity_evidence_id="ac-24k", kind="air_conditioner", section="connected_equipment", unit="each", quantity=1,
             catalog_code="ELEC-AC-UNIT", required_rating={"btu": 24000}),
        dict(quantity_evidence_id="door-wet", kind="door", section="doors", unit="each", quantity=1,
             catalog_code="REQUIREMENT-WET-DOOR-D05"),
    ]
    data.calc_results["boq"]["items"] = measured_items
    data.calc_results["electrical"] = {
        "circuits": [{"circuit_id": "C-10", "load_type": "water_heater", "unit_power_w": 6500, "quantity": 1,
                      "branch_route": {"method": "ceiling_run_one_riser", "boxes": [[1100, 1200, 2500]]}}],
        "coordination_devices": [{"id": "L-01", "type": "light", "label": "L1"}],
    }
    data.calc_results["hvac"] = {
        "ac_rooms": [{"room_id": "r1", "ac_size": {"recommended_btu": 24000}}],
        "split_layout": {"units": [{"id": "CDU-1", "mark": "CU-01", "room_id": "r1",
                                    "status": "derived_preliminary", "refrigerant": {"length_m": 6.0}}]},
    }
    unbilled_rows = unbilled_work(data)
    assert {r["ref"] for r in unbilled_rows} == {"unbilled.roof_ridge_cap", "unbilled.junction_box"}

    review = dict(
        conflicts=[], unmatched_ids=[], priced_total_thb=107, prices=[{"ref": "a"}],
        pending=[
            dict(ref="b20", name="RCBO 20A", quantity=1, unit="each", status="UNPRICED",
                 regional_reference={"code": "ELEC-RCBO-DIN"}),
            dict(ref="fl-unset", name="พื้นห้องนอน", quantity=15.0, unit="m2", status="UNPRICED"),
            dict(ref="ac-24k", name="แอร์ 24000 BTU", quantity=1, unit="each", status="UNPRICED"),
            dict(ref="door-wet", name="ประตูห้องน้ำ D05", quantity=1, unit="each", status="UNPRICED"),
        ],
        scope=[
            dict(ref="frame.roof-1", name="โครงหลังคา R1", quantity=450.0, unit="kg", status="REVIEW"),
            *unbilled_rows,
        ],
    )
    budget = build_budget(data, review)
    assert budget["unmatched"] == [] and budget["status"] == "PROVISIONAL"
    assert not budget.get("equipment_gaps")
    by_ref = {r["ref"]: r for r in budget["items"]}
    for key in ("b20", "fl-unset", "ac-24k", "door-wet", "frame.roof-1", "unbilled.roof_ridge_cap", "unbilled.junction_box"):
        assert key in by_ref and by_ref[key]["total_price_thb"] > 0
        assert by_ref[key]["source"] and by_ref[key]["version"] and by_ref[key]["editable"] is True
    # RB-S01 and EB-01 are explicitly reconciled inside frame.roof-1 without double-counting.
    assert "RB-S01" in by_ref["frame.roof-1"]["basis"] and "EB-01" in by_ref["frame.roof-1"]["basis"]
    assert "ไม่นับซ้ำ" in by_ref["frame.roof-1"]["basis"]
    recon = budget["pricing_summary"]["roof_steel_reconciliation"]
    assert {m["id"] for m in recon["special_members"]} == {"RB-S01", "EB-01"}
    assert recon["double_count_prevented"] is True and "problems" not in recon
    # A new Run compares the priced steel with the members. Each fault below has to show.
    data.spec_json["roof_steel_check_version"] = 1
    checked = build_budget(data, review)["pricing_summary"]["roof_steel_reconciliation"]
    assert checked["double_count_prevented"] is True and checked["problems"] == []
    ancillary = data.spec_json["architecture_geometry"]["ancillary_geometry"]
    frame = ancillary["roof_planes"][0]["properties"]["draft_design"]
    frame["steel_kg"] = 400.0
    checked = build_budget(data, review)["pricing_summary"]["roof_steel_reconciliation"]
    assert not checked["double_count_prevented"] and "frame.roof-1" in checked["problems"][0]
    frame["steel_kg"] = 450.0
    from app.services.calculators.boq_budget import _roof_steel_check
    from app.services.calculators.roof_structure import KEY

    priced = [{"ref": "frame.roof-1", "steel_kg": 450.0}]
    ancillary[KEY] = {"steel_kg": 80.0, "ties": [{"code": "EB-01"}], "posts": [{"code": "SP-01"}]}
    assert _roof_steel_check(data, priced, [], {"quantity": 80.0})["problems"] == [
        "EB-01: อยู่ทั้งในโครงหลังคาและเหล็กรับหลังคา"]
    ancillary[KEY]["ties"] = []
    assert _roof_steel_check(data, priced, [], {"quantity": 80.0})["double_count_prevented"]
    assert not _roof_steel_check(data, priced * 2, [], {"quantity": 80.0})["double_count_prevented"]
    assert not _roof_steel_check(data, priced, [], {"quantity": 530.0})["double_count_prevented"]
    del ancillary[KEY], data.spec_json["roof_steel_check_version"]
    assert budget["pricing_summary"]["priority_order"] == ["PROJECT_PRICE", "OWNER_DEFAULT", "AUTO_COMPARABLE"]
    assert budget["pricing_summary"]["assumptions"]
    # Equipment lines also resolve non-standard valve/heater/BTU automatically in comparable mode.
    eq_lines, eq_gaps = _equipment_lines(
        data.spec_json, data.calc_results,
        [{"mark": "V-09", "kind": "วาล์ว", "dn_mm": 40, "pipe": "SW-04", "tank_allowance": False}], [],
    )
    assert not eq_gaps and {row["ref"] for row, *_ in eq_lines} >= {"site_valve.V-09", "heater_install.C-10", "cooling.pipe.CDU-1"}
    verify_budget(data, review, budget)
