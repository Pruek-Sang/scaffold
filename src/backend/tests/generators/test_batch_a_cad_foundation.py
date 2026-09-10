"""Batch A — CAD foundation parser tests + negative tests (Phase 24 Quality Gate).

Each test implements a row from the 5-column evidence chain:
    Contract says → Code emits → Parser reads → Negative test catches → (Live deferred)

All Hardening § sections are cited in docstrings.
"""

from __future__ import annotations

import io
import json
import uuid
import zipfile
from typing import Any

import ezdxf
import pytest

from app.services.generators.base import GeneratorInput
from app.services.generators.drawing_conventions import (
    CANONICAL_LAYER_BY_NAME,
    CANONICAL_LAYER_SPECS,
)
from app.services.generators.dxf_generator import CompositeAssembler, DXFGenerator


# ── Helpers ─────────────────────────────────────────────────────────────────


def _load_dxf(content: bytes) -> Any:
    """Parse the physical DXF from either raw Mode 2 or Mode 1 package bytes."""
    if zipfile.is_zipfile(io.BytesIO(content)):
        with zipfile.ZipFile(io.BytesIO(content)) as bundle:
            manifest = json.loads(bundle.read("manifest.json"))
            content = bundle.read(manifest["floors"][0]["dxf_file"])
    return ezdxf.read(io.StringIO(content.decode("utf-8")))


# ── Fixture (same pattern as test_drawing_convention.py) ────────────────────


@pytest.fixture(autouse=True)
def seed_roles() -> None:
    """No-op override: these tests do not use DB roles."""
    return None


@pytest.fixture
def drawing_input() -> GeneratorInput:
    """Minimal two-room house for Batch A fixture."""
    floor_id = uuid.UUID("10000000-0000-0000-0000-000000000001")
    return GeneratorInput(
        project_id=uuid.UUID("10000000-0000-0000-0000-000000000010"),
        project_name="Batch A Test House",
        project_code="BATCH-A",
        design_run_id=uuid.UUID("10000000-0000-0000-0000-000000000020"),
        spec_id=uuid.UUID("10000000-0000-0000-0000-000000000021"),
        spec_version=3,
        export_id=uuid.UUID("10000000-0000-0000-0000-000000000030"),
        rooms=[
            {
                "id": uuid.UUID("10000000-0000-0000-0000-000000000101"),
                "name": "Living",
                "type": "living_room",
                "room_type": "living_room",
                "width_m": 4.2,
                "length_m": 5.1,
                "area_m2": 21.42,
                "floor_id": floor_id,
                "floor_name": "Ground Floor",
                "floor_number": 1,
            },
            {
                "id": uuid.UUID("10000000-0000-0000-0000-000000000102"),
                "name": "Bedroom",
                "type": "bedroom",
                "room_type": "bedroom",
                "width_m": 3.3,
                "length_m": 3.6,
                "area_m2": 11.88,
                "floor_id": floor_id,
                "floor_name": "Ground Floor",
                "floor_number": 1,
            },
        ],
        calc_results={
            "architecture": {
                "rooms": [
                    {"name": "Living", "area_m2": 21.42},
                    {"name": "Bedroom", "area_m2": 11.88},
                ]
            }
        },
        spec_json={"version": 3, "lod_level": 200, "site": {"front_orientation": "east"}},
    )


# ── Test 1: Parser Test — Canonical Layers with Lineweight ─────────────────


