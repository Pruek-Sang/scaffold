# CP2/r01 Walkthrough & Handoff — #139 Bounded Auto Room Re-Layout & Sales RBAC

- **Status:** `SUBMITTED · READY FOR REVIEW`
- **Verified HEAD:** `b664f3b107e28b6b381edd1e037277e90c11e954` (6/6 GREEN on CircleCI [db3b5b94-69dd-4669-81d7-36cde8f86dba](https://app.circleci.com/workflow/db3b5b94-69dd-4669-81d7-36cde8f86dba))

## Summary

- Delivered `bounded_relayout.py` backed by OR-Tools CP-SAT `place_fixed_rooms` + `ProtectedLayoutConstraints`, supporting MUJI 1→2→3 BR inside the locked `10.50×10.50` envelope (meeting Thai >=8.0 m² and >=2.50 m bedroom minimums), proving MUJI 4 BR and HIP 4→5 BR honestly `INFEASIBLE` with baseline preserved and designer escalation options, and guaranteeing mirror-twice roundtrip identity.
- Enforced server-side `sales` member write restriction (`403`) in `project_access.py` and `SpecService` while permitting read-only `POST /projects/{project_id}/specs/{spec_id}/layout-preview` (`200`), keeping non-members at `404` and stale revisions at `409`.
- Delivered provider-agnostic `HouseModelProposal` intake validation (no external AI provider calls).
- Visually verified MUJI 1/2/3 BR cutaway renders from identical cameras.
