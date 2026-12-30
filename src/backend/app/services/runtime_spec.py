"""
Runtime Spec Adapter — Wave 2 Data Contract
============================================
Single adapter function that compiles a ``RuntimeHouseSpec`` from a
``ProjectSpec`` ORM object and a list of ``Room`` ORM objects.

Logic:
  1. Read ``project_spec.spec_json`` (nested format from SpecCompiler).
  2. FIELD_MAP maps flat field names to nested JSON paths.
  3. For each field: if nested value present → use it with
     provenance ``source=user``; if missing → apply SYSTEM_DEFAULT
     with provenance ``source=system_default``, ``is_assumption=True``,
     and a ``standard_ref`` citation.
  4. Rooms converted from ORM ``Room`` objects to ``RoomRuntime``.

References:
  - ADR-002: project_specs as source of truth
  - ADR-011: Room as primary BIM unit
"""

from __future__ import annotations

import math
from decimal import Decimal, DecimalException
from collections.abc import Callable
from typing import Any

from src.shared.residential_defaults import (
    LEGACY_PROGRAM, RESIDENTIAL_BRIEF_PROFILE, RESIDENTIAL_PROGRAM, checked_pump_head_m,
)
from app.models.bim_core import ProjectSpec, Room
from app.services.site_spec_fields import SITE_FIELD_ALIASES, resolve_site_numeric_leaf
from app.schemas.runtime_house_spec import (
    FieldProvenance,
    FieldSource,
    ProvenancedValue,
    RoomRuntime,
    RuntimeHouseSpec,
    SolarIntent,
    SolarSystemType,
)


# ── Field map: flat name → (nested path tuple in spec_json, type, coercion) ──
# Nested paths use the SpecCompiler output format.
# Type alias for field map entries: (nested_path, expected_type, coercer_function)
_FieldMapEntry = tuple[tuple[str, ...], type | tuple[type, ...], Callable[[Any], Any]]

FIELD_MAP: dict[str, _FieldMapEntry] = {
    "floors": (("program", "floor_count"), int, int),
    "bedroom_count": (("program", "bedroom_count"), int, int),
    "bathroom_count": (("program", "bathroom_count"), int, int),
    "occupants": (("program", "occupants"), int, int),
    "has_solar": (("program", "has_solar"), bool, bool),
    "has_ev": (("program", "has_ev"), bool, bool),
    "car_count": (("site", "car_count"), int, int),
    "land_area_sqw": (("site", "area_sqw"), (int, float), float),
    "orientation": (("site", "front_orientation"), str, str),
    "front_setback_m": (("site", "front_setback_m"), (int, float), float),
    "back_setback_m": (("site", "back_setback_m"), (int, float), float),
    "side_setback_m": (("site", "side_setback_m"), (int, float), float),
    "budget_thb": (("program", "budget_thb"), (int, float), float),
    "structure_type": (("program", "structure_type"), str, str),
    "roof_type": (("program", "roof_type"), str, str),
    "wall_type": (("program", "wall_type"), str, str),
}

