# SCAFFOLD — DXF Test & Verdict Contract (PART 5)

**Document:** `SCAFFOLD_DXF_TEST_AND_VERDICT_CONTRACT.md`
**Created:** 2026-05-22
**Status:** LOCKED v1.0 — PART 5 of the DXF series (tests + verdicts)
**Follows:** `SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md` (PART 1-4: model + refactor + layers + multi-floor)
**Audience:** Cipher (implementer) + reviewer + CD
**Core rule:** A test with `pytest.skip()` on a CURRENT claim is NOT proof.
            Coverage = source data consumed + parser/live evidence + no skipped current tests.

---

## 0. Completeness Contract (read first — audited at the end)

```
PART 5 turns PART 1-4's PRINCIPLES into ENFORCEABLE tests + a verdict taxonomy.
The Self-Audit (§ end) proves each section exists. If any unchecked, NOT done.

GROUP 1 — OUTPUT CONTRACT (3)
  [ ] 5.1.1 Mode 1 (ZIP + floor DXFs + manifest.json)
  [ ] 5.1.2 Mode 2 (single DXF, floors side-by-side)
  [ ] 5.1.3 Mode trigger rule

GROUP 2 — SOURCE DATA CONTRACT (2)
  [ ] 5.2.1 Source field table
  [ ] 5.2.2 source_status enum

GROUP 3 — GENERATORINPUT CONTRACT (2)
  [ ] 5.3.1 DB→Input mapping spec
  [ ] 5.3.2 mapping test (code)

GROUP 4 — DXF PARSER CONTRACT (2)
  [ ] 5.4.1 parser assertions
  [ ] 5.4.2 parser test (code)

GROUP 5 — FAKE GEOMETRY GUARD (2)
  [ ] 5.5.1 negative test list
  [ ] 5.5.2 negative test (code)

GROUP 6 — VERDICT MATRIX (2)
  [ ] 5.6.1 5-verdict taxonomy
  [ ] 5.6.2 skip≠proof rule + coverage gate

META (3)
  [ ] Completeness Contract (this box)
  [ ] Acceptance Criteria
  [ ] Glossary

TOTAL: 18 required headings + Self-Audit. Audited by grep at end.
```

---

## Why PART 5 Exists (the honest gap it closes)

```
PART 1-4 said the RIGHT principles (per-floor, no-fake, NEEDS_DATA, lineage).
But principles a test can't catch are just prose. External review found:
   - test_dxf_one_house_contract.py uses pytest.skip on Mode 1/2 → NOT proof
   - no source_status enum to assert
   - no manifest.json contract
   - no parser assertions (version/units/overlap/stack)
   - no negative controls (fake geometry passes silently)
   - only current/future tiers (too coarse — missing PRELIMINARY/NEEDS_DATA/FAIL)

PART 5 makes every principle ENFORCEABLE:
   principle → enum/contract → test that fails when violated → verdict.
   "skip on a current claim" is itself a FAIL condition (§5.6.2).
```

---

# GROUP 1 — OUTPUT CONTRACT

## 5.1.1 Mode 1 — ZIP per House (DEFAULT)

```
The default deliverable for one house = ONE ZIP containing per-floor DXFs +
a manifest. This is "one house, many view files, one lineage."

ZIP STRUCTURE (house_proj123_designrun456.zip):
   dxf/
     floor-1.dxf          # composite DXF for floor 1 (all disciplines, layers)
     floor-2.dxf          # floor 2 (if exists)
     floor-3.dxf          # floor 3 (if exists)
   manifest.json          # the binding contract — proves one house

manifest.json SCHEMA (the binding proof):
   {
     "schema": "scaffold.dxf.manifest/1",
     "project_id": "<uuid>",
     "spec_version": 3,
     "design_run_id": "<uuid>",
     "building_id": "<uuid>",            # MUST be building, NOT design_run_id
     "export_id": "<uuid>",
     "audit_tag": "SCAFFOLD-RUN:<proj>:v3:run<run>:exp<exp>",
     "floor_count": 2,
     "floors": [
       {
         "floor_number": 1,
         "floor_id": "<uuid>",
         "level_z_mm": 0,
         "floor_to_floor_height_mm": 3000,
         "dxf_file": "dxf/floor-1.dxf",
         "sha256": "<hash of that dxf>",
         "source_status": "verified",     # enum §5.2.2
         "disciplines": ["architecture", "electrical", "sanitary"]
       },
       { "floor_number": 2, ... }
     ]
   }

RULES (each becomes a test):
   - floor_count == len(floors) == number of dxf/ files
   - every floors[].dxf_file exists in the ZIP
   - every floors[].sha256 matches the actual file hash (integrity)
   - building_id present AND != design_run_id
   - audit_tag matches Canonical §1.5 format
   - all floors share the same project/spec/design_run (one house)
```

