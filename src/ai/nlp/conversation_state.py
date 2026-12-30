"""Multi-turn conversation state for the brief NLP pipeline.

Accumulates extracted fields across multiple conversation turns.
Each turn produces a ``BriefMappingResult``; this module merges them
together using a "first-wins" strategy (previously confirmed values
are never overridden by later turns).

State is persisted inside the ``mapping_run.mapping_json`` under a
``"__conversation_state"`` key, so it survives across API calls.
"""

from __future__ import annotations

import copy
import re
import uuid
from dataclasses import dataclass, field
from typing import Any

from src.ai.contracts.brief_state_contract import (
    CORRECTION_CANDIDATE_FIELDS,
    apply_engineer_confirmation_decision,
    can_resolve_engineer_followup,
    classify_short_answer,
    is_ambiguous_engineer_short_answer,
    is_correction_candidate,
    normalize_engineer_confirmation,
)
from src.ai.rag.brief_contract import (
    RESIDENTIAL_BRIEF_PROFILE,
    ROOF_FIELD_ALIASES,
    BriefMappingResult,
    calculated_lot_area,
    roof_input_fields,
)

# ===================================================================
# Critical fields that determine is_ready
# ===================================================================
_CRITICAL_READY_FIELDS: list[tuple[str, str]] = [
    ("site", "land_area_sqw"),
    ("program", "occupant_count"),
    ("site", "front_orientation"),
]

# Fields that the user can provide in a turn (merged sections).
# roof and structure are derived by brief_contract.py from program/site/engineering
# data and must be preserved in the merged mapping so live tests (A6, A7) can read
# wall_layers, wall_thickness, floor_thickness, roof_type, roof_slope, roof_material.
_MERGE_SECTIONS: list[str] = ["program", "site", "catalog", "engineering", "roof", "structure", "solar"]
_NEGATED_FRONT_ALIGNMENT = re.compile(r"ไม่ตรงกับ\s*หน้าบ้าน")
_DIRECTION_IN_REPLY = re.compile(r"ทิศ(?:เหนือ|ใต้|ตะวันออก|ตะวันตก)|\b(?:north|south|east|west)\b")

# ===================================================================
# ConversationState dataclass
# ===================================================================


