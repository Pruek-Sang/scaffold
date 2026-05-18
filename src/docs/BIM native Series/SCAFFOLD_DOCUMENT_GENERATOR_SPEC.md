# SCAFFOLD Document Generator Specification

> **File:** `SCAFFOLD_DOCUMENT_GENERATOR_SPEC.md`
> **Purpose:** Backend architecture for generating PDFs, XLSX, DXF, and LSP documents from BIM model
> **Companion to:** `SCAFFOLD_BIM_NATIVE_DOCUMENT_CATALOG.md` (what to produce) + `SCAFFOLD_CALCULATION_ENGINE_SPEC.md` (calc dependency)
> **Audience:** Backend engineers implementing render pipelines
> **Version:** 1.0 (2026-05)

---

## Table of Contents

```
0. How to Read
1. Generator Philosophy (5 principles)
2. Responsibilities & Boundaries
3. Architecture Overview
4. Intermediate Representation (IR)
5. Pipeline Stages
6. PDF Generation (Pandoc + LaTeX)
7. XLSX Generation (openpyxl)
8. DXF Generation (ezdxf)
9. LSP Generation (Jinja2)
10. Template System
11. Asset Management (fonts, images, blocks)
12. Worker Architecture
13. Queue & Scheduling
14. Caching & Idempotency
15. Error Handling
16. Performance & Scale
17. API Contract
18. Testing Strategy
19. Versioning
```

---

## 0. How to Read

The document generator takes a BIM model and produces 17 different document types. Each follows a 4-stage pipeline:

```
Model → IR → Template → Render → File
```

Reading paths:
- Implementing a new document type: Sections 4, 5, 10
- Understanding the pipeline: Sections 1-3, 5
- Operating the service: Sections 12-16
- Format-specific work: Sections 6 (PDF), 7 (XLSX), 8 (DXF), 9 (LSP)

---

## 1. Generator Philosophy

### 1.1 Five Principles

#### Principle 1: Documents are views, never authored

The generator is a **view layer**. It reads the model and produces a representation. It never:

- Modifies the model
- Has its own state of "what the document should be"
- Allows direct PDF/XLSX editing (those are read-only)

#### Principle 2: One IR, many outputs

```
BIM Model
     │
     ▼
[Data Extractor] → IR (typed, language-neutral)
     │
     ├─ PDF renderer  (via Pandoc/LaTeX)
     ├─ XLSX renderer (via openpyxl)
     ├─ DXF renderer  (via ezdxf)
     ├─ LSP renderer  (via Jinja2)
     └─ HTML renderer (preview only)
```

The IR is the contract. Renderers are interchangeable.

#### Principle 3: Templates are versioned content

Templates are not code — they're content. They:

- Live in their own repository / directory
- Are version-controlled separately
- Can be hot-reloaded without service restart
- Are tested independently

#### Principle 4: Idempotent generation

Given the same model + same template version, regeneration produces byte-identical output (modulo timestamps).

```
generate(model_v3_r9, template_v1.2) → file_hash_X
generate(model_v3_r9, template_v1.2) → file_hash_X (identical, unless time changed)
```

This enables caching, audit, and reproducibility.

#### Principle 5: Audit-tagged everywhere

Every generated file embeds:

- Audit tag: `SCAFFOLD-RUN:proj:v:run`
- Engine version: `gen-1.0.5`
- Template version: per document
- Generation timestamp

Embedded in:
- PDF metadata (XMP)
- XLSX hidden sheet `metadata`
- DXF block attribute
- LSP file header comment

---

## 2. Responsibilities & Boundaries

### 2.1 In Scope

```
✓ Read BIM model from DB
✓ Run calculations via Calc Engine
✓ Run validations via Validation Engine
✓ Construct intermediate representation
✓ Render to PDF / XLSX / DXF / LSP
✓ Manage template versions
✓ Cache generated files
✓ Worker queue management
✓ Asset (font, image) management
✓ Audit trail
✓ Output file delivery (to S3)
```

### 2.2 Out of Scope

```
✗ Model storage → BIM service
✗ Calculations → Calc engine
✗ Validation → Validation engine
✗ File storage → S3
✗ Document discovery / metadata → Document service
✗ Distribution to users → API gateway
```

### 2.3 Topology

```
┌────────────────────┐
│  Document Service  │  (manages doc records, status, etc.)
└──────────┬─────────┘
           │ trigger generation
           ▼
┌──────────────────────────────────────────┐
│                                          │
│         DOCUMENT GENERATOR               │
│                                          │
│   ┌───────────────────────────────────┐ │
│   │  API Layer (HTTP / gRPC / queue)  │ │
│   └────────────────┬──────────────────┘ │
│                    │                     │
│   ┌────────────────▼──────────────────┐ │
│   │  Job Scheduler + Worker Pool      │ │
│   └────────────────┬──────────────────┘ │
│                    │                     │
│   ┌────────────────▼──────────────────┐ │
│   │  Data Extractor (Model → IR)      │ │
│   └────────────────┬──────────────────┘ │
│                    │                     │
│   ┌────────────────▼──────────────────┐ │
│   │  Renderer per output type         │ │
│   │   ├─ PDF (Pandoc+LaTeX)           │ │
│   │   ├─ XLSX (openpyxl)              │ │
│   │   ├─ DXF (ezdxf)                  │ │
│   │   └─ LSP (Jinja2)                 │ │
│   └────────────────┬──────────────────┘ │
│                    │                     │
│   ┌────────────────▼──────────────────┐ │
│   │  Asset Manager + Cache            │ │
│   └────────────────┬──────────────────┘ │
│                    │                     │
│   ┌────────────────▼──────────────────┐ │
│   │  S3 Uploader + Audit Logger       │ │
│   └───────────────────────────────────┘ │
└──────────────────────────────────────────┘
            │              │
            ▼              ▼
       Calc Engine   Validation Engine
```