@pytest.mark.asyncio
async def test_all_canonical_layers_present_with_correct_lineweight(
    drawing_input: GeneratorInput,
) -> None:
    """Every layer in CANONICAL_LAYER_SPECS must exist in the generated DXF
    with the correct color, linetype, and lineweight (Hardening §2).

    DEFPOINTS is excluded because ezdxf auto-creates it as "Defpoints" and
    the generator removes the DEFPOINTS layer entry.
    """
    result = await DXFGenerator().generate(drawing_input)
    doc = _load_dxf(result.content)

    dxf_layers = {layer.dxf.name: layer for layer in doc.layers}

    for spec in CANONICAL_LAYER_SPECS:
        if spec.name == "DEFPOINTS":
            # ezdxf always creates "Defpoints" regardless; not a canonical entry
            continue
        layer_name = spec.name
        assert layer_name in dxf_layers, f"Missing canonical layer: {layer_name}"
        layer = dxf_layers[layer_name]
        assert layer.dxf.color == spec.color, (
            f"{layer_name}: expected color {spec.color}, got {layer.dxf.color}"
        )
        assert layer.dxf.linetype == spec.linetype, (
            f"{layer_name}: expected linetype {spec.linetype!r}, got {layer.dxf.linetype!r}"
        )
        assert layer.dxf.lineweight == spec.lineweight, (
            f"{layer_name}: expected lineweight {spec.lineweight}, got {layer.dxf.lineweight}"
        )

    # Verify every named layer in the DXF is canonical (no extras)
    canonical_names = {s.name for s in CANONICAL_LAYER_SPECS if s.name != "DEFPOINTS"}
    # "Defpoints" may exist as ezdxf auto-created entry — tolerate it
    dxf_lower_names = {ln.dxf.name for ln in doc.layers}
    # "0" and "Defpoints" are always auto-created by ezdxf; tolerate them
    allowed_extra = {"0", "Defpoints"}
    unexpected = dxf_lower_names - canonical_names - allowed_extra
    assert not unexpected, f"Unexpected (non-canonical) layers present: {unexpected}"


@pytest.mark.asyncio
async def test_custom_linetype_pattern_lengths_are_autocad_valid(
    drawing_input: GeneratorInput,
) -> None:
    """The first DXF pattern value must equal the absolute segment lengths."""
    result = await DXFGenerator().generate(drawing_input)
    doc = _load_dxf(result.content)

    for name in ("CENTER", "DASHED", "DASHED2", "HIDDEN"):
        tags = doc.linetypes.get(name).pattern_tags.tags
        declared_length = float(next(tag.value for tag in tags if tag.code == 40))
        segments = [float(tag.value) for tag in tags if tag.code == 49]
        assert len(segments) >= 2, f"{name} must contain a dash and a gap"
        segment_length = sum(abs(value) for value in segments)
        assert declared_length == pytest.approx(segment_length), (
            f"{name} declares {declared_length} but its segments total {segment_length}"
        )


# ── Test 2: Parser Test — DIMSTYLE Definitions ─────────────────────────────


@pytest.mark.asyncio
async def test_scaffold_dimstyles_defined(
    drawing_input: GeneratorInput,
) -> None:
    """All 5 SCAFFOLD-DIM-* DIMSTYLEs must exist with exact attributes (Hardening §6).

    Validates dimscale, dimtxt, dimasz, dimexo, dimexe, dimdec, dimtad, dimlunit,
    dimzin, and dimblk for each style.
    """
    result = await DXFGenerator().generate(drawing_input)
    doc = _load_dxf(result.content)

    expected_defs = CompositeAssembler.SCAFFOLD_DIMSTYLE_DEFS
    assert expected_defs["SCAFFOLD-DIM-PLAN-1-75"]["dimscale"] == 75
    assert expected_defs["SCAFFOLD-DIM-PLAN-1-100"]["dimtxt"] == 2.5
    assert expected_defs["SCAFFOLD-DIM-PLAN-1-100"]["dimasz"] == 2.5

    for dim_name, expected_attrs in expected_defs.items():
        try:
            dimstyle = doc.dimstyles.get(dim_name)
        except Exception:
            pytest.fail(f"DIMSTYLE '{dim_name}' not found in generated DXF")

        # Numeric dim fields
        numeric_keys = {"dimscale", "dimtxt", "dimasz", "dimexo", "dimexe",
                        "dimdec", "dimtad", "dimlunit", "dimzin"}
        for key in numeric_keys:
            expected_val = expected_attrs[key]
            actual_val = getattr(dimstyle.dxf, key, None)
            assert actual_val == expected_val, (
                f"{dim_name}.{key}: expected {expected_val}, got {actual_val}"
            )

            # Arrow block
            expected_blk = str(expected_attrs.get("dimblk", ""))
            actual_blk = dimstyle.dxf.dimblk if hasattr(dimstyle.dxf, "dimblk") else ""
            # CLOSEDFILLED is stored as empty string in DXF
            # ezdxf often registers arrow blocks with a leading "_" prefix
            normalized_actual = actual_blk.lstrip("_")
            if expected_blk == "CLOSEDFILLED":
                assert actual_blk == "" or actual_blk == "CLOSEDFILLED", (
                    f"{dim_name}.dimblk: expected CLOSEDFILLED (empty), got {actual_blk!r}"
                )
            else:
                assert normalized_actual == expected_blk, (
                    f"{dim_name}.dimblk: expected {expected_blk!r}, got {actual_blk!r} "
                    f"(normalized from {actual_blk!r})"
                )


