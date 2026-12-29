"""Opt-in Brief metadata. Keep it outside the NLP, RAG and calculator inputs."""

from copy import deepcopy
from typing import Any

from fastapi import HTTPException

from app.schemas.brief import CardEdits, HouseReference
from app.services.archetype_catalog import (
    find_reference_entry,
    pilot_interior_review,
    reference_capabilities,
    resolve_reference_view,
    views_manifest_digest,
)
from app.services.calculators.province_basis import province_region
from app.services.calculators.roof_site_wind import PROVINCE_CHOICES
from app.services.sanitary_products import (
    CHOICE_FIELDS, HOT_WATER_CHOICES, HOT_WATER_FIELD, choices as product_choices,
)
from app.services.soakaway import INPUT_FIELDS, PUBLIC_DRAIN_CHOICES, PUBLIC_DRAIN_FIELD, SOIL_CHOICES
from src.ai.nlp.conversation_state import ConversationState
from src.ai.rag.brief_contract import (
    ROOF_FIELD_ALIASES,
    BriefMappingResult,
    _baseline_defaults,
    _calculate_setbacks,
    _derive_structure,
    _follow_up_questions,
    _merge_engineering_defaults,
    calculated_lot_area,
    roof_input_fields,
)
from src.shared.residential_defaults import RESIDENTIAL_BRIEF_PROFILE


def resolve_reference(reference: HouseReference) -> dict[str, Any]:
    row = find_reference_entry(reference.archetype_id, reference.catalog_version)
    if row is None:
        raise HTTPException(status_code=422, detail="ไม่พบภาพหรือรุ่นคลังไม่ตรงกับร่าง")
    try:
        view, view_source = resolve_reference_view(row, reference.selected_view_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="ไม่พบมุมภาพที่เลือกในรุ่นคลังนี้") from exc
    capabilities = reference_capabilities(row) or {}
    interior = pilot_interior_review(row)
    resolved: dict[str, Any] = {
        **reference.model_dump(exclude_none=True),
        **({"interior_review": interior} if interior is not None else {}),
        "source": "user_gallery_selection",
        "status": row["visual_reference_status"],
        "image_sha256": row["image_sha256"],
        "capabilities": deepcopy(capabilities),
        "suggestions": deepcopy(row["inferred_engineering_defaults"]),
    }
    if "assumptions_status" in row:
        resolved["assumptions_status"] = row["assumptions_status"]
    if view is not None:
        resolved["selected_view_id"] = view["view_id"]
        resolved["selected_view_role"] = view["role"]
        resolved["selected_view_label_th"] = view["label_th"]
        resolved["selected_view_sha256"] = view["image_sha256"]
        resolved["selected_view_public_url"] = view["image_public_url"]
        resolved["selected_view_source"] = view_source
        resolved["view_count"] = len(row["views"])
        resolved["views_manifest_sha256"] = views_manifest_digest(row)
    return resolved


def freeze_configuration(spec: dict[str, Any], configuration: dict[str, Any]) -> None:
    if not configuration:
        return
    frozen = deepcopy(configuration)
    if reference := frozen.get("reference"):
        defaults = reference["suggestions"]
        proposed = {
            "target_house_area_m2": defaults["target_usable_area_m2"],
            "parking_count": defaults["parking_count"],
        }
        reference["overrides"] = {
            key: deepcopy(leaf) for key, value in proposed.items()
            if (leaf := spec["program"].get(key)) and leaf.get("source") in {"user", "engineer"}
            and leaf.get("value") != value
        }
    spec["brief_configuration"] = frozen


# The server owns field names, units and domains. These are individual proposals,
# never arbitrary dotted writes to the spec or an engineering approval.
YES_NO = [(True, "ใช่"), (False, "ไม่ใช่")]
SIDES = [("left", "ซ้าย"), ("right", "ขวา")]
COMPASS = [
    ("north", "เหนือ"), ("northeast", "ตะวันออกเฉียงเหนือ"), ("east", "ตะวันออก"),
    ("southeast", "ตะวันออกเฉียงใต้"), ("south", "ใต้"), ("southwest", "ตะวันตกเฉียงใต้"),
    ("west", "ตะวันตก"), ("northwest", "ตะวันตกเฉียงเหนือ"),
]
FIELDS: dict[str, tuple[str, str, str, list[Any]]] = {}


def _group(name: str, rows: list[tuple[str, str, str, list[Any]]]) -> None:
    for path, label, unit, options in rows:
        FIELDS[path] = (name, label, unit, options)