---

## 3. Architecture Overview

### 3.1 Module Structure

```
document_generator/
├── api/
│   ├── endpoints.py
│   ├── job_api.py
│   └── schemas.py
│
├── core/
│   ├── coordinator.py        # orchestrates generation
│   ├── ir.py                 # IR types
│   ├── extractor.py          # Model → IR
│   ├── audit_tagger.py       # embed audit tags
│   └── result.py             # GenerationResult type
│
├── renderers/
│   ├── base.py               # abstract renderer
│   ├── pdf/
│   │   ├── pandoc_renderer.py
│   │   ├── latex_renderer.py
│   │   ├── tectonic_runner.py
│   │   └── pdf_metadata.py
│   ├── xlsx/
│   │   ├── openpyxl_renderer.py
│   │   ├── formula_handler.py
│   │   └── styling.py
│   ├── dxf/
│   │   ├── ezdxf_renderer.py
│   │   ├── block_library.py
│   │   ├── layer_manager.py
│   │   ├── xdata_writer.py
│   │   └── (see CAD spec for details)
│   ├── lsp/
│   │   ├── jinja_renderer.py
│   │   └── lsp_helpers.py
│   └── html/                 # preview only
│       └── html_renderer.py
│
├── documents/
│   ├── architecture/
│   │   ├── floor_plans.py    # A1 generator
│   │   ├── door_schedule.py  # A3
│   │   └── ...
│   ├── electrical/
│   ├── sanitary/
│   ├── civil/
│   ├── cross/
│   └── packages/             # ZIP packagers
│
├── templates/                # versioned templates
│   ├── pdf/
│   │   ├── floor_plan/
│   │   │   ├── v1.0/
│   │   │   │   ├── main.tex.j2
│   │   │   │   ├── header.tex
│   │   │   │   └── styles.tex
│   │   │   └── v1.1/
│   │   └── sld/
│   ├── xlsx/
│   ├── dxf_blocks/
│   └── lsp/
│
├── assets/
│   ├── fonts/                # Sarabun, JetBrains Mono, etc.
│   ├── images/               # logos, scale bars, etc.
│   └── block_libraries/      # DXF block .dwg files
│
├── workers/
│   ├── scheduler.py
│   ├── job_runner.py
│   ├── worker_pool.py
│   └── progress_tracker.py
│
├── cache/
│   ├── result_cache.py
│   ├── asset_cache.py
│   └── invalidation.py
│
├── delivery/
│   ├── s3_uploader.py
│   ├── url_signer.py
│   └── notification.py
│
└── observability/
    ├── metrics.py
    └── tracing.py
```

### 3.2 Generation Lifecycle

```
1. Document service triggers: generate(project_id, doc_type)
   ↓
2. Coordinator: create generation job
   - Assign job_id
   - Compute audit tag
   - Push to queue
   ↓
3. Worker picks up job
   ↓
4. Data Extractor: load model
   - Read BIM model from DB
   - Resolve all object references
   - Build typed snapshot
   ↓
5. Calculation Engine calls (as needed)
   - For each calculated property in IR
   ↓
6. Validation Engine call (if doc includes validation status)
   ↓
7. IR builder: construct intermediate representation
   ↓
8. Template selector: pick template version + variant
   ↓
9. Renderer: produce output file
   ↓
10. Audit tagger: embed audit metadata
    ↓
11. S3 uploader: upload to bucket
    ↓
12. Audit logger: write generation event
    ↓
13. Notify: document service receives "generated" event
    ↓
14. Document service updates DB record (status=live)
    ↓
15. WebSocket broadcasts to frontend
```

---

## 4. Intermediate Representation (IR)

### 4.1 Why an IR?

```
Without IR:
   Model → format-specific renderer (5 paths to maintain)

With IR:
   Model → IR → 5 different renderers
                ↑
                One contract; renderers are interchangeable.
```

### 4.2 IR Schema

The IR is a typed Python / Pydantic structure:

```python
@dataclass
class DocumentIR:
    """Intermediate representation for any document."""
    
    # Identification
    document_type: str  # "floor_plans", "sld", etc.
    document_version: str  # template version
    audit_tag: str  # SCAFFOLD-RUN:...
    
    # Header info
    project: ProjectHeader
    discipline: str
    confidence_band: str  # "preliminary", "for_review", etc.
    
    # Content (varies by document type)
    sections: List[Section]
    
    # Metadata for renderer
    page_size: str  # "A3", "A4", etc.
    orientation: str  # "landscape", "portrait"
    
    # Engineering signoff
    engineer_signoff: Optional[EngineerSignoff]
```

### 4.3 Section Types

Sections are typed building blocks:

```python
@dataclass
class TextSection(Section):
    title: str
    body_markdown: str
    
@dataclass
class TableSection(Section):
    title: str
    columns: List[Column]
    rows: List[Row]
    summary_row: Optional[Row]
    
@dataclass
class DrawingSection(Section):
    title: str
    geometry: DrawingGeometry  # SVG-equivalent typed
    scale: float
    grid: Optional[GridSpec]
    north_arrow: bool
    legend: Optional[Legend]

@dataclass
class CalculationSection(Section):
    title: str
    formula_id: str
    inputs: dict
    output: Quantity
    standard_ref: str
    steps: Optional[List[CalcStep]]

@dataclass
class CodeComplianceSection(Section):
    standard_ref: str
    requirements: List[Requirement]
    status_per_requirement: List[ComplianceStatus]
```

