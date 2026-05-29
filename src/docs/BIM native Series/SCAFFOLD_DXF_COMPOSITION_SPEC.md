# SCAFFOLD — DXF Composition Spec (Single-File, Composite) PART 1-3

**Document:** `SCAFFOLD_DXF_COMPOSITION_SPEC.md`
**Created:** 2026-05-22
**Status:** LOCKED v1.0 — PART 1-3 (model + refactor + overlap). PART 4-6 (tests) next round.
**Audience:** Cipher (implementer) + นายท่าน + reviewer
**References (no guessing):** Implementation Guide (tier), Canonical (layer/audit/marker),
            uploaded handoff (real generators), web-verified ezdxf behavior
**Decides:** SCAFFOLD outputs ONE DXF, composite modelspace, layer-separated. No Xref. No DWG (MVP).

---

## 0. Completeness Contract (read first — audited at the end)

```
This document promises EXACTLY these sections. The Self-Audit (§ end) proves
each exists. If any is unchecked, the document is NOT done — no "done" claim.

PART 1 — COMPOSITION MODEL (6)
  [ ] 1.1 modelspace-one-layer explained (plain language)
  [ ] 1.2 why NOT Xref (reason + verification)
  [ ] 1.3 why NOT DWG now (reason)
  [ ] 1.4 why NOT merge-after (XDATA loss = R6 breach)
  [ ] 1.5 AutoCAD example (toggle layer E)
  [ ] 1.6 LOCKED decisions box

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

META (3)
  [ ] Completeness Contract (this box)
  [ ] Acceptance Criteria
  [ ] Glossary

TOTAL: 19 required headings + Self-Audit. Audited by grep at the end.
```

---

# PART 1 — COMPOSITION MODEL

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
│ 1. Output: ONE DXF file per project (R2010 / AC1024)         │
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
   7. Save ONE DXF.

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

## Acceptance Criteria

```
COMPOSITION (PART 1)
☐ Output is ONE DXF per FLOOR (multi-floor = multiple files, by floor only)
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

WHAT THIS DOC DOES NOT CLAIM (honest scope):
✗ Tests are NOT in this doc — PART 4-6 next round (DXF test, PDF pair, verify)
✗ Content completeness (door/device placement) = separate FUTURE tier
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

---

## Self-Audit (machine-checked completeness — run this)

```bash
# scripts/verify/audit_dxf_composition_spec.sh
# Proves every promised section exists. Cipher/CI runs this.
set -uo pipefail
DOC="SCAFFOLD_DXF_COMPOSITION_SPEC.md"
required=(
  "## 1.1 One Modelspace"
  "## 1.2 Why NOT Xref"
  "## 1.3 Why NOT DWG"
  "## 1.4 Why NOT Merge-After"
  "## 1.5 AutoCAD Example"
  "## 1.6 LOCKED Decisions"
  "## 2.1 The \"Layer Contributor\""
  "## 2.2 The CompositeAssembler"
  "## 2.3 Logic Reuse Map"
  "## 2.4 Tier Classification"
  "## 2.5 Code Skeleton"
  "## 3.1 Layer Naming"
  "## 3.2 Layer-per-Discipline"
  "## 3.3 Z-Order"
  "## 3.4 Geometry Coordinate Rules"
  "## 3.5 Title Block vs Viewport"
  "## Acceptance Criteria"
  "## Glossary"
  "## 0. Completeness Contract"
)
miss=0
for h in "${required[@]}"; do
  if ! grep -qF "$h" "$DOC"; then echo "MISSING: $h"; miss=$((miss+1)); fi
done
echo "missing=$miss of ${#required[@]}"
[[ "$miss" -eq 0 ]] && echo "AUDIT PASS — all 19 sections present" || echo "AUDIT FAIL"
[[ "$miss" -eq 0 ]]
```

---

## Revisions

| Revision | Date | Author | Changes |
|---|---|---|---|
| 1.0 | 2026-05-22 | Omnia + นายท่าน | PART 1-3: composite DXF model, generator refactor, layer/overlap rules |

---

## End of PART 1-3

```
Decided: SCAFFOLD emits ONE composite DXF per floor — all systems in one
modelspace, separated by layer, toggle to focus. No Xref (team tool, and
DXF-as-Xref is unsupported anyway). No DWG for MVP. No merge-after (it strips
the audit tag). Generators become layer contributors reusing existing logic;
only their output target changes (PRODUCT-FIX).

PART 4-6 (next round): DXF composition test, PDF pair test, verify-first script.
Coverage stays 0 until implemented + tested + run green — claimed only then.
```
