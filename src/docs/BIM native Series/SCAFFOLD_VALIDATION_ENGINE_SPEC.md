# SCAFFOLD Validation Engine Specification

> **File:** `SCAFFOLD_VALIDATION_ENGINE_SPEC.md`
> **Purpose:** Architecture of the rules engine that validates BIM models against Thai/international standards
> **Companion to:** `SCAFFOLD_CALCULATION_ENGINE_SPEC.md` (used internally) + `SCAFFOLD_BIM_NATIVE_DOCUMENT_CATALOG.md` (Validation Report doc) + `SCAFFOLD_FRONTEND_HANDOFF.md` (Validation page)
> **Audience:** Backend engineers, QA, AI agents implementing rules
> **Version:** 1.0 (2026-05)

---

## Table of Contents

```
0. How to Read
1. Engine Philosophy (5 principles)
2. Engine Responsibilities & Boundaries
3. Rule Definition Language
4. Engine Architecture
5. Rule Categories
6. Rule Lifecycle & Versioning
7. Execution Strategy
8. Caching & Incrementality
9. Issue Reporting Format
10. Performance & Scale
11. API Contract
12. Testing Strategy
13. Extension & Custom Rules
14. Versioning
```

---

## 0. How to Read

Validation Engine: takes a BIM model, returns a list of issues. Issues are typed, scoped to objects, traceable to standards.

Reading paths:
- Writing rules: Sections 1, 3, 5, 13
- Calling validation: Sections 4, 9, 11
- Optimizing validation: Sections 7, 8, 10

---

## 1. Engine Philosophy

### 1.1 Five Principles

#### Principle 1: Every rule cites a standard

```
WRONG: rule "wall_too_thin": thickness < 100
RIGHT: rule "wall_too_thin": thickness < 100  
       # วสท. 1018-2557 §4.2.1 minimum interior wall
```

No standard = no rule. Period.

#### Principle 2: Rules are pure functions of model state

```
input:  model snapshot (immutable)
output: list of issues

Rules do NOT:
- Modify the model
- Call external services without disclosure
- Use random / non-deterministic logic
- Depend on time (except via current_date input)
```

#### Principle 3: Issues are actionable

```
WRONG: "Wall is too thin"
RIGHT: "Wall W3 (100mm) is below วสท. minimum (150mm) for load-bearing 
       exterior walls. Suggested: change type to W2 (200mm) or designate
       as non-load-bearing."
```

Every issue includes:
- What's wrong (cause)
- Where (object reference)
- Why (standard reference)
- How to fix (suggestion)

#### Principle 4: Severity reflects safety

```
critical: code violation, safety risk, blocks construction permit
warning:  best practice deviation, suboptimal, may pass review
info:     suggestion, optimization opportunity
```

Engineer signoff requires zero critical issues. Warnings can be acknowledged.

#### Principle 5: Validation is fast or incremental

```
Full validation: < 5 seconds for 1000-object project
Incremental:     < 200ms for single object change

If too slow: split into chunks, parallel, or defer to background.
```

---

## 2. Engine Responsibilities & Boundaries

### 2.1 In Scope

```
✓ Define rule registry schema
✓ Execute rules against model snapshots
✓ Generate typed issues
✓ Track rule version + standard reference
✓ Cache validation results
✓ Support incremental validation (on edit)
✓ Build rule dependency graphs
✓ Provide rule explanation API
✓ Audit every rule execution
```

### 2.2 Out of Scope

```
✗ Model storage → BIM service
✗ Calculation execution → Calc engine
✗ Issue presentation → Frontend
✗ Auto-fix → Frontend / AI service
✗ Standards corpus → RAG / standards service
```

### 2.3 Topology

```
┌──────────────┐ ┌──────────────┐ ┌──────────────┐
│  AI Service  │ │   Frontend   │ │ Doc Generator│
└──────┬───────┘ └──────┬───────┘ └──────┬───────┘
       │                │                │
       └────────────────┴────────────────┘
                        │
                   validate(model)
                        │
                        ▼
┌──────────────────────────────────────────┐
│         VALIDATION ENGINE                │
│                                          │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐│
│  │   Rule   │→ │ Executor │→ │ Reporter ││
│  │ Registry │  │ + Cache  │  │          ││
│  └──────────┘  └────┬─────┘  └──────────┘│
│                     │                    │
│                     ▼ calc_engine.execute│
│             ┌──────────────┐             │
│             │  Calc Engine │             │
│             └──────────────┘             │
└──────────────────────────────────────────┘
```

