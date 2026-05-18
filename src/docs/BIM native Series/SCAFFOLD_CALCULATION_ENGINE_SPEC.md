# SCAFFOLD Calculation Engine Specification

> **File:** `SCAFFOLD_CALCULATION_ENGINE_SPEC.md`
> **Purpose:** Architecture and behavior of the engine that executes engineering formulas across all SCAFFOLD disciplines
> **Companion to:** `SCAFFOLD_01_formula_registry.txt` (formula content) + `SCAFFOLD_BIM_NATIVE_HANDOFF_v2.md` (overall backend) + `SCAFFOLD_VALIDATION_ENGINE_SPEC.md` (consumer)
> **Audience:** Backend engineers, ML/AI engineers integrating tools, QA engineers writing calc tests
> **Version:** 1.0 (2026-05)

---

## Table of Contents

```
0. How to Read
1. Engine Philosophy (5 principles)
2. Engine Responsibilities & Boundaries
3. Formula Definition Language
4. Engine Architecture
5. Type System & Units
6. Dependency Graph & Topological Execution
7. Memoization & Caching
8. Error Handling & Propagation
9. Audit Trail Specification
10. Versioning & Standards Tracking
11. Performance & Scalability
12. API Contract
13. Testing Strategy
14. Migration & Extension
15. Versioning
```

---

## 0. How to Read

Every formula in SCAFFOLD has the same shape: typed inputs → engineered output + audit. This spec defines:

- **How formulas are written** (Section 3)
- **How the engine runs them** (Sections 4-6)
- **How results are cached, audited, validated** (Sections 7-9)

Reading paths:
- Engineer who writes formulas: Sections 1, 3, 5, 10
- Engineer who calls formulas: Sections 4, 8, 12
- Engineer who operates the engine: Sections 6, 7, 11
- QA: Section 13

---

## 1. Engine Philosophy

### 1.1 Five Principles

#### Principle 1: Every formula has a standard reference

```
WRONG: btu = area * 700  (where does 700 come from?)
RIGHT: btu = area * 700  # วสท. residential cooling, factor 700 W/m²
```

Every formula declares its standard origin. Engine refuses to execute formulas without a `standard_ref`.

#### Principle 2: Inputs are typed, units are explicit

```
WRONG: calculate("btu", 30)     # 30 what? m²? ft²?
RIGHT: calculate("btu", {area: Quantity(30, "m²")})
```

Units are first-class. Conversions are automatic but auditable.

#### Principle 3: Pure functions, no side effects

A formula reads inputs and returns output. It does not:
- Read from database
- Write to database
- Call external services
- Modify input arguments
- Use random / non-deterministic values

This makes formulas testable, cacheable, and parallelizable.

#### Principle 4: Audit before result

Every formula execution produces an audit record **before** the result is returned. If audit write fails, execution fails. This guarantees the audit trail is complete.

#### Principle 5: Engine knows nothing about BIM

The calc engine operates on typed scalars (numbers + units). It does not know about walls, rooms, lights. The caller maps BIM objects → formula inputs.

```
BIM caller:                  Calc Engine sees:
wall.thickness ──────────► thickness_mm = Quantity(100, "mm")
wall.height ────────────► height_m = Quantity(2.7, "m")
                             ↓
                          calculate("wall_area", inputs)
                             ↓
                          Quantity(0.27, "m²")
```

This separation enables:
- Engine reuse across disciplines
- Independent testing
- Formula portability

### 1.2 What This Engine Is NOT

- ❌ Not a CAS (Computer Algebra System) — solves numerics only
- ❌ Not a constraint solver — single-direction evaluation
- ❌ Not a simulation engine — point-in-time calculation
- ❌ Not a ML model — deterministic functions only
- ❌ Not a database — stateless evaluation

---

## 2. Engine Responsibilities & Boundaries

### 2.1 In Scope

```
✓ Define formula registry schema
✓ Execute formulas with typed inputs
✓ Handle unit conversions
✓ Validate inputs against formula contracts
✓ Cache results (memoization)
✓ Build dependency graphs (formula A uses formula B)
✓ Execute parallel where independent
✓ Produce audit records
✓ Track formula version + standard reference
✓ Support multiple formula languages (Python sandboxed + math expressions)
✓ Surface calculation errors with context
```

### 2.2 Out of Scope (Other Services Handle)

```
✗ BIM model storage → Model DB
✗ Object → input mapping → AI service / BIM service
✗ Rule definitions → Validation Engine
✗ Document generation → Document Generator
✗ Standard text retrieval → RAG service
```

### 2.3 Service Topology

```
┌──────────────────┐  ┌─────────────────┐  ┌──────────────────┐
│  AI Service      │  │ Validation Eng. │  │ Document Gen.    │
└────────┬─────────┘  └────────┬────────┘  └────────┬─────────┘
         │                     │                    │
         │  calculate(formula_id, inputs)           │
         │                     │                    │
         ▼                     ▼                    ▼
┌──────────────────────────────────────────────────────────────┐
│                                                              │
│              CALCULATION ENGINE                              │
│                                                              │
│   ┌──────────┐   ┌──────────┐   ┌──────────┐   ┌──────────┐│
│   │ Formula  │   │ Type/    │   │ Executor │   │ Audit    ││
│   │ Registry │ → │ Unit Sys │ → │ + Cache  │ → │ Logger   ││
│   └──────────┘   └──────────┘   └──────────┘   └──────────┘│
│         ↑                                                    │
│         │ Source: SCAFFOLD_01_formula_registry.txt          │
│         │ + extensions from db                              │
│                                                              │
└──────────────────────────────────────────────────────────────┘
```

