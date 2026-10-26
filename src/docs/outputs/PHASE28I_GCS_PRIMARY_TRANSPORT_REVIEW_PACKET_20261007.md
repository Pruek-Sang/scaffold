# Phase 28I GCS Primary Transport Review Packet

Date: 2026-10-07. Status: IMPLEMENTED LOCALLY; cloud proof NEEDS_EVIDENCE.

## Acceptance Contract

Approved plan requires private GCS-primary evidence, generation/hash binding,
bounded retained bytes/downloads/cost, and no missing-evidence green fallback.
This patch closes producer/consumer routing only, not the full cost/live gate.

## Changes

Existing CD four evidence producers (file-open/native/E2E/visual) no longer
invoke actions/upload-artifact. Existing composite uploader routes directly
to GCS after size preflight; disabled GCS or failed/skipped/cancelled preflight
returns error and no usable route. Existing five consumer invocations use
producer job outputs and the same generation/hash-verified downloader.
Downloader no longer has an Actions artifact/receipt backdoor; non-GCS routes
fail. Required proof is not removed to reduce bytes.

Keep existing action paths, repository variables and stored manifest schema
(`gcs_fallback` receipt label) for compatibility with already stored objects.
That historical label is not the current routing behavior. No new generation,
download API or parallel evidence registry. Existing archive/member SHA-256,
immutable object generation, manifest-last commit and atomic reservation gates
remain unchanged. Four per-job caps still sum to 200 MiB/run (20/50/70/60).

## Verification

18 transport tests PASS, including execution of the actual composite routing
shell (not merely a string assertion), disabled/failed/skipped/cancelled cases,
zero CD Actions uploads, all five consumer bindings, unchanged archive/member
tampering, replaced generations, retries and reservation/cost limit controls.
Combined existing live consumer regression: 178 PASS, zero skips, 8.65 seconds.
Receipts: `scratch/gcs-primary-transport-20261007.xml`,
`scratch/gcs-primary-live-consumer-regression-20261007.xml`.
Pinned Ruff and scoped diff whitespace checks PASS.

Read-only live configuration queries via gh/gcloud, 2026-10-07:

- Repo: Pruek-Sang/scaffold. GCS_EVIDENCE_FALLBACK_ENABLED is true; bucket,
  WIF provider and service account variables are present. This is not proof
  that WIF exchange succeeds for a particular ref/environment.
- Bucket `scaffold-cd-evidence-gen-lang-client-0658701327`, metageneration 4:
  ASIA-SOUTHEAST1, STANDARD, public_access_prevention=enforced,
  uniform_bucket_level_access=true, versioning_enabled=false,
  soft-delete retentionDurationSeconds=0. No bucket settings changed.
- Lifecycle Delete normal prefix age 7; closure prefix age 30; ledger age 45.
  Repo monthly reservation limit 10,737,418,240 bytes.

## Exact Working Hashes

| Artifact | SHA-256 |
| --- | --- |
| .github/workflows/ci-cd.yml | ba8f5c77ba65d472367a2ba1165f645d11847f53c962062bd90408ddee754949 |
| upload-evidence-fallback/action.yml | bd8a5273f1760b974590751b157abbb3632059f1ed381a8f1fd9a2e5d1a44902 |
| download-evidence-fallback/action.yml | 3c3048f5ecd526b358eb6198540435e997020e5a447f12a280ec22c6ed2049ae |
| test_gcs_evidence_fallback.py | d447dfcffe71d6b65aafde79add8144ff0cc38086f32956047d3bb0e2d0dad36 |

## Open Gates And Review

No upload/download payload probe, workflow dispatch, commit/push or deploy in
this turn. No Actions artifact storage used. Only read-only cloud configuration
queries; no billing/resource changes. Local tests are not actual WIF/cloud
transport or real live output proof. Self-review, no external reviewer PASS.

Full plan still requires early preflight before expensive jobs, real cost and
operation/download reservations, stale billing fail-closed handling, inventory
measurement/retries, actual WIF/ref/environment and object-generation/hash
proof in CD. Existing conservative static cost envelope is not actual billing
or a guaranteed hard cap; lifecycle is asynchronous. These remain OPEN before
cloud acceptance. Current working snapshot is not a deployed Git SHA.

CAD reference/source/native/human gates, real Brief -> Spec -> calculation ->
PDF/XLSX/DXF -> Canvas lineage, UI file-open/isolation/cleanup and all original
Phase 28I obligations remain OPEN. Do not shrink them to this routing change.
