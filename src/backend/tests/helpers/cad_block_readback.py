"""Count the reusable blocks of a delivered CAD package against the model and quantities of its run."""
from __future__ import annotations

from collections import Counter
import io
from zipfile import ZipFile

import ezdxf

from app.services.generators.drawing_conventions import CANONICAL_LAYER_SPECS
from tests.helpers.report_rcp_cad import data, markers

# Pieces that must be one movable object. Walls, pipes, grid lines and dimensions stay lines.
PIECES = {"OPENING", "DEVICE", "SANITARY_FIXTURE", "ARCH_DETAIL", "RCP_LIGHT", "RCP_SWITCH",
          "STRUCTURAL_COLUMN_SOURCE", "STRUCTURAL_FOOTING_SOURCE"}


LAYERS = {"0", "Defpoints", *(spec.name for spec in CANONICAL_LAYER_SPECS)}
PLAN_LAYERS = {"A-WALL", "A-DOOR", "A-WIND", "A-DIMS", "A-GRID", "A-ROOM", "X-NORT"}


def _check_floor_file(name, document, run_id) -> list[str]:
    """A plan file opens at true size, on the agreed layers, with its rooms, numbers and origin."""
    space, paper = document.modelspace(), document.layout("Layout1")
    assert document.dxfversion >= "AC1024" and document.header["$INSUNITS"] == 4, name
    assert "SCAFFOLD" in document.appids, name
    assert not {layer.dxf.name for layer in document.layers} - LAYERS, name
    assert PLAN_LAYERS <= {entity.dxf.layer for entity in space}, name
    outlines = [e for e in space.query('LWPOLYLINE[layer=="A-ROOM"]') if data(e).get("room_id")]
    assert outlines and all(e.closed and len(e) >= 4 for e in outlines), name
    labels = {data(e).get("room_id") for e in space.query('TEXT MTEXT[layer=="A-ROOM"]')}
    rooms = [data(e)["room_id"] for e in outlines]
    assert set(rooms) <= labels, (name, len(set(rooms) - labels), "rooms without a printed name")
    assert len(space.query('DIMENSION[layer=="A-DIMS"]')) >= 4, name
    on_paper = {entity.dxf.layer for entity in paper}
    assert {"X-TBLK", "X-SCBAR"} <= on_paper, (name, sorted(on_paper))
    origin = " ".join(str(tag.value) for e in paper.query('*[layer=="X-TBLK"]') if e.has_xdata("SCAFFOLD")
                      for tag in e.get_xdata("SCAFFOLD"))
    assert f"run-{run_id}:exp-" in origin, name
    return rooms


def _values(entity) -> dict[str, str]:
    return {attribute.dxf.tag: attribute.dxf.text for attribute in entity.attribs}


def check_cad_blocks(content, *, run_id, rooms, openings, scheduled, devices, fixtures, footings, columns, lines):
    """Every counted item is one block with its own ID, and the counts are those of the quantity list."""
    floors, sheets, loose, outlined = {}, {}, Counter(), []
    with ZipFile(io.BytesIO(content)) as package:
        for name in sorted(n for n in package.namelist() if n.endswith(".dxf")):
            document = ezdxf.read(io.StringIO(package.read(name).decode("utf8")))
            assert not document.audit().errors, name
            if name.startswith("dxf/floor-"):
                outlined += _check_floor_file(name, document, run_id)
            rows = []
            for entity in document.modelspace():
                kind = markers(entity) & PIECES
                if not kind or data(entity).get("sheet_layout") == "E-SLD":
                    continue
                if entity.dxftype() == "INSERT":
                    values = _values(entity)
                    assert values, (name, sorted(kind), "block without properties")
                    rows.append((min(kind), values, data(entity)))
                elif entity.dxftype() not in {"TEXT", "MTEXT"}:
                    loose[name, min(kind), entity.dxftype()] += 1
            (floors if name.startswith("dxf/floor-") else sheets)[name] = rows
    assert not loose, sorted(loose.items())
    assert Counter(outlined) == Counter(list(rooms)), (len(outlined), len(rooms))

    def ids(kind, files):
        return Counter(values["ITEM_ID"] for rows in files.values() for found, values, _ in rows if found == kind)

    def once(kind, expected, files=floors):
        found, wanted = ids(kind, files), Counter(list(expected))
        assert found == wanted, (kind, len(found), len(wanted), sorted((found - wanted).items())[:4],
                                 sorted((wanted - found).items())[:4])
        return len(wanted)

    # The plans carry each item once.
    counted = {"openings": once("OPENING", openings)}
    drawn = {values["ITEM_ID"]: values["TYPE"] for rows in floors.values() for kind, values, _ in rows if kind == "DEVICE"}
    extra = {key: kind for key, kind in drawn.items() if key not in devices}
    assert not set(devices) - set(drawn) and all("panel" in kind for kind in extra.values()), (
        sorted(set(devices) - set(drawn))[:4], sorted(extra.values()))
    assert max(ids("DEVICE", floors).values()) == 1
    counted["devices"] = len(devices)
    for kind, marker in (("light", "RCP_LIGHT"), ("switch", "RCP_SWITCH")):
        expected = [key for key, value in devices.items() if value == kind]
        counted[kind] = once(marker, expected)
        sheet_ids = {values["ITEM_ID"] for rows in sheets.values() for found, values, _ in rows if found == marker}
        assert sheet_ids == set(expected), (marker, len(sheet_ids), len(expected))
    counted["fixtures"] = once("SANITARY_FIXTURE", fixtures)
    structure = {name: rows for name, rows in sheets.items() if name.startswith("S-")}
    counted["footings"] = once("STRUCTURAL_FOOTING_SOURCE", footings, structure)
    posts = Counter((int(values["FLOOR"]), values["TAG"]) for rows in structure.values()
                    for kind, values, _ in rows if kind == "STRUCTURAL_COLUMN_SOURCE")
    assert posts == Counter(columns), (sorted((posts - Counter(columns)).items())[:4],
                                       sorted((Counter(columns) - posts).items())[:4])
    counted["columns"] = len(columns)

    # The quantity list counts the same blocks.
    doors = [row for row in lines if row["discipline"] == "door_window"]
    listed = [key for row in doors for key in row["quantity_source_ids"]]
    assert sorted(listed) == sorted(scheduled) and set(listed) <= set(ids("OPENING", floors))
    kinds = Counter(own["fixture_type"] for rows in floors.values() for kind, _, own in rows if kind == "SANITARY_FIXTURE")
    priced = {row["kind"]: row["quantity"] for row in lines
              if row["discipline"] == "sanitary" and row.get("section") == "fixtures"}
    assert priced == dict(kinds), (priced, dict(kinds))
    return ", ".join(f"{count} {name}" for name, count in counted.items()) + " are one block each"
