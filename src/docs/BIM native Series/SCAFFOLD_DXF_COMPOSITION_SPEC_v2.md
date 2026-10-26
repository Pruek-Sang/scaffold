# SCAFFOLD — DXF Composition Spec (Single-File, Composite) v2 PART 1-5

## Current Lineage Storage Clarification - 2026-10-25

Phase28I root repair stores floor provenance in named non-graphic XRECORD
SCAFFOLD_LINEAGE_F{floor_number},including audit tag,project/spec/run/export,
floor and original anchor coordinates. Per-entity XDATA and visible title-block
lineage remain required. The old DEFPOINTS anchor example below is historical:
current quality contract forbids DEFPOINTS graphics,and an A-ANNO origin POINT
incorrectly enlarged physical drawing extents. Do not replace metadata with
hidden text or remove any building geometry. Read current root evidence in
outputs/PHASE28I_E201_FRESH_API_BUDGET_RCA_20261025.md. This clarification is
implementation/source-truth evidence,not final native/live release acceptance.

**Document:** `SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md`
**Created:** 2026-05-22
**Status:** LOCKED v2.0 — PART 1-5 (model + refactor + overlap + multi-floor + minimum test obligations). PART 6 (test-file implementation handoff) next round.
**Audience:** Cipher (implementer) + นายท่าน + reviewer
**References (no guessing):** Implementation Guide (tier), Canonical (layer/audit/marker),
            uploaded handoff (real generators), web-verified ezdxf behavior
**Decides:** SCAFFOLD has ONE canonical house model per design_run; document exports are VIEWS of it. DXF composition = ONE composite DXF **per floor** (not per project, not per discipline), composite modelspace, layer-separated. No Xref. No DWG (MVP). No merge-after.

---

## 0. Completeness Contract (read first — audited at the end)

```
v2 adds: contradiction fixes (Feedback 1) + multi-floor model contract (Feedback 2).
The Self-Audit (§ end) proves each exists. If any is unchecked, NOT done.

FIXES (Feedback 1 — Model vs View / per-floor)
  [ ] 1.0 Model vs View distinction (one model, many view files)
  [ ] header/LOCKED/save lines say "per FLOOR" (no "per project")

PART 1 — COMPOSITION MODEL (6)
  [ ] 1.1 modelspace-one-layer explained (plain language)
  [ ] 1.2 why NOT Xref (reason + verification)
  [ ] 1.3 why NOT DWG now (reason)
  [ ] 1.4 why NOT merge-after (XDATA loss = R6 breach)
  [ ] 1.5 AutoCAD example (toggle layer E)
  [ ] 1.6 LOCKED decisions box (per floor)

PART 2 — GENERATOR REFACTOR (5)
  [ ] 2.1 "layer contributor" concept
  [ ] 2.2 CompositeAssembler
  [ ] 2.3 logic reuse map (keep vs change)
  [ ] 2.4 tier (PRODUCT-FIX) + handoff reference
  [ ] 2.5 code skeleton (ezdxf, real structure)

PART 3 — LAYER & OVERLAP RULES (5)
  [ ] 3.1 layer naming (BIM Convention table)
  [ ] 3.2 layer-per-discipline mapping
  [ ] 3.3 z-order / draw-order priority
  [ ] 3.4 geometry coordinate rules (no wrong overlap)
  [ ] 3.5 title block vs viewport (no overlap)

PART 4 — MULTI-FLOOR HOUSE MODEL CONTRACT (10)  ← NEW (Feedback 2)
  [ ] 4.1 House Model Scope (Project+DesignRun+Building+Floors[1..3])
  [ ] 4.2 Floor Arrangement Rule (per-floor / side-by-side / paperspace)
  [ ] 4.3 Routing Model (waypoint/turn/junction/riser/circuit-id; pipe slope)
  [ ] 4.4 Flexibility Profiles (simple/townhome/corner/three_floor)
  [ ] 4.5 Source Data Contract (NEEDS_DATA/PRELIMINARY, never fake)
  [ ] 4.6 Collision/Clearance Rules (room/title/symbol/pipe/stair-align)
  [ ] 4.7 Multi-Floor Lineage (every floor file traces to one model)
  [ ] 4.8 Implementation Data Contract (current code vs required model)
  [ ] 4.9 Export / Package Mapping (per-floor DXF surface)
  [ ] 4.10 Preliminary Geometry Guard (current generator cannot be construction proof)

PART 5 — MINIMUM TEST OBLIGATIONS (4)
  [ ] 5.1 Parser-Level DXF Proof (ezdxf, R2010, units, layers, XDATA)
  [ ] 5.2 Source-Data Negative Controls (missing data fails or marks NEEDS_DATA)
  [ ] 5.3 Package/Lineage Proof (ZIP files share one model lineage)
  [ ] 5.4 Live/Post-Deploy Gate Hook (post-test verdict blocks false PASS)

META (3)
  [ ] Completeness Contract (this box)
  [ ] Acceptance Criteria
  [ ] Glossary

TOTAL: 35 required checks + Self-Audit. Audited by grep at the end.
```

---

# PART 1 — COMPOSITION MODEL

## 1.0 Model vs View — the distinction that resolves everything

```
The single most important idea in this spec (and the source of the earlier
contradiction). Read this before anything else.

   ONE HOUSE  =  ONE canonical MODEL  (the source of truth)
   MANY FILES =  MANY VIEWS of that model  (normal + correct)

THE MODEL (one per design_run — never "many files = one house"):
   Project → Spec → DesignRun → Building → Floors[1..3] → rooms/calc/source data
   This is the single source of truth. There is exactly ONE of it per design run.

THE VIEWS (many — each is a projection/export of the model):
   PDF documents, XLSX schedules, DXF drawings, ZIP packages.
   Having many output files is CORRECT — they are document views, like an
   owner-pack or engineer-pack containing several files. This is normal
   construction-document workflow, NOT a problem to "fix into one file".

SO WHAT DOES "ONE DXF" MEAN? (the precise, non-contradictory statement)
   ✓ ONE canonical house MODEL per design_run.
   ✓ MANY document exports are allowed (they are views).
   ✓ DXF composition = ONE composite DXF PER FLOOR.
       - all disciplines in that floor's modelspace, layer-separated.
       - a 2-floor house = 2 composite DXF files (floor-1, floor-2).
   ✗ NEVER one DXF for the whole project (floors would overlap wrongly).
   ✗ NEVER split a floor's DXF by discipline (that's the anti-pattern we fix).
   ✓ A ZIP/package MAY contain many files, but ALL share the same
     project/spec/design_run lineage (R6).

WHY THE CONFUSION HAPPENED:
   "Composite" (don't split one floor by discipline) got conflated with
   "single file" (put the whole project in one DXF). Those are different.
   Composite = within a floor. Per-floor = across floors. Both are true:
   composite WITHIN each floor, separate file PER floor.
```

## 1.1 One Modelspace, Layer-Separated (plain language)

