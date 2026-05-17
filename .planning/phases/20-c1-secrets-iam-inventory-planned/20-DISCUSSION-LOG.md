# Phase 20: C1 Secrets & IAM Inventory - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-05-17
**Phase:** 20-c1-secrets-iam-inventory-planned
**Areas discussed:** Inventory Artifact Shape, Redaction and Evidence Handling, Source Coverage, Findings and Handoff to Later Phases

---

## Inventory Artifact Shape

| Option | Description | Selected |
|--------|-------------|----------|
| One primary `src/docs/hardening/C1_SECRETS_IAM_INVENTORY.md` document | Keeps hardening inventory durable, reviewable, and under the SCAFFOLD docs placement policy. | ✓ |
| Multiple per-source documents | Splits Cloud Run, GitHub, IAM, Neon, and runner checks into separate docs. | |
| Scratch-only report | Fast but not durable and violates the need for a handoff artifact. | |

**User's choice:** Auto-selected by Cipher under `--auto` mode.
**Notes:** Single primary document is best for Phase 21/22 handoff and avoids fragmented security evidence.

---

## Redaction and Evidence Handling

| Option | Description | Selected |
|--------|-------------|----------|
| Names-only with strict no-values invariant | Store names, references, owners, scopes, and evidence only. | ✓ |
| Store redacted values with partial prefixes/suffixes | Helps matching but increases accidental disclosure risk. | |
| Store raw command output then redact later | Fast but unsafe for a security inventory phase. | |

**User's choice:** Auto-selected by Cipher under `--auto` mode.
**Notes:** Any raw operational source that may include values must be redacted before being preserved or referenced.

---

## Source Coverage

| Option | Description | Selected |
|--------|-------------|----------|
| Repository plus live infrastructure coverage | Cover workflows/config files and live Cloud Run/GCP/Neon/GitHub state where available. | ✓ |
| Repository-only coverage | Safer but incomplete for IAM and deployed Cloud Run state. | |
| Live-only coverage | Misses source-controlled workflow/config references. | |

**User's choice:** Auto-selected by Cipher under `--auto` mode.
**Notes:** The inventory must distinguish repository-derived names from live-infrastructure-derived names so later phases know confidence/source.

---

## Findings and Handoff to Later Phases

| Option | Description | Selected |
|--------|-------------|----------|
| Findings classified with follow-up phase mapping | Classify risk and map to Phase 21, Phase 22, or operations follow-up. | ✓ |
| Findings as unstructured notes | Easier to write but weak for planning. | |
| Fix findings immediately | Out of scope for Phase 20 and unsafe before planning. | |

**User's choice:** Auto-selected by Cipher under `--auto` mode.
**Notes:** Phase 20 is inventory-only. Remediation is explicitly deferred.

---

## Claude's Discretion

- Auto mode was used because the user instructed Cipher to continue.
- Cipher selected conservative defaults: one durable inventory, strict no-secret-values invariant, repository + live coverage, and no remediation commands in Phase 20.

## Deferred Ideas

- Secret rotation — Phase 22 or later remediation.
- IAM changes — Phase 21/22 planning and execution.
- Cloud Run service-to-service auth — Phase 21.
- Secret Manager migration — Phase 22.
- Runner cleanup/remediation — separate operations follow-up after inventory.
- GCS+LB+CDN/custom domain — excluded by user decision.