## 5.1.2 Mode 2 — Single DXF, Floors Side-by-Side (OPTIONAL)

```
When a single file is explicitly requested. Floors placed side-by-side,
NEVER stacked at the same coordinates.

LAYOUT (one DXF, one modelspace):
   Floor 1 at origin (0,0)
   Floor 2 at (floor1_width + GAP, 0)        GAP = 5000 mm (locked)
   Floor 3 at (2*(width+GAP), 0)
   + a TEXT label above each region: "FLOOR 1", "FLOOR 2", "FLOOR 3"
   + (optional) paperspace layouts FLOOR-1/2/3/COMPOSITE

RULES (each becomes a test):
   - bbox(floor_i) and bbox(floor_j) do NOT intersect for i != j
   - horizontal gap between adjacent floor bboxes >= 5000 mm
   - one "FLOOR N" label text entity per floor region
   - XDATA carries floor:N per region (lineage §4.7)
   - single modelspace (no per-floor file)

FORBIDDEN (test must FAIL if seen):
   - two floors drawn at overlapping coordinates (stacking) → FAIL
```

## 5.1.3 Mode Trigger Rule (when to use which)

```
DECISION TABLE:

Condition                                   → Mode
─────────────────────────────────────────────────────────────
Default (no override)                        → Mode 1 (ZIP per floor)
Caller requests single_file=true             → Mode 2 (side-by-side)
floor_count == 1                             → Mode 1 ZIP with 1 dxf
                                               (or Mode 2 trivially = same)
floor_count > 3                              → UNSUPPORTED → NEEDS_DATA
                                               (Level 2 caps at 3 floors)
Missing per-floor footprint for a floor      → that floor = NEEDS_DATA;
                                               ZIP still emitted for valid floors

RULES (test):
   - request with no flag → ZIP (Mode 1)
   - single_file flag → single DXF (Mode 2)
   - 4+ floors → raises/returns NEEDS_DATA, does NOT silently truncate
   - never emit Mode 2 by stacking (use side-by-side or refuse)
```

---

# GROUP 2 — SOURCE DATA CONTRACT

## 5.2.1 Source Field Table (what counts as real data)

```
For each drawable thing: the SOURCE that makes it "verified". No source = no
construction-grade claim (R5). This table is the line between real and faked.

Drawable              Required source (verified)          If missing
──────────────────────────────────────────────────────────────────────────
Floor footprint       building.floors[].footprint polygon  needs_data
Room boundary         room.polygon / w×l + position        needs_data
Wall segment          wall geometry OR derived from rooms  preliminary (derived)
Opening (door/window) Opening model (wall_side+offset)     needs_data (no schematic
                                                           claim as verified)
Stair shaft           building.stair_shaft (x,y)           needs_data
Riser zone (cross-fl) building.riser_zones[] aligned       needs_data
Electrical route      route vertices (typed) + device pos  needs_data / preliminary
  - waypoint/turn/junction/home_run/riser_up/down
Pipe route            route + slope + fixture connection   needs_data / preliminary
  - slope/direction/cleanout/vent
Site boundary         site.boundary polygon                preliminary (rect assume)
Roof plane            roof model (pitch/ridge)             needs_data
Footing               civil.footing schedule               verified (schedule) /
                                                           needs_data (plan layout)

RULE: a generator MUST classify each region's source_status from this table.
   It may NOT mark "verified" without the verified-source present.
```

