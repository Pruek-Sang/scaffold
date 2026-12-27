"""Count the reusable blocks of a delivered CAD package against the model and quantities of its run."""
from __future__ import annotations

from collections import Counter
import io
from zipfile import ZipFile

import ezdxf

from tests.helpers.report_rcp_cad import data, markers

# Pieces that must be one movable object. Walls, pipes, grid lines and dimensions stay lines.
PIECES = {"OPENING", "DEVICE", "SANITARY_FIXTURE", "ARCH_DETAIL", "RCP_LIGHT", "RCP_SWITCH",
          "STRUCTURAL_COLUMN_SOURCE", "STRUCTURAL_FOOTING_SOURCE"}


def _values(entity) -> dict[str, str]:
    return {attribute.dxf.tag: attribute.dxf.text for attribute in entity.attribs}


def check_cad_blocks(content, *, openings, scheduled, devices, fixtures, footings, columns, lines):
    """Every counted item is one block with its own ID, and the counts are those of the quantity list."""
    floors, sheets, loose = {}, {}, Counter()
    with ZipFile(io.BytesIO(content)) as package:
        for name in sorted(n for n in package.namelist() if n.endswith(".dxf")):
            document = ezdxf.read(io.StringIO(package.read(name).decode("utf8")))
            assert not document.audit().errors, name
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

    def ids(kind, files):
        return Counter(values["ITEM_ID"] for rows in files.values() for found, values, _ in rows if found == kind)

    def once(kind, expected, files=floors):
        found, wanted = ids(kind, files), Counter(expected)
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
