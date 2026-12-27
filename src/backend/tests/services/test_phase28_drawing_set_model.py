"""Phase 28 drawing-set handoff and renderer-gate tests."""

from __future__ import annotations

import io
import hashlib
import json
import uuid
import zipfile
from copy import deepcopy
from dataclasses import asdict

import pytest

from app.services.generators.base import (
    DXFCompositionInput,
    DXFDeviceInput,
    DXFFixtureInput,
    DXFFloorInput,
    DXFRouteInput,
    DXFSectionLineInput,
    GeneratorInput,
)
from app.services.generators.drawing_set_model import (
    DrawingSetModelError,
    build_drawing_set_model,
)
from app.services.generators.cad_quality import verify_dxf_zip_quality
from app.services.generators.dxf_generator import DXFGenerator


@pytest.fixture(autouse=True)
def seed_roles() -> None:
    """Keep pure drawing-model tests independent from DB role seeding."""


def _room(
    room_id: uuid.UUID,
    *,
    name: str = "Living",
    x_mm: float = 0.0,
    width_mm: float = 4_000.0,
) -> dict[str, object]:
    return {
        "id": room_id,
        "name": name,
        "room_type": "living_room",
        "boundary_vertices": [
            (x_mm, 0.0),
            (x_mm + width_mm, 0.0),
            (x_mm + width_mm, 5_000.0),
            (x_mm, 5_000.0),
        ],
        "area_m2": width_mm * 5_000.0 / 1_000_000.0,
        "source_status": "preliminary",
        "source_ref": {
            "source_table": "bim.room_boundary_vertices",
            "source_id": str(room_id),
        },
    }


def _input(
    *,
    floor_numbers: tuple[int, ...] = (1,),
    rooms: list[dict[str, object]] | None = None,
    fixtures: list[DXFFixtureInput] | None = None,
) -> GeneratorInput:
    project_id = uuid.UUID("10000000-0000-0000-0000-000000000001")
    spec_id = uuid.UUID("20000000-0000-0000-0000-000000000001")
    run_id = uuid.UUID("30000000-0000-0000-0000-000000000001")
    export_id = uuid.UUID("40000000-0000-0000-0000-000000000001")
    source_rooms = rooms or [
        _room(uuid.UUID("50000000-0000-0000-0000-000000000001"))
    ]
    floors = [
        DXFFloorInput(
            floor_id=uuid.UUID(f"60000000-0000-0000-0000-{number:012d}"),
            floor_number=number,
            level_z_mm=float((number - 1) * 3_000),
            footprint=[(-500.0, -500.0), (9_000.0, -500.0), (9_000.0, 6_000.0), (-500.0, 6_000.0)],
            rooms=list(source_rooms),
            wall_segments=[],
            openings=[],
        )
        for number in floor_numbers
    ]
    return GeneratorInput(
        project_id=project_id,
        project_name="Phase 28 Drawing House",
        project_code="P28-DRAWING",
        spec_id=spec_id,
        design_run_id=run_id,
        export_id=export_id,
        spec_version=1,
        dxf_composition=DXFCompositionInput(
            building_id=project_id,
            profile="phase28-drawing-set-test",
            floor_count=len(floors),
            stair_shaft=None,
            riser_zones=[],
            source_status="preliminary",
            floors=floors,
            fixtures=list(fixtures or []),
        ),
    )


def test_model_hash_is_stable_for_equivalent_entity_order() -> None:
    room_a = _room(
        uuid.UUID("50000000-0000-0000-0000-000000000001"),
        name="Living",
    )
    room_b = _room(
        uuid.UUID("50000000-0000-0000-0000-000000000002"),
        name="Kitchen",
        x_mm=4_000.0,
    )
    first = build_drawing_set_model(_input(rooms=[room_a, room_b]))
    second = build_drawing_set_model(_input(rooms=[room_b, room_a]))

    assert first.model_hash == second.model_hash
    assert first.source_map == second.source_map
    assert first.validation.status == "PASS"
    assert first.source_map["entry_count"] == 3


def test_legacy_room_source_map_without_id_uses_serialized_floor_identity() -> None:
    source = _input(floor_numbers=(2, 1))
    for floor in source.dxf_composition.floors:
        floor.rooms = [{"name": f"Legacy room {floor.floor_number}",
                        "x": 0.0, "y": 0.0, "width_m": 4.0, "length_m": 5.0}]
    before = deepcopy(source.dxf_composition)
    model = build_drawing_set_model(source)
    assert source.dxf_composition == before
    rows = [row for row in model.source_map["entries"] if row["entity_type"] == "room"]
    assert [(row["entity_id"], row["source_path"]) for row in rows] == [
        ("floor-1-room-1", "dxf_composition.floors[0].rooms[0]"),
        ("floor-2-room-1", "dxf_composition.floors[1].rooms[0]"),
    ]
    for row in rows:
        floor_index = int(row["source_path"].split("[")[1].split("]")[0])
        assert model.composition["floors"][floor_index]["rooms"][0]["name"] == (
            f"Legacy room {floor_index + 1}"
        )


def test_geometry_change_changes_semantic_hash() -> None:
    baseline = build_drawing_set_model(_input())
    changed_room = _room(
        uuid.UUID("50000000-0000-0000-0000-000000000001"),
        width_mm=4_500.0,
    )
    changed = build_drawing_set_model(_input(rooms=[changed_room]))

    assert baseline.model_hash != changed.model_hash


def _stair_input() -> GeneratorInput:
    data = _input(floor_numbers=(1, 2))
    composition = data.dxf_composition
    assert composition is not None
    composition.floors[1].rooms = [_room(uuid.uuid4(), name="Bedroom")]
    for floor in composition.floors:
        corners = floor.footprint
        floor.wall_segments = [{
            "id": str(uuid.uuid4()), "floor_id": str(floor.floor_id), "segment_order": index,
            "start_x_mm": start[0], "start_y_mm": start[1],
            "end_x_mm": end[0], "end_y_mm": end[1],
            "thickness_mm": 150.0, "height_mm": 2800.0, "is_exterior": True,
            "source_status": "preliminary",
        } for index, (start, end) in enumerate(zip(corners, [*corners[1:], corners[0]], strict=True), 1)]
    composition.stair_shafts = [{
        "id": str(uuid.uuid4()), "shaft_label": "ST-01",
        "floor_id": str(composition.floors[0].floor_id),
        "bottom_floor_number": 1, "top_floor_number": 2,
        "x_mm": 5000.0, "y_mm": 1000.0, "width_mm": 2400.0, "length_mm": 3600.0,
        "properties": {}, "source_status": "preliminary",
        "source_ref": {"source_table": "bim.stair_shafts"},
    }]
    composition.stair_shafts[0]["source_ref"]["source_id"] = composition.stair_shafts[0]["id"]
    return data


