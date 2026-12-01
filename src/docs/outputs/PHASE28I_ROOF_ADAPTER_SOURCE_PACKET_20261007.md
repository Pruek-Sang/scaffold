# Phase 28I Roof Adapter Source Packet

## Task Identity

2026-10-07, Artesia, canonical SCAFFOLD_canvas_detail worktree. Existing
Phase 28I source/detail closure; no LOD350 expansion. Inherited dirty checkout
retained. This is LOCAL_ONLY and overall NEEDS_EVIDENCE, not Phase acceptance.
The preceding conversational LOD recommendation added no implementation proof.

## Authority References

- AGENTS.md; .planning/STATE.md.
- Authoritative attachment 2d65a855-ac95-499a-bdf4-d13b45746d01/pasted-text-1.txt,
  including existing 6.7 source/recipe/scale contracts and current native checkpoint.
- src/docs/SECOND_BRAIN_AGENT_OS.md.
- src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md.
- src/docs/governance/REVIEW_PACKET_CONTRACT.md.
- PHASE28I_CURRENT_NATIVE_READABILITY_PACKET_20261007.md.

## Acceptance Contract

R1 MUST: preserve solved roof faces, trim, units, source identity and gaps in
DXF input, with equal solved/detail data in the existing PDF adapter.
R2 MUST: mutable source, DXF input and sibling export must not share nested
roof state. Editing one must not silently change another.
R3 MUST: retain missing-source declarations; do not invent solved geometry
for the legacy canonical fixture solely to make its A-401 look complete.
R4 NON_GOAL for this bounded patch: no roof solver, calculation, source
selection, API/auth, drawing scale or renderer geometry changes. This does
not waive any original Phase requirement.

## Source Investigation

Production already calls solve_rectangular_roof and build_roof_edge_trim in
brief_materialization._ensure_roof_plane. The architecture snapshot includes
roof properties and boundary rows. exports._map_dxf_composition passes those
properties to DXF; the PDF payload also retains them, and geometry_loader
copies solved geometry and edge trim. Code presence is not deployed proof.

The native diagnostic helper uses test_phase28_mep_dxf_mapper._input_from_spec.
That legacy fixture lacks solved roof faces. Its floor PDF/DXF parity test
explicitly expects aggregate CAD quality FAIL for auxiliary elevation sheets.
Thus the prior A-401 bare facades are not evidence that the modern solver is
absent, nor grounds to declare complete reference detail. No fixture geometry
was fabricated or upgraded in this patch. Opening/storey gaps remain open.

A separate reproducible defect exists at the DXF adapter boundary: dict(...)
only copied the top level. Nested solved_geometry/edge_trim/gaps remained
shared with source rows and sibling exports. Three hip/gable/mono-pitch controls
failed when editing a generated input changed the source fascia value.

## Changed Files

- src/backend/app/services/exports.py: deepcopy only the roof properties at
  the existing adapter boundary. No general export-service refactor.
- src/backend/tests/unit/test_export_geometry_payload.py: three existing-suite
  parameter cases check native-mm boundaries, elevations, source ID, PDF/DXF
  solved/detail equality and bidirectional mutation isolation. Existing legacy
  row fixture gains roof_type_code=None to represent its nullable ORM column,
  not an invented roof shape or weakened assertion.

## Evidence Matrix

| Requirement | Evidence | Status / limitation |
|---|---|---|
| R1/R2 | Final export-payload and architecture-snapshot suite: 17 passed | LOCAL PASS; in-memory rows, no DB/API acceptance |
| R2 negative control | roof-adapter-alias-red-20261007.xml: all three cases fail on source mutation | Reproduced before product fix |
| R1 existing source production adapter | Roof materialization contracts: 11 passed, 34 deselected | In-memory async adapter, not DB persistence proof |
| R1/R3 renderer regression | Architectural roof/elevation selection: 81 passed, 68 deselected | Existing geometry/presentation/source checks; not full variation/native suite |
| Scope | Ruff 0.15.22 and scoped diff check pass | Inherited unrelated modifications not reverted |
| Deployment/native/human | No new run, plot, deployed SHA or manual review | NEEDS_EVIDENCE |

An intermediate combined run had 16 PASS / 1 FAIL because its old SimpleNamespace
fixture omitted roof_type_code. The preserved roof-adapter-alias-green receipt
is NOT green overall. The final run includes the missing nullable field and
passes all 17; production behavior was not relaxed to satisfy that fixture.
SCAFFOLD_SKIP_DB_SEED=1 used only for these non-DB local suites; no integration,
live or account-isolation success is inferred. Zero selected-test skips.

CI-required already executes tests/unit, and CD backend suite executes tests
excluding live. The new adapter control is in that existing path; no duplicate
job/artifact upload added. This is configured coverage, not cloud execution.

## Exact Identity

SHA-256:

| File | Hash |
|---|---|
| exports.py | 3d9a19bc897877741616ca2e22e8ddf77f903a55fbece8b6eccb122f986dccdd |
| test_export_geometry_payload.py | ec28c727f4b0136d47f2dcf41639d3a8bb07e73873574409ed32d8791244a48e |
| roof-adapter-alias-red-20261007.xml | 540d0f25f4ffeeaaa6077321c56c9bc9e10077567e2aee7811f37f4c11ff53d6 |
| roof-adapter-source-parity-final-20261007.xml | f6be8f91e0033fd98e7895875d4af3b939ef08035803f7057720dc865ac22758 |
| roof-materialization-source-regression-20261007.xml | 10b5b1e5bf5ab2b23a5611767535f50b33bfc4f558b47729cc6f5ec6494008a1 |
| roof-elevation-adapter-regression-20261007.xml | e20ad6507616a99180fa208c8d9ae831fb79302be503e0308f93cd39e7601e05 |

Receipts are under canonical scratch/. Six retained XML files total 45,865
bytes, including the red/intermediate runs. No Actions/GCS uploads, exports,
paid service runs, deployment or production changes in this turn.

## Review And Remaining Work

Self-review: deepcopy cost is limited to existing roof properties; input values
are unchanged, no recomputation or source promotion. External reviewers not
invoked; no external PASS claimed.

Next: verify complete current persisted Brief/run geometry and actual native
per-part roof/opening/storey visibility, not just a legacy local TEST package.
All original A/P/E reference details, exact physical scale, readable annotations,
PDF/XLSX truth, deployed UI/download/isolation/native/human proof and economical
GCS-primary evidence closure remain mandatory OPEN. Generic native drafting
scores cannot stand in for missing reference components. Goal remains active.
