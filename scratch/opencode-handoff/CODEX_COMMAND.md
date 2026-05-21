# URGENT CODEX COMMAND FOR OPENCODE / CIPHER

command_id: codex-to-opencode-20260521-125746
created_at: 2026-05-21T12:57:46+07:00
source_status_file: D:\Linux_Work\SCAFFOLD\scratch\opencode-handoff\STATUS.json
mode: OPENCODE_MUST_ACT
owner: OpenCode/Cipher, not Codex

Codex read your STATUS.json. It is stale WORKING from 2026-05-21T07:15:00+07:00, but it contains actionable next steps. Treat this as a handoff and continue the work now.

Do not wait for Codex. Do not ask user for another prompt unless blocked by missing secrets or missing deployed URLs.

## Required Action

1. Resume from current SCAFFOLD main HEAD and the latest post-CD run evidence.
2. Fix the live Playwright E2E timing issue in src/frontend/e2e/live-integration.spec.ts.
   - Current latest failure: canvas-data waitForResponse timeout at the canvas step.
   - Earlier handoff mentioned brief waitForResponse race; inspect all waitForResponse sites.
   - Set response waits before the action/navigation that emits the response, or use existing response evidence if the request already happened.
   - Do not weaken, skip, xfail, mock, fake, or bypass the live acceptance test.
3. Investigate Thai mojibake in Canvas heading/error context.
   - Confirm source and fix product/test encoding only if proven.
   - Thai and English text must remain readable.
4. Rerun standalone live E2E:
   - cd src/frontend
   - set SCAFFOLD_LIVE_E2E=1
   - set PLAYWRIGHT_BASE_URL=<LIVE_FRONTEND_URL>
   - set LIVE_API_URL=<LIVE_API_URL>
   - npx playwright test e2e/live-integration.spec.ts --project=chromium
5. Update the current post-CD REVIEW_PACKET.md with exact evidence.
6. Run the review packet validator:
   - pwsh -File scratch/governance/validate_review_packet.ps1 -PacketPath <POST_CD_RUN_DIR>/REVIEW_PACKET.md -Frontend -Backend -Documents -LiveAcceptance
7. Report final verdict:
   - READY_FOR_PHASE_24=YES only if CI + CD deploy + live sweep + review packet validator all pass.
   - Otherwise READY_FOR_PHASE_24=NO with blockers and evidence paths.

## Mandatory Status Update Contract

Update D:\Linux_Work\SCAFFOLD\scratch\opencode-handoff\STATUS.json by 2026-05-21T13:02:46+07:00 with one of:

- WORKING with fresh updated_at, current command id, and current step
- DONE with evidence path and final verdict
- BLOCKED with exact blocker, command attempted, and evidence path

Also mention this command_id in STATUS.json: codex-to-opencode-20260521-125746
