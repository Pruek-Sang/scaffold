"""Join the instance register, the visible geometry and the printed purchase quantities."""
import io
import json
import re
from collections import Counter
from uuid import UUID

import pytest
from openpyxl import load_workbook

from app.services.bim_lapin.ifc4_writer import _ifc_guid
from app.services.opening_register import opening_marks, opening_schedule_type


def check_opening_chain(files, scheduled, items, viewer, run_id, case, directory):
    namespace = UUID(str(run_id))
    source_types = {k: opening_schedule_type(o) for k, o in scheduled.items()}
    marks = opening_marks(list(source_types.values()))
    expected = {key: marks[value] for key, value in source_types.items()}
    counts = Counter(expected.values())
    visible = {(r["id"], r["category"], r["floor_id"]) for rows in viewer["element_ranges"].values()
               for r in rows if r["count"] > 0 and r["category"] in {"door", "window"}}
    assert {item[0] for item in visible} == set(scheduled), case
    text = files["BIM-MODEL"].decode("utf8")
    products, fills = {}, {}
    for line in text.splitlines():
        match = re.match(r"^(#\d+)=(IFCDOOR|IFCWINDOW|IFCOPENINGELEMENT|IFCRELFILLSELEMENT)\('([^']+)'", line)
        if not match:
            continue
        ref, kind, guid = match.groups()
        if kind == "IFCRELFILLSELEMENT":
            void, fill = re.findall(r"#\d+", line)[-2:]
            assert void not in fills
            fills[void] = fill
        else:
            assert guid not in products
            products[guid] = (ref, kind, line)
    assert len(fills) == len(scheduled), case
    evidence = []
    for code, kind, prefix in (("A3", "door", "door:"), ("A4", "window", "win:")):
        book = load_workbook(io.BytesIO(files[code]), read_only=True)
        meta = dict(book["metadata"].values)
        listed = json.loads(meta["opening_ids"])
        assert json.loads(meta["opening_type_marks"]) == {key: expected[key] for key in listed}
        rows = book.worksheets[0].iter_rows(min_row=6, max_row=5+len(listed), values_only=True)
        for index, (key, row) in enumerate(zip(listed, rows, strict=True), 6):
            op, spec = scheduled[key], source_types[key]
            assert (key, kind, str(op["floor_id"])) in visible, (key, kind)
            assert row[11] == expected[key], (code, key, row[11])
            assert row[5:7] == pytest.approx((spec.width_mm, spec.height_mm), abs=.51), key
            guid = _ifc_guid(namespace, prefix + key)
            ref, ifc_type, line = products[guid]
            void, void_type, _ = products[_ifc_guid(namespace, "void:" + key)]
            assert void_type == "IFCOPENINGELEMENT" and fills[void] == ref, key
            assert ifc_type == "IFC" + kind.upper(), key
            dimensions = line.rsplit(",", 5)
            height, width = float(dimensions[-5]) * 1000, float(dimensions[-4]) * 1000
            assert (width, height) == pytest.approx(row[5:7], abs=.11), (code, key, width, height)
            evidence.append(dict(opening_id=key, floor=row[1], room=row[2], tag=row[0], type_mark=row[11],
                                 schedule=code, row=index, width_mm=width, height_mm=height, ifc_guid=guid))
    assert Counter(v["opening_id"] for v in evidence) == Counter(scheduled.keys())
    grouped = {}
    for item in items:
        ids = item["quantity_source_ids"]
        mark, = {expected[k] for k in ids}
        assert mark not in grouped and item["quantity"] == len(ids), (case, mark)
        grouped[mark] = len(ids)
    assert grouped == counts
    book = load_workbook(io.BytesIO(files["BOQ-DW"]), read_only=True)
    for name, index in (("BOQ-DW", 4), ("แบบ ปร.4", 2)):
        printed = {}
        for row in book[name].iter_rows(values_only=True):
            if not isinstance(row[0], int):
                continue
            match = re.search(r"\b[DW]\d{2,}\b", str(row[1]))
            assert match and match[0] not in printed, (name, row[:3])
            printed[match[0]] = row[index]
        assert printed == counts, (case, name, printed, counts)
    if directory:
        (directory / f"opening-chain-{case}.json").write_text(
            json.dumps(dict(run=run_id, case=case, items=evidence, boq=counts), ensure_ascii=False), encoding="utf8")
