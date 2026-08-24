# Phase 28 Handoff

## Current Checkpoint

Continue only in `D:\Linux_Work\SCAFFOLD_canvas_detail` on
`codex/phase28-engineer-ready-cad`. Do not create another worktree.

| Wave | Current state | Exit evidence |
|---|---|---|
| 28-0 Contract/Baseline | COMPLETE | canonical plan, reference, layer and formula inventories |
| 28-1 Calculation Authority | LOCAL_PASS | calculator evidence manifests, independent tamper checks, PostgreSQL migration to revision 028 |
| 28-2 Drawing Models | LOCAL_PASS | DrawingSet model, validation, source map and semantic hashes |
| 28-3 MEP Closure | LIVE_PASS_WITH_LIMIT | deployed 1P SLD/XLSX and sanitary PDF oracles pass; 3P remains local/CI proven |
| 28-4 Floor Plan/Canvas | BASELINE_LIVE_PASS | layout variants and deployed canvas/file evidence passed; production inputs remain preliminary |
| 28-5 RCP/Roof/Site | PASS_WITH_SOURCE_LIMIT | source-rich input produces editable sheets >=80; missing production source remains explicit |
| 28-6 Section/Elevation | PASS_WITH_SOURCE_LIMIT | section plus four elevations are editable/source-linked; engineer review remains required |
| 28-7 Professional DXF | NATIVE_DEPLOYED_PASS | deployed bytes passed parser/oracle and AutoCAD 2026 open/audit/save/reopen |
| 28-8 Cross-Artifact Parity | BASELINE_LIVE_PASS | exact trace, bytes, hashes and anti-tamper gates passed for baseline SHA/design run |
| 28-9 Variation Matrix | LOCAL_PASS | four house scenarios cover 1/2 floors, 1P/3P, solar on/off, three layout variants and changing wet rooms |
| 28-10 Refactor Review | COMPLETE | review packet reconciles baseline and refinement exact-SHA evidence |
| 28-11 Native/CD/Live | COMPLETE_WITH_DECLARED_LIMITS | main `0536838`, CI `31721056369`, CD `31721590904`, live gate `94528708716` |

Phase 28 verdict: `PASS_WITH_EVIDENCE` as a preliminary engineer-handoff
baseline, not construction approval. The deployed electrical scenario is
1-phase; 3-phase remains local/CI proven until exercised by a live variation.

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

## Closure Evidence

1. Merge SHA `0536838e9d638a0700e7512b0f87e202b3d782f8` passed CI
   `31721056369` and CD `31721590904`.
2. Production migration, canary readiness, smoke and 100% traffic promotion
   passed for frontend `00203-rcd`, gateway `00243-79k` and RAG `00225-p6n`.
3. Live file-open, visual, E2E and final anti-forgery gate passed; evidence
   artifacts `9190435926`, `9190513386` and `9190585624` were downloaded.
4. The live SLD and Load Schedule share all `22/22` circuit IDs with zero
   breaker/wire/load/phase value mismatches; SLD formal-symbol count is `49`.
5. The live 1-phase workbook contains `22` actual rows, no missing source row,
   formula evidence and connected/demand totals of `26,515.04/25,075.04 VA`.
6. Native AutoCAD proof remains valid for the deployed DXF baseline because
   this refinement did not modify DXF generation. Repeat it when DXF bytes or
   generator behavior changes.

## Residual Follow-up

1. Add a deployed 3-phase variation run before claiming 3-phase live closure.
2. Obtain engineer visual/design sign-off; automated PASS is not construction
   approval or clash/coordination certification.
3. Re-run native AutoCAD on exact deployed bytes whenever DXF generation changes.

## Guardrails

- no mock product data, placeholder routes or reference-image numbers
- no skip, bypass, `continue-on-error` or parser-only PASS
- no production cleanup outside exact test project IDs created by the live run
- no new worktree
- no future PASS claim without exact-SHA CI/CD/live closure

## Phase 28H Closed Handoff

Phase 28H is merged and deployed at
`9ac8e7fa017af68bda2cbf96afd84041402ec56f`.

1. CI `32761112599` passed on the exact merge SHA.
2. CD `32761730704` attempt 4 passed migration, canary, traffic, file-open,
   E2E, visual, catalog, native AutoCAD, and final anti-forgery gates.
3. Live verdict is `44/44` with `0` fail and `0` needs-evidence rows.
4. BOQ truth is `90/90`; SLD topology/render is `27/27` and `100/100`;
   Load Schedule is `32/32`; A-G variation is `1837/1837`.
5. Native AutoCAD 2026 opened, AUDITed, saved DWG, reopened, and AUDITed the
   deployed packages with `23/23` assertions.
6. Production serves 100% traffic from gateway `00248-mqt`, portal `00208-nr2`,
   and RAG `00230-qrb`.

Future agents must not reopen Phase 28H from the older local checkpoint. New
Solar/BOQ/SLD/electrical-DXF behavior requires a new scoped change and the same
exact-SHA live/native gate. The remaining architectural DXF package limitation
is separate: floor PDFs are separate exports, so package-internal DXF-to-PDF
dimension agreement is still unverified even though all local sheet scores are
at least `92.86` and native AutoCAD compatibility passed.
