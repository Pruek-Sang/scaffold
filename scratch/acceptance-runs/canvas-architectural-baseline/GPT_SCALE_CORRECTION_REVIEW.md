# GPT Scale Correction Review

- Reviewer: OpenAI GPT-5.5 via Codex CLI, read-only sandbox
- Review session: `019fbe83-0ef7-7db0-9832-ec59ea069ce5`
- Scope: final staged scale and viewport crop correction
- Verdict: `NEEDS_EVIDENCE`
- Code-level blockers: none

## Confirmed

- The 10.0 x 8.5 m model envelope can remain at `1:50`.
- The compact 100 mm grid extension and matching bounds cover the lower grid
  tail and bubbles without inflating the floor plan to `1:75`.
- Overall dimensions, north arrow, editable model geometry, title block, and
  lineage remain in the DXF contract.
- The scale correction changes no product test files and weakens no gate.
- Local evidence passed: 81 generator/CAD tests, 51 cross-artifact CAD tests,
  Ruff, mypy, and staged diff checks.

## Still Required

- CI PostgreSQL-backed semantic execution.
- Deployed Brief-to-Canvas-to-Preview/Download evidence from a fresh project.
- Deployed PDF/DXF parity, absolute geometry, and anti-translation evidence.
- Real AutoCAD open/edit/save/reopen/plot evidence.
- Post-merge worktree consolidation evidence.

This record is not a production, AutoCAD, construction-grade, or overall PASS.
