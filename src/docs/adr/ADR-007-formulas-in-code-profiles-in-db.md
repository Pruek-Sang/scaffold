---
title: "ADR-007: Formulas in Code, Profiles in DB"
status: accepted
date: 2026-05-02
tags: [adr, formula, code, database, standard, profile]
---

# ADR-007: Formulas in Code, Standard Profiles in DB

## Status

Accepted

## Context

The system must enforce engineering standards (Thai วสท., ACI 318, UPC, etc.) and perform deterministic calculations. Two extremes were considered:

1. **Everything in DB**: Store formula logic as SQL functions or JSON config. Downside: un-testable, un-version-controlled, hard to debug.
2. **Everything in code**: Store all parameters and thresholds hardcoded. Downside: parameter changes require code deployments; no runtime configurability for admin users.

## Decision

**Hybrid approach** with a clean boundary:

| What | Where | Why |
|------|-------|-----|
| Formula logic (math, algorithms) | **Code** (Python calculator modules) | Testable, debuggable, version-controlled |
| Rule parameters / thresholds | **DB** (via `standard_profiles` + `validation_rules`) | Admin-configurable without code deploy |
| Room templates / fixture defaults | **DB** (seed data) | Extensible via admin UI |
| Catalog data | **DB** (polymorphic `catalog_entries`) | Active/inactive, versioned, searchable |
| Validation rule logic | **Code** (Python validator modules) | Complex branching, multi-field checks |
| Validation rule config | **DB** (`validation_rules.rule_config` JSONB) | Thresholds, severity overrides |

## Consequences

### Positive

- All engineering logic is in Python — unit-testable with golden test data.
- Standard profile versions can be added/updated via seed without code changes.
- Admin can tweak thresholds (e.g., voltage drop limit from 5% to 3%) via DB update.
- Validation rules can be enabled/disabled per standard profile.

### Negative

- Two-layer architecture: code references DB config, DB config references code rule codes. Must keep in sync.
- A standard profile change requires migration/seed update + testing — not a simple config edit.
- Cannot hot-reload rule logic — only parameters.

### Neutral

- `standards_profiles` table stores the profile version (e.g., "TH-RESIDENTIAL-2026-v1.2") with `rules_json` containing threshold overrides.
- Each design run references the standard profile used (ADR-005), enabling reproducibility even if profiles change later.

## Implementation Notes

```python
# Code pattern — each calculator is a standalone module
class VoltageDropCalculator:
    name = "voltage_drop"
    required_fields = ["current_a", "length_m", "cable_resistance_ohm_per_m"]
    
    def validate_input(self, data):
        # validation logic in code
    
    def calculate(self, data, profile):
        # formula logic in code
        # threshold from profile (DB)
    
    def sanity_check(self, result, profile):
        # check against profile threshold
```

- `standards_profiles.rules_json` stores thresholds per rule code: `{"vd_230v_limit_pct": 5.0, "vd_400v_limit_pct": 3.0}`.
- Never reference LLM for engineering math — LLM translates human intent, code computes.
