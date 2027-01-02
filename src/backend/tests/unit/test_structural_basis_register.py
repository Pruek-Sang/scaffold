"""B15B: STR-CALC, C3 and X2 name the same materials, loads and open items of one Civil V2 result."""

from __future__ import annotations

import copy

import pytest
from reportlab.pdfbase.pdfmetrics import stringWidth

from app.services.calculators.civil_v2.profile_v2 import resolve_civil_v2_profile
from app.services.calculators.roof_uplift_review import canopy_uplift_rows, line_beam_reaction_kn, uplift_review_items
from app.services.calculators.sway_review import lateral_verdict, seismic_sway, wind_sway
from app.services.generators.pdf_design_system import build_report_styles
from app.services.generators.structural_basis_register import (
    cover_rows,
    floor_load_rows,
    laps_billed,
    lateral_rows,
    material_rows,
    pending_rows,
    roof_load_rows,
    standard_role,
)
from app.services.generators.structural_calc_generator import StructuralCalcGenerator, fit_column_words

REGISTER = {"policy": {"rows": [{"source_field": "material_defaults.concrete_fck_mpa", "value": 25.0}]}}


def _room(code: str, kind: str, live: float, path: str = "suspended_slab") -> dict:
    return {"room_code": code, "room_type": kind, "dead_load_kn_m2": 5.1, "live_load_kn_m2": live, "support_path": path}


def _check(plane: str, label: str, role: str, dead: float, live: float, equipment: float | None = None) -> dict:
    loads = {"dead_kpa": dead, "live_kpa": live, "wind_down_kpa": 0.3, "wind_uplift_kpa": 0.9}
    if equipment is not None:
        loads["permanent_equipment_kpa"] = equipment
    return {"roof_plane_id": plane, "plane_label": label, "roof_family": "gable", "role": role, "loads": loads,
            "section_name": "C100x50x20x2.3", "material": {"fy_mpa": 245.0, "fu_mpa": 400.0}}


def _bundle(rooms: list[dict], checks: list[dict]) -> dict:
    return {"profile": resolve_civil_v2_profile({}), "framing": {"room_loads": rooms},
            "roof_purlin_check": {"checks": checks}}


HIP = _bundle(
    [_room("Bedroom 1", "bedroom", 2.0), _room("Bedroom 2", "bedroom", 2.0), _room("Stair Hall", "hallway", 2.0),
     _room("Landing", "hallway", 2.0), _room("Parking", "parking", 2.942, "slab_on_ground")],
    [_check("p1", "R1", "purlin", 0.5, 1.0, 0.25)],
)
MUJI = _bundle(
    [_room("Bedroom 1", "bedroom", 2.0)],
    [_check("p2", "R2-CARPORT", "canopy_purlin", 0.25, 0.5), _check("p1", "R1", "purlin", 0.25, 0.5),
     _check("p1", "R1", "purlin_verge", 0.25, 0.5)],
)


def test_cover_uses_member_loads_and_caps_not_the_legacy_footing():
    from app.services.generators.structural_calc_generator import StructuralCalcGenerator

    cards = StructuralCalcGenerator._load_cards({"footing": {"width_m": 2.25}, "civil_v2": {
        "framing": {"equilibrium": {"applied_dead_kn": 248.3, "applied_live_kn": 71.1}},
        "foundations": [{"foundation_type": "pile_cap", "width_m": 1.2}, {"width_m": 1.5}],
    }})
    assert cards[0][1:] == ("D 248.3 kN", "L 71.1 kN")
    assert cards[1][1:] == ("2 ฐาน · บนเข็ม 1", "B 1.20–1.50 m")