_group("บ้านและห้อง", [
    ("program.floor_count", "จำนวนชั้น", "ชั้น", []),
    ("program.bedroom_count", "ห้องนอน", "ห้อง", []),
    ("program.bathroom_count", "ห้องน้ำ", "ห้อง", []),
    ("program.occupant_count", "ผู้พักอาศัย", "คน", []),
    ("program.target_house_area_m2", "พื้นที่ใช้สอย", "ตร.ม.", []),
    ("program.budget_million_thb", "งบประมาณ", "ล้านบาท", []),
    ("program.economical_design_requested", "เน้นประหยัด", "", YES_NO),
])
_group("ที่ดินและทิศ", [
    ("site.province", "จังหวัด", "", PROVINCE_CHOICES),
    ("site.wind_exposure", "สภาพรอบที่ดิน", "", [
        ("urban_suburban", "ในเมืองหรือชานเมือง"), ("open_coastal", "ที่โล่งหรือชายทะเล")]),
    ("site.plot_width_m", "หน้ากว้าง", "ม.", []),
    ("site.plot_depth_m", "ความลึก", "ม.", []),
    ("site.land_area_sqw", "เนื้อที่ตามเอกสาร", "ตร.ว.", []),
    ("site.front_orientation", "ทิศหน้าบ้าน", "", COMPASS),
    ("site.north_direction", "มุมทิศเหนือ", "°", []),
    ("site.road_width_m", "ถนนกว้าง", "ม.", []),
    ("site.vehicle_access_side", "ทางเข้ารถ", "", SIDES),
    ("site.wastewater_tank_side", "ถังบำบัด", "", [*SIDES, ("front", "หน้า"), ("rear", "หลัง")]),
])
_group("รูปแบบและการใช้งาน", [
    ("catalog.style_profile", "สไตล์", "", [
        ("warm_minimal", "มินิมอล"), ("contemporary_hip", "คอนเทมโพรารีปั้นหยา"),
        ("tropical_modern_thai", "โมเดิร์นทรอปิคอล")]),
    ("roof.type", "หลังคา", "", [("gable_roof", "จั่ว"), ("hip_roof", "ปั้นหยา"), ("mono_pitch", "เพิง")]),
    ("roof.slope", "ความชัน", "°", []),
    ("roof.material", "วัสดุมุง", "", [
        ("metal_sheet", "เมทัลชีท"), ("concrete_tile", "กระเบื้องคอนกรีต"), ("clay_tile", "กระเบื้องดินเผา")]),
    ("program.parking_count", "ที่จอดรถ", "คัน", []),
    ("program.parking_side", "ฝั่งจอด", "", [*SIDES, ("front", "หน้า")]),
    ("program.parking_integration", "โรงรถ", "", [("integrated", "ในตัวบ้าน"), ("external", "แยก")]),
    ("program.parking_included_in_target_area", "นับที่จอดในพื้นที่", "", YES_NO),
    ("catalog.kitchen_profile", "ครัว", "", [("thai_kitchen_separate", "ครัวไทยแยก"), ("open_kitchen", "เปิด")]),
    ("catalog.accessibility_profile", "การเข้าถึง", "", [("elder_friendly", "รองรับผู้สูงอายุ")]),
])
_group("ภูมิภาคและระบบ", [
    ("program.region_code", "ภูมิภาค", "", [
        ("central_bkk", "กลาง / กรุงเทพฯ"), ("north", "เหนือ"), ("northeast", "อีสาน"),
        ("east", "ตะวันออก"), ("west", "ตะวันตก"), ("south", "ใต้")]),
    ("program.electrical_phases", "ระบบไฟ", "", [(1, "1 เฟส"), (3, "3 เฟส")]),
    ("program.panel_profile", "ตู้ LP-1", "", [
        ("thai_standard_plugon", "ปลั๊กออน"), ("full_rcbo_din_rail", "DIN-Rail"),
        ("three_phase_load_center", "Load Center 3 เฟส")]),
    ("program.has_ev", "จุดชาร์จ EV", "", YES_NO),
    ("program.ac_target_rooms", "ติดแอร์", "", [
        ([], "ไม่ติด"), (["bedroom"], "ห้องนอนเท่านั้น"), (["kitchen"], "ครัว"),
        (["bedroom", "living_room"], "ห้องนอนและรับแขก"),
        (["bedroom", "living_room", "dining_room"], "นอน รับแขก และกินข้าว")]),
    ("solar.intent", "โซลาร์", "", [("none", "ไม่ติด"), ("ready", "เตรียมไว้"), ("installed", "ติดตั้ง")]),
    ("solar.panel_watt", "กำลังต่อแผง", "W", []),
    ("solar.ac_hours_per_day", "ชั่วโมงแอร์", "ชม./วัน", []),
    ("solar.ev_kwh_per_day", "ชาร์จรถ", "kWh/วัน", []),
])
_group("สุขภัณฑ์", [
    (CHOICE_FIELDS["water_closet"], "โถสุขภัณฑ์", "", product_choices("water_closet")),
    (CHOICE_FIELDS["lavatory"], "อ่างล้างหน้า", "", product_choices("lavatory")),
    (CHOICE_FIELDS["floor_drain"], "ตะแกรงน้ำทิ้งพื้น", "", product_choices("floor_drain")),
    (HOT_WATER_FIELD, "ศึกษาระบบน้ำร้อน", "", HOT_WATER_CHOICES),
])
_group("ระบายน้ำทิ้ง", [
    (PUBLIC_DRAIN_FIELD, "ท่อระบายสาธารณะ", "", PUBLIC_DRAIN_CHOICES),
    (INPUT_FIELDS["soil"], "ชนิดดินที่ระดับบ่อซึม", "", SOIL_CHOICES),
    (INPUT_FIELDS["percolation_min"], "ผลทดสอบ เวลาที่น้ำลด 25 มม.", "นาที", []),
    (INPUT_FIELDS["groundwater_depth_m"], "น้ำใต้ดินสูงสุดลึกจากผิวดิน", "ม.", []),
    (INPUT_FIELDS["house_gap_m"], "บ่อซึมห่างบ้าน (ไม่กรอกใช้ 6 ม.)", "ม.", []),
    (INPUT_FIELDS["well_gap_m"], "บ่อซึมห่างบ่อน้ำดื่ม", "ม.", []),
    (INPUT_FIELDS["domestic_water_gap_m"], "บ่อซึมห่างแหล่งน้ำอุปโภคบริโภคที่ใกล้ที่สุด (รวมคลองที่ใช้น้ำ)", "ม.", []),
    (INPUT_FIELDS["water_gap_m"], "บ่อซึมห่างคลองหรือแหล่งน้ำสาธารณะ", "ม.", []),
])
_group("วิศวกรรมขั้นสูง", [
    ("engineering.floor_to_floor_m", "พื้นถึงพื้น", "ม.", []),
    ("engineering.ceiling_height_m", "ฝ้าสูง", "ม.", []),
    ("engineering.wall_exterior_mm", "ผนังนอก", "มม.", []),
    ("engineering.wall_interior_mm", "ผนังใน", "มม.", []),
    ("engineering.soil_bearing_kpa", "กำลังดิน", "kPa", []),
    ("engineering.pump_head_m", "เฮดปั๊ม", "ม.", []),
    ("engineering.water_tank_l", "ถังน้ำ", "ลิตร", []),
    ("engineering.septic_l", "ถังบำบัด", "ลิตร", []),
])


