/**
 * Engineer-only field definitions — frontend mirror of backend's
 * ``app/constants/engineer_fields.py``.
 *
 * These root field names require a "Design Engineer" role to edit.
 * All nested sub-fields under these roots are also engineer-only.
 */

const ENGINEER_ONLY_ROOTS: ReadonlySet<string> = new Set([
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
]);

/**
 * Check whether a field path requires an engineer role to edit.
 *
 * Extracts the root field name (everything before the first ``.``) and
 * looks it up in the engineer-only set.
 *
 * @param fieldPath - A dotted field path, e.g. ``"structural_calculations.beam_load"``.
 * @param userRole - The current user's role string.
 * @returns ``true`` if the field is engineer-only AND the user lacks the role.
 */
export function isEngineerOnlyField(
  fieldPath: string,
  userRole: string,
): boolean {
  if (userRole === "Design Engineer" || userRole === "Engineer") {
    return false;
  }
  const rootField = fieldPath.split(".")[0] ?? fieldPath;
  return ENGINEER_ONLY_ROOTS.has(rootField);
}
