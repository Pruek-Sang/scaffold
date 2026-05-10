# BRIEF B: Phase 12B — Calculator Spike (Mozart → Python)

> **Target:** AI implementer (deepseek-coder or equivalent)
> **Goal:** Port Mozart electrical calculator to Python with parity tests
> **Stop condition:** 10 parity tests pass, CI green, NO CD deploy

---

## What Exists Today

### Backend Infrastructure (ALREADY LIVE, do NOT modify)
- **FastAPI** app at `src/backend/`
- **Database:** PostgreSQL 16 (Neon), Alembic migrations
- **Calc results table:** `bim.calc_results` (already exists in migration 005)
  - Columns: `id, design_run_id, source_table, source_id, calc_type, inputs_jsonb, results_jsonb, created_at`
- **Test framework:** pytest + pytest-asyncio + httpx (ASGI transport)

### Mozart Calculator (Source to Port)
The Mozart calculator is a Thai electrical engineering calculator used by Thai electrical engineers. It calculates:
- Wire sizing (ขนาดสายไฟ) based on load current
- Voltage drop (voltage drop) over distance
- Breaker sizing (ขนาดเบรกเกอร์) based on total load
- Load scheduling (ตารางโหลด) for distribution boards
- Demand factor calculation (demand factor)
- Conduit sizing (ขนาดท่อรองสาย)

The Mozart formulas are based on:
- **วสท. (EIT) 2001-56** — Thai electrical installation standard
- **มอก. (TIS) 11** — Wire sizing standard
- **IEC 60364** — International electrical standard
- **Thai practice** — 220V single-phase, 50Hz

### Key Formulas to Implement

#### 1. Wire Sizing (มอก. 11 / วสท. 2001-56)
```
I_load = P / (V × PF)          # single phase
I_load = P / (√3 × V × PF)     # three phase

Wire size selection from ampacity table (มอก. 11 Table 2):
  1.5 mm² → 15A (copper THW in conduit)
  2.5 mm² → 20A
  4.0 mm² → 27A
  6.0 mm² → 35A
  10 mm² → 48A
  16 mm² → 65A
  25 mm² → 86A
  35 mm² → 110A
  50 mm² → 130A
  70 mm² → 170A
  95 mm² → 210A
  120 mm² → 245A
```

#### 2. Voltage Drop (วสท. 2001-56 §3.2.2)
```
Vdrop_single = (2 × I × L × R) / 1000    # mV → V
Vdrop_three = (√3 × I × L × R) / 1000

Where:
  I = load current (A)
  L = length (m)
  R = resistance per km (Ω/km) from wire size table:
    1.5 mm² → 12.1 Ω/km
    2.5 mm² → 7.41 Ω/km
    4.0 mm² → 4.61 Ω/km
    6.0 mm² → 3.08 Ω/km
    10 mm² → 1.83 Ω/km
    16 mm² → 1.15 Ω/km
    25 mm² → 0.727 Ω/km
    35 mm² → 0.524 Ω/km
    50 mm² → 0.387 Ω/km
    70 mm² → 0.268 Ω/km
    95 mm² → 0.196 Ω/km
    120 mm² → 0.153 Ω/km

Max voltage drop:
  Branch circuit: 3% (6.6V at 220V)
  Feeder: 2% (4.4V at 220V)
  Total: 5% (11V at 220V) — hard limit per วสท.
```

#### 3. Breaker Sizing
```
MCB rating ≥ I_load (next standard size up)
Standard MCB ratings: 6, 10, 16, 20, 25, 32, 40, 50, 63A
Main breaker: MCB_rating ≥ total_demand_current × demand_factor
Demand factors per วสท. 2001-56:
  Lighting: 1.0 (100%)
  Power outlets: 0.8 (80%) for ≤10 outlets, 0.7 for >10
  AC: 1.0
  Water heater: 1.0
  Cooking: 0.8
```

#### 4. Conduit Sizing (มอก. 11)
```
Conduit fill ratio ≤ 40% for 2 wires, 40% for 3 wires, 40% for 4+ wires
Conduit sizes (PVC):
  16mm → internal area ~113 mm²
  20mm → internal area ~176 mm²
  25mm → internal area ~314 mm²
  32mm → internal area ~490 mm²
Wire cross-section areas:
  1.5 mm² → total area ~8.0 mm² (with insulation)
  2.5 mm² → total area ~11.5 mm²
  4.0 mm² → total area ~15.0 mm²
  6.0 mm² → total area ~21.0 mm²
  10 mm² → total area ~34.0 mm²
```

---

## What You Must Build