## 5.2.2 source_status Enum (the enforceable marker)

```python
# src/backend/app/services/dxf/source_status.py
from enum import Enum

class SourceStatus(str, Enum):
    VERIFIED = "verified"        # real source present + consumed → construction-grade
    PRELIMINARY = "preliminary"  # drawn from derivation/heuristic → preview only
    NEEDS_DATA = "needs_data"    # source missing → cannot draw construction-grade

# Carried per floor (manifest) AND per region/discipline (XDATA on a marker).
# Tests assert this enum is set HONESTLY against §5.2.1.
```

```
ENFORCEMENT RULES (each a test):
   - source_status is one of exactly these 3 values (enum, not free text)
   - if Opening model absent → openings region source_status != "verified"
   - if riser_zones absent on a 3-floor → vertical routes != "verified"
   - manifest floors[].source_status reflects the worst region on that floor
     (one needs_data region → floor is at best "preliminary", never "verified")
```

---

# GROUP 3 — GENERATORINPUT CONTRACT

## 5.3.1 DB → Input Mapping Spec

```
The model must map from real DB rows into typed inputs — NOT dumped loosely
into spec_json. PART 1-4 referenced these types; here is the mapping contract.

TYPES (already begun in code per review — lock their shape):
   DXFCompositionInput:
       project_id, spec_version, design_run_id, building_id, export_id
       floor_count: int
       floors: list[DXFFloorInput]
       mode: "zip" | "single"          # from trigger §5.1.3
   DXFFloorInput:
       floor_id, floor_number, level_z_mm, floor_to_floor_height_mm
       footprint: polygon | None
       rooms: list[...]
       routes: list[DXFRouteInput]
       source_status: SourceStatus
   DXFRouteInput:
       route_id (e.g., CCT-01 / CW-01)
       discipline: "electrical" | "sanitary"
       vertices: list[{x, y, kind}]    # kind ∈ waypoint/turn/junction/
                                       #        home_run/riser_up/riser_down
       attributes: {slope?, diameter?, direction?, ...}
       source_status: SourceStatus

MAPPING RULES (each a test, fixing the review's concerns):
   - dxf_composition.floor_count == real number of building floors (DB)
   - every floor has floor_id, floor_number, level_z_mm, footprint, rooms
   - building_id comes from building/house row, NOT design_run_id  ← explicit
   - source_status set per §5.2 (verified only if source present)
   - data lands in TYPED fields, not loose spec_json
```

## 5.3.2 Mapping Test (code)

```python
# src/backend/tests/dxf/test_dxf_mapping.py
"""Verify DB → DXFCompositionInput mapping is correct + typed (not loose).

These are CURRENT tests — if mapping isn't implemented, they FAIL (no skip).
A skipped mapping test does NOT count as proof (§5.6.2).
"""
import pytest

from app.services.exports import _map_dxf_composition  # the real mapper
from app.services.dxf.source_status import SourceStatus


pytestmark = pytest.mark.current  # CURRENT claim — must run, not skip


def test_floor_count_matches_building(two_floor_design_run):
    """floor_count == real floors in the building (not guessed)."""
    comp = _map_dxf_composition(two_floor_design_run)
    assert comp.floor_count == 2
    assert len(comp.floors) == 2


def test_building_id_is_not_design_run_id(two_floor_design_run):
    """building_id must come from the building, NOT be the design_run_id."""
    comp = _map_dxf_composition(two_floor_design_run)
    assert comp.building_id is not None
    assert comp.building_id != comp.design_run_id, \
        "building_id was wrongly set to design_run_id"


def test_every_floor_has_required_fields(two_floor_design_run):
    comp = _map_dxf_composition(two_floor_design_run)
    for f in comp.floors:
        assert f.floor_id is not None
        assert f.floor_number in (1, 2, 3)
        assert f.level_z_mm is not None
        assert f.rooms, "floor has no rooms"
        # footprint may be None → then source_status must reflect it
        if f.footprint is None:
            assert f.source_status == SourceStatus.NEEDS_DATA


def test_source_status_is_enum(two_floor_design_run):
    comp = _map_dxf_composition(two_floor_design_run)
    for f in comp.floors:
        assert isinstance(f.source_status, SourceStatus)


def test_no_opening_model_means_not_verified(design_run_without_openings):
    """If Opening model absent, openings region must NOT be 'verified'."""
    comp = _map_dxf_composition(design_run_without_openings)
    # find the floor; its source_status cannot be verified if openings missing
    for f in comp.floors:
        assert f.source_status != SourceStatus.VERIFIED, \
            "claimed verified without Opening model"


def test_data_is_typed_not_loose_spec_json(two_floor_design_run):
    """Routes/floors live in typed fields, not dumped in spec_json."""
    comp = _map_dxf_composition(two_floor_design_run)
    # typed access must work:
    assert hasattr(comp, "floors")
    assert all(hasattr(f, "routes") for f in comp.floors)
```

