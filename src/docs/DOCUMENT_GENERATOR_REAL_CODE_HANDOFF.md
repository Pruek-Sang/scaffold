# SCAFFOLD Document Generator Real-Code Handoff

> Date: 2026-05-22  
> Scope: Phase 23.5 document-format handoff from the current codebase  
> Audience: external document-format designer, Cipher implementer, reviewer  
> Rule: design from the real data contract. Do not invent DB fields or claim a
> document is production-ready when the source data is not present.

## 1. Why This Handoff Exists

SCAFFOLD currently has a working export pipeline, but many generated documents
are only schematic or basic tabular outputs. The next worker should design the
target document formats from real code evidence so Cipher can implement against
the current database, calculation outputs, and export API without guessing.

This handoff answers:

- what document generators exist now,
- how the Brief UI becomes DB rows and calculation results,
- what each generator receives in `GeneratorInput`,
- what can be derived automatically,
- what must be marked `NEEDS_DATA` or `@future`,
- what prompt to send to the external model that will create document layouts.

## 2. Non-Negotiable Implementation Rules

1. Do not weaken tests to pass.
2. Do not use mock data for live acceptance proof.
3. Do not add fake fields to `GeneratorInput` just to satisfy a layout.
4. Do not ask the user for derived values such as AC count, breaker size, or
   pump load when the calculator can derive them from rooms and assumptions.
5. Do not pretend voltage drop, conduit sizing, door/window wall placement, roof
   framing, or foundation layout are current if the DB/model does not contain
   the required source data.
6. Every generated document must carry lineage:
   `project_id`, `design_run_id`, `export_id`, document code, and source spec.
7. Every claimed PASS must be backed by parseable artifact evidence, not only by
   CI/CD status or magic-byte checks.

## 3. Current Document Registry

Real source: `src/backend/app/services/exports.py`.

The registry currently exposes 16 document codes:

| Code | Format | Generator | Current source data |
|---|---:|---|---|
| `FLR-PLAN-PDF` | PDF | `FloorPlanPDFGenerator` | `rooms`, `architecture`, `spec_json` |
| `FLR-PLAN-DXF` | DXF | `DXFGenerator` | `rooms`, `architecture`, drawing conventions |
| `BOQ-ARCH` | XLSX | `generate_arch_boq` | `boq_items`, `architecture` |
| `BOQ-ELEC` | XLSX | `generate_elec_boq` | `boq_items`, `electrical`, `solar` |
| `BOQ-SAN` | XLSX | `generate_san_boq` | `boq_items`, `sanitary` |
| `BOQ-CONC` | XLSX | `generate_concrete_boq` | `boq_items`, `civil` |
| `BOQ-DW` | XLSX | `generate_door_window_boq` | `boq_items`; wall placement is not present |
| `LOAD-SCHEDULE` | XLSX | `ScheduleGenerator("LOAD-SCHEDULE")` | `electrical.circuits` |
| `FIXTURE-SCHEDULE` | XLSX | `ScheduleGenerator("FIXTURE-SCHEDULE")` | `sanitary.wsfu`, fallback from bathroom rooms |
| `REBAR-SCHEDULE` | XLSX | `ScheduleGenerator("REBAR-SCHEDULE")` | `civil.footing`, simplified derived rebar |
| `OWNER-SUMMARY` | PDF | `OwnerSummaryGenerator` | all calc results + BOQ summary |
| `STR-CALC` | PDF | `StructuralCalcGenerator` | `civil`, `architecture` |
| `PUMP-CALC` | PDF | `PumpCalcGenerator` | `sanitary`, `rooms` |
| `SLD` | PDF | `SLDGenerator` | `electrical.circuits`, `solar`, `spec_json.ev` |
| `PIPE-LAYOUT` | PDF | `PipeLayoutGenerator` | `sanitary`, schematic only |
| `AUTOLISP` | LSP | `AutoLISPGenerator` | `rooms` |

DoD v1.1 / catalog target is 22 documents. The missing or partial items are:

| Required ID | Name | Current status |
|---|---|---|
| A2 | Elevations | missing generator |
| A3 | Door Schedule | partial only via `BOQ-DW`; no dedicated schedule |
| A4 | Window Schedule | partial only via `BOQ-DW`; no dedicated schedule |
| A6 | Building Sections | missing generator |
| A7 | Roof Plan | missing generator |
| E3 | Lighting RCP | missing generator and fixture placement data |
| E4 | Receptacle Plan | missing generator and outlet placement data |
| C3 | Load Combinations | partial calculation in `civil`; no dedicated document |
| C4 | Foundation Plan | missing geometry/grid/soil layout source data |
| X2 | Validation Report | missing generator |
| X3 | Site Plan | missing generator and site boundary context is partial |