### 4.4 Per-Document IR Examples

#### Floor Plans IR (A1)

```python
{
  "document_type": "floor_plans",
  "audit_tag": "SCAFFOLD-RUN:proj-001:v3:r-009",
  "project": {...},
  "discipline": "architecture",
  "confidence_band": "for_review",
  "sections": [
    {
      "type": "drawing",
      "title": "Floor 1 Plan",
      "geometry": {
        "walls": [...],     # typed wall list
        "doors": [...],
        "windows": [...],
        "rooms": [...],
        "dimensions": [...],
      },
      "scale": 50,          # 1:50
      "grid": {"size_mm": 1000},
      "north_arrow": true
    },
    {
      "type": "drawing",
      "title": "Floor 2 Plan",
      ...
    },
    {
      "type": "table",
      "title": "Room Schedule",
      "columns": ["#", "Name", "Area", "Ceiling", "Status"],
      "rows": [...]
    }
  ],
  "page_size": "A3",
  "orientation": "landscape"
}
```

#### SLD IR (E1)

```python
{
  "document_type": "single_line_diagram",
  "audit_tag": "...",
  "discipline": "electrical",
  "sections": [
    {
      "type": "drawing",
      "title": "Single Line Diagram",
      "geometry": {
        "type": "schematic",
        "utility_block": {...},
        "main_breaker": {...},
        "panel": {...},
        "circuits": [
          {"id": 1, "breaker": "16A MCB", "wire": "2.5mm²", "load": "lighting"},
          ...
        ],
        "ground_rod": {...}
      }
    },
    {
      "type": "calculation",
      "title": "Demand Calculation",
      "formula_id": "elec_total_demand",
      "inputs": {...},
      "output": {"magnitude": 65.9, "unit": "A"},
      "standard_ref": "วสท. 2001-56 §4.3"
    },
    {
      "type": "code_compliance",
      "standard_ref": "วสท. 2001-56",
      "requirements": [...]
    }
  ]
}
```

### 4.5 IR Validation

Every IR must validate against schema before render:

```python
def validate_ir(ir: DocumentIR) -> ValidationResult:
    # Required fields
    assert ir.audit_tag.startswith("SCAFFOLD-RUN:")
    assert ir.document_version is not None
    
    # Per-document required sections
    if ir.document_type == "floor_plans":
        assert any(s.type == "drawing" for s in ir.sections)
        assert any(s.type == "table" for s in ir.sections)
    
    # Standard refs present where required
    for section in ir.sections:
        if isinstance(section, CalculationSection):
            assert section.standard_ref is not None
    
    return ValidationResult(ok=True)
```

---

## 5. Pipeline Stages

### 5.1 Stage 1: Data Extraction

Read model from DB and project objects into the IR's data model:

```python
class FloorPlansExtractor:
    async def extract(self, project_id: UUID, run_id: str) -> DocumentIR:
        # Load model
        model = await self.bim_repo.load_model(project_id)
        
        # Extract per-floor data
        floors = []
        for floor in model.floors:
            floor_data = {
                "level": floor.level,
                "walls": [self.extract_wall(w) for w in floor.walls],
                "doors": [self.extract_door(d) for d in floor.doors],
                "windows": [self.extract_window(w) for w in floor.windows],
                "rooms": [self.extract_room(r) for r in floor.rooms],
            }
            floors.append(floor_data)
        
        # Build IR
        ir = DocumentIR(
            document_type="floor_plans",
            audit_tag=self.compute_audit_tag(project_id, run_id),
            project=ProjectHeader.from_model(model),
            sections=[
                DrawingSection(...) for floor in floors
            ] + [
                TableSection(title="Room Schedule", ...)
            ],
            ...
        )
        return ir
```

### 5.2 Stage 2: Calculation Resolution

For any section needing calc engine:

```python
async def resolve_calculations(ir: DocumentIR) -> DocumentIR:
    for section in ir.sections:
        if isinstance(section, CalculationSection):
            result = await calc_engine.execute(
                section.formula_id,
                section.inputs,
            )
            section.output = result.value
            section.confidence = result.confidence
            section.audit_id = result.audit_id
    return ir
```

### 5.3 Stage 3: Template Selection

```python
def select_template(ir: DocumentIR) -> Template:
    # Per-document template registry
    templates = TEMPLATE_REGISTRY[ir.document_type]
    
    # Active version (or pinned)
    version = templates.get_active_version()
    
    # Variant per audience (if applicable)
    variant = ir.audience  # "owner", "engineer", "contractor"
    
    return templates.load(version=version, variant=variant)
```

### 5.4 Stage 4: Rendering

```python
async def render(ir: DocumentIR, template: Template) -> bytes:
    renderer = renderer_for(ir.document_type)
    return await renderer.render(ir, template)
```

### 5.5 Stage 5: Audit Tagging

```python
def embed_audit_tag(file_bytes: bytes, format: str, audit_tag: str) -> bytes:
    if format == "pdf":
        return embed_pdf_xmp(file_bytes, audit_tag)
    elif format == "xlsx":
        return embed_xlsx_metadata(file_bytes, audit_tag)
    elif format == "dxf":
        return embed_dxf_attribute(file_bytes, audit_tag)
    elif format == "lsp":
        return embed_lsp_header(file_bytes, audit_tag)
```