@dataclass
class ConversationState:
    """Mutable state for a multi-turn brief conversation.

    Each turn's ``BriefMappingResult`` is merged into ``merged_mapping``
    using a first-wins strategy — once a value is set, later turns cannot
    override it.  ``unresolved`` is recalculated after each merge.

    Supports a correction flow where users can change an already-set field:
    ``propose_correction()`` detects the change and asks for confirmation;
    ``apply_correction()`` commits or discards it based on user response.

    Attributes:
        conversation_id: The DB conversation UUID (``None`` before first turn).
        project_id: The project UUID.
        merged_mapping: Accumulated mapping dict with ``program``, ``site``,
            ``catalog`` sub-dicts.
        unresolved: Currently unresolved field name list.
        confidence: Per-field confidence dict.
        turn_count: Number of turns merged so far.
        is_ready: ``True`` when all critical fields are resolved.
        pending_correction: A proposed field change awaiting user confirmation,
            or ``None`` if no correction is pending. Each entry has ``field``,
            ``old_value``, ``new_value``, and ``source_text`` keys.
    """

    conversation_id: uuid.UUID | None
    project_id: uuid.UUID
    merged_mapping: dict[str, Any] = field(default_factory=lambda: _empty_mapping())
    unresolved: list[str] = field(default_factory=list)
    confidence: dict[str, float] = field(default_factory=dict)
    turn_count: int = 0
    is_ready: bool = False
    # NEW: pending correction that needs user confirmation
    pending_correction: dict[str, Any] | None = None

    configuration: dict[str, Any] = field(default_factory=dict)

    def merge_turn(self, result: BriefMappingResult) -> None:
        """Merge a new turn's ``BriefMappingResult`` into accumulated state.

        Rules:
        - User-provided values (non-``None``) from this turn fill in fields
          that are currently ``None`` in ``merged_mapping``.
        - Previously confirmed values are NOT overridden (first-wins).
        - ``unresolved`` is recalculated after merge.
        - ``is_ready`` is recalculated after merge.
        - ``turn_count`` is incremented by 1.

        Args:
            result: The ``BriefMappingResult`` from this turn's pipeline run.
        """
        self.turn_count += 1

        mapping = result.mapping

        turn_roof = mapping.get("roof", {})
        existing_roof = self.merged_mapping.setdefault("roof", {})
        existing_roof_inputs = roof_input_fields(existing_roof)

        # Merge each section using first-wins
        for section in _MERGE_SECTIONS:
            turn_section = mapping.get(section, {})
            merged_section = self.merged_mapping.setdefault(section, {})
            for key, value in turn_section.items():
                if merged_section.get(key) is None and value is not None:
                    merged_section[key] = value

        turn_site = mapping.get("site", {})
        merged_site = self.merged_mapping["site"]
        if turn_site.get("direction_conflict"):
            merged_site["direction_conflict"] = True
        elif turn_site.get("front_orientation") and turn_site.get("north_direction") is not None:
            merged_site.pop("direction_conflict", None)
        # A new pair must not certify a mix of old and new dimensions.
        if turn_site.get("explicit_lot_rectangle") is False:
            merged_site["explicit_lot_rectangle"] = False
        elif any(
            turn_site.get(key) is not None and turn_site[key] != merged_site.get(key)
            for key in ("plot_width_m", "plot_depth_m")
        ):
            if merged_site.get("explicit_lot_rectangle") is not False:
                merged_site.pop("explicit_lot_rectangle", None)
        elif turn_site.get("explicit_lot_rectangle") is True:
            merged_site["explicit_lot_rectangle"] = True

        # A new location replaces the earlier one, as its region does below.
        if turn_site.get("province"):
            merged_site["province"] = turn_site["province"]
        if turn_site.get("wind_exposure"):
            merged_site["wind_exposure"] = turn_site["wind_exposure"]

        solar = mapping.get("solar") or {}
        if solar.get("intent") in {"none", "ready", "installed"}:
            destination = self.merged_mapping["solar"]
            if solar["intent"] == "none":
                destination.clear()
            if "panel_watt" in solar or "requested_total_watt" in solar:
                destination.pop("unconfirmed_watt", None)
            elif "unconfirmed_watt" in solar:
                destination.pop("panel_watt", None)
            destination.update(solar)

        # A new explicit selection replaces only the reversible preference.
        # Counts and individually confirmed dimensions retain their existing policy.
        if mapping.get("program", {}).get("electrical_phases") is not None:
            self.merged_mapping["program"].pop("panel_profile", None)
        for preference in ("region_code", "ac_target_rooms", "electrical_phases", "panel_profile", "has_ev",
                           "public_zone_partition_mode"):
            incoming = mapping.get("program", {}).get(preference)
            if incoming is not None:
                self.merged_mapping["program"][preference] = incoming
        if mapping.get("program", {}).get("ev_conflict"):
            self.merged_mapping["program"]["ev_conflict"] = True
        elif mapping.get("program", {}).get("has_ev") is not None:
            self.merged_mapping["program"].pop("ev_conflict", None)
        variant = mapping.get("program", {}).get("layout_variant")
        if variant in ("wet_core_left", "wet_core_right"):
            self.merged_mapping["program"]["layout_variant"] = variant

        if turn_roof.get("cancel_carport_deck"):
            existing_roof.pop("carport_roof_style", None)
            existing_roof.pop("cancel_carport_deck", None)
        if "input_fields" in turn_roof:
            selected = roof_input_fields(turn_roof)
            if "type" in selected:
                for option in ("roof_style", "parapet"):
                    existing_roof.pop(option, None)
                    if option in turn_roof:
                        existing_roof[option] = turn_roof[option]
                if "slope" not in existing_roof_inputs and "slope" not in selected and "slope" in turn_roof:
                    existing_roof["slope"] = existing_roof["roof_slope"] = turn_roof["slope"]
            for field in selected:
                value = turn_roof[field]
                existing_roof[field] = value
                existing_roof[ROOF_FIELD_ALIASES[field]] = value
            existing_roof["input_fields"] = sorted(existing_roof_inputs | selected)
            if "material" in selected:
                existing_roof["material_selection_assumed"] = turn_roof["material_selection_assumed"]
            if existing_roof["input_fields"]:
                existing_roof["source_status"] = "user_provided"

        # Solar can change in a later turn that contains no roof description.
        intent = self.merged_mapping["solar"].get("intent")
        if intent in {"none", "ready", "installed"} and existing_roof:
            ready = intent != "none"
            existing_roof["solar_ready"] = ready
            if existing_roof.get("material") in {"metal_sheet", "metal_sheet_solar_ready"}:
                material = "metal_sheet_solar_ready" if ready else "metal_sheet"
                existing_roof["material"] = existing_roof["roof_material"] = material

        # A driveway is a reversible preference. A cancellation also clears the
        # selected side so it cannot reach the site layout in the next spec.
        access_requested = mapping.get("site", {}).get("vehicle_access_requested")
        if isinstance(access_requested, bool):
            site = self.merged_mapping["site"]
            site["vehicle_access_requested"] = access_requested
            if not access_requested:
                site.pop("vehicle_access_side", None)

        tank_side = mapping.get("site", {}).get("wastewater_tank_side")
        if tank_side is not None:
            self.merged_mapping["site"]["wastewater_tank_side"] = tank_side

        parking = mapping.get("program", {})
        if parking.get("parking_count") == 0:
            program = self.merged_mapping["program"]
            program["parking_count"] = 0
            program.pop("parking_side", None)
            program.pop("parking_integration", None)
            program.pop("parking_included_in_target_area", None)
            program.pop("parking_custom_vehicle", None)
            program.pop("parking_vehicle_height_m", None)
            program.pop("parking_ceiling_mode", None)
        elif any(parking.get(key) is not None for key in ("parking_side", "parking_integration")):
            program = self.merged_mapping["program"]
            if program.get("parking_count") == 0:
                program["parking_count"] = parking["parking_count"]
            for key in ("parking_side", "parking_integration"):
                if parking.get(key) is not None:
                    program[key] = parking[key]

        for field in ("parking_included_in_target_area", "parking_vehicle_height_m", "parking_ceiling_mode"):
            if field in parking:
                self.merged_mapping["program"][field] = parking[field]
        # The latest answer decides, so a customer can take the supported choice in a later turn.
        for field in ("supported_stair_shape", "supported_house_level", "supported_ground_level"):
            if field in parking:
                self.merged_mapping["program"][field] = parking[field]
        stair_side = parking.get("stair_side")
        if stair_side in ("left", "right"):
            self.merged_mapping["program"]["stair_side"] = stair_side

        normalize_engineer_confirmation(self.merged_mapping)
        self._refresh_site_aliases()

        # Recalculate unresolved from the accumulated merged_mapping.
        # Using result.unresolved directly would reflect only the latest turn
        # and could allow previously resolved fields to reappear.
        from src.ai.rag.brief_contract import _unresolved_fields

        self.unresolved = _unresolved_fields(self.merged_mapping)

        # Update confidence: new turn values win only if current is missing
        for key, value in result.confidence.items():
            if key not in self.confidence:
                self.confidence[key] = value

        # Recalculate is_ready
        self.is_ready = self._check_ready()

    def to_brief_result(self) -> BriefMappingResult:
        """Convert current state back to a ``BriefMappingResult``.

        Returns:
            A frozen ``BriefMappingResult`` representing the accumulated
            state. Follow-up questions are generated from unresolved fields.
        """
        from src.ai.rag.brief_contract import _follow_up_questions

        return BriefMappingResult(
            mode="brief",
            mapping=copy.deepcopy(self.merged_mapping),
            unresolved=list(self.unresolved),
            confidence=dict(self.confidence),
            follow_up_questions=_follow_up_questions(self.unresolved, self.merged_mapping),
        )

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def can_generate_preliminary(self) -> bool:
        """Allow an unsigned draft only when all other readiness checks hold."""
        return self._check_ready(preliminary=True)

    def _check_ready(self, *, preliminary: bool = False) -> bool:
        """Check whether all critical fields are populated.

        Returns:
            ``True`` when all fields in ``_CRITICAL_READY_FIELDS``
            have non-``None`` values in ``merged_mapping``.
        """
        from src.ai.rag.brief_contract import _site_area_conflict

        # A single active confirmation has a yes/no reply on the next turn.
        # Wait for it before persisting a new spec version. Optional missing
        # site facts still allow a preliminary concept draft.
        if not preliminary and self.unresolved == ["engineer_default_confirmation"]:
            return False
        blocking_fields = {
            "ev_conflict", "direction_conflict", "site_shape", "vehicle_access_side", "supported_roof_type", "valid_roof_slope",
            "supported_stair_shape", "supported_house_level", "supported_ground_level",
            "solar_target_load", "carport_roof_style",
            "parking_area_basis", "parking_vehicle_height_m",
        }
        if any(key.startswith("solar_input_") for key in self.unresolved):
            return False
        if blocking_fields.intersection(self.unresolved) or _site_area_conflict(self.merged_mapping) is not None:
            return False
        if self.merged_mapping.get("program", {}).get("residential_brief_profile") == RESIDENTIAL_BRIEF_PROFILE:
            return True
        for section, key in _CRITICAL_READY_FIELDS:
            section_data = self.merged_mapping.get(section, {})
            if section == "site" and key == "land_area_sqw" and calculated_lot_area(section_data) is not None:
                continue
            if section_data.get(key) is None:
                return False
        return True

    def propose_correction(self, new_mapping: dict[str, Any], source_text: str) -> str | None:
        """Detect if a new turn changes an existing field and propose a correction.

        Compares the new mapping against the current ``merged_mapping``.
        If a field that was previously set (non-``None``) has a different
        value in the new mapping, stores the change as ``pending_correction``
        and returns a confirmation prompt.

        Args:
            new_mapping: The mapping dict from the latest ``BriefMappingResult``.
            source_text: The raw user input that triggered the change, used
                for the confirmation prompt.

        Returns:
            A confirmation prompt string (e.g. ``"ตรวจพบการแก้ไข: ..."``)
            if a correction was detected, or ``None`` if no correction needed.
        """
        for section, candidate_keys in CORRECTION_CANDIDATE_FIELDS.items():
            new_section = new_mapping.get(section, {})
            merged_section = self.merged_mapping.get(section, {})
            for key, new_value in new_section.items():
                if key not in candidate_keys or not is_correction_candidate(section, key):
                    continue
                old_value = merged_section.get(key)
                if old_value is not None and new_value is not None and new_value != old_value:
                    if section == "site" and key == "front_orientation":
                        lowered = source_text.lower()
                        positive_text = _NEGATED_FRONT_ALIGNMENT.sub("", lowered)
                        explicit_front = any(
                            token in positive_text for token in ("หน้าบ้าน", "ถนน", "front", "road")
                        )
                        north_unresolved = "north_direction" in self.unresolved
                        if positive_text != lowered and not explicit_front:
                            if north_unresolved and _DIRECTION_IN_REPLY.search(positive_text):
                                merged_section["north_direction"] = new_value
                            continue
                        # A bare answer to the true-north question preserves the confirmed frontage.
                        if north_unresolved and not (
                            explicit_front or "เปลี่ยน" in lowered or "แก้" in lowered
                        ):
                            merged_section["north_direction"] = new_value
                            continue
                    self.pending_correction = {
                        "field": f"{section}.{key}",
                        "old_value": old_value,
                        "new_value": new_value,
                        "source_text": source_text,
                    }
                    field_label = key.replace("_", " ")
                    if isinstance(old_value, float):
                        old_display = f"{old_value:.1f}"
                        new_display = f"{new_value:.1f}"
                    else:
                        old_display = str(old_value)
                        new_display = str(new_value)
                    return (
                        f"ตรวจพบการแก้ไข: {field_label} จาก {old_display} → {new_display} "
                        f"ยืนยันไหมคะ? (พิมพ์ 'ใช่' เพื่อยืนยัน)"
                    )
        self.pending_correction = None
        return None

    def apply_correction(self, user_response: str) -> str:
        """Apply or discard the pending correction based on user response.

        Args:
            user_response: The user's confirmation text. Positive responses
                (``"ใช่"``, ``"yes"``, ``"ok"``, ``"ยืนยัน"``, ``"confirm"``)
                apply the change; negative responses (``"ไม่"``, ``"no"``,
                ``"cancel"``) discard it.

        Returns:
            A status message indicating what happened.

        Raises:
            ValueError: If there is no pending correction.
        """
        if self.pending_correction is None:
            raise ValueError("No pending correction to apply")

        response_lower = user_response.strip().lower()
        positive = {"ใช่", "yes", "ok", "okay", "ยืนยัน", "confirm", "y", "yeah"}
        negative = {"ไม่", "no", "cancel", "n", "nah", "ไม่ใช่", "nope"}
        tokens = response_lower.split()
        first_token = tokens[0] if tokens else ""

        # Recognise the UI button phrasings too (Bug A6): the frontend sends
        # "Confirm <field> = <value>", "Keep <field> = <value>", and
        # "Confirm all extracted BIM parameters" verbatim. Exact-token matching
        # alone treats these as ambiguous → the correction never applies and the
        # conversation loops. A "keep" reply means keep the OLD value (reject).
        is_positive = (
            response_lower in positive
            or first_token in positive
            or response_lower.startswith("confirm")
        )
        is_negative = (
            response_lower in negative
            or first_token in negative
            or response_lower.startswith("keep")
        )

        if is_positive and not is_negative:
            # Apply the correction
            field_path = self.pending_correction["field"]
            section_name, key = field_path.split(".", 1)
            if section_name in self.merged_mapping:
                self.merged_mapping[section_name][key] = self.pending_correction["new_value"]
            self.pending_correction = None
            self._recalculate_after_correction()
            return f"แก้ไข {field_path} เรียบร้อยแล้วค่ะ"

        if is_negative and not is_positive:
            self.pending_correction = None
            return "ยกเลิกการแก้ไขแล้วค่ะ"

        # Ambiguous response — keep pending, ask again
        return (
            f"ไม่เข้าใจ '{user_response}' กรุณาตอบ 'ใช่' หรือ 'ไม่' "
            "เพื่อยืนยันการแก้ไข"
        )

    def _refresh_site_aliases(self) -> None:
        from src.ai.rag.brief_contract import _derive_site_aliases

        site = self.merged_mapping.setdefault("site", {})
        site.update(_derive_site_aliases(site))

    def _recalculate_after_correction(self) -> None:
        """Recalculate unresolved fields and is_ready after applying a correction."""
        from src.ai.rag.brief_contract import _unresolved_fields

        normalize_engineer_confirmation(self.merged_mapping)
        self._refresh_site_aliases()
        self.unresolved = _unresolved_fields(self.merged_mapping)
        self.is_ready = self._check_ready()

    def resolve_contextual_acknowledgement(self, user_text: str) -> bool:
        """Resolve a yes/no answer against the active engineer follow-up.

        A bare ``ใช่`` / ``ไม่`` is unsafe as a global parser rule because it may
        target several different questions. It is accepted only when the state
        proves that the engineer confirmation is the active target.
        """
        decision = classify_short_answer(user_text)
        if decision is None:
            return False
        if not can_resolve_engineer_followup(self.unresolved, user_text):
            return False

        apply_engineer_confirmation_decision(self.merged_mapping, decision)
        self._recalculate_after_correction()
        return True


