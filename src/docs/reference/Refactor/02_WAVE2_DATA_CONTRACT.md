# Wave 2 — Data Contract (Brief → Spec → Floor/Room → DesignRun → Documents)

**Document:** `02_WAVE2_DATA_CONTRACT.md`
**Status:** READY FOR IMPLEMENTATION
**Priority:** P1 (Core Correctness)
**Estimated Effort:** 5-7 days
**Owner:** TBD (single agent; can run parallel with Wave 3)
**Depends on:** Wave 1 (Auth Guard) — must be merged first
**Blocks:** Wave 4 (Semantic Tests)

**MANDATORY CURRENT-CODE OVERLAY:** Read
`2026-05-19_REFACTOR_CODE_WIRING_CORRECTIONS.md` before implementing. Some
snippets in this file are architecture sketches; use the overlay for exact
current repo wiring: `AsyncSession`, actual model imports, `Floor.floor_number`,
`Room.room_code`, `ProjectSpec.spec_json`, `BriefTurnResponse`, Canvas DTO, and
frontend API compatibility.

---

## Table of Contents

```
0. Pre-Flight (read first)
1. Problem Statement
2. Solution Architecture
3. The Runtime Spec Adapter
4. Brief-to-Room Materialization Service
5. design_runs.py Refactor (remove silent defaults)
6. Canvas DTO Changes
7. Schedule Readiness Scoping
8. Database Migration 018
9. Schema Changes
10. Tests
11. Acceptance Criteria
12. Rollback Plan
13. Common Pitfalls
```

---

## 0. Pre-Flight

```
1. Confirm Wave 1 PR is merged on main
2. Pull latest main; baseline tests pass
3. Read 00_REFACTOR_MASTER_PLAN.md sections 5.2, 5.3, 6, 7, 11
3a. Read 2026-05-19_REFACTOR_CODE_WIRING_CORRECTIONS.md and use it to correct
    all snippets before editing code
4. Resolve pending decisions:
   - §7-B: ProjectMember table status (affects materialization API)
   - §7-D: Cache flattened spec in DB? (defer to Phase 2 unless perf issue)
   - §7-G: Git LFS for test fixtures? (only if > 100KB)
5. Verify these models exist in src/backend/app/models/:
   - Project, ProjectSpec, Floor, Room, DesignRun, BriefMappingRun
   If any missing, ask นายท่าน before proceeding.
```

---

## 1. Problem Statement

### 1.1 Three Linked Gaps

```
Gap F: Spec shape mismatch
   SpecCompiler produces nested:  program.floor_count.value = 2
   Calculator expects flat:        floors = 2
   Mismatch papered over with defaults that override user input.

Gap G: Brief doesn't materialize Floor/Room
   Brief succeeds → BriefMappingRun + ProjectSpec created
   But: no Floor or Room ORM rows created
   Canvas reads Floor/Room directly → shows 404 even though brief was valid

Gap C (from master): design_runs.py silent default override
   When required key missing in spec → injects orientation: south, land_area_sqw: 80.0
   User's "north / 50 sq.wah" gets silently replaced by defaults
```

### 1.2 End-to-End Symptom

```
User submits brief:  "บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ 50 ตร.ว. ทิศเหนือ งบ 2.5 ล้าน"
                       │
                       ▼
Brief response says:  ✓ understood: 2 floors, 50 sq.wah, north
                       │
                       ▼
Canvas shows:         ❌ Empty (no Floor/Room materialized)
                       │
                       ▼
Documents show:       ❌ orientation: south, land_area_sqw: 80.0
                       (defaults applied silently in design_runs.py)
```

### 1.3 Impact

```
Severity:  HIGH (correctness)
Class:     Silent data corruption + missing materialization
Trust:     User loses confidence — chat says one thing, documents say another
Legal:     Engineer signoff would be on incorrect drawings if they fail to spot it
```

### 1.4 Evidence

```
src/ai/nlp/spec_compiler.py
   Produces:
   {
     "program": {
       "floor_count": {"value": 2, "source": "user", "confidence": 1.0},
       "bedroom_count": {"value": 3, ...},
     },
     "site": {
       "land_area_sqw": {"value": 50, ...},
       "front_orientation": {"value": "north", ...},
     }
   }

src/backend/app/services/design_runs.py  (line ~492)
   def _build_house_spec(spec, rooms):
       house_spec = spec.spec_json.copy()
       house_spec["rooms"] = rooms
       # ⚠ Silent default injection
       house_spec.setdefault("orientation", "south")
       house_spec.setdefault("land_area_sqw", 80.0)
       house_spec.setdefault("occupants", 4)
       return house_spec

src/backend/app/services/calculators/orchestrator.py
   def calculate(spec):
       floors = spec.get("floors")           # ⚠ won't find program.floor_count.value
       orientation = spec.get("orientation") # ⚠ falls back to default
       land = spec.get("land_area_sqw")      # ⚠ same
       # ...

src/backend/app/api/brief.py
   def submit_brief(payload, project, db):
       mapping_run = brief_service.process_message(...)
       spec = brief_service.compile_spec(mapping_run)
       # ⚠ NO call to materialize Floor/Room
       return mapping_run

src/backend/app/api/canvas.py
   floors = db.query(Floor).filter(Floor.project_id == project_id).all()
   if not floors:
       raise HTTPException(404, "No floor data")  # ⚠ user gets stuck here
```

---

## 2. Solution Architecture

### 2.1 Three Coordinated Changes

```
Change 1: Runtime Spec Adapter
   New module: compile_runtime_house_spec(project_spec, rooms) -> RuntimeHouseSpec
   Single function: nested ProjectSpec → flat calculator input
   With provenance tracking per field

Change 2: Brief-to-Room Materialization Service
   New module: materialize_brief_to_rooms(spec, project) -> list[Floor], list[Room]
   Called from brief.py after spec compile
   Creates Floor + Room rows with source provenance

Change 3: design_runs.py Refactor
   Remove silent default injection
   Call compile_runtime_house_spec instead
   Surface assumptions explicitly in the run's input_snapshot
```

### 2.2 Provenance Model

Every field in the runtime spec carries:

```python
class FieldProvenance:
    source: Literal["user", "engineer", "system_default", "calculation", "inferred"]
    confidence: float  # 0..1
    is_assumption: bool  # True if not user-provided
    source_ref: Optional[str]  # e.g., "brief_message_id" or "spec_compiler"
    standard_ref: Optional[str]  # e.g., "วสท. 1018-2557" if default came from standard
```

This is what enables the Brief response to say "you said north" vs "we assumed south".

### 2.3 Materialization Strategy

```
Trigger:    After successful brief turn that completes a ProjectSpec
Output:     Floor rows (1 per level) + Room rows (1 per room in spec)
Tagging:    status='preliminary', source_spec_id, source_mapping_run_id
Idempotent: Re-running same spec → reuses existing rows, updates if changed
```

Why preliminary vs confirmed:

```
preliminary  Created by AI from brief — engineer hasn't signed off
confirmed    Engineer reviewed and approved
deprecated   Superseded by newer spec (kept for audit)
```

### 2.4 Canvas DTO Change

Canvas no longer 404s on empty:

```
Before: Canvas 404 if no Floor → user stuck
After:  Canvas returns DTO with floors=[] and a guided-state hint
        Frontend already handles empty state (Phase 11B)
```

Also adds `geometry_source` field per room/wall so engineer can see what they're looking at.

---

## 3. The Runtime Spec Adapter

### 3.1 New File: `src/backend/app/schemas/runtime_house_spec.py`