---

## 3. Rule Definition Language

### 3.1 Choice: YAML + Python predicates

Same philosophy as calculation engine: declarative envelope + sandboxed expression.

### 3.2 Rule Schema

```yaml
# rules_registry/architecture/daylight_compliance.yaml

id: arch_daylight_compliance
name: "Habitable room daylight ratio"

discipline: architecture
category: occupancy_health
severity: critical

# Required metadata
standard_ref: "TIS 1330-2546 §5.3.2"
standard_excerpt: |
  Habitable rooms (bedrooms, living, dining) require window-to-floor
  area ratio ≥ 10% for natural daylight.
  
version: "1.0.0"
last_updated: "2026-05-01"
deprecated: false

# Scope: which objects this rule applies to
scope:
  kind: room
  filter:
    is_habitable: true
  # Examples of habitable rooms: bedrooms, living, dining
  # Excludes: bathrooms, hallways, closets

# Inputs needed from model
inputs_from_model:
  - room.area_sqm
  - room.windows  # list of window objects in this room
  - room.windows[].width_mm
  - room.windows[].height_mm

# Optional: invoke calc engine for derived values
calculations:
  - id: window_floor_ratio
    formula_id: arch_window_floor_ratio
    inputs:
      room_area: $room.area_sqm
      windows: $room.windows

# The check
check:
  predicate: |
    window_floor_ratio.value >= 0.10
  pass_message: |
    Daylight compliance OK ({{ (window_floor_ratio.value * 100) | round(1) }}%)
  fail_message: |
    Room "{{ room.name_th }}" has window/floor ratio of 
    {{ (window_floor_ratio.value * 100) | round(1) }}% (required: 10%).

# When predicate fails, generate an issue
issue:
  severity: critical
  title: "Insufficient daylight"
  cause: |
    Window/floor ratio is {{ (window_floor_ratio.value * 100) | round(1) }}%, 
    below the {{ 10 }}% required by TIS 1330-2546.
  suggestion: |
    {% if largest_window %}
    Enlarge window {{ largest_window.tag }} from 
    {{ largest_window.width_mm }}×{{ largest_window.height_mm }}mm
    to provide an additional 
    {{ ((0.10 - window_floor_ratio.value) * room.area_sqm * 1_000_000) | round(0) }}mm² 
    of glass area.
    {% else %}
    Add a window of at least 
    {{ (0.10 * room.area_sqm * 1_000_000) | round(0) }}mm² to this room.
    {% endif %}
  affected_objects:
    - $room.id
    - $room.windows[]
  jump_to: $room.id

# Edge cases
edge_cases:
  - condition: "room.has_skylight"
    action: "different rule applies (arch_daylight_with_skylight)"
  - condition: "room.is_internal == true"
    action: "skip; internal rooms not subject to daylight rule"

# Dependencies
dependencies:
  - rule: arch_room_classification  # determines is_habitable
    required: true

# Performance hints
estimated_duration_ms: 50
incremental_keys:
  - room.id
  - room.windows[].id

# Test fixtures
tests:
  - name: "Compliant bedroom"
    setup:
      room:
        kind: room
        is_habitable: true
        area_sqm: 12
        name_th: "ห้องนอน 1"
        windows:
          - {width_mm: 1500, height_mm: 1200}
    expected_result: pass
    
  - name: "Insufficient daylight bedroom"
    setup:
      room:
        kind: room
        is_habitable: true
        area_sqm: 15
        windows:
          - {width_mm: 600, height_mm: 600}
    expected_result: fail
    expected_issue:
      severity: critical
      title_contains: "daylight"
```

### 3.3 Predicate Language

```python
# Allowed in check.predicate:
- Comparison operators (==, !=, <, <=, >, >=)
- Boolean logic (and, or, not)
- Arithmetic (+, -, *, /, %, **)
- Built-in: abs, min, max, round, sum, len
- Helpers: all_satisfy, any_satisfy, none_satisfy
- Access to model object properties
- Access to calculation results
- NO database access, NO HTTP, NO file I/O

# Examples:
window_floor_ratio.value >= 0.10
all_satisfy(wall.thickness >= 100 for wall in room.bounding_walls)
not any_satisfy(receptacle.distance_from_water < 1.0 for receptacle in room.receptacles)
```