def test_stair_source_is_hashed_traced_and_legacy_transport_is_equivalent() -> None:
    data = _stair_input()
    first = build_drawing_set_model(data)
    composition = data.dxf_composition
    assert composition is not None
    source = composition.stair_shafts[0]
    assert first.validation.counts["stair_shafts"] == 1
    entries = [entry for entry in first.source_map["entries"] if entry["entity_type"] == "stair_shaft"]
    assert len(entries) == 1
    assert entries[0]["entity_id"] == source["id"]
    assert entries[0]["source_ref"]["source_id"] == source["id"]
    assert entries[0]["source_path"] == "dxf_composition.stair_shafts[0]"
    assert "stair_flight_source_gap" in {warning.code for warning in first.validation.warnings}
    assert first.source_status == "needs_data", "a shaft rectangle is not a complete stair design"

    legacy = deepcopy(data)
    legacy.dxf_composition.stair_shaft = deepcopy(source)
    legacy.dxf_composition.stair_shafts = []
    assert build_drawing_set_model(legacy).model_hash == first.model_hash
    composition.stair_shafts[0]["width_mm"] += 100
    assert build_drawing_set_model(data).model_hash != first.model_hash


@pytest.mark.parametrize("field,value,code", [
    ("width_mm", 0, "invalid_stair_geometry"),
    ("length_mm", float("nan"), "invalid_stair_geometry"),
    ("x_mm", True, "invalid_stair_geometry"),
    ("top_floor_number", 1, "invalid_stair_floor_range"),
    ("top_floor_number", 3, "invalid_stair_floor_range"),
    ("bottom_floor_number", 1.5, "invalid_stair_floor_range"),
    ("floor_id", "other-floor", "stair_floor_identity_mismatch"),
    ("shaft_label", "", "missing_stair_label"),
    ("x_mm", 8500, "stair_outside_floor_footprint"),
])
def test_stair_model_rejects_invalid_geometry_and_floor_binding(field, value, code) -> None:
    data = _stair_input()
    data.dxf_composition.stair_shafts[0][field] = value
    with pytest.raises(DrawingSetModelError, match=code):
        build_drawing_set_model(data)


@pytest.mark.parametrize("mutation,code", [
    ("source_id", "stair_source_identity_mismatch"),
    ("spec_id", "stair_source_spec_mismatch"),
    ("duplicate", "duplicate_stair_id"),
    ("legacy", "stair_legacy_mismatch"),
])
def test_stair_model_rejects_ambiguous_or_wrong_source(mutation, code) -> None:
    data = _stair_input()
    composition = data.dxf_composition
    source = composition.stair_shafts[0]
    if mutation == "source_id":
        source["source_ref"]["source_id"] = "other-stair"
    elif mutation == "spec_id":
        source["source_ref"]["source_spec_id"] = str(uuid.uuid4())
    elif mutation == "duplicate":
        composition.stair_shafts.append(deepcopy(source))
    else:
        composition.stair_shaft = deepcopy(source)
        composition.stair_shaft["width_mm"] += 100
    with pytest.raises(DrawingSetModelError, match=code):
        build_drawing_set_model(data)


def test_stair_order_is_deterministic_and_empty_extension_preserves_legacy_hash() -> None:
    from app.services.generators.drawing_set_model import drawing_set_semantic_hash

    empty = _input()
    model = build_drawing_set_model(empty)
    old_composition = asdict(empty.dxf_composition)
    old_composition.pop("stair_shafts", None)
    # Use the pre-extension canonical payload, not an expected value from the new field.
    old_composition = json.loads(json.dumps(old_composition, default=str))
    assert "stair_shafts" not in model.composition
    assert drawing_set_semantic_hash(schema=model.schema, source_status=model.source_status,
                                    composition=old_composition) == model.model_hash
    data = _stair_input()
    second = deepcopy(data.dxf_composition.stair_shafts[0])
    second.update(id=str(uuid.uuid4()), shaft_label="ST-02", x_mm=100.0)
    second["source_ref"]["source_id"] = second["id"]
    data.dxf_composition.stair_shafts.append(second)
    first = build_drawing_set_model(data)
    data.dxf_composition.stair_shafts.reverse()
    repeated = build_drawing_set_model(data)
    assert first.model_hash == repeated.model_hash
    assert first.source_map == repeated.source_map


def test_stair_order_accepts_valid_numeric_transport_without_mixed_type_crash() -> None:
    data = _stair_input()
    composition = data.dxf_composition
    second = deepcopy(composition.stair_shafts[0])
    second.update(id=str(uuid.uuid4()), shaft_label="ST-02", x_mm="100.0",
                  bottom_floor_number="1", top_floor_number="2")
    second["source_ref"]["source_id"] = second["id"]
    composition.stair_shafts.append(second)
    first = build_drawing_set_model(data)
    composition.stair_shafts.reverse()
    repeated = build_drawing_set_model(data)
    assert repeated.model_hash == first.model_hash
    assert repeated.source_map == first.source_map
    assert [row["shaft_label"] for row in first.composition["stair_shafts"]] == ["ST-01", "ST-02"]
    assert composition.stair_shafts[0]["x_mm"] == "100.0", "sorting must not rewrite source values"


def test_stair_extreme_integer_reports_source_path_instead_of_overflow() -> None:
    data = _stair_input()
    data.dxf_composition.stair_shafts[0]["width_mm"] = 10 ** 400
    with pytest.raises(DrawingSetModelError, match=r"invalid_stair_geometry at dxf_composition.stair_shafts\[0\]"):
        build_drawing_set_model(data)