def _valid(path: str, value: Any) -> bool:
    if path not in FIELDS:
        return False
    if value is None:
        return True
    options = FIELDS[path][3]
    if options:
        return any(type(value) is type(item) and value == item for item, _ in options)
    if type(value) not in (int, float) or not 0 <= value < float("inf"):
        return False
    if path.endswith("_count") and type(value) is not int:
        return False
    if path == "site.north_direction":
        return bool(value < 360)
    if path == "solar.ac_hours_per_day":
        return bool(value <= 24)
    if path == "roof.slope":
        return bool(0 < value < 90)
    return value != 0 or path in {"program.parking_count", "solar.ev_kwh_per_day"}


def _extract(mapping: dict[str, Any], path: str) -> Any:
    section, field = path.split(".")
    group = mapping.get(section, {})
    if section == "roof" and field not in roof_input_fields(group):
        return None
    value = group.get(field)
    return "metal_sheet" if value == "metal_sheet_solar_ready" else value


def _review(
    rows: list[dict[str, Any]], state: ConversationState, conflicts: list[str],
) -> dict[str, Any]:
    """Count inputs for owner review only. Existing readiness still gates materialization."""
    values = {row["path"]: row["value"] for row in rows}
    required = {
        "program.floor_count", "program.bedroom_count", "program.bathroom_count", "program.occupant_count",
        "program.target_house_area_m2", "program.budget_million_thb", "program.parking_count",
        "site.plot_width_m", "site.plot_depth_m", "site.front_orientation", "site.north_direction",
        "site.road_width_m", "program.region_code", "solar.intent",
    }
    if (values["program.parking_count"] or 0) > 0:
        required.update({"program.parking_side", "program.parking_included_in_target_area"})
    if values["solar.intent"] == "installed":
        required.add("solar.panel_watt")
    if state.merged_mapping["site"].get("vehicle_access_requested"):
        required.add("site.vehicle_access_side")
    if values["program.panel_profile"]:
        required.add("program.electrical_phases")

    for reason in ("direction_conflict", "site_area_consistency", "ev_conflict", "solar_input_watt_basis"):
        if reason in state.unresolved:
            conflicts.append(reason)
    confirmed, draft, missing = [], [], []
    effects: list[str] = []
    for row in rows:
        key, value = row["path"], row["value"]
        row["required"] = key in required
        if row["required"] and not row["conflict"]:
            if value is None:
                missing.append(row["label"])
            elif row["saved"] == value:
                confirmed.append(row["label"])
            else:
                draft.append(row["label"])
        if value != row["saved"] and row["group"] not in effects:
            effects.append(row["group"])
    return {
        "required": len(required), "confirmed": confirmed, "draft": draft, "missing": missing,
        "effects": effects, "questions": _follow_up_questions(state.unresolved, state.merged_mapping),
        "preliminary": not conflicts and state.pending_correction is None and state.can_generate_preliminary(),
    }