def test_materials_come_from_the_design_profile():
    rows = {row[0]: row[1] for row in material_rows(HIP)}
    assert rows["คอนกรีตโครงสร้าง คสล."] == "fc' 240 KSC ทรงกระบอก = 23.54 MPa"
    assert rows["เหล็กเสริมหลัก"] == "SD40 fy 390 MPa" and rows["เหล็กปลอก"] == "SR24 fy 235 MPa"
    assert rows["แปหลังคา R1"] == "C100x50x20x2.3 Fy 245 / Fu 400 MPa"
    assert "แปหลังคา R2-CARPORT, R1" in {row[0] for row in material_rows(MUJI)}
    assert [row[1] for row in cover_rows(HIP)] == ["75", "50", "40", "25"]


def test_rooms_are_grouped_only_when_load_and_support_agree():
    rows = floor_load_rows(HIP)
    assert [(row[0].split(" · ")[1], *row[1:]) for row in rows] == [
        ("2 ห้อง", "5.100", "2.000", "พื้นถ่ายลงคาน"), ("2 ห้อง", "5.100", "2.000", "พื้นถ่ายลงคาน"),
        ("1 ห้อง", "5.100", "2.942", "พื้นวางบนดิน")]
    changed = copy.deepcopy(HIP)
    changed["framing"]["room_loads"][0]["live_load_kn_m2"] = 2.5
    assert len(floor_load_rows(changed)) == 4


def test_each_roof_plane_shows_the_loads_it_was_checked_with():
    assert roof_load_rows(HIP) == [["R1", "0.50", "0.25", "1.00", "0.30", "0.90"]]
    assert roof_load_rows(MUJI) == [["R1", "0.25", "0.00", "0.50", "0.30", "0.90"],
                                    ["R2-CARPORT", "0.25", "0.00", "0.50", "0.30", "0.90"]]
    assert roof_load_rows(None) == [] == roof_load_rows({"roof_purlin_check": None})


def test_open_items_follow_the_result():
    items = {row[0]: row[1] for row in pending_rows(HIP, REGISTER)}
    assert items["กำลังรับน้ำหนักดิน"] == "80 kPa · ค่าสมมติ ยังไม่มีผลเจาะสำรวจ"
    assert "25 MPa" in items["คอนกรีต จุดรองรับหลังคา"] and "23.54 MPa" in items["คอนกรีต จุดรองรับหลังคา"]
    assert items["น้ำหนักจรโถงและชานบันได"].startswith("Landing, Stair Hall ")
    assert "ข้อ 11" in items["น้ำหนักจรโถงและชานบันได"] and "3.0" not in items["น้ำหนักจรโถงและชานบันได"]
    varied = _bundle([_room("L2", "landing", 2.4), _room("S1", "stair", 3.0),
                      {**_room("X", "unknown", 2.0), "minimum_kgf_m2": None}], [])
    notes = {row[0]: row[1] for row in pending_rows(varied)}
    assert notes["น้ำหนักจรโถงและชานบันได"].startswith("L2 2.4, S1 3 kN/m²")
    assert notes["ประเภทการใช้งาน"].startswith("X ")
    coded = _bundle([{**_room("FOYER-02", "hallway", 2.0), "room_name": "Stair Hall"},
                     {**_room("LAND-02", "hallway", 2.0), "room_name": "Landing"},
                     {**_room("HALL-02", "hallway", 2.0), "room_name": "Hallway Floor 2"}], [])
    assert {r[0]: r[1] for r in pending_rows(coded)}["น้ำหนักจรโถงและชานบันได"].startswith("FOYER-02, LAND-02 2 ")
    muji = {row[0] for row in pending_rows(MUJI)}
    assert not muji & {"คอนกรีต จุดรองรับหลังคา", "น้ำหนักจรโถงและชานบันได"} and "แผ่นดินไหว" in muji
    known = copy.deepcopy(HIP)
    known["profile"] = resolve_civil_v2_profile({"civil": {"soil_bearing_kpa": 120.0, "soil_report_verified": True}})
    assert "กำลังรับน้ำหนักดิน" not in {row[0] for row in pending_rows(known)}
    known["profile"]["materials"]["fc_mpa"] = 25.0
    assert "คอนกรีต จุดรองรับหลังคา" not in {row[0] for row in pending_rows(known, REGISTER)}


