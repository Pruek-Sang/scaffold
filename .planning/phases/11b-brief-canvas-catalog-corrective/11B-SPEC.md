# Phase 11B Spec: Brief, Canvas, Catalog Corrective

## Status

Drafted by manual GSD procedure on 2026-05-18.

GSD skill/CLI was not available in this Codex session, so this artifact follows the manual GSD procedure from `AGENTS.md`: read `.planning/ROADMAP.md`, `.planning/STATE.md`, `.planning/PROJECT.md`, and `.planning/REQUIREMENTS.md`, then create a scoped phase artifact under `.planning/phases/`.

## Trigger

Production crosscheck found that the deployed app is technically returning backend data, but the user-facing Brief and Canvas experience does not expose the structured BIM output in the way the BIM native docs require.

The correction is not a new product phase. It is a cross-phase regression fix over completed Phase 10, Phase 11, Phase 12A, and Phase 16.

## Problem Statement

The current deployed Brief page makes the system look empty because the frontend renders only a short `response_text` and a thin property panel, while the backend response contains richer data in:

- `mapping`
- `unresolved`
- `confidence`
- `follow_up_questions`
- `citations`
- `spec_generated`
- `spec_id`

The current implementation also has three structural risks:

1. Brief project context can fall back to the first project returned by `/projects`, which can hide account isolation problems.
2. Brief mapping uses rule-based hardcoded keys that resemble catalog concepts but are not validated against `bim.catalog_entries`.
3. Canvas loading can call an incorrect double-prefixed API path and has weak recovery when no generated floor/room projection exists.

## Canonical Requirements

This corrective phase must honor:

- `R-046`: Object-oriented UX, not form-based.
- `R-047`: Main views include Brief chat, Canvas, Schedule, Engineer Review.
- `R-048`: Owner / Engineer / Contractor RBAC.
- `R-049`: Type Catalog as archetype selector.
- `R-050`: Property Status pattern.
- `R-051` to `R-057`: AI governance, RAG citation, no fake retrieval or invented authoritative engineering output.

## In Scope

- Render structured Brief output clearly in the frontend.
- Preserve Thai/native chat input while making system labels stable and readable.
- Fix project scoping so user A cannot see or select user B's project.
- Make Brief mapping catalog-backed or catalog-validated.
- Fix Canvas project lookup and API path usage.
- Add regression tests that fail if the UI hides mapping data again.
- Add smoke coverage that checks Brief and Canvas behavior, not only endpoint health.

## Out of Scope

- Phase 20 secrets/IAM hardening.
- New RAG embedding generation.
- New agentic workflow.
- Full redesign of Documents, Audit, Handoff, or Schedule.
- Replacing the backend architecture.
- Committing or deploying unless explicitly requested.

## Acceptance Criteria

1. Brief page displays extracted program, site, catalog, defaults, unresolved fields, confidence, and citations from the real response.
2. The sample Thai brief visibly produces at least:
   - 2 floors
   - 3 bedrooms
   - 2 bathrooms
   - 50 sq.wah land
   - north-facing front orientation
   - 2.5 million THB budget
   - 4 occupants
   - 1 parking space
   - unresolved width, depth, true north, and engineer default confirmation
3. Brief page does not claim it works "without calling a backend service".
4. Frontend project selection is user-scoped and never silently selects another user's project.
5. Backend project list, get, update, delete, brief, and canvas paths enforce ownership or membership.
6. Brief catalog keys are validated against canonical catalog/design-profile rows before they are saved or displayed.
7. Canvas no longer calls `/api/v1/api/v1/...`.
8. Canvas displays a useful empty state when a project has a spec but no floor/room projection yet.
9. Tests cover backend account isolation, catalog validation, frontend Brief rendering, Canvas endpoint path, and deployed smoke for `/brief` and `/canvas`.

