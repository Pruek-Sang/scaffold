"""RF03 opt-in contract. Exercise the same catalog and compiler as a real Brief."""

import asyncio
import math
from uuid import UUID

import pytest
from httpx import AsyncClient

from app.schemas.brief import HouseReference
from app.services.brief_configuration import freeze_configuration, resolve_reference

REFERENCE = {"archetype_id": "SC-1F-MUJI", "catalog_version": "1.0.1"}


@pytest.fixture(autouse=True)
def _capture_hip_route_diagnostics(monkeypatch, pytestconfig):
    """Keep the synthetic solver finding even if promotion stops before document generation."""
    import json
    import os
    from pathlib import Path
    from uuid import uuid4

    if not (os.getenv("GITHUB_ACTIONS") == "true" and os.getenv("RF05_VIEWER_EVIDENCE") == "1"
            and pytestconfig.getoption("xmlpath")):
        return
    from app.services import sanitary_route_design as routing

    from app.api import design_runs as runs

    original = routing.design_routes
    from app.services import brief_materialization as brief

    execute, materialize = runs.execute_design_run, brief.materialize_brief_to_rooms
    directory = Path(pytestconfig.getoption("xmlpath")).resolve().parent

    async def trace_design(*args, **kwargs):
        return await trace(execute, *args, **kwargs)

    async def trace_materialize(*args, **kwargs):
        return await trace(materialize, *args, **kwargs)

    async def trace(step, *args, **kwargs):
        # HTTP failure envelopes hide the calculation site. Never copy payloads or locals.
        import traceback

        try:
            return await step(*args, **kwargs)
        except Exception as exc:
            frames = [(Path(row.filename).name, row.lineno) for row in traceback.extract_tb(exc.__traceback__)]
            cause = exc.__cause__
            cause_frames = [] if cause is None else [
                (Path(row.filename).name, row.lineno) for row in traceback.extract_tb(cause.__traceback__)
            ]
            (directory / f"design-findings-{uuid4()}.json").write_text(
                json.dumps({"exception": type(exc).__name__, "frames": frames, "cause_frames": cause_frames}),
                encoding="utf8",
            )
            raise

    monkeypatch.setattr(runs, "execute_design_run", trace_design)
    monkeypatch.setattr(brief, "materialize_brief_to_rooms", trace_materialize)

    # A held promotion only reports the missing sheet. Keep the synthetic source
    # positions and the failing render site, never the full exception or payload.
    from app.services import exports

    render = exports._render_export

    def trace_render(source, doc_code, export_id):
        try:
            return render(source, doc_code, export_id)
        except Exception as exc:
            import re
            import traceback

            if doc_code not in {"PIPE-LAYOUT", "E3"}:
                frames = [(Path(row.filename).name, row.lineno) for row in traceback.extract_tb(exc.__traceback__)]
                (directory / f"render-finding-{doc_code}-{export_id}.json").write_text(
                    json.dumps({"exception": type(exc).__name__, "frames": frames}), encoding="utf8")
            if doc_code == "PIPE-LAYOUT":
                summary = {
                    "exception": type(exc).__name__,
                    "frames": [(Path(row.filename).name, row.lineno, row.name)
                               for row in traceback.extract_tb(exc.__traceback__)],
                    "codes": sorted(set(re.findall(r"\b(?:SW|ST|MH|WT|IC|GT|P|V)-\d+\b", str(exc)))),
                    "capacity": [tag for tag in ("column width", "paper height", "do not fit", "does not fit",
                                                 "No readable place", "cannot fit", "notes exceed")
                                 if tag in str(exc)],
                }
                (directory / f"pipe-finding-{export_id}.json").write_text(json.dumps(summary), encoding="utf8")
            if doc_code == "E3":
                lighting = (source.calc_results.get("electrical") or {}).get("coordination_devices") or []
                summary = {
                    "exception": type(exc).__name__,
                    "frames": [(Path(row.filename).name, row.lineno, row.name)
                               for row in traceback.extract_tb(exc.__traceback__)],
                    "codes": sorted(set(re.findall(r"\bRCP_[A-Z_]+\b", str(exc)))),
                    "capacity": [tag for tag in ("column width", "paper height", "labels cannot fit",
                                                 "larger sheet", "notes exceed", "detail view")
                                 if tag in str(exc)],
                    "anchors": [[r.get(k) for k in ("label", "x_m", "y_m", "mounting_height_m")]
                                for r in lighting if r.get("type") in {"switch", "light"}],
                }
                (directory / f"rcp-finding-{export_id}.json").write_text(json.dumps(summary), encoding="utf8")
            raise

    monkeypatch.setattr(exports, "_render_export", trace_render)

    from app.services import hip_preliminary, sanitary_site_works

    design_site = sanitary_site_works.design_site_works

    def trace_site(*args, **kwargs):
        works = design_site(*args, **kwargs)
        if works.get("missing"):
            # Report only the synthetic draft type and the failing branch, without project data.
            markers = ("ถังบำบัดชิด", "ท่อดิ่ง", "ไม่มีระยะ", "สวนกับทางออก", "แนวระบายนอกบ้านชน",
                       "ไม่มีที่วางถัง", "ไม่มีทางผ่าน", "ปั๊มหนึ่งจุด", "จุดต่อน้ำประปา", "ลานข้างบ้าน")
            report = {"status": works["status"],
                      "missing": {k: [m for m in markers if m in v] for k, v in works["missing"].items()},
                      "pipes": [p["id"] for p in works["pipes"]]}
            (directory / f"site-finding-{uuid4()}.json").write_text(json.dumps(report), encoding="utf8")
        return works

    monkeypatch.setattr(sanitary_site_works, "design_site_works", trace_site)

    coordinate = hip_preliminary.coordinate

    def trace_coordination(geometry, snapshot, declared):
        coordinate(geometry, snapshot, declared)
        planes = geometry["ancillary_geometry"]["roof_planes"]
        data = {
            "run": geometry["design_run_id"],
            "floor_levels_m": [f["level_z_m"] for f in geometry["floors"]],
            "stair_passages": [(o["floor_id"], o["height_m"]) for o in geometry["openings"]
                               if o.get("opening_subtype") == "stair_passage"],
            "eaves": [(r["properties"].get("input_provenance") or {}).get("eave_elevation_mm") for r in planes],
            "parking": snapshot.get("brief_parking_clearance"),
            "finishes": snapshot["architecture"]["ceiling_finishes"],
            "targets": snapshot["brief_ceiling_targets"],
        }
        (directory / f"hip-levels-{data['run']}.json").write_text(json.dumps(data, default=str), encoding="utf8")

    monkeypatch.setattr(hip_preliminary, "coordinate", trace_coordination)

    def observe(model, scene, panel=None, **options):
        if scene.get("sanitary_route_design_version") != routing.HIP_VERSION:
            return original(model, scene, panel, **options)
        filename = directory / f"route-findings-{uuid4()}.json"
        try:
            result = original(model, scene, panel, **options)
        except Exception as exc:
            import traceback

            frames = [(Path(row.filename).name, row.lineno) for row in traceback.extract_tb(exc.__traceback__)]
            filename.write_text(json.dumps({"exception": type(exc).__name__, "frames": frames}), encoding="utf8")
            raise
        if any(not s.elevations_m for s in result.segments):
            filename.write_text(json.dumps([msg for msg in result.source_notes
                                            if msg.startswith("Pipe levels are not designed")]), encoding="utf8")
        else:
            from app.services.bim_lapin.pipe_route_review import review_routes

            # Independent fixture dimensions, including nominal DN50 and DN100 PVC.
            outside = {("PVC", 50): 60, ("PVC", 100): 114, ("PPR", 20): 20, ("PPR", 32): 32}
            pipes = [{"id": s.segment_id, "system": s.system_class, "dn_mm": s.diameter_mm,
                      "outer_diameter_mm": outside[s.material, s.diameter_mm],
                      "points": [(*p, z) for p, z in zip(s.points, s.elevations_m, strict=True)]}
                     for s in result.segments]
            audit = review_routes(dict(scene, sanitary={"model_hash": "synthetic", "pipes": pipes}), panel)
            if audit["clashes"]:
                filename.write_text(json.dumps(audit["clashes"]), encoding="utf8")
        return result

    monkeypatch.setattr(routing, "design_routes", observe)


def test_only_a_pictured_selection_adds_provenance() -> None:
    spec = {"program": {"parking_count": {"value": 0, "source": "user"}}}
    freeze_configuration(spec, {})
    assert "brief_configuration" not in spec
    reference = resolve_reference(HouseReference(**REFERENCE))
    freeze_configuration(spec, {"reference": reference})
    saved = spec["brief_configuration"]["reference"]
    assert saved["status"] == "CONCEPT_REFERENCE_ONLY"
    assert saved["overrides"]["parking_count"]["value"] == 0
    assert list(spec["program"]) == ["parking_count"]
    assert "overrides" not in reference


@pytest.mark.asyncio
@pytest.mark.usefixtures("auto_apply_migrations")
async def test_reference_contract(async_client: AsyncClient, auth_headers_fixture, project_factory, test_session):
    from unittest.mock import patch

    from app.api import brief
    from app.models.bim_core import Message, ProjectSpec

    project = await project_factory(name="Gallery selection")
    url = f"/api/v1/brief/projects/{project['id']}/turns"
    text = ("2 floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 10 m "
            "depth 20 m facing north north aligns with front budget 2.5 million "
            "4 people parking 0 cars architecture electrical sanitary structural BOQ")
    payload = {"input": {"content": text}, "preliminary": True}
    for bad in ({"catalog_version": "old"}, {"archetype_id": "SC-2F-COMPACT"}, {"storeys": 4}):
        response = await async_client.post(url, headers=auth_headers_fixture,
            json={**payload, "reference": {**REFERENCE, **bad}})
        assert response.status_code == 422
    pipeline = brief._get_pipeline()
    with (
        patch.object(pipeline, "process", wraps=pipeline.process) as parse,
        patch.object(brief, "_search_rag_for_brief", wraps=brief._search_rag_for_brief) as search,
    ):
        response = await async_client.post(url, headers=auth_headers_fixture, json={**payload, "reference": REFERENCE})
    parse.assert_awaited_once_with(text, explicit_tier=None, input_type="text")
    search.assert_awaited_once()
    assert search.await_args.args == (text,)
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["spec_generated"], data["unresolved"]
    assert (await test_session.get(Message, UUID(data["user_message_id"]))).content == text
    spec = (await test_session.get(ProjectSpec, UUID(data["spec_id"]))).spec_json
    assert spec["brief_configuration"]["reference"]["archetype_id"] == "SC-1F-MUJI"
    assert spec["program"]["floor_count"]["value"] == 2
    assert "pilot_area_ledger" not in spec["brief_configuration"]
    assert "muji_preliminary" not in spec["brief_configuration"]


# Verbatim master brief inputs. These are owner targets, not model identifiers.
EXAMPLES = [
    "บ้านชั้นเดียว สไตล์มินิมอลมูจิ 3 ห้องนอน 2 ห้องน้ำ อยู่ 3 คน พื้นที่ใช้สอย 110 ตร.ม. งบ 2.0 ล้านบาท ที่ดิน 50 ตร.ว. กว้าง 10 ลึก 20 เมตร หน้าบ้านหันทิศเหนือ ทิศเหนือตรงหน้าบ้าน ถนนหน้าบ้านกว้าง 6 เมตร จอดรถ 1 คันฝั่งซ้าย ถังบำบัดฝั่งขวา หลังคาจั่ว 24 องศา เมทัลชีท ครัวไทยแยก ติดแอร์ห้องนอนทุกห้อง เผื่อโซลาร์ ไม่ติด EV สร้างที่ภาคกลาง",
    "บ้าน 2 ชั้น สไตล์คอนเทมโพรารีปั้นหยา 4 ห้องนอน 3 ห้องน้ำ อยู่ 4 คน พื้นที่ใช้สอย 188 ตร.ม. งบ 3.2 ล้านบาท ที่ดิน 60 ตร.ว. กว้าง 12 ลึก 20 เมตร หน้าบ้านหันทิศใต้ ทิศเหนืออยู่หลังบ้าน ถนนหน้าบ้านกว้าง 8 เมตร จอดรถ 2 คันฝั่งซ้ายในตัวบ้าน ถังบำบัดฝั่งขวา หลังคาปั้นหยา 25 องศา กระเบื้องคอนกรีต ครัวไทยแยก รองรับผู้สูงอายุ ไฟ 3 เฟส ติดแอร์ห้องนอนทุกห้อง ติดโซลาร์ 550W แอร์วันละ 8 ชม. มีจุดชาร์จ EV สร้างที่ภาคเหนือ",
    "บ้าน 2 ชั้น สไตล์โมเดิร์นทรอปิคอล 4 ห้องนอน 4 ห้องน้ำ อยู่ 5 คน พื้นที่ใช้สอย 228 ตร.ม. งบ 4.5 ล้านบาท ที่ดิน 80 ตร.ว. กว้าง 16 ลึก 20 เมตร หน้าบ้านหันทิศตะวันออก ถนนหน้าบ้านกว้าง 10 เมตร จอดรถ 2 คันฝั่งขวา ถังบำบัดฝั่งซ้าย หลังคาปั้นหยา 22 องศา กระเบื้องคอนกรีต ครัวไทยแยก พื้นถึงพื้น 3.2 เมตร ฝ้าสูง 2.8 เมตร ไฟ 3 เฟส ติดโซลาร์ 550W มีจุดชาร์จ EV สร้างที่กรุงเทพฯ",
]


@pytest.mark.parametrize("mode", ["text", "cards", "mixed"])
@pytest.mark.parametrize("index", range(3))
def test_examples_reconcile_without_choosing_a_house(mode: str, index: int) -> None:
    from app.schemas.brief import CardEdits
    from app.services.brief_configuration import configure_turn, refresh_configuration
    from src.ai.nlp.conversation_state import advance_turn, create_initial_state
    from src.ai.nlp.spec_compiler import SpecCompiler
    from src.ai.rag.brief_contract import map_brief_text

    expected: dict[str, object] = {
        "program.floor_count": [1, 2, 2][index],
        "program.bedroom_count": [3, 4, 4][index],
        "program.bathroom_count": [2, 3, 4][index],
        "program.occupant_count": [3, 4, 5][index],
        "program.parking_count": [1, 2, 2][index],
        "program.parking_side": ["left", "left", "right"][index],
        "program.target_house_area_m2": [110, 188, 228][index],
        "program.budget_million_thb": [2, 3.2, 4.5][index],
        "catalog.style_profile": ["warm_minimal", "contemporary_hip", "tropical_modern_thai"][index],
        "catalog.kitchen_profile": "thai_kitchen_separate",
        "site.land_area_sqw": [50, 60, 80][index],
        "site.plot_width_m": [10, 12, 16][index],
        "site.plot_depth_m": 20,
        "site.road_width_m": [6, 8, 10][index],
        "site.front_orientation": ["north", "south", "east"][index],
        "site.wastewater_tank_side": ["right", "right", "left"][index],
        "program.has_ev": index != 0,
        "solar.intent": "ready" if not index else "installed",
        "roof.slope": [24, 25, 22][index],
        "roof.type": "hip_roof" if index else "gable_roof",
    }
    if index != 2:
        expected["program.ac_target_rooms"] = ["bedroom"]
        expected["site.north_direction"] = 0
    if index == 1:
        expected["catalog.accessibility_profile"] = "elder_friendly"
        expected["program.parking_integration"] = "integrated"
    if index == 2:
        expected.update({"engineering.floor_to_floor_m": 3.2, "engineering.ceiling_height_m": 2.8})
    state = create_initial_state(UUID(int=3))
    text = "" if mode == "cards" else EXAMPLES[index]
    result = map_brief_text(text)
    if mode != "text":
        fields = expected if mode == "cards" else {"program.occupant_count": expected["program.occupant_count"]}
        configure_turn(state, result, CardEdits(fields=fields))
    advance_turn(state, result, text)
    if mode != "text":
        refresh_configuration(state)
    assert "parking_area_basis" in state.unresolved
    assert "reference" not in state.configuration
    spec = SpecCompiler([]).compile(state.merged_mapping, state.confidence)
    for path, value in expected.items():
        section, key = path.split(".")
        assert spec[section][key]["value"] == value, path


def test_card_confirmation_changes_one_field_and_keeps_zero_and_false() -> None:
    from fastapi import HTTPException

    from app.schemas.brief import CardEdits
    from app.services.brief_configuration import configure_turn
    from src.ai.nlp.conversation_state import create_initial_state
    from src.ai.rag.brief_contract import map_brief_text

    state = create_initial_state(UUID(int=1))
    state.merge_turn(map_brief_text("บ้าน 3 ห้องนอน งบ 3.2 ล้านบาท"))
    edits = CardEdits(fields={"program.bedroom_count": 4, "program.parking_count": 0, "program.has_ev": False})
    with pytest.raises(HTTPException) as clash:
        configure_turn(state, map_brief_text("5 ห้องนอน"), edits)
    assert clash.value.status_code == 409
    edits.resolved = ["program.bedroom_count"]
    configure_turn(state, map_brief_text("5 ห้องนอน"), edits, preview=True)
    program = state.merged_mapping["program"]
    assert program["bedroom_count"] == 4 and program["budget_million_thb"] == 3.2
    assert program["parking_count"] == 0 and program["has_ev"] is False
    for key, value in [("program.has_ev", 0), ("site.road_width_m", False), ("engineering.engineer_ack", True)]:
        with pytest.raises(HTTPException):
            configure_turn(state, map_brief_text(""), CardEdits(fields={key: value}))


@pytest.mark.parametrize("region,kpa", [
    ("central_bkk", 80), ("north", 120), ("northeast", 120), ("east", 100), ("west", 100), ("south", 90),
])
@pytest.mark.parametrize("panel", [None, "thai_standard_plugon", "full_rcbo_din_rail", "three_phase_load_center"])
def test_region_and_panel_matrix(region: str, kpa: int, panel: str | None) -> None:
    from app.schemas.brief import CardEdits
    from app.services.brief_configuration import configure_turn
    from app.services.calculators.estimate_reference import preliminary_basis, regional_factors
    from app.services.design_runs import _brief_panel_profile
    from app.services.runtime_spec import apply_regional_soil
    from src.ai.nlp.conversation_state import create_initial_state
    from src.ai.nlp.spec_compiler import SpecCompiler
    from src.ai.rag.brief_contract import map_brief_text

    state = create_initial_state(UUID(int=1))
    phase = 3 if panel == "three_phase_load_center" else 1
    fields = {"program.region_code": region, "program.electrical_phases": phase, "program.panel_profile": panel}
    preview = configure_turn(state, map_brief_text("บ้าน 2 ชั้น"), CardEdits(fields=fields), preview=True)
    assert not preview["conflicts"]
    spec = SpecCompiler([]).compile(state.merged_mapping, state.confidence)
    assert _brief_panel_profile(spec) == panel
    basis = preliminary_basis(region, panel or "full_rcbo_din_rail")
    assert basis["spread_bearing_kpa"] == kpa
    assert (basis["region"]["material_factor"], basis["region"]["labor_factor"]) == regional_factors()[region]
    declared = {"civil": {"soil_bearing_kpa": 159.25}}
    assert apply_regional_soil(declared, basis) is None
    assert declared == {"civil": {"soil_bearing_kpa": 159.25}}
    if panel:
        fields["program.electrical_phases"] = 4 - phase
        other = create_initial_state(UUID(int=2))
        check = configure_turn(other, map_brief_text(""), CardEdits(fields=fields), preview=True)
        assert "panel_phase_mismatch" in check["conflicts"]


