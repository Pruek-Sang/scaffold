# CP8/r01 Review Packet — Documents Explicit `designRunId` Run-Lineage Binding (#133)

- **Checkpoint:** `CP8/r01`
- **Ticket:** `#133`
- **Status:** **`SUBMITTED · READY FOR REVIEW`** *(Not self-approved; awaits Lead Reviewer sign-off)*
- **Branch / Commits:** `main` — `f757d773` (feat) + `b664f3b1` (Prettier wrap), verified 6/6 GREEN on `b664f3b107e28b6b381edd1e037277e90c11e954`
- **CircleCI Workflow (6/6 GREEN, 6m34s):** [db3b5b94-69dd-4669-81d7-36cde8f86dba](https://app.circleci.com/workflow/db3b5b94-69dd-4669-81d7-36cde8f86dba)

---

## 1. Root Cause Fixed

Previously, `useDocumentsQuery(projectId)` always read `scheduleQuery.data?.design_run_id` and captured `designRunId!` loosely inside mutation callbacks (`generateOneMutation`, `generateAllMutation`, `generateCategoryMutation`, `packageMutation`, `lapin3dMutation`). Opening an older run or switching runs across tabs could cross-bind document fetches, cache invalidations, or ZIP downloads to the wrong `design_run_id`.

## 2. Implemented Changes

- **`src/frontend/src/components/useDocumentsQuery.ts` & `DocumentsPage.tsx`:**
  - Added optional `explicitRunId?: string | null` (`designRunId?: string | null` prop on `DocumentsPage`, 100% backward-compatible with existing `<DocumentsPage projectId={...} />` callers).
  - Resolved `designRunId = explicitRunId ?? scheduleQuery.data?.design_run_id ?? null`.
  - Locked `const targetRunId = designRunId` at invocation time inside every mutation (`generateOneMutation`, `generateAllMutation`, `generateCategoryMutation`, `packageMutation`, `lapin3dMutation`), rejecting missing run context cleanly and invalidating strictly `runExportsKey(targetRunId)` (and stamping `targetRunId` in preview ZIP filenames).
- **`src/frontend/src/components/DocumentsPage.test.tsx`:**
  - Added Vitest contract test verifying `<DocumentsPage projectId="proj-001" designRunId="run-historical-001" />` fetches exports and downloads ZIP packages strictly against `"run-historical-001"` even when `schedule.design_run_id` is `"run-001"`.

## 3. Verification (`b664f3b1` — 6/6 GREEN on CircleCI)

- `frontend-verify-and-build` (`59117129`): ESLint 0 warnings, Prettier clean, `tsc` clean, Vitest **25/25 files / 203/203 tests passed** (incl. 17/17 `DocumentsPage.test.tsx`), Vite production build succeeded.
