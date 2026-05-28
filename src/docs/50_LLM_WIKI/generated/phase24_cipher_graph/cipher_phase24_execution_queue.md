# Cipher Phase 24 Execution Queue

Generated: 2026-05-28

This file distills the working session from the point where we decided to do the CAD Quality Gap Matrix + Reality Probe through the current Phase 24 graph handoff. It tells Cipher what to do next and what not to claim.

## 0. What Already Exists

These are handoff/reference artifacts, not acceptance proof:

| Artifact | Path | Use | Proof boundary |
| --- | --- | --- | --- |
| CAD current-state audit | `scratch/cad-quality-current-state/cad_quality_current_state_audit.md` | Shows current rows 1-25 vs code/test/live proof. | Snapshot only; refresh after code/doc changes. |
| CAD one-house probe | `scratch/cad-quality-current-state/cad_one_house_reality_probe.md` | Shows what current DXF/ZIP actually contains. | Local/probe artifact, not post-deploy proof. |
| Layer mismatch report | `scratch/cad-quality-current-state/layer_naming_mismatch.md` | Shows canonical-vs-code layer name mismatch. | Snapshot only. |
| Test coverage gap audit | `scratch/cad-quality-current-state/test_coverage_gap_audit.md` | Separates shallow tests from quality proof gaps. | Audit, not implementation. |
| Cipher checklist | `scratch/cad-quality-current-state/cipher_implementation_checklist.md` | Wave-by-wave implementation plan. | Checklist only. |
| Claude CAD/doc handoff | `scratch/cad-quality-current-state/claude_cad_and_document_quality_handoff.md` | Doc-fix/spec-lock context for Claude/Cipher. | Handoff only. |
| Probe artifacts | `scratch/cad-quality-current-state/artifacts/` | Saved DXF/ZIP/JSON files for manual inspection. | Current local artifact, not live proof. |
| CAD quality contract | `src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md` | Main Phase 24 CAD quality ceiling. | Contract, not implementation proof. |
| CAD hardening pass | `src/docs/reference/SCAFFOLD_CAD_QUALITY_GATE_HARDENING.md` | Rows 26-45 and discipline hardening. | Contract extension, not implementation proof. |
| Phase 24 review | `src/docs/reference/SCAFFOLD_PHASE24_DOC_REVIEW.md` | Catches readiness-overclaim holes. | Review input, not implementation proof. |
| Cipher graph pack | `src/docs/50_LLM_WIKI/generated/phase24_cipher_graph/` | Navigation, chunks, graph, prompt, queue. | Graph is not runtime proof. |

## 1. Current Ground Truth To Preserve

- Phase 24 is the final active SCAFFOLD readiness phase before a programming pause.
- Phase 24 is split into `24A Exporter Decision`, `24B CAD / Document / BOQ Quality Gate`, and `24S Minimum Security Baseline`.
- `PASS_WITH_EVIDENCE` is row-level only, not a top-level Phase 24 status.
- `READY_FOR_SALE` is forbidden unless paid-beta proof, external/security review or pentest, privacy/data retention, backup/incident policy, and no blocking quality gaps exist.
- Graphify, CodeGraph, BM25, matrices, current-state probes, green pytest, file-open parse, keyword presence, and `200 OK` are not acceptance proof.
- Missing source data is `NEEDS_DATA:<path>`.
- Missing code/test/gate is `NEEDS_IMPLEMENTATION`.
- Missing live/post-deploy proof is `NEEDS_EVIDENCE`.
- Contract violation is `FAIL_CONTRACT`.

## 2. Cipher Must Start With This Audit

Before any code change, Cipher must output a fresh matrix:

```text
Requirement | Doc row | Code exists | Parser test exists | Live/post-deploy proof exists | Status | Fix owner
```

Required coverage:

- CAD Quality base rows 1-24 from `SCAFFOLD_CAD_QUALITY_GATE.md`.
- Row 25 as Visual Live Gate dependency only.
- Hardening rows 26-45 from `SCAFFOLD_CAD_QUALITY_GATE_HARDENING.md`.
- BOQ / equipment / item ledger consistency rows.
- Engineering formula trace rows: electrical load balance, voltage drop, load schedule, pump, structural/civil quantities, BOQ quantities.
- 24S security smoke rows.

If docs or CAD/DXF/export code changed after the latest snapshot, run:

```powershell
py -3 scratch/cad_quality_current_state_audit.py
```

If the script is stale or incomplete, update the audit script only enough to classify the current state. Do not turn an audit into a fake pass.

## 3. Work Queue

### Queue A - Phase 24A Exporter Decision

Goal: close the original C5 exporter decision without mixing it with quality/security.