---

# GROUP 4 — DXF PARSER CONTRACT

## 5.4.1 Parser Assertions (beyond "file opens")

```
A DXF is PROVEN only by parsing with ezdxf and asserting structure — never by
magic bytes or "it opened." Required assertions:

FUNDAMENTALS
   - ezdxf.readfile() succeeds (real parse, not byte check)
   - doc.dxfversion == "AC1024" (R2010)
   - doc.header["$INSUNITS"] == 4 (mm)

LAYERS
   - every canonical layer present (BIM Convention / PART 3 §3.1)
   - NO entities on layer "0" (forbidden by convention)
   - NO drawable entities on "DEFPOINTS" except the audit marker point

LINEAGE
   - XDATA "SCAFFOLD" present with audit_tag matching §1.5
   - (multi-floor) XDATA carries floor:N

GEOMETRY (composite correctness)
   - room polygons (A-ROOM/A-WALL) do NOT overlap each other (within a floor)
   - (Mode 2) floor bounding boxes do NOT intersect (no stacking)
   - electrical/sanitary symbols' points lie INSIDE a room polygon
     (right overlap) — IF source data present; else region is needs_data

ROUTING
   - each route polyline has typed vertices (not a bare line)
   - a route claiming "verified" has device/fixture endpoints present
```

## 5.4.2 Parser Test (code, ezdxf/zipfile/json)