# ── System defaults with standard refs (Thai BIM standards) ──────────────────
SYSTEM_DEFAULTS: dict[str, tuple[Any, str]] = {
    "floors": (LEGACY_PROGRAM["floor_count"], "SCAFFOLD — สมมติฐานเบื้องต้น 1 ชั้นสำหรับข้อมูลเดิม"),
    "bedroom_count": (3, "มยผ. ส่วนที่ 2 §1 — ค่าเริ่มต้น 3 ห้องนอน สำหรับบ้านเดี่ยว"),
    "bathroom_count": (2, "มยผ. ส่วนที่ 2 §1 — ค่าเริ่มต้น 2 ห้องน้ำ"),
    "occupants": (4, "SCAFFOLD — สมมติฐานเบื้องต้น 4 คน รอยืนยันจำนวนผู้พักอาศัย"),
    "has_solar": (False, "Solar-ready compatibility field is false until installed"),
    "has_ev": (False, "ค่าเริ่มต้น — ไม่มี EV charger"),
    "car_count": (LEGACY_PROGRAM["parking_count"], "SCAFFOLD — สมมติฐานเบื้องต้น 1 คัน รอยืนยันที่จอดรถ"),
    "land_area_sqw": (80.0, "มยผ. ส่วนที่ 1 §1 — ค่าเริ่มต้น 80 ตารางวา ที่ดินบ้านเดี่ยว"),
    "orientation": ("south", "ค่าเริ่มต้น — ทิศใต้ (turn key builder assumption)"),
    "front_setback_m": (3.0, "พ.ร.บ.ควบคุมอาคาร §12 — ระยะร่นหน้าอาคาร 3 เมตร"),
    "back_setback_m": (2.0, "พ.ร.บ.ควบคุมอาคาร §12 — ระยะร่นหลัง 2 เมตร"),
    "side_setback_m": (1.5, "พ.ร.บ.ควบคุมอาคาร §12 — ระยะร่นข้าง 1.5 เมตร"),
    "budget_thb": (0.0, "ค่าเริ่มต้น — ไม่ระบุงบประมาณ"),
    "structure_type": ("concrete_frame", "วสท. 1008-38 §3.1 — โครงสร้างคอนกรีตเสริมเหล็กเป็นค่าเริ่มต้น"),
    "roof_type": ("gable_roof", "SCAFFOLD-ROOF-PRELIM-INPUT/1 — หลังคาจั่วเบื้องต้น"),
    "wall_type": ("brick_plaster", "วสท. มาตรฐานงานก่อ — ผนังอิฐฉาบปูนค่าเริ่มต้น"),
}


def _get_nested(
    spec_json: dict[str, Any],
    path: tuple[str, ...],
) -> Any | None:
    """Safely traverse a nested dict path and return a provenanced leaf dict.

    Accepts both canonical SpecCompiler format (leaf dict with ``value``,
    ``source``, ``confidence``) and bare scalar values for backward
    compatibility.

    Args:
        spec_json: The nested spec dict.
        path: Tuple of keys to traverse.

    Returns:
        A dict with at least a ``value`` key, or None if any key is missing
        or the leaf is None.  Bare scalars are wrapped in
        ``{"value": ..., "source": "user", "confidence": 1.0}``.
    """
    current: Any = spec_json
    for key in path:
        if not isinstance(current, dict):
            return None
        current = current.get(key)
    # If leaf is already a provenanced dict with "value" key, return as-is
    if isinstance(current, dict) and "value" in current:
        return current  # {"value": 2, "source": "user", "confidence": 1.0}
    # If leaf is a raw scalar (backward compat), wrap it
    if current is not None and not isinstance(current, dict):
        return {"value": current, "source": "user", "confidence": 1.0}
    return None


def roof_spec_input(
    spec: dict[str, Any], name: str, *aliases: str,
) -> tuple[tuple[str, str], dict[str, Any] | None]:
    """Use the same source order for runtime parameters and roof geometry."""
    paths = [("roof", key) for key in (name, *aliases)]
    if name == "type":
        paths.append(("program", "roof_type"))
    best_path, best_rank = paths[0], -1
    best: dict[str, Any] | None = None
    for path in paths:
        leaf = _get_nested(spec, path)
        if leaf is None or leaf.get("value") is None:
            continue
        source = leaf.get("source", "user")
        if source in ("profile", "default", "assumption"):
            source = "system_default"
        rank = {"system_default": 0, "inferred": 1, "calculation": 2}.get(source, 3)
        if rank > best_rank:
            best_path, best_rank = path, rank
            best = {**leaf, "source": source}
    return best_path, best