```python
"""Flat runtime shape that calculators consume.

The brief pipeline produces a nested ProjectSpec with per-field provenance.
The calculator orchestrator needs a flat dict. This module defines the flat
shape and the FieldProvenance type.

This is the SINGLE source of truth for what calculators receive.
"""

from enum import Enum
from typing import Any, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class FieldSource(str, Enum):
    USER = "user"               # explicitly stated by user in brief
    ENGINEER = "engineer"       # set by engineer override
    SYSTEM_DEFAULT = "system_default"  # vสท./TIS or vendor default
    CALCULATION = "calculation"        # derived by formula
    INFERRED = "inferred"              # AI inference (low confidence)


class FieldProvenance(BaseModel):
    """Metadata about how a runtime spec field got its value."""

    source: FieldSource
    confidence: float = Field(..., ge=0.0, le=1.0)
    is_assumption: bool
    source_ref: Optional[str] = None
    standard_ref: Optional[str] = None
    user_value_was_overridden: bool = False


class ProvenancedValue(BaseModel):
    """Wrapper: value + provenance."""

    value: Any
    provenance: FieldProvenance


class RoomRuntime(BaseModel):
    """A single room as the calculator sees it."""

    id: UUID
    name: str
    name_th: Optional[str] = None
    kind: str  # bedroom, bathroom, kitchen, living, ...
    floor_level: int
    area_sqm: float
    ceiling_height_m: float = 2.7
    is_habitable: bool = True
    loads: list[dict] = []
    provenance: FieldProvenance


class RuntimeHouseSpec(BaseModel):
    """Flat shape calculators consume.

    Every field is a ProvenancedValue or list thereof. Calculators access:
        spec.floors.value
        spec.orientation.value
        spec.rooms[0].area_sqm

    Provenance is available for the frontend to display "you said X" vs
    "we assumed X".
    """

    project_id: UUID
    spec_id: UUID
    spec_version: int

    # Program (residential parameters)
    floors: ProvenancedValue
    bedroom_count: ProvenancedValue
    bathroom_count: ProvenancedValue
    occupants: ProvenancedValue
    has_solar: ProvenancedValue
    has_ev: ProvenancedValue
    car_count: ProvenancedValue

    # Site
    land_area_sqw: ProvenancedValue  # ตร.วา (Thai unit)
    orientation: ProvenancedValue    # "north" | "east" | "south" | "west"
    front_setback_m: ProvenancedValue
    back_setback_m: ProvenancedValue
    side_setback_m: ProvenancedValue

    # Budget
    budget_thb: ProvenancedValue
    budget_per_sqm: Optional[ProvenancedValue] = None

    # Catalog
    structure_type: ProvenancedValue  # "rc_frame" | "steel" | etc.
    roof_type: ProvenancedValue
    wall_type: ProvenancedValue

    # Materialized geometry
    rooms: list[RoomRuntime]

    # Engineer-set fields (may be empty in preliminary state)
    engineer_overrides: dict[str, ProvenancedValue] = {}

    def assumptions(self) -> list[str]:
        """Return human-readable list of fields where defaults were applied."""
        out = []
        for field_name, field_value in self.model_dump().items():
            if isinstance(field_value, dict) and "provenance" in field_value:
                prov = field_value["provenance"]
                if prov.get("is_assumption"):
                    out.append(f"{field_name}: {field_value['value']} ({prov['source']})")
        return out
```

### 3.2 New File: `src/backend/app/services/runtime_spec.py`

The single function that flattens nested → flat.

```python
"""Runtime spec adapter.

compile_runtime_house_spec is the SINGLE entry point that turns
a stored ProjectSpec (nested) + materialized rooms into the flat
RuntimeHouseSpec calculators consume.

If a required field is missing in the spec AND no engineer override
exists, we apply a documented system default — but we tag it as an
assumption with is_assumption=True so the frontend can warn the user.

We NEVER silently substitute. Every default has a standard_ref.
"""

from typing import Any, Optional
from uuid import UUID

from app.models.project_spec import ProjectSpec
from app.models.room import Room
from app.schemas.runtime_house_spec import (
    FieldProvenance,
    FieldSource,
    ProvenancedValue,
    RoomRuntime,
    RuntimeHouseSpec,
)


# Default values are documented + standard-referenced.
# Each default is applied ONLY when the spec has no user/engineer value.
# Each default produces an "assumption" provenance so it's visible downstream.
SYSTEM_DEFAULTS: dict[str, dict[str, Any]] = {
    "orientation": {
        "value": "south",
        "standard_ref": "วสท. 1018-2557 §4.3 (typical residential orientation Bangkok)",
        "confidence": 0.6,
    },
    "land_area_sqw": {
        "value": 60.0,
        "standard_ref": "Typical Thai residential lot",
        "confidence": 0.4,
    },
    "occupants": {
        "value": 4,
        "standard_ref": "Thai household average",
        "confidence": 0.6,
    },
    "has_solar": {
        "value": False,
        "standard_ref": "Default off if not specified",
        "confidence": 0.9,
    },
    "has_ev": {
        "value": False,
        "standard_ref": "Default off if not specified",
        "confidence": 0.9,
    },
    "car_count": {
        "value": 1,
        "standard_ref": "Typical Thai household",
        "confidence": 0.7,
    },
    "front_setback_m": {
        "value": 4.0,
        "standard_ref": "Royal Decree BE 2522 residential setback",
        "confidence": 0.9,
    },
    "back_setback_m": {
        "value": 2.0,
        "standard_ref": "Royal Decree BE 2522",
        "confidence": 0.9,
    },
    "side_setback_m": {
        "value": 2.0,
        "standard_ref": "Royal Decree BE 2522",
        "confidence": 0.9,
    },
    "structure_type": {
        "value": "rc_frame",
        "standard_ref": "Default Thai residential construction",
        "confidence": 0.8,
    },
    "roof_type": {
        "value": "gable",
        "standard_ref": "Default Thai residential roof",
        "confidence": 0.8,
    },
    "wall_type": {
        "value": "brick_render",
        "standard_ref": "Default Thai residential wall",
        "confidence": 0.8,
    },
}


# Maps nested ProjectSpec paths → flat field names
# Anchored to ProjectSpec.spec_json structure produced by SpecCompiler
FIELD_MAP = {
    # program.* → flat
    "floors": ("program", "floor_count"),
    "bedroom_count": ("program", "bedroom_count"),
    "bathroom_count": ("program", "bathroom_count"),
    "occupants": ("program", "occupant_count"),
    "has_solar": ("program", "has_solar"),
    "has_ev": ("program", "has_ev"),
    "car_count": ("program", "car_count"),
    # site.*
    "land_area_sqw": ("site", "land_area_sqw"),
    "orientation": ("site", "front_orientation"),
    "front_setback_m": ("site", "front_setback_m"),
    "back_setback_m": ("site", "back_setback_m"),
    "side_setback_m": ("site", "side_setback_m"),
    # budget.*
    "budget_thb": ("budget", "total_thb"),
    # catalog.*
    "structure_type": ("catalog", "structure_type"),
    "roof_type": ("catalog", "roof_type"),
    "wall_type": ("catalog", "wall_type"),
}


def _extract_nested_value(
    spec_json: dict, path: tuple[str, ...]
) -> Optional[dict]:
    """Walk nested dict by path. Returns the leaf dict (which has .value, .source, etc.)
    or None if path doesn't resolve.
    """
    node = spec_json
    for key in path:
        if not isinstance(node, dict) or key not in node:
            return None
        node = node[key]
    if isinstance(node, dict) and "value" in node:
        return node
    return None


def _to_provenanced(field_name: str, nested_leaf: Optional[dict]) -> ProvenancedValue:
    """Convert a nested spec leaf to ProvenancedValue.

    If leaf is present:    use user/engineer source from leaf
    If leaf is absent:     apply system default with is_assumption=True
    """
    if nested_leaf is not None and nested_leaf.get("value") is not None:
        return ProvenancedValue(
            value=nested_leaf["value"],
            provenance=FieldProvenance(
                source=FieldSource(nested_leaf.get("source", "user")),
                confidence=float(nested_leaf.get("confidence", 1.0)),
                is_assumption=False,
                source_ref=nested_leaf.get("source_ref"),
                standard_ref=nested_leaf.get("standard_ref"),
            ),
        )

    # Apply default
    default = SYSTEM_DEFAULTS.get(field_name)
    if default is None:
        raise ValueError(
            f"Field '{field_name}' is missing from spec and has no system default. "
            "Add a SYSTEM_DEFAULTS entry or fix the spec compiler."
        )
    return ProvenancedValue(
        value=default["value"],
        provenance=FieldProvenance(
            source=FieldSource.SYSTEM_DEFAULT,
            confidence=default["confidence"],
            is_assumption=True,
            source_ref="runtime_spec.SYSTEM_DEFAULTS",
            standard_ref=default["standard_ref"],
        ),
    )


def _rooms_to_runtime(rooms: list[Room]) -> list[RoomRuntime]:
    return [
        RoomRuntime(
            id=room.id,
            name=room.name,
            name_th=room.name_th,
            kind=room.kind,
            floor_level=room.floor.level if room.floor else 1,
            area_sqm=float(room.area_sqm),
            ceiling_height_m=float(room.ceiling_height_m or 2.7),
            is_habitable=room.is_habitable,
            loads=room.loads or [],
            provenance=FieldProvenance(
                source=FieldSource(room.source or "user"),
                confidence=float(room.confidence or 1.0),
                is_assumption=room.status == "preliminary",
                source_ref=str(room.source_spec_id) if room.source_spec_id else None,
            ),
        )
        for room in rooms
    ]


def compile_runtime_house_spec(
    project_spec: ProjectSpec, rooms: list[Room]
) -> RuntimeHouseSpec:
    """Flatten nested ProjectSpec + materialized rooms into RuntimeHouseSpec.

    This is THE single function that produces the calculator input.
    Calculators must accept RuntimeHouseSpec; they must NOT receive raw dict.

    Args:
        project_spec: the stored ProjectSpec ORM object
        rooms: materialized Room rows for this project (may be empty)

    Returns:
        RuntimeHouseSpec ready for calculator orchestrator

    Raises:
        ValueError if a required field is missing AND has no system default
    """
    spec_json = project_spec.spec_json or {}

    fields: dict[str, ProvenancedValue] = {}
    for flat_name, nested_path in FIELD_MAP.items():
        leaf = _extract_nested_value(spec_json, nested_path)
        fields[flat_name] = _to_provenanced(flat_name, leaf)

    return RuntimeHouseSpec(
        project_id=project_spec.project_id,
        spec_id=project_spec.id,
        spec_version=project_spec.version,
        floors=fields["floors"],
        bedroom_count=fields["bedroom_count"],
        bathroom_count=fields["bathroom_count"],
        occupants=fields["occupants"],
        has_solar=fields["has_solar"],
        has_ev=fields["has_ev"],
        car_count=fields["car_count"],
        land_area_sqw=fields["land_area_sqw"],
        orientation=fields["orientation"],
        front_setback_m=fields["front_setback_m"],
        back_setback_m=fields["back_setback_m"],
        side_setback_m=fields["side_setback_m"],
        budget_thb=fields["budget_thb"],
        structure_type=fields["structure_type"],
        roof_type=fields["roof_type"],
        wall_type=fields["wall_type"],
        rooms=_rooms_to_runtime(rooms),
    )
```