```python
# src/backend/tests/dxf/test_dxf_parser.py
"""Parse generated DXF/ZIP and assert structure. CURRENT claims = no skip."""
import json
import hashlib
import zipfile

import ezdxf
import pytest
from shapely.geometry import Polygon, Point   # for overlap/containment


pytestmark = pytest.mark.current


# ── Mode 1: ZIP + manifest ────────────────────────────────────────
def test_mode1_zip_structure(generated_house_zip_path):
    with zipfile.ZipFile(generated_house_zip_path) as z:
        names = z.namelist()
        assert "manifest.json" in names
        manifest = json.loads(z.read("manifest.json"))

        # floor_count consistency
        assert manifest["floor_count"] == len(manifest["floors"])
        dxf_files = [n for n in names if n.startswith("dxf/") and n.endswith(".dxf")]
        assert len(dxf_files) == manifest["floor_count"]

        # building_id != design_run_id
        assert manifest["building_id"] != manifest["design_run_id"]

        # each floor file present + hash matches
        for fl in manifest["floors"]:
            assert fl["dxf_file"] in names
            data = z.read(fl["dxf_file"])
            assert hashlib.sha256(data).hexdigest() == fl["sha256"], \
                f"hash mismatch for {fl['dxf_file']}"

        # audit tag format (Canonical §1.5)
        import re
        assert re.match(
            r"^SCAFFOLD-RUN:[\w-]+:v\d+:run[\w-]+:exp[\w-]+$",
            manifest["audit_tag"],
        )


def _load_dxf_from_zip(zip_path, inner):
    import io
    with zipfile.ZipFile(zip_path) as z:
        raw = z.read(inner)
    return ezdxf.read(io.StringIO(raw.decode("utf-8")))


# ── Fundamentals + layers ─────────────────────────────────────────
def test_dxf_fundamentals(generated_house_zip_path):
    doc = _load_dxf_from_zip(generated_house_zip_path, "dxf/floor-1.dxf")
    assert doc.dxfversion == "AC1024"
    assert doc.header.get("$INSUNITS") == 4


def test_no_entities_on_layer_zero(generated_house_zip_path):
    doc = _load_dxf_from_zip(generated_house_zip_path, "dxf/floor-1.dxf")
    msp = doc.modelspace()
    on_zero = [e for e in msp if e.dxf.layer == "0"]
    assert not on_zero, f"{len(on_zero)} entities on forbidden layer 0"


def test_canonical_layers_present(generated_house_zip_path):
    doc = _load_dxf_from_zip(generated_house_zip_path, "dxf/floor-1.dxf")
    required = {"A-WALL", "A-ROOM", "A-DIMS", "X-TBLK", "X-NORT"}
    present = set(doc.layers.keys())
    assert required.issubset(present), f"missing layers: {required - present}"


# ── Lineage ───────────────────────────────────────────────────────
def test_xdata_lineage_present(generated_house_zip_path):
    doc = _load_dxf_from_zip(generated_house_zip_path, "dxf/floor-1.dxf")
    msp = doc.modelspace()
    found = False
    for e in msp:
        try:
            xdata = e.get_xdata("SCAFFOLD")
            if xdata:
                found = True
                break
        except Exception:
            continue
    assert found, "no SCAFFOLD XDATA lineage in floor-1.dxf"


# ── Geometry: room non-overlap ────────────────────────────────────
def _room_polygons(doc):
    msp = doc.modelspace()
    polys = []
    for e in msp.query('LWPOLYLINE[layer=="A-ROOM"]'):
        pts = [(p[0], p[1]) for p in e.get_points()]
        if len(pts) >= 3:
            polys.append(Polygon(pts))
    return polys


def test_rooms_do_not_overlap(generated_house_zip_path):
    doc = _load_dxf_from_zip(generated_house_zip_path, "dxf/floor-1.dxf")
    polys = _room_polygons(doc)
    for i in range(len(polys)):
        for j in range(i + 1, len(polys)):
            inter = polys[i].intersection(polys[j]).area
            assert inter < 1.0, f"rooms {i},{j} overlap by {inter} mm²"


# ── Mode 2: floors must not stack ─────────────────────────────────
@pytest.mark.current
def test_mode2_floors_do_not_stack(generated_single_dxf_mode2_path):
    doc = ezdxf.readfile(generated_single_dxf_mode2_path)
    # group entities by floor region via XDATA floor:N, compute bboxes, assert disjoint
    # (implementation detail: bbox per floor region)
    bboxes = _floor_bboxes_by_xdata(doc)   # helper reads floor:N grouping
    floors = sorted(bboxes.keys())
    for a, b in zip(floors, floors[1:]):
        ax2 = bboxes[a][2]   # max-x of floor a
        bx1 = bboxes[b][0]   # min-x of floor b
        assert bx1 - ax2 >= 5000, f"floors {a},{b} gap < 5000mm (stacking risk)"
```

---

# GROUP 5 — FAKE GEOMETRY GUARD (negative controls)

## 5.5.1 Negative Test List (must FAIL when fakery present)

```
These tests prove the suite catches fakery. Each MUST fail if the bad thing
happens (a passing negative control = the guard is broken).

NEG-1  row-packing as construction-grade:
   A schedule/route built by naive row-packing claims source_status=verified.
   → must FAIL (it's preliminary at best).

NEG-2  default door/window without Opening model:
   Openings drawn at guessed positions while Opening model is absent, and
   claimed verified.
   → must FAIL (no Opening model = needs_data, not verified).

NEG-3  3-floor profile without stair_shaft/riser_zones:
   A three_floor house draws aligned risers without the alignment source.
   → must FAIL (cannot claim aligned vertical routing).

NEG-4  route without typed vertices:
   An electrical/sanitary route is a bare polyline (no waypoint/turn/junction).
   → must FAIL (routes require typed vertices §4.3).

NEG-5  silent missing data:
   Source missing, but generator draws something and emits NO NEEDS_DATA marker.
   → must FAIL (missing data must be marked, never silent §4.5).

NEG-6  lineage mismatch in package:
   ZIP contains a DXF whose XDATA project/run differs from the manifest.
   → must FAIL (mixing two houses §4.7).

NEG-7  stacked floors in Mode 2:
   Two floors drawn at overlapping coords.
   → must FAIL (§5.1.2).
```

