# SCAFFOLD Phase 24 — Documentation Review & Patch Plan

**Reviewer:** Omnia (Claude) — docs/spec review only, no product code
**Date:** 2026-05-28
**Scope:** Phase 24 final readiness documentation (24A Exporter / 24B Quality / 24S Security)
**Source of truth:** ONLY the uploaded ZIP files. Local `D:\...` paths in text are labels, not opened.
**Method:** read 24-SPEC / 24-01-PLAN / 24-CONTEXT / ROADMAP / STATE, then cross-checked against
            CAD/document quality docs + current-state audit + the real probe artifacts.

---

## 1. VERDICT

```
NEEDS_DOC_FIX
```

**Rationale (short):** The Phase 24 SPEC, PLAN, and CONTEXT are strong and largely
self-consistent — the six readiness statuses match across SPEC/PLAN/ROADMAP, the
`READY_FOR_SALE` guard is correctly forbidden without pentest/privacy/backup/incident,
the BOQ-ledger downstream rule is present, and CAD quality correctly requires
parser/live evidence. **But** several blocking doc issues remain that would let a
fake-readiness claim slip through or confuse Cipher:

1. The **real probe manifest contradicts the CAD Quality Gate**: `building_id` ≠
   `design_run_id` is required (Gate row 5), yet the uploaded probe `manifest.json`
   marks both floors `source_status: "verified"` while the audit itself flags
   `Building != Run id` as `FAIL_CONTRACT` against current code. A floor cannot be
   `verified` while a `FAIL_CONTRACT` row applies to its package. This is exactly the
   false-green the SPEC forbids.
2. **STATE.md carries none of the readiness-status vocabulary** and no Phase 24 verdict
   scaffold, so an executor reading STATE alone gets no exit-status guardrail.
3. **Stale "evaluation-only" wording** still lives inline in `21-ROADMAP-TO-24.md` (table
   row) without a superseded marker on that line.
4. **`source_status: "verified"` is over-claimed by the generator** (probe shows it set
   whenever geometry exists) — the docs never forbid "verified" when `dim_id` XDATA,
   DIMSTYLE lock, and dim_source_map are absent, which the same probe proves are missing.

None of these are code edits; all are doc/spec tightening. After the patches in §4,
the docs would be strict enough to assign an honest status, so the verdict can move to
`DOC_READY_FOR_CIPHER`.

---

## 2. CONTRADICTION TABLE

| File | Line / section | Problem | Severity | Required fix |
|---|---|---|---|---|
| `scratch/cad-quality-current-state/artifacts/manifest.json` | floors[].source_status (both = "verified") | Probe manifest claims `verified` for both floors, but `cad_quality_current_state_audit.md` lists `Building != Run id` = **FAIL_CONTRACT** and `dim value`, `DIMSTYLE`, `lineweight`, `dim_id` as `NEEDS_IMPLEMENTATION`. A package with a FAIL_CONTRACT row and missing LOD300 proof cannot be `verified`. | **HIGH (false-green)** | This is an evidence snapshot (do not edit it). Instead, in CAD Quality Gate add an explicit rule: `source_status="verified"` is FORBIDDEN unless building_id≠design_run_id AND dim_id XDATA present AND DIMSTYLE locked AND dim_source_map present. Until then the only honest value is `preliminary` or `needs_data`. (§4 patch A) |
| `scratch/.../artifacts/manifest.json` | `building_id` vs `design_run_id` | In the real probe they ARE different values, but the audit says current `exports.py:378` sets `building_id = design_run.id`. So the probe artifact was hand-corrected or from a different path than production code. Doc must not treat the probe as proof that code is fixed. | **HIGH** | Add a stale-warning note in the audit-consuming section of 24B: "probe `building_id` differs from current `exports.py` behavior; treat as NEEDS_EVIDENCE until a live export proves building_id≠design_run_id from the real mapper." (§4 patch B) |
| `.planning/STATE.md` | Current Stage / Phase 24 rows | STATE describes Phase 24 as READY but contains **none** of the six readiness exit statuses and no per-track (24A/24B/24S) state scaffold. An executor anchored on STATE has no exit-status guardrail. | **MEDIUM** | Add a "Phase 24 Readiness Tracking" block to STATE listing the 6 statuses + 24A/24B/24S = currently `NEEDS_EVIDENCE` (not started). (§4 patch C) |
| `.planning/phases/21-c3-service-to-service-auth-planned/21-ROADMAP-TO-24.md` | line 17 (table row) | Table still reads `Phase 24 | C5 | Exporter Worker Evaluation` with no inline "superseded by 24-SPEC v2.0" marker. An agent scanning the table row in isolation may treat Phase 24 as evaluation-only and refuse 24B/24S product/test work. | **MEDIUM (stale)** | Append inline marker to that row: "SUPERSEDED — see 24-SPEC.md v2.0 (now 24A+24B+24S)". The prose at line 97 already notes supersession; the table row must too. (§4 patch D) |
| `src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md` | §5.5 DIMSTYLE (per prior reviews) | Doc still allows "2.5mm modelspace … OR annotation-scale" ambiguity; the real probe shows DIMSTYLE `Standard` with `dimscale 1.0` — i.e., nothing locked. Ambiguous wording lets that pass as "a DIMSTYLE exists". | **MEDIUM** | Lock fixed-scale per layout (this matches the Hardening Pass §6 decision); state that DIMSTYLE `Standard` = automatic FAIL_CONTRACT. (§4 patch A) |
| `24-SPEC.md` vs `24-01-PLAN.md` | matrix row label | SPEC §24B says "25-row CAD Quality matrix"; the audit file enumerates exactly 25 rows but row 25 ("Visual gate clean") is marked `SEPARATE_GATE_NOT_CAD_QUALITY`. Calling it a 25-row CAD matrix while 1 row is explicitly not-CAD is mildly misleading for counting PASS coverage. | **LOW** | Clarify "25-row matrix (24 CAD rows + 1 cross-reference to the separate Visual Live Gate)". (§4 patch E) |

