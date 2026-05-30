# Manual Test: Brief Mode Bugs — 2026-05-30

> Session: Phase 25 post-deploy manual testing by owner (นายท่าน)
> Status: ACTIVE — bugs found, not yet fixed
> Related: Phase 25 SPEC `.planning/phases/25-brief-robustness-cross-artifact-ux-hardening/25-SPEC.md`

---

## Test Scenario

Brief mode conversation starting from scratch with a Thai residential brief.

### Turn 1 (Initial brief)
**Input:**
```
บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ อยู่ 4 คน จอดรถ 1 คัน งบ 2.5 ล้าน ที่ดิน 50 ตร.ว. ทิศเหนือ
```

**Result:** OK
- 26 BIM parameters extracted
- 4 follow-up questions asked (plot width, plot depth, north direction, engineer confirmation)

### Turn 2 (Answer follow-ups)
**Input:**
```
หน้ากว้าง 12 ลึก 20 ทิศเหนือตรงกับหน้าบ้าน ให้ engineer ยืนยันทีหลัง
```

**Result:** PARTIAL BUG
- NLP extracted: plot_width_m=12, plot_depth_m=20, front_orientation=North
- BUT correction flow triggered: "lot dimension status จาก assumed_from_area → needs_data ยืนยันไหม?"
- Asked to confirm before merging

### Turn 3 (Confirm correction)
**Input:**
```
ใช่
```

**Result:** BUG — see Bug #1 below
- Response: "แก้ไข site.lot_dimension_status เรียบร้อยแล้วค่ะ"
- BUT plot_width_m and plot_depth_m were NOT merged into merged_mapping
- System asked 5 questions again (including ones already answered)

### Turn 3b (Second attempt — full brief with all fields)
**Input:**
```
บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ ที่ดิน 50 ตร.ว. หน้ากว้าง 12 ม. ลึก 16 ม. ถนนอยู่ทิศเหนือ อยู่ 4 คน งบ 2.5 ล้าน มีผู้สูงอายุ 1 คน จอดรถ 1 คัน
```

