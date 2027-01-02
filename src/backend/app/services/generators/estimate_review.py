"""Trace a saved estimate without assigning prices or inventing construction quantities."""
from __future__ import annotations

from collections import Counter
from decimal import Decimal
from hashlib import sha256
import json
import math
from typing import Any

from app.core.money import line_total_thb, sum_thb
from app.services.calculators.equipment_selection import heater_price_note
from app.services.calculators.quantity_evidence import civil_v2_boq_export_measurements
from app.services.generators.base import GeneratorInput
from app.services.generators.document_labels import price_edition
from app.services.generators.estimate_scope import (
    additional_vat, included_amount, owner_pending_finishes, pending_items,
)


def _digest(value: Any) -> str:
    encoded = json.dumps(value, default=str, ensure_ascii=False, sort_keys=True,
                         allow_nan=False, separators=(",", ":"))
    return sha256(encoded.encode("utf-8")).hexdigest()


def _identity(row: dict[str, Any]) -> str:
    return str(row.get("quantity_evidence_id") or (row.get("price_snapshot") or {}).get("quantity_evidence_id") or "")


def _name(item: dict[str, Any], rooms: dict[str, str]) -> str:
    from app.services.generators.thai_boq_forms import _detail_name
    if not item.get("section") or not item.get("description"):
        return str(item.get("description") or "รอตรวจรายการ")
    name, location = _detail_name(item, rooms)
    return " · ".join(part for part in (name, location) if part)


def _price(row: dict[str, Any], rooms: dict[str, str]) -> dict[str, Any]:
    snap = row.get("price_snapshot") or {}
    meta = snap.get("source_meta") or {}
    state = str(snap.get("price_source_status") or meta.get("status") or "UNKNOWN").upper()
    authority = bool(snap.get("price_book_id") and snap.get("price_book_item_id")
                     and all(meta.get(k) for k in ("supplier", "captured_date", "region", "vat_basis")))
    if state == "VERIFIED" and (not authority or str(meta.get("status") or "").upper() != "VERIFIED"):
        state = "UNKNOWN"
    return {
        "ref": _identity(row), "name": _name(row, rooms), "discipline": row.get("discipline"),
        "quantity": row.get("quantity"), "unit": row.get("unit"),
        "rate": row.get("unit_price_thb"), "amount": row.get("total_price_thb"),
        "status": state, "book": snap.get("price_book_id"), "item": snap.get("price_book_item_id"),
        "supplier": meta.get("source_name_th") or meta.get("supplier"),
        "region": meta.get("region"), "date": meta.get("captured_date"), "vat_basis": meta.get("vat_basis"),
        "source_unit": meta.get("unit"), "source_url": meta.get("source_url"),
        "code": (snap.get("catalog_presentation") or {}).get("code"),
    }


_FORMWORK_BASIS = {
    "footing": ("ฐานราก", "ด้านข้างฐาน ตรวจวิธีหล่อและงานที่รวมในราคาฐาน"),
    "pedestal": ("ตอม่อ", "สี่ด้านจากหลังฐานถึงใต้พื้นชั้นล่าง ตรวจการรวมในราคาฐาน"),
    "stair": ("บันได", "ท้องบันได ลูกตั้ง ท้องชานพัก และเสารับชานพัก ตรวจการรวมในราคาบันได"),
    "column": ("เสา", "รอบเสาตามความสูงสุทธิ ตรวจการรวมในราคาเสา"),
    "grade_beam": ("คานคอดิน", "สองด้านตามช่วงสุทธิระหว่างหน้าเสา"),
    "floor_beam": ("คานพื้น", "สองด้านและท้องคานตามช่วงสุทธิ ตรวจการรวมในราคาคาน"),
    "suspended_slab": ("พื้นยกระดับ", "ท้องพื้นตามแผง ตรวจช่องเปิดและการรวมในราคาพื้น"),
    "slab_on_ground": ("พื้นวางบนดิน", "ไม่มีแบบท้องพื้น ตรวจแบบขอบแยกตามวิธีหล่อ"),
}


