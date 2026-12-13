"""Replay archived local cases. Run with PYTHONPATH including src/backend."""
import asyncio
from collections import Counter
import json
from pathlib import Path
import re
import sys
from types import SimpleNamespace

from app.services.bim_lapin.scene_compiler import compile_bim_3d_scene
from app.services.bim_lapin.ifc4_writer import render_ifc4_step
from app.services.calculators.orchestrator import calculate_house
from app.services.design_runs import _attach_calculation_evidence, _pending_electrical, _rating_mismatch
from app.services.generators.opening_detail_sheet_generator import _collect_opening_groups
from app.schemas.runtime_house_spec import RuntimeHouseSpec


def replay(path, catalog):
    case = json.loads(path.read_text(encoding="utf-8-sig"))
    g = case["architecture_geometry"]
    scene = compile_bim_3d_scene(design_run_id=g["design_run_id"], project_name="ตรวจภายใน",
                                 project_code="QA", spec_id=g["spec_id"], input_snapshot=case)
    step = render_ifc4_step(scene)
    groups = _collect_opening_groups(SimpleNamespace(dxf_composition=None, spec_json=case, rooms=case["rooms"]))
    dims = {r["code"]: (r["width_mm"], r["height_mm"]) for r in groups}
    assert all("HDF" not in r["spec_th"] for r in groups if r.get("is_bath"))
    expected = Counter({r["code"]: r["count"] for r in groups})
    fills = [o for o in scene["openings"] if o["opening_type"] in ("door", "window")]
    assert Counter(o["code"] for o in fills) == expected
    assert all(dims[o["code"]] == (round(o["width_m"]*1000), round(o["height_m"]*1000)) for o in fills)
    assert Counter(re.findall(r"IFC(?:WINDOW|DOOR)\('[^']+',#\d+,'([WD]\d+)'", step)) == expected
    spec = RuntimeHouseSpec.model_validate({k: v for k, v in case.items()
                                          if k in RuntimeHouseSpec.model_fields}).to_calculator_payload()
    for key in ("architecture_geometry", "residential_roof_design_inputs", "foundation_policy"):
        if key in case:
            spec[key] = case[key]
    for key in ("electrical_spatial_source", "sanitary_spatial_source"):
        spec[key] = case["mep_design_basis"][key]
    spec["openings"] = g["openings"]
    result = asyncio.run(calculate_house(spec))
    assert not result.errors, result.errors
    from app.services.electrical_placement_model import locate_main_panel
    from app.services.mep_geometry_enrichment import enrich_mep_calculations_with_geometry
    data = result.to_dict()
    # These are post-alignment snapshots. Replay the persisted geometry, then
    # require the independent structural evidence check to accept its volume.
    data["civil"]["foundation_concrete_volume_m3"] = case["derived_foundation_assumption"]["concrete_volume_m3"]
    if g.get("grade_beam_bearing_screen"):
        data["civil"]["grade_beam_bearing_screen"] = g["grade_beam_bearing_screen"]
    floors = {f["id"]: f["floor_number"] for f in g["floors"]}
    rooms = [dict(r, type=r["room_type"], floor_number=floors[r["floor_id"]],
                  width=r["width_m"], length=r["length_m"]) for r in g["rooms"]]
    electrical = data["electrical"]
    rules = case["mep_design_basis"]["effective_rules"]["electrical"]
    panel_id = str(electrical.get("panel_id") or electrical.get("panel") or rules["default_panel_id"])
    columns = (data["civil"].get("civil_v2") or {}).get("columns") or []
    panel = locate_main_panel(rooms=rooms, architecture=g, panel_id=panel_id,
                              column_coords=[(float(c["x_m"]), float(c["y_m"])) for c in columns
                                             if "x_m" in c and "y_m" in c])
    if panel:
        electrical["service_panel_placement"] = panel
    data = enrich_mep_calculations_with_geometry(data, rooms=rooms,
                    geom_data={"room_boundary_vertices": [SimpleNamespace(**v) for v in g["boundaries"]]})
    evidence = _attach_calculation_evidence(data, case)
    from app.services.mep_materializer import _room_payload, _sanitary_segment_geometry
    from app.services.generators.sanitary_route_model import build_sanitary_route_model
    from app.services.generators.base import GeneratorInput
    from uuid import UUID
    physical_rooms = [SimpleNamespace(**r, floor=SimpleNamespace(floor_number=r["floor_number"])) for r in rooms]
    payload = _room_payload(physical_rooms, [SimpleNamespace(**v) for v in g["boundaries"]])
    source = GeneratorInput(project_id=UUID(g["project_id"]), project_name="ทดสอบ",project_code="QA",
                            design_run_id=UUID(g["design_run_id"]), spec_version=1,
                            spec_json=case, rooms=payload, calc_results=evidence,
                            house_ledger=dict(architecture=dict(rooms=payload), electrical=evidence["electrical"],
                                              sanitary=evidence["sanitary"]))
    route = build_sanitary_route_model(source)
    assert len({s.segment_id for s in route.segments}) == len(route.segments)
    length_sources = Counter(_sanitary_segment_geometry(s)[2] for s in route.segments)
    items = evidence["boq"]["items"]
    actual = Counter()
    pending = []
    for row in items:
        if row["kind"] in ("window", "door"):
            tag = row["description"].split()[0]
            assert "%dx%d mm" % dims[tag] in row["description"]
            actual[tag] += row["quantity"]
        if row["kind"] in ("air_conditioner", "pump", "branch_breaker"):
            snap = {"catalog_presentation": {"data": catalog.get(row["catalog_code"], {})}}
            if row.get("pricing_hold") or _rating_mismatch(row, snap):
                pending.append(_pending_electrical(row, "รอยืนยันขนาดและราคา"))
    assert actual == expected, (actual, expected)
    counts = Counter(r["kind"] for r in pending)
    assert len({r["quantity_evidence_id"] for r in pending}) == len(pending)
    assert counts["branch_breaker"] == len(result.electrical["circuits"])
    assert not any("ELEC-MCB-" in r["catalog_code"] for r in items)
    assert all("RCBO" in r["description"] for r in pending if r["kind"] == "branch_breaker")
    return dict(house=path.parent.name[:2], openings=len(fills), routes=dict(length_sources), pending=dict(counts),
                bathroom_doors=sum(r["count"] for r in groups if r.get("is_bath")),
                circuits=len(result.electrical["circuits"]))


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    catalog = json.loads(Path(sys.argv[2]).read_text(encoding="utf8"))
    paths = sorted(folder.glob("T*/run-snapshot.json"))
    assert len(paths) == 6
    for path in paths:
        print(json.dumps(replay(path, catalog)), flush=True)