### 3.4 Issue Message Templates

Use Jinja2 (sandboxed) for issue messages:

```jinja
{% if room.is_corner %}
Corner room {{ room.name_th }} requires special consideration:
{% else %}
Room {{ room.name_th }} ({{ room.area_sqm }}m²)
{% endif %}
has insufficient daylight.
```

Templates have access to:
- Rule inputs (room, calculations, etc.)
- Helper functions (filters): `round`, `abs`, etc.
- Localization functions: `_()` for translation keys

### 3.5 Quantitative Rules

Rules involving numbers always declare units:

```yaml
check:
  predicate: |
    voltage_drop_pct = (
      2 * wire.resistance_per_km * 
      circuit.current.to("A").magnitude * 
      circuit.length.to("m").magnitude / 1000
    ) / circuit.voltage.to("V").magnitude * 100
    return voltage_drop_pct <= 3.0
```

Engine ensures unit dimensions match.

---

## 4. Engine Architecture

### 4.1 Module Structure

```
validation_engine/
├── api/
│   ├── endpoints.py
│   ├── grpc.py
│   └── schemas.py
│
├── core/
│   ├── engine.py             # Main orchestration
│   ├── executor.py           # Single rule execution
│   ├── dep_resolver.py       # Rule dependencies
│   ├── scope_filter.py       # Filter objects per rule scope
│   ├── sandbox.py            # Predicate sandbox
│   └── reporter.py           # Issue compilation
│
├── registry/
│   ├── loader.py             # Load YAML rules
│   ├── validator.py          # Validate rule schemas
│   ├── version_control.py
│   └── store.py
│
├── execution/
│   ├── full_validator.py     # Full validation
│   ├── incremental.py        # Single-object validation
│   ├── parallel.py           # Parallel rule execution
│   └── prioritizer.py        # Run critical rules first
│
├── cache/
│   ├── result_cache.py
│   ├── invalidation.py
│   └── partitioning.py       # Per object_id
│
├── issue/
│   ├── issue_model.py
│   ├── deduplicator.py       # Merge duplicate issues
│   ├── prioritizer.py
│   └── i18n.py               # Thai/English messages
│
├── audit/
│   └── logger.py
│
└── observability/
    ├── metrics.py
    └── tracing.py
```

### 4.2 Execution Flow

```
1. Caller invokes validate(model_id, scope?, mode)
   mode = full | incremental | targeted
   
2. Engine: load model snapshot
   
3. Engine: determine applicable rules
   - All rules where scope.kind matches model objects
   - Filter by scope.filter conditions
   
4. Engine: check cache (per-rule-per-object)
   - Cache key: hash(rule_version + object_snapshot)
   - Cache hit: skip execution
   - Cache miss: queue for execution
   
5. Engine: build dependency graph
   - Some rules depend on others (e.g., is_habitable classification)
   - Topological sort
   
6. Engine: execute rules in priority order
   - Critical first
   - Parallel where independent
   - Time budget per rule (50ms default)
   
7. For each rule:
   a. Filter objects to which rule applies
   b. For each applicable object:
      - Build rule inputs
      - Invoke calc engine for derived values
      - Evaluate predicate
      - If fails: generate Issue
   
8. Engine: compile all issues
   - Deduplicate
   - Group by severity / discipline
   - Sort
   
9. Engine: write audit
   
10. Engine: return ValidationReport
```

### 4.3 Engine Output

```python
@dataclass
class ValidationReport:
    project_id: UUID
    model_snapshot_id: UUID
    spec_version: int
    run_id: str
    
    # Stats
    rules_executed: int
    rules_skipped: int  # via cache
    rules_failed: int   # internal errors, not issues
    objects_checked: int
    
    # Issues
    issues: List[Issue]
    issues_by_severity: dict  # {critical: 3, warning: 12, info: 8}
    issues_by_discipline: dict
    
    # Quality
    confidence: float  # how confident in validation completeness
    
    # Timing
    executed_at: datetime
    duration_ms: int
    
    # Audit
    audit_id: UUID
```

---

## 5. Rule Categories

### 5.1 Architecture Rules