### 3.3 Pattern Summary

```
Pattern: One function = one direction = one source of truth

Why this works:
- Compiler produces nested (with provenance per field)
- Adapter flattens with provenance preserved
- Calculator reads flat (doesn't care about provenance)
- Frontend reads either nested (Brief) or flat (Documents) — both have provenance
- Tests can assert: user said X → adapter shows X with source=user

Anti-pattern (what we are fixing):
- Multiple call sites flatten differently
- Default injection happens inline in design_runs.py
- No provenance tracking
- Calculator gets dict and uses .get() with fallback
```

---

## 4. Brief-to-Room Materialization Service

### 4.1 New File: `src/backend/app/services/brief_materialization.py`

```python
"""Materialize brief spec → Floor/Room ORM rows.

After a Brief turn completes and a ProjectSpec is written, this service
creates the corresponding Floor and Room rows so that Canvas (which reads
Floor/Room directly) has something to render.

Rules:
- Idempotent: re-running with same spec updates existing rows, doesn't dup
- Tagged: rows carry source_spec_id, source_mapping_run_id, status='preliminary'
- Engineer-override-safe: rows marked 'confirmed' by engineer are NOT overwritten
"""

from typing import Optional
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.floor import Floor
from app.models.room import Room
from app.models.project_spec import ProjectSpec


# Default room layouts per (floors, bedroom_count)
# These are TEMPLATES — engineer/user can edit them via Canvas after.
DEFAULT_ROOM_LAYOUTS: dict[tuple[int, int], list[dict]] = {
    # 1-floor, 2BR
    (1, 2): [
        {"name_en": "Living", "name_th": "ห้องนั่งเล่น", "kind": "living", "area_sqm": 24, "floor_level": 1, "is_habitable": True},
        {"name_en": "Kitchen", "name_th": "ห้องครัว", "kind": "kitchen", "area_sqm": 10, "floor_level": 1, "is_habitable": False},
        {"name_en": "Bathroom", "name_th": "ห้องน้ำ", "kind": "bathroom", "area_sqm": 5, "floor_level": 1, "is_habitable": False},
        {"name_en": "Master BR", "name_th": "ห้องนอนใหญ่", "kind": "bedroom", "area_sqm": 16, "floor_level": 1, "is_habitable": True},
        {"name_en": "Bedroom 2", "name_th": "ห้องนอน 2", "kind": "bedroom", "area_sqm": 12, "floor_level": 1, "is_habitable": True},
    ],
    # 2-floor, 3BR
    (2, 3): [
        {"name_en": "Living", "name_th": "ห้องนั่งเล่น", "kind": "living", "area_sqm": 30, "floor_level": 1, "is_habitable": True},
        {"name_en": "Kitchen", "name_th": "ห้องครัว", "kind": "kitchen", "area_sqm": 12, "floor_level": 1, "is_habitable": False},
        {"name_en": "Dining", "name_th": "ห้องอาหาร", "kind": "dining", "area_sqm": 10, "floor_level": 1, "is_habitable": True},
        {"name_en": "Bathroom 1", "name_th": "ห้องน้ำ 1", "kind": "bathroom", "area_sqm": 4, "floor_level": 1, "is_habitable": False},
        {"name_en": "Master BR", "name_th": "ห้องนอนใหญ่", "kind": "bedroom", "area_sqm": 18, "floor_level": 2, "is_habitable": True},
        {"name_en": "Bedroom 2", "name_th": "ห้องนอน 2", "kind": "bedroom", "area_sqm": 14, "floor_level": 2, "is_habitable": True},
        {"name_en": "Bedroom 3", "name_th": "ห้องนอน 3", "kind": "bedroom", "area_sqm": 12, "floor_level": 2, "is_habitable": True},
        {"name_en": "Bathroom 2", "name_th": "ห้องน้ำ 2", "kind": "bathroom", "area_sqm": 5, "floor_level": 2, "is_habitable": False},
    ],
    # Add more standard templates as needed
}


def _select_layout(floors: int, bedrooms: int) -> list[dict]:
    """Pick the closest template. Falls back to (2, 3) if exact match absent."""
    key = (floors, bedrooms)
    if key in DEFAULT_ROOM_LAYOUTS:
        return DEFAULT_ROOM_LAYOUTS[key]
    # Fallback: nearest
    return DEFAULT_ROOM_LAYOUTS.get((2, 3))  # safe default


def _extract_program(spec_json: dict) -> tuple[int, int]:
    """Pull floors + bedroom count out of nested ProjectSpec."""
    program = spec_json.get("program", {})
    floors = program.get("floor_count", {}).get("value", 1)
    bedrooms = program.get("bedroom_count", {}).get("value", 2)
    return int(floors), int(bedrooms)


def materialize_brief_to_rooms(
    db: Session,
    project_spec: ProjectSpec,
    source_mapping_run_id: Optional[UUID] = None,
) -> tuple[list[Floor], list[Room]]:
    """Create or update Floor/Room rows from a ProjectSpec.

    Idempotent. Tags new rows with source_spec_id + status='preliminary'.
    Does NOT overwrite rooms marked 'confirmed' by engineer.

    Args:
        db: SQLAlchemy session
        project_spec: source ProjectSpec
        source_mapping_run_id: optional BriefMappingRun id for provenance

    Returns:
        (list of Floor rows, list of Room rows) — both freshly committed
    """
    floors_count, bedrooms_count = _extract_program(project_spec.spec_json)
    layout = _select_layout(floors_count, bedrooms_count)

    # Step 1: Ensure Floor rows for each level
    existing_floors = (
        db.query(Floor).filter(Floor.project_id == project_spec.project_id).all()
    )
    by_level = {f.level: f for f in existing_floors}

    floors_result: list[Floor] = []
    for level in range(1, floors_count + 1):
        if level in by_level:
            floors_result.append(by_level[level])
        else:
            floor = Floor(
                project_id=project_spec.project_id,
                level=level,
                name=f"Floor {level}",
                source_spec_id=project_spec.id,
                status="preliminary",
            )
            db.add(floor)
            floors_result.append(floor)
    db.flush()  # so floor.id is populated for Room.floor_id

    # Step 2: Materialize Room rows
    floor_by_level = {f.level: f for f in floors_result}

    # Pull existing rooms; we'll update or skip 'confirmed' ones
    existing_rooms = (
        db.query(Room)
        .filter(Room.project_id == project_spec.project_id)
        .all()
    )
    by_key = {(r.floor_id, r.name): r for r in existing_rooms}

    rooms_result: list[Room] = []
    for room_template in layout:
        floor = floor_by_level.get(room_template["floor_level"])
        if not floor:
            continue

        key = (floor.id, room_template["name_en"])
        existing = by_key.get(key)
        if existing:
            if existing.status == "confirmed":
                # Engineer-confirmed; don't touch
                rooms_result.append(existing)
                continue
            # Update preliminary row
            existing.area_sqm = room_template["area_sqm"]
            existing.kind = room_template["kind"]
            existing.name_th = room_template["name_th"]
            existing.source_spec_id = project_spec.id
            existing.source_mapping_run_id = source_mapping_run_id
            existing.status = "preliminary"
            existing.confidence = 0.7
            rooms_result.append(existing)
        else:
            new_room = Room(
                project_id=project_spec.project_id,
                floor_id=floor.id,
                name=room_template["name_en"],
                name_th=room_template["name_th"],
                kind=room_template["kind"],
                area_sqm=room_template["area_sqm"],
                ceiling_height_m=2.7,
                is_habitable=room_template["is_habitable"],
                status="preliminary",
                source="ai",
                confidence=0.7,
                source_spec_id=project_spec.id,
                source_mapping_run_id=source_mapping_run_id,
            )
            db.add(new_room)
            rooms_result.append(new_room)

    db.flush()
    return floors_result, rooms_result
```