---

## 3. Formula Definition Language

### 3.1 Choice: YAML + Python expressions

After evaluation [DECISION_RECORDED]:

```
Pure Python:      most flexible, hardest to audit
Pure expression:  easy to audit, can't handle complex logic
Pure YAML:        declarative, limited to simple math
DSL:              full control, but maintenance burden
YAML + Python:    declarative envelope + escape hatch
                 ← CHOSEN
```

### 3.2 Formula Schema

```yaml
# Example: formula_registry/electrical/btu_for_room.yaml

id: elec_btu_for_room
name: "BTU requirement for cooling a room"
discipline: electrical
category: hvac_sizing

# Required metadata
standard_ref: "วสท. 2001-56 §4.6"
standard_excerpt: "Residential cooling load 700 W/m²..."
version: "1.0.0"
last_updated: "2026-05-01"
deprecated: false

# Inputs contract
inputs:
  area:
    type: Quantity
    unit_dimension: area  # m², ft², etc.
    min: Quantity(1, "m²")
    max: Quantity(500, "m²")
    description: "Room floor area"
  occupancy_count:
    type: int
    min: 0
    max: 50
    default: 2
    description: "Number of occupants"
  insulation_factor:
    type: float
    min: 0.5
    max: 1.5
    default: 1.0
    description: "Insulation quality multiplier"

# Output contract
output:
  type: Quantity
  unit_dimension: power
  unit_canonical: "BTU/hr"
  rounding: nearest_500   # BTU/hr units come in 500 increments

# Implementation (Python expression with restricted env)
expression: |
  base_w_per_m2 = 700  # วสท.
  occupancy_load_w = occupancy_count * 100
  area_load_w = area.to("m²").magnitude * base_w_per_m2 * insulation_factor
  total_w = area_load_w + occupancy_load_w
  return Quantity(total_w, "W").to("BTU/hr")

# Confidence model
confidence:
  base: 0.95
  reduces_when:
    - condition: "area > 100 m²"
      reduction: 0.10
      reason: "Large rooms may have non-uniform cooling needs"
    - condition: "insulation_factor != 1.0"
      reduction: 0.05
      reason: "Insulation estimation introduces uncertainty"

# Dependencies on other formulas
dependencies: []

# Edge cases
edge_cases:
  - input: "area = 0"
    behavior: "raise: AREA_TOO_SMALL"
  - input: "occupancy_count = 0"
    behavior: "use base load only"
  - input: "area > 500"
    behavior: "raise: AREA_EXCEEDS_RESIDENTIAL_SCOPE"

# Test fixtures
tests:
  - name: "Standard residential room"
    inputs:
      area: "30 m²"
      occupancy_count: 2
    expected_output: "21500 BTU/hr"
    tolerance: "500 BTU/hr"
  - name: "Small room with high occupancy"
    inputs:
      area: "10 m²"
      occupancy_count: 4
    expected_output: "7500 BTU/hr"
    tolerance: "500 BTU/hr"
```

### 3.3 Expression Sandbox

Python expressions run in a restricted environment:

```python
ALLOWED_BUILTINS = {
    'abs', 'min', 'max', 'round', 'sum', 'len',
    'pow', 'int', 'float',
    'range', 'list', 'tuple', 'dict',
}

ALLOWED_IMPORTS = {
    'math',
    'statistics',
    # NO: os, sys, subprocess, requests, etc.
}

ALLOWED_TYPES = {
    'Quantity',  # pint
    'int', 'float', 'bool', 'str',
    'list', 'dict', 'tuple',
}

class FormulaExpression:
    def execute(self, inputs: dict) -> Any:
        env = self._build_safe_env(inputs)
        try:
            return eval(self.compiled_expression, env)
        except Exception as e:
            raise FormulaExecutionError(formula_id=self.id, cause=e)
```

### 3.4 Multi-step formulas

For complex calculations, use `steps`:

```yaml
id: elec_panel_main_breaker
name: "Main breaker sizing for residential panel"
discipline: electrical

steps:
  - id: connected_load
    expression: |
      total = sum(circuit.load.to("W").magnitude for circuit in circuits)
      return Quantity(total, "W")
      
  - id: demand_load
    depends_on: [connected_load]
    expression: |
      df = lookup_demand_factor(connected_load)  # tool call
      return connected_load * df
      
  - id: amperage
    depends_on: [demand_load]
    expression: |
      return demand_load.to("W") / Quantity(230, "V")
      
  - id: breaker_size
    depends_on: [amperage]
    expression: |
      sizes = [16, 20, 25, 32, 40, 50, 63, 80, 100, 125, 160]
      a = amperage.to("A").magnitude
      next_size = next(s for s in sizes if s >= a * 1.25)
      return Quantity(next_size, "A")

output: amperage  # designate which step is final output
```

### 3.5 Custom Function Library

Some calculations need helper functions. These live in a vetted library:

```python
# formula_lib/lookup_tables.py

@formula_helper
def lookup_demand_factor(connected_kw: float) -> float:
    """Demand factor per วสท. 2001-56 Table 4-3."""
    if connected_kw < 5:
        return 1.0
    elif connected_kw < 10:
        return 0.85
    elif connected_kw < 20:
        return 0.70
    elif connected_kw < 50:
        return 0.55
    else:
        return 0.45

@formula_helper
def lookup_wire_ampacity(wire_size_mm2: float, insulation: str = "THW") -> float:
    """Wire ampacity per วสท. 2001-56 Table 5-2."""
    AMPACITY_THW = {
        1.5: 18, 2.5: 24, 4: 32, 6: 42,
        10: 58, 16: 78, 25: 104, 35: 128,
    }
    return AMPACITY_THW.get(wire_size_mm2, 0)
```

All helpers:
- Tagged with `@formula_helper` decorator
- Type-checked
- Unit-tested
- Standard reference required
- Whitelisted for formula sandbox

---

## 4. Engine Architecture

### 4.1 Module Structure

```
calc_engine/
├── api/
│   ├── endpoints.py            # HTTP API
│   ├── grpc_service.py         # gRPC for internal calls
│   └── schemas.py
│
├── core/
│   ├── engine.py               # Main execution loop
│   ├── executor.py             # Single formula execution
│   ├── dep_graph.py            # Dependency resolution
│   ├── sandbox.py              # Expression sandbox
│   └── result.py               # Result type + audit
│
├── registry/
│   ├── loader.py               # YAML loading + validation
│   ├── validator.py            # Schema validation
│   ├── version_control.py      # Formula versioning
│   └── store.py                # In-memory + DB-backed
│
├── types/
│   ├── quantity.py             # pint integration
│   ├── unit_system.py          # Custom units (BTU/hr, ksc, etc.)
│   └── coercion.py             # Type coercion rules
│
├── cache/
│   ├── memo_cache.py           # Result memoization
│   ├── batch_cache.py          # Batch result cache
│   └── invalidation.py         # Invalidation triggers
│
├── helpers/
│   ├── lookup_tables.py        # Standard tables (วสท., TIS, etc.)
│   ├── math_helpers.py
│   └── unit_helpers.py
│
├── audit/
│   ├── logger.py               # Audit record writer
│   ├── tracer.py               # Trace formula chain
│   └── reporter.py             # Generate audit reports
│
└── observability/
    ├── metrics.py
    └── tracing.py
```

### 4.2 Request Lifecycle

```
1. Caller invokes calculate(formula_id, inputs)
   ↓
2. Engine: load formula from registry
   ↓
3. Engine: validate inputs against contract
   - Type check
   - Unit dimension check
   - Min/max bounds
   - Required fields present
   ↓
4. Engine: check memo cache (hash(formula_id + inputs))
   - Hit: return cached + log cache hit
   - Miss: continue
   ↓
5. Engine: resolve dependencies
   - Build dep graph
   - Topological sort
   - Execute in order
   ↓
6. Engine: execute formula expression
   - Sandbox env
   - Time-limited (default 5s)
   - Memory-limited
   ↓
7. Engine: validate output
   - Type matches contract
   - Unit dimension matches
   - Apply rounding if specified
   ↓
8. Engine: compute confidence score
   ↓
9. Engine: write audit record
   - Async (doesn't block result)
   - Must succeed before result returned
   ↓
10. Engine: write to memo cache
    ↓
11. Engine: return Result
    {
      value: Quantity,
      confidence: float,
      audit_id: UUID,
      formula_id: str,
      formula_version: str,
      standard_ref: str
    }
```

### 4.3 Result Type

```python
@dataclass
class CalculationResult:
    """The output of every formula execution."""
    
    # The actual result
    value: Any  # Quantity, scalar, or complex object
    
    # Quality
    confidence: float  # 0..1
    
    # Provenance
    formula_id: str
    formula_version: str
    formula_signature_hash: str
    
    # Standards
    standard_ref: str  # "วสท. 2001-56 §4.6"
    standard_excerpt: Optional[str]
    
    # Audit
    audit_id: UUID
    executed_at: datetime
    execution_duration_ms: int
    cache_hit: bool
    
    # Inputs (for trace)
    input_summary: dict  # hashable summary, not full inputs
    
    # Intermediate steps (for multi-step formulas)
    intermediate_results: Optional[List['CalculationResult']]
    
    # Warnings
    warnings: List[str]  # e.g., "Value at extreme of input range"
```

---

## 5. Type System & Units

### 5.1 Unit Library: pint