---

## 3. MISSING ACCEPTANCE RULES TABLE

| Area | Missing rule | Why it matters | Proposed wording |
|---|---|---|---|
| source_status honesty | No rule forbidding `verified` when LOD300 proof primitives are absent | The probe proves a generator can stamp `verified` with no dim_id, no locked DIMSTYLE, no dim_source_map — the exact shallow-pass the SPEC bans | "A floor/discipline MUST NOT be `verified` unless ALL hold: building_id≠design_run_id, every acceptance DIMENSION has dim_id XDATA, DIMSTYLE ∈ SCAFFOLD-DIM-* (never `Standard`), dim_source_map present and hash-matched, and a live/post-deploy parser asserted them. Otherwise the maximum honest value is `preliminary`; if source missing, `needs_data`." |
| BOQ ↔ ledger | Rule exists in handoff §8A but not echoed as a blocking acceptance row in 24-SPEC §24B exit-evidence | Without a blocking row, BOQ can ship as a separate estimate and still "pass" | "BOQ acceptance is BLOCKING: every billable BOQ row MUST resolve to a Canonical Item Ledger id shared with the discipline schedule/CAD that produced it. A BOQ row with no ledger source = FAIL_CONTRACT; a schedule/CAD item missing from BOQ = FAIL_CONTRACT; missing source model = NEEDS_DATA with path." |
| voltage drop | SPEC mentions VD but does not pin the NEEDS_DATA trigger | VD is the classic fake-number risk (route length absent) | "Voltage drop MAY be `PASS_WITH_EVIDENCE` only with per-circuit route length, voltage, current, conductor size, and resistance present. If route length is absent → `NEEDS_DATA: electrical.circuits[].route_length_m`. A computed VD without route length = FAIL_CONTRACT." |
| live evidence vs probe | No rule stating the uploaded probe is NOT live proof | An executor could cite the probe ZIP as "live CAD evidence" | "The current-state probe under `scratch/cad-quality-current-state/artifacts/` is a STALE local snapshot, not live/post-deploy proof. Any CAD quality PASS_WITH_EVIDENCE MUST cite a fresh post-deploy artifact + verdict.json, never this probe." |
| 24S secret-scan scope | Security baseline lists "secret leak guard" but not WHERE it scans | A scan that misses artifacts/screenshots/traces gives false safety | "Secret-leak guard MUST scan: repo tree, CI logs, generated artifacts (PDF/XLSX/DXF/ZIP), review packets, screenshots, and traces. Absence of a scan over ANY of these = NEEDS_EVIDENCE, not PASS." |
| per-track roll-up | No explicit rule how 24A/24B/24S combine into the final status | Ambiguous combination lets a strong 24A mask a weak 24B | "Final status = worst-track floor. READY_FOR_PAID_BETA requires 24B has zero FAIL_CONTRACT AND 24S baseline all-present. READY_FOR_PILOT allowed with 24B NEEDS_DATA rows only if no FAIL_CONTRACT and all gaps classified." |
| DIMSTYLE `Standard` | No explicit forbid of the default style | Probe shows `Standard` in use; without a forbid it reads as 'has a dimstyle' | "DIMSTYLE `Standard`/`ISO-25` on any acceptance DIMENSION = FAIL_CONTRACT. Only SCAFFOLD-DIM-PLAN-*/ELEV-*/DETAIL-* are accepted." |