### 5.6 Stage 6: Upload

```python
async def upload(file_bytes: bytes, file_name: str, project_id: UUID) -> URL:
    key = f"projects/{project_id}/documents/{file_name}"
    
    # Compute SHA-256 for verification
    digest = sha256(file_bytes).hexdigest()
    
    # Upload
    await s3_client.put_object(
        bucket=DOCUMENTS_BUCKET,
        key=key,
        body=file_bytes,
        metadata={
            "sha256": digest,
            "audit_tag": audit_tag,
            "engine_version": ENGINE_VERSION,
        }
    )
    
    # Verify
    head = await s3_client.head_object(bucket=DOCUMENTS_BUCKET, key=key)
    assert head.metadata["sha256"] == digest  # tamper check
    
    return signed_url(key, expires_in_seconds=3600)
```

---

## 6. PDF Generation (Pandoc + LaTeX)

### 6.1 Choice: Pandoc → LaTeX → Tectonic

```
Candidates considered:
- WeasyPrint:       limited table/typography
- wkhtmltopdf:      deprecated
- ReportLab:        powerful but verbose
- Chromium PDF:     heavy dependency
- Pandoc + LaTeX:   highest quality, version-controlled templates  ← CHOSEN
```

### 6.2 Pipeline

```
DocumentIR
    │
    ▼
Jinja2 renders LaTeX from template
    │
    ▼
.tex file (in memory)
    │
    ▼
Tectonic compiles to PDF
    │  (downloads packages on demand, sandboxed)
    │
    ▼
PDF/A-2b output
```

### 6.3 LaTeX Template Structure

```
templates/pdf/floor_plan/v1.0/
├── main.tex.j2          # main template
├── header.tex           # title block
├── footer.tex           # page footer
├── drawing.tex.j2       # drawing macros
├── table.tex.j2         # table macros
├── styles.tex           # color, font, layout
├── meta.json            # template metadata
└── tests/
    ├── fixtures/        # test IRs
    └── expected/        # expected PDFs
```

### 6.4 Main Template Example

```latex
% main.tex.j2
\documentclass[a3paper,landscape]{article}

\input{styles.tex}

\begin{document}

% Header
{% include "header.tex" %}

% Body
{% for section in ir.sections %}
  {% if section.type == "drawing" %}
    {% include "drawing.tex.j2" %}
  {% elif section.type == "table" %}
    {% include "table.tex.j2" %}
  {% endif %}
{% endfor %}

% Footer
{% include "footer.tex" %}

\end{document}
```

### 6.5 Drawing Section Rendering

LaTeX with TikZ for vector drawing:

```latex
% drawing.tex.j2
\begin{tikzpicture}[
  scale={{ section.scale_factor }},
  every node/.style={font=\sffamily\small}
]
  % Grid
  {% if section.grid %}
    \draw[gray!30, step={{ section.grid.size_mm }}mm] 
      ({{ section.bbox.min_x }}, {{ section.bbox.min_y }}) 
      grid 
      ({{ section.bbox.max_x }}, {{ section.bbox.max_y }});
  {% endif %}
  
  % Walls
  {% for wall in section.geometry.walls %}
    \draw[wall, line width={{ wall.thickness_mm * section.scale_factor }}mm]
      ({{ wall.start.x }}, {{ wall.start.y }}) -- 
      ({{ wall.end.x }}, {{ wall.end.y }});
  {% endfor %}
  
  % Doors (custom command)
  {% for door in section.geometry.doors %}
    \scaffolddoor{ {{ door.position.x }} }{ {{ door.position.y }} }{ {{ door.swing_angle }} }{ {{ door.width_mm }} };
  {% endfor %}
  
  % Room labels
  {% for room in section.geometry.rooms %}
    \node[room-label] at ({{ room.centroid.x }}, {{ room.centroid.y }}) {
      \textbf{ {{ room.name_th }} } \\
      {{ room.area_sqm }} m²
    };
  {% endfor %}
\end{tikzpicture}
```

### 6.6 Thai Font Configuration

```latex
% styles.tex
\usepackage{fontspec}
\usepackage{polyglossia}

\setdefaultlanguage{thai}
\setotherlanguage{english}

\setmainfont{Sarabun}[
  Path=/assets/fonts/sarabun/,
  UprightFont=Sarabun-Regular.ttf,
  BoldFont=Sarabun-Bold.ttf,
  ItalicFont=Sarabun-Italic.ttf,
]

\newfontfamily\monofont{JetBrains Mono}[
  Path=/assets/fonts/jetbrains_mono/,
  UprightFont=JetBrainsMono-Regular.ttf,
  BoldFont=JetBrainsMono-Bold.ttf,
]

\newfontfamily\englishfont{Inter}[
  Path=/assets/fonts/inter/,
]
```

### 6.7 PDF Metadata Embedding

After compile, embed XMP metadata:

```python
def embed_pdf_xmp(pdf_bytes: bytes, ir: DocumentIR) -> bytes:
    from pikepdf import Pdf, Name, String
    
    pdf = Pdf.open(io.BytesIO(pdf_bytes))
    with pdf.open_metadata() as meta:
        meta["xmp:CreatorTool"] = "SCAFFOLD Document Generator"
        meta["xmp:ModifyDate"] = datetime.utcnow().isoformat()
        meta["xmp:CreateDate"] = ir.generated_at.isoformat()
        meta["dc:title"] = ir.document_title
        meta["dc:creator"] = "SCAFFOLD AI"
        meta["dc:description"] = ir.audit_tag
        meta["pdf:Producer"] = f"SCAFFOLD/{ENGINE_VERSION}"
        meta["pdfaid:part"] = "2"
        meta["pdfaid:conformance"] = "B"
        # Custom SCAFFOLD namespace
        meta["scaffold:auditTag"] = ir.audit_tag
        meta["scaffold:projectId"] = str(ir.project.id)
        meta["scaffold:specVersion"] = str(ir.project.spec_version)
        meta["scaffold:runId"] = ir.run_id
        meta["scaffold:engineVersion"] = ENGINE_VERSION
        meta["scaffold:templateVersion"] = ir.document_version
    
    out = io.BytesIO()
    pdf.save(out)
    return out.getvalue()
```

### 6.8 PDF/A Compliance

Output is PDF/A-2b for archival:

```
Requirements:
- Embedded fonts (no system font dependency)
- XMP metadata
- No external references
- No JavaScript
- Color spaces declared
- Transparency only via alpha channel (no blend modes)

Validation:
- veraPDF library (open source)
- Run as post-render check
- Fail generation if not compliant
```

### 6.9 Performance

```
Tectonic startup:    ~1s (caches font/package downloads)
Compile (small PDF): ~2-3s
Compile (full proj): ~5-8s

Optimization:
- Pre-warm Tectonic on worker startup
- Cache compiled font / package downloads
- Parallel compile across documents
```

---

## 7. XLSX Generation (openpyxl)

### 7.1 Choice: openpyxl

```
Candidates:
- openpyxl:       most popular, formula support, slow but reliable  ← CHOSEN
- xlsxwriter:     faster but no read-back
- pandas + xlsx:  high-level but limited styling
```

### 7.2 Pipeline

```
DocumentIR (TableSection)
    │
    ▼
openpyxl Workbook construction
    │
    ▼
Apply styles, formulas
    │
    ▼
Add metadata sheet
    │
    ▼
Save to bytes
```

### 7.3 Workbook Structure (Door Schedule example)

```python
def render_door_schedule(ir: DocumentIR) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Border, Side, Alignment
    
    wb = Workbook()
    
    # Sheet 1: Schedule
    ws = wb.active
    ws.title = "Schedule"
    
    # Headers
    headers = ["#", "Type", "Width", "Height", "Material", "Frame", 
               "Hardware", "Hand", "Location", "Qty", "Status"]
    for col_idx, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col_idx, value=header)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill(start_color="1E293B", fill_type="solid")
        cell.alignment = Alignment(horizontal="center")
    
    # Rows
    for row_idx, door in enumerate(ir.sections[0].rows, 2):
        ws.cell(row=row_idx, column=1, value=door.tag)
        ws.cell(row=row_idx, column=2, value=door.type_code)
        ws.cell(row=row_idx, column=3, value=door.width_mm)
        # ... etc
        
        # Status column with conditional color
        status_cell = ws.cell(row=row_idx, column=11, value=door.status)
        status_cell.fill = status_color_fill(door.status)
    
    # Sheet 2: Type Catalog
    ws2 = wb.create_sheet("Type Catalog")
    # ... similar
    
    # Sheet 3: Summary (with formulas)
    ws3 = wb.create_sheet("Summary")
    ws3["A1"] = "Total doors"
    ws3["B1"] = f"=COUNTA(Schedule!A2:A100)"
    # ... live formulas
    
    # Sheet 4: metadata
    ws_meta = wb.create_sheet("metadata")
    ws_meta["A1"] = "Document"
    ws_meta["B1"] = "Door Schedule"
    ws_meta["A2"] = "Project"
    ws_meta["B2"] = ir.project.name
    ws_meta["A3"] = "Audit tag"
    ws_meta["B3"] = ir.audit_tag
    # ... full metadata
    
    # Save
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
```

### 7.4 Status Color Coding

```python
STATUS_COLORS = {
    "USR": "C6EFCE",  # green tint
    "DEF": "FFEB9C",  # yellow tint
    "CALC": "BDD7EE", # blue tint
    "ENG": "D9D2E9",  # purple tint
    "UNK": "F4CCCC",  # red tint
}

def status_color_fill(status: str) -> PatternFill:
    return PatternFill(
        start_color=STATUS_COLORS.get(status, "FFFFFF"),
        fill_type="solid",
    )
```

### 7.5 Formula Support

Some XLSX outputs include live Excel formulas:

```python
# BOQ: total cost
ws["F2"] = "=D2*E2"  # quantity × unit_cost
ws["F3"] = "=D3*E3"

# Sum row
ws["F10"] = "=SUM(F2:F9)"
```

When user opens in Excel, formulas recompute on edit. Useful for what-if scenarios.

### 7.6 Performance

```
Small XLSX (50 rows):   < 200ms
Large XLSX (5000 rows): < 3s

Optimization:
- write_only mode for huge sheets
- Pre-compute style objects (don't recreate per cell)
```

---

## 8. DXF Generation (ezdxf)

For complete spec, see `03_DXF_GENERATION_PIPELINE.md` in CAD spec set.

### 8.1 High-Level Pipeline

```
DocumentIR (DrawingSection)
    │
    ▼
ezdxf Drawing creation
    │
    ▼
Add layers (per section 3.6 of doc catalog)
    │
    ▼
Load block library
    │
    ▼
For each object: add entity with XDATA
    │
    ▼
Add title block + scale + north arrow
    │
    ▼
Save as DXF R2010 (default)
```