def test_the_province_shows_whether_the_frame_was_calculated_or_exempt():
    texts = {}
    for province in ("เชียงใหม่", "นครราชสีมา", "กรุงเทพมหานคร", "ชลบุรี"):
        bundle = {**HIP, "profile": resolve_civil_v2_profile({"site": {"province": province}})}
        texts[province] = next(row[1] for row in pending_rows(bundle) if row[0] == "แผ่นดินไหว")
        assert province in texts[province] and "รอวิศวกร" in texts[province].replace("รออำเภอ ผลเจาะดิน และ", "รอ")
    assert texts["เชียงใหม่"].startswith("คำนวณแรงด้านข้างเบื้องต้นแล้ว")
    assert all("ข้อ 1.1.2.3" in texts[name] for name in ("นครราชสีมา", "กรุงเทพมหานคร", "ชลบุรี"))
    # A Run made before the lateral analysis keeps its open item.
    old = copy.deepcopy(HIP)
    old["profile"]["seismic"].update(status="NEEDS_SITE_DATA", site_reference={
        "province": "เชียงใหม่", "basin": "NONE", "ss_max_g": 1.08, "s1_max_g": 0.317, "sds_max_g": 0.769, "sd1_max_g": 0.373,
        "low_seismic_house_exemption": None})
    text = next(row[1] for row in pending_rows(old) if row[0] == "แผ่นดินไหว")
    assert text.startswith("ยังไม่ได้คำนวณ เชียงใหม่ Ss ไม่เกิน 1.08 g")


def test_a_standard_without_site_data_is_not_reported_as_used():
    assert standard_role("DPT 1301/1302-61 (Seismic)", "NEEDS_SITE_DATA").startswith("ยังไม่ได้คำนวณ")
    assert "Frozen Run Profile" in standard_role("DPT 1301/1302-61 (Seismic)", "SITE")
    assert "ยังไม่ใช่แรงลมของที่ตั้งจริง" in standard_role("DPT 1311-50 (Wind Load Reference)", "SITE")
    assert "Frozen Run Profile" in standard_role("ACI 318-19", "NEEDS_SITE_DATA")


def test_bar_lengths_are_open_only_while_the_takeoff_leaves_them_out():
    issued = {**HIP, "rebar_takeoff": {"bar_length_basis": "aci318-19/1"}}
    old, new = ({row[0]: row[1] for row in pending_rows(run)}["ระยะทาบ ฝัง งอ และเหล็กเดือย"] for run in (HIP, issued))
    assert old == "ยังไม่มีในแบบ" and not laps_billed(HIP)
    assert "ACI 318-19" in new and "รอวิศวกรยืนยัน" in new and laps_billed(issued)


def _sway(ratio: object = 500, status: str = "EXEMPT_LOW_RISE_HOUSE", **storey: object) -> dict:
    row = {"storey": 1, "axis": "X", "height_m": 3.0, "wind_shear_kn": 10.0, "wind_drift_mm": 6.0, "wind_drift_ratio": ratio, **storey}
    return {"wind": {"pressure_kpa": 0.5, "base_shear_x_kn": 10.0, "base_shear_y_kn": 9.0}, "seismic": {"status": status},
            "storeys": [row], "failed": [], "sliding": {"passed": True, "wind_kn": 1.0, "seismic_kn": 0.0, "capacity_kn": 5.0},
            "gaps": [], "passed": True}


SEISMIC_OK = {"seismic_shear_kn": 8.0, "seismic_drift_mm": 20.0, "seismic_drift_limit_mm": 60.0, "stability": 0.02,
              "stability_limit": 0.1111, "passed": True}