---

## 4. PATCH PROPOSALS (per file, markdown — no code/evidence edits)

```
NOTE: All patches are doc/spec text. Do NOT edit:
  - product code, tests, CI
  - the scratch/ evidence snapshots (probe artifacts, audit .md/.json)
The probe artifacts are read-only inputs; we tighten the DOCS that interpret them.
```

### Patch A — `src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md`

```markdown
## §5.0a source_status Honesty Lock (ADD)

A floor or discipline region MUST NOT be marked `source_status: "verified"`
unless ALL of the following are simultaneously true:
- manifest `building_id` != `design_run_id`;
- every acceptance DIMENSION carries `dim_id` XDATA (appid SCAFFOLD);
- every acceptance DIMENSION uses a SCAFFOLD-DIM-* style (DIMSTYLE `Standard`
  or `ISO-25` => FAIL_CONTRACT);
- `dim_source_map_floor-{N}.json` is present, referenced in manifest.proofs,
  and hash-matched;
- a live/post-deploy parser asserted the above on a fresh artifact.

If any condition fails, the maximum honest value is `preliminary`. If the
source model is absent, the value is `needs_data` with the exact missing path.

The current-state probe under scratch/cad-quality-current-state/artifacts/
shows both floors marked "verified" while DIMSTYLE=Standard, no dim_id XDATA,
and no dim_source_map exist. Under this lock that probe is `preliminary` at
best — it is a snapshot of the gap, not a PASS.
```

### Patch B — `.planning/phases/24-.../24-01-PLAN.md` (Wave 2 audit-consumption note)

```markdown
### Wave 2 stale-evidence guard (ADD under "Required audit rows")

- The probe `manifest.json` shows building_id != design_run_id, but the audit
  records current `exports.py` sets building_id = design_run.id. Treat the probe
  as a STALE LOCAL SNAPSHOT. The `Building != Run id` row stays NEEDS_EVIDENCE
  until a fresh LIVE export proves building_id != design_run_id from the real
  mapper. Do not cite the probe artifact as the live fix.
```

### Patch C — `.planning/STATE.md` (ADD a readiness-tracking block)

```markdown
## Phase 24 Readiness Tracking (ADD)

Final status (one of): READY_FOR_PILOT | READY_FOR_PAID_BETA | READY_FOR_SALE
                       | NEEDS_EVIDENCE | NEEDS_IMPLEMENTATION | BLOCKED_WITH_REASON

| Track | Current state | Note |
|-------|---------------|------|
| 24A Exporter Decision | NEEDS_EVIDENCE | benchmark not yet run |
| 24B CAD/Document/BOQ Quality | NEEDS_EVIDENCE | parser/live verdict not yet produced; probe is shallow |
| 24S Security Baseline | NEEDS_EVIDENCE | smoke matrix not yet run |
| **Phase 24 overall** | **NEEDS_EVIDENCE** | no track has live proof yet |

READY_FOR_SALE is forbidden until pentest + privacy/data-retention + backup/
incident policy + zero blocking quality gaps all exist.
```

### Patch D — `.planning/phases/21-c3-service-to-service-auth-planned/21-ROADMAP-TO-24.md`