### 4.2 Update `src/backend/app/api/brief.py`

Call materialization after spec compile.

**BEFORE**:

```python
@router.post("/{project_id}/brief", response_model=BriefResponse)
async def submit_brief(
    payload: BriefSubmit,
    project: Project = Depends(require_project_access(AccessPolicy.WRITE)),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    mapping_run = brief_service.process_message(
        db=db, project=project, user=current_user, message=payload.message,
    )
    spec = brief_service.compile_spec(db, mapping_run)
    # ⚠ Stops here. No materialization.
    return BriefResponse(mapping_run=mapping_run, spec=spec)
```

**AFTER**:

```python
from app.services.brief_materialization import materialize_brief_to_rooms


@router.post("/{project_id}/brief", response_model=BriefResponse)
async def submit_brief(
    payload: BriefSubmit,
    project: Project = Depends(require_project_access(AccessPolicy.WRITE)),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Submit a brief turn. Materializes Floor/Room when spec is sufficient."""
    mapping_run = brief_service.process_message(
        db=db, project=project, user=current_user, message=payload.message,
    )
    spec = brief_service.compile_spec(db, mapping_run)

    materialization_summary = None
    if spec and brief_service.is_spec_sufficient_for_materialization(spec):
        floors, rooms = materialize_brief_to_rooms(
            db=db,
            project_spec=spec,
            source_mapping_run_id=mapping_run.id,
        )
        db.commit()
        materialization_summary = {
            "floors_created": len([f for f in floors if f.status == "preliminary"]),
            "rooms_created": len([r for r in rooms if r.status == "preliminary"]),
            "rooms_preserved": len([r for r in rooms if r.status == "confirmed"]),
        }

    return BriefResponse(
        mapping_run=mapping_run,
        spec=spec,
        materialization=materialization_summary,
    )
```

### 4.3 Helper: `is_spec_sufficient_for_materialization`

Add to `brief_service.py`:

```python
def is_spec_sufficient_for_materialization(spec: ProjectSpec) -> bool:
    """Return True if spec has enough info to materialize rooms.

    Minimum requirements:
    - floor_count
    - bedroom_count

    Other fields can be defaults; these two define geometry.
    """
    program = (spec.spec_json or {}).get("program", {})
    has_floors = program.get("floor_count", {}).get("value") is not None
    has_bedrooms = program.get("bedroom_count", {}).get("value") is not None
    return has_floors and has_bedrooms
```

### 4.4 Pattern Summary

```
Pattern: Idempotent service with status-based protection

Why this works:
- Re-running same spec → no duplicate rows
- Engineer 'confirmed' rooms are never overwritten by AI
- Every row has source_spec_id so audit trail is intact
- Frontend can show "this room came from your last brief turn"

Anti-pattern (what we are fixing):
- Brief produces spec but never produces rooms
- Canvas shows 404 even when brief succeeded
- No idempotency story (silent dup risk if added later)
```

---

## 5. design_runs.py Refactor

### 5.1 Remove Silent Default Injection

**BEFORE** (line ~492):

```python
def _build_house_spec(spec: ProjectSpec, rooms: list[Room]) -> dict:
    """Build flat house_spec dict for calculator."""
    house_spec = spec.spec_json.copy() if spec.spec_json else {}
    house_spec["rooms"] = [
        {"name": r.name, "area_sqm": r.area_sqm, "kind": r.kind}
        for r in rooms
    ]
    # ⚠ Silent default injection — user's values get overwritten
    house_spec.setdefault("orientation", "south")
    house_spec.setdefault("land_area_sqw", 80.0)
    house_spec.setdefault("occupants", 4)
    house_spec.setdefault("floors", 2)
    return house_spec


def create_design_run(db, project, spec, ...):
    rooms = db.query(Room).filter(Room.project_id == project.id).all()
    house_spec = _build_house_spec(spec, rooms)
    run = DesignRun(
        project_id=project.id,
        spec_id=spec.id,
        input_snapshot=house_spec,
    )
    db.add(run)
    db.commit()
    result = calculator_orchestrator.calculate(house_spec)  # gets dict
    # ⚠ result baked-in with defaults; user can't tell
```

**AFTER**:

```python
from app.services.runtime_spec import compile_runtime_house_spec
from app.schemas.runtime_house_spec import RuntimeHouseSpec


def create_design_run(db: Session, project: Project, spec: ProjectSpec) -> DesignRun:
    """Create a design run from a project spec.

    Uses compile_runtime_house_spec as the SINGLE adapter. Assumptions
    (defaults applied) are recorded explicitly in the run's input_snapshot
    so the frontend can show them.
    """
    rooms = db.query(Room).filter(Room.project_id == project.id).all()

    # SINGLE entry point — no inline defaults
    runtime_spec: RuntimeHouseSpec = compile_runtime_house_spec(spec, rooms)

    # Persist the full provenanced snapshot
    snapshot_dict = runtime_spec.model_dump()
    assumptions = runtime_spec.assumptions()

    run = DesignRun(
        project_id=project.id,
        spec_id=spec.id,
        input_snapshot=snapshot_dict,
        assumptions=assumptions,  # NEW column — see migration 018
        status="created",
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    # Calculator accepts RuntimeHouseSpec, not dict
    result = calculator_orchestrator.calculate(runtime_spec)

    run.status = "completed"
    run.result = result
    db.commit()
    return run
```

