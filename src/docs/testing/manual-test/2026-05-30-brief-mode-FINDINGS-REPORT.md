# Brief Mode — Manual Test Findings Report (Verification + Strategy)

> **Author:** Claude (Opus) code review session
> **Date:** 2026-05-31
> **Source of bugs:** `src/docs/testing/manual-test/2026-05-30-brief-mode-bugs.md` (owner live test 2026-05-30)
> **HEAD reviewed:** `be72702` (Phase 25 deployed, CI/CD green)
> **Status:** VERIFICATION COMPLETE — no product code changed yet. This report
> precedes any test/fix work and records what was independently confirmed.

---

## 0. TL;DR for the owner (นายท่าน)

1. **ยืนยันทั้ง 4 bug แล้วจาก source code จริง** — แต่ guideline ที่ให้มา **ไม่ครบ/บางจุดถ้าทำตามตรง ๆ จะ regression**:
   - **Bug #1** มี **2 ต้นเหตุ** ไม่ใช่ 1 (guideline เห็นแค่ `merge_turn` ถูกข้าม — ของจริงตัวที่ทำให้ "ถามซ้ำ" เด่นกว่าคือ `follow_up_questions` ดึงมาจาก turn ล่าสุด ไม่ใช่ state สะสม)
   - **Bug #2 / #3** ถ้า "ลบ/กลับ logic" ตาม guideline จะ **ทำ existing test พัง** (`test_keeps_north_direction_unresolved`) และขัด design ที่ comment ล็อกไว้ใน `pipeline.py`. วิธีที่ถูกและไม่ regression คือ **เพิ่ม resolver** (ทำให้ตอบแล้วหายไป) ไม่ใช่เลิกถาม
2. **คำถามของนายท่านถูกต้อง: ควรพิสูจน์ที่ Live test** — เพราะ golden/unit เขียวอยู่แล้วตอน prod พัง. หลักฐาน acceptance ต้องเป็น **Live E2E multi-turn + refresh** (รายละเอียด §6). Unit test ยังจำเป็นในฐานะ "ด่านเร็ว" แต่ **ไม่ใช่หลักฐานสุดท้าย**
3. **เจอเรื่อง production safety ต้องระวัง:** `.env` ชี้ `DATABASE_URL` ไป **Neon production จริง** และ `conftest.py` โหลด `.env` อัตโนมัติ → **ห้ามรัน API/integration test ที่เครื่อง local ตรง ๆ** ไม่งั้นจะ `alembic upgrade` + สร้าง/ลบ row บน production (§5)

---

## 1. Verification methodology