### File Structure
```
src/backend/app/services/calculators/
├── __init__.py
├── wire_sizer.py          # Wire sizing per มอก. 11
├── voltage_drop.py        # Voltage drop per วสท. 2001-56
├── breaker_sizer.py       # Breaker sizing per วสท.
├── demand_factor.py       # Demand factor calculation
├── conduit_sizer.py       # Conduit sizing per มอก. 11
├── load_scheduler.py      # Generate load schedule table
└── constants.py           # Ampacity tables, resistance tables, standards data

src/backend/app/api/
└── calculators.py         # POST /api/v1/calculators/wire-size, etc.

src/backend/tests/
└── calculators/
    ├── __init__.py
    ├── test_wire_sizer.py
    ├── test_voltage_drop.py
    ├── test_breaker_sizer.py
    ├── test_demand_factor.py
    ├── test_conduit_sizer.py
    └── test_parity.py      # 10 parity test cases with known inputs/outputs
```

### API Endpoints
```
POST /api/v1/calculators/wire-size
  Body: {load_watts: float, voltage: 220, phases: 1, pf: 0.85}
  Response: {wire_size_mm2: float, ampacity_a: float, load_current_a: float}

POST /api/v1/calculators/voltage-drop
  Body: {load_current_a: float, length_m: float, wire_size_mm2: float, phases: 1}
  Response: {vdrop_v: float, vdrop_pct: float, within_limit: bool, limit_pct: 3.0}

POST /api/v1/calculators/breaker-size
  Body: {load_current_a: float}
  Response: {mcb_rating_a: float, utilization_pct: float}

POST /api/v1/calculators/conduit-size
  Body: {wire_sizes_mm2: [2.5, 2.5, 4.0], wire_count: 3}
  Response: {conduit_size_mm: float, fill_pct: float, within_limit: bool}

POST /api/v1/calculators/load-schedule
  Body: {project_id: uuid, spec_id: uuid}
  Response: {circuits: [...], total_demand_kw: float, main_breaker_a: float}
```

### 10 Parity Test Cases (MUST pass within 1% tolerance)

| # | Input | Expected Output | Source |
|---|-------|-----------------|--------|
| 1 | 3600W, 220V, 1φ, PF=0.85 | I=19.2A, wire=2.5mm² (20A ≥ 19.2A) | Mozart default |
| 2 | 7200W, 220V, 1φ, PF=0.85 | I=38.5A, wire=10mm² (48A ≥ 38.5A) | Mozart default |
| 3 | 19.2A, 20m, 2.5mm² | Vdrop=2.85V, 1.30% (within 3%) | Mozart default |
| 4 | 38.5A, 30m, 10mm² | Vdrop=2.12V, 0.96% (within 3%) | Mozart default |
| 5 | 19.2A load | MCB=20A (next standard size up) | Mozart default |
| 6 | 38.5A load | MCB=40A (next standard size up... wait, 38.5→40? or 50?) | Mozart default |
| 7 | 3 × 2.5mm² wires | Conduit=20mm (3×11.5=34.5mm², 34.5/176=19.6% < 40%) | Mozart default |
| 8 | 4 × 4.0mm² + 1 × 2.5mm² | Conduit=25mm | Mozart default |
| 9 | Load schedule: 5 circuits, demand_factor=0.8 | Total demand = sum(I) × 0.8 | Mozart default |
| 10 | 3600W AC + 2000W water heater + 3000W kitchen | Total I=(3600+2000+3000)/(220×0.85)=45.9A → Main breaker=50A | Mozart default |

### Type Hints Required
Every function must have full type annotations. Use `float` for all electrical values, `int` for wire sizes in mm², `str` for standard references.

---

## CI Requirements

```bash
cd src/backend
pytest tests/calculators/ -v            # All 10 parity tests + unit tests
ruff check app/services/calculators/    # Lint
mypy app/services/calculators/          # Type check
```

## IMPORTANT RULES

1. **NO external calculator libraries** — implement formulas from scratch using the standards above
2. **Every formula cites its standard** — `# อ้างอิง: วสท. 2001-56 §3.2.2` as comments
3. **All values in Thai units** — 220V, mm² wire sizes, meters for distance
4. **1% tolerance on parity tests** — floating point, not exact match
5. **No placeholders, no TODOs** — complete implementation
6. **Do NOT deploy** — stop at CI green
7. **Do NOT modify existing migrations or models** — use existing `calc_results` table

## Reference Files to Read First

1. `src/backend/app/services/validation/engine.py` — pattern for how services are structured
2. `src/backend/app/api/specs.py` — pattern for API routes
3. `src/backend/app/schemas/` — pattern for Pydantic schemas
4. `src/backend/requirements.txt` — check available dependencies
5. `src/backend/app/models/run_results.py` — calc_results model
6. `src/docs/reference/BRIEF_MODE_DEFAULTS.md` — Electrical defaults section (wire sizes, breaker ratings, voltage drop limits)