def _budget_leaf(spec: dict[str, Any]) -> dict[str, Any] | None:
    """Select a single THB budget without silently overriding explicit values."""
    rows: list[tuple[int, str, int, dict[str, Any]]] = []
    for key, factor in (("budget_thb", 1), ("budget_million_thb", 1_000_000)):
        leaf = _get_nested(spec, ("program", key))
        if leaf is None or leaf.get("value") is None:
            continue
        source = leaf.get("source", "user")
        if source in {"default", "profile", "assumption"}:
            source = "system_default"
        rank = {"system_default": 0, "inferred": 1, "calculation": 2}.get(source, 3)
        rows.append((rank, key, factor, {**leaf, "source": source}))
    if not rows:
        return None
    rank = max(row[0] for row in rows)
    chosen: dict[str, Any] | None = None
    for priority, key, factor, row in rows:
        if priority != rank:
            continue
        try:
            amount = Decimal(str(row["value"])) * factor
            if not amount.is_finite() or amount < 0 or not math.isfinite(float(amount)):
                raise ValueError
        except (DecimalException, ValueError, OverflowError) as error:
            raise ValueError(f"NEEDS_CLARIFICATION: invalid program.{key}") from error
        if chosen is not None and amount != Decimal(str(chosen["value"])):
            raise ValueError("NEEDS_CLARIFICATION: conflicting budget values")
        if chosen is None or row["source"] == "engineer":
            chosen = {**row, "value": float(amount)}
    return chosen


def _brief_flag(value: Any, field: str) -> bool:
    if type(value) is bool:
        return bool(value)
    if type(value) is int and value in (0, 1):
        return value == 1
    if isinstance(value, str) and value.strip().lower() in {"true", "false", "1", "0"}:
        return value.strip().lower() in {"true", "1"}
    raise ValueError(f"NEEDS_CLARIFICATION: invalid Boolean for {field}")


def _brief_count_leaf(
    spec: dict[str, Any], field_name: str, legacy_path: tuple[str, ...],
) -> dict[str, Any] | None:
    """Keep explicit Brief counts ahead of assumptions and support legacy inputs."""
    canonical = "occupant_count" if field_name == "occupants" else "parking_count"
    choices: list[tuple[int, dict[str, Any]]] = []
    for path in (("program", canonical), legacy_path):
        leaf = _get_nested(spec, path)
        if leaf is None or leaf.get("value") is None:
            continue
        source = leaf.get("source", "user")
        if source in {"profile", "default", "assumption"}:
            source = "system_default"
        priority = {"system_default": 0, "inferred": 1}.get(source, 2)
        choices.append((priority, {**leaf, "source": source}))
    if not choices:
        return None
    highest = max(priority for priority, _ in choices)
    active = [leaf for priority, leaf in choices if priority == highest]
    for leaf in active:
        raw = leaf["value"]
        if isinstance(raw, str) and raw.strip().isdecimal():
            raw = int(raw.strip())
        if isinstance(raw, float) and raw.is_integer():
            raw = int(raw)
        if type(raw) is not int or raw < (1 if field_name == "occupants" else 0):
            raise ValueError(f"Invalid {field_name} count in Brief")
        leaf["value"] = raw
    if highest == 2 and len({leaf["value"] for leaf in active}) > 1:
        raise ValueError(f"Conflicting explicit {field_name} counts in Brief")
    return active[0]