```
arch_min_room_size           Room area meets minimum (TIS-1018)
arch_min_ceiling_height      Ceiling height 2.4m+ (TIS)
arch_daylight_compliance     Window/floor ratio 10%+ (TIS-1330)
arch_ventilation_compliance  Window/floor ratio 5%+ (TIS)
arch_setback_compliance      Setback meets local code
arch_fire_egress             Egress path meets code
arch_stair_dimensions        Tread/riser meets code
arch_door_clearance          Door swing space
arch_room_orientation        Recommended kitchen orientation
arch_circulation_efficiency  Hallway width
... (~30 rules)
```

### 5.2 Electrical Rules

```
elec_demand_calc_complete    Demand factor applied to all groups
elec_breaker_sizing          Breaker size correct for load
elec_wire_ampacity           Wire size adequate
elec_voltage_drop            < 3% per circuit
elec_rcd_required            RCD on wet-area circuits
elec_kitchen_dedicated       Kitchen on dedicated circuit
elec_ac_dedicated            AC on dedicated circuit
elec_outlet_spacing          Outlet every 3.6m on walls
elec_outlet_height           300mm AFF standard
elec_panel_capacity          Total demand ≤ main breaker
elec_ground_resistance       ≤ 5Ω
elec_load_balance            (3-phase) phases within 10%
... (~25 rules)
```

### 5.3 Sanitary Rules

```
sani_pipe_sizing             Pipe size adequate for WSFU
sani_slope_compliance        Waste min 1:50
sani_vent_sizing             Vent equal to or larger than waste
sani_pump_head               Pump head meets total dynamic head
sani_tank_capacity           ≥ 1 day demand
sani_septic_distance         ≥ 5m from property (Royal Decree)
sani_fixture_water_pressure  Adequate at every fixture
... (~15 rules)
```

### 5.4 Civil/Structural Rules

```
civ_load_combination         All combinations checked
civ_beam_shear               Shear capacity ≥ demand
civ_beam_moment              Moment capacity ≥ demand
civ_column_axial             Axial capacity ≥ demand
civ_footing_bearing          Bearing pressure ≤ soil capacity
civ_seismic_detail           Seismic detailing per zone
civ_concrete_cover           Min cover per ACI
civ_rebar_spacing            Per ACI
civ_min_reinforcement        Minimum rebar ratio
... (~20 rules)
```

### 5.5 Cross-Discipline Rules

```
cross_lod_consistency        LOD level consistent across disciplines
cross_clash_detection        No spatial clash (Phase 2 with 3D)
cross_engineer_signoff       All disciplines signed if status=for_construction
cross_audit_integrity        Audit trail unbroken
... (~10 rules)
```

### 5.6 Project-Level Rules

```
proj_required_documents      All required docs generated for LOD
proj_engineer_assigned       Engineer assigned before signoff
proj_completeness            All required objects present
proj_budget_consistency      BOQ totals match estimates
... (~5 rules)
```

### 5.7 Total Rule Count

```
Architecture:     ~30
Electrical:       ~25
Sanitary:         ~15
Civil:            ~20
Cross-discipline: ~10
Project:          ~5

Initial release: ~105 rules
Phase 2 target:  ~200 rules
```

---

## 6. Rule Lifecycle & Versioning

### 6.1 Rule States

```
Draft → Active → Deprecated → Removed

Draft: in development, not yet enforced
Active: enforced in validation runs
Deprecated: still runs, but flagged for replacement
   - Existing reports reference it
   - Replacement rule available
   - 12-month grace period
Removed: no longer in registry
   - Historical audit logs mark "RULE_REMOVED"
```

### 6.2 Versioning

Semantic versioning:

```
1.0.0 → 1.0.1   patch: text fix, no behavior change
1.0.0 → 1.1.0   minor: added edge case, refined predicate
1.0.0 → 2.0.0   major: changed pass/fail logic
```

### 6.3 Standard Updates

When standard publishes new edition:

```
1. Engineer reviews diff between editions
2. Identifies affected rules
3. Drafts new rule versions
4. Tests against old fixtures (where compatible)
5. Deploys as Draft → Active
6. Old rule marked Deprecated
7. Phased rollout to projects
```

### 6.4 Cross-Reference Tracking

When a calc formula changes, validation rules may need updating:

```
formula elec_btu_for_room v1 → v2:
  Calculation result may change → rule arch_room_air_conditioning may shift behavior
  
Engine warns: "Rule arch_room_air_conditioning depends on formula elec_btu_for_room.
              Formula bumped major version. Review rule for compatibility."
```

---

## 7. Execution Strategy

### 7.1 Full Validation

For initial validation or major changes:

```
1. Load all rules from registry (~105 rules)
2. Load model (all objects)
3. For each rule:
   - Filter objects in scope
   - Execute predicate
   - Record issues
4. Aggregate results
5. Cache results
6. Return report
```

Target: < 5s for 1000-object project.

### 7.2 Incremental Validation

When user edits a property:

```
1. Identify changed object(s)
2. Find rules that scope this object's kind
3. Find rules that scope objects related to this object
   (e.g., editing wall thickness affects room compliance)
4. Execute only those rules
5. Update only affected issues in cache
6. Return delta (added / removed / changed issues)
```

Target: < 200ms.

### 7.3 Targeted Validation

For specific discipline review:

```
validate(model_id, scope={"discipline": "electrical"})
```

Skips rules not in scope.

Target: < 1s.

### 7.4 Background Validation

For long-running checks (e.g., clash detection in 3D):

```
1. Queue background job
2. Return immediately with job_id
3. Run in background worker
4. WebSocket broadcasts progress
5. On completion: emit `validation.completed` event
```

### 7.5 Parallel Execution

Rules in same dependency level run in parallel:

```python
async def execute_level(rules, objects):
    tasks = []
    for rule in rules:
        applicable = filter_scope(rule, objects)
        for obj in applicable:
            tasks.append(execute_rule(rule, obj))
    
    results = await asyncio.gather(*tasks, return_exceptions=True)
    return process_results(results)
```

Concurrency limit: 50 rule executions in flight at once.

### 7.6 Priority Ordering

```
Execution order:
1. Project-level rules (cheapest, fastest fail)
2. Critical severity rules
3. Warning severity rules
4. Info severity rules

Why: surface critical issues fastest.
```

### 7.7 Timeout Handling

```
Per rule timeout: 50ms
   If exceeds: skip rule, log as warning, continue
   
Per validation run timeout: 30s
   If exceeds: return partial results
   
Per discipline timeout: 5s
   If exceeds: skip discipline, mark as "incomplete"
```

---

## 8. Caching & Incrementality

### 8.1 Cache Strategy

Two cache layers:

```
Layer 1: Per-rule, per-object
   Cache key: hash(rule_version + object_snapshot_hash)
   Stores: Pass/Fail result + issue (if any)
   TTL: invalidated on object change
   
Layer 2: Per-validation-run
   Cache key: model_snapshot_id + spec_version + rule_set_version
   Stores: full ValidationReport
   TTL: 24 hours
```

### 8.2 Invalidation Triggers

```
Invalidate Layer 1 for object O when:
  - O's properties change
  - O is deleted
  - Rule version changes (affecting rules that scope O)

Invalidate Layer 2 when:
  - Any object in model changes
  - Rule set updated
  - Calc formula updated (affecting rules using it)
```

### 8.3 Cache Hit Rate Targets

```
Layer 1 (per rule-object): > 60% on iterative editing
Layer 2 (per run): > 80% on document regeneration
```

### 8.4 Cache Storage

```
Layer 1: Redis
   - Fast access for incremental checks
   - 1M entries
   - Eviction: LRU

Layer 2: PostgreSQL
   - Audit reference
   - Query historical reports
```

---

## 9. Issue Reporting Format

### 9.1 Issue Object

```python
@dataclass
class Issue:
    id: UUID
    
    # Classification
    severity: Literal["critical", "warning", "info"]
    discipline: Literal["arch", "elec", "sani", "civ", "cross"]
    category: str  # "occupancy_health", "code_compliance", etc.
    
    # Rule reference
    rule_id: str
    rule_version: str
    
    # Standard reference
    standard_ref: str
    standard_excerpt: Optional[str]
    
    # Content (i18n keys + interpolation)
    title_key: str
    title_th: str
    title_en: str
    cause_th: str
    cause_en: str
    suggestion_th: Optional[str]
    suggestion_en: Optional[str]
    
    # Object references
    primary_object_id: Optional[UUID]
    affected_object_ids: List[UUID]
    jump_to_object_id: Optional[UUID]  # for "Jump to Canvas" button
    location_description_th: str
    location_description_en: str
    
    # Status (for tracking)
    status: Literal["open", "acknowledged", "resolved", "ignored"]
    resolved_by: Optional[UUID]
    resolved_at: Optional[datetime]
    resolution_comment: Optional[str]
    
    # Audit
    detected_at: datetime
    detected_in_run: str
    audit_id: UUID
```