### 8.2 Per-Output Variants

```
Generate per discipline (separate DXF files)?  ← Default
   OR
Generate combined (all disciplines)?
   
Default: separate (4 DXF files for full project)
Combined available on request.
```

---

## 9. LSP Generation (Jinja2)

### 9.1 Pipeline

```
DocumentIR (Electrical)
    │
    ▼
Jinja2 template rendering
    │
    ▼
LSP file (text)
    │
    ▼
Add header with audit tag
    │
    ▼
Output as .lsp
```

### 9.2 Template Example

```lisp
{# templates/lsp/electrical/v1.0/main.lsp.j2 #}
;; SCAFFOLD AutoLISP Plugin
;; Project: {{ ir.project.name_th }}
;; Run: {{ ir.audit_tag }}
;; Generated: {{ ir.generated_at }}
;; Source: SCAFFOLD BIM model

(defun c:s_load (/ ...)
  (princ "\nSCAFFOLD plugin loaded.")
  (princ "\nCommands available:")
  (princ "\n  S_INSERT_LIGHTING")
  (princ "\n  S_INSERT_RECEPTACLES")
  (princ "\n  S_INSERT_PANEL")
  (princ "\n  S_INSERT_CIRCUITS")
  (princ "\n  S_INSERT_ALL")
  (princ)
)

(defun c:s_insert_lighting (/ pt)
{% for light in ir.lighting_fixtures %}
  (command "_insert" "{{ light.type_code }}_block"
           '({{ light.position.x }} {{ light.position.y }} 0)
           1 1 {{ light.rotation }})
{% endfor %}
  (princ "\nInserted {{ ir.lighting_fixtures | count }} lighting fixtures.")
  (princ)
)

;; ... other functions

;; Auto-run
(s_load)
(princ)
```

---

## 10. Template System

### 10.1 Template Storage

```
templates/
├── pdf/
│   ├── floor_plan/
│   │   ├── v1.0/
│   │   └── v1.1/  ← active
│   └── sld/
│       └── v1.0/  ← active
├── xlsx/
│   └── door_schedule/
│       └── v1.0/
└── ...
```

Each template version has its own subdirectory. Active version marked in registry.

### 10.2 Template Registry

```yaml
# templates/registry.yaml
templates:
  pdf:
    floor_plan:
      active_version: "1.1"
      versions:
        "1.0":
          deprecated: true
          replaced_by: "1.1"
        "1.1":
          active: true
          deployed_at: "2026-05-01"
  sld:
    active_version: "1.0"
    versions:
      "1.0":
        active: true
        deployed_at: "2026-05-01"
```

### 10.3 Hot Reload

Templates can update without service restart:

```python
class TemplateRegistry:
    def __init__(self):
        self.templates: dict = {}
        self.last_loaded: datetime = None
        self.watch_directory("/templates", on_change=self.reload)
    
    def get(self, doc_type: str, version: Optional[str] = None) -> Template:
        if datetime.utcnow() - self.last_loaded > timedelta(minutes=5):
            self.reload()
        ...
```

Change detection via file watcher (`watchdog` library).

### 10.4 Template Testing

Per-template tests:

```
templates/pdf/floor_plan/v1.0/tests/
├── fixtures/
│   ├── canonical_house.json    # IR input
│   ├── townhouse.json
│   └── garden_house.json
├── expected/
│   ├── canonical_house.pdf
│   ├── townhouse.pdf
│   └── garden_house.pdf
└── conftest.py
```

CI runs:
1. Render each fixture
2. Compare to expected (pdf comparison library)
3. Allow tolerance for timestamps

If template changes: snapshot must be approved.

### 10.5 Template Versioning Workflow

```
1. Designer / engineer drafts new version (v1.1)
2. Place in templates/pdf/floor_plan/v1.1/
3. Add tests
4. PR review
5. Deploy: mark v1.1 as draft
6. A/B test with small % of generations
7. Promote v1.1 to active
8. Mark v1.0 as deprecated
9. After 90 days: remove v1.0
```

---

## 11. Asset Management

### 11.1 Asset Types

```
Fonts:       Sarabun, Inter, JetBrains Mono (per DESIGN.md)
Images:      logos, scale bars, north arrows, watermarks
Block libs:  DXF block .dwg files (door D1, light L1, etc.)
Color profiles: ICC for PDF/A compliance
```

### 11.2 Distribution

Assets bundled with service container:

```
docker image:
  /assets/
    fonts/
      sarabun/
      jetbrains_mono/
      inter/
    images/
      logo.png
      scale_bar.svg
      north_arrow.svg
    block_libraries/
      scaffold_blocks_v1.dwg
```

### 11.3 Asset Versioning

```
fonts: locked per release (license requires)
block libs: versioned, generator picks compatible version
images: versioned with templates
```

### 11.4 Asset Loading

```python
class AssetLoader:
    def __init__(self):
        self.cache = {}
    
    def font(self, name: str) -> Path:
        # Returns path to font file
        return Path(f"/assets/fonts/{name}.ttf")
    
    def block_library(self, name: str, version: str = "current") -> bytes:
        key = f"{name}:{version}"
        if key not in self.cache:
            self.cache[key] = self._load(name, version)
        return self.cache[key]
```

---

## 12. Worker Architecture

### 12.1 Topology