| Technique | What it covered |
|-----------|-----------------|
| `Read` full source | `brief.py`, `conversation_state.py`, `brief_contract.py`, `pipeline.py`, `useBriefConversation.ts`, `conversations.py`, all related test files + conftest |
| Call-tracing (ripgrep) | callers/callees of `merge_turn`, `apply_correction`, `propose_correction`, `_unresolved_fields`, `_follow_up_questions`, `north_direction`, `engineer_default_confirmation`, `follow_up_questions` |
| Contract crosscheck | `pyproject.toml` pytest markers, `AGENTS.md` (rule #11 Live Acceptance), the locked design comment in `pipeline.py`, existing locked tests |

> **Note on CodeGraph:** `.codegraph/codegraph.db` is a binary SQLite store with an
> undocumented schema; rather than guess at it, call-tracing was done with ripgrep
> across `src/` (equivalent caller/callee evidence, fully reproducible). The
> conclusions below match the CodeGraph traces already recorded in the bug log.

---

## 2. Bug-by-bug verification

### Bug #1 — Correction flow skips `merge_turn` — **CONFIRMED, but root cause is incomplete in the guideline**

**Evidence (primary):** `src/backend/app/api/brief.py:219-243`

```python
correction_response: str | None = None
if state.pending_correction is not None:
    try:
        correction_response = state.apply_correction(payload.input.content)  # returns a success string
    except ValueError:
        correction_response = None

if correction_response is None:        # ← line 232
    state.merge_turn(result)            # ← line 234  SKIPPED when a correction was applied
    correction_prompt = state.propose_correction(result.mapping, payload.input.content)
    if correction_prompt is not None:
        correction_response = correction_prompt
```

When the user confirms a correction with "ใช่", `apply_correction()` returns a
non-`None` string (`conversation_state.py:227`), so the `merge_turn(result)` at
line 234 never runs. Any **new** field carried on that same confirm-turn is
dropped. ✅ Matches the owner's observation.

**Caller/callee trace (confirms the gap):**

| Symbol | Production callers |
|--------|--------------------|
| `state.merge_turn` | **only** `brief.py:234` (+ unit tests) |
| `state.apply_correction` | **only** `brief.py:224` (+ unit tests) |
| `state.propose_correction` | **only** `brief.py:237` (+ unit tests) |

**🔑 SECOND root cause the guideline missed — `follow_up_questions` source.**
`brief.py:364`:

```python
follow_up_questions=result.follow_up_questions,   # ← per-TURN result, NOT accumulated state
```

The response mixes **accumulated** `unresolved=state.unresolved` (correct) with
**per-turn** `follow_up_questions=result.follow_up_questions` (wrong). On any turn
whose own text is sparse — e.g. just "ใช่", or a turn answering 1 of N fields —
`result.follow_up_questions` reflects an almost-empty extraction and therefore
**re-asks already-answered questions**. This is the dominant cause of the
"ระบบถาม 5 คำถามเดิมอีกครั้ง" symptom, and it happens **even on turns with no
correction at all**. The merge-skip (Part A) additionally loses data when a
confirm-turn also carries new fields.

> **Conclusion:** Bug #1 = (A) merge skipped after correction **+** (B)
> follow-ups sourced from the last turn instead of accumulated state. **Both**
> must be fixed or the loop persists.

---

### Bug #2 — `north_direction` always unresolved when `front_orientation` set — **CONFIRMED root, but the guideline's FIX would cause a REGRESSION**

**Evidence:** `src/ai/rag/brief_contract.py:437-440`

```python
if site.get("front_orientation") is None:
    unresolved.append("road_orientation")
if site.get("front_orientation") is not None:
    unresolved.append("north_direction")   # ← added whenever orientation is known
```

The real defect is **not** that the question is asked — it is that **no resolver
exists**: nothing in the codebase ever sets `site["north_direction"]`, so once
`front_orientation` is known the field is stuck in `unresolved` forever (the user
answered it live and it kept re-asking).

**⚠️ Regression trap — the guideline's "remove block / invert" fix breaks a locked design contract:**

- `src/ai/nlp/pipeline.py:518-521` has a **deliberate** rule with a comment:
  ```python
  # north_direction is independent of front_orientation —
  # knowing the road face does NOT establish true north.
  # It stays unresolved until the user explicitly provides it.
  "north_direction": False,
  ```
- `src/backend/tests/unit/test_nlp_pipeline.py:284` `test_keeps_north_direction_unresolved`
  **asserts** north_direction REMAINS unresolved when only `front_orientation`
  is set.

Removing or inverting the block (as the bug log suggests) would **fail that test**
and contradict the documented design. Rule #5 ("do not weaken/delete existing
tests") forbids editing that test.

> **Correct fix (no regression):** keep north_direction askable, but **add a
> resolver** — derive `site["north_direction"]` (degrees) when the user supplies
> an explicit bearing or an alignment phrase ("ทิศเหนือตรงกับหน้าบ้าน"), and only
> append it to `unresolved` when the value is still missing. The locked test stays
> green (it provides no north value), and the owner's complaint is fixed (answering
> it makes it disappear).

---

### Bug #3 — `engineer_default_confirmation` hard-coded in unresolved — **CONFIRMED (same class as #2)**

**Evidence:** `src/ai/rag/brief_contract.py:447`

```python
unresolved.extend(["engineer_default_confirmation"])   # unconditional, every call
```

ripgrep confirms there is **no resolver** anywhere: `engineer_default_confirmation`
appears only in `brief_contract.py` (add + template + source-status map), the
frontend display adapter, tests, and docs — **nothing removes it**. It is a phantom
unresolved field, identical in shape to north_direction.

> **Correct fix:** add an acknowledgement resolver — when the user says
> "ให้ engineer ยืนยันทีหลัง" / "ให้วิศวกรยืนยัน" etc., set
> `engineering["engineer_ack"] = True` and only append the field while not acked.
> **Must require explicit engineer context** so a bare "ยืนยัน"/"ใช่" used to confirm
> a *correction* does not silently dismiss it.

---