## 5.5.2 Negative Test (code)

```python
# src/backend/tests/dxf/test_dxf_negative_controls.py
"""Negative controls — each MUST fail when fakery is present.

These are written so a PASS means 'the guard caught it'. They feed crafted-bad
inputs and assert the generator/validator REFUSES or marks honestly.
"""
import pytest

from app.services.dxf.source_status import SourceStatus
from app.services.dxf.validators import validate_composition  # the guard


pytestmark = pytest.mark.current


def test_neg1_rowpacking_not_verified(rowpacked_composition):
    """Row-packed content must not be 'verified'."""
    result = validate_composition(rowpacked_composition)
    assert result.verdict != "PASS", "row-packing wrongly accepted as construction-grade"
    assert any(f.source_status != SourceStatus.VERIFIED
               for f in rowpacked_composition.floors)


def test_neg2_openings_without_model(comp_with_guessed_openings_no_model):
    result = validate_composition(comp_with_guessed_openings_no_model)
    assert result.verdict in ("PRELIMINARY", "NEEDS_DATA", "FAIL")
    assert result.verdict != "PASS", "guessed openings claimed verified"


def test_neg3_threefloor_without_risers(three_floor_comp_no_riser_zones):
    result = validate_composition(three_floor_comp_no_riser_zones)
    assert result.verdict in ("NEEDS_DATA", "FAIL"), \
        "3-floor accepted without riser/stair alignment"


def test_neg4_route_without_typed_vertices(comp_with_bare_route):
    result = validate_composition(comp_with_bare_route)
    assert result.verdict == "FAIL", "bare-line route accepted (no typed vertices)"


def test_neg5_silent_missing_data(comp_missing_data_no_marker):
    """Drawing on missing data WITHOUT a NEEDS_DATA marker = FAIL."""
    result = validate_composition(comp_missing_data_no_marker)
    assert result.verdict == "FAIL", "missing data drawn silently (no NEEDS_DATA)"


def test_neg6_lineage_mismatch_in_zip(zip_with_foreign_floor):
    result = validate_composition(zip_with_foreign_floor)
    assert result.verdict == "FAIL", "package mixed files from different houses"


def test_neg7_mode2_stacked_floors(mode2_comp_stacked):
    result = validate_composition(mode2_comp_stacked)
    assert result.verdict == "FAIL", "stacked floors accepted in Mode 2"
```

```
NOTE: these require crafted-bad FIXTURES (rowpacked_composition, etc.).
Building those fixtures is part of the work — a negative control with no
bad-input fixture is not a real guard.
```

---

# GROUP 6 — VERDICT MATRIX

## 5.6.1 The 5-Verdict Taxonomy

```
Replaces the coarse current/future with a precise verdict per claim:

VERDICT       MEANING                                    WHEN
──────────────────────────────────────────────────────────────────────────
PASS          real source data + generator consumed it   source present,
              + parser/live evidence passed              parsed, asserted ✓
──────────────────────────────────────────────────────────────────────────
PRELIMINARY   drawn, but preview/schematic/heuristic     derived (e.g. rect
              (NOT construction-grade)                    site, schematic route);
                                                         labeled PRELIMINARY
──────────────────────────────────────────────────────────────────────────
NEEDS_DATA    model/table/source insufficient            Opening/riser/footprint
              must add data before it can be drawn        missing
──────────────────────────────────────────────────────────────────────────
FAIL          claim wrong / geometry faked / parse        fakery, stacking,
              failed / lineage wrong / regression         lineage mismatch,
                                                         corrupt file
──────────────────────────────────────────────────────────────────────────
@future       not a current requirement                  has owner + rationale
                                                         + unblock condition
──────────────────────────────────────────────────────────────────────────

PER-FLOOR / PER-REGION:
   Each region (arch/elec/san per floor) gets a verdict.
   Floor verdict = worst region verdict.
   House verdict = worst floor verdict.
   (one FAIL anywhere → house FAIL; one NEEDS_DATA → house at best NEEDS_DATA)
```

