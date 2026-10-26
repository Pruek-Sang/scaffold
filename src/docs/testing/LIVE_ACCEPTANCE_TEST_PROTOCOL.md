# Live Acceptance Test Protocol

Status: active protocol.
Owner: Cipher / Artesia.
Applies to: Brief, Canvas, Documents, export/package, and auth/account-isolation
pipeline acceptance work.

This protocol is the source of truth for live acceptance testing. It complements
`src/docs/testing/LIVE_TESTING_PLAN.md`,
`src/docs/testing/RAG_TEST_ARCHITECTURE.md`, and
`src/docs/governance/REVIEW_PACKET_CONTRACT.md`.

## Core Rule

`200 OK` is not acceptance. A live test passes only when it proves:

- Real backend/API paths were used. No mocked browser routes, fixture API bodies,
  fake local storage auth, or bypassed service calls.
- Data lineage is consistent across the same `project_id`, `spec_id`,
  `design_run_id`, and `export_id` where those entities exist.
- The user-visible UI rendered the same values returned by the API.
- Generated files are real, openable, and contain content matching the scenario.
- Account isolation blocks cross-user access.

## Hard Fail Rules

Fail the packet or test run if any of these are true:

- A live acceptance claim relies only on status code success.
- `page.route()`, mocked `fetch`, static fixture responses, or seeded frontend
  state are used in a live test.
- Expected values are weakened, skipped, or changed without explicit approval.
- A UI claim has no screenshot, DOM, or network evidence.
- A document/export claim has no file-open, content-type, magic-byte, or parser
  evidence.
- An auth/isolation claim has no user A/user B proof.
- A fix changes tests first without classifying and proving the test itself is
  wrong.

## Scenario Matrix

Every Brief/Canvas/Documents live acceptance run must include at least these
scenario families unless the acceptance contract explicitly narrows scope.

| Scenario | Required intent | Expected proof |
|---|---|---|
| Baseline house | 2 floors, 3 bedrooms, 2 bathrooms, 50 sq.wah, north, 2.5M THB, 4 occupants, 1 parking | Mapping, UI cards, canvas/spec, documents align. |
| Larger house | 3 floors, 4 bedrooms, 1 bathroom, 50 sq.wah, north, 5M THB, 4 occupants, 2 parking | Different values propagate without hardcoded baseline behavior. |
| Orientation | north, east, south, west | Orientation maps correctly and appears in UI/output. |
| Road side / site relation | front, back, left, right | Site relation is stored or unresolved explicitly; no silent guess. |
| Future intent | future second floor, elder room, rental unit, solar-ready | Future requirements become structured fields or unresolved follow-up items. |
| Underspecified | Missing plot width/depth, budget, or parking | System asks follow-up and does not invent critical values. |
| Account isolation | user A resource accessed by user B | List/open/preview/download are blocked with 401/403/404. |

## Minimum Flow

For each scenario:

1. Authenticate through the real auth flow.
2. Create or select a fresh project with a unique test marker.
3. Submit the brief through `POST /api/v1/brief/projects/{project_id}/turns`.
4. Assert structured mapping values, unresolved fields, confidence, citations
   when available, `conversation_id`, and `spec_id` or the explicit reason no
   spec was generated.
5. Verify readback evidence for messages, mapping runs, and project spec through
   API or database-safe readback.
6. Open `/projects/{project_id}/brief` and prove chat bubbles, mapping cards,
   unresolved fields, confidence, and citations are visible.
7. Open `/projects/{project_id}/canvas` and prove the UI calls
   `GET /api/v1/projects/{project_id}/canvas-data` with no doubled
   `/api/v1/api/v1` path.
8. Open `/projects/{project_id}/documents` and prove schedule/export calls use
   the same project/spec/design-run context.
9. Generate or list documents through real export endpoints only.
10. Preview/download at least one PDF, one XLSX, and one DXF/text artifact when
    the scenario has exports.
11. Store evidence paths in the review packet.

## File-Open Proof

### Phase28I Local Leader Banks (2026-10-15)

Dimension numerals, scale notes and scale-bar labels remain protected from
annotation lines and names. Verify cached numerical DIMENSION ink in model and
paper coordinates at the actual viewport transform. The backend actual-DXF
evaluator now emits CAD_LEADER_TEXT_CLEARANCE with sheet/source/handles/text
bounds and physical paper clearance; deployed execution is still unproven.
The shared check rejects actual text obstruction. Preserve readable nearby
leaders in P/A; established power-specific1mm clearances still apply separately.
Permit detached/separated groups. Readable existing top/bottom banks may stay
unchanged; the staircase correction applies to crowded/ambiguous groups.

Native/live acceptance must inspect actual name positions and leaders from the
same downloaded CAD package, not only parser-open or parallel-line clearance.
External names must visibly form a staircase near their source group, not an
aligned column, tiny offsets, or unnecessarily remote viewport-edge rails.
Retain ownership, scale, inventory and engineering-value checks. Perpendicular
crossings alone are not a failure; shared/merged parallel legs remain a failure.
Report sheet, source IDs, text bounds, paper measurements and matched native
crop. Missing local-bank coverage is NEEDS_EVIDENCE, never inherited PASS.

Current limitation: the new local actual-producer regressions expose this gap;
the live/native independent bank evaluator and mutations still need implementation.
Existing native workflow calls build_cad_rendered_drafting_evidence.py; its
presence does not prove these additional bank checks have been wired or run.

Documents and packages are not accepted by visible cards alone.

| Type | Required proof |
|---|---|
| PDF | Valid PDF signature or parser open; extracted text includes project marker and scenario summary. |
| XLSX | Workbook opens; expected sheet exists; room/program rows match scenario. |
| DXF/text/LSP | Non-empty text; expected project/floor/room/layer metadata is present. |
| ZIP | Archive opens; manifest or expected file list is present; files match audience rules. |

## UI Evidence

For user-visible acceptance, save screenshots for:

- Brief chat with user and assistant messages.
- Parameter/mapping panel.
- Canvas loaded state or guided empty state.
- Documents grid and preview modal.

At minimum verify desktop and one constrained viewport. Record console errors and
network failures. A screenshot without network evidence is not enough for live
acceptance.

## Controlled Repair Loop

When a live acceptance run fails:

1. Do not edit tests first.
2. Classify the failure as product bug, test bug, environment bug, data/setup
   bug, or flaky bug.
3. Identify the broken requirement and affected files.
4. Make the smallest product-code fix only.
5. Re-run the failing scenario.
6. Re-run related scenarios that previously passed.
7. Stop after 3 repair cycles and report remaining failures with evidence.

Tests or expected values may be changed only when the test contract is proven
wrong and the change is called out in the review packet.

## Review Packet Requirements

Any review packet claiming live acceptance must include:

- Scenario IDs and inputs.
- Expected mapping values.
- API response snippets with redacted secrets.
- `project_id`, `conversation_id`, `spec_id`, `design_run_id`, and `export_id`
  where applicable.
- Screenshots and network logs.
- Downloaded artifact paths, content types, sizes, hashes, and parser results.
- User A/user B isolation evidence for protected resources.
- A clear list of unverified items.