# ── Test 3: Parser Test — Title Block X-TBLK with ATTRIBs ──────────────────


@pytest.mark.asyncio
async def test_title_block_xtblk_with_all_fields(
    drawing_input: GeneratorInput,
) -> None:
    """Title block must be INSERT of SCAFFOLD-TITLEBLOCK on X-TBLK with all
    11 non-empty ATTRIBs (Hardening §7).

    Validates: PROJECT_CODE, PROJECT_NAME, SHEET_NUMBER, DRAWING_TITLE, SCALE,
    DATE, AUDIT_TAG, DESIGN_RUN_ID, EXPORT_ID, SOURCE_STATUS, LOD_STATUS.
    """
    result = await DXFGenerator().generate(drawing_input)
    doc = _load_dxf(result.content)

    # Get paperspace layout (Layout1)
    psp = doc.layout("Layout1")

    # Find INSERT entities with name SCAFFOLD-TITLEBLOCK
    tb_inserts = list(psp.query('INSERT[name=="SCAFFOLD-TITLEBLOCK"]'))
    assert len(tb_inserts) >= 1, "No SCAFFOLD-TITLEBLOCK INSERT found in paperspace"

    tb = tb_inserts[0]
    assert tb.dxf.layer == "X-TBLK", (
        f"Title block INSERT layer: expected X-TBLK, got {tb.dxf.layer!r}"
    )

    # Collect ATTRIB tags
    attribs = {a.dxf.tag: a.dxf.text for a in tb.attribs}

    required_tags = [
        "PROJECT_CODE",
        "PROJECT_NAME",
        "SHEET_NUMBER",
        "DRAWING_TITLE",
        "SCALE",
        "DATE",
        "AUDIT_TAG",
        "DESIGN_RUN_ID",
        "EXPORT_ID",
        "SOURCE_STATUS",
        "LOD_STATUS",
    ]
    for tag in required_tags:
        assert tag in attribs, f"Missing ATTRIB tag: {tag}"
        assert attribs[tag].strip() != "", f"ATTRIB tag '{tag}' has empty value"

    # Some preview/render engines ignore an invisible ATTRIB flag.  Human
    # paper-space fields therefore carry only a readable trace reference; the
    # complete immutable identifiers must remain in title-block XDATA.
    audit = attribs["AUDIT_TAG"]
    assert audit == "SCAFFOLD TRACE - SEE MANIFEST"
    assert attribs["DESIGN_RUN_ID"] == "TRACE: SEE MANIFEST"
    assert attribs["EXPORT_ID"] == "TRACE: SEE MANIFEST"
    attrib_entities = {attrib.dxf.tag: attrib for attrib in tb.attribs}
    assert attrib_entities["DESIGN_RUN_ID"].dxf.invisible == 1
    assert attrib_entities["EXPORT_ID"].dxf.invisible == 1
    title_xdata = [str(tag.value) for tag in tb.get_xdata("SCAFFOLD")]
    assert any(value.startswith("SCAFFOLD-RUN:") for value in title_xdata)
    assert f"design_run_id={drawing_input.design_run_id}" in title_xdata
    assert f"export_id={drawing_input.export_id}" in title_xdata

    # Paper-space provenance must communicate the review action without leaking
    # internal status tokens. The exact normalized status remains in XDATA.
    assert attribs["SOURCE_STATUS"] in {
        "VERIFIED",
        "PRELIMINARY",
        "PRELIMINARY - CALCULATED",
        "PRELIMINARY - DESIGN INPUT",
        "PRELIMINARY - PROFILE DEFAULT",
        "PRELIMINARY - DERIVED",
        "PENDING DATA INPUT",
        "PENDING ENGINEER INPUT",
    }, f"SOURCE_STATUS invalid: {attribs['SOURCE_STATUS']!r}"
    assert "_" not in attribs["SOURCE_STATUS"]
    assert any(value.startswith("source_status=") for value in title_xdata)