**Result:** OK but still 2 redundant questions
- 27 BIM parameters extracted
- Spec generated (LOD 100 Draft / 3db16d9b)
- Still asked 2 questions: north_direction (Bug #2) + engineer confirmation (Bug #3)

### Turn 3c (Answer the 2 remaining questions)
**Input:**
```
ทิศเหนือตรงกับหน้าบ้าน ให้ engineer ยืนยันทีหลัง
```

**Result:** BUG #1 LOOP AGAIN
- Correction triggered AGAIN: "lot dimension status จาก user_provided → needs_data"
- Same infinite loop — correction flow blocks merge_turn
- Asked 5 questions again (plot_width, plot_depth, land_area, north_direction, engineer)
- Spec generated again (LOD 100 Draft / 82d89ce3) but answers lost
- **Confirmed: Bug #1 reproduces consistently on any follow-up turn that triggers correction**

### Bug #0: Session lost on page refresh — CRITICAL

**Observed:**
- After a multi-turn brief conversation, refreshing the page (F5) loses the entire conversation state
- All extracted BIM parameters, follow-up answers, and mapping state disappear
- User has to start the brief from scratch

**File verified by Read + CodeGraph:**
- `src/frontend/src/components/BriefMode/useBriefConversation.ts` line 145
  - `conversationIdRef = useRef<string | null>(null)` — stored in React ref (memory only)
  - `useState` for messages, properties, spec — all memory only
  - **No localStorage, sessionStorage, URL param, or DB reload logic anywhere in the file (362 lines)**
- `src/frontend/src/components/BriefMode/useBriefConversation.ts` line 131
  - `useState<ChatMessage[]>([WELCOME_MESSAGE])` — resets to welcome on mount
- `src/frontend/src/components/BriefMode/useBriefConversation.ts` line 224
  - `canvasHref = /projects/${projectId}/canvas` — uses raw projectId (UUID)

**Impact:**
- Any brief in progress is lost on accidental refresh or browser tab switch
- Makes manual testing very frustrating — cannot resume
- Directly blocks real-world usage (users will refresh accidentally)

**Evidence:** Owner tested live 2026-05-30 ~23:00-23:30 UTC+7 — refreshed page, entire brief conversation gone.

**CodeGraph trace:** `UseBriefConversationReturn` (interface) has no callers that persist state to storage.

---

## Bugs Found

### Bug #1: Correction flow skips merge_turn — CRITICAL

**File verified by Read + CodeGraph:** `src/backend/app/api/brief.py` lines 231-234

**Root cause:**
```python
# Step 3: correction applied
correction_response = state.apply_correction(payload.input.content)  # returns "แก้ไข...เรียบร้อย"

# Step 4: merge_turn ONLY runs if correction_response is None
if correction_response is None:      # ← False! message is not None
    state.merge_turn(result)          # ← SKIPPED!
```

When user confirms correction with "ใช่":
- `apply_correction()` returns a success message string
- `correction_response` is not None
- `merge_turn()` is skipped entirely
- All new values from this turn (plot_width_m=12, plot_depth_m=20) are LOST

**Impact:** User answers are silently discarded after confirming a correction. The conversation enters an infinite loop asking the same questions.

**Fix:** After applying correction, also merge the turn's new values:
```python
# After correction is applied, still merge any NEW fields from this turn
if correction_response is not None and state.pending_correction is None:
    # Correction was just applied — merge remaining new fields
    state.merge_turn(result)
```

**Evidence:** Live test 2026-05-30 23:17 — answered "ใช่" → got "5 questions to continue" with plot_width and plot_depth still unresolved.

---

### Bug #2: north_direction always appears in unresolved when front_orientation is set — MEDIUM

**File verified by Read:** `src/ai/rag/brief_contract.py` lines 439-440

**Root cause:**
```python
if site.get("front_orientation") is not None:
    unresolved.append("north_direction")  # ← Asks MORE when orientation IS known
```

Logic is inverted. When `front_orientation = North` is already set, it should NOT ask "ทิศเหนือจริงตรงกับหน้าบ้านไหม" — the answer is already implied.

**Impact:** Always asks one extra redundant question even though orientation is resolved.

**Fix:** Either:
- Remove this block entirely (if front_orientation answers the question)
- Or invert: ask only when `front_orientation is None`

---

### Bug #3: engineer_default_confirmation is hard-coded in unresolved — MEDIUM

**File verified by Read:** `src/ai/rag/brief_contract.py` line 447

**Root cause:**
```python
unresolved.extend(["engineer_default_confirmation"])  # Always added
```

This field is always in unresolved regardless of user input. There is no way for the user to dismiss it, and no mechanism to mark it as resolved.

**Impact:**
- System always asks "ค่า assumption งานโครงสร้าง สุขาภิบาล และแอร์ให้ engineer ยืนยันก่อน lock แบบใช่ไหมคะ"
- Never disappears from follow-up questions
- Makes conversation feel never-ending

**Fix:** Either:
- Add a mechanism to mark it as confirmed (e.g., when user says "ให้ engineer ยืนยันทีหลัง" or "ยืนยัน")
- Or remove from unresolved and treat as a permanent notice/warning, not a blocking question
- Or only include it when `is_ready = True` and no other unresolved fields remain

---

## Golden Test Coverage Gaps

> Golden tests (20 cases) all pass but do NOT catch the bugs above.
> Here is exactly what they check vs what they miss.

| What golden test checks | Pass? | Why |
|---|---|---|
| API returns 200/201 (liveness) | ✅ | API doesn't crash |
| `mapping` is non-empty dict (structure) | ✅ | 27 values extracted |
| `follow_up_questions` is a list (structure) | ✅ | List of 2 questions returned |
| `unresolved` is a list (structure) | ✅ | List returned |
| `spec_generated` is a bool (structure) | ✅ | It's a bool — but doesn't check value |
| Numeric values are 0 < n < 100M (sanity) | ✅ | All values reasonable |
| At least 50% of expected keys present (overlap) | ✅ | Fuzzy threshold very lenient |

| What golden test DOES NOT check | Bug missed? |
|---|---|
| `spec_generated` should be `true` when all critical fields present | ❌ Not checked — only checks it's a bool |
| `unresolved` should be `[]` when all fields resolved | ❌ Not checked — only checks it's a list |
| `follow_up_questions` should not ask already-answered questions | ❌ Not checked — Bug #2, #3 |
| Multi-turn conversation must work (send Turn 2, Turn 3) | ❌ No test exists — Bug #1 |
| Correction confirm ("ใช่") must merge new values | ❌ No test exists — Bug #1 |
| Session must survive page refresh | ❌ No test exists — Bug #0 |

**Why tests pass despite bugs:** Golden tests only verify "API doesn't crash and returns data" — they never verify that the data is *correct* or that multi-turn flows work.

---

## Missing Features — Not Bugs But Must Implement

> These are not bugs but planned features that are not yet implemented.
> Logged here so we don't forget.

### Feature #4: Parameter inline edit (LOD 200-300)

**Observed:** Clicking a parameter row in PropertyPanel triggers `onPropertyClick` callback but nothing happens — no edit dialog, no input field, no change mechanism.

**Code reference verified by Read:** `src/frontend/src/components/BriefMode/PropertyPanel.tsx` line 143-148 — `<button onClick={() => onPropertyClick?.(property)}>` exists but no inline edit UI is implemented.

**Design spec reference:** `SCAFFOLD_BIM_NATIVE_HANDOFF_v2.md` §D.5 LOD State Machine:
```
LOD 100 (Concept)      ← NOW (Brief Mode) — read-only parameters
  ▼
LOD 200 (Schematic)    ← PLANNED: "user selected types for ≥80% of elements"
  ▼
LOD 300 (Design Dev)   ← PLANNED: Canvas inline edit + engineer review
```

**What must be implemented:**
- LOD 200: User can click parameter → edit value → confirm → spec re-generated
- LOD 300: Engineer can click parameter → override value → lock → spec versioned
- `SCAFFOLD_FRONTEND_HANDOFF.md` Recipe: "Add inline edit handler if engineer-editable" + "Test: render + edit + WS reconciliation"
- Each LOD promotion creates a new `project_specs` row — **no in-place LOD edits** (per design doc)

**Priority:** Medium — not blocking current testing, but essential for product to be usable at LOD 200+.

---

### UX #5: URL uses raw UUID — not user-friendly

**URL observed:** `https://scaffold-web-portal-rc5mtgajza-as.a.run.app/projects/6f9b038f-1787-43d7-9756-f6bf142652a8/canvas`

**Problem:** `6f9b038f-1787-43d7-9756-f6bf142652a8` is a raw UUID — users cannot read, remember, or share this URL meaningfully.

**File verified by Read:** `src/frontend/src/components/BriefMode/useBriefConversation.ts` line 224:
```tsx
const canvasHref = projectId ? `/projects/${projectId}/canvas` : "/canvas";
// projectId = UUID string — no slug lookup
```

**Should be:** Something like `/projects/my-house/canvas` or `/projects/PRJ-001/canvas` using a human-readable slug or project code.

**Fix:**
- Add a `slug` or `code` field to project (already exists: `project.code` from golden eval)
- Add route support for `/projects/:slugOrCode/` as alias to `/projects/:uuid/`
- Redirect UUID to slug for cleaner URLs

---

### UX #6: Canvas floor plan image does not fill the viewport

**Observed:** On the Canvas page, the floor plan image/visualization does not expand to fill the available viewport area. There is empty space around the drawing even though the center frame could be larger.

**Files verified by Read:**

`src/frontend/src/components/Canvas2D/CanvasViewport.tsx` lines 104-106:
```tsx
<Stage
  width={800}      // 🔴 HARDCODED 800px — never reads container size
  height={600}     // 🔴 HARDCODED 600px — never reads container size
```

`src/frontend/src/styles.css` line 1136-1139:
```css
.canvas-panel {
  min-height: 620px;   /* has min-height but no height: 100% */
}
```

`src/frontend/src/styles.css` line 3030-3034:
```css
.canvas-stage-frame {
  overflow: hidden;    /* has overflow hidden but no width/height fill */
}
```

**Root cause:** Konva Stage uses hardcoded `width={800} height={600}` instead of dynamically reading the container dimensions. CSS `.canvas-stage-frame` doesn't force full size either.

**Fix:**
- Use a `ResizeObserver` or `useRef` to read `.canvas-stage-frame` actual dimensions
- Pass dynamic width/height to `<Stage>` instead of hardcoded values
- Add `width: 100%; height: 100%` to `.canvas-stage-frame` CSS

---

### Feature #7: Canvas discipline tabs (ARC / SAN / ELEC / STRUCT) — unclear purpose, no switching

**Observed:** Canvas shows discipline tabs or labels (สถาปัตย์ / ประปา / ไฟฟ้า / โครงสร้าง) but:
- Unclear what they do — clicking doesn't change the view
- No separation of drawings by discipline case
- Currently appears hardcoded — only shows one combined view

**Files verified by Read:**

`src/frontend/src/components/Canvas2D/DisciplineFilter.tsx` — buttons work, state changes ✅:
```tsx
const FILTER_OPTIONS = [
  { value: "all", label: "ทั้งหมด" },
  { value: "architecture", label: "สถาปัตยกรรม" },
  { value: "electrical", label: "ไฟฟ้า" },
  { value: "sanitary", label: "สุขาภิบาล" },
  { value: "civil", label: "โครงสร้าง" },
];
// onClick updates disciplineFilter state ✅
```

`src/frontend/src/components/Canvas2D/CanvasPage.tsx` line 119-124 — disciplineFilter NOT passed to viewport:
```tsx
<CanvasViewport
  floor={activeFloor}
  selectedRoomId={selectedRoomId}
  onSelectRoom={handleSelectRoom}
  // ← disciplineFilter is NOT sent as prop!
/>
```

**Root cause:** `disciplineFilter` state exists and changes on click, but `CanvasViewport` doesn't receive it as a prop. The filter state changes but has zero effect on rendering.

**Questions to answer:**
- What should each discipline tab show? (ARC = floor plan, ELEC = lighting/outlet plan, SAN = pipe layout, STRUCT = structural plan)
- Can the current generators produce discipline-specific floor plans?
- Does the backend API return discipline-specific data per room?

**Check needed:**
- `src/frontend/src/components/Canvas2D/types.ts` — does `RoomLayoutDTO` have a discipline field?
- `src/frontend/src/services/scaffoldApi.ts` — does `fetchCanvasData` return discipline data?
- Backend generators: `dxf_generator.py`, `pipe_layout_generator.py`, `sld_generator.py` — can they produce per-discipline views?

**Priority:** Medium — UX clarity issue. Users need to understand what each tab does or it should be hidden until functional.

---

## Test Matrix — Not Yet Tested

| Scenario | Status |
|----------|--------|
| Answer all 4 questions in one message | NOT TESTED (blocked by Bug #1) |
| Answer one question at a time (4 turns) | NOT TESTED (blocked by Bug #1) |
| Answer 2+2 split | NOT TESTED (blocked by Bug #1) |
| Answer 3+1 split | NOT TESTED (blocked by Bug #1) |
| Follow-up turn: "ติดแอร์ทุกห้องนอน" | NOT TESTED |
| Follow-up turn: "ติดโซลาร์เซลล์" | NOT TESTED |
| Follow-up turn: "ติดแอร์ + โซลาร์" together | NOT TESTED |
| Correction flow: answer "ไม่" (reject) | NOT TESTED |
| Correction flow: answer ambiguous text | NOT TESTED |
| Spec auto-generation after all fields resolved | NOT TESTED (blocked by Bug #1) |
| Navigate to Canvas after spec generated | NOT TESTED |
| Navigate to Documents after spec generated | NOT TESTED |

---

## Priority

| Bug | Severity | Fix Effort | Blocks Testing? |
|-----|----------|------------|-----------------|
| #0 session lost on refresh | CRITICAL | Medium (frontend persistence) | YES — loses all progress |
| #1 correction skips merge | CRITICAL | Small (3-5 lines) | YES — blocks all multi-turn testing |
| #2 north_direction logic | MEDIUM | Trivial (1 line) | No |
| #3 engineer hard-coded | MEDIUM | Small (5-10 lines) | No |
| #4 parameter inline edit | FEATURE | Large (new UI) | No — LOD 200+ feature |
| #5 URL uses raw UUID | UX | Small (slug route) | No |
| #6 canvas image not full viewport | UX | Small (CSS fix) | No |
| #7 discipline tabs unclear | FEATURE | Medium (needs design) | No — needs research |

**Recommendation:** Fix Bug #0 and #1 first (both CRITICAL), then re-test. Bugs #2 and #3 can be fixed together. UX #5 #6 are quick wins. Feature #4 and #7 are planned for LOD 200-300 milestone.

---

## CodeGraph + Read Verification Log

> All files below were read and/or traced with CodeGraph to confirm root causes.

### CodeGraph Traces Performed

| Trace | Result |
|---|---|
| `merge_turn` callers | 16 test functions found — **`brief.py` is NOT a caller** (confirms bug #1: merge_turn never called when correction active) |
| `apply_correction` callers | 4 test functions found — **`brief.py` is NOT a caller** (confirms integration gap) |
| `create_brief_turn` callees | CodeGraph could not resolve (dynamic dispatch via `state.apply_correction()`) |
| `UseBriefConversationReturn` | Interface only — no persisting callers |
| `ConversationState` callees | `_empty_mapping` only |

### All Files Read and Verified

| File | Lines | Bug |
|---|---|---|
| `src/backend/app/api/brief.py` | 160-359 | Bug #1 — correction skips merge_turn |
| `src/ai/nlp/conversation_state.py` | 1-397 | Bug #1 — merge_turn/apply_correction logic ✅ correct |
| `src/ai/rag/brief_contract.py` | 427-474 | Bug #2 north_direction, Bug #3 engineer hard-coded |
| `src/frontend/src/components/BriefMode/useBriefConversation.ts` | 1-362 | Bug #0 — useRef/useState only, no persistence |
| `src/frontend/src/components/BriefMode/PropertyPanel.tsx` | 1-175 | Feature #4 — onClick exists, no edit UI |
| `src/frontend/src/components/Canvas2D/CanvasPage.tsx` | 1-130 | UX #7 — disciplineFilter not passed to CanvasViewport |
| `src/frontend/src/components/Canvas2D/CanvasViewport.tsx` | 1-170 | UX #6 — hardcoded width={800} height={600} |
| `src/frontend/src/components/Canvas2D/DisciplineFilter.tsx` | 1-65 | UX #7 — buttons work, state updates, but no effect |
| `src/frontend/src/styles.css` | 1114-1153, 3030-3034 | UX #6 — no fill styles on canvas-stage-frame |

### Test Files (all Turn 1 only — no multi-turn coverage)

| File | What it tests |
|---|---|
| `src/RAG Knowledge/qa/golden_test_cases.yaml` | 20 input cases — all single turn |
| `src/ai/tests/test_golden_eval_runner.py` | 20 tests × 4 checks — liveness, structure, sanity, overlap |
| `src/backend/tests/unit/test_brief_fixes.py` | Budget, sq.wah, engineering, correction at state level |
| `src/backend/tests/unit/test_conversation_state.py` | merge_turn, is_ready, serialization at state level |
| `src/backend/tests/integration/test_brief_ab.py` | Short/long/correction at pipeline level — NOT API level |
| `src/backend/tests/unit/test_nlp_e2e.py` | Full extraction, engineering, correction at state level |
| `src/backend/tests/unit/test_nlp_negative.py` | Negative/edge cases at pipeline level |
| `src/frontend/e2e/live-integration.spec.ts` | Wave A + B6/B7 live E2E (post-deploy) |
| `src/frontend/e2e/frontend-smoke.spec.ts` | Frontend smoke tests |

### CD Post-Deploy Test Files

| File | When run |
|---|---|
| `.github/workflows/cd-deploy.yml` | After every push to main |
| `src/frontend/e2e/live-integration.spec.ts` | Post-deploy step: live E2E against production |
| `src/frontend/e2e/frontend-smoke.spec.ts` | Post-deploy step: smoke tests |

---

## UPDATE 2026-05-31 — Verification pass (CodeGraph + line-by-line) + NEW findings

> Added by the automated verification/fix pass. **This doc is shared — read this before
> touching brief mode.** Full detail + evidence: see the companion report
> [`2026-05-30-brief-mode-FINDINGS-REPORT.md`](./2026-05-30-brief-mode-FINDINGS-REPORT.md).

### All 4 original bugs CONFIRMED in real source — with 2 corrections to the fixes

- **Bug #1 has TWO root causes**, not one. Besides the skipped `merge_turn`
  (`brief.py:232-234`), the bigger visible cause of "re-asks the same questions" is
  `brief.py:364` — `follow_up_questions` is taken from the **per-turn** pipeline result,
  not the **accumulated** `state.unresolved`. Both must be fixed.
- **Bug #2 / #3 fix must NOT "remove/invert"** as this doc originally suggested — that
  would break the locked test `test_nlp_pipeline.py:284 test_keeps_north_direction_unresolved`
  and contradict the deliberate design comment in `pipeline.py:518-521`. Correct fix =
  **add a resolver** (answering the field removes it), not stop asking. Same for `#3`
  (`engineer_default_confirmation` needs an acknowledgement resolver).

### 🔴 NEW Bug A6 — correction CONFIRM/KEEP buttons send strings the backend doesn't recognize

Found by tracing the UI→API flow (manual test missed it because the tester typed "ใช่"
directly in chat instead of clicking the buttons).

- Frontend `useBriefConversation.ts:307-309` sends `"Confirm <field> = <value>"` /
  `"Keep <field> = <value>"`; `handleConfirmAll` sends `"Confirm all extracted BIM parameters"`.
- Backend `conversation_state.py:215-217` `apply_correction` only accepts **exact** tokens
  `{"ใช่","yes","ok","okay","ยืนยัน","confirm","y","yeah"}` (and `{"ไม่","no",…}` for reject).
- `"confirm <field> = <value>"` is **not** in that set → treated as **ambiguous** →
  "ไม่เข้าใจ" → the correction never applies → **loop via the UI button path**.
- **Impact:** typing "ใช่" works; **clicking the confirm button does not.** Same family as #1.
- **Fix direction:** make `apply_correction` recognise the button phrasings (leading
  `confirm`/`keep`/`ยืนยัน`/`ไม่`, prefix match) — or change the frontend to send the
  plain tokens. Will be covered by a UI-path test.

### Additional findings (same "class" as the reported bugs)

- **A1/A2 — two parallel "unresolved" engines** (`pipeline._recalculate_unresolved` vs
  `brief_contract._unresolved_fields`) that can drift on Turn 2+. The API's `unresolved`
  comes from the latter; follow-ups currently from the former. Unifying them is a
  **follow-up ticket** (big refactor, out of this PR); the fixes route around it safely.
- **A3 — "phantom unresolved" class:** any field added to `unresolved` with no resolver =
  forever-question. `#2` and `#3` are two instances. A **class-guard invariant test** will
  be added: every field that can appear in `unresolved` must be resolvable.
- **Tests were "fake-green" (proven):** `test_golden_eval_runner.py:136,141` and
  `test_post_deploy_brief.py:106` assert only JSON *type* (`isinstance bool/list`), single
  turn; the smoke even submits a brief missing orientation+occupant so `spec_generated=False`
  yet passes. New tests assert **values + real artifacts** (spec emitted, `unresolved`
  empties, file opens), and send the **multi-turn** sequence that triggers the loop.

### Production-safety note for anyone running tests locally

`.env`'s `DATABASE_URL` points at **production Neon**, and `conftest.py` auto-loads it.
Running the API/integration tests locally as-is would migrate + write to **production**.
Run unit tests only locally with `DATABASE_URL` overridden to a dummy localhost +
`SCAFFOLD_SKIP_DB_SEED=1`; API/live tests run in CI / post-deploy.

### Fix scope (decided 2026-05-31): ALL of #0–#7 + A6, layered tests, proven at the live gate.