```
THE GOAL (what นายท่าน wants):
   Open the DXF → see the whole house in ONE plan.
   Walls + lights + pipes all drawn in their real positions, overlapping.
   Turn OFF a layer → that system disappears, the rest stays.
   "1 รูปมีทุกอย่างที่บ้านจะมี"

HOW DXF MAKES THIS WORK — the "modelspace + layers" model:

   modelspace = the single infinite drawing canvas inside the DXF.
                Everything is drawn here, at real-world mm coordinates.

   layer      = a named "transparency sheet" you can toggle on/off.
                Every entity (line, text) belongs to exactly one layer.

   So the house is drawn ONCE in modelspace, but each system's geometry
   sits on its own layer:

        modelspace (one canvas, real mm coords)
        ├── layer A-WALL   → wall lines
        ├── layer A-DOOR   → door symbols
        ├── layer A-ROOM   → room labels
        ├── layer E-LITE   → light fixtures      ← overlaps walls, same coords
        ├── layer E-POWR   → receptacles
        ├── layer S-PIPE   → pipe runs           ← overlaps too
        └── layer A-DIMS   → dimensions

   In AutoCAD: Layer Manager lets the engineer click the lightbulb icon
   next to "E-LITE" → all lights vanish → only architecture remains.
   Click again → lights return.

   This is exactly the professional "composite plan" look, achieved with
   the simplest DXF mechanism: layers. No special files, no references.
```

## 1.2 Why NOT Xref (reason + verification)

```
Xref (External Reference) = one file BORROWS content from ANOTHER file,
without copying it. Used so a team can edit shared bases separately.

WHY SCAFFOLD DOES NOT NEED IT:
   Xref solves a TEAM problem: many people editing many files over time
   (architect edits walls, electrical engineer edits lights — different
   files, different people, Xref keeps them linked).

   SCAFFOLD has NO such problem. The AI generates everything in ONE pass,
   knowing walls + lights + pipes simultaneously. There is no second editor,
   no separate base file to keep in sync. So there is nothing to reference.

VERIFICATION (web-checked, not assumed):
   - ezdxf docs: a DXF attached as an Xref CANNOT be displayed by AutoCAD;
     it must be converted to DWG first. So Xref-with-DXF fails our format anyway.
   - Professional Xref workflow (model/sheet files) is a DWG team practice.

CONCLUSION: Xref is a team-collaboration tool irrelevant to a single-pass
   AI generator that emits DXF. We draw directly into one modelspace instead.
```

## 1.3 Why NOT DWG (for MVP)

```
DWG = AutoCAD's native, proprietary format (Autodesk-owned).
DXF = the open interchange format (any CAD reads it).

WHY DXF IS ENOUGH FOR MVP:
   - ezdxf (our library) creates DXF, not DWG. DWG would need a converter
     (ODA File Converter / Teigha) = an extra moving part.
   - AutoCAD, BricsCAD, ZWCAD, DraftSight all OPEN DXF fine.
   - The engineer can open the DXF, edit, and re-save as DWG themselves if needed.

WHEN DWG MIGHT BE ADDED (Level 3, not now):
   - If real customers insist on receiving .dwg specifically.
   - Then: keep generating DXF, add a final "DXF → DWG" conversion step
     (via ODA File Converter). The composition logic does not change.

CONCLUSION: MVP ships DXF. DWG is a deferred conversion step, not a redesign.
```

## 1.4 Why NOT Merge-After (the tempting-but-wrong shortcut)

```
THE TEMPTATION:
   "Keep the existing per-document generators, then MERGE their DXF outputs
    into one file with ezdxf's Importer add-on."

WHY THIS IS WRONG (verified, not assumed):
   1. ezdxf Importer REMOVES XDATA on import. Quote from ezdxf docs:
      "Removed data which could contain source drawing dependencies:
       Extension Dictionaries, AppData and XDATA."
      → Our audit tag lives in XDATA (Canonical §1.5, Rule R6 lineage).
      → Merge-after DESTROYS the audit tag = breaks lineage = R6 breach.

   2. ezdxf docs explicitly warn: "DON'T EXPECT PERFECT RESULTS!"
      Importer is for rough combines, not production drawing assembly.

   3. Block/layer name collisions across source files cause silent corruption.

CONCLUSION: never merge finished DXFs. Instead, generators write directly
   into ONE shared modelspace from the start (§2). Audit tag is added once,
   on the final document, and survives because nothing is re-imported.
```

## 1.5 AutoCAD Example (the toggle that proves it works)

```
What the engineer experiences with the composite DXF:

   1. Open house_proj123.dxf in AutoCAD.
   2. See the full plan: walls, rooms, dimensions, light symbols, pipe runs —
      all in place.
   3. Open Layer Properties Manager (LA command).
   4. Click the 💡 (on/off) icon beside layer "E-LITE":
         → all light fixtures disappear.
         → walls, rooms, pipes remain untouched.
   5. Click beside "S-PIPE":
         → pipes disappear too. Now it's a clean architectural plan.
   6. Turn them back on → everything returns.
   7. To work on electrical only: freeze A-* and S-* layers, edit E-* layers,
      re-save. The single file still holds everything.

This is the "one drawing, every system, toggle to focus" behavior — delivered
by layers in a single modelspace. No tabs to switch, no files to reference.
```

## 1.6 LOCKED Decisions

```
┌─────────────────────────────────────────────────────────────┐
│ LOCKED — DXF COMPOSITION (do not re-litigate)                │
├─────────────────────────────────────────────────────────────┤
│ 1. Output: ONE composite DXF PER FLOOR (R2010 / AC1024)      │
│    Multi-floor project = multiple floor DXFs in ONE package   │
│    Split is by FLOOR only — never by discipline, never whole-  │
│    project-in-one-file                                        │
│ 2. Structure: composite modelspace, layer-separated          │
│ 3. NO Xref (team tool; AI single-pass doesn't need it;       │
│    DXF-as-Xref unsupported by AutoCAD anyway)                │
│ 4. NO DWG for MVP (DXF opens everywhere; DWG = L3 conversion)│
│ 5. NO merge-after (Importer strips XDATA = breaks R6 audit)  │
│ 6. Generators become layer contributors to one modelspace    │
│ 7. Logic reused; only OUTPUT TARGET changes (PRODUCT-FIX)    │
│ 8. Optional paperspace layouts for printing = additive (L3)  │
└─────────────────────────────────────────────────────────────┘
```

---

# PART 2 — GENERATOR REFACTOR

## 2.1 The "Layer Contributor" Concept

```
BEFORE (today, per handoff): each generator makes its OWN file.
   FloorPlanGenerator  → floor_plan.dxf   (its own modelspace)
   (other DXF content elsewhere)

AFTER: each generator CONTRIBUTES entities to ONE shared modelspace,
   tagging everything onto its own layers. It no longer owns a file.

   shared modelspace (created once by the Assembler)
        ▲         ▲         ▲
        │         │         │
   FloorPlan   Electrical  Sanitary
   contributor contributor contributor
   (A-* layers)(E-* layers)(S-* layers)

KEY SHIFT:
   A generator's JOB changes from "produce a file" to "add my entities to
   the modelspace I'm handed, on my layers." Same drawing logic, new target.

This is honest reuse: the room/wall/dimension MATH and DRAWING calls stay;
only the destination (a passed-in modelspace vs self-created doc) changes.
```

## 2.2 The CompositeAssembler

```
A new orchestrator that owns the single document and coordinates contributors.

RESPONSIBILITIES:
   1. Create ONE ezdxf document (R2010, $INSUNITS=4 mm).
   2. Register ALL layers up front (BIM Convention — §3.1).
   3. Hand the shared modelspace to each contributor in order.
   4. Each contributor draws its entities on its own layers.
   5. Add the audit tag (XDATA) ONCE, on a marker entity / title block.
   6. (Optional, L3) create paperspace layouts for printing.
   7. Save ONE DXF for THIS floor (one Assembler instance per floor).

Because the document is built fresh and never re-imported, XDATA survives
(fixing the R6 problem from §1.4).
```

## 2.3 Logic Reuse Map (keep vs change)

