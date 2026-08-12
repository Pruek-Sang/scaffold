# Phase 28 Handoff

## Current Checkpoint

Continue only in `D:\Linux_Work\SCAFFOLD_canvas_detail` on
`codex/phase28-engineer-ready-cad`. Do not create another worktree.

| Wave | Current state | Exit evidence |
|---|---|---|
| 28-0 Contract/Baseline | COMPLETE | canonical plan, reference, layer and formula inventories |
| 28-1 Calculation Authority | LOCAL_PASS | calculator evidence manifests, independent tamper checks, PostgreSQL migration to revision 028 |
| 28-2 Drawing Models | LOCAL_PASS | DrawingSet model, validation, source map and semantic hashes |
| 28-3 MEP Closure | LOCAL_PASS | electrical and sanitary model values mapped to SLD, XLSX, pipe PDF and DXF |
| 28-4 Floor Plan/Canvas | PARTIAL | layout variants and source-driven floor geometry exist; deployed objective score is pending |
| 28-5 RCP/Roof/Site | LOCAL_PASS_WITH_SOURCE | source-rich test input produces editable sheets with every rubric category >=80%; production source coverage is pending |
| 28-6 Section/Elevation | LOCAL_PASS_WITH_SOURCE | section plus four elevations are editable/source-linked; production source coverage is pending |
| 28-7 Professional DXF | NATIVE_LOCAL_PASS | parser/oracle plus AutoCAD 2026 open/audit/save/reopen pass on both floors |
| 28-8 Cross-Artifact Parity | LOCAL_DB_PASS | exact electrical and sanitary trace, bytes, hashes and anti-tamper checks pass |
| 28-9 Variation Matrix | LOCAL_PASS | four house scenarios cover 1/2 floors, 1P/3P, solar on/off, three layout variants and changing wet rooms |
| 28-10 Refactor Review | IN_PROGRESS | static gates and regressions pass; review packet updated, remote review/CI pending |
| 28-11 Native/CD/Live | NEEDS_EVIDENCE | local native pass exists; deployed Brief-to-download and native audit of deployed bytes remain required |

Phase verdict: `REVIEW_READY_LOCAL`, not `PASS`.

## Implemented Contract

```text
Brief / persisted Spec
  -> calculator-owned evidence manifests
  -> electrical placements + sanitary routes + DrawingSet
  -> Canvas / PDF / XLSX / DXF renderers
  -> exact cross-artifact trace and hash proof
  -> package anti-tamper gate
```

- renderers consume calculated values; they do not derive breaker, wire, load,
  WSFU/DFU, pipe diameter, slope or structural quantities
- DXF MEP entities carry source IDs, source model hash and exact rendered values
- engineer package generation fails closed on missing/mismatched artifacts
- architectural auxiliary sheets use per-sheet scorecards with hard failures for
  unresolved source markers; a re-hashed forged scorecard is rejected
- generated DXF linetype definitions are stable across repeated exports and are
  accepted by native AutoCAD 2026

## Verified Results

| Gate | Result |
|---|---:|
| full backend mypy | `192 source files`, PASS |
| Ruff, Phase 28 changed/new Python files | PASS |
| pure model/render/parity regression | `85 passed` |
| package API/RBAC suite on migrated local PostgreSQL | `7 passed` |
| DB-backed semantic DXF and electrical placement suite | `17 passed` |
| structural profile migration upgrade/downgrade body | `1 passed` on disposable PostgreSQL |
| fresh database migration | base -> 028 PASS; one Alembic head |
| total test cases in the current focused closure | `110 passed`, no accepted skips |
| full local backend suite | `NO_VERDICT`; bounded 30-minute timeout, CI required |
| native AutoCAD 2026 floor 1 DXF and reopened DWG | `600 objects`, `0 found / 0 fixed` both times |
| native AutoCAD 2026 floor 2 DXF and reopened DWG | `600 objects`, `0 found / 0 fixed` both times |

Native package SHA-256:
`d0d076c56d0eff3fc6670f63927a01a81a4201b1122d432f9b8299888c046eb0`.

See `28-NATIVE-AUTOCAD-EVIDENCE.md` for exact file hashes and limits.

## Required Next Steps

1. Commit and push only the intended Phase 28 source, tests, migration and docs.
2. Monitor CI and CD for the exact pushed SHA; do not accept skipped test bodies.
3. Run the deployed UI path: Brief -> Run Design -> Generate -> Preview -> Download.
4. Verify PDF/XLSX/DXF bytes from the same design run/export IDs and package hash.
5. Download the deployed DXF ZIP and run native AutoCAD open/audit/save/reopen on
   those exact bytes.
6. Keep the final verdict `NEEDS_EVIDENCE` until live file-open, visual, E2E,
   artifact-upload/existence/download and anti-forgery gates all pass.
7. Only after Phase 28 closes, perform the requested SLD and Load Schedule visual
   refinement without changing calculator ownership or exact trace parity.

## Guardrails

- no mock product data, placeholder routes or reference-image numbers
- no skip, bypass, `continue-on-error` or parser-only PASS
- no production cleanup outside exact test project IDs created by the live run
- no new worktree
- no merge to `main` before exact-SHA CI/CD/live closure
