# SCAFFOLD Review Packet

## Task Identity
- **Scenario:** A / canonical_2f_3br_2bath_50sqwah_north
- **Environment:** scratch
- **Deployment URL:** N/A
- **Run at:** 2026-05-20T00:00:00Z
- **Verdict:** NEEDS_EVIDENCE

## Authority References
- `AGENTS.md`
- `src/docs/governance/REVIEW_PACKET_CONTRACT.md`
- `src/docs/reference/Refactor/01_LINEAGE_AND_SCENARIO_MATRIX.md`
- `src/docs/reference/Refactor/06_REVIEW_PACKET_TEMPLATE.md`

## Acceptance Contract
| Requirement | Level | Evidence | Verification | Status | Gap |
|---|---|---|---|---|---|
| R1 — spec.program.floor_count.value | MUST | Scenario A defines program.floor_count.value = 2 | see Verification Log | PASS | none |
| R2 — spec.program.bedroom_count.value | MUST | Scenario A defines program.bedroom_count.value = 3 | see Verification Log | PASS | none |
| R3 — spec.program.bathroom_count.value | MUST | Scenario A defines program.bathroom_count.value = 2 | see Verification Log | PASS | none |
| R4 — spec.program.occupant_count.value | MUST | Scenario A defines program.occupant_count.value = 4 | see Verification Log | PASS | none |
| R5 — spec.program.car_parking.value | MUST | Scenario A defines program.car_parking.value = 1 | see Verification Log | PASS | none |
| R6 — spec.site.area_sqw.value | MUST | Scenario A defines site.area_sqw.value = 50 | see Verification Log | PASS | none |
| R7 — spec.site.front_orientation.value | MUST | Scenario A defines site.front_orientation.value = north | see Verification Log | PASS | none |
| R8 — spec.budget.total_thb.value | MUST | Scenario A defines budget.total_thb.value = 2500000 | see Verification Log | PASS | none |
| R9 — document.FLR-PLAN-PDF | MUST | Scenario A requires FLR-PLAN-PDF | see Verification Log | NEEDS_EVIDENCE | live export/download not yet proven — static IDs only |
| R10 — document.FLR-PLAN-DXF | MUST | Scenario A requires FLR-PLAN-DXF | see Verification Log | NEEDS_EVIDENCE | live export/download not yet proven — static IDs only |
| R11 — document.BOQ-ARCH | MUST | Scenario A requires BOQ-ARCH | see Verification Log | NEEDS_EVIDENCE | live export/download not yet proven — static IDs only |
| R12 — document.BOQ-ELEC | MUST | Scenario A requires BOQ-ELEC | see Verification Log | NEEDS_EVIDENCE | live export/download not yet proven — static IDs only |
| R13 — document.BOQ-SAN | MUST | Scenario A requires BOQ-SAN | see Verification Log | NEEDS_EVIDENCE | live export/download not yet proven — static IDs only |
| R14 — document.BOQ-CONC | MUST | Scenario A requires BOQ-CONC | see Verification Log | NEEDS_EVIDENCE | live export/download not yet proven — static IDs only |
| R15 — document.OWNER-SUMMARY | MUST | Scenario A requires OWNER-SUMMARY | see Verification Log | NEEDS_EVIDENCE | live export/download not yet proven — static IDs only |
| R16 — account_isolation | MUST | test_child_resource_access.py exists but live A/B probe not run | see Verification Log | NEEDS_EVIDENCE | requires SCAFFOLD_LIVE_E2E=1 against deployed backend |

## Changed Files
- `src/backend/app/services/review_packet/builder.py`
- `src/backend/app/services/review_packet/fingerprint.py`
- `src/backend/app/services/review_packet/lineage_writer.py`
- `src/backend/tests/helpers/scenario_runner.py`
- `src/backend/tests/helpers/lineage.py`