def _unwrap_section(value: Any) -> Any:
    """Remove SpecCompiler provenance wrappers while preserving section shape."""
    if isinstance(value, dict):
        if "value" in value and set(value).issubset(
            {"value", "source", "confidence", "unit", "standard_ref", "source_ref"}
        ):
            return _unwrap_section(value["value"])
        return {str(key): _unwrap_section(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_unwrap_section(item) for item in value]
    return value


def _electrical_section(value: Any) -> Any:
    """Keep plain user scalars, retaining units and lower-priority supply declarations."""
    section = _unwrap_section(value)
    if not isinstance(section, dict) or not isinstance(value, dict):
        return section

    def retain(owner: dict[str, Any], target: dict[str, Any], key: str) -> None:
        leaf = owner.get(key)
        if not isinstance(leaf, dict) or "value" not in leaf:
            return
        # A plain scalar is already treated as a declaration. A default or
        # inferred value would incorrectly take the same priority if unwrapped.
        if leaf.get("unit") is not None or leaf.get("source") in (
            "assumption", "system_default", "default", "profile", "inferred",
        ):
            target[key] = dict(leaf)

    for key in ("voltage", "voltage_ln", "pf", "supply.voltage", "load_calc.power_factor"):
        retain(value, section, key)
    for group, key in (("supply", "voltage"), ("load_calc", "power_factor")):
        source = value.get(group)
        if isinstance(source, dict) and isinstance(section.get(group), dict):
            retain(source, section[group], key)
    return section


def _provenanced_enum(
    leaf: dict[str, Any] | None,
    *,
    enum_type: type[SolarIntent] | type[SolarSystemType],
    default: SolarIntent | SolarSystemType,
    standard_ref: str,
) -> ProvenancedValue:
    """Build a typed Solar contract value while preserving provenance."""
    if leaf is None or leaf.get("value") is None:
        return ProvenancedValue(
            value=default.value,
            provenance=FieldProvenance(
                source=FieldSource.SYSTEM_DEFAULT,
                is_assumption=True,
                standard_ref=standard_ref,
            ),
        )
    member = enum_type(str(leaf["value"]).strip().lower())
    source = FieldSource(leaf.get("source", "user"))
    return ProvenancedValue(
        value=member.value,
        provenance=FieldProvenance(
            source=source,
            confidence=float(leaf.get("confidence", 0.95)),
            is_assumption=source in {FieldSource.SYSTEM_DEFAULT, FieldSource.INFERRED},
            source_ref=leaf.get("source_ref"),
            standard_ref=leaf.get("standard_ref"),
        ),
    )


def _solar_leaf(spec_json: dict[str, Any], key: str) -> dict[str, Any] | None:
    """Read both canonical Solar fields and transitional program fields."""
    return _get_nested(spec_json, ("solar", key)) or _get_nested(
        spec_json, ("program", f"solar_{key}")
    )


def _bind_soil_bearing(spec: dict[str, Any], civil: dict[str, Any]) -> None:
    """Reconcile declared kPa before any regional fallback. Do not infer a soil report."""
    declared: set[float] = set()
    for path in (("engineering", "soil_bearing_kpa"), ("civil", "soil_bearing_kpa"), ("soil_bearing_kpa",)):
        leaf = _get_nested(spec, path)
        if not leaf or leaf.get("value") is None or leaf.get("source") in {
            "assumption", "system_default", "profile", "default", "inferred",
        }:
            continue
        value = leaf["value"]
        if (type(value) not in (int, float) or not math.isfinite(value) or value <= 0
                or str(leaf.get("unit") or "kPa").lower() != "kpa"):
            raise ValueError("NEEDS_CLARIFICATION: invalid soil_bearing_kpa or unit")
        declared.add(float(value))
    if len(declared) > 1:
        raise ValueError("NEEDS_CLARIFICATION: conflicting soil_bearing_kpa")
    # This internal fallback is assigned only from a hash-checked regional book.
    civil.pop("regional_bearing_kpa", None)
    if declared:
        civil["soil_bearing_kpa"] = declared.pop()
    else:
        civil.pop("soil_bearing_kpa", None)


DRAFT_SOIL_RULE = "scaffold.draft_soil/1"


def draft_soil_basis(spec: Any, region_code: str | None = None) -> dict[str, Any]:
    """The region whose draft soil a new run uses, whatever price book it has.

    The province of the site decides. A region chosen for the prices counts only while the Brief names no province.
    """
    from app.services.calculators.province_basis import named_province, province_region

    spec = spec if isinstance(spec, dict) else {}
    chosen = _get_nested(spec, ("program", "region_code"))
    region_code = region_code or (chosen or {}).get("value")
    province = named_province(spec.get("site"))
    if province is not None:
        return {"rule": DRAFT_SOIL_RULE, "province": province, "region_code": province_region(province), "source": "province"}
    return {"rule": DRAFT_SOIL_RULE, "province": None, "region_code": region_code or "central_bkk",
            "source": "requested_region" if region_code else "reference_region"}


def apply_draft_soil(house_spec: dict[str, Any], basis: dict[str, Any]) -> str | None:
    """Apply the frozen soil region of a run and say where the value comes from."""
    from app.services.calculators.estimate_reference import preliminary_basis

    if basis.get("rule") != DRAFT_SOIL_RULE:
        raise ValueError("Unknown draft soil rule")
    note = apply_regional_soil(house_spec, preliminary_basis(basis["region_code"], "full_rcbo_din_rail"))
    if note is None:
        return None
    place = {"province": f"ค่าดินตามภาคของจังหวัด{basis['province']}",
             "requested_region": "Brief ไม่ระบุจังหวัด ค่าดินใช้ภาคที่เลือกตอนสั่งคำนวณ"}.get(
                 basis["source"], "Brief ไม่ระบุจังหวัด ค่าดินใช้ภาคอ้างอิง")
    return f"{place}: {note} ยังไม่มีผลเจาะสำรวจดิน"


def apply_regional_soil(house_spec: dict[str, Any], choice: dict[str, Any]) -> str | None:
    """Set draft assumptions only when the project supplies no bearing value."""
    from app.services.calculators.estimate_reference import preliminary_basis
    from app.services.calculators.province_basis import draft_bearing_kpa

    region = choice["region"]
    if choice != preliminary_basis(region["region_code"], choice["panel_profile"]):
        raise ValueError("Preliminary profile does not match the frozen edition")
    civil = dict(house_spec.get("civil") or {})
    if civil.get("soil_bearing_kpa") is not None or house_spec.get("soil_bearing_kpa") is not None:
        return None
    mode = civil.get("foundation_mode") or house_spec.get("foundation_mode") or "auto"
    if mode == "auto":
        mode = "pile_cap" if region["foundation_mode"] == "pile_preliminary_required" else "isolated"
    bearing = draft_bearing_kpa(region, choice["spread_bearing_kpa"], mode == "pile_cap")
    civil.update(regional_bearing_kpa=bearing, foundation_mode=mode, soil_test_required=True)
    house_spec["civil"] = civil
    label = "เสาเข็ม" if mode == "pile_cap" else "ฐานแผ่"
    return f"{region['label_th']} {label} {bearing:g} kPa สำหรับแบบร่างเท่านั้น {region['warning_th']}"


def _bind_pump_head(spec: dict[str, Any], sanitary: dict[str, Any]) -> None:
    """Reconcile declared heads before hashing the runtime and before calculations."""
    paths = (
        ("engineering", "pump_head_m"),
        ("sanitary", "storage", "pump_head_m"),
        ("sanitary", "storage.pump_head_m"),
    )
    values: dict[int, set[float]] = {}
    for path in paths:
        leaf = _get_nested(spec, path)
        if not leaf or leaf.get("value") is None:
            continue
        source = leaf.get("source", "user")
        if source in {"assumption", "system_default", "profile", "default"}:
            continue  # The frozen sanitary rules own this default.
        head = checked_pump_head_m(leaf["value"])
        if leaf.get("unit") not in (None, "m", "เมตร", "ม."):
            raise ValueError("NEEDS_CLARIFICATION: invalid pump_head_m unit")
        values.setdefault(1 if source == "inferred" else 2, set()).add(head)
    storage = sanitary.get("storage")
    if storage is not None and not isinstance(storage, dict):
        raise ValueError("NEEDS_CLARIFICATION: invalid sanitary.storage")
    if not values:
        if storage is not None:
            storage.pop("pump_head_m", None)
        sanitary.pop("storage.pump_head_m", None)
        return
    active = values[max(values)]
    if len(active) != 1:
        raise ValueError("NEEDS_CLARIFICATION: conflicting pump_head_m")
    head = next(iter(active))
    sanitary["storage"] = {**(storage or {}), "pump_head_m": head}
    if "storage.pump_head_m" in sanitary:
        sanitary["storage.pump_head_m"] = head


def compile_runtime_house_spec(
    project_spec: ProjectSpec,
    rooms: list[Room],
    *,
    standard_profile: dict[str, Any] | None = None,
) -> RuntimeHouseSpec:
    """Compile a ``RuntimeHouseSpec`` from a ``ProjectSpec`` and ``Room`` list.

    Args:
        project_spec: The ProjectSpec ORM object with ``.spec_json``.
        rooms: List of Room ORM objects.

    Returns:
        A fully populated RuntimeHouseSpec with provenance on every field.
    """
    spec_json: dict[str, Any] = project_spec.spec_json or {}
    kwargs: dict[str, Any] = {
        "engineer_overrides": {},
        "electrical": _electrical_section(spec_json.get("electrical", {})),
        "sanitary": _unwrap_section(spec_json.get("sanitary", {})),
        "hvac": _unwrap_section(spec_json.get("hvac", {})),
        "civil": _unwrap_section(spec_json.get("civil", {})),
        "solar": _unwrap_section(spec_json.get("solar", {})),
        "ev": _unwrap_section(spec_json.get("ev", {})),
        "standard_profile": _unwrap_section(standard_profile or {}),
    }

    _bind_soil_bearing(spec_json, kwargs["civil"])
    _bind_pump_head(spec_json, kwargs["sanitary"])
    brief_profile = _get_nested(spec_json, ("program", "residential_brief_profile"))
    residential = brief_profile is not None and brief_profile.get("value") == RESIDENTIAL_BRIEF_PROFILE

    outlet_side = _get_nested(spec_json, ("site", "wastewater_tank_side"))
    if outlet_side is not None and outlet_side.get("value") is not None:
        kwargs["sanitary"]["wastewater_tank_side"] = outlet_side["value"]

    for field_name, (path, expected_type, coercer) in FIELD_MAP.items():
        if field_name in SITE_FIELD_ALIASES:
            resolved = resolve_site_numeric_leaf(spec_json, field_name)
            leaf = resolved[1] if resolved is not None else None
        elif field_name in {"occupants", "car_count"}:
            leaf = _brief_count_leaf(spec_json, field_name, path)
        elif field_name == "budget_thb":
            leaf = _budget_leaf(spec_json)
        elif field_name == "roof_type":
            _, leaf = roof_spec_input(spec_json, "type", "roof_type")
        else:
            leaf = _get_nested(spec_json, path)
        std_default, std_ref = SYSTEM_DEFAULTS[field_name]
        if residential:
            key = {"car_count": "parking_count", "occupants": "occupant_count"}.get(field_name, path[-1])
            if key in RESIDENTIAL_PROGRAM:
                if leaf is None or leaf.get("value") is None:
                    leaf = {
                        "value": RESIDENTIAL_PROGRAM[key], "source": "system_default",
                        "confidence": 0.6, "source_ref": RESIDENTIAL_BRIEF_PROFILE,
                    }
                elif (leaf.get("source") == "system_default" and "source_ref" not in leaf
                      and leaf["value"] == RESIDENTIAL_PROGRAM[key]):
                    leaf = {**leaf, "source_ref": RESIDENTIAL_BRIEF_PROFILE}

        if leaf is not None and leaf.get("value") is not None:
            # User-provided value from spec_json (canonical provenanced leaf)
            raw_value = leaf["value"]
            if expected_type is bool:
                raw_value = _brief_flag(raw_value, field_name)
            elif expected_type is int:
                if isinstance(raw_value, str) and raw_value.strip().isdecimal():
                    raw_value = int(raw_value.strip())
                if isinstance(raw_value, float) and raw_value.is_integer():
                    raw_value = int(raw_value)
                if type(raw_value) is not int or raw_value < (1 if field_name in {"floors", "occupants"} else 0):
                    raise ValueError(f"NEEDS_CLARIFICATION: invalid count for {field_name}")
            elif expected_type is str and (not isinstance(raw_value, str) or not raw_value.strip()):
                raise ValueError(f"NEEDS_CLARIFICATION: invalid {field_name}")
            source = FieldSource(leaf.get("source", "user"))
            raw_confidence = leaf.get("confidence", 0.95)
            confidence = float(raw_confidence) if raw_confidence is not None else None
            kwargs[field_name] = ProvenancedValue(
                value=coercer(raw_value),
                provenance=FieldProvenance(
                    source=source,
                    confidence=confidence,
                    is_assumption=source
                    in {FieldSource.SYSTEM_DEFAULT, FieldSource.INFERRED},
                    source_ref=leaf.get("source_ref"),
                    standard_ref=leaf.get("standard_ref"),
                ),
            )
        else:
            # Fall back to system default with assumption flag
            kwargs[field_name] = ProvenancedValue(
                value=coercer(std_default) if not isinstance(std_default, bool) else std_default,
                provenance=FieldProvenance(
                    source=FieldSource.SYSTEM_DEFAULT,
                    is_assumption=True,
                    standard_ref=std_ref,
                ),
            )

    explicit_intent = _solar_leaf(spec_json, "intent")
    legacy_has_solar = _get_nested(spec_json, ("program", "has_solar"))
    if explicit_intent is not None:
        solar_intent = _provenanced_enum(
            explicit_intent,
            enum_type=SolarIntent,
            default=SolarIntent.READY,
            standard_ref="Phase 28H SolarIntent contract",
        )
    elif legacy_has_solar is not None and legacy_has_solar.get("value") is not None:
        legacy_source = FieldSource(legacy_has_solar.get("source", "user"))
        is_explicit = legacy_source in {FieldSource.USER, FieldSource.ENGINEER}
        solar_intent = ProvenancedValue(
            value=(
                SolarIntent.INSTALLED.value
                if is_explicit and kwargs["has_solar"].value
                else SolarIntent.NONE.value
                if is_explicit
                else SolarIntent.READY.value
            ),
            provenance=FieldProvenance(
                source=legacy_source,
                confidence=float(legacy_has_solar.get("confidence", 0.95)),
                is_assumption=not is_explicit,
                source_ref=legacy_has_solar.get("source_ref"),
                standard_ref=(
                    legacy_has_solar.get("standard_ref")
                    or (
                        "Phase 28H default: solar-ready on-grid provision"
                        if not is_explicit
                        else None
                    )
                ),
            ),
        )
    else:
        solar_intent = _provenanced_enum(
            None,
            enum_type=SolarIntent,
            default=SolarIntent.READY,
            standard_ref="Phase 28H default: solar-ready on-grid provision",
        )

    solar_system_type = _provenanced_enum(
        _solar_leaf(spec_json, "system_type"),
        enum_type=SolarSystemType,
        default=SolarSystemType.ON_GRID,
        standard_ref="Phase 28H default: preliminary on-grid provision",
    )
    kwargs["solar_intent"] = solar_intent
    kwargs["solar_system_type"] = solar_system_type
    kwargs["has_solar"] = ProvenancedValue(
        value=solar_intent.value == SolarIntent.INSTALLED.value,
        provenance=solar_intent.provenance,
    )
    kwargs["solar"].update(
        {
            "intent": solar_intent.value,
            "system_type": solar_system_type.value,
            "intent_provenance": solar_intent.provenance.model_dump(mode="json"),
            "system_type_provenance": solar_system_type.provenance.model_dump(
                mode="json"
            ),
        }
    )

    # ── Convert ORM Room objects to RoomRuntime ───────────────────────────
    room_runtimes: list[RoomRuntime] = []
    for room in rooms:
        room_runtimes.append(
            RoomRuntime(
                id=str(room.id),
                name=room.name,
                name_th=getattr(room, "name_th", None),
                room_type=room.room_type,
                floor_level=room.floor.floor_number if room.floor else 1,
                area_sqm=float(room.area_sqm) if room.area_sqm else None,
                width_m=float(room.width_m) if room.width_m else None,
                length_m=float(room.length_m) if room.length_m else None,
                provenance=FieldProvenance(
                    source=FieldSource.USER,
                    confidence=0.95,
                    is_assumption=False,
                ),
            )
        )

    kwargs["rooms"] = room_runtimes

    return RuntimeHouseSpec(**kwargs)