```
Document Service (API)
       │
       ▼ enqueue
   ┌────────┐
   │ Queue  │  (Redis Streams / SQS / Cloud Tasks)
   └────┬───┘
        │
   ┌────▼────┬────────┬────────┐
   │ Worker 1│ Worker2│ Worker3│ ... (auto-scaled)
   └─────────┴────────┴────────┘
        │       │       │
        ▼       ▼       ▼
     (each runs a job)
```

### 12.2 Worker Configuration

```yaml
worker:
  concurrency: 2  # jobs per worker (memory-constrained)
  memory_limit: 4 GB
  cpu_limit: 2 cores
  timeout_per_job_s: 300  # 5 min
  retry_attempts: 3
  retry_backoff_s: [5, 15, 60]
  
auto_scaling:
  min_workers: 2
  max_workers: 20
  scale_up_threshold: queue_depth > 10
  scale_down_threshold: queue_depth < 2 for 5min
```

### 12.3 Worker Job Lifecycle

```python
async def worker_loop():
    while True:
        job = await queue.dequeue(timeout=30)
        if not job:
            continue
        
        try:
            with timeout(300):
                result = await generate_document(job)
            await job.complete(result)
        except Timeout:
            await job.fail("timeout")
        except Exception as e:
            await job.fail(str(e))
            if job.attempts < 3:
                await queue.requeue(job, delay=backoff(job.attempts))
```

### 12.4 Progress Reporting

Workers stream progress to WebSocket:

```python
async def generate_with_progress(job):
    await report_progress(job, "Extracting model", 10)
    ir = await extract(job)
    
    await report_progress(job, "Running calculations", 30)
    ir = await resolve_calculations(ir)
    
    await report_progress(job, "Rendering", 60)
    file_bytes = await render(ir)
    
    await report_progress(job, "Uploading", 90)
    url = await upload(file_bytes)
    
    await report_progress(job, "Done", 100)
    return url
```

---

## 13. Queue & Scheduling

### 13.1 Queue Choice

```
Redis Streams: simple, in-memory, fast        ← CHOSEN for v1
SQS:           managed AWS, durable
Cloud Tasks:   managed GCP, durable
RabbitMQ:      feature-rich but complex
```

[ASSUMPTION] Redis Streams sufficient until > 1000 jobs/hour. Switch to managed queue if needed.

### 13.2 Queue Structure

```
queue:document_generation
  jobs ordered by priority + time
  
queue:document_generation:processing  
  in-flight jobs (for recovery on worker crash)
  
queue:document_generation:dead
  failed after retries
```

### 13.3 Priority Levels

```
1. Engineer signoff doc regen        (highest)
2. User-triggered regen
3. Background batch regen
4. Document Center prefetch          (lowest)
```

### 13.4 Job Deduplication

```
If same (project_id, doc_type, model_snapshot_id) already in queue:
   → Attach new requester to existing job
   → Don't enqueue duplicate
```

### 13.5 Job Scheduling

```
On model save:
  - Determine affected docs (per dep graph)
  - Enqueue regen for those docs
  
On manual trigger:
  - Enqueue specific docs requested
  
On scheduled (cron):
  - Cleanup old generation jobs
  - Audit log compaction
```

---

## 14. Caching & Idempotency

### 14.1 Cache Levels

```
L1: Generated file cache
   Key: hash(project_id + doc_type + template_version + model_snapshot_id)
   Storage: S3 (the file IS the cache)
   TTL: forever (until model changes)
   
L2: IR cache
   Key: hash(project_id + doc_type + model_snapshot_id)
   Storage: Redis
   TTL: 24 hours
   
L3: Asset cache
   Key: asset_name + version
   Storage: in-memory per worker
   TTL: forever
```

### 14.2 Cache Hit Optimization

Before generating:

```python
async def generate_with_cache(project_id, doc_type, run_id):
    snapshot_id = await get_model_snapshot_id(project_id)
    cache_key = compute_cache_key(project_id, doc_type, snapshot_id)
    
    # L1: file cache
    existing_url = await s3_lookup(cache_key)
    if existing_url:
        return existing_url  # ←  fast path
    
    # L2: IR cache
    cached_ir = await redis.get(f"ir:{cache_key}")
    if cached_ir:
        # Render directly from cached IR
        return await render_only(cached_ir)
    
    # Cold path: full generation
    return await full_generate(project_id, doc_type, run_id)
```

### 14.3 Invalidation

```
Invalidate when:
- Model changes (any object property)
- Template version bumps
- Asset library updates
- Audit tag computation changes
```

Cascade invalidation: model change → all docs for that project stale.

---

## 15. Error Handling

(See `07_FAILURE_MODES.md` for comprehensive failure mode coverage. Document generator-specific failures:)

### 15.1 Generation Errors

```
GEN-DOC-01: Model data missing (e.g., room has no walls)
   Action: skip section, add note in document
   
GEN-DOC-02: Calc engine returned error
   Action: insert "ERROR — see audit log" placeholder
   Continue generation; mark document as "for_review" not "for_construction"
   
GEN-DOC-03: Template render error
   Action: fail generation, escalate
   Don't deliver partial document
   
GEN-DOC-04: PDF compile error (LaTeX)
   Action: retry with simpler template variant
   If still fails: deliver text-only fallback PDF
   
GEN-DOC-05: Output exceeds size budget
   Action: split into multi-file delivery
```

### 15.2 Graceful Degradation

```
Priority of partial outputs:
- Architecture floor plan: must be perfect
- Schedules: can have minor empty cells
- BOQ: must total accurately
- Calculation reports: must have correct numbers (most important)
```

---

## 16. Performance & Scale