Cipher tasks:

1. Read current exporter/export package path and identify all document/package generators in scope.
2. Add or run benchmark command for p50/p95/p99 latency.
3. Produce timeout risk table for generators and package bundles.
4. Write/update `src/docs/decisions/C5_EXPORTER_EVALUATION.md`.
5. Final 24A status is `PASS_WITH_EVIDENCE` row-level only if benchmark data is non-empty and reproducible; otherwise `NEEDS_EVIDENCE`.

Do not make architecture changes under 24A unless the decision doc explicitly requires a follow-up implementation.

### Queue B - 24B CAD Quality Wave 1

Goal: make CAD files parser-readable at the drawing convention layer before claiming dimensional correctness.

Cipher tasks:

1. Lock canonical layer names across docs, generators, and validators.
2. Resolve legacy layer mismatch such as `E-LITE`, `E-POWR`, `S-PIPE-CW`, `S-PIPE-DR`, `A-TITLE`, and `X-SCAL-BAR`.
3. Add layer lineweight to the layer model and DXF output.
4. Create locked `SCAFFOLD-DIM-PLAN`, `SCAFFOLD-DIM-ELEV`, `SCAFFOLD-DIM-DETAIL`.
5. Lock `DIMTXT`, `DIMASZ`, `DIMEXO`, `DIMEXE`, `DIMDEC`, `DIMBLK`, and scale behavior.
6. Replace loose title text with `X-TBLK` title block schema with 10 parser-readable fields.

Expected proof:

- Local parser tests for layers, lineweight, DIMSTYLE, and title block.
- Negative tests for legacy/default styles (`Standard`, `ISO-25`) on acceptance dimensions.

### Queue C - 24B CAD Quality Wave 2

Goal: connect dimension geometry to source data.

Cipher tasks:

1. Emit `dim_source_map_floor-{N}.json` during generation, not post-hoc.
2. Reference each source map in manifest proofs with hash.
3. Attach `dim_id` XDATA appid `SCAFFOLD` to every acceptance DIMENSION.
4. Map each dimension to `source`, `expected_mm`, `actual_mm`, `tolerance_mm`, `source_status`, and provenance.
5. Ensure `building_id` is a real source/building id and is not equal to `design_run_id`.

Expected proof:

- Parser test that fails if source map is missing.
- Parser test that fails if `dim_id` XDATA is missing.
- Parser test that fails if dimension text overrides actual measurement dishonestly.

### Queue D - 24B CAD Quality Wave 3

Goal: create the reusable quality oracle before CI/CD promotion.

Cipher tasks:

1. Implement `cad_quality.py` or equivalent parser service.
2. Emit `cad_quality_verdict.json` with row-level results.
3. Include statuses: `PASS_WITH_EVIDENCE`, `PASS_CURRENT_SHALLOW`, `LOCAL_ONLY`, `NEEDS_TEST_PROMOTION`, `NEEDS_DATA`, `NEEDS_IMPLEMENTATION`, `FAIL_CONTRACT`.
4. Reuse the same parser in local semantic tests and future post-deploy tests.
5. Add fixtures for happy path, missing source data, and fake/wrong dimension failure.

Expected proof:

- Local parser tests cover CAD rows 1-24 and hardening rows where local artifact exists.
- Tests fail closed on missing manifest/source map/proof files.

### Queue E - 24B CAD Quality Wave 4

Goal: promote CAD quality to live/post-deploy proof only after Waves 1-3 exist.

Cipher tasks:

1. Add blocking post-deploy CAD quality job after live file-open and before final gate.
2. Use real live artifact/download path, no route mock, no fake fixture.
3. Upload DXF ZIP, manifest, `dim_source_map`, `cad_quality_verdict.json`, parser logs, and cross-artifact evidence.
4. Add final gate `needs` enforcement.
5. No `continue-on-error`.

Do not implement this before local/parser proof exists, unless the job is explicitly non-blocking exploratory and cannot be cited as acceptance.

### Queue F - 24B CAD Quality Wave 5

Goal: prove cross-artifact consistency.

Cipher tasks:

1. Join BIM/source fields, DXF dimensions, PDF labels, XLSX values, BOQ rows, and package manifest by shared ids.
2. Prove scale and dimension values are consistent between PDF and DXF.
3. Prove BOQ quantities are sourced from the same ledger as the discipline artifact.
4. Emit cross-artifact verdict records, not just screenshots or keyword checks.

Expected proof:

```text
source model -> generator output -> parser verdict -> live artifact -> review packet
```

### Queue G - BOQ / Equipment / Schedule Ledger

Goal: stop BOQ, CAD, schedules, and discipline docs from drifting.

Cipher tasks:

1. Audit whether a Canonical Item Ledger already exists. If not, propose the minimum schema before coding.
2. Every billable BOQ row must resolve to a ledger id.
3. Every electrical/sanitary/civil/architectural CAD or schedule item that should be billable must resolve to BOQ or be explicitly non-billable.
4. ZIP/package manifest must include proof references for BOQ and ledger lineage.
5. Any BOQ row without ledger source is `FAIL_CONTRACT`.
6. Any schedule/CAD item missing from BOQ is `FAIL_CONTRACT`.
7. Missing source model is `NEEDS_DATA:<path>`.

Expected proof:

- Parser/semantic test comparing BOQ rows to discipline schedules/CAD/equipment/device lists.
- Live/post-deploy artifact proof before any readiness claim.

### Queue H - Engineering Formula Quality

Goal: prove calculations, not just terms like footing/load/pump.

Cipher tasks:

1. Electrical load balance: prove panel/circuit source, phase assignment, per-circuit load, total load, and schedule output.
2. Voltage drop: require route length, voltage, current, conductor size, and resistance. Missing `electrical.circuits[].route_length_m` = `NEEDS_DATA`; computed VD without route length = `FAIL_CONTRACT`.
3. Pump/plumbing: prove WSFU/DFU or source flow basis, pipe sizing inputs, pump head/flow inputs, and artifact values.
4. Structural/civil: prove beam/column/footing quantities and concrete volume from actual geometry/source member ids.
5. BOQ: prove calculated quantities match source artifacts and ledger ids.
6. Ambiguous engineering data must become `NEEDS_DATA`, not guessed values.

Expected proof:

- One parser/semantic test per formula family.
- Negative test for missing input incorrectly producing a verified output.

### Queue I - MEP / Structural Spatial Consistency

Goal: prevent generated pipes, holes, wires, and devices from being physically incoherent.

Cipher tasks:

1. Audit existing source model for room polygons, wet rooms, fixtures, walls, columns, beams, openings, electrical routes, and pipe routes.
2. If geometry exists, implement checks that fixtures/pipes are in valid rooms/zones.
3. Check pipe/wire/penetration routes do not collide with columns/beams where geometry exists.
4. If only counts/totals exist and no route geometry exists, classify as `NEEDS_DATA`, not verified.
5. Link violations to artifact ids and source paths.

Expected proof:

- Rule-based spatial tests where geometry exists.
- `NEEDS_DATA:<path>` verdicts where required geometry does not exist.

### Queue J - 24S Minimum Security Baseline

Goal: get paid-beta security minimum without pretending it is a full pentest.

Cipher tasks:

1. User A cannot read/download user B project/spec/design-run/export/package.
2. Owner/engineer/contractor package authorization follows role and sign-off.
3. Private artifact direct URL without auth fails.
4. Direct service/RAG/exporter access without required gateway/auth identity fails.
5. Secret leak scan covers repo tree, CI logs, generated artifacts, review packets, screenshots, traces, and packages.
6. Auth refresh/session/CORS/basic rate-limit smoke exists.
7. Export/download creates an audit/security event or equivalent trace.

Expected proof:

- Local contract tests where possible.
- Live/post-deploy proof for environment-dependent checks.
- Missing credentials/env = `NEEDS_EVIDENCE`, not PASS.

## 4. What Cipher Must Not Do

- Do not edit evidence files, manifests, or review packets to create a pass.
- Do not mark accepted `NEEDS_EVIDENCE` as PASS.
- Do not use hidden text, invisible parser bait, or meaningless domain terms.
- Do not relax tests to match broken product behavior.
- Do not create broad skips, xfails, or `continue-on-error` on blocking gates.
- Do not claim LOD300 from brief defaults or preliminary materialization.
- Do not make post-deploy CAD quality blocking before local/parser quality oracle exists.
- Do not claim sale readiness without 24S plus external/security review or pentest and operations policies.

## 5. Minimum Final Report From Cipher

Cipher must return:

1. Branch status: 24A, 24B, 24S.
2. Full row matrix, including CAD rows 1-25 and hardening rows 26-45.
3. BOQ/equipment/schedule consistency matrix.
4. Engineering formula proof matrix.
5. Security smoke matrix.
6. Changed files and reason per file.
7. Commands run and raw result summary.
8. Live/post-deploy run IDs and artifact paths for every acceptance claim.
9. Review packet path.
10. Remaining gaps classified as `NEEDS_DATA`, `NEEDS_EVIDENCE`, `NEEDS_IMPLEMENTATION`, `FAIL_CONTRACT`, or `BLOCKED_WITH_REASON`.
11. Exactly one top-level Phase 24 readiness status.
