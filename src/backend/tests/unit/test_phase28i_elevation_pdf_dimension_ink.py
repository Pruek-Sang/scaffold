"""Actual exported dimension ink must agree with independent native geometry."""
from hashlib import sha256
import io
import json
import math
from pathlib import Path
import re
from zipfile import ZipFile

import ezdxf
from pypdf import PdfReader, PdfWriter
from pypdf.generic import ContentStream, FloatObject
import pymupdf
import pytest

from app.services.generators import cad_truth_gate as gate
from app.services.generators.cad_font_readback import verify_cad_font_package
from tests.helpers.archived_sanitary_defects import assert_archived_sanitary_defects
from tests.helpers.archived_foundation_defects import assert_archived_foundation_defects


FIXTURES = Path(__file__).parents[1] / "fixtures"
POINT = 72 / 25.4


def tags(entity):
    return dict(str(t.value).split("=", 1) for t in entity.get_xdata("SCAFFOLD")
                if t.code == 1000 and "=" in str(t.value)) if entity.has_xdata("SCAFFOLD") else {}


@pytest.fixture(scope="module")
def actual():
    record = json.loads((FIXTURES / "phase28i_elevation_dimension_actual_20261105.provenance.json").read_bytes())
    package, pdf = ((FIXTURES / record[key+"_file"]).read_bytes() for key in ("package", "pdf"))
    assert sha256(package).hexdigest() == record["package_sha256"]
    assert sha256(pdf).hexdigest() == record["pdf_sha256"]
    verify_cad_font_package(package)
    with ZipFile(io.BytesIO(package)) as archive:
        document = ezdxf.read(io.StringIO(archive.read("A-ARCH.dxf").decode()))
    dimensions = [e for e in document.modelspace().query("DIMENSION") if tags(e).get("direction") == "EAST"]
    assert len(dimensions) == 3
    ground, = [e for e in document.modelspace().query("LINE") if tags(e).get("direction") == "EAST"
               and any(t.code == 1000 and t.value == "ELEVATION_GROUND" for t in e.get_xdata("SCAFFOLD"))]
    viewport, = [v for v in document.layout("A-401").query("VIEWPORT") if v.dxf.id > 1]
    with pymupdf.open(stream=pdf, filetype="pdf") as pages:
        scales = {int(s) for s in re.findall(r"SCALE 1:(\d+)", pages[3].get_text())}
        assert scales == {75}
    return package, pdf, dimensions, (ground.dxf.start.x, ground.dxf.start.y), viewport.dxf.view_height/viewport.dxf.height


def same_segment(a, b):
    return any(all(math.dist(x, y) < .002 for x, y in zip(a, order)) for order in (b, b[::-1]))