```
What we KEEP from existing generators (the valuable logic):
   ✓ room geometry math (width/length → rectangle coords)
   ✓ dimension placement logic
   ✓ wall derivation from room bounds
   ✓ text label positioning
   ✓ layer naming intent
   ✓ any calc-driven values (areas, counts)

What we CHANGE (only the output target):
   ✗ ezdxf.new() inside each generator        → REMOVED (Assembler owns doc)
   ✗ doc.modelspace() self-created            → RECEIVE msp as a parameter
   ✗ doc.saveas("floor_plan.dxf")             → REMOVED (Assembler saves once)
   ✗ per-generator layer table setup          → MOVED to Assembler (§3.1)

PSEUDO-DIFF (illustrative):
   # BEFORE
   def generate(self, gi):
       doc = ezdxf.new("R2010")
       msp = doc.modelspace()
       self._draw_rooms(msp, gi.rooms)        # ← keep this
       doc.saveas(path)                       # ← remove
       return path

   # AFTER
   def contribute(self, msp, gi):             # receives shared msp
       self._draw_rooms(msp, gi.rooms)        # ← SAME logic, reused
       # no doc creation, no save

The _draw_rooms / _draw_dimensions internals are UNCHANGED. That's the reuse.
```

## 2.4 Tier Classification (honest, references handoff)

```
TIER: PRODUCT-FIX (per Implementation Guide §1).

WHY PRODUCT-FIX, not CURRENT:
   The handoff confirms generators currently emit "1 DXF per drawing"
   (FLR-PLAN-DXF as its own file). Converting them to contributors that
   share one modelspace is a real refactor of the OUTPUT path — derivable,
   no new data needed, but not a thing the code does today.

WHY NOT FUTURE:
   No DB/model change is required for the COMPOSITION itself. The shared-
   modelspace assembly uses only data already in GeneratorInput (rooms, calc).
   (The CONTENT that's missing — door placement, device placement — is the
   separate FUTURE tier from the Implementation Guide, handled by the Opening/
   device models. Composition ≠ content completeness.)

HANDOFF ALIGNMENT:
   - Respects R6: audit tag added once, never stripped (§1.4, §2.2).
   - Respects R3: contributors use only GeneratorInput fields (no invented data).
   - Respects R5: systems that lack placement data (E-LITE positions, openings)
     are drawn schematically or marked NEEDS_DATA — composition does not fake them.
```

## 2.5 Code Skeleton (ezdxf, real structure)

```python
# src/backend/app/services/dxf/composite_assembler.py
"""Assemble ONE composite DXF: all disciplines in one modelspace, by layer.

References:
  - layers: BIM Convention (see §3.1 table)
  - audit:  Canonical §1.5 SCAFFOLD-RUN format (XDATA)
  - input:  GeneratorInput (Implementation Guide §3) — no invented fields
"""
from __future__ import annotations

import ezdxf
from ezdxf.document import Drawing
from ezdxf.layouts import Modelspace


# Layer registry — the single source for the composite file (§3.1).
# (code, color, linetype) — keep in sync with BIM Convention.
LAYER_REGISTRY: list[tuple[str, int, str]] = [
    # Architecture
    ("A-WALL", 7, "CONTINUOUS"),
    ("A-WALL-HATCH", 7, "CONTINUOUS"),
    ("A-DOOR", 4, "CONTINUOUS"),
    ("A-WIND", 5, "CONTINUOUS"),
    ("A-ROOM", 3, "CONTINUOUS"),
    ("A-DIMS", 3, "CONTINUOUS"),
    ("A-FIXT", 6, "CONTINUOUS"),
    ("A-ANNO", 7, "CONTINUOUS"),
    ("A-GRID", 4, "CENTER"),
    # Electrical
    ("E-LITE", 2, "CONTINUOUS"),
    ("E-POWR", 5, "CONTINUOUS"),
    ("E-CIRC", 1, "DASHED"),
    # Sanitary
    ("S-PIPE-CW", 5, "CONTINUOUS"),
    ("S-PIPE-DR", 6, "DASHED"),
    ("S-PIPE-VT", 4, "DASHED2"),
    ("S-FIXT", 6, "CONTINUOUS"),
    # Shared / sheet
    ("X-TBLK", 7, "CONTINUOUS"),     # title block
    ("X-NORT", 7, "CONTINUOUS"),     # north arrow
    ("DEFPOINTS", 7, "CONTINUOUS"),  # non-plotting
]


class CompositeAssembler:
    """Owns the single DXF document and coordinates contributors."""

    def __init__(self) -> None:
        self.doc: Drawing = ezdxf.new("R2010", setup=True)  # AC1024
        self.doc.header["$INSUNITS"] = 4  # millimeters
        self.msp: Modelspace = self.doc.modelspace()
        self._register_layers()
        self._ensure_appid()

    def _register_layers(self) -> None:
        for name, color, linetype in LAYER_REGISTRY:
            if name not in self.doc.layers:
                self.doc.layers.add(name, color=color, linetype=linetype)

    def _ensure_appid(self) -> None:
        if "SCAFFOLD" not in self.doc.appids:
            self.doc.appids.add("SCAFFOLD")

    def contribute(self, contributor, generator_input) -> None:
        """Let a discipline contributor draw onto the shared modelspace.

        contributor must implement: contribute(msp, generator_input) -> None
        and draw ONLY on layers from LAYER_REGISTRY.
        """
        contributor.contribute(self.msp, generator_input)

    def set_audit(self, audit_tag: str, marker_point=(0, 0)) -> None:
        """Attach the audit tag ONCE as XDATA on a marker point (R6).

        audit_tag must follow Canonical §1.5:
          SCAFFOLD-RUN:{project}:v{ver}:run{run}:exp{export}
        """
        marker = self.msp.add_point(marker_point, dxfattribs={"layer": "DEFPOINTS"})
        marker.set_xdata(
            "SCAFFOLD",
            [
                (1000, audit_tag),
                (1000, "composite:true"),
            ],
        )

    def save(self, path: str) -> str:
        self.doc.saveas(path)
        return path


# ── Contributor interface (each discipline implements this) ──────────
class DisciplineContributor:
    """Reuses existing drawing logic; target is the passed-in modelspace."""

    def contribute(self, msp: Modelspace, gi) -> None:  # noqa: ANN001
        raise NotImplementedError


# ── Example: FloorPlan contributor reusing existing logic ────────────
class FloorPlanContributor(DisciplineContributor):
    def contribute(self, msp: Modelspace, gi) -> None:  # noqa: ANN001
        # REUSE existing logic — these helpers are the OLD generator internals,
        # unchanged, just pointed at the shared msp.
        self._draw_rooms(msp, gi.rooms)
        self._draw_dimensions(msp, gi.rooms)
        # door/window/fixtures: schematic OR NEEDS_DATA (Implementation Guide).
        # Do NOT fake wall-face placement (R5).

    def _draw_rooms(self, msp: Modelspace, rooms: list[dict]) -> None:
        # ... existing room-rectangle + label logic, drawing on A-WALL/A-ROOM ...
        ...

    def _draw_dimensions(self, msp: Modelspace, rooms: list[dict]) -> None:
        # ... existing dimension logic on A-DIMS ...
        ...


# ── Orchestration (called by the export service) ────────────────────
def build_composite_dxf(generator_input, audit_tag: str, out_path: str) -> str:
    asm = CompositeAssembler()
    asm.contribute(FloorPlanContributor(), generator_input)
    # asm.contribute(ElectricalContributor(), generator_input)   # when ready
    # asm.contribute(SanitaryContributor(), generator_input)     # when ready
    asm.set_audit(audit_tag)
    return asm.save(out_path)
```