def configure_turn(
    state: ConversationState, result: BriefMappingResult, edits: CardEdits, *, preview: bool = False,
) -> dict[str, Any]:
    """Merge only reviewed edits. The caller owns a disposable state for preview."""
    if (any(not _valid(path, value) for path, value in edits.fields.items())
            or set(edits.resolved) - edits.fields.keys()):
        raise HTTPException(status_code=422, detail="ข้อมูลการ์ดหรือหน่วยไม่ถูกต้อง")
    rows: list[dict[str, Any]] = []
    conflicts: list[str] = []
    mapping = result.mapping
    previous = state.merged_mapping
    updates = dict(edits.fields)
    for path, (group, label, unit, options) in FIELDS.items():
        saved, text = _extract(previous, path), _extract(mapping, path)
        candidate = text if text is not None else saved
        value = updates.get(path, candidate)
        conflict = path not in edits.resolved and (
            (path in updates and text is not None and value != text)
            or (saved is not None and value != saved)
        )
        rows.append(dict(path=path, group=group, label=label, unit=unit, options=options,
                         saved=saved, text=text, value=value, conflict=conflict))
    proposed = {row["path"]: row["value"] for row in rows}
    panel = proposed["program.panel_profile"]
    if panel and proposed["program.electrical_phases"] != (3 if panel == "three_phase_load_center" else 1):
        conflicts.append("panel_phase_mismatch")
    region_path, region_from_province = "program.region_code", False
    expected = province_region(proposed["site.province"])
    region_row = next(row for row in rows if row["path"] == region_path)
    if expected and region_row["text"] == proposed[region_path] == expected and region_path not in updates and (
            region_row["saved"] == province_region(_extract(previous, "site.province"))):
        # The written province moved and its region with it. The owner confirms the province only.
        region_row["conflict"] = False
    if expected and proposed[region_path] != expected:
        # A region that only repeats the earlier or the written province is not a choice of its own.
        chosen = updates.get(region_path) is not None or (
            region_row["text"] is not None and region_row["text"] != province_region(_extract(mapping, "site.province")))
        source = state.configuration.get("fields", {}).get(region_path, {}).get("source")
        followed = source == "province" or (
            source != "card" and proposed[region_path] in {province_region(_extract(row, "site.province"))
                                                           for row in (previous, mapping)})
        touched = {path for path in ("site.province", region_path) if path in updates or proposed[path] != _extract(previous, path)}
        if not chosen and (proposed[region_path] is None or followed):
            # Prices and soil follow the province until the owner picks a region.
            region_row.update(value=expected, conflict=False)
            updates[region_path] = proposed[region_path] = expected
            region_from_province = True
        elif touched and region_path not in edits.resolved:
            conflicts.append("region_province_mismatch")
    if proposed["solar.intent"] == "none":
        for key in ("solar.panel_watt", "solar.ac_hours_per_day", "solar.ev_kwh_per_day"):
            if key in updates and updates[key] is not None:
                conflicts.append("solar_disabled")
    for row in rows:
        path = row["path"]
        if ((proposed["solar.intent"] == "none" and path.startswith("solar.") and path != "solar.intent")
                or (proposed["program.parking_count"] == 0 and path.startswith("program.parking_")
                    and path != "program.parking_count")):
            # The owner reviews the removal, not a conflict on a hidden control.
            row["value"] = None
            row["conflict"] = False
        if row["conflict"]:
            conflicts.append(path)
    if conflicts and not preview:
        raise HTTPException(status_code=409, detail={"code": "BRIEF_CONFLICT", "fields": conflicts})

    sources = state.configuration.setdefault("fields", {})
    for row in rows:
        key = row["path"]
        if key not in updates and row["text"] is None:
            continue
        value = row["value"]
        section, field = key.split(".")
        bucket = mapping.setdefault(section, {})
        if key in updates:
            # Only this reviewed field can supersede the previous answer.
            previous.setdefault(section, {}).pop(field, None)
            if value is None:
                bucket.pop(field, None)
            else:
                bucket[field] = value
            if section == "roof":
                old = previous["roof"]
                old["input_fields"] = sorted(roof_input_fields(old) - {field})
                alias = ROOF_FIELD_ALIASES[field]
                old.pop(alias, None)
                selected = roof_input_fields(bucket)
                if value is None:
                    bucket.pop(alias, None)
                    selected.discard(field)
                else:
                    selected.add(field)
                    bucket[alias] = value
                bucket["input_fields"] = sorted(selected)
                bucket["material_selection_assumed"] = False
            if key == "program.has_ev" and value is not None:
                bucket.pop("ev_conflict", None)
            if key == "solar.panel_watt" and value is not None:
                bucket.pop("unconfirmed_watt", None)
                previous.get("solar", {}).pop("unconfirmed_watt", None)
            if key == "site.vehicle_access_side":
                bucket["vehicle_access_requested"] = value is not None
            if key == "catalog.accessibility_profile" and value == "elder_friendly":
                mapping["catalog"]["lifestyle_profile"] = "family_with_elderly"
        sources[key] = {"value": deepcopy(value), "unit": row["unit"],
                        "source": "province" if key == region_path and region_from_province
                        else "card" if key in updates else "text"}
    program = mapping["program"]
    if program.get("target_house_area_m2"):
        program["residential_brief_profile"] = RESIDENTIAL_BRIEF_PROFILE
    if {"site.plot_width_m", "site.plot_depth_m"} <= updates.keys() and all(
        updates[k] for k in ("site.plot_width_m", "site.plot_depth_m")
    ) and mapping["site"].get("explicit_lot_rectangle") is not False:
        mapping["site"]["explicit_lot_rectangle"] = True
    if mapping.get("solar", {}).get("intent") == "none":
        mapping["solar"] = {"intent": "none", "system_type": "on_grid"}
    if preview:
        state.merge_turn(result)
        refresh_configuration(state)
    return {"rows": rows, "conflicts": conflicts, "unresolved": state.unresolved,
            "review": _review(rows, state, conflicts) if preview else {},
            "area": calculated_lot_area(state.merged_mapping["site"])}


