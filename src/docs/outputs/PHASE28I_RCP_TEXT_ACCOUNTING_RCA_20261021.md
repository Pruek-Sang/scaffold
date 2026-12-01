# Phase28I RCP Native Text Accounting RCA

## Context And Evidence

Previous goal turn PROGRESS. Goal ACTIVE. Canonical worktree is
D:/Linux_Work/SCAFFOLD_canvas_detail. No reviewers/subagents/deployment.
User source/scale/readability/Ref80/full regression/CI/cloud gates unchanged.
Read AGENTS/current Goal, routing ink review/RCA, canonical CAD skill and
CodeGraph/Doc Graph/agent-only RAG before repair. Bounded BM25 sources:
ctx_c9047b924e_0006,ctx_6b49ff24dc_0010. CodeGraph exact symbol query locates
_paper_domain_text_count:675; broad underscore context query was noisy and was
not treated as authoritative ownership evidence. Direct source confirms owners.

Fresh native evidence is the real API one-floor package ZIP SHA256
2b69327fe93d16e634438258283794d8bbcee1b5f882884eca329ca3cf1b0561,
scratch/acceptance-runs/routing-ink-onefloor-20261021/local-native-probe.json.
Full inspector report-routing-ink-native-scale-and-ink-20261021.json FAIL/exit1:
E-101-R03/R05 readability0, text_count0, paper_domain_text_count0. Each actual
paper layout has6source-backed labels: light name/reference, switch
name/reference, room name/ceiling. Actual AutoCAD PNGs show all6. Device IDs,
room IDs, source hashes, coordinates and paper-space tags are present.

## Root Cause / Data Flow

discipline_dxf_package.py shared paper callout emitter around3980 emits
RCP_DEVICE_CALLOUT with device_id + device_label_field=name/reference, and
RCP_ROOM_CALLOUT with room_id + room_label_field=name/ceiling. These are genuine
RCP labels, not power/architecture labels and must not be retagged to fool tests.
cad_rendered_drafting_gate.py::_paper_domain_text_count currently admits
sanitary rails, ARCH_ROOM_CALLOUT and POWER_DEVICE_CALLOUT only. Other paper
collision/leader/target readers already recognize RCP tags. _model_metrics uses
this count; _category_scores correctly rejects zero domain text. On small rooms
all domain text is external, exposing the missing RCP branches. Larger views
with some internal text mask the omission. No engineering/CALC-TRUTH/schema
value or rendering fault is demonstrated by this particular zero count.

Repair owner: _paper_domain_text_count only. Add semantic RCP room/device
branches requiring their existing source ID and valid label fields. Keep all
other branches, text-only filter and zero-text readability guard. Never count
title blocks, legends, leader dots/lines or arbitrary unbound text as domain text.

## Ordered Acceptance Tasks

1. T1: Package byte-exact real API ZIP/native PNGs with hash/lineage provenance.
   Assert exact6paper labels/count on both actual layouts; replay actual native
   images through full drafting evaluation scoped to those two real contracts.
   Prove failures before production edits. No mocked calculation/renderer/core.
2. T2: Implement semantic RCP counting; preserve source/model/CAD/image bytes,
   output scale and all scoring thresholds. Exact six labels must be recognized.
3. T3: Require intact native baseline PASS before corruptions. Deleting labels,
   wrong names/references, bad source IDs/fields, text overlap, wrong leader
   target and missing image must be caught. Keep title/legend-only count zero.
   Retained native/render/annotation tests must not be suppressed.
4. T4: Reinspect entire real39page native package unchanged; independently check
   source/native/image hashes, exact39sheet coverage and prior scale/cell checks.
   Rerun impacted regression. New results must not rewrite older failed receipts.
   Older two-floor overhead81errors, curved RCP2, original source/program/WCS/
   hash/C1-C4/Ref80/full suite, documentDP2-DP6 and exact-SHA CI/cloud/live remain
   open; human actual CAD editing DEFERRED. This does not close the full Goal.

## Execution Status

RCA recorded before new tests/production changes. Portable actual fixture is
633770bytes SHA256aac8f6ee3eec3bd6c63c3df36195c5d77925cf77dcebc09a49fa651d0b1ed500.
Initial collection error referenced nonexistent dxf_common; corrected import to
actual drawing_conventions before rerun. This setup error is NOT product RED.
Collected real baseline:16FAIL10PASS38.69s,0errors/skips, exit1, raw
scratch/report-rcp-native-text-red-collected-20261021.log/XML. Four direct failures
prove actual count/readability omission;12strict negatives stop at intact
baseline and are not yet differential corruption proof. Ten invalid-field/ID/
title-only controls pass. No production edit preceded this collected RED.
At collected RED, T2-T4 were pending; terminal results below supersede that
checkpoint. Zero-text readability guard remains required.

Minimal production repair adds RCP_DEVICE_CALLOUT device_id/name-reference and
RCP_ROOM_CALLOUT room_id/name-ceiling branches only. Initial post-repair run
24PASS2FAIL69.91s. Both overlap controls correctly obtain actual FAIL/readability0,
but new assertions inspected model collision_pair_count rather than existing
paper_callout_text_collision_count. Direct real R03 mutation diagnosis finds
overlapping glyph bounds and2paper collisions, including Switch / Lighting
fixture. Correct the test metric and require named collision example plus
intact paper collisions0; no production collision/scoring change is warranted.
Original issue-note SHA before this turn is
1b63023c28d216d797f190cec089ee6b7a59c0933253865754ec15555c6ce795.
Original comments must remain an exact prefix on append, with preimage backup.

## Terminal Local Results And Remaining Scope

Corrected26tests PASS75.48s, exit0. Frozen1054source/dependency cohort SHA256
516dc9be37658a53437a7dfb9b22192ca441a9be93d13358f6fd5346a9da453d:
1051unit/service/CAD-truth-render-contract tests PASS340.51s and3actual API
cases PASS492.85s,0errors/skips, exits0/0. Independent3ZIP/20power-sheet audit,
4actual corruption controls rejected and3owned projects absent, exit0. First
audit connection refusal is retained: local PG was unavailable after the test
run; reopened exact existing16cluster/database, no reset/data fabrication, then
full audit passed. Not a product RED or evidence of a Neon/Cloud outage.

Same-byte entire39page native reinspection PASS/exit0. Independent audit binds
old/new ZIP/native hashes,39PNG hashes, source/DWG/PDF/8AUDIT logs; all scale/
cell reports and all model/pixel metrics unchanged except text inventory counts.
Actual R03/R05 have6paper/6total labels/readability100. This is not a new native
render or current-new-project plot. Gate SHA256
885d8324318f18f965fbe34cc842e0255b5d350e018dd8662c08d9b8156a2b4f.
Source/dependencies reverified unchanged after both audits, before later status
doc updates. Review packet PHASE28I_RCP_TEXT_ACCOUNTING_REVIEW_20261021.md has
exact logs/receipts and boundaries. T1-T4 LOCAL_PROVEN checked scope, not full
engineering/Ref80/LOD/CI/cloud/live acceptance. All older remaining gates above
stay OPEN; Goal ACTIVE, no push/deploy/Actions upload, human CAD edit DEFERRED.