SCAFFOLD uses [pint](https://pint.readthedocs.io/) for unit handling, with custom definitions:

```python
# calc_engine/types/unit_system.py
import pint

ureg = pint.UnitRegistry()

# Custom units
ureg.define("ksc = kilogram_force / centimeter ** 2 = ksc")  # Thai pressure
ureg.define("wsfu = []")  # Water Supply Fixture Unit (dimensionless)
ureg.define("rai = 1600 * meter ** 2 = rai")  # Thai area unit
ureg.define("ngan = 400 * meter ** 2 = ngan")  # Thai area unit  
ureg.define("wa = 4 * meter ** 2 = wa")  # Thai area unit (ตร.วา)
ureg.define("baht = []")  # Thai currency (dimensionless)

# Currency conversions handled by separate service (rates change)
```

### 5.2 Quantity Class

```python
from pint import Quantity

# Examples:
area = Quantity(30, "m²")
power = Quantity(700, "W")
demand = area * Quantity(700, "W/m²")  # = 21000 W

# Implicit conversion
demand_in_kw = demand.to("kW")  # 21 kW

# Operations
total_demand = sum([
    Quantity(700, "W"),
    Quantity(1500, "W"),
])

# Type guards
assert area.dimensionality == ureg.meter ** 2

# Serialization
area.to_json()  # {"magnitude": 30, "unit": "meter ** 2"}
```

### 5.3 Type Coercion Rules

```
User passes "30 m²"          → Quantity(30, "m²")        OK
User passes 30 (with unit_dim) → Quantity(30, default unit)  OK
User passes "30 sqft"          → Quantity(30, "ft²")     OK + auto-convert
User passes "30"               → ERROR: unit required
User passes 30 (no unit hint)  → ERROR: ambiguous
```

### 5.4 Unit Validation

Each formula declares input `unit_dimension`:

```yaml
inputs:
  area:
    type: Quantity
    unit_dimension: area  # [L]^2

  power:
    type: Quantity
    unit_dimension: power  # [M][L]^2[T]^-3
```

Engine validates:

```python
def validate_unit_dimension(value: Quantity, expected_dim: str):
    expected = ureg(expected_dim).dimensionality
    actual = value.dimensionality
    if actual != expected:
        raise UnitDimensionMismatch(expected, actual)
```

### 5.5 Output Rounding

Engineering quantities often round to standard sizes:

```yaml
output:
  type: Quantity
  unit_canonical: "BTU/hr"
  rounding:
    method: nearest_in_list  # round to nearest item in list
    values: [5000, 7500, 9000, 12000, 15000, 18000, 24000, 30000, 36000]
```

Other rounding methods:

```
nearest_500          # 21,234 → 21,000
nearest_in_list      # 21,234 → 24,000 (from BTU sizes)
ceiling_in_list      # 21,234 → 24,000
floor_in_list        # 21,234 → 18,000
significant_digits   # 3 sig figs → 21,200
```

### 5.6 Numeric Precision

```
Internal computation:  float64 (double precision)
Storage / serialization: decimal with 6 decimal places
Display:                 per output spec rounding
```

For monetary calculations: use `Decimal` not float (avoid IEEE 754 surprises).

---

## 6. Dependency Graph & Topological Execution

### 6.1 Why Dependencies

Some calculations chain:

```
elec_panel_main_breaker
   ├── elec_total_demand
   │     ├── elec_circuit_demand (for each circuit)
   │     │     ├── elec_load_estimate (for each load)
   │     │     └── elec_demand_factor (lookup)
   │     └── elec_diversity_factor
   ├── elec_safety_margin
   └── elec_breaker_table_lookup
```

Engine needs to:
1. Detect cycle
2. Execute leaves first
3. Pass results upward
4. Cache intermediate results

### 6.2 Dependency Declaration

```yaml
id: elec_panel_main_breaker
dependencies:
  - elec_total_demand
  - elec_safety_margin

steps:
  - id: total_demand
    formula: elec_total_demand   # call another formula
    inputs:
      circuits: $inputs.circuits
  
  - id: with_margin
    expression: total_demand * (1 + safety_margin)
    inputs_from_step: [total_demand]
```

### 6.3 Graph Construction

```python
class DependencyGraph:
    def __init__(self):
        self.nodes: dict[str, FormulaNode] = {}
        self.edges: dict[str, set[str]] = {}  # formula → its deps
    
    def add_formula(self, formula: Formula):
        self.nodes[formula.id] = FormulaNode(formula)
        self.edges[formula.id] = set(formula.dependencies)
    
    def detect_cycle(self) -> Optional[list[str]]:
        """Returns cycle path if any."""
        # Tarjan's algorithm
        ...
    
    def topological_sort(self) -> list[str]:
        """Returns formulas in execution order."""
        ...
```

### 6.4 Parallel Execution

Independent formulas execute in parallel:

```python
async def execute_dependent_formulas(graph, root_formula_id, inputs):
    sorted_ids = graph.topological_sort_from(root_formula_id)
    
    # Group by independence
    levels = []
    current_level = []
    visited = set()
    
    for formula_id in sorted_ids:
        deps = graph.edges[formula_id]
        if deps.issubset(visited):
            current_level.append(formula_id)
        else:
            if current_level:
                levels.append(current_level)
            current_level = [formula_id]
        visited.add(formula_id)
    if current_level:
        levels.append(current_level)
    
    # Execute level-by-level, formulas within level in parallel
    results = {}
    for level in levels:
        level_results = await asyncio.gather(*[
            execute_formula(fid, build_inputs(fid, results, inputs))
            for fid in level
        ])
        for fid, result in zip(level, level_results):
            results[fid] = result
    
    return results
```

### 6.5 Cycle Detection

Engine refuses to load a formula registry with cycles:

```
FormulaA depends on FormulaB
FormulaB depends on FormulaC
FormulaC depends on FormulaA  ← CYCLE

Engine startup: REFUSES, logs cycle, alerts ops
```

---

## 7. Memoization & Caching

### 7.1 Memoization Strategy

Pure functions = perfect cache candidates:

```python
def memo_key(formula_id: str, inputs: dict) -> str:
    # Stable hash of formula + inputs
    canonical = canonicalize_inputs(inputs)
    return f"calc:{formula_id}:{formula_version}:{sha256(canonical)}"

# Cache layers:
# L1: in-process LRU (fastest, ~10K entries)
# L2: Redis (shared across replicas, ~1M entries)
# L3: PostgreSQL audit log (truth, all results)
```

### 7.2 Cache Hit Levels

```
L1 (in-process): < 0.1ms
L2 (Redis):       < 5ms
L3 (DB):          < 50ms
Recompute:        < 500ms (varies by formula)
```

### 7.3 Cache Invalidation Triggers

```
Invalidate when:
- Formula definition changes (version bumps)
- Helper function changes (signature hash bumps)
- Standard reference updates (vสท. revision)
- Manual: ops override

Don't invalidate when:
- Input changes (cache key includes input hash)
- Caller changes (cache key independent of caller)
```

### 7.4 Negative Caching

Cache errors too:

```python
@dataclass
class CachedError:
    error_type: str  # FormulaExecutionError, UnitDimensionMismatch, etc.
    error_message: str
    cached_at: datetime
    ttl_seconds: int = 60  # short TTL for errors
```

Why: if formula errors with specific input, don't retry repeatedly (waste compute).

### 7.5 Cache Size Management

```
L1 (in-process):
- Max entries: 10,000
- LRU eviction
- Average entry size: 200 bytes
- Total: ~2MB per replica

L2 (Redis):
- Max memory: 4 GB
- LRU eviction with TTL
- Average entry size: 1KB
- Total: ~4M entries

L3 (DB):
- No size limit (truth log)
- Partitioned by month
- Retention: 7 years (audit requirement)
```

---

## 8. Error Handling & Propagation

### 8.1 Error Taxonomy

```
CALC-001 InvalidInput          User provided invalid inputs
CALC-002 UnitDimensionMismatch Wrong unit type provided
CALC-003 OutOfRange            Input outside formula bounds
CALC-004 MissingDependency     Required upstream formula not available
CALC-005 CircularDependency    Detected at load time
CALC-006 ExecutionTimeout      Formula took > 5s
CALC-007 MemoryLimit           Formula consumed > 100MB
CALC-008 SandboxViolation      Formula tried disallowed operation
CALC-009 DivisionByZero        Math error in formula
CALC-010 FormulaNotFound       formula_id doesn't exist
CALC-011 FormulaDeprecated     Formula marked deprecated
CALC-012 HelperUnavailable     Lookup table or helper failed
CALC-013 AuditWriteFailed      Audit log write failed (rare)
```

### 8.2 Error Response Shape

```python
@dataclass
class CalculationError:
    code: str  # CALC-NNN
    message: str  # user-readable
    formula_id: str
    formula_version: Optional[str]
    inputs_summary: dict  # redacted
    cause: Optional[str]  # for debugging
    suggestion: Optional[str]  # how to fix
    error_id: UUID  # for support
```

### 8.3 Error Propagation in Chains

When dependent formula fails:

```
Caller invokes elec_panel_main_breaker
   ↓
   elec_total_demand fails (CALC-002 UnitDimensionMismatch)
   ↓
Engine wraps:
   {
     "code": "CALC-002",
     "formula_id": "elec_total_demand",
     "context_formula_id": "elec_panel_main_breaker",
     "message": "Cannot compute demand: unit mismatch on circuit 3",
     ...
   }

Engine does NOT silently substitute. Caller decides:
- Retry with corrected input
- Fall back to default
- Surface to user
```

### 8.4 Warning vs Error

```
Error: stop execution, no result
Warning: produce result + attach warning(s)
```

Examples of warnings:

```
"Input at extreme of formula range (area = 480 m², max 500)"
"Default value used for occupancy_count"
"Calculation accuracy reduced due to unusual ceiling height"
```

Warnings populate `Result.warnings` list. Frontend may surface to user.

### 8.5 Graceful Degradation

If formula execution times out or memory-limits, engine offers fallback:

```python
class FormulaFallback:
    primary_formula_id: str
    fallback_formula_id: str  # simpler/faster alternative
    confidence_reduction: float = 0.20  # less accurate

# Example:
# Primary: elec_detailed_lighting_calc (uses DIALux algorithm)
# Fallback: elec_simple_lighting_calc (rule of thumb)
```

---

## 9. Audit Trail Specification

### 9.1 What's Audited

Every formula execution writes:

```json
{
  "audit_id": "uuid",
  "timestamp": "2026-05-12T14:30:00+07:00",
  "formula_id": "elec_btu_for_room",
  "formula_version": "1.0.0",
  "formula_signature_hash": "sha256:...",
  
  "inputs": {
    "area": {"magnitude": 30, "unit": "m²"},
    "occupancy_count": 2,
    "insulation_factor": 1.0
  },
  
  "intermediate_results": [],
  
  "output": {
    "magnitude": 21500,
    "unit": "BTU/hr"
  },
  
  "confidence": 0.95,
  "warnings": [],
  
  "standard_ref": "วสท. 2001-56 §4.6",
  "standard_excerpt_hash": "sha256:...",
  
  "execution": {
    "duration_ms": 1.2,
    "cache_hit": false,
    "cache_layer": null,
    "executor_version": "1.0.0"
  },
  
  "caller_context": {
    "project_id": "uuid",
    "run_id": "009",
    "called_by_service": "ai_service",
    "called_by_user_id": "uuid (optional)",
    "trace_id": "uuid"
  }
}
```

### 9.2 Audit Storage

```
Hot tier (Redis):     last 24 hours
Warm tier (Postgres): last 90 days, partitioned monthly
Cold tier (S3):       7-year retention
```

### 9.3 Audit Queries

Common queries (must be fast):

```sql
-- All calcs for one project
SELECT * FROM calc_audit WHERE project_id = '...' ORDER BY timestamp DESC;

-- Specific formula history
SELECT * FROM calc_audit WHERE formula_id = '...' ORDER BY timestamp DESC LIMIT 100;

-- Calcs that produced specific output
SELECT * FROM calc_audit WHERE output @> '{"magnitude": 21500}';

-- Calcs using deprecated formula version
SELECT * FROM calc_audit WHERE formula_version = '0.9.0';
```

Indexes:
- `(project_id, timestamp DESC)`
- `(formula_id, timestamp DESC)`
- `(trace_id)`
- `output` (GIN)

### 9.4 Audit Trail for Engineers

When engineer reviews, they get:

```
For Beam B3:
   Calculated moment: 11 kN-m
   Formula:    civ_beam_moment v2.1.0
   Standard:   ACI 318-19 §11.5
   Inputs:
     - span: 4.0 m
     - load: 1.4D + 1.7L = 5.5 kN/m
   Audit ID:   audit-uuid
   Calculated: 2026-05-12 14:30:00
   Confidence: 0.98
```

This is the engineer's defense if questioned.

### 9.5 Audit Immutability

Once written, audit records are immutable:

```sql
ALTER TABLE calc_audit ADD CONSTRAINT no_update_audit
  CHECK (false) NOT VALID;

-- Only INSERT allowed
REVOKE UPDATE, DELETE ON calc_audit FROM application_user;
```

Append-only. No rewrites of history.

---

## 10. Versioning & Standards Tracking

### 10.1 Formula Versioning

Semantic versioning:

```
1.0.0 → 1.0.1   patch: bug fix, no behavior change
1.0.0 → 1.1.0   minor: behavior change with backwards-compatible output
1.0.0 → 2.0.0   major: breaking change (output type/units differ)
```

### 10.2 Version Lifecycle

```
Draft → Active → Deprecated → Removed

Draft: in development, not yet used
Active: production formulas
Deprecated: still works, marked for replacement
   - Existing audit logs reference it
   - New calls log warning
   - Removed after 12 months
Removed: not in registry, audit logs marked "FORMULA_REMOVED"
```

### 10.3 Standard Tracking

When วสท. or TIS publishes a new revision:

```yaml
# Old formula (still works)
id: elec_btu_for_room
version: 1.0.0
standard_ref: "วสท. 2001-56 §4.6"
deprecated: true
deprecation_reason: "Replaced by v2.0.0 per วสท. 2001-2567 §4.7"
replacement: elec_btu_for_room  # same ID
replacement_version: 2.0.0

# New formula
id: elec_btu_for_room
version: 2.0.0
standard_ref: "วสท. 2001-2567 §4.7"
# slightly different multiplier for cooling load
```

Caller can specify version:

```python
calculate("elec_btu_for_room", inputs, version="2.0.0")
# default: latest active version
calculate("elec_btu_for_room", inputs)
```

### 10.4 Standard Update Workflow

```
1. Standards body (วสท., TIS) publishes new revision
2. SCAFFOLD engineering team reviews
3. Identifies affected formulas
4. Drafts new formula versions
5. Tests against old test fixtures (where compatible)
6. Adds new test fixtures
7. Deploys as Draft → Active
8. Marks old formulas Deprecated
9. Notifies engineers of changes
10. Generates report: which projects affected
```

### 10.5 Formula Provenance Hash

Each formula has a signature hash:

```python
def compute_formula_signature(formula: Formula) -> str:
    components = {
        "id": formula.id,
        "version": formula.version,
        "inputs_schema": canonical(formula.inputs),
        "output_schema": canonical(formula.output),
        "expression": formula.expression.strip(),
        "dependencies": sorted(formula.dependencies),
        "standard_ref": formula.standard_ref,
    }
    return sha256(json.dumps(components, sort_keys=True))
```

This signature is part of audit log. If anything changes (even formatting), signature changes → re-running produces new audit entry. No silent drift.

---

## 11. Performance & Scalability

### 11.1 Performance Targets

```
Single formula execution:
   p50 (cache hit):    < 1 ms
   p50 (cache miss):   < 50 ms
   p95 (cache miss):   < 200 ms
   p99 (cache miss):   < 500 ms
   
Complex chain (10 formulas, all cache miss):
   p50: < 200 ms
   p95: < 1000 ms
   
Project-wide recompute (1000 formulas):
   p50: < 30 seconds
   p95: < 60 seconds
```

### 11.2 Scaling Dimensions

```
Vertical: more CPU per replica
   Limit: ~4 cores per replica (Python GIL)
   
Horizontal: more replicas
   Stateless service: linear scaling
   Limit: DB connection pool
   
Caching: reduce recompute
   Hit rate target: > 80%
   Reduces effective load by 5x
```

### 11.3 Hot Path Optimization

Most-called formulas get attention:

```python
# Identify hot paths from metrics
hot_formulas = top_n_formulas_by_call_volume(n=20)

# Pre-load into L1 cache on startup
for formula in hot_formulas:
    cache.preload(formula.id)

# JIT-compile expressions for hot formulas
# (regular formulas use eval; hot ones use compile + exec)
```

### 11.4 Batch Mode

For project-wide recompute, use batch API:

```python
POST /v1/calc/batch
Body:
{
  "calls": [
    {"formula_id": "...", "inputs": {...}, "call_id": "1"},
    {"formula_id": "...", "inputs": {...}, "call_id": "2"},
    ...
  ]
}

Response:
{
  "results": [
    {"call_id": "1", "result": {...}},
    {"call_id": "2", "error": {...}},
  ]
}
```

Engine deduplicates within batch + executes in parallel.

### 11.5 Memory Management

```
Per formula execution:
- Memory limit: 100 MB
- Time limit: 5 s
- Output size limit: 10 MB (in case formula returns huge data)

Per replica:
- RSS limit: 4 GB
- Auto-restart if exceeds 90% for > 5 minutes
- Health check fails → orchestrator restarts
```

### 11.6 Cold Start

New replica or formula not in cache:

```
First call: 100-500ms (formula load + compile + execute)
Second call: < 10ms (cached)

Mitigation:
- Eager loading on startup of top 50 formulas
- Lazy loading of rare formulas
- Async pre-compile of formulas after deploy
```

---

## 12. API Contract

### 12.1 HTTP API

```yaml
POST /v1/calc/execute
Authorization: Bearer {service_token}
Content-Type: application/json

Body:
{
  "formula_id": "elec_btu_for_room",
  "inputs": {
    "area": {"magnitude": 30, "unit": "m²"},
    "occupancy_count": 2
  },
  "options": {
    "force_recompute": false,
    "version": null,  // null = latest active
    "include_intermediate_results": false,
    "include_audit_excerpt": true
  },
  "context": {
    "project_id": "uuid",
    "run_id": "009",
    "trace_id": "uuid"
  }
}

Response 200:
{
  "result": {
    "value": {"magnitude": 21500, "unit": "BTU/hr"},
    "confidence": 0.95,
    "formula_id": "elec_btu_for_room",
    "formula_version": "1.0.0",
    "standard_ref": "วสท. 2001-56 §4.6",
    "audit_id": "uuid",
    "executed_at": "ISO-8601",
    "execution_duration_ms": 12,
    "cache_hit": false,
    "warnings": []
  }
}

Response 400 (invalid input):
{
  "error": {
    "code": "CALC-002",
    "message": "Unit dimension mismatch: expected area, got volume",
    "formula_id": "elec_btu_for_room",
    "suggestion": "Provide area in m² or ft²",
    "error_id": "uuid"
  }
}

Response 404:
{
  "error": {
    "code": "CALC-010",
    "message": "Formula 'unknown_id' not found"
  }
}

Response 504:
{
  "error": {
    "code": "CALC-006",
    "message": "Formula execution timed out (> 5s)"
  }
}
```

### 12.2 Batch API

```yaml
POST /v1/calc/batch
Body:
{
  "calls": [
    {
      "call_id": "1",
      "formula_id": "...",
      "inputs": {...}
    },
    ...
  ],
  "context": {...}
}

Response 200:
{
  "results": [
    {"call_id": "1", "result": {...}},
    {"call_id": "2", "error": {...}}
  ],
  "batch_duration_ms": 145,
  "cache_hit_rate": 0.62
}
```

### 12.3 Internal gRPC

For high-throughput callers (AI service, validation engine):

```protobuf
syntax = "proto3";

service CalculationEngine {
  rpc Execute(ExecuteRequest) returns (ExecuteResponse);
  rpc ExecuteBatch(BatchRequest) returns (BatchResponse);
  rpc StreamBatch(stream ExecuteRequest) returns (stream ExecuteResponse);
}

message ExecuteRequest {
  string formula_id = 1;
  google.protobuf.Struct inputs = 2;
  ExecuteOptions options = 3;
  CallerContext context = 4;
}

message ExecuteResponse {
  oneof outcome {
    CalculationResult result = 1;
    CalculationError error = 2;
  }
}
```

### 12.4 Metadata API

```yaml
GET /v1/calc/formulas
  Lists all available formulas
  
GET /v1/calc/formulas/{formula_id}
  Get formula definition (sanitized)
  
GET /v1/calc/formulas/{formula_id}/versions
  Get version history
  
GET /v1/calc/formulas/{formula_id}/standard
  Get standard text for this formula
  
GET /v1/calc/audit/{audit_id}
  Get audit record
```

### 12.5 Health & Stats

```yaml
GET /v1/calc/health
  Service health
  
GET /v1/calc/stats
  Formulas loaded: 423
  Cache hit rate (1h): 0.78
  Formula errors (1h): 12
  Average execution time: 23ms
```

---

## 13. Testing Strategy

### 13.1 Formula Unit Tests

Each formula has tests in YAML:

```yaml
tests:
  - name: "Standard residential room"
    inputs:
      area: "30 m²"
      occupancy_count: 2
    expected_output: "21500 BTU/hr"
    tolerance: "500 BTU/hr"
    
  - name: "Edge: zero area"
    inputs:
      area: "0 m²"
      occupancy_count: 2
    expected_error: "CALC-003"
```

Test runner loads all formulas, runs all tests, reports pass/fail.

### 13.2 Snapshot Tests

For complex chains, snapshot the audit trail:

```python
def test_panel_main_breaker_chain():
    result = calculate("elec_panel_main_breaker", canonical_residential_inputs())
    
    audit_trail = get_full_audit_chain(result.audit_id)
    
    assert audit_trail == load_snapshot("panel_main_breaker_chain_v1")
```

If formula changes, snapshot updates with review.

### 13.3 Property-Based Tests

Use Hypothesis for input space exploration:

```python
from hypothesis import given, strategies as st

@given(
    area_m2=st.floats(min_value=1, max_value=500),
    occupancy=st.integers(min_value=0, max_value=20),
)
def test_btu_calc_monotonic_in_area(area_m2, occupancy):
    """BTU requirement should be monotonic in area."""
    smaller = calculate("elec_btu_for_room", {
        "area": Quantity(area_m2, "m²"),
        "occupancy_count": occupancy,
    })
    larger = calculate("elec_btu_for_room", {
        "area": Quantity(area_m2 * 1.1, "m²"),
        "occupancy_count": occupancy,
    })
    assert larger.value >= smaller.value
```

### 13.4 Integration Tests

```
Test: full project recompute
  - Load realistic project model
  - Trigger recompute
  - Assert: all expected formulas run
  - Assert: no errors
  - Assert: total time < 30s
  
Test: round-trip via API
  - HTTP request
  - Verify response shape
  - Verify audit trail
```

### 13.5 Regression Tests

Track all production calc outputs in canary set:

```
nightly:
  - Run 1000 canonical calculations
  - Compare results to last known good
  - Alert on drift > 0.1%
```

### 13.6 Standard Reference Validation

```
test_standard_references:
  - Every active formula has standard_ref
  - Every standard_ref resolves in standards corpus
  - No formula uses removed standard
```

---

## 14. Migration & Extension

### 14.1 Adding New Formulas

Process:

```
1. Engineer writes formula YAML
2. Writes test cases
3. PR with: formula + tests + standard_excerpt
4. CI runs all tests
5. Reviewer checks:
   - Standard reference correct
   - Tests cover edge cases
   - No name collision
   - Confidence model reasonable
6. Merge → auto-deploy to staging
7. Smoke test against real project
8. Promote to production
```

### 14.2 Modifying Existing Formulas

```
NEVER modify in place. Always bump version.

Old formula stays as deprecated.
New formula starts as draft.

Engineers can pin version in their projects.
Default: latest active.
```

### 14.3 Bulk Formula Updates

When standards body publishes major revision:

```
1. Generate migration plan
2. Identify affected formulas (could be 50+)
3. Draft new versions
4. Stress test
5. Phased rollout:
   - Week 1: Deploy as drafts (no traffic)
   - Week 2: 10% of new projects use new versions
   - Week 4: 50%
   - Week 8: 100% new projects
   - Week 12: Notify existing project owners
   - Year +1: Mark old versions deprecated
```

### 14.4 Cross-Discipline Sharing

Some formulas span disciplines:

```yaml
id: shared_unit_conversion_thai_area
discipline: shared
# Used by architecture (room area), civil (footprint), business (cost/m²)
```

These live in `formula_registry/shared/`.

### 14.5 Custom Formulas (Engineer-Defined)

Phase 2: engineers can add project-specific formulas:

```yaml
id: custom_proj_001_special_load
project_id: proj-001  # scoped
discipline: civil
standard_ref: "Engineer's custom calculation, approved by PE 12345"
# ... rest same as registry formula
```

Engine isolates: project-scoped formulas only visible to that project. Audit log notes "custom" prominently.

---

## 15. Versioning

```
v1.0 (2026-05) Initial release
   - Formula registry schema
   - YAML + Python expression language
   - pint-based unit system
   - Dependency graph + parallel execution
   - 3-tier caching
   - Full audit trail
   - HTTP + gRPC APIs
   - Comprehensive test framework

Pending v1.1:
   - Numerical solver integration (for iterative calcs)
   - Machine learning hybrid formulas (Phase 3+)
   - Real-time recalculation streams
   - GPU acceleration for batch (low priority)
```

---

End of `SCAFFOLD_CALCULATION_ENGINE_SPEC.md`. Read in conjunction with:
- `SCAFFOLD_01_formula_registry.txt` — formula content reference
- `SCAFFOLD_VALIDATION_ENGINE_SPEC.md` — primary consumer
- `SCAFFOLD_DOCUMENT_GENERATOR_SPEC.md` — uses calc results in documents
- `SCAFFOLD_BIM_NATIVE_HANDOFF_v2.md` — overall backend architecture