```
NOTE: ElectricalContributor / SanitaryContributor are commented because their
CONTENT (light/receptacle/pipe placement) is FUTURE tier (needs device model).
The COMPOSITION scaffold is ready for them now; they plug in when their data
exists. Composition (this doc) and content-completeness (Implementation Guide)
are separate concerns — this skeleton respects both.
```

---

# PART 3 — LAYER & OVERLAP RULES

## 3.1 Layer Naming (BIM Convention table)

```
Layers follow the existing BIM Convention ({Discipline}-{Element}-{Modifier}).
The composite file registers ALL of them up front (Assembler §2.5).

Layer            Discipline   Element              Color  Linetype
─────────────────────────────────────────────────────────────────────
A-WALL           Arch         wall lines            7     CONTINUOUS
A-WALL-HATCH     Arch         wall poché            7     (hatch)
A-DOOR           Arch         door + swing          4     CONTINUOUS
A-WIND           Arch         window symbol         5     CONTINUOUS
A-ROOM           Arch         room label + area     3     CONTINUOUS
A-DIMS           Arch         dimensions            3     CONTINUOUS
A-FIXT           Arch         fixtures (WC/sink)    6     CONTINUOUS
A-ANNO           Arch         general notes         7     CONTINUOUS
A-GRID           Arch         structural grid       4     CENTER
E-LITE           Elec         light fixtures        2     CONTINUOUS
E-POWR           Elec         receptacles           5     CONTINUOUS
E-CIRC           Elec         circuit lines         1     DASHED
S-PIPE-CW        San          cold water            5     CONTINUOUS
S-PIPE-DR        San          drainage              6     DASHED
S-PIPE-VT        San          vent                  4     DASHED2
S-FIXT           San          sanitary fixtures     6     CONTINUOUS
X-TBLK           Shared       title block           7     CONTINUOUS
X-NORT           Shared       north arrow           7     CONTINUOUS
DEFPOINTS        Shared       non-plot markers      7     CONTINUOUS

RULE: a contributor draws ONLY on layers of its discipline prefix.
   FloorPlanContributor → A-*   |  Electrical → E-*  |  Sanitary → S-*
   Shared (X-*, DEFPOINTS) → Assembler only.
This prefix discipline is what makes "toggle E-* off" cleanly hide electrical.
```

## 3.2 Layer-per-Discipline Mapping (toggle groups)

```
For the "turn off a whole system" behavior (§1.5), layers group by prefix:

   ARCHITECTURE group:  A-WALL, A-WALL-HATCH, A-DOOR, A-WIND, A-ROOM,
                        A-DIMS, A-FIXT, A-ANNO, A-GRID
   ELECTRICAL group:    E-LITE, E-POWR, E-CIRC
   SANITARY group:      S-PIPE-CW, S-PIPE-DR, S-PIPE-VT, S-FIXT
   SHARED (always on):  X-TBLK, X-NORT

ENGINEER WORKFLOW:
   - "Show only architecture" → freeze all E-* and S-*.
   - "Show only plumbing"     → freeze A-* (except A-WALL as background) and E-*.
   - A-WALL often kept on as a background reference even when editing other trades.

This grouping is purely by layer-name prefix, so AutoCAD layer filters
(e.g., "E-*") select a whole discipline in one click.
```

## 3.3 Z-Order / Draw-Order Priority

```
DXF has no true "z-index", but DRAW ORDER (and color/lineweight) controls
what reads on top when entities overlap at the same coordinates.

CONTRIBUTION ORDER (Assembler calls contributors in this sequence):
   1. Architecture  (walls, rooms — the base everyone reads against)
   2. Sanitary      (pipes — drawn over architecture)
   3. Electrical    (lights/power — drawn over pipes)
   4. Annotations / dimensions (A-DIMS, A-ANNO — on top, must stay readable)
   5. Title block + north (X-* — always topmost, never obscured)

RATIONALE:
   - Architecture first = the spatial reference everything aligns to.
   - Text/dimensions late = they must never be hidden under symbols.
   - Title block last = sheet framing is always visible.

IMPLEMENTATION:
   - ezdxf: set SORTENTSTABLE / draw-order, or simply add in order and rely on
     later-added-on-top for overlapping fills; keep text on dedicated layers
     with high-contrast color so it reads regardless.
```

## 3.4 Geometry Coordinate Rules (no WRONG overlap)

```
"Overlap" is INTENTIONAL here (systems share the same plan), but it must be
CORRECT overlap (a light sits in the right room), not WRONG overlap (two rooms
drawn on top of each other).

RULES:
   1. ONE coordinate origin for the whole file: building bottom-left = (0,0),
      X=east, Y=north, mm (per BIM Convention). EVERY contributor uses it.
   2. NO per-discipline offset. Electrical does NOT shift its drawing beside
      architecture — a kitchen light is drawn at the kitchen's real coords so
      it lands inside the kitchen walls. (Offsetting would break "composite".)
   3. Rooms tile, they don't overlap: room rectangles are placed edge-to-edge
      from the floor layout; a contributor must not redraw room bounds that
      another already drew (architecture owns A-WALL/A-ROOM; others reference,
      don't duplicate).
   4. Multi-floor: each floor is a SEPARATE composite DXF (floor 1 file, floor 2
      file). Do NOT stack floors in one modelspace (they'd overlap wrongly).
      → one composite DXF PER FLOOR; a project with 2 floors = 2 DXF files.
        (This is the one place "multiple files" is correct — by floor, not by
        discipline.)

CHECK (becomes a test in PART 4): no two A-ROOM rectangles overlap; every
   E-*/S-* symbol's coordinate falls inside a room polygon (right overlap).
```

## 3.5 Title Block vs Viewport (no overlap)

```
Even in a modelspace-centric DXF, the title block + north arrow must not sit
on top of the drawing content.

RULES:
   1. Title block (X-TBLK) occupies a reserved zone — bottom-right, fixed size
      (per Layout Spec). Drawing content must not extend into that zone.
   2. The Assembler computes the drawing extents (bbox of A-* entities) and
      places the title block OUTSIDE that bbox (offset to the right/below),
      OR uses a paperspace layout where the title block frames a viewport
      (the clean professional option — L3 additive, §1.6 item 8).
   3. North arrow (X-NORT) placed top-right, clear of A-* extents by a margin.
   4. NEVER draw the title block at (0,0) — that's inside the building.

OVERLAP GUARD (becomes a test in PART 4):
   - bbox(X-TBLK) does not intersect bbox(A-WALL).
   - bbox(X-NORT) does not intersect bbox(A-WALL).
```

---

# PART 4 — MULTI-FLOOR HOUSE MODEL CONTRACT

The earlier parts said "per floor" but never defined what a multi-floor house
IS, how floors arrange, how routing works, or what happens when data is missing.
This part fixes that — the contract for a real 1-3 floor house.

## 4.1 House Model Scope (B1 — what "one house" actually is)

```
"One house" = NOT a DXF file. It is this object graph:

   Project
     └── Spec (the brief)
           └── DesignRun (one canonical model — source of truth)
                 └── Building (building_id)
                       └── Floors[1..3]   (MAX 3 floors — Level 2 scope)
                             ├── floor_id
                             ├── floor_number      (1, 2, 3)
                             ├── level_z_mm        (0, 3000, 6000 — base height)
                             ├── floor_to_floor_height_mm  (e.g., 3000)
                             ├── footprint         (this floor's outline)
                             └── rooms[]           (this floor's rooms)

REQUIRED FIELDS PER FLOOR (the model must carry these for composition):
   floor_id                  — unique id
   floor_number              — 1..3, ordering
   level_z_mm                — absolute base elevation (floor 1 = 0)
   floor_to_floor_height_mm  — for sections/elevations/riser length
   footprint                 — polygon; may differ per floor (setbacks/upper smaller)

VERTICAL ALIGNMENT (carried at building level, not per floor):
   stair_shaft               — x,y footprint that MUST align across all floors
   riser_zones[]             — vertical chases (plumbing/electrical) that MUST
                               align across floors (a pipe rising from floor 1
                               to floor 2 needs the same x,y on both)

HONEST NOTE (Source Data Contract, see §4.5):
   If the model lacks per-floor footprint or stair/riser alignment, those parts
   are NEEDS_DATA — composition does not invent floor outlines or shaft positions.
```

