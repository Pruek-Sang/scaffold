"""Item-level receipts for the issued HIP/MUJI documents. No project data outside the synthetic CI runs."""
import io
import json
import re
from collections import Counter

import pytest
from openpyxl import load_workbook


def _unique(rows):
    """Index without hiding a duplicated row behind the last occurrence."""
    items = {}
    for key, value in rows:
        assert key not in items, f"Duplicate source or quantity row: {key}"
        items[key] = value
    return items


def _book(book, lineage):
    meta = dict(book["metadata"].values)
    for key in ("design_run_id", "spec_id"):
        assert meta[key] == lineage[key], key
    return meta


def _site_index(lines, routes):
    data = _unique((r[0], (i, r)) for i, r in enumerate(lines, 1)
                   if isinstance(r[0], str) and re.fullmatch(r"(?:S[DWV]|RD)-\d+", r[0]))
    assert Counter(route["id"] for route in routes) == Counter(data.keys())
    for route in routes:
        _, row = data[route["id"]]
        assert (row[2], row[3], row[5]) == (route["from"], route["to"], route["dn_mm"]), route["id"]
        assert row[6] == pytest.approx(route["length_m"], abs=.0001)
    return {key: i for key, (i, _) in data.items()}


def _fixture_groups(lines, fixtures):
    # Use machine-readable rows and their room references, never the active print sheet or translated names.
    prefix = "Sanitary fixture: "
    data = _unique((r[1].removeprefix(prefix), (i, r)) for i, r in enumerate(lines, 1)
                   if r[3] == "fixtures" and str(r[1]).startswith(prefix))
    assert Counter(f["kind"] for f in fixtures) == {key: row[4] for key, (_, row) in data.items()}
    for kind, (_, row) in data.items():
        room_counts = _unique((room.strip(), float(qty)) for entry in row[10].split(";")
                              for room, qty in [entry.split(":")])
        assert room_counts == Counter(f["room_id"] for f in fixtures if f["kind"] == kind), kind
        assert row[5] == "each"
    return {key: {"row": i, "price_status": row[8], "group_quantity": row[4]} for key, (i, row) in data.items()}


def check_items(files, viewer, register, run_id, pdf):
    layers = viewer["layers"]
    lineage = viewer["lineage"]
    assert lineage["design_run_id"] == run_id
    books = {code: load_workbook(io.BytesIO(files[code]), read_only=True)
             for code in ("BOQ-ELEC", "BOQ-SAN", "FIXTURE-SCHEDULE")}
    meta = {code: _book(book, lineage) for code, book in books.items()}
    assert meta["BOQ-SAN"]["sanitary_route_model_hash"] == register["model_hash"]
    supply = "ระบบนอกบ้านรอตรวจ"
    wiring = "แนวท่อไฟรอตรวจ"
    site = _site_index(books["BOQ-SAN"][supply].values, layers["site_routes"])
    legs = _unique((f"{r[0]}:{r[1]}", (i, r)) for i, r in enumerate(books["BOQ-ELEC"][wiring].values, 1)
                   if r[12] in ("ร่วม", "เดี่ยว"))
    assert Counter(r["id"] for r in layers["conduits"]) == Counter(legs.keys())
    with pdf(files["E4"]) as pages:
        plans = {i: p.get_text() for i, p in enumerate(pages, 1) if "CONDUIT L" in p.get_text()}
    with pdf(files["PIPE-LAYOUT"]) as pages:
        details = {i: " ".join(p.get_text().split()) for i, p in enumerate(pages, 1)}
    output = []
    for route in layers["conduits"]:
        i, row = legs[route["id"]]
        assert route["shared"] == (row[12] == "ร่วม")
        hits = [n for n, text in plans.items() if route["circuit_id"] in text]
        assert hits, route["circuit_id"]
        output.append(dict(source=route, book="BOQ-ELEC", sheet=wiring, row=i, unit="m",
                           drawing="E4", circuit_pages=hits, view="A-12/5", scope="route_register"))
    for route in layers["site_routes"]:
        # Rain has a sheet of its own before the three site sheets.
        page = (next(n for n, text in details.items() if "SITE STORM DRAINAGE" in text) if route["system"] == "storm"
                else len(details) - 2)
        assert route["id"] in details[page]
        output.append(dict(source=route, book="BOQ-SAN", sheet=supply, row=site[route["id"]], unit="m",
                           drawing="PIPE-LAYOUT", page=page, view="A-12/4", scope="excluded_from_price"))
    fixtures = layers["fixtures"]
    groups = _fixture_groups(books["BOQ-SAN"]["BOQ-SAN"].values, fixtures)
    tagged = json.loads(meta["FIXTURE-SCHEDULE"]["fixture_ids_by_tag"])
    scheduled = _unique((r[1], i) for i, r in enumerate(books["FIXTURE-SCHEDULE"]["FIXTURE-SCHEDULE"].values, 1)
                        if r[1] in tagged)
    assert tagged == _unique((f["tag"], f["id"]) for f in fixtures)
    ports = _unique(((p["fixture_id"], p["system"]), p) for p in register["fixture_ports"])
    for fixture in fixtures:
        key, tag, kind = fixture["id"], fixture["tag"], fixture["kind"]
        page, = [n for n, text in details.items() if "FIXTURE CONNECTION DETAILS" in text and tag in text]
        connections = []
        for port, xy in fixture["ports_m"].items():
            system = {"supply": "supply_cold", "drain": "drainage"}[port]
            source = ports.pop((key, system))
            assert xy == pytest.approx([source["x_m"], source["y_m"]], abs=.0001), tag
            assert f"{source['x_m']:.3f} {source['y_m']:.3f} {source['z_m']:+.3f}" in details[page], tag
            connections.append(source)
        output.append(dict(source={k: fixture[k] for k in ("id", "tag", "floor_id", "room_id", "kind", "model")},
                           ports=connections, schedule_row=scheduled[tag], book="BOQ-SAN", sheet="BOQ-SAN",
                           **groups[kind], unit="each", drawing="PIPE-LAYOUT", page=page, scope="grouped_by_kind"))
    assert not ports
    for book in books.values():
        book.close()
    return {"run": run_id, "spec": lineage["spec_id"], "sanitary_model_hash": register["model_hash"],
            "status": "PRELIMINARY", "items": output}