def test_every_province_reaches_the_spec_with_its_region() -> None:
    from app.schemas.brief import CardEdits
    from app.services.brief_configuration import configure_turn
    from app.services.calculators.province_basis import province_region
    from app.services.calculators.roof_site_wind import PROVINCE_GROUP
    from app.services.design_runs import _brief_region
    from src.ai.nlp.conversation_state import advance_turn, create_initial_state
    from src.ai.nlp.spec_compiler import SpecCompiler
    from src.ai.rag.brief_contract import map_brief_text

    for name in PROVINCE_GROUP:
        region = province_region(name)
        assert region is not None, name
        for mode in ("text", "card"):
            state = create_initial_state(UUID(int=1))
            if mode == "text":
                text = f"บ้าน 2 ชั้น 3 ห้องนอน สร้างที่จังหวัด{name}"
                advance_turn(state, map_brief_text(text), text)
            else:
                preview = configure_turn(
                    state, map_brief_text("บ้าน 2 ชั้น"), CardEdits(fields={"site.province": name}), preview=True)
                assert not preview["conflicts"], name
            spec = SpecCompiler([]).compile(state.merged_mapping, state.confidence)
            assert spec["site"]["province"]["value"] == name
            assert spec["program"]["region_code"]["value"] == region == _brief_region(spec), name
    assert _brief_region({}) == _brief_region({"site": {"province": "Atlantis"}}) == "central_bkk"


def test_open_land_in_the_brief_raises_the_wind_of_the_frame() -> None:
    from app.schemas.brief import CardEdits
    from app.services.brief_configuration import configure_turn
    from app.services.calculators.province_basis import reference_wind_kpa
    from app.services.calculators.roof_site_wind import site_wind
    from src.ai.nlp.conversation_state import advance_turn, create_initial_state
    from src.ai.nlp.spec_compiler import SpecCompiler
    from src.ai.rag.brief_contract import map_brief_text

    def site(text: str, fields: dict | None = None) -> dict:
        state = create_initial_state(UUID(int=1))
        if fields:
            configure_turn(state, map_brief_text(text), CardEdits(fields=fields), preview=True)
        else:
            advance_turn(state, map_brief_text(text), text)
        return SpecCompiler([]).compile(state.merged_mapping, state.confidence)["site"]

    # Bangkok's speed on open land is the 1.0 kN/m2 of the regulation. A faster province adds its own ratio.
    for text, wind in (("บ้าน 2 ชั้น ที่ดินติดทะเล", 1.0), ("บ้าน 2 ชั้น สร้างที่จังหวัดภูเก็ต ริมหาด", 1.17)):
        assert reference_wind_kpa(site(text)) == wind
    card = site("บ้าน 2 ชั้น", {"site.wind_exposure": "open_coastal"})
    assert reference_wind_kpa(card) == 1.0 and site_wind(card)["wind_exposure"] == "open_coastal"
    # The frozen site of a roof design keeps the exposure for the wall wind.
    assert reference_wind_kpa(site_wind(card)) == 1.0
    for text in ("บ้าน 2 ชั้น ไม่ติดทะเล", "บ้าน 2 ชั้น สไตล์ริมทะเล", "บ้าน 2 ชั้น พื้นที่โล่ง"):
        plain = site(text)
        assert "wind_exposure" not in site_wind(plain) and reference_wind_kpa(plain) == 0.60


def test_region_follows_the_province_until_the_owner_picks_one() -> None:
    from app.schemas.brief import CardEdits
    from app.services.brief_configuration import configure_turn
    from src.ai.nlp.conversation_state import create_initial_state
    from src.ai.rag.brief_contract import map_brief_text

    province, region = "site.province", "program.region_code"
    state = create_initial_state(UUID(int=1))

    def turn(text: str, fields: dict, resolved: list[str]) -> tuple[list[str], str]:
        out = configure_turn(state, map_brief_text(text), CardEdits(fields=fields, resolved=resolved), preview=True)
        return out["conflicts"], state.merged_mapping["program"]["region_code"]

    assert turn("บ้าน 2 ชั้น ที่เชียงใหม่", {}, []) == ([], "north")
    assert turn("", {province: "ภูเก็ต"}, [province]) == ([], "south")
    assert turn("", {province: "ชลบุรี"}, [province]) == ([], "east")
    # A region against the province is a question for the owner, and the answer stays.
    clash, _ = turn("", {region: "north"}, [])
    assert "region_province_mismatch" in clash
    other = create_initial_state(UUID(int=2))
    out = configure_turn(other, map_brief_text(""), CardEdits(fields={province: "ภูเก็ต", region: "north"}), preview=True)
    assert out["conflicts"] == ["region_province_mismatch"]


def test_a_brief_names_its_province_only_as_a_location() -> None:
    from src.ai.nlp.conversation_state import create_initial_state
    from src.ai.rag.brief_contract import map_brief_text

    for text, province in (
        ("บ้าน 2 ชั้น ที่ดิน 60 ตร.ว. อยู่โคราช", "นครราชสีมา"), ("สร้างที่กรุงเทพฯ", "กรุงเทพมหานคร"),
        ("อยู่เชียงใหม่ สร้างที่ลำพูน", "ลำพูน"), ("ไม่ได้สร้างที่ภูเก็ต สร้างที่กระบี่", "กระบี่"), ("จ.ตาก", "ตาก"),
        ("อยากได้บ้านที่เลย", None), ("ที่น่านอน", None), ("สร้างที่ภาคเหนือ", None), ("ถนนเพชรบุรี", None),
        ("สร้างที่ระยองหรือสร้างที่ตราด", None),
    ):
        assert map_brief_text(text).mapping["site"].get("province") == province, text
    state = create_initial_state(UUID(int=1))
    for text in ("บ้านที่เชียงใหม่", "เปลี่ยนเป็นสร้างที่ภูเก็ต"):
        state.merge_turn(map_brief_text(text))
    assert state.merged_mapping["site"]["province"] == "ภูเก็ต"
    assert state.merged_mapping["program"]["region_code"] == "south"


def test_explicit_advanced_engineering_survives_room_edits() -> None:
    from types import SimpleNamespace

    from app.services.runtime_spec import compile_runtime_house_spec
    from src.ai.nlp.spec_compiler import SpecCompiler
    from src.ai.rag.brief_contract import map_brief_text

    text = ("บ้าน 2 ชั้น พื้นถึงพื้น 3.2 เมตร ฝ้าสูง 2.8 เมตร ผนังนอก 200 มม. ผนังใน 100 มม. "
            "กำลังดิน 125 kPa เฮดปั๊ม 24 เมตร tank=1250 L septic=1600 L ติดโซลาร์ 450 W ต่อแผง "
            "ติดแอร์ห้องนอนทุกห้อง ไม่ติด EV สร้างที่ภาคเหนือ")
    first = map_brief_text(text)
    compiler = SpecCompiler([])
    spec = compiler.compile(first.mapping, first.confidence)
    assert spec["program"]["region_code"]["value"] == "north"
    runtime = compile_runtime_house_spec(SimpleNamespace(spec_json=spec, version=1, id=UUID(int=1)), [])
    assert runtime.civil["soil_bearing_kpa"] == 125 and runtime.solar["panel_watt"] == 450
    assert runtime.hvac["ac_target_rooms"] == ["bedroom"] and runtime.has_ev.value is False
    spec["engineering"]["pump_head_m"] = {"value": 28, "source": "engineer", "unit": "m"}
    edit = map_brief_text("บ้าน 3 ห้องนอน เฮดปั๊ม 18 เมตร")
    revised = compiler.compile(edit.mapping, edit.confidence, previous_spec=spec)
    for field in ("floor_to_floor_m", "ceiling_height_m", "wall_exterior_mm", "wall_interior_mm",
                  "soil_bearing_kpa", "pump_head_m", "water_tank_l", "septic_l"):
        assert revised["engineering"][field] == spec["engineering"][field], field


@pytest.mark.asyncio
@pytest.mark.usefixtures("auto_apply_migrations")
async def test_preview_is_read_only_and_submit_is_a_single_governed_turn(
    async_client: AsyncClient, auth_headers_fixture, project_factory, test_session,
) -> None:
    from sqlalchemy import func, select

    from app.models.bim_core import BriefMappingRun, ProjectSpec

    project = await project_factory(name="Preview and save cards")
    root = f"/api/v1/brief/projects/{project['id']}"
    fields = {"program.parking_count": 0, "program.has_ev": False, "site.road_width_m": 8,
              "site.vehicle_access_side": "left", "site.wastewater_tank_side": "right", "solar.intent": "none"}
    text = "บ้านชั้นเดียว 2 ห้องนอน 1 ห้องน้ำ อยู่ 3 คน ที่ดิน กว้าง 12 ลึก 20 เมตร หน้าบ้านหันทิศใต้ งบ 3 ล้านบาท"
    query = select(func.count(BriefMappingRun.id)).where(BriefMappingRun.project_id == UUID(project["id"]))
    # A study has real floor geometry but must not act as consent to save a pilot.
    from shapely.geometry import Polygon

    reference = {"archetype_id": "SC-1F-HIP", "catalog_version": "1.0.1"}
    for width, status in [(14, "TOO_SMALL"), (15.5, "CHECKED_RECTANGLE")]:
        reply = await async_client.post(root + "/configuration-preview", headers=auth_headers_fixture, json={
            "content": "บ้านชั้นเดียว 3 ห้องนอน 2 ห้องน้ำ",
            "fields": {"site.plot_width_m": width, "site.plot_depth_m": 17},
            "reference": reference,
        })
        assert reply.status_code == 200, reply.text
        review = reply.json()["review"]
        assert not review["reference"]["pilot_layout_supported"]
        assert "pilot" not in review and "interior" not in review
        study = review["frame_study"]
        assert study["status"] == "PRELIMINARY_HOLD"
        assert (study["width_m"], study["depth_m"], study["lot"]) == (11.5, 10.5, status)
        assert study["required_width_m"] == 15.5
        assert (study["archetype_id"], study["profile"], study["primary_hand"]) == ("SC-1F-HIP", "single", "left")
        assert (study["wall_mm"], study["parking_count"]) == (150, 2)
        plans = study["sides"]
        assert set(plans) == {"left", "right"}
        assert plans["left"]["areas_m2"] == plans["right"]["areas_m2"]
        # Every room, not only the bay, changes side about the middle of the 11.50 m frame.
        placed = {hand: {r["code"]: Polygon(r["clear_polygon_m"]).bounds for r in plan["rooms"]}
                  for hand, plan in plans.items()}
        assert placed["left"].keys() == placed["right"].keys() and len(placed["left"]) == 12
        for code, (x0, y0, x1, y1) in placed["left"].items():
            assert placed["right"][code] == pytest.approx((11.5 - x1, y0, 11.5 - x0, y1)), code
        for hand, plan in plans.items():
            assert plan["circulation"] == "complete"
            assert sum(plan["areas_m2"].values()) == pytest.approx(120.75)
            assert plan["gross_m2"] == 120.75
            areas = plan["areas_m2"]
            assert areas["carport"] == 30.25 and areas["terrace"] == 3.36
            assert areas["interior"] == pytest.approx(72.89)
            assert plan["interior_total_m2"] == pytest.approx(72.89)
            assert areas["walls"] + areas["thresholds"] == pytest.approx(14.25)
            assert Polygon(plan["outline_m"]).bounds == pytest.approx((0, 0, 11.5, 10.5))
            uses = [room["type"] for room in plan["rooms"]]
            assert (uses.count("bedroom"), uses.count("bathroom")) == (3, 2)
            shapes = {r["code"]: Polygon(r["clear_polygon_m"]) for r in plan["rooms"]}
            for room in plan["rooms"]:
                assert shapes[room["code"]].area == pytest.approx(room["net_m2"])
            bay = shapes["PARK-01"]
            left = 0.15 if hand == "left" else 5.85
            assert bay.bounds == pytest.approx((left, 0.15, left + 5.5, 5.65))
            assert sum(p.area for p in shapes.values()) == pytest.approx(
                areas["interior"] + areas["carport"] + areas["terrace"])
        assert (await test_session.execute(query)).scalar_one() == 0

    # Neither hand of the study can be sent on as a floor plan for a run.
    for mirror in (False, True):
        refused = await async_client.post(root + "/turns", headers=auth_headers_fixture, json={
            "input": {"content": "บ้านชั้นเดียว 3 ห้องนอน 2 ห้องน้ำ"}, "reference": reference, "preliminary": True,
            "pilot_layout": {**reference, "area_policy": "measured_preliminary", "mirror_x": mirror},
        })
        assert refused.status_code == 422 and "Choose the matching pilot" in refused.text, refused.text
        assert (await test_session.execute(query)).scalar_one() == 0

    for key, gross, bay_area, baths, count in (
        ("SC-1F-TROPICAL", 150, 30.25, 3, 2),
        ("SC-1F-NORDIC", 126.5, 30.25, 2, 2),
        ("SC-1F-MODERN", 120.75, 16.5, 2, 1),
        ("SC-1F-COURTYARD", 192, 33, 3, 2),
    ):
        reply = await async_client.post(root + "/configuration-preview", headers=auth_headers_fixture, json={
            "content": "บ้านชั้นเดียว",
            "reference": {**reference, "archetype_id": key},
        })
        assert reply.status_code == 200, reply.text
        review = reply.json()["review"]
        assert "pilot" not in review and not review["reference"]["pilot_layout_supported"]
        study = review["frame_study"]
        assert study["lot"] == "NEEDS_REVIEW" and study["parking_count"] == count
        plans = study["sides"]
        assert plans["left"]["areas_m2"] == plans["right"]["areas_m2"]
        for plan in plans.values():
            assert plan["circulation"] == "complete"
            assert plan["gross_m2"] == gross
            assert sum(plan["areas_m2"].values()) == pytest.approx(gross)
            assert plan["areas_m2"]["carport"] == bay_area
            assert sum(r["type"] == "bathroom" for r in plan["rooms"]) == baths
            assert sum(r["type"] == "bedroom" for r in plan["rooms"]) == 3
            net = sum(Polygon(r["clear_polygon_m"]).area for r in plan["rooms"] if r["category"] == "interior")
            assert plan["areas_m2"]["interior"] == pytest.approx(net)
            yard = plan["areas_m2"]["courtyard"]
            assert yard == pytest.approx(4.2 * 3.25 if key == "SC-1F-COURTYARD" else 0)
            assert net < gross - bay_area - yard
        assert (await test_session.execute(query)).scalar_one() == 0

    import json
    from pathlib import Path

    from shapely.geometry import box

    # The recorded axes are read here directly. The expected stair is written out by hand,
    # so a changed solver, profile or reservation cannot move both sides of the check.
    source = Path(__file__).resolve().parents[2] / "app/assets/archetypes/floor_studies.json"
    frames = {row["archetype_id"]: row for row in json.loads(source.read_text(encoding="utf8"))}
    missing_upper = {"SC-2F-LOFT": (0, 0, 4.23, 3.4), "SC-2F-SPLIT": (5.8, 0, 12.5, 11.5)}
    space_below = {"SC-2F-LOFT": "LIV-01", "SC-2F-DBLVOL": "FOY-01"}

    def placed_box(hand, width, x0, y0, x1, y1):
        """Metres from the front-left outer corner with the bay on the left, turned for the right."""
        return box(x0, y0, x1, y1) if hand == "left" else box(width - x1, y0, width - x0, y1)

    for key, gross, top_area, parking_area, tall_space in (
        ("SC-2F-SHED", 104.5, 104.5, 30.25, 0),
        ("SC-2F-MODGABLE", 90, 90, 30.25, 0),
        ("SC-2F-LOFT", 115, 115 - 4.23 * 3.4, 19.25, 4.05 * 4.35),
        ("SC-2F-DBLVOL", 121, 121, 30.25, 1.85 * 3.15),
        ("SC-2F-SPLIT", 143.75, 66.7, 30.25, 0),
    ):
        reply = await async_client.post(root + "/configuration-preview", headers=auth_headers_fixture, json={
            "content": "บ้านสองชั้น",
            "reference": {**reference, "archetype_id": key},
        })
        assert reply.status_code == 200, reply.text
        review = reply.json()["review"]
        assert "pilot" not in review and not review["reference"]["pilot_layout_supported"]
        plans = review["frame_study"]["sides"]
        assert set(plans) == {"left", "right"}
        assert plans["left"]["interior_total_m2"] == plans["right"]["interior_total_m2"]
        for hand, ground in plans.items():
            upper = ground["upper"]
            if key == "SC-2F-SPLIT":
                assert review["frame_study"]["primary_hand"] == "right"
                wing = Polygon(upper["outline_m"])
                assert wing.bounds[0] == pytest.approx(0 if hand == "left" else 6.7)
                parking, = [r for r in ground["rooms"] if r["type"] == "parking"]
                assert wing.covers(Polygon(parking["clear_polygon_m"]))
            assert ground["stair"]["reservation_polygon_m"] == upper["stair"]["reservation_polygon_m"]
            assert upper["areas_m2"]["void"] > 0 and upper["areas_m2"]["stairs"] > 0
            assert upper["areas_m2"]["carport"] == 0 and ground["areas_m2"]["carport"] == parking_area
            open_spaces = [r for r in upper["rooms"] if r["category"] == "void"]
            assert sum(r["net_m2"] for r in open_spaces) == pytest.approx(tall_space)
            assert upper["areas_m2"]["void"] > tall_space
            for space in open_spaces:
                volume = Polygon(space["clear_polygon_m"])
                assert any(Polygon(r["clear_polygon_m"]).covers(volume)
                           for r in ground["rooms"] if r["type"] in ("foyer", "living_room"))
                assert not volume.intersects(Polygon(upper["stair"]["slab_opening_polygon_m"]))
            assert ground["areas_m2"]["void"] == 0
            assert ground["interior_total_m2"] == pytest.approx(
                ground["areas_m2"]["interior"] + upper["areas_m2"]["interior"])
            for level, footprint in ((ground, gross), (upper, top_area)):
                assert level["circulation"] == "complete"
                assert level["gross_m2"] == pytest.approx(footprint)
                assert Polygon(level["outline_m"]).area == pytest.approx(footprint)
                assert sum(level["areas_m2"].values()) == pytest.approx(footprint)
                assert len([o for o in level["openings"] if o["subtype"] == "stair_passage"]) == 1
                stair = level["stair"]
                assert stair["headroom"] == "needs_data"
                assert stair["riser_count"] * stair["rise_mm"] == stair["level_mm"]
                assert len(stair["treads_m"]) == stair["riser_count"] - 2
                shaft = Polygon(stair["reservation_polygon_m"])
                for room in level["rooms"]:
                    assert Polygon(room["clear_polygon_m"]).intersection(shaft).area == 0

            study, frame = review["frame_study"], frames[key]
            assert study["status"] == "PRELIMINARY_HOLD" and study["profile"] == frame["profile"]
            width, depth = study["width_m"], study["depth_m"]
            assert (width * 1000, depth * 1000) == pytest.approx((frame["width_mm"], frame["depth_mm"]))
            # Each floor shows its own recorded rooms, less half of the 150 mm walls.
            for level, spans in ((ground, frame["spans"]), (upper, frame["upper"]["spans"])):
                shown = {r["code"]: Polygon(r["clear_polygon_m"]) for r in level["rooms"]}
                assert len(shown) == len(level["rooms"]) and shown.keys() == {span[0] for span in spans}
                for code, _, x0, y0, x1, y1 in spans:
                    room = placed_box(hand, width, x0 / 1000 + 0.15, y0 / 1000 + 0.15, x1 / 1000, y1 / 1000)
                    assert shown[code].symmetric_difference(room).area < 1e-6, (key, hand, code)
            # The upper floor stops where the source leaves a wing out.
            whole = box(0, 0, width, depth)
            assert Polygon(ground["outline_m"]).symmetric_difference(whole).area < 1e-6
            gap = whole.difference(Polygon(upper["outline_m"]))
            if key in missing_upper:
                assert gap.symmetric_difference(placed_box(hand, width, *missing_upper[key])).area < 1e-6
            else:
                assert gap.area < 1e-6
            # Only two houses record a tall space. It is a room of its own, not the stair opening.
            assert [r["code"] for r in open_spaces] == (["VOID-01"] if key in space_below else [])
            if key in space_below:
                below, = [r for r in ground["rooms"] if r["code"] == space_below[key]]
                assert Polygon(open_spaces[0]["clear_polygon_m"]).difference(
                    Polygon(below["clear_polygon_m"])).area < 1e-6

            shaft = placed_box(hand, width, 0.075, 5.725, 4.305, 8.225)
            landing_top = placed_box(hand, width, 3.305, 7.025, 4.305, 8.225)
            # Up from the hall to the outer wall, then back along the rear flight.
            treads = [placed_box(hand, width, 3.305 - 0.26 * (i + 1), 5.825, 3.305 - 0.26 * i, 6.925)
                      for i in range(8)]
            treads += [placed_box(hand, width, 1.225 + 0.26 * i, 7.025, 1.225 + 0.26 * (i + 1), 8.125)
                       for i in range(8)]
            inside_walls = placed_box(hand, width, 0.15, 5.8, 4.23, 8.15)
            for level, hall, front, back in ((ground, "HALL-01", 5.725, 6.925), (upper, "HALL-02", 7.025, 8.225)):
                stair = level["stair"]
                assert Polygon(stair["reservation_polygon_m"]).symmetric_difference(shaft).area < 1e-6
                # Draft level and profile. Nothing above the stair is recorded, so headroom stays open.
                assert (stair["level_mm"], stair["riser_count"], stair["rise_mm"], stair["going_mm"]) == (
                    3150, 18, 175, 260)
                assert stair["headroom"] == "needs_data"
                assert len(stair["treads_m"]) == len(treads)
                for shown_tread, tread in zip(stair["treads_m"], treads, strict=True):
                    assert Polygon(shown_tread).symmetric_difference(tread).area < 1e-6, (key, hand)
                    assert Polygon(shown_tread).difference(inside_walls).area < 1e-6
                # Each floor enters from its own hall, at its own landing.
                assert stair["access"] == [hall] and stair["access_width_mm"] == 1000
                passage, = [o["axis_m"] for o in level["openings"] if o["subtype"] == "stair_passage"]
                (ax, ay), (bx, by) = passage
                assert (ax, bx) == pytest.approx((4.305, 4.305) if hand == "left" else (width - 4.305,) * 2)
                assert abs(by - ay) == pytest.approx(1)
                assert front - 1e-6 <= min(ay, by) and max(ay, by) <= back + 1e-6
            # The slab is open over both flights and closed at the upper landing.
            assert ground["stair"]["slab_opening_polygon_m"] == []
            opening = Polygon(upper["stair"]["slab_opening_polygon_m"])
            assert opening.symmetric_difference(shaft.difference(landing_top)).area < 1e-6
            for tread in upper["stair"]["treads_m"]:
                assert Polygon(tread).difference(opening).area < 1e-6
            assert upper["areas_m2"]["void"] - tall_space == pytest.approx(8.547375)
            assert upper["areas_m2"]["stairs"] == pytest.approx(1.040625)
            assert ground["areas_m2"]["stairs"] == pytest.approx(9.588)
        assert (await test_session.execute(query)).scalar_one() == 0

    for intent in ("installed", "none"):
        preview = await async_client.post(root + "/configuration-preview", headers=auth_headers_fixture,
            json={"content": text, "fields": {**fields, "solar.intent": intent}, "reference": REFERENCE})
        assert preview.status_code == 200, preview.text
        data = preview.json()
        assert "frame_study" not in data["review"]
        # A house drafted on the web must use the frame that a later room swap requires.
        assert data["review"]["pilot"] == {
            **REFERENCE, "frame_study": "fixed-frame-1217-v1", "footprint_width_m": 10.5, "footprint_depth_m": 10.5}
        assert data["area"] == 60 and not data["conflicts"]
        assert ("กำลังต่อแผง" in data["review"]["missing"]) is (intent == "installed")
        assert "นับที่จอดในพื้นที่" not in data["review"]["missing"]
        assert (await test_session.execute(query)).scalar_one() == 0
    response = await async_client.post(root + "/turns", headers=auth_headers_fixture, json={
        "input": {"content": text}, "configuration": {"fields": fields}, "reference": REFERENCE, "preliminary": True,
    })
    assert response.status_code == 201, response.text
    assert (await test_session.execute(query)).scalar_one() == 1
    turn = response.json()
    assert turn["mapping"]["program"]["has_ev"] is False
    assert turn["mapping"]["site"]["vehicle_access_side"] == "left"
    assert turn["spec_generated"], turn["unresolved"]
    spec = (await test_session.get(ProjectSpec, UUID(turn["spec_id"]))).spec_json
    assert spec["brief_configuration"]["fields"]["site.road_width_m"] == {"value": 8, "source": "card", "unit": "ม."}
    assert spec["site"]["land_area_sqw"]["value"] == 60
    assert spec["program"]["parking_count"]["value"] == 0