## 5.6.2 The skip≠proof Rule + Coverage Gate

```
THE RULE (external review, adopted verbatim in spirit):
   "A test with pytest.skip() on a CURRENT requirement is NOT proof."

ENFORCEMENT:
   1. CURRENT claims (anything not @future) must run — not skip.
      A skipped current test counts as FAIL for coverage, not PASS, not neutral.

   2. @future is the ONLY legitimate skip, and ONLY with:
      - an owner (who will implement)
      - a rationale (why deferred)
      - an unblock condition (what makes it current)
      pytest example:
          @pytest.mark.future  # owner: cipher; unblock: Opening model lands
          def test_opening_placement(): ...

   3. The golden guard (from Test Implementation Plan §10) extends here:
      assert_not_skipped.js already fails CI if a CURRENT suite has skips.
      DXF parser + mapping + negative tests are CURRENT → must not skip.

COVERAGE GATE (when may a DXF claim be called "covered"):
   A claim is PASS (covered) ONLY if ALL:
   ☐ source data present (§5.2) — not derived/guessed
   ☐ generator consumed it (mapping test passes, §5.3)
   ☐ parser asserts the structure (§5.4) — real ezdxf parse
   ☐ negative controls present + failing-correctly (§5.5)
   ☐ NO pytest.skip on the current tests proving it
   ☐ a green CD run with the artifact (ZIP/manifest) attached

   If any unchecked → the claim is PRELIMINARY / NEEDS_DATA / @future, NOT PASS.

THE TABLE CIPHER MAINTAINS (per region, regenerated each CD run):
   | Floor | Region   | source_status | verdict     | evidence        |
   |-------|----------|---------------|-------------|-----------------|
   | 1     | arch     | verified      | PASS        | floor-1.dxf+test|
   | 1     | elec     | preliminary   | PRELIMINARY | schematic note  |
   | 2     | san      | needs_data    | NEEDS_DATA  | —               |
   | all   | openings | needs_data    | NEEDS_DATA  | Opening model   |

   House verdict = worst = NEEDS_DATA (here). Honest by construction.
```

---

## Acceptance Criteria

```
OUTPUT CONTRACT (§5.1)
☐ Mode 1 ZIP: floor DXFs + manifest.json with the §5.1.1 schema
☐ manifest: floor_count==files, hashes match, building_id != design_run_id
☐ Mode 2 single DXF: floors side-by-side, gap >= 5000mm, never stacked
☐ Mode trigger: default ZIP, single_file flag, 4+ floors → NEEDS_DATA

SOURCE DATA (§5.2)
☐ source field table drives every region's status
☐ SourceStatus enum (verified|preliminary|needs_data) — not free text
☐ no verified claim without the verified source present

GENERATORINPUT (§5.3)
☐ DXFCompositionInput/DXFFloorInput/DXFRouteInput typed (not loose spec_json)
☐ mapping test: floor_count real, building_id != design_run_id, fields present
☐ mapping test is CURRENT (no skip)

PARSER (§5.4)
☐ ezdxf parse (not magic bytes); version AC1024; $INSUNITS 4
☐ canonical layers; no entities on layer 0; XDATA lineage
☐ rooms no overlap; Mode 2 floors no stack; symbols in room/zone
☐ parser tests CURRENT (no skip)

FAKE GUARD (§5.5)
☐ 7 negative controls (row-packing, fake openings, no-riser, bare route,
   silent missing, lineage mismatch, stacking)
☐ crafted-bad fixtures exist; each control fails-correctly
☐ negative tests CURRENT (no skip)

VERDICT (§5.6)
☐ 5-verdict taxonomy (PASS/PRELIMINARY/NEEDS_DATA/FAIL/@future)
☐ per-region → floor → house roll-up (worst wins)
☐ skip≠proof enforced (current skip = FAIL for coverage)
☐ coverage gate: PASS only with source+consume+parse+negctrl+no-skip+green CD
☐ verdict table regenerated each CD run

HONEST SCOPE
✗ This is the TEST CONTRACT — implementing the generator/validator is Cipher's work
✗ Coverage is 0 until tests run green (no skip) with real artifacts
✗ Existing test_dxf_one_house_contract.py with skips on Mode 1/2 = NOT proof yet
```