@pytest.mark.parametrize(("record", "wind", "seismic", "passed"), [
    pytest.param(_sway(399), False, None, False, id="wind-over"),
    pytest.param(_sway(400), True, None, True, id="wind-equal"),
    pytest.param(_sway(401), True, None, True, id="wind-under"),
    pytest.param(_sway(0), False, None, False, id="wind-beyond-the-height"),
    pytest.param(_sway(None), None, None, None, id="wind-without-ratio"),
    pytest.param(_sway(None, wind_drift_mm=0.0), True, None, True, id="wind-without-movement"),
    pytest.param(_sway(float("nan")), None, None, None, id="wind-not-a-number"),
    pytest.param(_sway(status="NEEDS_SITE_DATA"), True, None, None, id="seismic-missing"),
    pytest.param(_sway(status="PRELIMINARY_PROVINCE_BASIS", **SEISMIC_OK), True, True, True, id="seismic-under"),
    pytest.param(_sway(status="PRELIMINARY_PROVINCE_BASIS", **{**SEISMIC_OK, "seismic_drift_mm": 60.0}), True, True, True, id="seismic-equal"),
    pytest.param(_sway(status="PRELIMINARY_PROVINCE_BASIS", **{**SEISMIC_OK, "seismic_drift_mm": 60.01}), True, False, False, id="seismic-over"),
    pytest.param(_sway(status="PRELIMINARY_PROVINCE_BASIS", **{**SEISMIC_OK, "stability": 0.2}), True, False, False, id="stability-over"),
    pytest.param(_sway(status="PRELIMINARY_PROVINCE_BASIS", passed=True), True, None, None, id="seismic-pass-without-numbers"),
    pytest.param(_sway(399, status="PRELIMINARY_PROVINCE_BASIS", **SEISMIC_OK), False, True, False, id="only-wind-over"),
])
def test_wind_and_seismic_sway_are_judged_apart_and_never_pass_by_default(record, wind, seismic, passed):
    """REF22. Each record claims passed=True, as a Run frozen before the repair does."""
    frozen = copy.deepcopy(record)
    row = record["storeys"][0]
    assert wind_sway(row) is wind and seismic_sway(row) is seismic
    assert lateral_verdict(record)["passed"] is passed
    summary = {r[0]: r[1] for r in lateral_rows({"lateral_analysis": record})}["ผลตรวจรวม"]
    assert summary.startswith("ผ่านเบื้องต้น") is (passed is True)
    assert ("เกินเกณฑ์ตรวจทาน" in summary) is (wind is False) and ("ไม่ผ่าน" in summary) is (seismic is False)
    assert ("ยังไม่ได้ตรวจ" in summary) is (passed is None)
    # The table of STR-CALC shows the same result for each load.
    tables: list = []
    generator = StructuralCalcGenerator()
    generator._append_table = lambda _story, rows, widths: tables.append((rows, widths))  # type: ignore[method-assign]
    generator._append_lateral_analysis([], generator._build_styles(), {"profile": HIP["profile"], "lateral_analysis": record})
    rows, widths = next(item for item in tables if item[0][0][0] == "Storey")
    shown = dict(zip(rows[0], rows[1], strict=True))
    label = {True: "OK", False: "REVIEW", None: "NOT CHECKED"}
    exempt = record["seismic"]["status"] == "EXEMPT_LOW_RISE_HOUSE"
    assert shown["Wind result"] == label[wind] and shown["Seismic result"] == ("EXEMPT" if exempt else label[seismic])
    assert "h/400" in rows[0][3] and len(widths) == len(rows[0])
    assert str(record) == str(frozen)


