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
| 28-4 Floor Plan/Canvas | BASELINE_LIVE_PASS | layout variants and deployed canvas/file evidence passed; production inputs remain preliminary |
| 28-5 RCP/Roof/Site | PASS_WITH_SOURCE_LIMIT | source-rich input produces editable sheets >=80; missing production source remains explicit |
| 28-6 Section/Elevation | PASS_WITH_SOURCE_LIMIT | section plus four elevations are editable/source-linked; engineer review remains required |
| 28-7 Professional DXF | NATIVE_DEPLOYED_PASS | deployed bytes passed parser/oracle and AutoCAD 2026 open/audit/save/reopen |
| 28-8 Cross-Artifact Parity | BASELINE_LIVE_PASS | exact trace, bytes, hashes and anti-tamper gates passed for baseline SHA/design run |
| 28-9 Variation Matrix | LOCAL_PASS | four house scenarios cover 1/2 floors, 1P/3P, solar on/off, three layout variants and changing wet rooms |
| 28-10 Refactor Review | BASELINE_COMPLETE | baseline review packet and exact-SHA gates passed; SLD/XLSX refinement is local-review ready |
| 28-11 Native/CD/Live | BASELINE_COMPLETE | main `858b97a`, CI `31713050864`, CD `31713595283`; refinement HEAD still needs its own closure |

Phase 28 baseline verdict: `PASS_WITH_EVIDENCE` as a preliminary engineer-handoff
baseline, not construction approval. Current SLD/XLSX refinement verdict:
`LOCAL_PASS_AWAITING_EXACT_SHA_LIVE`.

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

1. Commit and push only the seven intended SLD/XLSX source-oracle-test files and
   these Phase 28 status documents; do not stage existing untracked evidence.
2. Monitor CI and CD for the refinement commit; do not accept skipped test bodies.
3. Run the deployed UI path: Brief -> Run Design -> Generate -> Preview -> Download.
4. Verify the deployed SLD and Load Schedule share circuit IDs, breaker, wire,
   load, phase, source model hashes and design-run lineage.
5. Require live XLSX parsing/formula/oracle evidence for actual row completeness,
   odd/even wire/conduit parity and source-voltage formulas.
6. Keep the refinement verdict `NEEDS_EVIDENCE` until live file-open, visual,
   E2E, artifact-upload/existence/download and anti-forgery gates all pass.

## Guardrails

- no mock product data, placeholder routes or reference-image numbers
- no skip, bypass, `continue-on-error` or parser-only PASS
- no production cleanup outside exact test project IDs created by the live run
- no new worktree
- no merge to `main` before exact-SHA CI/CD/live closure