## Glossary

| Term | Meaning |
|---|---|
| **Mode 1** | Default deliverable: ZIP of per-floor DXFs + manifest |
| **Mode 2** | Optional single DXF, floors side-by-side (never stacked) |
| **manifest.json** | The binding contract proving one house, one lineage |
| **source_status** | Enum: verified / preliminary / needs_data |
| **DXFCompositionInput** | Typed input for the whole house (not loose spec_json) |
| **DXFRouteInput** | Typed route with vertices (waypoint/turn/junction/riser) |
| **typed vertex** | A route point with meaning, not a bare line corner |
| **negative control** | A test that must FAIL when fakery is present |
| **PASS** | Real source + consumed + parsed + evidence |
| **PRELIMINARY** | Preview/schematic/heuristic, not construction-grade |
| **NEEDS_DATA** | Source insufficient; add data before drawing |
| **FAIL** | Faked/wrong/corrupt/regression/skipped-current |
| **@future** | Not current; needs owner + rationale + unblock |
| **skip≠proof** | A skipped current test is FAIL for coverage, not proof |
| **coverage gate** | The 6 conditions that let a claim be called PASS |

---

## Self-Audit (machine-checked — run this)

```bash
# scripts/verify/audit_dxf_test_contract.sh
set -uo pipefail
DOC="SCAFFOLD_DXF_TEST_AND_VERDICT_CONTRACT.md"
required=(
"## 0. Completeness Contract"
"## 5.1.1 Mode 1"
"## 5.1.2 Mode 2"
"## 5.1.3 Mode Trigger"
"## 5.2.1 Source Field Table"
"## 5.2.2 source_status Enum"
"## 5.3.1 DB"
"## 5.3.2 Mapping Test"
"## 5.4.1 Parser Assertions"
"## 5.4.2 Parser Test"
"## 5.5.1 Negative Test List"
"## 5.5.2 Negative Test"
"## 5.6.1 The 5-Verdict"
"## 5.6.2 The skip"
"## Acceptance Criteria"
"## Glossary"
)
miss=0
for h in "${required[@]}"; do
  grep -qF "$h" "$DOC" || { echo "MISSING: $h"; miss=$((miss+1)); }
done
echo "missing=$miss of ${#required[@]}"
[ "$miss" -eq 0 ] && echo "AUDIT PASS" || echo "AUDIT FAIL"
[ "$miss" -eq 0 ]
```

---

## Revisions

| Revision | Date | Author | Changes |
|---|---|---|---|
| 1.0 | 2026-05-22 | Omnia + นายท่าน | PART 5: output/source/input/parser/fake-guard/verdict contracts; skip≠proof |

---

## End of PART 5

```
PART 5 turns PART 1-4's principles into ENFORCEABLE tests:

   Output    → Mode 1 ZIP + manifest.json + Mode 2 side-by-side, trigger rule
   Source    → field table + source_status enum (verified/preliminary/needs_data)
   Input     → typed DXFCompositionInput, mapping test (building_id != design_run_id)
   Parser    → real ezdxf assertions (version/units/layer/XDATA/overlap/stack/zone)
   FakeGuard → 7 negative controls that FAIL on fakery
   Verdict   → PASS/PRELIMINARY/NEEDS_DATA/FAIL/@future + skip≠proof + coverage gate

The line external review drew, now locked:
   "A skipped current test is not proof."
   A claim is PASS only with source + consume + parse + negative-controls +
   no-skip + a green CD run with the real artifact.

PART 6 (next round): verify-first scripts for the DXF pipeline (read real DB
mapping + real generated artifacts) — same pattern as the Test Implementation Plan.
Coverage stays 0 until these run green, unskipped, with artifacts.
```