### Bug #0 — Session lost on refresh — **CONFIRMED**

**Evidence:** `src/frontend/src/components/BriefMode/useBriefConversation.ts`

| Line | Code | Problem |
|------|------|---------|
| 131 | `useState<ChatMessage[]>([WELCOME_MESSAGE])` | messages reset to welcome on mount |
| 133 | `useState<Map>(new Map())` | properties in memory only |
| 145 | `conversationIdRef = useRef<string \| null>(null)` | conversation id in memory only |

No `localStorage` / `sessionStorage` / URL param / DB rehydrate anywhere → F5 wipes
everything. ✅

**Good news for the fix:** the backend already persists every turn's state in
`bim.brief_mapping_runs` and a rehydration endpoint already exists —
`GET /api/v1/conversations/{conv_id}/messages` (`conversations.py:222`) and
`GET /api/v1/projects/{project_id}/conversations` (`conversations.py:107`). So a
`localStorage` snapshot of `{conversationId, messages, properties, spec}` (restore
on mount) is a safe, backend-free fix; a fuller server rehydrate can follow later.

---

## 3. Additional problems found (not in the manual test)

| # | Finding | Evidence | Severity |
|---|---------|----------|----------|
| A1 | **`follow_up_questions` sourced from per-turn result** (Bug #1 Part B) — re-asks answered fields even without a correction | `brief.py:364` | HIGH (visible loop) |
| A2 | **Two parallel "unresolved" engines** can disagree: `pipeline._recalculate_unresolved` (`pipeline.py:500`) vs `brief_contract._unresolved_fields` (`brief_contract.py:427`). The API's `unresolved` comes from the latter (via `merge_turn`), but `follow_up_questions` currently comes from the former → guaranteed drift on Turn 2+ | both files | HIGH (root of A1) |
| A3 | **"Phantom unresolved" class**: any field appended to `unresolved` with no key that, when set, removes it =永久 question. north_direction and engineer_default_confirmation are two instances; the pattern itself should be guarded going forward | `brief_contract.py:439,447` | MEDIUM |
| A4 | **Stale `unresolved` survives reload**: `state_from_mapping_run` trusts the stored `unresolved` list verbatim unless empty (`conversation_state.py:346-348`). After the #2/#3 fix deploys, in-flight conversations keep their old phantom fields until the next turn recomputes. Self-heals on next turn; noting for awareness | `conversation_state.py` | LOW |
| A5 | **Live harness has zero multi-turn coverage** — `live-integration.spec.ts` sends exactly one brief turn in every test; no Turn 2/3, no correction-confirm, no refresh. This is *why* the bugs shipped green (see §4) | `live-integration.spec.ts` | HIGH (process gap) |

---

## 4. Why every test was GREEN while production was BUGGY — "เขียวปลอม" PROVEN line-by-line

This is the heart of the owner's question ("ไม่ใช่ว่ามันเขียวปลอมละ?"). The answer,
**verified by reading the actual assertions** (not the doc): **2 of the 3 layers are
genuinely fake-green** — they assert the *shape* of the JSON envelope, never the
*outcome* (a usable spec / a real file). The third is real but single-turn-blind.

### 4.1 Root cause of the "ถามวนซ้ำ ไม่จบ" loop — 3 stacked mechanisms

| # | Mechanism | Code | Visible effect |
|---|-----------|------|----------------|
| Bug #2/#3 | `north_direction` + `engineer_default_confirmation` pushed into `unresolved` with **no resolver** | `brief_contract.py:439,447` | `unresolved` is **never empty** → UI always says "still need answers" even after you answered everything |
| Bug #1B | `follow_up_questions = result.follow_up_questions` (per-turn, not accumulated) | `brief.py:364` | typing "ใช่" → that turn extracts nothing → **re-asks all 5 questions** as if nothing was answered |
| Bug #1A | confirm correction ("ใช่") → `merge_turn` is **skipped** | `brief.py:232-234` | values typed on the confirm-turn are **dropped** → must re-answer |

> **Important nuance (answers "ไม่มา Spec ไม่มี มัน Test อะไร"):** a spec *is* emitted
> on any turn where the 3 critical fields (land_area / occupant / orientation) are
> present — so the loop **churns out throw-away specs** each turn (manual test saw
> `3db16d9b` then `82d89ce3`). The system "never finishes" not because no spec is
> produced, but because it **never settles** (phantom questions stay) **and loses
> answers** on correction turns. ⇒ even asserting `spec_generated == true` alone is
> **still semi-fake-green**, because the broken loop also produces specs.

### 4.2 Fake-green audit — exact assertions in each layer

| Layer | File : line | What it ACTUALLY asserts | Verdict |
|-------|-------------|--------------------------|---------|
| **Golden (20 cases)** | `test_golden_eval_runner.py:136` `assert isinstance(spec_gen, bool)` · `:141` `isinstance(unresolved, list)` · `:284` `conversation_id=None` | data **type** only (is it a bool / list?) + **single turn** | 🔴 **FAKE GREEN** — passes with `spec_generated=False`, passes with `unresolved=[all 8 forever]`, never sends Turn 2 |
| **Smoke** | `test_post_deploy_brief.py:78` brief **missing** orientation + occupant · `:106` `isinstance(spec_gen, bool)` | no-null + **type** check, single turn | 🔴 **FAKE GREEN (smoking gun)** — the brief it sends **cannot generate a spec** (`is_ready=False`) → `spec_generated=False`, yet the test **passes** because it only checks "is a bool" |
| **Live E2E** | `live-integration.spec.ts:795` `expect(spec_generated).toBe(true)` + real file download/open | **real outcome** — BUT golden brief (`:69`) is complete in **one turn** | 🟡 **REAL but BLIND** — gives everything at once, so the multi-turn loop never runs |
| Backend unit | `test_conversation_state.py`, `test_brief_fixes.py` | `ConversationState` methods in isolation (individually **correct**) | ⚪ Correct but irrelevant — the bug lives in `brief.py` orchestration + follow-up sourcing, not the state class |

> **The smoking gun:** `test_post_deploy_brief.py:78` submits
> `"บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ งบ 2.5 ล้าน ที่ดิน 50 ตร.ว."` — **no orientation,
> no occupant count** → both are `_CRITICAL_READY_FIELDS` → `is_ready=False` →
> `spec_generated=False`. Line 106 asserts only `isinstance(spec_gen, bool)`, so the
> job is **GREEN while the brief literally did not finish**. That is exactly the
> "เขียวปลอม" the owner suspected.

**Takeaway:** "200 OK + structurally valid JSON" is not acceptance (`AGENTS.md`
rule #11). The new tests must assert the **artifact and convergence**, not the
envelope (see §6.1).

### 4.3 Anti-fake-green rules the new tests MUST follow

| Rule | Old (fake) | New (real) |
|------|-----------|------------|
| assert **value**, not **type** | `isinstance(spec_gen, bool)` | `spec_generated == True` **AND** `unresolved == []` (phantoms gone) |
| **send the multi-turn sequence** that triggers the loop | `conversation_id=None`, one turn | Turn1 partial → follow-up → correction → "ใช่" |
| assert **convergence** (loop terminates) | none | follow-ups do **not** repeat answered questions; confirmed value **is merged** |
| bind to a **real artifact** | none | spec → design-run → export → **download → opens with real domain terms** (ties `post-deploy-live-file-open`) |
| Bug #0 | none | run a turn → `page.reload()` → conversation + parameters **restored** |

The two assertions a shape-check cannot fake: **`unresolved` shrinks to empty across
turns** and **the downloaded file opens with real content**. Both force the loop to
terminate and a real artifact to exist — so the test goes RED while the bug lives,
GREEN only after the real fix.

---

## 5. Production-safety findings (must-read before running anything)

1. **`.env` `DATABASE_URL` → production Neon** (`ep-winter-pond-ao1sneyw…aws.neon.tech`).
2. **`conftest.py:108-115` auto-loads `.env`** when `DATABASE_URL` isn't already in
   the environment, and **`auto_apply_migrations` runs `alembic upgrade head`**
   (`conftest.py:302-322`) against whatever `DATABASE_URL` resolves to.
3. ⇒ **Running the API/integration tests locally as-is would migrate and write/delete
   rows on production.** That violates "อย่าให้กระทบ Production".

**Safe execution policy adopted for this work:**

- **Local FAIL→FIX→PASS + negative proof** uses **pure-Python unit tests only**
  (no DB), overriding the session `seed_roles` fixture to `None` (same trick as
  `test_conversation_state.py:22`), and run with an env guard:
  ```powershell
  $env:DATABASE_URL = "postgresql+asyncpg://postgres:postgres@localhost:5432/scaffold_offline_test"
  $env:SCAFFOLD_SKIP_DB_SEED = "1"
  py -3 -m pytest src/backend/tests/unit/test_bug_fixes_phase25.py -v
  ```
  (the shell `DATABASE_URL` overrides `.env`, guaranteeing **no Neon contact**).
- **API / integration / live tests are CI-only**, with a defensive skip if the prod
  Neon host string is present in `DATABASE_URL`, so they can never hit production from
  a laptop. They are *proven* by the CD post-deploy gate, not by me locally.

---

## 6. ✅ Answer to "ควรแก้/พิสูจน์ที่ Live test ไหม?" — YES. Proposed layered strategy

The acceptance proof **belongs at the live level**. Here is the layered model
(each layer has a distinct job; none replaces the others):

```
┌── Layer 1: Unit (pure Python, no DB) ─ FAST REGRESSION GUARD ─────────────┐
│  test_bug_fixes_phase25.py — advance_turn merge, north resolver, eng ack  │
│  Runs in <1s, locally + CI. Proves the LOGIC. NOT the acceptance proof.   │
└──────────────────────────────────────────────────────────────────────────┘
┌── Layer 2: API integration (ephemeral Postgres, CI) ─ CONTRACT PROOF ─────┐
│  test_brief_correction_e2e.py — real /brief/turns Turn1→2→3(ใช่)→assert    │
│  no re-ask + merged values persist. Skipped if DATABASE_URL = prod Neon.  │
└──────────────────────────────────────────────────────────────────────────┘
┌── Layer 3: LIVE E2E (deployed Cloud Run, post-deploy gate) ─ ACCEPTANCE ──┐
│  live-integration.spec.ts (additive):                                     │
│   • multi-turn correction: golden brief → follow-up turn → "ใช่"          │
│       → assert answered questions are NOT re-asked, values persist,        │
│         spec_generated stays true                                          │
│   • session refresh: run a turn → page.reload() → assert conversation      │
│       + extracted parameters restored (Bug #0)                             │
│  No mocks / no page.route / no fake auth (AGENTS.md rule #6). Seed account │
│  e2e-live@scaffold-ci.example.com. THIS is the acceptance evidence.        │
└──────────────────────────────────────────────────────────────────────────┘
```

**TDD-at-live flow (matches the existing pipeline):**

1. Add Layer 3 tests **first** → they **FAIL against current production** (bugs live) =
   the "red" proof the owner asked for. (They run via the `SCAFFOLD_LIVE_E2E=1`
   post-deploy job; I will not point them at prod from my machine.)
2. Add Layer 1 + 2 tests (red locally / CI).
3. Apply the product fixes (§7).
4. CI runs Layer 1+2 green; **CD deploys; the post-deploy Layer 3 gate turns green** —
   that green run *is* the acceptance evidence + review-packet artifact.
5. Negative proof per bug: revert one fix → its Layer-1 test goes red → restore → green.

> Net: the owner's "fix it at the live test" is correct and becomes the **gate**.
> Unit/API tests stay as the fast guard so we never again ship a green-but-broken
> multi-turn flow.

---

## 7. Planned fixes (regression-guarded — for reference, not yet applied)

| Bug | File(s) | Change | Regression guard |
|-----|---------|--------|------------------|
| #1A merge | `conversation_state.py` (+ `brief.py`) | extract pure `advance_turn(state, result, text)`; merge the turn's new fields after a correction is **applied** | preserves all `TestCorrectionFlow` behaviours; ambiguous-answer path still keeps `pending_correction` and skips merge |
| #1B follow-ups | `brief.py:364` | `follow_up_questions=_follow_up_questions(state.unresolved)` (accumulated) | Turn-1 output identical; only Turn-2+ changes (strictly more correct) |
| #2 north | `brief_contract.py` (+ `pipeline.py:521`) | add `_parse_north_direction`; set `site["north_direction"]`; append to unresolved only when value missing; pipeline check becomes `…get("north_direction") is not None` | `test_keeps_north_direction_unresolved` stays green (no value provided there) |
| #3 engineer | `brief_contract.py` | add `_parse_engineer_ack` (requires engineer/วิศวกร context); gate the append on `engineering.get("engineer_ack")` | bare "ยืนยัน" does not trigger ack |
| #0 session | `useBriefConversation.ts` | `localStorage` snapshot keyed by `projectId`, restore on mount; revive `Date` timestamps | additive; welcome message still shown when no snapshot |

All changes stay inside the existing module boundaries (AI logic in `src/ai/`,
endpoint glue in `src/backend/`, UI in `src/frontend/`) per `AGENTS.md`. No
`.github/workflows/*` edits (rule #3). No Gemini (rule #2).

---

## 8. Open decisions for the owner

1. **north_direction product intent (U-decision):** keep it as a real, separately
   confirmable field (resolver approach, preserves the locked design + test) — or do
   you want it formally retired from the brief contract? The latter would require a
   deliberate update to `test_keeps_north_direction_unresolved` + `pipeline.py`
   design comment, which I will **not** do without your explicit say-so (rule #5).
2. **Bug #0 depth:** ship the `localStorage` snapshot now (fast, safe), with a
   follow-up ticket for full server-side rehydrate via the existing
   `GET /conversations/{id}/messages` — agreed?
3. **Sequencing:** proceed with the layered Test→Fix plan in §6/§7 (live E2E added as
   the acceptance gate, proven post-deploy by CD)?

---

## 9. How much refactoring is required? — **SMALL / contained, NOT a big-bang**

Honest assessment after reading every involved file. The product change is mostly
**additive** (new resolver helpers + a `localStorage` block) plus **one small,
behaviour-preserving extraction** done specifically to make the buggy logic testable.
No schema change, no API-contract change, no cross-module rewrite.

| Bug | File | Type of change | Size | Refactor? |
|-----|------|----------------|------|-----------|
| #1A | `conversation_state.py` | **extract** `advance_turn()` + `TurnOutcome` (move ~25 lines of orchestration out of `brief.py` into a pure, testable function) | ~40 lines added | Small refactor (the only one) |
| #1A | `brief.py` | rewire Step 3-4 to call `advance_turn()` — endpoint gets **shorter** | ~20 lines net −/+ | Simplification |
| #1B | `brief.py:364` | 1-line: source follow-ups from `state.unresolved` + 1 import | 2 lines | Trivial |
| #2 | `brief_contract.py` | add `_parse_north_direction()` + 1 derive call + 1 condition | ~20 lines added | Additive |
| #2 | `pipeline.py:521` | 1-line condition change | 1 line | Trivial |
| #3 | `brief_contract.py` | add `_parse_engineer_ack()` + 1 condition | ~12 lines added | Additive |
| #0 | `useBriefConversation.ts` | add a persistence block (load-on-mount `useEffect` + save-on-change + timestamp revive) | ~40 lines added, isolated to one hook | Additive |

**Product code total:** ~5 files, ≈130 lines, **mostly additive**. The single
structural move (`advance_turn` extraction) is *desirable* — it converts untestable
endpoint glue into a pure function with unit coverage.

**Where the real effort is:** the **tests**, not the product code. Writing the
anti-fake-green suite (Layer 1 unit + Layer 2 API multi-turn + Layer 3 live
multi-turn/refresh) is more work than the fixes themselves — which is the correct
ratio given §4 (the bugs shipped *because* the tests were thin/fake).

**Risk of regression: LOW**, because:
- `advance_turn` preserves every existing `TestCorrectionFlow` behaviour (confirm /
  reject / ambiguous paths unchanged).
- #2/#3 resolvers only remove a field from `unresolved` *when a real value exists*, so
  the locked `test_keeps_north_direction_unresolved` stays green.
- #1B is strictly more correct (Turn-1 output is byte-identical; only Turn-2+ changes).
- #0 is additive and isolated to one React hook; welcome message still shows with no
  snapshot.

**What would be a BIG refactor (and is explicitly OUT of scope here):** unifying the
two parallel "unresolved" engines (A2 — `pipeline._recalculate_unresolved` vs
`brief_contract._unresolved_fields`). The fixes above route around that duplication
safely (the API's `unresolved` already comes from `brief_contract`; #1B makes
follow-ups use the same source). Collapsing them into one engine is a worthwhile
**follow-up ticket**, not part of this bug-fix PR.

---

*Verification + reporting only — no product/test code has been modified as of this
report. §9 size estimate is pre-implementation.*
