"""Frozen price basis and measured, pending work shared by both exports."""
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP

from app.core.money import sum_thb, line_total_thb, THAI_BOQ_DEFAULT_VAT_RATE

# Printed instead of an amount. Zero baht would read as free work.
PRICE_PENDING_LABEL = "รอราคา"


def replays_early_budget(data) -> bool:
    """Only issued pilot budgets from before the wet-door and unbilled rate books."""
    spec = data.spec_json
    saved = spec.get("boq_budget")
    return (
        spec.get("boq_budget_review_version") == 1
        and not spec.get("engineer_overrides")
        and "wet_door_price_reference" not in spec
        and "unbilled_price_reference" not in spec
        and isinstance(saved, dict)
        and saved.get("version") == "pilot-budget/1"
        and saved.get("run") == str(data.design_run_id)
    )


def includes_vat(item):
    meta = (item.get("price_snapshot") or {}).get("source_meta") or {}
    return str(meta.get("vat_basis") or "").strip().upper() in {"VAT_INCLUDED", "INC_VAT_7"}


def included_amount(items):
    return sum_thb(row.get("total_price_thb", row.get("total_price", 0))
                   for row in items if not row.get("unpriced") and includes_vat(row))


def additional_vat(total, included):
    return line_total_thb(sum_thb((total, -included)), THAI_BOQ_DEFAULT_VAT_RATE)


def pending_electrical(spec):
    return pending_items(spec, "electrical")


def pending_items(spec, discipline, source=()):
    """Read measured quantities held outside the priced BOQ for this discipline."""
    # Some frozen parameter rows lack labels. Only the matching measurement
    # may supply them. Never replace the held quantity, unit or price decision.
    measured = {row["quantity_evidence_id"]: row for row in source
                if row.get("quantity_evidence_id") and row.get("discipline") == discipline}
    pending = []
    for entry in spec.get("preliminary_boq_parameter_register") or []:
        if entry.get("price_status") != "UNPRICED":
            continue
        ref = measured.get(entry.get("quantity_evidence_id"), {})
        if entry.get("discipline", ref.get("discipline")) != discipline:
            continue
        if any(key in entry and key in ref and entry[key] != ref[key] for key in ("section", "catalog_code")):
            raise ValueError("Pending BOQ item differs from the frozen source")
        if "quantity_source_ids" in ref and entry.get("source_ids") != ref["quantity_source_ids"]:
            raise ValueError("Pending BOQ source IDs differ from the frozen source")
        labels = {k: ref[k] for k in ("discipline", "description", "kind") if k in ref}
        pending.append({**labels, **entry, "unpriced": True, "price_source_status": "UNPRICED",
                        "unit_price_thb": None, "total_price_thb": None, "price_source": entry["finding"],
                        "trace_text": entry["quantity_evidence_id"]})
    return pending


def pending_finishes(wall_takeoff, finish_takeoff, source_price_status, pending=()):
    measured_rows = []
    if wall_takeoff:
        faces: dict[tuple[int, str], Decimal] = defaultdict(Decimal)
        custom_finishes = set()
        for face in wall_takeoff["rows"]:
            if face["net_area_m2"] and face["floor_number"] is not None:
                faces[face["floor_number"], face["face"]] += Decimal(str(face["net_area_m2"]))
                if (face.get("finish_code") is not None or face.get("source_status") != "preliminary"
                        or face.get("price_status") != "UNPRICED"):
                    custom_finishes.add((face["floor_number"], face["face"]))
        for (floor, face_type), area in sorted(faces.items()):
            side = "ด้านนอก" if face_type == "Exterior side" else "ด้านใน"
            measured_rows.append({
                "section": "plaster_paint", "wall_face": face_type,
                "quantity_evidence_id": f"finish.wall.{floor}.{face_type}",
                "standard_wall_finish": ((floor, face_type) not in custom_finishes
                                         and face_type in {"Room side", "Exterior side"}),
                "description": f"ฉาบและทาสีผนัง{side} ชั้น {floor} หักช่องเปิด",
                "quantity": float(area.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)),
                "unit": "m2", "unpriced": True,
            })
    if finish_takeoff:
        held_ceilings = {key for item in pending if item.get("section") == "ceiling_finish"
                         for key in item.get("source_ids") or []}
        for finish in finish_takeoff["rows"]:
            if finish["kind"] == "Roof covering":
                net_area = finish.get("net_geometric_area_m2")
                basis = "พื้นที่ผืนลาดสุทธิ" if net_area is not None else "พื้นที่ผืนลาดก่อนหักซ้อน"
                measured_rows.append({
                    "section": "roof_covering",
                    "quantity_evidence_id": f"finish.roof.{finish.get('source_id') or finish['label']}",
                    "source_id": finish.get("source_id"), "material_ref": finish.get("material_ref"),
                    "geometry_sha256": finish.get("geometry_sha256"), "net_geometric_area_m2": net_area,
                    "description": f"วัสดุมุงหลังคา {finish['label']} · {basis}",
                    "quantity": round(finish["area_m2"] if net_area is None else net_area, 3),
                    "unit": "m2", "unpriced": True,
                })
            if (finish["kind"] == "Ceiling finish" and finish["source_id"] not in source_price_status
                    and finish["source_id"] not in held_ceilings):
                measured_rows.append({
                    "section": "ceiling_finish",
                    "quantity_evidence_id": f"finish.ceiling.{finish['source_id']}",
                    "description": f"ฝ้าเพดาน {finish['label']} (ชั้น {finish['floor_number']})",
                    "quantity": round(finish["area_m2"], 3), "unit": "m2", "unpriced": True,
                })
    return measured_rows


def owner_pending_finishes(data, pending=()):
    from app.services.calculators.wall_surface_takeoff import wall_surface_takeoff
    from app.services.generators.architectural_finish_takeoff import architectural_finish_takeoff
    from app.services.generators.base import required_generator_lineage

    geometry = data.spec_json.get("architecture_geometry")
    if not geometry:
        return []
    wall = wall_surface_takeoff(geometry, lineage=required_generator_lineage(data))
    priced = {key for row in data.boq_items
              for key in (row.get("price_snapshot") or {}).get("quantity_source_ids", [])}
    return pending_finishes(wall, architectural_finish_takeoff(data), priced, pending)