```markdown
# Line 17 table row — REPLACE
| **24** | C5 | Exporter Worker Evaluation | Architecture/Deploy | Phase 23 | 1–2 days |
# WITH
| **24** | C5→Final | Exporter Worker Evaluation — **SUPERSEDED by 24-SPEC.md v2.0 (now 24A Exporter + 24B Quality + 24S Security)** | Final readiness | Phase 23.7 | final phase |
```

### Patch E — `.planning/.../24-SPEC.md` + `24-01-PLAN.md` (matrix wording)

```markdown
# REPLACE "25-row CAD Quality matrix"
# WITH
"25-row CAD Quality matrix (24 parser/live CAD rows + 1 cross-reference row to the
separate Visual Live Gate, which is not counted as CAD-parser coverage)"
```

### Patch F — `24-SPEC.md` §24B exit-evidence (ADD blocking BOQ + VD + secret-scan rows)

```markdown
Add to 24B exit evidence as BLOCKING acceptance rows:
- BOQ ledger: every billable BOQ row resolves to a Canonical Item Ledger id
  shared with its discipline schedule/CAD; orphan BOQ row or missing-from-BOQ
  schedule item = FAIL_CONTRACT; missing source model = NEEDS_DATA:<path>.
- Voltage drop: PASS only with per-circuit route length present; absent route
  length = NEEDS_DATA:electrical.circuits[].route_length_m; computed VD without
  route length = FAIL_CONTRACT.
- Secret-leak scan scope: repo + CI logs + artifacts + review packets +
  screenshots + traces; any unscanned surface = NEEDS_EVIDENCE.
```

---

## 5. PHASE 24 EXECUTION CHECKLIST FOR CIPHER

```
Read AGENTS.md first. docs-only patches above before any 24B/24S code.
Every readiness claim needs the full chain:
  source -> generator -> parser/semantic test -> live/post-deploy artifact -> review packet
```

### 24A — Exporter Decision (evaluation-heavy, avoid product code)
```
[ ] scratch/bench_exporter.py producing non-empty p50/p95/p99 for all generators + bundles
[ ] timeout risk table vs current Cloud Run gateway timeout
[ ] in-process vs separate worker vs hybrid comparison
[ ] src/docs/decisions/C5_EXPORTER_EVALUATION.md with ONE recommendation
[ ] empty/failed benchmark => NEEDS_EVIDENCE, never PASS
```

### 24B — CAD / Document / BOQ Quality (read-only audit first, code only after gap matrix)
```
[ ] refresh CAD Quality 25-row matrix from current repo (not the stale probe)
[ ] apply source_status Honesty Lock (Patch A) — kill the verified-with-no-proof path
[ ] Wave 1: canonical layer lock (E-LIGHT/E-POWER/S-PIPE + C-*), lineweight in LayerSpec,
    SCAFFOLD-DIM-* styles (forbid Standard), X-TBLK title block 10 ATTRIB
[ ] Wave 2: emit dim_source_map.json at generation + dim_id XDATA on every acceptance DIMENSION
[ ] Wave 3: cad_quality.py shared parser -> verdict.json (PASS_WITH_EVIDENCE/.../FAIL_CONTRACT)
[ ] Wave 4: blocking post-deploy CAD/document quality job, fail-closed, artifacts uploaded
[ ] Wave 5: cross-artifact BIM<->PDF<->DXF by dim_id; BOQ<->ledger by item_id
[ ] BOQ blocking rule (Patch F): orphan BOQ row or schedule-item-missing-from-BOQ = FAIL_CONTRACT
[ ] voltage drop NEEDS_DATA rule (Patch F) wired
[ ] every missing row classified: PASS_WITH_EVIDENCE | PASS_CURRENT_SHALLOW | LOCAL_ONLY |
    NEEDS_TEST_PROMOTION | NEEDS_DATA | NEEDS_IMPLEMENTATION | FAIL_CONTRACT
[ ] NEVER cite the scratch probe as live proof (Patch B stale guard)
```

### 24S — Minimum Security Baseline (smoke, not pentest)
```
[ ] project/account isolation: user A cannot read/download user B project/spec/run/export/package
[ ] artifact authorization: owner/engineer/contractor ZIP gated by role + sign-off
[ ] private artifact direct access fails (unauthenticated)
[ ] direct service/RAG/exporter access fails without gateway/auth identity
[ ] secret-leak scan over repo+logs+artifacts+packets+screenshots+traces (Patch F scope)
[ ] auth/session/CORS/rate-limit smoke
[ ] export/download emits an audit/security event
[ ] never print secret values; missing creds/env => NEEDS_EVIDENCE with exact missing env
```

