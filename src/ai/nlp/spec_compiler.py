"""Spec Compiler — converts BriefMappingResult mapping + defaults to spec_json.

The :class:`SpecCompiler` takes a raw mapping from the NLP pipeline and
merges user-provided values with system defaults from ``bim.default_values``
to produce a complete ``spec_json`` dict suitable for ``ProjectSpec.spec_json``.

Architecture::

    BriefMappingResult.mapping  ──────┐
                                      ├──►  SpecCompiler.compile()
    bim.default_values  ──────────────┘       │
                                              ▼
                                        spec_json dict
                                        (discipline-split, typed, standard-cited)
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from src.shared.residential_defaults import RESIDENTIAL_PROGRAM

_RESIDENTIAL_LAYOUT_DEFAULT: dict[str, Any] = {
    "value": "wet_core_left",
    "source": "system_default",
    "confidence": 0.6,
    "profile_id": "residential-layout-v1",
    "source_status": "derived_preliminary",
}

_RESIDENTIAL_STOREY_DEFAULT: dict[str, Any] = {
    "value": 3.0,
    "source": "system_default",
    "confidence": 0.6,
    "profile_id": "SCAFFOLD-RESIDENTIAL-PRELIMINARY-STOREY/1",
    "source_status": "derived_preliminary",
    "unit": "m",
}

# ===================================================================
# Key path → section mapping
# ===================================================================
# Default value keys are dot-separated key paths like
# "architecture.wall.thickness_interior".  This map translates the
# first segment (e.g. "architecture") into the top-level section key
# used in the spec_json output.
_SECTION_KEY_MAP: dict[str, str] = {
    "architecture": "architecture",
    "electrical": "electrical",
    "sanitary": "sanitary",
    "civil": "civil",
    "legal": "legal",
    "hvac": "hvac",
    "kitchen": "kitchen",
    "solar": "solar",
    "special": "special",
    "site": "site",
    "program": "program",
    "catalog": "catalog",
}

# Fields that exist in the spec_json under program/site/catalog that
# are NOT user-extracted — these come only from defaults or are missing.
_SPEC_ONLY_SECTION_KEYS: set[str] = {
    "architecture", "electrical", "sanitary", "civil",
    "legal", "hvac", "kitchen", "solar", "special",
}


# ===================================================================
# Helper: parse default_value string based on data_type
# ===================================================================


def _parse_default_value(value_str: str, data_type: str) -> int | float | bool | str:
    """Parse a default value string according to its declared data type.

    Args:
        value_str: The raw string from ``DefaultValue.default_value``.
        data_type: One of ``"int"``, ``"float"``, ``"bool"``, ``"str"``.

    Returns:
        Parsed value in the correct Python type.

    Raises:
        ValueError: If the string cannot be parsed according to *data_type*.
    """
    if data_type == "int":
        return int(float(value_str))
    if data_type == "float":
        return float(value_str)
    if data_type == "bool":
        lower = value_str.strip().lower()
        if lower in ("true", "1", "yes", "ใช่"):
            return True
        if lower in ("false", "0", "no", "ไม่"):
            return False
        raise ValueError(f"Cannot parse bool from {value_str!r}")
    if data_type in ("str", "string"):
        return value_str
    raise ValueError(f"Unknown data_type: {data_type}")


# ===================================================================
# Helper: extract section and leaf key from dot-notation key path
# ===================================================================


def _parse_key_path(key: str) -> tuple[str, str]:
    """Split a dot-notation default value key into (section_key, leaf_key).

    The first segment is the section (e.g. ``"architecture"``),
    everything after the first dot is the leaf key
    (e.g. ``"wall.thickness_interior"``).

    Args:
        key: Dot-notation key from ``DefaultValue.key``
              (e.g. ``"architecture.wall.thickness_interior"``).

    Returns:
        Tuple of (section_key, leaf_key).  If no dot is found the
        leaf key is the entire key and section is ``"other"``.
    """
    parts = key.split(".", 1)
    if len(parts) == 2:
        section_part = parts[0]
        leaf = parts[1]
    else:
        section_part = "other"
        leaf = parts[0]
    section = _SECTION_KEY_MAP.get(section_part, section_part)
    return section, leaf


# ===================================================================
# SpecCompiler
# ===================================================================


class SpecCompiler:
    """Compile a ``BriefMappingResult.mapping`` into a full ``spec_json``.

    The compiler merges three sources of truth:

    1. **User-provided values** — extracted by the NLP pipeline
       (``mapping["program"]``, ``mapping["site"]``, ``mapping["catalog"]``).
    2. **System defaults** — rows from ``bim.default_values`` with
       standard citations.
    3. **Missing** — fields that have neither a user value nor a system
       default are marked with ``{"value": null, "source": "missing"}``.

    Usage::

        compiler = SpecCompiler(default_rows)
        spec_json = compiler.compile(mapping, confidence)
    """

    def __init__(self, default_rows: list[dict[str, Any]]) -> None:
        """Initialise with default value rows from ``bim.default_values``.

        Args:
            default_rows: List of dicts, each having:
                - ``key`` (str): dot-notation key path
                - ``default_value`` (str): raw string value
                - ``unit`` (str | None): measurement unit
                - ``data_type`` (str): ``"int"`` | ``"float"`` | ``"bool"`` | ``"str"``
                - ``discipline`` (str): e.g. ``"architecture"``
                - ``subcategory`` (str | None): subcategory label
                - ``source_standard`` (str | None): Thai standard reference
                - ``source_article`` (str | None): article/section number
                - ``confidence`` (str | None): ``"high"``, ``"medium"``, ``"low"``
                - ``is_engineer_only`` (bool): flag for engineer-only fields
        """
        # Parse defaults into a lookup: section → leaf_key → entry dict
        self._defaults: dict[str, dict[str, dict[str, Any]]] = {}
        for row in default_rows:
            key: str = row["key"]
            section, leaf = _parse_key_path(key)
            raw_value: str = row["default_value"]
            data_type: str = row["data_type"]
            parsed_value = _parse_default_value(raw_value, data_type)

            entry: dict[str, Any] = {
                "value": parsed_value,
                "source": "system_default",
                "confidence": row.get("confidence", "medium"),
                "is_engineer_only": row.get("is_engineer_only", False),
            }
            if row.get("unit"):
                entry["unit"] = row["unit"]
            if row.get("source_standard"):
                entry["standard"] = row["source_standard"]
            if row.get("source_article"):
                entry["source_article"] = row["source_article"]

            self._defaults.setdefault(section, {})[leaf] = entry

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def compile(
        self,
        mapping: dict[str, Any],
        confidence: dict[str, float],
        *,
        previous_spec: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Compile a mapping result plus defaults into a complete spec_json.

        Args:
            mapping: The ``mapping`` dict from ``BriefMappingResult``.
                     Expected to have keys ``"program"``, ``"site"``,
                     ``"catalog"``.
            confidence: The ``confidence`` dict from
                        ``BriefMappingResult``.
            previous_spec: Prior version's resolved layout intent, if revising
                           an existing project. Never modified by compilation.

        Returns:
            Complete ``spec_json`` dict with top-level keys for every
            discipline section.
        """
        spec: dict[str, Any] = {}

        # ── User-provided sections ─────────────────────────────────────
        user_sections = (
            "program",
            "site",
            "catalog",
            "engineering",
            "structure",
            "roof",
            "solar",
        )
        for section in user_sections:
            spec[section] = self._compile_section_user(
                section, mapping.get(section, {}), confidence,
            )

        from src.ai.rag.brief_contract import calculated_lot_area
        from src.shared.utils.site_dimensions import RECTANGLE_AREA_SOURCE

        # Parser evidence stays in conversation state. Persist only normal numeric leaves.
        site = spec["site"]
        site.pop("explicit_lot_rectangle", None)
        area = calculated_lot_area(mapping.get("site", {}))
        area_keys = ("land_area_sqw", "area_sqw", "area_sqwah", "lot_area")
        if area is not None and not any(
            site.get(key, {}).get("source") in {"user", "engineer"}
            for key in area_keys
        ):
            for key in area_keys:
                site[key] = {"value": area, "source": "calculation", "source_ref": RECTANGLE_AREA_SOURCE}

        # Revisions which only change other disciplines retain the user's
        # frontage constraint and its provenance from the previous spec.
        prior_site = (previous_spec or {}).get("site")
        if isinstance(prior_site, dict):
            for key in ("vehicle_access_requested", "vehicle_access_side", "road_width_m", "wastewater_tank_side"):
                if key not in mapping.get("site", {}) and key in prior_site:
                    spec["site"][key] = deepcopy(prior_site[key])
        access = spec["site"].get("vehicle_access_requested")
        if isinstance(access, dict) and access.get("value") is False:
            spec["site"].pop("vehicle_access_side", None)

        from src.ai.rag.brief_contract import RESIDENTIAL_BRIEF_PROFILE

        self._apply_residential_brief_defaults(spec, mapping, previous_spec)
        self._apply_roof_brief_defaults(spec, mapping, previous_spec)
        # Reconcile the derived metal-sheet variant even on a solar-only revision.
        intent = mapping.get("solar", {}).get("intent")
        if intent in {"none", "ready", "installed"} and spec["roof"]:
            roof = spec["roof"]
            ready = intent != "none"
            roof["solar_ready"] = {"value": ready, "source": "calculation", "source_ref": "solar.intent"}
            material = roof.get("material", roof.get("roof_material"))
            if (isinstance(material, dict) and material.get("source") != "engineer"
                    and material.get("value") in {"metal_sheet", "metal_sheet_solar_ready"}):
                variant = "metal_sheet_solar_ready" if ready else "metal_sheet"
                roof["material"] = {**material, "value": variant}
                roof["roof_material"] = dict(roof["material"])

        # Unrelated revisions must not turn declared inputs back into assumptions.
        for key in ("pump_head_m", "soil_bearing_kpa", "water_tank_l", "septic_l", "ceiling_height_m",
                    "wall_exterior_mm", "wall_interior_mm", "floor_to_floor_m"):
            prior = ((previous_spec or {}).get("engineering") or {}).get(key)
            if isinstance(prior, dict) and (
                prior.get("source") == "engineer" or
                (prior.get("source") == "user" and mapping.get("engineering", {}).get(key) is None)
            ):
                spec["engineering"][key] = deepcopy(prior)

        # Freeze the existing preliminary height before stairs/roof use it.
        # An unrelated Brief revision retains the previous resolved choice.
        if mapping.get("engineering", {}).get("floor_to_floor_m") is None:
            prior_engineering = (previous_spec or {}).get("engineering")
            prior_height = (
                prior_engineering.get("floor_to_floor_m")
                if isinstance(prior_engineering, dict) else None
            )
            if isinstance(prior_height, dict) and prior_height.get("value") is not None:
                spec["engineering"]["floor_to_floor_m"] = deepcopy(prior_height)
            elif prior_height is not None and not isinstance(prior_height, dict):
                spec["engineering"]["floor_to_floor_m"] = {
                    **_RESIDENTIAL_STOREY_DEFAULT,
                    "value": prior_height,
                    "profile_id": "residential-storey-legacy-untyped-v0",
                }
            elif spec["engineering"].get("floor_to_floor_m", {}).get("value") is None:
                spec["engineering"]["floor_to_floor_m"] = dict(_RESIDENTIAL_STOREY_DEFAULT)

        # A room/budget revision must not silently discard previously selected
        # joinery. An explicit replacement (including clear) remains authoritative.
        if "opening_assemblies" not in mapping.get("catalog", {}):
            prior_catalog = (previous_spec or {}).get("catalog", {})
            if isinstance(prior_catalog, dict) and "opening_assemblies" in prior_catalog:
                spec["catalog"]["opening_assemblies"] = deepcopy(prior_catalog["opening_assemblies"])

        # Freeze the choice before geometry is created. Revisions inherit it
        # unless the current Brief explicitly changes it.
        if mapping.get("program", {}).get("layout_variant") is None:
            prior_program = (previous_spec or {}).get("program", {})
            prior_layout = prior_program.get("layout_variant")
            if isinstance(prior_layout, dict) and prior_layout.get("value") is not None:
                spec["program"]["layout_variant"] = deepcopy(prior_layout)
            elif prior_layout is not None and not isinstance(prior_layout, dict):
                spec["program"]["layout_variant"] = {
                    **_RESIDENTIAL_LAYOUT_DEFAULT,
                    "value": prior_layout,
                    "profile_id": "residential-layout-legacy-untyped-v0",
                }
            elif spec["program"].get("layout_variant", {}).get("value") is None:
                spec["program"]["layout_variant"] = dict(_RESIDENTIAL_LAYOUT_DEFAULT)

        # ── Default-only sections (architecture, electrical, etc.) ────
        for section in sorted(_SPEC_ONLY_SECTION_KEYS - set(user_sections)):
            spec[section] = self._compile_section_defaults(section)

        layout_profile = spec["program"].get("residential_brief_profile", {}).get("value")
        if layout_profile == RESIDENTIAL_BRIEF_PROFILE:
            spec["architecture"]["ceiling_targets_m"] = {"living_room": 2.70, "bedroom": 2.70}
            has_parking = spec["program"].get("parking_count", {}).get("value", 0) > 0
            floor_count_raw = spec["program"].get("floor_count", {}).get("value", 1)
            floor_count = int(floor_count_raw) if isinstance(floor_count_raw, (int, float)) else 1
            if has_parking:
                spec["architecture"]["ceiling_targets_m"]["parking"] = 3.00
                parking_mode = spec["program"].get("parking_ceiling_mode", {}).get("value")
                if parking_mode is not None:
                    spec["architecture"]["parking_ceiling_mode"] = parking_mode
            # Ensure preliminary storey height accommodates 2.70 m habitable / 3.00 m parking ceiling targets
            # when the caller did not explicitly fix floor_to_floor_m. For 2+ storey houses with enclosed
            # default parking, keep the stair-compatible 3.00 m storey height unless the caller requested more.
            if (mapping.get("engineering", {}).get("floor_to_floor_m") is None
                    and spec["engineering"].get("floor_to_floor_m", {}).get("source") not in {"user", "engineer"}):
                if floor_count <= 1:
                    required_f2f: float | None = 3.35 if has_parking else 3.20
                elif not has_parking:
                    required_f2f = 3.20
                else:
                    required_f2f = None
                if required_f2f is not None:
                    current_f2f = spec["engineering"].get("floor_to_floor_m", {}).get("value")
                    if not isinstance(current_f2f, (int, float)) or current_f2f < required_f2f:
                        spec["engineering"]["floor_to_floor_m"] = {
                            **_RESIDENTIAL_STOREY_DEFAULT,
                            "value": required_f2f,
                        }
            brief_height = spec["engineering"].get("ceiling_height_m", {})
            if brief_height.get("source") in {"user", "engineer"} and brief_height.get("value") is not None:
                spec["architecture"]["ceiling_height_m"] = brief_height["value"]
            spec["electrical"].setdefault("protect_all_branch_circuits", {
                "value": True, "source": "system_default", "confidence": 0.6,
            })
            # BQ-3: public zone partition preference (default open Living<->Dining + closed Thai kitchen)
            partition_entry = spec["program"].get("public_zone_partition_mode")
            partition_mode = (
                partition_entry.get("value")
                if isinstance(partition_entry, dict)
                else partition_entry
            ) or "open_living_dining_closed_kitchen"
            spec["architecture"]["public_zone_partition_mode"] = partition_mode
            # BQ-6: bedrooms default AC target (flexible to any user-requested room list)
            ac_entry = spec["program"].get("ac_target_rooms")
            ac_rooms = (
                ac_entry.get("value")
                if isinstance(ac_entry, dict)
                else ac_entry
            )
            if isinstance(ac_rooms, list):
                spec["hvac"]["ac_target_rooms"] = list(ac_rooms)
            else:
                spec["hvac"].setdefault("ac_target_rooms", ["bedroom"])
            # BQ-6: explicit user phase lock or automatic 1P -> 3P upgrade when 1P demand exceeds 80A
            explicit_phases = spec["program"].get("electrical_phases")
            phase_val = (
                explicit_phases.get("value")
                if isinstance(explicit_phases, dict)
                else explicit_phases
            )
            if phase_val in (1, 3):
                spec["electrical"]["phases"] = {
                    "value": int(phase_val), "source": "user", "confidence": 0.95,
                }
            else:
                spec["electrical"].setdefault("auto_upgrade_three_phase", {
                    "value": True, "threshold_a": 80.0,
                    "source": "system_default", "confidence": 0.8,
                })
            # BQ-7: narrow-lot priority
            narrow_entry = spec["program"].get("narrow_lot_priority")
            narrow_priority = (
                narrow_entry.get("value")
                if isinstance(narrow_entry, dict)
                else narrow_entry
            ) or "extend_depth"
            spec["architecture"]["narrow_lot_priority"] = narrow_priority

        # ── Bangkok foundation / bearing warnings ────────────────────────
        spec["warnings"] = self._compile_warnings(mapping)

        return spec

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _apply_residential_brief_defaults(
        self, spec: dict[str, Any], mapping: dict[str, Any], previous_spec: dict[str, Any] | None,
    ) -> None:
        from src.ai.rag.brief_contract import RESIDENTIAL_BRIEF_PROFILE

        explicit = mapping.get("program", {})
        prior = (previous_spec or {}).get("program", {})
        program = spec["program"]
        fields = ("residential_brief_profile", "target_house_area_m2", "floor_count",
                  "bedroom_count", "bathroom_count", "occupant_count", "parking_count",
                  "parking_side", "parking_integration", "parking_included_in_target_area",
                  "parking_custom_vehicle", "parking_vehicle_height_m", "parking_ceiling_mode",
                  "public_zone_partition_mode", "ac_target_rooms", "electrical_phases", "has_ev", "panel_profile",
                  "narrow_lot_priority", "stair_side", "economical_design_requested", "budget_million_thb")
        for key in fields:
            if key == "panel_profile" and explicit.get("electrical_phases") is not None:
                continue
            if explicit.get(key) is None and key in prior:
                previous = prior[key]
                program[key] = deepcopy(previous) if isinstance(previous, dict) else {"value": previous}
        if program.get("parking_count", {}).get("value") == 0:
            program.pop("parking_side", None)
            program.pop("parking_integration", None)
            program.pop("parking_included_in_target_area", None)
            program.pop("parking_custom_vehicle", None)
            program.pop("parking_vehicle_height_m", None)
            program.pop("parking_ceiling_mode", None)
        if program.get("residential_brief_profile", {}).get("value") != RESIDENTIAL_BRIEF_PROFILE:
            return
        program["residential_brief_profile"]["source"] = "system_default"
        for key, value in RESIDENTIAL_PROGRAM.items():
            if program.get(key, {}).get("value") is None:
                program[key] = {"value": value, "source": "system_default", "confidence": 0.6}

    def _apply_roof_brief_defaults(
        self, spec: dict[str, Any], mapping: dict[str, Any], previous_spec: dict[str, Any] | None,
    ) -> None:
        from src.ai.rag.brief_contract import RESIDENTIAL_BRIEF_PROFILE, ROOF_FIELD_ALIASES, roof_input_fields

        current = mapping.get("roof", {})
        prior = (previous_spec or {}).get("roof", {})
        roof = spec["roof"]
        residential = spec["program"].get("residential_brief_profile", {}).get("value") == RESIDENTIAL_BRIEF_PROFILE
        floors = spec["program"].get("floor_count", {}).get("value")
        if not current and residential:
            if prior:
                spec["roof"] = deepcopy(prior)
            elif floors == 2:
                roof["type"] = {"value": "hip_roof", "source": "system_default", "confidence": 0.6}
        if "input_fields" not in current:
            return

        selected = roof_input_fields(current)
        roof.pop("input_fields", None)
        roof.pop("material_selection_assumed", None)
        for key, alias in ROOF_FIELD_ALIASES.items():
            if key in selected:
                entry = roof[key]
                if key == "material" and current.get("material_selection_assumed"):
                    entry.update(source="inferred", confidence=0.6,
                                 selection_basis="concrete tile selected provisionally for an unspecified tile covering")
            elif (key == "slope" and "type" in selected and key in current
                    and isinstance(previous := prior.get(key, prior.get(alias)), dict)
                    and previous.get("source") == "system_default"):
                # A default pitch belongs to the roof form that supplied it.
                # Preserve user/engineer selections, including legacy scalars.
                entry = {"value": current[key], "source": "system_default", "confidence": 0.6}
            elif key in prior or alias in prior:
                value = prior.get(key, prior.get(alias))
                entry = deepcopy(value) if isinstance(value, dict) else {"value": value, "source": "user"}
            else:
                if key not in current and not (key == "type" and floors == 2):
                    continue
                value = "hip_roof" if key == "type" and floors == 2 else current[key]
                entry = {"value": value, "source": "system_default", "confidence": 0.6}
            roof[key] = entry
            roof[alias] = dict(entry)

    def _compile_section_user(
        self,
        section: str,
        user_values: dict[str, Any],
        confidence: dict[str, float],
    ) -> dict[str, dict[str, Any]]:
        """Compile a section that has user-provided values.

        User values override defaults; remaining defaults fill in.
        Fields NOT in defaults stay as user values; fields NEITHER
        in user nor in defaults get ``"source": "missing"``.

        Args:
            section: Section key (``"program"``, ``"site"``, ``"catalog"``).
            user_values: The mapping sub-dict for this section.
            confidence: Overall confidence dict (used for per-field
                        confidence of user inputs).

        Returns:
            Ordered dict of field_key → entry dict.
        """
        result: dict[str, dict[str, Any]] = {}

        # Build a set of all known fields (user + defaults + explicitly tracked)
        all_keys: set[str] = set(user_values.keys())
        section_defaults = self._defaults.get(section, {})
        all_keys.update(section_defaults.keys())

        # Track which fields got a user value (for missing detection)
        resolved_by_user: set[str] = set()

        for field_key in sorted(all_keys):
            user_val = user_values.get(field_key)

            if user_val is not None:
                # User provided this field → create entry with source="user"
                # (must match FieldSource enum: "user", not "user_input")
                field_conf = confidence.get(field_key, confidence.get("overall", 0.9))
                if isinstance(field_conf, str):
                    try:
                        field_conf = float(field_conf)
                    except (ValueError, TypeError):
                        field_conf = 0.9
                entry: dict[str, Any] = {
                    "value": user_val,
                    "source": "user",
                    "confidence": field_conf,
                }

                # The Brief parser also returns derived site values. Preserve the
                # wrapper for downstream geometry without claiming owner input.
                if (
                    section == "site"
                    and field_key in {
                        "setback_front", "setback_front_m", "front_setback_m",
                        "setback_side", "setback_side_m", "side_setback_m",
                        "setback_rear", "setback_rear_m", "back_setback_m",
                    }
                    and isinstance(user_val, dict)
                    and user_val.get("status") == "code_calculated"
                ):
                    entry["source"] = "inferred"
                    entry["source_ref"] = f"brief.site.{field_key}.code_calculated"

                # Copy metadata (unit, standard, source_article, is_engineer_only)
                # from the default entry so user overrides don't lose it.
                if field_key in section_defaults:
                    default_entry = section_defaults[field_key]
                    for meta_key in ("unit", "standard", "source_article", "is_engineer_only"):
                        if meta_key in default_entry and meta_key not in entry:
                            entry[meta_key] = default_entry[meta_key]

                resolved_by_user.add(field_key)
                result[field_key] = entry

            elif field_key in section_defaults:
                # No user value but default exists → use default
                result[field_key] = dict(section_defaults[field_key])

            # If neither — leave for missing detection below

        # Mark fields that exist in user_values as None as "missing"
        for field_key in user_values:
            if (
                field_key not in resolved_by_user
                and user_values.get(field_key) is None
                and field_key not in section_defaults
            ):
                result[field_key] = {"value": None, "source": "missing"}

        return result

    def _compile_section_defaults(
        self,
        section: str,
    ) -> dict[str, dict[str, Any]]:
        """Compile a section that has NO user values — only defaults.

        Every known default for this section is included. Fields without
        a default are omitted (they will be filled by later engineering
        phases).

        Args:
            section: Section key (e.g. ``"architecture"``, ``"electrical"``).

        Returns:
            Dict of field_key → entry dict for all defaults in this section.
        """
        section_defaults = self._defaults.get(section, {})
        return {
            leaf: dict(entry) for leaf, entry in sorted(section_defaults.items())
        }

    def _compile_warnings(self, mapping: dict[str, Any]) -> list[dict[str, Any]]:
        """Emit validation warnings based on mapping values.

        Current rules:
        - If ``civil.foundation.type_default`` is ``spread_footing`` and
          the site is in a known soft-clay zone (Bangkok), emit a warning
          recommending pile foundation.

        Args:
            mapping: The mapping dict from ``BriefMappingResult``.

        Returns:
            List of warning dicts with ``field``, ``severity``, ``message`` keys.
        """
        warnings: list[dict[str, Any]] = []

        # Check foundation risk: if no geotechnical info → warn
        civil_defaults = self._defaults.get("civil", {})
        foundation_type = civil_defaults.get("foundation.type_default", {})
        foundation_note = civil_defaults.get("foundation.type_note", {})
        bearing_note = civil_defaults.get("soil.bearing_note", {})

        if foundation_type.get("value") == "spread_footing":
            warnings.append({
                "field": "civil.foundation.type_default",
                "severity": "caution",
                "message": (
                    "spread_footing assumed. ดินกรุงเทพเป็น soft clay "
                    "(วสท. 1008-38 §4.2) ต้องมี soil report ก่อนออกแบบฐานราก. "
                    "แนะนํา pile foundation หรือ consult วิศวกรโยธา"
                ),
            })

        # Also check the foundation type_note from migration 018
        if foundation_note:
            note_value = foundation_note.get("value", "")
            if note_value == "requires_geotechnical_design":
                warnings.append({
                    "field": "civil.foundation.type_note",
                    "severity": "caution",
                    "message": (
                        "คำเตือน: ดินกรุงเทพเป็น soft clay ต้องมี soil report "
                        "ก่อนออกแบบฐานราก (วสท. 1008-38 §4.2). "
                        "Bangkok soft clay commonly requires pile foundation."
                    ),
                })

        if bearing_note:
            bearing_value = bearing_note.get("value", "")
            if bearing_value == "requires_site_investigation":
                warnings.append({
                    "field": "civil.soil.bearing_note",
                    "severity": "caution",
                    "message": (
                        "ค่า bearing capacity 80 kPa เป็น assumption สำหรับ Bangkok เท่านั้น. "
                        "ห้ามใช้ค่าดังกล่าวในแบบก่อสร้างโดยไม่มีการทดสอบดินจริง "
                        "(วสท. มาตรฐานดิน)"
                    ),
                })

        return warnings

    def get_missing_field_keys(self, spec: dict[str, Any]) -> list[str]:
        """Return all field paths whose source is ``"missing"``.

        Useful for generating follow-up questions after compilation.

        Args:
            spec: A compiled spec_json dict.

        Returns:
            List of ``"section.field"`` strings for missing fields.
        """
        missing: list[str] = []
        for section, fields in spec.items():
            if not isinstance(fields, dict):
                continue
            for field_key, entry in fields.items():
                if isinstance(entry, dict) and entry.get("source") == "missing":
                    missing.append(f"{section}.{field_key}")
        return missing