def refresh_configuration(state: ConversationState) -> None:
    """Refresh aliases from the accumulated inputs, including explicit clears."""
    mapping = state.merged_mapping
    site = mapping["site"]
    for alias in ("lot_width", "lot_depth", "lot_area", "area_sqwah", "site_boundary_vertices"):
        site.pop(alias, None)
    site.update(_calculate_setbacks(mapping))
    defaults = {**mapping, "defaults": _baseline_defaults()}
    _merge_engineering_defaults(defaults)
    mapping["structure"].update(_derive_structure(defaults))
    state._recalculate_after_correction()
    for key, entry in list(state.configuration.get("fields", {}).items()):
        if entry["value"] != _extract(mapping, key):
            del state.configuration["fields"][key]


def prior_for_cards(
    prior: dict[str, Any] | None, configuration: dict[str, Any],
) -> dict[str, Any] | None:
    """An explicit clear must not silently inherit a removed input."""
    if not prior or "fields" not in configuration:
        return prior
    base = deepcopy(prior)
    for path, change in configuration["fields"].items():
        section, key = path.split(".")
        entry = base.get(section, {}).get(key)
        if isinstance(entry, dict) and entry.get("source") == "engineer":
            if change["value"] != entry.get("value"):
                raise HTTPException(status_code=409, detail="ต้องให้วิศวกรทวนค่าที่กำหนดไว้")
        elif change["value"] is None:
            base.get(section, {}).pop(key, None)
    return base