def _formwork_members(
    civil: dict[str, Any], source: list[dict[str, Any]], prices: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Explain the frozen V2 contact areas. These are never additional payable lines."""
    takeoff = civil.get("rebar_takeoff") or {}
    members = takeoff.get("concrete_rows") or []
    summary = (takeoff.get("summary") or {}).get("formwork_by_category_m2") or {}
    if not members:
        return [dict(ref="formwork", name="แบบหล่อทุกชิ้น", amount=None, quantity=None,
                     unit=None, status="UNMEASURED", reason="ไม่มีทะเบียนพื้นที่สัมผัสรายชิ้น")]
    counts = Counter((r.get("category"), r.get("floor_number"), r.get("member_id")) for r in members)
    result: list[dict[str, Any]] = []
    grouped: dict[str, list[dict[str, Any]]] = {}
    for index, member in enumerate(members, 1):
        category = str(member.get("category") or "")
        code = str(member.get("member_id") or "").strip()
        floor = member.get("floor_number")
        label, reason = _FORMWORK_BASIS.get(category, ("ไม่ทราบชนิด", "ตรวจชนิดชิ้นงาน"))
        position = f" ชั้น {floor}" if floor else ""
        area = member.get("formwork_m2")
        valid = (category in _FORMWORK_BASIS and code and counts[category, floor, code] == 1
                 and area is not None and type(area) in (int, float) and math.isfinite(area)
                 and (area == 0 if category == "slab_on_ground" else area > 0))
        row = {"ref": f"{code}:{index}", "name": f"แบบหล่อ{label} {code}{position}",
               "amount": None, "quantity": area if valid else None, "unit": "m2" if valid else None,
               "status": "REVIEW", "reason": reason}
        result.append(row)
        grouped.setdefault(category, []).append(row)

    expected = set(summary)
    if civil.get("foundations"):
        expected.add("footing")
    if any(_identity(item) == "boq.civil_v2.formwork.grade_beam" for item in source):
        expected.add("grade_beam")
    for category in sorted(expected - grouped.keys()):
        label = _FORMWORK_BASIS.get(category, ("ไม่ทราบชนิด", ""))[0]
        result.append(dict(ref=f"formwork.{category}", name=f"แบบหล่อ{label}", amount=None,
                           quantity=None, unit=None, status="UNMEASURED",
                           reason="ไม่มีรายการรายชิ้นสำหรับตรวจยอดกลุ่ม"))
    for category, group in grouped.items():
        total = summary.get(category)
        if (total is None or type(total) not in (int, float) or not math.isfinite(total)
                or (category == "footing" and len(group) != len(civil.get("foundations") or []))
                or any(r["quantity"] is None for r in group)
                or round(math.fsum(r["quantity"] for r in group), 4) != total):
            for row in group:
                row.update(status="UNMEASURED", quantity=None, unit=None,
                           reason="รหัสหรือพื้นที่รายชิ้นไม่ครบ ซ้ำ หรือไม่ตรงยอดกลุ่ม ตรวจต้นทางก่อนใช้")
            continue
        if category == "slab_on_ground":
            for row in group:
                row["status"] = "NOT_APPLICABLE"
        elif category == "grade_beam":
            key = "boq.civil_v2.formwork.grade_beam"
            measured = [item for item in source if _identity(item) == key]
            charged = [item for item in prices if _identity(item) == key]
            ids = [row["ref"] for row in group]
            if (len(measured) == len(charged) == 1
                    and all(item.get("discipline") == "civil" for item in (measured[0], charged[0]))
                    and charged[0].get("total_price_thb") is not None
                    and all(item.get("quantity") == total and item.get("unit") == "m2"
                            and item.get("section") == "grade_beam_formwork"
                            for item in (measured[0], charged[0]))
                    and measured[0].get("quantity_source_ids") == ids
                    and (charged[0].get("price_snapshot") or {}).get("quantity_source_ids") == ids):
                for row in group:
                    row.update(status="INCLUDED", reason="รวมสองด้านในแถวแบบหล่อคานคอดินแล้ว ไม่บวกซ้ำ")
            else:
                for row in group:
                    row["reason"] += " ตรวจแถวราคาและรหัสชิ้นงานก่อนรวมยอด"
    return result


def _hip_cover_area(
    data: GeneratorInput, geometry: dict[str, Any], identity: str, solved: dict[str, Any],
) -> dict[str, Any] | None:
    """One six-face cover. Keep the measured surface distinct from material and cutting allowances."""
    from app.services.calculators.roof_geometry import DECLARED_HIP_SOLVER_ID
    from app.services.generators.base import required_generator_lineage
    from app.services.generators.geometry_loader import validate_frozen_roof_geometry

    ancillary = geometry["ancillary_geometry"]
    if (solved.get("solver_id") != DECLARED_HIP_SOLVER_ID or len(ancillary["roof_planes"]) != 1
            or ancillary.get("roof_openings")
            or any(str(geometry.get(k)) != v for k, v in required_generator_lineage(data).items())):
        return None
    vertices = ancillary.get("roof_plane_boundary_vertices")
    if (not isinstance(vertices, list) or len(vertices) != 6
            or any(not isinstance(v, dict) or str(v.get("roof_plane_id")) != identity for v in vertices)
            or len({v["vertex_order"] for v in vertices}) != 6):
        return None
    boundary = [[v[k] * 1000 for k in ("x_m", "y_m", "z_m")]
                for v in sorted(vertices, key=lambda v: v["vertex_order"])]
    validate_frozen_roof_geometry(solved, boundary)
    faces = solved["faces"]
    ids = [f"{identity}:{face['id']}" for face in faces]
    area = math.fsum(face["surface_area_m2"] for face in faces)
    if len(faces) != 6 or len(set(ids)) != 6 or not math.isfinite(area) or area <= 0:
        return None
    return dict(ref="roof_net", name="พื้นที่ผืนลาดหลังคาสุทธิ",
                reason="รวมผืนลาดทั้ง 6 จากขอบและระดับที่ตรึงไว้ รอตรวจวัสดุ รอยต่อ ระยะซ้อนและเศษก่อนสั่งซื้อ",
                status="REVIEW", quantity=round(area, 6), unit="m2", amount=None, source_ids=sorted(ids))


def _scope(data: GeneratorInput, source: list[dict[str, Any]]) -> list[dict[str, Any]]:
    from app.services.generators.base import required_generator_lineage

    rows: list[dict[str, Any]] = []

    def add(ref: str, name: str, reason: str, status: str = "UNMEASURED",
            quantity: float | None = None, unit: str | None = None) -> None:
        rows.append(dict(ref=ref, name=name, reason=reason, status=status,
                         quantity=quantity, unit=unit, amount=None))

    geometry = data.spec_json.get("architecture_geometry") or {}
    anc = geometry.get("ancillary_geometry") or {}
    walls = geometry.get("walls") or []
    if not geometry:
        add("geometry", "ข้อมูลรูปทรง", "ยังไม่มีแบบตรึงรุ่นสำหรับตรวจปริมาณ")
    types = {r.get("kind") for r in source}
    draft = geometry.get("roof_draft_design_basis")
    measured_walls: set[str] = set()
    hip_review = data.spec_json.get("hip_quantity_review_version") == 1
    hip_envelope = hip_review and data.spec_json.get("hip_envelope_takeoff_version") == 1
    if (draft or hip_review) and walls:
        from app.services.calculators.wall_surface_takeoff import wall_surface_takeoff
        missing_type = {str(w["id"]) for w in walls if not w.get("wall_type_code") and w.get("thickness_m")}
        # The stair enclosure identifies a location, not a material. Include its solid once in
        # the unpriced storey union, only when the complete opening inventory is supported.
        if hip_envelope:
            missing_type.update(str(w["id"]) for w in walls
                                if w.get("wall_type_code") == "stairwell_exterior_enclosure"
                                and w.get("thickness_m"))
        takeoff = wall_surface_takeoff(geometry, lineage=required_generator_lineage(data))
        for assembly in (takeoff or {}).get("wall_assembly_volumes", []):
            wall_ids = set(assembly["wall_ids"])
            volume = assembly["net_volume_m3"]
            if (wall_ids and wall_ids <= missing_type and not assembly["findings"] and volume and volume > 0
                    and not any(r.get("kind") == "wall_type" for r in source)):
                add(f"wall_volume.{assembly['floor_id']}", f"ผนังสุทธิทั้งชั้น {assembly['floor_number']}",
                    "รวมผนังร่วม หักช่องเปิดตามแบบแล้ว รอชนิดวัสดุและวิธีตีราคางานก่อ แยกจากงานผิว",
                    "REVIEW", volume, "m3")
                rows[-1]["source_ids"] = sorted(wall_ids)
                measured_walls.update(wall_ids)
    for wall in walls:
        if str(wall.get("id")) not in measured_walls and not (wall.get("wall_type_code") and wall.get("thickness_m")):
            reason = "รอชนิดและความหนาผนัง ตรวจแนวร่วมและหักช่องเปิดครั้งเดียว"
            if hip_envelope and wall.get("thickness_m"):
                reason = "มีความหนาตามแบบ รอวัสดุและตรวจแนวร่วมกับช่องเปิดก่อนรวมปริมาตรทั้งชั้น"
            add(str(wall.get("id") or ""), "ผนังก่อ", reason)
    covered_walls = {
        str(wall_id) for row in source if row.get("kind") == "wall_type"
        for wall_id in row.get("quantity_source_ids") or []
    }
    for wall in walls:
        if (wall.get("wall_type_code") and wall.get("thickness_m")
                and str(wall.get("id")) not in covered_walls | measured_walls):
            add(str(wall.get("id") or ""), "ผนังที่มีชนิด", "ตรวจการจับคู่แนวร่วมและปริมาณก่อสุทธิกับบัญชีงาน")
    detailed = data.spec_json.get("takeoff_review_version") == 1
    if anc.get("roof_planes"):
        soffit = None
        if detailed:
            from app.services.calculators.estimate_reference import eave_comparisons
            from app.services.calculators.roof_geometry import validate_roof_edge_trim

            def as_record(value: Any) -> dict[str, Any]:
                return value if isinstance(value, dict) else {}

            planes = [as_record(value) for value in anc["roof_planes"]]
            ids = Counter(str(plane.get("id") or "").strip() for plane in planes)
            hashes = Counter(
                str(as_record(as_record(plane.get("properties")).get("edge_trim")).get("roof_geometry_sha256") or "")
                for plane in planes
            )
            for plane in planes:
                identity = str(plane.get("id") or "").strip()
                props = as_record(plane.get("properties"))
                trim, solved = props.get("edge_trim"), props.get("solved_geometry")
                length = None
                fascia = None
                if identity and ids[identity] == 1 and isinstance(trim, dict) and isinstance(solved, dict):
                    digest = str(trim.get("roof_geometry_sha256") or "")
                    if digest and hashes[digest] == 1:
                        try:
                            verified = validate_roof_edge_trim(trim, solved)
                            length = verified["quantities"]["fascia_length_m"]
                            if hip_envelope and "roof_net" not in types:
                                cover = _hip_cover_area(data, geometry, identity, solved)
                                if cover:
                                    rows.append(cover)
                                    types.add("roof_net")
                            fascia, soffit = eave_comparisons(data.spec_json, verified, solved, types)
                        except (KeyError, TypeError, ValueError, OverflowError):
                            pass  # Missing or changed geometry remains explicitly unmeasured.
                label = f"เชิงชาย {plane.get('plane_label') or ''}".strip()
                if length is None:
                    add(f"fascia.{identity}", label, "ตรวจรูปทรง รหัสซ้ำ และแนวขอบก่อนวัด")
                else:
                    add(f"fascia.{identity}", label, "ระยะสุทธิรายหลังคา รอตรวจขอบร่วม วัสดุ รอยต่อและเศษก่อนสั่งซื้อ",
                        "REVIEW", length, "m")
                    if fascia:
                        rows[-1]["comparison"] = fascia
        if draft or geometry.get("hip_drainage_rule"):
            from app.services.calculators.roof_drainage_draft import without_verified_eave_drainage

            without_verified_eave_drainage(geometry)
            if data.spec_json.get("muji_quantity_review_version") == 1 and "roof_net" not in types:
                from app.services.calculators.estimate_reference import muji_cover_surfaces

                surfaces = muji_cover_surfaces(geometry)
                if surfaces and all(str(geometry.get(k)) == v for k, v in required_generator_lineage(data).items()):
                    area = math.fsum(model["surface_area_m2"] for model in surfaces.values())
                    add("roof_net", "พื้นที่ผืนลาดหลังคาสุทธิ",
                        "รวมหลังคาหลักกับหลังคาที่จอดที่ไม่ซ้อนกัน ตรวจเทียบวัสดุมุงรายหลังคา ไม่บวกราคาซ้ำ",
                        "REVIEW", round(area, 6), "m2")
                    rows[-1]["source_ids"] = sorted(f"{key}:{face['id']}" for key, model in surfaces.items()
                                                    for face in model["faces"])
                    types.add("roof_net")
            for plane in anc["roof_planes"]:
                identity, part = str(plane["id"]), plane["properties"]
                roof_name = plane["plane_label"]
                design = part.get("draft_design")
                if design and "roof_framing" not in types:
                    add(f"frame.{identity}", f"โครงหลังคา {roof_name}",
                        "น้ำหนักหน้าตัดตามแนวร่าง รวมจำนวนชั้นเหล็ก รอตรวจจุดต่อ จุดรองรับ และเศษ",
                        "REVIEW", design["steel_kg"], "kg")
                    rows[-1]["source_ids"] = [m["id"] for m in design["members"]]
                if design and not soffit and "soffit" not in types and design["footprint"]["corners_mm"]:
                    from app.services.calculators.entry_porch import recess_area_m2

                    recess = recess_area_m2(data.spec_json, design["footprint"]["corners_mm"])
                    add(f"soffit.{identity}", f"ฝ้าชายคา {roof_name}",
                        "พื้นที่ฉายพ้นขอบอาคาร รอตรวจแนวซ้อนและวัสดุติดตั้ง แยกจากฝ้าห้อง"
                        + (f" รวมทางเข้าใต้หลังคา {recess:.2f} ม²" if recess else ""),
                        "REVIEW", round(design["soffit"]["plan_area_m2"] + recess, 6), "m2")
                if "roof_drainage" not in types:
                    net = part["drainage_hydraulics"]["conveyance"]
                    for title, paths in (("รางน้ำ", part["drainage_layout"]["gutters"]),
                                         ("ท่อฝน", net["run_paths"])):
                        grades = {g["id"]: g["endpoint_z_mm"] for g in net["gutter_grades"]}
                        for path in paths:
                            points = path["points_mm"]
                            if path["id"] in grades:
                                points = [[*p, z] for p, z in zip(points, grades[path["id"]], strict=True)]
                            length = math.fsum(math.dist(a, b) for a, b in zip(points, points[1:]))
                            add(f"rain.{identity}.{path['id']}", f"{title} {roof_name} {path['id']}",
                                "แนวสามมิติจากแบบร่าง รอตรวจข้อต่อ วิธีติดตั้งและจุดระบายก่อนสั่งซื้อ",
                                "REVIEW", round(length / 1000, 3), "m")
            if data.spec_json.get("hip_roof_framing") and "roof_framing" not in types:
                from app.services.calculators import hip_roof_frame

                hip_frame = hip_roof_frame.read(data.spec_json)
                add(f"frame.{hip_frame['roof_id']}", "โครงหลังคาปั้นหยา 6 ด้าน",
                    "น้ำหนักสุทธิตามแกนร่างและจำนวนชั้นหน้าตัด ไม่รวมเสาตั้ง จุดต่อ เหล็กเสริมและเศษ รอตรวจแรงที่จุดรองรับ",
                    "REVIEW", hip_frame["steel_kg"], "kg")
                rows[-1]["source_ids"] = [member["id"] for member in hip_frame["members"]]
                types.add("roof_framing")
            types.add("roof_drainage")
            if draft and not draft["unresolved"]:
                types.add("roof_framing")
                if all(p["properties"]["draft_design"]["footprint"]["corners_mm"] for p in anc["roof_planes"]):
                    types.add("soffit")
        for key, label, note in [
            ("fascia", "เชิงชาย", "ตรวจแนวขอบและรายละเอียดติดตั้ง"),
            ("soffit", "ฝ้าชายคา", "ต้องแยกจากฝ้าในห้อง"),
            ("roof_drainage", "รางและทางลงน้ำ", "ตรวจตำแหน่งและรายละเอียดก่อนวัด"),
            ("roof_framing", "โครงหลังคา", "ตรวจผังและจุดรองรับ"),
            ("roof_net", "พื้นที่หลังคาสุทธิ", "ตรวจขอบเขตซ้อนทับระหว่างหลังคาหลักกับส่วนต่อเติมก่อนสั่งซื้อ"),
            ("roof_waste", "ระยะซ้อนและเศษวัสดุมุง", "พื้นที่ผืนลาดไม่ใช่ปริมาณสั่งซื้อ"),
        ]:
            if key == "fascia" and detailed:
                continue
            if key == "soffit" and soffit:
                rows.append(soffit)
                continue
            if key not in types:
                add(key, label, note)
    civil = (data.calc_results.get("civil") or {}).get("civil_v2") or {}
    if data.spec_json.get("formwork_scope_version") == 1:
        rows.extend(_formwork_members(civil, source, data.boq_items))
    else:
        # Keep the exact scope and edition of runs issued before member-level review.
        for footing in civil.get("foundations") or []:
            code = str(footing.get("footing_code") or "")
            area = footing.get("formwork_area_m2")
            valid = type(area) in (int, float) and math.isfinite(area) and area >= 0
            add(code, "แบบหล่อฐานราก", "ตรวจวิธีหล่อและการรวมในราคา ไม่บวกซ้ำกับคานคอดิน",
                "REVIEW" if valid else "UNMEASURED", area if valid else None, "m2" if valid else None)
        if civil:
            for key, label in (("columns_v2", "เสา"), ("beams_v2", "คาน"), ("floors", "พื้น")):
                if anc.get(key) or geometry.get(key):
                    add(key, "แบบหล่อ"+label, "ตรวจพื้นที่สัมผัสและขอบเขตราคารวมรายชิ้น", "REVIEW")
    sanitary = data.calc_results.get("sanitary") or {}
    measurements = sanitary.get("route_measurements") or {}
    routes = measurements.get("rows") or []
    if sanitary.get("fixtures") and not routes:
        add("pipes", "ท่อสุขาภิบาล", "มีสุขภัณฑ์แต่ยังไม่มีทะเบียนวัดท่อ")
    for route in routes:
        basis = route.get("length_basis")
        missing = route.get("missing_z")
        # Preserve issued descriptions for legacy snapshots. New axes identify schematic risers.
        schematic = "symbol" in str(basis) or (basis == "schematic_riser" and "axis_binding" in measurements)
        reason = ("เส้นสัญลักษณ์ ไม่มีความยาวสำหรับสั่งซื้อ" if schematic
                  else "ระยะฉายในแปลน ต้องตรวจระดับและความลาด" if basis == "plan_projection_only" or missing
                  else "ตรวจปริมาณติดตั้งกับรายการซื้อและข้อต่อ")
        measured = basis == "source_xyz_centerline" and not missing
        add(str(route.get("segment_id") or ""), "ท่อสุขาภิบาล", reason, "REVIEW" if measured else "UNMEASURED",
            route.get("length_m") if measured else None, "m" if measured else None)
        if measured and (hip_review or (data.spec_json.get("public_price_reference") and route.get("axis_sha256"))):
            floor = (f"ชั้น {route['floor']}" if route["floor"] else
                     f"ระหว่างชั้น {route['from_floor']}–{route['to_floor']}")
            system = {"soil": "โสโครก", "drain": "น้ำทิ้ง", "vent": "อากาศ", "supply": "น้ำดี"}.get(
                route["system"], route["system"])
            rows[-1].update(name=f"ท่อ{system} DN{route['diameter_mm']} {floor}",
                            reason=f"ความยาวแกน XYZ · {route['material']} รอยืนยันชั้นคุณภาพ ข้อต่อ และความยาวสั่งซื้อ",
                            axis_sha256=route["axis_sha256"])
    if routes:
        for kind, label in (("pipe_fitting", "ข้อต่อท่อ"), ("pipe_support", "อุปกรณ์แขวนท่อ")):
            if kind not in types:
                units = [p for p in measurements.get("accessories", []) if p["ref"] == kind]
                if units:
                    add(kind, label, "นับจากพิกัดแนวท่อ รายจุดตามแผ่นจุดติดตั้งอุปกรณ์ท่อ",
                        "REVIEW", len(units), "each")
                    rows[-1]["source_ids"] = [p["id"] for p in units]
                else:
                    add(kind, label, "ตรวจรายละเอียดติดตั้งรายจุด ไม่มีการประมาณจากความยาวแนวท่อ")
            elif detailed:
                route_ids = {str(r.get("segment_id") or "") for r in routes}
                covered = {str(key) for row in source if row.get("kind") == kind
                           for key in row.get("quantity_source_ids") or []}
                if "" in route_ids or len(route_ids) != len(routes) or not route_ids <= covered:
                    add(kind, label, "มีบางรายการในบัญชี แต่ยังผูกกับแนวท่อไม่ครบ ห้ามคิดราคาเพิ่มซ้ำ")
    if geometry.get("floors") and len(geometry["floors"]) == 1 and not anc.get("stair_shafts"):
        add("stair", "บันไดระหว่างชั้น", "บ้านชั้นเดียว ไม่มีช่องบันไดในแบบชุดนี้", "NOT_APPLICABLE")
    for opening in geometry.get("openings") or []:
        if opening.get("opening_type") == "opening":
            add(str(opening.get("id") or ""), "ช่องทางผ่าน", "ไม่มีบาน ไม่รวมในรายการซื้อเฉพาะบาน", "EXCLUDED")
    if data.spec_json.get("unbilled_work_version"):
        from app.services.generators.unbilled_work import unbilled_work

        rows.extend(unbilled_work(data))
    return rows


def _table_estimate(
    data: GeneratorInput, pending: list[dict[str, Any]], book: dict[str, Any], region: str,
) -> dict[str, Any]:
    """Extend exact measured matches only. Comparative scenarios stay outside this subtotal."""
    spec = data.spec_json
    ids = spec.get("preliminary_price_rows")
    if not ids or spec.get("preliminary_price_origin") != "database":
        return {}
    measured = {r["quantity_evidence_id"]: r for r in data.calc_results["boq"]["items"]}
    mf, lf = (Decimal(str(n)) for n in book["factors"][region])
    lines = []
    for row in pending:
        reference = row.get("regional_reference") or {}
        code = reference.get("code")
        source = measured.get(row["ref"])
        if not source or not isinstance(code, str) or code not in ids or source.get("pricing_hold"):
            continue
        rate = book["rates"][code]
        if (rate["unit"] != row["unit"] or source.get("unit") != row["unit"]
                or source.get("quantity") != row["quantity"] or not source.get("quantity_source_ids")):
            continue
        if source.get("kind") == "ceiling_finish":
            if not _bound_ceiling_rate(source, spec, code, book["sha256"]):
                continue
        elif source.get("kind") == "rebar":
            # regional_reference already checked the actual bar size, grade and mass.
            if source.get("discipline") != "civil" or row["unit"] != "kg" or not code.startswith(("STR-DB", "STR-RB")):
                continue
            _, bar, grade = code.split("-")
            if (source.get("catalog_code") != f"CIV-REBAR-{grade}-{bar}"
                    or row["ref"] != f"boq.civil_v2.rebar.{grade}.{bar[2:]}"):
                continue
        else:
            continue
        material = Decimal(str(rate["material_thb"])) * mf
        labor = Decimal(str(rate["labor_thb"])) * lf
        lines.append({
            **ids[code], "code": code, "quantity_evidence_id": row["ref"],
            "quantity_source_ids": source["quantity_source_ids"], "quantity": row["quantity"], "unit": row["unit"],
            "material_thb": float(material), "labor_thb": float(labor), "unit_price_thb": float(material + labor),
            "total_price_thb": reference["totals"][region], "source": rate["source"],
        })
    if not lines:
        return {}
    return {"provisional": {
        "status": "PROVISIONAL", "payable": False, "origin": "database", "price_book_id": book["id"],
        "version": book["version"], "sha256": book["sha256"], "region": region, "vat_basis": book["vat_basis"],
        "items": lines, "subtotal_thb": sum_thb(row["total_price_thb"] for row in lines),
    }}


def _bound_ceiling_rate(source: dict[str, Any], spec: dict[str, Any], code: str, digest: str) -> bool:
    from app.services.calculators.estimate_reference import _muji_ceiling_reference

    ids = source["quantity_source_ids"]
    if code != source.get("catalog_code") or not _muji_ceiling_reference(dict(source, source_ids=ids), source, spec):
        return False
    parameters = [p for p in spec.get("preliminary_ceiling_parameter_register", []) if p["finish_id"] == ids[0]]
    if len(parameters) != 1:
        return False
    parameter = parameters[0]
    catalog = parameter.get("catalog_source") or {}
    # Insulation uses plan area only. Board pricing also covers exposed vertical returns.
    finish = next(f for f in spec["architecture"]["ceiling_finishes"] if f["finish_id"] == ids[0])
    quantity = round(parameter.get("net_finish_area_m2", -1), 3)
    if finish.get("beam_drops"):
        from app.services.generators.ceiling_finish_model import board_areas_m2, read_ceiling_finish

        geometry = spec.get("architecture_geometry") or {}
        rooms = [r for r in geometry.get("rooms", []) if r["id"] == finish["room_id"]]
        if (len(rooms) != 1 or parameter.get("room_id") != finish["room_id"]
                or rooms[0]["floor_id"] != finish["floor_id"] or not geometry.get("spec_id")):
            return False
        bound = read_ceiling_finish({**rooms[0], "ceiling_finish": finish}, finish["floor_id"],
                                    spec_id=geometry["spec_id"])
        vertices = sorted((v for v in geometry.get("boundaries", []) if v["room_id"] == finish["room_id"]),
                          key=lambda v: v["vertex_order"])
        if bound is None or len(vertices) < 3:
            return False
        areas = board_areas_m2(bound, [(v["x_m"] * 1000, v["y_m"] * 1000) for v in vertices])
        if (round(areas["vertical_m2"], 6) != parameter.get("drop_face_area_m2")
                or round(areas["horizontal_m2"], 6) != round(parameter.get("net_finish_area_m2", -1), 6)):
            return False
        quantity = round(areas["total_m2"], 3)
    elif parameter.get("drop_face_area_m2") or parameter.get("beam_drops"):
        return False
    if (parameter.get("catalog_code") != code or catalog.get("code") != code
            or catalog.get("price_source_sha256") != digest or catalog.get("source_status") != "PROVISIONAL"
            or quantity != source["quantity"]):
        return False
    if code == "ARCH-SOFFIT-V3":
        return catalog.get("environment") == "exterior_sheltered" and catalog.get("board_thickness_mm") == 4
    return catalog.get("board_thickness_mm") == 9 and (
        catalog.get("environment") == "interior_dry"
        or (catalog.get("environment") == "interior_humid" and catalog.get("board") == "MoistBloc")
    )


def _preliminary_estimate(
    data: GeneratorInput, pending: list[dict[str, Any]], scope: list[dict[str, Any]], valid: bool,
) -> dict[str, Any]:
    """Only unresolved measurements may contribute, never mutate approved rows or totals."""
    from app.services.calculators.estimate_reference import (
        matches_saved_basis, preliminary_price_data, regional_cost_basis, regional_snapshot,
    )

    spec = data.spec_json
    book = spec["preliminary_price_book"]
    selection = spec["preliminary_basis"]
    region = selection["region"]["region_code"]
    if (book != preliminary_price_data() or spec.get("regional_cost_reference") != regional_snapshot()
            or not matches_saved_basis(selection)):
        raise ValueError("Invalid preliminary price or design snapshot")
    valid = valid and not bool(spec.get("engineer_overrides"))
    if valid:
        # Use only solver-checked dimensions. The Q2 soffit rate is per m², not per sheet.
        for row in scope:
            key = (row.get("comparison") or {}).get("key")
            code = {"FASCIA": "ARCH-FASCIA-8", "SOFFIT": "ARCH-SOFFIT-V3"}.get(str(key))
            if code and row["unit"] == book["rates"][code]["unit"] and row["quantity"] > 0:
                row["regional_reference"] = regional_cost_basis(code, row["quantity"], row["reason"], book)
    rows = [row for row in [*pending, *scope] if "regional_reference" in row] if valid else []
    totals = {key: sum_thb(row["regional_reference"]["totals"][key] for row in rows)
              for key in book["factors"]} if rows else {}
    return {
        **(_table_estimate(data, pending, book, region) if valid else {}),
        "status": "PRELIMINARY" if rows else "NEEDS_EVIDENCE", "price_book_id": book["id"],
        "version": book["version"], "region": region, "vat_basis": book["vat_basis"],
        "matched_rows": len(rows), "unmatched_pending": sum("regional_reference" not in row for row in pending),
        "subtotal_thb": totals.get(region), "regional_subtotals_thb": totals,
        "lines": [{"ref": row["ref"] or row["name"], "code": row["regional_reference"]["code"],
                   "quantity": row["quantity"], "unit": row["unit"],
                   "amount_thb": row["regional_reference"]["totals"][region]} for row in rows],
    }


def estimate_review(data: GeneratorInput, *, include_supplement: bool = False) -> dict[str, Any]:
    """Keep measured work, unresolved scope, and actual frozen price decisions separate."""
    from app.services.generators.thai_boq_forms import UNITS, estimate_room_label, pending_class, pending_reason

    replay_budget = (data.spec_json.get("boq_budget_review_version") == 1
                     and not data.spec_json.get("engineer_overrides"))
    include_supplement = include_supplement or replay_budget
    items = data.boq_items
    rooms = {str(r["id"]): estimate_room_label(r) for r in getattr(data, "rooms", ()) if r.get("id")}
    source = (data.calc_results.get("boq") or {}).get("items") or []
    _, civil = civil_v2_boq_export_measurements(data.calc_results, data.spec_json, items)
    architecture = pending_items(data.spec_json, "architecture", source)
    holds = [*civil, *architecture, *pending_items(data.spec_json, "electrical"), *pending_items(data.spec_json, "door_window")]
    finishes = owner_pending_finishes(data, architecture)
    # Retain the edition and preliminary estimate already frozen on earlier runs.
    # Bind supplemental finish IDs to the very same rows after legacy serialization.
    finish_ids = [row.pop("quantity_evidence_id") for row in finishes]
    prices = [_price(row, rooms) for row in items]
    pending = [
        {"ref": _identity(row), "name": _name(row, rooms), "quantity": row.get("quantity"),
         "unit": row.get("unit"), "amount": None, "status": "UNPRICED",
         "reason": pending_reason(row),
         "discipline": row.get("discipline") or ("civil" if _identity(row) else "architecture")}
        for row in [*holds, *finishes]
    ]
    finish_rows = list(zip(pending[len(holds):], finish_ids, strict=True))
    scope = _scope(data, source)
    expected = Counter(_identity(row) for row in source)
    observed = Counter(_identity(row) for row in [*items, *holds])
    by_id = {_identity(row): row for row in source}
    from app.services.calculators.estimate_reference import draft_reference, reference_for, regional_reference

    book = data.spec_json.get("estimate_reference_book")
    missing = sorted(set(expected) - set(observed))
    conflicts = {key for key in expected.keys() | observed.keys()
                 if not key or expected[key] > 1 or observed[key] > 1 or (source and key not in expected)}
    for row in [*items, *holds]:
        key = _identity(row)
        ref = by_id.get(key)
        if ref and (row.get("unit") != ref.get("unit")
                    or Decimal(str(row.get("quantity"))) != Decimal(str(ref.get("quantity")))
                    or row.get("discipline", ref.get("discipline")) != ref.get("discipline")):
            conflicts.add(key)
        snap = row.get("price_snapshot") or {}
        if snap.get("unit_price") is not None and Decimal(str(snap["unit_price"])) != Decimal(str(row["unit_price_thb"])):
            conflicts.add(key)
    for item in items:
        snapshot_id = (item.get("price_snapshot") or {}).get("quantity_evidence_id")
        amount = line_total_thb(item["quantity"], item["unit_price_thb"])
        if (snapshot_id is not None and snapshot_id != _identity(item)
                or Decimal(str(item["total_price_thb"])) != Decimal(str(amount))):
            conflicts.add(_identity(item))
    supplements: dict[str, Any] = {}
    provisional_pumps: list[dict[str, Any]] = []
    for held, detail in zip([*holds, *finishes], pending, strict=True):
        original = by_id.get(_identity(held))
        reference = reference_for(book, held, original)
        if not reference and not missing and not conflicts:
            reference = draft_reference(book, held, original, data.spec_json, data.calc_results)
        if reference:
            detail["comparison"] = reference
        if source and not missing and not conflicts and data.spec_json.get("regional_cost_reference"):
            regional = regional_reference(held, original, data.spec_json, data.calc_results, reference)
            if include_supplement and not regional and detail["ref"] and original:
                from app.services.calculators.estimate_reference import review_supplement

                extra = review_supplement(held, original, data.spec_json, data.calc_results, reference)
                if extra:
                    supplements[detail["ref"]] = extra
            if regional:
                detail["regional_reference"] = regional
                if (data.spec_json.get("public_price_reference") or data.spec_json.get("muji_quantity_review_version") == 1
                        or (data.spec_json.get("hip_quantity_review_version") == 1
                            and regional["code"] in {"STR-CONC-240", "STR-FORMWORK"})):
                    detail["reason"] = f"มีราคากลางเทียบ {regional['code']} แยกจากยอดรอยืนยันราคาโครงการ"
            elif held.get("section") == "roof_covering":
                detail["reason"] = (
                    "รอยืนยันสเปกวัสดุมุงและพื้นที่หักซ้อนหลังคาหลักกับส่วนต่อเติม"
                    if held.get("net_geometric_area_m2") is None
                    else "ยังไม่มีราคาตรงกับสเปกวัสดุมุงและรูปทรงที่ตรวจสอบได้"
                )
            elif held.get("kind") == "pump":
                detail["reason"] = "รอรุ่นปั๊มที่ตรงกับโหลดและกราฟอัตราการไหลเทียบกับเฮด"
                duty = ((data.calc_results.get("sanitary") or {}).get("pump_basis") or {}).get("duty")
                rating = (original or {}).get("required_rating") or {}
                if (duty and duty.get("code") and duty.get("input_w")
                        and duty["input_w"] == rating.get("power_w")):
                    provisional_pumps.append(detail)
            elif held.get("kind") == "branch_breaker":
                detail["reason"] = "ไม่มีราคาเทียบที่ตรงกับชนิดตู้ ขั้ว พิกัด และการป้องกันของวงจร"
            elif held.get("kind") == "ventilation_fan":
                detail["reason"] = "รอยืนยันรุ่นพัดลม ฝาครอบภายนอก ช่องเจาะผนัง และค่าติดตั้ง"
            elif held.get("kind") == "air_conditioner":
                detail["reason"] = "รอขนาดและโหลดเครื่องปรับอากาศที่ตรงกับห้องและวงจร"
    if missing or conflicts:
        for row in scope:
            row.pop("comparison", None)
    for key in missing:
        scope.append(dict(ref=key, name=by_id[key].get("description") or "งานที่ตกหล่น",
                          quantity=by_id[key].get("quantity"), unit=by_id[key].get("unit"),
                          status="MISSING", reason="มีปริมาณต้นทางแต่ไม่มีแถวราคาหรือรายการรอราคา", amount=None))
    if not source:
        scope.append(dict(ref="boq", name="ทะเบียนปริมาณ", reason="ไม่มีทะเบียนสำหรับตรวจย้อนกลับ",
                          status="UNMEASURED", quantity=None, unit=None, amount=None))
    regions = {"TH-CENTRAL": "ภาคกลาง", "TH-BANGKOK": "กรุงเทพฯ", "TH-PHETCHABUN": "เพชรบูรณ์"}
    vat_labels = {"VAT_INCLUDED": "รวมภาษีแล้ว", "VAT_EXCLUDED": "ยังไม่รวมภาษี",
                  "DIRECT_COST_BEFORE_FACTOR_F": "ต้นทุนก่อนคูณ Factor F"}
    for price in prices:
        price["region_label"] = regions.get(price["region"], price["region"])
        price["source_unit_label"] = UNITS.get(price["source_unit"], price["source_unit"])
        price["vat_label"] = vat_labels.get(price["vat_basis"], "ตรวจฐานภาษีจากบัญชีราคา")
    for rowset in (prices, pending, scope):
        for entry in rowset:
            unit = entry["unit"]
            entry["unit_label"] = UNITS.get(unit, unit) if unit is not None else None
        rowset.sort(key=lambda row: (row["ref"], row["name"], _digest(row)))
    subtotal = sum_thb(row["total_price_thb"] for row in items)
    included = included_amount(items)
    vat = additional_vat(subtotal, included)
    draft = {}
    if "preliminary_price_book" in data.spec_json:
        draft["preliminary_estimate"] = _preliminary_estimate(
            data, pending, scope, bool(source) and not missing and not conflicts,
        )
        if ("preliminary_estimate" in data.spec_json and not data.spec_json.get("engineer_overrides")
                and data.spec_json["preliminary_estimate"] != draft["preliminary_estimate"]):
            raise ValueError("Preliminary workbook differs from the frozen design run")
    run = str(data.design_run_id)
    edition = _digest([run, sorted(_digest(item) for item in items),
                       sorted(_digest(item) for item in source), pending, scope, book])
    region = (data.spec_json.get("preliminary_basis") or {}).get("region") or {}
    # Added after the edition so that a saved run keeps the edition printed on its documents.
    for finish, identity in finish_rows:
        finish["ref"] = identity
    for row in scope:
        if row["status"] == "MISSING":
            # The measured source names the discipline. Source rows that disagree name none.
            named = {item.get("discipline") for item in source if _identity(item) == row["ref"]}
            if len(named) == 1 and all(named):
                row["discipline"] = named.pop()
    comparison_data = None
    if source and not missing and not conflicts and "public_price_reference" in data.spec_json:
        from app.services.calculators.public_price_reference import public_comparison

        comparison_data = public_comparison(
            data.spec_json, data.calc_results, pending, by_id, {_identity(row): row for row in holds},
        )
        if comparison_data:
            edition = _digest([edition, data.spec_json["public_price_reference"], comparison_data["matches"]])
    budget = data.spec_json.get("boq_budget") if not data.spec_json.get("engineer_overrides") else None
    classes: dict[Any, str] = {_identity(row): pending_class(row) for row in holds}
    for row in pending:
        row["price_class"] = ("CENTRAL_REFERENCE" if "regional_reference" in row
                              else classes.get(row["ref"], "SOURCE_PENDING"))
    result = {
        **({"public_comparison": comparison_data} if comparison_data else {}),
        **({"boq_budget": budget} if budget else {}),
        **({"supplemental_references": supplements} if supplements else {}),
        **draft, "draft_region": region.get("region_code"),
        "run": run, "edition": edition, "source_count": len(source),
        "comparison_count": sum("comparison" in row for row in [*pending, *scope]),
        "priced_count": len(items), "pending_count": len(pending), "pending": pending,
        "pending_breakdown": {"measured": len(holds), "finishes": len(finishes)},
        "prices": prices, "scope": scope, "unmatched_ids": missing, "conflicts": sorted(conflicts),
        "scope_open_count": sum(row["status"] not in {"EXCLUDED", "NOT_APPLICABLE", "INCLUDED"} for row in scope),
        "status": "INCOMPLETE" if conflicts or missing or not source else "PRELIMINARY",
        "subtotal_thb": subtotal, "included_thb": included, "vat_thb": vat,
        "priced_total_thb": sum_thb((subtotal, vat)),
    }
    if replay_budget:
        from app.services.price_review import verify_budget

        verify_budget(data, result, budget)
    # Keep the original reason in the frozen edition. The PDF, BOQ and review
    # share this clarification only after replay of the saved price decisions.
    for detail in provisional_pumps:
        detail["reason"] = "มีรุ่นเบื้องต้น รอยืนยันราคาโครงการ สเปก กราฟ Q-H และโหลดวงจร"
    if budget and budget.get("pricing_summary") and replay_budget:
        result["assumption_document"] = _assumption_document(result)
    return result


def _assumption_document(review: dict[str, Any]) -> dict[str, Any]:
    """Give the companion writer untouched, ungrouped text and price evidence per reference."""
    from copy import deepcopy

    budget = review["boq_budget"]
    return {
        "schema": "boq-assumptions/1", "run": budget["run"], "status": budget["status"],
        "notice": "PRELIMINARY / NOT FOR CONSTRUCTION · Engineering HOLD",
        "budget": deepcopy(budget),
        "project_prices": deepcopy(review["prices"]),
        "pending": deepcopy(review["pending"]),
        "scope": deepcopy(review["scope"]),
        "print_changes": [],
    }


def _print_estimate_terms(book: Any, review: dict[str, Any]) -> None:
    """Clarify known estimate phrases in printed text. Leave formulas, metadata and cautions intact."""
    payload = review.get("assumption_document")
    budget = review.get("boq_budget") or {}
    if (not payload or not budget.get("pricing_summary") or payload["run"] != budget["run"]
            or budget.get("unmatched") or budget.get("equipment_gaps")):
        return
    columns = {
        "BOQ-ARCH": (10,), "รหัสพื้นรายห้อง": (1,), "เทียบแถว 2570": (1,),
        "ราคากลาง 6 ภาค": (1, 13), "ตรวจขอบเขตงบ": (2, 7), "งบประมาณทั้งหลัง": (1, 10),
        "งบเพิ่มงานโครงสร้าง": (1, 10), "ราคาเปรียบเทียบ": (1,), "ขอบเขตงาน": (3, 6),
    }
    substitutions = (
        ("รอยืนยันราคาโครงการ", "ใช้ราคาอ้างอิงสำหรับประมาณการ"),
        ("รอยืนยันค่าช่องเจาะผนังและทับหลังกับช่าง", "ตรวจค่าช่องเจาะผนังและทับหลังกับช่างก่อนสั่งงาน"),
        ("รอยืนยันเสา แผ่นฐาน และสมอตามแบบ", "ตรวจเสา แผ่นฐาน และสมอตามแบบก่อนติดตั้ง"),
        ("รอยืนยันรายละเอียดและใบเสนอราคา", "รายละเอียดและราคาตามสมมติฐาน"),
        ("รอยืนยันรุ่นให้เข้ากับตู้", "ตรวจรุ่นให้เข้ากับตู้ก่อนติดตั้ง"),
        ("รอยืนยันชนิดบาน", "อ้างอิงชนิดบานตามสมมติฐาน"),
        ("รอยืนยันชนิด ", "สมมติชนิด "),
        ("รอทวนรุ่นตู้และอุปกรณ์", "ตรวจรุ่นตู้และอุปกรณ์ก่อนติดตั้ง"),
        ("รอใบเสนอราคาตามรุ่นจริง", "ใช้ราคาเทียบตามรุ่นอ้างอิง"),
        ("รอชนิดผิวและระดับดินจริง", "ขึ้นกับชนิดผิวและระดับดินจริง"),
        ("รอผลเจาะดิน", "ต้องอ้างอิงผลเจาะดิน"),
        ("รอเลือกวัสดุ", "ใช้วัสดุอ้างอิง"),
        ("รอเลือกระบบ", "ใช้ระบบอ้างอิง"),
        ("ยังรอราคาจริง ไม่รวมในยอด", "ราคาเทียบสำหรับตรวจสอบ ไม่รวมในยอด"),
        ("ปริมาณรวมส่วนที่รอราคา", "ปริมาณรวมส่วนที่ใช้ราคาอ้างอิง"),
        ("รายการรอราคา", "รายการเทียบราคา"),
        ("รอราคาโครงการ", "ราคาอ้างอิง"),
    )
    for sheet in book.worksheets:
        if sheet.title not in columns or sheet.sheet_state != "visible":
            continue
        for cells in sheet.iter_rows():
            for cell in cells:
                if cell.column not in columns[sheet.title] or cell.data_type != "s" or not cell.value:
                    continue
                text = cell.value
                for phrase, revised in substitutions:
                    text = text.replace(phrase, revised)
                if text != cell.value:
                    payload["print_changes"].append({
                        "sheet": sheet.title, "cell": cell.coordinate, "original": cell.value, "printed": text,
                    })
                    cell.value = text
                    cell.data_type = "s"


def regional_comparison_rows(review: dict[str, Any]) -> list[dict[str, Any]]:
    """Validate the frozen comparison once for both the owner PDF and the BOQ."""
    from app.services.calculators.estimate_reference import preliminary_price_data, regional_cost_basis, regional_factors

    draft = review.get("preliminary_estimate")
    price_data = preliminary_price_data() if draft else None
    rows = [x for x in review["pending"] if "regional_reference" in x]
    if draft:
        if draft["status"] != "PRELIMINARY":
            return []
        rows.extend(dict(x, status="UNPRICED") for x in review["scope"] if "regional_reference" in x)
    if not rows or review["status"] != "PRELIMINARY" or review["conflicts"] or review["unmatched_ids"]:
        return []
    # Validate the whole cache before modifying either the workbook or its formula registry.
    for item in rows:
        basis = item["regional_reference"]
        if (not isinstance(basis, dict) or item.get("status") != "UNPRICED" or item.get("amount") is not None
                or not isinstance(basis.get("code"), str) or not isinstance(basis.get("note"), str)
                or basis != regional_cost_basis(basis["code"], item.get("quantity"), basis["note"], price_data)
                or ("unit" in item and item["unit"] != {"set": "each", "ea": "each"}.get(basis["unit"], basis["unit"]))):
            raise ValueError("Regional comparison differs from the pinned unit or amount")
    factors = regional_factors()
    if draft and (len(rows) != draft["matched_rows"] or any(
        sum_thb(row["regional_reference"]["totals"][key] for row in rows) != draft["regional_subtotals_thb"][key]
        for key in factors
    )):
        raise ValueError("Preliminary workbook differs from the runtime estimate")
    return rows


def regional_labels(review: dict[str, Any]) -> dict[str, str]:
    names = {"central_bkk": "กลาง / กทม.", "north": "เหนือ", "northeast": "อีสาน",
             "east": "ตะวันออก", "west": "ตะวันตก", "south": "ใต้"}
    selected = review.get("draft_region")
    if selected in names:
        names[selected] += " (เลือก)"
    return names


def _attach_regional_reference(book, review, caches, scope="ทั้งโครงการ"):
    """Show six independent draft subtotals without links into the priced forms."""
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.datavalidation import DataValidation
    from app.services.calculators.estimate_reference import regional_factors
    from app.services.generators.thai_boq_forms import _text

    rows = regional_comparison_rows(review)
    if not rows:
        return
    factors = regional_factors()
    selected = review.get("draft_region")
    names = regional_labels(review)
    sheet = book.create_sheet("ราคากลาง 6 ภาค")
    cache: dict[str, float | str] = {}
    caches[sheet.title] = cache
    labels = [
        f"PRELIMINARY   /   ราคากลางอ้างอิง 6 ภาค   •   ฐาน กทม. ไตรมาส 2/2569   •   {review['edition'][:8].upper()}",
        f"{scope} • เทียบได้ {len(rows)} รายการตามปริมาณที่ตรวจได้   •   บาทก่อน VAT   •   แยกจากยอด ปร.4 และ ปร.5   •   ไม่ใช่ราคาอนุมัติ",
        "แก้ค่าวัสดุและค่าแรงต่อหน่วยในช่องสีฟ้าเพื่อจำลองงบ   •   เทียบตามพิกัดและประเภทตู้   •   การแก้ไขอยู่ในเล่มนี้เท่านั้น",
    ]
    for i, label in enumerate(labels, 1):
        sheet.merge_cells(start_row=i, end_row=i, start_column=1, end_column=13)
        _text(sheet, i, 1, label)
    sheet.append(["รายการตามร่าง", "รหัสอ้างอิง", "ปริมาณ", "หน่วย", "วัสดุ", "แรง",
                  *(names[k] for k in factors), "ขอบเขตเทียบและที่มา"])
    for pos, label in enumerate(("ตัวคูณวัสดุ", "ตัวคูณค่าแรง")):
        sheet.append([label, None, None, None, None, None, *(v[pos] for v in factors.values())])
    first, end = 7, len(rows) + 6
    for i, row in enumerate(rows, first):
        ref = row["regional_reference"]
        unit = {"set": "ชุด", "ea": "ตัว", "kg": "กก.", "m2": "ตร.ม.", "m": "ม.",
                "room": "ห้อง", "m3": "ลบ.ม."}[ref["unit"]]
        for col, value in ((1, row["name"]), (2, ref["code"]), (4, unit),
                           (13, ref["note"] + " · " + ref["source"])):
            _text(sheet, i, col, value)
        sheet.cell(i, 3, row["quantity"])
        sheet.cell(i, 5, ref["material"])
        sheet.cell(i, 6, ref["labour"])
        for j, region in enumerate(factors, 7):
            c = get_column_letter(j)
            sheet[f"{c}{i}"] = (
                f'=IF(AND(COUNT($C{i},$E{i},$F{i},{c}$5,{c}$6)=5,$C{i}>0,$E{i}>0,$F{i}>=0,'
                f'{c}$5>0,{c}$6>0),ROUND($C{i}*($E{i}*{c}$5+$F{i}*{c}$6),2),"ตรวจราคา")'
            )
            cache[f"{c}{i}"] = ref["totals"][region]
    total = end + 1
    sheet.merge_cells(start_row=total, end_row=total, start_column=1, end_column=6)
    _text(sheet, total, 1, "รวมเฉพาะแถวอ้างอิงก่อน VAT (บาท)")
    for col in range(7, 13):
        c = get_column_letter(col)
        address = f"{c}{total}"
        sheet[address] = f'=IF(COUNT({c}{first}:{c}{end})={len(rows)},ROUND(SUM({c}{first}:{c}{end}),2),"ตรวจราคา")'
        cache[address] = sum_thb(cache[f"{c}{i}"] for i in range(first, total))
    for col, op in (("E", "greaterThan"), ("F", "greaterThanOrEqual")):
        validation = DataValidation(type="decimal", operator=op, formula1="0", allow_blank=False)
        validation.showErrorMessage = True
        validation.errorTitle = "ตรวจราคา"
        validation.error = "ค่าวัสดุต้องมากกว่าศูนย์ ค่าแรงต้องไม่ติดลบ"
        sheet.add_data_validation(validation)
        validation.add(f"{col}{first}:{col}{end}")
    for idx, width in enumerate((40, 24, 13, 9, 14, 14, 17, 17, 17, 17, 17, 17, 46), 1):
        sheet.column_dimensions[get_column_letter(idx)].width = width
    for idx, cells in enumerate(sheet.iter_rows(), 1):
        sheet.row_dimensions[idx].height = 82 if first <= idx <= end else 32 if idx <= 4 or idx == total else 24
        dark = idx in (1, 4, total)
        for cell in cells:
            editable = first <= idx <= end and cell.column in (5, 6)
            fill = "193B4A" if dark else "DFF1FF" if editable else "EDF5F4" if idx % 2 else "FFFFFF"
            if selected in names and cell.column == 7 + list(factors).index(selected) and idx >= 4:
                fill = "116356" if dark else "D6F4E8"
            cell.fill = PatternFill("solid", fgColor=fill)
            cell.font = Font(name="Sarabun", size=14 if idx == 1 else 11, bold=dark or editable,
                             color="FFFFFF" if dark else "0050AA" if editable else "153343")
            cell.alignment = Alignment(wrap_text=True, vertical="center")
            if idx > 4 and cell.column in (3, 5, 6, 7, 8, 9, 10, 11, 12):
                cell.number_format = "#,##0.000" if cell.column == 3 else "#,##0.00"
    sheet.freeze_panes = "C7"
    sheet.print_title_rows = "1:6"
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.paperSize = sheet.PAPERSIZE_A3
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.print_area = f"A1:M{total}"


def _attach_public_rates(book: Any, review: dict[str, Any], whole_house: bool, disciplines) -> None:
    """Keep original source units and alternatives visible, without formulas into Pr.4/Pr.5."""
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    from app.services.generators.thai_boq_forms import _text

    public = review.get("public_comparison")
    if not public:
        return
    pending = [r for r in review["pending"] if whole_house or r["discipline"] in disciplines]
    picks = public["matches"]
    used = {key for row in pending for key in picks.get(row["ref"], [])}
    if not whole_house and not used:
        return
    origin = "ฐานข้อมูล" if public["origin"] == "database" else "สำเนาตรวจแฮช"
    title = "ทั้งโครงการ" if whole_house else "เฉพาะหมวดนี้"
    hit = sum(row["ref"] in picks for row in pending)
    book["metadata"].append(["public_price_version", public["version"]])
    book["metadata"].append(["public_price_origin", public["origin"]])

    def prepare(name, columns, widths):
        sheet = book.create_sheet(name)
        end = get_column_letter(len(columns))
        for i, label in enumerate((
            f"{title} • อัตราเทียบปี 2570 และโครงการรัฐปี 2569 • {origin} • {price_edition(public['version'])}",
            f"เทียบได้อย่างน้อยบางส่วน {hit}/{len(pending)} แถว • ห้ามบวกตัวเลือกซ้ำ • ไม่รวมในยอด ปร.4 และ ปร.5",
            "หน่วยตามเอกสารต้นทาง • ราคาเป็นบาท • ช่องว่างคือไม่มีข้อมูลแยก • ตรวจสเปก พื้นที่และภาษีก่อนใช้",
        ), 1):
            sheet.merge_cells(f"A{i}:{end}{i}")
            _text(sheet, i, 1, label)
        sheet.append(columns)
        for column, width in enumerate(widths, 1):
            sheet.column_dimensions[get_column_letter(column)].width = width
        sheet.freeze_panes = "C5"
        sheet.print_title_rows = "1:4"
        sheet.page_setup.orientation = "landscape"
        sheet.page_setup.paperSize = sheet.PAPERSIZE_A3
        sheet.sheet_properties.pageSetUpPr.fitToPage = True
        sheet.page_setup.fitToWidth = 1
        sheet.page_setup.fitToHeight = 0
        sheet.sheet_view.showGridLines = False
        return sheet

    def style(sheet):
        end = get_column_letter(sheet.max_column)
        sheet.print_area = f"A1:{end}{sheet.max_row}"
        sheet.auto_filter.ref = f"A4:{end}{sheet.max_row}"
        for i, row in enumerate(sheet.iter_rows(), 1):
            sheet.row_dimensions[i].height = 27 if i <= 4 else 64
            dark = i in (1, 4)
            for cell in row:
                is_link = cell.hyperlink is not None
                cell.font = Font(name="Sarabun", size=11, bold=dark, underline="single" if is_link else None,
                                 color="FFFFFF" if dark else "006963" if is_link else "163349")
                cell.fill = PatternFill("solid", fgColor="193E52" if dark else "ECF5F3" if i % 2 == 0 else "FFFFFF")
                cell.alignment = Alignment(vertical="center", wrap_text=True)

    sheet = prepare("อัตรารัฐ 2570",
                    ["รหัส", "รายการ", "หน่วย", "วัสดุ", "แรง", "ราคา/หน่วย", "ฐานราคา", "ภาษี", "วันเอกสาร", "ที่มา", "ข้อจำกัด"],
                    (15, 36, 10, 14, 13, 15, 18, 15, 15, 36, 37))
    labels = {"MATERIAL_AND_LABOR": "วัสดุและแรง", "PACKAGE": "รวมติดตั้ง", "MATERIAL_ONLY": "เฉพาะวัสดุ",
              "LABOR_ONLY": "เฉพาะแรง"}
    for code, rate in sorted(public["rates"].items()):
        if not whole_house and code not in used:
            continue
        sheet.append([code, rate["name"], rate["unit"], rate["material"], rate["labor"], rate["price"],
                      labels[rate["basis"]], rate["vat"], rate["date"], rate["source"], rate["note"]])
        sheet.cell(sheet.max_row, 10).hyperlink = rate["url"]
        for column in (4, 5, 6):
            sheet.cell(sheet.max_row, column).number_format = "#,##0.00"
    style(sheet)

    links = prepare("เทียบแถว 2570",
                    ["รายการรอราคา", "ปริมาณ", "หน่วยแบบ", "รหัสเทียบ", "ราคา/หน่วยต้นทาง", "หน่วยราคา", "ขอบเขตและข้อจำกัด",
                     "เหล็ก บาท/กก.", "เทียบเหล็ก (บาท)"],
                    (46, 13, 11, 17, 22, 13, 48, 16, 20))
    for row in pending:
        codes = picks.get(row["ref"], [])
        i = links.max_row + 1
        _text(links, i, 1, row["name"])
        links.cell(i, 2, row["quantity"])
        _text(links, i, 3, row["unit_label"])
        if not codes:
            _text(links, i, 7, "ไม่มีคู่ในเล่มนี้ ตรวจรหัสและพิกัดจริง คงราคาเทียบเดิมถ้ามี")
            continue
        entries = [public["rates"][key] for key in codes]
        for col, values in (
            (4, codes), (5, [f"{r['price']:,.2f}" for r in entries]),
            (6, [r["unit"] for r in entries]), (7, [r["note"] for r in entries]),
        ):
            _text(links, i, col, "\n".join(values))
        if steel := public["rebar"].get(row["ref"]):
            links.cell(i, 8, steel["per_kg_thb"]).number_format = "#,##0.00"
            links.cell(i, 9, steel["comparison_thb"]).number_format = "#,##0.00"
    style(links)


def _heater_notes(review: dict[str, Any]) -> str:
    """The model behind the heater price of this Run, for the rows that charge its installation apart."""
    notes = {heater_price_note(row.get("code"), row.get("source_url")) for row in review["prices"]}
    return " · ".join(sorted(notes - {""}))


def _attach_budget(workbook: Any, review: dict[str, Any]) -> None:
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    budget = review["boq_budget"]
    if budget.get("pipe_accessories"):
        detail = workbook.create_sheet("จุดติดตั้งอุปกรณ์ท่อ")
        detail.sheet_view.showGridLines = False
        detail.freeze_panes = "C2"
        detail.sheet_properties.pageSetUpPr.fitToPage = True
        detail.page_setup.orientation = "landscape"
        detail.page_setup.paperSize = detail.PAPERSIZE_A3
        detail.page_setup.fitToWidth = 1
        detail.page_setup.fitToHeight = 0
        detail.print_title_rows = "1:1"
        detail.append(["รหัสจุด", "รหัสปริมาณ", "ชนิด", "แนวท่อ", "X (ม.)", "Y (ม.)", "Z (ม.)",
                       "วัสดุอ้างอิง (บาท/จุด)", "วัสดุและขนาด (มม.)", "ระยะสูงสุด (ม.)"])
        for part in budget["pipe_accessories"]:
            detail.append([part["id"], part["ref"], part["kind"], ", ".join(part["pipe_ids"]),
                           *part["xyz_m"], part["material_thb"],
                           f"{part['material']} " + "/".join(str(d) for d in part["sizes_mm"]),
                           part.get("spacing_limit_m")])
            detail.cell(detail.max_row, 8).hyperlink = part["price_url"]
            if part.get("spacing_source"):
                detail.cell(detail.max_row, 10).hyperlink = part["spacing_source"]
        for col, width in enumerate((47, 20, 22, 55, 14, 14, 14, 23, 30, 20), 1):
            detail.column_dimensions[get_column_letter(col)].width = width
        detail.auto_filter.ref = detail.dimensions
        for i, cells in enumerate(detail.iter_rows(), 1):
            detail.row_dimensions[i].height = 45
            for cell in cells:
                if cell.data_type == "f":
                    cell.data_type = "s"
                cell.alignment = Alignment(vertical="center", wrap_text=True)
                cell.font = Font(name="Sarabun", size=11, bold=i == 1, color="FFFFFF" if i == 1 else "143A48")
                cell.fill = PatternFill("solid", fgColor="193B4A" if i == 1 else "EAF4F2" if i % 2 == 0 else "FFFFFF")

    if budget.get("scope_resolution"):
        trace = workbook.create_sheet("ตรวจขอบเขตงบ")
        trace.sheet_view.showGridLines = False
        trace.freeze_panes = "C4"
        trace.sheet_properties.pageSetUpPr.fitToPage = True
        trace.page_setup.orientation = "landscape"
        trace.page_setup.paperSize = trace.PAPERSIZE_A3
        trace.page_setup.fitToWidth = 1
        trace.page_setup.fitToHeight = 0
        trace.print_title_rows = "1:3"
        trace.merge_cells("A1:G1")
        trace["A1"] = f"ตรวจความครบถ้วนของงบเบื้องต้น • {budget['status']} • ไม่บวกซ้ำกับงบทั้งหลัง"
        trace.merge_cells("A2:G2")
        trace["A2"] = f"Run {budget['run']} • สถานะโครงการและการตั้งงบแยกกัน • INCLUDED รวมในแถวที่ระบุแล้ว"
        trace.append(["รหัสปริมาณ", "รายการ", "ปริมาณ", "หน่วย", "สถานะโครงการ", "การตั้งงบ", "รหัสหรือเหตุผล"])
        for row in budget["scope_resolution"]:
            trace.append([row[key] for key in ("ref", "name", "quantity", "unit", "project_state", "budget_state", "basis")])
        for col, width in enumerate((49, 46, 16, 10, 23, 23, 56), 1):
            trace.column_dimensions[get_column_letter(col)].width = width
        trace.auto_filter.ref = f"A3:G{trace.max_row}"
        for i, cells in enumerate(trace.iter_rows(), 1):
            trace.row_dimensions[i].height = 35 if i <= 3 else 55
            for cell in cells:
                if cell.data_type == "f":
                    cell.data_type = "s"
                cell.font = Font(name="Sarabun", size=11, bold=i <= 3, color="FFFFFF" if i <= 3 else "162637")
                cell.alignment = Alignment(vertical="center", wrap_text=True)
                cell.fill = PatternFill("solid", fgColor="193B4A" if i <= 3 else "F1F6F5" if i % 2 else "FFFFFF")

    _budget_rows(workbook, review)


def _budget_rows(workbook: Any, review: dict[str, Any], *, structure: bool = False) -> None:
    """Print a subset of the frozen whole-house budget without repricing it or adding tax again."""
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    budget = review["boq_budget"]
    items = budget["items"]
    if structure:
        items = [r for r in items if r["group"] == "formwork" or r["ref"].startswith("boq.civil_v2.")]
        if not items:
            return
    sheet = workbook.create_sheet("งบเพิ่มงานโครงสร้าง" if structure else "งบประมาณทั้งหลัง")
    sheet.sheet_view.showGridLines = False
    sheet.freeze_panes = "C8"
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.paperSize = sheet.PAPERSIZE_A3
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.print_title_rows = "1:7"
    for col, width in enumerate((37, 23, 12, 11, 15, 15, 16, 17, 22, 45, 44, 34, 43), 1):
        sheet.column_dimensions[get_column_letter(col)].width = width
    incomplete = bool(budget["unmatched"])
    top = (
        ("ยอดเฉพาะส่วนที่มีอัตรารวมภาษี • INCOMPLETE" if incomplete else "งบประมาณเบื้องต้นรวมภาษี • PROVISIONAL",
         budget["budget_total_thb"]),
        ("ยอดโครงการเดิมรวมภาษี", budget["project_total_thb"]),
        ("ประมาณการเพิ่มตามตารางและค่าเผื่อ", budget["subtotal_thb"]),
        ("ภาษีเพิ่มเฉพาะส่วนที่ยังไม่รวมภาษี", budget["vat_thb"]),
    )
    if structure:
        measured = sum_thb(r["total_price_thb"] for r in items if r["group"] == "measured")
        formwork = sum_thb(r["total_price_thb"] for r in items if r["group"] == "formwork")
        top = (
            ("งบเพิ่มงานโครงสร้าง • PROVISIONAL (บาท)", sum_thb((measured, formwork))),
            ("ตามปริมาณ ปร.4 ที่ขาดราคาโครงการ", measured),
            ("แบบหล่อรายชิ้นเพิ่มเติม นอกยอด ปร.4", formwork),
            ("รวมเฉพาะส่วนที่มีอัตรา • INCOMPLETE" if incomplete else "งบทั้งหลังรวมภาษี รวมส่วนนี้แล้ว (บาท)",
             budget["budget_total_thb"]),
        )
    for pos, (title, value) in enumerate(top, 1):
        sheet.merge_cells(start_row=pos, end_row=pos, start_column=1, end_column=3)
        sheet.merge_cells(start_row=pos, end_row=pos, start_column=4, end_column=6)
        sheet.cell(pos, 1, title)
        sheet.cell(pos, 4, value).number_format = "#,##0.00"
    for pos, label in enumerate((
        f"Run {budget['run']} • {budget['region']} • เพิ่ม {len(items)} แถว • ขาด {len(budget['unmatched'])} แถว",
        "แสดงส่วนที่เพิ่มจากยอดโครงการ • ราคาประมาณใช้วางงบเท่านั้น • VAT ไม่ระบุถือเป็นราคาก่อนภาษี • ห้ามบวกแผ่นนี้ซ้ำกับยอดรวม",
    ), 5):
        sheet.merge_cells(start_row=pos, end_row=pos, start_column=1, end_column=13)
        sheet.cell(pos, 1, label)
    heater = _heater_notes(review)
    sheet.append(["รายการเพิ่มเติม", "รหัสเทียบ", "ปริมาณ", "หน่วย", "วัสดุ/หน่วย", "แรง/หน่วย", "ราคา/หน่วย",
                  "รวม (บาท)", "ฐาน VAT", "วิธีประมาณ", "แหล่งราคา", "รุ่น", "รหัสปริมาณ"])
    for item in items:
        sheet.append([item[key] for key in ("name", "code", "quantity", "unit", "material_thb", "labor_thb",
                      "unit_price_thb", "total_price_thb", "vat_basis", "basis", "source", "version", "ref")])
        if item["code"] == "HEATER-INSTALL" and heater:
            # The frozen line holds the installation only. Its machine is priced in the project rows.
            sheet.cell(sheet.max_row, 10, f"{item['basis']} · {heater}")
        if item.get("url"):
            sheet.cell(sheet.max_row, 11).hyperlink = item["url"]
    sheet.auto_filter.ref = f"A7:M{sheet.max_row}"
    for pos, cells in enumerate(sheet.iter_rows(), 1):
        sheet.row_dimensions[pos].height = 26 if pos <= 7 else 70
        head = pos in (1, 7)
        fill = PatternFill("solid", fgColor="193B4A" if head else "EAF4F2" if pos % 2 == 0 else "FFFFFF")
        for cell in cells:
            if cell.data_type == "f":
                cell.data_type = "s"
            cell.fill = fill
            cell.font = Font(name="Sarabun", size=11, bold=head or cell.column == 8,
                             color="FFFFFF" if head else "143A48")
            cell.alignment = Alignment(vertical="center", wrap_text=True)
            if pos > 7 and cell.column in (3, 5, 6, 7, 8):
                cell.number_format = "#,##0.00" if cell.column == 8 else "#,##0.00####"


def attach_estimate_review(
    book: Any, review: dict[str, Any], whole_house: bool, caches: dict[str, dict[str, float | str]],
    *, disciplines: list[str] | tuple[str, ...] = (),
) -> None:
    """Keep local editable totals separate from the immutable multi-workbook price basis."""
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    from app.services.generators.thai_boq_forms import HOUSE, PR5, UNITS, _text

    tag = review["edition"][:8].upper()
    warning = f"รุ่น {tag} · แก้ราคาในเล่มนี้ไม่อัปเดตเล่มอื่น ต้องปรับต้นทางและออกใหม่ทั้งชุด"
    for title in (PR5, HOUSE):
        if title not in book.sheetnames:
            continue
        tab = book[title]
        index = tab.max_row + 1
        tab.merge_cells(start_row=index, end_row=index, start_column=1, end_column=5)
        _text(tab, index, 1, warning)
        tab.cell(index, 1).alignment = Alignment(wrap_text=True, vertical="center")
        tab.cell(index, 1).font = Font(name="Sarabun", size=11, bold=True, color="86410C")
        tab.row_dimensions[index].height = 35
        # Capture the issued VAT-inclusive total before a recipient edits the local workbook.
        final = next(row for row in range(8, index)
                     if str(tab.cell(row, 2).value).startswith(("รวมเฉพาะรายการที่มีราคา", "รวมค่าก่อสร้างประมาณการทั้งสิ้น")))
        original = caches[title][f"E{final}"]
        if isinstance(original, str):
            # No line has a price, so there is no issued amount to compare with.
            tab.print_area = f"A1:E{index}"
            continue
        address = f"E{index + 1}"
        _text(tab, index + 1, 2, "ส่วนต่างจากยอดออกเอกสารรวมภาษี (บาท)")
        tab[address] = f"=ROUND(E{final}-{original:.2f},2)"
        tab[address].number_format = '[Red]+#,##0.00;[Red]-#,##0.00;"ตรงกับยอดเดิม"'
        caches[title][address] = 0.0
        tab.print_area = f"A1:E{index + 1}"
    for field in ("edition", "run", "status", "scope_open_count", "pending_count"):
        book["metadata"].append(["estimate_" + field, review[field]])
    _attach_public_rates(book, review, whole_house, disciplines)
    if whole_house or review.get("preliminary_estimate"):
        _attach_regional_reference(book, review, caches)
    elif disciplines:
        # The discipline workbook shows the same central rate as the whole-house workbook.
        own = [row for row in review["pending"] if row["discipline"] in disciplines]
        _attach_regional_reference(book, {**review, "pending": own}, caches, scope="เฉพาะหมวดนี้")
    if not whole_house:
        if "civil" in disciplines and review.get("boq_budget"):
            _budget_rows(book, review, structure=True)
        _print_estimate_terms(book, review)
        return
    if review.get("boq_budget"):
        _attach_budget(book, review)
    states = {"PROVISIONAL": "ราคาอ้างอิง", "VERIFIED": "ราคาตรวจแล้ว", "UNPRICED": "รอราคา",
              "INCLUDED": "รวมในแถวราคาแล้ว",
              "UNMEASURED": "ยังวัดไม่ได้", "NOT_APPLICABLE": "นอกขอบเขต", "EXCLUDED": "ยกเว้น",
              "MISSING": "ไม่มีแถว", "REVIEW": "รอตรวจวิธีวัด"}
    comparisons = [entry for entry in [*review["pending"], *review["scope"]] if entry.get("comparison")]
    if comparisons:
        sheet = book.create_sheet("ราคาเปรียบเทียบ")
        labels = (
            f"ราคาเทียบย้อนหลัง · {comparisons[0]['comparison']['edition']} · รุ่น {tag}",
            "ยังรอราคาจริง ไม่รวมในยอด ปร.4 และ ปร.5 ตรวจพื้นที่ งวดราคา สเปกและภาษีก่อนใช้",
            warning,
        )
        for idx, label in enumerate(labels, 1):
            sheet.merge_cells(start_row=idx, end_row=idx, start_column=1, end_column=8)
            _text(sheet, idx, 1, label)
        sheet.append(["รายการ", "ปริมาณ", "หน่วย", "วัสดุ/หน่วย", "แรง/หน่วย", "เทียบ (บาท)", "เอกสารอ้างอิง", "ขอบเขต"])
        for idx, entry in enumerate(comparisons, 5):
            comparison = entry["comparison"]
            quantity = comparison.get("quantity", entry["quantity"])
            labour = "ไม่รวม" if comparison["labour"] is None else comparison["labour"]
            for column, value in enumerate([entry["name"], quantity, comparison["unit"],
                                            comparison["material"], labour, comparison["amount"],
                                            comparison["source"], comparison["limit"]], 1):
                if isinstance(value, str):
                    _text(sheet, idx, column, value)
                else:
                    sheet.cell(idx, column, value).number_format = "#,##0.000" if column == 2 else "#,##0.00"
            if comparison["url"].startswith("https://"):
                sheet.cell(idx, 7).hyperlink = comparison["url"]
            if comparison.get("catalog_url"):
                sheet.cell(idx, 8).hyperlink = comparison["catalog_url"]
        for k, width in enumerate([38, 12, 9, 14, 14, 16, 37, 34], 1):
            sheet.column_dimensions[get_column_letter(k)].width = width
        for row in sheet.iter_rows():
            idx = row[0].row
            sheet.row_dimensions[idx].height = 30 if idx < 5 else 92 if row[7].hyperlink or len(str(row[7].value)) > 72 else 67
            for cell in row:
                dark = idx in (1, 4)
                cell.fill = PatternFill("solid", fgColor="193B4A" if dark else "EDF5F4" if idx % 2 else "FFFFFF")
                cell.font = Font(name="Sarabun", size=11, bold=idx < 5, color="FFFFFF" if dark else "153343")
                cell.alignment = Alignment(vertical="center", wrap_text=True)
        sheet.freeze_panes = "B5"
        sheet.print_title_rows = "1:4"
        sheet.page_setup.orientation = "landscape"
        sheet.sheet_properties.pageSetUpPr.fitToPage = True
        sheet.page_setup.fitToWidth = 1
        sheet.page_setup.fitToHeight = 0
        sheet.print_area = f"A1:H{sheet.max_row}"
    scope_note = ("วิธีวัดและขอบเขตที่รวมในราคา" if any(row["status"] == "INCLUDED" for row in review["scope"])
                  else "เหตุผลที่ยังไม่รวมยอด")
    budget = review.get("boq_budget")
    provisional = {r["ref"]: r for r in budget["items"]} if budget else {}
    covered = {r["ref"]: r for r in budget["covered"]} if budget else {}
    missing_rates = set(budget["unmatched"]) if budget else set()
    for title, rows, headers, widths in [
        ("ขอบเขตงาน", [*review["pending"], *review["scope"]],
         ("ลำดับ", "สถานะ", "รายการ", "ปริมาณ", "หน่วย", scope_note), (8, 20, 43, 14, 11, 66)),
        ("ที่มาราคา", review["prices"],
         ("ลำดับ", "ประเภท", "รายการ", "ต่อหน่วย", "หน่วย", "พื้นที่", "วันที่บันทึก", "ที่มา"),
         (8, 18, 46, 14, 10, 20, 18, 46)),
    ]:
        sheet = book.create_sheet(title)
        end = get_column_letter(len(headers))
        summary = (f"มีราคา {review['priced_count']} รายการ · รอราคา {review['pending_count']} รายการ"
                   f" · จุดตรวจนอกยอด {review['scope_open_count']} จุด · ยังไม่ใช่ราคาทั้งหลัง")
        if budget:
            summary = (f"สมุดราคาโครงการ {review['priced_count']} รายการ · งบประมาณเพิ่ม {len(provisional)} รายการ "
                       f"· ไม่มีอัตรา {len(budget['unmatched'])} รายการ · ดูยอดรวมในแผ่นงบประมาณทั้งหลัง")
        for number, label in enumerate((title+" · ทั้งโครงการ", summary, warning), 1):
            sheet.merge_cells(start_row=number, end_row=number, start_column=1, end_column=len(headers))
            _text(sheet, number, 1, label)
        sheet.append(headers)
        for idx, entry in enumerate(rows, 1):
            status = states.get(entry["status"], "รอตรวจที่มา")
            heater = heater_price_note(entry.get("code"), entry.get("source_url")) if "rate" in entry else ""
            tail = ([entry["rate"], entry["unit_label"], entry["region_label"], entry["date"],
                     f"{entry['supplier']} · {heater}" if heater else entry["supplier"]]
                    if "rate" in entry else [entry["quantity"], entry["unit_label"], entry["reason"]])
            if "rate" not in entry and entry["ref"] in missing_rates:
                status = "รออัตราอ้างอิง"
                tail[-1] = f"ยังไม่รวมในงบ · {entry['ref']} · {entry['reason']}"
            elif "rate" not in entry and entry["ref"] in provisional:
                priced = provisional[entry["ref"]]
                status = "งบเบื้องต้น"
                tail = [priced["quantity"], UNITS.get(priced["unit"], priced["unit"]),
                        f"{priced['code']} · {priced['total_price_thb']:,.2f} บาท · {priced['basis']}"]
            elif "rate" not in entry and entry["ref"] in covered:
                status = "ไม่นับซ้ำ"
                tail[-1] = covered[entry["ref"]]["basis"]
            for column, value in enumerate([idx, status, entry["name"], *tail], 1):
                if isinstance(value, str):
                    _text(sheet, idx + 4, column, value)
                elif value is not None:
                    sheet.cell(idx + 4, column, value)
            book["metadata"].append([f"{title}.{idx}", json.dumps(entry, default=str, ensure_ascii=False, sort_keys=True)])
        for k, width in enumerate(widths, 1):
            sheet.column_dimensions[get_column_letter(k)].width = width
        for row in sheet.iter_rows():
            index = row[0].row
            dark = index in (1, 4)
            sheet.row_dimensions[index].height = 29 if index <= 4 else 50
            for cell in row:
                cell.font = Font(name="Sarabun", size=11, bold=index <= 4, color="FFFFFF" if dark else "153343")
                cell.fill = PatternFill("solid", fgColor="193B4A" if dark else ("EDF5F4" if index % 2 else "FFFFFF"))
                cell.alignment = Alignment(vertical="center", wrap_text=True)
        sheet.sheet_view.showGridLines = False
        sheet.freeze_panes = "C5"
        sheet.auto_filter.ref = f"A4:{end}{sheet.max_row}"
        sheet.print_title_rows = "1:4"
        sheet.page_setup.orientation = "landscape"
        sheet.sheet_properties.pageSetUpPr.fitToPage = True
        sheet.page_setup.fitToWidth = 1
        sheet.page_setup.fitToHeight = 0
        sheet.print_area = f"A1:{end}{sheet.max_row}"
    _print_estimate_terms(book, review)
