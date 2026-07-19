# Review Packet: Deployed Document Preview Proof

## Task Identity

- Phase: 27G / document-quality live proof
- Worker: Artesia / Codex
- Date: 2026-07-19
- Target: Documents preview, export filename visibility, and post-deploy evidence
- Branch: `main`
- Worktree: `D:\Linux_Work\SCAFFOLD_phase27g`

## Authority References

- `AGENTS.md`
- `.planning/phases/27-document-quality-contract-refactor/27-HANDOFF.md`
- `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md`
- `src/docs/governance/REVIEW_PACKET_CONTRACT.md`
- `scratch/governance/RCA_PACKET_2026-07-19_ACTIONS_ARTIFACT_QUOTA.md`
- `scratch/governance/RCA_RESULT_2026-07-19_ACTIONS_ARTIFACT_QUOTA.md`

## Acceptance Contract

| Requirement | Level | Contract |
|---|---|---|
| `R1` | MUST | Browser receives canonical export filename, not `export.bin`. |
| `R2` | MUST | PDF preview renders downloaded bytes to a nonblank canvas. |
| `R3` | MUST | Live visual flow opens SLD and PIPE-LAYOUT, parses the exact preview bytes, proves domain labels/vector operations, and renders those bytes to a nonblank canvas. |
| `R4` | MUST | Live flow previews LOAD-SCHEDULE rows and required panel-schedule labels from the same export bytes parsed by the integration oracle. |
| `R5` | MUST | Login, project creation, Brief, design run, Generate all, and Preview use deployed UI controls. |
| `R6` | MUST | The live visual project is archived in `finally` and active readback returns 404. |
| `R7` | MUST | Existing backend, frontend, semantic, and post-deploy gates do not regress. |
| `R8` | SHOULD | PDF runtime cost is isolated to the lazy Documents preview chunk. |
| `R9` | MUST | UI route, export id, canonical filename, parser bytes, preview bytes, and recorded SHA-256 identify one export; no API-created fallback artifact may substitute for the UI selection. |

## Changed Files

| Path | Change | Reason |
|---|---|---|
| `src/backend/main.py` | CORS exposed headers | Make filename and size browser-visible. |
| `src/backend/tests/unit/test_cors_contract.py` | New ASGI contract test | Prove the CORS response rather than search source only. |
| `src/frontend/src/components/PdfPreviewCanvas.tsx` | New PDF.js canvas renderer | Reject blank native-browser preview behavior. |
| `src/frontend/src/components/DocumentPreviewModal.tsx` | Real PDF/XLSX preview | Render downloaded bytes and expose more panel rows. |
| `src/frontend/src/styles.css` | Preview presentation | White document canvas, readable controls, stable scrolling. |
| `src/frontend/e2e/live-integration.spec.ts` | XLSX live assertions | Require canonical filename, rows, and panel labels. |
| `src/frontend/e2e/live-visual.spec.ts` | Full deployed preview flow | Open SLD, PIPE-LAYOUT, and LOAD-SCHEDULE through UI. |
| `scratch/test_live_file_open_artifacts.py` | RAG cold-start envelope | Preserve source assertion while recording latency. |
| `src/backend/tests/golden/test_live_acceptance_test_contracts.py` | Anti-regression guards | Prevent iframe, blank-canvas, API project-setup, and cleanup regressions. |

## Evidence Matrix

| Requirement | Evidence | Verification | Status | Gap |
|---|---|---|---|---|
| `R1` | CORS config + canonical filename assertions | CORS unit and golden tests | NEEDS_EVIDENCE | Local contract passes; deployed header pending current commit. |
| `R2` | `PdfPreviewCanvas` data/render/pixel contract | TypeScript build and golden tests | NEEDS_EVIDENCE | Local contract passes; deployed browser render pending. |
| `R3` | Visual E2E SLD/PIPE same-byte PDF parse, vector/domain assertions, and canvas render | Playwright discovery + golden guard | NEEDS_EVIDENCE | Must run after current deployment. |
| `R4` | XLSX same-export SHA binding, preview rows, and labels | Frontend unit + E2E source guard | NEEDS_EVIDENCE | Must run against deployed workbook. |
| `R5` | UI selectors and network assertions | Playwright discovery + golden guard | NEEDS_EVIDENCE | Must run after current deployment. |
| `R6` | `try/finally` archive helper and 404 readback | Golden guard | NEEDS_EVIDENCE | Cleanup must execute in live run. |
| `R7` | Backend/frontend suites | Verification log below | NEEDS_EVIDENCE | PostgreSQL semantic gate and CD pending. |
| `R8` | Lazy import and Vite chunk output | Production build | LOCAL_PASS | Worker remains a large on-demand asset; live behavior remains covered by R2/R3. |
| `R9` | Exact `/exports/{id}/download` wait, export-id equality, SHA-256 evidence, and canonical filename | TypeScript/build/golden tests | NEEDS_EVIDENCE | Binding must execute against the newly deployed revision. |

