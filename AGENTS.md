# SCAFFOLD — Agent Constitution

## BIM124 Q37 · 27 Dec 2026 · Software acceptance

The [Fast report](https://github.com/Pruek-Sang/scaffold/actions/runs/52083440730/artifacts/17966066308) and [Full + ROUND](https://github.com/Pruek-Sang/scaffold/actions/runs/52090239327) cover main at 861b06a8715c1074a5450a4a5801b583eae933bf, attempt 1. Full passed 2,723 cases and ROUND passed 45. The 13:54 ICT queue remains a historical snapshot. The GitHub review at 18:39 ICT left 132 unchecked items across 17 open issues before this closeout.

- [x] #42 · Reviewed the status headers in files 00–06 and the file scope of #212. The only scratch changes were two CI configuration files.
- [x] #43 · Five fixture checks and 25 lineage checks passed, including A–F replay with changed-seed controls.
- [x] #46 · All 29 scoped RAG and encoding checks passed, including both keyword search paths in Brief.

The receipts in scratch/ci/receipts/42.json, 43.json and 46.json apply only to that revision. Live isolation, governance evidence, scenario A live replay and construction approval remain separate. PRELIMINARY / NOT FOR CONSTRUCTION · Engineering HOLD.

## Central queue · 2026-12-27 ICT · Codex coordinates temporarily

Read [the central queue](src/docs/outputs/ACTIVE_RELAY_BOARD.md#queue) or `queue.items` in [the JSON board](src/docs/outputs/ACTIVE_RELAY_BOARD.json) first. It gives the owner, state, blocker and next step of 53 items and supersedes older status and queue order below. Codex temporarily coordinates the queue and owns CI review, merges into main, Full + ROUND, receipts and the backup branch. Claude sends pull requests for its assigned rows. Antigravity checks the existing Q46 batch, which must not be sent again. No production. PRELIMINARY / NOT FOR CONSTRUCTION · Engineering HOLD.

## MUJI + HIP · ปิดงานซอฟต์แวร์เบื้องต้นครบ 6 ใบ · 2026-12-22 ICT

**ปิดเพิ่ม #154, #153, #150, #152 และ #158** รวม #151 ที่ปิดก่อนหน้า ครบ 6/6 ในคิวนี้ [PR #164](https://github.com/Pruek-Sang/scaffold/pull/164) รวมเข้า main แล้ว [Full + ROUND 50887852382](https://github.com/Pruek-Sang/scaffold/actions/runs/50887852382) attempt 1 ที่ [b768876f](https://github.com/Pruek-Sang/scaffold/commit/b768876f687fa7fbfe7a5db0c7f6f308adae5337) ผ่าน Fast 589, Full 2,146, ROUND 45 ครบสี่กลุ่ม ไม่พบ regression ใหม่

**PRELIMINARY / NOT FOR CONSTRUCTION** ปิดเฉพาะซอฟต์แวร์สำหรับแบบเบื้องต้น ผลตรวจเข้มยัง HOLD ทั้งราคาโครงการ แหล่งอ้างอิงงานหลังคา พิกัดรับน้ำและการอนุมัติแบบ ดู [หลักฐานแยกใบ](https://github.com/Pruek-Sang/scaffold/blob/main/src/docs/outputs/ACTIVE_RELAY_BOARD.md#pr157) ยังไม่มีการรับรองโดยวิศวกรหรืออนุมัติก่อสร้าง เริ่มงานที่ main · Claude ตรวจคำเตือน Codex รวมงานและตรวจเอกสารผ่านเว็บ ดู[ผลแต่ละรุ่นและงานต่อ](https://github.com/Pruek-Sang/scaffold/blob/main/src/docs/outputs/ACTIVE_RELAY_BOARD.md#web176)

## Current parallel handoff

Read the central queue above first. [The assignment table](src/docs/outputs/ACTIVE_RELAY_BOARD.md#parallel) and the JSON parallel_work entry hold earlier assignments. Codex owns shared files, the board, integration and closure. Separate worktrees on the same base are allowed. Use the three worker prefixes only on revisions containing worker-scoped in scaffold.yml. Worker results cannot close tickets. Require normal Fast on integration pushes and PRs into main, then main Full + ROUND and a receipt per ticket. GitHub-hosted Linux only. Never use production as part of this workflow. These rules supersede historical queue, single-worktree, local and CircleCI instructions below.

## ประวัติการส่งต่อ · สถานะและลำดับเก่าด้านล่างใช้ดูย้อนหลังเท่านั้น

## #151 · DONE · GitHub Actions on main · 2026-12-21 ICT

[PR #157](https://github.com/Pruek-Sang/scaffold/pull/157), [Full corrections #160](https://github.com/Pruek-Sang/scaffold/pull/160) and [nine Full inventory entries #161](https://github.com/Pruek-Sang/scaffold/pull/161) merged. [Full + ROUND](https://github.com/Pruek-Sang/scaffold/actions/runs/50685672324) attempt 1 at `98103d385e8ac7fe73b788801024aebfc5832d08` covered four groups. Full 2,095/2,095, ROUND 45/45, Fast 587/587. See `scratch/ci/receipts/151.json` and `src/docs/outputs/ACTIVE_RELAY_BOARD.md`. Verified 3 combined footing outputs and 12 MUJI/HIP cases. Assumed gross soil bearing 80 kPa where unspecified. PRELIMINARY / NOT FOR CONSTRUCTION. No site, engineer, production or Live approval.

PR #159 merged. Use the current MUJI + HIP entry above and the relay board for remaining evidence. Older queue entries below are historical.

## Active CI policy · 2026-12-18 ICT · GitHub Actions

The owner moved automated CI, CD and Live Test to standard GitHub-hosted Linux runners. This overrides every older CircleCI-only or Cloud Build instruction below and in earlier plans. Use .github/workflows/scaffold.yml and [the operating guide](scratch/ci/github/README.md). No local lint, tests, build, Docker workload or self-hosted runner. No deployment from push, PR or a generic Full request. Keep production strictly main-only and separately requested.

Use Fast on push and the four Full + ROUND groups on main for closure. Require a successful GitHub Actions receipt bound to the tested tree, workflow run and attempt. Historical CircleCI receipts stay historical. Retain visual, engineering and production decisions separately, along with the existing DXF exclusion.

## PASS · 2026-12-17 ICT · #136 Lean and #137 CircleCI DONE

[Main Full 56](https://app.circleci.com/workflow/2973da37-4e8e-4eb4-8b43-531983ac7d57) at 1c229195, 7/7 jobs. Receipts in scratch/ci/receipts/136.json and 137.json. Verified Fast 306, Full 2021, ROUND 45, Vitest 201 and browser 16. Two-house isolated gateway 92/92. Preserve the recovery archive in .tmp/lean-136-1217/. Current active queue and original failures are on ACTIVE_RELAY_BOARD.md. Keep DXF export callable and outside automated test and closure scope. Prior instructions below are historical where superseded.

#131 remains open. Follow #138 for MUJI/HIP proportions and recheck both hands before RF05 closure. The original queue stays at 7/12 and 37/61. No production, visual, engineering or construction approval.

## Owner update · 28 December 2026 · CAD files with blocks
The DXF package is a finished deliverable. Doors, windows, fixtures, furniture, lights, switches, devices, columns, footings, grid heads and north are named blocks with properties, and their counts match the model and BOQ. Current DXF readers run in CI through scratch/ci/q51_inventory.json and check_cad_blocks. AutoLISP is no longer issued. Its generator and files of earlier runs stay. This supersedes the DXF test retirement below. PRELIMINARY / NOT FOR CONSTRUCTION.

## Owner update · 17 December 2026 · documents, 2D and 3D
DXF export remains available on request. Retire DXF-specific test and ticket closure requirements, including optional drawing ZIP/native readbacks, across all active and future RF issues. This supersedes historical DXF instructions below. Keep source geometry, engineering checks, section, elevation and floor PDFs, scales, schedules, BOQ, 3D and visual review. Use scratch/ci/document_scope.json and the CircleCI handoff. Earlier failures remain historical. Preview validation never authorizes an engineer or contractor release.

## #137 DONE · 2026-12-17 ICT · Supersedes older local test instructions

All automated verification runs on CircleCI only, including scoped checks and lint. No local test execution, including the old Full command. Run four Fast groups per push. Request four separate Full + ROUND groups once on main when required before closure. Import a successful CircleCI Full receipt for the tested source. See SCAFFOLD_CIRCLECI_REGRESSION_HANDOFF.md and the active relay board. The 66b8c0f3 receipt is historical. Keep #131 open until its engineering workflow and source gates pass. This status supersedes the earlier IN PROGRESS heading in the CircleCI guide.
Live is for explicit document and 2D correctness checks. Require visual inspection of 3D and prompt-driven room edits with before/after evidence. Defer Live A/B until the spec is stable and the visual evidence is recorded. No production or Cloud Build triggers in this change.

## Owner communication and evidence review · 2026-12-16 ICT

- In Thai conversation address the owner as “นายท่าน”, refer to yourself as “ข้าน้อย” or “ดิฉัน” and use ค่ะ / คะ. Keep code, data, drawings, audit logs and technical artifacts neutral.
- Before edits or a verdict, inspect the project state, schemas, frozen Run, levels, axes, units, IDs, viewer and export paths. Preserve existing architecture, legacy behavior and ticket order. Review structure, electrical, plumbing, clashes, Three.js and quantities in that order within the ticket. Compare the actual local documents, 2D and 3D for both hands when affected. Retain earlier work for its own ticket.
- Start audit reports with PASS, FAIL or BLOCKED and the decisive evidence. Follow with verified scope, a Critical / Major / Minor table (discipline, file or ID, discrepancy, criterion, fix), exact changes and re-verification checklist. State missing inputs and uninspected items. Never claim certification or cite an unverified standards clause. Keep software, visual, construction and Live decisions separate.

**ACTIVE HANDOFF · 2026-12-17 02:40 ICT · Supersedes dated progress below**
- Read [merged central board](src/docs/outputs/ACTIVE_RELAY_BOARD.md) and [machine-readable state](src/docs/outputs/ACTIVE_RELAY_BOARD.json) first. Use only S:/Linux_Work/SCAFFOLD_canvas_detail on main and codex/phase28-engineer-ready-cad for sync. Leave all other branches and worktrees untouched. No force-push.
- #131 open, local 66b8c0f3 all five suites passed including ROUND 66/66 and all 11 previous failures. Preserve the receipt and dirty handoff files. No hosted/live proof for this SHA. Original 7/12, 37/61. Additional #136 Lean inventory first, #137 disjoint CircleCI tests and #138 reference proportions are open. See updated #131–135 criteria before closure. This handoff did not authorize cleanup, implementation or deployment.

**ACTIVE MULTI-AGENT RELAY SSOT (2026-12-16 ICT)**
- **#131 REOPENED · 2026-12-16 22:20 ICT** · 7/12 tickets, 37/61 sub-tickets. ce97c35f passed the prior regression guard. ROUND still has 11 failures, 7 assigned to #131 and 4 additional facade cases under #133. See ACTIVE_RELAY_BOARD.json and the original full-c046 XML.
- Resume the next outstanding problem on the central board first. Reuse unchanged evidence and measure the effect of each fix. Keep visual work for its assigned ticket and preserve the final regression and Live gates.
- **RF04 #130 · 2D pilot complete**. [Fresh CAD, BOQ and entry evidence](src/docs/outputs/RF04_ENTRY_RECHECK_20261215.json) supersedes historical entry positions and HIP priced amounts. Reference appearance remains open in RF06. Keep shared geometry and traceable IDs across CAD, IFC and Three.js.
- **Owner policy from 15 Dec 2026 · all subsequent work.** Continue 2D → CAD → 3D with project inputs first, calculated loads by phase and traceable preliminary defaults for missing site details. Use **PRELIMINARY / NOT FOR CONSTRUCTION — ต้องให้วิศวกรตรวจสอบและลงนามก่อนก่อสร้าง**. Review both orientations, actual exports, measured geometry, placement, validation, source consistency and unresolved disclosures. Missing site-specific roof/connection, rainfall, hydraulic or certification inputs do not require a zero-gap construction score to proceed to HIP, #131 and #132. Keep raw sheet verdicts and engineering gaps, reject real clearance or stale input failures. No permission to release construction documents.
- **RF04 #130** Read [owner defaults and separation of reviews](SCAFFOLD_RF04_MUJI_PRELIMINARY.md) and [paired evidence](src/docs/outputs/RF04_MUJI_20261215/README.md). Use the actual calculated main and meter. 50 A is only a sample. For matching 1P MUJI runs use the [DIN 36M draft](src/docs/outputs/RF04_MUJI_20261215/LP1_MUJI.md). Never override project selections, earlier snapshots, or the measured main to fit a cabinet.
- **ปิดครบแล้ว 40/40 สำหรับงานซอฟต์แวร์และแบบตัวอย่าง · DONE**. No pending software items. The original 13 and the 27 completed software checks cover IDs 1–40 exactly once. All 15 relay tickets and 7/7 separate visual findings are done. Preview ZIP `4ea5c28` is for review and editing only. Construction evidence (13/40) does not reopen software tasks. No permit or construction release. Use [CircleCI](https://app.circleci.com/pipelines/github/Pruek-Sang/scaffold) for CI. Run scoped tests locally before pushing and check existing runs by SHA before retrying. Google Cloud Build is paused for cost control. Do not re-enable its triggers or schedules, submit manual builds or fall back to it unless the user explicitly requests resumption. Keep production services running. Read src/docs/outputs/PHASE28I_W4_01_WALKTHROUGH_20261214.md and the latest PHASE28I_T2_HANDOFF_20261213.md receipt. No duplicate projects, branches or worktrees.
- **Regression policy** · Read [SCAFFOLD_CIRCLECI_REGRESSION_HANDOFF.md](SCAFFOLD_CIRCLECI_REGRESSION_HANDOFF.md). Fast on every push. Before a closing commit run `scratch/ci/regression.py full --ticket <number>` on local scaffold_ci. Include the generated receipt, sync the existing branches and use `scratch/ci/ticket_gate.py push` to check before sending. Verify both workflows by SHA. Only request live checks or deployment on main with explicit authorization.
- **Full refactor · IN_PROGRESS · RED blockers `#124` (`RF-RED-01` Cloud Build `A-00` ORM expiry fix) & `#125` (`RF-RED-02` SSOT + GitHub Tickets) CLOSED · RF00 #126 DONE · RF01 #127 DONE 8/8 · RF02 #128 DONE 4/4 · RF03 #129 DONE 8/8 · RF04 #130 DONE 6/6 · RF05 #131 REOPENED · 7/12 tickets · 37/61 sub-tickets. C031 16f3a3cf CircleCI 10/10 + 5/5. 1e223cd6 CircleCI 10/10, GitHub #130 CLOSED. Resolve RF05 ROUND before RF06. [Structural and MEP replay](src/docs/outputs/RF05_RECHECK_20261215.json) includes the stable 492-test scope. Roof scope 26/26. [Local review](src/docs/outputs/RF05_REVIEW_20261216.md) covers HIP both hands and the revised MUJI pair. Preserve the new-run MUJI anchor marker, original snapshots, missing Z, HIP cabinet limits and provisional prices. The RF05 receipt includes the existing ROUND findings. [Paired HIP evidence](src/docs/outputs/RF04_HIP_20261215/README.md) at 0a1c79e0. Source b6953a83. Both hands have 121.8289 m² measured interior and 78 priced lines. CAD truth passes, strict 1/12, 22 open codes each. [Full receipt](scratch/ci/receipts/130.json). Vitest 249, Chromium 16, Fast 286, Full 2231 passed. ROUND 55/66 passed, 11 known failures, 0 new regressions. MUJI opt-in measured ledger, Canvas ad83a628 and E-201 routing 89cb2ab0. LP-1 work zone screened in plan 758f4bc6. DIN E-SLD passes for both MUJI hands in RF04_MUJI_20261215/din-evidence.json. 3/10 strict sheets per hand, 11 roof codes retained. Both branches verified at the #130 closure. Do not repeat green CI. See RF05 C038 for the mirrored Civil V2 replay. Push CI is isolated by default since 0168b72f. Live and deploy use explicit main parameters only. CircleCI only. Google Cloud Build paused. Read src/docs/outputs/SCAFFOLD_RF03_01_08_20261214.md before continuing. Keep /houses optional and the tab-local concept reference out of legacy payloads. Retain open RF00 findings under #130/#131/#133.** Read [SCAFFOLD_RF00_RF08_EXECUTION_REVIEW_20261214.md](src/docs/outputs/SCAFFOLD_RF00_RF08_EXECUTION_REVIEW_20261214.md) (authoritative 61-sub-item execution plan) and [SCAFFOLD_HOUSE_3D_V1_REPORT.md](SCAFFOLD_HOUSE_3D_V1_REPORT.md#refactor). Capture existing behavior first. Keep all legacy flows, formulas, rights, outputs and URLs. Gallery → configuration → Studio is opt-in. RF00 baseline only. Read src/docs/outputs/SCAFFOLD_RF00_BASELINE_RECEIPT_20261214.md. Open defects are recorded there. The pilot status below is specific to RF04 (`#130`). Canonical multi-agent handoff lives in repo files (`CHECKPOINT.md`, `.planning/STATE.md`, `PHASE28I_T2_HANDOFF_20261213.md`, `ACTIVE_RELAY_BOARD.json`); Obsidian sync is optional only when a vault path is explicitly configured.
- **House catalog V1 · READY_FOR_2D_PILOT.** References 12/12, catalog validation 8/8. Read `src/docs/outputs/SCAFFOLD_HOUSE_3D_V1_PLAN_HANDOFF.md` and `src/docs/outputs/SCAFFOLD_ARCHETYPE_MVC_AUDIT_20261214.md`. RF04 (`#130`) pilots SC-1F-MUJI → SC-2F-HIP from 2D (resolve Gap #5 area targets first). Measure actual polygons for each floor. Preserve committed MVC and catalog runtime/asset work on main (12 images, `catalog_v1.json`, `manifest.json`, `archetype_catalog.py`, `disciplines/`, `house_result.py`, `briefPresets.ts`, etc.). Inspect before pulling. Never stage everything.
- Canonical workspace & branch: `S:/Linux_Work/SCAFFOLD_canvas_detail` on **`main`** (`codex/phase28-engineer-ready-cad` sync at ticket closeout; never create duplicate branches/worktrees).
- **READ FIRST:** `src/docs/outputs/ACTIVE_RELAY_BOARD.json`, `src/docs/outputs/ACTIVE_RELAY_BOARD.md`, and `src/docs/outputs/SCAFFOLD_RF00_RF08_EXECUTION_REVIEW_20261214.md` before any edit or test run.
- **GitHub Issue Tracker (`label:refactor-rf` — Prioritized Active RF Queue):** CLOSED: `#124` (`RF-RED-01`), `#125` (`RF-RED-02`), `#126` (`[P0][Seq 01] RF00`), `#127` (`[P0][Seq 02] RF01`), `#128` (`[P1][Seq 03] RF02`), `#129` (`[P0][Seq 04] RF03`), `#130` (`[P0][Seq 05] RF04`) · OPEN: `#131` (`[P0][Seq 06] RF05`), `#132` (`[P1][Seq 07] RF06`), `#133` (`[P0][Seq 08] RF07`), `#134` (`[P1][Seq 09] RF08-A`), `#135` (`[P2][Seq 10] RF08-B`). Prior closed Wave 1–4 relay issues (`label:relay-board`): `#116`–`#123` (all CLOSED).
- **Smart Test-Reuse:** Do NOT re-run tests for tickets already `DONE` (`W0-01`, `W1-01`, `W1-06`, `W1-02B`, `W1-04`, `W1-02A` #116, `W1-03`, `W1-05` #117, `W1-07` #118, `W2-01` #119, `W3-01` #120, `W3-02` #121, `W3-03` #122, `W2-02` and `W4-01` #123) unless your diff touches their dependencies. No pending relay ticket.
- **5-Step Mandatory Closeout per Ticket:** (1) run only that ticket's `scoped_test_cmd` + Ruff/MyPy, (2) check off `[x]`/`DONE` in `ACTIVE_RELAY_BOARD.md` & `.json`, (3) update this `AGENTS.md` SSOT header, (4) prepend receipt to `CHECKPOINT.md` + `.planning/STATE.md` + `PHASE28I_ISSUE_REGISTER_20261212.md`, (5) commit to `main` WITH **`Closes #<issue>`** in the commit message (auto-closes GitHub Issue on push), fast-forward `codex/phase28-engineer-ready-cad`, and push BOTH branches to `origin`. Keep Software-Ready closure strictly separate from Construction Sign-Off (`13/40` baseline independent of 7 visual findings).

Active Phase28I context:canonical S:/Linux_Work/SCAFFOLD_canvas_detail.
Read src/docs/outputs/PHASE28I_E201_INDEX_AND_METADATA_REVIEW_PACKET_20261107.md,
the linked routing/class-order RCAs,and the active28I-PLAN/Goal attachment.
Read src/docs/50_LLM_WIKI/CAD_DOCUMENT_SKILL_ROUTING.md for applicable skill
links and canonical CodeGraph/docs-graph/RAG routes. Artesia self-review only;
no Claude/GLM/GPT reviewer/subagent calls for this work.
PDF/A is in-scope:read PHASE28I_SLD_PDF_RED_20261018.md current execution.
Current integrity RCA:PHASE28I_DOCUMENT_INTEGRITY_PROMOTION_RCA_20261114.md.

Latest AR3 2026-11-26:optional bounded member candidate search now uses real
geometry/net-area self-weight/frame results and frozen independent replay.
Three final local receipts120PASS/2originalBatchBFAIL,including bothA6 and
real new-run CAD/A7;seven changed input hashes unchanged,selector117PASS.
Actual4supportsource exhausts family;positive8explicitcolumn calibration
has171members/342missing connection ends. No automatic support/default safe
profile or whole-roof approval. Full search record in Run/calculation,not
CAD proof yet. Read PHASE28I_MEMBER_SEARCH_REVIEW_PACKET_20261126.md and
current handoff. Joint/restraint/AR1-AR5/originalgates/release remainOPEN.
No hostedCI/deploy/live/item3;Redis unchanged;self-review only.

Current 2026-11-26 checkpoint:declared geometric fillet-weld component checks,
shared CAD/A7 shortfall notes and real two-new-run downloads verified.
Final69PASS/2originalBatchBFAIL213.240s includes66frame controls/API/A6 twice.
AutoCAD2026 A-ARCH open/save/reopen0audit-fix and8architecture plots;A301
1:200 physical paper error<0.01mm. This is component/subset proof only.
Original77memberBatchB has0connection details;fulljoint/restraint/candidate/
AR1-AR5 evidence remainsOPEN. Read PHASE28I_WELD_COMPONENT_REVIEW_PACKET_20261126.md
and PHASE28I_HANDOFF_20261125_BATCH_B_A6.md. No hostedCI/deploy/URL/item3;
Redis unchanged,Goal active,self-review only. Later receipts supersede older
scope counts below without deleting historical evidence.

Latest BB02:auto framing GEOMETRY now runs from explicit unapproved candidate
profile on NEW snapshot/calculation/export,135members/4real column heads in
actual one-floor API. Raw/paper-note/WCS recovery156PASS/2originalBatchBFAIL
271.82s;1349source/deps/HEAD unchanged,freeze ENDED before docs/graphs.
Cold11DXFs0audit/fix,frame report repeat/PDF-A2b/owned6projects absent;
CI selector116LOCALPASS,not hosted. Default two-floor support/profile/load/
section/drainage/assembly design OPEN;first_floor-only source is next root.
No capacity/Ref80/native/Cloud closure,no deploy/item3/no new gallery.
Read integrity RCA "BB02 Automatic Framing Geometry RCA". Self-review only.

Prior BB02:optional PRODUCT frame-demand adapter/source/model/saved reader,
PyNiteFEA3.2.1 pinned. Cold actual API caught sampled displacement extrema;
2RED then engine-field stationary-point repair. Final74PASS/2originalBatchB
FAIL153.09s,1345source/deps/HEAD unchanged then freeze ENDED before docs.
Actual corrected CAD/A6/A7/cold6DXFs0audit/fix/PDF-A2b/owned3projects0;
CI selector115LOCALPASS,NOT hosted/full/native/Cloud. No capacity approval,
auto member/section/profile/drainage/assembly pipeline still OPEN. Original
2gates block deploy/item3. Read RCA "BB02 Product Frame Demands And Actual
Extrema";no reviewer calls/no new gallery. Do not repeat stable suites.

2026-11-24:user authorizes automatic preliminary roof design,standards basis
and explicit assumptions,NEW drafts only. Read RCA "BB02 Authorized Automatic
Preliminary Roof Design",AR1-AR7 before engine/source edits. Original UNIT
has0columns/no member/bearing/hydraulics,not an actual project inventory.
Do NOT infer C/Z capacity from solid-rectangle checks or old OCR/legal data.
Authorization/research is NOT acceptance;original2gates/A6 still required.
Prior AR1 isolated candidate PyNiteFEA3.2.1/MIT:12actual analytic cases/repeat and
instability/unit-scale negatives verified. NOT product dependency adoption,
real-project design/CAD/API/CI/Cloud proof. Read qualification receipt/RCA;
standards/profile/adapter and AR2-AR7 OPEN,do not bypass original two gates.

Prior BB02:limited source-bound member calculations/model saved readback;
frozen recovery40PASS/2original BatchBFAIL292.33s,1343inputs unchanged.
Interrupted predecessor NOT complete. Both real A6/A7/CAD API cases pass;
four PDFs PDF-A2b/owned2projects absent. Analytic5.8m bending/deflection
FAIL correctly,NOT engineering approval. No gaps waived/whole-roof PASS.
CI inventory114PASS/selected actual50PASS(overlap),not hosted/full/live.
Original2BatchB/source/assembly/drainage/native/Ref80/Cloud remain OPEN.
No deploy/item3. Read RCA "BB02 Member Calculation Source Boundary".

BB01: declared facade source and roof drainage PLAN geometry now exercised in
Batch B. A2/CAD architecture-only pairing 64 checks PASS, missing-source
notices preserved. Latest 6 scoped PASS / 2 original full quality FAIL.
BB02 structural/hydraulic evidence remains open; do not promote plan ink
to that evidence. Full suite, native, Ref80 and exact-SHA Cloud still open.


HU18-HU19:21/21 original CI03 Integration failures have scoped local repairs;
not a single rerun of the whole current suite. Parking original API target
now passes real CAD/A2 Generate and Download;2 API PASS127.21s,790 CAD truth
checks,6 DXFs 0 audit errors/fixes,4 elevation PDF pages. Open bay has source
owner/width/front host and no invented frame/swing. BatchB2 remains RED on
four elevations and roof plan (16.41s). Full current/Ref80/native/exact-SHA
CI/Cloud/live/PDF-A closure remains OPEN; no deploy. See HU19 integrity RCA.

LATEST HU14-HU17:20of original21integration failures SCOPED repaired,1OPEN
(actual parking vehicle access). Wet-core2API PASS192.29s and setback2API
PASS12.16s correct ONLY contradictory positive test sites;original impossible
sites remain actual independent-certificate/rollback negatives. Initial draft
hall/source revision root repaired;31affectedPASS including BOTH real API
revision modes. Actual stair crop preserves complete source landing/context,
standard paper/unchanged1:50;32focusedPASS. Original solar full actual API
1PASS165.93s/all4downloaded files/770CAD truth checks/parity/source unchanged;
6actualDXFs0audit-fix. Ruff9/Mypy5PASS,1333files/deps/HEAD unchanged then freeze
ENDED;14exact owned projects absent. No full/new hosted/push/deploy/native/
gallery. Original parking/BatchB/source/Ref80/hosted E201/full/Cloud/PDF-A OPEN.
Focus OPEN roots/changed controls,ONE final full closure per user cadence.
Read newest integrity RCA HU14-HU17 for setup failures and exact evidence.
PRIOR HU13:17of original21integration failures SCOPED repaired,4then OPEN.
Original A-to-G1PASS314.33s through BOTH actual CAD Generate/Download and all5
document semantic repeats. Raw own basis hashes remain different/auditable;
explicit validated snapshot binding fixes physical hash,not global exclusion.
Legacy marker-free hashes unchanged. 11readerRED/7source-mapRED/selector1RED
before repairs;current27focusedPASS. Actual downloaded5DXFs0audit/fix,
891truth+17proof checks PASS. Ruff7/Mypy2PASS,1332files/deps/HEAD unchanged
then freeze ENDED. No full/new hosted/push/deploy/native/gallery. Remaining
wet-core/solar,setback,parking plus original source/Ref80/BatchB/hosted E201/
full/native/exact-SHA Cloud/live/PDF-A OPEN;ONE full closure after roots.
Read newest integrity RCA HU13. No core mocks/suppression/reviewer calls.
PRIOR LOCAL HU09-HU12:16of original21integration failures SCOPED repaired,
5OPEN. Original price mutation now PASS with all original assertions. E101
actual40label capacity fixed with shared canonical metrics/declared A2;2genuine
RED before repair,15focusedPASS;actual full source replay+891CAD truth checks
PASS. Original A-to-G1FAIL322.83s now generates both CAD packages but fails
DrawingSet semantic repeat at devices.properties.lineage.design_basis_hash.
Do NOT ignore this hash or claim full API closure. Basic saved4files/all5hash/
inventory/coordinate mutations PASS offline;last whole API own z-mutator setup
FAIL is retained,not relabeled PASS. Core call spies replaced with real delivery
lineage readback.1329source/deps/HEAD verified then freeze ENDED;Ruff6/Mypy4PASS.
No new full/hosted/push/deploy/native/gallery. Close OPEN roots/changed controls,
then ONE full closure per user cadence. Read newest integrity RCA HU12/HU13.
PRIOR LOCAL RT02/HU01-HU08:15old21integration failures had SCOPED repairs;
6old cases remain OPEN,NOT full current green. HU06 independent approved-profile/
polygon/Decimal reader8PASS;original2API+selector3PASS128.99s reaches actual
Generate/Download. HU07 corrected contradictory positive Brief fixture only;
original2API still physical-layout FAIL,NOT closed. HU08 actual migration+
lossy-refusal2PASS14.61s,ALL electrical fields retained,owned temporary DB
removed,old19/19/10roomless facts untouched.1324files/deps/HEAD unchanged
then freeze ENDED;Ruff9PASS. No new full/hosted/push/deploy/native/gallery.
Existing core-generator observational monkeypatch must be replaced with real
artifact lineage before final acceptance. Read newest integrity RCA first.
Prior HU04 derives source access/road
frontage frame once for CAD/PDF arrows,facade roles and package WCS. Genuine
6RED before repair;34focused PASS/original4API PASS32.43s. Actual full6DXFs
source/model/physical-frontage truth PASS/0audit-fix;A1/A2/X3 orientation/PDF-A2b
proof scoped only. Reader rejects rotated/missing/contradictory actual geometry.
HU05 fixes A1 fixed100mm scale bar:7RED1PASS then8controls PASS;final actual A1
1PASS5.42s/both floor rulers correct/PDF-A. No source values/scale changed.
Read newest integrity RCA for own setup failures and exact stage boundaries.
Final1321files/deps/HEAD unchanged then freeze ENDED;Ruff16/Mypy11PASS/owned4=0.
Prior8closures remain RT02/RCP4/locked2/P2. Focus OPEN failures/changed controls,
NOT repeated stable suites;ONE full current regression/CI/native/deploy/live
after remaining roots. New code LOCAL/uncommitted;HEAD c26b508,last hosted CI03
FAIL/timeouts below. No new full/push/deploy/native/gallery. BatchB/source/Ref80/
all-current/raw migration/exact-SHA Cloud/PDF-A closure remain OPEN,Goal ACTIVE.
CURRENT CI03:PR115 c26b50852e6f41766448054a224895ed4240208b pushed. Actual
CI43957604301FAIL,PR merge0214d1b0;exact-branch CAD43957610907CANCELLED at
25m job ceilings,unit4 at30m. Semantic COMPLETE1754PASS2BatchBFAIL;integration
COMPLETE117PASS21FAIL,correct receipts now hosted. Unit7/8:2103PASS32setupERROR,
missing304nodes;CAD4/8:2122PASS/API1/4:18PASS,INCOMPLETE not full green. E201
still64s path_expansion on hosted;RT01 local pass not stable closure. All28
receipts source/deps agree;no skip suppression/CD/native/gallery/Cloud. Final
1317local files+HEAD unchanged then freeze ENDED before docs. Read CI03 RCA/
scratch/phase28i-ci03-hosted-audit.json. Old capture joint profile12s/220058
states exhausts2plan attempts,NOT reproduction of current64s exporter search;
do not derive another engine patch from that microprofile alone. Goal ACTIVE;
source/Ref80/full/native/exact-SHA Cloud/live/PDF-A original scope remains.
CURRENT RT01:read actual-hint/interval RCA. Real2RED before exact fixed-ink-first
pruning/bounded2048entry pure immutable union cache. Same319hint geometry hash;
whole10modules588PASS715.49s,fresh cold original replay1PASS257.61s(overlap),
real PG/API4PASS530.18s,cold22DXFs0audit/fix/all rooms-walls-openings-devices
exact/owned0. Raw5DXF+3proof fresh BYTErepeat,not wholeZIP/native/Cloud. No
source/coordinates/scale/clearance/64s/3800000state change. Ruff5/Mypy254/
ActionlintPASS;1317unchanged then freeze ENDED before checkpoints. BatchB2FAIL
21.34s/matrixFAIL remain;22integration/source/Ref80/full/native/exact-SHA
Cloud/live OPEN. CI02+RT01 new branch push pending;last remote36ff87ee CI
43900405927/CAD43900454449FAIL/CD skipped,not current closure. No new gallery.
NEWEST BB02B:read shared roof drainage delivery RCA in that file. Explicit
layout/ID no longer lost by JSON/DB PDF adapters;A7 draws same mm paths and
diameters as CAD. Reject competing legacy outlet sources BEFORE coercion;
retain hydraulic/structural gaps. 447affectedPASS570.79s;current stronger
reader+CI115PASS29.92s(overlap,not additive),real owned-input API1PASS132.72s.
Cold actual2pageA7/PDF-A2b1.30.4/same-source CAD PASS/owned0;two actual PNGs
inspected,not native/gallery replacement. No-layout2pages ALL text/vector/
bounds exact against pre-fix output,not whole-PDF bytes. White-ink negative
RED before stronger reader. Runtime/deps identical through447/API/115;
only3test/report/oracle files changed between freezes. Final1317unchanged
then freeze ENDED before checkpoints;Ruff9/Mypy254PASS. Original BatchB2FAIL
16.20s/25row qualityFAIL remain. Full BB01/BB02-BB03/source/Ref80/all-current/
native/exact-SHA CI/Cloud OPEN. No commit/push/deploy. Goal ACTIVE.
NEWEST C2:authorized NEW unlocked preliminary wall-to-actual-slab datum done
at private snapshot capture,not editable ORM/old-run export. Six covered
walls2.800->2.850m in each real API source;18void/setback walls preserved.
Disclosure/per-segment gross side area delta0.930000m2,NOT masonry BOQ or
structural approval. Snapshot reader independently rederives/rejects drift.
API1RED/loader1RED/reader+CI4RED before repairs;whole affected280PASS285.39s,
real PG/API2PASS158.22s,cold6DXFs0audit/fix/all44walls exact/owned projects0.
Whole CAD module/API file registered;no hosted proof. PRE-C2 full unit2400
PASS/7200phases audited,NOT post-C2 full green. Current BatchB2FAIL18.63s
remain. Freezee723ef58...1314unchanged through cold checks then ENDED before
checkpoints;Ruff9/Mypy254PASS. No commit/push/deploy or new native/gallery.
Original source/Ref80/all-current/native/exact-SHA CI/Cloud remain OPEN.
NEWEST BB02A/RH01:read integrity RCA Latest Roof Source Closure2026-11-16.
Solved-roof explicit mm drainage-plan source now validated/drawn/read back;
roof geometry/values/gaps unchanged,no invented outlets/capacity/structure.
R16-A301-1 genuine source floor_id/null lost at exports mapper is repaired;
nonnull FK validated,legacy null hash stable and real FK still hashed.
REDs precede source/reader/FK/hash/CI repairs. Whole affected322PASS128.34s,
actual PG/API3PASS153.47s:nullable/actual roof-host cases and full2floor CAD.
Cold6DXFs0audit/fix,6roof projections/18visible retained gaps,3owned projects0.
No-source31complete entity-tag sequences/view contract exact(not whole bytes).
CAD whole roof-host module/API2cases added after2CI REDs;NOT hosted proof.
Freeze7bdef118...1312unchanged then ENDED before checkpoints,Ruff/Mypy253PASS.
Original BatchB2FAIL16.92s remain;fresh25row matrixFAIL/exit1,not waived.
BB01/full BB02-BB03/source/Ref80/full/native/exact-SHA CI/Cloud remain OPEN.
No commit/push/deploy. Goal ACTIVE;unit/semantic/CAD/API full-current unproven.
Do not publish UNIT drainage layouts as actual API/native/vault output.
Earlier FR06/07:WHOLE registered unit2351audited:2349PASS2FAIL,0ERROR/SKIP/XFAIL,
7053actual phases,including source-identical recovery after host shutdown.
Both failures are old-archive expectations:independent raw geometry proves
150/2000mm LINE context missing inside newly exposed final-frame strips.
Archive bytes/FAIL retained;source-restoration controls reject that diagnosis.
Helper1RED21.30s before repair. CI deadline2RED before10/15->30minute job-only
ceilings;route budgets unchanged. Surrounding162PASS2missing-CAD-selectorRED
led to registering whole sanitary_spatial_basis module,not weakening guard.
Final whole affected178PASS347.64s,0ERROR/SKIP;fresh real one-floor API1PASS
153.27s,cold5DXFs0audit/fix/2wet views/owned projects0. Freeze349c7eb0...1311
unchanged then ENDED;Ruff/Mypy252/ActionlintPASS. Current unit2354COLLECTED ONLY,
not reexecuted whole;do not relabel the2351RED as current full green. Actual
GitHub jobs131954123787/131954123969timed out at10/15minutes;new30minute wiring
is NOT hosted execution. BatchB/source/Ref80/full/native/exact-SHA CI/Cloud
remain OPEN,Goal ACTIVE/no commit/push/deploy. Read integrity RCA FR06/FR07
and historical-context-ci-registered/current-api-cold/unit-execution-audit.
Latest2026-11-16:read current integrity RCA Latest Scoped Closure.
Earlier RR03H:whole110PASS458.77s,0FAIL/ERROR/SKIP. Original historical replay
now passes ALL5DXFs and reaches its actual second-generation BYTErepeat;
3historical model/calculation/standards proofs remain exact. Complete14334
retained raw records plus all source-note/style additions and NTS-only scale-
bar removals are independently bounded;16actual floor corruptions reject.
Cold5DXFs/550owners0fixes and8fresh files BYTEexact across real generations;
762producer files/dependencies matched despite different test harnesses.
No production/fixture change in H. Freeze d0c2f400...1311unchanged then ENDED;
backendRuff/Mypy252PASS. Prior93FAIL is historical,not current. No deploy.
SLD A2/NTS/2.5mm glyphs/3mm gap/bay isolation/adaptiveACI7 remain covered.
Read integrity RCA Latest Scoped Closure and floor-raw-final.xml/full-raw-cold.
Original8CAD FAILs now all have scoped repairs,NOT full regression acceptance.
Source/BatchB/Ref80/full/native/exact-SHA CI/Cloud remain OPEN. Goal ACTIVE.
Earlier RR01-03:raw replay1RED127.44s;old expected ATTRIBowner5RED then8PASS.
Expected-side migration only;current raw330never normalized. Whole unit27PASS/
1FAIL atA-ARCH remains;adjacent paper2PASS after explicit localDB retry(earlier
2setupERROR were command configuration,not Neon/engine RED). Cold550owners/
5DXFs0fixes,P2584/S482all raw groups exact after bounded historical repairs;
6roof source views/E12circuits38symbols37connections9notes verified. All5DXFs+
3proofs fresh-repeat BYTEexact;A/E/floor full migration still OPEN. Freeze
a60bcd7b...1307unchanged then ENDED,Ruff3PASS. Full/native/CI/Cloud NOT closed.
Always explicitly set isolated DATABASE_URL even for pure semantic tests:
seed_roles is autouse there. Use existing local-suite preflight for full lanes.
PD01-03whole11modules126PASS723s;actualAPI E3rooms/devices/paper/glyph1:50,
floorPDF2A3pages1:75against same-run CAD dimensions;real scale/vector-removal
negatives. Cold saved bytes:both PDFs4pages PDF-A2b1.30.4PASS,owned projects0;
4PNGs visually inspected,Ruff6PASS. Freeze8e746e25...1307unchanged then ENDED.
EL01-03whole89PASS:real calculator1P/3PCAD+XLSX values/headers/mutations,
invalid mains still rejected;no production PDF/calculator changes for EL/PD.
Independent historicalsemantic25now23scopedPASS/2BatchBroof oldnodes OPEN;
220old unexecuted,strict CADraw replay/full/native/CI/Cloud remain unproven.
Do not call these two current total failures or claim full/REF acceptance.
Earlier dated checkpoint counts below preserve their original narrower scope.
Newest LC01/02:legacy UNITroom IDs completed only after2originalRED;whole24PASS
24.98s,including all-source dimension inventories,actualPDFstrokes/scale and
PDF-label removal negative. No swallowed DXFparse failures. Duplicate ID is
correctly rejected earlier by DrawingSetModel;exact new-negative expectation
corrected,not product guard. Freeze01b090ad...1305unchanged then ENDED,Ruff2PASS.
Oldpartialsemantic25FAIL now18have scoped reruns/7oldnodes unresolved;220not
executed remain unproven. This is NOT7currenttotalFAIL or full acceptance.
Newer EZ01-EZ03:EngineerZIP409real RED1,root9fixture row statuses ignored when
solver suppliesXY. Three unitRED before fallback repair;116relatedPASS;both
original ZIP API cases1PASS each;cold50entries/32CADpayloads/6DXFs0fixes/8XLSX/
8PDF-A2bPASS,owned projects0. Sourcefreeze fc3a7973...1305unchanged then ENDED.
Ruff4/Mypy252PASS. Current full/Brief/native/exact-SHA CI/Cloud still OPEN;
oldP702/SLD counts below are earlier scopes,not current whole regression.
P702actual2000numeral/wall RED2FAIL preceded finite source-context/numeric-frame
closure. Related809PASS;SLD4false column/ink collisions repaired with measured
word/UCS boxes after4RED. Whole related95PASS,including original4and16actual
rotated word/wire negatives;all4component DXFbytes unchanged. Ceiling negative
corrected to retain5real roof gaps and add2RCPgaps;whole43PASS. Original8CAD
failures now7SCOPED_LOCAL_RESOLVED/1historical raw replay OPEN,not a whole run.
Fresh1P/3PAPI2PASS269.48s+cold:each18circuits/32payloads/41sheets/6rawDXFs,
21/10/21source views,PDF-A2b1.30.4and installed frontend reader;owned projects0.
Mypy252/Ruff8PASS. All owned jobs terminal;freeze ENDED before checkpoints.
Full baseline CAD4033PASS8FAIL is historical;semantic1505PASS25FAIL partial,
220missing after host shutdown;registered unit/API not executed. No full green.
BatchB/source/Ref80/native/exact-SHA CI/Cloud remain OPEN;ZIPRCA now local scoped.
Do not invent source,erase gaps or weaken raw equality/full PASS assertions.
Read current RCA and packet for exact source/receipts. Read PUMP_ROLE_RED RCA;
nominal Main/Branch parity is NOT hydraulic/catalog safety. Goal ACTIVE.
Pinned validator wiring is not hosted/Cloud execution;never equate the two.
Current results/processes/source freezes live in that packet and actual
receipts,not dated checkpoint paragraphs below. Those paragraphs preserve
historical scopes;later constitution/policy rules remain active. Never infer
current acceptance or restart processes from an old RUNNING/FAIL/PASS note.
During observed executions keep runtime/tests/AGENTS/CI/deps/HEAD unchanged
until all owned executions and independent source/inventory audits finish.
Original source/Ref80/scale/value/full/native/exact-SHA CI/Cloud/live gates
remain. Goal status is authoritative;never infer completion from local counts.

Current wet final-ink checkpoint2026-11-07:read
src/docs/outputs/PHASE28I_WET_SHARED_DOOR_CONTEXT_RCA_20261106.md and
PHASE28I_POST_SHARED_DOOR_FULL_REGRESSION_20261106.md.
Full baseline3613PASS8FAIL/API60PASS1FAIL retained,not current acceptance.
Genuine final-ink RED1/2controls before bounded numeric-lane repair;actual
0/90degree controls+whole solar14PASS49.58s,legacy PDF/RCP41PASS172.13s,
explicit-DB source compatibility3PASS139.94s. Counts overlap,not a full suite.
Old immutable archives remain exact negatives;helper validates real fixture
inventories,3missing source obligations and exact missing door parts. SOUTH
joinery on old canonical RCP correctly PASS9/9 with valid unframed source;
do not reintroduce a false gap to satisfy old12failure expectation.
Next observed whole normal producer/font/pitch modules:freeze source/tests/
AGENTS/CI/dependencies/HEAD during their execution/audit. Read actual handles,
not historical RUNNING notes;do not restart from observation timeouts.
E201exact failed source replay now reproduced64s again;actual E201context
captured after exception,not a stable-throughput PASS. No budget/scale/value
or ink-constraint changes,external reviewers,deploy or full Goal closure.
Goal ACTIVE;original source/Ref80/full/native/exact-SHA CI/Cloud/live OPEN.

Current2026-11-07:read
src/docs/outputs/PHASE28I_POST_SHARED_DOOR_FULL_REGRESSION_20261106.md and
PHASE28I_WET_SHARED_DOOR_CONTEXT_RCA_20261106.md before status/edits.
Full registered CAD8partitions TERMINAL3613PASS8FAIL/10863events;full API4
TERMINAL60PASS1FAIL/183events,0error/skip/xfail.Independent identity/inventory/
source audits retain FAIL,frozen754ebd6a... .Freeze ENDED after audits.
Older1108/API8PASS are narrower scopes,not full acceptance.No deploy.
Real P702RED1FAIL2PASS14.45s isolated final dimension lane outside available
numeric viewport despite a legal A3lane. Existing shared constrained planner
now used for wet details,source/witness/scale/font/budgets unchanged.First
3PASS16.26s;0/90degree actual controls+whole solar14PASS49.58s.Whole current
regression/API/native/Ref80/exact-SHA CI/Cloud/live still OPEN.
Remaining legacy expectations:two old archives have further genuine sanitary
defects;solar caller needed actual stair source(now fixed);old schema adds
only null floor_plate_source;old wet crop omitted part of connected door.
Source-compat retry20261106 had2PASS1setupERROR because command omitted
DATABASE_URL,not CAD RED. Existing isolated DB55439verified live20261107;
fresh explicit-DB retry under scratch/phase28i-wet-final-source-compat-20261107.
Do not restart from old process notes;inspect actual receipts/handles first.
E20164s real API exhaustion remains OPEN:read throughput RCA20261027,including
new20261106actual input/response. No increased budgets or speculative fix.
Goal ACTIVE,all original/deferred scopes unchanged.No external reviewers.

Latest final shared-door checkpoint2026-11-06:read
src/docs/outputs/PHASE28I_WET_SHARED_DOOR_REVIEW_PACKET_20261106.md and RCA.
Whole8related modules1108PASS,0error/skip/xfail,2existing warnings;independent
same1108inventory/complete-disjoint3324actual phase events auditPASS.
Actual local PostgreSQL/API8PASS948.57s/24events/5download ZIPs;independent
source/hash/lineage auditPASS at same frozen70ae64bf...source/dependencies/HEAD.
Both executions/audits terminal;freeze ENDED BEFORE this checkpoint edit.
Fresh native41/cold41/RCP18PASS exact captured-input replay56b9e984...,
8AUDIT0/0,12fonts restored;P701/P702changed,39other actualPNG byte-identical.
Separate41image vault gallery and Latest index updated,old comments preserved.
Native proof is NOT rebound to5new API exports. Initial1106PASS2FAIL and
authoring KeyError logs retained;two exact test compatibility roots resolved,
not skipped or merged into new PASS. Source-only floor profiles NEW-run-only,
disclosed;old runs untouched. Goal ACTIVE;9source-blocked scorecards/full CAD/
per-instance Ref80/exact-SHA CI/Cloud/live OPEN. No deploy/LOD350/completion.
Business correctness/human editing DEFERRED;Snapshot UI PLAN ONLY.Older
RUNNING/FAIL paragraphs below are chronological history,not current processes.

Current shared-door checkpoint2026-11-06:read
src/docs/outputs/PHASE28I_WET_SHARED_DOOR_REVIEW_PACKET_20261106.md and RCA.
Real selector/reader RED preceded source-context/paper/selection/oracle repair.
25new controls and whole normal10PASS;ZIP56b9e984...native41/cold41/RCP18PASS,
8AUDIT0/0,12fonts restored.P701/P702changed;39other actualPNG byte-identical.
Separate41page vault gallery,LOCAL captured actual-API-source replay,not new
API/download/Cloud.Broader1108terminal1106PASS2FAIL/3324events/source-frozen;
exact two legacy expectation roots classified and test-only corrected.
First retry2PASS1FAIL was a new test authoring KeyError,now corrected to the
actual per-file ledger;retained log,not engineeringRED or PASS.All executions
terminal before edits.Next fresh whole8module/API observed runs:SOURCE FREEZE
until all finish,then inspect/audit actual receipts.No source/test/AGENTS/CI/
dependency/HEAD edits during freeze.Full source/Ref80/current full/exact-SHA
CI/Cloud/live still OPEN;Goal ACTIVE.No deploy,deferred scopes unchanged.
Older checkpoints below are history,not alternative current results.

Current shared-door repair2026-11-06:read outputs/PHASE28I_WET_SHARED_DOOR_CONTEXT_RCA_20261106.md
under src/docs. Actual selectorRED3FAIL2PASS preceded source-context/paper/selection
repair;independent readerRED1proved false complete acceptance before new oracle.
Whole new25controlsPASS45.26s,including actual Pprojection,source-derived WCS
angles and saved/reopened missing/shifted/hidden/clipped door mutations. Archived
ZIP455df66b...is now a negative for3door omissions,not rewritten evidence.
Earlier795PASS/native41are BEFORE this rendering/oracle change,not current full
repair proof.Fresh actual-source whole generator10PASS123.56s,ZIP56b9e984...,
independent full package truth PASS.Next fresh native and broader/full/API/
exact-SHA CI/Cloud/live/Ref80gates. No budget/source/scale/geometry waiver;
standalone source units stay compatible,foreign fixtures remain excluded.
Goal ACTIVE. Do not rebind old native/gallery or API outcomes to new code.

Latest2026-11-06:read src/docs/outputs/PHASE28I_SANITARY_INSTALLATION_DISCLOSURE_REVIEW_PACKET_20261106.md
and its RCA. Actual source/approval RED preceded repair. Whole5affected
modules795PASS1005.23s,0error/skip,2existing warnings;independent same795
baseline-inventory audit. Fresh native41/coldPASS/RCP18at ZIP455df66b...,
8AUDIT0/0and12font sessions restored. Separate source-bound vault gallery;
LOCAL frozen actual-API-input replay,NOT new API/download/Cloud. No Ref80claim.
Full CAD old source74404884...was STOPPED after completed shard2:445PASS3FAIL
from required composition callers;others/API INCOMPLETE. Four callers repaired
after staticRED1;current795does NOT replace full suite/API/exact-SHA CI/Cloud.
All owned executions terminal. Final601.074sproducer is a slowdown observation,
not throughput PASS;read-only stacks show shared annotation/bbox work,not a
confirmed single-sheet cause. No core budget/criteria change or external reviewer.
Next source-backed BC10issue:read PHASE28I_WET_SHARED_DOOR_CONTEXT_RCA_20261106.md
under outputs. Actual P702shared door has1LINE versus source/overview/zone
2LINE+1ARC;RED/repair still OPEN. Do not excuse existing source as a data gap.
Goal ACTIVE;original all-source/Ref80/full/API/CI/Cloud/live gates remain;
human edit/business correctness DEFERRED,Snapshot UI PLAN ONLY. No deploy.
Older RUNNING/complete-looking checkpoints below are historical scopes.

Latest2026-11-06:read src/docs/outputs/PHASE28I_FULL_PROFILE_FACADE_DATUM_REVIEW_PACKET_20261106.md.
Actual2ZIP RED preceded reader-only full-region datum repair;final392related
PASS/1176events and8actual API PASS/24events/5downloads independently audited,
same frozen source7ec09d04... . Fresh failing-scenario native38/44and cold/RCP
PASS,8AUDIT0/0+12fonts restored per case. Strict6CAD repeat0differences and
4original proof bytes preserved. All owned executions terminal;freeze ENDED.
Older pending/RUNNING/6-2FAIL statements are history,not current API outcome.
P701door swing/nominal shower intersection needs BC10source/physical clearance
and footer-disclosure audit;do not call native metrics physical/Ref80 approval.
Goal ACTIVE;source gaps/all-instance Ref80/full current/exact-SHA CI/Cloud/live
remain OPEN. Human editing/business correctness DEFERRED;Snapshot UI PLAN ONLY.
No push/deploy/Actions upload. Later doc/graph changes are not a tested-HEAD claim.

Current facade datum repair2026-11-06:actual immutable2ZIP RED2FAIL2PASS before
reader edit;canonical-font repeat same2FAIL2PASS17.81s. Reader now validates
all full-profile exterior components for its independently computed envelope.
No producer/source/scale/value/tolerance change. Whole new22PASS107.67s,
including saved/reopened ink displacements and malformed profile guards;
backend mypy248/RuffPASS. Earlier API6PASS2FAIL remains historical FAIL until
all8fresh cases complete. Read FULL_PROFILE_FACADE_DATUM_RCA before status.
Do not edit runtime/tests/AGENTS/CI/dependencies/HEAD during next observed
API/related runs. Full Goal/source gaps/Ref80/exact-SHA CI/Cloud/live OPEN.

Latest API matrix2026-11-06:6PASS2FAIL669.83s,0error/skip,24events/source-frozen.
Read src/docs/outputs/PHASE28I_FULL_PROFILE_FACADE_DATUM_RCA_20261106.md before
repair/status. Real one-floor/expanded holed profiles expose independent
facade reader's legacy-envelope omission;no source/scale/tolerance waiver.
Earlier370/native41remain scoped,not all-API/current complete. All matrix
processes terminal;do not restart historical handles. Goal ACTIVE;no deploy.

Current2026-11-06:read src/docs/outputs/PHASE28I_NEW_FLOOR_API_NATIVE_CHECKPOINT_20261106.md
before status/edits.370relatedPASS/1110events independently audited;strict6CAD
repeat0differences,4original proofs preserved. Actual public local API1PASS,
exact downloaded new-floor ZIPnative41/cold41PASS,8AUDIT0/0,12fonts restored,
RCP18arc legsPASS. Vault41actual images/captions published separately. Current
new package9source-gap sheets stillFAIL;no same-run11->9comparison claim.
Goal ACTIVE;full all-CAD/all-API/Ref80/exact-SHA CI/Cloud/live remain OPEN.
Older pending/RUNNING headers below are history,not current source truth.
370source freeze ended after independent audit;subsequent status/graphs are
docs-only,not a claim that uncommitted source equals HEAD. No push/deploy.

Latest2026-11-06:read src/docs/outputs/PHASE28I_FLOOR_SOURCE_REVIEW_PACKET_20261106.md
and PHASE28I_FLOOR_SOURCE_AND_ROOF_ELIGIBILITY_RCA_20261105.md before edits/status.
Authorized floor foundation now includes source regions/voids/lineage,explicit
snapshot policy and version2concrete/self-weight/evidence consumers. Genuine
missing-source/API and numerical RED retained;legacy runs never re-derived.
Public NEW-run caller/export/full-region projections now connected locally:
whole source/projection/support78PASS129.17s;actual Brief/Run/PostgreSQL ->
Generate -> Download ZIP -> independent truth1PASS123.10s. Actual ZIP SHA
8f994a032f4c54d7c05989c05875616b8f5581ce0b7c183ca4dc7f0b16d7d2ae.
Prior241audit is older code,not current regression. Full/current regression,
new-floor native/Ref80/Cloud OPEN;do not call D2closed or reuse metadata44.
Read actual
current logs/processes;no restart from an old RUNNING paragraph. Final scoped
execution evidence is in the review packet,not an all-CAD/Cloud acceptance.
Goal ACTIVE;all original source/value/scale/Ref80/live gates remain. No external
reviewers/subagents. Cosmetic polish lower priority;no missing-source waiver.

## Unframed Passage Local Native Evidence - 2026-11-06

Goal ACTIVE,full original Ref80/source/value/exact-scale/readability/native/
API/exact-SHA CI/Cloud/live scope unchanged. Read current
src/docs/outputs/PHASE28I_UNFRAMED_EXECUTION_CHECKPOINT_20261106.md and its
RCA/review packet before status/edits. Actual false-gap RED preceded source
validator/consumer/independent-reader repair;no generic profile=None waiver.
Final related214PASS/642events independently audited,0error/skip/xfail,
complete/disjoint213baseline+normal producer1;sourcec97e4804...at execution.
Mypy246/RuffPASS. Fresh ZIP305cdbfd...native44A9/E18/P15/S2,8AUDIT0/0;
cold44PASS/0fontfallback/drafting/scale/table errors.12font sessions restored.
A401/A502actual images inspected and separately hash-bound;real slab/other-door
gaps retained. Native scope LOCAL_ONLY_FROZEN_API_SOURCE_REPLAY,NOT Cloud/API.
No owned required process remains;older RUNNING statements are historical.
Original3399RED/294compatibility evidence retained,not promoted to current full.
All applicable rotations/current API/full CAD/Ref80/11source-gap sheets/floor
plates/strict repeatability/exact-SHA CI/Cloud/live remain OPEN. Human editing/
business correctness DEFERRED,not PASS. No commit/push/deploy/Actions upload.

## Local Compatibility Repair / Full Gates OPEN - 2026-11-06

Goal ACTIVE;original source/value/inventory/exact-scale/readability/per-sheet
Ref80/native/API/exact-SHA CI/Cloud/live parity unchanged. Original full3399
terminal3397PASS2FAIL,0error/skip/xfail;10197events/source-frozen,retained FAIL.
Two test compatibility roots now repaired:old wet9013ZIP is exact four-view
missing-dimension negative;current SAME source normal positive keeps four
proofs/lineage identical. Slab/frame PDF mutations use native sizes and actual
PDFscale,valid unrepaired four pages/unmodified other pages. Exact existing
fail-closed registration cascade asserted,not arbitrary errors or parser failure.
Final whole related294PASS/882events,complete/disjoint exact baseline inventory,
source/deps/HEAD unchanged;sourcee413c006...,audit5e448af2... . Earlier authoring
failures retained. No production/calculation/physical-scale change in this batch.
Measured scheduling table1352->3482entries from3478actual passed-case timings;
no budget/criterion changes. Whole shard protocol79PASS29.01s after update.
Counts overlap,not summed. Read in src/docs/outputs:
PHASE28I_FULL_CAD_ELEVATION_INK_CHECKPOINT_20261105.md,
PHASE28I_FULL_CAD_ELEVATION_INK_COMPATIBILITY_RCA_20261105.md and
PHASE28I_ELEVATION_COMPATIBILITY_REVIEW_PACKET_20261106.md.
Old RUNNING notes are historical;
no owned test process remains. Next batch source/applicability/Ref tasks,then
new full current/API/native/exact-SHA hosted/Cloud/live/parity before release.
Eleven source-gap sheets/floor source/unframed applicability/strict repeatability
remain OPEN;human editing/business correctness user-DEFERRED,not PASS.
No commit/push/deploy/Actions upload or new CAD/native gallery replacement.
Use canonical explicit-path CLI CodeGraph;MCP currently serves another index.

## PDF Dimension Ink / Current Full CAD Evidence - 2026-11-05

Goal ACTIVE;original exact-source/value/inventory/scale/readability/per-sheet
Ref80/native/API/exact-SHA CI/Cloud parity scope unchanged. Read latest
PHASE28I_ELEVATION_PDF_DIMENSION_RCA_20261105.md and REVIEW_PACKET. Actual
20assertionRED ->20validPASS;first2FAIL18PASS included malformed authored
mutation PDFs,retained and NOT accepted as vector rejection evidence. Valid
mutations reopen unrepaired/preserve other pages. New observer requires native
source endpoints,actual viewport ratio,wall-registered PDF strokes/extensions/
closed3mm arrows,numeric trace/size/gap/centering and rendered paint. No
renderer/source/value changes. Full backend mypy246/Ruff PASS.
Normal actual product/new modules/CI145PASS353.30s,0error/skip;all4new PDF
ink checks/counts pass while real readiness/source errors remain blocking.
Real live A2download uses same oracle,explicit4view source/ink inventories;
whole module admitted to CAD lane and live harness included in source freeze.
This is LOCAL evidence,not hosted/live acceptance. No old native image rebinding.

Current full8partition execution/status is authoritative ONLY in
src/docs/outputs/PHASE28I_FULL_CAD_ELEVATION_INK_CHECKPOINT_20261105.md and its
fresh scratch output directory. Read it before deciding whether any process
is live;poll confirmed handle,never restart from a timeout or old RUNNING note.
During that full run do not edit included source/tests/AGENTS/CI/dependencies/
HEAD. Preserve old3334RED and all narrow-run evidence. Complete/disjoint
inventory,all setup/call/teardown events and source/dependency hashes required.
Eleven real source-gap sheets,complete floor source/unframed passage/source
variations/Ref detail/strict repeatability/API/Cloud remain independent OPEN
work;human edit/business correctness DEFERRED,not PASS. No commit/push/deploy
or Actions upload until applicable gates;full Goal is not reduced to PDF ink.



## Elevation Dimension Local Closure / Full Gates OPEN - 2026-11-05

Goal ACTIVE;all original exact-source/value/inventory/scale/readability and
per-sheet Ref80/native/API/exact-SHA CI/Cloud parity gates unchanged. Read
PHASE28I_ELEVATION_DIMENSION_RCA_20261105.md and new REVIEW_PACKET before edits.
Original106PASS now terminal;new integration6actual assertionRED ->32PASS.
Expanded configured normal generator/new modules/CI119PASS328.12s;related
cross-artifact/cold/cache20PASS103.25s. Counts overlap,not added or full suite.
Original malformed async-config/DSN runs retained;not engineering RED.
Actual owning viewport/source-view inventory/font preflight repaired. New
actual ZIP7aef1641...quality kept11real source-gap sheets;no dim/font errors
under then-current reader. Native first AARCH AUDIT stillFAILED6repairs:
source_ids strings676/1083bytes truncated to255. New actual2case RED precedes
repeated complete source_id encoding and independent ownership/byte checks.
Never relabel oldbf16/7aefas native PASS or patch their bytes. First font
session restored exact resource/file/registry;no new image/native gallery.

Actual floor PDF scope2RED1control exposed6auxiliary labels wrongly demanded
on plan pages AND3genuine plan numbers rounded to50mm (9680/12660/5660).
Root repair uses actual native view ownership;all global map/DXF rows remain
checked;auxiliary PDF labels explicitly NOT VERIFIED by floor-plan PDF.
Typed extraction errors name floor/file;missing plan labels remain blocking.
Renderer now converts persisted metres->mm without snapping/resizing source.
This is source consistency repair,not deferred business/document redesign.

Current combined regeneration/negative/traceability/CI146PASS337.26s,0error/
skip. ZIP4cb839e2...860393bytes;all4frozen model/calculation/source proofs
unchanged;quality only11real source-gap sheets. Native first failure retained.
Fresh repaired native44pages A9/E18/P15/S2terminal0;all8open/reopen AUDIT0/0.
Independent cold readback PASS44,0fontfallback,no drafting/scale/schedule/panel
errors;12font sessions released/file+registry unchanged. Receipt1dd6d52b...
Actual A401image viewed,new numeric bands readable;not Ref80acceptance.
Historical fe8d8e17test actual1RED now requires exact12failures (old8plus
4missing dimension views),expected3/actual0each. Same-source current positive
remains mandatory;whole2RCPmodules+facade62PASS237.36s,0error/skip.
A401actual viewport150;native5mbar33.326917mm vs33.333333expected,tolerance
0.05mm. No visible dimension/note overlap in viewed actual A401plot. Full
current CAD lane still requires new execution;old3334RED is not current PASS.
Independent new elevation PDF dimension vectors/source
variations/full current/API/Cloud/per-sheet Ref80 remain unproven. D2floor
source authorization/unframed passage/11source-gap sheets remain OPEN.
Human editing/business correctness DEFERRED,not PASS. No commit/push/deploy,
Actions upload or Cloud-gallery replacement. Older checkpoints are historical.



## Full CAD RED / Historical Fixture Compatibility - 2026-11-05

Goal ACTIVE;original source/value/inventory/exact-scale/readability/per-sheet
Ref80 gates unchanged. Full8partitions terminal:3334executed,3333PASS1FAIL,
10002setup/call/teardown events,0error/skip/xfail,complete/disjoint inventory
and frozen source/dependencies. Source d398cba3...,not a full current PASS.
Read PHASE28I_FULL_CAD_FACADE_CHECKPOINT_20261105.md and
PHASE28I_RCP_HISTORICAL_FACADE_EXPECTATION_RCA_20261105.md.
Sole failure uses historicalfe8d8e17ZIP with old missing facade geometry.
EXACT captured3dbcaed5source current normal generation already passed in
group5;all4model/source/calculation/standard proofs byte-identical to old ZIP.
Old ZIP/source/font/native negatives retained. Strengthened existing current
positive adds lineage/proof equality and independent RCP/power ink checks;
whole2modules1FAIL38PASS243.68s preserved old expectation RED before repair.
Only historical expectation then became exact8facade negative/count checks.
Whole2modules+facade+CI141PASS263.88s,0error/skip;Ruff PASS. Production/source
values unchanged in this compatibility repair. Counts overlap,not added.
Full CAD after these TEST changes still requires execution;do not relabel
3334RED or141relatedPASS as full current/API/CI/Cloud/Ref80 acceptance.

Actual A401new local native image and proof appended to vault report without
changing original379320-byte prefix. Read PHASE28I_A401_REFERENCE_FEATURE_AUDIT_20261105.md
for hash-bound Ref regions/four-face gaps:external dimensions,coordinated
source axes,material/detail tags and complete floor plates still OPEN.
Read PHASE28I_UNFRAMED_PASSAGE_APPLICABILITY_RCA_20261105.md U1-U7 before producer edits;
no invented frames or blanket profile=None exemption. D2source design
authorization still pending;never invent slab extents/holes or change quantities.
Actual same-source repeat remains strictFAIL:2named library timestamp vars
and4raw headers per DXF differ;no other alive entity tag change found in
this cohort. Diagnostic self-control caught ezdxf resetting TDCREATE on READ;
raw-header observer repaired,old error retained;no metadata waiver/Cloud claim.
Next batch:source-bound detail/applicability RED and repair,then full current
CAD/API/native/per-Ref proof and exact-SHA CI/Cloud Generate/open/download
parity.11auxiliary source gaps remain. Human CAD edit/business correctness
user-DEFERRED,not PASS. No commit/push/deploy/Actions upload or Cloud gallery
replacement. Existing detailed skill/graph/plan routing remains mandatory.


## D9 Source Visibility Local Repair / Full Regression Next - 2026-11-05

Goal ACTIVE;original exact scale/source/value/inventory/readability/Ref80 gates
unchanged. Read PHASE28I_FACADE_VISIBLE_SOURCE_RCA_20261105.md and its
REVIEW_PACKET. Actual5RED then expanded9RED4controls before repair. Producer
now clips source-depth visible wall/aperture/frame/glazing/tone regions;no
bbox fill,physical surface offsets,source position/size/quantity changes.
Independent reader uses source arrangement/ray cells,not producer masks.
Additional hidden/white/nonplot/transparent/viewport-freeze5RED18controls ->
complete new23case module+CI102PASS31.45s. Full mypy245/Ruff PASS.
Existing architecture scope73PASS101deselected373.01s,not full174case module.
Whole actual full producer plus strengthened PDF parity1PASS171.79s,no
error/skip. Four original calculation/standard/model/source proofs unchanged.
New ZIPe47f9572... actual AutoCAD44pages A9/E18/P15/S2AUDIT/save/reopen/plot;
cold independent scale/drafting/table PASS,0font fallback,A401actually viewed.
Not new API/Cloud generation. Native images remain bound to that exact ZIP,
not later repeated exports. Actual A2PDF four facade geometry checks PASS,
overall source/storey readiness FAIL retained. Full CAD quality stillFAIL11
auxiliary source-gap sheets. No Ref80/complete-source/Goal acceptance claim.

Next required whole-current CAD8partitions/max2workers with source/dependency
freeze and exact execution audit. Older3303full baseline6FAIL and3311
collection-only are historical,not execution of this expanded source.
D2complete floor plate/design authorization still pending;no bbox/BOQ guess.
Two source opening/stair_passage objects have no assembly profile;new warning
needs source-semantic applicability RCA/RED,not invented frames or blanket
exemption. Own facade dimension/grid/material/per-Ref detail and full current
CAD/API/native/exact-SHA CI/Cloud/live/parity remain OPEN. Human editing and
business correctness user-DEFERRED,not PASS. No commit/push/deploy/Actions upload.

## Current Full CAD RED / Cache Repair / D9 Facade RCA - 2026-11-05

Goal ACTIVE;original exact scale/source/value/inventory/readability/Ref80 gates
unchanged. Full current baseline3303tests:3297PASS6FAIL0ERROR0SKIP across all8
terminal partitions,9909events,disjoint/complete inventory,source/deps frozen.
Read FULL_CAD_ROOF_SOURCE_CHECKPOINT and FULL_CAD_ROOF_COMPATIBILITY_RCA20261105.
Five failures were legacy incomplete-roof expectation mismatches;one actual
virtual-dimension reader regression. All raw logs/receipts remain unchanged.
Actual8case cache RED precedes repair. Shared cache reader now reports named
blocking sheet/handle/dim_id failures without crashing or inventing numeral
ink;independent defpoint collisions remain. Power/RCP API helpers promote it.
Narrow9PASS37.44s;complete affected modules/CI1298PASS1878.90s,no error/skip,
overlapping counts,not added. Mypy245/Ruff PASS. Unchanged actual native44
cold reread PASS,0cache errors/0font fallback;not a new plot/API/Cloud export.
Read PHASE28I_DIMENSION_CACHE_REVIEW_PACKET_20261105.md.

D9inspected additional root:extremal-only250mm facade wall selection omits
recessed source walls;truth reader independently repeats the same assumption.
Actual A401/embeddedRefs viewed;opaque axis-aligned source diagnostic finds
SOUTH5/NORTH3/WEST2/EAST6omitted wall-face candidates. Not full HLR/Ref80.
Read PHASE28I_FACADE_VISIBLE_SOURCE_RCA_20261105.md before next edits.
Required:actual producer/independent-reader RED;source-defined depth/occlusion
and hosted-opening visibility;shared CAD/PDF repair with independent oracle;
setback/partial-hidden/coplanar/per-floor/scale tests;native four-face Ref proof.
No D9production repair or automatedRED yet;do not blame it solely on D2floor.
D2floor geometry/design authorization remains pending;no bbox/quantity guess.
Current expanded3311lane was COLLECTED ONLY,not fully executed after repair.
Full current CAD/API/native/Ref80/exact-SHA CI/Cloud/live/parity remain OPEN,
as do actual11auxiliary source gaps. Human editing/business review DEFERRED,
not PASS. No commit/push/deploy/Actions upload/gallery replacement.

## D2 Source Audit / D6B Roof Contract Work - 2026-11-05

Actual floor source has150mm thickness but no complete plate rings; exterior
centreline polygons are not closed. Room coverage/BOQ13room slabs are not a
complete floor plate. Do not borrow roof bbox,fill holes or change quantities.
D2 remains OPEN. Read PHASE28I_FLOOR_SOURCE_AND_ROOF_ELIGIBILITY_RCA_20261105.md.
D6B actual frozen gable has1ridge/0hips;old semantic criterion requires both.
Required sub-tasks:actual RED;hash/lineage-bound source edge eligibility;exact
per-plane ridge/hip/eave/verge inventory and geometric registration;reject
missing/extra/hidden/foreign/wrong edges or corrupt source;preserve all real
drainage/structure/source hard failures and80thresholds;whole CI module and
actual regenerated proof before acceptance. No proof editing or Ref80 waiver.
Local source-bound repair implemented after10FAIL8controls and viewport1RED.
Whole roof module19PASS18.94s;real full generator/roof/CI98PASS193.20s,
overlapping counts,not added. Full backend mypy245/Ruff PASS. Actual newly
generated ZIP1d239b96... keeps4calculation/model/source proofs byte-identical;
stored/current recomputed scorecards equal. Roof remainsFAIL and package
11auxiliary sheets remainFAIL for real source gaps,not waived by this repair.
Read PHASE28I_ROOF_SOURCE_ELIGIBILITY_REVIEW_PACKET_20261105.md. D2preliminary
floor design approval remains pending;no new boundary or quantity invented.
Next:whole current CAD8partitions/max2workers,source/dependency freeze and
strict audit. Old3186PASS and later collection-only receipts are not current
full execution. Exact-SHA CI/Cloud/live/native/Ref80/parity remain OPEN.
No push/deploy/Actions upload/gallery replacement. Goal ACTIVE.

## Current D3 Cold Native Font Repair - 2026-11-05

Goal ACTIVE;original scale/source/value/readability/Ref80/B1-B10 unchanged.
Actual44page observer reproduced8fallbacks twice before fix. Corrected unit
baseline5FAIL1PASS;first5FAIL included one test-ID authoring error,retained and
not counted as productRED. Native sanitary standalone/inspector/CI builder now
bind/verify exact canonical resources BEFORE metrics;no installed-host-font fix.
Final147relatedPASS184.09s;12supplemental unit mechanicsPASS;counts not summed.
Full backend mypy245/Ruff PASS. Cold reread of unchanged D8a073948d ZIP/native44
PASS with0fallbacks. Native values/ink/cap-height/numeric alignment unchanged;
only derived unframed allocation rectangles change. Not a new CAD/API/Cloud run.
First130PASS1FAIL retained: old fe8d8e17 font-positive package has7clipped
dimensions under D7reader. Preserve as exact2/1/2/2negative,new actual saved
replay plus exact29Oct input is current positive. No gate/expected-value waiver.
Read PHASE28I_COLD_NATIVE_FONT_RCA_20261105.md and its REVIEW_PACKET.
Whole cold module and CLI source-freeze owners admitted to CAD CI lane.
D3covered local paths repaired;full current lane/API/exact-SHA CI/Cloud/live/
parity still OPEN. D2polygon/D5Ref/D6Bsource/eligibility and quality11sheetFAIL
remain. No push/deploy/Actions upload/gallery replacement. Human editing and
business correctness user-DEFERRED,not PASS. Older checkpoints are historical.

## Current D7 Numeric Repair / D8 Cross-Space RED - 2026-11-05

Goal ACTIVE;all original exact-scale/source/value/readability/Ref80/B1-B10
requirements retained. D7 numeric clipping locally repaired,151relatedPASS;
2700/2800native glyphs complete. Read NUMERIC_CLIPPING_PRODUCER_REVIEW_PACKET.
D8 Paper N/Model grid C collision now locally repaired after8RED/4controls:
197broadPASS508.44s,then whole15case modulePASS73.60s including capacity/order/
idempotence controls. Counts overlap,not summed. Full backend mypy245/Ruff PASS.
New source ZIPa073948d...4calculation/model/source proofs byte-identical original.
AutoCAD44pages A9/E18/P15/S2 AUDIT/save/reopen/plot and scoped independent
scale/drafting/table PASS;actual E201-Z01/E202-Z01 viewed,N/Cintersection0mm2.
12font sessions released/file+registry unchanged;D3eightPython warnings remain.
Read PHASE28I_NORTH_CROSS_SPACE_REVIEW_PACKET_20261105.md and its RCA.
Whole new module admitted to CAD lane;not a complete current full-lane/API run.
Quality remains EXIT1/FAIL11auxiliary sheets. D2polygon source,D3font,D5per-Ref
detail,D6Bsource/eligibility/full CAD/API/native/exact-SHA CI/Cloud/live/parity
remain OPEN. No push/deploy/upload or latest-gallery replacement;new native
images are explicitly LOCAL frozen-source replay,not Cloud.
Human editing/business correctness user-DEFERRED,not PASS.
Older dated checkpoints below are historical,not current whole-goal PASS.

Latest D6A2026-11-04: actual source-zone stair/arrow/coordinate RCA repaired
locally after22RED/91controls and separate3rotationRED. Complete related
modules234PASS189.58s,no error/skip;earlier113overlaps. Full mypy245/Ruff PASS.
Actual source replay69d1bbda... truthPASS/input unchanged;4calculation/model/
source proofs byte-identical. Original ZIP current reader still rejects4real
oversized heads;new heads2.19317122mm at final scale. Quality remainsEXIT1:
aggregate11auxiliary sheets,NOT PASS. Actual native44pages AUDIT/save/reopen/
plot terminal0;scoped scale/drafting/table readerPASS is NOT full acceptance.
Actual visual D7 CONFIRMED: E201-Z02=2700/E202-Z02=2800 numeric glyphs lose
2.035238paper mm at viewport bottom in BOTH old/new output. A-DIMS crop
exemption masks this;RCA/RED/producer+reader repair required,no shrink/hide.
D3still8font warnings;12native sessions released/file+registry unchanged.
Read PHASE28I_STAIR_VISIBLE_DOMAIN_REVIEW_PACKET_20261104.md and updated
NATIVE_DETAIL_GAPS_RCA. D2-D5,D6B,D7/full current CAD/API/native/Ref80/B1-B10/
exact-SHA CI/Cloud/live/parity remain OPEN. No push/deploy/Actions upload or
latest-gallery replacement. Goal ACTIVE;human/business review DEFERRED.



Latest D12026-11-04: solar roof vocabulary fixed locally in renderer and
independent truth grammar after10actualRED/4positive controls. Related259PASS
446.88s,no errors/skips;intermediate13PASS/1test-familyFAIL retained. Actual old
API ZIP1e6a6071... preserved as negative;new actual source replayc5d01704...
truthPASS,input unchanged. Four calculation/model/source proofs byte-identical.
New native44 A9/E18/P15/S2AUDIT/save/reopen/plot and scoped scale/drafting/table
checks PASS;A401seams directly viewed. All12font sessions released/file+registry
unchanged. Not a new API/Cloud export or Ref80 closure. Mypy245/Ruff PASS.
Read PHASE28I_SOLAR_ROOF_REVIEW_PACKET_20261104.md and updated detail-gap RCA.
Add D6:cad_quality77FAIL on BOTH original/new ZIP,identical errors,no new-only
errors;preserve full JSON and investigate crop-aware stair/auxiliary contracts
with real RED,not blanket exemptions. Replay helper truthPASS is not quality
PASS. D2Floor/snapshot still lack polygon source;never replace with guessed
bbox. D3cold font8warnings,D5independent Ref coverage and D4full current
regression/API/native/hosted/Cloud/live remain OPEN. Earlier3186PASS is frozen
pre-D1,not current expanded-lane execution. No push/deploy/Actions upload or
latest-gallery replacement;original scope/scale/numbers/budgets preserved.
Goal ACTIVE;human editing/business review DEFERRED,not PASS.


Latest2026-11-04: actual frozen full CAD3186/3186PASS,8partitions/9558events,
no errors/skips/xfail,all source/dependencies unchanged. Sourcebb6d4cb3...,
dependenciesd47690c0...;strict/independent audits retained. Read
PHASE28I_FULL_CAD_NATIVE_CHECKPOINT_20261104.md. Genuine retained29Oct API ZIP
1e6a6071... replayed in AutoCAD:44pages A9/E18/P15/S2,clean AUDIT/save/reopen/
plot;independent drafting/physical-scale/native table cells PASS. Not new API
or Cloud. All12canonical font sessions released/file+registry unchanged;
Python reader8fallback warnings remain qualified,not suppressed.
Visual A401 is NOT Ref80: supported solar-ready material lacks drawing recipe;
exports._map_dxf_composition hardcodes empty floor footprint despite150mm slab
source. Add PHASE28I_NATIVE_DETAIL_GAPS_RCA_20261104.md D1-D5: actual RED before
repair,canonical material vocabulary and source-bound floor extents,cold font
consumer proof,independent Ref coverage (drafting99/95 is NOT Ref80).
No production fix for these roots yet. Full original source/Ref80/B1-B10,
all-scenario/exact-SHA hosted/native/Cloud/live/Local-Cloud parity stay OPEN;
R16/R17 lifecycle/browser wiring remains. Old60API is a different dependency
cohort,not merged with this full run. Post-run docs do not alter frozen proof.
No push/deploy/Actions upload/gallery replacement;human/business review DEFERRED.
Goal ACTIVE. Skill links/graphs refreshed;refresh again after final docs.

Latest auditor2026-10-30: read PHASE28I_CURRENT_AUDIT_RCA_20261030.md and
PHASE28I_CURRENT_AUDIT_REVIEW_PACKET_20261030.md. Actual18RED -> final187related
PASS; intervening186PASS/1timestampFAIL retained/qualified. Actual current
readers bound to one saved ZIP; ordinary audit CLI exits1 for genuine
qualityFAIL/missing roof source while truthPASS remains separate. Matrix all25
rows refreshed:13LOCAL_ONLY/5NEEDS_TEST_PROMOTION/6NEEDS_DATA/1visual;no livePASS.
Exact0.1percent physical-scale mutations now reject; no producer/native/scale/
value/budget waiver. Both full modules admitted to CAD CI;3186COLLECTED ONLY,
not full execution. Mypy245files/Ruff PASS. Current full CAD/native/exact-SHA
CI/Cloud/live/Ref80/B1-B10 and Local-Cloud parity OPEN. No deploy/upload or
vault gallery replacement. Previous3111CAD/60API retain original source scope.
Earlier checkpoints below remain historical; Goal ACTIVE.

Latest2026-10-30: read PHASE28I_TYPE_CLOSURE_REVIEW_PACKET_20261029.md and
PHASE28I_API_RCP_FONT_READER_RCA_20261029.md. Full backend mypy245files PASS,
including cold replay; full app Ruff PASS. Frozen pre-consumer CAD3111/3111
PASS with strict8partition/source/dependency audit. Actual PG/API baseline
56PASS4FAIL retained: obsolete Arial-only helper and missing cold font binding.
Actual same ZIP resources/styles proved canonical;13directRED before reader
repair,133relatedPASS after. Legacy references remain explicit NON_CURRENT.
Fresh complete real PG/API60/60PASS, exact4partition audit;12recorded owned
baseline/new projects independently absent. Source/scale/value/budgets unchanged.
Current CAD3126COLLECTED ONLY after15new controls; full current rerun pending.
Current native/exact-SHA hosted/CI/Cloud/live/Ref80/B1-B10 OPEN;2post-deploy
browser wiring guards still FAIL. Read POSTDEPLOY_REPORT_GATE_RCA and
QUALITY_AUDIT_QUALIFICATION_20261029: legacy25row static absence claims are
stale, not current capability proof. Skill links re-resolved; refresh canonical
graphs/RAG after final docs. Goal ACTIVE/no push/deploy/upload. Earlier46/70/etc
type counts below are historical. Human editing/business review DEFERRED.

Latest RCP/MEP2026-10-29: scoped11+13staticRED ->0/Ruff PASS. Architecture/
roof/RCP225PASS955.76s; real source/PG124PASS60.76s. CI missing5existing modules
added in full; expanded150PASS3FAIL retained, actual XLSX2RED then reader fix,
valid19circuit unit panel plus legacy-conflict negative. Expanded156PASS145.85s,
direct visible-cell reader4PASS18.66s(overlap). Legacy UNIT mocks disclosed.
Full backend46errors/22files/245checked still exit1. Read RCP/MEP type RCA and
review packet. Full CAD/API/native/exact-SHA CI/Cloud/live/Ref80/B1-B10 OPEN.
No source/scale/value/tolerance waiver, deployment or Actions upload; Goal ACTIVE.

Latest model/rendered2026-10-29: scoped22+11typeRED ->0/Ruff PASS. Actual model/
route153PASS112.26s; rendered/real ZIP/panel221PASS376.60s; source bounds51PASS,
direct SLD/landing6PASS. Final model-control/CI102PASS and rendered-control/CI
58PASS overlap controls, not full-suite proof. Direct-import guard exposed3
missing existing modules, all added with2new control modules. Full backend70
errors/27files exit1. Read model/rendered type RCA and combined review packet.
Plan now explicitly binds Local-Cloud content/scale/lineage and snapshot proof.
Full CAD/API/native/exact-SHA CI/Cloud/live/Ref80/B1-B10 OPEN/no deploy.

Latest Brief-source2026-10-29: brief-source-type RCA required. Scoped21RED ->0,
opening exact pair/null subtype typing clean; real PG/Brief/API87PASS62.12s.
CI selector-aware guard49PASS incl wrong-class negative; no mocked adapters
added. Full backend103errors/30files exit1. Null retained metadata preserved,
missing floor level rejected before replacement. Full CAD/native/exact-SHA CI/
Cloud/live/Ref80/B1-B10 OPEN; Goal ACTIVE/no deploy.

Latest CP-SAT2026-10-29: cpsat-type RCA required. Scoped14RED ->0 plus
protected helper typing clean; real source/PG/API119PASS59.57s, direct solver/
CI74PASS25.18s(overlap). Backend125errors/32files still exit1. CI hallway gap
and absent direct stair test repaired without budget/seed/constraint changes.
Original full CAD/native/exact-SHA CI/Cloud/live/Ref80/B1-B10 OPEN/no deploy.

Latest report-replay2026-10-29: report-replay RCA required. Current exact prompt
real Brief/Run/PG plus explicit original3P230/400V1PASS; input-only capture
0e64f437... retained separately. Old16Oct fixture unchanged: historical blocked
access/frontage negatives kept; no old-run migration/approval. Expanded layout
146PASS11.57s, replay/stair50PASS(overlap), CI45PASS. Last full type140errors/
35files still exit1; all full CAD/native/exact-SHA CI/Cloud/live/Ref80/B1-B10 OPEN.

Latest layout-engine2026-10-29: layout-engine-type RCA required. Scoped14RED
->0, AST local-rename equivalence verified; backend140errors/35files exit1.
Related133PASS/3FAIL/6ERROR retained: recorded private-room access and C-17
device inventory setup need RCA, not waived. Extra opening/room/CI85PASS.
All11missing direct layout test modules added to CAD lane, including RED suite.
Full CAD/API/native/exact-SHA CI/Cloud/live/Ref80/B1-B10 OPEN/no deploy.

Latest section/elevation2026-10-29: section-elevation-type RCA required.
Scoped17RED ->0; broader254PASS565.69s (legacy monkeypatch compatibility tests
included, not zero-mock whole acceptance); CI43PASS. Backend154errors/36files
still exit1. Full CAD/API/native/exact-SHA CI/Cloud/live/Ref80/B1-B10 OPEN.
No source/dimension/scale/font/tolerance or hatch recipe changes; no deploy.

Latest arch-geometry2026-10-29: arch-geometry-type RCA required. Scoped18RED
->0; real source7PASS; architecture/model/API249PASS (includes legacy
monkeypatch compatibility controls, not zero-mock whole acceptance); CI42PASS.
Backend173errors/37files still exit1. Direct source and real API passage modules
added to CAD/API lanes. Full CAD/native/exact-SHA CI/Cloud/live/Ref80/B1-B10 OPEN.

Latest protected-source2026-10-29: protected-source-type RCA required.
Scoped19typeRED ->0; entire real PG class28PASS22.44s; CI protocol40PASS.
All28real DB cases added to API lane, no mocked adapter classes included.
Backend191errors/38files still exit1, supersedes210below. Full CAD/API/native/
exact-SHA CI/Cloud/live/Ref80/B1-B10 OPEN; Goal ACTIVE/no deploy.

Latest stair-source2026-10-29: read PHASE28I_STAIR_SOURCE_TYPE_RCA_20261029.md.
Scoped19typeRED ->0; real source/geometry136PASS; direct source/CI48PASS.
Backend210errors/39files still exit1 (supersedes229 below). Nine direct source
tests added to CAD lane;2360collection is now historical, not full execution.
Original full CAD/API/native/exact-SHA CI/Cloud/live/Ref80/B1-B10 OPEN/no deploy.

Latest2026-10-29: PHASE28I_SANITARY_RAIL_TYPE_RCA_20261029.md required.
Sanitary rail scoped20typeRED ->0; actual ink/rail regression319PASS; direct
CI coverage/protocol38PASS. Backend229errors/40files still exit1, superseding
249 below. Full2360CAD/API/native/exact-SHA CI/Cloud/live/Ref80/B1-B10 OPEN.
No scale/source/value/clearance/budget waiver or deployment. Goal ACTIVE.

Current2026-10-29: read PHASE28I_DISCIPLINE_TYPE_RCA_20261029.md. Projector/
router scoped mypy0errors; whole backend249errors/41files remains exit1.
Expanded baseline852PASS/36FAIL retained; explicit backend pytest config and
fixture-contract repairs36PASS, surrounding83PASS (overlap), not full PASS.
CI lane2360COLLECTED ONLY; seven missing direct projector modules now included.
Full CAD/type/API/native/exact-SHA CI/Cloud/live/Ref80/B1-B10 OPEN. No deploy.
Older checkpoint counts below are historical. Goal ACTIVE.

Current2026-10-28: latest PHASE28I_CAD_TRUTH_TYPE_RCA_20261028.md mandatory.
Truth gate/stair reader scoped types exit0; backend287errors/42files still exit1.
Finite actual schedule4RED->5PASS, source-identified nonfinite rejection. Truth/
stair CI guardRED found6additional modules, all added. Expanded1051PASS/1FAIL
retained; obsolete overlap injection repaired using real glyph placement/readback
at4rotations, focused60PASS. Lane2081COLLECTED ONLY, not complete execution.
Full CAD/type/API/native/current-SHA CI/Cloud/live/Ref80/B1-B10 remain OPEN;
Goal ACTIVE/no deploy. Earlier1773/322/352 counts are historical snapshots.

Latest2026-10-28 truth-type checkpoint: PHASE28I_CAD_TRUTH_TYPE_RCA_20261028.md
is mandatory with route/font RCA. Pure source-bounds alias fix, scoped truth
65->35errors, whole backend322errors/43files still exit1. Truth contracts711PASS
68.48s, no error/skip; not full1773CAD/API/CI/Cloud/live/Ref80/B1-B10 approval.
Goal ACTIVE; no deploy or whole PASS. Earlier352/416 counts below are historical.

## F5 Route Type / Direct CI Coverage - 2026-10-28

Goal ACTIVE. Read PHASE28I_CAD_ROUTE_TYPE_RCA_20261028.md. Route scoped64type
errors fixed without suppression/policy/budget change; full mypy352errors/43files
still exits1. Explicit-isolated-DB routing/actual-ink/fixed-paper341PASS57.95s.
AST guardRED found6missing direct route test modules in CAD CI; all6added,
expanded modules+protocol129PASS29.89s (overlaps341). Expanded CAD lane1773
COLLECTED ONLY, not full execution. Last complete old1678lane1669PASS/9FAIL;
nine contract repairs targetedPASS but no new full PASS. Fresh1773/full type/
API/native/current-SHA CI/Cloud/live/Ref80/B1-B10 remain OPEN. No deploy/Goal PASS.

## F5 Full CAD Baseline / Contract Repair - 2026-10-28

Goal ACTIVE. Actual8local CAD partitions1678cases assigned once:1669PASS/9FAIL,
no collection errors;1215source/dependencies unchanged against freezefb3b457a.
Failures:4oldArial style expectations,2Arial/fixed4mm allocation interception
tests,3unmeasured legend band cases. RCA documented before test-only repairs.
Targeted9PASS4.82s after replacing interceptions with actual render/readback/
ink/orthogonal-leader checks, exact canonical styles and undersized-band negatives.
No production threshold/geometry change. Fresh full suite NOT rerun; do not
claim full PASS from targeted9. Local full mypy416errors/44files exits1, not
current hosted evidence. Read latest canonical-font RCA. Full CI/API/Cloud/live,
Ref80/B1-B10 remain OPEN. No deploy or Goal completion.

## Canonical Font F4 Native DWS Local Checkpoint - 2026-10-28

Goal ACTIVE. Latest canonical-font RCA F4 section supersedes historical pending
DWS/native statements below. Actual shipped DWS now native-generated canonical
registry after clean1FAIL/13PASS delivery RED ->14PASS. Actual AutoCAD readback
1150values PASS; usage7styles/36embedded glyph outlines + physical paper
positions/heights PASS; exact font sessions released/file+registry unchanged.
Old native DWS retained as real negative control. Latest full local replay42
sheets passed native drafting/scale/tables; not API/Cloud/whole Ref80 approval.
Earlier991suite predates pitch/DWS fixes; rerun required. Current-SHA full CI,
API/Cloud/live/Ref80/B1-B10 and reader warning investigation OPEN. No deploy or
Goal completion. Never substitute local diagnostics for latest deployed gallery.
Related93PASS147.03s and actual generation/shard protocol35PASS154.43s; generated
ZIPc9c98269 delivers verified DWS and preserves four original calculation/model
proofs exactly. Counts are scoped, not a full-suite or API/Cloud PASS.

## Canonical Font F3 Local Adoption - 2026-10-28

Goal ACTIVE. Latest canonical-font RCA F3 section and font policy override
older F1/F2 checkpoints. Unreleased local defaults now Sarabun, notArial;
contract/2 delivers font/license/profile and truth/rendered readers preflight
actual binding. Real note/legend/fresh-reader/missing-font REDs retained.
Capture37PASS198.41s/1203inputs unchanged;711contract/8actual CAD-XLSX PASS,
counts overlap. New real local-source ZIPfe8d8e17 retained beside old archives;
four source/calculation JSON proofs exactly equal. Not new API/native/Cloud.
Final affected and current-SHA hosted pending. Native DWS remains old binary;
F4 bounded canonical resource/native face/glyph/cleanup and DWS synchronization
mandatory. F5-F6/API/full CI/type/browser/Ref80/B1-B10/live OPEN. No deploy or
whole-Goal PASS. Do not relabel old Arial fixture, waive font/scale/clearance,
or replace latest deployed gallery with local diagnostic images.

## Canonical Font F2 Reader - 2026-10-28

Goal ACTIVE. Canonical-font RCA/policy mandatory. F1acfe67f hosted40645957371
actual profile21PASS; legacy Arial diagnostic/whole canary FAIL, no deploy.
F2 real reader/profile/protocol85PASS12.73s/1202inputs unchanged, RED-first;
reader verifies actual ZIP/font/license/profile/all used editable text styles.
Appending valid assets to real legacy ZIP cannot fake canonical adoption.
Reader is not yet wired/default migration NOT_FIXED. Next F3 coherent all-CAD
styles/measurements/assets/native DWS registry, F4 native bounded exact-face
session, F5-F6 full source/API/CI/Cloud/live. No scope/scale/value waiver.

## Canonical Font F1 Foundation - 2026-10-27

Goal ACTIVE. Read src/docs/outputs/PHASE28I_CANONICAL_CAD_FONT_RCA_20261027.md
and src/docs/policies/CAD_FONT_PROFILE_POLICY.md. New opt-in exact licensed
Sarabun profile is NOT default CAD activation. Local54targeted/233related/
18actual source replay PASS (counts overlap);1200inputs verified unchanged.
Hosted F1 pending. DefaultArial Cloud failure remains NOT_FIXED; F2-F6 package/
readback/default/native/full regression and exact-SHA CI/Cloud/live mandatory.
No proprietaryArial copy, fallback spoofing, threshold/font-size/scale waiver.
RequiredCI/type/browser/Ref80/B1-B10 OPEN; no deployment or Goal completion.

## Hosted b0dcad2 CAD Font RED - 2026-10-27

Goal ACTIVE. Read PHASE28I_RCP_DETAIL_COVERAGE_RCA_20261027.md. Real hosted
run40496793456 onb0dcad2773ff898789ffccb3455e66f1827ea728:1596CADPASS/1FAIL
across8shards, independent strict5real API cases PASS. Whole auditor correctly
FAILs group2. New frozen full-package truth replay exposes E201 power leader
glyph landing on Linux; same actual ZIP localWindows/native PASS. RCP-specific
checks pass. Exact resolved-font/cache cause NOT yet proven; no gate/clearance
waiver. Installed-DejaVu diagnostic produces different failures, not exact RED.
NEXT run bounded hosted cad-font diagnostic, inspect real face/bounds/landing
before any production fix, RED-first then all related local/native/hosted tests.
RequiredCI40496791720 FAIL426mypy/46files; backend/integration/semantic cancelled,
not PASS. Backend golden204PASS/2browser-wiringFAIL, CD skipped. No deploy.
New diagnostic commit changes workflow/read-only helper/docs only, not engine.

Exact diagnostic150d334/run40499339474 captured host profile: Ubuntu resolves
requestedArial.ttf toDejaVuSansCondensed.ttf. Centered SW-C-01-5 reference on
E201-Z01 shrinks; same landing is2.535510mm from glyph (>2mm). NativeArialMT
passes. Root is an unpinned host-dependent CAD font contract, not missing
electrical values/devices. Production NOT_FIXED. NEXT inspect bundled licensed
fonts, freeze exact generator/reader/native profile, RED-first font preflight/
real glyph/bank/leader checks and full hosted regression. No fallback spoofing,
proprietary-font copying, threshold waiver or text explosion.

## Current RCP Coverage / Native Analytic Checkpoint - 2026-10-27

Goal ACTIVE. Read `src/docs/outputs/PHASE28I_RCP_DETAIL_COVERAGE_RCA_20261027.md`.
Actual roomless stair lighting caused E101 room-only catalog export failure.
Dense affected floors now use a linked overview and exact1:50 enlarged full-floor
detail (smallest fitting standard A3/A2/A1/A0), no fabricated room ownership or
device/value changes. Dedicated view-role layers prevent real WCS overprinting.
Actual API Generate/download PASS; related773PASS with real isolated PostgreSQL.
Retained bad ZIP and real missing/duplicate/foreign scope controls still FAIL.
Fresh local AutoCAD A9/E18/P13/S2,42sheets generic inspection PASS; stricter RCP
reader exposed cubic-length phase error at an exact linetype-cycle boundary.
Analytic source-circle length/projection repairs it: SAME native32arc legs PASS
at original.05mm tolerance. No fitted ink or weakened checks. Hosted API lane
now includes actual semantic stair-owned source, beyond original four scenarios.
Current changes still require exact-SHA hosted/full CI/live; no production deploy,
full Ref80/B1-B10/Goal remain OPEN. Human edit/business correctness DEFERRED.

Follow-up: final combined881PASS392.91s,1194inputs unchanged. Actual downloaded
API/native41 (A9/E17/P13/S2) separately exposed P212 crop-in-dash-gap endpoint
assumption. Real RED before shared dash reader repair; compare source-visible
INK endpoints, retain true geometric/crop bounds and original.05mm tolerance.
SAME API/native bytes now41genericPASS and32RCPcontrol/font/namePASS. Previous
FAIL report retained; actual missing-stroke/wrong-source controls required.
This shared-reader follow-up needs final targeted/current-SHA hosted checks.

Final affected native/source/corruption/hash-seed/protocol192PASS273.78s;
1196inputs unchanged through run (agent/state updated after). Local API/native
41generic and32RCP PASS; full repository/full CI/cloud/live still OPEN. New and
old native tests plus semantic API source included in eight-shard hosted lane.

## Current Native Axis Closure / Wider Semantic CAD RED - 2026-10-27

Goal ACTIVE. Read `src/docs/outputs/PHASE28I_NATIVE_CROP_AXIS_RCA_20261027.md`.
Local142tests PASS; fresh actual AutoCAD regression replay A8/E12/P10 and
independent30-sheet drafting/scale/schedule/panel inspection PASS. Source-based
grid metrology supplements, never waives, original real wall endpoint checks;
wrong/missing/duplicate walls and mutated native PDF/source ink still FAIL.
1186 source files/dependencies unchanged through local verification. Not cloud,
API, full Ref80 or full Goal acceptance. Hosted239c520:1389CAD/4API PASS;
overall golden204PASS/2missing-live-gateFAIL. RequiredCI40418588155 FAIL,
semantic56FAIL1427PASS7SKIP includes E101 RCP detail coverage export failure.
NEXT exact real semantic/API source RCA/RED, then generic coverage/paper fix;
run new native metrology on hosted. No deploy; B1-B10/Ref80/full CI/live OPEN.

## Current Hosted / Native CAD Checkpoint - 2026-10-27

Goal ACTIVE. Read `src/docs/outputs/PHASE28I_HOSTED_864A96E_CI_RCA_20261027.md`.
Hosted SHA 1377e7d: CAD 1386/1386 and four isolated API cases PASS; frontend
canary PASS; backend golden 204 PASS/2 FAIL for omitted report/PDF live gates.
Required CI FAIL (442 mypy errors and two formatting errors); cancelled jobs
are not PASS. No production deploy. Frozen regression-source A2 wet room now
generates at 1:25; local P-201 measured font pitch and E-201-Z02 north-marker
reservation pass focused output tests, 291 sanitary rail tests PASS. Earlier
AutoCAD replay A8/E12/P10 opened/plotted, but independent native review FAIL
on E-201-Z02 grid/scale constraints and P-211 scale constraints. P-201 no
longer fails after its own fix. A later grid/north local fix removes all 30
native drafting errors, but native scale FAIL remains for E-201-Z02 and P-211;
latest changes need hosted verification. Full Ref80, bathroom B1-B10,
exact-SHA CI/cloud/live remain OPEN;
human CAD editing and business engineering/price review DEFERRED, not PASS.

## Current Crop Metadata Closure / Frozen Native39 / API Runtime OPEN - 2026-10-27

Goal ACTIVE;full original Ref80/exact-scale/value/bathroom B1-B10 retained.
Read PHASE28I_WET_DIMENSION_CROP_RCA_20261026.md and
PHASE28I_E201_ROUTING_THROUGHPUT_RCA_20261027.md in src/docs/outputs.
P702 real producer1RED exposed stale crop metadata after viewport recentering.
Renderer now emits actual frame bounds and retains original source bounds;
no truth/rendered gate exemption,source/geometry/value/scale change.
Final18targetedPASS27.30s;related729PASS57.47s,0error/skip;counts overlap.
Same immutable source full regeneration truthPASS;wet P701/P702 critical0,
four owned dimensions at1:25. ZIP
ab0aa9f35f164dc94f77e3e0a06c67d83fbbe9e177073bfaf394981895cc5aee.
Fresh frozen-source native39 A8/E21/P8/S2 PASS physical scale/drafting/tables;
RCP26arc legsPASS;P702 image inspected;12font sessions released/file+registry unchanged.
1176inputs unchanged through replay/tests/native/readers;freeze
dfd209e9185a6e7867e1d33d5b63eac936b35d4dd37f20a1c03806da4cac8242.
This is FROZEN REGENERATION,not new API/Cloud. Last real API/serial64s FAILs
remain;later same-source capture run succeeded and captured NO exception.
No router optimization or stable-throughput PASS. Old failing ZIP/native
kept separately;no latest-gallery replacement with diagnostic images.
8hosted-shard lane implemented;local protocol33PASS and actual14CAD smoke
cases across8groupsPASS. Full1366CAD/4API collection partition complete,
NOT full execution. Actual collect-only receipts rejected as execution.
Actionlint/Ruff pass;1181inputs unchanged through runtime/collection checks.
Read PHASE28I_CAD_SHARD_REVIEW_20261027.md. Current-SHA hosted run OPEN.
NEXT review/commit coherent runtime/tests/fixtures/harness before push/dispatch;
no blanket stage of inherited dirty tree,no old299a94b relabeled latest.
After-exception request capture helper ready;no tracing/budget increase.
Full API/regression/old-run hashes/rotations/Ref80/B1-B10/exact-SHA CI/Cloud/live
OPEN. No new source push/deploy. Human CAD edit/business correctness DEFERRED.

## Previous E201-Z01 Admission / Frozen Export Checkpoint - 2026-10-26

Goal ACTIVE,full original Ref80/exact-scale/value/bathroom B1-B10 retained.
Read PHASE28I_E201Z01_RAIL_ADMISSION_RCA_20261026.md and sanitary sweep RCA.
Exact actual E201-Z01 1:50 allocation captured:25labels/27fixed text boxes.
Greedy admission missed feasible allocation. Bounded deterministic seed-side
fallback keeps original costs/geometry/text/guards;2real capture RED ->2PASS.
Broad1305tests:1292PASS13FAIL812.90s;NOT green. Named old12FAIL comparison:
11common,old rotated-RCP no longer fails,2new names (dimension prohibition and
house matrix leader metric). No causal/regression waiver. Dimension/media
test conflicts with approved B2/A2 contract;strengthened per-sheet owner/value/
media/scale checks now targeted1PASS22.60s. Full suite not rerun afterwards.
Exact failed API source now LOCAL frozen replay full ZIP/truthPASS/source
unchanged;ZIPf2cda3e5dce1cd2a1bcbdb37460480d902e8cfb44d5fd579ac1a0df9ab7fca3c.
1163inputs unchanged;freeze d3a792f9bdcf052d88364e9fd9884d1362bc74a3c7e654b1df41f98168bf1b46.
Independent ZIP source sweep42pairs/0conflicts and8owned detail dimensionsPASS.
This is NOT new API/download/native/Cloud proof. Actual API repeat,current
native/all remaining failures/old-run hash compatibility/S5protected mutations/
full Ref80/bathroom B1-B10/CI/exact-SHA Cloud/live remain OPEN.
No deploy/upload or scope reduction. Human edit/business correctness DEFERRED.

## Previous Sanitary Placement / Electrical API Rail FAIL - 2026-10-26

Goal ACTIVE,full original Ref80/exact-scale/value/bathroom B1-B10 unchanged.
Read PHASE28I_SANITARY_DOOR_SWEEP_RCA_20261026.md latest terminal checkpoint.
Calculator now owns preliminary positions using frozen door/room/profile
policy,OR-Tools/Shapely;no fixture resize or CAD-only shift. Actual2source
positive tests pass,including unchanged500x700WC/no old door-sector collision.
Shared profile moved to services/sanitary_fixture_profile.py to avoid renderer
import cycle. OR-Tools9.12 affine Abs defect independently diagnosed and
avoided via explicit zero-offset delta;no library patch or budget increase.
Related112PASS17.25s;CAD-related856PASS49.12s. Not complete S2-S6 acceptance.
Actual API after local PG port repair:1FAIL58.52s,Generate400 E400001.
Failing sourceID72c84867-e63c-5e0d-b058-ad5a95521cc1 is a RECEPTACLE,
not sanitary fixture;shared rail reports no collision-free callout position.
Do not infer causality/regression from WC placement until exact-source RCA.
1161inputs verified unchanged;freeze536c50bfa79e65d2e7f420e761fd0c4b0d62303dd53e2e61d53c6ccdaa19bd5c.
Download/current native/scale/live NOT EXECUTED. Previous2DB connection errors
are infrastructure errors,not product RED. All raw logs and actual source kept.
No deploy/upload/remote DB changes. S5geometry mutations/protected sources,
actual sweep/export/native and old-run hash compatibility remain OPEN.
Human CAD edit/business correctness DEFERRED,not PASS. Self-review only.

## Previous Sanitary Spatial Failure - 2026-10-26

Goal ACTIVE,full original scope/bathroom B1-B10 unchanged.
Read PHASE28I_SANITARY_DOOR_SWEEP_RCA_20261026.md S1-S6 and dimension RCA.
Actual native P703 door/WC interference confirmed in source:42pairs,1FAIL;
actual contour overlap55666.07mm2,not only bounding-box overlap.
Root:room-relative fallback fixture anchors persist without frozen door/swing
spatial input. Repair upstream source placement,not CAD-only symbol movement.
Require frozen spatial contract,deterministic preliminary packing,locked-source
preservation,recalculated routes/hashes/persistence and actual API/native proof.
S1 geometry basis now frozen as sanitary_spatial_source/1 with actual owners,
metre coordinates and independent deep copies;5real snapshot RED then final
local110PASS5.54s. Profile/policy and planner consumption still OPEN;collision
NOT_FIXED. Newly reconstructed basis hashes change;old-run compatibility and
fresh API/native/Cloud must be checked,not inferred from previous results.
No source shift/size reduction/hidden fixture to fake acceptance. NOT_FIXED.
Dimension ownership/1:25style repaired;local replay truthPASS/native44generic
PASS but P702 upside-down3000 exposed orientation gap. Orientation unit RED
then7PASS and related790PASS43.91s;new native verification still OPEN.
Prior API6/native screenshots predate orientation fix;do not relabel as current.
Full Ref80/exact-scale/value/CI/Cloud/live and other original gaps remain OPEN.
No deploy/upload. Human CAD edit/business correctness DEFERRED,not PASS.

## Previous Wet-Room Detail Dimensions - 2026-10-25

Goal ACTIVE,full original scope and bathroom B1-B10 unchanged.
Read PHASE28I_WET_ROOM_DIMENSION_RCA_20261025.md.
Actual API source audit:4wet-room detail sheets omitted both room dimensions
because overview A-DIMS suppression also affected detail selection.
Real DXF2RED ->2PASS;restore original owned dim_id/entities only,no overview
change. Actual four-room selection nowPASS;related785PASS35.93s.
Fresh full frozen-source regeneration now being checked;selection PASS is NOT
delivered/native dimension acceptance. Crops/text/native/source-map still open.
Prior API6/native44 are historical before this renderer change,not current proof.
No deploy or scope reduction. Full Ref80/exact-scale/value/CI/Cloud remain open.

## Previous Protected Incoming Aperture / API6 - 2026-10-25

Goal ACTIVE;full original scope and bathroom B1-B10 unchanged.
Confirmed root:incoming shared doors were omitted from protected-room source
constraints and opening refresh. Real incoming-door RED preceded repair.
Preserve actual world aperture span/identity/metadata;rebase only local host
offset. No neighbor lock,scale/font/value waiver or negative-test shortcut.
Focused13PASS;affected1775PASS223.53s,0errors/skips.
Fresh actual API/DB/Generate/Download6PASS472.68s,exit0;1155runtime inputs
verified unchanged. Evidence:scratch/protected-incoming-six-api-20261025.log/xml;
freeze cf75b1e8bdff8968f417bc705760142beeabe4e004e8526060ff37f1cfa90068.
Read PHASE28I_PROTECTED_WALL_VARIANT_RCA_20261025.md and
PHASE28I_PROTECTED_INCOMING_APERTURE_REVIEW_20261025.md.
Prior native38 predates this source repair,not current native/Cloud proof.
Incoming invalid-source mutations,current native-all,Ref80,bathroom B1-B10,
finish-grid/capacity/calculator/mapper/CI/exact-SHA Cloud/live remain OPEN.
No push/deploy/upload. Human edit/business correctness DEFERRED,not PASS.

## Previous Parallel Root Fix And Native38 - 2026-10-25

Goal ACTIVE,full original plus bathroom B1-B10. Read
PHASE28I_E201_FRESH_API_BUDGET_RCA_20261025.md,
PHASE28I_SANITARY_REPORT_INK_RCA_20261025.md and
PHASE28I_LINEAGE_PARALLEL_INK_REVIEW_20261025.md.
R1 extent root:graphic provenance POINT and stale north;named normal-code
XRECORD/final-ink north fix. Retained report glyph overlap and primary BW pipe
distinction repaired. Parallel root:dynamic leaders were solid rectangles,
sealing source anchors although perpendicular crossings approved. New separate
parallel-only constraints keep fixed ink/strict defaults/all final guards/caps.
Real minimal4RED2PASS and actual13request RED -> PASS;expanded38controlsPASS.
Final affected1765PASS1FAIL272.26s,0errors/skips,1155inputs verified unchanged.
Remaining FAIL is protected-wall Brief rematerialization,not sanitary routing.
Next MUST isolate explicit initial left/right,actual protected source/structured
error;no lock/source/clarification waiver and no random retry counted as repair.
Exact failed onefloor source now full local ZIP/truthPASS0eed225bf1665358c0693c5c814dc92cc627eb6dca6d5b11ec2652b82f9205b7.
Native same ZIP38primary pages A8/E21/P7/S2 AUDIT0/0;scale/drafting/schedules
PASS,RCP26arc legsPASS. Genuine local export ID,NOT fresh API/Cloud proof.
Legacy1floor native metadata readbackPASS1record;legacy plot OPEN:canonical-ID
harness rejects old layout names. Earlier real6API4PASS2FAIL remains historical.
New Obsidian38image gallery explicitly FROZEN_SOURCE_REPLAY;old comments kept.
Bathroom32component register planning ONLY,B1-B10 not delivered. Full Ref80/
source/value/exact-scale/finish-grid/capacity/calculator/mapper/all native/full
API/CI/exact-SHA Cloud/live remain OPEN. No deploy/upload/remote DB changes;
human CAD editing/business correctness DEFERRED,not PASS. No external reviewers.

## Previous Sanitary Crop Label Ownership - 2026-10-25

Goal ACTIVE,full original plus bathroom B1-B10. Read
PHASE28I_SANITARY_CROP_LABEL_RCA_20261025.md. V1 root confirmed on actual old
source:raw fixture text selected by its own bounds despite owner outside crop.
General complete-fixture ownership fix,RED4FAIL2PASS then related1026PASS73.92s.
Exact old frozen source regenerated truthPASS,composition unchanged,fixture13/
route40 retained;shower/FD still on P201/P211/P702. Fixed ZIP7d3a7ca0519d02ad276a5d4d388c87b6a6c8b3d33866cd6e29b51598e93c428f.
Native same replay44primary pages AUDIT0/0,scale/drafting/schedulesPASS,RCP21
arc legsPASS;1151inputs verified unchanged after native. This is FROZEN SOURCE
REPLAY,NOT a new API/Cloud export. Obsidian P212 before/after note has exact
actual native images. Prior latest API gallery predates this fix;do not relabel.
V1 observed cohort repaired,not universal rotated/crop acceptance. Next add
rotated/source-presentation controls and fresh full API/regression before deploy.
Full Ref80/exact-scale/value/bathroom B1-B10/finish-grid/capacity/calculator/
mapper/extra2legacy native/all native/CI/exact-SHA Cloud/live remain OPEN.
No deploy/upload/remote DB changes. Human edit/business correctness DEFERRED.

## Previous Serialized Finish Truth / Actual Native Checkpoint - 2026-10-25

Goal ACTIVE,full original plus bathroom B1-B10. New reader-owned delivered-DXF
finish schedule gate:real9RED then9PASS;combined CAD truth/source754PASS66.44s.
One stale A3 expectation corrected to previously approved linked A2/1:100,
with stricter exact scale/allowed-scales assertions;production paper unchanged.
Fresh actual expanded2floor4bed3bath API1PASS145.20s,including downloaded bytes
matching persisted DB/source,Canvas,power/RCP/truth. NOT all6API cases rerun.
Same ZIP45f9c1eeff36a83d0d438ad84ebf8553f294dadfe64a4117fd74c0a3a87d706d
native4primary files44pages AUDIT0/0/open-save-reopen-plot;generic scale/text/
panel/sanitary schedulesPASS,RCP21arc legsPASS. Extra2legacy DXFs not native.
1150inputs verified unchanged after API/native before status docs;see freeze
ceiling-finish-expanded-api-runtime-freeze-20261025.json. New verified44image
vault gallery and Latest link;old comments retained. Current actual project
has no finish source,so this does not certify real supplied-finish native ink.
Previous934PASS predates new serialized gate;full affected rerun still required.
Read latest legacy fixture RCA/review packet. Grid mutation/cropped source/P212,
calculator3FAIL6ERROR/prior mapper12FAIL/bathroom B1-B10/Ref80/full native-all/
exact-scale-value/CI/exact-SHA Cloud/live OPEN. No deploy/upload/remote DB change.
Human edit/business correctness DEFERRED,not PASS. Self-review only.


## Current Finish Source And PDF Conflict Checkpoint - 2026-10-25

Goal ACTIVE,full original scope plus bathroom B1-B10. Supersedes historical
779PASS2FAIL status below. Explicit frozen architecture.ceiling_finishes now
feeds shared CAD/PDF source validation,clipped grids and readable schedules;
missing data remains a named gap,no inferred finish or approval. PDF duplicate
Room finish override reproduced3FAIL,then root merge guard;focused58PASS.
Fresh affected32module934cases934PASS179.07s,exit0,0errors/skips.1150source/
dependency inputs verified unchanged;receipt ceiling-finish-pdf-conflict-final-
related-regression-20261025.log/xml and matching runtime-freeze JSON in scratch.
Read PHASE28I_LEGACY_TRACE_FIXTURE_RCA_20261025.md F7/latest checkpoint.
Production changed:prior actual6API/native44 are historical,NOT proof of this
revision. Two interrupted DB-unavailable/recovering runs are not passes.
Calculator3FAIL6ERROR/prior mapper12FAIL/V1P212/full Ref80/exact-scale/value/
new bathroom B1-B10/native-all/CI/exact-SHA Cloud/live remain OPEN. Next prove
serialized finish tamper detection and actual new native/API outputs;do not
substitute local934PASS for those gates. No deployment/upload/remote DB changes.
Human CAD edit/business correctness DEFERRED,not PASS. Self-review only.


## Current Legacy Trace / RCP Finish Dependency - 2026-10-25

Goal ACTIVE,full original plus bathroom B1-B10. Read current
PHASE28I_LEGACY_TRACE_FIXTURE_RCA_20261025.md F1-F7 and review packet.
Declared unit adapters repaired;independent8PASS/real generator3PASS/RuffPASS.
Fresh28module781cases779PASS2FAIL146.01s,0errors/skips. Original36Room-ID
blockers traversed;34pass,2positive B oracle tests now reveal unconditional
legacy RCP ceiling-finish needs_data. No production guard/source/status waiver.
Next F7:authoritative per-Room finish source contract/shared consumers with RED,
absent/invalid sources remain explicit gaps,never invent finish/grid values.
Runtime1148named inputs unchanged during test. Production bytes unchanged;
prior actual6API/native44 proof remains historical same-engine,not newly rerun.
Calculators3FAIL6ERROR/prior mapper12FAIL/V1/P212/new bathroom B1-B10/full Ref80/
value/scale/native-all/exact-SHA CI/Cloud/live OPEN. No push/deploy/upload.
Human edit/business correctness DEFERRED. New bathroom detail/3D still PLANNED.

## Current Shared Frame / Actual Expanded Export - 2026-10-25

Goal ACTIVE,full original+new bathroom B1-B10 scope. Read
src/docs/outputs/PHASE28I_STAIR_VISUAL_FRAME_RCA_20261025.md and review packet.
Source-owned stair visual frame shared by PDF/DXF,room/dimension geometry and
ink-fit guard unchanged.11focusedPASS5.23s;fresh actual6API PASS784.79s including
protected4bed3bath expanded source/Generate/Download/DB bytes/Canvas/truth.
Native expanded primary4files44pages AUDIT0/0/plot,generic scale/text/schedules
PASS,RCP21arc legsPASS. New44image Obsidian gallery/old comments preserved.
Extra2legacy floor DXFs not separately native-plotted;no full Ref80/Cloud PASS.
Broader773cases737PASS36FAIL221.87s:all36stop at RCP_ROOM_ID_CONFLICT because
unchanged old factories omit room IDs. Guard unchanged before outline/frame.
Read PHASE28I_LEGACY_TRACE_FIXTURE_RCA_20261025.md F1-F6 before fixture repair;
no guard removal/skips/fake IDs/unsupported hosts. Current calculators603PASS
3FAIL6ERROR16.94s still RED(private-transit frozen source and placement adapter).
Long traces retained. Prior mapper12FAIL unrerun.14owned API cohorts read-only
cleanup all projects/runs/specs/floors/rooms0. Runtime1146inputs verified unchanged
before final status docs. Full regression/Ref80/value/scale/CI/exact-SHA Cloud/
live OPEN,no push/deploy/Actions upload/product RAG mutation. Human edit/business
correctness DEFERRED. Bathroom ref expansion PLANNED,not implemented. Self-review.

## Current Sanitary Reference Expansion - 2026-10-25

Goal ACTIVE,full scope. New user-authorized bathroom CAD detail +source-bound
3D presentation/table contract:B1-B10 in
src/docs/outputs/PHASE28I_BATHROOM_REFERENCE_DETAIL_ADDENDUM_20261025.md.
Two exact user images pinned under src/docs/references/phase28i-sanitary-20261025/.
PLANNED,not implemented/accepted;5logical CAD groups preserve existing P IDs.
No Ref dimensions/quantities/prices or unmodeled accessories imported as truth.
Bathroom3D authorization is narrow,not general deferred3D/LOD350 activation.
Current repair:owned-ring30controls +sanitary20controls50PASS9.19s. Exact
pre-outline router SHA reproduces WC/shower failure,not a new ring regression.
After sanitary landing recipe,original actual frozen source full export/truth
PASS147.797s,not a persisted API download/native/Cloud PASS. Fresh API RED23.45s
earlier at legacy paired floor-plan frame:actual stair outside room-only bounds.
Read PHASE28I_SANITARY_LANDING_RCA_20261025.md and
PHASE28I_STAIR_VISUAL_FRAME_RCA_20261025.md. New framing tests2FAIL1PASS5.49s;
no framing production fix yet. Prior six API5PASS1FAIL predates sanitary repair.
Full regression/native/Ref80/exact scale/value/CI/Cloud/live OPEN. No deploy.
Human edit/business correctness DEFERRED;new presentation/table work authorized.
Self-review only,no font Registry repair repeat or unrelated worktree revert.

## Current Hallway Source / Overview Checkpoint - 2026-10-25

Goal ACTIVE,full scope. Human authorizes disclosed UNOWNED draft hallway
length design for expanded NEW Briefs,not locked/explicit geometry changes.
Read src/docs/outputs/PHASE28I_HALLWAY_SOURCE_DESIGN_RCA_20261024.md and packet.
Bounded centimeter-domain source design in final existing profile slot,exact
spec-bound replay,unchanged source locks/stair/scale/budgets. Actual RED found
door fit using a distant reserved span past real contact;clipped usable gap
now fixes actual left/right replay. Final related664PASS102.94s,0errors/skips.
UP/DN actual landing-contained ink avoidance +linked A2/1:100 overviews,
unchanged1:50 details. E201 static UP blocker traversed,but actual NEW API
still FAIL98.04s at E202-Z02:leader from own ring edge turns through own ring.
Router request/candidate/search needs outward-departure ownership constraint;
do NOT remove post-route guard or change physical points/clearances/budgets.
Original6API5PASS1FAIL424.34s is PRE presentation repair,not current full PASS.
Final1140named source/test/dependency inventory d12f1cbe6dea2b02f9f1a7bfe9498a1fa8b9d2180344e62b8f454210e829900f
verified unchanged after execution,before status docs. Current calculator
9.20s603PASS3FAIL6ERROR before door repair;prior mapper12FAIL still open/unrerun.
No new native/download/gallery because new package fails. Preserve old comments/
images as historical. Full Ref80/value/scale/whole-regression/exact-SHA actual
CI/Cloud/live OPEN,no push/deploy/Actions upload/remote DB/product RAG mutation.
Human edit/business correctness DEFERRED. Self-review only. No font repair repeat.


## Current Atomic Protected Source Checkpoint - 2026-10-24

Goal ACTIVE,full scope. Read
src/docs/outputs/PHASE28I_PROTECTED_LAYOUT_SOURCE_RCA_20261024.md and packet.
Actual atomic Room/vertex/wall/opening locks and saved stair pose now constrain
joint/one-floor solvers;retained real door forest/host spans/exposure preserved.
Known profile reuse/neutral-origin sketch sizing/conditional spec provenance
repaired.26selected source+legacy controls PASS15.31s. Final actual5API PASS
337.60s;fresh native4files41pages AUDIT0/0,generic scale/text/schedules/RCP PASS.
Broad326PASS1FAIL37.31s remains RED:changed4bed/3bath program still cannot fit
allowed profiles under exact source. Question pending:may UNOWNED hallway grow
openly or require clarification? No new hallway rule/no relaxed lock/scale/test.
Same-spec legacy rewrite regression caught/fixed;old receipts preserved,new
full exports/native truly reran on final1137named source inputs. New41page
vault gallery preserves all old comments. Whole calculators603PASS3FAIL6ERROR
7.97s/prior mapper12FAIL remain OPEN. S7 actual frozen-input adapter RCA next,
not overwrite historical fixture/paint corridors. Full Ref80/value/scale/
exact-SHA CI/Cloud/live retained. No deploy/human edit/business correctness PASS.

## Current No-Site Sketch / Protected Replay OPEN - 2026-10-24

Goal ACTIVE,full original scope. Read
src/docs/outputs/PHASE28I_STAIR_SKETCH_RECONCILIATION_RCA_20261024.md and packet.
No-site actual source joint layout now retains original dimensions,real public
landing contact/host passages,explicit sketch-only disclosure,no invented lot.
Two stale source adapters repaired;positive program update uses consistent
declared lot;original infeasible50sq.wah/2car source retained as negative.
Fresh actual5API PASS352.94s;native4files41pages AUDIT0/0,generic scale/text/
schedules/RCP18arcs PASS. New41page vault snapshot/old comments preserved.
Broad303PASS2FAIL23.87s remains RED:protected DIFFERENT-spec and new SAME-spec
replay. Actual4x5m Living Room/original profile/stair3375,11575.1mm source proves
default stair reset,NOT compact profile loss in that reproduction. Joint solver
still lacks fixed actual Room coordinates. Next load actual protected source/
stair pose into solver;do not skip locks or merely reclassify old test failure.
Whole calculators603PASS3FAIL6ERROR8.85s;prior mapper12FAIL/unrerun. Full original
Ref80/value/scale/exact-SHA CI/Cloud/live OPEN. No deploy/human edit/business
correctness PASS. No source/test edits during execution;no font Registry repeat.

## Current Source-Hosted Stair Access Checkpoint - 2026-10-24

Goal ACTIVE,full original scope. Read
src/docs/outputs/PHASE28I_STAIR_HOSTED_ACCESS_RCA_20261024.md and review packet.
Actual public Room host passages now source-owned1000mm/full2800mm source host
height in captured2floor case;real shaft/landing/Floor/hash,not fake exterior door.
Actual12API PASS375.78s;snapshot42controls PASS;native4files41pages AUDIT0/0,
generic physical scale/text/schedules and shared RCP18arcs PASS. LOCAL only.
Broad correct-DB291PASS5FAIL24.51s stays RED:2stale test source adapters,
infeasible program/site,protected NEW-spec reconciliation,no-site sketch contact.
Read exact traces/RCA before edits;do not mislabel room-rule assertion as area
failure or protected different-spec test as same-spec replay. Fix dependencies
with real RED,retain exact source locks/geometry/scale and existing budgets.
No whole-space walkability/Ref80/LOD350/Goal acceptance. S6/S7/S8 and old
calculators3FAIL6ERROR/mapper12FAIL/exact-SHA CI/Cloud/live remain OPEN.
Current41page hosted-access vault gallery preserves old comments;no deploy.
Human edit/business correctness DEFERRED. No font Registry repair repeated.

## Current Stair Contact / Native Crop Checkpoint - 2026-10-24

Goal ACTIVE,full original scope. Read
src/docs/outputs/PHASE28I_STAIR_APPROACH_LAYOUT_RCA_20261024.md.
Joint site source gives1000mm public landing contact on both floors;not an open
wall/door or walkability approval.176selected PASS13.43s;actual10API PASS411.10s.
Fresh native4files41pages AUDIT0/0,generic scale/text/schedules and RCP18arcs PASS.
Actual DN clipping repaired without hiding/shrinking text or changing scale.
Original failures preserved. Next actual hosted stair access opening/source
destination and no-site sketch coordination,not painted CAD gaps/fake Room.
Whole calculators603PASS3FAIL6ERROR;prior mapper12FAIL/full Ref80/exact-SHA
CI/Cloud/live remain OPEN. Human edit/business correctness DEFERRED. No deploy.
Current41page vault gallery supersedes earlier checkpoints,not user comments.

## Current Public Layout Source Repair - 2026-10-24

Goal ACTIVE. Read src/docs/outputs/PHASE28I_PUBLIC_LAYOUT_SOURCE_RCA_20261024.md.
Actual public room placement/door repair now4API PASS22.89s and3full CAD exports
PASS377.09s after roomless power crop repair.107selected controls PASS. Source
dimensions/locks/disclosed profiles/budgets retained;no fake corridor/Room/edge.
Native4files39pages AUDIT0/0 roundtrip/plot;RCP18arcs PASS,BUT generic native
FAIL E202Z02 insufficient independent stair-overhead axes. Actual landing contact
still0mm vs1000mm width,gaps1700/3220.1mm. Broad mapper267PASS12FAIL896.78s;
calculators603PASS3FAIL6setupERROR retained. No full regression/native/Ref80/
CI/Cloud/live closure or deployment. New actual39page vault snapshot linked from
Latest Snapshot;old comments/bytes preserved. Next stair approach and remaining
regression/native root causes,not evidence-only completion. No font registry repeat.

## Current Public Circulation Evidence OPEN - 2026-10-24

Goal ACTIVE. Read src/docs/outputs/PHASE28I_PUBLIC_CIRCULATION_RCA_20261024.md.
CAD manifest/Canvas now share public door-graph checks,exact blocked Room IDs
and missing-root needs_data. NOT repaired layout/physical stair access.
89selected backend PASS;frontend167/type/lint/build PASS. Whole calculators
603PASS3FAIL6setupERROR8.83s,exit1. Original3access failures stay enabled.
Fresh actual3export confirmation3PASS324.19s,exit0;independent ZIP/Canvas and
full truth/Power/RCP checked. First cohort3FAIL306.07s retained:test metadata
location error,not product RED. Actual access API3FAIL1PASS20.42s remains.
Next source layout/door constraints,not painted corridors/false graph edges.
No budget increase/registry repair/push/deploy. Full original native/Ref80/
regression/exact-SHA CI/Cloud/live scope retained.

## Current Stair Runtime / Full Export OPEN - 2026-10-24

Current explicit-owner repair supersedes2PASS1FAIL checkpoint below. Fresh actual
full API3PASS520.53s,exit0,all3cases Run/Generate/Download/truth/Power/RCP checked.
See src/docs/outputs/PHASE28I_EXPLICIT_LOAD_OWNERSHIP_RCA_20261024.md. Broad
calculators587PASS3FAIL6setupERROR,not zero-regression/full release. Utility/
private-room access and old stair-source adapter remain OPEN;native/Ref80/Cloud
still required. Goal ACTIVE,no deployment.

Latest full API cohort2PASS1FAIL331.84s,exit1:one-floor and two-floor actual
Generate/download/truth/Power/RCP pass;canonical-basic Run Design fails owner
resolution for explicit AC loads. Full log/JUnit/receipt:
scratch/stair-full-export-three-cases-20261024. Not native/Cloud/full Goal PASS.
Do not fabricate Room association;next explicit-load source ownership RCA.

Goal ACTIVE. Supersedes older source-only checkpoint statements below. Stair
engine, source-owned placement, frozen-source materialization and physical-floor
export now integrated. Actual API through RCP ink/controls/PDF checked locally;
full-suite/native/Ref80/CI/Cloud remain OPEN. Read current24Oct entries in
src/docs/outputs/PHASE28I_STAIR_CONTROL_SOURCE_RCA_20261023.md.
26existing source/leader tests PASS;actual API4PASS before latest scope changes.
New actual scope-negative case PASS14.46s;paper continuation case PASS17.08s.
Full CAD export initially FAIL unregistered E-ANNO,then FAIL E101 static leader.
Registered E-TEXT and existing measured paper-note recipe now used;full rerun
must decide remaining blocker. Partial render/component PASS is not full export.
Standalone PDF paper retries only explicit layout-capacity errors;never source
errors. Previous independent scale/text audit applies only to captured artifact.
Stair context,physical links,negative ownership coverage,full regression/native/
Cloud and current graph/vault refresh remain tracked. No push/deploy yet.


## Current Stair Source Component / Runtime Hook OPEN - 2026-10-23

Goal ACTIVE,NOT COMPLETE. Read src/docs/outputs/PHASE28I_STAIR_CONTROL_SOURCE_RCA_20261023.md.
ST4 source foundation now implemented:actual validated floor-access landings,
source floor/project/spec/geometry hash,deterministic contained light/switch
anchors and frozen policy;not installed wiring/lux/host approval. Shared pure
stair_surface_source validator extracted verbatim;old renderer imports remain.
All9definitions/entire normalized prefix unchanged. Fresh-process import avoids
generator/ezdxf initialization after own RED.225selected PASS294.98s,0errors/skips.
Broader pre-extraction371PASS15FAIL882.79s retained,not zero-regression/waived.
Actual API source/spatial2PASS but original stair4FAIL22.73s;fresh inventory
unit6FAIL2PASS1.62s. Component is NOT hooked into engine/placement/persistence/
mapper/RCP yet,so actual generated/persisted stair lights remain missing.
Next coupled source loads + common circuit/served-floor scope + placement +
RCP projection. Mapper also overwrites device floor with circuit origin;must
preserve actual physical floor under validated scope,not disable guards.
Independent audit:6captured owned projects/rows absent. Existing named backend
delta basis policy + renderer import extraction;new helper/shared validator.
No new migration/remote DB/native/images/push/deploy/Actions upload. Full suites/
Ref80/scale/value/exact-SHA CI/Cloud/live OPEN. Deferred tasks not PASS. Refresh
canonical agent graphs/BM25 after final docs,not product RAG. Do NOT close ST1/
ST2/ST3/ST5/ST6 or overall Goal from this source-component PASS.



## Current Native Font Session Checkpoint - 2026-10-23

Goal ACTIVE,NOT COMPLETE. Read src/docs/outputs/PHASE28I_NATIVE_FONT_RECURRENCE_RCA_20261023.md.
Same exact old/current electrical sources,host/harness/version: baseline FAIL,
existing Arial session resource loaded PASS,removed FAIL again. Not pump-source
regression or proof of absent registry. Bounded native child preparation now
loads/removes ONLY existing Regular resource;no install/registry/fontmap/source
mutation. Actual repaired2x19electrical pages AUDIT0/0/shared RCP font+16arcs
per case PASS;6command receipts show exact release and unchanged file/keys.
Real lifecycle success/error checked. CI lifecycle step/ordering test added;
actual test receipts/failures in RCA,not a claimed remote execution. Native
harness56631886b5f891138be72876205b5e1dd3c0542bec6b790727db5a11fca76f9d.
E201 actual replotted Living Room now one readable ArialMT line;no all-room/
leader/Ref80 closure inferred. This does NOT permanently fix arbitrary GUI
sessions or prove service/Session0/Cloud parity. Full A/P/S/native/full suites,
stair/source/routing/value/Ref80/exact-SHA CI/Cloud/live remain OPEN. No new
API/DB/push/deploy/Actions upload. Human edit/business correctness DEFERRED.
Refresh canonical CodeGraph/docs graph/agent BM25 after final docs,not product RAG.


## Current Exterior Pump / Native Font Checkpoint - 2026-10-23

Goal ACTIVE,NOT COMPLETE. Read src/docs/outputs/PHASE28I_ELECTRICAL_SPATIAL_SOURCE_RCA_20261023.md,
Current Pump / Native Checkpoint. Pump engine now derives site-owned preliminary
anchors from frozen geometry/policy;route targets no longer invent membership.
Actual floor/NULL room persists and exports without "None" string. Explicit room
selection/count/W/VA preserved. Own real API RED first. Final1107freeze74102343950a95853d37b24adf78621962370a342f69e677d7d6858d29dc7ad2:
171controls PASS34.80s +6actual API/semantic PASS23.71s,exits0/0,0errors/skips.
Broader6PASS2FAIL retained;positive migration fixture corrected via public inputs,
legacy50sqwah/12x16A-to-G still FAIL before design,not waived. No full-suite pass.
Fresh actual1P CAD/XLSX/SLD +4file42page AutoCAD AUDIT0/0;generic scale/numeric
PASS42,BUT exact RCP font FAIL E101/E102 Arial-ItalicMT.16curve legs retained.
HKCU registration/hash and GDI Regular present;do NOT repeat old font repair.
Next compare known-good old source on same host before repair. E201 room label
looks crowded;needs native reread,no fullRef80 claim. Stair source/control,
other roomless intents/full regression/CI/exact-SHA Cloud remain OPEN. No new
migration,remote DB,push/deploy/upload. Human edit/business correctness deferred.
Refresh canonical agent graphs/BM25 after final docs,not product RAG/DB.

## Current Electrical Spatial Source Checkpoint - 2026-10-23

Goal ACTIVE, NOT COMPLETE. Read src/docs/outputs/PHASE28I_ELECTRICAL_SPATIAL_SOURCE_RCA_20261023.md.
Own actual source RED5FAIL2PASS; hash/source contract RED3FAIL1PASS and1API FAIL;
actual3table NOT NULL write RED2API FAIL precede repairs. ES1 source-freeze
dependency now locally checked: basis after architecture; same copied spatial
source forwarded to calculator; actual stairs/site changes affect hash, not run ID.
LOCAL DB_GAP_CONFIRMED: typed roomless electrical ownership. Migration030 ONLY
optional room on3tables; existing floor/FKs retained, no data rewrite/fake Room.
Final1104freeze e0d52b85bfca8735b3ebad26e2b6ca3272ae628d7d2dcb48f5093759f7e87e35
unchanged:114controls PASS4.55s; actual API4PASS1FAIL22.53s,0errors/skips,exits0/1.
Real writes/up-down/refused-lossy-down/9FK controls pass; actual pump remains indoor.
Earlier147PASS3FAIL match3saved panel/HVAC failures. Earlier default1P real
CAD/XLSX/SLD PASS117.28s belongs PRE-schema freeze, not fresh native/Cloud.
Stair inventory/control4API FAIL and pump membership/placement/export OPEN.
Next fix general frozen-source placement/materializer/export/RCP owners together,
not renderer-only coordinates or nullable-schema-as-completion.16captured local
test projects/runs/rooms/electrical rows absent independently. No remote DB,
push/deploy/upload/native/gallery churn. Full suites/Ref80/scale/value/native/
exact-SHA CI/Cloud/live still required. Human CAD edit/business correctness
DEFERRED,not PASS. Refresh agent graphs/BM25 after docs,not product RAG/DB.

## Current Scale Audit Role And Label Checkpoint - 2026-10-23

Goal ACTIVE,NOT COMPLETE. Read src/docs/outputs/PHASE28I_SCALE_AUDIT_VIEWPORT_RCA_20261022.md.
SCALE-AUD-1 locally checked:real viewport roles plus plotted title SCALE;
extra/wrong/missing/off/nonfinite/hidden/duplicate controls fail explicitly.
Own genuine RED retained. Final982selected PASS184.27s,exit0,0errors/skips,
durable result scratch/scale-audit-regression-confirm-20261023-result.json.
Additional4whole-layout controls:49focused PASS25.28s,exit0,0errors/skips;
scope overlaps982. Final1101freeze253fcbd4cb0ac5309e1461d0d9f6a343edac9a4f785438197644d6f0fab9c3da
verified unchanged;only4new unit controls+status versus broad cohort,no validator/product delta.
Named1101freeze828d47c5265ef68281c80716d2a9219e7fc63d231954467b3946877dae5f1b61
verified before/after.0product writer/dependency delta. Fresh25-row scale
LOCAL_ONLY,not all25PASS/Ref80/Cloud/Goal. No new native/API run or image churn.
Remaining20broad observations/full suites/source/metadata/document display and
exact-SHA CI/Cloud/live OPEN. Runner API0;no push/deploy/upload/configuration.
Next EL-SPATIAL-1:roomless pump/stair source requires own real schema/persistence/
geometry RCA+RED before migration. No fake room or renderer-only fix. Human CAD
editing/business correctness DEFERRED,not PASS. Refresh graphs/agent BM25 after
final docs,not product RAG/DB. Preserve all old RED/native/source case evidence.

## Previous AC Source, Panel Identity And Viewport Checkpoint - 2026-10-22

Goal ACTIVE, NOT COMPLETE. Read
src/docs/outputs/PHASE28I_AC_CONDITIONING_SOURCE_REVIEW_20261022.md and its RCA.
Default preliminary AC now exactly5eligible report rooms; explicit kitchen
quantity/power/IDs preserved. HVAC policy frozen in basis; JSON-key transport
hash stable,duplicates/nonfinite rejected. Not the old sanitary-hash RCA.
Expanded1883PASS24FAIL and7PASS1API FAIL retained,not a green full baseline.
Own panel/viewport RED12FAIL2PASS plus2empty-inventory FAIL precede repairs.
Measured print-safe whole-ID columns,unchanged numeric tracks/font;invalid
viewport returns blocking diagnostic,not division by zero/fallback scale.
Final named1098freeze bb42a6da64b64f2305e19d8b40aeafef7328d35b2fa657f6b31df4b44abf414e:
937selected PASS190.81s +5actual API PASS423.37s,0errors/skips,exits0/0.
Fresh actual API native3cases4files each42/42/40pages,AUDIT0/0,generic physical
scale/numeric and shared RCP regular-font/16arc-leg checks per case PASS locally.
84new default1P/3P vault images/short titles preserve earlier project comments.
16captured owned local projects/runs/rooms absent by independent read-only check.
Four original viewport failures rechecked PASS;other20observations remain OPEN,
not a fresh20FAIL run. Pump/stair/access/routing/dimension/SLD and full suites,
Ref80/source/metadata/document display and exact-SHA CI/Cloud/live remain OPEN.
Runner API0/runners[];no guessed cause,configuration,push,deploy or Actions upload.
Approved HKCU-only Arial repair not repeated/widened. Human CAD editing DEFERRED;
independent business correctness discussion deferred,not PASS. Refresh canonical
graphs/agent BM25 after final docs,never product RAG/DB. Do not deploy known FAIL.

## Previous Full-Suite Readiness Checkpoint - 2026-10-21

Goal ACTIVE, NOT COMPLETE. Read
src/docs/outputs/PHASE28I_FULL_SUITE_RCA_20261021.md before continuing.
Approved HKCU Arial repair/native proofs below remain scoped and unchanged.
Fresh full unit:929PASS7FAIL1057.33s; actual integration88PASS33FAIL1395.39s,
exits1/1,0errors/skips. Full tracebacks retained; NOT release ready.
Frontend166tests/type/lint/build and backend Ruff PASS, not live UI acceptance.
Original1077source/dependency bytes verified unchanged for listed paths only;
inventory omitted post-test readers/deploy. Genuine4FAIL precedes harness fix.
Narrow106PASS3.27s after ONLY2legacy unit fixtures+freeze inventory repair,
1new4case source-owner test;0production delta/dependency change. Original
50sqwah+12x16conflict preserved as negative controls, not silently reconciled.
New1094source freeze729e63fd02afb4849304b033856616347ffa8635fdb4b633231267b2067aba0a.
Not a full-suite rerun/green; seventh unit diagnostic and33API cases stay OPEN.
FS-A through FS-M in the RCA map all33cases to original report acceptance:
source pump/implicit AC, room/stair access, stair light IDs/controls, P glyph/
mono distinctions,4orientation WCS,roof FK/gaps,SLD text/solar limits,main/branch
roles,parking portal,feasibility and2legacy API fixtures. Own RCA/RED per repair.
3full actual power/RCP exports PASS;84captured owned project IDs absent after
cleanup. Neither supersedes failures or proves all uncaptured resource cleanup.
No push/deploy/Actions upload. Native runner registry empty as last checked.
Cloud font/exact-SHA/CI/live,Ref80/source/metadata/document display remain OPEN.
Human CAD editing DEFERRED; business correctness discussion deferred, not PASS.
Refresh canonical graphs/agent BM25 after final docs, never product RAG/DB.

## Previous Native RCP CI / Regular Font Checkpoint - 2026-10-21

Goal ACTIVE, NOT COMPLETE. Read src/docs/outputs/PHASE28I_RCP_NATIVE_CI_REVIEW_20261021.md
and PHASE28I_RCP_NATIVE_CI_RCA_20261021.md before continuing.
Shared native font/glyph/arc proof now blocks builder and anti-forgery replay;
both CI environments install pinned dependencies. Genuine real-file RED first.
Salted matching ties exposed separate RED; integer graph-kind keys give exact
four-hash-seed replay, preserving global one-to-one matching and0.05mm tolerance.
User APPROVED HKCU-only Arial repair: backup,109->110user values, one existing
font resource loaded; other user values/HKLM/system font bytes unchanged.
Fresh SAME-source native4files each39+43pages AUDIT0/0; full generic/scale/
numeric/font/curve and shared-builder LOCAL replays PASS.11RCP pages ArialMT,
42arc legs,48full name/ref pairs+21compact refs,0checked device-glyph overlaps.
New82 Regular Font vault images/short titles preserve old comments/failed proof.
Final1077freeze67e03720636d777b1e6519424d25182a46899cce2f75286f184ef5c620f0aa80:
1052selected PASS307.85s+3realAPI PASS377.83s,0errors/skips,exits0/0.
Independent3ZIP/20power/20RCP/68control instances/4corruptions/3owned cleanup0.
Only new native proof production owner versus C5 reader; no engineering writer,
coordinate/value/scale delta. Verified source before this later status-doc edit.
Native82 uses original C5 API ZIPs; final3API are separate lineages, not newly
native-plotted. Do not merge IDs or call these local results Cloud acceptance.
Windows native runner readiness must be re-established; latest registry empty.
No new exact-SHA remote CI/deploy. Check current runner account/session first.
Cloud font-metric parity, full Ref80/source/program/WCS/hash/metadata/document
display/full repository+frontend suites and exact-SHA CI/cloud/live remain OPEN.
Human CAD edit DEFERRED; business-document correctness discussion deferred,
complete available number/material/quantity/unit display still required.
Refresh canonical CodeGraph/DocGraph/agent BM25 after final docs, not product RAG.

## Historical C5 Source / Native Font Host Checkpoint - 2026-10-21

Goal ACTIVE, NOT COMPLETE. Read src/docs/outputs/PHASE28I_RCP_C5_REVIEW_20261021.md
and PHASE28I_RCP_C5_FONT_BOUNDARY_RCA_20261021.md before further repair.
C5a true bulged/ARC collision + closing edges LOCAL_CHECKED; explicit regular
source metadata present.4FAIL2PASS precedes repair, extra ARC/closing2FAIL kept.
Frozen1063source33494abb58f1a0fad8ead7ad2c7c872395addbd7fffccc9257546c436e1838c9:
1335PASS702.77s; realAPI2FAIL1PASS354.87s because new font reader wrongly required
model text on legitimate paper-only R03/R08. Actual6source-backed paper fields
are present. Added2genuine reader RED; include Paper Space, not arbitrary text.
Retry1064sourcef8d0eb0e7f7d8bfd1aa2b68796ae67b3937c77c68da397831f4ab646835775fe:
753PASS64.79s+3realAPI PASS389.17s,0errors/skips,exits0/0; independently ZERO
production delta versus1335baseline. Not the same frozen test-reader bytes.
Independent3ZIP/20power/20RCP/68control instances/4corruptions/3owned cleanup0.
Additional exact-owned failed+successful6project cleanup READ ONLY confirms0left.
Fresh native4files each39one-floor/43two-floor: AUDIT0/0, generic all82
drafting/scale/schedule/panel checks PASS. Actual R06 full names readable, no
overlap. Strong combined native verdict FAIL: all11RCP pages use Arial-ItalicMT,
not declared Regular;42source arc legs match,48name/ref pairs+21compact refs,
zero checked device-glyph overlaps. Do NOT accept Italic to turn tests green.
Controlled real-source subset diagnostics reject lowercase/absolute filename
workarounds; invalid Arial Regular family falls back. No host paths shipped.
Read-only Windows font registry has0arial.ttf registrations although regular
file exists and Bold/Italic registered. Causal repair still unproven. Awaiting
user approval to restore ONLY current-user registration with backup; no registry
write or font-file replacement done. No completion/block/paused claim.
Both new82-image C5 vault galleries bind combined FAIL and preserve old comments.
Source/dependencies1064files verified after native before this status update.
Next: approved host font repair + new native exact-face proof; shared CI font/
arc promotion and actual Cloud font-metric parity. Docker explicitly bundles
Sarabun assets only; running Cloud font inventory NOT verified. Do not assume.
Full source/program/WCS/hash/Ref80/full suite/metadata/documentDP2-DP6 and
exact-SHA CI/cloud/live stay OPEN. No push/deploy/Actions upload.
Human CAD edit DEFERRED; business-document correctness discussion deferred,
complete number/material/quantity/unit display still required. Refresh canonical
CodeGraph/DocGraph/agent BM25 after final docs, never product RAG/DB.

## Historical RCP Curve / Native C5 Checkpoint - 2026-10-21

C5 detailed RCA: src/docs/outputs/PHASE28I_RCP_C5_FONT_BOUNDARY_RCA_20261021.md.
Actual4FAIL2PASS precedes regular-family metadata and true-curve boundary repair.
Extra ARC/closing-edge controls exposed2FAIL7PASS; corrected751PASS59.16s.
Native before-fix receipt still FAIL on font mismatch/wrapped names. Full new
cohort/API/native verification pending; do not call C5 or Goal complete yet.

Goal ACTIVE, NOT COMPLETE. Read RCP_CURVE_REPAIR_RCA_20261021.md and
RCP_CURVE_REPAIR_REVIEW_20261021.md under src/docs/outputs before further edits.
RCP C1-C3 LOCAL_CHECKED: actual2FAIL4PASS and12FAIL1PASS precede editable
source-room-contained dashed arcs; aliases/room/duplicate validation and true
curved-ink consumers. Preserve anchors/pairs/circuits/values/cables/scales/budgets.
Frozen1061source b88db3fbdf00a2a027f81435b249bc346e8b67a0e705497038d9195dee96b309:
1157selected regression PASS370.92s,3real API PASS372.36s, exits0/0,0errors/skips.
Independent3ZIP/20power/20RCP namespaces/68control instances;4corruptions rejected,
3owned projects absent. Supplemental legacy architectural169PASS323.16s, exit0.
Fresh native two-floor4files43pages full PASS. One-floor4files39pages AUDIT0/0,
scale/schedule/panel PASS, overall FAIL: E-101-R06 readability0; actual names
L-C-01-5/L-C-01-4 visibly overlap. No whole CAD/native/Ref80/Goal PASS or deploy.
Next RCP C5: differential RED for remaining RCP-specific raw-polyline-chord
boundary reader; independently measure native MTEXT glyph/wrapping/bounds and
source-equivalent ID/order admission before root repair. Do not shrink fonts,
hide labels, alter source coordinates/scale or suppress readability.
Strict native arc42legs PASS with3actual-stroke negative controls per source;
initial16FAIL and6FAIL measurement receipts retained. Same-subpath cubic joins
and full fixed-source dash/geometry one-to-one ownership, tolerance0.05mm kept.
New82native PNGs/short titles in separate vault RCP Curves Two-Floor/One-Floor
snapshots; one-floor inventory honestly FAIL, old images/comments preserved.
Source/dependencies reverified1061files after native, before this status edit.
C5/full source/program/WCS/hash/Ref80/full suite/metadata/documentDP2-DP6 and
exact-SHA CI/cloud/live remain OPEN. No push/deploy/Actions upload.
Human CAD edit DEFERRED; business-document correctness discussion deferred,
but complete number/material/quantity/unit display remains required.
Refresh canonical CodeGraph/DocGraph/agent BM25; not default checkout or product RAG.

## Historical Native Dash Metrology Checkpoint - 2026-10-21

Goal ACTIVE, NOT COMPLETE. D1-D4 LOCAL_PROVEN checked native scope; read
src/docs/outputs/PHASE28I_NATIVE_DASH_METROLOGY_REVIEW_20261021.md and RCA companion.
Actual native RED10FAIL1PASS precedes source-pattern/A-aligned dash matching.
Source full extent/pattern drives expected intervals, no fitted geometry,
silent gap filling, source-ID special case, N/A or0.05mm tolerance waiver.
Real short stair edges ADD constraints; both-axis checks remain unchanged.
49focused actual-native/fragment/source/frame/crop controls PASS59.13s.
Frozen1057source0792d4142a251f4fdbe861e2094a987a4619fa7acf76f6374abed34ad159691b:
1100unit/service/native/render-contractPASS329.08s,3real API PASS358.23s,
exits0/0,0errors/skips. Independent3ZIP/20power sheets/4corruptions/3owned-project
cleanup exit0. Only native scale proof/helper production delta, no drawing writer.
Actual same-byte two-floor native43PASS, old81errors->0; constraints1169->1383,
no old inventories/axes/handles/expected lengths removed. Paper bars/walls/cells
unchanged. Retained one-floor39PASS and ENTIRE control JSON identical.
Source/DWG/PDF/PNG/AUDIT logs hash-bound; not new renders/new-project native/Cloud.
Source/dependencies reverified1057files after audits before this later status edit.
Curved RCP2 remains a genuine drawing gap: RCP_CONTROL add_line in
dxf_architectural_views.draw_reflected_ceiling_view; separate RCA/RED next.
Source/program/WCS/hash/C1-C4/Ref80/full suite/metadata paper scope/documentDP2-DP6
and exact-SHA CI/cloud/live remain OPEN. No push/deploy/Actions upload.
Human CAD editing DEFERRED. Business-document correctness discussion deferred,
but complete number/material/quantity/unit display and CAD correctness required.
Refresh canonical CodeGraph/Doc Graph/agent-local RAG, not default checkout.

## Historical RCP Text Accounting Checkpoint - 2026-10-21

Goal ACTIVE, NOT COMPLETE. T1-T4 local checked scope is now proven; read
src/docs/outputs/PHASE28I_RCP_TEXT_ACCOUNTING_REVIEW_20261021.md and RCA companion.
Collected16FAIL10PASS38.69s precedes semantic RCP device/room ID+field counting.
No arbitrary text/title/legend admission, zero-text/scale/target/collision waiver.
Corrected26PASS75.48s with intact positive baselines before every corruption.
Frozen1054source516dc9be37658a53437a7dfb9b22192ca441a9be93d13358f6fd5346a9da453d:
1051unit/service/render-contractPASS340.51s,3real API PASS492.85s,0errors/skips.
Independent3ZIP/20power sheets/4corruptions/3owned-project cleanup exit0.
Initial cleanup audit WinError1225 preserved; reopened exact existing local PG16
cluster/database55439, no reset, then full audit exit0. Not a Neon/Cloud outage.
Same-byte actual39page native reinspection PASS/exit0, all scale/cell reports and
other model/pixel metrics unchanged; only two text inventories corrected.
R03/R05 each6source-backed paper labels/readability100. Not a new render or
native verification of newly created projects. Old failed receipts stay intact.
Source/dependencies1054files reverified before this later authority update.
Gate885d8324318f18f965fbe34cc842e0255b5d350e018dd8662c08d9b8156a2b4f.
Older two-floor81overhead/HIDDEN failures, strict native controls/curved RCP2,
source/program/WCS/hash/C1-C4/Ref80/full-suite/documentDP2-DP6/metadata paper scope
and exact-SHA CI/cloud/live remain OPEN. No push/deploy/Actions upload.
Human CAD edit DEFERRED; business-document correctness discussion deferred, but
document display completeness and CAD correctness remain required.
Use and refresh canonical CodeGraph/Doc Graph/agent-local RAG, not default index.

## Historical Routing Ink / Actual API Checkpoint - 2026-10-21

Goal ACTIVE, NOT COMPLETE. Read PHASE28I_ROUTING_INK_REVIEW_20261021.md
and PHASE28I_ROUTING_ONEFLOOR_RCA_20261021.md under src/docs/outputs/.
This supersedes the older E-201 generation-failure checkpoint below, not its
retained historical evidence. Full-generator baseline1PASS was NOT RED;
deterministic actual work guard1FAIL1PASS preceded the narrow exact-ink index.
No budget, scale, font, source coordinate, engineering value or A* domain waiver.
Actual transformed-path62520equivalence controls; expensive circle checks
790078->19202 on identical7815paths, not whole-export latency proof.
Frozen1052source de55c8a47d473d2941a965fbc7eab67ec023d8646d8928756ec2d13febea75ba:
314unit/servicePASS186.52s plus3real API PASS412.64s, zero errors/skips, exits0.
Independent3ZIP/20power-sheet/source/scale/label/critical checks,4corruptions
rejected and3owned projects absent from real DB; audit exit0. Not full regression.
Native fresh one-floor4files39pages open/AUDIT/save/reopen/plot0found/0fixed.
All39scale checks and checked native schedule/panel cells PASS; full native FAIL,
exit1: E-101-R03/R05 readability score0 because domain text inventory counted0,
despite labels visible in plot. Investigate source-backed RCP annotation accounting;
do not omit labels, waive text_count or call them unreadable without diagnosis.
New39-image one-floor snapshot is separate from earlier43-image two-floor notes.
Older two-floor native81overhead/HIDDEN errors and strict baseline controls,
curved RCP2, original source/program/WCS/hash/C1-C4/Ref80/full regression,
documentDP2-DP6 and exact-SHA CI/cloud/live remain OPEN. Package-level A3 default
versus actual E-201 A2 metadata scope also needs consumer audit, not scale guessing.
No push/deploy/Actions upload. Human CAD editing DEFERRED, not PASS.
Authority status updates follow the frozen cohort; do not claim every current
authority-doc byte belongs to that1052source freeze. Production router held fixed.
Use canonical CodeGraph/Doc Graph/agent-local RAG; refresh after final docs edits.

## Historical Native Owner / Graph Checkpoint - 2026-10-21

Goal ACTIVE, NOT COMPLETE. Read src/docs/outputs/PHASE28I_NATIVE_OWNER_REVIEW_20261021.md
and PHASE28I_NATIVE_INK_FOLLOWUP_20261020.md before the next repair.
E-201 unchanged-source RCA/ordered acceptance tasks are now in
src/docs/outputs/PHASE28I_ROUTING_ONEFLOOR_RCA_20261021.md (R1-R4).
Capture actual parameters; retain the passing full-generator baseline and prove
deterministic measured-work RED before repair. Retain all budgets and gates.
CAD complete AND correct; non-CAD documents display all available numbers/
materials/quantities/units, independent business-document correctness deferred.
Actual owner6RED1PASS precedes repairs; A-201 actual1:150, not guessed1:100.
Scale-derived dimension clearance/finite glyph-span lanes and sanitary exact-font
width/horizontal reflow preserve source values/coordinates/fonts/scales/budgets.
Focused213PASS3FAIL: curved RCP convention2 plus native overhead1. Retained289PASS.
Frozen1048source actual API first2FAIL1PASS465.98s, serial1FAIL2PASS545.80s;
same manifest d3c594dac936070663c19d2ba1a1eb5f70cb9e93a27d281ce46c91d917a247c9.
One-floor E-201 still64s path-expansion exhaustion; no extra budget/CPU excuse.
Two-floor/Basic complete real ZIPs. Fresh native two-floor4files43pages AUDIT0/0;
drafting PASS0errors,43paper-bar checks PASS, schedule/panel cells PASS checked
fields only. Full native FAIL:81overhead/HIDDEN/applicability/axis errors A15/E48/P18.
No scale tolerance/axis waiver. Strict negative controls now require intact
positive baseline; earlier green negatives are NOT differential proof while it is RED.
New43native images/short descriptions in separate21Oct vault note, not Cloud,
not relabelled old project, no old comments overwritten. Native/Ref80/all source/
original C1-C4/program/WCS/hash and DP2-DP6/full regression/exact-SHA CI/cloud/live
remain OPEN. No push/deploy/Actions upload. Human CAD edit DEFERRED.
Use canonical CodeGraph + Doc Graph + agent-local RAG before each scoped repair;
refresh/verify final hashes after edits; graph freshness is not runtime approval.
Frozen runs predate this authority-doc update and stricter test-only guard;
production bytes held unchanged. See review for exact raw logs and boundaries.

## Current Fixed-Text / Native CAD Checkpoint - 2026-10-20

Previous goal turn PROGRESS; Goal ACTIVE, NOT COMPLETE. Latest CAD correctness /
document-display scope below stays authoritative. Read
src/docs/outputs/PHASE28I_FIXED_PAPER_INK_REVIEW_20261020.md and
PHASE28I_NATIVE_INK_FOLLOWUP_20261020.md before further repairs.
Fixed label admission now sees occupied paper text; measured full-label11mm
pitch/staircase/source anchors/fonts/scale/24plans/3.8M/64s budgets retained.
Genuine16RED ->16PASS; extended26+retained controls320PASS45.49s.
Frozen1046source:289retainedPASS45.13s, actual complete CAD3API PASS378.49s;
193architecture/RCP PASS316.38s; source reverified unchanged afterwards.
Independent3ZIPs/20power sheets: no fixed-paper label collision; forced N-overlap
caught on every sheet. Wire/source/scale readback8overviews,49branch occurrences,
3owned projects absent. Previous one-floor E-201-Z03 generation block resolved
locally; not proof every report/CAD requirement is correct.
Native actual2floor API4files43pages (A9/E20/P12/S preliminary2) open/AUDIT/save/
reopen/plot clean. Comprehensive native inspector STILL FAIL/exit1: A-2012700
wall/grid collision;P-202 Hallway name0.85457mm beyond declared printable edge;
E-201-Z02 insufficient independent stair-axis metrology. No scale tolerance or
predicate waived; not all native/Ref80 accepted. Native panel/sanitary schedule
cell checks PASS their checked fields only. Existing broad/site/program/WCS/hash
and document DP2-DP6/full regression/exact-SHA CI/cloud/live remain OPEN.
43actual native images copied with hashes into NEW Obsidian artifact snapshot;
old comments/primary Latest snapshot untouched, not relabelled as Cloud output.
No push/deploy/Actions upload. Human CAD edit DEFERRED, not PASS.

## Latest User Scope - CAD Correct; Documents Display Complete - 2026-10-20

This supersedes the blanket document deferral below. CAD MUST be complete and
correct, including source engineering/geometry/scale/detail/readability and
Ref80/native/exact-SHA CI/cloud/live. Non-CAD PDF/Excel/BOQ work now includes
complete display of available calculation results, numbers, units, materials
and quantities in actual preview AND downloaded files. Independent business-
document engineering correctness, template redesign and new reference selection
remain DEFERRED_USER_DISCUSSION, not PASS. Do not defer shared defects affecting
CAD, fabricate missing values, skip tests or treat display parity as safety.
Read src/docs/outputs/PHASE28I_CAD_AND_DOCUMENT_DISPLAY_SCOPE_20261020.md:
DP1-DP6 distinguish writer/consumer/UI/formula-result/material/page coverage.
DP1 writer repair LOCAL_PROVEN after genuine RED:14unit+2actualAPI PASS;
16actual CAD/XLSX pairs reopened,12before/after engineering/value/style cases,
4actual consumers pass,4owned projects absent. Built-frontend2FAIL remains
DP2/DP3: continuation/rows/totals inaccessible. See
PHASE28I_PANEL_EMPTY_HEADER_REVIEW_20261020.md. No full display/CAD/deploy PASS.
Fix report omissions through RCA/real RED/root repair/readback, preserving source
values/run identity and every required row/sheet/page. Track CAD correctness and
document presentation separately. Goal NOT COMPLETE; no unverified deploy claim.

## Current Wire-Minimum / CAD-Only Checkpoint - 2026-10-20

Supersedes the older measurement/wire status below. Goal NOT COMPLETE.
Latest user instruction remains CAD and underlying calculations first;
PDF/Excel/BOQ redesign/example selection DEFERRED_USER_DISCUSSION, not PASS.
Read src/docs/outputs/PHASE28I_WIRE_MINIMUM_REVIEW_PACKET_20261020.md and
PHASE28I_CAD_REGRESSION_TRIAGE_20261020.md before the next repair.
Four-module source minimum repair follows actual84RED plus existing4RED;
latest focused92PASS. Frozen1045source cohort verified unchanged:
wire_unit361PASS1FAIL; unit202PASS; architecture193PASS; annotation294PASS;
actualAPI10PASS; original11PASS2FAIL; compatibility97PASS2FAIL.
Total1168PASS5FAIL,0errors/skips, overall exit1, no suppressed failures.
Independent scratch/report-wire-minimum-verified-final-20261020/receipt.json:
3actual downloaded ZIPs,54branch occurrences,10overview sheets/10dimensions;
source minimum/evidence/topology/glyph wire/PE/conduit/drop and scale readback
pass;23owned projects absent;3actual old wrong-wire ZIPs rejected.
Reader first failed on an old missing evidence field; source-first ordering
fixed without dropping any check. Integrity exit0 is NOT release acceptance.
E-201 fixed N/name collision remains8focused RED without producer repair.
Broad12CAD/quality failures still need controlled causality/repair;6exploratory
PDF connection setup errors retained, not proof of a Neon/Supabase outage.
Original finite-profile/protected-WCS issues, historical sanitary hash,
all-sheet numerical/Ref80/native/exact-SHA CI/cloud/live remain OPEN.
No push/deploy/upload or new native snapshot. Human CAD edit DEFERRED.

## User Sequencing Amendment - CAD First - 2026-10-20

Latest direct instruction: finish CAD and its underlying calculations first.
PDF/Excel/BOQ redesign and selecting new open-source document examples are
DEFERRED_USER_DISCUSSION, not PASS and not deleted from future work. Do not
expand business-document production work in this CAD round. Shared calculation/
evidence code consumed by CAD remains in scope; necessary read-only compatibility
checks do not constitute a document redesign. Preserve exact scale, source
numbers/geometry, readable text, Ref80, regression and CAD native/CI/cloud/live
criteria. Goal stays ACTIVE; no false whole-program/document closure.

## Current Measurement / Source-Domain Checkpoint - 2026-10-20

Supersedes checkpoint status below; Goal ACTIVE and full scope unchanged.
Read src/docs/outputs/PHASE28I_MEASUREMENT_DOMAIN_REVIEW_PACKET_20261020.md
and PHASE28I_ROUTED_WIRE_MINIMUM_RCA_20261020.md before further repairs.
E-101 vertical measurement text root repaired after genuine10FAIL3PASS, then
13PASS; endpoints/values/font/source/scale/routing budgets unchanged.
Power light_switch layer now follows resolved semantic type; ceiling_light
joins the narrow luminaire exclusions, switches/unknowns remain mandatory.
Optional source None no longer becomes literal None text. Genuine12FAIL and
additional12FAIL preceded repair;12PASS includes actual erased-light/Power-switch
controls. Broad unchanged architectural3FAIL now passes in193-test cohort.
Fresh1044source cohort stable:unit202PASS52.23s; architecture193PASS320.97s;
annotation294PASS43.12s; actualAPI9PASS145.00s; original11PASS2FAIL394.52s;
compatibility97PASS2FAIL13.34s.0errors/skips; retained failures NOT suppressed.
Legacy architecture/compatibility injected controls are not blanket no-mock proof.
Independent scratch/report-measurement-domain-verified-20261020/receipt.json
reopens3actual downloaded ZIPs, checks source glyphs/optional fields, real
dimension lines, printed/viewport/scale-bar ratios and exact-owned cleanup.
Audit exit0 is integrity only; release FAIL. Software E-101 render inspected,
NOT Native CAD and not a Latest Snapshot replacement. No push/deploy/upload.
Original onefloor E-201-Z03 continuation, finite-profile7m-front and4bed2bath2car
program expectations, protected-room fixed-WCS repacking remain RED/OPEN.
E-201 zero-replacement replay FAIL102.875s identifies Receptacle outlet name
overlapping fixed PAPER north label N while fitting its rail. Read
PHASE28I_POWER_NORTH_LABEL_RCA_20261020.md: N1-N4 fixed-text-aware label admission
RED/repair, not wire routing or a waived collision check. Focused RED still OPEN.
IMPORTANT engineering block: actual API source16circuits has1.5mm2 wire against
its own declared2.5mm2 minimum. Existing real-engine report tests reconfirm
4FAIL1.87s (0errors/skips): enrichment drops the lower bound; evidence gate does
not reject it. This is existing R16-E601/E602 scope, NOT a new external legal
minimum claim. No engineering producer/evidence-gate repair yet. Prioritize W1-W5
RCA/RED -> generic source repair -> fresh cross-document verification; do not
overwrite CAD numbers or treat source/byte parity as engineering correctness.
Legacy power readback helper's fourth-alias oracle coverage also needs RED/repair.
Full36report/business/PDF/XLSX/BOQ/prices/Ref80/surfaces/compass/native/exact-SHA
CI/Cloud/live and historical sanitary hash remain OPEN. Human CAD edit DEFERRED.

## Current Compact-Source Checkpoint - 2026-10-20

Goal ACTIVE; full scope unchanged. Read
src/docs/outputs/PHASE28I_SITE_LAYOUT_BOUNDS_20261019.md.
User-approved explicit default-only compact profiles now materialize original50
sqwah10x20m without reducing sourced2m sides/front3/rear2 or changing counts,
parking/stairs/explicit dimensions. Original profile first; only proven
infeasibility permits finite versioned fallback, not timeout or arbitrary errors.
Actual room rows/Assumption API/frozen Run source_assumptions carry dimensions,
profile and review basis. Original2floor known room inventory93.26m2/ground53m2,
not complete slab/building approval. Full wall faces/roof bounds independently read.
X3 wrong default4m setbacks repaired from boundary source after actual1PDF+8unit
RED; fractional label rounding repaired after its own1PDF RED. Same source rules
reach snapshot/directDB; conflicts/invalid declarations reject, no tolerance
widening. Current177unit PASS; corrected actualAPI8PASS1FAIL72.85s. Original13
tests unchanged:10PASS3FAIL260.76s; compatibility98PASS1FAIL12.84s (legacy coverage
includes injected controls, NOT blanket no-mock acceptance). No errors/skips in
these completed cohorts. Prior wrong-argument test/9DB connection errors are
instrumentation/infra, not product RED; raw logs retained. Owned localDB restarted
only after verifying no listener; no Neon/Supabase or Cloud modification.
1042files stable per cohort; only named-argument test correction between cohorts.
Independent receipt scratch/report-compact-source-verified-20261020/receipt.json:
4actual sources, room/calculation parity, physical1:50 setback lines/labels,
previous wrong4m PDF rejected, floor-aware25fixture/system XY paths,88owned
project IDs absent. Integrity exit0 is NOT release PASS. Metadata edits follow.
Canonical-basic fullCAD ZIP/power readback passes; other two exports remain RED:
E-101 vertical dimension text14.50m covers switch anchor (owner confirmed;
4326expansions, not routing-budget exhaustion); E-201-Z03 needs continuation.
Original7m-front and1floor4bed2bath2car/50sqwah impossible-program expectations
remain RED, not silent shrink. A prior confirmed-room overlap is not resolved by
a later passing UUID variant; fixed-room constraints still need stable RED/repair.
Complete wall/non-room surfaces, compass, X3 typography/titleblock/road label,
all-document assumption display/business quantities/prices/full-suite/Ref80/
native/exact-SHA CI/Cloud/live remain OPEN. Human CAD editing DEFERRED.
No push/deploy/Actions upload; no overall CAD/X3/engineering acceptance.

## Current Ground-Coverage Checkpoint - 2026-10-19

Goal ACTIVE; approved RCA/RED-per-dependency sequence; full scope unchanged.
Read src/docs/outputs/PHASE28I_SOURCE_FOOTPRINT_MODEL_20261019.md.
X3 unordered mixed-floor fill repaired to source-owned ground ROOM COVERAGE,
not a complete building/slab envelope. Actual exterior walls remain unclosed;
wall/non-room surface gaps remain visible in PDF/metadata (needs_data).
Snapshot/directDB readers preserve floor/room/boundary/wall IDs and share typed
regions/holes/components. Invalid ownership/rings fail closed; no hull/bbox,
stair reservation fill, coordinate/scale/font/engineering/budget changes.
Genuine13unit RED + added2PDF RED and actual API/UI malformed-file RED precede
topology fix. Two separate UI blockers repaired after their own RED: absent X3
card and optional-export manifest omission (generic registered-contract binding).
Latest15unit PASS/API2FAIL5PASS; actual production-built UI1PASS16.0s proves
Generate/Preview/Download same bytes/hash and source geometry at true1:50.
39document checks,33manifest/Phase27,59frontend compatibility PASS. Annotation
289PASS60.15s/actual fullCAD3API PASS427.22s;20power sheets and3A-ARCH roads
reopened. Compatibility194+74PASS includes legacy injected controls, not blanket
no-mock acceptance; validation27PASS/API2FAIL8PASS30.92s. No errors/skips.
Independent receipt scratch/report-source-footprint-verified-20261019/receipt.json:
66.5m2 known ground rooms, altered-source/upper-floor/shrunk-PDF controls,
33recorded owned projects absent.1033source hashes stable per cohort; subsequent
checkpoint/docs/index edits explicit. Audit exit0 is integrity, NOT Goal PASS.
Building-setback/roof-lot remain RED. Complete floor/wall/stair surfaces, compass,
X3 titleblock/footer/road-label layout, full36report/business/full-suite/native/
Ref80/exact-SHA CI/Cloud/live remain OPEN. Human CAD edit DEFERRED, not PASS.
No migration/push/deploy/Actions upload; no overall X3 or construction approval.

## Previous Frontage Checkpoint - 2026-10-19

Goal ACTIVE; approved RCA/RED-per-dependency sequence, full scope unchanged.
Read src/docs/outputs/PHASE28I_SITE_FRONTAGE_REPAIR_20261019.md and prior site
validation/static-feedback packets. Three producer files repair outgoing
frontage flags, snapshot/direct-DB PDF road fallback (unknown width staysNone),
single ink per road and X3 true depth/fitting paper at unchanged1:50. Fresh
create/revise source and actual X3 metadataA1/50 proved; source coordinates,
plot/room/device/engineering values/fonts/routing budgets unchanged.
Genuine corrected4unit/9API RED and added2unit/2download number/page RED preceded
their fixes. Latest8unit PASS/API2FAIL10PASS46.83s; original building-setback/
roof-lot failures still RED. Validation27PASS/API2FAIL8PASS; legacy194+74PASS
includes injected controls, not all no-mock acceptance.39retained document
checks PASS. Annotation289PASS40.21s/actual fullCAD3API PASS386.19s;3A-ARCH
files have1source road each,20power sheets reopened;91recorded projects absent.
Actual visual inspection + independent retained-download checker newly confirms
X3_FOOTPRINT_TOPOLOGY RED in4actual PDF/source pairs (source ring crossing6,8m);
also invalid in6pre-repair sources. This is NOT fixed or full Unit/API/E2E
coverage. Do not claim X3 usable because road/scale checks pass. Add source-owned
floor/region rings/holes/components; never bbox/convex-hull away missing geometry.
Original36report rows plus this blocking dependency/full-suite/business/native/
Ref80/exact-SHA CI/Cloud/live remain OPEN. Original1:100oracle and mistargeted
legacy test-edit failures are instrumentation, NOT product RED; traces retained,
unrelatedA6/A7 restored, final diff X3-only.1025source hashes stable per cohort;
later metadata/test-only/doc changes explicit. No migration/push/deploy/Actions
upload. Human actual CAD edit DEFERRED, not PASS. Audit exit0 is integrity only.

## Previous Source-Truth Checkpoint - 2026-10-19

Goal ACTIVE; approved RCA/RED-per-dependency sequence, full scope unchanged.
Read src/docs/outputs/PHASE28I_SITE_CONSTRAINT_VALIDATION_20261019.md, preceding
SITE_ALIAS_REPAIR and STATIC_POWER_FEEDBACK packets. Explicit area conflicts
now require clarification; no setback clamp, nonpositive envelope rejected
before writes; corrected aliases/readiness and pending-confirmation generation
guard repaired. Actual revision422/9-table rollback and feasible7m source proved.
Latest27unit PASS; actual site API3FAIL7PASS31.31s,0errors/skips, exits0/1.
Frontage/building-setback/roof-lot containment remain RED. Previous5unit site
failures now pass. Compatibility194+74PASS includes old injected controls, NOT
blanket no-mock acceptance. Annotation289PASS44.18s/full actual CAD3API PASS406.06s,
20power sheets rechecked;74distinct recorded owned projects absent across runs.
Original5API fixture errors are NOT product RED; genuine12unit RED preceded
repair, corrected API8assertion RED is RETROSPECTIVE exact-old-source replay.
Additional overflow2unit/1JSON500 RED repaired. Missing shared module in BOTH
Docker layouts:2genuine import RED->2PASS after exact-module COPY; isolated
Python layout/value/deletion checks are NOT actual Linux/container/Cloud proof.
1021CAD/1022final-site source freezes stable during tests; later checkpoint-doc
edits explicit. No migration/renderer/font/scale/budget override. Historical
timeout stability/sanitary hash/all other report/business/full-suite/native/
Ref80/exact-SHA CI/Cloud/live remain OPEN. No push/deploy/Actions upload.
Human actual CAD edit DEFERRED, not PASS. Audit exit0 means integrity, not closure.

## Approved Dependency Sequencing - 2026-10-19

Direct user approval: fix a blocking dependency after its own documented RCA
and genuine RED, then execute downstream checks. This supersedes older wording
requiring the entire36row baseline before ANY production repair; it does not
waive any issue, safety/scale/source criterion, regression, native/live or release
gate. No mock/suppression/special-case fix. Keep unexecuted downstream checks OPEN.
Static landing feedback has actual RED in PHASE28I_STATIC_POWER_FEEDBACK_RED_20261019.md;
its bounded root repair may now proceed under original3.8M/64s/24plan caps.

## Static Landing Feedback RED - 2026-10-19

Goal ACTIVE. Read src/docs/outputs/PHASE28I_STATIC_POWER_FEEDBACK_RED_20261019.md.
Unpatched replay captures20actual E-201-Z05 requests; source/endpoint clear but
compulsory4mm landing_start lies inside fixed ink. Exact blocker owner UNKNOWN.
New actual-source unit1FAIL4PASS3.27s,0errors/skips; typed reflow feedback absent,
working/independent-clearance/invalid/sheet-budget controls pass.1016source hashes
unchanged; no production repair. First outer-only capture/importer error is
instrumentation, not product RED. Prior actual API2PASS1FAIL remains separate.
Keep3.8M/64s/24plans, all text/source/clearance; no blanket ValueError retries.
Full36baseline/caller/path-budget/legal-relayout/native/Cloud/business gates
OPEN. No push/deploy/Actions upload; human CAD edit DEFERRED, Goal not complete.

## Current Power Export Checkpoint - 2026-10-19

Goal ACTIVE. Read src/docs/outputs/PHASE28I_POWER_EXPORT_RED_20261019.md.
Actual unit289PASS44.65s/API2PASS1FAIL378.14s,0errors/skips. Two downloaded
ZIPs/all14power sheets retain source devices/names/links and measured1:100
overviews/1:50details; no native/Ref80/safety approval. Canonical-basic now
fails E-201-Z05,R-C-07-5,static-path ValueError bypassing existing typed joint
reflow. Retained frozen Basic separately fails64s; original3.8M/64s/24plans stay.
Two initial test-oracle mistakes preserved/corrected, not product RED. Reaudit
checks1014unchanged sources,4actual-file reader controls,8owned projects absent.
Old frozen report sanitary hash mismatch is not explained by fresh passes.
Full36baseline/production repair/full regression/exact-SHA CI/Cloud/native and
business documents remain OPEN. No push/deploy/Actions upload; human CAD edit
DEFERRED. Test static failure feedback without retrying invalid source/budget,
moving devices, shrinking text or weakening clearance. Existing25row gate stays.

## Parking Portal / UUID Entry RED - 2026-10-18

Goal ACTIVE. Read src/docs/outputs/PHASE28I_PARKING_ACCESS_RED_20261018.md.
Actual unit2FAIL6PASS/API1FAIL1PASS,0errors/skips: depicted1700mm car body versus
900mm optimistic nominal portal bottleneck; UUID-only inputs change exterior
entry Living->Parking without moving geometry. Source-order/door/body/readers
and explicit unwalled-boundary input control pass, NOT real vehicle/swept access.
Old31opening tests use stable uuid5 IDs and omit these predicates; their PASS
does not prove vehicle access or semantic determinism.1013source hashes unchanged;
8actual DXFs reopened;6owned projects absent. Intermediate UUID evidence-write
error retained as instrumentation, not engineering RED. R16-A201-3 PARTIAL_RED.
Required repair must source vehicle/entry/road intent, preserve explicit geometry,
handle open bays and separate pedestrian/vehicle access, and choose semantic/
geometric/site-based tie breaks rather than UUIDs. No fixed3000mm or car shrink.
Selected vehicle/profile, frame-height, street/turning/swept path and persisted
API/native/Cloud invariance still OPEN. Full36baseline incomplete.
No production repair/push/deploy/Actions upload; human actual CAD edit DEFERRED.


## Roof View Source Coordination RED - 2026-10-18

Goal ACTIVE. Read src/docs/outputs/PHASE28I_ROOF_VIEWS_RED_20261018.md.
Actual unit2FAIL8PASS/API2FAIL,0errors/skips: existing roof structure/footprint/
soffit source limitations absent from4elevations and2sections. Independent roof
XYZ/fascia/finite-cut and3geometry+3visibility reader controls pass, NOT bearing.
1011source hashes unchanged;12actual DXFs+3altered control copies reopened;
2owned projects absent. Source side fascia reaches5800wall-top in projection,
so a universal200mm visible-gap claim is not reproduced; support remains unproven.
R16-A401/A501 PARTIAL_RED for disclosure only. Required work: preserve visible
source-owned limitations and independently resolve physical host/bearing/roof/
wall/slab assemblies; warning text alone cannot close the original physical issue.
No invented columns, eave lowering or fascia-as-beam claims. Component nominal
1:50 note checks do NOT prove final viewport/paper/native scale/readability.
Full36baseline/production repair/full regression/exact-SHA CI/Cloud remain OPEN.
No production source change/push/deploy/Actions upload; human CAD edit DEFERRED.


## Pump Main / Branch Role RED - 2026-10-18

Goal ACTIVE. Read src/docs/outputs/PHASE28I_PUMP_ROLE_RED_20261018.md.
Actual unit9FAIL5PASS/API3FAIL,0errors/skips: original main25/branch20 and
explicit32/20,32/25 lose main at calculator; model/PDF Main supply prints branch.
Source fixture/flow/tank/power and2deleted-cell controls pass, not pipe sizing.
Old numeric tests compared branch on both sides: retained sanitary56PASS/API2PASS
cannot detect this role defect.1009source hashes unchanged;17actual RED PDFs
reopened,6owned projects absent; retained2PDFs/2owned projects independently checked.
Initial quantity-reader KeyErrors were test instrumentation, logs retained.
R16-PUMP-2 PARTIAL_RED. Required repair: normalize old/nested inputs with provenance,
retain separate main/branch/riser in calculator/ledgers/all consumers; main nominal
must equal source, never hardcode25/32 or enlarge fixture branches to fix the label.
Actual ID/catalog/material/class, velocity authority, pressure/losses/head/curve
remain OPEN; requested nominal values and preliminary20m head are NOT approved.
Full36baseline incomplete; no production repair/push/deploy/Actions upload.
Human actual CAD edit DEFERRED; original scale/truth/business/Cloud gates stay.



## Solar Source Warning RED - 2026-10-18

Goal ACTIVE. Read src/docs/outputs/PHASE28I_SOLAR_SLD_RED_20261018.md.
Actual unit2FAIL9PASS/API2FAIL1PASS,0errors/skips: ready and installed retain
roof/string/MPPT warnings in source/metadata but omit all3from actual PDF pages.
None/target energy/panel/intent/raw+persisted BOQ and5reader controls pass, NOT
approved PV capacity/manufacturer/utility/roof safety.1007source hashes unchanged;
14actual PDFs+3altered reader-control copies reopened;12owned projects absent.
Two intermediate font-control failures were test instrumentation, logs retained,
not product RED. Prior SLD rerun unchanged4FAIL5PASS/API2FAIL;11PDFs reopened.
R16-E601-2 PARTIAL_RED: actual usable roof, selected string/inverter/service/
protection/utility and wrong-source AC eligibility remain OPEN. Required repair
must expose every existing source limitation with readable>=2.5mm declared cap
height, preserve none/ready/installed and all quantities, then prove actual
downloads/native/live; never invent ratings or resize PV to a report constant.
Full36baseline incomplete; no production repair/push/deploy/Actions upload.
Human actual CAD edit DEFERRED; original source/scale/business/Cloud gates stay.

## Roof Host Identity Transport RED - 2026-10-18

Goal ACTIVE. Read src/docs/outputs/PHASE28I_ROOF_HOST_RED_20261018.md.
Actual unit2FAIL5PASS/API2FAIL,0errors/skips: existing RoofPlane.floor_id survives
immutable snapshot hydration but is omitted by export plane mapping, for null
and explicit actual-floor input states. Actual roof face/edge/area/dimension
controls and3wrong-host/missing/duplicate reader controls pass. Explicit FK
association is an owned test-DB input variation, NOT pure UI, historical input,
production fix or engineer/bearing approval.1005source hashes unchanged;6actual
DXFs reopened; full fresh sources/snapshots bound;4owned projects absent.
R16-A301-1 PARTIAL_RED; actual per-storey host regions, supports/load path and
section/roof/wall XYZ still OPEN. Preserve null as unknown, never guess columns
or lower eaves to hide a gap. No DB migration inferred from this existing field.
Full36baseline incomplete; no production repair/push/deploy/Actions upload.
Human actual CAD editing stays DEFERRED; original scale/truth/document gates stay.

## Four-Direction Site / Facade RED - 2026-10-18

Goal ACTIVE. Read src/docs/outputs/PHASE28I_ORIENTATION_RED_20261018.md.
Definitive actual unit4FAIL9PASS/API4FAIL,0errors/skips: actual access-containing
road normal is180deg opposite declared FRONT for N/E/S/W. Real north/title/
emitted-wall XYZ/baseline/site numbers and5corruption controls pass. Runtime
orientation propagates correctly using canonical site.front_orientation;
initial site.orientation API variations were invalid test setup, NOT proof of
requested-direction RED or a product mapper bug. Original logs/audit failure
retained.1003source hashes unchanged;17actual DXFs reopened; full fresh source/
revised spec/runtime values bound;12exact-owned projects across3runs absent.
R16-A101-2 PARTIAL_RED. Shared frontage/layout/entrance/road/setback/facade frame
needs coordination, not arrow-only reversal or cosmetic title swap. Final
package WCS/native scale/all facade/hidden-line/roof support still OPEN.
Full36baseline incomplete; no production repair/push/deploy/Actions upload.
Human actual CAD editing DEFERRED; all earlier engineering/document gates stay.

## Sourced Stair Approach RED - 2026-10-18

Goal ACTIVE. Read src/docs/outputs/PHASE28I_STAIR_APPROACH_RED_20261018.md.
Actual unit2FAIL6PASS/API2FAIL,0errors/skips: lower/upper floor_access landings
have0source nonprivate surface contact versus1000mm source-profile width;
nearest gaps2000/4684.8266mm. Stair source-edge/arrow/label ink and isolated bbox/
rigid-translation reader controls pass, NOT full physical route/native approval.
Room-only circulation and reserved shaft do not source the missing corridor.
Do not fill with building bbox or guess a porch/doorway. Legitimate future
source-backed non-room floor regions must be supported, not forced into rooms.
1001source hashes unchanged;6actual DXFs reopened; complete fresh API source
hashes/IDs checked and4owned projects absent. R16-A201-1 now PARTIAL_RED; upper
physical source gap supplements existing private-transit RED. Wall/door/obstacle/
headroom/street/vehicle/full-path gates remain OPEN. Full36baseline incomplete;
no production repairs/push/deploy/Actions upload; human CAD edit DEFERRED.

## RCP Control Convention RED - 2026-10-18

Goal ACTIVE. Read src/docs/outputs/PHASE28I_RCP_CONTROL_CONVENTION_RED_20261018.md.
New actual unit2FAIL4PASS/API1FAIL1PASS,0errors/skips:17source-matched links
are LINE with zero chord departure, not the requested curves. Effective BYLAYER
dash[.5,.25]/0.18mm already passes; initial solid hypothesis contradicted, no
fabricated dash RED. Two entity/layer sensitivity controls retain actual IDs/
anchors.999source hashes matched;8actual DXFs reopened,4owned projects absent.
Prior RCP8unit/2API rerun unchanged2FAIL6PASS/1FAIL1PASS and numeric collisions
remain. Geometric curvature/pattern checks are NOT native printed dash/scale,
physical cables or three-way/stair approval. SLD checkpoint below remains.
Full36baseline/production repairs/full regression/exact-SHA CI/Cloud OPEN.
No production code change/push/deploy/Actions uploads; human CAD edit DEFERRED.

## Actual SLD PDF RED - 2026-10-18

Goal ACTIVE. Read src/docs/outputs/PHASE28I_SLD_PDF_RED_20261018.md.
Actual unit4FAIL5PASS and real API2FAIL,0errors/skips, exits1/1. Both phases
retain21circuits and all17detail fields; numeric parity is not safety approval.
All408measured principal/detail spans per API PDF have embedded-font declared
cap height1.1853mm versus2.5mm minimum;20of21printed branch starts do not join
their actual phase bus ink. This is schematic PDF evidence, NOT installed
wiring/current E-601 CAD/native proof. Independent audit reopened11actual PDFs,
checked998unchanged source files and6exact-owned projects absent. Initial
None-width oracle error and earlier limited-ID text check remain historical.
Require actual bus taps/ports, readable principal/detail text and pagination
without hiding circuits, changing values or treating crossings as junctions.
Full36baseline, production repair, full regression and exact-SHA CI/Cloud remain
OPEN. Human actual CAD editing DEFERRED; no push/deploy/Actions upload.

## Panel Consumer And Actual Documents UI RED - 2026-10-18

Goal ACTIVE. Read src/docs/outputs/PHASE28I_PANEL_CONSUMER_UI_RED_20261018.md.
Actual source/CAD/XLSX retain21circuits; parity/layout/sensitivity controls pass,
NOT safety/eligibility approval. Installed reader1P rejects empty inlineStrA14;
3P parses but actual web preview exposes only4of21circuits/no continuation or
totals. Unit1FAIL11PASS, real API1FAIL1PASS and production-built Documents UI
2FAIL,0errors/skips. UI variation uses real API phase revision/design, not a
claimed pure-UI setup. Actual downloads=Blob=manifest. Both XLSX summaries lack
cached formula values; parser, preview paging/truncation and caching are separate
issues.14actual CAD/workbook pairs reopened;9owned projects/3browser users absent.
996source freezes bound; initial NumPy-bool evidence error is NOT product RED.
Required fix: compatible blank-cell serialization + observable parser errors,
all-source worksheet/column access and verified formula-result display, retaining
formulas/centred readable cells and no invented physical ways. No repair starts
before full36baseline gate; no production change/push/deploy/Cloud acceptance.

## RCP RED And User PDF Recovery Checkpoint - 2026-10-18

Goal ACTIVE after explicit continuation; earlier paused observation is history.
Read src/docs/outputs/PHASE28I_RCP_RED_20261018.md: unit2FAIL6PASS and actual
API1FAIL1PASS, no errors/skips. Vertical dimension lines cross their own numeric
text bounds on both floors; values match source. Exact17control edges and four
reader corruption controls pass, NOT physical wiring/stair/native acceptance.
Six actual DXFs reopened,990source hashes unchanged before docs edits; four
owned projects absent. R16-E101102-2 now PARTIAL_RED, full36baseline incomplete.
User now confirms web PDF opens/downloads again: USER_REPORTED_RECOVERED /
INTERMITTENT_CAUSE_UNKNOWN, not a code-fix or historical/Cloud PASS. Retain all
PDF/CI regression gates, no need to force the user to reproduce. No production
repair/push/deploy this checkpoint; human CAD edit remains DEFERRED.

Same-day A-301 continuation: read src/docs/outputs/PHASE28I_ROOF_RED_20261018.md.
Roof unit1FAIL5PASS and real API1FAIL1PASS, no errors/skips:13.08m own-line/text
bbox collision. Actual frozen face/edge/area/dimension controls plus four reader
corruption controls pass, NOT host/support design or native paper acceptance.
Eight actual DXFs reopened,992source hashes unchanged, two owned projects
absent. Actual RCP/roof zoom images inspected, no canonical house replacement.
No production engineering repair/full36baseline/CI/Cloud/deploy completion.

## CAD / Documents / Second-Brain Entry Points

- New web PDF incident checkpoint2026-10-18 (human report17Oct): read
  `src/docs/outputs/PHASE28I_WEB_PDF_INCIDENT_20261018.md`.
  Add R17-PDF-1/2 andR17-REG-1 to original33R16rows,36tracked rows total.
  Actual local dev6PASS and production-build6PASS,22PDFpages each, independent
  parse/hash/resize/ink/reopen;6owned accounts/projects absent per run. New CI
  gate module2FAIL6PASS exposes absent post-deploy commands, not runtime cause.
  Public viewer/worker match local built bytes; other runtime/old-file/user-URL
  identity and actual Cloud execution UNKNOWN. Incident NOT_REPRODUCED, CAD
  download UNTESTED. No production viewer/download fix/deploy or full Goal PASS.

- Latest sanitary assertion baseline2026-10-17: read
  `src/docs/outputs/PHASE28I_SANITARY_RED_20261017.md`.
  Current writer own-label overlap, reader same-owner exemption and CW/DR
  monochrome identity reproduced: unit8FAIL9PASS; real API P component2FAIL,
  0errors/skips.986source hashes matched;4owned projects independently absent.
  Retained26ordinary routes+3P401risers and8serialized DXF scale controls pass
  only their bounded scope. Not full exported/native CAD, hydraulic safety,
  full33baseline, production repair, CI/Cloud/deploy or Goal PASS.

- Latest architectural baseline2026-10-16: read
  `src/docs/outputs/PHASE28I_ARCHITECTURAL_RED_20261016.md`.
  Recorded-source andfresh real API counter/door sweep tests both assertion RED.
  Source7cases1FAIL6PASS; API3cases1FAIL2PASS. Dimension numeric/endpoint/block
  text controls and4reader corruption controls PASS, not paper/native proof.
  Ten saved partial DXFs reopened;983source hashes matched;3owned projects
  independently absent.33-row coverage register updated. No full baseline,
  engineering production repair, whole CAD/native/Cloud/CI/deploy or Goal PASS.

- Latest stair/report coverage checkpoint2026-10-16: read
  `src/docs/outputs/PHASE28I_STAIR_RED_AND_ISSUE_COVERAGE_20261016.md`.
  Four new real-placement unit RED +four real API/PostgreSQL RED expose absent
  stair lights/control targets on both floors. Two bedroom/bathroom one-light
  controls PASS. Full source module17cases15FAIL2PASS;981source hashes matched;
  four exact-owned projects independently absent after cleanup. Complete33-row
  coverage inventory is written, execution remains partial. No production fix,
  new CAD/native/browser, CI/Cloud/deploy or Goal PASS in this continuation.

- Latest real-browser checkpoint2026-10-16: read
  `src/docs/outputs/PHASE28I_REAL_BROWSER_RED_20261016.md` first.
  Actual UI login/Brief/Run/normal Konva gives1assertion-RED case (5source/
  layout predicates), not a shim.5of6room-name/area bounds overlap. Same UI
  generates/previews2distinct PUMP pages and downloads exact Blob/hash bytes;
  not all-document/safety/Cloud PASS. CI wiring golden guard1FAIL: new browser
  command not yet invoked by post-deploy job.980source hashes matched during
  final run;6owned browser accounts/projects independently verified deleted.
  Prior26unit+10API baseline remains. Full33baseline, root repairs, CI/Cloud/
  native/regression/historical-hash/business gates OPEN; human edit DEFERRED.

- Latest site/PUMP baseline2026-10-16: read
  `src/docs/outputs/PHASE28I_SITE_PUMP_BASELINE_20261016.md` first.
  Combined28unit/12API cases:26+10assertion FAIL,4bounded controls PASS,
  0errors/skips; pre/post977-source-file freeze matched.20new owned projects
  independently deleted. Explicit lot50sqwah becomes runtime80 from alias loss;
  setback value/provenance/clamp, duplicate frontage and roof over-lot defects
  reproduced. NEW real API PUMP PDF generated/downloaded/rendered;8numeric
  rows/page bounds pass, actual-ID/pressure/curve and complete document checks
  remain OPEN. Full33baseline/E2E/production repair/CI/Cloud/deploy OPEN.
  Older11+6RED checkpoint below is superseded, not36new unique issues.

- Current RED checkpoint2026-10-16: read
  `src/docs/outputs/PHASE28I_REPORT_RED_BASELINE_20261016.md` first.
  Actual11unit +6real API/PostgreSQL assertion failures,0errors/skips, exit1;
  wire minimum/pump membership/implicit AC/private-room transit reproduced.
  All15owned projects independently verified deleted. No production repair,
  full baseline/E2E/CI/Cloud/deploy. User confirms original PUMP PDF unavailable:
  NEW actual product PDF + explicit assumptions required, historical identity
  remains NOT_REPRODUCED, never guessed safety PASS. Goal ACTIVE; sequential
  report-wide gates and remaining33issue criteria unchanged. Older unrun/source
  checkpoints below are historical. Human CAD editing remains DEFERRED.

- Source RCA continuation2026-10-16: read
  `src/docs/outputs/PHASE28I_REPORT_SOURCE_RCA_20261016.md`.
  Geometry enrichment drops declared wire minimums (16retained circuits) and
  converts routing fallback rooms into pump membership. Source access defects
  confirmed;17room-local control edges and actual native pipes contradict two
  blanket report inferences. Exact PUMP PDF/authority/remaining RCA still OPEN.
  Goal tool now ACTIVE after user continuation; keep sequential red-first gates.

- STOP protocol2026-10-16 supersedes "optimize planner next": read
  `src/docs/outputs/PHASE28I_REPORT_20261016_ROOT_CAUSE_PLAN.md` first.
  Original16-item Obsidian report is mapped to33measurable issue rows plus
  existing export/hash/document blockers. Context/RCA/new RED gates must
  precede production changes; no reviewers/subagents/core mocks/fake green.
  Exact PUMP PDF/source and several causal edges are still OPEN.
  Earlier Goal tool state usageLimited; now ACTIVE, not completed. Prior289local
  annotation checks are not report acceptance; Basic generation still fails.

- Latest2026-10-16: A2/true100 per-sheet producer/native/live consumer contract
  implemented;1220local tests PASS110.07s, no skips. Native retained wet-core
  dimension fix c8fdc9b0 passes46pages/all scale/table/drafting checks. Basic A2
  complete export STILL FAILS joint-planner64second cap even serial,117.875s,
 970565/3800000states. No complete Basic ZIP or A2 native proof. Read newest
  28I-PLAN and PHASE28I_A2_OVERVIEW_REVIEW_20261016.md. Keep budget/clearance/
  source unchanged; optimize planner next. No push/deploy/Goal/global PASS.

- Newest human decision2026-10-16: Basic E-201 uses a larger physical sheet
  and true1:100, retaining0.5mm overview-circle clearance. A2 landscape for
  linked power overviews that cannot fit A3 at1:100; A3/default and1:50 details
  unchanged. Actual plot/media/native/Cloud consumers need the same contract.
  Read newest28I-PLAN; implementation in progress, older pending-choice notes
  below are history. Wet-core dimension fix frozen export c8fdc9b0 truth PASS;
  current broad/native/API/deploy/live and historical exact sanitary RCA OPEN.

- Latest2026-10-16 verification:1004regression checks PASS; complete frozen
  wet-core ZIP current-reader truth845PASS; AutoCAD46pages opened/audited/plotted.
  Scale/table numbers PASS but E-201 dimension3000 intersects source wall and
  native drafting remains FAIL. Basic0.397562mm circle gap awaits human choice.
  Full current API matrix/Solar/cloud/live and exact sanitary RCA remain OPEN.
  Read newest28I-PLAN/RCP density review; no deploy/global PASS or new clearance
  permission. Do not replace canonical vault house images with this variant.

- Current2026-10-16 detail-density continuation:1001current regression checks
  PASS; preceding actual4case API matrix1PASS3FAIL. Basic1:150 cannot preserve
  0.5mm gap (maximum0.397562mm), pending human scale/sheet-versus-buffer choice.
  Wet-core E-201 now completes; its43label detail needs source-zone splitting,
  implemented and undergoing complete replay. Read latest28I-PLAN and RCP
  density review. No source/scale/clearance changes beyond explicit approval.

- Human approval2026-10-16:0.5mm buffer ONLY around schematic overview circles;
  actual radii/positions/scale/numbers unchanged. Text/rectangles and detail
  routing retain1mm. Test real DXF distances, no ink/shared-trunk bypasses.
  Read latest28I-PLAN and PHASE28I_RCP_DENSITY_REVIEW_20261016.md. Work remains
  ACTIVE/NEEDS_EVIDENCE, not deployed/native/global PASS.

- Current2026-10-16 bounded CAD scope and sanitary order evidence:
  `src/docs/outputs/PHASE28I_SANITARY_ORDER_REVIEW_20261016.md`.
  Order-only annotation/hash defect reproduced;52sanitary tests,2artifact
  parity controls and1actual complete-source API case PASS. Historical exact
  hash RCA and3density variants remain OPEN; no deploy/global PASS. Human CAD
  editing is user-DEFERRED, not PASS. Goal resumed after paused amendment.

- Latest2026-10-15 variation/native-coverage checkpoint:872annotation/truth tests,
  144electrical model tests and4generator variations PASS. Native variation2
  scale remains FAIL on two sparse-source zones; do not waive both-axis proof.
  Fixed Excel script's chunk-descriptor/zero-page3P false green; native coverage
  now1P3pages/3P5pages. Current frozen API-source native40PASS, only E201/E202
  images changed. Read PHASE28I_VARIATION_AND_EXCEL_COVERAGE_REVIEW_20261015.md;
  all broader live/human/business/cost gates remain OPEN.

- Latest2026-10-15 E local-bank checkpoint: original4placement failures fixed;
  866tests PASS, same-ZIP corrected room consumer PASS, fresh native40checks
  PASS. Six power images updated in existing vault notes; other34PNG hashes
  unchanged. Read PHASE28I_LOCAL_SOURCE_BANKS_REVIEW_20261015.md. Full Goal/
  live/human/business-document/cost gates remain OPEN. Older counts below
  are historical, not current failures. No push/deploy/phase/LOD350 PASS.

- Current2026-10-15 P joint-leader checkpoint: local native40drafting/scale/table
  checks PASS, source proof JSON unchanged. Four E local-bank tests still FAIL;
  do not infer visible staircase/Ref80/live/phase closure from native PASS.
  Read PHASE28I_SANITARY_JOINT_LEADER_REVIEW_20261015.md and newest28I-PLAN.

- Human clarification2026-10-15: protect dimension/scale numerals from leaders;
  allow separated banks and leave already-readable top/bottom layouts alone.
  Read the newest28I-PLAN amendment before applying staircase rules globally.

- Latest human correction2026-10-15: names and landings must visibly step in
  local groups near source regions (S__18317318.jpg), not tiny offsets on far
  viewport rails. Four new actual-DXF regression cases currently FAIL; read
  the newest28I-PLAN amendment. Do not confuse line clearance with name pitch.

- Latest human amendment2026-10-14 requires ordered staircase external leader
  banks with physical paper ink separation. Perpendicular crossings are allowed,
  shared/crowded parallel spans are not. Read the newest Goal/28I-PLAN amendment;
  prior local native PASS does not prove this newly added criterion.

- Read `src/docs/50_LLM_WIKI/CAD_DOCUMENT_SKILL_ROUTING.md` for the mandatory
  task-to-skill links (CAD, graphs, Canvas, PDF, XLSX, live tests and native UI).
- Read `src/docs/50_LLM_WIKI/AGENT_GRAPH_TOOLING.md` and `CONTEXT_ROUTER.md`;
  refresh stale CodeGraph/docs graph/local agent RAG against the canonical
  dirty worktree, not a different checkout or HEAD alone.
  Latest graphs replace old caches in place. Check the reported root is
  S:/Linux_Work/SCAFFOLD_canvas_detail for Phase28I; reject another checkout's
  index and historical graph reports as current context.
- Read `src/docs/policies/INGECAD_066_REFERENCE_POLICY.md` and its pinned
  manifest before using IngeCAD reference material. This is deferred follow-up,
  not a runtime dependency, an IngeTrazo replacement or LOD350 certification.
- Latest human instruction2026-10-13 for Phase28I: Artesia tests and self-reviews;
  do not call Claude, GLM, separate ChatGPT reviewers or subagents. Keep all
  source, regression, native/live, evidence and acceptance gates unchanged.
- Human amendment2026-10-14 permits minor annotation-leader crossings and
  imperfect cosmetic alignment if names stay readable and targets unambiguous.
  Read the amendment in28I-PLAN/Goal before changing producer or test contracts.
  Wire connectivity, source names/values, scale, unreadable text and wrong
  anchors remain hard failures; native/live evidence is not waived.


> **อ่านไฟล์นี้ก่อนเริ่มทำงานใดๆ** — Cipher + SubAgents ต้องปฏิบัติตามกฎทุกข้อ

---

## 📁 File Placement Policy

```
ไฟล์ประเภทใด → วางที่ใด (ห้ามผิดที่)
```

| File Type | Destination | Example |
|-----------|-------------|---------|
| **Documents, Specs, Plans, Knowledge** | `src/docs/` | `BIM_EXECUTION_PLAN.md`, `standards.md` |
| **Scratch, Test Scripts, Search Results** | `scratch/` | `find_prompts.ps1`, `*_results.txt` |
| **Frontend (React/TS/CSS)** | `src/frontend/` | `.tsx`, `.ts`, `.css`, `package.json` |
| **Backend API (FastAPI/Go/Rust)** | `src/backend/` | `.py`, `.go`, `.rs`, `main.py` |
| **AI / RAG / Agentic / COT / NLP** | `src/ai/` | `rag_service.py`, `llm_parser.py`, `mcp_spec` |
| **Database (Schema, Migrations, Seeds)** | `src/database/` | `.sql`, `migrations/`, `seeds/` |
| **Infrastructure / CI/CD / Terraform / K8s** | `src/deploy/` | `terraform/`, `k8s/` |
| **Docker (Build Configs)** | `Docker/` | `Dockerfile.*`, `nginx.conf` |
| **Docker Compose (Dev Orchestration)** | Project root | `docker-compose.yml` |
| **Shared Libraries / Utils** | `src/shared/` | Common types, helpers, constants |

IngeTrazo reference adoption and missing product capabilities are tracked in
`src/docs/policies/THIRD_PARTY_2D_REFERENCE_POLICY.md`, section
`File Policy: SCAFFOLD Capability Gaps` (GAP-IG-01 through GAP-IG-08).
Read it with Phase 28I plan section 6.7. Imported reference files are not
implemented features; keep deferred capabilities separate from active work.

---

## 🏗️ Full Project Layout

```
S:\Linux_Work\SCAFFOLD\
│
├── AGENTS.md                    ← 📖 นี่คือไฟล์นี้ — อ่านก่อนเสมอ
├── README.md                    ← Project intro (human-facing)
├── docker-compose.yml
├── .env.example
├── .gitignore
├── .dockerignore
│
├── Docker/                     ← 🐳 Docker Build Configs (Dockerfile, nginx)
│
├── .github/                    ← 🔄 CI/CD Workflows (GitHub Actions)
│   └── workflows/
│
├── src/
│   ├── frontend/                ← 🎨 React / TypeScript / Tailwind
│   │   ├── src/components/
│   │   ├── src/pages/
│   │   ├── src/hooks/
│   │   ├── src/services/
│   │   └── src/types/
│   │
│   ├── backend/                 ← ⚙️ API Server (FastAPI / Go / Rust)
│   │   ├── app/api/
│   │   ├── app/core/
│   │   ├── app/models/
│   │   ├── app/services/
│   │   └── app/middleware/
│   │
│   ├── ai/                      ← 🧠 AI / RAG / Agentic / COT / NLP
│   │   ├── rag/
│   │   ├── mcp/
│   │   ├── parsers/
│   │   ├── knowledge/
│   │   └── pipelines/
│   │
│   ├── database/                ← 🗄️ Schema / Migrations / Seeds
│   │   ├── migrations/
│   │   ├── seeds/
│   │   └── schemas/
│   │
│   ├── deploy/                  ← 🚀 Infrastructure Code (Terraform, K8s)
│   │   └── infra/
│   │
│   ├── shared/                  ← 📦 Shared Libraries / Types / Utils
│   │   ├── types/
│   │   ├── utils/
│   │   └── constants/
│   │
│   └── docs/                    ← 📚 เอกสารทั้งหมด (Specs, Plans, Knowledge)
│       ├── domain/              ← Domain Knowledge (standards, catalogs, rules)
│       ├── models/              ← Data Models
│       ├── pipelines/           ← NLP → BIM Pipelines
│       ├── outputs/             ← Output Templates
│       ├── examples/            ← Usage Examples
│       └── rag_knowledge/       ← RAG Knowledge Base
│
└── scratch/                     ← 🧪 Test Scripts, Search Results, Temporary
    ├── *.ps1
    ├── *.bat
    ├── *_results.txt
    └── Makefile
```

---

## 🔧 Tech Stack (by folder)

| Folder | Default Tech | Alternatives |
|--------|-------------|--------------|
| `src/frontend/` | React + TypeScript + Tailwind | Vue, Svelte |
| `src/backend/` | Python FastAPI | Go, Rust |
| `src/ai/` | Python + Gemini + FAISS | LangChain, LlamaIndex |
| `src/database/` | PostgreSQL (Supabase) | SQLite (dev) |
| `src/deploy/` | Terraform + K8s | Infrastructure scripts |

---

## 📏 Naming Conventions

| Type | Convention | Example |
|------|-----------|---------|
| Files | `snake_case.md` | `load_calculator.py` |
| Folders | `kebab-case/` or `snake_case/` | `rag-knowledge/` |
| Docs | `UPPER_SNAKE_CASE.md` for specs | `BIM_EXECUTION_PLAN.md` |
| Components | `PascalCase.tsx` | `ChatBubble.tsx` |

---

## 🚫 Forbidden

### IngeTrazo 2D Reference Policy

- A pinned IngeTrazo 2D reference snapshot is stored at `src/shared/third_party/ingetrazo_2d/`.
- Read `src/docs/policies/THIRD_PARTY_2D_REFERENCE_POLICY.md` and the snapshot's `UPSTREAM_MANIFEST.json` before using it.
- Preserve upstream GPL-3.0-or-later notices, copyright, LICENSE and exact source bytes. This vendored reference is an explicit exception to ordinary document placement: upstream documentation stays beside upstream code for provenance.
- The snapshot is reference material, not an activated SCAFFOLD runtime dependency. Direct incorporation or distribution must satisfy the upstream license and be reviewed separately.
- Upstream model units are metres; SCAFFOLD CAD model units are millimetres. Do not import scale, prices, engineering values or project geometry as product truth.
- 3D models/exporters remain deferred. Mixed model/viewport support is marked `SHARED_REFERENCE` in the manifest; its presence does not enable 3D features.

- ❌ ห้ามสร้างเอกสารนอก `src/docs/`
- ❌ ห้ามสร้าง test/utility scripts นอก `scratch/`
- ❌ ห้ามปน AI code กับ backend code — AI ต้องอยู่ใน `src/ai/`
- ❌ ห้าม hardcode secrets (API keys, tokens) — ใช้ `.env` เท่านั้น
- ❌ ห้ามใช้ placeholder / TODO / stub — ต้อง complete implementation

---

## 🤖 Agent Execution Rules

1. **อ่าน `AGENTS.md` ก่อนเริ่มงานทุกครั้ง**
2. **Cipher** = orchestrator — delegate reading → gemini-reader, coding → deepseek-coder
3. **SubAgents** = specialist — ทำงานตาม task ที่ได้รับเท่านั้น ห้ามออกนอก scope
4. **Documents → `src/docs/`** — ทุกไฟล์ spec/plan/knowledge
5. **Code → `src/<folder>/`** — ตาม file placement policy ด้านบน
6. **Scratch → `scratch/`** — test scripts, search results, temporary files
7. **Continuous Context Crosscheck** — ก่อนวางแผน/แก้โค้ด/รีวิว/ส่งมอบทุกครั้ง ต้อง crosscheck งานปัจจุบันกับ active GSD phase artifacts (`SPEC.md`, `CONTEXT.md`, `PLAN.md` ถ้ามี), `.planning/ROADMAP.md`, `.planning/STATE.md`, `src/docs/SECOND_BRAIN_AGENT_OS.md`, operating contracts/workflows ที่เกี่ยวข้องใน `src/docs/50_LLM_WIKI/`, และเอกสาร BIM Native ที่เกี่ยวข้องใน `src/docs/BIM native Series/` รวมถึง `src/docs/SCAFFOLD_BIM_NATIVE*.md` หาก scope แตะ BIM/domain behavior
8. **Post-Compaction Re-read** — หลัง session compaction หรือ context reset ทุกครั้ง ต้องอ่านไฟล์ critical context ใหม่ก่อนทำงานต่อ: `AGENTS.md`, active GSD `SPEC.md`/`CONTEXT.md`/`PLAN.md`, `src/docs/SECOND_BRAIN_AGENT_OS.md`, `src/docs/DEEPSEEK_ROLE_CONTRACT.md`, `src/docs/OBSIDIAN_OPENCODE_SECOND_BRAIN.md`, `src/docs/REPO_INTEGRATION_PLAN.md`, operating contracts/workflows ที่เกี่ยวข้องใน `src/docs/50_LLM_WIKI/` (เช่น `ecc-to-scaffold-workflows.md`, `matt-pocock-skill-selection.md`, `gpt-reviewer-operating-contract.md`, `claude-opus-operating-contract.md`, `repomix-context-packer.md`, `jcode-runtime-adapter.md`), `C:\Users\Welcome\.config\opencode\skills\cipher-assistant\SKILL.md`, `C:\Users\Welcome\.config\opencode\skills\ecc-coding-core\SKILL.md`, `C:\Users\Welcome\.config\opencode\skills\deepseek-tui-integration\SKILL.md`, และเอกสารของ external coding skill อื่นที่ติดตั้งใช้งานอยู่ในขณะนั้น
9. **Subagent Prompt Quality Gate** — ก่อนส่งงานให้ SubAgent ทุกครั้ง Cipher ต้องสร้าง prompt ที่มีอย่างน้อย: objective, current GSD phase + canonical refs, exact files/dirs to read, allowed folders, forbidden folders, constraints/guardrails, expected output schema, verification commands หรือ verification evidence, confidence flag, และ explicit instruction ว่า `AGENTS.md` ต้องอ่านก่อนเสมอ; สำหรับ DeepSeek ให้ยึด `src/docs/DEEPSEEK_ROLE_CONTRACT.md` §5 และ §8 เป็น prompt contract ห้ามส่ง prompt สั้นๆ คลุมเครือแบบ bare “review this” หรือ “fix this”
10. **Review Packet Evidence Gate** — ทุก code/config deliverable ต้องมี acceptance contract + review packet ตาม `src/docs/governance/REVIEW_PACKET_CONTRACT.md` ก่อน reviewer PASS; ถ้าหลักฐานไม่พอ reviewer ต้องตอบ `NEEDS_EVIDENCE` ไม่ใช่ PASS
11. **Live Acceptance Trigger** — If work touches Brief, Canvas, Documents, export/package, or auth/account-isolation pipeline acceptance, the worker and reviewers must read `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md` and `src/docs/governance/REVIEW_PACKET_CONTRACT.md`; `200 OK` alone is not acceptance without data-lineage, UI, file-open, and isolation evidence.

---

## 🔍 3-Layer Code Review Gate (MANDATORY)

> **ทุกครั้งที่ `deepseek-coder` ส่งมอบโค้ด — ต้องผ่าน review gate นี้**

```
deepseek-coder → [GLM 5.1 — ตรวจหนัก] → [GPT — ยืนยัน] → Cipher
                      ↓ FAIL                    ↓ FAIL
              back to deepseek-coder    back to deepseek-coder
```

### Layer 1: GLM 5.1 — Primary Strict Reviewer
- **Wrapper:** `scratch/invoke_glm_reviewer.ps1`
- **API:** ZhipuAI Open Platform (bigmodel.cn)
- **Model:** GLM-4 / GLM 5.1 Coding Plan
- **Role:** จับปัญหาให้หมด — completeness, logic, standards, robustness, performance
- **Behavior:** ห้ามเขียนโค้ด ห้ามแก้ ห้ามแนะนำนอก scope → review only
- **If FAIL:** Cipher ส่งกลับไป `deepseek-coder` ทันที (ไม่ต้องรอ GPT)
- **If PASS:** ส่งต่อให้ GPT verify

### Review Gate Invariant — GLM PASS Is Not Final
- **Scope:** ใช้เฉพาะ code deliverable จาก `deepseek-coder` เท่านั้น ไม่แตะ `gemini-reader`, OCR, GSD planning, docs-only, หรือ advisor loops
- **Ownership:** GLM เป็น reviewer เท่านั้น; **Cipher เป็น orchestrator ที่ต้อง route ต่อเอง**
- **Invariant:** `GLM PASS` หมายถึง "อนุญาตให้ไป GPT" เท่านั้น — **ห้ามถือว่าเป็น final delivery**
- **Delivery Blocker:** ถ้าไม่มีหลักฐาน `GPT PASS` ใน review gate log → Cipher ห้ามส่งมอบ code deliverable ให้นายท่าน
- **Required Final Checklist:** ทุกงาน code ต้องรายงาน `GLM primary review`, `GPT secondary verification`, `Opus UX review` (ถ้าเป็น frontend), และ `Delivery` status

### Layer 2: GPT Reviewer — Verification Gate
- **Agent:** `chatgpt-reviewer` (OpenAI GPT-5.5)
- **Fallback:** `scratch/invoke_gpt_reviewer.ps1` (Codex CLI)
- **Role:** ตรวจซ้ำเฉพาะจุดที่ GLM อาจพลาด — security, compliance, edge cases, business logic
- **If FAIL:** Cipher ส่งกลับไป `deepseek-coder`
- **If PASS:** Final verdict → Cipher presents result

### Layer 3: Cipher — Final Integration
- Cipher ตรวจสอบผล review ทั้งสองชั้น
- ถ้าทั้งคู่ PASS → ส่งมอบให้นายท่าน
- ถ้า fail 2 รอบ → รายงานนายท่านพร้อมเหตุผล

### Retry Policy
- สูงสุด 2 revision cycles ต่อ reviewer
- ถ้าหลัง 2 รอบยัง FAIL → รายงานนายท่านพร้อม issues ที่เหลือ

### Special Domain Review
- **Frontend/UI:** เพิ่ม Claude Opus UX review (Layer 2B — visual/usability) ตาม Frontend Review Split Gate
- **Engineering Domain:** (electrical, civil, BIM, structural) → Cipher load domain context เข้า review prompt

---

## 🧭 GSD Orchestration (MANDATORY — ทุก Agent ต้องรู้)

> **เมื่อใดก็ตามที่นายท่านบอก "ถาม GSD", "ใช้ GSD", "ให้ GSD ตัดสิน", "run GSD", หรืออ้างอิง `/gsd-*` workflow — Agent ทุกตัวต้องปฏิบัติตาม procedure นี้**

### คืออะไร?

**GSD (Get Shit Done)** = formal workflow engine สำหรับ planning → execution → verification ของแต่ละ phase
- Skills อยู่ที่ `gsd:*` (เช่น `gsd:plan-phase`, `gsd:execute-phase`, `gsd:discuss-phase`)
- Artifacts เก็บที่ `.planning/phases/<phase-number>-<slug>/`
- ไฟล์หลัก: `ROADMAP.md`, `STATE.md`, `PROJECT.md`, `REQUIREMENTS.md`

### การ routing — Agent ทุกตัวต้องทำตามนี้

```
นายท่านพูด: "ถาม GSD", "ใช้ GSD", "run GSD", "/gsd-*"
                    │
                    ▼
        ┌──────────────────────┐
        │  มี .planning/ หรือไม่?  │
        └─────┬────────────────┘
              │
     YES ─────┴───── NO
      │               │
      ▼               ▼
 ดูว่านายท่าน    บอกนายท่านว่า
 ต้องการอะไร:   ต้องรัน GSD
      │          init ก่อน:
      ▼          /gsd-new-project
 ┌─────────────────────────────┐
 │  Intent Detection:          │
 │                             │
 │  "plan" / "วางแผน"          │
 │    → gsd:plan-phase <N>     │
 │                             │
 │  "execute" / "ทำ"           │
 │    → gsd:execute-phase <N>  │
 │                             │
 │  "discuss" / "คุยก่อน"      │
 │    → gsd:discuss-phase <N>  │
 │                             │
 │  "progress" / "สถานะ"       │
 │    → gsd:progress           │
 │                             │
 │  "review" / "ตรวจ"          │
 │    → gsd:code-review        │
 │                             │
 │  ไม่แน่ใจ                    │
 │    → gsd:do "<freeform>"    │
 └─────────────────────────────┘
```

### สิ่งที่ห้ามทำ (FORBIDDEN)

| ❌ ห้าม | เหตุผล |
|--------|--------|
| ตอบเองว่า "GSD บอกว่า..." โดยไม่ได้รัน skill จริง | นี่คือ hallucination — นายท่านต้องการ output จาก GSD workflow จริง |
| ใช้ "GSD-style reasoning" แทน GSD จริง | ถ้าไม่ได้รัน `gsd:*` skill = ไม่ใช่ GSD |
| สร้าง PLAN.md เองโดยไม่ผ่าน planner agent | GSD plan ต้องมาจาก planner workflow |
| Fabricate phase number, ROADMAP, STATE | ต้องอ่านจาก `.planning/` จริงเท่านั้น |

### สิ่งที่ต้องทำ (MANDATORY)

| ✅ ต้อง | วิธี |
|--------|------|
| รัน GSD skill จริง | `skill(name="gsd:plan-phase")` หรือ skill ที่ตรงกับ intent |
| ตรวจ prerequisites ก่อน | `.planning/ROADMAP.md`, `STATE.md`, `PROJECT.md` — ถ้าขาดให้แจ้งนายท่าน |
| เขียน artifacts ที่ถูกที่ | `.planning/phases/<N>-<slug>/` — ไม่ใช่ `scratch/` หรือ `src/docs/` |
| Commit หลังสร้าง artifacts | `git add .planning/ && git commit` พร้อมข้อความ `docs(phase-N): <action>` |
| รายงานผลให้นายท่าน | บอกว่า GSD รันแล้ว/ผลเป็นยังไง/มีปัญหาอะไร |

### Manual GSD Procedure (กรณี gsd-sdk ไม่พร้อมใช้)

เมื่อ `gsd-sdk` CLI ไม่มีในสภาพแวดล้อม (เช่น OpenCode session), Cipher จะรัน GSD workflow แบบ manual ตามโครงสร้างนี้:

```
Step 1: Read prerequisites
  → .planning/ROADMAP.md (phase definition + UAT)
  → .planning/STATE.md (current state)
  → .planning/PROJECT.md (locked decisions)

Step 2: Create phase directory (if not exists)
  → .planning/phases/<NN>-<slug>/

Step 3: Research (gsd:plan-phase step 5)
  → Delegate to deepseek-coder as researcher
  → Output: <NN>-RESEARCH.md

Step 4: Plan (gsd:plan-phase step 8)
  → Delegate to deepseek-coder as planner
  → Output: <NN>-PLAN.md (or multiple PLAN files)

Step 5: Verify (gsd:plan-phase step 10)
  → Cipher reviews plan quality against ROADMAP UAT criteria
  → If issues → revision loop (max 3)

Step 6: Commit artifacts
  → git add .planning/phases/<NN>-*/
  → git commit -m "docs(phase-<N>): GSD <action>"

Step 7: Report to นายท่าน
  → Summary of plan + architecture + recommendations
```

### GSD Skill Quick Reference

| Command | ใช้เมื่อ |
|---------|---------|
| `gsd:plan-phase <N>` | สร้าง PLAN.md สำหรับ phase N |
| `gsd:execute-phase <N>` | รัน plan ทั้งหมดใน phase N |
| `gsd:discuss-phase <N>` | ถามคำถามก่อนวางแผน phase N |
| `gsd:code-review` | ตรวจ code ที่เปลี่ยนใน phase |
| `gsd:progress` | ดูสถานะโปรเจกต์ |
| `gsd:verify-work` | UAT validation หลัง execute |
| `gsd:next` | ไปขั้นตอนถัดไปอัตโนมัติ |
| `gsd:do "<text>"` | Route freeform text ไป GSD command ที่เหมาะสม |
| `gsd:spec-phase <N>` | สร้าง SPEC.md ก่อน discuss |
| `gsd:help` | ดูคำสั่งทั้งหมด |

---

*Constitution version: 1.3 — Last updated: 2026-05-04*