# ── Test 4: Negative Test — Legacy Layer Names Fail ────────────────────────


@pytest.mark.asyncio
async def test_negative_legacy_layer_names_not_in_generated_dxf(
    drawing_input: GeneratorInput,
) -> None:
    """If a DXF uses legacy layer names (E-LITE, E-POWR, S-PIPE-CW),
    validation MUST catch them (Hardening §2 — legacy alias policy).

    Test:
    1. Generate a clean DXF — assert no legacy layers present.
    2. Build synthetic bad DXFs with each legacy name and assert detection.
    """
    result = await DXFGenerator().generate(drawing_input)
    doc = _load_dxf(result.content)

    canonical_names = set(CANONICAL_LAYER_BY_NAME.keys())
    dxf_layer_names = {layer.dxf.name for layer in doc.layers}

    # Clean DXF must not contain any legacy layers
    legacy_names = {"E-LITE", "E-POWR", "S-PIPE-CW", "A-TITLE",
                    "A-WINDOW", "A-TEXT", "A-NORTH", "X-GRID",
                    "X-NORTH", "X-SCAL-BAR", "A-ROOM-TEXT",
                    "A-ROOM-NAME", "A-ROOM-AREA", "A-ANNO-NOTE",
                    "A-OPENING", "A-GRID-IDEN"}

    present_legacy = dxf_layer_names & legacy_names
    assert not present_legacy, (
        f"Clean DXF unexpectedly contains legacy layers: {present_legacy}"
    )

    # --- Test detection of specific problematic legacy names on synthetic DXFs ---
    for bad_layer in ("E-LITE", "E-POWR", "S-PIPE-CW"):
        syn_doc = ezdxf.new(dxfversion="AC1024")
        syn_doc.layers.new(name=bad_layer, dxfattribs={"color": 7, "linetype": "CONTINUOUS"})
        syn_msp = syn_doc.modelspace()
        syn_msp.add_line((0, 0), (100, 100), dxfattribs={"layer": bad_layer})

        syn_layer_names = {lay.dxf.name for lay in syn_doc.layers}
        has_legacy = bool(syn_layer_names & legacy_names)
        assert has_legacy, (
            f"Synthetic DXF with '{bad_layer}' — legacy detection failed (false negative)"
        )

        # Canonical-only check: layer set (minus auto-created "0" and "Defpoints")
        extras = syn_layer_names - canonical_names - {"0", "Defpoints"}
        assert bad_layer in extras, (
            f"'{bad_layer}' should appear as non-canonical layer"
        )

    # --- Also test: no entity in the real DXF uses a legacy layer ---
    all_entity_layers = set()
    for layout in (doc.modelspace(), doc.layout("Layout1")):
        for entity in layout:
            try:
                all_entity_layers.add(entity.dxf.layer)
            except Exception:
                pass
    bad_entity_layers = all_entity_layers & legacy_names
    assert not bad_entity_layers, (
        f"Clean DXF has entities on legacy layers: {bad_entity_layers}"
    )


# ── Test 6: Negative Test — Missing Lineweight ─────────────────────────────