def test_review_removes_inactive_draft_and_stale_solar_values() -> None:
    from app.schemas.brief import CardEdits
    from app.services.brief_configuration import configure_turn
    from src.ai.nlp.conversation_state import create_initial_state
    from src.ai.rag.brief_contract import map_brief_text

    state = create_initial_state(UUID(int=5))
    state.merge_turn(map_brief_text("บ้าน ติดโซลาร์ 450 W ต่อแผง จอดรถ 2 คันฝั่งซ้าย"))
    fields = {"solar.intent": "none", "program.parking_count": 0}
    # Disabling a feature supersedes stale values in the text, including
    # controls that will no longer be visible to resolve a conflict.
    text = map_brief_text("ติดโซลาร์ 550 W ต่อแผง จอดรถ 2 คันฝั่งขวา")
    out = configure_turn(state, text, CardEdits(fields=fields, resolved=list(fields)), preview=True)
    values = {row["path"]: row["value"] for row in out["rows"]}
    assert not out["conflicts"]
    assert values["solar.panel_watt"] is None and values["program.parking_side"] is None
    assert "panel_watt" not in state.merged_mapping["solar"]
    assert "parking_side" not in state.merged_mapping["program"]
    review = out["review"]
    assert review["required"] == sum(len(review[key]) for key in ("confirmed", "draft", "missing"))
    assert "กำลังต่อแผง" not in review["missing"]


def _muji_turn(mirror):
    text = (
        "1 floor house 2 bedrooms 2 bathrooms land 88 sq.wah width 16 m "
        "depth 22 m facing south north aligns with front budget 3 million "
        "4 people parking 1 car architecture electrical sanitary structural BOQ"
    )
    consent = {**REFERENCE, "area_policy": "measured_preliminary", "mirror_x": mirror}
    return {
        "input": {"content": text},
        "configuration": {"fields": {"program.parking_count": 1}},
        "pilot_layout": consent,
        "preliminary": True,
    }


def _pilot_turn(hip, mirror):
    payload = _muji_turn(mirror)
    if hip:
        payload["input"]["content"] = (
            "2 floor house 4 bedrooms 3 bathrooms land 88 sq.wah width 16 m "
            "depth 22 m facing south north aligns with front budget 5 million "
            "6 people parking 2 cars architecture electrical sanitary structural BOQ"
        )
        payload["configuration"]["fields"]["program.parking_count"] = 2
        payload["pilot_layout"]["archetype_id"] = "SC-2F-HIP"
    payload["reference"] = {k: payload["pilot_layout"][k] for k in ("archetype_id", "catalog_version")}
    return payload


def _check_pile_house(model):
    """The web stores the regional price book, so its houses take the regional soil and stand on piles.

    Follow one count from the soil through the caps, the takeoff and the budget to the printed sheets.
    """
    from io import BytesIO
    from uuid import uuid4

    import pymupdf
    from openpyxl import load_workbook

    from app.services.exports import _render_export

    spec, civil = model.spec_json, model.calc_results["civil"]["civil_v2"]
    region, soil, caps = spec["preliminary_basis"]["region"], civil["profile"]["soil"], civil["foundations"]
    assert region["region_code"] == "central_bkk" and region["foundation_mode"] == "pile_preliminary_required"
    assert (soil["allowable_bearing_kpa"], soil["source_status"], soil["soil_test_required"]) == (
        50, "profile_assumed", True)
    assert caps and all(c["foundation_type"] == "pile_cap" and c["passed"] for c in caps)
    assert all(len(c["pile_coordinates_local_m"]) == c["pile_count"] and c["pile_safe_load_kn"] == 152.2
               and max(c["pile_reactions_service_kn"]) <= c["pile_safe_load_kn"] for c in caps)
    count = sum(c["pile_count"] for c in caps)
    footing, = [r for r in model.calc_results["boq"]["items"]
                if r["quantity_evidence_id"] == "boq.civil_v2.concrete.footing"]
    assert footing["quantity"] == pytest.approx(sum(c["concrete_volume_m3"] for c in caps), abs=.001)

    budget = spec["boq_budget"]
    pile, = [r for r in budget["items"] if "pile" in r["ref"]]
    # 21 m of I-22, then one driving charge for the site with its minimum and its ceiling.
    assert (pile["ref"], pile["quantity"], pile["unit"]) == ("unbilled.pile", count, "pile")
    assert pile["total_price_thb"] == 4410 * count + min(80500, max(28800, 1920 * count))
    summary = budget["pricing_summary"]["pile_reconciliation"]
    assert (summary["foundations_pile_count"], summary["unbilled_priced_count"], summary["excess_count"]) == (count, count, 0)
    assert summary["project_billed_count"] == 0 and summary["safe_load_kn_values"] == [152.2]

    for code, wanted in (("C4", ("50 kPa", f"เสาเข็ม {count} ต้น")), ("STR-CALC", ("50 kPa", "152.2"))):
        with pymupdf.open(stream=_render_export(model, code, uuid4())[1], filetype="pdf") as sheets:
            text = " ".join(" ".join(page.get_text().split()) for page in sheets)
        assert all(word in text for word in (*wanted, *(c["footing_code"] for c in caps))), code
        assert "80 kPa" not in text, code
    book = load_workbook(BytesIO(_render_export(model, "BOQ-ARCH", uuid4())[1]), read_only=True)
    row, = [r for r in book["งบประมาณทั้งหลัง"].values if r[0] == "เสาเข็ม"]
    assert count in row and pile["total_price_thb"] in row
    book.close()


@pytest.mark.asyncio
@pytest.mark.usefixtures("auto_apply_migrations")
@pytest.mark.parametrize("hip", [True, False], ids=["hip", "muji"])
async def test_database_quote_freezes_resolved_panel_for_layout_replay(
    hip, async_client, auth_headers_fixture, project_factory, test_session,
):
    """Reproduce live setup before V1, including the separate preliminary price table."""
    from fastapi import HTTPException
    from sqlalchemy.ext.asyncio import AsyncSession

    from app.services.calculators import hip_panel
    from app.services.design_runs import create_design_run, execute_design_run
    from app.services.mep_design_basis import build_mep_design_basis
    from src.database.seeds.seed_catalog_price_v2 import seed_preliminary_price_book
    from src.database.seeds.seed_standard_profiles import seed_standard_profiles

    project = await project_factory(name="Database-priced automatic panel")
    payload = _pilot_turn(hip, False)
    payload["pilot_layout"].update(
        frame_study="fixed-frame-1217-v1", footprint_width_m=10.5, footprint_depth_m=11.0 if hip else 10.5,
    )
    response = await async_client.post(
        f"/api/v1/brief/projects/{project['id']}/turns", headers=auth_headers_fixture, json=payload,
    )
    assert response.status_code == 201, response.text
    ids = dict(project_id=UUID(project["id"]), spec_id=UUID(response.json()["spec_id"]),
               user_id=UUID(project["owner_id"]))
    await seed_standard_profiles(test_session)
    # The service commits its own session. Keep that inside an outer test transaction.
    async with AsyncSession(bind=await test_session.connection(), expire_on_commit=False,
                            join_transaction_mode="create_savepoint") as db:
        await seed_preliminary_price_book(db)
        pending = await create_design_run(db, **ids)
        assert pending.input_snapshot["auto_panel"] is True
        source = await execute_design_run(db, pending.id)
        assert source.status == "completed"
        frozen = source.input_snapshot
        assert frozen["auto_panel"] is True
        assert frozen["preliminary_price_origin"] == "database"
        assert len(frozen["preliminary_price_rows"]) == 45
        from app.services.exports import ExportService, _build_generator_input

        house = _build_generator_input(*await ExportService()._load_generation_data(db, source.id))
        await asyncio.to_thread(_check_pile_house, house)
        if hip:
            # With a price table the house keeps the DIN rail panel that its sheets draw. The plug-on load center
            # has no 6 A RCBO, and choosing it left all 23 branches without a price.
            assert frozen["preliminary_basis"]["panel_profile"] == hip_panel.PROFILE
            from io import BytesIO
            from uuid import uuid4

            from openpyxl import load_workbook

            from app.services.exports import _render_export
            from app.services.generators.thai_boq_forms import PR4, PR5

            budget = frozen["boq_budget"]
            chosen = _sourced_selections(frozen, hip=True)
            breakers = {r["quantity_evidence_id"] for r in frozen["preliminary_boq_parameter_register"]
                        if r.get("kind") == "branch_breaker" and r["price_status"] == "UNPRICED"}
            # 21 load circuits and one fan circuit on each floor.
            assert len(breakers) == 23 and not breakers & chosen
            assert budget["status"] == "PROVISIONAL" and not budget["unmatched"] and not budget["payable"]
            priced = {r["ref"]: r for r in budget["items"]}
            assert breakers | chosen <= priced.keys()
            shop = frozen["breaker_price_reference"]
            assert {(priced[key]["code"], priced[key]["version"]) for key in breakers} == {(shop["code"], shop["version"])}
            model = _build_generator_input(*await ExportService()._load_generation_data(db, source.id))
            electrical = model.calc_results["electrical"]
            assert electrical["panel_basis"]["way_layout"] == hip_panel.layout(electrical)
            for code in ("BOQ-ARCH", "BOQ-ELEC", "BOQ-CONC", "BOQ-SAN", "BOQ-DW"):
                _, raw, _ = await asyncio.to_thread(_render_export, model, code, uuid4())
                book = load_workbook(BytesIO(raw), read_only=True)
                for tab in (PR4, PR5):
                    assert "INCOMPLETE" not in str(book[tab]["A5"].value)
                if code == "BOQ-ARCH":
                    assert "INCOMPLETE" not in book["งบประมาณทั้งหลัง"]["A1"].value
                    assert book["งบประมาณทั้งหลัง"]["D1"].value == budget["budget_total_thb"]
                    assert not [row for row in book["ขอบเขตงาน"].values if row[1] == "รออัตราอ้างอิง"]
                if code == "BOQ-ELEC":
                    printed = {row[12]: row for row in book[PR4].values if len(row) > 12 and row[12] in breakers}
                    assert printed.keys() == breakers
                    # A complete set of comparable rates fills the editable material and labour columns.
                    # The frozen rate stays beside them, and the sheet names both as an estimate.
                    assert budget["pricing_summary"]["unmatched_count"] == 0
                    assert all((row[4], row[6], row[10]) == tuple(
                        priced[key][field] for field in ("material_thb", "labor_thb", "unit_price_thb"))
                               for key, row in printed.items())
                    assert "ราคาเทียบ" in book[PR4]["A6"].value and "ห้ามบวกซ้ำหรือใช้เรียกเก็บ" in book[PR4]["A6"].value
                book.close()

            # A Run from before the breaker prices chose the plug-on load center and left all 23 branches open.
            # Exporting it again must reproduce that budget and print the same 23 gaps.
            from copy import deepcopy
            from dataclasses import replace

            from app.services.calculators.boq_budget import build_budget
            from app.services.calculators.estimate_reference import THREE_PHASE_PANEL, preliminary_basis
            from app.services.calculators.public_price_reference import panel_price_snapshot, unbilled_price_snapshot
            from app.services.generators.estimate_review import estimate_review

            older = deepcopy(model.spec_json)
            for key in ("breaker_price_reference", "boq_budget", "boq_budget_review_version", "preliminary_estimate",
                        "comparable_pricing_version", "ceiling_price_reference"):
                older.pop(key)
            older["unbilled_price_reference"] = unbilled_price_snapshot(2)
            older["panel_price_reference"] = panel_price_snapshot(1)
            older["preliminary_basis"] = preliminary_basis(
                older["preliminary_basis"]["region"]["region_code"], THREE_PHASE_PANEL)
            past = replace(model, spec_json=older)
            first = estimate_review(past, include_supplement=True)
            older["preliminary_estimate"] = first["preliminary_estimate"]
            older["boq_budget"] = kept = build_budget(past, first)
            older["boq_budget_review_version"] = 1
            assert kept["status"] == "INCOMPLETE" and set(kept["unmatched"]) == breakers
            assert not breakers & {r["ref"] for r in kept["items"]}
            total = kept["budget_total_thb"]
            for code in ("BOQ-ARCH", "BOQ-ELEC"):
                _, raw, _ = await asyncio.to_thread(_render_export, past, code, uuid4())
                book = load_workbook(BytesIO(raw), read_only=True)
                assert "INCOMPLETE · ทั้งโครงการขาดอัตรา 23 แถว" in book[PR4]["A5"].value
                if code == "BOQ-ARCH":
                    assert book["งบประมาณทั้งหลัง"]["D1"].value == total
                else:
                    gaps = {row[12] for row in book[PR4].values if "รออัตราอ้างอิง" in str(row[9])}
                    assert gaps == breakers
                book.close()
        basis = build_mep_design_basis(frozen)
        assert basis["design_basis_hash"] == frozen["mep_design_basis"]["design_basis_hash"]
        assert basis["design_basis_hash"] == source.result_summary["mep_design_basis_hash"]
        # The layout API passes the payable book explicitly when replaying the source.
        replay = dict(ids, price_book_id=source.price_book_id, standard_profile_id=source.standard_profile_id)
        next_run = await create_design_run(db, **replay, inherit_from_snapshot=frozen)
        assert next_run.input_snapshot["auto_panel"] is True
        assert next_run.input_snapshot["preliminary_price_rows"] == frozen["preliminary_price_rows"]
        with pytest.raises(HTTPException) as conflict:
            await create_design_run(db, **replay, inherit_from_snapshot={**frozen, "preliminary_price_rows": {}})
        assert conflict.value.status_code == 409 and "price rows changed" in conflict.value.detail


@pytest.mark.asyncio
@pytest.mark.usefixtures("auto_apply_migrations")
async def test_muji_low_vehicle_opening_is_a_design_conflict(
    async_client: AsyncClient, auth_headers_fixture, project_factory, test_session,
):
    from copy import deepcopy
    from decimal import Decimal

    from app.models.bim_core import ProjectSpec
    from app.models.geometry_runtime import Opening
    from src.database.seeds.seed_standard_profiles import seed_standard_profiles

    project = await project_factory(name="MUJI clearance control")
    await seed_standard_profiles(test_session)
    response = await async_client.post(
        f"/api/v1/brief/projects/{project['id']}/turns",
        headers=auth_headers_fixture, json={**_muji_turn(False), "reference": REFERENCE},
    )
    assert response.status_code == 201, response.text
    spec_id = response.json()["spec_id"]
    spec = await test_session.get(ProjectSpec, UUID(spec_id))
    source = deepcopy(spec.spec_json)
    floor, = source["brief_configuration"]["pilot_area_ledger"]["floors"]
    cut, = [c for c in floor["cuts"] if c["subtype"] == "vehicle_open_front"]
    opening = await test_session.get(Opening, UUID(cut["opening_id"]))
    # Set a consistent but insufficient source. No stale-ledger or mocked rejection.
    opening.height_m = Decimal("2.590")
    cut["head_wcs_m"] = round(cut["sill_wcs_m"] + 2.59, 6)
    spec.spec_json = source
    await test_session.commit()
    rejected = await async_client.post(
        f"/api/v1/projects/{project['id']}/design-runs",
        headers=auth_headers_fixture, json={"spec_id": spec_id},
    )
    assert rejected.status_code == 409, rejected.text
    detail = rejected.json()["detail"]
    assert detail["code"] == "NEEDS_ENGINEER_INPUT"
    assert "vehicle opening" in detail["message"]
    assert detail["values"] == {"opening_id": cut["opening_id"], "height_m": 2.59, "required_m": 2.6}


