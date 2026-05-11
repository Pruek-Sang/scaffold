# Wave 2/3 Review Gate And Contract Lock

Status: active contract for Phase 17/18 implementation review.
Owner: Cipher / Artesia review gate.
Date: 2026-05-11.

This document locks the implementation contract for Wave 2 and Wave 3 while Wave 1A-E is owned by another worker. The goal is to make package bundles, schedule UI, engineer sign-off, and audit packs reviewable without touching the export-storage or CI work in progress.

## Source Of Truth

Use these current sources before changing code:

- `src/backend/app/services/exports.py` for the existing `ExportService`, generator registry, and `bim.exports.content` usage.
- `src/backend/app/api/exports.py` for current export endpoints.
- `src/backend/app/api/sign_offs.py` and `src/backend/app/schemas/sign_off.py` for the existing sign-off foundation.
- `src/docs/BIM native Series/SCAFFOLD_FRONTEND_HANDOFF.md` for frontend routes and API shape.
- `src/docs/BIM native Series/SCAFFOLD_DOCUMENT_CATALOG.md` for document/package intent.
- `src/docs/BIM native Series/SCAFFOLD_BIM_NATIVE_ENGINEER_HANDOFF.md` for engineer liability/sign-off rules.

## Protected Scope

Wave 2/3 work must not modify these areas unless the owner of Wave 1A-E explicitly hands them over:

- `src/database/migrations/versions/017_export_content_bytea.py`
- export storage abstractions, GCS/BYTEA migration flow, or storage backend selection
- CI live embedding/export jobs
- frontend code-splitting work
- post-deploy smoke tests
- RAG live-test opt-in jobs

If a Wave 2/3 implementation needs one of those files, stop and request integration review instead of editing it directly.

## Phase 17 Contract

### 2a Package Bundles

Endpoint:

```text
GET /api/v1/projects/{project_id}/packages/{audience}.zip
```

Allowed `audience` values:

- `owner`
- `engineer`
- `contractor`

Hard requirements:

- The zip source is existing rows in `bim.exports`, specifically `bim.exports.content`.
- Do not introduce a new storage system for packages.
- Do not silently regenerate missing documents unless the endpoint response contract explicitly says it is a generation endpoint. Default behavior is `409 package_incomplete` with missing document codes.
- Response body is raw zip bytes.
- `Content-Type` must be `application/zip`.
- `Content-Disposition` must be an attachment filename with project id, audience, and revision/run identity.
- Sensitive packages should use `Cache-Control: private, no-store`.

Package contents are locked to these document codes for this phase:

| Package | Count | Required document codes |
|---|---:|---|
| Owner Pack | 6 | `FLR-PLAN-PDF`, `BOQ-ARCH`, `BOQ-ELEC`, `BOQ-SAN`, `BOQ-CONC`, `OWNER-SUMMARY` |
| Engineer Pack | 19 | all 16 generated document codes from `DOCUMENT_GENERATORS` plus `VALIDATION-REPORT`, `AUDIT-PACK`, `CALC-APPENDIX` |
| Contractor Pack | 10 | `FLR-PLAN-PDF`, `FLR-PLAN-DXF`, `BOQ-ARCH`, `BOQ-ELEC`, `BOQ-SAN`, `BOQ-CONC`, `BOQ-DW`, `LOAD-SCHEDULE`, `FIXTURE-SCHEDULE`, `AUTOLISP` |

Engineer-only exclusions:

- Owner Pack must not include structural calculations, pump calculations, audit pack, calculation appendix, internal validation detail, or sign-off liability records.
- Contractor Pack must not include audit trail, calculation appendix, structural calculation details, pump calculation details, or engineer-only review notes.

Role visibility:

| Role | Owner Pack | Engineer Pack | Contractor Pack |
|---|---|---|---|
| Owner | yes | no | no, unless later product policy explicitly allows post-signoff owner access |
| Engineer | yes | yes | yes |
| Contractor | no | no | yes, only after required sign-off |
| Admin | yes | yes | yes |

Status behavior:

- Unknown project: `404`.
- Unknown audience: `422` or `404` with a clear error code.
- Missing required export: `409 package_incomplete`.
- Contractor pack before sign-off: `403` or `409 contractor_pack_locked`.
- Stale exports compared with the latest design run/spec: `409 stale_exports`.

### 2b Schedule View UI

Route:

```text
/projects/:projectId/schedule
```

Minimum visible columns:

- room
- floor
- discipline
- status
- export action

UI contract:

- Use server data from the existing exports/design-run surface.
- Keep the route separate from RAG and Brief mode.
- Do not modify Canvas2D build or rendering code unless schedule data cannot be reached otherwise.
- Include empty state, loading state, error state, floor filter, discipline filter, and status badges.
- Export action must call the backend export/package endpoint, not synthesize files client-side.
- Do not add heavy frontend dependencies for zip/PDF generation.