### 9.2 Issue Examples

```yaml
# Critical issue:
- severity: critical
  discipline: arch
  rule_id: arch_daylight_compliance
  standard_ref: "TIS 1330-2546 §5.3.2"
  title_th: "แสงธรรมชาติไม่เพียงพอ"
  title_en: "Insufficient daylight"
  cause_th: |
    ห้องนอน 2 มีอัตราส่วนกระจกต่อพื้นที่ 7.5% (ต่ำกว่า 10% ที่กำหนด)
  cause_en: |
    Bedroom 2 has window/floor ratio of 7.5% (below 10% required).
  suggestion_th: |
    ขยายหน้าต่าง WD-2 จาก 600×600mm เป็น 900×900mm
  suggestion_en: |
    Enlarge window WD-2 from 600×600mm to 900×900mm.
  primary_object_id: room-uuid
  affected_object_ids: [room-uuid, window-uuid]
  jump_to_object_id: room-uuid
  location_description_th: "ชั้น 1 · ห้องนอน 2"
  location_description_en: "Floor 1 · Bedroom 2"
```

### 9.3 Issue Deduplication

Multiple rules may report same underlying problem:

```
Rule A: arch_min_room_size           → "Living room too small"
Rule B: arch_room_function_layout    → "Living room can't fit required furniture"

Both point to same room. Deduplicator:
- Detects: same primary_object_id, similar category
- Merges into single issue with multiple rule_refs
- Preserves all relevant detail
```

### 9.4 Issue Prioritization

```
Default sort order:
1. Severity (critical > warning > info)
2. Discipline (custom: arch > elec > sani > civ)
3. Standard severity (code violation > best practice)
4. Object impact count (rooms > walls > fixtures)
```

User can re-sort in UI.

### 9.5 Issue Lifecycle

```
open → acknowledged → resolved
                    → ignored

acknowledged: engineer has seen it, will address later
resolved:     fixed via model change (rule no longer fails)
ignored:      engineer judgment: doesn't apply (with reason)

When same issue re-appears after being "resolved":
   - System tracks reincarnation
   - Marks "regression" — alerts to investigation
```

---

## 10. Performance & Scale

### 10.1 Performance Targets

```
Full validation:
   p50: < 2s
   p95: < 5s
   p99: < 10s
   
Incremental validation (single property change):
   p50: < 100ms
   p95: < 200ms
   
Background validation (3D clash):
   p50: < 30s
   p95: < 90s
```

### 10.2 Bottleneck Analysis

Common bottlenecks:
- Calc engine calls (rules that invoke many calcs)
- Spatial indexing (clash detection)
- Cache misses

Optimizations:
- Memoize rule predicates that take same inputs
- Batch calc engine calls
- Spatial index for proximity checks (R-tree)

### 10.3 Scale Dimensions

```
Vertical:    more CPU per replica (Python GIL = limited)
Horizontal:  more replicas (stateless service scales linearly)
Caching:     reduces effective load

Target: 100 validations/sec at p95 < 5s
```

---

## 11. API Contract

### 11.1 HTTP API

```yaml
POST /v1/validate
Authorization: Bearer {token}
Body:
{
  "project_id": "uuid",
  "model_snapshot_id": "uuid",  // optional, defaults to latest
  "mode": "full" | "incremental" | "targeted" | "background",
  "scope": {
    "discipline": null,  // or "arch", "elec", "sani", "civ"
    "rule_ids": null,    // or specific rule IDs
    "object_ids": null,  // or specific objects (incremental)
    "severity": null     // or "critical", "warning", "info"
  },
  "options": {
    "force_recompute": false,
    "include_passed_checks": false,
    "include_explanations": true
  }
}

Response 200 (sync modes):
{
  "report": {
    "project_id": "uuid",
    "model_snapshot_id": "uuid",
    "issues": [
      { ...Issue object... }
    ],
    "stats": {
      "rules_executed": 105,
      "rules_skipped": 23,
      "objects_checked": 487,
      "duration_ms": 2340
    }
  }
}

Response 202 (background mode):
{
  "job_id": "uuid",
  "status_url": "/v1/validate/jobs/{job_id}",
  "estimated_duration_s": 30
}

POST /v1/validate/issues/{issue_id}/resolve
Body:
{
  "comment": "Window enlarged to 900×900",
  "verification_model_snapshot_id": "uuid"
}
Response 204

POST /v1/validate/issues/{issue_id}/acknowledge
Body:
{
  "reason": "Will fix in next revision",
  "deadline": "2026-06-01"
}
Response 204

POST /v1/validate/issues/{issue_id}/ignore
Authorization: Bearer {token}  // engineer-only
Body:
{
  "reason": "Site-specific exemption per local authority",
  "evidence_url": "https://..."
}
Response 204

GET /v1/validate/rules
GET /v1/validate/rules/{rule_id}
GET /v1/validate/rules/{rule_id}/test-fixtures
GET /v1/validate/standards/{standard_id}
```