# ===================================================================
# Turn orchestration (pure — extracted from the brief endpoint so it is
# unit-testable without a database)
# ===================================================================


@dataclass
class TurnOutcome:
    """Result of applying one conversation turn via :func:`advance_turn`.

    Attributes:
        response_override: Correction prompt / confirmation text to show INSTEAD
            of the default response, or ``None`` to use the default.
        correction_applied: ``True`` when a pending correction was *resolved*
            this turn (confirmed or rejected — i.e. no longer pending).
        correction_proposed: ``True`` when a NEW correction was proposed this
            turn and is awaiting confirmation.
    """

    response_override: str | None
    correction_applied: bool
    correction_proposed: bool
    turn_intent: str = "brief_data"
    unresolved_before: list[str] = field(default_factory=list)
    unresolved_after: list[str] = field(default_factory=list)
    correction_field: str | None = None


def advance_turn(
    state: ConversationState,
    result: BriefMappingResult,
    user_text: str,
) -> TurnOutcome:
    """Apply one conversation turn to ``state``. Pure; performs no I/O.

    Order of operations:
      1. If a correction is pending, resolve it. When it is resolved (confirmed
         or rejected — not left ambiguous) we STILL merge the turn's new fields
         (**Bug #1A fix**: answers carried on the confirm turn must not be lost).
      2. Otherwise merge normally and check whether this turn changed a
         previously-set field (propose a new correction).

    Returns a :class:`TurnOutcome` whose ``response_override`` the caller uses to
    override the default response text.
    """
    unresolved_before = list(state.unresolved)
    if state.pending_correction is None and "vehicle_access_side" in unresolved_before:
        side = {"ซ้าย": "left", "ฝั่งซ้าย": "left", "ด้านซ้าย": "left",
                "ขวา": "right", "ฝั่งขวา": "right", "ด้านขวา": "right"}.get(user_text.strip())
        if side is not None:
            result.mapping.setdefault("site", {})["vehicle_access_side"] = side

    # Step 1 — resolve a pending correction first.
    if state.pending_correction is not None:
        correction_field = str(state.pending_correction.get("field", ""))
        try:
            correction_response = state.apply_correction(user_text)
        except ValueError:
            correction_response = None
        if correction_response is not None:
            resolved = state.pending_correction is None  # confirmed/rejected (not ambiguous)
            if resolved:
                # Bug #1A: still merge any NEW fields this turn carried.
                state.merge_turn(result)
                return TurnOutcome(
                    response_override=correction_response,
                    correction_applied=True,
                    correction_proposed=False,
                    turn_intent="correction_resolved",
                    unresolved_before=unresolved_before,
                    unresolved_after=list(state.unresolved),
                    correction_field=correction_field or None,
                )
            # Ambiguous response: user typed something that is neither confirm
            # nor reject. If this turn extracted new BIM data, the user is likely
            # answering the brief (not responding to the correction prompt).
            # Discard the stale correction and fall through to normal merge so
            # the turn's data is not silently dropped.
            state.pending_correction = None
            # Fall through to Step 2 (normal merge) below.

    parking_answer = classify_short_answer(user_text) if "parking_area_basis" in unresolved_before else None
    if parking_answer is not None:
        result.mapping.setdefault("program", {})["parking_included_in_target_area"] = parking_answer == "accepted"

    # Step 2 — normal merge.
    state.merge_turn(result)
    if parking_answer is not None:
        # The parking answer does not also resolve engineer confirmation.
        return TurnOutcome(
            response_override=None,
            correction_applied=False,
            correction_proposed=False,
            turn_intent="parking_area_answered",
            unresolved_before=unresolved_before,
            unresolved_after=list(state.unresolved),
        )
    if state.resolve_contextual_acknowledgement(user_text):
        return TurnOutcome(
            response_override=None,
            correction_applied=False,
            correction_proposed=False,
            turn_intent="engineer_confirmation_resolved",
            unresolved_before=unresolved_before,
            unresolved_after=list(state.unresolved),
        )

    if is_ambiguous_engineer_short_answer(state.unresolved, user_text):
        return TurnOutcome(
            response_override=(
                "ยังมีหลายข้อมูลที่ต้องยืนยันค่ะ กรุณาตอบพร้อมระบุหัวข้อ เช่น "
                "'ที่จอดรถ 1 คัน' หรือระบุค่าที่ระบบถามค่ะ"
            ),
            correction_applied=False,
            correction_proposed=False,
            turn_intent="ambiguous_followup_short_answer",
            unresolved_before=unresolved_before,
            unresolved_after=list(state.unresolved),
        )

    # Step 3 — detect a new correction (a previously-set field changed).
    correction_prompt = state.propose_correction(result.mapping, user_text)
    if correction_prompt is not None:
        return TurnOutcome(
            response_override=correction_prompt,
            correction_applied=False,
            correction_proposed=True,
            turn_intent="correction_proposed",
            unresolved_before=unresolved_before,
            unresolved_after=list(state.unresolved),
            correction_field=str(state.pending_correction.get("field"))
            if state.pending_correction is not None
            else None,
        )

    return TurnOutcome(
        response_override=None,
        correction_applied=False,
        correction_proposed=False,
        unresolved_before=unresolved_before,
        unresolved_after=list(state.unresolved),
    )


