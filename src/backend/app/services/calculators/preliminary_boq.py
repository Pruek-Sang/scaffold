"""Measure catalog-addressable Level 2 quantities from the frozen Run."""

from collections import defaultdict
from itertools import pairwise
from typing import Any

from shapely import union_all
from shapely.affinity import scale
from shapely.geometry import LineString, box
from shapely.geometry.base import BaseGeometry

from app.services.calculators.floor_plate_source import read_floor_plate_region_mm
from app.services.calculators.wall_surface_takeoff import wall_surface_takeoff
from app.services.calculators.grade_beam_source import CONCRETE_CODE, read_grade_beam_design
from app.services.calculators.wall_datum_source import (
    PRELIMINARY_WALL_HEAD_CODE, measure_wall_head_contact, read_wall_head_assemblies,
)

WALL_CODE = "wall_brick_150_nonbearing"
WALL_HEAD_PRICE_CODE = "ARCH-WALL-HEAD-SLIP-JOINT-50MM"
ARCH_FORMULA = "scaffold.boq.preliminary-architecture/1"
GRADE_BEAM_FORMULA = "scaffold.boq.preliminary-grade-beam-concrete/1"
GRADE_BEAM_FORMWORK_FORMULA = "scaffold.boq.preliminary-grade-beam-formwork/1"
GRADE_BEAM_FORMWORK_METHOD = "three-formed-faces-no-reuse/1"
GRADE_BEAM_FORMWORK_CODE = "CIV-GRADE-BEAM-FORM-FACE-AND-LABOR"
SUPPORT_CONCRETE_FORMULA = "scaffold.boq.net-support-concrete/1"