## 4. End-To-End Data Flow

```mermaid
flowchart TD
    A["Frontend Brief UI"] --> B["POST /api/v1/brief/projects/{project_id}/turns"]
    B --> C["NlpPipeline: regex, Thai preprocess, optional Gemini fallback"]
    C --> D["BriefMappingRun.mapping_json"]
    D --> E["SpecCompiler.compile()"]
    E --> F["ProjectSpec.spec_json"]
    F --> G["materialize_brief_to_rooms()"]
    G --> H["bim.floors + bim.rooms"]
    F --> I["create_design_run / execute_design_run"]
    H --> I
    I --> J["RuntimeHouseSpec.to_calculator_payload()"]
    J --> K["calculate_house()"]
    K --> L["bim.calc_results + bim.boq_items"]
    L --> M["ExportService._build_generator_input()"]
    H --> M
    M --> N["Document generator"]
    N --> O["bim.exports.content + metadata"]
    O --> P["GET /api/v1/exports/{export_id}/download"]
    O --> Q["GET /api/v1/projects/{project_id}/packages/{audience}.zip"]
```

## 5. Brief Input And Prompt Reality

Frontend payload type:

```ts
// src/frontend/src/services/scaffoldApi.ts
export type BriefInputPayload = {
  type: "text" | "json" | "form" | "file_upload";
  content: string;
  explicit_tier?: "brief" | "detailed" | "structured" | null;
};

export async function submitBriefTurn(projectId: string, payload: {
  conversation_id?: string | null;
  input: BriefInputPayload;
}): Promise<BriefTurnResponse> {
  return apiRequest<BriefTurnResponse>(`/brief/projects/${projectId}/turns`, {
    body: payload,
    method: "POST",
  });
}
```

Backend endpoint:

```py
# src/backend/app/api/brief.py
@router.post("/projects/{project_id}/turns", response_model=BriefTurnResponse, status_code=201)
async def create_brief_turn(...):
    result = await pipeline.process(
        payload.input.content,
        explicit_tier=payload.input.explicit_tier,
        input_type=payload.input.type,
    )
```

Important: the first mapping layer intentionally does not call an LLM.

```py
# src/ai/rag/brief_contract.py
"""Rule-based brief parsing and controlled-catalog mapping.

This layer intentionally does not call an LLM. It gives the backend a stable,
testable contract before RAG or future LLM enrichment runs.
"""
```

The actual NLP pipeline has three tiers:

1. Tier 1: deterministic regex mapping via `map_brief_text()`.
2. Tier 2: Thai preprocessing and enhanced extraction.
3. Tier 3: optional Gemini fallback only when unresolved critical site fields
   remain and Gemini is enabled/configured.

Design implication:

- The external layout model must not assume a full LLM-generated building model.
- It should consume `GeneratorInput`, `calc_results`, and `spec_json` as the
  source contract.
- If a layout needs data that is not in those structures, mark the field
  `NEEDS_DATA` with an unblock condition.

## 6. DB Loading Contract

Export generation loads data in one service path:

```py
# src/backend/app/services/exports.py
async def _load_generation_data(
    self,
    db: AsyncSession,
    design_run_id: uuid.UUID,
) -> tuple[DesignRun, Any, Sequence[Any], Sequence[CalcResult], Sequence[BOQItem]]:
    design_run = await db.execute(select(DesignRun).where(DesignRun.id == design_run_id))
    project = await db.execute(select(Project).where(Project.id == design_run.project_id))

    rooms = await db.execute(
        select(Room)
        .where(Room.project_id == design_run.project_id)
        .order_by(Room.sort_order)
    )

    floors = await db.execute(
        select(Floor)
        .where(Floor.project_id == design_run.project_id)
        .order_by(Floor.floor_number)
    )

    calc_results = await get_calc_results_for_run(db, design_run_id)
    boq_items = await db.execute(
        select(BOQItem)
        .where(BOQItem.design_run_id == design_run_id)
        .options(selectinload(BOQItem.quantity_traces))
        .order_by(BOQItem.discipline, BOQItem.created_at)
    )
```

Main DB entities used by exports:

| Model | Table | Fields used by generator path |
|---|---|---|
| `Project` | `bim.projects` | `id`, `name`, `code` |
| `ProjectSpec` | `bim.project_specs` | `spec_json`, `version`, `lod_level` |
| `Floor` | `bim.floors` | `id`, `floor_number`, `name`, `area_sqm` |
| `Room` | `bim.rooms` | `id`, `floor_id`, `project_id`, `room_type`, `area_sqm`, `width_m`, `length_m`, `sort_order` |
| `DesignRun` | `bim.design_runs` | `id`, `project_id`, `spec_id`, `input_snapshot`, `assumptions` |
| `CalcResult` | `bim.calc_results` | `discipline`, `output_data`, `input_data` |
| `BOQItem` | `bim.boq_items` | `discipline`, `section`, `description`, `quantity`, `unit`, prices |
| `Export` | `bim.exports` | `id`, `project_id`, `design_run_id`, `format`, `content`, `metadata` |

Known DB limitation:

- `RoomElement` currently stores element type/catalog/quantity style data, not
  wall-face placement for doors/windows/outlets.
- Therefore door/window blocks, lighting RCP, receptacle plan, true wall-face
  sections, and foundation layout must not be claimed as current unless the
  model is extended.

## 7. GeneratorInput Contract

Every generator receives this dataclass:

```py
# src/backend/app/services/generators/base.py
@dataclass
class GeneratorInput:
    project_id: uuid.UUID
    project_name: str
    project_code: str
    design_run_id: uuid.UUID
    spec_version: int
    export_id: uuid.UUID | None = None
    rooms: list[dict[str, Any]] = field(default_factory=list)
    calc_results: dict[str, Any] = field(default_factory=dict)
    boq_items: list[dict[str, Any]] = field(default_factory=list)
    has_solar: bool = False
    has_ev: bool = False
    spec_json: dict[str, Any] = field(default_factory=dict)
```

The mapper from DB to `GeneratorInput` is:

```py
# src/backend/app/services/exports.py
calc_results_dict: dict[str, Any] = {}
for cr in calc_results:
    calc_results_dict[cr.discipline] = cr.output_data

rooms_list = [
    {
        "id": r.id,
        "name": r.name,
        "type": r.room_type,
        "room_type": r.room_type,
        "width_m": float(r.width_m) if r.width_m else 3.0,
        "length_m": float(r.length_m) if r.length_m else 4.0,
        "area_m2": float(r.area_sqm) if r.area_sqm else width * length,
        "floor_id": r.floor_id,
        "floor_name": getattr(r, "_floor_name", "") or f"Floor {floor_number}",
        "floor_number": int(getattr(r, "_floor_number", 1) or 1),
    }
    for r in rooms
]
```

Format designers must use only these fields unless they explicitly request a
product-data change.

## 8. Calculation Pipeline

Real source: `src/backend/app/services/design_runs.py` and
`src/backend/app/services/calculators/orchestrator.py`.

Execution flow:

1. Load `Project`, latest `ProjectSpec`, and project `Room` rows.
2. `compile_runtime_house_spec(spec, rooms)` converts `ProjectSpec.spec_json`
   into a runtime model with provenance.
3. `runtime_spec.to_calculator_payload()` produces a plain dict.
4. `calculate_house(house_spec)` runs calculators.
5. Persist `CalcResult` rows per discipline and generated `BOQItem` rows.
6. Export generators read those persisted outputs.

Calculator pass order:

| Pass | Disciplines | Why |
|---|---|---|
| 1 | architecture, sanitary, solar, HVAC, earthing, RCD | independent base calculations |
| 2 | electrical, civil, BOQ | reads outputs from pass 1 |

Key current calculation outputs:

| Discipline | Output keys used by documents |
|---|---|
| `architecture` | `rooms`, `total_nua_m2`, `gfa_m2`, `circulation_m2`, `usable_m2`, `floor_count` |
| `electrical` | `circuits`, `total_connected_w`, `total_demand_w`, `demand_factor`, `main_breaker_a`, `main_current_a`, `spare_capacity_pct` |
| `sanitary` | `daily_demand_l`, `tank`, `wsfu`, `dfu_total`, `septic`, `fixture_count`, `pump_power_w` |
| `civil` | `slab_dead_load_kn_m2`, `room_live_loads`, `total_live_load_kn`, `floor_load_combination_kn`, `footing`, `water_tank_load`, `solar_roof_load` |
| `solar` | `pv_kw`, `panel_count`, `roof_area`, `inverter`, `string_voc`, `mppt`, `daily_kwh` |
| `hvac` | `ac_rooms`, `total_btu`, `outdoor_unit_weight_kg` |