# ===================================================================
# Module-level helpers
# ===================================================================


def _empty_mapping() -> dict[str, Any]:
    """Create an empty mapping dict with the expected sections and all sub-keys.

    Returns:
        Dict with ``program``, ``site``, ``catalog``, ``engineering``, ``roof``,
        and ``structure`` sub-dicts populated with all recognised keys initialised
        to ``None`` or empty containers.  This ensures
        ``_unresolved_fields()`` does not encounter ``KeyError``.
    """
    return {
        "program": {
            "floor_count": None,
            "bedroom_count": None,
            "bathroom_count": None,
            "occupant_count": None,
            "parking_count": None,
            "budget_million_thb": None,
        },
        "site": {
            "land_area_sqw": None,
            "front_orientation": None,
            "plot_width_m": None,
            "plot_depth_m": None,
        },
        "catalog": {},
        "engineering": {
            "floor_to_floor_m": None,
            "ceiling_height_m": None,
            "wall_exterior_mm": None,
            "wall_interior_mm": None,
            "water_tank_l": None,
            "septic_l": None,
            "pump_head_m": None,
            "soil_bearing_kpa": None,
            "engineer_ack": None,
            "engineer_confirmation_status": None,
        },
        # Roof and structure are derived by brief_contract and must be
        # preserved for A6/A7 source_data live tests.
        "roof": {},
        "structure": {},
    }