def test_source_map_paths_resolve_exact_serialized_instances_for_every_collection() -> None:
    data = _stair_input()
    composition = data.dxf_composition
    floor = composition.floors[0]
    room_id = str(floor.rooms[0]["id"])
    floor.openings = [{
        "id": str(uuid.uuid4()), "host_wall_segment_id": wall["id"],
        "opening_type": "window", "position_along_wall_mm": 200,
        "width_mm": 600, "height_mm": 1200, "source_status": "preliminary",
    } for wall in floor.wall_segments[:2]]
    for number in (2, 1):
        composition.devices.append(DXFDeviceInput(
            id=uuid.uuid4(), device_type="lighting_outlet", mounting="ceiling",
            x_mm=number * 1000, y_mm=2000, circuit_id=f"C-{number:02d}", load_va=100,
        ))
        composition.fixtures.append(DXFFixtureInput(
            id=uuid.uuid4(), fixture_id=f"FX-{number:02d}", fixture_type="toilet",
            x_mm=number * 1000, y_mm=1500, floor_number=1, room_id=room_id,
            source_status="preliminary",
        ))
        composition.routes.append(DXFRouteInput(
            route_id=uuid.uuid4(), source_route_id=f"R-{number:02d}", route_type="cold_water",
            diameter_mm=20, slope_percent=None, floor_number=1, source_status="preliminary",
            fixture_id=f"FX-{number:02d}",
            vertices=[{"x_mm": 0, "y_mm": number * 1000},
                      {"x_mm": 1000, "y_mm": number * 1000}],
        ))
        composition.section_lines.append(DXFSectionLineInput(
            section_id=f"S-{number:02d}", start_x_mm=0, start_y_mm=number * 1000,
            end_x_mm=8000, end_y_mm=number * 1000, view_direction="looking_north",
            source_status="preliminary",
        ))
    first = build_drawing_set_model(data)
    composition.floors.reverse()
    for source_floor in composition.floors:
        source_floor.wall_segments.reverse()
        source_floor.openings.reverse()
    for rows in (composition.devices, composition.fixtures, composition.routes, composition.section_lines):
        rows.reverse()
    repeated = build_drawing_set_model(data)
    assert first.model_hash == repeated.model_hash
    assert first.source_map == repeated.source_map

    expected = {}
    for index, serialized_floor in enumerate(first.composition["floors"]):
        prefix = f"dxf_composition.floors[{index}]"
        expected[prefix] = ("floor", serialized_floor["floor_id"])
        for collection, kind in (("rooms", "room"), ("wall_segments", "wall"), ("openings", "opening")):
            for row_index, row in enumerate(serialized_floor[collection]):
                expected[f"{prefix}.{collection}[{row_index}]"] = (kind, row["id"])
    for collection, kind, id_key in (
        ("devices", "electrical_device", "id"), ("fixtures", "sanitary_fixture", "fixture_id"),
        ("routes", "sanitary_route", "source_route_id"), ("section_lines", "section_line", "section_id"),
        ("stair_shafts", "stair_shaft", "id"),
    ):
        for index, row in enumerate(first.composition[collection]):
            expected[f"dxf_composition.{collection}[{index}]"] = (kind, row[id_key])
    actual = {row["source_path"]: (row["entity_type"], row["entity_id"]) for row in first.source_map["entries"]}
    assert actual == expected
    assert len(actual) == first.source_map["entry_count"]


def test_stair_shaft_cannot_bridge_a_concave_facade_notch() -> None:
    data = _stair_input()
    data.dxf_composition.floors[1].footprint = [
        (-500, -500), (9000, -500), (9000, 6000), (6500, 6000),
        (6500, 3000), (6000, 3000), (6000, 6000), (-500, 6000),
    ]
    with pytest.raises(DrawingSetModelError, match="stair_outside_floor_footprint"):
        build_drawing_set_model(data)


def _surface_stair_input(rotation: int = 0) -> GeneratorInput:
    from app.services.calculators.stair_geometry import solve_u_stair

    data = _stair_input()
    source = data.dxf_composition.stair_shafts[0]
    geometry = solve_u_stair(bottom_level_mm=0, top_level_mm=3000,
                             origin_x_mm=4500, origin_y_mm=500, rotation_deg=rotation)
    envelope = geometry["reservation_mm"]
    source.update(x_mm=envelope["x"], y_mm=envelope["y"],
                  width_mm=envelope["width"], length_mm=envelope["length"],
                  properties={"stair_geometry": geometry})
    return data


def _section_stair_input() -> GeneratorInput:
    data = _surface_stair_input()
    for floor in data.dxf_composition.floors:
        floor.slab_thickness_mm = 150
    data.dxf_composition.section_lines = [
        DXFSectionLineInput(section_id="A-A", start_x_mm=5000, start_y_mm=-500,
            end_x_mm=5000, end_y_mm=6000, view_direction="EAST", source_status="derived_preliminary",
            source_ref={"source_table": "bim.section_lines", "source_id": "A-A"}),
        DXFSectionLineInput(section_id="B-B", start_x_mm=-500, start_y_mm=2500,
            end_x_mm=9000, end_y_mm=2500, view_direction="NORTH", source_status="derived_preliminary",
            source_ref={"source_table": "bim.section_lines", "source_id": "B-B"}),
    ]
    return data


@pytest.mark.asyncio
async def test_stair_sections_survive_production_zip_and_rehashed_live_gate_mutations():
    import ezdxf
    from app.services.generators.cad_truth_gate import verify_cad_package_truth

    data = _section_stair_input()
    result = await DXFGenerator().generate(data)
    good = verify_cad_package_truth(result.content)
    selected = [r for r in good["checks"] if ":section_stair_surface_projection" in r["check"]]
    assert selected and all(r["pass"] for r in selected), selected
    slab_checks = [r for r in good["checks"] if ":section_slab_projection:" in r["check"]]
    assert len(slab_checks) == 2 and all(r["pass"] for r in slab_checks), slab_checks
    with zipfile.ZipFile(io.BytesIO(result.content)) as bundle:
        original = bundle.read("A-ARCH.dxf")
        for mutation in ("missing", "wrong_level", "white", "filled_void"):
            doc = ezdxf.read(io.StringIO(original.decode()))
            def tagged(entity, marker):
                return entity.has_xdata("SCAFFOLD") and (1000, marker) in entity.get_xdata("SCAFFOLD")
            if mutation == "filled_void":
                slab = next(e for e in doc.modelspace() if tagged(e, "SECTION_SLAB")
                            and tagged(e, "section_id=A-A") and tagged(e, "span_index=0")
                            and tagged(e, f"floor_id={data.dxf_composition.floors[1].floor_id}"))
                points = list(slab.get_points("xy"))
                slab.set_points([(points[0][0], points[0][1]), (points[1][0]+1000, points[1][1]),
                                 (points[2][0]+1000, points[2][1]), (points[3][0], points[3][1])])
            else:
                row = next(e for e in doc.modelspace() if tagged(e, "SECTION_STAIR_SURFACE") and tagged(e, "surface_id=R-001"))
                if mutation == "missing":
                    doc.modelspace().delete_entity(row)
                elif mutation == "wrong_level":
                    row.dxf.start = (row.dxf.start.x, row.dxf.start.y+100, 0)
                else:
                    row.dxf.true_color = 0xFFFFFF
            stream = io.StringIO()
            doc.write(stream)
            replacement = stream.getvalue().encode()
            manifest = json.loads(bundle.read("manifest.json"))
            entry = next(r for r in manifest["cad_package_contract"]["discipline_files"] if r["file_name"] == "A-ARCH.dxf")
            entry["sha256"] = hashlib.sha256(replacement).hexdigest()
            output = io.BytesIO()
            with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
                for name in bundle.namelist():
                    archive.writestr(name, replacement if name == "A-ARCH.dxf" else
                                     json.dumps(manifest).encode() if name == "manifest.json" else bundle.read(name))
            bad = verify_cad_package_truth(output.getvalue())
            predicate = ":section_slab_projection:" if mutation == "filled_void" else ":section_stair_surface_projection"
            assert any(predicate in r["check"] and not r["pass"] for r in bad["checks"]), (mutation, bad)


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_actual_stair_surfaces_are_valid_but_not_coordination_approval(rotation) -> None:
    model = build_drawing_set_model(_surface_stair_input(rotation))
    assert model.source_status == "needs_data"
    codes = {row.code for row in model.validation.warnings}
    assert "stair_coordination_source_gap" in codes
    assert "stair_flight_source_gap" not in codes