### 16.1 Per-Document Targets

(Per `SCAFFOLD_BIM_NATIVE_DOCUMENT_CATALOG.md` §14)

```
Floor plans:       < 5s
SLD:               < 3s
Load schedule:     < 2s
Door schedule:     < 1s
Architecture BOQ:  < 3s
Structural calc:   < 10s
... (see catalog)
```

### 16.2 Whole-Project Targets

```
Regenerate all (P2 engineer package, ~17 docs):  < 90s
   - Parallel where possible
   - Cache hits accelerate
```

### 16.3 Scale Strategy

```
Vertical:    larger workers (4 → 8 cores)
Horizontal:  more workers (auto-scale)
Caching:     pre-warm common assets
```

### 16.4 Cost Model

```
Per generation:
   CPU: ~0.5 core-seconds
   Memory: ~200 MB peak
   I/O: ~50 KB read, ~500 KB write
   
Per replica per hour:
   ~7200 jobs (assuming 1s avg)
   
At $0.05/core-hour: ~$0.0007 per generation
At scale (1M generations/month): ~$700/month
```

---

## 17. API Contract

### 17.1 Generate Document

```yaml
POST /v1/generate
Authorization: Bearer {service_token}
Body:
{
  "project_id": "uuid",
  "document_type": "floor_plans",
  "run_id": "009",
  "priority": "normal" | "high",
  "options": {
    "template_version": null,  // null = active
    "force_recompute": false,
    "audience": "engineer"
  }
}

Response 202 (queued):
{
  "job_id": "uuid",
  "status_url": "/v1/jobs/{job_id}",
  "estimated_duration_s": 5
}

Response 200 (cache hit):
{
  "document": {
    "id": "uuid",
    "url": "https://signed-url...",
    "file_size_bytes": 245760,
    "audit_tag": "SCAFFOLD-RUN:..."
  }
}
```

### 17.2 Batch Generate

```yaml
POST /v1/generate/batch
Body:
{
  "project_id": "uuid",
  "document_types": ["floor_plans", "sld", "load_schedule", ...],
  "run_id": "009"
}

Response 202:
{
  "batch_id": "uuid",
  "job_ids": ["uuid1", "uuid2", ...],
  "estimated_duration_s": 45
}
```

### 17.3 Package Generate

```yaml
POST /v1/generate/package
Body:
{
  "project_id": "uuid",
  "package_type": "owner" | "engineer" | "contractor",
  "run_id": "009"
}

Response 202:
{
  "job_id": "uuid",
  "estimated_duration_s": 60
}
```

### 17.4 Job Status

```yaml
GET /v1/jobs/{job_id}

Response:
{
  "job_id": "uuid",
  "status": "queued" | "running" | "completed" | "failed",
  "progress": 75,
  "current_step": "Rendering",
  "estimated_remaining_s": 8,
  "result": null | { ... document object ... }
}
```

### 17.5 Document Lookup

```yaml
GET /v1/documents?project_id=uuid&doc_type=floor_plans

Response:
{
  "documents": [
    {
      "id": "uuid",
      "type": "floor_plans",
      "status": "live" | "stale",
      "url": "...",
      "audit_tag": "...",
      "generated_at": "...",
      "size_bytes": 245760
    },
    ...
  ]
}
```

---

## 18. Testing Strategy

### 18.1 Unit Tests

```
Per renderer:
- IR → output (mock template)
- Verify file format
- Verify metadata embedding

Per extractor:
- Model → IR
- Verify section ordering
- Verify completeness
```

### 18.2 Snapshot Tests

Per template version:

```
1. Load canonical IR fixture
2. Render
3. Compare output to snapshot
4. Allow tolerances:
   - PDF: ignore timestamps in metadata
   - XLSX: ignore creation date
   - Cells: byte-exact
```

### 18.3 End-to-End Tests

```
Test: generate full P2 engineer package
  - Load real project model
  - Trigger batch generation
  - Wait for all docs
  - Verify each doc:
    - Audit tag present
    - File opens correctly
    - Content matches expectations
```

### 18.4 PDF/A Compliance Tests

```
Every PDF output run through veraPDF:
  - Assert PDF/A-2b compliance
  - Block deployment if non-compliant
```

### 18.5 Visual Regression

For drawings (floor plans, SLD):

```
Generate PDF
Render PDF to PNG (300 DPI)
Compare to baseline PNG
Allow pixel diff < 0.1%
Alert on visual changes
```

---

## 19. Versioning

```
v1.0 (2026-05) Initial release
   - 17 document types
   - PDF (Pandoc/Tectonic), XLSX, DXF, LSP
   - Template versioning with hot reload
   - Worker queue with auto-scaling
   - 3-layer caching
   - PDF/A-2b compliance
   - Audit tag embedding

Pending v1.1:
   - IFC export (Phase 2)
   - 3D PDF (Phase 2)
   - Plotter-optimized output
   - Watermarking (preliminary docs)
   - Interactive PDF (forms)
```

---

End of `SCAFFOLD_DOCUMENT_GENERATOR_SPEC.md`. Read in conjunction with:
- `SCAFFOLD_BIM_NATIVE_DOCUMENT_CATALOG.md` — what to produce
- `SCAFFOLD_CALCULATION_ENGINE_SPEC.md` — calc dependency
- `SCAFFOLD_VALIDATION_ENGINE_SPEC.md` — validation status in docs
- `03_DXF_GENERATION_PIPELINE.md` — DXF details
- `07_FAILURE_MODES.md` — failure handling