### 5.2 Calculator Orchestrator Refactor

**BEFORE**:

```python
# src/backend/app/services/calculators/orchestrator.py
def calculate(spec: dict) -> dict:
    floors = spec.get("floors")               # ⚠ .get() with no default
    orientation = spec.get("orientation")     # ⚠ may be None if missing
    land_area = spec.get("land_area_sqw")
    occupants = spec.get("occupants")
    rooms = spec.get("rooms", [])

    if floors is None:
        floors = 2  # ⚠ silent default again

    # ... calculations ...
    return result
```

**AFTER**:

```python
from app.schemas.runtime_house_spec import RuntimeHouseSpec


def calculate(spec: RuntimeHouseSpec) -> dict:
    """Run all discipline calculators.

    Accepts RuntimeHouseSpec ONLY — typed input contract.
    No .get() with fallback; every field is guaranteed by the type.
    Provenance is preserved so callers can trace each output back to
    the source field.
    """
    # Type system guarantees these are non-None
    floors = spec.floors.value
    orientation = spec.orientation.value
    land_area = spec.land_area_sqw.value
    occupants = spec.occupants.value
    rooms = spec.rooms  # list[RoomRuntime]

    # ... calculations ...

    return {
        "floors": floors,
        "orientation": orientation,
        "land_area_sqw": land_area,
        "occupants": occupants,
        "room_count": len(rooms),
        # Each calculation result carries the source provenance
        "provenance": {
            "floors": spec.floors.provenance.model_dump(),
            "orientation": spec.orientation.provenance.model_dump(),
            # ...
        },
        # ... discipline results ...
    }
```

### 5.3 Pattern Summary

```
Pattern: Typed input contract + explicit provenance

Why this works:
- Calculator can't accidentally fall back; type system blocks .get()
- input_snapshot in DesignRun stores full provenance for audit
- Assumptions surface explicitly to frontend (no silent overrides)
- Standard ref attached to every default

Anti-pattern (what we are fixing):
- setdefault() chain in service layer
- .get() with hardcoded fallback in calculator
- No provenance tracking
- Stored input_snapshot doesn't say "this was a default"
```

---

## 6. Canvas DTO Changes

### 6.1 Don't 404 on Empty

**BEFORE**:

```python
@router.get("/projects/{project_id}/canvas", response_model=CanvasDTO)
def get_canvas_data(
    run_id: UUID | None = None,
    project: Project = Depends(require_project_access(AccessPolicy.READ)),
    db: Session = Depends(get_db),
):
    floors = db.query(Floor).filter(Floor.project_id == project.id).all()
    if not floors:
        raise HTTPException(404, "No floor data")  # ⚠ user stuck
    return build_canvas_dto(floors, run)
```

**AFTER**:

```python
@router.get("/projects/{project_id}/canvas", response_model=CanvasDTO)
def get_canvas_data(
    run_id: UUID | None = None,
    project: Project = Depends(require_project_access(AccessPolicy.READ)),
    db: Session = Depends(get_db),
):
    """Get Canvas data. Returns empty floors list with guided state if not materialized."""
    run = None
    if run_id is not None:
        run = (
            db.query(DesignRun)
            .filter(DesignRun.id == run_id, DesignRun.project_id == project.id)
            .first()
        )
        if run is None:
            raise HTTPException(404, "Design run not found")

    floors = db.query(Floor).filter(Floor.project_id == project.id).all()
    return build_canvas_dto(floors, run, project)
```

### 6.2 Build DTO with `geometry_source` Field

```python
# src/backend/app/services/canvas_dto.py

def build_canvas_dto(floors: list[Floor], run: Optional[DesignRun], project: Project) -> dict:
    """Build the Canvas DTO. Empty floors → guided state hint, NOT 404."""
    if not floors:
        return {
            "project_id": str(project.id),
            "state": "no_materialization",
            "hint": "no_floors_materialized",
            "hint_th": "ยังไม่มีห้องจาก Brief ลองส่ง Brief เพิ่มอีกครั้ง",
            "hint_en": "No rooms yet. Submit a brief to generate floors and rooms.",
            "floors": [],
            "run": None,
        }

    return {
        "project_id": str(project.id),
        "state": "ok",
        "floors": [
            {
                "id": str(floor.id),
                "level": floor.level,
                "status": floor.status,
                "geometry_source": _geometry_source_for_floor(floor),
                "rooms": [
                    {
                        "id": str(room.id),
                        "name": room.name,
                        "name_th": room.name_th,
                        "kind": room.kind,
                        "area_sqm": float(room.area_sqm),
                        "status": room.status,                  # 'preliminary' | 'confirmed'
                        "geometry_source": _geometry_source_for_room(room),
                        "source_spec_id": str(room.source_spec_id) if room.source_spec_id else None,
                        "confidence": float(room.confidence or 1.0),
                    }
                    for room in floor.rooms
                ],
            }
            for floor in floors
        ],
        "run": {"id": str(run.id), "status": run.status} if run else None,
    }


def _geometry_source_for_floor(floor: Floor) -> str:
    if floor.status == "confirmed":
        return "engineer"
    if floor.source_spec_id:
        return "brief_spec"
    return "manual"


def _geometry_source_for_room(room: Room) -> str:
    if room.status == "confirmed":
        return "engineer"
    if room.source_spec_id:
        return "brief_spec"
    if room.source == "calc_result":
        return "calc_result"
    return "manual"
```

### 6.3 Pattern Summary

```
Pattern: Empty != error; surface state in DTO

Why this works:
- Frontend handles 'no_materialization' as a guided state (Phase 11B already does)
- geometry_source tells engineer "this came from brief" vs "engineer drew it"
- No frontend logic changes needed — DTO carries everything

Anti-pattern (what we are fixing):
- 404 means "no model yet" → confusing
- No way to tell preliminary from confirmed in the UI
- Engineer can't tell what's safe to edit
```

---

## 7. Schedule Readiness Scoping

### 7.1 Distinguish Project-Level vs Room-Level

**BEFORE** (`package_bundles.py`):

```python
def build_schedule(db, project_id) -> list[dict]:
    rooms = db.query(Room).filter(Room.project_id == project_id).all()
    latest_run = (
        db.query(DesignRun)
        .filter(DesignRun.project_id == project_id, DesignRun.status == "completed")
        .order_by(DesignRun.created_at.desc())
        .first()
    )
    # ⚠ Project-level export codes get smeared across every room
    ready_codes = []
    if latest_run:
        ready_codes = [e.code for e in latest_run.exports]

    return [
        {
            "room_id": r.id,
            "ready_codes": ready_codes,  # ⚠ same list per room — misleading
            "discipline": r.discipline,
        }
        for r in rooms
    ]
```

**AFTER**:

```python
def build_schedule(db, project_id) -> dict:
    """Schedule with distinct project-level and room-level readiness."""
    rooms = db.query(Room).filter(Room.project_id == project_id).all()
    latest_run = (
        db.query(DesignRun)
        .filter(DesignRun.project_id == project_id, DesignRun.status == "completed")
        .order_by(DesignRun.created_at.desc())
        .first()
    )

    # PROJECT-level codes (apply to whole project, not specific rooms)
    project_ready_codes: list[dict] = []
    if latest_run:
        project_ready_codes = [
            {
                "code": e.code,
                "scope": "project",
                "source_run_id": str(latest_run.id),
                "source_spec_id": str(latest_run.spec_id),
            }
            for e in latest_run.exports
            if e.scope == "project"  # ← only project-scoped exports
        ]

    # ROOM-level: only exports actually targeted at this room
    rooms_data = []
    for r in rooms:
        room_ready_codes = []
        if latest_run:
            room_ready_codes = [
                {
                    "code": e.code,
                    "scope": "room",
                    "source_run_id": str(latest_run.id),
                    "source_spec_id": str(latest_run.spec_id),
                }
                for e in latest_run.exports
                if e.scope == "room" and e.room_id == r.id
            ]
        rooms_data.append({
            "room_id": str(r.id),
            "name": r.name,
            "status": r.status,
            "ready_codes": room_ready_codes,  # ← only room-specific
            "discipline": r.discipline,
        })

    return {
        "project_ready": project_ready_codes,  # shown once at project level
        "rooms": rooms_data,                   # per-room readiness only
    }
```