## 4.2 Floor Arrangement Rule (B2 — how floors lay out)

```
DEFAULT (the locked output):
   ONE composite DXF per floor.
   house_proj123_floor1.dxf, house_proj123_floor2.dxf, ...
   Each: that floor's modelspace, all disciplines, layer-separated.

OPTIONAL combined DXF (if a single file is explicitly requested):
   Floors placed SIDE-BY-SIDE in modelspace, NEVER stacked on same coords:

        Floor 1            Floor 2            Floor 3
     ┌──────────┐  GAP  ┌──────────┐  GAP  ┌──────────┐
     │          │ 5000  │          │ 5000  │          │
     │  (0,0)   │ ───── │ (W+gap,0)│ ───── │(2(W+gap),0)
     └──────────┘       └──────────┘       └──────────┘
     + a TEXT label above each: "FLOOR 1", "FLOOR 2", "FLOOR 3"

   RULE: fixed GAP (e.g., 5000mm) between floor footprints + a label per floor.
   RULE: floors are NEVER drawn at the same coordinates in one modelspace
         (that's the "wrong overlap" — floor 2 rooms on top of floor 1 rooms).

PAPERSPACE LAYOUTS (the clean professional option — additive):
   A single DXF MAY define paperspace layouts:
      "FLOOR-1"   → viewport onto floor-1 region
      "FLOOR-2"   → viewport onto floor-2 region
      "FLOOR-3"   → viewport onto floor-3 region
      "COMPOSITE" → viewport showing all (for overview)
   Each layout has its own title block. This is how one file prints as a set.

DECISION FOR MVP:
   Default = one composite DXF per floor (simplest, matches the lock).
   Combined side-by-side + paperspace = optional, when a single deliverable
   file is requested. Both are valid; stacking on same coords is NEVER valid.
```

## 4.3 Routing Model (B3 — electrical & sanitary routes, not random lines)

```
A "route" (a circuit wire or a pipe run) is NOT a freehand line. It is a
structured polyline with named vertices, so it reads as real engineering.

ELECTRICAL CIRCUIT (on E-CIRC layer):
   Each circuit = a polyline with a circuit ID + typed vertices:
      circuit_id        — "CCT-01", "LIGHT-01", "POWER-03"
      vertices[] each typed:
         waypoint       — a routing bend (just following walls/ceiling)
         turn           — an intentional direction change (drawn as a vertex)
         junction       — where the circuit splits/joins (drawn as a node dot)
         home_run       — the run back to the panel (arrow toward panel)
         riser_up       — goes to floor above (riser symbol ↑ + floor ref)
         riser_down     — goes to floor below (riser symbol ↓ + floor ref)
   RULE: direction changes are VERTICES with a symbol, not random kinks.
   RULE: every circuit carries its ID as text near its origin.

SANITARY PIPE (on S-PIPE-* layers):
   Each pipe run = a polyline with:
      pipe_id           — "CW-01" (cold), "DR-01" (drain), "VT-01" (vent)
      diameter_label    — "Ø 1/2\"", "Ø 4\"" near the run
      slope             — drainage shows slope text "1:100" + a direction ARROW
      direction_arrow   — flow direction (toward drain/stack)
      cleanout          — cleanout symbol at required points (drainage)
      vent_riser        — vent-up symbol where it rises through roof
      riser_up/down     — vertical stack between floors (aligned per §4.1)
   RULE: a direction change = a vertex + (for drainage) maintained slope.
   RULE: never draw a pipe as a straight line ignoring fixtures it must reach.

WHY THIS MATTERS:
   Without typed vertices, a "route" is just a line an engineer can't trust.
   With them, the DXF encodes intent (this is a home run, this rises to floor 2)
   that an engineer reads and verifies. This is the difference between a
   schematic doodle and a construction-grade route.

TIER: routing CONTENT is FUTURE (needs device/fixture placement + the routing
   model above). The route DATA STRUCTURE is defined here so generators target
   it correctly when the placement data exists. Until then → NEEDS_DATA (§4.5).
```

## 4.4 Flexibility Profiles (B4 — don't hardcode one house shape)

```
Routing/layout strategy must adapt to the lot/house type. Define PROFILES;
the model picks one (from spec_json) and the assembler routes accordingly.

PROFILE              CHARACTERISTICS                ROUTING STRATEGY
──────────────────────────────────────────────────────────────────────────
simple_house         detached, regular footprint    schematic routing OK;
                                                     generous clearances
townhome_narrow      narrow, deep, party walls       constrained routing;
                     (shared side walls)             services along spine;
                                                     limited exterior frontage
corner_lot           two street frontages            dual frontage; utility
                                                     entry may be on either
                                                     street; setbacks on 2 sides
three_floor          1-3 floors, vertical services   MUST have aligned stair +
                                                     riser/shaft across floors;
                                                     riser_up/down on every floor

RULE: the profile is chosen from the model (spec_json.site / building type),
   NOT hardcoded. A generator asks "which profile?" and routes per its strategy.
RULE: three_floor profile REQUIRES stair_shaft + riser_zones aligned (§4.1),
   else it's NEEDS_DATA (can't claim a 3-floor route without vertical alignment).

WHY: a townhome's services can't route like a detached house's. Hardcoding one
   shape = "opens fine but wrong for real houses" (the exact risk ChatGPT flagged).
```

## 4.5 Source Data Contract (B5 — missing data → marked, never faked)

```
The honest core (Rule R5). What to do when the model lacks data:

MISSING DATA              WHAT'S ALLOWED                  WHAT'S FORBIDDEN
──────────────────────────────────────────────────────────────────────────
No device location        mark NEEDS_DATA; omit symbol    inventing a position
(light/outlet)            OR schematic + PRELIMINARY label  and claiming it's real
──────────────────────────────────────────────────────────────────────────
No panel position         route schematic; label the      claiming construction-
                          whole circuit PRELIMINARY        grade circuit routing
──────────────────────────────────────────────────────────────────────────
No pipe stack / riser     show fixtures + NEEDS_DATA on    claiming sanitary is
alignment                 the riser; don't draw a fake     construction-grade
                          vertical stack
──────────────────────────────────────────────────────────────────────────
No per-floor footprint    use ground-floor footprint +    drawing a different
                          NEEDS_DATA note                  upper floor from guesswork
──────────────────────────────────────────────────────────────────────────
No stair/shaft alignment  NEEDS_DATA; cannot do            faking aligned risers
(3-floor)                 three_floor routing              across floors

MARKERS (text written into the DXF, on A-ANNO / a NOTES layer):
   NEEDS_DATA: <what> — <unblock condition>
   PRELIMINARY        — drawing/route shown but not construction-verified

RULE: a DXF that shows routes from missing data MUST carry PRELIMINARY.
RULE: a generator NEVER upgrades PRELIMINARY → construction-grade on its own.
   Only real source data (placement, stacks, alignment) removes the label.

This is the same discipline as the Implementation Guide tiers: ship what's real,
mark what's not, never fake. Composition obeys it for every route and symbol.
```