def mutate_pdf(pdf, mutation):
    with pymupdf.open(stream=pdf, filetype="pdf") as source:
        page = source[3]
        label, = [s for s in page.get_texttrace() if "".join(chr(c[0]) for c in s["chars"]) == "5800"]
        thin = [d for d in page.get_drawings() if abs((d.get("width") or 0)-.13*POINT) < .001
                and d.get("color") is not None and max(d["color"]) < .1 and len(d["items"]) == 1
                and d["items"][0][0] == "l"]
        line = max((d["items"][0][1:] for d in thin if abs(d["items"][0][1].x-d["items"][0][2].x)<.001),
                   key=lambda pair: math.dist(*map(tuple, pair)))
        if mutation in {"missing_number", "wrong_number", "moved_number", "hidden_number", "small_number", "inline_number", "duplicate_number"}:
            if mutation != "duplicate_number":
                page.add_redact_annot(pymupdf.Rect(label["bbox"]), fill=False)
                page.apply_redactions(images=0, graphics=0)
            if mutation != "missing_number":
                x, y = label["chars"][0][2]
                if mutation == "moved_number":
                    x -= 20*POINT
                elif mutation == "inline_number":
                    x = line[0].x
                page.insert_text((x, y), "9999" if mutation == "wrong_number" else "5800",
                    fontsize=(2.0 if mutation == "small_number" else 2.5)*POINT,
                    rotate=90, render_mode=3 if mutation == "hidden_number" else 0)
            return source.tobytes()
        if mutation == "white_overlay":
            box = pymupdf.Rect(line[0], line[1]).normalize()+(-POINT, -POINT, POINT, POINT)
            page.draw_rect(box, color=(1, 1, 1), fill=(1, 1, 1), overlay=True)
            return source.tobytes()
        if mutation == "missing_extension":
            candidates = [d["items"][0][1:] for d in thin if any(math.dist(tuple(p), tuple(line[0]))<.002
                          for p in d["items"][0][1:]) and abs(d["items"][0][1].y-d["items"][0][2].y)<.001]
            target = max(candidates, key=lambda pair: math.dist(*map(tuple, pair)))
        elif mutation in {"missing_arrow", "small_arrow", "white_arrow"}:
            arrow, = [d for d in page.get_drawings() if d["type"] == "f" and len(d["items"]) == 3
                      and all(i[0] == "l" for i in d["items"])
                      and math.dist(tuple(d["items"][0][1]), tuple(line[1])) < .002]
            target = tuple(i[1] for i in arrow["items"])
        else:
            target = line
        # Capture actual path points in the PDF's bottom-up coordinate system.
        target = tuple((p.x, page.rect.height-p.y) for p in target)
    reader = PdfReader(io.BytesIO(pdf))
    writer = PdfWriter()
    writer.clone_document_from_reader(reader)
    page = writer.pages[3]
    content = ContentStream(page.get_contents(), writer)
    operations = list(content.operations)
    paths, current = [], []
    for i, (args, operator) in enumerate(operations):
        if operator == b"n":
            current = []
        elif operator in {b"m", b"l"}:
            current.append((i, (float(args[0]), float(args[1]))))
        elif operator in {b"S", b"f", b"f*"}:
            if len(current) == len(target) and all(math.dist(p, q)<.002 for (_, p), q in zip(current, target)):
                paths.append((list(current), i))
            current = []
    assert len(paths) == 1, (mutation, paths)
    vertices, paint = paths[0]
    if mutation.startswith("missing"):
        operations[paint] = ([], b"n")
    elif mutation == "shifted_line":
        for index, (x, y) in vertices:
            operations[index] = ([FloatObject(x+POINT), FloatObject(y)], operations[index][1])
    elif mutation == "short_line":
        index, (x, y) = vertices[-1]
        operations[index] = ([FloatObject(x), FloatObject(y-POINT)], operations[index][1])
    elif mutation == "small_arrow":
        tip = vertices[0][1]
        for index, (x, y) in vertices[1:]:
            operations[index] = ([FloatObject(tip[0]+(x-tip[0])/2), FloatObject(tip[1]+(y-tip[1])/2)], operations[index][1])
    elif mutation in {"white_line", "white_arrow"}:
        operator = b"RG" if mutation == "white_line" else b"rg"
        operations[paint+1:paint+1] = [([FloatObject(.05)]*3, operator)]
        operations[vertices[0][0]:vertices[0][0]] = [([FloatObject(1)]*3, operator)]
    elif mutation == "duplicate_line":
        operations[paint+1:paint+1] = [operations[index] for index, _ in vertices]+[([], b"S")]
    else:
        raise AssertionError(f"Unknown actual-PDF mutation {mutation}")
    content.operations = operations
    page.replace_contents(content)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def test_public_elevation_pdf_verifier_requires_source_dimension_ink_on_every_face(actual):
    result = gate.verify_elevation_pdf_against_cad(actual[1], actual[0])
    rows = [r for r in result["checks"] if r["check"].endswith(":dimension_ink")]
    assert {r["check"] for r in rows} == {f"A2:{d}:dimension_ink" for d in ("SOUTH", "NORTH", "WEST", "EAST")}, result["errors"]
    assert all(r["pass"] and r["detail"]["expected"] == 3 for r in rows), rows
    assert set(result["errors"]) == {"cad_source_truth", "storey_source_readiness",
                                    *(f"A2:{d}:storey_geometry" for d in ("SOUTH", "NORTH", "WEST", "EAST"))}
    source, = [r for r in result["checks"] if r["check"] == "cad_source_truth"]
    truth = gate.verify_cad_package_truth(actual[0])
    assert source["pass"] is False and source["detail"] == truth["errors"]