### 7.2 Export Model Needs `scope` Field

Migration 018 adds `scope` and `room_id` to Export:

```python
# src/database/migrations/018_room_provenance.py — partial
op.add_column(
    "exports",
    sa.Column("scope", sa.String(20), nullable=False, server_default="project"),
)
op.add_column(
    "exports",
    sa.Column("room_id", postgresql.UUID(as_uuid=True), nullable=True),
)
```

### 7.3 Pattern Summary

```
Pattern: Scope as first-class field

Why this works:
- "Project has Load Schedule generated" — true at project level
- "Living Room 1 has its own Schedule" — only if a room-scoped export exists
- UI can render project-level once, then room-level per room
- No false positives showing every room as "ready" because one project doc exists

Anti-pattern (what we are fixing):
- Smear project-level readiness across all rooms
- UI shows 47 "ready" room rows when only 1 project doc was generated
```

---

## 8. Database Migration 018

### 8.1 New File: `src/database/migrations/018_room_provenance.py`

```python
"""Add provenance fields to Floor, Room, Export; add assumptions to DesignRun.

Migration 018 — Wave 2 data contract refactor.

Adds:
- floors.source_spec_id (UUID FK)
- floors.status (preliminary | confirmed | deprecated)
- rooms.source_spec_id (UUID FK)
- rooms.source_mapping_run_id (UUID FK)
- rooms.status (preliminary | confirmed | deprecated)
- rooms.source (ai | engineer | manual | calc_result)
- rooms.confidence (numeric 0..1)
- rooms.name_th
- exports.scope (project | floor | room)
- exports.room_id (UUID, nullable)
- design_runs.assumptions (JSON array of strings)

All additive — safe to run online.
Rollback drops the added columns.
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "018_room_provenance"
down_revision = "017_..."  # set to whatever 017 was
branch_labels = None
depends_on = None


def upgrade():
    # --- Floor table ---
    op.add_column(
        "floors",
        sa.Column("source_spec_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "floors",
        sa.Column("status", sa.String(20), nullable=False, server_default="preliminary"),
    )
    op.create_foreign_key(
        "fk_floors_source_spec",
        "floors", "project_specs",
        ["source_spec_id"], ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_floors_source_spec", "floors", ["source_spec_id"])
    op.create_index("ix_floors_status", "floors", ["status"])

    # --- Room table ---
    op.add_column(
        "rooms",
        sa.Column("source_spec_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "rooms",
        sa.Column("source_mapping_run_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "rooms",
        sa.Column("status", sa.String(20), nullable=False, server_default="preliminary"),
    )
    op.add_column(
        "rooms",
        sa.Column("source", sa.String(20), nullable=False, server_default="ai"),
    )
    op.add_column(
        "rooms",
        sa.Column("confidence", sa.Numeric(3, 2), nullable=True),
    )
    op.add_column(
        "rooms",
        sa.Column("name_th", sa.String(200), nullable=True),
    )
    op.create_foreign_key(
        "fk_rooms_source_spec",
        "rooms", "project_specs",
        ["source_spec_id"], ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_rooms_source_mapping",
        "rooms", "brief_mapping_runs",
        ["source_mapping_run_id"], ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_rooms_source_spec", "rooms", ["source_spec_id"])
    op.create_index("ix_rooms_status", "rooms", ["status"])

    # --- Export table ---
    op.add_column(
        "exports",
        sa.Column("scope", sa.String(20), nullable=False, server_default="project"),
    )
    op.add_column(
        "exports",
        sa.Column("room_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_exports_room",
        "exports", "rooms",
        ["room_id"], ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_exports_scope", "exports", ["scope"])
    op.create_index("ix_exports_room", "exports", ["room_id"])

    # --- DesignRun table ---
    op.add_column(
        "design_runs",
        sa.Column("assumptions", postgresql.JSONB, nullable=True),
    )


def downgrade():
    op.drop_column("design_runs", "assumptions")

    op.drop_index("ix_exports_room", table_name="exports")
    op.drop_index("ix_exports_scope", table_name="exports")
    op.drop_constraint("fk_exports_room", "exports", type_="foreignkey")
    op.drop_column("exports", "room_id")
    op.drop_column("exports", "scope")

    op.drop_index("ix_rooms_status", table_name="rooms")
    op.drop_index("ix_rooms_source_spec", table_name="rooms")
    op.drop_constraint("fk_rooms_source_mapping", "rooms", type_="foreignkey")
    op.drop_constraint("fk_rooms_source_spec", "rooms", type_="foreignkey")
    op.drop_column("rooms", "name_th")
    op.drop_column("rooms", "confidence")
    op.drop_column("rooms", "source")
    op.drop_column("rooms", "status")
    op.drop_column("rooms", "source_mapping_run_id")
    op.drop_column("rooms", "source_spec_id")

    op.drop_index("ix_floors_status", table_name="floors")
    op.drop_index("ix_floors_source_spec", table_name="floors")
    op.drop_constraint("fk_floors_source_spec", "floors", type_="foreignkey")
    op.drop_column("floors", "status")
    op.drop_column("floors", "source_spec_id")
```

### 8.2 Backfill Strategy

Since defaults are set via `server_default`:

```
Existing rows after migration:
- floors.status = 'preliminary'
- rooms.status = 'preliminary'
- rooms.source = 'ai'
- exports.scope = 'project'

This is correct semantics:
- All pre-existing rows are 'preliminary' (no engineer ever signed off)
- All pre-existing exports are project-scoped (we didn't have room scope before)

No backfill script needed.
```

### 8.3 Pattern Summary

```
Pattern: Additive migration with semantic defaults

Why this works:
- Safe online migration (additive only, no rewrite)
- server_default gives correct semantics for legacy rows
- Reversible — downgrade drops everything cleanly
- Indexes on common query paths

Anti-pattern:
- Adding columns with no defaults → bricks existing rows
- Forgetting indexes → slow once table grows
- Composite migrations that mix schema + backfill in one transaction
```

---

## 9. Schema Changes

### 9.1 `Room` Model

```python
# src/backend/app/models/room.py
from sqlalchemy import Column, String, Integer, Float, Numeric, Boolean, ForeignKey
from sqlalchemy.dialects.postgresql import UUID


class Room(Base):
    __tablename__ = "rooms"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    project_id = Column(UUID(as_uuid=True), ForeignKey("projects.id"), nullable=False)
    floor_id = Column(UUID(as_uuid=True), ForeignKey("floors.id"), nullable=False)

    name = Column(String(200), nullable=False)
    name_th = Column(String(200), nullable=True)              # NEW
    kind = Column(String(50), nullable=False)
    area_sqm = Column(Numeric(8, 2), nullable=False)
    ceiling_height_m = Column(Numeric(4, 2), nullable=False, default=2.7)
    is_habitable = Column(Boolean, nullable=False, default=True)

    # NEW provenance fields
    status = Column(String(20), nullable=False, default="preliminary")
    source = Column(String(20), nullable=False, default="ai")
    confidence = Column(Numeric(3, 2), nullable=True)
    source_spec_id = Column(UUID(as_uuid=True), ForeignKey("project_specs.id"), nullable=True)
    source_mapping_run_id = Column(UUID(as_uuid=True), ForeignKey("brief_mapping_runs.id"), nullable=True)

    # ... timestamps, relationships ...
```

### 9.2 `Floor` Model