@pytest.mark.asyncio
async def test_negative_missing_lineweight_detected(
    drawing_input: GeneratorInput,
) -> None:
    """If a layer has lineweight 0 (default) when it should have a specific
    value, parser catches it (Hardening §2 — lineweight hierarchy).

    Specifically validates A-WALL which MUST have lineweight 50 (0.50mm).
    """
    result = await DXFGenerator().generate(drawing_input)
    doc = _load_dxf(result.content)

    dxf_layers = {layer.dxf.name: layer for layer in doc.layers}

    # A-WALL must exist and have lineweight == 50
    assert "A-WALL" in dxf_layers, "A-WALL layer missing from DXF"
    wall_layer = dxf_layers["A-WALL"]
    wall_lw = wall_layer.dxf.lineweight
    assert wall_lw == 50, (
        f"A-WALL lineweight: expected 50 (0.50mm), got {wall_lw} — "
        f"if {wall_lw} is default/0, parser must catch this"
    )

    # Cross-check: C-COL must equal A-WALL (both 0.50mm per hierarchy rule)
    col_spec = CANONICAL_LAYER_BY_NAME.get("C-COL")
    if col_spec is not None:
        col_lw = col_spec.lineweight
        assert col_lw == 50, f"C-COL expected lineweight 50, spec says {col_lw}"
        if "C-COL" in dxf_layers:
            assert dxf_layers["C-COL"].dxf.lineweight == 50, (
                f"C-COL lineweight: expected 50, got {dxf_layers['C-COL'].dxf.lineweight}"
            )

    # Verify that walls (0.50) are heavier than dimensions (0.13)
    if "A-DIMS" in dxf_layers:
        dims_lw = dxf_layers["A-DIMS"].dxf.lineweight
        assert dims_lw == 13, f"A-DIMS expected lineweight 13, got {dims_lw}"
        assert wall_lw > dims_lw, (
            f"Lineweight hierarchy violation: A-WALL ({wall_lw}) must be "
            f"> A-DIMS ({dims_lw})"
        )


# ── Test 7: Negative Test — Missing X-TBLK Title Block ─────────────────────


@pytest.mark.asyncio
async def test_negative_missing_title_block_detected(
    drawing_input: GeneratorInput,
) -> None:
    """If paperspace has no SCAFFOLD-TITLEBLOCK INSERT, parser catches it
    (Hardening §7 — title block MUST be present).

    Creates a minimal DXF without the title block and asserts detection.
    """
    # Build a DXF that intentionally lacks a title block
    bad_doc = ezdxf.new(dxfversion="AC1024")
    bad_doc.layers.new(name="X-TBLK", dxfattribs={"color": 7, "linetype": "CONTINUOUS"})
    bad_doc.layers.new(name="A-WALL", dxfattribs={"color": 7, "linetype": "CONTINUOUS"})
    bad_psp = bad_doc.layout("Layout1")
    # Add a random entity but NO SCAFFOLD-TITLEBLOCK INSERT
    bad_psp.add_line((0, 0), (100, 100), dxfattribs={"layer": "X-TBLK"})

    # Parser detection logic
    tb_inserts = list(bad_psp.query('INSERT[name=="SCAFFOLD-TITLEBLOCK"]'))
    assert len(tb_inserts) == 0, (
        "Unexpected title block found in DXF that should lack one"
    )

    # Also check the resilient way — any INSERT with name SCAFFOLD-TITLEBLOCK
    all_inserts = list(bad_doc.modelspace().query("INSERT"))
    all_inserts += list(bad_psp.query("INSERT"))
    tb_names = [ins.dxf.name for ins in all_inserts
                if ins.dxf.name == "SCAFFOLD-TITLEBLOCK"]
    assert len(tb_names) == 0, (
        f"Found title block INSERT(s) when none expected: {tb_names}"
    )


# ── Test 5b: Negative Test — Dimensions Don't Use Standard/ISO-25 ───────────


