# Phase 28 Review Packet

## Scope

This packet covers calculator evidence, DrawingSet models, source-driven
architectural/MEP DXF, cross-artifact parity, engineer package anti-tamper,
variation tests and native AutoCAD local verification.

It does not claim construction-grade engineering approval. Synthesized geometry
remains `derived_preliminary` and must be reviewed by an engineer.

## Ownership Boundaries

| Layer | Owns | Must not own |
|---|---|---|
| Brief/Spec | user intent and selected design basis | rendered artifact values |
| calculators/evidence | formulas, units, rounding and resolved engineering values | drawing coordinates |
| DrawingSet/discipline models | topology, geometry and source maps | independent engineering recalculation |
| renderers | visual layout and file serialization | fallback engineering values |
| package/oracles | byte/hash/lineage/parity verification | product-data substitution |

## Main Changes

- calculator evidence is attached before render and independently verified
- electrical devices are materialized from calculated circuits and room source
- sanitary synthesized risers/outlets carry deterministic source references
- DXF includes editable RCP, roof, site, section, four elevations and MEP layers
  when their canonical source data exists
- source-rich sheets use objective >=80 scorecards; missing source hard-fails
- SLD, Load Schedule, Pipe Layout and DXF carry shared artifact traces
- engineer package verifies exact bytes, hashes, design run and source model
- canonical DXF linetypes remain valid over repeated export generation

## Evidence Matrix

| Gate | Verdict | Evidence |
|---|---|---|
| full backend type check | PASS | mypy, 192 source files |
| scoped lint | PASS | all changed/new Phase 28 Python files |
| pure model/render/parity | PASS | 85 tests |
| migrated PostgreSQL package/RBAC | PASS | 7 tests |
| DB semantic DXF/electrical placement | PASS | 17 tests |
| structural migration round-trip | PASS | 1 test, upgrade and downgrade body executed on disposable PostgreSQL |
| fresh migration chain | PASS | empty disposable database upgraded from base through 027/028; one Alembic head |
| full local backend suite | NO_VERDICT | process reached the bounded 30-minute timeout without a summary; exact-SHA CI remains authoritative |
| variation matrix | PASS_LOCAL | four distinct house scenarios, 100% source completeness |
| architectural scorecards | PASS_LOCAL_WITH_SOURCE | every source-rich sheet and category >=80 |
| anti-forgery | PASS_LOCAL | re-hashed manifest/scorecard/DXF tampering rejected |
| native AutoCAD local | PASS | both floors open/audit/save/reopen, 0 errors |
| exact-SHA CI | NEEDS_EVIDENCE | pending push |
| CD/canary/migration | NEEDS_EVIDENCE | pending push |
| deployed Brief-to-download | NEEDS_EVIDENCE | pending deployment |
| native AutoCAD on deployed bytes | NEEDS_EVIDENCE | must use downloaded production ZIP |

## Native Local Evidence

- scenario: 2 floors, 4 bedrooms, 3 bathrooms, 3-phase, solar,
  `wet_core_left`
- package SHA-256:
  `d0d076c56d0eff3fc6670f63927a01a81a4201b1122d432f9b8299888c046eb0`
- floor 1 SHA-256:
  `e856be74c96fa0c0508380f23c724ec42ae824be35778d0670893d2005eba73a`
- floor 2 SHA-256:
  `3bc9e0c8dd277b0520a2bf985764683e246ee73ebf81807c0314c6868caab748`
- drawing set model hash:
  `63ec874272f4bc2a362515d86f37b7d26b8fd0a7cfca3b5e9f741077ed04784d`

## Known Limits

- The native local scenario intentionally has no confirmed site, roof or
  section source, so its ZIP contains floor/RCP/sanitary sheets only. The
  source-rich architectural fixture proves those other views locally but is
  not production evidence.
- A zero-error AutoCAD AUDIT proves file compatibility, not engineering design
  approval, clash-free routing or visual equivalence to the Obsidian examples.
- Production live and manual visual sign-off remain mandatory hard gates.
- The broad local suite is not counted as PASS or FAIL because it returned no
  test summary before the bounded timeout. Focused results remain valid but do
  not replace the repository-wide CI gate.

## Delivery Verdict

`REVIEW_READY_LOCAL`.

Do not merge to `main` or mark Phase 28 complete until CI/CD, deployed evidence,
native audit of deployed bytes and the final anti-forgery gate pass for the same
commit and design run.
