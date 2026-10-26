# Phase 28I Real API/DB Source Review Packet

Date: 2026-10-09. Worker/self-reviewer: Artesia.
Worktree: `D:/Linux_Work/SCAFFOLD_canvas_detail`.
Base HEAD: `299a94b6693ba2fc1a2620d8b5be5b0708818763` plus inherited dirty files.
Full acceptance: NEEDS_EVIDENCE. Actual two-floor DXF export: FAIL.
Goal remains ACTIVE. No LOD350 implementation, commit, push, deploy or merge.

## Authority And Scope

Read with `28-SPEC.md`, `28-CONTEXT.md`, `28I-PLAN.md`, canonical detail closure
plan and mandatory attachment; `SCAFFOLD_CAD_QUALITY_GATE.md`, DXF composition,
`LIVE_ACCEPTANCE_TEST_PROTOCOL.md` and `REVIEW_PACKET_CONTRACT.md` still apply.
The existing 25-row CAD matrix in the room annotation review packet is not
superseded by this narrow local source checkpoint. Full Ref80, exact physical
scale, every required sheet/variation, same-run documents/Files, native,
deployed browser/isolation and human editing gates remain mandatory.

This is no-calculator-mock local ASGI API testing with real isolated PostgreSQL,
not a deployed live browser run. Test infrastructure injects the test database
and an ephemeral valid RSA JWT; it does not patch materialization, calculations,
catalog lookup or persisted geometry. Production credentials were not used.

## Reproduction And Repair

1. Actual Brief omitted storey height. The compiler emitted a provenance leaf
   with `value: null`; materialization's legacy scalar fallback did not unwrap
   it to a usable height. Two-floor Brief returned409 before a design run.
   The existing preliminary3m fallback is now frozen as a named, unit-bearing
   source profile during compilation. A prior resolved choice survives revision;
   explicit non-null invalid values remain invalid for downstream rejection.
   It is not a code-certified height or permission to rewrite historical runs.
2. The real house split lighting in one room across circuits. Per-circuit
   independent placement reused the same switch coordinates and nearly
   coincident light positions. E-101 correctly refused an ambiguous anchor.
   The preliminary placement builder now partitions one combined per-room/type
   point pool, preserves circuit inventory, IDs/labels and control links, and
   reserves distinct switch candidates. The0.4m switch separation is explicitly
   a preliminary placement profile, not certified installation clearance.
   Missing circuit IDs cannot consume another circuit's point pool. Counts,
   current, breaker, wire, demand, prices and calculator formulas are unchanged.
3. An RCP room leader preferred a wall midpoint occupied by dimension ink.
   The renderer now offers quarter/mid/three-quarter points on actual source
   edges, and binds the chosen actual target to leader/dot/text provenance.
   The1mm clearance, target identity, original geometry and text size remain.
   Fixed device routing uses side/Y/X/reference order before flexible room-edge
   targets, not randomly generated UUID order. This does not solve global dense
   routing; the real house remains red.
4. Export adapter carried `has_ev`/`has_solar` as provenance dictionaries.
   Deserialization applied `bool(dictionary)`, turning a wrapped false into
   true. Both handoff and deserialization now unwrap typed boolean values;
   ambiguous strings/numbers/dictionaries fail explicitly. Missing/null values
   retain historical false behavior. Spec/source provenance is preserved.

These changes do not reduce any CAD/layout oracle or replace engineering
geometry with reference images. There is no image-generation step.

## Evidence Matrix

| Requirement | Evidence | Status |
|---|---|---|
| Real two-floor Brief creates persisted source | Actual Brief API409 red; after repair real API creates11 rooms,44 wall rows, door/window rows and one shaft with two flights | LOCAL_ONLY |
| Same-run Canvas authority | Actual Canvas API room/wall/opening ID sets match snapshot; wall coordinates/project spec/run bindings compared exactly | LOCAL_ONLY, UI NOT_RUN |
| Independent BOQ arithmetic | Actual run BOQ rows: positive quantities/prices, Decimal line amounts, grand/discipline totals and provenance assertions | LOCAL_ONLY, PDF/XLSX parity OPEN |
| Split-circuit devices remain distinct and controlled correctly | Direct old-source duplicate-switch red; combined allocation, order permutation, missing-key control and exact control-ID/count checks | LOCAL_ONLY |
| Room leader can avoid occupied midpoint | Actual DXF entity red before repair; source edge/readback, target projection and independent segment-versus-ink clearance check | LOCAL_ONLY |
| UUIDs cannot change rail routing geometry | Two real DXF entity renders with exchanged IDs but unchanged references/anchors have identical leader coordinates | LOCAL_ONLY |
| Feature false stays false through export transport |6 product assertion failures/2 passes red; scalar/wrapped true/false, serializer and ambiguous-input controls | LOCAL_ONLY |
| Source-rich real house exports usable CAD | Actual export endpoint400 E-101 no clear leader path, despite source checks passing | FAIL |
| Native/editability/physical scale for that actual package | No accepted actual package was downloaded; no native execution or new native scale measurement | UNPROVEN |
| Ref80, full canonical scenario, Files/download/browser/isolation | Not satisfied by these source checks | OPEN |

