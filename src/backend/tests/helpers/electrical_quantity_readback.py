"""Read circuit-specific evidence from the exported schedules, plans and priced quantities."""

import math
import re
from collections import Counter

import pytest


def _schedule_rows(pdf):
    result = {}
    for page in pdf:
        if "SLD Circuit Detail Schedule" not in page.get_text():
            continue
        words = page.get_text("words")
        header, = [word for word in words if word[4] == "Ckt"]
        cols = {word[4]: word[0] for word in words if abs(word[1] - header[1]) < 1}
        for x, y, _, _, key, *_ in words:
            if abs(x - header[0]) > 1 or not re.fullmatch(r"C-\d+", key):
                continue
            assert key not in result, ("SLD duplicate", key)
            cells = []
            for column in ("L", "VD"):
                value, = [word[4] for word in words
                          if abs(word[0] - cols[column]) < 1 and abs(word[1] - y) < 1]
                cells.append(value)
            result[key] = cells
    return result


def check_circuit_documents(circuits, legs, prices, boq_items, summary, workbook, loads, sld):
    ids = {c["circuit_id"] for c in circuits}
    assert len(ids) == len(circuits)
    expected = {f"boq.electrical.{kind}.{key}" for key in ids for kind in ("conduit", "cable")}
    evidence = Counter(item["price_snapshot"]["quantity_evidence_id"] for item in boq_items)
    assert all(evidence[key] == 1 for key in expected), "duplicate or missing circuit quantity"
    printed = {}
    for row in workbook["แบบ ปร.4"].iter_rows(values_only=True):
        match = re.search(r"วงจร (C-\d+)\b", str(row[1]))
        if not match or row[3] != "ม.":
            continue
        kind, = [k for prefix, k in (("สายไฟฟ้า", "cable"), ("ท่อร้อยสาย", "conduit"))
                 if row[1].startswith(prefix)]
        identifier = f"boq.electrical.{kind}.{match[1]}"
        assert identifier not in printed, identifier
        printed[identifier] = row[2]
    assert printed == {key: prices[key] for key in expected}, "BOQ-ELEC quantities by circuit"
    table = list(workbook["แนวท่อไฟรอตรวจ"].iter_rows(values_only=True))
    details = list(loads["VD-DETAIL"].iter_rows(values_only=True))
    schedule = _schedule_rows(sld)
    assert set(schedule) == ids
    lines = summary.split()
    for circuit in circuits:
        key, route = circuit["circuit_id"], circuit["branch_route"]
        own = [r for r in legs if r[0] == key]
        assert len(own) == len({r[1] for r in own}) > 0, key
        assert all(r[12] == ("ร่วม" if r[11] > 1 else "เดี่ยว") for r in own), key
        assert max(r[10] for r in own) == route["peak_conductors"], key
        shared = math.fsum(r[6] for r in own if r[12] == "ร่วม")
        individual = math.fsum(r[6] for r in own if r[12] == "เดี่ยว")
        wire = math.fsum(r[6] * r[10] for r in own)
        values = [route[k] for k in ("shared_m", "individual_m", "conduit_m", "wire_m")]
        assert [shared, individual, shared + individual, wire] == pytest.approx(values, abs=.0001), key
        box_count = len(route["boxes"])
        rollup, = [r for r in table if r[0] == key and isinstance(r[1], int) and r[12] is None]
        assert rollup[1] == box_count and list(rollup[2:6]) == pytest.approx(values, abs=.0001), key
        printed_row = [key, *(f"{v:.2f}" for v in values), str(box_count)]
        assert sum(lines[i:i+6] == printed_row for i, value in enumerate(lines) if value == key) == 1, key
        row, = [r for r in details if r[0] == key]
        length, drop = circuit["route_length_m"], circuit["voltage_drop_pct"]
        limit = circuit["voltage_drop_limit_pct"]
        assert schedule[key] == [f"{length:g}", f"{drop:.2f}"], (key, schedule[key])
        assert [row[2], row[12], row[13]] == pytest.approx([length, drop, limit], abs=.00001), key
        assert row[14] == ("PASS" if drop <= limit else "FAIL"), key