def measure_support_concrete(geometry: dict[str, Any], profile: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Allocate each modeled solid once in slab, beam, footing, column order."""
    ancillary = geometry["ancillary_geometry"]
    pads, columns = ancillary["footings"], ancillary["columns"]
    if (profile.get("concrete_grade_ksc") != 240 or not ancillary["grade_beams"]
            or any((pad.get("properties") or {}).get("previous_source_rule") != "brief_materialization.foundation_footing_from_column"
                   or pad.get("footing_type") != "isolated" or pad.get("wall_segment_id") for pad in pads)
            or any((col.get("properties") or {}).get("source_rule") != "brief_materialization.foundation_column_from_grid"
                   or col.get("section_type") != "rectangular" for col in columns)
            or any(item.get("source") != "ai" or item.get("status") != "preliminary" or item.get("catalog_ref")
                   or item.get("material") != "reinforced_concrete" for item in [*pads, *columns])):
        return {}
    floors = {floor["id"]: floor for floor in geometry["floors"]}
    lowest = min(floor["level_z_m"] for floor in floors.values())
    allocated: list[tuple[str, BaseGeometry, float, float]] = []
    for floor in floors.values():
        if not floor.get("floor_plate_source"):
            return {}
        plate = read_floor_plate_region_mm(floor["floor_plate_source"], floor_id=floor["id"], floor_number=floor["floor_number"])
        top = floor["level_z_m"]
        allocated.append((floor["id"], scale(plate, .001, .001, origin=(0, 0)), top - floor["slab_thickness_m"], top))
    for beam in ancillary["grade_beams"]:
        axis = LineString([(beam["start_x_m"], beam["start_y_m"]), (beam["end_x_m"], beam["end_y_m"])])
        top = beam["properties"]["design_basis"]["top_z_m"]
        allocated.append((beam["id"], axis.buffer(beam["width_m"] / 2, cap_style=2), top - beam["depth_m"], top))

    measured = {}
    for kind, sources in (("footing", pads), ("column", columns)):
        for item in sorted(sources, key=lambda row: row["id"]):
            x, y = item["x_m"], item["y_m"]
            if kind == "footing":
                label = item["footing_type_code"]
                outline = box(x, y, x + item["width_m"], y + item["length_m"])
                bottom, top = lowest - item["depth_m"], lowest
            else:
                label = item["column_label"]
                hx, hy = item["section_width_m"] / 2, item["section_depth_m"] / 2
                outline = box(x - hx, y - hy, x + hx, y + hy)
                bottom = floors[item["floor_id"]]["level_z_m"]
                top = bottom + item["height_m"]
            overlaps = [(key, outline.intersection(shape), max(bottom, low), min(top, high))
                        for key, shape, low, high in allocated if low < top and high > bottom and shape.intersects(outline)]
            overlaps = [overlap for overlap in overlaps if overlap[1].area > 0]
            cuts = sorted({bottom, top, *(z for _, _, low, high in overlaps for z in (low, high))})
            deducted = sum((high - low) * union_all([shape for _, shape, a, b in overlaps if a < high and b > low]).area
                           for low, high in pairwise(cuts))
            gross = outline.area * (top - bottom)
            allocated.append((item["id"], outline, bottom, top))
            net = round(gross - deducted, 3)
            if net > 0:
                section = f"{kind}_concrete"
                measured[f"boq.{section}.{item['id']}"] = {
                    "description": f"คอนกรีตและค่าเท {label}", "catalog_code": CONCRETE_CODE, "kind": "concrete",
                    "section": section, "discipline": "civil", "quantity": net, "unit": "m3",
                    "source_ids": [item["id"]], "room_ids": [], "source_path": f"architecture_geometry.ancillary_geometry.{kind}s",
                    "basis": "Modeled RC at section drawing elevations. Slab and clear grade beam concrete allocated first.",
                    "solid_takeoff": {"bottom_z_m": bottom, "top_z_m": top, "gross_m3": round(gross, 6),
                                      "deduction_m3": round(deducted, 6), "deducted_source_ids": [o[0] for o in overlaps]},
                }
    return measured


def measure_grade_beam_takeoff(
    geometry: dict[str, Any], profile: dict[str, Any], *, formwork_method: str | None,
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    if formwork_method not in {None, GRADE_BEAM_FORMWORK_METHOD}:
        raise ValueError("Unsupported preliminary grade-beam formwork method.")
    design = read_grade_beam_design(geometry, profile)
    if design is None:
        return {}, {}
    concrete = {}
    formwork = {}
    for index, beam in enumerate(design["beams"], start=1):
        geometry_quantity = beam["properties"]["concrete_quantity"]
        lineage = {
            "source_ids": [beam["id"]], "room_ids": [],
            "source_path": "architecture_geometry.grade_beam_design.beams",
        }
        concrete[f"boq.grade_beam_concrete.{beam['id']}"] = {
            **lineage, "description": f"คอนกรีตและค่าเทคานคอดิน GB{index}", "catalog_code": CONCRETE_CODE,
            "kind": "concrete", "section": "grade_beam_concrete", "discipline": "civil",
            "quantity": round(geometry_quantity["net_volume_m3"], 3), "unit": "m3",
            "basis": "Clear length between column faces times rectangular section; concrete and placement only",
        }
        if formwork_method:
            formwork[f"boq.grade_beam_formwork.{beam['id']}"] = {
                **lineage, "description": f"วัสดุผิวแบบและค่าแรงทำแบบหล่อคานคอดิน GB{index}",
                "catalog_code": GRADE_BEAM_FORMWORK_CODE, "kind": "formwork",
                "section": "grade_beam_formwork", "discipline": "civil", "unit": "m2",
                "quantity": round(geometry_quantity["clear_length_m"] * (2 * beam["depth_m"] + beam["width_m"]), 3),
                "basis": "Clear length times two sides and soffit. New form facing per contact area; "
                         "cladding supports, braces and shoring measured separately.",
            }
    return concrete, formwork


def measure_preliminary_architecture(
    geometry: dict[str, Any], ceiling_finishes: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    measured: dict[str, dict[str, Any]] = {}
    walls_by_floor: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for wall in geometry["walls"]:
        walls_by_floor[wall["floor_id"]].append(wall)
    eligible = {
        floor_id for floor_id, walls in walls_by_floor.items()
        if all(wall.get("wall_type_code") in {WALL_CODE, "stairwell_exterior_enclosure"}
               and wall.get("is_structural") is False
               and wall.get("thickness_m") == .15 for wall in walls)
    }
    if eligible:
        lineage = {key: geometry[key] for key in ("project_id", "spec_id", "design_run_id")}
        takeoff = wall_surface_takeoff(geometry, lineage=lineage)
        if takeoff is not None:
            for row in takeoff["wall_assembly_volumes"]:
                if row["floor_id"] not in eligible or not row["net_volume_m3"]:
                    continue
                identity = f"boq.masonry.{row['floor_id']}"
                measured[identity] = {
                    "description": f"เนื้องานก่ออิฐมอญเต็มแผ่น 150 มม. ชั้น {row['floor_number']}",
                    "catalog_code": WALL_CODE, "kind": "wall_type", "section": "masonry",
                    "quantity": round(row["net_volume_m3"] / .15, 3), "unit": "m2",
                    "source_ids": row["wall_ids"],
                    "room_ids": sorted({wall["room_id"] for wall in walls_by_floor[row["floor_id"]]}),
                    "source_path": "architecture_geometry.walls and openings",
                    "basis": "Net union of masonry prisms after modeled openings divided by nominal thickness",
                }
    walls_by_id = {wall["id"]: wall for wall in geometry["walls"]}
    for head in read_wall_head_assemblies(geometry):
        if head["assembly_code"] != PRELIMINARY_WALL_HEAD_CODE:
            continue
        wall_id = head["wall_id"]
        contact = measure_wall_head_contact(walls_by_id[wall_id], head)
        measured[f"boq.wall_head_joint.{wall_id}"] = {
            "description": f"ประมาณการวัสดุอุดและยาแนวยืดหยุ่นหัวผนังสองด้าน ร่อง 50 มม. ({wall_id[:8]})",
            "catalog_code": WALL_HEAD_PRICE_CODE, "kind": "wall_head_joint", "section": "wall_head_joint",
            "quantity": round(contact["covered_length_m"], 3), "unit": "m",
            "source_ids": [wall_id], "room_ids": [head["room_id"]],
            "source_path": "architecture_geometry.wall_head_assemblies",
            "basis": "Covered length along the wall; two-face material and labor allowance per metre of joint. "
                     "Lateral restraint, anchors and fire treatment require separate design and pricing.",
        }
    if not ceiling_finishes:
        return measured
    from app.services.generators.ceiling_finish_model import (
        bind_spec_ceiling_finishes,
        board_areas_m2,
        validate_ceiling_finishes,
    )

    rooms_by_floor: dict[str, list[dict[str, Any]]] = defaultdict(list)
    points_by_room: dict[str, list[tuple[int, float, float]]] = defaultdict(list)
    for room in geometry["rooms"]:
        rooms_by_floor[room["floor_id"]].append(dict(room))
    for vertex in geometry["boundaries"]:
        points_by_room[vertex["room_id"]].append((vertex["vertex_order"], vertex["x_m"]*1000, vertex["y_m"]*1000))
    floors = [{"floor_id": row["id"], "rooms": rooms_by_floor[row["id"]], "wall_segments": [
        {"room_id": wall["room_id"], "height_mm": wall["height_m"]*1000}
        for wall in walls_by_floor[row["id"]]
    ]} for row in geometry["floors"]]
    spec = {"architecture": {"ceiling_finishes": ceiling_finishes}}
    bind_spec_ceiling_finishes(floors, spec, spec_id=geometry["spec_id"])
    for finish in validate_ceiling_finishes(floors, spec_id=geometry["spec_id"], spec_json=spec).values():
        points = [(x, y) for _, x, y in sorted(points_by_room[finish.room_id])]
        if len(points) < 3:
            continue
        areas = board_areas_m2(finish, points)
        quantity = round(areas["total_m2"], 3)
        if quantity > 0:
            measured[f"boq.ceiling.{finish.finish_id}"] = {
                "description": f"ฝ้าเพดาน {finish.material_ref}", "catalog_code": finish.material_ref,
                "kind": "ceiling_finish", "section": "ceiling_finish", "quantity": quantity, "unit": "m2",
                "source_ids": [finish.finish_id], "room_ids": [finish.room_id], "source_path": finish.source_path,
                "basis": ("Frozen net board and vertical beam returns" if finish.drops
                          else "Frozen room boundary less declared ceiling voids"),
                **({"board_areas_m2": areas} if finish.drops else {}),
            }
    return measured