def create_initial_state(project_id: uuid.UUID) -> ConversationState:
    """Create a fresh ``ConversationState`` for a new conversation.

    Args:
        project_id: The project UUID.

    Returns:
        A new ``ConversationState`` with no conversation ID, empty
        mapping, and ``is_ready=False``.
    """
    return ConversationState(
        conversation_id=None,
        project_id=project_id,
        merged_mapping=_empty_mapping(),
        unresolved=[],
        confidence={},
        turn_count=0,
        is_ready=False,
    )


def state_from_mapping_run(run: object) -> ConversationState:
    """Load a ``ConversationState`` from an existing ``BriefMappingRun`` row.

    The state is embedded in ``mapping_json`` under the
    ``"__conversation_state"`` key.  If the key is missing, returns
    a fresh state for the run's project.

    Args:
        run: A ``BriefMappingRun`` ORM instance (or any object with
             ``project_id``, ``mapping_json`` attributes).

    Returns:
        A reconstructed ``ConversationState``.
    """
    from src.ai.rag.brief_contract import _unresolved_fields

    mapping_json: dict[str, Any] = getattr(run, "mapping_json", {}) or {}
    state_data: dict[str, Any] = mapping_json.get("__conversation_state", {})

    project_id: uuid.UUID = getattr(run, "project_id", uuid.UUID(int=0))

    # Extract merged mapping from the raw mapping_json (without the state key).
    # Start with the empty mapping (which has all sub-keys) then overlay any
    # stored values so we never end up with missing keys.
    merged_mapping = _empty_mapping()
    for section in _MERGE_SECTIONS:
        stored = mapping_json.get(section, {})
        base = merged_mapping.setdefault(section, {})
        for key, value in stored.items():
            base[key] = value

    normalize_engineer_confirmation(merged_mapping)
    unresolved = _unresolved_fields(merged_mapping)

    confidence: dict[str, float] = state_data.get("confidence", {})
    turn_count: int = state_data.get("turn_count", 1)
    conv_id_str: str | None = state_data.get("conversation_id")
    conversation_id: uuid.UUID | None = (
        uuid.UUID(conv_id_str) if conv_id_str else None
    )

    # Restore pending_correction if present (CRITICAL-2 fix)
    pending_correction: dict[str, Any] | None = state_data.get("pending_correction")

    state = ConversationState(
        conversation_id=conversation_id,
        project_id=project_id,
        merged_mapping=merged_mapping,
        unresolved=unresolved,
        confidence=confidence,
        turn_count=turn_count,
        is_ready=False,
        pending_correction=pending_correction,
        configuration=copy.deepcopy(state_data.get("configuration", {})),
    )
    state.is_ready = state._check_ready()
    return state


def state_to_mapping_json(state: ConversationState) -> dict[str, Any]:
    """Encode a ``ConversationState`` into a mapping_json dict for persistence.

    The state is stored under the ``"__conversation_state"`` key,
    alongside the regular mapping fields.

    Args:
        state: The conversation state to persist.

    Returns:
        A dict suitable for ``BriefMappingRun.mapping_json``.
    """
    result = copy.deepcopy(state.merged_mapping)
    state_dict: dict[str, Any] = {
        "conversation_id": str(state.conversation_id) if state.conversation_id else None,
        "unresolved": list(state.unresolved),
        "confidence": dict(state.confidence),
        "turn_count": state.turn_count,
        "is_ready": state.is_ready,
    }
    if state.pending_correction is not None:
        state_dict["pending_correction"] = dict(state.pending_correction)
    if state.configuration:
        state_dict["configuration"] = copy.deepcopy(state.configuration)
    result["__conversation_state"] = state_dict
    return result