### 11.2 WebSocket Events

For background validations:

```
event: validation.progress
data: {"job_id": "...", "percent": 45, "current_rule": "..."}

event: validation.completed
data: {"job_id": "...", "report_id": "...", "summary": {...}}

event: validation.issue_added
data: {"issue_id": "...", "severity": "critical", ...}

event: validation.issue_resolved
data: {"issue_id": "..."}
```

---

## 12. Testing Strategy

### 12.1 Per-Rule Tests

Each rule YAML has tests. Test runner:

```
1. Load rule
2. For each test fixture:
   - Construct minimal model
   - Run rule
   - Assert outcome (pass/fail) matches expected
   - Assert issue content matches (if expected)
3. Report results
```

### 12.2 Coverage Requirements

```
Every active rule: ≥ 3 test cases
   - Compliant case
   - Non-compliant case
   - Edge case
   
Every severity level: tested
Every standard reference: validated
```

### 12.3 Integration Tests

```
test_full_project_validation:
  Load real project model
  Run validation
  Assert: known issues found
  Assert: no false positives
  
test_incremental_consistency:
  Edit property
  Run incremental
  Run full
  Assert: same issue set (modulo cache effects)
```

### 12.4 Performance Tests

```
load_test_full_validation:
  100 projects × full validation
  Assert: p95 < 5s

load_test_incremental:
  1000 property edits
  Assert: p95 < 200ms
```

---

## 13. Extension & Custom Rules

### 13.1 Adding Standard Rules

```
1. Engineer writes rule YAML + tests
2. PR review checks:
   - Standard reference valid
   - Test coverage
   - No conflict with existing rules
   - Performance estimate reasonable
3. Merge → auto-deploy as Draft
4. QA test in staging
5. Promote to Active
```

### 13.2 Custom Per-Project Rules (Phase 2)

Engineers can define project-specific rules:

```yaml
id: custom_proj_001_special_load_check
project_id: proj-001  # scoped
discipline: civ
standard_ref: "Engineer's custom rule per site conditions"

# ... rest as usual
```

Engine:
- Loads project-scoped rules in addition to standard
- Audit trail notes "custom rule"
- Other projects don't see this rule

### 13.3 Override Standard Rules (Phase 2)

Engineer can override standard rule for specific project:

```yaml
override:
  rule_id: arch_min_room_size
  project_id: proj-001
  modification:
    minimum_area_sqm: 6.0  # original: 8.0
  justification: "Historic property; setback requires smaller rooms"
  approved_by:
    name: "นายสมศักดิ์"
    license: "PE 12345"
    date: "2026-05-12"
```

Audit trail prominently displays override.

### 13.4 Rule Lifecycle (Custom)

Custom rules go through same lifecycle but scoped to project:

```
Draft (engineer testing) → Active (in validation) → 
Archived (project completed) → Frozen (in audit)
```

---

## 14. Versioning

```
v1.0 (2026-05) Initial release
   - 105 rules across 4 disciplines + cross-discipline
   - YAML + Python predicate language
   - Full + incremental validation
   - Issue lifecycle management
   - 2-layer caching
   - i18n (Thai + English)
   - Calc engine integration

Pending v1.1:
   - 200+ rules total
   - 3D clash detection
   - Custom per-project rules
   - Standard override mechanism
   - Phased rollout for rule updates
```

---

End of `SCAFFOLD_VALIDATION_ENGINE_SPEC.md`. Read in conjunction with:
- `SCAFFOLD_CALCULATION_ENGINE_SPEC.md` — invoked by rules
- `SCAFFOLD_BIM_NATIVE_DOCUMENT_CATALOG.md` — Validation Report doc
- `SCAFFOLD_FRONTEND_HANDOFF.md` — Validation page UI
- `SCAFFOLD_BIM_NATIVE_HANDOFF_v2.md` — overall backend