### Electrical Load Schedule Derivation

The user should not be asked how many AC units exist or what breaker size to use
when rooms exist. Current code derives AC circuits from `hvac.ac_rooms`, and the
electrical calculator sizes wire and breaker:

```py
# src/backend/app/services/calculators/orchestrator.py
for ac in ac_rooms:
    name = ac.get("room_name", "AC")
    circuit_load = ac.get("circuit_load", {})
    power = circuit_load.get("power_w", 0.0)
    i = circuit_load.get("current_a", 0.0)
    wire_size, ampacity = select_wire_size(i)
    mcb, util = select_breaker(i)
    circuits.append({
        "name": f"AC {name}",
        "type": "air_conditioner",
        "power_w": round(power, 0),
        "current_a": round(i, 2),
        "wire_mm2": wire_size,
        "ampacity_a": ampacity,
        "mcb_a": mcb,
        "utilization_pct": round(util, 1),
    })
```

Current `LOAD-SCHEDULE` writes only:

```py
headers = [
    "Circuit", "Description", "Type", "Power (W)",
    "Current (A)", "Wire (mm2)", "MCB (A)", "Util (%)",
]
```

Target table like the user's reference image needs additional current or
derived fields:

| Desired field | Current source | Status |
|---|---|---|
| `CKT. NO.` | index over `electrical.circuits` | current |
| `DESCRIPTION` | `circuit.name` | current |
| `NO POLE` | not in circuit output | `NEEDS_CALC` or default rule |
| `CB AT` | `circuit.mcb_a` | current |
| `CB TYPE` | not in circuit output | `NEEDS_CALC` or default `MCB` with rationale |
| `IC >=` | not in circuit output | `NEEDS_CALC` |
| `WIRE SIZE` | `circuit.wire_mm2`; ground wire not modeled | partial |
| `WIRE TYPE` | not in circuit output | `NEEDS_CALC` or standard default |
| `CONDUIT SIZE/TYPE` | not in circuit output | `NEEDS_CALC` |
| `CONNECTED LOAD IN VA` | `circuit.power_w` approximate for PF=1; true VA not persisted per circuit | partial |
| category subtotals | derive from `circuit.type` | current |
| demand load | `electrical.total_demand_w` | current |
| feeder cable | not in output | `NEEDS_CALC` |

Voltage drop is not currently calculated in the export data contract. If a
format requires VD, Cipher must implement product logic first or the document
must show `NEEDS_EVIDENCE/NEEDS_CALC`, not fake a number.

## 9. API Contract For Documents

Document generation endpoints:

```text
POST /api/v1/design-runs/{design_run_id}/exports
POST /api/v1/design-runs/{design_run_id}/exports/{doc_code}
GET  /api/v1/design-runs/{design_run_id}/exports
GET  /api/v1/exports/{export_id}/download
GET  /api/v1/projects/{project_id}/packages/{audience}.zip
```

Single export generation:

```py
# src/backend/app/services/exports.py
export_id = uuid.uuid4()
generator_input = replace(generator_input, export_id=export_id)
gen_result = await gen.generate(generator_input)

export = Export(
    id=export_id,
    project_id=design_run.project_id,
    design_run_id=design_run.id,
    format=gen_result.file_format,
    file_path=f"exports/{design_run_id}/{doc_code}.{gen_result.file_format}",
    file_size_bytes=gen_result.file_size_bytes,
    content=gen_result.content,
    export_metadata={
        "document_code": doc_code,
        "document_name": gen_result.document_name,
        **gen_result.metadata,
    },
)
```

Implementation requirement:

- Every generator should include `export_id` in metadata/audit text when present.
- Package proof must parse `owner.zip`, `engineer.zip`, and `contractor.zip`.
- Review packet must fail if it claims a file that is absent from `bim.exports`
  or package manifests.

## 10. Current Generator Gaps By Document