@pytest.mark.parametrize("mutation,path", [
    ("hash", "checksum"), ("riser", "risers[2]"), ("tread", "treads[2]"),
    ("nosing", "nosing"), ("landing", "landings[1]"),
    ("delete", "missing/extra"), ("ffl", "source floors"),
    ("envelope", "envelope"), ("index", "step index"), ("nan", "non-finite"),
    ("travel", "travel_path_mm"),
    ("void_duplicate", "upper_void_vertices_mm"),
    ("void_order", "upper_void_vertices_mm"),
    ("void_notch", "upper_void_vertices_mm"),
])
def test_rehashed_stair_surface_mutations_fail_before_bytes(mutation, path) -> None:
    data = _surface_stair_input()
    shaft = data.dxf_composition.stair_shafts[0]
    geometry = shaft["properties"]["stair_geometry"]
    if mutation == "riser":
        geometry["flights"][0]["risers"][2]["vertices_mm"][0][2] += 20
    elif mutation == "tread":
        for point in geometry["flights"][0]["treads"][2]["vertices_mm"]:
            point[1] += 10
    elif mutation == "nosing":
        geometry["flights"][0]["treads"][2]["nosing_mm"][0][0] += 50
    elif mutation == "landing":
        for point in geometry["landings"][1]["vertices_mm"]:
            point[2] += 10
    elif mutation == "delete":
        geometry["flights"][1]["treads"].pop()
    elif mutation == "ffl":
        data.dxf_composition.floors[1].level_z_mm += 25
    elif mutation == "envelope":
        shaft["width_mm"] -= 50
    elif mutation == "index":
        geometry["flights"][0]["risers"][0]["index"] = 2
    elif mutation == "nan":
        geometry["flights"][0]["risers"][0]["vertices_mm"][0][0] = float("nan")
    elif mutation == "travel":
        geometry["travel_path_mm"][2][0] += 50
    elif mutation == "void_duplicate":
        geometry["upper_void_vertices_mm"][1] = list(geometry["upper_void_vertices_mm"][0])
    elif mutation == "void_order":
        points = geometry["upper_void_vertices_mm"]
        points[1], points[4] = points[4], points[1]
    elif mutation == "void_notch":
        geometry["upper_void_vertices_mm"][2][1] += 50
    if mutation not in {"hash", "nan"}:
        body = {k: v for k, v in geometry.items() if k != "geometry_sha256"}
        geometry["geometry_sha256"] = hashlib.sha256(json.dumps(
            body, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
    elif mutation == "hash":
        geometry["geometry_sha256"] = "0" * 64
    with pytest.raises(DrawingSetModelError) as exc:
        build_drawing_set_model(data)
    assert "invalid_stair_surface_source" in str(exc.value)
    assert path in str(exc.value)


@pytest.mark.asyncio
async def test_source_stair_steps_survive_real_zip_and_discipline_projection(tmp_path) -> None:
    import ezdxf

    data = _surface_stair_input()
    result = await DXFGenerator().generate(data)
    (tmp_path / "stair-plan-local-fixture.zip").write_bytes(result.content)
    source = data.dxf_composition.stair_shafts[0]["properties"]["stair_geometry"]

    def tags(entity):
        return [str(t.value) for t in entity.get_xdata("SCAFFOLD") if t.code == 1000] if entity.has_xdata("SCAFFOLD") else []

    with zipfile.ZipFile(io.BytesIO(result.content)) as bundle:
        for number, direction in ((1, "UP"), (2, "DN")):
            doc = ezdxf.read(io.StringIO(bundle.read(f"dxf/floor-{number}.dxf").decode("utf-8")))
            stair_ink = [e for e in doc.modelspace() if "entity_type=stair_plan" in tags(e)]
            assert stair_ink, "actual generated floor, not a renderer mock"
            texts = [e for e in stair_ink if e.dxftype() == "TEXT"]
            assert [e.dxf.text for e in texts] == [direction]
            assert texts[0].dxf.height >= 125, "minimum 2.5mm at 1:50"
            assert all(e.dxf.layer.startswith("A-STAIR") for e in stair_ink)
            for flight in source["flights"]:
                for riser in flight["risers"]:
                    edges = [e for e in stair_ink if f"surface_id={riser['id']}" in tags(e) and e.dxftype() == "LINE"]
                    assert len(edges) == 1, riser["id"]
                    expected = {(round(p[0], 5), round(p[1], 5)) for p in riser["vertices_mm"]}
                    actual = {(round(p.x, 5), round(p.y, 5)) for p in (edges[0].dxf.start, edges[0].dxf.end)}
                    assert actual == expected, f"wrong actual target/width for {riser['id']}"
            # 1000mm clear width remains 1000mm, not multiplied by plot scale.
            assert (stair_ink[0].doc.header["$INSUNITS"]) == 4
        doc = ezdxf.read(io.StringIO(bundle.read("A-ARCH.dxf").decode("utf-8")))
        for dimension in doc.modelspace().query("DIMENSION"):
            assert dimension.dxf.get("geometry"), "imported dimensions must carry their own editable graphics"
            text = [e.dxf.text for e in doc.blocks[dimension.dxf.geometry] if e.dxftype() in {"MTEXT", "TEXT"}]
            assert text and any(any(c.isdigit() for c in value) for value in text), text
            assert doc.dimstyles.get(dimension.dxf.dimstyle).dxf.dimtxsty == "Standard"
            if "dim_id=room-1-length" in tags(dimension):
                assert not -300 < dimension.dxf.defpoint.x < 4300, "numerical ink must clear the exterior wall"
            if "dim_id=floor-1-overall-width" in tags(dimension):
                assert dimension.dxf.defpoint.y >= 6900, "overall band must clear grid bubbles"
        for floor_number in (1, 2):
            projected = [e for e in doc.modelspace() if "entity_type=stair_plan" in tags(e)
                         and f"floor_number={floor_number}" in tags(e)]
            assert projected
            assert {f"surface_id=R-{n:03d}" for n in range(1, 18)} <= {t for e in projected for t in tags(e)}
        assert not doc.audit().has_errors
        report = verify_dxf_zip_quality(result.content)
        check = next(row for row in report["checks"] if row["check"] == "stair_visible_source_parity")
        assert check["pass"], check
        dimension_checks = [row for row in report["checks"] if row["check"] == "dimension_cached_numerical_ink"]
        assert len(dimension_checks) == 3 and all(row["pass"] for row in dimension_checks), dimension_checks
        for mutation in ("missing_block", "wrong_number", "small", "missing_dimension", "duplicate", "frozen"):
            changed = ezdxf.read(io.StringIO(bundle.read("A-ARCH.dxf").decode()))
            dimension = next(iter(changed.modelspace().query("DIMENSION")))
            if mutation == "missing_block":
                dimension.dxf.discard("geometry")
            elif mutation == "missing_dimension":
                changed.modelspace().delete_entity(dimension)
            elif mutation == "duplicate":
                changed.modelspace().add_entity(dimension.copy())
            elif mutation == "frozen":
                viewport = next(v for v in changed.layout("A-201").query("VIEWPORT") if int(v.dxf.id) > 1)
                viewport.frozen_layers = [*viewport.frozen_layers, dimension.dxf.layer]
            else:
                text = next(e for e in changed.blocks[dimension.dxf.geometry] if e.dxftype() == "MTEXT")
                if mutation == "wrong_number":
                    text.text = "9999"
                else:
                    text.dxf.char_height = 50
            stream = io.StringIO()
            changed.write(stream)
            replacement = stream.getvalue().encode()
            manifest = json.loads(bundle.read("manifest.json"))
            manifest["cad_package_contract"]["discipline_files"][0]["sha256"] = hashlib.sha256(replacement).hexdigest()
            output = io.BytesIO()
            with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
                for name in bundle.namelist():
                    archive.writestr(name, replacement if name == "A-ARCH.dxf" else
                                     json.dumps(manifest).encode() if name == "manifest.json" else bundle.read(name))
            bad = verify_dxf_zip_quality(output.getvalue())
            ink_check = next(c for c in bad["checks"] if c["check"] == "dimension_cached_numerical_ink"
                             and c.get("file") == "A-ARCH.dxf")
            assert not ink_check["pass"], (mutation, ink_check)

        from app.services.generators.stair_plan_proof import check_stair_plan_ink

        # Rehash real delivered members: the shared live entry point must reject
        # bad ink for the actual sheet, not merely report a ZIP checksum error.
        for mutation, expected in (("middle", "travel arrow"), ("head", "arrowhead"), ("void", "VOID-RESERVATION")):
            changed = ezdxf.read(io.StringIO(bundle.read("A-ARCH.dxf").decode()))
            ink = [e for e in changed.modelspace() if "entity_type=stair_plan" in tags(e)
                   and "cad_sheet_id=A-202" in tags(e)]
            if mutation == "middle":
                arrow = next(e for e in ink if "stair_role=travel_arrow" in tags(e))
                points = list(arrow.get_points("xy"))
                points[1] = (points[1][0] + 100, points[1][1])
                arrow.set_points(points, format="xy")
            else:
                entity = next(e for e in ink if ("stair_role=arrowhead" in tags(e) if mutation == "head" else
                    e.dxftype() == "LINE" and [t for t in tags(e) if t.startswith("surface_id=")] == ["surface_id=VOID-RESERVATION"]))
                changed.modelspace().delete_entity(entity)
            stream = io.StringIO()
            changed.write(stream)
            replacement = stream.getvalue().encode()
            manifest = json.loads(bundle.read("manifest.json"))
            manifest["cad_package_contract"]["discipline_files"][0]["sha256"] = hashlib.sha256(replacement).hexdigest()
            output = io.BytesIO()
            with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
                for name in bundle.namelist():
                    archive.writestr(name, replacement if name == "A-ARCH.dxf" else
                                     json.dumps(manifest).encode() if name == "manifest.json" else bundle.read(name))
            bad = verify_dxf_zip_quality(output.getvalue())
            check = next(c for c in bad["checks"] if c["check"] == "stair_visible_source_parity")
            assert not check["pass"] and expected in str(check) and "A-202" in str(check), (mutation, check)

        def oracle(document):
            return check_stair_plan_ink(document, data.dxf_composition.stair_shafts,
                                        floor_number=1, scale=50)

        original = bundle.read("dxf/floor-1.dxf").decode("utf-8")
        for mutation in ("missing", "move", "small", "wrong_name", "hidden", "reverse"):
            changed = ezdxf.read(io.StringIO(original))
            ink = [e for e in changed.modelspace() if "entity_type=stair_plan" in tags(e)]
            step = next(e for e in ink if "surface_id=R-003" in tags(e))
            label = next(e for e in ink if "stair_role=direction_label" in tags(e))
            if mutation == "missing":
                changed.modelspace().delete_entity(step)
            elif mutation == "move":
                step.dxf.start = step.dxf.start + (25, 0, 0)
            elif mutation == "small":
                label.dxf.height = 50
            elif mutation == "wrong_name":
                label.dxf.text = "DN"
            elif mutation == "hidden":
                changed.layers.get(step.dxf.layer).off()
            elif mutation == "reverse":
                arrow = next(e for e in ink if "stair_role=travel_arrow" in tags(e))
                arrow.set_points(list(reversed(list(arrow.get_points("xy")))), format="xy")
            assert oracle(changed), f"oracle accepted actual delivered-ink mutation: {mutation}"


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_stair_plan_font_bounds_and_source_edges_at_cardinal_rotations(rotation) -> None:
    from app.services.generators.dxf_generator import CompositeAssembler
    from app.services.generators.stair_presentation import draw_stair_plan
    from app.services.generators.stair_plan_proof import check_stair_plan_ink

    source = _surface_stair_input(rotation).dxf_composition.stair_shafts[0]
    for floor in (1, 2):
        asm = CompositeAssembler()
        entities = draw_stair_plan(asm.msp, source, floor_number=floor,
                                   bottom_level_mm=0, top_level_mm=3000,
                                   drawing_scale=50, audit_tag="LOCAL_ONLY_STAIR_TEST")
        errors = check_stair_plan_ink(asm.doc, [source], floor_number=floor, scale=50)
        assert not errors, errors
        edges = [e for e in entities if e.dxftype() == "LINE" and "stair_role=surface_edge" in [
            str(t.value) for t in e.get_xdata("SCAFFOLD")]]
        keys = [tuple(sorted((tuple(e.dxf.start), tuple(e.dxf.end)))) for e in edges]
        assert len(keys) == len(set(keys)), "solid/overhead boundaries must not double-ink"


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
@pytest.mark.parametrize("mutation", ["arrow_middle", "arrowhead", "void_edge"])
def test_delivered_stair_path_and_void_corruption_is_not_accepted(rotation, mutation) -> None:
    from app.services.generators.dxf_generator import CompositeAssembler
    from app.services.generators.stair_presentation import draw_stair_plan
    from app.services.generators.stair_plan_proof import check_stair_plan_ink

    source = _surface_stair_input(rotation).dxf_composition.stair_shafts[0]
    asm = CompositeAssembler()
    entities = draw_stair_plan(asm.msp, source, floor_number=2,
                               bottom_level_mm=0, top_level_mm=3000,
                               drawing_scale=50, audit_tag="LOCAL_ONLY_STAIR_TEST")
    assert not check_stair_plan_ink(asm.doc, [source], floor_number=2, scale=50)

    def markers(entity):
        return [str(tag.value) for tag in entity.get_xdata("SCAFFOLD") if tag.code == 1000]

    if mutation == "arrow_middle":
        arrow = next(e for e in entities if "stair_role=travel_arrow" in markers(e))
        points = list(arrow.get_points("xy"))
        points[1] = (points[1][0] + 100, points[1][1])
        arrow.set_points(points, format="xy")
        expected = "travel arrow"
    elif mutation == "arrowhead":
        head = next(e for e in entities if "stair_role=arrowhead" in markers(e))
        asm.msp.delete_entity(head)
        expected = "arrowhead"
    else:
        edge = next(e for e in entities if e.dxftype() == "LINE"
                    and [t for t in markers(e) if t.startswith("surface_id=")] == ["surface_id=VOID-RESERVATION"])
        asm.msp.delete_entity(edge)
        expected = "VOID-RESERVATION"
    errors = check_stair_plan_ink(asm.doc, [source], floor_number=2, scale=50)
    assert any(expected in error for error in errors), (mutation, errors)


@pytest.mark.parametrize("rotation", (0, 90, 180, 270))
def test_actual_title_attributes_cannot_overlap_even_when_not_paper_callouts(rotation) -> None:
    import ezdxf
    from ezdxf import bbox
    from app.services.generators.cad_rendered_drafting_gate import _paper_callout_text_collisions
    from app.services.generators.dxf_generator import CompositeAssembler

    asm = CompositeAssembler()
    layout = asm.doc.layout("Layout1")
    block = layout.add_blockref("SCAFFOLD-TITLEBLOCK", (0, 0),
                               dxfattribs={"layer": "X-TBLK", "rotation": rotation})
    block.add_auto_attribs({"PROJECT_NAME": "LOCAL TEST - Stair Source Projection",
                           "SOURCE_STATUS": "PENDING ENGINEER INPUT", "SCALE": "1:50"})
    assert _paper_callout_text_collisions(layout)[0] == 0
    status = block.get_attrib("SOURCE_STATUS")
    project = block.get_attrib("PROJECT_NAME")
    assert status is not None and project is not None
    status.set_placement(project.dxf.insert)
    stream = io.StringIO()
    asm.doc.write(stream)
    readback = ezdxf.read(io.StringIO(stream.getvalue()))
    saved_layout = readback.layout("Layout1")
    saved_block, = saved_layout.query('INSERT[name=="SCAFFOLD-TITLEBLOCK"]')
    saved_status = saved_block.get_attrib("SOURCE_STATUS")
    saved_project = saved_block.get_attrib("PROJECT_NAME")
    assert saved_status is not None and saved_project is not None
    status_box, project_box = bbox.extents([saved_status]), bbox.extents([saved_project])
    assert status_box.has_data and project_box.has_data
    assert min(status_box.extmax.x, project_box.extmax.x) > max(status_box.extmin.x, project_box.extmin.x)
    assert min(status_box.extmax.y, project_box.extmax.y) > max(status_box.extmin.y, project_box.extmin.y)
    count, examples = _paper_callout_text_collisions(saved_layout)
    assert count > 0
    assert any("LOCAL TEST" in pair and "PENDING ENGINEER INPUT" in pair for pair in examples)


@pytest.mark.asyncio
async def test_stair_handoff_is_present_in_actual_zip_with_honest_printed_gap(tmp_path) -> None:
    import ezdxf

    data = _stair_input()
    result = await DXFGenerator().generate(data)
    (tmp_path / "stair-handoff-test.zip").write_bytes(result.content)
    with zipfile.ZipFile(io.BytesIO(result.content)) as bundle:
        manifest = json.loads(bundle.read("manifest.json"))
        proof = json.loads(bundle.read(manifest["drawing_set"]["proofs"]["model"]))
        assert proof["composition"]["stair_shafts"][0]["width_mm"] == 2400
        assert proof["source_status"] == "needs_data"
        source_rows = proof["source_map"]["entries"]
        assert any(row["entity_type"] == "stair_shaft" for row in source_rows)
        architecture_path = next(name for name in bundle.namelist() if name.endswith("A-ARCH.dxf"))
        document = ezdxf.read(io.StringIO(bundle.read(architecture_path).decode("utf-8")))
        printed = " ".join(entity.plain_text() if entity.dxftype() == "MTEXT" else entity.dxf.text
                           for entity in document.modelspace() if entity.dxftype() in {"TEXT", "MTEXT"})
        assert "ARCH STAIR DETAIL SOURCE GAP" in printed
        assert not any("GAPS: NONE DECLARED" in entity.plain_text().upper()
                       for entity in document.modelspace() if entity.dxftype() == "MTEXT")
        contract_path = next(name for name in bundle.namelist() if name.endswith("cad_package_contract.json"))
        contract = json.loads(bundle.read(contract_path))
        architecture = next(row for row in contract["files"] if row["discipline"] == "architecture")
        assert architecture["final_status"] == "NEEDS_ENGINEER_INPUT"
        affected = [sheet for sheet in architecture["sheets"] if sheet["model_kind"] == "floor_plan"]
        assert len(affected) == 2
        assert all("ARCH_STAIR_DETAIL_SOURCE_GAP" in sheet["gap_codes"] for sheet in affected)
        index = next(sheet for sheet in architecture["sheets"] if sheet["model_kind"] == "architecture_index")
        assert index["source_status"] == "needs_engineer_input"
        assert set(index["gap_codes"]) == {gap["code"] for gap in architecture["gaps"]}


def test_run_lineage_change_does_not_change_drawing_semantic_hash() -> None:
    baseline_input = _input()
    rerun_input = _input()
    rerun_input.design_run_id = uuid.UUID("30000000-0000-0000-0000-000000000099")
    rerun_input.export_id = uuid.UUID("40000000-0000-0000-0000-000000000099")

    baseline = build_drawing_set_model(baseline_input)
    rerun = build_drawing_set_model(rerun_input)

    assert baseline.lineage != rerun.lineage
    assert baseline.model_hash == rerun.model_hash


def test_device_persistence_id_does_not_change_drawing_semantic_hash() -> None:
    baseline_input = _input()
    rerun_input = _input()
    assert baseline_input.dxf_composition is not None
    assert rerun_input.dxf_composition is not None
    baseline_input.dxf_composition.devices = [
        DXFDeviceInput(
            id=uuid.UUID("a0000000-0000-0000-0000-000000000001"),
            device_type="air_conditioner",
            mounting="wall",
            x_mm=1_000.0,
            y_mm=2_000.0,
            circuit_id="C-01",
            load_va=1_800.0,
            source_ref={"source_id": "db-row-a", "source_table": "bim.devices"},
        )
    ]
    rerun_input.dxf_composition.devices = [
        DXFDeviceInput(
            id=uuid.UUID("a0000000-0000-0000-0000-000000000099"),
            device_type="air_conditioner",
            mounting="wall",
            x_mm=1_000.0,
            y_mm=2_000.0,
            circuit_id="C-01",
            load_va=1_800.0,
            source_ref={"source_id": "db-row-b", "source_table": "bim.devices"},
        )
    ]

    baseline = build_drawing_set_model(baseline_input)
    rerun = build_drawing_set_model(rerun_input)

    assert baseline.composition["devices"][0]["id"] != (
        rerun.composition["devices"][0]["id"]
    )
    assert baseline.model_hash == rerun.model_hash

    rerun_input.dxf_composition.devices[0].load_va = 2_400.0
    assert build_drawing_set_model(rerun_input).model_hash != baseline.model_hash


def test_repeated_circuit_devices_sort_by_semantic_placement_not_uuid() -> None:
    baseline_input = _input()
    rerun_input = _input()
    assert baseline_input.dxf_composition is not None
    assert rerun_input.dxf_composition is not None

    def device(device_id: str, room_id: str, x_mm: float) -> DXFDeviceInput:
        return DXFDeviceInput(
            id=uuid.UUID(device_id),
            device_type="lighting_outlet",
            mounting="ceiling",
            x_mm=x_mm,
            y_mm=2_000.0,
            circuit_id="C-01",
            room_id=room_id,
            load_va=100.0,
            source_ref={
                "source_id": device_id,
                "source_table": "bim.devices",
                "room_id": room_id,
            },
        )

    baseline_input.dxf_composition.devices = [
        device("a0000000-0000-0000-0000-000000000001", "ROOM-A", 1_000.0),
        device("a0000000-0000-0000-0000-000000000002", "ROOM-B", 3_000.0),
    ]
    rerun_input.dxf_composition.devices = [
        device("a0000000-0000-0000-0000-000000000099", "ROOM-B", 3_000.0),
        device("a0000000-0000-0000-0000-000000000098", "ROOM-A", 1_000.0),
    ]

    baseline = build_drawing_set_model(baseline_input)
    rerun = build_drawing_set_model(rerun_input)

    assert [row["room_id"] for row in baseline.composition["devices"]] == [
        "ROOM-A",
        "ROOM-B",
    ]
    assert [row["room_id"] for row in rerun.composition["devices"]] == [
        "ROOM-A",
        "ROOM-B",
    ]
    assert baseline.model_hash == rerun.model_hash


def test_fixture_row_ids_do_not_change_drawing_semantic_hash() -> None:
    baseline_input = _input()
    rerun_input = _input()
    assert baseline_input.dxf_composition is not None
    assert rerun_input.dxf_composition is not None

    baseline_input.dxf_composition.fixtures = [
        DXFFixtureInput(
            id=uuid.UUID("b0000000-0000-0000-0000-000000000001"),
            fixture_id="SAN-FX-01",
            fixture_type="toilet",
            x_mm=1_000.0,
            y_mm=1_500.0,
            plumbing_fixture_id="fixture-row-a",
            source_ref={"source_id": "placement-row-a"},
        )
    ]
    rerun_input.dxf_composition.fixtures = [
        DXFFixtureInput(
            id=uuid.UUID("b0000000-0000-0000-0000-000000000099"),
            fixture_id="SAN-FX-01",
            fixture_type="toilet",
            x_mm=1_000.0,
            y_mm=1_500.0,
            plumbing_fixture_id="fixture-row-b",
            source_ref={"source_id": "placement-row-b"},
        )
    ]

    baseline = build_drawing_set_model(baseline_input)
    rerun = build_drawing_set_model(rerun_input)

    assert baseline.composition["fixtures"][0]["plumbing_fixture_id"] != (
        rerun.composition["fixtures"][0]["plumbing_fixture_id"]
    )
    assert baseline.model_hash == rerun.model_hash


def test_non_contiguous_floors_fail_before_rendering() -> None:
    with pytest.raises(DrawingSetModelError, match="non_contiguous_floors"):
        build_drawing_set_model(_input(floor_numbers=(1, 3)))


def test_room_outside_floor_footprint_fails() -> None:
    outside = _room(
        uuid.UUID("50000000-0000-0000-0000-000000000001"),
        x_mm=8_500.0,
        width_mm=2_000.0,
    )
    with pytest.raises(
        DrawingSetModelError,
        match="room_outside_floor_footprint",
    ):
        build_drawing_set_model(_input(rooms=[outside]))


def test_opening_that_exceeds_host_wall_fails() -> None:
    input_data = _input()
    assert input_data.dxf_composition is not None
    room_id = input_data.dxf_composition.floors[0].rooms[0]["id"]
    wall_id = uuid.UUID("70000000-0000-0000-0000-000000000001")
    input_data.dxf_composition.floors[0].wall_segments = [
        {
            "id": wall_id,
            "room_id": room_id,
            "start_x_mm": 0.0,
            "start_y_mm": 0.0,
            "end_x_mm": 4_000.0,
            "end_y_mm": 0.0,
            "thickness_mm": 150.0,
            "height_mm": 2_800.0,
            "source_status": "preliminary",
        }
    ]
    input_data.dxf_composition.floors[0].openings = [
        {
            "id": uuid.UUID("80000000-0000-0000-0000-000000000001"),
            "room_id": room_id,
            "host_wall_segment_id": wall_id,
            "opening_type": "door",
            "width_mm": 1_000.0,
            "height_mm": 2_100.0,
            "position_along_wall_mm": 3_500.0,
            "source_status": "preliminary",
        }
    ]

    with pytest.raises(DrawingSetModelError, match="opening_exceeds_host_wall"):
        build_drawing_set_model(input_data)


def test_preliminary_orphan_fixture_is_visible_warning_not_fake_verified() -> None:
    fixture = DXFFixtureInput(
        id=uuid.UUID("90000000-0000-0000-0000-000000000001"),
        fixture_type="toilet",
        x_mm=1_000.0,
        y_mm=1_000.0,
        floor_number=1,
        room_id="missing-room",
        source_status="preliminary",
    )
    model = build_drawing_set_model(_input(fixtures=[fixture]))

    assert model.validation.status == "PASS_WITH_WARNINGS"
    assert "orphan_fixture" in {issue.code for issue in model.validation.warnings}
    assert model.source_status == "derived_preliminary"


def test_verified_orphan_fixture_fails_closed() -> None:
    fixture = DXFFixtureInput(
        id=uuid.UUID("90000000-0000-0000-0000-000000000001"),
        fixture_type="toilet",
        x_mm=1_000.0,
        y_mm=1_000.0,
        floor_number=1,
        room_id="missing-room",
        source_status="engineer_verified",
    )
    with pytest.raises(DrawingSetModelError, match="orphan_fixture"):
        build_drawing_set_model(_input(fixtures=[fixture]))


def test_fixture_coordinate_outside_referenced_room_fails_before_rendering() -> None:
    room_id = uuid.UUID("50000000-0000-0000-0000-000000000001")
    fixture = DXFFixtureInput(
        id=uuid.UUID("90000000-0000-0000-0000-000000000001"),
        fixture_id="SAN-FX-01",
        fixture_type="toilet",
        x_mm=6_000.0,
        y_mm=1_000.0,
        floor_number=1,
        room_id=str(room_id),
        source_status="derived_preliminary",
    )

    with pytest.raises(DrawingSetModelError, match="fixture_outside_room"):
        build_drawing_set_model(_input(rooms=[_room(room_id)], fixtures=[fixture]))


@pytest.mark.asyncio
async def test_dxf_package_contains_hashed_drawing_set_proofs() -> None:
    result = await DXFGenerator().generate(_input())

    with zipfile.ZipFile(io.BytesIO(result.content)) as bundle:
        manifest = json.loads(bundle.read("manifest.json"))
        drawing_set = manifest["drawing_set"]
        model = json.loads(bundle.read(drawing_set["proofs"]["model"]))
        validation = json.loads(bundle.read(drawing_set["proofs"]["validation"]))
        source_map = json.loads(bundle.read(drawing_set["proofs"]["source_map"]))

    assert drawing_set["model_hash"] == model["model_hash"]
    assert validation["status"] == "PASS"
    assert source_map["entry_count"] == len(source_map["entries"])
    assert result.metadata["drawing_set_model_hash"] == model["model_hash"]

    verdict = verify_dxf_zip_quality(result.content)
    drawing_checks = [
        check
        for check in verdict["checks"]
        if str(check.get("check", "")).startswith("drawing_set_")
    ]
    assert drawing_checks
    assert all(check["pass"] for check in drawing_checks)


@pytest.mark.asyncio
async def test_cad_oracle_rejects_semantically_tampered_drawing_model() -> None:
    generated = await DXFGenerator().generate(_input())
    with zipfile.ZipFile(io.BytesIO(generated.content)) as source:
        files = {name: source.read(name) for name in source.namelist()}

    manifest = json.loads(files["manifest.json"])
    model_path = manifest["drawing_set"]["proofs"]["model"]
    model = json.loads(files[model_path])
    model["composition"]["floors"][0]["rooms"][0]["area_m2"] = 999.0
    files[model_path] = json.dumps(
        model,
        indent=2,
        sort_keys=True,
    ).encode("utf-8")

    # Updating the outer file hash is not enough: the independent semantic
    # hash must still expose geometry tampering.
    manifest["drawing_set"]["proof_hashes"]["model"] = hashlib.sha256(
        files[model_path]
    ).hexdigest()
    files["manifest.json"] = json.dumps(
        manifest,
        indent=2,
        sort_keys=True,
    ).encode("utf-8")

    tampered = io.BytesIO()
    with zipfile.ZipFile(tampered, "w", zipfile.ZIP_DEFLATED) as bundle:
        for name, payload in files.items():
            bundle.writestr(name, payload)

    verdict = verify_dxf_zip_quality(tampered.getvalue())
    assert verdict["verdict"] == "FAIL"
    assert "Drawing set semantic model hash mismatch" in verdict["errors"]


@pytest.mark.asyncio
@pytest.mark.parametrize("mutation", ["wrong_target", "omitted", "duplicate"])
async def test_cad_oracle_rejects_rehashed_source_map_path_corruption(mutation: str) -> None:
    data = _input(rooms=[_room(uuid.uuid4()), _room(uuid.uuid4(), name="Kitchen", x_mm=4000)])
    generated = await DXFGenerator().generate(data)
    with zipfile.ZipFile(io.BytesIO(generated.content)) as source:
        files = {name: source.read(name) for name in source.namelist()}
    manifest = json.loads(files["manifest.json"])
    registry = manifest["drawing_set"]
    model = json.loads(files[registry["proofs"]["model"]])
    source_map = model["source_map"]
    room_entries = [row for row in source_map["entries"] if row["entity_type"] == "room"]
    if mutation == "wrong_target":
        room_entries[0]["source_path"] = room_entries[1]["source_path"]
    elif mutation == "omitted":
        source_map["entries"].remove(room_entries[0])
    else:
        source_map["entries"].append(deepcopy(room_entries[0]))
    source_map["entry_count"] = len(source_map["entries"])
    for name, payload in (("model", model), ("source_map", source_map)):
        path = registry["proofs"][name]
        files[path] = json.dumps(payload).encode("utf-8")
        registry["proof_hashes"][name] = hashlib.sha256(files[path]).hexdigest()
    files["manifest.json"] = json.dumps(manifest).encode("utf-8")
    tampered = io.BytesIO()
    with zipfile.ZipFile(tampered, "w", zipfile.ZIP_DEFLATED) as bundle:
        for name, payload in files.items():
            bundle.writestr(name, payload)
    verdict = verify_dxf_zip_quality(tampered.getvalue())
    matching = [row for row in verdict["checks"] if row["check"] == "drawing_set_source_map_targets"]
    assert matching and matching[0]["pass"] is False
    assert any("source map target" in error.lower() for error in verdict["errors"])
