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

from collections.abc import Callable
from typing import Any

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
    "floors": (1, "วสท. 1008-38 §2.1 — ค่าเริ่มต้น 1 ชั้น สำหรับบ้านเดี่ยว"),
    "bedroom_count": (3, "มยผ. ส่วนที่ 2 §1 — ค่าเริ่มต้น 3 ห้องนอน สำหรับบ้านเดี่ยว"),
    "bathroom_count": (2, "มยผ. ส่วนที่ 2 §1 — ค่าเริ่มต้น 2 ห้องน้ำ"),
    "occupants": (4, "วสท. 2001-56 §4.1 — ค่าเริ่มต้น 4 คนต่อบ้านเดี่ยว"),
    "has_solar": (False, "Solar-ready compatibility field is false until installed"),
    "has_ev": (False, "ค่าเริ่มต้น — ไม่มี EV charger"),
    "car_count": (1, "พ.ร.บ.ควบคุมอาคาร §8 — ที่จอดรถ 1 คันขั้นต่ำ"),
    "land_area_sqw": (80.0, "มยผ. ส่วนที่ 1 §1 — ค่าเริ่มต้น 80 ตารางวา ที่ดินบ้านเดี่ยว"),
    "orientation": ("south", "ค่าเริ่มต้น — ทิศใต้ (turn key builder assumption)"),
    "front_setback_m": (3.0, "พ.ร.บ.ควบคุมอาคาร §12 — ระยะร่นหน้าอาคาร 3 เมตร"),
    "back_setback_m": (2.0, "พ.ร.บ.ควบคุมอาคาร §12 — ระยะร่นหลัง 2 เมตร"),
    "side_setback_m": (1.5, "พ.ร.บ.ควบคุมอาคาร §12 — ระยะร่นข้าง 1.5 เมตร"),
    "budget_thb": (0.0, "ค่าเริ่มต้น — ไม่ระบุงบประมาณ"),
    "structure_type": ("concrete_frame", "วสท. 1008-38 §3.1 — โครงสร้างคอนกรีตเสริมเหล็กเป็นค่าเริ่มต้น"),
    "roof_type": ("hip_roof", "มยผ. ส่วนที่ 3 §1 — ทรงปั้นหยาค่าเริ่มต้น"),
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
        "electrical": _unwrap_section(spec_json.get("electrical", {})),
        "sanitary": _unwrap_section(spec_json.get("sanitary", {})),
        "civil": _unwrap_section(spec_json.get("civil", {})),
        "solar": _unwrap_section(spec_json.get("solar", {})),
        "ev": _unwrap_section(spec_json.get("ev", {})),
        "standard_profile": _unwrap_section(standard_profile or {}),
    }

    outlet_side = _get_nested(spec_json, ("site", "wastewater_tank_side"))
    if outlet_side is not None and outlet_side.get("value") is not None:
        kwargs["sanitary"]["wastewater_tank_side"] = outlet_side["value"]

    for field_name, (path, expected_type, coercer) in FIELD_MAP.items():
        if field_name in SITE_FIELD_ALIASES:
            resolved = resolve_site_numeric_leaf(spec_json, field_name)
            leaf = resolved[1] if resolved is not None else None
        else:
            leaf = _get_nested(spec_json, path)
        if field_name == "budget_thb" and (leaf is None or leaf.get("value") is None):
            million = _get_nested(spec_json, ("program", "budget_million_thb"))
            if million is not None:
                amount = million.get("value")
                if isinstance(amount, (int, float)) and not isinstance(amount, bool):
                    leaf = {**million, "value": amount * 1_000_000}
        std_default, std_ref = SYSTEM_DEFAULTS[field_name]

        if leaf is not None and leaf.get("value") is not None:
            # User-provided value from spec_json (canonical provenanced leaf)
            raw_value = leaf["value"]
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
    elif legacy_has_solar is not None:
        legacy_source = FieldSource(legacy_has_solar.get("source", "user"))
        is_explicit = legacy_source in {FieldSource.USER, FieldSource.ENGINEER}
        solar_intent = ProvenancedValue(
            value=(
                SolarIntent.INSTALLED.value
                if is_explicit and bool(legacy_has_solar.get("value"))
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