| Code | Current output | Format target for external model | Main gap |
|---|---|---|---|
| `FLR-PLAN-PDF` | A3-ish CAD sheet after Phase 23.5 geometry work | residential architectural floor plan A3 sheet | needs visual acceptance target and wall/opening semantics |
| `FLR-PLAN-DXF` | DXF with convention layers | AutoCAD architectural floor plan layers | must keep layer/entity tests strict |
| `BOQ-ARCH` | generic BOQ XLSX | architectural BOQ with grouped trade sections | needs Thai readable labels and trace columns |
| `BOQ-ELEC` | generic BOQ XLSX | electrical BOQ | needs equipment/material mapping deeper than circuit count |
| `BOQ-SAN` | generic BOQ XLSX | plumbing/sanitary BOQ | needs pipe/fixture material catalog detail |
| `BOQ-CONC` | generic BOQ XLSX | concrete/structural BOQ | current civil quantities are simplified |
| `BOQ-DW` | generic/partial BOQ | door and window schedule | no wall placement/opening dimensions contract |
| `LOAD-SCHEDULE` | 8-column circuit schedule | panel schedule like user reference | missing pole, IC, conduit, feeder, VA category detail |
| `FIXTURE-SCHEDULE` | fixtures from sanitary or room fallback | sanitary fixture schedule | no fixture model per room yet |
| `REBAR-SCHEDULE` | simplified rebar from footing area | rebar bending schedule | no structural element geometry |
| `OWNER-SUMMARY` | summary report | owner construction summary | should separate assumptions, warnings, costs, lineage |
| `STR-CALC` | calculation report | structural calculation report | no licensed-engineer design values or full load path |
| `PUMP-CALC` | pump/tank report | water pump and tank sizing | pump head is assumed if not provided |
| `SLD` | text diagram + equipment table | single line diagram similar to user reference | not a true diagram layout yet |
| `PIPE-LAYOUT` | schematic plumbing layout | plumbing pipe layout plan | no routed pipe geometry |
| `AUTOLISP` | room drawing commands | AutoCAD script | inherits room box simplification |

## 11. Missing Document Data Contracts

Do not implement these as fake current documents:

| Required doc | Minimum source data needed |
|---|---|
| A2 Elevations | building massing, openings by wall face, roof pitch, levels |
| A3 Door Schedule | door instances with width/height/type/material/fire rating/location |
| A4 Window Schedule | window instances with width/height/type/sill/head/location |
| A6 Building Sections | wall/roof/floor assemblies, levels, section cut line |
| A7 Roof Plan | roof type, pitch, ridge/valley geometry, drainage |
| E3 Lighting RCP | room ceiling grid, lighting fixture instances and switching |
| E4 Receptacle Plan | outlet/switch/device instances with wall placement |
| C3 Load Combinations | dedicated load-combination document source and cases |
| C4 Foundation Plan | column grid, footing/pile locations, soil/foundation type |
| X2 Validation Report | validation engine output and severity taxonomy |
| X3 Site Plan | boundary, road, setback envelope, north, adjacent context |

The external model may design these layouts, but must mark the missing data as
`NEEDS_DATA` and specify the exact unblock condition.

## 12. Prompt To Send To The External Format Model

Use this prompt when asking another model to create document-format targets.
Attach this handoff and any visual reference images.

```text
TASK: Create SCAFFOLD document layout specifications from the real code
contract. Do not write implementation code.

READ FIRST:
- src/docs/DOCUMENT_GENERATOR_REAL_CODE_HANDOFF.md
- src/docs/reference/SCAFFOLD_DOCUMENT_LAYOUT_SPECIFICATION.md
- src/docs/reference/SCAFFOLD_DOCUMENT_CATALOG_ADDENDUM_v2.md
- src/docs/reference/SCAFFOLD_BIM_CONVENTION_ADDENDUM_v1.1.md
- src/docs/reference/SCAFFOLD_DEFINITION_OF_DONE_v1.1.md

OBJECTIVE:
For each SCAFFOLD document, produce a format spec that Cipher can implement
against the current GeneratorInput contract:
- rooms
- calc_results
- boq_items
- spec_json
- project_id/design_run_id/export_id

STRICT RULES:
- Do not invent DB fields.
- Do not ask the homeowner for values that the calculators can derive
  from rooms/spec assumptions, such as AC units, breaker sizes, load currents,
  wire sizes, tank sizing, or pump load.
- If the layout needs data not present in GeneratorInput or calc_results,
  mark it NEEDS_DATA with exact source-field proposal and unblock condition.
- Do not mark unsupported behavior as PASS.
- Do not create generic pretty tables. Each spec must state parseable
  assertions for PDF/XLSX/DXF/ZIP tests.

FOR EACH DOCUMENT RETURN:
1. document code and target audience
2. visual reference summary
3. required source fields from GeneratorInput
4. derived fields and formulas
5. fields currently missing from product data
6. layout blocks and page/sheet constraints
7. artifact-backed test assertions
8. negative controls
9. implementation priority: current / current-with-product-fix / future

SPECIAL TARGETS:
- LOAD-SCHEDULE must resemble an electrical panel schedule, not only a generic
  circuit table. It must include CKT NO, description, pole count, CB AT/type/IC,
  wire size/type, conduit size/type, connected load, category subtotals,
  feeder cable, connected load total, and demand load. Mark unavailable fields
  NEEDS_CALC rather than faking them.
- SLD must resemble a black-and-white single-line diagram, not prose. It must
  show source, meter, main breaker, RCD, branch circuits, labels, main load
  summary, and download/test assertions.
- Missing A2/A3/A4/A6/A7/E3/E4/C3/C4/X2/X3 must be designed as target specs
  with NEEDS_DATA rows unless current code truly supports them.
```