def test_archived_dxf_package_exact_defect_inventory(actual):
    """Optional native archive inventory, independent of the four PDF dimension checks."""
    truth = gate.verify_cad_package_truth(actual[0])
    sanitary_failures = assert_archived_sanitary_defects(actual[0], truth,
        expected_sheets=set("P-000 P-201 P-211 P-212 P-202 P-213 P-401 P-601 P-602 P-602-02 P-602-03 P-701 P-702 P-703 P-704".split()),
        expected_openings=(("P-701", "db69bf47-336b-4d9c-9451-6efeb5fbdcd1"),
                           ("P-702", "a8c4da76-7bad-4738-a9d0-abec4f735ce9")))
    foundation_failures = assert_archived_foundation_defects(actual[0], truth)
    failed = {row["check"]: row for row in truth["checks"] if not row["pass"]}
    frontage = "A-ARCH.dxf:site_frontage_compass"
    assert failed[frontage]["evidence"]["issues"] == ["road 0-1: frontage/FRONT differ 180.000000 deg"]
    # This SHA-pinned 2026-11-05 archive still prints machine keys. Each
    # affected sheet must independently fail the readable gap-note gate.
    archived_notes = (
        ("A-ARCH.dxf", ("A-201", "A-202"), "ARCH_STAIR_DETAIL_SOURCE_GAP"),
        ("E-ELECTRICAL.dxf", ("E-101", "E-102"), "CEILING_FINISH_SOURCE_GAP"),
        ("P-SANITARY.dxf", ("P-000", "P-602", "P-602-02", "P-602-03"), "SANITARY_ROUTE_TAKEOFF_SOURCE_GAP"),
    )
    note_failures = set()
    with ZipFile(io.BytesIO(actual[0])) as archive:
        for filename, sheets, code in archived_notes:
            document = ezdxf.read(io.StringIO(archive.read(filename).decode("utf-8")))
            for sheet in sheets:
                layout = document.layout(sheet)
                text = [e.dxf.text if e.dxftype() == "TEXT" else e.plain_text()
                        for e in layout.query("TEXT MTEXT")]
                text.extend(a.dxf.text for block in layout.query("INSERT") for a in block.attribs)
                assert [line for line in text if "GAPS:" in line] == ["GAPS: " + code]
                check = f"{filename}:{sheet}:visible_source_gaps"
                assert failed[check]["evidence"] == {"expected_gap_note": "GAPS: " + code.replace("_", " ")}
                note_failures.add(check)
    assert len(note_failures) == 8
    assert set(failed) == sanitary_failures | foundation_failures | note_failures | {
        "A-ARCH.dxf:section_joinery:B-B", "A-ARCH.dxf:elevation_joinery:SOUTH", frontage}
    assert truth["errors"][:3] == [
        "A-ARCH.dxf site frontage compass: road 0-1: frontage/FRONT differ 180.000000 deg",
        "A-ARCH.dxf B-B section joinery: section assembly gap is false, missing or unreadable",
        "A-ARCH.dxf SOUTH joinery: false opening assembly gap without unresolved source",
    ]


@pytest.mark.parametrize("mutation", [None, "missing_line", "shifted_line", "short_line", "white_line", "duplicate_line",
    "missing_extension", "missing_arrow", "small_arrow", "white_arrow", "white_overlay", "missing_number", "wrong_number",
    "moved_number", "hidden_number", "small_number", "inline_number", "duplicate_number"])
def test_actual_pdf_dimension_vector_and_glyph_mutations_are_not_accepted(actual, mutation):
    oracle = getattr(gate, "_verify_elevation_pdf_dimension_ink", None)
    assert callable(oracle), "MISSING_INDEPENDENT_ELEVATION_PDF_DIMENSION_ORACLE"
    pdf = actual[1] if mutation is None else mutate_pdf(actual[1], mutation)
    with pymupdf.open(stream=pdf, filetype="pdf") as document:
        assert len(document) == 4 and not document.is_repaired
        with pymupdf.open(stream=actual[1], filetype="pdf") as baseline:
            assert [p.get_text() for p in document][:3] == [p.get_text() for p in baseline][:3]
            if mutation is None or "number" not in mutation:
                assert document[3].get_text() == baseline[3].get_text()
        result = oracle(document[3], actual[2], ground_origin=actual[3], cad_scale=actual[4],
                        pdf_scale=75, paper_origin=(276.6614, 491.1489))
    if mutation is None:
        assert result["issues"] == [], result
        assert len(result["dimensions"]) == 3
        assert {row["dim_id"]: row["expected_mm"] for row in result["dimensions"]} == pytest.approx({
            "elevation-EAST-wall-span": 12660, "elevation-EAST-wall-height": 5800,
            next(tags(e)["dim_id"] for e in actual[2] if tags(e)["dimension_kind"] == "ffl_interval"): 3000}, abs=1e-6, rel=0)
    else:
        target, = [r for r in result["dimensions"] if r["dim_id"] == "elevation-EAST-wall-height"]
        assert target["issues"] and result["issues"], (mutation, result)


def test_public_reader_detects_deleted_dimension_despite_unchanged_wall_projection(actual):
    result = gate.verify_elevation_pdf_against_cad(mutate_pdf(actual[1], "missing_line"), actual[0])
    assert any(r["check"] == "A2:EAST:geometry" and r["pass"] for r in result["checks"])
    row = next((r for r in result["checks"] if r["check"] == "A2:EAST:dimension_ink"), None)
    assert row is not None and not row["pass"], result["errors"]
    assert any("elevation-EAST-wall-height" in issue for issue in row["detail"]["issues"])