```python
# src/backend/app/models/floor.py

class Floor(Base):
    __tablename__ = "floors"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    project_id = Column(UUID(as_uuid=True), ForeignKey("projects.id"), nullable=False)
    level = Column(Integer, nullable=False)
    name = Column(String(50), nullable=False)

    # NEW provenance
    status = Column(String(20), nullable=False, default="preliminary")
    source_spec_id = Column(UUID(as_uuid=True), ForeignKey("project_specs.id"), nullable=True)
```

### 9.3 `Export` Model

```python
class Export(Base):
    __tablename__ = "exports"

    # existing fields ...
    scope = Column(String(20), nullable=False, default="project")  # NEW
    room_id = Column(UUID(as_uuid=True), ForeignKey("rooms.id"), nullable=True)  # NEW
```

### 9.4 `DesignRun` Model

```python
class DesignRun(Base):
    __tablename__ = "design_runs"

    # existing fields ...
    assumptions = Column(JSONB, nullable=True)  # NEW — list of strings
```

---

## 10. Tests

### 10.1 New File: `src/backend/tests/services/test_runtime_spec.py`

```python
"""Unit tests for compile_runtime_house_spec."""

import pytest
from uuid import uuid4

from app.services.runtime_spec import compile_runtime_house_spec
from app.schemas.runtime_house_spec import FieldSource


def make_spec(spec_json: dict):
    """Build a ProjectSpec ORM stub."""
    class Stub:
        pass
    s = Stub()
    s.id = uuid4()
    s.project_id = uuid4()
    s.version = 1
    s.spec_json = spec_json
    return s


class TestUserValuesPreserved:
    def test_user_floors_value_is_used(self):
        spec = make_spec({
            "program": {
                "floor_count": {"value": 2, "source": "user", "confidence": 1.0}
            }
        })
        rs = compile_runtime_house_spec(spec, rooms=[])
        assert rs.floors.value == 2
        assert rs.floors.provenance.source == FieldSource.USER
        assert rs.floors.provenance.is_assumption is False

    def test_user_north_orientation_not_overridden(self):
        spec = make_spec({
            "site": {
                "front_orientation": {"value": "north", "source": "user", "confidence": 1.0}
            }
        })
        rs = compile_runtime_house_spec(spec, rooms=[])
        assert rs.orientation.value == "north"
        assert rs.orientation.provenance.is_assumption is False

    def test_user_land_area_50_sqwah_preserved(self):
        spec = make_spec({
            "site": {
                "land_area_sqw": {"value": 50, "source": "user", "confidence": 1.0}
            }
        })
        rs = compile_runtime_house_spec(spec, rooms=[])
        assert rs.land_area_sqw.value == 50
        assert rs.land_area_sqw.provenance.source == FieldSource.USER


class TestDefaultsAppliedWhenMissing:
    def test_missing_orientation_gets_south_marked_as_assumption(self):
        spec = make_spec({"program": {"floor_count": {"value": 2}}})
        rs = compile_runtime_house_spec(spec, rooms=[])
        assert rs.orientation.value == "south"
        assert rs.orientation.provenance.is_assumption is True
        assert rs.orientation.provenance.source == FieldSource.SYSTEM_DEFAULT
        assert rs.orientation.provenance.standard_ref is not None

    def test_missing_land_area_assumption_lists_field(self):
        spec = make_spec({})
        rs = compile_runtime_house_spec(spec, rooms=[])
        assumptions = rs.assumptions()
        assert any("orientation" in a for a in assumptions)
        assert any("land_area_sqw" in a for a in assumptions)


class TestRoundTrip:
    def test_brief_says_north_and_50_reaches_runtime(self):
        """Canonical workflow: brief stating values → runtime spec has them."""
        spec = make_spec({
            "program": {
                "floor_count": {"value": 2, "source": "user", "confidence": 1.0},
                "bedroom_count": {"value": 3, "source": "user", "confidence": 1.0},
                "bathroom_count": {"value": 2, "source": "user", "confidence": 1.0},
            },
            "site": {
                "land_area_sqw": {"value": 50, "source": "user", "confidence": 1.0},
                "front_orientation": {"value": "north", "source": "user", "confidence": 1.0},
            },
            "budget": {
                "total_thb": {"value": 2500000, "source": "user", "confidence": 1.0},
            },
        })
        rs = compile_runtime_house_spec(spec, rooms=[])

        assert rs.floors.value == 2
        assert rs.bedroom_count.value == 3
        assert rs.bathroom_count.value == 2
        assert rs.land_area_sqw.value == 50
        assert rs.orientation.value == "north"
        assert rs.budget_thb.value == 2500000

        # And none of these are assumptions
        for field_name in ["floors", "bedroom_count", "bathroom_count",
                           "land_area_sqw", "orientation", "budget_thb"]:
            field = getattr(rs, field_name)
            assert field.provenance.is_assumption is False
            assert field.provenance.source == FieldSource.USER
```

### 10.2 New File: `src/backend/tests/services/test_brief_materialization.py`

```python
"""Tests for materialize_brief_to_rooms."""

import pytest
from uuid import uuid4

from app.services.brief_materialization import materialize_brief_to_rooms
from app.models.project_spec import ProjectSpec
from app.models.project import Project
from app.models.room import Room
from app.models.floor import Floor


@pytest.fixture
def project(db_session):
    p = Project(id=uuid4(), name="Test", owner_id=uuid4())
    db_session.add(p)
    db_session.commit()
    return p


@pytest.fixture
def spec_2_floors_3_br(db_session, project):
    s = ProjectSpec(
        id=uuid4(),
        project_id=project.id,
        version=1,
        spec_json={
            "program": {
                "floor_count": {"value": 2, "source": "user"},
                "bedroom_count": {"value": 3, "source": "user"},
            }
        },
    )
    db_session.add(s)
    db_session.commit()
    return s


class TestMaterialization:
    def test_creates_floors(self, db_session, spec_2_floors_3_br):
        floors, rooms = materialize_brief_to_rooms(db_session, spec_2_floors_3_br)
        db_session.commit()

        assert len(floors) == 2
        assert {f.level for f in floors} == {1, 2}
        assert all(f.status == "preliminary" for f in floors)
        assert all(f.source_spec_id == spec_2_floors_3_br.id for f in floors)

    def test_creates_rooms(self, db_session, spec_2_floors_3_br):
        floors, rooms = materialize_brief_to_rooms(db_session, spec_2_floors_3_br)
        db_session.commit()

        assert len(rooms) >= 5  # at least: living, kitchen, 3 bedrooms
        assert all(r.status == "preliminary" for r in rooms)
        assert all(r.source_spec_id == spec_2_floors_3_br.id for r in rooms)

    def test_idempotent(self, db_session, spec_2_floors_3_br):
        floors1, rooms1 = materialize_brief_to_rooms(db_session, spec_2_floors_3_br)
        db_session.commit()
        n_floors_before = db_session.query(Floor).count()
        n_rooms_before = db_session.query(Room).count()

        floors2, rooms2 = materialize_brief_to_rooms(db_session, spec_2_floors_3_br)
        db_session.commit()
        n_floors_after = db_session.query(Floor).count()
        n_rooms_after = db_session.query(Room).count()

        assert n_floors_after == n_floors_before, "Idempotent: no duplicate floors"
        assert n_rooms_after == n_rooms_before, "Idempotent: no duplicate rooms"

    def test_does_not_overwrite_confirmed_rooms(self, db_session, project, spec_2_floors_3_br):
        # First materialization
        floors, rooms = materialize_brief_to_rooms(db_session, spec_2_floors_3_br)
        db_session.commit()

        # Engineer "confirms" one room
        master_br = next((r for r in rooms if r.kind == "bedroom"), None)
        assert master_br is not None
        master_br.status = "confirmed"
        master_br.area_sqm = 25.0  # engineer overrode
        db_session.commit()

        # Re-materialize
        floors2, rooms2 = materialize_brief_to_rooms(db_session, spec_2_floors_3_br)
        db_session.commit()

        # Engineer-confirmed room is preserved
        confirmed = db_session.query(Room).filter_by(id=master_br.id).first()
        assert confirmed.status == "confirmed"
        assert float(confirmed.area_sqm) == 25.0
```