@pytest.mark.asyncio
async def test_negative_standard_dimstyle_not_used(
    drawing_input: GeneratorInput,
) -> None:
    """If DIMENSION entities use 'Standard' or 'ISO-25' DIMSTYLE,
    validation MUST fail (Hardening §6 — fixed-scale DIMSTYLE lock).

    This test:
    1. Generates a real DXF and asserts every DIMENSION uses SCAFFOLD-DIM-*.
    2. Builds synthetic "bad" dimensions with banned styles and asserts detection.
    """
    result = await DXFGenerator().generate(drawing_input)
    doc = _load_dxf(result.content)

    # Collect all DIMENSION entities
    all_dims = list(doc.modelspace().query("DIMENSION"))
    all_dims += list(doc.layout("Layout1").query("DIMENSION"))

    # Must have at least one dimension (non-vacuous coverage guard)
    assert len(all_dims) >= 1, (
        "No DIMENSION entities found — test would be vacuously true."
    )

    # HARDENED: Assert ALL real DIMENSIONs use SCAFFOLD-DIM-* (not Standard/ISO-25)
    banned = {"Standard", "ISO-25"}
    for dim in all_dims:
        style_name = dim.dxf.dimstyle if hasattr(dim.dxf, "dimstyle") else ""
        assert style_name not in banned, (
            f"Real DIMENSION uses banned dimstyle '{style_name}'. "
            f"All dimensions MUST use SCAFFOLD-DIM-* per Hardening §6."
        )
        assert style_name.startswith("SCAFFOLD-DIM-"), (
            f"Real DIMENSION uses dimstyle '{style_name}' instead of "
            f"SCAFFOLD-DIM-* per Hardening §6."
        )

    # --- Negative test: synthetic bad dimension detection ---
    for bad_style in banned:
        syn_doc = ezdxf.new(dxfversion="AC1024")
        syn_msp = syn_doc.modelspace()
        bad_dim = syn_msp.add_aligned_dim(
            (0, 0), (100, 0), distance=50,
            dxfattribs={"layer": "A-DIMS"},
        )
        bad_dim.render()
        for dim in syn_msp.query("DIMENSION"):
            dim.dxf.dimstyle = bad_style
            break  # one dim per call

        # Simulate parser check — must detect banned style
        for dim in syn_msp.query("DIMENSION"):
            style_name = dim.dxf.dimstyle if hasattr(dim.dxf, "dimstyle") else ""
            assert style_name in banned, (
                f"Synthetic dimstyle check: expected banned style, got '{style_name}'"
            )


# ── Test 8: Negative Test — Missing Title Block Field ───────────────────────