## 13. Prompt For Cipher Implementation After Layout Specs

```text
TASK: Implement document-generator hardening from the external layout specs.
Do not stop at planning.

READ FIRST:
- AGENTS.md
- src/docs/DOCUMENT_GENERATOR_REAL_CODE_HANDOFF.md
- the external document layout specs
- src/backend/app/services/exports.py
- src/backend/app/services/generators/base.py
- src/backend/app/services/generators/
- src/backend/app/services/calculators/
- src/backend/tests/semantic/

IMPLEMENTATION RULES:
- Keep the export API response shape stable unless a migration is explicitly
  required.
- Use GeneratorInput as the contract. If a layout requires missing product data,
  either implement the product source honestly or keep that portion @future.
- Do not create fake load schedule values. Implement calculation fields first
  when required: pole count, IC, conduit, feeder, connected VA, voltage drop.
- Do not create fake door/window/opening placement.
- Keep Thai text UTF-8 readable. Add mojibake guards.
- Preserve lineage: project_id, design_run_id, export_id, document_code.
- Add parse-based tests for PDF/XLSX/DXF/ZIP. Magic bytes are not enough.

VERIFY:
py -3 -m compileall src/backend/app/services/generators src/backend/app/services/exports.py
py -3 -m pytest src/backend/tests/generators src/backend/tests/semantic -m current -q
py -3 -m pytest scratch/test_live_file_open_artifacts.py -q

DELIVER:
- files changed
- tests added
- commands run and results
- post-test evidence directory
- PASS/FAIL/NEEDS_EVIDENCE rows
```

## 14. Suggested Implementation Order

1. Lock the current data contract with tests:
   - generator registry has exactly expected current documents,
   - every export carries lineage,
   - every current doc has parseable content evidence.
2. Fix Thai mojibake at source before polishing layouts.
3. Harden `LOAD-SCHEDULE` because it has clear reference expectations and most
   required values can be derived from electrical/HVAC/sanitary outputs.
4. Convert `SLD` from prose to a diagram-first PDF using existing
   `electrical.circuits`.
5. Improve BOQ schedules with trace columns and grouped sections.
6. Keep missing A/E/C/X documents as `@future` until source data exists.
7. Only after current docs are parseably correct, add new generators for missing
   documents.

## 15. Evidence Tests Required

Current documents should have tests like:

| Artifact | Required proof |
|---|---|
| PDF | extract text, page count, page size, title block, audit tag, no mojibake |
| XLSX | open workbook, assert sheet names, headers, formulas/totals, source rows |
| DXF | parse entities/layers, assert convention layers and title/audit metadata |
| ZIP | open zip, parse manifest, assert expected files, SHA-256, audience folders |
| Live E2E | Brief to Canvas to Documents to download, no mocks, screenshots/HAR |

Negative controls:

- fake citation source must fail,
- missing ZIP export must fail,
- wrong-user download must fail,
- missing `export_id` lineage must fail,
- corrupt PDF/XLSX/DXF/ZIP must fail,
- mojibake sample must fail.

## 16. Open Product Decisions

These decisions are not layout-only and should be made before claiming full DoD
compliance:

1. Should electrical documents use Thai MEA/PEA conventions or a mixed
   IEC/NEC-style output? Current code mixes references.
2. Should voltage drop be calculated per branch route? Current model has no
   route length per circuit.
3. Should HVAC generate one AC per non-bathroom room by default, or should some
   room types remain natural ventilation unless specified?
4. Should door/window schedules be driven by a new `Opening` model rather than
   `RoomElement` quantity-only records?
5. Should site plan and setbacks be generated from real boundary geometry or a
   simple rectangular lot assumption?

Until these are answered and backed by code, the document should say
`NEEDS_DATA` or `PRELIMINARY`, not `PASS`.