@pytest.mark.asyncio
@pytest.mark.usefixtures("auto_apply_migrations")
@pytest.mark.parametrize("mirror", [False, True])
async def test_muji_review_is_explicit_and_records_measured_area(
    mirror,
    async_client: AsyncClient,
    auth_headers_fixture,
    project_factory,
    test_session,
    pytestconfig,
):
    from app.models.bim_core import ProjectSpec

    project = await project_factory(name="MUJI plan pilot")
    root = f"/api/v1/brief/projects/{project['id']}"
    payload = _muji_turn(mirror)
    for ref in (None, {**REFERENCE, "archetype_id": "SC-2F-HIP"}):
        response = await async_client.post(
            root + "/turns",
            headers=auth_headers_fixture,
            json={**payload, "reference": ref},
        )
        assert response.status_code == 422
    response = await async_client.post(
        root + "/turns",
        headers=auth_headers_fixture,
        json={**payload, "reference": REFERENCE},
    )
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["spec_generated"], data["unresolved"]
    spec = (await test_session.get(ProjectSpec, UUID(data["spec_id"]))).spec_json
    ledger = spec["brief_configuration"]["pilot_area_ledger"]
    assert ledger["net_interior_m2"] == 63.21
    assert ledger["shortfall_m2"] == 41.79
    assert "63.21" in data["response_text"] and "41.79" in data["response_text"]

    from src.database.seeds.seed_standard_profiles import seed_standard_profiles
    from tests.integration.test_phase28h_design_run_roundtrip import (
        _assert_boq_truth,
        _run_design,
    )

    await seed_standard_profiles(test_session)
    run, calculations, boq = await _run_design(
        async_client, auth_headers_fixture, project["id"], data["spec_id"]
    )
    from app.services.architecture_snapshot import ARCHITECTURE_SNAPSHOT_KEY
    from app.services.calculators.calculation_truth_audit import build_calculation_truth_audit

    frozen = run["input_snapshot"]
    source = frozen[ARCHITECTURE_SNAPSHOT_KEY]
    assert source["pilot_layout"]["mirror_x"] is mirror
    # A rear service anchor must move with the house when multiple candidates
    # have the same distance to its service rooms. The road stays fixed.
    pump, = (c for c in calculations["electrical"]["circuits"] if c["load_type"] == "pump")
    anchor, = pump["spatial_placements"]
    assert anchor["x_m"] == pytest.approx(8.575 if mirror else 5.925)
    assert anchor["y_m"] == pytest.approx(13.825)
    assert pump["route_length_m"] == pytest.approx(9.97)
    assert pump["power_w"] == calculations["sanitary"]["pump_power_w"]
    assert pump["room_ids"] == []
    from app.services.mep_design_basis import build_mep_design_basis

    assert frozen["mep_design_basis"]["electrical_spatial_source"]["pilot_layout"] == source["pilot_layout"]
    legacy = dict(frozen)
    legacy.pop("electrical_site_anchor_rule")
    assert "pilot_layout" not in build_mep_design_basis(legacy)["electrical_spatial_source"]
    from tests.helpers.pilot_openings import assert_pilot_entries

    assert_pilot_entries(source)
    assert source["design_run_id"] == run["id"]
    assert source["spec_id"] == data["spec_id"]
    assert frozen["brief_configuration"]["pilot_area_ledger"] == ledger
    ids = {room["room_id"] for room in ledger["floors"][0]["rooms"]}
    assert {room["id"] for room in source["rooms"]} == ids
    assert len(source["openings"]) == 20
    draft = frozen["brief_configuration"]["muji_preliminary"]
    assert draft == spec["brief_configuration"]["muji_preliminary"]
    assert draft["status"] == "PRELIMINARY" and draft["payable"] is False
    assert draft["construction_release"] is False
    assert draft["site"]["road_level_m"] == -0.3 and draft["site"]["survey"] == "NEEDS_EVIDENCE"
    assert draft["sanitary"]["installed_elevations"] == "NEEDS_EVIDENCE"
    assert draft["roof"]["R1"]["pitch_deg"] == 26 and draft["roof"]["R1"]["eaves_m"] == 0.6
    fascia = draft["roof"]["fascia"]
    assert fascia["material_thb"] + fascia["labor_thb"] == fascia["total_thb"] == 165
    assert fascia["gov_ref_thb"] == 152.25
    assert source["floors"][0]["level_z_m"] == source["floors"][0]["z_top_m"] == 0.5
    by_room = {r["id"]: r["room_type"] for r in source["rooms"]}
    finishes = frozen["preliminary_ceiling_parameter_register"]
    assert len(finishes) == 10 and {r["room_id"] for r in finishes} == ids
    for finish in finishes:
        room_type = by_room[finish["room_id"]]
        # Four rooms lie under an inner ring beam. Its box is lower than the 2.80 m board.
        boxed = finish.get("beam_drops") or []
        assert finish["height_above_floor_mm"] == 2800 and finish["target_met"] == (not boxed)
        assert all(2500 < d["height_above_floor_mm"] < 2800 for d in boxed), boxed
        assert finish["catalog_code"] == ("ARCH-SOFFIT-V3" if room_type == "parking" else "ARCH-CEIL-GYP9")
        assert finish["catalog_entry_id"] is None
        if room_type == "bathroom":
            assert finish["catalog_source"]["board"] == "MoistBloc"
    assert sorted(by_room[f["room_id"]] for f in finishes if f.get("beam_drops")) == [
        "bathroom", "bedroom", "dining_room", "hallway"]
    references = frozen["muji_opening_references"]
    assert references.keys() == {o["id"] for o in source["openings"] if o["opening_type"] != "opening"}
    assert sum(r["code"] == "ARCH-DOOR-D03" for r in references.values()) == 2
    assert sum(r["code"] == "ARCH-DOOR-D01" for r in references.values()) == 1
    assert [r["fixed_circular_infill"]["rough_opening_mm"] for r in references.values()
            if "fixed_circular_infill" in r] == [[1200, 1200]]
    with_depth = []
    for opening in source["openings"]:
        depth = opening["properties"].get("section_assembly_profile")
        if opening["opening_type"] == "opening" or opening["opening_subtype"] == "fixed_circular_infill":
            assert depth is None
            continue
        kind = opening["opening_type"]
        assert depth == draft["joinery"]["review_section_profiles"][kind]
        assert depth["source_status"] == "derived_preliminary" and depth["units"] == "mm"
        assert depth["frame_depth_mm"] == 100 and depth["sash_depth_mm"] == 60
        assert depth["center_offset_mm"] == 10
        assert depth["infill_depth_mm"] == (6 if kind == "window" else 35)
        assert references[opening["id"]]["section_checksum"] == depth["checksum"]
        with_depth.append(kind)
    assert with_depth.count("window") == 6 and with_depth.count("door") == 10

    from copy import deepcopy

    from app.services.calculators.roof_drainage_draft import without_verified_eave_drainage
    from app.services.muji_preliminary import with_draft_gutters
    from app.services.pilot_area_ledger import verify_muji_plan
    from app.services.site_spec_fields import SiteInputError

    measured = ledger["floors"][0]
    assert measured["areas_m2"] == {
        "interior": 63.21, "carport": 17.7975, "walls": 8.9475, "thresholds": 3.12,
        "stairs": 0, "void": 0, "terrace": 0, "courtyard": 0,
    }
    assert sum(measured["areas_m2"].values()) == pytest.approx(measured["gross_m2"])
    assert measured["circulation"] == "complete" and len(measured["adjacency"]) == 16
    review_plan = frozen["muji_plan_review"]
    assert review_plan == verify_muji_plan(source, ledger)
    assert ledger["wall_order"] == "axis_thickness_id_v1"
    reordered = deepcopy(source)
    for field in ("walls", "rooms", "boundaries", "openings"):
        reordered[field].reverse()
    assert verify_muji_plan(reordered, ledger) == review_plan
    # A pre-marker record replays the sequence stored in its own snapshot.
    legacy = deepcopy(ledger)
    del legacy["wall_order"]
    stored = deepcopy(source)
    stored["walls"].sort(key=lambda w: (
        float(w["start_x_m"]), float(w["start_y_m"]), float(w["end_x_m"]), float(w["end_y_m"]),
        float(w["thickness_m"]), str(w["id"]),
    ))
    assert verify_muji_plan(stored, legacy) == review_plan
    changed = deepcopy(ledger)
    changed["floors"][0]["rooms"][0]["clear_polygon_m"][0][0] += 0.001
    with pytest.raises(SiteInputError, match="clear_polygon_m"):
        verify_muji_plan(source, changed)
    with pytest.raises(SiteInputError, match="wall order"):
        verify_muji_plan(source, {**ledger, "wall_order": "unknown"})
    assert set(review_plan["opening_ids"]) == {o["id"] for o in source["openings"]}
    assert len(review_plan["column_ids"]) == 11
    assert review_plan["vehicle_front_width_m"] == 3.1
    assert review_plan["checked_bay_bounds_m"] == (
        [9.275, 3.15, 12.275, 8.65] if mirror else [2.225, 3.15, 5.225, 8.65]
    )
    from app.services.muji_preliminary import review_carport_section

    section = frozen["brief_parking_clearance"]["muji_section"]
    assert section == run["result_summary"]["brief_parking_clearance"]["muji_section"]
    assert section == review_carport_section(source, review_plan, draft)
    assert section["opening_id"] == review_plan["vehicle_front_id"]
    assert section["sill_wcs_m"] == 0.50 and section["head_wcs_m"] == 3.30
    assert section["parking_target_wcs_m"] == 0.15 and section["sill_above_target_mm"] == 350
    assert section["required_clearance_m"] == 2.6
    assert section["under_beam_clearance_m"] is None and section["status"] == "NEEDS_EVIDENCE"
    assert section["overhead_beam_ids"] == []
    assert any("+350" in message for message in run["result_summary"]["warnings"])
    assert any("398.452" in message for message in run["result_summary"]["warnings"])
    # Keep the real grade beams below the floor. Probe a transverse beam that
    # clips the approach by its edge only. Also check that WCS is applied once.
    probe = deepcopy(source)
    x0, y0, x1, _ = review_plan["checked_bay_bounds_m"]
    beam = {
        "id": "overhead", "floor_id": section["floor_id"],
        "start_x_m": x0, "start_y_m": y0 - 0.1, "end_x_m": x1, "end_y_m": y0 - 0.1,
        "width_m": 0.2, "top_z_m": 3.4, "depth_m": 0.3,
    }
    probe["ancillary_geometry"]["beams_v2"].append(beam)
    with_beam = review_carport_section(probe, review_plan, draft)
    assert with_beam["overhead_beam_ids"] == ["overhead"]
    assert with_beam["under_beam_clearance_m"] == 2.6
    assert with_beam["status"] == "NEEDS_EVIDENCE"
    beam["top_z_m"] -= 0.001
    with pytest.raises(SiteInputError, match="beam clearance"):
        review_carport_section(probe, review_plan, draft)
    beam["start_y_m"] = beam["end_y_m"] = y0 - 1
    assert review_carport_section(probe, review_plan, draft) == section
    assert section["roof_min_wcs_mm"] == pytest.approx(3719.685, abs=0.001)
    assert section["r2_above_r1_at_joint_mm"] == pytest.approx(398.452, abs=0.001)
    assert section["joint_length_mm"] == 6400
    assert set(section["roofs"]) == {"R1", "R2-CARPORT"}
    assert len(section["head_checks"]) > 0
    for label, expected in (("R1", -12.193), ("R2-CARPORT", -2.187)):
        rows = [row for row in section["head_checks"] if row["plane"] == label]
        assert min(row["surface_minus_head_mm"] for row in rows) == pytest.approx(expected, abs=0.001)
        assert {row["column_id"] for row in rows} <= set(review_plan["column_ids"])
    faulty = deepcopy(source)
    faulty["ancillary_geometry"]["roof_plane_boundary_vertices"][0]["z_m"] += 0.01
    with pytest.raises(ValueError, match="boundary"):
        review_carport_section(faulty, review_plan, draft)
    faulty = deepcopy(source)
    next(o for o in faulty["openings"] if o["id"] == section["opening_id"])["height_m"] = 2.59
    with pytest.raises(SiteInputError, match="vehicle opening"):
        review_carport_section(faulty, review_plan, draft)
    faulty = deepcopy(source)
    faulty["ancillary_geometry"]["roof_planes"][0]["properties"]["solved_geometry"]["geometry_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="checksum"):
        review_carport_section(faulty, review_plan, draft)
    for o in source["openings"]:
        if o["opening_type"] == "door":
            entry = o["opening_subtype"] == "entry_single_swing"
            assert o["swing_side"] == ("right" if entry != mirror else "left")
    changed = deepcopy(source)
    changed["ancillary_geometry"]["columns"][0]["x_m"] += 0.01
    with pytest.raises(SiteInputError, match="off grid"):
        verify_muji_plan(changed, ledger)
    changed = deepcopy(source)
    next(c for c in changed["ancillary_geometry"]["columns"] if c["column_label"] == "C-A1")[
        "section_width_m"
    ] = 0.25
    with pytest.raises(SiteInputError, match="intrudes"):
        verify_muji_plan(changed, ledger)
    changed = deepcopy(ledger)
    changed["floors"][0]["cuts"][0]["head_wcs_m"] += 0.5
    with pytest.raises(SiteInputError, match="differs"):
        verify_muji_plan(source, changed)

    bare = without_verified_eave_drainage(source)
    previous = deepcopy(draft)
    previous["roof"]["rainwater"].pop("plan_rule")
    assert with_draft_gutters(bare, previous) is bare
    assert with_draft_gutters(source, draft) is source
    assert with_draft_gutters(bare, draft) == source
    expected = {
        "R1": [(5337.5 if mirror else 9162.5, y) for y in (2475, 14025)],
        "R2-CARPORT": [(12725 if mirror else 1775, 5975)],
    }
    for plane in source["ancillary_geometry"]["roof_planes"]:
        props = plane["properties"]
        assert "drainage_hydraulics" not in props
        assert "ROOF_DRAINAGE_NEEDS_ENGINEER_INPUT" in props["gaps"]
        layout = props["drainage_layout"]
        assert layout["roof_plane_id"] == plane["id"]
        assert layout["roof_geometry_sha256"] == props["solved_geometry"]["geometry_sha256"]
        coords = expected[plane["plane_label"]]
        assert len(layout["gutters"]) == len(layout["flow_paths"]) == len(coords)
        for outlet, xy in zip(layout["outlets"], coords, strict=True):
            assert outlet["position_mm"] == pytest.approx(xy)
            assert outlet["diameter_mm"] == 100
    changed = deepcopy(source)
    changed["ancillary_geometry"]["roof_planes"][0]["properties"]["drainage_layout"][
        "outlets"
    ][0]["position_mm"][0] += 1
    with pytest.raises(ValueError):
        without_verified_eave_drainage(changed)
    electrical = calculations["electrical"]
    assert draft["lp1_reference"]["main_breaker_type"] == "RCBO_2P_50A_30mA_10kA"
    assert electrical["main_breaker_a"] == 80
    assert electrical["main_current_a"] == pytest.approx(electrical["total_demand_va"] / electrical["voltage_ln"], abs=0.005)
    assert electrical["meter"]["phase_count"] == 1 and electrical["meter"]["rating"] == "30(100)A"
    assert electrical["meter"]["sizing_current_a"] == electrical["main_breaker_a"]
    assert electrical["preliminary_panel"]["status"] == "derived_preliminary"
    assert electrical["preliminary_panel"]["construction_release"] is False
    assert electrical["preliminary_panel"]["occupied_by_row"] == [17, 10]
    assert electrical["preliminary_panel"]["remaining_modules"] == 9
    assert electrical["preliminary_panel"]["spare_ways"] == [13, 14, 15, 16]
    assert frozen["preliminary_basis"]["panel"]["main_breaker_type"] == "MCB_2P_80A_10kA"
    assert electrical["service_equipment"]["main_breaker_type"] == "MCB"
    assert electrical["service_equipment"]["main_breaker_poles"] == 2
    basis = electrical["panel_basis"]
    assert [basis[k] for k in ("main_ic_ka", "bus_rating_a", "usable_ways", "module_capacity")] == [10, 100, 16, 36]
    layout = basis["way_layout"]
    assert layout["layout_kind"] == "din_rail_two_rows"
    assert layout["circuit_slots"] == {f"C-{n:02}": [n] for n in range(1, 13)}
    occupied = {(1, m) for m in (1, 2, 3)}
    for slot, way in enumerate(layout["ways"], 1):
        assert way["slot"] == slot and way["phase"] == "L1" and way["modules"] == 2
        assert way["row"] == (1 if slot <= 7 else 2) and way["reserved"] == (slot > 12)
        for module in (way["start_module"], way["start_module"] + 1):
            assert 1 <= module <= 18 and (way["row"], module) not in occupied
            occupied.add((way["row"], module))
    assert len(occupied) == 35 and (1, 18) not in occupied
    from app.services.calculators import din_panel
    from app.services.generators.electrical_models import ElectricalModelError, _resolve_panel_basis
    from types import SimpleNamespace
    model_input = SimpleNamespace(calc_results={"electrical": electrical}, house_ledger={},
                                  mep_design_basis=frozen["mep_design_basis"])
    model_rows = [SimpleNamespace(**c) for c in electrical["circuits"]]
    _, resolved = _resolve_panel_basis(model_input, model_rows, {})
    assert resolved["unplaced_circuit_ids"] == [] and resolved["ways"] == layout["ways"]
    for key, value in (("phase_count", 3), ("main_breaker_a", 50), ("main_breaker_a", 100)):
        assert not din_panel.matches({**electrical, key: value})
    for key, value in (("breaker_type", "MCB"), ("phase", "L2"), ("circuit_id", "C-02"),
                       ("requires_rcd", False), ("load_type", "pump")):
        changed_row = deepcopy(electrical)
        changed_row["circuits"][0][key] = value
        assert not din_panel.matches(changed_row)
    for field, value in (("start_module", 3), ("modules", 3), ("row", 2), ("reserved", True)):
        tampered = deepcopy(model_input)
        tampered.calc_results["electrical"]["panel_basis"]["way_layout"]["ways"][0][field] = value
        with pytest.raises(ElectricalModelError, match="DIN layout"):
            _resolve_panel_basis(tampered, model_rows, {})
    from app.services.mep_design_basis import apply_preliminary_panel
    custom = {**electrical, "service_equipment": {"main_breaker_type": "MCCB"}}
    custom.pop("panel_basis")
    apply_preliminary_panel(custom, frozen["mep_design_basis"])
    assert custom["service_equipment"] == {"main_breaker_type": "MCCB"}
    assert "panel_basis" not in custom
    assert len(electrical["circuits"]) == 12  # Fans are sized for the fixed frame only, and this run has no frame study.
    assert all(row["load_type"] != "ventilation_fan" for row in electrical["circuits"])
    assert all(row["rcd_type"] == "RCBO 30mA" for row in electrical["circuits"])
    panel = electrical["service_panel_placement"]
    review = panel["placement_review"]
    assert review["status"] == "plan_screened" and review["obstacles"] == []
    assert review["installation_verified"] is False
    assert review["door_hinge_basis"] == "any_position_in_wall"
    assert review["host_wall_segment_id"] == panel["host_wall_segment_id"]
    assert review["bottom_z_m"] == pytest.approx(1.809)
    assert review["top_z_m"] == pytest.approx(2.191)
    assert review["door_swing_deg"] == 90
    from shapely.geometry import Polygon
    assert Polygon(review["working_xy_m"]).area == pytest.approx(0.75)
    assert Polygon(review["cabinet_xy_m"]).area == pytest.approx(0.382 * 0.12)

    # A clear point on the hallway wall still puts the work area in the door swing.
    from app.services.electrical_placement_model import locate_main_panel, review_panel_space

    rooms = [{**room, "type": room["room_type"], "floor_number": 1} for room in source["rooms"]]
    original = locate_main_panel(rooms=rooms, architecture=source, panel_id="LP-1")
    assert original is not None
    choice = frozen["preliminary_basis"]
    interference = review_panel_space(original, source, choice, detail_sweeps=True)
    assert "door_swing" in interference["obstacles"]
    assert "working_space" in interference["door_swing_zones"]
    assert not interference["installation_verified"]
    assert panel["host_wall_segment_id"] != original["host_wall_segment_id"]
    assert panel["x_m"] == pytest.approx(8.96 if mirror else 5.54)
    assert panel["y_m"] == pytest.approx(4.24)
    road = source["ancillary_geometry"]["site_boundary_vertices"][0]["properties"]["road_frontage"][0]
    assert road["road_width_m"] == 6 and road["source_status"] == "derived_preliminary"
    _assert_boq_truth(boq)
    # Every measured line must survive either as a priced row or a pending rate.
    takeoff = calculations["boq"]["items"]
    quantities = {row["quantity_evidence_id"]: row for row in takeoff}
    priced = {row["price_snapshot"]["quantity_evidence_id"]: row for row in boq["items"]}
    assert len(quantities) == len(takeoff) == run["result_summary"]["boq_item_count"]
    assert len(priced) == len(boq["items"]) == run["result_summary"]["boq_priced_row_count"]
    assert priced.keys() <= quantities.keys()
    assert len(quantities.keys() - priced.keys()) == run["result_summary"]["boq_pending_rate_count"]
    assert any(row["discipline"] == "civil" for row in takeoff)
    for key, row in priced.items():
        assert row["unit"] == quantities[key]["unit"]
        assert row["quantity"] == pytest.approx(quantities[key]["quantity"])
    audit = build_calculation_truth_audit(calculations)
    assert audit["truth_status"] == "PASS", audit["errors"]
    response = await async_client.get(
        f"/api/v1/projects/{project['id']}/canvas-data",
        params={"run_id": run["id"]},
        headers=auth_headers_fixture,
    )
    assert response.status_code == 200, response.text[:500]
    canvas = response.json()
    assert canvas["run_id"] == run["id"]
    assert canvas["spec_version"] == frozen["version"]
    assert {row["room_id"] for floor in canvas["floors"] for row in floor["rooms"]} == ids
    expected_hand = "mirror_x" if mirror else "original"
    assert canvas["floors"][0]["layout_variant"] == f"SC-1F-MUJI:{expected_hand}"
    areas = {row["room_id"]: row["net_m2"] for row in ledger["floors"][0]["rooms"]}
    assert {r["room_id"]: r["net_area_m2"] for r in canvas["floors"][0]["rooms"]} == areas
    parking = next(r for r in canvas["floors"][0]["rooms"] if r["room_type"] == "parking")
    assert parking["area_m2"] != parking["net_area_m2"] == 17.7975
    from tests.helpers.rf05_readback import pilot_evidence, read_pilot_coordination

    coordination = await read_pilot_coordination(test_session, run, pytestconfig)
    pilot_evidence(pytestconfig, run, calculations, boq, mirror, coordination=coordination)


@pytest.mark.asyncio
@pytest.mark.usefixtures("auto_apply_migrations")
@pytest.mark.parametrize("case", ["muji-left", "muji-right", "hip-left", "hip-right"])
async def test_frame_option_readback(
    case, async_client, auth_headers_fixture, project_factory, test_session, pytestconfig,
):
    await _frame_readback(
        case, async_client, auth_headers_fixture, project_factory, test_session, pytestconfig, fixed=False,
    )


@pytest.mark.asyncio
@pytest.mark.usefixtures("auto_apply_migrations")
@pytest.mark.parametrize("case", ["muji-left", "muji-right", "hip-left", "hip-right"])
async def test_fixed_frame_readback(
    case, async_client, auth_headers_fixture, project_factory, test_session, pytestconfig,
):
    await _frame_readback(
        case, async_client, auth_headers_fixture, project_factory, test_session, pytestconfig, fixed=True,
    )


def _assert_fixed_frame(hip, mirror, ledger, geometry):
    from tests.helpers.pilot_openings import assert_pilot_entries

    assert_pilot_entries(geometry)
    floors = ledger["floors"]
    assert [f["areas_m2"]["interior"] for f in floors] == pytest.approx(
        [61.6757, 60.1442] if hip else [63.21]
    )
    assert floors[0]["areas_m2"]["carport"] == pytest.approx(31.9225 if hip else 17.7975)
    assert all(f["circulation"] == "complete" for f in floors)
    rooms = {r["code"]: r for f in floors for r in f["rooms"]}
    walls = {w["id"]: w for w in geometry["walls"]}
    names = {r["id"]: r["room_code"] for r in geometry["rooms"]}
    if hip:
        from app.services.calculators.roof_geometry import DECLARED_HIP_SOLVER_ID

        assert rooms["BED-02"]["net_m2"] == pytest.approx(3.01 * 2.66)
        assert rooms["LINK-02"]["net_m2"] == pytest.approx(1.24 * 2.66)
        assert rooms["BED-04"]["net_m2"] == pytest.approx(10.525)
        assert floors[1]["areas_m2"]["terrace"] == floors[0]["areas_m2"]["carport"]
        door, = [
            o for o in geometry["openings"]
            if {names[o["room_id"]], names.get(o["connects_to_room_id"])} == {"LINK-02", "BED-04"}
        ]
        assert door["width_m"] == pytest.approx(.9)
        xs = [x for x, _ in rooms["BED-02"]["axis_polygon_m"]]
        back = [x for x, _ in rooms["BED-04"]["axis_polygon_m"]]
        edge = max if mirror else min
        assert abs(edge(xs) - edge(back)) == pytest.approx(1.20)
        hip_roof, = geometry["ancillary_geometry"]["roof_planes"]
        solved_hip = hip_roof["properties"]["solved_geometry"]
        assert solved_hip["solver_id"] == DECLARED_HIP_SOLVER_ID
        assert len(solved_hip["faces"]) == 6
        assert float(hip_roof["overhang_m"]) == pytest.approx(1.0)
        datum = hip_roof["properties"]["input_provenance"]["eave_elevation_mm"]
        lift = datum["ceiling_lift"]
        upper, = [f for f in geometry["floors"] if f["floor_number"] == 2]
        assert upper["level_z_m"] == pytest.approx(3.2)
        assert lift["ceiling_height_mm"] == 2700
        assert lift["required_above_floor_mm"] == 2700 + 9 + 100 + 320
        excess = lift["roof_underside_above_floor_mm"] - lift["required_above_floor_mm"]
        assert lift["step_mm"] == 10 and lift["wall_height_mm"] % 10 == 0
        assert 0 < excess <= lift["step_mm"] and lift["lift_mm"] > 0
        passages = [o for o in geometry["openings"] if o["opening_subtype"] == "stair_passage"]
        assert len(passages) == 2 and {o["floor_id"] for o in passages} == {f["id"] for f in geometry["floors"]}
        for passage in passages:
            assert passage["height_m"] == walls[passage["wall_segment_id"]]["height_m"]
            if passage["floor_id"] == upper["id"]:
                assert names[passage["room_id"]] == "FOYER-02"
        column_height = lift["wall_height_mm"] / 1000
        assert all(w["height_m"] == pytest.approx(column_height)
                   for w in walls.values() if w["floor_id"] == upper["id"])
        head = upper["level_z_m"] + column_height
        assert datum["wall_top_mm"] / 1000 == pytest.approx(head)
        assert float(hip_roof["eave_elevation_m"]) == pytest.approx(head - .431, abs=0.002)
        terr_cuts = [c for c in floors[1]["cuts"] if c["subtype"] == "terrace_open_side"]
        assert len(terr_cuts) == 2
        assert all(c["sill_local_m"] == pytest.approx(0.20) and c["head_wcs_m"] == pytest.approx(head) for c in terr_cuts)
        foyer_wins = [
            o for o in geometry["openings"]
            if names[o["room_id"]] == "FOYER-02"
            and o["opening_type"] == "window"
            and (o.get("properties") or {}).get("source_rule") == "SC-2F-HIP/foyer-front-window-v2"
        ]
        assert len(foyer_wins) == 1
        assert (foyer_wins[0]["width_m"], foyer_wins[0]["height_m"], foyer_wins[0]["sill_height_m"]) == pytest.approx((1.0, 1.5, 0.85))
        f2_cols = [c for c in geometry["ancillary_geometry"]["columns_v2"] if c["floor_number"] == 2]
        curb_stubs = [c for c in f2_cols if (c.get("properties") or {}).get("terrace_curb_stub")]
        assert len(curb_stubs) == 1 and curb_stubs[0]["height_m"] == pytest.approx(0.20)
        assert len(f2_cols) - len(curb_stubs) == 8
        # The upper columns carry the ring beams, which stay under the drawn hips. The wall goes on to the roof.
        rings = geometry["ancillary_geometry"]["roof_structure_v2"]["ring_beams"]
        for column in (c for c in f2_cols if c not in curb_stubs):
            at = 1000 * column["x_m"], 1000 * column["y_m"]
            tops = {r["top_mm"] for r in rings if min(math.dist(at, r[f"{end}_mm"][:2]) for end in ("start", "end")) < 2}
            assert len(tops) == 1, (column["column_label"], tops)
            top, = tops
            assert 1000 * (column["z_bottom_m"] + column["height_m"]) == pytest.approx(top, abs=0.2)
            assert column_height - 0.6 < column["height_m"] < column_height
    else:
        assert rooms["LIV-01"]["net_m2"] == rooms["DIN-01"]["net_m2"] == pytest.approx(10.98)
        assert rooms["BED-01"]["net_m2"] == rooms["BED-02"]["net_m2"] == pytest.approx(10.5525)
        front = [o for o in geometry["openings"] if names[o["room_id"]] == "LIV-01"
                 and walls[o["wall_segment_id"]]["segment_order"] == 1]
        first, last = sorted(front, key=lambda o: o["position_along_wall_m"])
        assert [first["width_m"], last["width_m"]] == ([.9, 1.8] if mirror else [1.8, .9])
        assert first["position_along_wall_m"] == pytest.approx(.41)
        assert last["position_along_wall_m"] + last["width_m"] == pytest.approx(3.75 - .41)
        glazing = last if mirror else first
        assert (glazing["sill_height_m"], glazing["height_m"]) == pytest.approx((0.05, 2.05))
        cp_roof = next(rp for rp in geometry["ancillary_geometry"]["roof_planes"] if rp["plane_label"] == "R2-CARPORT")
        r1_roof = next(rp for rp in geometry["ancillary_geometry"]["roof_planes"] if rp["plane_label"] == "R1")
        assert cp_roof["slope_deg"] == pytest.approx(2.0)
        assert cp_roof["properties"]["attachment_geometry"]["free_edge_overhang_mm"] == pytest.approx(100.0)
        assert float(cp_roof["eave_elevation_m"]) == pytest.approx(float(r1_roof["eave_elevation_m"]), abs=0.002)
        side = [o for o in geometry["openings"] if o["opening_subtype"] == "fixed"
                and names[o["room_id"]] in {"LIV-01", "DIN-01"}]
        assert sorted(names[o["room_id"]] for o in side) == ["DIN-01", "DIN-01", "LIV-01"]
        shared, = (o for o in geometry["openings"] if o["opening_subtype"] == "cased_opening")
        host = walls[shared["wall_segment_id"]]
        assert {names[shared["room_id"]], names[shared["connects_to_room_id"]]} == {"LIV-01", "DIN-01"}
        assert (shared["width_m"], shared["height_m"]) == pytest.approx((1.6, 2.2))
        # The opening stands on the entrance side. The other end keeps 2.05 m of wall for the sockets.
        start, end = (float(host[f"{at}_x_m"]) for at in ("start", "end"))
        middle = start + (1 if end > start else -1) * (shared["position_along_wall_m"] + .8) - min(start, end)
        assert middle == pytest.approx(.9 if mirror else 2.85)
        centers = []
        for op in side:
            wall = walls[op["wall_segment_id"]]
            assert wall["segment_order"] == (2 if mirror else 4)
            assert op["opening_type"] == "window" and names[op["connects_to_room_id"]] == "PARK-01"
            assert (op["width_m"], op["height_m"], op["sill_height_m"]) == pytest.approx((.4, 1.45, .65))
            direction = 1 if mirror else -1
            centers.append(wall["start_y_m"] + direction * (op["position_along_wall_m"] + .2))
        park = next(w for w in walls.values() if names[w["room_id"]] == "PARK-01" and w["segment_order"] == 1)
        assert sorted(y - park["start_y_m"] for y in centers) == pytest.approx([3.23, 4.23, 5.23])


async def _frame_readback(
    case, async_client, auth_headers_fixture, project_factory, test_session, pytestconfig, *, fixed,
):
    from src.database.seeds.seed_standard_profiles import seed_standard_profiles
    from tests.helpers.rf05_readback import pilot_evidence
    from tests.integration.test_phase28h_design_run_roundtrip import _run_design

    hip, mirror = case.startswith("hip-"), case.endswith("-right")
    project = await project_factory(name="Isolated frame comparison " + case)
    root = f"/api/v1/brief/projects/{project['id']}"
    payload = _pilot_turn(hip, mirror)
    pilot = payload["pilot_layout"]
    pilot.update(frame_study="fixed-frame-1217-v1" if fixed else "facade-1217-v1",
                 footprint_width_m=10.5 if fixed else (12.0 if hip else 11.5),
                 footprint_depth_m=11.0 if hip else 10.5)
    denied = await async_client.post(
        root + "/turns", headers=auth_headers_fixture, json={**payload, "preliminary": False}
    )
    assert denied.status_code == 422
    assert denied.json()["detail"] == {
        "code": "E422001", "message": "A frame comparison is preliminary only.",
    }
    response = await async_client.post(root + "/turns", headers=auth_headers_fixture, json=payload)
    assert response.status_code == 201, response.text[:900]
    data = response.json()
    assert data["spec_generated"], data["unresolved"]
    await seed_standard_profiles(test_session)
    run, results, boq = await _run_design(async_client, auth_headers_fixture, project["id"], data["spec_id"])
    snapshot = run["input_snapshot"]
    assert snapshot["brief_configuration"]["pilot_layout"] == pilot
    warning = "แบบร่างจัดห้องใหม่ในกรอบมาตรฐานเดิม" if fixed else "ทางเลือกเปรียบเทียบกรอบบ้าน"
    assert any(warning in w for w in run["result_summary"]["warnings"])
    ledger = snapshot["brief_configuration"]["pilot_area_ledger"]
    if fixed:
        _assert_fixed_frame(hip, mirror, ledger, snapshot["architecture_geometry"])
        from app.services.bounded_relayout import (
            LayoutChangeRequest, SourceLayoutMismatch, default_company_layout_policy, solve_bounded_relayout,
        )

        policy = default_company_layout_policy("SC-2F-HIP" if hip else "SC-1F-MUJI", mirror_x=mirror)
        change = LayoutChangeRequest(target_bedrooms=4 if hip else 2, source_run_id=run["id"])
        preview = solve_bounded_relayout(policy, change, source_ledger=ledger)
        assert preview["status"] == "FEASIBLE" and preview["baseline_source"] == "PINNED_RUN"
        assert {r["room_id"] for f in preview["floors"] for r in f["rooms"]} == {
            r["room_id"] for f in ledger["floors"] for r in f["rooms"]
        }
        with pytest.raises(SourceLayoutMismatch):
            solve_bounded_relayout(policy, change, source_ledger={
                **ledger, "floors": [{**f, "cuts": []} for f in ledger["floors"]],
            })
        if not hip:
            # Both hands retain the same panel. Price actual legs, not room centres.
            electrical = results["electrical"]
            panel = electrical["service_panel_placement"]
            assert panel["x_m"] == pytest.approx(8.96 if mirror else 5.54)
            assert panel["y_m"] == pytest.approx(4.19)
            branch, = (c for c in electrical["circuits"] if c["circuit_id"] == "C-02")
            assert branch["route_source_status"] == "derived_preliminary"
            billed = {r["price_snapshot"]["quantity_evidence_id"]: r["quantity"] for r in boq["items"]}
            from decimal import Decimal, ROUND_HALF_UP

            # Remove both sets of centre estimates from the pinned baseline.
            # C-01..07 = 4405.53. C-08..12 = 2561.10 wire + 682.92 conduit on both hands.
            expected = Decimal("184767.05") - Decimal("4405.53") - Decimal("3244.02")
            # The living and dining rooms share an opening now, so one 900 mm inner door is gone.
            expected -= Decimal("5000")
            # Strip the two retired migration-029 allowances from the historical baseline only.
            held = _sourced_selections(snapshot, hip=False)
            assert held.isdisjoint(billed)
            expected -= Decimal("15000") + sum(
                Decimal(str(row["quantity"])) * Decimal("450")
                for row in results["boq"]["items"] if row["kind"] == "floor_finish"
            )
            branches = [c for c in electrical["circuits"] if c.get("branch_route")]
            assert len(branches) == len(electrical["circuits"]) == 13 and branch in branches
            assert {c["circuit_id"] for c in branches} == {f"C-{i:02d}" for i in range(1, 14)}
            fan, = (c for c in branches if c["load_type"] == "ventilation_fan")
            assert (fan["circuit_id"], fan["quantity"], fan["power_w"]) == ("C-13", 3, 81)
            for circuit in branches:
                key, route = circuit["circuit_id"], circuit["branch_route"]
                assert circuit["route_length_m"] == pytest.approx(max(route["path_lengths_m"].values()), abs=.00501)
                lengths = [(sum(abs(a - b) for a, b in zip(s["from"], s["to"])), sum(s["bundles"].values()))
                           for s in route["segments"]]
                wire = sum(length * count for length, count in lengths) / 10000
                pipe = sum(length for length, _ in lengths) / 10000
                pipe_rate = {16: 12, 20: 18, 25: 28, 32: 45, 40: 70}[circuit["conduit_size_mm"]]
                for kind, length, rate in (("cable", wire, {1.5: 9.5, 2.5: 15}[circuit["wire_mm2"]]),
                                           ("conduit", pipe, pipe_rate)):
                    value = round(length * 1.10, 2)
                    assert float(billed[f"boq.electrical.{kind}.{key}"]) == value
                    expected += (Decimal(str(value)) * Decimal(str(rate))).quantize(Decimal(".01"), rounding=ROUND_HALF_UP)
            # Guard against ARCH-SOFFIT-V3 (PARK-01 ceiling) disappearing or double-counting on either hand.
            boq_measured = results["boq"]["items"]
            soffit_rows = [r for r in boq_measured if r.get("catalog_code") == "ARCH-SOFFIT-V3"]
            assert len(soffit_rows) == 1
            assert float(soffit_rows[0]["quantity"]) == pytest.approx(19.14, abs=1e-3)
            assert soffit_rows[0]["unit"] == "m2" and soffit_rows[0]["discipline"] == "architecture"
            assert soffit_rows[0]["quantity_evidence_id"] not in billed
            # Four rows are the fan circuit. A column needs DB20 only where four DB16 give less than 1% of its section.
            # Its bars run from the cap to the head, and their length and weight are measured here again.
            civil = results["civil"]["civil_v2"]
            large = [d for d in civil["column_designs"] if d["width_mm"] * d["depth_mm"] * 0.01 > 4 * 201.06]
            steel = {r["catalog_code"]: r["quantity"] for r in boq_measured if str(r["catalog_code"]).startswith("CIV-REBAR-")}
            assert steel.keys() == {"CIV-REBAR-SR24-RB9", "CIV-REBAR-SD40-DB12", "CIV-REBAR-SD40-DB16"} | (
                {"CIV-REBAR-SD40-DB20"} if large else set())
            if large:
                assert all((d["bar_count"], d["bar_diameter_mm"]) == (4, 20) for d in large)
                starters = {p["column_label"]: p["cut_length_m"] for f in civil["foundations"] for p in f["pedestals"]}
                main = {b["member_id"]: b["length_m"] for b in civil["rebar_takeoff"]["rebar_rows"]
                        if b["category"] == "column" and b["size_mm"] == 20}
                assert main.keys() == {d["column_label"] for d in large}
                assert float(steel["CIV-REBAR-SD40-DB20"]) == pytest.approx(
                    sum(4 * (starters[key] + length) * 20 ** 2 / 162 for key, length in main.items()), abs=0.05)
            assert run["result_summary"]["boq_item_count"] == 91 + bool(large)
            # The fans and their breaker are the last two. DB20 has no rate yet.
            assert run["result_summary"]["boq_pending_rate_count"] == 38 + len(held) + bool(large)
            assert Decimal(str(boq["grand_total_thb"])) == expected
            park_room_id = next(
                r["id"] for r in snapshot["architecture_geometry"]["rooms"] if r["room_type"] == "parking"
            )
            park_ceilings = [
                c for c in snapshot.get("architecture", {}).get("ceiling_finishes", [])
                if c.get("room_id") == park_room_id
            ]
            assert len(park_ceilings) == 1 and park_ceilings[0]["material_ref"] == "ARCH-SOFFIT-V3"
        else:
            # Guard that Civil V2 retains all 24 floor beams (GB + B2) and the 6 stair beams in equilibrium on HIP.
            cv = results["civil"]["civil_v2"]
            framing = cv["framing"]
            assert len(cv["beam_designs"]) == len(snapshot["architecture_geometry"]["ancillary_geometry"]["beams_v2"]) == 30
            assert sum(bool(b.get("role")) for b in snapshot["architecture_geometry"]["ancillary_geometry"]["beams_v2"]) == 6
            assert framing["equilibrium"]["balanced"] is True
            assert framing["equilibrium"]["dead_error_kn"] <= 1e-6
            assert framing["equilibrium"]["live_error_kn"] <= 1e-6
            frame = snapshot["hip_roof_framing"]
            gaps = {}
            for face in frame["faces"]:
                axes = [m["axis_mm"] for m in frame["members"]
                        if m["role"] == "rafter" and m["face"] == face["face"]]
                cross = 0 if axes[0][0][0] == axes[0][1][0] else 1
                positions = sorted({axis[0][cross] for axis in axes})
                gaps[face["face"]] = max(b - a for a, b in zip(positions, positions[1:]))
            checked = [row for row in cv["roof_purlin_check"]["checks"]
                       if row["roof_plane_id"] == frame["roof_id"] and row["role"] == "purlin"]
            assert [row["support_span_mm"] for row in checked] == pytest.approx([max(gaps.values())], abs=.001)
            assert checked[0]["face_spans_mm"] == pytest.approx(gaps, abs=.001)
            assert checked[0]["source"]["design_checksum"] == frame["sha256"]
            assert checked[0]["loads"]["permanent_equipment_kpa"] == frame["basis"]["gravity_defaults_kn_m2"]["permanent_equipment"]
            cols = snapshot["architecture_geometry"]["ancillary_geometry"]["columns_v2"]
            eligible = [c for c in cols if c["floor_number"] == 2 and not c["properties"].get("terrace_curb_stub")]
            assert {c["stack_id"] for c in eligible} == set(framing["roof_distribution"]["candidate_stack_ids"])
            assert set(framing["roof_distribution"]["stack_ids"]) <= {c["stack_id"] for c in eligible}
            assert sorted(c["id"] for c in eligible) == cv["roof_purlin_check"]["grid_reference"]["eligible_upper_column_ids"]
            assert [row[0] for row in frame["upper_grid_mm"]] == sorted(c["id"] for c in eligible)
            assert cv["load_path_scope"]["roof_member_reactions"] == "VERIFIED_PRELIMINARY"
            assert framing["roof_distribution"]["method"] == "member_to_carrier_to_support"
            assert framing["roof_distribution"]["member_reactions"] == "VERIFIED_PRELIMINARY"

            from app.services.calculators.hip_roof_frame import upper_column_ids

            with pytest.raises(ValueError, match="upper columns"):
                upper_column_ids({"ancillary_geometry": {"columns_v2": []}})
    else:
        assert ledger["net_interior_m2"] > (121.8289 if hip else 63.21)
    rooms = [r for f in ledger["floors"] for r in f["rooms"]]
    assert sum(r["code"].startswith("BED-") for r in rooms) == (4 if hip else 2)
    assert sum(r["code"].startswith("BATH-") for r in rooms) == (3 if hip else 2)
    xs = [x for room in rooms for x, _ in room["axis_polygon_m"]]
    assert max(xs) - min(xs) == pytest.approx(pilot["footprint_width_m"] - 0.15)
    response = await async_client.get(
        f"/api/v1/projects/{project['id']}/canvas-data", params={"run_id": run["id"]}, headers=auth_headers_fixture,
    )
    assert response.status_code == 200
    canvas = response.json()
    assert canvas["run_id"] == run["id"]
    assert {r["room_id"]: r["net_area_m2"] for f in canvas["floors"] for r in f["rooms"]} == {
        r["room_id"]: r["net_m2"] for r in rooms
    }
    from tests.helpers.rf05_readback import read_pilot_coordination

    coordination = await read_pilot_coordination(test_session, run, pytestconfig) if fixed else None
    pilot_evidence(pytestconfig, run, results, boq, mirror, study=True, coordination=coordination)
    if fixed and not hip:
        from copy import deepcopy

        from app.services.calculators.roof_drainage_draft import without_verified_eave_drainage

        frozen = snapshot["architecture_geometry"]
        assert not frozen["roof_draft_design_basis"]["unresolved"]
        for plane in frozen["ancillary_geometry"]["roof_planes"]:
            props = plane["properties"]
            assert props["draft_design"]["construction_release"] is False
            assert props["structure_layout"]["members"]
            assert props["drainage_hydraulics"]["conveyance"]["run_paths"]
        for key in ("structure_layout", "drainage_hydraulics", "draft_design"):
            damaged = deepcopy(frozen)
            del damaged["ancillary_geometry"]["roof_planes"][0]["properties"][key]
            with pytest.raises(ValueError):
                without_verified_eave_drainage(damaged)
        altered = deepcopy(frozen)
        altered["ancillary_geometry"]["roof_planes"][0]["properties"]["draft_design"]["basis"]["wind_uplift_kpa"] = 0
        with pytest.raises(ValueError):
            without_verified_eave_drainage(altered)
        purlin = results["civil"]["civil_v2"]["roof_purlin_check"]
        by_plane = {plane["plane_label"]: plane for plane in frozen["ancillary_geometry"]["roof_planes"]}
        gable_plane = by_plane["R1"]
        canopy_plane = by_plane["R2-CARPORT"]
        by_key = {(row["roof_plane_id"], row["role"]): row for row in purlin.get("checks", [])}
        # Measure the drawn rafters before checking any new field. On the old pipeline
        # this compares the actual 3.6 m grid result to the physical support spacing.
        axes = [m["axis_mm"] for m in gable_plane["properties"]["structure_layout"]["members"]
                if m["id"].startswith("RF-")]
        cross = 0 if axes[0][0][0] == axes[0][1][0] else 1
        stations = sorted({axis[0][cross] for axis in axes})
        gap = max(b - a for a, b in zip(stations, stations[1:]))
        main = by_key.get((gable_plane["id"], "purlin"))
        actual_mm = main["support_span_mm"] if main else purlin["span_m"] * 1000
        assert actual_mm == pytest.approx(gap, abs=0.001), (case, "gable support span (mm)", actual_mm, gap)
        muji_cv = results["civil"]["civil_v2"]
        assert muji_cv["load_path_scope"]["roof_member_reactions"] == "VERIFIED_PRELIMINARY"
        assert muji_cv["framing"]["roof_distribution"]["method"] == "member_to_carrier_to_support"
        assert muji_cv["framing"]["roof_distribution"]["applied_kn"]["dead_roof_equip_kn"] > 0.0
        assert purlin.get("schema") == "scaffold.roof_purlin_check/2"
        assert purlin["status"] == "NEEDS_EVIDENCE" and purlin["passed"] is None
        assert purlin["construction_release"] is False and not purlin["missing_planes"]
        assert purlin["grid_reference"]["role"] == "informational_framing_grid_only"
        assert set(by_key) == {
            (gable_plane["id"], "purlin"),
            (gable_plane["id"], "purlin_verge"),
            (canopy_plane["id"], "canopy_purlin"),
        }
        gable_row = by_key[(gable_plane["id"], "purlin")]
        verge_row = by_key[(gable_plane["id"], "purlin_verge")]
        canopy_row = by_key[(canopy_plane["id"], "canopy_purlin")]
        gable_design = gable_plane["properties"]["draft_design"]
        gable_design_purlin = next(c for c in gable_design["checks"] if c["role"] == "purlin")
        assert gable_row["section_name"] == gable_design_purlin["section"]
        assert gable_row["material"]["fy_mpa"] == gable_design["basis"]["fy_mpa"]
        assert gable_row["support_span_mm"] != pytest.approx(purlin["grid_reference"]["max_x_bay_m"] * 1000.0)
        assert verge_row["checked_length_mm"] > verge_row["support_span_mm"]
        assert verge_row["cantilever_mm"] > 0
        assert canopy_row["support_span_mm"] != pytest.approx(gable_row["support_span_mm"])

        from app.services.calculators.roof_draft_design import verify_roof_purlin_check

        civil = results["civil"]["civil_v2"]
        assert verify_roof_purlin_check(civil, frozen) == purlin
        assert gable_row["section_name"] == canopy_row["section_name"]
        # A valid identifier from the other plane must fail even for identical sections.
        for field in ("roof_plane_id", "member_ids"):
            changed = deepcopy(purlin)
            main_row = next(row for row in changed["checks"] if row["role"] == "purlin")
            main_row[field] = canopy_row[field]
            with pytest.raises(ValueError, match="ROOF_PURLIN_CHECK"):
                verify_roof_purlin_check({**civil, "roof_purlin_check": changed}, frozen)


def test_muji_dimensions_are_limited_by_program_and_site() -> None:
    from app.schemas.brief import PilotLayoutRequest
    from app.services.calculators.room_program import build_residential_room_program
    from app.services.pilot_layout import pilot_selection, reflect_span, requested_pilot
    from app.services.site_spec_fields import SiteInputError

    ref = resolve_reference(HouseReference(**REFERENCE))
    request = PilotLayoutRequest(**REFERENCE, area_policy="measured_preliminary")
    assert requested_pilot({"brief_configuration": {"reference": ref}}) is None
    frozen = {"reference": ref, "pilot_layout": request.model_dump()}
    assert requested_pilot({"brief_configuration": frozen}) == request
    for stale in (
        {"image_sha256": "other"},
        {"catalog_version": "0"},
        {"archetype_id": "SC-2F-HIP"},
    ):
        with pytest.raises(SiteInputError):
            requested_pilot(
                {"brief_configuration": {**frozen, "reference": {**ref, **stale}}}
            )
    program = build_residential_room_program(
        floor_count=1, bedroom_count=2, bathroom_count=2, car_count=1
    )

    def layout(width, depth, mirror=False, bounds=(12.0, 15.0), side=None):
        pilot = request.model_copy(
            update={
                "mirror_x": mirror,
                "footprint_width_m": width,
                "footprint_depth_m": depth,
            }
        )
        return pilot_selection(
            pilot, program, bounds, (16.0, 22.0), 0.15, (1, 2, 2, 1), side
        ).layouts[0]

    for width, depth in ((10.4, 10.45), (10.5, 10.5)):
        base = layout(width, depth)
        reflected = layout(width, depth, True)
        for first, last in zip(base.rooms, reflected.rooms, strict=True):
            assert (
                first.name == last.name
                and first.y == last.y
                and first.width == last.width
            )
            assert first.x + last.x + first.width == pytest.approx(base.total_width)
            assert reflect_span(base.total_width, last.x, last.x + last.width) == (
                first.x,
                round(first.x + first.width, 4),
            )
    for width, depth in (
        (10.399, 10.45),
        (10.5, 10.449),
        (10.501, 10.5),
        (10.5, 10.501),
    ):
        with pytest.raises(SiteInputError):
            layout(width, depth)
    with pytest.raises(SiteInputError):
        layout(10.5, 10.5, bounds=(8.85, 11.85))
    with pytest.raises(SiteInputError):
        layout(10.5, 10.5, side="right")


def test_pilot_floor_measures_concave_boundaries_and_real_apertures() -> None:
    from types import SimpleNamespace as Row

    from app.services.pilot_area_ledger import measure_pilot_floor
    from app.services.site_spec_fields import SiteInputError

    floor = Row(
        id=UUID(int=1),
        floor_number=1,
        level_z_m=3.2,
        z_top_m=3.15,
        slab_thickness_m=0.15,
    )
    room = Row(id=UUID(int=2), room_code="R", room_type="living_room")
    # L-shaped centreline polygon: 12 m² bounding box less 2 m² notch.
    points = [(0, 0), (4, 0), (4, 2), (2, 2), (2, 3), (0, 3)]
    vertices = [
        Row(room_id=room.id, vertex_order=i, x_m=x, y_m=y)
        for i, (x, y) in enumerate(points)
    ]
    walls = [
        Row(
            room_id=room.id,
            id=i,
            start_x_m=x,
            start_y_m=y,
            end_x_m=u,
            end_y_m=v,
            thickness_m=0.2 if i else 0.3,
            height_m=2.8,
        )
        for i, ((x, y), (u, v)) in enumerate(
            zip(points, points[1:] + points[:1], strict=True)
        )
    ]
    entry = Row(
        id=1,
        room_id=room.id,
        wall_segment_id=0,
        opening_type="door",
        opening_subtype="entry_single_swing",
        position_along_wall_m=0.5,
        width_m=1.0,
        height_m=2.1,
        sill_height_m=0.0,
        connects_to_room_id=None,
    )
    window = Row(
        **{
            **vars(entry),
            "id": 2,
            "opening_type": "window",
            "opening_subtype": "fixed",
            "position_along_wall_m": 2.0,
            "height_m": 1.2,
            "sill_height_m": 0.9,
        }
    )

    def measure():
        return measure_pilot_floor(floor, [room], vertices, walls, [entry, window])

    measured = measure()
    assert measured["rooms"][0]["axis_area_m2"] == 10
    assert measured["areas_m2"]["interior"] == pytest.approx(3.8 * 1.75 + 1.8)
    assert measured["areas_m2"]["thresholds"] == pytest.approx(0.3)
    assert measured["soffit_m"] == 3.0
    assert measured["cuts"][1]["sill_wcs_m"] == 4.1
    assert measured["cuts"][1]["head_wcs_m"] == 5.3
    # Distinguish stacked cuts from a door and window occupying the same volume.
    window.position_along_wall_m = 0.5
    with pytest.raises(SiteInputError, match="Overlapping wall openings"):
        measure()
    window.sill_height_m = entry.height_m
    window.height_m = 0.5
    assert measure()["areas_m2"] == measured["areas_m2"]
    window.id = entry.id
    with pytest.raises(SiteInputError, match="duplicate opening"):
        measure()
    window.id = 2
    original_level = floor.level_z_m
    floor.level_z_m = float("nan")
    with pytest.raises(SiteInputError, match="datum"):
        measure()
    floor.level_z_m = original_level
    entry.position_along_wall_m = 3.5
    with pytest.raises(SiteInputError):
        measure()
    entry.position_along_wall_m = 0.5
    walls.pop()
    with pytest.raises(SiteInputError):
        measure()


@pytest.mark.parametrize(
    "fault", ["run", "spec", "floor", "room", "duplicate", "missing", "negative", "nan", "bool", "area", "pilot"]
)
def test_canvas_rejects_mismatched_pilot_measurements(fault: str) -> None:
    from types import SimpleNamespace

    from fastapi import HTTPException

    from app.api.canvas import _measured_pilot

    room = SimpleNamespace(id="R", floor_id="F")
    pilot = {**REFERENCE, "area_policy": "measured_preliminary", "mirror_x": False}
    shape = {"room_id": "R", "net_m2": 6.0, "clear_polygon_m": [[0, 0], [3, 0], [3, 2], [0, 2], [0, 0]]}
    floor = {"floor_id": "F", "rooms": [shape]}
    ledger = {**REFERENCE, "source_spec_id": "S", "basis": pilot["area_policy"], "floors": [floor]}
    geometry = {"pilot_layout": pilot, "spec_id": "S", "design_run_id": "D"}
    config = {"pilot_layout": pilot, "pilot_area_ledger": ledger}
    run = SimpleNamespace(id="D", spec_id="S", input_snapshot={
        "architecture_geometry": geometry, "brief_configuration": config
    })
    assert _measured_pilot(run, [room]) == ("SC-1F-MUJI:original", {"R": 6.0})
    if fault == "run":
        geometry["design_run_id"] = "other"
    elif fault == "spec":
        ledger["source_spec_id"] = "other"
    elif fault == "floor":
        floor["floor_id"] = "other"
    elif fault == "room":
        shape["room_id"] = "other"
    elif fault == "duplicate":
        floor["rooms"].append(shape)
    elif fault == "missing":
        floor["rooms"].clear()
    elif fault == "pilot":
        geometry.pop("pilot_layout")
    else:
        shape["net_m2"] = {"negative": -1, "nan": float("nan"), "bool": True, "area": 8.0}[fault]
    with pytest.raises(HTTPException) as caught:
        _measured_pilot(run, [room])
    assert caught.value.status_code == 409


def test_muji_draft_requires_opt_in_and_preserves_declared_road() -> None:
    from app.services.brief_materialization import _site_design_intent
    from app.services.muji_preliminary import draft_defaults, frozen_defaults

    identity = {"archetype_id": "SC-1F-MUJI", "catalog_version": "1.0.1"}
    config = {"reference": identity, "muji_preliminary": draft_defaults()}
    spec = {"brief_configuration": config}
    assert frozen_defaults(spec) is None
    assert "road_frontage" not in _site_design_intent(spec, 16, 22)
    config["pilot_layout"] = {**identity, "archetype_id": "SC-2F-HIP"}
    assert frozen_defaults(spec) is None
    config["pilot_layout"] = identity
    site = _site_design_intent(spec, 16, 22)
    assert site["road_frontage"][0]["road_width_m"] == 6.0
    assert site["road_frontage"][0]["source_status"] == "derived_preliminary"
    actual = _site_design_intent({**spec, "site": {"road_width_m": {"value": 8.5}}}, 16, 22)
    assert actual["road_frontage"][0]["road_width_m"] == 8.5
    assert actual["road_frontage"][0]["source_status"] == "user_provided"
    config["muji_preliminary"]["payable"] = True
    with pytest.raises(ValueError, match="preliminary review only"):
        frozen_defaults(spec)


def test_hip_fixed_frame_states_its_draft_road_and_never_replaces_a_declared_one() -> None:
    from app.services.brief_materialization import _site_design_intent

    pilot = {"archetype_id": "SC-2F-HIP", "catalog_version": "1.0.1", "frame_study": "fixed-frame-1217-v1"}
    spec = {"brief_configuration": {"pilot_layout": pilot}}
    road, = _site_design_intent(spec, 16, 22)["road_frontage"]
    assert (road["road_width_m"], road["source_status"]) == (6.0, "derived_preliminary")
    assert "SURVEY PENDING" in road["road_name"]
    road, = _site_design_intent({**spec, "site": {"road_width_m": {"value": 8.5}}}, 16, 22)["road_frontage"]
    assert (road["road_width_m"], road["source_status"]) == (8.5, "user_provided")
    # An unreadable declared width stays a question instead of becoming the assumption.
    assert "road_frontage" not in _site_design_intent({**spec, "site": {"road_width_m": {"value": 0}}}, 16, 22)
    pilot["frame_study"] = None
    assert "road_frontage" not in _site_design_intent(spec, 16, 22)


def test_muji_review_depth_preserves_history_and_selection() -> None:
    from app.services.calculators.opening_layout import DerivedOpening, OpeningAssemblyProfile
    from app.services.muji_preliminary import apply_draft_sections, draft_defaults

    face = OpeningAssemblyProfile("win", "window", 40, 25, 50, 2, True)
    row = DerivedOpening(UUID(int=1), 1, "window", "sliding", 1.2, 1.2, 0.9, 1, assembly_profile=face)
    draft = draft_defaults()
    assert apply_draft_sections([row], {"window": {"face": face.as_dict()}}, draft) == [row]
    assert apply_draft_sections([row], {}, {"joinery": {}}) == [row]
    original, = apply_draft_sections([row], {}, draft)
    assert original.assembly_profile == face
    draft["joinery"]["review_section_profiles"]["window"]["infill_depth_mm"] = 4.0
    assert apply_draft_sections([original], {}, draft) == [original]
    with pytest.raises(ValueError, match="checksum"):
        apply_draft_sections([row], {}, draft)
    draft["joinery"]["review_section_profiles"]["window"]["source_status"] = "engineer_verified"
    with pytest.raises(ValueError, match="preliminary"):
        apply_draft_sections([row], {}, draft)


@pytest.mark.asyncio
@pytest.mark.usefixtures("auto_apply_migrations")
async def test_kaze_k1_multiview_reference_preview_turns_spec_and_negative_guards(
    async_client: AsyncClient,
    auth_headers_fixture,
    project_factory,
    test_session,
    test_engine,
) -> None:
    """KAZE-01 K1: 9 views map to one house through preview, turns and spec with strict negative guards."""
    from unittest.mock import patch
    import uuid as _uuid

    from sqlalchemy import func, select
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    from app.api import brief
    from app.auth.password import hash_password
    from app.models.admin import Role, User, UserRole
    from app.models.bim_core import BriefMappingRun, Floor, Message, ProjectMember, ProjectSpec

    project = await project_factory(name="KAZE K1 intake")
    root = f"/api/v1/brief/projects/{project['id']}"
    text = (
        "2 floor house 6 bedrooms 5 bathrooms land 108 sq.wah width 24 m "
        "depth 18 m facing south north aligns with front budget 12 million "
        "8 people parking 2 cars architecture electrical sanitary structural BOQ"
    )
    kaze_view_09 = {
        "archetype_id": "SC-2F-KAZE",
        "catalog_version": "2.0.0",
        "selected_view_id": "09",
    }

    # 1. All 9 views (01..09) resolve to the SAME single house in read-only preview without pilot impersonation
    run_count_q = select(func.count(BriefMappingRun.id)).where(
        BriefMappingRun.project_id == UUID(project["id"])
    )
    seen_pack_digests: set[str] = set()
    seen_view_digests: set[str] = set()
    for view_num in range(1, 10):
        vid = f"{view_num:02d}"
        preview = await async_client.post(
            root + "/configuration-preview",
            headers=auth_headers_fixture,
            json={
                "content": text,
                "fields": {"site.road_width_m": 8},
                "reference": {
                    "archetype_id": "SC-2F-KAZE",
                    "catalog_version": "2.0.0",
                    "selected_view_id": vid,
                },
            },
        )
        assert preview.status_code == 200, preview.text
        body = preview.json()
        assert "pilot" not in body["review"]
        assert "interior" not in body["review"]
        ref_summary = body["review"]["reference"]
        assert ref_summary["archetype_id"] == "SC-2F-KAZE"
        assert ref_summary["catalog_version"] == "2.0.0"
        assert ref_summary["selected_view_id"] == vid
        assert ref_summary["view_count"] == 9
        assert ref_summary["pilot_layout_supported"] is False
        assert ref_summary["assumptions_status"] == "ASSUMED"
        seen_pack_digests.add(ref_summary["views_manifest_sha256"])
        seen_view_digests.add(ref_summary["selected_view_sha256"])
    assert len(seen_pack_digests) == 1
    assert len(seen_view_digests) == 9
    assert (await test_session.execute(run_count_q)).scalar_one() == 0

    # 2. Negative payload guards: stale version, unknown ID, invalid view, v1 view injection, raw image, pilot spoofing
    base_turn = {"input": {"content": text}, "preliminary": True}
    for bad_payload in (
        {**base_turn, "reference": {**kaze_view_09, "catalog_version": "1.0.1"}},
        {**base_turn, "reference": {**kaze_view_09, "archetype_id": "SC-2F-UNKNOWN"}},
        {**base_turn, "reference": {**kaze_view_09, "selected_view_id": "99"}},
        {**base_turn, "reference": {"archetype_id": "SC-1F-MUJI", "catalog_version": "1.0.1", "selected_view_id": "09"}},
        {**base_turn, "reference": {**kaze_view_09, "image_base64": "AAAA"}},
        {**base_turn, "reference": {**kaze_view_09, "image_bytes": "raw"}},
        {
            **base_turn,
            "reference": kaze_view_09,
            "pilot_layout": {
                "archetype_id": "SC-2F-KAZE",
                "catalog_version": "2.0.0",
                "area_policy": "measured_preliminary",
                "mirror_x": False,
            },
        },
        {
            **base_turn,
            "reference": kaze_view_09,
            "pilot_layout": {
                "archetype_id": "SC-2F-HIP",
                "catalog_version": "1.0.1",
                "area_policy": "measured_preliminary",
                "mirror_x": False,
            },
        },
    ):
        rejected = await async_client.post(root + "/turns", headers=auth_headers_fixture, json=bad_payload)
        assert rejected.status_code == 422, f"Expected 422 for {bad_payload}: {rejected.text}"

    # 3. Real Brief turn with view 09 persists SC-2F-KAZE reference into spec without leaking image to NLP/RAG
    pipeline = brief._get_pipeline()
    with (
        patch.object(pipeline, "process", wraps=pipeline.process) as parse_spy,
        patch.object(brief, "_search_rag_for_brief", wraps=brief._search_rag_for_brief) as rag_spy,
    ):
        turn1 = await async_client.post(
            root + "/turns",
            headers=auth_headers_fixture,
            json={
                **base_turn,
                "configuration": {
                    "fields": {
                        "site.road_width_m": 8,
                        "solar.intent": "none",
                        "program.parking_side": "front",
                        "program.parking_integration": "integrated",
                        "program.parking_included_in_target_area": False,
                    }
                },
                "reference": kaze_view_09,
            },
        )
    assert turn1.status_code == 201, turn1.text
    parse_spy.assert_awaited_once_with(text, explicit_tier=None, input_type="text")
    rag_spy.assert_awaited_once()
    assert rag_spy.await_args.args == (text,)
    t1 = turn1.json()
    assert t1["spec_generated"], t1["unresolved"]
    assert (await test_session.get(Message, UUID(t1["user_message_id"]))).content == text
    spec1 = (await test_session.get(ProjectSpec, UUID(t1["spec_id"]))).spec_json
    saved_ref1 = spec1["brief_configuration"]["reference"]
    floor_count = select(func.count(Floor.id)).where(Floor.project_id == UUID(project["id"]))
    assert (await test_session.execute(floor_count)).scalar_one() == 0
    assert t1["layout_pending"] and spec1["brief_configuration"]["layout_pending"]
    assert not (await test_session.get(ProjectSpec, UUID(t1["spec_id"]))).is_latest
    run = await async_client.post(
        f"/api/v1/projects/{project['id']}/design-runs",
        headers=auth_headers_fixture, json={"spec_id": t1["spec_id"]},
    )
    assert run.status_code == 409 and run.json()["detail"]["code"] == "REFERENCE_LAYOUT_PENDING"
    assert saved_ref1["archetype_id"] == "SC-2F-KAZE"
    assert saved_ref1["catalog_version"] == "2.0.0"
    assert saved_ref1["selected_view_id"] == "09"
    assert saved_ref1["selected_view_role"] == "floor_2"
    assert saved_ref1["status"] == "CONCEPT_REFERENCE_ONLY"
    assert saved_ref1["assumptions_status"] == "ASSUMED"
    assert "pilot_layout" not in spec1["brief_configuration"]
    assert "pilot_area_ledger" not in spec1["brief_configuration"]
    assert "muji_preliminary" not in spec1["brief_configuration"]

    # 4. Switch view (09 -> 06), switch house (KAZE -> MUJI), and clear (reference=None) across turns
    turn2 = await async_client.post(
        root + "/turns",
        headers=auth_headers_fixture,
        json={
            **base_turn,
            "conversation_id": t1["conversation_id"],
            "previous_assistant_id": t1["assistant_message_id"],
            "reference": {**kaze_view_09, "selected_view_id": "06"},
        },
    )
    assert turn2.status_code == 201, turn2.text
    t2 = turn2.json()
    spec2 = (await test_session.get(ProjectSpec, UUID(t2["spec_id"]))).spec_json
    assert spec2["brief_configuration"]["reference"]["archetype_id"] == "SC-2F-KAZE"
    assert spec2["brief_configuration"]["reference"]["selected_view_id"] == "06"
    assert (
        spec2["brief_configuration"]["reference"]["views_manifest_sha256"]
        == saved_ref1["views_manifest_sha256"]
    )

    turn3 = await async_client.post(
        root + "/turns",
        headers=auth_headers_fixture,
        json={
            **base_turn,
            "conversation_id": t2["conversation_id"],
            "previous_assistant_id": t2["assistant_message_id"],
            "reference": REFERENCE,
        },
    )
    assert turn3.status_code == 201, turn3.text
    t3 = turn3.json()
    spec3 = (await test_session.get(ProjectSpec, UUID(t3["spec_id"]))).spec_json
    assert spec3["brief_configuration"]["reference"]["archetype_id"] == "SC-1F-MUJI"
    assert "selected_view_id" not in spec3["brief_configuration"]["reference"]

    turn4 = await async_client.post(
        root + "/turns",
        headers=auth_headers_fixture,
        json={
            **base_turn,
            "conversation_id": t3["conversation_id"],
            "previous_assistant_id": t3["assistant_message_id"],
            "reference": None,
        },
    )
    assert turn4.status_code == 201, turn4.text
    t4 = turn4.json()
    spec4 = (await test_session.get(ProjectSpec, UUID(t4["spec_id"]))).spec_json
    assert "reference" not in spec4.get("brief_configuration", {})

    # 5. Server-side permission enforcement: outsider gets 404, sales member (read-only) gets 403
    factory = async_sessionmaker(
        bind=test_engine, class_=AsyncSession, expire_on_commit=False, autoflush=False
    )
    outsider_email = f"kaze_outsider_{_uuid.uuid4().hex[:8]}@scaffold-test.dev"
    sales_email = f"kaze_sales_{_uuid.uuid4().hex[:8]}@scaffold-test.dev"
    pw = "KazePass123!"
    try:
        async with factory() as s:
            contractor_role = (
                await s.execute(select(Role).where(Role.name == "Contractor"))
            ).scalar_one()
            outsider = User(
                email=outsider_email,
                password_hash=hash_password(pw),
                display_name="Kaze Outsider",
                is_active=True,
                is_superuser=False,
            )
            sales = User(
                email=sales_email,
                password_hash=hash_password(pw),
                display_name="Kaze Sales",
                is_active=True,
                is_superuser=False,
            )
            s.add_all([outsider, sales])
            await s.flush()
            s.add_all([
                UserRole(user_id=outsider.id, role_id=contractor_role.id),
                UserRole(user_id=sales.id, role_id=contractor_role.id),
                ProjectMember(project_id=UUID(project["id"]), user_id=sales.id, role="sales"),
            ])
            await s.commit()

        for email, expected_status in ((outsider_email, 404), (sales_email, 403)):
            login = await async_client.post("/api/v1/auth/login", json={"email": email, "password": pw})
            assert login.status_code == 200, login.text
            headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
            p_resp = await async_client.post(
                root + "/configuration-preview",
                headers=headers,
                json={"content": text, "fields": {}, "reference": kaze_view_09},
            )
            assert p_resp.status_code == expected_status, p_resp.text
            t_resp = await async_client.post(
                root + "/turns",
                headers=headers,
                json={**base_turn, "reference": kaze_view_09},
            )
            assert t_resp.status_code == expected_status, t_resp.text
    finally:
        async with factory() as s:
            for email in (outsider_email, sales_email):
                u = (await s.execute(select(User).where(User.email == email))).scalar_one_or_none()
                if u is not None:
                    await s.delete(u)
            await s.commit()


@pytest.mark.asyncio
@pytest.mark.usefixtures("auto_apply_migrations")
@pytest.mark.parametrize("case", ["muji-left", "muji-right", "hip-left", "hip-right"])
async def test_room_swap_recalculates_the_house_and_swaps_back(
    case, async_client: AsyncClient, auth_user, auth_headers_fixture, project_factory, test_session, pytestconfig, request,
):
    from tests.helpers.brief_delivery import BriefDelivery
    from src.database.seeds.seed_standard_profiles import seed_standard_profiles
    from app.auth.jwt import create_access_token
    from app.services.design_runs import create_design_run
    from tests.helpers.rf05_readback import record_viewer_input
    from tests.helpers.run_consistency import check_run_outputs, failures
    from tests.integration.test_phase28h_design_run_roundtrip import _run_design

    family, hand = case.split("-")
    hip, mirror = family == "hip", hand == "right"
    pair, invalid, reason = (
        (("BED-02", "BED-03"), ("LIV-01", "BED-02"), "อยู่คนละชั้น") if hip
        else (("LIV-01", "DIN-01"), ("DIN-01", "BED-02"), "ไม่ผ่านห้องส่วนตัว")
    )
    project = await project_factory(name="Room swap " + case)
    base = f"/api/v1/projects/{project['id']}"
    payload = _pilot_turn(hip, mirror)
    payload["pilot_layout"].update(
        frame_study="fixed-frame-1217-v1", footprint_width_m=10.5, footprint_depth_m=11.0 if hip else 10.5)
    # A comparison is an explicit test-house request. The ordinary brief keeps the option off.
    payload["configuration"]["fields"].update({
        "catalog.hot_water_study": "compare",
        "catalog.water_closet_model": "SAN-PRODUCT-2531SC-WT-0",
    })
    if mirror:
        # Test answers for a lot without a public drain. The house gap is below the 6 m of the code on purpose.
        payload["configuration"]["fields"].update({
            "catalog.public_drain": "none", "catalog.percolation_min_per_25mm": 2, "catalog.groundwater_depth_m": 3.5,
            "catalog.soakaway_house_gap_m": 2})

    def renew_test_auth():
        # Each design or readback can span most of a token lifetime on slow runners.
        # Keep the same user, roles and shared headers used by project cleanup.
        token = create_access_token(user_id=str(auth_user["id"]), role_names=auth_user.get("role_names", []))
        auth_headers_fixture["Authorization"] = f"Bearer {token}"

    async def call(method, path, **kwargs):
        return await async_client.request(method, path, headers=auth_headers_fixture, **kwargs)

    async def rooms():
        response = await call("GET", base + "/rooms")
        assert response.status_code == 200, response.text
        return {r["room_code"]: r for r in response.json()["items"]}

    async def preview(spec_id, run_id, codes):
        request = {"swap": list(codes), "source_run_id": run_id}
        response = await call("POST", f"{base}/specs/{spec_id}/layout-preview", json=request)
        assert response.status_code == 200, response.text
        body = response.json()
        return body, {**request, **{key: body[key] for key in ("draft_id", "source_fingerprint")}}

    async def commit(source, run_id, codes, repeat=False):
        renew_test_auth()
        body, draft = await preview(source["id"], run_id, codes)
        assert body["status"] == "FEASIBLE", body["infeasibility_reasons"]
        path = f"{base}/specs/{source['id']}/layout-commit"
        if repeat:
            # Two people press save at the same moment. Exactly one revision may follow.
            answers = await asyncio.gather(*(call("POST", path, json=draft) for _ in range(2)))
            response, loser = sorted(answers, key=lambda r: r.status_code)
            # The late request either meets the work in progress or reads the finished revision.
            assert loser.status_code == 409 or [loser.json()[k] for k in ("spec_id", "design_run_id")] == [
                response.json()[k] for k in ("spec_id", "design_run_id")], loser.text
        else:
            response = await call("POST", path, json=draft)
        assert response.status_code == 201, response.text
        result = response.json()
        promotion = result["promotion"]
        # The in-process client also waits for background exports. On slow
        # workers this can outlive the token issued before the layout commit.
        renew_test_auth()
        if promotion["status"] != "held":
            checked = await call("GET", f"{base}/specs/{result['spec_id']}/layout-promotion")
            assert checked.status_code == 200, checked.text
            promotion = checked.json()
        if promotion["status"] != "promoted":
            import hashlib
            import json
            import os
            import re
            from pathlib import Path

            if os.getenv("GITHUB_ACTIONS") == "true" and os.getenv("RF05_VIEWER_EVIDENCE") == "1":
                directory = Path(pytestconfig.getoption("xmlpath")).resolve().parent
                # Persist only known diagnostics, fixture identifiers and signatures.
                markers = (
                    "A-12", "power", "lighting", "xyz", "preview", "Viewer pipes", "roof component",
                    "inventory", "Duplicate sheet", "sheet identity", "unresolved source", "newly fails",
                    "document batch", "not issued", "no CAD", "issued documents", "not compared",
                    "changed", "opens into", "clashes", "gap", "height", "wall", "door swing",
                    "light", "control path", "switch", "coordinates", "terminal", "route",
                    "measured", "conflict", "price", "circuit", "panel", "beam", "not pass",
                    "KeyError", "TypeError", "ValueError", "IntegrityError", "AttributeError",
                    "AssertionError", "RuntimeError", "MissingGreenlet", "StatementError",
                )

                def signature(finding):
                    from app.services.exports import DOCUMENT_GENERATORS

                    text = str(finding)
                    missing = [code for code in DOCUMENT_GENERATORS
                               if text in (f"{code} was not issued", f"missing export {code}")]
                    return {"hash": hashlib.sha256(text.encode()).hexdigest()[:12],
                            "missing_documents": missing,
                            "tags": [m for m in markers if m.lower() in text.lower()],
                            "items": re.findall(r"\b(?:SW-C-|VENT-|CW-|ST-|A[234]-|E1-)\d+(?:-\d+)?\b", text)}

                report = {
                    "case": case, "spec": result["spec_id"], "run": result["design_run_id"],
                    "status": promotion["status"], "gate_status": promotion.get("gate_status"),
                    "gates": [{"code": row["code"], "status": row["status"],
                               "findings": [signature(p) for p in row["problems"]]} for row in promotion["gates"]],
                }
                stem = f"held-{case}-{source['version']}"
                (directory / f"{stem}.json").write_text(json.dumps(report), encoding="utf8")
                if result.get("design_run_id") and promotion["status"] == "held":
                    from app.services.package_bundles import _load_export_map

                    issued = await _load_export_map(test_session, UUID(result["design_run_id"]))
                    for code, ext in (("A-12", "pdf"), ("FLR-PLAN-DXF", "zip"), ("FLR-PLAN-PDF", "pdf")):
                        if code in issued:
                            (directory / f"draft-{case}-{source['version']}-{code}.{ext}").write_bytes(
                                bytes(issued[code].content))
        assert result["run_status"] == "completed", result
        assert result["promotion"]["status"] != "held", result["promotion"]
        assert promotion["status"] == "promoted", promotion
        assert result["version"] == source["version"] + 1 and result["source_spec_id"] == source["id"]
        saved = (await call("GET", f"{base}/specs/{result['spec_id']}")).json()
        assert saved["is_latest"]
        approved = saved["spec_json"]["brief_configuration"]["approved_layout"]
        assert approved["source_run_id"] == run_id and approved["draft_id"] == draft["draft_id"]
        run = (await call("GET", f"/api/v1/design-runs/{result['design_run_id']}")).json()
        assert run["input_snapshot"]["brief_configuration"]["approved_layout"] == approved
        previous = (await call("GET", f"/api/v1/design-runs/{run_id}")).json()
        assert run["price_book_id"] == previous["price_book_id"]
        for key in ("preliminary_basis", "preliminary_price_origin", "auto_panel"):
            assert run["input_snapshot"].get(key) == previous["input_snapshot"].get(key)
        boq = await call("GET", f"/api/v1/design-runs/{run['id']}/boq")
        assert boq.status_code == 200, boq.text
        return body, draft, saved, run, boq.json()

    def axes(spec):
        floors = spec["spec_json"]["brief_configuration"]["pilot_area_ledger"]["floors"]
        assert {f["circulation"] for f in floors} == {"complete"}
        return {r["code"]: r["axis_polygon_m"] for f in floors for r in f["rooms"]}

    def shell(run):
        """Every opening, column and roof plane in plan, without row or room IDs."""
        geometry = run["input_snapshot"]["architecture_geometry"]
        walls = {w["id"]: w for w in geometry["walls"]}
        openings = []
        for op in geometry["openings"]:
            wall = walls[op["wall_segment_id"]]
            values = [wall[k] for k in ("start_x_m", "start_y_m", "end_x_m", "end_y_m")]
            values += [op[k] for k in ("position_along_wall_m", "width_m", "height_m", "sill_height_m")]
            openings.append([op["opening_type"], str(op["opening_subtype"]),
                             str(op["swing_direction"]), str(op["swing_side"]),
                             *(None if v is None else round(float(v), 4) for v in values)])
        ancillary = geometry["ancillary_geometry"]
        columns = [[round(float(c[k]), 4) for k in ("x_m", "y_m")] for c in ancillary["columns_v2"]]
        roof = [[p["plane_label"], *(round(float(p[k]), 4) for k in (
            "slope_deg", "ridge_elevation_m", "eave_elevation_m"))] for p in ancillary["roof_planes"]]
        assert openings and columns and roof
        return sorted(openings, key=str), sorted(columns), sorted(roof)

    delivery = BriefDelivery(case, project["id"], pytestconfig)
    request.addfinalizer(delivery.report)
    with delivery.stage("Brief"):
        response = await call("POST", f"/api/v1/brief/projects/{project['id']}/turns", json=payload)
        assert response.status_code == 201, response.text
        assert response.json()["spec_generated"], response.json()["unresolved"]
        first_id = response.json()["spec_id"]
        response = await call("GET", f"{base}/specs/{first_id}")
        assert response.status_code == 200, response.text
        first = response.json()
        delivery.brief(payload, first_id, first)
    with delivery.stage("Calculate and save Run"):
        await seed_standard_profiles(test_session)
        first_run, results, first_boq = await _run_design(async_client, auth_headers_fixture, project["id"], first_id)
        renew_test_auth()
        delivery.calculated(first_run, results, first_boq)

    # Direct row edits would leave walls, MEP and BOQ on the previous plan.
    before = await rooms()
    room = before[pair[0]]
    for denied in (
        await call("PATCH", f"{base}/rooms/{room['id']}", json={"width_m": 5}),
        await call("DELETE", f"{base}/rooms/{room['id']}"),
        await call("POST", base + "/rooms", json={
            "floor_id": room["floor_id"], "room_code": "X-01", "name": "X", "room_type": "bedroom"}),
    ):
        assert denied.status_code == 409, denied.text
        assert denied.json()["detail"]["code"] == "LAYOUT_EDIT_REQUIRES_REVISION"
    smuggled = await call("POST", f"{base}/specs/{first_id}/revise",
                          json={"edits": {"brief_configuration.approved_layout": {}}})
    assert smuggled.status_code == 409, smuggled.text

    # A pair that breaks a shared rule gives its reason and changes nothing.
    body, draft = await preview(first_id, first_run["id"], invalid)
    assert body["status"] == "INFEASIBLE" and "escalation_options" not in body
    assert any(reason in text for text in body["infeasibility_reasons"]), body["infeasibility_reasons"]
    refused = await call("POST", f"{base}/specs/{first_id}/layout-commit", json=draft)
    assert refused.status_code == 409 and refused.json()["detail"]["code"] == "LAYOUT_NOT_FEASIBLE", refused.text
    _, draft = await preview(first_id, first_run["id"], pair)
    wrong = await call("POST", f"{base}/specs/{first_id}/layout-commit",
                       json={**draft, "source_fingerprint": "0" * 64})
    assert wrong.status_code == 409 and wrong.json()["detail"]["code"] == "LAYOUT_DRAFT_MISMATCH", wrong.text
    assert await rooms() == before

    body, draft, second, second_run, second_boq = await commit(first, first_run["id"], pair, repeat=True)
    # The inner MUJI bay has borrowed light only. The reviewer must see that before accepting.
    for note in ("ไม่มีหน้าต่างออกสู่ภายนอก", "ประตูหน้าบ้านเปิดเข้าห้องนี้"):
        assert any(note in text for text in body["warnings"]) is not hip
    source_axes = axes(first)
    assert axes(second) == {
        **source_axes, pair[0]: source_axes[pair[1]], pair[1]: source_axes[pair[0]]}
    assert shell(second_run) == shell(first_run)
    assert {c: r["room_type"] for c, r in (await rooms()).items()} == {
        c: r["room_type"] for c, r in before.items()}
    # Sending the finished request again answers with the same revision and creates nothing.
    again = await call("POST", f"{base}/specs/{first_id}/layout-commit", json=draft)
    assert again.status_code == 201, again.text
    assert (again.json()["spec_id"], again.json()["design_run_id"]) == (second["id"], second_run["id"])
    stale = await call("POST", f"{base}/specs/{first_id}/layout-preview",
                       json={"swap": list(pair), "source_run_id": first_run["id"]})
    assert stale.status_code == 409, stale.text
    unpinned = await call("POST", f"{base}/specs/{second['id']}/layout-preview", json={})
    assert unpinned.status_code == 409, unpinned.text
    swapped = f"{family}swap-{hand}"
    after = await rooms()
    _, _, third, third_run, third_boq = await commit(second, second_run["id"], pair)
    # Every output of each version agrees, and the old versions still reproduce their own plans.
    def panel(results):
        source, = [r["output_data"]["service_panel_placement"] for r in results if r["discipline"] == "electrical"]
        # Both fixed pilots require a cabinet envelope bound to the same host and panel reference.
        height = (source.get("placement_review") or {}).get("mounting_center_above_floor_m")
        assert height is not None and source.get("mounting_height_m") == height
        assert source["placement_review"]["status"] == "plan_screened"
        assert not source["placement_review"]["obstacles"]
        assert source["mounting_height_status"] == ("needs_data" if height is None else "derived_preliminary")
        return [source.get(key) for key in ("x_m", "y_m", "wall_inward_normal_xy", "mounting_height_m")]

    ledgers = {}
    panels = {}
    for name, run, spec, listed in (
        (case, first_run, first, before), (swapped, second_run, second, after),
        (f"{family}back-{hand}", third_run, third, await rooms()),
    ):
        renew_test_auth()
        # After both swaps, read this run's persisted BOQ once for both independent
        # checks. Keep the earlier commit response and the later review request separate.
        boq = await _check_boq_table_prices(test_session, call, run, name, pytestconfig)
        ledgers[name] = await check_run_outputs(
            async_client, auth_headers_fixture, pytestconfig, test_session, project["id"], run, name, listed, pair,
            boq=boq, delivery=delivery if name == case else None)
        # The viewer photographs the same three runs that the outputs above were read from.
        canvas = await call("GET", f"{base}/canvas-data", params={"run_id": run["id"]})
        assert canvas.status_code == 200, canvas.text
        # Read after document generation, independently of the pre-export calculation.
        response = await call("GET", f"/api/v1/design-runs/{run['id']}/calc-results")
        assert response.status_code == 200, response.text[:300]
        results = response.json()
        await record_viewer_input(
            async_client, auth_headers_fixture, pytestconfig, project["id"], run["id"], spec["id"], name,
            canvas.json(), results)
        panels[run["id"]] = panel(results)
    assert not (failed := {name: failures(ledger) for name, ledger in ledgers.items() if failures(ledger)}), failed
    from tests.helpers.plan_versions import check_plan_versions

    await check_plan_versions(test_session, [run["id"] for run in (first_run, second_run, third_run)])

    assert panels[first_run["id"]] == panels[second_run["id"]] == panels[third_run["id"]]
    from app.services.structure_review import frame_changes, member_changes

    frames = [run["input_snapshot"]["architecture_geometry"] for run in (first_run, second_run, third_run)]
    assert frame_changes(frames[0], frames[1]) == []
    assert member_changes(frames[0], frames[2]) == []
    # A region chosen for the source run also prices and founds the swapped run.
    owner = UUID(project["owner_id"])
    ids = {"project_id": UUID(project["id"]), "spec_id": UUID(third["id"]), "user_id": owner}
    north = await create_design_run(test_session, **ids, region_code="north")
    child = await create_design_run(test_session, **ids, inherit_from_snapshot=north.input_snapshot)
    assert child.input_snapshot["preliminary_basis"] == north.input_snapshot["preliminary_basis"]
    assert child.input_snapshot["preliminary_basis"]["region"]["region_code"] == "north"
    assert axes(third) == source_axes and shell(third_run) == shell(first_run)
    assert third_boq["item_count"] == first_boq["item_count"]
    assert float(third_boq["grand_total_thb"]) == pytest.approx(float(first_boq["grand_total_thb"]), abs=0.01)
    from app.services.price_review import compare_prices

    changes = [compare_prices(first_boq["items"], boq["items"]) for boq in (second_boq, third_boq)]
    # One price book covers the three versions, so only quantities may move the total.
    assert [change["price_thb"] for change in changes] == [0, 0] and changes[1]["quantity_thb"] == 0
    assert len({first_run["id"], second_run["id"], third_run["id"]}) == 3
    for source in (first, second):
        kept = (await call("GET", f"{base}/specs/{source['id']}")).json()
        assert kept["spec_json"] == source["spec_json"] and not kept["is_latest"]
    for source in (first_run, second_run):
        assert (await call("GET", f"/api/v1/design-runs/{source['id']}")).json() == source


def _sourced_selections(snapshot, hip):
    """The project book has no panel or floor of these ratings. Check that each row names the designed item."""
    from app.services.calculators.boq_selection import FLOOR_DEFAULTS, floor_code

    use = {f"boq.floor_finish.{r['id']}": floor_code(r["room_type"]) for r in snapshot["architecture_geometry"]["rooms"]}
    rows = [r for r in snapshot["preliminary_boq_parameter_register"] if r["price_status"] == "UNPRICED"]
    panel, = [r for r in rows if r.get("kind") == "distribution_panel"]
    assert panel["required_rating"] == {"phase_count": 3 if hip else 1, "main_breaker_a": 40 if hip else 80}
    assert panel["unit"] == "set" and panel["quantity"] == 1 and panel["finding"]
    floors = [r for r in rows if r.get("kind") == "floor_finish"]
    refs = {f"boq.floor_finish.{room['id']}" for room in snapshot["architecture_geometry"]["rooms"]}
    assert refs and len(floors) == len(refs) and {r["quantity_evidence_id"] for r in floors} == refs
    for row in floors:
        assert row["catalog_code"] == FLOOR_DEFAULTS[use[row["quantity_evidence_id"]]]
        assert row["unit"] == "m2" and row["quantity"] > 0 and row["finding"]
    return refs | {panel["quantity_evidence_id"]}


@pytest.mark.asyncio
async def test_layout_source_queries_preserve_keys_and_scope(test_session, monkeypatch):
    """Exercise the PostgreSQL projections without generating another house."""
    from uuid import uuid4

    from sqlalchemy import literal, select
    from sqlalchemy.dialects.postgresql import JSONB
    from sqlalchemy.orm import aliased

    from app.api import specs
    from app.models.run_results import DesignRun

    run, project, spec, book, profile = (uuid4() for _ in range(5))
    ledger = {"source_spec_id": str(spec)}
    # A present null must remain distinct from a missing auto_panel.
    for basis in ({"preliminary_basis": {}, "preliminary_price_rows": None},
                  {"auto_panel": False, "preliminary_price_origin": "bundled", "preliminary_price_rows": []}):
        snapshot = {**basis, "brief_configuration": {"pilot_area_ledger": ledger}, "unrelated": "x" * 5000}
        values = select(
            literal(run).label("id"), literal(project).label("project_id"), literal(spec).label("spec_id"),
            literal(book).label("price_book_id"), literal(profile).label("standard_profile_id"),
            literal("completed").label("status"), literal(snapshot, type_=JSONB).label("input_snapshot"),
        ).subquery()
        monkeypatch.setattr(specs, "DesignRun", aliased(DesignRun, values, adapt_on_names=True))
        for query, expected in (
            (specs._layout_source, (run, "completed", ledger)),
            (specs._layout_inheritance, (book, profile, basis)),
        ):
            assert tuple((await test_session.execute(query(run, project, spec))).one()) == expected
            for other in ((uuid4(), project, spec), (run, uuid4(), spec), (run, project, uuid4())):
                assert (await test_session.execute(query(*other))).first() is None


@pytest.mark.asyncio
async def test_batch_metadata_rejects_superseded_documents(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from uuid import uuid4

    from app.services import package_bundles
    from tests.helpers.run_consistency import _batch_metadata

    run, key = uuid4(), uuid4()
    row = SimpleNamespace(id=key, export_metadata={"batch_id": "original"})
    monkeypatch.setattr(package_bundles, "_load_export_index", AsyncMock(return_value={"SLD": row}))
    db = SimpleNamespace(execute=AsyncMock(return_value=[row]))
    records = {"SLD": {"id": str(key), "batch_id": "original"}}
    assert await _batch_metadata(db, run, records) == {"SLD": row.export_metadata}
    statement = db.execute.call_args.args[0]
    assert "content" not in statement.selected_columns.keys()
    with pytest.raises(AssertionError):
        await _batch_metadata(db, run, {"SLD": {**records["SLD"], "id": str(uuid4())}})
    with pytest.raises(AssertionError):
        await _batch_metadata(db, run, {"SLD": {**records["SLD"], "batch_id": "other"}})
    db.execute.return_value = []
    with pytest.raises(AssertionError):
        await _batch_metadata(db, run, records)


async def _check_boq_table_prices(db, call, run, case, pytestconfig):
    """Check persisted rates, then quote the same measured work against an isolated Q2 table."""
    from copy import copy
    from decimal import Decimal, ROUND_HALF_UP

    from app.models.catalog import PriceBook
    from app.services.calculators.estimate_reference import preliminary_basis, resolve_preliminary_book
    from app.services.catalog_prices import catalog_price_query
    from app.services.exports import ExportService, _build_generator_input
    from app.services.generators.estimate_review import estimate_review
    from src.database.seeds.seed_catalog_price_v2 import seed_preliminary_price_book

    response = await call("GET", f"/api/v1/design-runs/{run['id']}/boq")
    assert response.status_code == 200, response.text[:600]
    result = response.json()
    billed = result["items"]
    budget = result["provisional_estimate"]
    if pytestconfig.getoption("xmlpath"):
        import json
        from pathlib import Path

        directory = Path(pytestconfig.getoption("xmlpath")).resolve().parent
        (directory / f"budget-{case}.json").write_text(json.dumps(budget, ensure_ascii=False), encoding="utf8")
    assert budget and budget == run["input_snapshot"]["boq_budget"]
    held = _sourced_selections(run["input_snapshot"], case.startswith("hip"))
    assert budget["payable"] is False and budget["status"] == "PROVISIONAL" and not budget["unmatched"]
    assert held.isdisjoint(row["price_snapshot"]["quantity_evidence_id"] for row in billed)
    assert not [r["ref"] for r in budget["scope_resolution"] if r["budget_state"] == "UNPRICED"]
    lines = {line["ref"]: line for line in budget["items"]}
    assert len(lines) == len(budget["items"])
    # The foundation decides which bar sizes are bought, so the sizes are named and the other rows are counted.
    steel = {ref.partition(".rebar.")[2] for ref, row in lines.items() if row["group"] == "measured" and ".rebar." in ref}
    assert {"SR24.9", "SD40.12", "SD40.16"} <= steel <= {"SR24.9", *(f"SD40.{size}" for size in (12, 16, 20, 25))}
    assert sum(row["group"] == "measured" for row in lines.values()) == (
        len(held) + (63 if case.startswith("hip") else 39) + len(steel))
    # Each fan row carries the shop price of the model that its circuit names.
    fans = [r for r in lines.values() if r["code"] == "ELEC-VENT-FAN"]
    assert sorted(r["quantity"] for r in fans) == ([2, 2] if case.startswith("hip") else [3])
    assert all(r["unit_price_thb"] == 2485 and r["vat_basis"] == "VAT_INCLUDED" for r in fans)
    assert all(lines[ref]["code"] and "ASSUMED" in lines[ref]["note"] for ref in held)
    # The door of Bathroom 1 in HIP is 800 mm wide and has its own shop price.
    assert [r["quantity"] for r in lines.values() if r["code"] == "WPC-DOOR-800x2000"] == [1] * case.startswith("hip")
    assert not set(lines).intersection(row["price_snapshot"]["quantity_evidence_id"] for row in billed)
    assert all(row["unit_price_thb"] > 0 and row["total_price_thb"] > 0 and row["source"]
               for row in lines.values())
    assert {"roof_waste", "pipe_support", "pipe_fitting", "tank.1"} <= lines.keys()
    # The entrance light and its own switch are one lamp and one switch row in every house.
    points = [r["code"] for r in lines.values() if r["group"] == "device"]
    assert len(points) == (118 if case.startswith("hip") else 63)
    assert points.count("ELEC-LED-12W") == (38 if case.startswith("hip") else 16)
    assert points.count("D2001") == (23 if case.startswith("hip") else 11)
    assert budget["project_subtotal_thb"] == result["grand_total_thb"]
    assert sum(Decimal(str(r["total_price_thb"])) for r in lines.values()) == Decimal(str(budget["subtotal_thb"]))
    assert billed
    stmt = catalog_price_query().where(PriceBook.id == UUID(run["price_book_id"]))
    prices = {str(rate.id): (entry, rate) for entry, rate, _ in (await db.execute(stmt)).all()}
    for line in billed:
        snap = line["price_snapshot"]
        sku, stored = prices[snap["price_book_item_id"]]
        assert str(sku.id) == snap["catalog_entry_id"] and snap["catalog_presentation"]["code"] == sku.code
        assert snap["price_book_id"] == run["price_book_id"]
        assert float(stored.unit_price) == line["unit_price_thb"]
        assert stored.source_meta["vat_basis"] == snap["source_meta"]["vat_basis"]
    price = await call("GET", "/api/v1/catalog/prices", params={"code": sku.code, "price_book_id": run["price_book_id"]})
    assert price.status_code == 200, price.text
    quoted, = price.json()
    assert quoted["price_book_item_id"] == str(stored.id) and quoted["unit_price_thb"] == float(stored.unit_price)

    # The pilot fixture normally has the project book only. Exercise a database quote
    # without changing the soil, panel, persisted snapshot or other tests' active books.
    loaded = await ExportService()._load_generation_data(db, UUID(run["id"]))
    frozen = _build_generator_input(*loaded)
    assert estimate_review(frozen)["boq_budget"] == budget
    data = copy(frozen)
    savepoint = await db.begin_nested()
    try:
        await seed_preliminary_price_book(db)
        ids = {}
        book, origin = await resolve_preliminary_book(db, use_bundled=False, row_ids=ids)
        assert origin == "database" and len(ids) == 45
        data.spec_json = dict(frozen.spec_json, preliminary_price_book=book, preliminary_price_origin=origin,
                              preliminary_price_rows=ids)
        data.spec_json.setdefault("preliminary_basis", preliminary_basis("central_bkk", "full_rcbo_din_rail"))
        with pytest.raises(ValueError, match="Inconsistent budget"):
            estimate_review(data)
        # A fresh comparison has no saved budget. Keep the original export intact.
        del data.spec_json["boq_budget"], data.spec_json["boq_budget_review_version"]
        quote = estimate_review(data)["preliminary_estimate"]["provisional"]
        assert frozen.spec_json["boq_budget"] == budget
        assert quote["region"] == "central_bkk" and quote["payable"] is False and quote["vat_basis"] == "VAT_EXCLUDED"
        stmt = catalog_price_query().where(PriceBook.id == UUID(book["id"]))
        rates = {str(rate.id): (entry, rate) for entry, rate, _ in (await db.execute(stmt)).all()}
        paid = {line["price_snapshot"]["quantity_evidence_id"] for line in billed}
        expected = {row["quantity_evidence_id"] for row in data.calc_results["boq"]["items"]
                    if row["kind"] in {"ceiling_finish", "rebar"}} - paid
        actual = [row["quantity_evidence_id"] for row in quote["items"]]
        if pytestconfig.getoption("xmlpath"):
            (directory / f"quote-{case}.json").write_text(json.dumps({
                "run": run["id"], "expected": sorted(expected), "actual": sorted(actual),
                "ceilings": [{key: row.get(key) for key in ("finish_id", "net_finish_area_m2", "drop_face_area_m2")}
                             for row in data.spec_json["preliminary_ceiling_parameter_register"]],
            }), encoding="utf8")
        assert expected and set(actual) == expected and len(actual) == len(expected)
        if case.startswith("hip"):
            from app.services.generators.estimate_review import _bound_ceiling_rate

            register = data.spec_json["preliminary_ceiling_parameter_register"]
            target = next(row for row in register if row.get("drop_face_area_m2"))
            ref = f"boq.ceiling.{target['finish_id']}"
            line, = [v for v in quote["items"] if v["quantity_evidence_id"] == ref]
            item, = [v for v in data.calc_results["boq"]["items"] if v["quantity_evidence_id"] == ref]
            assert line["quantity"] == item["quantity"] > round(target["net_finish_area_m2"], 3)
            altered = [{**row, "drop_face_area_m2": 0} if row is target else row for row in register]
            assert not _bound_ceiling_rate(item, {**data.spec_json, "preliminary_ceiling_parameter_register": altered},
                                           line["code"], book["sha256"])
        total = Decimal(0)
        for item in quote["items"]:
            entry, rate = rates[item["price_book_item_id"]]
            assert item["code"] == entry.code and item["unit"] == entry.unit
            assert Decimal(str(item["unit_price_thb"])) == rate.unit_price
            amount = (rate.unit_price * Decimal(str(item["quantity"]))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            assert amount == Decimal(str(item["total_price_thb"]))
            total += amount
        assert total == Decimal(str(quote["subtotal_thb"]))
    finally:
        await savepoint.rollback()
    return result