## Evidence Matrix
| Requirement | Level | Evidence | Verification | Status | Gap |
|---|---|---|---|---|---|
| R1 — spec.program.floor_count.value | MUST | Scenario A defines program.floor_count.value = 2 | see Verification Log | PASS | none |
| R2 — spec.program.bedroom_count.value | MUST | Scenario A defines program.bedroom_count.value = 3 | see Verification Log | PASS | none |
| R3 — spec.program.bathroom_count.value | MUST | Scenario A defines program.bathroom_count.value = 2 | see Verification Log | PASS | none |
| R4 — spec.program.occupant_count.value | MUST | Scenario A defines program.occupant_count.value = 4 | see Verification Log | PASS | none |
| R5 — spec.program.car_parking.value | MUST | Scenario A defines program.car_parking.value = 1 | see Verification Log | PASS | none |
| R6 — spec.site.area_sqw.value | MUST | Scenario A defines site.area_sqw.value = 50 | see Verification Log | PASS | none |
| R7 — spec.site.front_orientation.value | MUST | Scenario A defines site.front_orientation.value = north | see Verification Log | PASS | none |
| R8 — spec.budget.total_thb.value | MUST | Scenario A defines budget.total_thb.value = 2500000 | see Verification Log | PASS | none |
| R9 — document.FLR-PLAN-PDF | MUST | Scenario A requires FLR-PLAN-PDF | see Verification Log | NEEDS_EVIDENCE | live export/download not yet proven — static IDs only |
| R10 — document.FLR-PLAN-DXF | MUST | Scenario A requires FLR-PLAN-DXF | see Verification Log | NEEDS_EVIDENCE | live export/download not yet proven — static IDs only |
| R11 — document.BOQ-ARCH | MUST | Scenario A requires BOQ-ARCH | see Verification Log | NEEDS_EVIDENCE | live export/download not yet proven — static IDs only |
| R12 — document.BOQ-ELEC | MUST | Scenario A requires BOQ-ELEC | see Verification Log | NEEDS_EVIDENCE | live export/download not yet proven — static IDs only |
| R13 — document.BOQ-SAN | MUST | Scenario A requires BOQ-SAN | see Verification Log | NEEDS_EVIDENCE | live export/download not yet proven — static IDs only |
| R14 — document.BOQ-CONC | MUST | Scenario A requires BOQ-CONC | see Verification Log | NEEDS_EVIDENCE | live export/download not yet proven — static IDs only |
| R15 — document.OWNER-SUMMARY | MUST | Scenario A requires OWNER-SUMMARY | see Verification Log | NEEDS_EVIDENCE | live export/download not yet proven — static IDs only |
| R16 — account_isolation | MUST | test_child_resource_access.py exists but live A/B probe not run | see Verification Log | NEEDS_EVIDENCE | requires SCAFFOLD_LIVE_E2E=1 against deployed backend |

## Verification Log
| Command | Result | Exit code |
|---|---|---:|
| `py -3 -m compileall src/backend/app src/ai -q` | PASS | 0 |
| `py -3 -m pytest src/backend/tests/foundation -m current -q` | PASS | 0 |
| `py -3 -m pytest src/backend/tests/review_packet -m current -q` | PASS | 0 |

## Visual and Runtime Evidence

### Visual Evidence
- Visual evidence — no evidence applicable; scenario_a_evidence.py is a backend-only static script with no UI scope

### Runtime Evidence
- Scenario A: 8 spec assertions
- 7 required document codes defined
- test_child_resource_access.py covers design-run + export isolation
- Isolation test coverage: test_child_resource_access.py validates 403 Forbidden on cross-user design-run access and cross-user export access

## Known Risks
- Static script — no live API calls; lineage IDs are synthetic
- File-open proof helpers exist but are not exercised without real exports

## Unverified Items
- Live API endpoint responses (requires DATABASE_URL)
- Account isolation via deployed web portal (requires SCAFFOLD_LIVE_E2E=1)

---

## Related Files
- `fingerprint.json` — env + commit identification
- `lineage.json` — full ID chain + hashes
- `verdict.json` — verdict reasoning + failures
