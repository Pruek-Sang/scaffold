# Phase 24: Final Product Readiness Gate - Specification

**Created:** 2026-05-19
**Revised:** 2026-05-28
**Status:** READY FOR EXECUTION
**Supersedes:** prior evaluation-only "C5 Exporter Worker Evaluation" scope
**User decision:** Phase 24 is the final SCAFFOLD work phase before a deliberate programming pause.

> Phase 24 is no longer a single exporter-worker evaluation. It is the final
> readiness gate for the current product state. It still preserves the original
> C5 exporter decision as Phase 24A, but adds Phase 24B quality proof and Phase
> 24S minimum security baseline. The outcome may be `READY_FOR_PILOT`,
> `READY_FOR_PAID_BETA`, `READY_FOR_SALE`, or an honest blocked/needs-evidence
> status. It must not claim more than the evidence proves.

---

## Goal

Produce the strongest honest SCAFFOLD readiness outcome before pausing active
programming work.

Phase 24 must answer three questions:

1. Can the current export architecture handle real document generation load, or
   does SCAFFOLD need an exporter worker/hybrid architecture?
2. Are CAD, documents, BOQ, schedules, calculations, equipment/device lists, and
   packages consistent from source model to generated artifacts?
3. Is there a minimum security baseline sufficient for pilot or paid beta
   readiness, even if full security review/pentest is deferred?

---

## Scope Split

### Phase 24A - Exporter Decision

Preserves the original C5 scope.

**Purpose:** benchmark export latency, assess Cloud Run timeout risk, compare
in-process vs worker vs hybrid architecture, and write a decision document.

**Allowed changes:**

- `scratch/bench_exporter.py`
- benchmark outputs under `scratch/`
- `src/docs/decisions/C5_EXPORTER_EVALUATION.md`

**Exit evidence:**

- p50/p95/p99 latency for all generators and package bundles
- timeout risk table
- architecture comparison
- one clear recommendation

### Phase 24B - CAD / Document / BOQ Quality Gate

**Purpose:** promote artifact proof from shallow file-open/keyword checks to
source-linked quality proof.

**Required contract sources:**

- `src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md`
- `src/docs/reference/SCAFFOLD_CAD_QUALITY_GATE_HARDENING.md`
- `scratch/cad-quality-current-state/claude_cad_and_document_quality_handoff.md`
- `scratch/cad-quality-current-state/cipher_implementation_checklist.md`
- `src/docs/testing/SCAFFOLD_DXF_TEST_AND_VERDICT_CONTRACT_v2.md`
- `src/docs/SCAFFOLD_DOCUMENT_DETAIL_SPECIFICATION.md`
- `src/docs/SCAFFOLD_DOCUMENT_DETAIL_SPECIFICATION_PART2.md`
- `src/docs/SCAFFOLD_GENERATOR_IMPLEMENTATION_GUIDE.md`
- `src/docs/governance/REVIEW_PACKET_CONTRACT.md`

**Minimum quality areas:**

- CAD scale, viewport, scale bar, DIMSTYLE, lineweight, title block, dimensions,
  `dim_source_map.json`, `dim_id` XDATA, and one-house DXF package proof.
- Document numeric correctness against source fields.
- Formula correctness for electrical load, voltage drop, load schedule, pump,
  structural, BOQ, and schedules where source data exists.
- BOQ downstream consistency: BOQ must derive from the same item ledger used by
  electrical, sanitary, civil/structural, architectural, CAD, schedules, and
  equipment/device lists.
- BOQ acceptance is BLOCKING: every billable BOQ row MUST resolve to a
  Canonical Item Ledger id shared with the discipline schedule/CAD that produced
  it. A BOQ row with no ledger source is `FAIL_CONTRACT`; a schedule/CAD item
  missing from BOQ is `FAIL_CONTRACT`; a missing source model is `NEEDS_DATA`
  with the exact path.
- Voltage drop MAY be `PASS_WITH_EVIDENCE` only when per-circuit route length,
  voltage, current, conductor size, and resistance are present. If route length
  is absent, verdict is `NEEDS_DATA: electrical.circuits[].route_length_m`.
  A computed voltage drop without route length is `FAIL_CONTRACT`.
- Cross-artifact consistency:

```text
source model/equipment item
  -> discipline calculation/document
  -> CAD/PDF/XLSX artifact
  -> BOQ item
  -> QuantityTrace
  -> ZIP/package manifest
```

**Exit evidence:**

- CAD Quality base matrix: 25 rows (24 CAD parser/live rows + 1 cross-reference
  row to the separate Visual Live Gate) plus Hardening rows 26-45:
  `Requirement | Doc row | Code exists | Parser test exists | Live/post-deploy proof exists | Status | Fix owner`
- live/post-deploy CAD quality verdict artifact, or explicit `NEEDS_DATA` /
  `NEEDS_IMPLEMENTATION` per row
- BOQ/item-ledger consistency verdict
- review packet proving which claims are pilot-ready vs beta-ready vs not ready

### Phase 24S - Minimum Security Baseline

**Purpose:** add a small but real security smoke baseline before pause. This is
not a full pentest and does not equal sale readiness.

**Minimum checks:**

- Project/account isolation: user A cannot read or download user B project,
  export, artifact, package, or review packet.
- Artifact authorization: owner, engineer, and contractor packages are gated by
  role and sign-off rules.
- No public direct access to private docs/packages.
- Direct service/RAG/exporter access fails without gateway/auth identity where
  the production policy requires it.
