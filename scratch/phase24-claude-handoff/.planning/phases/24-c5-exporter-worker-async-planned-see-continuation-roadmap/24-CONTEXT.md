# Phase 24: Final Product Readiness Gate - Context

**Revised:** 2026-05-28
**Status:** Ready for execution after Phase 23.7 acceptance
**Canonical spec:** `24-SPEC.md`

Phase 24 was originally created as C5 exporter-worker evaluation only. The user
has now made Phase 24 the final active SCAFFOLD work phase before a programming
pause. Therefore Phase 24 is expanded into three coordinated tracks:

- **24A - Exporter Decision:** preserve original C5 benchmark/timeout/worker
  architecture decision.
- **24B - CAD / Document / BOQ Quality Gate:** prove source-linked quality for
  CAD, documents, schedules, calculations, BOQ, equipment/device lists, and
  package manifests.
- **24S - Minimum Security Baseline:** prove a small real security smoke gate
  before pause. This is not a full pentest.

## Canonical References

### Phase 24

- `.planning/phases/24-c5-exporter-worker-async-planned-see-continuation-roadmap/24-SPEC.md`
- `.planning/phases/24-c5-exporter-worker-async-planned-see-continuation-roadmap/24-01-PLAN.md`
- `.planning/ROADMAP.md`
- `.planning/STATE.md`

### 24A - Exporter Decision

- `src/backend/app/api/exports.py`
- `src/backend/app/services/exports.py`
- `src/backend/app/services/generators/`
- `.github/workflows/ci-cd.yml`
- `.planning/phases/21-c3-service-to-service-auth-planned/21-ROADMAP-TO-24.md`
- `src/docs/governance/REVIEW_PACKET_CONTRACT.md`

### 24B - CAD / Document / BOQ Quality

- `src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md`
- `src/docs/testing/SCAFFOLD_DXF_TEST_AND_VERDICT_CONTRACT_v2.md`
- `src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md`
- `src/docs/SCAFFOLD_DOCUMENT_DETAIL_SPECIFICATION.md`
- `src/docs/SCAFFOLD_DOCUMENT_DETAIL_SPECIFICATION_PART2.md`
- `src/docs/SCAFFOLD_GENERATOR_IMPLEMENTATION_GUIDE.md`
- `scratch/cad-quality-current-state/cad_quality_current_state_audit.md`
- `scratch/cad-quality-current-state/cad_one_house_reality_probe.md`
- `scratch/cad-quality-current-state/layer_naming_mismatch.md`
- `scratch/cad-quality-current-state/test_coverage_gap_audit.md`
- `scratch/cad-quality-current-state/claude_cad_and_document_quality_handoff.md`
- `scratch/cad-quality-current-state/cipher_implementation_checklist.md`
- `scratch/test_live_file_open_artifacts.py`
- `src/backend/tests/helpers/document_semantic_expectations.py`

### 24S - Minimum Security Baseline

- `.planning/phases/20-c1-secrets-iam-inventory-planned/`
- `.planning/phases/21-c3-service-to-service-auth-planned/`
- `.planning/phases/22-c2-secret-manager-migration-planned-see-continuation-roadmap/`
- `src/backend/app/api/`
- `src/backend/app/middleware/`
- `src/backend/app/models/admin_security.py`
- `.github/workflows/ci-cd.yml`
- `src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md`
- `src/docs/governance/REVIEW_PACKET_CONTRACT.md`

## Evidence Boundary

CodeGraph, Graphify, BM25, matrix coverage, golden tests, local unit tests, and
green CI are useful context but are not final Phase 24 acceptance by themselves.
Phase 24 readiness claims require:

```text
source/model data -> product code -> parser/semantic test -> live/post-deploy artifact or security proof -> review packet
```

## Known Risks

- The old Phase 24 plan was evaluation-only. Any agent using stale context may
  incorrectly refuse product/test/security changes. `24-SPEC.md` supersedes that
  boundary.
- CAD quality is the weakest current evidence layer. Existing DXF proof is
  shallow: parse/layers/text rather than scale, DIMSTYLE, lineweight,
  source-linked dimensions, and cross-artifact consistency.
- BOQ may exist as generated output without proving it is downstream from the
  same electrical/sanitary/civil/architectural source entities used by documents
  and CAD.
- Security may be enough for pilot but not for sale. `READY_FOR_SALE` requires
  security review/pentest and operational policies beyond minimum smoke checks.

## Finality Rule

Phase 24 must close with an honest readiness status even if that status is not
sale-ready. If evidence is missing, report it and stop programming work per user
decision rather than extending the phase indefinitely.