## Verification Log

| Command | Result |
|---|---|
| `py -3 -m pytest tests/unit -q` | `355 passed` |
| `py -3 -m pytest tests/unit/test_cors_contract.py tests/golden/test_live_acceptance_test_contracts.py -q` | `58 passed` |
| `npm test` | `81 passed` |
| `npm run build` | PASS; PDF renderer emitted as a lazy chunk |
| `npm run type-check` | PASS |
| `npm run lint` | PASS |
| `npx playwright test e2e/live-integration.spec.ts e2e/live-visual.spec.ts --list` | 26 tests discovered |
| independent strict read-only review | PASS; no P0-P3 findings after three false-green closure rounds |
| visual negative control against the previous production revision | Test executed the UI journey and failed at missing canonical `Download SLD.pdf`; cleanup still ran |
| local semantic subset | Environment error: local PostgreSQL unavailable; no product verdict claimed |

## Visual And Runtime Evidence

The previous deployed generator baseline produced and parsed fresh SLD,
PIPE-LAYOUT, and LOAD-SCHEDULE exports, but the current preview patch is not
accepted from that earlier run. The current commit must pass:

1. GitHub-hosted CI, including PostgreSQL generator/semantic tests.
2. CD deployment.
3. Post-deploy file-open tests.
4. Post-deploy live E2E.
5. Post-deploy visual tests that open the three real document previews.
6. Evidence persistence and final anti-forgery gate.

## Negative Control

The strengthened visual test was run against the production revision that
predates this preview patch. It completed login, UI project creation, Brief,
design run, Canvas, Generate all, and the SLD preview request, then failed on:

```text
SLD must expose its canonical download filename
```

The old revision rendered a canvas but did not expose `Download SLD.pdf`.
The `finally` cleanup path still executed. This is evidence that the test does
not accept the old blank/native-preview and `export.bin` behavior merely
because the request returned 200 or the page contained pixels.

## Review Finding Closure

- UI and parser binding: the live integration test requires the UI-facing
  `LOAD-SCHEDULE` export id to equal the parsed export id and requires the UI
  response SHA-256 to equal the parser input SHA-256.
- PDF domain depth: the visual test parses the exact SLD/PIPE preview response,
  requires PDF bytes, domain terms, and at least 25 vector drawing operations,
  then requires the UI canvas to render nonwhite pixels.
- Responsive rendering: `PdfPreviewCanvas` observes container size changes and
  re-renders the active page; blank detection samples a bounded downscaled
  canvas instead of reading every full-resolution pixel.
- XLSX binary parser: live E2E installs `openpyxl`, parses the same downloaded
  bytes, requires project/spec/design-run lineage equality, panel sheets,
  circuit rows, and formulas before the UI hash equality may pass.
- Initial-page PDF proof: SLD/PIPE domain terms and vector thresholds are
  evaluated on page 1, which is the page the deployed preview opens and renders.
- Pure-UI canonical proof: all 16 artifact parsers consume the exact Preview
  response body; there is no second API download that could substitute bytes.
- Fetch lifecycle: the modal downloads only while state is `loading`; the unit
  test requires exactly one export download.
- RCA accuracy: artifact quota and the rerun-only RAG timeout are documented as
  independent failures.

## Known Risks

- `pdfjs-dist` adds a roughly 448 kB renderer chunk and 1.08 MB worker, loaded
  only when a PDF preview opens.
- Production audit still reports pre-existing React Router advisories; this
  scoped change does not upgrade the router.
- PIPE-LAYOUT remains a traceable preliminary route model, not clash-checked or
  construction-grade engineering.
- GitHub artifact quota previously blocked evidence persistence even when test
  bodies passed. A red upload/final gate remains a blocking failure.

## Unverified Items

- Current commit has not yet been deployed.
- Current deployed PDF canvas pixels and XLSX DOM rows have not yet been
  captured.
- Current-run artifact upload and anti-forgery gate have not yet succeeded.
- Therefore this packet is `NEEDS_EVIDENCE`, not `PASS`, until post-deploy proof
  is complete.