### Review Packet (per REVIEW_PACKET_CONTRACT.md)
```
[ ] 24A decision result + 24B quality matrix/verdict + 24S security matrix
[ ] commands run, run IDs, artifact paths, remaining risks
[ ] final status = exactly one readiness status; READY_FOR_SALE only with the full sale gate
[ ] reviewer answers NEEDS_EVIDENCE (not PASS) if evidence insufficient
```

---

## 6. FILES NEEDED BUT NOT UPLOADED

```
The review is complete on what was uploaded. The following were referenced by the
docs but are NOT in the ZIP; they are needed to PROMOTE specific rows from
"doc-locked" to "evidence-verified". Until provided, the rows below stay
NEEDS_EVIDENCE / NEEDS_FILE — not blockers for this DOC review, but blockers for
a later PASS_WITH_EVIDENCE.

NEEDS_FILE (referenced, not uploaded):
- src/backend/app/services/exports.py        (to confirm building_id mapping line ~378)
- src/backend/app/services/drawing_conventions.py  (LayerSpec — confirm no lineweight)
- src/backend/app/services/.../dxf_generator.py    (title block A-TITLE line ~776)
- src/backend/app/services/format_validators.py    (validator layer names E-LIGHT/E-POWER/S-PIPE)
- .github/workflows/ci-cd.yml + post-deploy-live.yml  (to verify gate `needs` wiring)
- src/docs/SCAFFOLD_DOCUMENT_DETAIL_SPECIFICATION_PART2.md was uploaded (ok)
- REVIEW_PACKET_CONTRACT.md was uploaded (ok)
- LIVE_ACCEPTANCE_TEST_PROTOCOL.md was uploaded (ok)

NOT NEEDED for this doc review (sufficient evidence already in ZIP):
- the probe artifacts (floor-1.dxf / floor-2.dxf / manifest.json) — present, read.
- cad_quality_current_state_audit.md + layer_naming_mismatch.md — present, read.

NOTE: per the prompt, local D:\ paths are labels only; I did not attempt to open
them. The NEEDS_FILE list is what a follow-up upload should include if Cipher wants
this review to advance specific code-evidence rows.
```

---

## Appendix — What I verified as CONSISTENT (so it is NOT re-litigated)

```
✓ Six readiness statuses identical across 24-SPEC, 24-01-PLAN, ROADMAP
  (READY_FOR_PILOT / READY_FOR_PAID_BETA / READY_FOR_SALE / NEEDS_EVIDENCE /
   NEEDS_IMPLEMENTATION / BLOCKED_WITH_REASON).
✓ READY_FOR_SALE correctly forbidden without pentest + privacy/data-retention +
  backup/incident + zero blocking gaps (24-SPEC line 138, ROADMAP echo).
✓ BOQ-downstream-from-ledger present in handoff §8A and 24-SPEC §24B.
✓ CAD quality requires parser/live evidence (not file-open) — SPEC + PLAN + audit agree.
✓ 24S lists all 7 security checks (isolation/authz/private-access/service-policy/
  secret-leak/auth-session-cors-ratelimit/audit-trace).
✓ Non-negotiables present: no mock, 200 OK ≠ acceptance, NEEDS_DATA with path,
  NEEDS_EVIDENCE when live proof missing, no LOD300 without full chain.
✓ DISCUSSION-LOG + CONTEXT correctly mark the old evaluation-only scope as superseded.
```

---

## FINAL_DOC_STATUS

```
NEEDS_DOC_FIX

Apply patches A-F (all doc/spec text, no code/evidence edits). The single most
important one is Patch A (source_status Honesty Lock): without it, the very probe
shipped in this handoff demonstrates a "verified" package that has none of the
LOD300 primitives — the exact fake-readiness the phase exists to prevent.

After A-F land, re-run the consistency check; the docs would then be strict enough
to assign an honest Phase 24 readiness status, and this verdict can move to
DOC_READY_FOR_CIPHER.
```