### 2c Cipher Review Gate

Before accepting 2a/2b:

- Inspect zip entries for exact package contents and no forbidden files.
- Verify `Content-Type`, `Content-Disposition`, and filename behavior.
- Verify role checks for Owner, Engineer, Contractor, and Admin.
- Verify contractor package is blocked before sign-off.
- Verify Schedule UI does not increase bundle weight with client-side zip/PDF libraries.
- Verify tests cover owner, engineer, contractor, missing-export, stale-export, and unauthorized cases.

## Phase 18 Contract

### 3a Sign-Off API

Canonical disciplines:

- `architecture`
- `electrical`
- `sanitary`
- `civil`

Short aliases may be accepted at the API boundary, but the stored value and audit event must use the canonical strings above.

Endpoints:

```text
GET  /api/v1/projects/{project_id}/engineer/review
POST /api/v1/projects/{project_id}/engineer/signoff
POST /api/v1/projects/{project_id}/engineer/revoke-signoff/{signoff_id}
```

Sign-off request body:

```json
{
  "disciplines": ["architecture"],
  "license_number": "string",
  "comment": "string"
}
```

Hard requirements:

- Engineer or Admin can sign/revoke.
- Owner and Contractor are read-only.
- Sign-off is rejected when any blocker validation issue is open for the discipline.
- Sign-off is rejected when the target spec/design run is not latest.
- Sign-off is rejected when required generated exports are stale or missing.
- Every approve/revoke writes an audit/liability event.
- The lock is per discipline, not a single project-wide flag.
- Signed discipline changes are blocked unless the edit creates a new spec/revision and invalidates or supersedes the sign-off with an audit event.

Schema policy:

- Reuse `bim.sign_offs` first.
- If the table cannot represent discipline, license number, lock state, revocation, or signed revision, add the next migration after current head.
- Keep existing sign-off rows backward-compatible.
- Do not edit the Wave 1A migration file.

Revoke policy:

- Engineer may revoke within 24 hours.
- After 24 hours, only Admin can revoke unless product policy changes.
- Revoke must record reason/comment, previous status, actor id, and timestamp.

### 3b Sign-Off UI

Route:

```text
/projects/:projectId/engineer/review
```

Minimum UI:

- discipline status for architecture, electrical, sanitary, and civil
- pending blocker issues
- engineer-only defaults/assumptions
- sign-off history
- read-only mode for owner/contractor
- engineer-only lock button
- modal with license number and comment

Behavior:

- Disable sign-off action when blockers exist, exports are stale, or required license data is missing.
- Show successful sign-off as a locked discipline, not as a generic success toast only.
- A revoke action must be explicit and must show its policy window.

### 3c Audit Pack PDF

Output:

- PDF export row in `bim.exports`.
- Document code: `AUDIT-PACK`.
- Included in Engineer Pack.

Required contents:

- change history
- sign-off log
- validation summary
- export list
- project/spec/design-run identifiers
- generation timestamp

Restrictions:

- Audit Pack is engineer/admin visibility only.
- It must not appear in Owner Pack or Contractor Pack.
- It must be generated from persisted audit/sign-off/export data, not browser state.

## Required Tests For Acceptance

Backend package tests:

- Owner zip has exactly 6 allowed docs.
- Owner zip excludes engineer-only calculations and audit details.
- Engineer zip has generated docs plus validation report, audit PDF, and calc appendix.
- Contractor zip has 10 allowed docs after sign-off.
- Contractor zip is blocked before sign-off.
- Missing or stale export returns a clear 409.
- Package endpoint returns correct zip headers.

Backend sign-off tests:

- Engineer can sign a discipline.
- Owner and Contractor cannot sign.
- Blocker validation prevents sign-off.
- Non-latest spec/design run prevents sign-off.
- Signed discipline locks changes.
- Revoke follows the 24-hour/Admin policy.
- Audit/liability row is created for approve and revoke.

Frontend tests:

- Schedule empty state renders.
- Floor and discipline filters work.
- Status badges reflect server values.
- Export button calls the correct endpoint.
- Engineer review page is read-only for owner/contractor.
- Sign-off modal requires license number and comment.

Audit pack tests:

- PDF is generated.
- Sign-off history appears.
- Validation summary appears.
- Export list appears.
- Engineer Pack includes `AUDIT-PACK`.

## Review Commands

After the implementation worker lands Wave 2/3 code, run:

```powershell
py -3 scratch\review_wave_2_3_contract.py --strict --check-protected-diff
```

Then run the targeted backend/frontend tests added by the implementation worker. The review gate should fail if a worker implements the feature by changing Wave 1A-E storage/CI/code-splitting files.