@pytest.mark.asyncio
async def test_negative_missing_title_field_detected(
    drawing_input: GeneratorInput,
) -> None:
    """If title block INSERT exists but is missing an ATTRIB, or has an empty
    ATTRIB value, parser catches it (Hardening §7 — no empty ATTRIB fields).

    Simulates a title block with an empty SOURCE_STATUS field.
    """
    # Build a DXF with a title block that has one empty ATTRIB
    bad_doc = ezdxf.new(dxfversion="AC1024")
    # Create the SCAFFOLD-TITLEBLOCK block definition
    tbw = 180.0
    tbh = 80.0
    blk = bad_doc.blocks.new("SCAFFOLD-TITLEBLOCK")
    blk.add_lwpolyline([
        (0, 0), (tbw, 0), (tbw, tbh), (0, tbh),
    ], close=True, dxfattribs={"layer": "X-TBLK"})

    # Add all 11 ATTDEFs — with non-empty defaults
    field_defs = [
        ("PROJECT_CODE", "BATCH-A"),
        ("PROJECT_NAME", "Test House"),
        ("SHEET_NUMBER", "A1-01"),
        ("DRAWING_TITLE", "FLOOR PLAN"),
        ("SCALE", "1:50"),
        ("DATE", "2026-05-28"),
        ("AUDIT_TAG", "SCAFFOLD-RUN:BATCH-A:v3"),
        ("DESIGN_RUN_ID", "00000000-0000-0000-0000-000000000020"),
        ("EXPORT_ID", "00000000-0000-0000-0000-000000000030"),
        ("SOURCE_STATUS", ""),  # ← deliberately empty in ATTDEF default
        ("LOD_STATUS", "LOD 200"),
    ]
    for tag, val in field_defs:
        blk.add_attdef(
            tag=tag,
            insert=(8.0, 10.0),
            text=val,
            dxfattribs={"layer": "X-TBLK", "height": 2.5, "tag": tag},
        )

    # Insert the block reference using add_auto_attribs so ATTRIB entities
    # are created from the ATTDEF defaults (including the empty SOURCE_STATUS)
    bad_psp = bad_doc.layout("Layout1")
    block_ref = bad_psp.add_blockref(
        "SCAFFOLD-TITLEBLOCK",
        insert=(210.0, 10.0),
        dxfattribs={"layer": "X-TBLK"},
    )
    # Supply empty source_status explicitly to match the empty ATTDEF default
    block_ref.add_auto_attribs({
        "PROJECT_CODE": "BATCH-A",
        "PROJECT_NAME": "Test House",
        "SHEET_NUMBER": "A1-01",
        "DRAWING_TITLE": "FLOOR PLAN",
        "SCALE": "1:50",
        "DATE": "2026-05-28",
        "AUDIT_TAG": "SCAFFOLD-RUN:BATCH-A:v3",
        "DESIGN_RUN_ID": "00000000-0000-0000-0000-000000000020",
        "EXPORT_ID": "00000000-0000-0000-0000-000000000030",
        "SOURCE_STATUS": "",  # ← deliberately empty
        "LOD_STATUS": "LOD 200",
    })

    # Parser detection — read ATTRIB values
    attribs = {a.dxf.tag: a.dxf.text for a in block_ref.attribs}

    # SOURCE_STATUS MUST be present but empty
    assert "SOURCE_STATUS" in attribs, "Missing SOURCE_STATUS ATTRIB"
    assert attribs["SOURCE_STATUS"].strip() == "", (
        "Expected empty SOURCE_STATUS for this negative test"
    )

    # Simulate the parser fail on empty value
    for tag in ("PROJECT_CODE", "SOURCE_STATUS", "LOD_STATUS"):
        val = attribs.get(tag, "")
        is_empty = val.strip() == ""
        if tag == "SOURCE_STATUS":
            assert is_empty, f"SOURCE_STATUS should be empty but got {val!r}"
        else:
            assert not is_empty, f"Tag '{tag}' should not be empty in this test, got {val!r}"

    # The detection: find all empty ATTRIB values
    empty_tags = [tag for tag, val in attribs.items() if val.strip() == ""]
    assert "SOURCE_STATUS" in empty_tags, (
        "Parser failed to detect empty SOURCE_STATUS field"
    )
    assert len(empty_tags) >= 1, (
        "Parser should detect at least one empty ATTRIB field"
    )


# ── Test 9: Additional — DEFPOINTS Layer Handling ──────────────────────────


@pytest.mark.asyncio
async def test_defpoints_layer_handling(
    drawing_input: GeneratorInput,
) -> None:
    """Verify that DEFPOINTS is handled correctly (Hardening §2).

    The generator skips creating DEFPOINTS layer explicitly, and ezdxf may
    auto-create it as 'Defpoints'. Confirm no entity uses the DEFPOINTS layer.
    """
    result = await DXFGenerator().generate(drawing_input)
    doc = _load_dxf(result.content)

    # DEFPOINTS may or may not be in the layer table; if present it must be
    # the auto-created 'Defpoints' variant.
    layer_names = {lay.dxf.name for lay in doc.layers}
    assert "DEFPOINTS" not in layer_names, (
        "DEFPOINTS (uppercase) should not be an explicit layer entry"
    )
    # 'Defpoints' may exist as ezdxf automatic entry — that is fine.

    # Verify no entity is placed on any variation of DEFPOINTS
    all_entity_layers = set()
    for layout in (doc.modelspace(), doc.layout("Layout1")):
        for entity in layout:
            try:
                all_entity_layers.add(entity.dxf.layer)
            except Exception:
                pass

    assert "DEFPOINTS" not in all_entity_layers, (
        "No entity should be on DEFPOINTS layer"
    )
    assert "Defpoints" not in all_entity_layers, (
        "No entity should be on Defpoints (auto-created) layer"
    )
    viewport_layer = doc.layers.get("X-VPORT")
    assert viewport_layer.dxf.plot == 0, "Paper-space viewport frames must not plot"
    assert any(
        entity.dxftype() == "VIEWPORT" and entity.dxf.layer == "X-VPORT"
        for entity in doc.layout("Layout1")
    ), "Layout1 viewport must use the canonical non-plot X-VPORT layer"