- Secrets do not leak into repo, logs, artifacts, review packets, screenshots,
  traces, or generated packages.
- Auth refresh/session/CORS/basic rate-limit behavior has a smoke check.
- Export/download creates at least one audit/security event or equivalent
  traceable event.

**Exit evidence:**

- security smoke test matrix with command/log/run evidence
- accepted limitations for anything below paid-beta readiness
- no secret values printed in evidence

---

## Final Readiness Statuses

Phase 24 must end with exactly one top-level status:

| Status | Meaning |
| --- | --- |
| `READY_FOR_PILOT` | Quality proof chain is honest. Some CAD/BOQ/document areas may remain `NEEDS_DATA`, but no fake PASS is present. Suitable for supervised pilot/demo only. |
| `READY_FOR_PAID_BETA` | Pilot criteria plus minimum security baseline, role isolation, artifact authorization, and package access proof. |
| `READY_FOR_SALE` | Paid-beta criteria plus external/security review or pentest, privacy/data-retention policy, backup/incident policy, and no blocking quality gaps. |
| `NEEDS_EVIDENCE` | Product may work, but live/post-deploy evidence is missing or incomplete. |
| `NEEDS_IMPLEMENTATION` | Required product/test/security functionality does not exist yet. |
| `BLOCKED_WITH_REASON` | Work cannot continue without external data, credentials, reviewer, or user decision. |

`PASS_WITH_EVIDENCE` may be used for individual rows only. It is not a valid
top-level Phase 24 status unless mapped to one of the readiness statuses above.

---

## Non-Negotiable Rules

- No mock, fake PASS, hidden parser bait, skipped tests, or lowered assertions.
- Green pytest, 200 OK, file-open parse, graph coverage, or keyword presence is
  not final quality proof.
- If source data is missing, report `NEEDS_DATA` with exact source path.
- If code/test does not exist, report `NEEDS_IMPLEMENTATION`.
- If live/post-deploy proof is missing, report `NEEDS_EVIDENCE`.
- Do not mark LOD300, sale-ready, or beta-ready without evidence for source
  data, generator output, parser proof, and live/post-deploy artifact proof.
- Security work must never print or store secret values.
- If Phase 24 ends below the desired status, document the gap and stop
  programming work anyway per user decision.

---

## Acceptance Criteria

### 24A - Exporter Decision

- [ ] Benchmark script exists and produces non-empty p50/p95/p99 results.
- [ ] Timeout risk table covers all generators and package bundles.
- [ ] In-process, separate worker, and hybrid alternatives are compared.
- [ ] `src/docs/decisions/C5_EXPORTER_EVALUATION.md` contains one clear recommendation.

### 24B - Quality Gate

- [ ] CAD Quality 25-row matrix is refreshed from current repo state.
- [ ] CAD one-house reality probe is refreshed or explicitly reused with stale-warning.
- [ ] CAD quality parser/verdict exists or every missing row is classified honestly.
- [ ] BOQ/equipment/item-ledger consistency contract is implemented or classified.
- [ ] Electrical, sanitary, civil/structural, architectural, schedule, CAD, PDF,
      XLSX, ZIP, and BOQ artifacts are traced through shared IDs where supported.
- [ ] Live/post-deploy proof exists for every readiness claim.

### 24S - Security Baseline

- [ ] Account/project isolation proof exists.
- [ ] Artifact/package authorization proof exists for owner/engineer/contractor.
- [ ] Direct private artifact access without auth fails.
- [ ] Direct service access policy is verified.
- [ ] Secret leak scan/check is recorded.
- [ ] Secret-leak guard scans repo tree, CI logs, generated artifacts
      (PDF/XLSX/DXF/ZIP), review packets, screenshots, and traces. Any
      unscanned surface is `NEEDS_EVIDENCE`, not PASS.
- [ ] Auth/session/CORS/rate-limit smoke evidence exists.
- [ ] Export/download audit trace evidence exists.

### Final Closeout

- [ ] Review packet is produced per `REVIEW_PACKET_CONTRACT.md`.
- [ ] Final status is one of the readiness statuses in this spec.
- [ ] Remaining gaps are listed as `NEEDS_DATA`, `NEEDS_EVIDENCE`,
      `NEEDS_IMPLEMENTATION`, or `BLOCKED_WITH_REASON`.
- [ ] No claim says "ready to sell" unless `READY_FOR_SALE` criteria are met.

---

## Boundaries

Phase 24A remains evaluation-heavy and should avoid product code changes.
Phase 24B and 24S may require product/test/CI changes if current behavior cannot
produce the required proof. Those changes must be scoped, reviewed, and mapped
to a contract row.

Full security/pentest, privacy legal review, SLA, billing, and production
support operations are out of scope unless explicitly pulled into `READY_FOR_SALE`.

---

## Required Final Output

1. Phase 24A exporter decision summary.
2. Phase 24B quality matrix and artifact verdict summary.
3. Phase 24S security baseline matrix.
4. Readiness decision: `READY_FOR_PILOT`, `READY_FOR_PAID_BETA`,
   `READY_FOR_SALE`, `NEEDS_EVIDENCE`, `NEEDS_IMPLEMENTATION`, or
   `BLOCKED_WITH_REASON`.
5. Review packet with commands, run IDs, artifact paths, and remaining risks.

---

*Phase: 24 final product readiness gate*
*This is the final active coding phase before the requested programming pause.*
