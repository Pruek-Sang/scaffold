"""
Engineer-only field definitions for spec editing permissions.

Defines which fields in the BIM project spec can only be edited by
users with the "Design Engineer" role. This provides a central whitelist
that all services import from — avoids scattered role checks.

Usage:

    from app.constants.engineer_fields import is_engineer_only_field

    async def update_spec(spec_id, data, current_user):
        engineer_fields = {
            f for f in data if is_engineer_only_field(f)
        }
        if engineer_fields and not user_is_engineer(current_user):
            raise HTTPException(status_code=403, ...)
"""

from __future__ import annotations

# ── Engineer-only field root names ─────────────────────────────────────
# These are the root field names (before any "." separator) that require
# a "Design Engineer" role to edit. All nested sub-fields under these
# roots are also considered engineer-only by convention.

ENGINEER_ONLY_FIELDS: frozenset[str] = frozenset({
    "structural_calculations",
    "electrical_load_schedule",
    "plumbing_design_pressure",
    "structural_beam_specs",
    "electrical_panel_capacity",
    "plumbing_pipe_sizing",
    "concrete_strength_fc",
    "rebar_grade",
    "steel_yield_stress",
    "foundation_type_eng",
    "structural_system_eng",
})


def is_engineer_only_field(field_path: str) -> bool:
    """Check whether a field path requires an engineer role to edit.

    The check extracts the root field name (everything before the first
    ``.``) and looks it up in the :data:`ENGINEER_ONLY_FIELDS` set.

    Args:
        field_path: A dotted field path, e.g. ``"structural_calculations.beam_load"``
                    or just ``"concrete_strength_fc"``.

    Returns:
        ``True`` if the root field is in the engineer-only set,
        ``False`` otherwise.
    """
    root_field = field_path.split(".", maxsplit=1)[0]
    return root_field in ENGINEER_ONLY_FIELDS