## Test Receipts

- `storey-source-compiler-red-20261009.xml`:4 FAIL/5 PASS; current compiler and
  materialization suite109 PASS. The latter includes15 real-DB materialization
  tests plus pure compiler/adapter tests; it is not109 complete user journeys.
- `split-room-placement-collision-red-20261009.xml`: duplicate-switch assertion
  FAIL; placement suite8 PASS, also included in the final combined suite.
- `rcp-room-anchor-red-20261009.xml`: occupied-target routing FAIL;
  `rcp-source-anchor-order-fixed-20261009.xml`:2 PASS, no failures/errors/skips.
- `generator-feature-flags-db-red-20261009.xml`:6 FAIL/2 PASS. The earlier
  similarly named non-DB report has8 setup errors from the unconfigured default
  DB listener; those errors are not counted as product mutation evidence.
- `canonical-source-scoped-final-20261009.xml`:200 PASS in16.29s, no failures,
  errors or skips. Covers compiler/materialization, placement, export geometry,
  existing document contracts and snapshot tests; not complete CAD acceptance.
- `rcp-source-routing-regression-20261009.xml`:7 PASS in302.22s, no failures,
  errors or skips. Existing RCP room-label and SLD cases retained their checks.
- `canonical-api-db-ordered-fixed-20261009.xml`:1 FAIL in78.82s, no skip.
  Successful preceding assertions do not make this overall test PASS.
- Focused Ruff on ten product/test files and two scratch binders: PASS.
  Scoped `git diff --check`: PASS, CRLF normalization warnings only.
  Test counts above overlap and must not be added as unique coverage.

CI wiring inspection: `ci-cd.yml` backend job runs `pytest tests/` (excluding
only `tests/live/`), and `ci-required.yml` runs `tests/integration/`. Thus the
new test is collected by existing cloud jobs without another export-producing
job. This is wiring proof only: no dispatch or cloud run occurred this turn.

## Remaining Routing Failure

Latest actual source binding:
`scratch/canonical-api-db-ordered-fixed-20261009/test_phase28i_two_floor_brief_0/source-input.json`,
SHA256 `60ca4b538a2781b9e726bc1a7641f17b54787391c848df112479b6393b1b50c1`.
Run `42f1125b-79f5-44a6-8446-a7ae998a8c0d`.

Latest diagnostic:
`scratch/canonical-api-db-ordered-routing-red-20261009/routing-failure.json`.
E-101 Switch `SW-C-01-2`, source device
`9b2bd9cd-ce93-5062-bd5b-6f854f17fe96`, target paper coordinate
`(158.43442633015007,175.8410386924616)`, landing `(54.5,127.0)`.
Endpoint blocker lists are empty, but previously routed leaders prevent a
complete clear path. The bounded routing engine still fails closed.

Next action: jointly resolve route/slot assignments, or add explicit
source-backed continuation/detail contracts while preserving the complete
overview and every source target. Do not delete labels, relax clearance,
change coordinates to dodge the oracle, shrink fonts or mislabel scale.
The corrected test's final model-floor/lineage assertions are not reached yet.

Diagnostic replays use a deterministic local-diagnostic export ID; they are
not the bytes of a successful API download. Files named
`diagnostic-only-incomplete.dxf` are failure inspection artifacts, never
deliverables, live evidence, or engineer-ready packages.

## Environment, Cleanup And Cost

Owned portable PostgreSQL16.15 with pgvector0.8.6 ran only on127.0.0.1:55439.
Actual migrations001..029 reached `029_phase28h_provisional_catalog`; no stamp,
migration skip or Docker/production DB substitute. Production StandardProfile
seed function was used. The API project's fixture performs scoped cleanup.
Receipt queried the exact five captured API project IDs: remaining0.
Owned PostgreSQL was stopped with `pg_ctl -m fast -w stop`; socket closure
confirmed. Reusable runtime and isolated data directory are retained.

Receipt: `scratch/canonical-api-source-checkpoint-20261009.json`, SHA256
`5a280f3aaf5706d38d097c722b3a179ed4e67ac7c855706a3c806e59aca28d8b`.
It binds the exact ten current code/test files,24 JUnit reports, source
readbacks/inputs, diagnostics and database/runtime cleanup state.
Owned JUnit Bearer text was redacted without changing verdict nodes/counts.
Earlier setup failures remain errors; actual product red cases remain FAIL.

Local retained source/diagnostic/JUnit evidence:16,768,762 logical bytes,
excluding reusable tooling and the local cluster. Actions/GCS uploads0,
cloud dispatches0, new downloaded CAD packages0, native plots0, deploys0.
This is a local byte ledger, not measured Google billing or a global monthly
cost-cap claim. Partial diagnostic files are not uploaded as required proof.

Artesia self-review: source repairs have reproduced red controls and scoped
regression proof; dense CAD export and full delivery remain FAIL/NEEDS_EVIDENCE.
External GLM/GPT/Opus provider review NOT_RUN, as directed; no fabricated PASS.
No unrelated dirty work was reverted or bulk staged. Canonical plan, attachment
and STATE now point to this checkpoint without closing any mandatory gate.