### 10.3 New File: `src/backend/tests/api/test_brief_to_canvas_data_flow.py`

```python
"""Integration test: brief → spec → rooms → canvas → calc.

Asserts the same values reach every stage.
"""

import pytest

from app.models.project import Project


@pytest.fixture
def canonical_brief():
    """The canonical test brief used by Wave 4 golden tests too."""
    return (
        "บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ ที่ดิน 50 ตร.ว. "
        "หันหน้าทิศเหนือ งบ 2.5 ล้าน อยู่ 4 คน จอดรถ 1 คัน"
    )


class TestEndToEndDataFlow:
    def test_north_orientation_reaches_canvas(self, client, user_a, project_of_a, canonical_brief):
        # Submit brief
        res = client.post(
            f"/api/v1/projects/{project_of_a.id}/brief",
            json={"message": canonical_brief},
            headers=auth_header(user_a),
        )
        assert res.status_code == 200
        body = res.json()

        # Brief response captures north
        spec_id = body["spec"]["id"]
        spec_json = body["spec"]["spec_json"]
        assert spec_json["site"]["front_orientation"]["value"] == "north"

        # Materialization happened
        assert body["materialization"]["floors_created"] == 2

        # Canvas returns rooms
        res = client.get(
            f"/api/v1/projects/{project_of_a.id}/canvas",
            headers=auth_header(user_a),
        )
        assert res.status_code == 200
        canvas = res.json()
        assert canvas["state"] == "ok"
        assert len(canvas["floors"]) == 2

        # Create a design run
        res = client.post(
            f"/api/v1/projects/{project_of_a.id}/design-runs",
            json={"spec_id": spec_id},
            headers=auth_header(user_a),
        )
        assert res.status_code == 201
        run = res.json()

        # input_snapshot must show north (not south)
        snapshot = run["input_snapshot"]
        assert snapshot["orientation"]["value"] == "north"
        assert snapshot["orientation"]["provenance"]["source"] == "user"
        assert snapshot["orientation"]["provenance"]["is_assumption"] is False

        # land_area_sqw is 50, not 80
        assert snapshot["land_area_sqw"]["value"] == 50
        assert snapshot["land_area_sqw"]["provenance"]["is_assumption"] is False
```

---

## 11. Acceptance Criteria

### 11.1 Adapter

- [ ] `compile_runtime_house_spec` exists in `src/backend/app/services/runtime_spec.py`
- [ ] All unit tests in `test_runtime_spec.py` pass
- [ ] User-provided "north" survives to runtime spec
- [ ] User-provided "50 sq.wah" survives to runtime spec
- [ ] Missing fields get system defaults with `is_assumption=True`
- [ ] Every default has `standard_ref`

### 11.2 Materialization

- [ ] `materialize_brief_to_rooms` exists in `src/backend/app/services/brief_materialization.py`
- [ ] All unit tests in `test_brief_materialization.py` pass
- [ ] Idempotent (same spec → no dup rows)
- [ ] Engineer-confirmed rooms preserved on re-materialize
- [ ] Brief endpoint calls materialization after spec compile
- [ ] Brief response includes `materialization` summary

### 11.3 design_runs.py

- [ ] No `setdefault` calls injecting orientation/land_area_sqw/etc.
- [ ] `create_design_run` uses `compile_runtime_house_spec`
- [ ] `DesignRun.input_snapshot` contains provenanced fields
- [ ] `DesignRun.assumptions` populated when defaults applied

### 11.4 Calculator

- [ ] `calculator_orchestrator.calculate` accepts `RuntimeHouseSpec` only
- [ ] No `.get()` with fallback in orchestrator
- [ ] Calculator result includes `provenance` field per output

### 11.5 Canvas

- [ ] Canvas returns empty DTO with hint instead of 404 when no floors
- [ ] Each room in DTO has `geometry_source` field
- [ ] Each room has `status` field (preliminary | confirmed)

### 11.6 Schedule

- [ ] Schedule distinguishes `project_ready` from per-room `ready_codes`
- [ ] Exports have `scope` field
- [ ] UI shows project-level readiness once, room-level per room

### 11.7 Migration

- [ ] Migration 018 runs cleanly on test DB
- [ ] Migration 018 downgrade is reversible
- [ ] All new columns indexed on common query paths

### 11.8 Tests Green

- [ ] All Wave 2 tests pass
- [ ] All Phase 11B tests still pass unchanged
- [ ] All Wave 1 tests still pass
- [ ] `test_brief_to_canvas_data_flow.py` end-to-end test passes

---

## 12. Rollback Plan

```
If Wave 2 introduces critical issue:

1. Revert PR
2. Run migration 018 downgrade
3. Redeploy
4. Affected: any project created with new columns reverts to pre-Wave-2 state
   (provenance lost; rooms become non-provenanced again — recoverable)
5. Recovery: re-submit brief → re-materializes with current code

Recovery time: ~1 hour (revert + migration downgrade + redeploy)
```

---

## 13. Common Pitfalls

### 13.1 Forgetting to flush() Before Reading floor_id

```python
# WRONG — floor.id is None
floor = Floor(project_id=..., level=1)
db.add(floor)
room = Room(floor_id=floor.id, ...)  # ⚠ NoneError
db.commit()

# RIGHT
floor = Floor(project_id=..., level=1)
db.add(floor)
db.flush()  # populates floor.id without committing
room = Room(floor_id=floor.id, ...)
db.add(room)
db.commit()
```

### 13.2 Mutating spec_json in Place

```python
# WRONG — modifies the ORM cache
house_spec = spec.spec_json
house_spec["floors"] = 2  # ⚠ pollutes the original

# RIGHT
house_spec = spec.spec_json.copy() if spec.spec_json else {}
# or better: use Pydantic
runtime_spec = compile_runtime_house_spec(spec, rooms)
```

### 13.3 Passing dict to Calculator After Refactor

```python
# WRONG — orchestrator now expects RuntimeHouseSpec
result = calculator_orchestrator.calculate({"floors": 2, ...})  # ⚠ ValidationError

# RIGHT
runtime_spec = compile_runtime_house_spec(spec, rooms)
result = calculator_orchestrator.calculate(runtime_spec)
```

### 13.4 Tests That Mock the Adapter

```python
# WRONG — defeats the purpose
def test_calc():
    fake_spec = Mock()
    fake_spec.floors.value = 2
    result = calculator_orchestrator.calculate(fake_spec)
    # ⚠ doesn't exercise the real adapter

# RIGHT
def test_calc(db_session, project_with_spec):
    spec = project_with_spec.specs[0]
    rooms = db_session.query(Room).filter_by(project_id=project.id).all()
    runtime_spec = compile_runtime_house_spec(spec, rooms)
    result = calculator_orchestrator.calculate(runtime_spec)
```

### 13.5 Backfilling Status as 'confirmed'

```python
# WRONG — pretends pre-existing rooms were engineer-reviewed
op.execute("UPDATE rooms SET status='confirmed' WHERE status IS NULL")

# RIGHT — server_default='preliminary' on schema; no UPDATE needed
# Pre-existing rooms are legitimately preliminary until engineer reviews
```

### 13.6 Materialization on Every Brief Turn

```python
# WRONG — materializes even on incomplete spec, creates rooms with bad data
async def submit_brief(...):
    spec = compile_spec(...)
    materialize_brief_to_rooms(db, spec)  # ⚠ even when spec is incomplete

# RIGHT — gate on sufficiency
if brief_service.is_spec_sufficient_for_materialization(spec):
    materialize_brief_to_rooms(db, spec, source_mapping_run_id=mapping_run.id)
```

---

## End of Wave 2

When Wave 2 PR merges:

```
1. Update Master Plan §9 — check off Wave 2 items
2. Update this doc: "Status: COMPLETE"
3. Notify นายท่าน
4. Hand off to Wave 4 (Semantic Tests) — they need this wave's data flow
5. Confirm Wave 3 is on track if running in parallel
```

Good luck. This wave fixes the trust contract between Brief and Documents.