## 4.6 Collision / Clearance Rules (B6 — guards against bad geometry)

```
"Overlap" between disciplines is intended (composite). These are guards against
WRONG geometry — things that make the drawing invalid.

GUARD                         RULE
──────────────────────────────────────────────────────────────────────────
Rooms don't overlap           No two A-ROOM polygons intersect (within a floor).
                              Rooms tile edge-to-edge.
Title block clear of plan      bbox(X-TBLK) does not intersect bbox(A-WALL) (§3.5).
Electrical symbol placement    Every E-LITE/E-POWR symbol's point lies INSIDE a
                              room polygon (or its ceiling zone) — not outside walls.
Pipe forbidden zones           If forbidden zones are defined (e.g., no pipe through
                              a structural column), a pipe route must not cross them.
                              (If no zone data → skip this guard, note NEEDS_DATA.)
Stairs/shafts align            stair_shaft + riser_zones have the SAME x,y on every
                              floor (§4.1). A riser_up on floor 1 lands at a
                              riser_down on floor 2 at identical coords.
Floors don't stack             In a combined DXF, floor regions don't overlap (§4.2).

EACH GUARD BECOMES A TEST (PART 5, next round):
   - room overlap test (polygon intersection = fail)
   - symbol-in-room test (point-in-polygon = pass; outside = fail)
   - riser alignment test (floor N riser_up x,y == floor N+1 riser_down x,y)
   - floor-no-stack test (floor bboxes disjoint in combined mode)

RULE: a guard that lacks source data (e.g., no forbidden zones) is SKIPPED with
   a NEEDS_DATA note — not silently passed as if checked.
```

## 4.7 Multi-Floor Lineage (B7 — every floor file traces to one model)

```
Because a multi-floor house = multiple DXF files, EACH file must prove it
belongs to the same canonical model (R6).

EVERY floor DXF carries (in XDATA, per Canonical §1.5):
   SCAFFOLD-RUN:{project_id}:v{spec_version}:run{design_run_id}:exp{export_id}
   + floor identity:  floor:{floor_number}  (e.g., floor:2)
   + building:        building:{building_id}

SO: floor-1 DXF and floor-2 DXF share project/spec/design_run/building,
    differing only in floor_number + their own export_id.

THE PACKAGE (ZIP) lineage rule:
   A ZIP may contain floor-1.dxf, floor-2.dxf, PDFs, XLSX schedules.
   ALL must share the same project/spec/design_run. A test verifies no file in
   the package has a foreign lineage (mixing two houses' files = fail).

WHY: this is what makes "many files = one house" provable. Without per-file
   lineage, you can't prove floor-2.dxf is the same house as floor-1.dxf.
   With it, the whole package is verifiably one canonical model's views.
```

## 4.8 Implementation Data Contract (B8 — current code vs required model)

```
This section locks the bridge between the spec and the real codebase. It exists
to prevent implementers from hiding source data inside loose spec_json blobs or
patching only DXFGenerator until tests go green.

CURRENT CODE FACTS (verified against the repo):
   - GeneratorInput currently exposes project/design/run identity plus:
        rooms, calc_results, boq_items, has_solar, has_ev, spec_json.
     It does NOT yet expose typed floors[], stair_shaft, riser_zones,
     electrical_routes, or sanitary pipe-route vertices as first-class fields.

   - ExportService currently registers one FLR-PLAN-DXF generator:
        "FLR-PLAN-DXF": lambda: DXFGenerator()
     and builds GeneratorInput primarily from rooms + calc_results + BOQ.

   - DXFGenerator currently owns ezdxf.new(), modelspace creation, layer setup,
     save/write, and floor-plan layout. It is NOT yet a CompositeAssembler with
     discipline contributors.

   - The current DXF layout path derives room rectangles from room sizes /
     layout_engine row packing, and current door/window inserts are default
     placements. That is usable only as preliminary floor-plan evidence.

AVAILABLE RUNTIME SOURCE TABLES / MODELS (can be mapped, not guessed):
   - RoomBoundaryVertex / WallSegment / Opening
   - ElectricalDevicePlacement
   - PipeRoute
   - SiteBoundaryVertex
   - RoofPlane / RoofPlaneBoundaryVertex
   - StructuralGrid / Column / Footing

MISSING FIRST-CLASS SOURCE DATA (must be added or explicitly NEEDS_DATA):
   - stair_shaft with stable x/y footprint across floors
   - riser_zones[] with system type, x/y footprint, floor span
   - electrical route vertices with typed vertex role:
        waypoint, turn, junction, home_run, riser_up, riser_down
   - pipe route vertices/segments grouped into a route with:
        pipe_id, diameter, material, slope, flow direction, cleanout/vent markers
   - per-floor footprint when upper floors differ from ground floor

TARGET GENERATOR INPUT CONTRACT (do not bury this as ad hoc spec_json):
   GeneratorInput MUST gain a typed DXF/composition payload before this spec can
   be implemented as construction-grade:

      dxf_composition = {
        "building": {
          "building_id": "...",
          "profile": "simple_house|townhome_narrow|corner_lot|three_floor",
          "floor_count": 1|2|3,
          "stair_shaft": { ... } | null,
          "riser_zones": [ ... ],
          "source_status": "verified|preliminary|needs_data"
        },
        "floors": [
          {
            "floor_id": "...",
            "floor_number": 1,
            "level_z_mm": 0,
            "floor_to_floor_height_mm": 3000,
            "footprint": [ [x_mm, y_mm], ... ],
            "rooms": [ ... ],
            "room_boundaries": [ ... ],
            "wall_segments": [ ... ],
            "openings": [ ... ],
            "source_status": "verified|preliminary|needs_data"
          }
        ],
        "electrical": {
          "devices": [ ... ],
          "routes": [
            {
              "circuit_id": "CCT-01",
              "floor_number": 1,
              "vertices": [
                {"role": "home_run", "x_mm": 0, "y_mm": 0},
                {"role": "turn", "x_mm": 1000, "y_mm": 0},
                {"role": "junction", "x_mm": 1000, "y_mm": 1500}
              ],
              "source_status": "verified|preliminary|needs_data"
            }
          ]
        },
        "sanitary": {
          "fixtures": [ ... ],
          "pipe_routes": [
            {
              "pipe_id": "DR-01",
              "route_type": "drainage|vent|supply_cold|supply_hot|rainwater",
              "diameter_mm": 100,
              "slope": "1:100",
              "vertices": [
                {"role": "fixture", "x_mm": 0, "y_mm": 0},
                {"role": "turn", "x_mm": 1000, "y_mm": 0},
                {"role": "riser_up", "x_mm": 1000, "y_mm": 2000}
              ],
              "source_status": "verified|preliminary|needs_data"
            }
          ]
        }
      }

RULE:
   The assembler may read spec_json only as a backward-compatible source while
   migrating, but the implementation handoff must explicitly map each field to
   a typed source table/model or mark it NEEDS_DATA. Loose "whatever is in
   spec_json" is not an acceptable construction-grade contract.
```

## 4.9 Export / Package Mapping (B9 — how per-floor DXFs surface)

