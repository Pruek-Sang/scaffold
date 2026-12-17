# CP8/r01 Walkthrough & Handoff — #133 Documents Explicit Run-Lineage Binding

- **Status:** `SUBMITTED · READY FOR REVIEW`
- **Verified HEAD:** `b664f3b107e28b6b381edd1e037277e90c11e954` (6/6 GREEN on CircleCI [db3b5b94-69dd-4669-81d7-36cde8f86dba](https://app.circleci.com/workflow/db3b5b94-69dd-4669-81d7-36cde8f86dba))

## Summary

- Bound `useDocumentsQuery` and `DocumentsPage` to optional explicit `designRunId`, capturing `targetRunId` per mutation so historical runs and multi-tab sessions never cross-contaminate exports, cache invalidations, or ZIP downloads.
- Full cross-artifact parity (`CP9–CP10` Studio/BOQ/PDF/DXF/IFC E2E with live approved prices) and human construction-company pilot (`#141`) remain cleanly gated behind Lead Review of CP0–CP8 and live Neon price-book authorization.
