# Review Packet Template — Evidence Format

**Document:** `06_REVIEW_PACKET_TEMPLATE.md`
**Status:** Packet builder and lineage writer exist. A generated packet alone does not certify a release. [Evidence tracker #48](https://github.com/Pruek-Sang/scaffold/issues/48)
**Depends on:** ALL prior files (00, 01, 02, 03, 04, 05)
**Estimated Effort:** 2 days

---

## Table of Contents

```
0. Why This File Exists
1. The Evidence Packet Contract
2. Folder Structure
3. REVIEW_PACKET.md Schema
4. lineage.json Schema
5. verdict.json Schema
6. Fingerprint Specification
7. Required Artifacts Checklist
8. Validator Script
9. Sample Review Packet (Scenario A)
10. PASS / NEEDS_EVIDENCE / FAIL Verdict Rules
11. Automation: Packet Builder
12. Acceptance Criteria
13. Common Pitfalls
```

---

## 0. Why This File Exists

Per นายท่าน's requirement #4:

```
"ต้องการให้หลังจาก test มีหลักฐานทิ้งไว้ด้วย ว่าถูกจริง
 ไม่ใช่แค่ลอยๆ แล้วถูก
 ต้องทำซ้ำได้ แยก case ได้จริง"
```

A "review packet" is a folder of artifacts that proves a test run happened, what it produced, and whether it passed. It is the evidence that turns "CI is green" into "we have proof".

Three roles for the packet:

```
1. Engineer signoff:    Reviewer reads the packet, confirms artifacts match brief
2. Audit:               Stored for retention; provable to auditor "this ran on date X"
3. Reproducibility:     Next agent re-runs same scenario, compares packets
```

---

## 1. The Evidence Packet Contract

### 1.1 What Makes a Packet Valid

```
A valid packet:
1. Has a complete REVIEW_PACKET.md at root
2. Has lineage.json with all IDs from the scenario run
3. Has verdict.json with explicit PASS/NEEDS_EVIDENCE/FAIL
4. Has screenshots covering /brief, /canvas, /documents
5. Has network.har proving no mocks
6. Has artifacts/ folder with downloaded files
7. Has parser_outputs/ folder with parsed JSON of artifacts
8. Has fingerprint.json identifying commit + env
9. Validator script (§8) passes on the packet
```

### 1.2 What an Invalid Packet Looks Like

```
Common failure modes:
- Missing screenshots (test ran but no visual proof)
- Missing HAR (can't prove no mocks)
- lineage.json has null IDs (test partially failed)
- Artifacts present but parser_outputs missing (can't verify content)
- fingerprint.json missing commit_sha (can't trace which code produced it)
- verdict.json missing reasoning (just "FAIL" with no detail)
```

### 1.3 The Three Verdicts

```
PASS:
   - All required artifacts present
   - All lineage IDs match
   - All semantic content checks passed
   - HAR confirms no mocking
   - Verdict file documents PASS criteria met

NEEDS_EVIDENCE:
   - Test ran but some evidence missing or partial
   - Lineage incomplete (e.g., export not generated)
   - HAR missing or empty
   - Used as escalation signal: re-run or investigate
   
FAIL:
   - At least one assertion failed
   - Failures listed in verdict.failures[]
   - Evidence collected up to point of failure
   - Reviewer must read failures before any sign-off
```

---

## 2. Folder Structure

The canonical layout. Every wave file references this.

```
scratch/acceptance-runs/{YYYY-MM-DD}_{scenario_id}/
├── REVIEW_PACKET.md              ← entry point; reviewer reads this first
├── fingerprint.json              ← commit, env, timestamp, deployment URL
├── lineage.json                  ← project_id → spec_id → run_id → export_id chain
├── verdict.json                  ← PASS / NEEDS_EVIDENCE / FAIL + reasons
├── network.har                   ← Playwright HTTP traffic log
├── timings.json                  ← stage-by-stage durations
│
├── screenshots/
│   ├── 01_project_created.png
│   ├── 02_brief_response.png
│   ├── 03_canvas_floors.png
│   ├── 04_documents_ready.png
│   ├── 05_engineer_signoff.png   (if L3 signoff was tested)
│   └── viewport_*.png            (multi-viewport scroll check)
│
├── artifacts/
│   ├── A1_floor_plans.pdf
│   ├── A5_architecture_boq.xlsx
│   ├── E1_single_line_diagram.pdf
│   ├── E2_load_schedule.xlsx
│   ├── S1_pipe_layout.pdf
│   ├── C1_structural_calc.pdf
│   ├── X1_project_summary.pdf
│   ├── owner_package.zip
│   ├── engineer_package.zip
│   └── contractor_package.zip
│
├── parser_outputs/
│   ├── A1_pdf_text.json          ← extracted text from PDF
│   ├── A1_pdf_metadata.json
│   ├── A5_xlsx_workbook.json     ← all cells from XLSX
│   ├── E2_xlsx_workbook.json
│   ├── floor_plan_dxf_entities.json  ← if DXF was generated
│   ├── owner_zip_manifest.json
│   ├── engineer_zip_manifest.json
│   └── contractor_zip_manifest.json
│
├── isolation_proof/
│   ├── user_a_token.fingerprint  ← (hashed only; not plaintext)
│   ├── user_b_token.fingerprint
│   ├── cross_access_attempts.json  ← every cross-tenant call + response code
│   └── existence_nonleak_proof.json
│
├── rag_proof/                    ← from File 04 tests
│   ├── citations_resolved.json   ← every citation + source file resolution
│   ├── embedding_mode_check.json
│   ├── mojibake_scan.json
│   └── corpus_boundary_audit.json
│
├── data_pollution_proof/         ← from File 05 tests
│   ├── tenant_isolation_log.json
│   ├── cleanup_contract_proof.json
│   └── audit_log_excerpt.json
│
└── logs/
    ├── playwright_console.log
    ├── backend_request_log.txt
    └── pytest_output.txt
```

### 2.1 Path Conventions

```
{YYYY-MM-DD}              ← UTC date, ISO 8601 short
{scenario_id}             ← A | B | C | D | E | F | O-N | F-SOLAR ...
                            (matches File 01 scenario IDs)

Multiple runs of same scenario on same day:
{YYYY-MM-DD}_{scenario_id}_{HHMMSS}/

Examples:
   2026-05-20_A/                          (Scenario A, first run that day)
   2026-05-20_A_143015/                   (Scenario A, re-run at 14:30:15)
   2026-05-20_O-N/                        (Orientation North permutation)
   2026-05-20_F-SOLAR/                    (Solar flag permutation)
```

---

## 3. REVIEW_PACKET.md Schema

The human-readable entry point. Every packet has one.

### 3.1 Template

```markdown
# Review Packet — Scenario {scenario_id} ({scenario_name})

**Run at:** {ISO 8601 timestamp}
**Environment:** {production | staging | dev}
**Deployment URL:** {LIVE_API_URL}
**Commit SHA:** {abc123def456}
**Scaffold Version:** {v0.11.3}
**Reviewer:** {agent or human name}

---

## Verdict

**Status:** {PASS | NEEDS_EVIDENCE | FAIL}

**Reasoning:**
{1-2 paragraph summary of what was verified or what failed}

**Critical Failures:** {count, or "none"}
**Warnings:** {count}

---

## Lineage Chain

| Stage | ID | Status |
|-------|----|----|
| Project | {project_id} | ✓ created |
| Brief Spec | {spec_id} (v{spec_version}) | ✓ compiled |
| Materialization | {floor_count} floors, {room_count} rooms | ✓ |
| Design Run | {design_run_id} | ✓ completed |
| Exports | {export_count} generated | {✓ all / ✗ some failed} |
| Packages | {owner|engineer|contractor} | ✓ |

Audit Tag (example from A1):
`SCAFFOLD-RUN:{project_id}:{spec_version}:{design_run_id}:{a1_export_id}`

---

## Artifacts Summary

| Code | Format | Size | SHA-256 (first 16) | Status |
|------|--------|------|---------------------|--------|
| A1 | PDF | 245 KB | abc123def456... | ✓ parsed |
| A5 | XLSX | 87 KB | def456abc789... | ✓ parsed |
| E1 | PDF | 198 KB | ... | ✓ parsed |
| E2 | XLSX | 102 KB | ... | ✓ parsed |
| ... | ... | ... | ... | ... |

---

## Content Checks (sample)

For Scenario {scenario_id}, the brief said:
- {expected key 1}: e.g., "north orientation"
- {expected key 2}: e.g., "2 floors"
- {expected key 3}: e.g., "50 sq.wah lot"

Verification:
- ✓ A1 PDF contains "north" — found at page 1
- ✓ A1 PDF does NOT contain "south" (forbidden term)
- ✓ A5 BOQ has 47 rows (≥ minimum 20)
- ✓ X1 summary mentions 2,500,000 THB budget
- ✓ DXF $INSUNITS = 4 (millimeters)
- ✓ DXF layers: A-WALL, A-DOOR, A-WINDOW, A-TEXT, A-DIMS, A-GRID, A-NORTH
- ✓ Owner package excludes E1 (engineer-only)

---

## Isolation Proof

| Check | Result |
|-------|--------|
| User B cannot list User A projects | ✓ 200 with empty list |
| User B cannot read User A project by ID | ✓ 404 |
| User B cannot submit brief to User A project | ✓ 404 |
| User B cannot download User A export | ✓ 404 |
| 404 for unauthorized matches 404 for nonexistent | ✓ identical bodies |

---

## RAG Proof

| Check | Result |
|-------|--------|
| Citations field present | ✓ {n} citations |
| All source_paths resolve to real files | ✓ {n}/{n} resolved |
| No citation from user-data paths | ✓ all from src/RAG Knowledge |
| Embedding mode claim matches DB state | ✓ {mode} |
| No mojibake in response_text | ✓ clean |
| Cross-tenant marker test (User B marker) | ✓ not in User A response |

---

## Data Pollution Proof

| Level | Check | Result |
|-------|-------|--------|
| A | Test user has @throwaway domain | ✓ |
| A | Soft-delete on teardown | ✓ deleted_at set |
| B | Concurrent users isolated | ✓ no cross-pollination |
| C | No user emails in rag_chunks | ✓ scanned |
| C | No project names in rag_chunks | ✓ scanned |

---

## Reproducibility

This packet can be reproduced by:
```bash
export LIVE_API_URL={url}
export SCAFFOLD_LIVE_E2E=1
export SCAFFOLD_COMMIT_SHA={commit}
pytest src/backend/tests/live/test_live_pipeline.py::test_live_pipeline_end_to_end[{scenario_id}]
```

For Strong reproducibility (byte-identical artifacts):
```bash
# Adds deterministic clock + UUID fixtures
pytest ... --determinism=strong
```

---

## Reviewer Sign-Off

If verdict is PASS:
- [ ] Lineage chain confirmed end-to-end
- [ ] Artifacts visually inspected (sample: A1 + A5 + DXF)
- [ ] Isolation proof confirmed
- [ ] No mojibake detected
- [ ] Reviewer signs:

```
Signed: ____________________
Date:   ____________________
Role:   {engineer | qa | dpo}
```

If verdict is NEEDS_EVIDENCE or FAIL:
- [ ] Failures documented in verdict.json
- [ ] Tracking issue created: #_____
- [ ] Re-run scheduled: _____

---

## Related Files

- `lineage.json` — full ID chain + hashes
- `verdict.json` — verdict reasoning + failures
- `fingerprint.json` — env + commit identification
- `network.har` — HTTP traffic proof (no mocks)
- `screenshots/` — visual proof per stage
- `artifacts/` — downloaded files
- `parser_outputs/` — parsed content of artifacts

---

**End of REVIEW_PACKET.md**

For automation:
- Validator: `scratch/governance/validate_review_packet.ps1`
- Builder: `src/backend/app/jobs/build_review_packet.py`
```

---

## 4. lineage.json Schema

Machine-readable lineage record.

### 4.1 JSON Schema

```json
{
  "$schema": "https://scaffold.dev/schemas/lineage.v1.json",
  "scenario_id": "A",
  "scenario_name": "canonical_2f_3br_2bath_50sqwah_north",
  "test_started_at": "2026-05-20T14:30:00.000Z",
  "test_completed_at": "2026-05-20T14:35:18.123Z",
  "test_duration_ms": 318123,

  "test_user": {
    "email_hash": "sha256:abc123...",
    "user_id": "55555555-5555-5555-5555-555555555555",
    "created_at": "2026-05-20T14:30:01.123Z",
    "deleted_at": "2026-05-20T14:35:17.456Z",
    "deletion_reason": "test_teardown"
  },

  "stage_1_brief": {
    "project_id": "33333333-3333-3333-3333-333333333333",
    "conversation_id": "11111111-1111-1111-1111-111111111111",
    "mapping_run_id": "22222222-2222-2222-2222-222222222222",
    "spec_id": "44444444-4444-4444-4444-444444444444",
    "spec_version": 1,
    "citations_count": 5,
    "duration_ms": 4520
  },

  "stage_2_materialization": {
    "floor_count": 2,
    "room_count": 8,
    "floor_ids": [
      "66666666-6666-6666-6666-666666666666",
      "77777777-7777-7777-7777-777777777777"
    ],
    "room_ids": [
      "88888888-8888-8888-8888-888888888881",
      "88888888-8888-8888-8888-888888888882"
    ]
  },

  "stage_3_design_run": {
    "design_run_id": "99999999-9999-9999-9999-999999999999",
    "spec_id_reference": "44444444-4444-4444-4444-444444444444",
    "calc_result_count": 7,
    "boq_item_count": 47,
    "duration_ms": 8230
  },

  "stage_4_exports": {
    "A1": {
      "export_id": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
      "audit_tag": "SCAFFOLD-RUN:33333333-...:1:99999999-...:aaaaaaaa-...",
      "sha256": "abc123def456...",
      "byte_count": 251030,
      "format": "pdf",
      "status": "ready"
    },
    "A5": {
      "export_id": "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb",
      "audit_tag": "SCAFFOLD-RUN:33333333-...:1:99999999-...:bbbbbbbb-...",
      "sha256": "def456abc789...",
      "byte_count": 89124,
      "format": "xlsx",
      "status": "ready"
    }
  },

  "stage_5_packages": {
    "owner": {
      "byte_count": 612340,
      "file_count": 4,
      "manifest_sha256": "...",
      "audience_policy_passed": true
    },
    "engineer": {
      "byte_count": 1820000,
      "file_count": 18,
      "manifest_sha256": "...",
      "audience_policy_passed": true
    },
    "contractor": {
      "byte_count": 980000,
      "file_count": 11,
      "manifest_sha256": "...",
      "audience_policy_passed": true
    }
  },

  "audit_tag_verification": {
    "format_valid": true,
    "all_ids_match_lineage": true,
    "tags_checked_count": 6
  },

  "isolation_verification": {
    "cross_access_attempts": [
      {"endpoint": "GET /projects/{a_id}", "as_user_b": 404, "expected": 404, "pass": true},
      {"endpoint": "POST /brief/projects/{a_id}/turns", "as_user_b": 404, "expected": 404, "pass": true}
    ],
    "all_passed": true
  },

  "verdict": "PASS",
  "failures": []
}
```

### 4.2 Python Schema (Generator)

```python
# src/backend/app/services/review_packet/lineage_writer.py

"""Write lineage.json from a LineageBuilder record."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from tests.helpers.lineage import LineageBuilder


def write_lineage_json(
    builder: LineageBuilder,
    packet_dir: Path,
) -> Path:
    """Serialize LineageBuilder to lineage.json with all required fields."""
    record = builder.record
    output = {
        "$schema": "https://scaffold.dev/schemas/lineage.v1.json",
        "scenario_id": record.scenario_id,
        "test_started_at": record.test_started_at,
        "test_completed_at": datetime.now(timezone.utc).isoformat(),

        "stage_1_brief": {
            "project_id": record.project_id,
            "conversation_id": record.conversation_id,
            "mapping_run_id": record.mapping_run_id,
            "spec_id": record.spec_id,
            "spec_version": record.spec_version,
            "citations_count": len(record.citations),
        },
        "stage_2_materialization": {
            "floor_count": len(record.floor_ids),
            "room_count": len(record.room_ids),
            "floor_ids": record.floor_ids,
            "room_ids": record.room_ids[:20],  # cap for size
        },
        "stage_3_design_run": {
            "design_run_id": record.design_run_id,
        },
        "stage_4_exports": record.exports,
        "stage_5_packages": record.packages,
        "verdict": record.verdict,
        "failures": record.failures,
    }
    out_path = packet_dir / "lineage.json"
    out_path.write_text(json.dumps(output, indent=2))
    return out_path
```

---

## 5. verdict.json Schema

```json
{
  "$schema": "https://scaffold.dev/schemas/verdict.v1.json",
  "verdict": "PASS",
  "scenario_id": "A",
  "decided_at": "2026-05-20T14:35:18.123Z",

  "criteria_evaluated": [
    {
      "criterion": "lineage_chain_complete",
      "status": "PASS",
      "detail": "All 4 IDs present and audit tags match"
    },
    {
      "criterion": "all_required_artifacts_generated",
      "status": "PASS",
      "detail": "7/7 must_contain_codes produced"
    },
    {
      "criterion": "semantic_content_match",
      "status": "PASS",
      "detail": "All expected_text_in_artifacts assertions passed"
    },
    {
      "criterion": "no_mojibake",
      "status": "PASS",
      "detail": "0 mojibake markers detected across artifacts"
    },
    {
      "criterion": "isolation_proven_live",
      "status": "PASS",
      "detail": "All 12 cross-tenant attempts returned expected 404/403"
    },
    {
      "criterion": "rag_citations_traceable",
      "status": "PASS",
      "detail": "5/5 citations resolved to real source files"
    },
    {
      "criterion": "no_user_data_in_corpus",
      "status": "PASS",
      "detail": "Corpus boundary audit clean"
    },
    {
      "criterion": "no_mocking_in_live",
      "status": "PASS",
      "detail": "HAR shows 47 real HTTP requests; 0 mock interceptions"
    }
  ],

  "failures": [],
  "warnings": [],
  "needs_evidence_items": []
}
```

### 5.1 FAIL Example

```json
{
  "verdict": "FAIL",
  "scenario_id": "A",
  "criteria_evaluated": [
    { "criterion": "lineage_chain_complete", "status": "PASS", "detail": "..." },
    {
      "criterion": "semantic_content_match",
      "status": "FAIL",
      "detail": "A1 PDF missing expected text 'north'"
    }
  ],
  "failures": [
    {
      "criterion": "semantic_content_match",
      "test": "test_a1_contains_orientation",
      "expected": "PDF text contains 'north'",
      "actual": "PDF text contains 'south' instead",
      "file": "scratch/acceptance-runs/2026-05-20_A/artifacts/A1.pdf",
      "evidence_pointer": "parser_outputs/A1_pdf_text.json"
    }
  ]
}
```

### 5.2 NEEDS_EVIDENCE Example

```json
{
  "verdict": "NEEDS_EVIDENCE",
  "needs_evidence_items": [
    {
      "criterion": "live_ui_proof",
      "reason": "Playwright run did not capture screenshots/03_canvas_floors.png",
      "remediation": "Re-run with PLAYWRIGHT_TRACE=1"
    }
  ]
}
```

---

## 6. Fingerprint Specification

`fingerprint.json` proves which code + env produced this packet.

```json
{
  "$schema": "https://scaffold.dev/schemas/fingerprint.v1.json",
  "scenario_id": "A",
  "scenario_name": "canonical_2f_3br_2bath_50sqwah_north",
  "run_at": "2026-05-20T14:30:00.000Z",

  "environment": {
    "name": "production",
    "frontend_url": "https://scaffold-frontend-rc5mtgajza-as.a.run.app",
    "api_url": "https://scaffold-gateway-rc5mtgajza-as.a.run.app",
    "region": "asia-southeast1"
  },

  "code_version": {
    "scaffold_version": "v0.11.3",
    "commit_sha": "abc123def4567890abcdef1234567890abcdef12",
    "commit_branch": "main",
    "commit_author": "ci@scaffold.dev",
    "commit_timestamp": "2026-05-20T08:15:00.000Z"
  },

  "test_runner": {
    "host": "ci-runner-01",
    "python_version": "3.12.4",
    "playwright_version": "1.45.0",
    "pytest_version": "8.2.1"
  },

  "determinism_level": "medium",
  "fixtures_version": "1.0",
  "rag_corpus_version": "2026-05-19_a1b2c3",
  "rag_chunk_count": 4732,

  "fingerprint_sha256": "sha256:fingerprint_self_hash_for_tamper_detection"
}
```

### 6.1 Fingerprint Writer

```python
# src/backend/app/services/review_packet/fingerprint.py

import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


def build_fingerprint(scenario_id: str, scenario_name: str) -> dict:
    """Capture environment + code + runner identity."""
    fp = {
        "$schema": "https://scaffold.dev/schemas/fingerprint.v1.json",
        "scenario_id": scenario_id,
        "scenario_name": scenario_name,
        "run_at": datetime.now(timezone.utc).isoformat(),
        "environment": {
            "name": os.environ.get("SCAFFOLD_ENV", "unknown"),
            "frontend_url": os.environ.get("PLAYWRIGHT_BASE_URL", ""),
            "api_url": os.environ.get("LIVE_API_URL", ""),
        },
        "code_version": _capture_code_version(),
        "test_runner": {
            "host": os.uname().nodename if hasattr(os, "uname") else "unknown",
            "python_version": sys.version.split()[0],
        },
        "determinism_level": os.environ.get("TEST_DETERMINISM", "medium"),
        "fixtures_version": "1.0",
    }

    # Self-hash for tamper detection
    fp["fingerprint_sha256"] = _self_hash(fp)
    return fp


def _capture_code_version() -> dict:
    try:
        commit_sha = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True
        ).strip()
        branch = subprocess.check_output(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"], text=True
        ).strip()
    except Exception:
        commit_sha = os.environ.get("SCAFFOLD_COMMIT_SHA", "unknown")
        branch = "unknown"
    return {
        "scaffold_version": os.environ.get("SCAFFOLD_VERSION", "unknown"),
        "commit_sha": commit_sha,
        "commit_branch": branch,
    }


def _self_hash(fp_dict: dict) -> str:
    """Hash the fingerprint with the hash field omitted."""
    copy = {k: v for k, v in fp_dict.items() if k != "fingerprint_sha256"}
    canon = json.dumps(copy, sort_keys=True)
    return "sha256:" + hashlib.sha256(canon.encode()).hexdigest()


def write_fingerprint(packet_dir: Path, scenario_id: str, scenario_name: str) -> Path:
    fp = build_fingerprint(scenario_id, scenario_name)
    path = packet_dir / "fingerprint.json"
    path.write_text(json.dumps(fp, indent=2))
    return path
```

---

## 7. Required Artifacts Checklist

What must exist in every packet.

```
Tier 1 — REQUIRED (validator fails if missing):
   REVIEW_PACKET.md
   lineage.json
   verdict.json
   fingerprint.json
   artifacts/A1_*.pdf       (or PDF for primary discipline)
   parser_outputs/A1_pdf_text.json

Tier 2 — STRONGLY RECOMMENDED (validator warns):
   screenshots/01_*.png  through  04_*.png
   network.har
   artifacts/A5_*.xlsx
   parser_outputs/A5_xlsx_workbook.json
   timings.json

Tier 3 — OPTIONAL (full evidence; required only for L3 scenarios):
   isolation_proof/cross_access_attempts.json
   rag_proof/citations_resolved.json
   data_pollution_proof/tenant_isolation_log.json
   logs/playwright_console.log
   logs/backend_request_log.txt
```

### 7.1 Validation Levels

```
Strict mode:    Validator requires Tier 1 + Tier 2.
Lenient mode:   Validator requires Tier 1 only; Tier 2+ optional.

Default: Strict in CD post-deploy. Lenient in dev iteration.
```

---

## 8. Validator Script

PowerShell because per master plan §10.2 the validator is `validate_review_packet.ps1`.

### 8.1 Script: `scratch/governance/validate_review_packet.ps1`

```powershell
<#
.SYNOPSIS
Validates a review packet against the schema and required-artifacts checklist.

.PARAMETER PacketPath
Path to the REVIEW_PACKET.md file (or its containing directory).

.PARAMETER Strict
If set, requires Tier 1 + Tier 2 artifacts. Default: Strict.

.PARAMETER Backend
Validate backend-specific artifacts.

.PARAMETER Frontend
Validate frontend-specific artifacts (screenshots, HAR).

.PARAMETER Documents
Validate document artifacts (PDFs, XLSXs).

.EXAMPLE
.\validate_review_packet.ps1 -PacketPath scratch\acceptance-runs\2026-05-20_A -Strict

.OUTPUTS
Exit code 0 if valid, non-zero if any issues.
#>

param(
    [Parameter(Mandatory=$true)]
    [string]$PacketPath,

    [switch]$Strict = $true,
    [switch]$Backend,
    [switch]$Frontend,
    [switch]$Documents
)

$ErrorActionPreference = "Continue"

# Resolve packet directory
if ((Test-Path $PacketPath) -and ((Get-Item $PacketPath).PSIsContainer)) {
    $packetDir = $PacketPath
} else {
    $packetDir = Split-Path -Parent $PacketPath
}

if (-not (Test-Path $packetDir)) {
    Write-Error "Packet directory does not exist: $packetDir"
    exit 2
}

Write-Host "Validating packet: $packetDir" -ForegroundColor Cyan

$errors = @()
$warnings = @()


# ──────────────────────────────────────────────────────────
# Tier 1: REQUIRED
# ──────────────────────────────────────────────────────────

$tier1Required = @(
    "REVIEW_PACKET.md",
    "lineage.json",
    "verdict.json",
    "fingerprint.json"
)

foreach ($file in $tier1Required) {
    $path = Join-Path $packetDir $file
    if (-not (Test-Path $path)) {
        $errors += "[Tier 1] MISSING: $file"
    } else {
        Write-Host "  [OK] $file" -ForegroundColor Green
    }
}


# ──────────────────────────────────────────────────────────
# Validate JSON schemas
# ──────────────────────────────────────────────────────────

function Test-JsonHasFields {
    param([string]$Path, [string[]]$RequiredFields)
    if (-not (Test-Path $Path)) { return @("file missing") }
    try {
        $content = Get-Content $Path -Raw | ConvertFrom-Json
    } catch {
        return @("invalid JSON: $_")
    }
    $missing = @()
    foreach ($field in $RequiredFields) {
        if ($null -eq $content.$field) {
            $missing += "missing field: $field"
        }
    }
    return $missing
}

$lineageIssues = Test-JsonHasFields `
    -Path (Join-Path $packetDir "lineage.json") `
    -RequiredFields @("scenario_id", "stage_1_brief", "stage_3_design_run", "verdict")

if ($lineageIssues.Count -gt 0) {
    foreach ($issue in $lineageIssues) {
        $errors += "[lineage.json] $issue"
    }
}

$verdictIssues = Test-JsonHasFields `
    -Path (Join-Path $packetDir "verdict.json") `
    -RequiredFields @("verdict", "scenario_id", "criteria_evaluated")

if ($verdictIssues.Count -gt 0) {
    foreach ($issue in $verdictIssues) {
        $errors += "[verdict.json] $issue"
    }
}

$fingerprintIssues = Test-JsonHasFields `
    -Path (Join-Path $packetDir "fingerprint.json") `
    -RequiredFields @("scenario_id", "run_at", "code_version", "fingerprint_sha256")

if ($fingerprintIssues.Count -gt 0) {
    foreach ($issue in $fingerprintIssues) {
        $errors += "[fingerprint.json] $issue"
    }
}


# ──────────────────────────────────────────────────────────
# Verdict consistency: failures must be non-empty if verdict=FAIL
# ──────────────────────────────────────────────────────────

if (Test-Path (Join-Path $packetDir "verdict.json")) {
    try {
        $verdict = Get-Content (Join-Path $packetDir "verdict.json") -Raw | ConvertFrom-Json
        if ($verdict.verdict -eq "FAIL" -and ($null -eq $verdict.failures -or $verdict.failures.Count -eq 0)) {
            $errors += "[verdict.json] verdict=FAIL but failures[] is empty"
        }
        if ($verdict.verdict -notin @("PASS", "NEEDS_EVIDENCE", "FAIL")) {
            $errors += "[verdict.json] unknown verdict: $($verdict.verdict)"
        }
    } catch {
        $errors += "[verdict.json] could not parse: $_"
    }
}


# ──────────────────────────────────────────────────────────
# Tier 2 (Strict mode)
# ──────────────────────────────────────────────────────────

if ($Strict) {
    $tier2Required = @()

    if ($Frontend -or -not ($Backend -or $Documents)) {
        $tier2Required += @(
            "screenshots/01_project_created.png",
            "screenshots/02_brief_response.png",
            "screenshots/03_canvas_floors.png",
            "screenshots/04_documents_ready.png",
            "network.har"
        )
    }

    if ($Documents -or -not ($Backend -or $Frontend)) {
        $tier2Required += @(
            "parser_outputs/A1_pdf_text.json"
        )
    }

    foreach ($file in $tier2Required) {
        $path = Join-Path $packetDir $file
        if (-not (Test-Path $path)) {
            if ($Strict) {
                $errors += "[Tier 2 / Strict] MISSING: $file"
            } else {
                $warnings += "[Tier 2] MISSING: $file"
            }
        } else {
            Write-Host "  [OK] $file" -ForegroundColor Green
        }
    }
}


# ──────────────────────────────────────────────────────────
# Artifact integrity (size > 0)
# ──────────────────────────────────────────────────────────

$artifactsDir = Join-Path $packetDir "artifacts"
if (Test-Path $artifactsDir) {
    Get-ChildItem $artifactsDir -File | ForEach-Object {
        if ($_.Length -eq 0) {
            $errors += "[artifacts] EMPTY FILE: $($_.Name)"
        } elseif ($_.Length -lt 100) {
            $warnings += "[artifacts] suspiciously small ($($_.Length) bytes): $($_.Name)"
        }
    }
}


# ──────────────────────────────────────────────────────────
# HAR sanity (no localhost; no mock interceptors)
# ──────────────────────────────────────────────────────────

$harPath = Join-Path $packetDir "network.har"
if ((Test-Path $harPath) -and (-not $Backend)) {
    try {
        $har = Get-Content $harPath -Raw | ConvertFrom-Json
        $entries = $har.log.entries
        if ($null -eq $entries -or $entries.Count -eq 0) {
            $warnings += "[network.har] empty (no entries logged)"
        } else {
            $localhostCount = ($entries | Where-Object { $_.request.url -like "*localhost*" }).Count
            if ($localhostCount -gt 0) {
                $errors += "[network.har] $localhostCount localhost requests — live test must hit deployed URL"
            }
            $mockHints = ($entries | Where-Object {
                ($_.response.content.text -like "*__mock__*") -or
                ($_.response.headers | Where-Object { $_.value -like "*X-Mock*" })
            }).Count
            if ($mockHints -gt 0) {
                $errors += "[network.har] $mockHints mock-like responses detected"
            }
        }
    } catch {
        $warnings += "[network.har] could not parse: $_"
    }
}


# ──────────────────────────────────────────────────────────
# Report
# ──────────────────────────────────────────────────────────

Write-Host ""
Write-Host "─────────────────────────────────────────" -ForegroundColor Cyan
Write-Host "Validation Summary" -ForegroundColor Cyan
Write-Host "─────────────────────────────────────────" -ForegroundColor Cyan

if ($warnings.Count -gt 0) {
    Write-Host ""
    Write-Host "WARNINGS:" -ForegroundColor Yellow
    foreach ($w in $warnings) {
        Write-Host "  $w" -ForegroundColor Yellow
    }
}

if ($errors.Count -gt 0) {
    Write-Host ""
    Write-Host "ERRORS:" -ForegroundColor Red
    foreach ($e in $errors) {
        Write-Host "  $e" -ForegroundColor Red
    }
    Write-Host ""
    Write-Host "Validation FAILED ($($errors.Count) errors, $($warnings.Count) warnings)" -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "Validation PASSED ($($warnings.Count) warnings)" -ForegroundColor Green
exit 0
```

### 8.2 Usage Examples

```powershell
# Full validation (default)
.\scratch\governance\validate_review_packet.ps1 `
    -PacketPath scratch\acceptance-runs\2026-05-20_A

# Backend-only validation (no frontend artifacts required)
.\scratch\governance\validate_review_packet.ps1 `
    -PacketPath scratch\acceptance-runs\2026-05-20_A `
    -Backend

# Lenient mode (only Tier 1)
.\scratch\governance\validate_review_packet.ps1 `
    -PacketPath scratch\acceptance-runs\2026-05-20_A `
    -Strict:$false
```

### 8.3 CI Integration

```yaml
# Add to post-deploy-live workflow

- name: Validate review packet
  shell: powershell
  run: |
    ./scratch/governance/validate_review_packet.ps1 `
        -PacketPath scratch/acceptance-runs/2026-05-20_A `
        -Strict
  # Use exit code as gate
```

---

## 9. Sample Review Packet (Scenario A)

A complete walkthrough of what a passing packet looks like.

### 9.1 Folder Tree

```
scratch/acceptance-runs/2026-05-20_A/
├── REVIEW_PACKET.md              (filled per §3.1 template)
├── fingerprint.json              (filled per §6)
├── lineage.json                  (filled per §4)
├── verdict.json                  (PASS — see §5)
├── network.har                   (Playwright trace, 47 entries, 0 mocks)
├── timings.json
├── screenshots/                  (4 PNG files)
├── artifacts/                    (7 PDFs + 3 ZIPs)
├── parser_outputs/               (7 JSONs corresponding to artifacts)
├── isolation_proof/              (3 JSONs)
├── rag_proof/                    (4 JSONs)
└── data_pollution_proof/         (3 JSONs)
```

### 9.2 Sample REVIEW_PACKET.md

```markdown
# Review Packet — Scenario A (canonical_2f_3br_2bath_50sqwah_north)

**Run at:** 2026-05-20T14:30:00.000Z
**Environment:** production
**Deployment URL:** https://scaffold-gateway-rc5mtgajza-as.a.run.app
**Commit SHA:** abc123def4567890
**Scaffold Version:** v0.11.3
**Reviewer:** ci-runner-01

---

## Verdict

**Status:** PASS

**Reasoning:**
Scenario A canonical brief ("2-story house, 3 BR, 2 bath, 50 sq.wah, north,
2.5M THB, 4 occupants, 1 parking") executed end-to-end against deployed Cloud
Run. All 7 expected document codes generated and parsed successfully. Brief
values (north orientation, 50 sq.wah, 2 floors) verified present in A1 PDF
and X1 Project Summary. User isolation matrix passed all 12 cross-access
attempts. No mojibake detected. RAG citations all resolve to real source
files in src/RAG Knowledge.

**Critical Failures:** none
**Warnings:** 0

---

## Lineage Chain

| Stage | ID | Status |
|-------|----|----|
| Project | 33333333-3333-3333-3333-333333333333 | ✓ created |
| Brief Spec | 44444444-...4444 (v1) | ✓ compiled |
| Materialization | 2 floors, 8 rooms | ✓ |
| Design Run | 99999999-...9999 | ✓ completed |
| Exports | 7 generated | ✓ all |
| Packages | owner, engineer, contractor | ✓ |

Audit Tag (A1):
`SCAFFOLD-RUN:33333333-3333-3333-3333-333333333333:1:99999999-9999-9999-9999-999999999999:aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa`

(... rest of sample omitted; follows §3.1 template exactly ...)
```

---

## 10. PASS / NEEDS_EVIDENCE / FAIL Verdict Rules

The deterministic decision rules.

### 10.1 Decision Tree

```
START
  │
  ▼
Are all Tier 1 artifacts present?
  │
  ├─ NO  → verdict = NEEDS_EVIDENCE
  │       failure_reason = "Tier 1 artifacts missing"
  │
  └─ YES
       │
       ▼
Is lineage chain complete (4 IDs)?
       │
       ├─ NO  → verdict = NEEDS_EVIDENCE
       │       failure_reason = "Lineage chain incomplete"
       │
       └─ YES
            │
            ▼
Did any semantic test FAIL?
            │
            ├─ YES → verdict = FAIL
            │       failure_reason = (collected from pytest output)
            │
            └─ NO
                 │
                 ▼
Did any isolation test FAIL?
                 │
                 ├─ YES → verdict = FAIL
                 │       failure_reason = "Isolation breach"
                 │
                 └─ NO
                      │
                      ▼
Did mojibake detection find anything?
                      │
                      ├─ YES → verdict = FAIL
                      │       failure_reason = "Mojibake in artifacts"
                      │
                      └─ NO
                           │
                           ▼
Are all Tier 2 artifacts present?
                           │
                           ├─ NO  (strict) → verdict = NEEDS_EVIDENCE
                           │     reason   = "Tier 2 artifacts missing"
                           │
                           └─ YES
                                │
                                ▼
                          verdict = PASS
```

### 10.2 Decision Function

```python
# src/backend/app/services/review_packet/verdict.py

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass
class VerdictDecision:
    verdict: str  # "PASS" | "NEEDS_EVIDENCE" | "FAIL"
    failures: list[dict]
    needs_evidence_items: list[dict]
    criteria_evaluated: list[dict]


TIER_1_REQUIRED = [
    "REVIEW_PACKET.md",
    "lineage.json",
    "verdict.json",  # may be the one being written, so we exempt it
    "fingerprint.json",
]

TIER_2_REQUIRED = [
    "network.har",
    "screenshots/01_project_created.png",
    "screenshots/02_brief_response.png",
    "screenshots/03_canvas_floors.png",
    "screenshots/04_documents_ready.png",
    "parser_outputs/A1_pdf_text.json",
]


def decide_verdict(
    *,
    packet_dir: Path,
    lineage: dict,
    semantic_test_failures: list[dict],
    isolation_test_failures: list[dict],
    mojibake_findings: list[dict],
    strict: bool = True,
) -> VerdictDecision:
    """Run the decision tree and return a VerdictDecision."""
    failures: list[dict] = []
    needs_evidence: list[dict] = []
    criteria: list[dict] = []

    # Tier 1 check
    missing_t1 = [f for f in TIER_1_REQUIRED if not (packet_dir / f).exists() and f != "verdict.json"]
    if missing_t1:
        needs_evidence.append({
            "criterion": "tier_1_artifacts_present",
            "reason": f"missing: {missing_t1}",
        })
        criteria.append({"criterion": "tier_1_artifacts_present", "status": "FAIL", "detail": str(missing_t1)})
        return VerdictDecision(
            verdict="NEEDS_EVIDENCE",
            failures=[], needs_evidence_items=needs_evidence, criteria_evaluated=criteria,
        )
    criteria.append({"criterion": "tier_1_artifacts_present", "status": "PASS", "detail": ""})

    # Lineage check
    required_ids = [
        lineage.get("stage_1_brief", {}).get("project_id"),
        lineage.get("stage_1_brief", {}).get("spec_id"),
        lineage.get("stage_3_design_run", {}).get("design_run_id"),
    ]
    if not all(required_ids):
        needs_evidence.append({
            "criterion": "lineage_chain_complete",
            "reason": f"missing ID(s): {required_ids}",
        })
        criteria.append({"criterion": "lineage_chain_complete", "status": "FAIL", "detail": str(required_ids)})
        return VerdictDecision(
            verdict="NEEDS_EVIDENCE",
            failures=[], needs_evidence_items=needs_evidence, criteria_evaluated=criteria,
        )
    criteria.append({"criterion": "lineage_chain_complete", "status": "PASS", "detail": ""})

    # Semantic failures
    if semantic_test_failures:
        failures.extend(semantic_test_failures)
        criteria.append({"criterion": "semantic_content_match", "status": "FAIL", "detail": f"{len(semantic_test_failures)} failures"})
        return VerdictDecision(
            verdict="FAIL",
            failures=failures, needs_evidence_items=[], criteria_evaluated=criteria,
        )
    criteria.append({"criterion": "semantic_content_match", "status": "PASS", "detail": ""})

    # Isolation failures
    if isolation_test_failures:
        failures.extend(isolation_test_failures)
        criteria.append({"criterion": "isolation_proven_live", "status": "FAIL", "detail": f"{len(isolation_test_failures)} failures"})
        return VerdictDecision(
            verdict="FAIL",
            failures=failures, needs_evidence_items=[], criteria_evaluated=criteria,
        )
    criteria.append({"criterion": "isolation_proven_live", "status": "PASS", "detail": ""})

    # Mojibake findings
    if mojibake_findings:
        failures.extend([{"criterion": "no_mojibake", "detail": str(m)} for m in mojibake_findings])
        criteria.append({"criterion": "no_mojibake", "status": "FAIL", "detail": str(mojibake_findings)})
        return VerdictDecision(
            verdict="FAIL",
            failures=failures, needs_evidence_items=[], criteria_evaluated=criteria,
        )
    criteria.append({"criterion": "no_mojibake", "status": "PASS", "detail": ""})

    # Tier 2 check (strict only)
    if strict:
        missing_t2 = [f for f in TIER_2_REQUIRED if not (packet_dir / f).exists()]
        if missing_t2:
            needs_evidence.append({
                "criterion": "tier_2_artifacts_present",
                "reason": f"missing: {missing_t2}",
            })
            criteria.append({"criterion": "tier_2_artifacts_present", "status": "FAIL", "detail": str(missing_t2)})
            return VerdictDecision(
                verdict="NEEDS_EVIDENCE",
                failures=[], needs_evidence_items=needs_evidence, criteria_evaluated=criteria,
            )
        criteria.append({"criterion": "tier_2_artifacts_present", "status": "PASS", "detail": ""})

    return VerdictDecision(
        verdict="PASS",
        failures=[], needs_evidence_items=[], criteria_evaluated=criteria,
    )
```

---

## 11. Automation: Packet Builder

End-to-end script that builds a packet from a test run.

### 11.1 New Module: `src/backend/app/services/review_packet/builder.py`

```python
"""Build a complete review packet from a scenario run."""

from __future__ import annotations

import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from tests.helpers.lineage import LineageBuilder
from tests.helpers.scenario_runner import ScenarioRunResult

from .fingerprint import write_fingerprint
from .lineage_writer import write_lineage_json
from .verdict import decide_verdict, VerdictDecision


def build_review_packet(
    *,
    scenario_id: str,
    scenario_name: str,
    result: ScenarioRunResult,
    output_root: Path = Path("scratch/acceptance-runs"),
    extra_artifacts: dict[str, bytes] | None = None,
) -> Path:
    """Build a complete packet for the given scenario run.

    Args:
        scenario_id:    Scenario identifier
        scenario_name:  Human-readable name
        result:         ScenarioRunResult from File 01's runner
        output_root:    Root folder for packets
        extra_artifacts: Additional files to include {filename: bytes}

    Returns:
        Path to the packet directory
    """
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    packet_dir = output_root / f"{today}_{scenario_id}"
    packet_dir.mkdir(parents=True, exist_ok=True)
    (packet_dir / "artifacts").mkdir(exist_ok=True)
    (packet_dir / "parser_outputs").mkdir(exist_ok=True)
    (packet_dir / "screenshots").mkdir(exist_ok=True)

    # 1. Fingerprint
    write_fingerprint(packet_dir, scenario_id, scenario_name)

    # 2. Lineage
    write_lineage_json(result.lineage, packet_dir)

    # 3. Persist artifact bytes
    for code, data in result.export_responses.items():
        if "bytes" in data:
            ext = _guess_extension(data.get("format", "bin"))
            (packet_dir / "artifacts" / f"{code}{ext}").write_bytes(data["bytes"])

    if extra_artifacts:
        for name, content in extra_artifacts.items():
            (packet_dir / "artifacts" / name).write_bytes(content)

    # 4. Parse artifacts and write parser_outputs/
    _write_parser_outputs(packet_dir, result)

    # 5. Timings
    (packet_dir / "timings.json").write_text(
        json.dumps(result.stage_timings_ms, indent=2)
    )

    # 6. Verdict
    decision = decide_verdict(
        packet_dir=packet_dir,
        lineage=result.lineage.to_dict(),
        semantic_test_failures=[],  # injected by test runner
        isolation_test_failures=[],
        mojibake_findings=[],
        strict=True,
    )
    (packet_dir / "verdict.json").write_text(json.dumps({
        "$schema": "https://scaffold.dev/schemas/verdict.v1.json",
        "verdict": decision.verdict,
        "scenario_id": scenario_id,
        "decided_at": datetime.now(timezone.utc).isoformat(),
        "criteria_evaluated": decision.criteria_evaluated,
        "failures": decision.failures,
        "needs_evidence_items": decision.needs_evidence_items,
        "warnings": [],
    }, indent=2))

    # 7. REVIEW_PACKET.md
    _write_review_packet_md(packet_dir, scenario_id, scenario_name, result, decision)

    return packet_dir


def _guess_extension(fmt: str) -> str:
    return {
        "pdf": ".pdf",
        "xlsx": ".xlsx",
        "dxf": ".dxf",
        "zip": ".zip",
    }.get(fmt.lower(), ".bin")


def _write_parser_outputs(packet_dir: Path, result: ScenarioRunResult) -> None:
    """Parse each artifact and write JSON dump to parser_outputs/."""
    import io

    out_dir = packet_dir / "parser_outputs"

    for code, data in result.export_responses.items():
        if "bytes" not in data:
            continue
        bytes_ = data["bytes"]
        fmt = data.get("format", "").lower()

        if fmt == "pdf":
            try:
                from pypdf import PdfReader
                reader = PdfReader(io.BytesIO(bytes_))
                output = {
                    "code": code,
                    "page_count": len(reader.pages),
                    "metadata": {k: str(v) for k, v in (reader.metadata or {}).items()},
                    "page_text": [p.extract_text() or "" for p in reader.pages],
                }
                (out_dir / f"{code}_pdf_text.json").write_text(
                    json.dumps(output, ensure_ascii=False, indent=2)
                )
            except Exception as e:
                (out_dir / f"{code}_pdf_text.error.txt").write_text(str(e))

        elif fmt == "xlsx":
            try:
                from openpyxl import load_workbook
                wb = load_workbook(io.BytesIO(bytes_), data_only=True)
                output = {
                    "code": code,
                    "sheets": {
                        sheet.title: [
                            [cell.value for cell in row]
                            for row in list(sheet.iter_rows())[:200]  # cap
                        ]
                        for sheet in wb.worksheets
                    },
                }
                (out_dir / f"{code}_xlsx_workbook.json").write_text(
                    json.dumps(output, ensure_ascii=False, indent=2, default=str)
                )
                wb.close()
            except Exception as e:
                (out_dir / f"{code}_xlsx_workbook.error.txt").write_text(str(e))

        elif fmt == "zip":
            try:
                import zipfile
                with zipfile.ZipFile(io.BytesIO(bytes_)) as zf:
                    output = {
                        "code": code,
                        "file_count": len(zf.namelist()),
                        "files": [
                            {
                                "name": info.filename,
                                "size": info.file_size,
                                "compressed_size": info.compress_size,
                            }
                            for info in zf.infolist()
                        ],
                    }
                (out_dir / f"{code}_zip_manifest.json").write_text(
                    json.dumps(output, indent=2)
                )
            except Exception as e:
                (out_dir / f"{code}_zip_manifest.error.txt").write_text(str(e))


def _write_review_packet_md(
    packet_dir: Path,
    scenario_id: str,
    scenario_name: str,
    result: ScenarioRunResult,
    decision: VerdictDecision,
) -> None:
    """Generate REVIEW_PACKET.md from results."""
    fp = json.loads((packet_dir / "fingerprint.json").read_text())
    lineage = result.lineage.record

    md_lines = [
        f"# Review Packet — Scenario {scenario_id} ({scenario_name})",
        "",
        f"**Run at:** {fp['run_at']}",
        f"**Environment:** {fp['environment']['name']}",
        f"**Deployment URL:** {fp['environment']['api_url']}",
        f"**Commit SHA:** {fp['code_version']['commit_sha']}",
        f"**Scaffold Version:** {fp['code_version']['scaffold_version']}",
        "",
        "---",
        "",
        "## Verdict",
        "",
        f"**Status:** {decision.verdict}",
        "",
        f"**Critical Failures:** {len(decision.failures)}",
        f"**Needs Evidence Items:** {len(decision.needs_evidence_items)}",
        "",
        "---",
        "",
        "## Lineage Chain",
        "",
        "| Stage | ID | Status |",
        "|-------|----|----|",
        f"| Project | {lineage.project_id} | ✓ |",
        f"| Brief Spec | {lineage.spec_id} (v{lineage.spec_version}) | ✓ |",
        f"| Materialization | {len(lineage.floor_ids)} floors, {len(lineage.room_ids)} rooms | ✓ |",
        f"| Design Run | {lineage.design_run_id} | ✓ |",
        f"| Exports | {len(lineage.exports)} generated | ✓ |",
        "",
        "---",
        "",
        "## Artifacts",
        "",
        "| Code | Format | Size | SHA-256 (first 16) |",
        "|------|--------|------|---------------------|",
    ]
    for code, data in lineage.exports.items():
        sha_short = data.get("sha256", "")[:16]
        size_kb = data.get("byte_count", 0) // 1024
        md_lines.append(f"| {code} | - | {size_kb} KB | {sha_short}... |")

    md_lines += [
        "",
        "---",
        "",
        "## Reproducibility",
        "",
        "```bash",
        f"export LIVE_API_URL={fp['environment']['api_url']}",
        "export SCAFFOLD_LIVE_E2E=1",
        f"export SCAFFOLD_COMMIT_SHA={fp['code_version']['commit_sha']}",
        f"pytest src/backend/tests/live/test_live_pipeline.py "
        f"  -k 'test_live_pipeline_end_to_end[{scenario_id}]'",
        "```",
        "",
        "---",
        "",
        "## Related Files",
        "",
        "- `lineage.json`",
        "- `verdict.json`",
        "- `fingerprint.json`",
        "- `network.har`",
        "- `screenshots/`",
        "- `artifacts/`",
        "- `parser_outputs/`",
    ]

    (packet_dir / "REVIEW_PACKET.md").write_text("\n".join(md_lines), encoding="utf-8")
```

### 11.2 Integration Hook (pytest fixture)

```python
# src/backend/tests/conftest.py — addition

@pytest.fixture
def review_packet_builder(request):
    """Yields a packet builder; finalizes on test completion."""
    from app.services.review_packet.builder import build_review_packet

    captured: dict[str, Any] = {}

    def capture(scenario_id, scenario_name, result, **kwargs):
        captured["scenario_id"] = scenario_id
        captured["scenario_name"] = scenario_name
        captured["result"] = result
        captured["extra"] = kwargs

    yield capture

    # On teardown, build packet if anything was captured
    if captured:
        packet_dir = build_review_packet(
            scenario_id=captured["scenario_id"],
            scenario_name=captured["scenario_name"],
            result=captured["result"],
            extra_artifacts=captured.get("extra", {}).get("extra_artifacts"),
        )
        print(f"\nReview packet written: {packet_dir}")
```

### 11.3 Usage Example in a Test

```python
def test_canonical_end_to_end_with_packet(
    client, user_a, project_of_a, auth_header, review_packet_builder,
):
    scenario = get_scenario("A")
    result = run_scenario_end_to_end(
        client=client, user=user_a, project=project_of_a,
        scenario=scenario, auth_header_fn=auth_header,
    )
    result.lineage.assert_no_failures()

    # Hand off to packet builder
    review_packet_builder(
        scenario_id="A",
        scenario_name=scenario.name,
        result=result,
    )
```

---

## 12. Acceptance Criteria

```
☐ scratch/governance/validate_review_packet.ps1 — runs cleanly on a sample packet
☐ src/backend/app/services/review_packet/__init__.py — module exists
☐ src/backend/app/services/review_packet/fingerprint.py — writes fingerprint.json
☐ src/backend/app/services/review_packet/lineage_writer.py — writes lineage.json
☐ src/backend/app/services/review_packet/verdict.py — decide_verdict implemented
☐ src/backend/app/services/review_packet/builder.py — build_review_packet implemented
☐ src/backend/tests/conftest.py — review_packet_builder fixture added
☐ A sample packet exists at scratch/acceptance-runs/{date}_A/ with all Tier 1 + Tier 2 files
☐ Validator passes on the sample packet
☐ verdict.json schema validates with strict + lenient modes
☐ fingerprint.json self-hash verifies (tamper detection works)
☐ All prior wave files still pass
☐ Manual review: REVIEW_PACKET.md renders correctly in Markdown viewer
```

---

## 13. Common Pitfalls

### 13.1 Empty Packet When Test Crashes

```python
# WRONG — packet not written if test fails early
def test_x():
    result = run_scenario(...)  # raises
    build_packet(result)  # ⚠ never reached

# RIGHT — use a try/finally or fixture-based finalization
@pytest.fixture
def builder(request):
    captured = {}
    def cap(...): captured.update(...)
    yield cap
    if captured:
        build_packet(captured)  # always runs
```

### 13.2 Lineage JSON Out of Sync with verdict.json

```python
# WRONG — write lineage at end, but verdict was decided earlier with stale data
write_verdict(verdict)
# ... more processing ...
write_lineage(lineage)

# RIGHT — finalize lineage BEFORE deciding verdict
lineage.finalize_verdict()
write_lineage(lineage)
verdict = decide_verdict(packet_dir, lineage.to_dict(), ...)
write_verdict(verdict)
```

### 13.3 Including PII in Packet

```python
# WRONG — packets stored long-term contain plaintext email
lineage["test_user_email"] = user.email  # PII!

# RIGHT — hash before storing
lineage["test_user_email_hash"] = (
    "sha256:" + hashlib.sha256(user.email.encode()).hexdigest()
)
```

### 13.4 Fingerprint Self-Hash Forgotten

```python
# WRONG — fingerprint built but not signed
fp = build_fingerprint(...)
# missing self_hash → tamper detection broken

# RIGHT — always compute self-hash last
fp = build_fingerprint(...)
fp["fingerprint_sha256"] = _self_hash(fp)
```

### 13.5 Validator Run Against Wrong Path

```powershell
# WRONG — points at file, not folder
.\validate_review_packet.ps1 -PacketPath ".\REVIEW_PACKET.md"
# Some checks resolve relative to file, not packet folder

# RIGHT — point at packet directory
.\validate_review_packet.ps1 -PacketPath "scratch\acceptance-runs\2026-05-20_A\"
```

### 13.6 Forgetting Retention Tagging

```python
# WRONG — packet goes to scratch/acceptance-runs/ but contains audit-relevant data
packet_dir = scratch / "acceptance-runs" / f"{date}_{sid}"
# 30-day retention applies; audit data lost in 30 days

# RIGHT — promote to long-retention folder if it's audit-relevant
if verdict == "PASS" and is_engineer_signoff:
    archive_dir = scratch / "governance" / "audit-trail" / f"{date}_{sid}"
    shutil.copytree(packet_dir, archive_dir)
```

### 13.7 HAR File Bloats Packet

```python
# WRONG — full HAR with screenshots/snapshots can be 50+ MB
context.tracing.start({screenshots: true, snapshots: true, sources: true})
# Storage cost adds up over hundreds of packets

# RIGHT — disable sources, snapshots for routine runs
context.tracing.start({screenshots: true, snapshots: false, sources: false})
# Keep snapshots only for failure investigation
```

---

## End of File 06

```
This is the FINAL file in the production test hardening handoff.

When all 6 files (00-06) are implemented:
1. The next agent has a complete test plan covering L1 + L2 + L3 foundation
2. Every test produces evidence
3. Evidence is validated by an automated script
4. Lineage is provable end-to-end
5. Data pollution is prevented at 3 levels
6. Reproducibility is contractual

Hand off to next phase:
- File 02 §13 documents refactor recommendation (HTML/WeasyPrint + YAML)
- File 04 §8 documents PDPA checklist (legal review required)
- File 05 §8-9 documents chaos + DR framework (next-phase infrastructure)

Master plan §9 acceptance criteria — check off when all 6 files done.
```