```
The product currently has one public document code: FLR-PLAN-DXF. This spec
requires one composite DXF per floor. Therefore the implementation must choose
one of these explicit surfaces; it must not silently overwrite floor files.

MVP RECOMMENDED SURFACE:
   - Keep public document code: FLR-PLAN-DXF.
   - When project has one floor:
        export content = floor-1 composite DXF.
   - When project has 2-3 floors:
        export content = ZIP or package entry containing:
          floor-1.dxf
          floor-2.dxf
          floor-3.dxf (if present)
        OR create child export records with explicit floor metadata.

IF USING CHILD EXPORTS:
   Parent code:
      FLR-PLAN-DXF
   Child logical file ids:
      FLR-PLAN-DXF-F01
      FLR-PLAN-DXF-F02
      FLR-PLAN-DXF-F03
   Each child has:
      export_id, parent_export_id, floor_id, floor_number, building_id,
      project_id, spec_version, design_run_id.

IF USING ZIP CONTENT FOR MULTI-FLOOR:
   Manifest MUST include:
      {
        "document_code": "FLR-PLAN-DXF",
        "composition_mode": "per_floor",
        "project_id": "...",
        "design_run_id": "...",
        "building_id": "...",
         "floors": [
           {
             "dxf_file": "dxf/floor-1.dxf",
             "floor_number": 1,
             "export_id": "...",
             "sha256": "...",
             "bytes": 12345,
             "source_status": "verified|preliminary|needs_data",
             "schema": "AC1024"
           }
         ]
      }

PACKAGE RULE:
   owner.zip / engineer.zip / contractor.zip may contain PDFs, XLSX schedules,
   and DXFs. Every file in a package must share project_id + spec_version +
   design_run_id. Mixed lineage is a hard FAIL.

DO NOT:
   - return only the last floor's DXF
   - stack floor 2 over floor 1 in the same coordinates
   - use multiple discipline files as the split
   - claim "one house" without per-file lineage proving it
```

## 4.10 Preliminary Geometry Guard (B10 — current generator cannot be construction proof)

```
This is the anti-fake rule for the current implementation.

CURRENT ACCEPTABLE USE:
   Existing room-size / row-packing geometry can remain for:
      - owner preview
      - preliminary schematic
      - early floor-plan visualization
      - smoke/file-open parser proof

CURRENT FORBIDDEN CLAIM:
   Existing row-packed rooms + default door/window inserts CANNOT satisfy:
      - construction-grade A6 section proof
      - construction-grade A7 roof proof
      - construction-grade C4 foundation proof
      - construction-grade X3 site proof
      - electrical/sanitary routing proof

REQUIRED MARKERS WHEN USING PREVIEW GEOMETRY:
   Every generated entity or DXF metadata derived from row packing/default
   placement must carry enough metadata to identify its status:

      generated_from = "room_box_preview"
      acceptance_grade = "preview_only"
      not_valid_for = ["A6", "A7", "C4", "X3", "construction_routing"]

TEST REQUIREMENT:
   A negative test must prove A6/A7/C4/X3 current acceptance cannot pass from
   preview_only geometry alone. It must fail unless required source data exists
   or the coverage matrix records NEEDS_DATA/PRELIMINARY honestly.

IMPLEMENTATION RULE:
   If this guard is difficult to preserve while refactoring, remove the auto
   geometry from the construction-grade path rather than weakening the claim.
```

# PART 5 — MINIMUM TEST OBLIGATIONS

These tests are obligations in this spec. Writing the spec does not implement
them, but no implementation may claim PASS without equivalent parser/evidence.

## 5.1 Parser-Level DXF Proof (T1)

```
Every current DXF acceptance test must parse real generated bytes with ezdxf.

Required assertions:
   - DXF opens with ezdxf.read/readfile.
   - dxfversion is AC1024 / AutoCAD R2010.
   - $INSUNITS == 4 (millimeters).
   - canonical layers exist before drawing.
   - no entity is on forbidden legacy layers.
   - XDATA audit tag exists and includes project/spec/design_run/export_id.
   - floor:N and building:id lineage are present for every floor DXF.
   - room/title/north bboxes do not collide.
   - combined mode floor bboxes are disjoint.
```

## 5.2 Source-Data Negative Controls (T2)

```
Known-bad samples must fail or record NEEDS_DATA, never PASS:
   - missing per-floor footprint
   - missing stair_shaft for three_floor profile
   - riser_up on floor N without matching riser_down on floor N+1
   - electrical route without typed vertices
   - drainage pipe without diameter or slope/direction
   - default door/window placement claimed as construction-grade
   - row-packed rooms used as A6/A7/C4/X3 source data

The test must assert the failure mode:
   FAIL for a current construction-grade claim.
   NEEDS_DATA/PRELIMINARY for unsupported or incomplete source data.
```

## 5.3 Package / Lineage Proof (T3)

```
For owner.zip / engineer.zip / contractor.zip:
   - open with zipfile
   - parse manifest.json
   - verify every DXF/PDF/XLSX file has sha256 + byte size
   - verify every floor DXF shares the same project/spec/design_run/building
   - verify no file from another user/project/design_run is included
   - verify audience packages do not leak restricted documents
```

## 5.4 Live / Post-Deploy Gate Hook (T4)

```
Post-deploy cannot treat pytest green as enough.

The post-deploy live gate must parse the final evidence files:
   - artifact-index.json
   - coverage-matrix.json
   - db-contract.json
   - verdict.json

Release blocking rule:
   Any current requirement with FAIL or unaccepted NEEDS_DATA blocks PASS.
   Any current DXF proof that skipped parser execution blocks PASS.
   Any claimed A6/A7/C4/X3 construction-grade proof from preview_only geometry
   blocks PASS.

This is how the pipeline avoids "green but fake" document acceptance.
```

## Acceptance Criteria



```
COMPOSITION (PART 1)
☐ Output is ONE composite DXF PER FLOOR (multi-floor = multiple files, by floor only)
☐ One canonical house model per design_run; exports are views (many files OK)
☐ Single modelspace, R2010, $INSUNITS=4 (mm)
☐ No Xref used
☐ No DWG produced (MVP)
☐ No merge-after (Importer) used
☐ Audit tag present in XDATA, survives (not stripped)

REFACTOR (PART 2)
☐ Generators converted to contributors (contribute(msp, gi))
☐ CompositeAssembler owns the doc + layers + save
☐ Existing drawing logic reused (rooms/dims/walls helpers unchanged)
☐ No ezdxf.new()/saveas() inside contributors
☐ Only GeneratorInput fields used (R3)
☐ Missing-placement systems schematic or NEEDS_DATA, not faked (R5)

LAYERS & OVERLAP (PART 3)
☐ All layers registered up front per §3.1 table
☐ Contributor draws only on its discipline prefix
☐ Toggling a discipline prefix hides that whole system (§1.5)
☐ Contribution order: arch → san → elec → anno → title (§3.3)
☐ One origin, no per-discipline offset (§3.4)
☐ One composite DXF per floor, floors not stacked (§3.4)
☐ Title block + north outside A-* bbox (§3.5)

MULTI-FLOOR MODEL (PART 4)
☐ House model = Project+DesignRun+Building+Floors[1..3] (§4.1)
☐ Each floor carries floor_number, level_z_mm, floor_to_floor_height_mm, footprint
☐ stair_shaft + riser_zones align across floors (or NEEDS_DATA)
☐ Default = one composite DXF per floor; combined = side-by-side+gap, never stacked
☐ Paperspace layouts (FLOOR-1/2/3/COMPOSITE) optional
☐ Routes have typed vertices (waypoint/turn/junction/riser/home_run) + IDs (§4.3)
☐ Pipes have slope/direction-arrow/cleanout/vent-riser (§4.3)
☐ Profile chosen from model (simple/townhome/corner/three_floor), not hardcoded
☐ Missing data → NEEDS_DATA/PRELIMINARY, never faked construction-grade (§4.5)
☐ Collision guards: rooms no overlap, symbol-in-room, riser align, floors no stack
☐ Every floor DXF carries lineage + floor:N + building:id (§4.7)
☐ ZIP package: all files share one project/spec/design_run lineage
☐ Implementation Data Contract maps GeneratorInput/DB/code reality (§4.8)
☐ Export/package surface states how FLR-PLAN-DXF exposes per-floor DXFs (§4.9)
☐ Preview geometry is labelled preview_only and blocked from construction PASS (§4.10)

TEST OBLIGATIONS (PART 5)
☐ Parser-level DXF proof is required (ezdxf, R2010, units, layers, XDATA)
☐ Missing source data negative controls fail or record NEEDS_DATA
☐ ZIP package lineage proof checks every included file
☐ Post-deploy gate blocks PASS on skipped parsers or unaccepted NEEDS_DATA

WHAT THIS DOC DOES NOT CLAIM (honest scope):
✗ Test files are NOT implemented by this doc — PART 6 next round
✗ Content completeness (door/device/route placement) = FUTURE tier
✗ Coverage is 0 until the refactor is implemented + tested + run
```