@pytest.mark.parametrize("key", ["seismic_drift_mm", "seismic_drift_limit_mm"])
@pytest.mark.parametrize("invalid", ["missing", None, True, float("nan"), float("inf")])
def test_partial_seismic_drift_prints_an_unchecked_result(key, invalid):
    record = _sway(status="PRELIMINARY_PROVINCE_BASIS", **SEISMIC_OK)
    row = record["storeys"][0]
    if invalid == "missing":
        del row[key]
    else:
        row[key] = invalid
    tables: list = []
    generator = StructuralCalcGenerator()
    generator._append_table = lambda _story, rows, widths: tables.append(rows)  # type: ignore[method-assign]
    generator._append_lateral_analysis([], generator._build_styles(), {"profile": HIP["profile"], "lateral_analysis": record})
    storeys = next(table for table in tables if table[0][0] == "Storey")
    shown = dict(zip(storeys[0], storeys[1], strict=True))
    assert shown["Drift / limit (mm)"] == "-"
    assert shown["Seismic result"] == "NOT CHECKED" and shown["Wind result"] == "OK"
    assert lateral_verdict(record)["passed"] is None


def test_a_missing_check_keeps_the_lateral_verdict_open():
    assert lateral_verdict({})["passed"] is None
    for key in ("failed", "sliding", "storeys"):
        record = _sway()
        del record[key]
        verdict = lateral_verdict(record)
        assert verdict["passed"] is None and verdict["unchecked"], key
    assert lateral_verdict({**_sway(), "sliding": {"passed": None}})["passed"] is None
    assert lateral_verdict({**_sway(), "failed": ["เสา C-A1-F1"]})["passed"] is False


def _canopy(seat_pull: float | None) -> dict:
    check = {"role": "canopy_edge_beam", "section": "C150x65x20x2.3", "plies": 2, "length_mm": 5000.0,
             "line_load_kn_m": {"0.9D-1.6Wu": -4.0}}
    seats = [] if seat_pull is None else [{"code": "S8", "pull_kn": seat_pull}]
    return {"roof_planes": [{"plane_label": "R2", "properties": {"draft_design": {"checks": [check]}}}],
            "roof_structure_v2": {"seats": seats}}


def test_the_uplift_of_the_canopy_beam_is_compared_with_its_seat_and_left_to_the_engineer():
    """REF34. Both values are shown and none is chosen."""
    reaction = -line_beam_reaction_kn(_canopy(None)["roof_planes"][0]["properties"]["draft_design"]["checks"][0])
    assert 9.0 < reaction < 10.0  # 4 kN/m on half of 5 m, less the weight of the beam.
    differs, = canopy_uplift_rows(_canopy(5.5))
    assert differs["agrees"] is False and differs["beam_pull_kn"] == round(reaction, 3) and differs["seat_pull_kn"] == 5.5
    (_, state, sheets), = uplift_review_items(_canopy(5.5))
    assert f"{reaction:.3f} kN" in state and "5.500 kN" in state and "วิศวกร" in state and sheets == "A7, STR-CALC"
    assert canopy_uplift_rows(_canopy(round(reaction, 3)))[0]["agrees"] is True
    assert uplift_review_items(_canopy(round(reaction, 3))) == []
    assert canopy_uplift_rows(_canopy(None))[0]["agrees"] is None and "เทียบไม่ได้" in uplift_review_items(_canopy(None))[0][1]
    assert uplift_review_items({}) == []


def test_a_table_column_keeps_its_longest_word_whole():
    styles = build_report_styles()
    rows = [["Pad", "Column", "Level basis", "Result"], ["PC10", "C-D1", "below grade beam GB-13", "REVIEW"]]
    widths = [26.0, 34.0, 200.0, 30.0]
    fitted = fit_column_words(widths, rows, styles["th"], styles["td"])
    assert abs(sum(fitted) - sum(widths)) < 1e-6
    for column, width in enumerate(fitted):
        for row, style in zip(rows, (styles["th"], styles["td"]), strict=True):
            assert all(stringWidth(word, style.fontName, style.fontSize) + 12 <= width for word in row[column].split())
    # A table with room for every word keeps its widths, and one without room for all is left alone.
    assert fit_column_words([90.0] * 4, rows, styles["th"], styles["td"]) == [90.0] * 4
    assert fit_column_words([20.0] * 4, rows, styles["th"], styles["td"]) == [20.0] * 4
