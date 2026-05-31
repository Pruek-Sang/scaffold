# Live Test Hardening Plan — Brief State Machine & LOD Edit

> Author: Claude (Opus 4.8) — proposed test strategy
> Date: 2026-06-01
> Status: PROPOSAL — for owner (นายท่าน) decision before implementation
> Scope: Post-deploy live E2E (`src/frontend/e2e/live-integration.spec.ts`) + backend live (`src/backend/tests/live/test_live_pipeline.py`)
> Related:
> - [`2026-05-30-brief-mode-bugs.md`](./2026-05-30-brief-mode-bugs.md) — the bugs that escaped to manual
> - [`2026-05-30-brief-mode-FINDINGS-REPORT.md`](./2026-05-30-brief-mode-FINDINGS-REPORT.md)
> - Phase 25 SPEC `.planning/phases/25-brief-robustness-cross-artifact-ux-hardening/25-SPEC.md`

---

## 0. Why this document exists

The brief-mode bugs of 2026-05-30 (Bug #0/#1/#2/#3/A6) all shipped to production
**with every automated test GREEN**. The post-mortem (`2026-05-30-brief-mode-bugs.md`
lines 176-200, 462-473) proves *why*: the tests checked **type/shape** ("`unresolved`
is a list", "`spec_generated` is a bool", "API returns 200") and **single-turn only** —
never the **multi-turn user journey** where the bugs actually live.

Since then the live E2E has been substantially hardened (see §2). This document does
three things:

1. **Inventories what the live E2E already proves** — so we do NOT rewrite passing
   coverage (a competing plan proposed re-building ~60% of what already exists).
2. **Names the real remaining gaps** — grounded in code, not vibes.
3. **Proposes 6 new test ideas, each targeting a bug *class* not a single instance**,
   with the rationale and the exact failure it would have caught.

**Guiding principle (from the post-mortem):** *Stop proving "a test passes". Start
proving "the user's state machine is correct" — brief incomplete → follow-up →
correction → confirm → refresh → canvas/spec/LOD edit.*

---

## 1. The root-cause insight that should drive every new test

The escaped bugs were not random. They share two structural root causes that the
findings report already documented:

- **A1/A2 — two parallel "unresolved" engines** (`pipeline._recalculate_unresolved`
  vs `brief_contract._unresolved_fields`) that can **drift** on Turn 2+. The API's
  `unresolved` comes from one; the follow-up questions historically came from the other.
  (`2026-05-30-brief-mode-bugs.md:462-465`)
- **A3 — "phantom unresolved" class:** any field pushed into `unresolved` with **no
  resolver** becomes a forever-question. Bug #2 (`north_direction`) and Bug #3
  (`engineer_default_confirmation`) are two *instances* of this one class.
  (`2026-05-30-brief-mode-bugs.md:466-468`)

> **Design consequence:** A test that asserts "the *specific* field `หน้ากว้าง` is not
> re-asked" only catches the *known* instance. A test that asserts the *invariant*
> ("no answered field is ever re-asked", "every askable field is resolvable",
> "follow-ups ⊆ unresolved") catches the **next** bug of the same class **before** it
> reaches manual testing. **New tests should assert invariants, not instances.**

---

## 2. What the live E2E ALREADY proves (do NOT rebuild)

Verified by reading `src/frontend/e2e/live-integration.spec.ts` in full (2596 lines).
These are already GREEN at the post-deploy gate. Re-proposing them is wasted work.

| Already-covered behavior | Evidence (file:line) |
|---|---|
| **Strict value assertions** on the golden brief (floor=2, bed=3, bath=2, land=50 sqw, occupant=4, parking=1, budget=2.5, orientation⊃north) — not "is a list" | `live-integration.spec.ts:735-749` `expectGoldenBriefMapping` |
| **Full multi-turn correction state machine** Turn1 → Turn2 (triggers correction) → Turn3 ("ใช่") that asserts *convergence* | `:2018-2111` "multi-turn correction merges answers and stops re-asking" |
| Bug #1A — explicit plot dims **merged, not lost**: `plot_width_m==12`, `plot_depth_m==16` (real values) | `:2074-2075` `expectNumericMapping` |
| Bug #1B — answered fields **not re-asked** | `:2077-2078` `t3Unresolved.has("plot_width")==false` |
| Bug #2/#3 — `north_direction` resolved + `engineer_ack==true` | `:2080-2088` |
| Follow-ups do not repeat answered questions | `:2090-2094` `expectFollowUpsDoNotMention([/หน้ากว้าง/i,...])` |
| Turn 3 must **converge to a generated spec** (real artifact) | `:2096-2103` `spec_generated==true` + `spec_id` truthy |
| **Prompt robustness** (typo / incomplete / partial-forgot) with strict `expectedResolved` + `expectedStillMissing` + `expectedUnresolvedFields` | `:1635-1799` Wave A tests |
| Bug #0 — conversation **survives page refresh** (localStorage snapshot before/after) | `:2242-2334` |
| LOD 200-300 inline edit calls **real `/revise` endpoint** + emits machine-readable proof JSON | `:2117-2236`, proof at `:2224` `lod-adjust-revise-proof.json` |
| Evidence gate (no "10 passed = release"): JUnit + proof parsing | `scratch/governance/assert_live_e2e_lod_adjust_proof.js`, wired `ci-cd.yml:1484-1489` |
| Verdict gate: parse `verdict.json`, block unaccepted `NEEDS_EVIDENCE` claiming PASS | `ci-cd.yml:1692-1727` `post-deploy-live-gate` |

> **Conclusion:** "Build a manual-brief-state-machine contract Turn1→2→3", "add strict
> value assertions plot_width==12", "follow-ups must not re-ask", "LOD adjust proof +
> gate", "verdict gate" are **already done**. Any plan proposing them as new has not
> read this file.

---

## 3. The REAL remaining gaps (grounded)

| Gap | Why it's real (evidence) | Bug class it leaves open |
|---|---|---|
| **No negative / over-resolve controls** | Every brief test proves "answered → clears". **Zero** tests prove "NOT answered → must NOT clear". | A bad fix that marks fields resolved too eagerly passes silently (the inverse of Bug #1). |
| **`test_live_pipeline.py` is smoke mislabeled as acceptance** | `test_live_pipeline.py:356` comment: *"spec_generated may be False. We assert the structure is correct."* + `:378,:403` **skip** the design-run/export assertions when `spec_generated` is false. Confirmed by `bugs.md:472`. | A regression that stops generating specs would not fail this file. |
| **LOD edit is single-field only** | `:2157` edits only the `bedroom` row. No invalid-value path, no engineer-only lock, no dimensional field, no version-increment / old-spec-immutability proof. | LOD 200-300 RBAC + ADR-002/005 invariants are unproven at the live gate. |
| **Refresh tested only after a *complete* turn** | `:2242` refreshes after a fully-converged brief. Never mid-`pending_correction` — which is exactly the state Bug #1 corrupted. | A persistence bug that only manifests during an in-flight correction is uncovered. |
| **No order-permutation coverage** | `bugs.md:340-353` Test Matrix lists "answer 4-at-once / 1-at-a-time / 2+2 / 3+1" all **"NOT TESTED"**. Bug #1 was *order-dependent*. | Merge bugs that depend on *which turn* a correction fires on. |
| **No dual-engine drift assertion** | Root cause A1/A2 (`bugs.md:464`) is routed-around, not guarded. | Silent drift between `unresolved` and `follow_up_questions` reintroducing Bug #2/#3 family. |

---

## 4. Proposed tests — 6 ideas, each with rationale

> Format per idea: **What** · **Why (the exact bug it kills)** · **Assertion shape** ·
> **Class vs instance** · **Effort**.

### Test #1 — Negative / over-resolve controls ⭐⭐⭐

**What.** A small set of adversarial single/multi-turn inputs that must **NOT** resolve
fields:
- `"ใช่"` sent as the *very first* message (no prior engineer context) → `engineering.engineer_ack` must **stay unset**, must NOT become `true`.
- `"ยังไม่แน่ใจ"` / `"ไม่รู้"` in answer to a follow-up → the targeted field must **stay in `unresolved`** (ambiguity ≠ resolution).
- A correction confirm `"ใช่"` must **merge the new field from the same turn AND keep the prior value** — never drop one for the other.

**Why.** Every existing brief test proves the *forward* direction (answer → clears). The
2026-05-30 family was a *merge/resolution* fault; the symmetric failure — resolving
something the user never confirmed — is **completely untested**. A future "fix" that
over-eagerly clears `unresolved` (a tempting way to make follow-ups stop) would pass
100% of today's suite and ship a silent correctness bug.

**Assertion shape.**
```
expect(unresolved).toContain("engineer_default_confirmation")   // NOT cleared by bare "ใช่"
expect(mapping.engineering.engineer_ack).not.toBe(true)
expect(unresolved).toContain("<field>")                          // ambiguity keeps it open
```

**Class vs instance.** Class — it guards the *resolution gate* itself, not one field.

**Effort.** Small (1 new test block, reuses `sendBriefAndAssert` `:1524`).

---

### Test #2 — Dual-engine drift guard ⭐⭐⭐

**What.** After **every** turn in any multi-turn test, assert the invariant:

> every field named in `follow_up_questions` is also present in `unresolved`
> (`follow_ups ⊆ unresolved`), and no field appears in `unresolved` that the mapping
> already has a concrete value for.

**Why.** This directly guards root cause **A1/A2** (`bugs.md:462-465`): two engines
computing "what's still open" that can disagree. Bug #2/#3 were visible precisely because
a question was asked for a field the other engine considered resolved. One cheap
invariant catches the *entire* drift class instead of whack-a-mole on individual fields.

**Assertion shape.**
```
const followUpFields = extractFields(body.follow_up_questions)
for (const f of followUpFields) expect(normalize(unresolved)).toContain(normalize(f))
for (const f of unresolved) expect(mappingHasConcreteValue(mapping, f)).toBe(false)
```

**Class vs instance.** Class — a structural invariant over the two engines.

**Effort.** Small (a shared helper called inside existing assert paths).

---

### Test #3 — Answer-ordering permutation matrix ⭐⭐⭐

**What.** Same 4 follow-up answers (plot_width, plot_depth, north, engineer), delivered in
4 different shapes, each against a fresh project, all asserted to **converge to the same
final mapping + spec**:
1. all 4 in one message
2. one per turn (4 turns)
3. 2 + 2 split
4. 3 + 1 split

**Why.** `bugs.md:340-353` explicitly lists these as **"NOT TESTED"**, and the original
Bug #1 was order-dependent — it only fired on a *later* turn that triggered a correction
(`bugs.md:62-67`: "reproduces consistently on any follow-up turn that triggers
correction"). The current multi-turn test pins **one** ordering. Convergence must be
order-invariant; this matrix proves it.

**Assertion shape.** For each ordering, the final turn must equal the canonical target:
```
expectNumericMapping(final.mapping, "site.plot_width_m", 12)
expectNumericMapping(final.mapping, "site.plot_depth_m", 16)
expect(final.spec_generated).toBe(true)
expect(normalize(final.unresolved)).toHaveLength(0)
```

**Class vs instance.** Class — order-invariance of the merge engine.

**Effort.** Medium (parameterized test; ~4 runs × ~90s — watch the 6-min per-test budget,
may split into separate `test()` blocks).

---

### Test #4 — Loop-bound invariant ⭐⭐

**What.** Across a whole conversation, record a normalized **signature** of each turn's
follow-up questions. Fail if:
- the same question signature appears in **2+ turns after it was answered**, OR
- the conversation does not converge within **N turns** (N = small constant, e.g. 5).

**Why.** Today's anti-loop check hardcodes specific Thai phrases
(`:2090` `/หน้ากว้าง/i`, `/plot_width/i`). That catches the *known* loop only. A
signature-based bound generalizes to **any** future loop bug — which is the actual
failure mode the owner hit ("asked 5 questions again", `bugs.md:65`).

**Assertion shape.**
```
const seen = new Map<signature, answeredTurn>()
// per turn: if signature seen & already answered before this turn → fail
expect(turnsToConverge).toBeLessThanOrEqual(MAX_TURNS)
```

**Class vs instance.** Class — bounds the state machine regardless of which field loops.

**Effort.** Small-medium (signature helper + a loop driver around `sendBriefAndAssert`).

---

### Test #5 — Honesty re-labeling + spec immutability proof ⭐⭐

**What.** Two parts:
- **(a) Re-label `test_live_pipeline.py`**: tests that tolerate `spec_generated==False`
  (`:356,:378,:403`) are **smoke**, not acceptance. Either move them under a clearly named
  `smoke` marker, or make them **fail** when a spec fails to generate *without a documented
  blocker*. Stop letting shape-only checks count as acceptance evidence.
- **(b) Spec immutability proof** for the LOD edit: after `/revise`, assert the **old**
  `spec_id` still returns the **old** value (immutable), the **new** `spec_id` returns the
  edited value, and the version incremented.

**Why.**
- (a) `bugs.md:472` already admits the smoke "submits a brief missing orientation+occupant
  so `spec_generated=False` yet passes." Calling that acceptance is dishonest evidence.
- (b) ADR-002 (project_specs are **versioned**, edit = new row) and ADR-005 (**immutable**
  design runs) are LOCKED decisions. The LOD edit test (`:2189`) currently proves only
  "revise endpoint returned ok + UI shows 4" — it does **not** prove the old spec stayed
  immutable. An in-place mutation bug would violate the architecture and pass today.

**Assertion shape.**
```
GET /specs/{oldSpecId}  → bedroom_count == 3   (immutable)
GET /specs/{newSpecId}  → bedroom_count == 4
expect(newSpec.version).toBe(oldSpec.version + 1)
```

**Class vs instance.** Class — guards a LOCKED architectural invariant, not one widget.

**Effort.** Small (extend existing LOD test `:2117`) + small refactor for (a).

---

### Test #6 — Refresh-mid-correction + LOD edge matrix ⭐

**What.**
- **Refresh during `pending_correction`**: send Turn1 → Turn2 (correction pending) →
  **refresh** → assert the pending correction + prior answers survive and the flow can
  still converge (not just refresh-after-complete as `:2242` does today).
- **LOD edit edges**: invalid value (e.g. bedroom = `"abc"` or `-1`) must show an error and
  **not** call `/revise` successfully; an **engineer-only** field must be **locked** for an
  owner role (RBAC).

**Why.** Bug #1 corrupted state *inside* the correction flow; persistence must be proven in
that exact window, not only at the happy-path end. The LOD edges encode the
`engineer_only` / validation rules from the design spec (`bugs.md:209-230`,
`SCAFFOLD_FRONTEND_HANDOFF.md` recipe "Add inline edit handler if engineer-editable").

**Assertion shape.**
```
// refresh mid-correction
reload(); expect(pendingCorrectionVisible).toBe(true); expect(priorAnswerPresent).toBe(true)
// invalid edit
fill("-1"); expect(reviseCalledOk).toBe(false); expect(errorVisible).toBe(true)
// engineer-only as owner
expect(fieldEditable).toBe(false)
```

**Class vs instance.** Mixed — persistence-window + RBAC/validation edges.

**Effort.** Medium (new flows + role fixture for engineer-only).

---

## 5. What was REJECTED from the competing plan, and why

A competing test plan was reviewed. Rejected items (to avoid wasted work):

| Rejected proposal | Reason |
|---|---|
| "Create Manual Brief State Machine Turn1→2→3 contract" | **Already exists** verbatim at `live-integration.spec.ts:2018-2111`. |
| "Add strict value assertions plot_width==12 / depth==16" | **Already exists** at `:2074-2075` and `:735-749`. |
| "Follow-up must not re-ask answered fields" | **Already exists** at `:2090`. |
| "LOD adjust must emit proof JSON + gate parses it" | **Already exists**: `:2224` + `assert_live_e2e_lod_adjust_proof.js`. |
| "Add a gate that fails when verdict=NEEDS_EVIDENCE but job claims PASS" | **Already exists** at `ci-cd.yml:1692-1727`. |
| "Build a new `manual-brief-state-machine-proof.json` schema + new gate" | **Over-engineered.** Reuse the existing evidence path (`writeLiveE2eEvidence :762`) + extend `lod-adjust` proof with 3 fields (`loop_detected`, `converged_in_turns`, `unresolved_after`) and extend the existing gate. Do not stand up a parallel pipeline. |

> The competing plan was *directionally correct* (invariants > shapes) but written
> without reading the current spec file, so it re-proposed already-green coverage. The
> genuinely new value it contained — **negative controls** and **reclassifying smoke** —
> is captured above as Test #1 and Test #5(a).

---

## 6. Priority & sequencing

| # | Test | Type | Targets | Value |
|---|------|------|---------|-------|
| 1 | Negative / over-resolve controls | new test | resolution-gate class | ⭐⭐⭐ |
| 2 | Dual-engine drift guard | invariant helper | A1/A2 drift class | ⭐⭐⭐ |
| 3 | Answer-ordering permutation matrix | parametrized | order-dependent merge | ⭐⭐⭐ |
| 4 | Loop-bound invariant | invariant helper | any future loop | ⭐⭐ |
| 5 | Re-label smoke + spec immutability proof | refactor + assert | honest evidence + ADR-002/005 | ⭐⭐ |
| 6 | Refresh-mid-correction + LOD edge matrix | new flows | persistence window + RBAC | ⭐ |

**Recommended first slice:** Test #1 + Test #2 — highest value, smallest surface, both
catch a *class*. They reuse existing helpers (`sendBriefAndAssert`, `normalizeBriefList`,
`lookupMappingValue`) so the diff is mostly new assertions, not new infrastructure.

---

## 7. Implementation & safety notes

- **Where:** new `test()` blocks in `src/frontend/e2e/live-integration.spec.ts`, gated by
  the existing `test.skip(!runLiveIntegration, ...)` (`:801`) so they only run post-deploy.
- **Reuse, don't rebuild:** `sendBriefAndAssert` (`:1524`), `expectNumericMapping`
  (`:725`), `normalizeBriefList` (`:1483`), `expectFollowUpsDoNotMention` (`:1508`),
  `writeLiveE2eEvidence` (`:762`).
- **Per-test timeout budget:** existing tests set 240-360s. The permutation matrix (#3)
  runs ~4 brief sequences — split into separate `test()` blocks rather than one long test
  to stay under budget and parallelize.
- **Production safety (from project rules):**
  - These tests hit the **deployed** stack; they create throwaway projects via seed
    accounts — no Neon migration, no schema change.
  - Land changes on a **branch / PR**, never push `main` directly (push to `main` triggers
    CD → production Cloud Run). Open a PR; let the 5-gate CI run.
  - Do **not** run the API/integration tests locally as-is — `.env`'s `DATABASE_URL`
    points at **production Neon** and `conftest.py` auto-loads it
    (`bugs.md:476-480`). Live tests run in CI / post-deploy only.

---

## 8. Open decisions for the owner

1. Proceed with **first slice = Test #1 + #2**, or land all 6 together?
2. Test #5(a): **re-label** weak `test_live_pipeline.py` tests as `smoke`, or **harden**
   them to fail on `spec_generated==False` (stricter, may surface flakiness)?
3. Test #6 engineer-only RBAC edge needs an **engineer-role seed account** — create one in
   the CD seed step, or defer #6 until the LOD 200-300 milestone?

---

## 9. Finding G1 — the UI cannot create a design run (exposed by the pure-UI sim)

While preparing the pure-UI ("real tester") journey, a **product gap** surfaced that is
bigger than any test-coverage hole: **a user driving only the UI can never produce a BIM
model or any document.**

**Evidence (verified):**

- A design run (the calculator execution that produces rooms/geometry/exports) is created
  by exactly two backend paths:
  - `POST /projects/{id}/design-runs` (`src/backend/app/api/design_runs.py:50`)
  - side-effect of `POST /specs/{id}/validate` (`src/backend/app/api/validation.py:181`
    → `_get_or_create_design_run`)
- **The frontend calls neither.** `src/frontend/src/services/scaffoldApi.ts` has no
  `createDesignRun` and no `/validate` call (only `createProject`, `submitBriefTurn`,
  `reviseSpec`, `fetchProjectSchedule`, `generateDesignRunExport`, …). A repo-wide grep for
  a `/design-runs` POST or `/validate` in any `.tsx` returns **no matches**.
- `GET /projects/{id}/schedule` only **reads** the latest run
  (`src/backend/app/services/package_bundles.py:377` `_get_latest_design_run_or_none`);
  it does not create one.
- `GET /projects/{id}/canvas-data` only reads the latest **completed** run
  (`src/backend/app/api/canvas.py:111-121`); with none, `run_id` is `null`.
- `src/frontend/src/components/DocumentsPage.tsx:71` disables "Generate all" with
  `disabled={!designRunId}`; per-card generation calls `generateDesignRunExport(designRunId!, …)`.
  `src/frontend/src/components/DocumentRunSummary.tsx:33` renders **"Waiting for design run"**.

**Reachability for a pure-UI user:**

| Step | Reachable via UI alone? |
|---|---|
| Login → create project → brief → spec (LOD 100) | ✅ |
| Edit parameter (LOD revise) | ✅ |
| Canvas shows real rooms/geometry | ❌ `canvas-data.run_id == null` |
| Documents → Generate | ❌ "Waiting for design run", button disabled |

**Why every live test missed it:** `live-integration.spec.ts:1000` creates the design run
via an **API context** (`setupContext.post(.../design-runs)`) before visiting
canvas/documents — so the deployed-UI tests pass while a real human is stuck. This is the
clearest example of *why the pure-UI sim matters*: the API shortcut masked a real wall.

**Status (2026-06-01, post-fix):** The missing UI trigger was classified as a **product bug**
and fixed in the same pass. Now:  

- A typed `createDesignRun(projectId, specId)` client was added to
  `src/frontend/src/services/scaffoldApi.ts` calling
  `POST /api/v1/projects/{projectId}/design-runs`.
- The Brief mode has a working "Run design model" button
  (`data-testid="brief-run-design-model-button"`) enabled only after
  `latestSpec.generated && latestSpec.specId`.
- Clicking it calls the real API, invalidates `canvas-data`, `project-schedule`, and
  `engineer-review` queries, then navigates to Canvas on success.
- The live E2E G1 test (`Phase 25: pure-UI journey runs design model and unlocks
  documents (G1)`) now drives the **happy path**: UI login → create project → brief →
  engineer review (navigate back) → click "Run design model" → assert POST `/design-runs`
  2xx with `id` → assert `canvas-data.run_id` and `schedule.design_run_id` match →
  assert Documents `Generate all` enabled → click `Generate all` → assert POST `/exports`
  observed. Writes `pure-ui-design-run-happy-path-proof.json` with `verdict: "PASS"`.
- The golden test contract (`test_live_acceptance_test_contracts.py`) forbids
  the old gap-confirmed verdict token and requires the happy-path proof fragments.
- No gap-confirmed acceptance remains in active tests/docs — the product-code path is
  implemented. **Final acceptance still requires post-deploy live evidence.**

---

## 10. Implemented in this pass (2026-06-01) — locally verified, review pending, NOT live-run

Five "real tester" cases were added to `src/frontend/e2e/live-integration.spec.ts`
(gated by `runLiveIntegration`; no mocks). Test code is typed and maintained. **Static and
local targeted checks pass, but mandatory reviewer gates and deployed live execution are
still pending** (live tests run against the deployed stack only; see §7 safety notes).

| Test name (in spec) | Targets | Emits evidence | Status |
|---|---|---|---|
| `pure-UI journey runs design model and unlocks documents (G1)` | G1 happy path (was baseline gap) | `pure-ui-design-run-happy-path-proof.json` | **Implemented** — see §9 status update |
| `negative controls — over-resolution is rejected` | resolution-gate class (#1) | — | Implemented |
| `no drift between unresolved engine and follow-up questions` | A1/A2 drift class (#2) | — | Implemented |
| `answer-ordering [all-at-once \| one-per-turn \| two-plus-two] converges to the same spec` | order-invariance (#3) | — | Implemented |
| `brief converges without a follow-up loop (loop-bound invariant)` | any future loop (#4) | `brief-loop-bound-proof.json` | Implemented |

Shared helpers added (reuse existing infra): `uiLogin`, `expectNoEngineDrift`
(3 invariants), `normalizeFollowUpSignature`, `mappingHasConcreteValue`, plus
`HARDENING_FIELD_PATHS` / `HARDENING_FIELD_KEYWORDS` maps.

**Golden test rigour** (`test_live_acceptance_test_contracts.py`) was strengthened with
two new guards:
- **Guard 13** (`test_phase25_g1_pure_ui_design_run_proof_is_happy_path`): forbids old
  gap-confirmed / `pure-ui-design-run-gap-proof.json` patterns and requires happy-path
  proof fragments (`design_run_endpoint_observed: true`, `canvas_run_id`, etc.).
- **Guard 14** (`test_phase25_lod_adjust_proof_includes_spec_immutability`): requires
  `source_spec_id` and `revised_spec_id` in the LOD Adjust proof, and the guard JS now
  asserts they are present and distinct (ADR-002/005 compliance).

**Not yet written** (deferred per scope): #6 (refresh-mid-correction + LOD edge matrix).
The loop-bound proof JSON and G1 happy-path proof JSON are shaped compatibly to let the
existing `assert_live_e2e_lod_adjust_proof.js` gate be extended to enforce them — lean
reuse, not a new pipeline.