## Glossary

| Term | Meaning |
|---|---|
| **modelspace** | The single real-coordinate drawing canvas in a DXF |
| **layer** | Named toggleable group; every entity is on one layer |
| **composite plan** | One plan showing all systems, separated by layer |
| **Xref** | External reference linking files (team tool; not used) |
| **DWG** | AutoCAD native format (not produced in MVP) |
| **DXF** | Open interchange format (what we produce, R2010) |
| **Importer / merge-after** | ezdxf add-on that combines files (strips XDATA — not used) |
| **layer contributor** | A generator that draws onto a shared modelspace |
| **CompositeAssembler** | Orchestrator owning the one document |
| **XDATA** | Extended entity data; holds the audit tag (R6) |
| **draw order** | Sequence controlling what reads on top when overlapping |
| **discipline prefix** | A-/E-/S- layer name start, enables whole-system toggle |
| **per floor** | One composite DXF per building floor (the only valid split) |
| **canonical model** | The one source-of-truth house per design_run (§1.0) |
| **view** | A document export (PDF/DXF/XLSX) projected from the model |
| **level_z_mm** | A floor's absolute base elevation (floor 1 = 0) |
| **riser_zone** | Vertical chase aligned across floors (pipe/wire rises) |
| **typed vertex** | A route point with meaning (turn/junction/riser/home_run) |
| **flexibility profile** | House-type routing strategy (simple/townhome/corner/three_floor) |
| **NEEDS_DATA / PRELIMINARY** | Honest markers when source data is missing (§4.5) |
| **collision guard** | A rule catching wrong geometry (room overlap, etc.) (§4.6) |
| **dxf_composition** | Typed generator payload required before construction-grade composition (§4.8) |
| **child export** | Floor-specific export record/file under the parent `FLR-PLAN-DXF` (§4.9) |
| **preview_only** | Geometry status allowed for owner preview but blocked from construction PASS (§4.10) |

---

## Self-Audit (machine-checked completeness — run this)

```powershell
# scratch/verify_dxf_composition_spec.ps1
# Proves every promised section exists. Cipher/CI runs this from repo root.
Set-StrictMode -Version Latest
$Doc = "src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md"
$Text = Get-Content -Path $Doc -Raw -Encoding UTF8
$Required = @(
  "# SCAFFOLD — DXF Composition Spec (Single-File, Composite) v2 PART 1-5",
  "## 0. Completeness Contract",
  "# PART 1 — COMPOSITION MODEL",
  "## 1.0 Model vs View",
  "## 1.1 One Modelspace",
  "## 1.2 Why NOT Xref",
  "## 1.3 Why NOT DWG",
  "## 1.4 Why NOT Merge-After",
  "## 1.5 AutoCAD Example",
  "## 1.6 LOCKED Decisions",
  "# PART 2 — GENERATOR REFACTOR",
  "## 2.1 The `"Layer Contributor`"",
  "## 2.2 The CompositeAssembler",
  "## 2.3 Logic Reuse Map",
  "## 2.4 Tier Classification",
  "## 2.5 Code Skeleton",
  "# PART 3 — LAYER & OVERLAP RULES",
  "## 3.1 Layer Naming",
  "## 3.2 Layer-per-Discipline",
  "## 3.3 Z-Order",
  "## 3.4 Geometry Coordinate Rules",
  "## 3.5 Title Block vs Viewport",
  "# PART 4 — MULTI-FLOOR HOUSE MODEL CONTRACT",
  "## 4.1 House Model Scope",
  "## 4.2 Floor Arrangement Rule",
  "## 4.3 Routing Model",
  "## 4.4 Flexibility Profiles",
  "## 4.5 Source Data Contract",
  "## 4.6 Collision / Clearance Rules",
  "## 4.7 Multi-Floor Lineage",
  "## 4.8 Implementation Data Contract",
  "## 4.9 Export / Package Mapping",
  "## 4.10 Preliminary Geometry Guard",
  "# PART 5 — MINIMUM TEST OBLIGATIONS",
  "## 5.1 Parser-Level DXF Proof",
  "## 5.2 Source-Data Negative Controls",
  "## 5.3 Package / Lineage Proof",
  "## 5.4 Live / Post-Deploy Gate Hook",
  "## Acceptance Criteria",
  "## Glossary",
  "## Self-Audit",
  "## Revisions"
)
$Missing = @()
foreach ($Heading in $Required) {
  if (-not $Text.Contains($Heading)) { $Missing += $Heading }
}
if ($Missing.Count -gt 0) {
  $Missing | ForEach-Object { "MISSING: $_" }
  throw "AUDIT FAIL — missing $($Missing.Count) of $($Required.Count) required headings"
}
"AUDIT PASS — all $($Required.Count) required headings present in $Doc"
```

---

## Revisions

| Revision | Date | Author | Changes |
|---|---|---|---|
| 1.0 | 2026-05-22 | Omnia + นายท่าน | Initial parts 1 through 3: composite DXF model, generator refactor, layer/overlap rules |
| 2.0 | 2026-05-22 | Omnia + นายท่าน | Fix per-project→per-floor contradiction; add §1.0 Model-vs-View; add PART 4 multi-floor house model contract (scope/arrangement/routing/profiles/source-data/collision/lineage) |
| 2.1 | 2026-05-25 | Codex / อาร์ทีเซีย | Fix stale v1 header and self-audit target; add implementation data contract, export/package mapping, preview-geometry guard, and minimum post-test obligations |

---

## End of PART 1-5 (v2)

```
Decided (no contradiction): SCAFFOLD has ONE canonical house model per
design_run; document exports are VIEWS (many files OK). DXF composition =
ONE composite DXF PER FLOOR — all systems in one floor's modelspace, layer-
separated, toggle to focus. A 2-floor house = 2 floor DXFs in one package,
each tracing to the same model. Split is by FLOOR only, never by discipline,
never whole-project-in-one-file. No Xref. No DWG (MVP). No merge-after.

PART 4 adds the real multi-floor contract: floor scope + arrangement (per-floor
default, side-by-side combined, paperspace layouts), routing model (typed
vertices, risers, circuit IDs, pipe slope), flexibility profiles, source-data
honesty (NEEDS_DATA/PRELIMINARY), collision guards, per-floor lineage, the
implementation data contract, export/package surface, and preview-only guard.

PART 5 now locks minimum parser/source-data/package/post-deploy test obligations.
PART 6 (next round) writes actual test files and implementation handoff. Coverage
stays 0 until implemented + tested + run green — claimed only then.
```
