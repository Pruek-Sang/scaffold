# Lineage and Scenario Matrix — Foundation

**Document:** `01_LINEAGE_AND_SCENARIO_MATRIX.md`
**Status:** Scenario fixtures, lineage validation and seeded packet replay are implemented. Full pipeline reproducibility requires separate evidence. [Evidence tracker #43](https://github.com/Pruek-Sang/scaffold/issues/43)
**Depends on:** `00_MASTER_TEST_PLAN.md`
**Required by:** Files 02, 03, 04, 05, 06 (all other waves)
**Estimated Effort:** 2 days

---

## Table of Contents

```
0. Why This File Exists
1. The Lineage Contract
2. Canonical Brief Fixtures (Scenario A-F)
3. Orientation Permutations
4. Flag Combinations
5. Fixture Loader Module
6. Lineage Helper Module
7. Deterministic Seed Protocol
8. Scenario Execution Framework
9. Reproducibility Contract
10. Tests of the Foundation Itself
11. Acceptance Criteria
12. Common Pitfalls
```

---

## 0. Why This File Exists

Every other test file depends on this one. Three foundations:

```
1. Canonical fixtures — one set of inputs reused by every test
2. Lineage helper — one function asserts project_id → spec_id → run_id → export_id
3. Reproducibility protocol — same fixture run twice produces same artifact hashes
```

Without these, downstream tests duplicate logic and drift from each other.

---

## 1. The Lineage Contract

### 1.1 The Chain of IDs

Every pipeline stage carries forward IDs from prior stages.

```
Stage 1: Brief turn
  Inputs: project_id, user_message
  Outputs: conversation_id, message_id, mapping_run_id, spec_id, citations[*]
  Lineage assertion: spec_id.project_id == project_id

Stage 2: Materialization
  Inputs: spec_id
  Outputs: floor_ids[], room_ids[]
  Lineage assertion: floor.project_id == spec.project_id
                     room.source_spec_id == spec_id

Stage 3: Design run
  Inputs: project_id, spec_id
  Outputs: design_run_id, input_snapshot, calc_result_ids[], boq_item_ids[]
  Lineage assertion: design_run.project_id == project_id
                     design_run.spec_id == spec_id

Stage 4: Export generation
  Inputs: design_run_id
  Outputs: export_id, audit_tag, file_bytes
  Lineage assertion: export.design_run_id == design_run_id
                     audit_tag == f"SCAFFOLD-RUN:{project_id}:{spec_v}:{run_id}:{export_id}"

Stage 5: Package assembly
  Inputs: design_run_id, audience
  Outputs: package_id, manifest, zip_bytes
  Lineage assertion: every file in manifest carries audit_tag from stage 4
```

### 1.2 The Audit Tag Format

```
SCAFFOLD-RUN:{project_id}:{spec_version}:{design_run_id}:{export_id}

Example:
SCAFFOLD-RUN:proj-abc:3:run-xyz:exp-001

This tag is embedded in:
- PDF metadata (XMP) — see 02_*
- XLSX hidden sheet 'metadata' — see 02_*
- DXF block attribute on title block — see 02_*
- ZIP manifest entry per file — see 02_*
```

### 1.3 Lineage Assertion Rules

```
HARD FAIL — every test using lineage must assert:
1. All four IDs are non-null and non-empty
2. project_id matches across all stages
3. spec_id resolves to a ProjectSpec row whose project_id matches stage 1
4. design_run_id resolves to a DesignRun row whose project_id + spec_id match
5. export_id resolves to an Export row whose design_run_id matches stage 3
6. audit_tag in file content matches the computed tag
7. SHA-256 of downloaded bytes matches export.metadata.sha256 (if recorded)
```

---

## 2. Canonical Brief Fixtures

These are the 6 baseline scenarios from prior handoff §8. They MUST be reused across all wave files.

### 2.1 Fixture File: `src/backend/tests/fixtures/scenarios.yaml`

```yaml
# Canonical scenarios — source of truth for all test fixtures
# DO NOT MODIFY without coordinating across all wave files

version: 1.0
language: en  # English-first per locked decision L3
mojibake_guard_thai_present: false  # set true only in encoding tests

scenarios:

  # ──────────────────────────────────────────────
  # Scenario A — Canonical (most common case)
  # ──────────────────────────────────────────────
  - id: A
    name: canonical_2f_3br_2bath_50sqwah_north
    description: Standard Thai residential — 2 floors, 3 bedrooms
    brief_en: |
      Two-story house, 3 bedrooms, 2 bathrooms, 50 square wah lot,
      facing north, budget 2.5 million THB, 4 occupants, 1 parking.
    brief_th: |
      บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ ที่ดิน 50 ตร.วา หันหน้าทิศเหนือ
      งบ 2.5 ล้านบาท อยู่ 4 คน จอดรถ 1 คัน
    expected_spec:
      program.floor_count.value: 2
      program.bedroom_count.value: 3
      program.bathroom_count.value: 2
      program.occupant_count.value: 4
      program.car_count.value: 1
      site.land_area_sqw.value: 50
      site.front_orientation.value: north
      budget.total_thb.value: 2500000
    expected_materialization:
      floor_count: 2
      min_room_count: 5
      must_contain_kinds: [bedroom, bathroom, kitchen, living]
    expected_documents:
      must_contain_codes: [A1, A5, E1, E2, S1, C1, X1]
      min_doc_count: 7
    expected_text_in_artifacts:
      pdf_floor_plans_must_contain:
        - "2 floors"
        - "north"
        - "50"
        - "Floor 1"
        - "Floor 2"
      pdf_floor_plans_must_not_contain:
        - "south"     # because brief said north
        - "Floor 3"   # because brief said 2 floors
      xlsx_boq_must_contain_columns:
        - "Code"
        - "Description"
        - "Quantity"
        - "Unit"
        - "Total"
      xlsx_boq_row_count_min: 20
      dxf_must_contain_layers:
        - "A-WALL"
        - "A-DOOR"
        - "A-WINDOW"
        - "A-TEXT"
        - "A-DIMS"
        - "A-GRID"
        - "A-NORTH"
      dxf_must_contain_text:
        - "Floor 1"
        - "Floor 2"
        - "N"  # north arrow label

  # ──────────────────────────────────────────────
  # Scenario B — Larger / upper-floor stress
  # ──────────────────────────────────────────────
  - id: B
    name: large_3f_4br_1bath
    description: Three floors, more bedrooms, unusual bath ratio, more parking
    brief_en: |
      Three-story house, 4 bedrooms, 1 bathroom, 50 square wah lot,
      facing north, budget 5 million THB, 4 occupants, 2 parking spaces.
    brief_th: |
      บ้าน 3 ชั้น 4 ห้องนอน 1 ห้องน้ำ ที่ดิน 50 ตร.วา หันหน้าทิศเหนือ
      งบ 5 ล้านบาท อยู่ 4 คน จอดรถ 2 คัน
    expected_spec:
      program.floor_count.value: 3
      program.bedroom_count.value: 4
      program.bathroom_count.value: 1
      program.occupant_count.value: 4
      program.car_count.value: 2
      site.front_orientation.value: north
      budget.total_thb.value: 5000000
    expected_materialization:
      floor_count: 3
      min_room_count: 7
      must_contain_kinds: [bedroom, bathroom, kitchen, living]
    expected_documents:
      must_contain_codes: [A1, A5, E1, E2, S1, C1, X1]
      min_doc_count: 7
    expected_text_in_artifacts:
      pdf_floor_plans_must_contain: ["3 floors", "Floor 3"]
      pdf_floor_plans_must_not_contain: ["Floor 4"]

  # ──────────────────────────────────────────────
  # Scenario C — Minimal / small lot
  # ──────────────────────────────────────────────
  - id: C
    name: minimal_1f_2br
    description: Small house with minimal layout, no parking
    brief_en: |
      Single-story house, 2 bedrooms, 1 bathroom, 35 square wah lot,
      facing east, budget 1.8 million THB, 2 occupants, no parking.
    brief_th: |
      บ้านชั้นเดียว 2 ห้องนอน 1 ห้องน้ำ ที่ดิน 35 ตร.วา หันหน้าทิศตะวันออก
      งบ 1.8 ล้านบาท อยู่ 2 คน ไม่จอดรถ
    expected_spec:
      program.floor_count.value: 1
      program.bedroom_count.value: 2
      program.bathroom_count.value: 1
      program.occupant_count.value: 2
      program.car_count.value: 0
      site.land_area_sqw.value: 35
      site.front_orientation.value: east
      budget.total_thb.value: 1800000
    expected_materialization:
      floor_count: 1
      min_room_count: 4
    expected_documents:
      must_contain_codes: [A1, A5, E1, E2, S1, X1]
    expected_text_in_artifacts:
      pdf_floor_plans_must_contain: ["1 floor", "east", "35"]
      pdf_floor_plans_must_not_contain: ["Floor 2", "parking"]

  # ──────────────────────────────────────────────
  # Scenario D — Accessibility / west-facing
  # ──────────────────────────────────────────────
  - id: D
    name: accessibility_west_3bath
    description: Accessibility profile, west-facing (shading concern), extra bath
    brief_en: |
      Two-story house, 3 bedrooms, 3 bathrooms, 80 square wah lot,
      west-facing road, budget 3.5 million THB, elderly-friendly,
      wheelchair access required, 3 occupants.
    expected_spec:
      program.floor_count.value: 2
      program.bedroom_count.value: 3
      program.bathroom_count.value: 3
      program.occupant_count.value: 3
      site.land_area_sqw.value: 80
      site.front_orientation.value: west
      budget.total_thb.value: 3500000
      flags.accessibility.value: true
    expected_text_in_artifacts:
      pdf_floor_plans_must_contain: ["west", "80", "accessibility"]

  # ──────────────────────────────────────────────
  # Scenario E — Solar / EV / heavy kitchen
  # ──────────────────────────────────────────────
  - id: E
    name: solar_ev_thai_kitchen
    description: Catalog profile + electrical/solar/EV side effects
    brief_en: |
      Two-story house, 4 bedrooms, separate Thai kitchen with heavy cooking,
      solar-ready, EV-ready, 50 square wah lot, facing south,
      budget 4 million THB, 5 occupants, 2 parking.
    expected_spec:
      program.floor_count.value: 2
      program.bedroom_count.value: 4
      site.front_orientation.value: south
      budget.total_thb.value: 4000000
      flags.solar_ready.value: true
      flags.ev_ready.value: true
      flags.thai_kitchen.value: true
    expected_text_in_artifacts:
      pdf_floor_plans_must_contain: ["south", "solar"]
      xlsx_load_schedule_must_contain_circuits: ["EV", "solar"]

  # ──────────────────────────────────────────────
  # Scenario F — Missing data (must produce unresolved questions)
  # ──────────────────────────────────────────────
  - id: F
    name: missing_dimensions_no_orientation
    description: Brief missing plot width/depth/orientation — must NOT silently invent
    brief_en: |
      I want a house with 3 bedrooms and 2 bathrooms. Budget around 3 million.
      (Note: no lot size, no orientation, no occupant count provided.)
    expected_spec:
      program.bedroom_count.value: 3
      program.bathroom_count.value: 2
      budget.total_thb.value: 3000000
    expected_unresolved_min: 3   # must produce >= 3 unresolved questions
    expected_assumptions_min: 0  # must NOT silently default
    must_not_have:
      - "silent_orientation_default"
      - "silent_land_area_default"
```

### 2.2 Why YAML and not JSON

```
YAML chosen because:
- Comments document each scenario inline
- Multi-line strings for brief text are readable
- Lists of expected text are easy to maintain
- Test author can grep "Scenario A" and see the whole block

If your tooling prefers JSON, generate scenarios.json from this YAML in CI.
```

---

## 3. Orientation Permutations

Per prior handoff §8, every orientation must be tested.

### 3.1 Orientation Test Matrix

```yaml
# src/backend/tests/fixtures/orientation_permutations.yaml

base_scenario: A  # use Scenario A but vary orientation
permutations:
  - id: O-N
    front_orientation: north
    expected_setback_focus: front
    expected_north_arrow_direction_degrees: 0
  - id: O-NE
    front_orientation: northeast
    expected_north_arrow_direction_degrees: 45
  - id: O-E
    front_orientation: east
    expected_north_arrow_direction_degrees: 90
  - id: O-SE
    front_orientation: southeast
    expected_north_arrow_direction_degrees: 135
  - id: O-S
    front_orientation: south
    expected_north_arrow_direction_degrees: 180
  - id: O-SW
    front_orientation: southwest
    expected_north_arrow_direction_degrees: 225
  - id: O-W
    front_orientation: west
    expected_north_arrow_direction_degrees: 270
    expected_shading_recommendation: true  # west-facing needs sun shading
  - id: O-NW
    front_orientation: northwest
    expected_north_arrow_direction_degrees: 315

# Additional site permutations (corner / narrow-front)
site_permutations:
  - id: S-CORNER
    site_type: corner_plot
    expected_setback_count: 2  # corner plot has 2 front-equivalent setbacks
  - id: S-NARROW
    site_type: narrow_front
    expected_setback_warning: true
```

### 3.2 Expected Behavior per Permutation

```
For each orientation:
1. Brief mapping stores the orientation value (no silent default)
2. ProjectSpec.spec_json contains the user's orientation
3. DXF north arrow rotated to correct angle (within 1° tolerance)
4. PDF text includes the orientation word
5. Setback calculations applied to the correct side

West-facing additional check:
- PDF or assumptions note mentions sun shading recommendation
- This is a documented assumption, not a silent default

Corner plot additional check:
- Setback applied on 2 sides, not 1
- DXF dimensions show both setback faces

Narrow front additional check:
- Warning in unresolved or assumptions section
- Layout adapts (narrow rooms allowed)
```

---

## 4. Flag Combinations

Test catalog flags as independent dimensions.

### 4.1 Flag Matrix

```yaml
# src/backend/tests/fixtures/flag_combinations.yaml

base_scenario: A
flag_dimensions:
  - id: F-FUTURE-2F
    flag: future_second_floor
    expected_structural_provision: true
    expected_doc_note: "structural ready for 2nd floor"

  - id: F-FUTURE-EXT
    flag: future_extension
    expected_setback_check: true

  - id: F-ELDERLY
    flag: elderly_friendly
    expected_features: [grab_bar, wide_door, no_threshold]

  - id: F-THAI-KITCHEN
    flag: thai_kitchen_separate
    expected_room_count_delta: 1
    expected_load_kw_delta: 3.5  # extra heavy cooking load

  - id: F-OPEN-KITCHEN
    flag: open_kitchen
    expected_doc_note: "open kitchen ventilation"
    expected_room_count_delta: -1  # absorbed into living

  - id: F-SOLAR
    flag: solar_ready
    expected_load_schedule_circuit: "solar_pv_inverter"
    expected_roof_provision: true

  - id: F-EV
    flag: ev_ready
    expected_load_schedule_circuit: "ev_charger"
    expected_panel_capacity_increase: true

  - id: F-FLOOD
    flag: flood_risk
    expected_foundation_recommendation: "elevated"
    expected_assumption_present: true

combination_tests:
  - id: C-SOLAR-EV
    flags: [solar_ready, ev_ready]
    expected_panel_amp_min: 100  # larger panel for both
  - id: C-ELDERLY-THAI
    flags: [elderly_friendly, thai_kitchen_separate]
    expected_room_count_min: 7
```

### 4.2 Behavior Contract

```
Per flag:
1. Brief mapping detects flag and sets it in spec.flags.<flag_name>
2. Materialization respects flag (e.g., thai_kitchen adds room)
3. CalcResult reflects load deltas (e.g., EV adds 7.2kW circuit)
4. Documents either include the flag's effect OR explicitly state
   "not generated in current LOD" with reason

Negative test:
- If flag not in brief, spec.flags.<flag>.value MUST be false or absent
- No silent flag activation
```

---

## 5. Fixture Loader Module

Single helper to load any scenario by ID.

### 5.1 New Module: `src/backend/tests/fixtures/loader.py`

```python
"""Scenario fixture loader.

The single source of truth for canonical test inputs.
Every test that needs a brief, expected values, or assertions
imports from this module.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


FIXTURE_DIR = Path(__file__).parent
SCENARIOS_FILE = FIXTURE_DIR / "scenarios.yaml"
ORIENTATIONS_FILE = FIXTURE_DIR / "orientation_permutations.yaml"
FLAGS_FILE = FIXTURE_DIR / "flag_combinations.yaml"


@dataclass(frozen=True)
class Scenario:
    """A loaded scenario fixture."""
    id: str
    name: str
    description: str
    brief_en: str
    brief_th: str
    expected_spec: dict[str, Any]
    expected_materialization: dict[str, Any] = field(default_factory=dict)
    expected_documents: dict[str, Any] = field(default_factory=dict)
    expected_text_in_artifacts: dict[str, Any] = field(default_factory=dict)
    expected_unresolved_min: int = 0
    expected_assumptions_min: int = 0
    must_not_have: list[str] = field(default_factory=list)

    def assertion_for(self, dotted_path: str) -> Any:
        """Get an expected value by dotted path. Raises if missing."""
        keys = dotted_path.split(".")
        node: Any = {
            "spec": self.expected_spec,
            "materialization": self.expected_materialization,
            "documents": self.expected_documents,
            "text": self.expected_text_in_artifacts,
        }.get(keys[0])
        if node is None:
            raise KeyError(f"Unknown root key: {keys[0]}")
        for k in keys[1:]:
            node = node[k] if isinstance(node, dict) else None
            if node is None:
                raise KeyError(f"Path {dotted_path} not found in scenario {self.id}")
        return node


@dataclass(frozen=True)
class OrientationPermutation:
    id: str
    base_scenario_id: str
    front_orientation: str
    expected_north_arrow_direction_degrees: int
    extra_expectations: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class FlagPermutation:
    id: str
    base_scenario_id: str
    flags: list[str]
    expectations: dict[str, Any]


def load_scenarios() -> dict[str, Scenario]:
    """Load all canonical scenarios. Returns {scenario_id: Scenario}."""
    raw = yaml.safe_load(SCENARIOS_FILE.read_text(encoding="utf-8"))
    out: dict[str, Scenario] = {}
    for s in raw["scenarios"]:
        out[s["id"]] = Scenario(
            id=s["id"],
            name=s["name"],
            description=s.get("description", ""),
            brief_en=s["brief_en"].strip(),
            brief_th=s.get("brief_th", "").strip(),
            expected_spec=s.get("expected_spec", {}),
            expected_materialization=s.get("expected_materialization", {}),
            expected_documents=s.get("expected_documents", {}),
            expected_text_in_artifacts=s.get("expected_text_in_artifacts", {}),
            expected_unresolved_min=s.get("expected_unresolved_min", 0),
            expected_assumptions_min=s.get("expected_assumptions_min", 0),
            must_not_have=s.get("must_not_have", []),
        )
    return out


def get_scenario(scenario_id: str) -> Scenario:
    """Load a single scenario by id."""
    scenarios = load_scenarios()
    if scenario_id not in scenarios:
        raise KeyError(f"No scenario with id={scenario_id}")
    return scenarios[scenario_id]


def all_scenario_ids() -> list[str]:
    return sorted(load_scenarios().keys())


def load_orientation_permutations() -> list[OrientationPermutation]:
    raw = yaml.safe_load(ORIENTATIONS_FILE.read_text(encoding="utf-8"))
    base = raw["base_scenario"]
    out = []
    for p in raw["permutations"]:
        extras = {k: v for k, v in p.items()
                  if k not in {"id", "front_orientation", "expected_north_arrow_direction_degrees"}}
        out.append(OrientationPermutation(
            id=p["id"],
            base_scenario_id=base,
            front_orientation=p["front_orientation"],
            expected_north_arrow_direction_degrees=p["expected_north_arrow_direction_degrees"],
            extra_expectations=extras,
        ))
    return out


def load_flag_permutations() -> list[FlagPermutation]:
    raw = yaml.safe_load(FLAGS_FILE.read_text(encoding="utf-8"))
    base = raw["base_scenario"]
    out = []
    for f in raw.get("flag_dimensions", []):
        out.append(FlagPermutation(
            id=f["id"],
            base_scenario_id=base,
            flags=[f["flag"]],
            expectations={k: v for k, v in f.items() if k.startswith("expected_")},
        ))
    for c in raw.get("combination_tests", []):
        out.append(FlagPermutation(
            id=c["id"],
            base_scenario_id=base,
            flags=c["flags"],
            expectations={k: v for k, v in c.items() if k.startswith("expected_")},
        ))
    return out


# Convenience helpers for pytest parametrize
def all_scenarios_for_parametrize() -> list[tuple[str, Scenario]]:
    """Returns list of (id, scenario) tuples for @pytest.mark.parametrize."""
    return [(sid, s) for sid, s in sorted(load_scenarios().items())]
```

### 5.2 Usage Pattern

```python
# In any test file:
from tests.fixtures.loader import get_scenario, all_scenario_ids

def test_brief_for_scenario_a(client, user_a, project_of_a):
    scenario = get_scenario("A")
    res = client.post(
        f"/api/v1/brief/projects/{project_of_a.id}/turns",
        json={"message": scenario.brief_en},
        headers=auth_header(user_a),
    )
    assert res.status_code == 200

# Parametrized across all scenarios:
import pytest
from tests.fixtures.loader import all_scenarios_for_parametrize

@pytest.mark.parametrize("scenario_id, scenario", all_scenarios_for_parametrize())
def test_brief_for_each_scenario(client, user_a, project_of_a, scenario_id, scenario):
    res = client.post(...)
    assert ...
```

---

## 6. Lineage Helper Module

Single helper to assert the chain across stages.

### 6.1 New Module: `src/backend/tests/helpers/lineage.py`

```python
"""Lineage assertion helper.

Use in every test that runs more than one pipeline stage. Asserts
project_id → spec_id → run_id → export_id integrity end-to-end.

Also produces a LineageRecord dict that the evidence packet writer
consumes (see 06_REVIEW_PACKET_TEMPLATE.md).
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

import pytest


# Pattern for SCAFFOLD-RUN audit tag
AUDIT_TAG_PATTERN = re.compile(
    r"SCAFFOLD-RUN:"
    r"(?P<project_id>[0-9a-f-]{36}):"
    r"(?P<spec_version>\d+):"
    r"(?P<run_id>[0-9a-f-]{36}):"
    r"(?P<export_id>[0-9a-f-]{36})"
)


@dataclass
class LineageRecord:
    """Captured IDs and hashes from a single test run."""

    scenario_id: str
    test_started_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    # Stage 1: brief
    project_id: str | None = None
    conversation_id: str | None = None
    mapping_run_id: str | None = None
    spec_id: str | None = None
    spec_version: int | None = None
    citations: list[dict] = field(default_factory=list)

    # Stage 2: materialization
    floor_ids: list[str] = field(default_factory=list)
    room_ids: list[str] = field(default_factory=list)

    # Stage 3: design run
    design_run_id: str | None = None
    calc_result_ids: list[str] = field(default_factory=list)
    boq_item_ids: list[str] = field(default_factory=list)

    # Stage 4: exports
    exports: dict[str, dict] = field(default_factory=dict)
    # exports = {"A1": {"export_id": "...", "audit_tag": "...", "sha256": "..."}, ...}

    # Stage 5: packages
    packages: dict[str, dict] = field(default_factory=dict)
    # packages = {"owner": {"manifest_sha256": "...", "file_count": N}, ...}

    # Verdict
    verdict: str = "PENDING"  # PASS | NEEDS_EVIDENCE | FAIL
    failures: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


class LineageBuilder:
    """Build a LineageRecord step-by-step, asserting invariants at each step."""

    def __init__(self, scenario_id: str):
        self.record = LineageRecord(scenario_id=scenario_id)

    def capture_brief_response(self, response_json: dict, project_id: str) -> "LineageBuilder":
        """Stage 1: capture brief turn response."""
        self.record.project_id = project_id
        self.record.conversation_id = response_json.get("conversation_id")
        self.record.mapping_run_id = response_json.get("mapping_run_id")
        spec = response_json.get("spec") or {}
        self.record.spec_id = spec.get("id")
        self.record.spec_version = spec.get("version")
        self.record.citations = response_json.get("citations", [])

        # Invariants
        assert self.record.project_id, "project_id missing from brief response"
        assert self.record.mapping_run_id, "mapping_run_id missing"
        assert self.record.spec_id, "spec_id missing"
        return self

    def capture_materialization(self, floor_ids: list[str], room_ids: list[str]) -> "LineageBuilder":
        self.record.floor_ids = floor_ids
        self.record.room_ids = room_ids
        assert len(floor_ids) > 0, "no floors materialized"
        assert len(room_ids) > 0, "no rooms materialized"
        return self

    def capture_design_run(self, response_json: dict) -> "LineageBuilder":
        """Stage 3: capture design run creation response."""
        self.record.design_run_id = response_json.get("id")
        snapshot = response_json.get("input_snapshot") or {}

        # CRITICAL: spec_id in snapshot must match what we captured at brief
        snapshot_spec_id = snapshot.get("spec_id")
        if snapshot_spec_id and snapshot_spec_id != self.record.spec_id:
            self.record.failures.append(
                f"spec_id drift: brief={self.record.spec_id}, run={snapshot_spec_id}"
            )

        assert self.record.design_run_id, "design_run_id missing"
        return self

    def capture_export(self, code: str, response_json: dict, file_bytes: bytes) -> "LineageBuilder":
        """Stage 4: capture one export."""
        export_id = response_json.get("id")
        audit_tag = response_json.get("audit_tag", "")

        assert export_id, f"export_id missing for code {code}"

        # Parse audit tag and verify against captured lineage
        match = AUDIT_TAG_PATTERN.search(audit_tag)
        if not match:
            self.record.failures.append(
                f"export {code}: audit_tag malformed: {audit_tag!r}"
            )
        else:
            tag_project = match.group("project_id")
            tag_run = match.group("run_id")
            tag_export = match.group("export_id")

            if tag_project != self.record.project_id:
                self.record.failures.append(
                    f"export {code}: audit_tag project_id mismatch"
                )
            if tag_run != self.record.design_run_id:
                self.record.failures.append(
                    f"export {code}: audit_tag run_id mismatch"
                )
            if tag_export != export_id:
                self.record.failures.append(
                    f"export {code}: audit_tag export_id mismatch"
                )

        sha = hashlib.sha256(file_bytes).hexdigest()
        self.record.exports[code] = {
            "export_id": export_id,
            "audit_tag": audit_tag,
            "sha256": sha,
            "byte_count": len(file_bytes),
        }
        return self

    def capture_package(self, audience: str, manifest_bytes: bytes, file_count: int) -> "LineageBuilder":
        self.record.packages[audience] = {
            "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
            "file_count": file_count,
        }
        return self

    def finalize_verdict(self) -> "LineageBuilder":
        if self.record.failures:
            self.record.verdict = "FAIL"
        elif self.record.project_id and self.record.spec_id and self.record.design_run_id:
            if not self.record.exports:
                self.record.verdict = "NEEDS_EVIDENCE"
            else:
                self.record.verdict = "PASS"
        else:
            self.record.verdict = "NEEDS_EVIDENCE"
        return self

    def assert_no_failures(self) -> None:
        if self.record.failures:
            pytest.fail("Lineage failures:\n  " + "\n  ".join(self.record.failures))

    def to_dict(self) -> dict:
        return self.record.to_dict()


def assert_uuid(value: Any, field_name: str) -> None:
    """Assert that value is a valid UUID string."""
    try:
        UUID(str(value))
    except (ValueError, TypeError) as e:
        pytest.fail(f"{field_name} is not a valid UUID: {value!r} ({e})")


def assert_audit_tag(tag: str, project_id: str, run_id: str, export_id: str) -> None:
    """Verify audit tag format and content."""
    match = AUDIT_TAG_PATTERN.search(tag)
    if not match:
        pytest.fail(f"Audit tag malformed: {tag!r}")
    assert match.group("project_id") == project_id, "audit_tag project_id mismatch"
    assert match.group("run_id") == run_id, "audit_tag run_id mismatch"
    assert match.group("export_id") == export_id, "audit_tag export_id mismatch"
```

### 6.2 Usage Pattern

```python
# In a test:
from tests.helpers.lineage import LineageBuilder

def test_canonical_workflow_a(client, user_a, project_of_a):
    scenario = get_scenario("A")
    lineage = LineageBuilder("A")

    # Stage 1
    res = client.post(..., json={"message": scenario.brief_en}, headers=auth_header(user_a))
    lineage.capture_brief_response(res.json(), project_of_a.id)

    # Stage 3
    res = client.post(
        f"/api/v1/projects/{project_of_a.id}/design-runs",
        json={"spec_id": lineage.record.spec_id},
        headers=auth_header(user_a),
    )
    lineage.capture_design_run(res.json())

    # Stage 4
    for code in ["A1", "A5", "E1"]:
        res = client.post(...)
        download_res = client.get(f"/api/v1/exports/{res.json()['id']}/download", ...)
        lineage.capture_export(code, res.json(), download_res.content)

    lineage.finalize_verdict().assert_no_failures()
    # Evidence packet writer (06_*) consumes lineage.to_dict()
```

---

## 7. Deterministic Seed Protocol

Tests must produce identical artifacts when re-run.

### 7.1 Sources of Non-Determinism in the Pipeline

```
1. UUIDs:           uuid4() — random
2. Timestamps:      datetime.now() — wall clock
3. LLM responses:   stochastic (but Brief uses rule-based mapping, so mostly OK)
4. RAG retrieval:   stable IF corpus pinned and embedding_mode="none"
5. Test data:       random emails, project names
6. File generation: PDF embeds timestamp + PDF/A datetime; XLSX too
```

### 7.2 Mitigation Strategy

```yaml
# src/backend/tests/conftest.py — seed fixtures

@pytest.fixture(autouse=True)
def deterministic_clock(monkeypatch):
    """Freeze time for tests. Override in tests that need real time."""
    from datetime import datetime, timezone
    frozen = datetime(2026, 5, 20, 14, 30, 0, tzinfo=timezone.utc)
    monkeypatch.setattr("app.utils.now", lambda: frozen)


@pytest.fixture
def deterministic_uuids(monkeypatch):
    """Replace uuid4() with predictable sequence for this test only."""
    import uuid
    counter = [0]
    base = "00000000-0000-4000-8000-000000000000"
    def fake_uuid4():
        counter[0] += 1
        return uuid.UUID(base[:-3] + f"{counter[0]:03d}")
    monkeypatch.setattr(uuid, "uuid4", fake_uuid4)
```

### 7.3 Determinism Levels (per test)

```
Level 0 — No determinism:
   Each run produces different UUIDs and timestamps.
   Hash of artifacts will differ run-to-run.
   Used for live acceptance (real production behavior).

Level 1 — Frozen clock:
   Time fixed. UUIDs still random.
   Use for unit tests where time matters but IDs don't.

Level 2 — Frozen clock + UUID:
   Use for tests that compare artifact bytes/hashes.
   Apply both fixtures: @pytest.mark.usefixtures("deterministic_clock", "deterministic_uuids")

Level 3 — Full reproducibility:
   Level 2 + pinned RAG corpus version + frozen seed.
   Use for the canonical golden test.
```

### 7.4 Re-run Protocol

```
For the canonical golden test (Scenario A) we assert:
1. First run produces artifact_a.pdf with SHA-256 X
2. Re-run with Level 3 determinism produces same SHA-256 X
3. If they differ, identify the non-deterministic source and pin it

Tolerance for live tests:
- Lineage IDs WILL differ between runs (expected)
- But scenario-level expected_text_in_artifacts MUST match
- File sizes should be within ±5% of recorded baseline
```

---

## 8. Scenario Execution Framework

A standard way to run "scenario X end-to-end" for any wave file.

### 8.1 New Module: `src/backend/tests/helpers/scenario_runner.py`

```python
"""Scenario execution framework.

Standard end-to-end runner that any wave file can import. Takes a Scenario
fixture and a test client, executes all 5 stages, and returns a LineageBuilder
with all captured IDs.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

from tests.fixtures.loader import Scenario
from tests.helpers.lineage import LineageBuilder


@dataclass
class ScenarioRunOptions:
    """Knobs for how to run a scenario."""
    timeout_per_stage_s: int = 60
    export_codes: list[str] | None = None      # None = use scenario.expected_documents
    generate_packages: bool = True
    poll_interval_s: float = 1.0
    fail_fast: bool = True                      # raise on first stage failure


@dataclass
class ScenarioRunResult:
    """Output of run_scenario_end_to_end."""
    lineage: LineageBuilder
    stage_timings_ms: dict[str, int]
    brief_response: dict
    design_run_response: dict
    export_responses: dict[str, dict]
    package_responses: dict[str, dict]


def run_scenario_end_to_end(
    *,
    client,
    user,
    project,
    scenario: Scenario,
    auth_header_fn,
    options: ScenarioRunOptions | None = None,
) -> ScenarioRunResult:
    """Execute one scenario through every pipeline stage.

    Args:
        client: requests-style client (live or test)
        user: user fixture
        project: project fixture
        scenario: loaded Scenario fixture
        auth_header_fn: callable(user) -> dict of headers
        options: runtime knobs

    Returns:
        ScenarioRunResult with lineage and per-stage responses
    """
    options = options or ScenarioRunOptions()
    timings: dict[str, int] = {}
    lineage = LineageBuilder(scenario.id)

    # Stage 1: Submit brief
    t0 = time.monotonic()
    headers = auth_header_fn(user)
    brief_res = client.post(
        f"/api/v1/brief/projects/{project.id}/turns",
        json={"message": scenario.brief_en},
        headers=headers,
        timeout=options.timeout_per_stage_s,
    )
    timings["brief"] = int((time.monotonic() - t0) * 1000)
    if brief_res.status_code != 200:
        lineage.record.failures.append(f"brief stage failed: {brief_res.status_code}")
        if options.fail_fast:
            return ScenarioRunResult(lineage, timings, {}, {}, {}, {})
    brief_data = brief_res.json()
    lineage.capture_brief_response(brief_data, str(project.id))

    # Stage 2: Materialization is implicit (server-side); verify by reading rooms
    t0 = time.monotonic()
    canvas_res = client.get(
        f"/api/v1/projects/{project.id}/canvas-data",
        headers=headers,
        timeout=options.timeout_per_stage_s,
    )
    timings["canvas"] = int((time.monotonic() - t0) * 1000)
    if canvas_res.status_code == 200:
        canvas_data = canvas_res.json()
        floor_ids = [f["id"] for f in canvas_data.get("floors", [])]
        room_ids = [r["id"]
                    for f in canvas_data.get("floors", [])
                    for r in f.get("rooms", [])]
        if floor_ids and room_ids:
            lineage.capture_materialization(floor_ids, room_ids)

    # Stage 3: Create design run
    t0 = time.monotonic()
    run_res = client.post(
        f"/api/v1/projects/{project.id}/design-runs",
        json={"spec_id": lineage.record.spec_id},
        headers=headers,
        timeout=options.timeout_per_stage_s,
    )
    timings["design_run"] = int((time.monotonic() - t0) * 1000)
    if run_res.status_code not in (200, 201):
        lineage.record.failures.append(f"design_run stage failed: {run_res.status_code}")
        if options.fail_fast:
            return ScenarioRunResult(lineage, timings, brief_data, {}, {}, {})
    run_data = run_res.json()
    lineage.capture_design_run(run_data)

    # Stage 4: Generate + download exports
    codes = options.export_codes or scenario.expected_documents.get("must_contain_codes", [])
    export_responses: dict[str, dict] = {}
    t0 = time.monotonic()
    for code in codes:
        gen_res = client.post(
            f"/api/v1/design-runs/{lineage.record.design_run_id}/exports",
            json={"code": code},
            headers=headers,
            timeout=options.timeout_per_stage_s,
        )
        if gen_res.status_code not in (200, 201, 202):
            lineage.record.failures.append(f"export gen failed for {code}: {gen_res.status_code}")
            continue
        export_data = gen_res.json()
        export_id = export_data["id"]

        # Poll until ready if async
        deadline = time.monotonic() + options.timeout_per_stage_s
        while time.monotonic() < deadline:
            status_res = client.get(
                f"/api/v1/exports/{export_id}",
                headers=headers,
            )
            if status_res.status_code == 200 and status_res.json().get("status") == "ready":
                break
            time.sleep(options.poll_interval_s)

        # Download
        dl_res = client.get(
            f"/api/v1/exports/{export_id}/download",
            headers=headers,
            timeout=options.timeout_per_stage_s,
        )
        if dl_res.status_code != 200:
            lineage.record.failures.append(f"export download failed for {code}")
            continue
        lineage.capture_export(code, export_data, dl_res.content)
        export_responses[code] = export_data

    timings["exports"] = int((time.monotonic() - t0) * 1000)

    # Stage 5: Generate packages
    package_responses: dict[str, dict] = {}
    if options.generate_packages:
        t0 = time.monotonic()
        for audience in ["owner", "engineer", "contractor"]:
            pkg_res = client.get(
                f"/api/v1/projects/{project.id}/packages/{audience}",
                headers=headers,
                timeout=options.timeout_per_stage_s,
            )
            if pkg_res.status_code == 200:
                # Parse manifest (assume content-disposition for zip)
                package_responses[audience] = {
                    "status_code": pkg_res.status_code,
                    "byte_count": len(pkg_res.content),
                }
                lineage.capture_package(audience, pkg_res.content, file_count=0)
        timings["packages"] = int((time.monotonic() - t0) * 1000)

    lineage.finalize_verdict()
    return ScenarioRunResult(
        lineage=lineage,
        stage_timings_ms=timings,
        brief_response=brief_data,
        design_run_response=run_data,
        export_responses=export_responses,
        package_responses=package_responses,
    )
```

### 8.2 Usage in Wave Files

```python
# In 02_DOCUMENT_SEMANTIC_TESTS.md tests:
def test_pdf_floor_plan_scenario_a(client, user_a, project_of_a):
    scenario = get_scenario("A")
    result = run_scenario_end_to_end(
        client=client,
        user=user_a,
        project=project_of_a,
        scenario=scenario,
        auth_header_fn=auth_header,
    )
    result.lineage.assert_no_failures()

    # Now parse the A1 PDF
    a1_response = result.export_responses["A1"]
    # ... assert content
```

---

## 9. Reproducibility Contract

### 9.1 What "Reproducible" Means

```
Strong: Same scenario + same env → same artifact bytes (SHA-256 match)
Medium: Same scenario → same expected_text matches; sizes within ±5%
Weak:   Same scenario → no failure (lineage chain intact)
```

### 9.2 Per-Test Reproducibility Level

```
Unit tests:        Strong (with deterministic fixtures)
Semantic tests:    Medium (clocks freeze; content matches)
Live tests:        Weak (real environment; lineage intact, content matches)
Golden suite:      Strong (canonical snapshot exists; updates require approval)
```

### 9.3 Snapshot Approval Workflow

```
When a test that compares against a snapshot fails:
1. Read the diff
2. Determine: is this a regression (code drift) or an intentional change?
3. If intentional → update the snapshot, get reviewer approval in PR
4. If regression → fix the code, do NOT update the snapshot

Snapshots live at:
src/backend/tests/snapshots/<scenario_id>/<artifact>.{sha256,bytes,parsed_json}
```

---

## 10. Tests of the Foundation Itself

Test the test infrastructure.

### 10.1 New Test File: `src/backend/tests/foundation/test_fixture_loader.py`

```python
"""Tests for the fixture loader itself."""

import pytest
from tests.fixtures.loader import (
    load_scenarios,
    get_scenario,
    all_scenario_ids,
    load_orientation_permutations,
    load_flag_permutations,
)


class TestScenarioLoader:
    def test_all_scenarios_load(self):
        scenarios = load_scenarios()
        assert len(scenarios) >= 6
        assert "A" in scenarios
        assert "F" in scenarios

    def test_scenario_a_has_required_fields(self):
        s = get_scenario("A")
        assert s.brief_en
        assert s.brief_th
        assert s.expected_spec
        assert s.expected_materialization
        assert s.expected_documents

    def test_scenario_a_specific_values(self):
        s = get_scenario("A")
        assert s.expected_spec["program.floor_count.value"] == 2
        assert s.expected_spec["program.bedroom_count.value"] == 3
        assert s.expected_spec["site.front_orientation.value"] == "north"

    @pytest.mark.parametrize("sid", ["A", "B", "C", "D", "E", "F"])
    def test_scenario_exists(self, sid):
        s = get_scenario(sid)
        assert s.id == sid

    def test_orientation_permutations_cover_8_directions(self):
        perms = load_orientation_permutations()
        directions = {p.front_orientation for p in perms}
        expected = {"north", "northeast", "east", "southeast",
                    "south", "southwest", "west", "northwest"}
        assert expected.issubset(directions)

    def test_flag_permutations_cover_all_documented_flags(self):
        perms = load_flag_permutations()
        flags = {f for p in perms for f in p.flags}
        expected_min = {
            "future_second_floor", "elderly_friendly",
            "thai_kitchen_separate", "solar_ready", "ev_ready",
        }
        assert expected_min.issubset(flags)


class TestScenarioAssertionPath:
    def test_assertion_for_nested_path(self):
        s = get_scenario("A")
        v = s.assertion_for("spec.program.floor_count.value")
        assert v == 2

    def test_assertion_for_missing_path(self):
        s = get_scenario("A")
        with pytest.raises(KeyError):
            s.assertion_for("spec.nonexistent.path")
```

### 10.2 New Test File: `src/backend/tests/foundation/test_lineage_helper.py`

```python
"""Tests for the lineage helper itself."""

import pytest
from tests.helpers.lineage import (
    LineageBuilder,
    AUDIT_TAG_PATTERN,
    assert_audit_tag,
)


class TestLineageBuilder:
    def test_brief_capture_sets_ids(self):
        lb = LineageBuilder("A")
        lb.capture_brief_response({
            "conversation_id": "conv-1",
            "mapping_run_id": "11111111-1111-1111-1111-111111111111",
            "spec": {"id": "22222222-2222-2222-2222-222222222222", "version": 1},
            "citations": [],
        }, project_id="33333333-3333-3333-3333-333333333333")
        assert lb.record.project_id == "33333333-3333-3333-3333-333333333333"
        assert lb.record.spec_id == "22222222-2222-2222-2222-222222222222"
        assert lb.record.spec_version == 1

    def test_brief_capture_fails_on_missing_spec(self):
        lb = LineageBuilder("A")
        with pytest.raises(AssertionError):
            lb.capture_brief_response({}, project_id="x")

    def test_audit_tag_pattern_match(self):
        tag = ("SCAFFOLD-RUN:"
               "33333333-3333-3333-3333-333333333333:1:"
               "44444444-4444-4444-4444-444444444444:"
               "55555555-5555-5555-5555-555555555555")
        m = AUDIT_TAG_PATTERN.search(tag)
        assert m is not None
        assert m.group("project_id") == "33333333-3333-3333-3333-333333333333"
        assert m.group("spec_version") == "1"

    def test_assert_audit_tag_mismatch_raises(self):
        tag = ("SCAFFOLD-RUN:"
               "11111111-1111-1111-1111-111111111111:1:"
               "22222222-2222-2222-2222-222222222222:"
               "33333333-3333-3333-3333-333333333333")
        with pytest.raises(AssertionError):
            assert_audit_tag(
                tag,
                project_id="99999999-9999-9999-9999-999999999999",  # mismatch
                run_id="22222222-2222-2222-2222-222222222222",
                export_id="33333333-3333-3333-3333-333333333333",
            )

    def test_verdict_pass_when_complete(self):
        lb = LineageBuilder("A")
        lb.record.project_id = "x"
        lb.record.spec_id = "y"
        lb.record.design_run_id = "z"
        lb.record.exports = {"A1": {"export_id": "e1"}}
        lb.finalize_verdict()
        assert lb.record.verdict == "PASS"

    def test_verdict_fail_when_failures_present(self):
        lb = LineageBuilder("A")
        lb.record.failures.append("something went wrong")
        lb.finalize_verdict()
        assert lb.record.verdict == "FAIL"

    def test_verdict_needs_evidence_when_partial(self):
        lb = LineageBuilder("A")
        lb.record.project_id = "x"
        lb.record.spec_id = "y"
        lb.record.design_run_id = "z"
        # no exports
        lb.finalize_verdict()
        assert lb.record.verdict == "NEEDS_EVIDENCE"
```

---

## 11. Acceptance Criteria

When ALL of these are true, File 01 is complete.

```
☐ src/backend/tests/fixtures/scenarios.yaml exists with 6 scenarios (A-F)
☐ src/backend/tests/fixtures/orientation_permutations.yaml exists with 8 directions
☐ src/backend/tests/fixtures/flag_combinations.yaml exists with all documented flags
☐ src/backend/tests/fixtures/loader.py exports load_scenarios, get_scenario, etc.
☐ src/backend/tests/helpers/lineage.py exports LineageBuilder + AUDIT_TAG_PATTERN
☐ src/backend/tests/helpers/scenario_runner.py exports run_scenario_end_to_end
☐ src/backend/tests/foundation/test_fixture_loader.py — all tests pass
☐ src/backend/tests/foundation/test_lineage_helper.py — all tests pass
☐ Reproducibility fixtures (deterministic_clock, deterministic_uuids) in conftest.py
☐ Documentation comments in every module
☐ No file > 600 LOC
☐ All Python type-checked (mypy or pyright clean)
```

---

## 12. Common Pitfalls

### 12.1 Mixing Thai and English in Fixtures

```python
# WRONG — mixed language asserts
assert "ทิศเหนือ" in pdf_text or "north" in pdf_text
# Brittle: depends on which language the template happened to use

# RIGHT — assert English (per locked decision L3)
assert "north" in pdf_text
# Thai is tested separately in 04_RAG_AND_ENCODING_TESTS.md mojibake guard
```

### 12.2 Capturing IDs as Strings vs UUID Objects

```python
# WRONG — UUID and str compared with !=
assert run.spec_id == lineage.record.spec_id
# May fail if one is uuid.UUID and other is str

# RIGHT — always stringify at capture
lineage.record.spec_id = str(spec.id)
assert str(run.spec_id) == lineage.record.spec_id
```

### 12.3 Forgetting to Poll Async Generation

```python
# WRONG — assumes synchronous generation
gen_res = client.post("/api/v1/.../exports", json={"code": "A1"})
dl_res = client.get(f"/api/v1/exports/{gen_res.json()['id']}/download")
# May 404 if generator runs async

# RIGHT — poll status before download (see scenario_runner.py)
gen_res = client.post(...)
export_id = gen_res.json()["id"]
while not export_ready(client, export_id):
    time.sleep(1)
dl_res = client.get(...)
```

### 12.4 Holding Bytes in Memory for Large Files

```python
# WRONG for files > 50MB
content = response.content  # loads entire ZIP into RAM

# RIGHT — stream to disk, hash incrementally
import hashlib
h = hashlib.sha256()
with open(evidence_path, "wb") as f:
    for chunk in response.iter_content(chunk_size=64 * 1024):
        h.update(chunk)
        f.write(chunk)
sha = h.hexdigest()
```

### 12.5 Loading the YAML File on Every Test

```python
# WRONG — re-reads disk for every parametrize iteration
@pytest.fixture
def scenarios():
    return load_scenarios()  # called per test

# RIGHT — module-scoped cache
import functools

@functools.lru_cache(maxsize=1)
def _cached_scenarios():
    return load_scenarios()
```

### 12.6 Not Validating Scenario Schema at Load Time

```python
# WRONG — bad fixture surfaces as cryptic KeyError in test
s = get_scenario("A")
v = s.expected_spec["program.floor_count.value"]  # KeyError

# RIGHT — validate on load (catch fixture bugs early)
def load_scenarios():
    raw = yaml.safe_load(...)
    for s in raw["scenarios"]:
        _validate_scenario_schema(s)  # raises with clear message
    ...
```

---

## End of File 01

```
Next file: 02_DOCUMENT_SEMANTIC_TESTS.md
Reason: 02 uses scenarios + lineage + scenario_runner from this file.
```
