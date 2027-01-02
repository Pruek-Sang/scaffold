"""Compare every generated output of one design run with that run's own source geometry."""
from collections import Counter
from decimal import Decimal
import io
from itertools import pairwise
import json
import logging
import math
import os
from pathlib import Path
import re
from uuid import UUID

import pytest
from shapely.geometry import LineString, Point, Polygon, box

from app.services.generators.document_labels import material_label
from tests.helpers.construction_notice import places_without_notice

# Owner policy keeps CAD export callable but outside automated acceptance.
RECORD_ONLY = {"FLR-PLAN-DXF"}
BOQ_CODES = ("BOQ-ARCH", "BOQ-ELEC", "BOQ-SAN", "BOQ-CONC", "BOQ-DW")


def _check_run_label(book, sheet, address, run_id):
    assert book["metadata"].sheet_state == "hidden"
    saved = {r[0]: r[1] for r in book["metadata"].values if r[0]}
    original = saved[f"source:{sheet.title}!{address}"]
    assert run_id in original and run_id not in sheet[address].value
    assert sheet[address].value == original.replace(run_id, run_id[:8].upper())


def check_bearing_from_reactions(v2, pad):
    """Reconstruct gross contact pressure before rounding from the Run's axial loads."""
    reactions = {row["column_label"]: row for row in v2["framing"]["column_reactions"]}
    combined = pad["foundation_type"] == "combined"
    labels = pad["member_column_labels"] if combined else [pad["column_label"]]
    cases = {}
    for combo in v2["load_combinations_v2"]["combinations"]:
        if not combo.get("active", True):
            continue
        f = combo["factors"]
        wind = "wind_uplift_kn" if f["W"] < 0 else "wind_down_kn"
        loads = []
        for label in labels:
            rx = reactions[label]
            loads.append(f["D"] * rx["dead_kn"] + f["L"] * rx["live_kn"] +
                         f["Lr"] * rx["roof_live_kn"] + f["W"] * abs(rx[wind]))
        cases.setdefault(combo["limit_state"], {})[combo["id"]] = loads
    # Wind and seismic force of the whole frame. A post outside the frame has no force of its own.
    lateral = (v2.get("lateral_analysis") or {}).get("foot_axial") or {"cases": [], "p_kn": {}}
    for index, combo in enumerate(lateral["cases"]):
        f = {"L": 0.0, "Lr": 0.0, "W": 0.0, **combo["factors"]}
        wind = "wind_uplift_kn" if f["W"] < 0 else "wind_down_kn"
        loads = []
        for label in labels:
            rx = reactions[label]
            push = lateral["p_kn"][label][index] if label in lateral["p_kn"] else 0.0
            loads.append(f["D"] * rx["dead_kn"] + f["L"] * rx["live_kn"] + f["Lr"] * rx["roof_live_kn"]
                         + f["W"] * abs(rx[wind]) + push)
        # Both signs of the accidental torsion carry one name. The larger load governs.
        known = cases[combo["limit_state"]].get(combo["combo_id"])
        if known is None or sum(loads) > sum(known):
            cases[combo["limit_state"]][combo["combo_id"]] = loads
    for state, key in (("SLS", "service_p_kn"), ("ULS", "factored_pu_kn")):
        loads = cases[state][pad[f"governing_{state.lower()}_id"]]
        assert sum(loads) == pytest.approx(max(map(sum, cases[state].values())), rel=0, abs=1e-9)
        assert round(sum(loads), 3) == pad[key]
    service = cases["SLS"][pad["governing_sls_id"]]
    area = pad["width_m"] * pad["length_m"]
    gamma = v2["profile"]["materials"]["concrete_unit_weight_kn_m3"]
    # Gross pressure: column loads, the pad, and the fill and pedestals that stand on it up to the slab.
    posts = pad.get("pedestals") or []
    shafts = sum(p["side_m"] ** 2 * p["height_m"] for p in posts)
    fill = area * posts[0]["height_m"] - shafts if posts else 0
    pressure = (sum(service) + 18 * fill + gamma * shafts) / area + pad["depth_m"] * gamma
    if combined:
        along = 0 if pad["long_axis"] == "X" else 1
        length = pad["width_m"] if along == 0 else pad["length_m"]
        center = pad["center_x_m"] if along == 0 else pad["center_y_m"]
        moment = sum(force * (point[along] - center)
                     for force, point in zip(service, pad["column_coords_m"], strict=True))
        pressure += 6 * abs(moment) / (area * length)
    soil = v2["profile"]["soil"]
    qa = float(soil["allowable_bearing_kpa"])
    assert pad["bearing"]["allowable_kpa"] == qa
    assert pad["bearing"]["source_status"] == soil["source_status"]
    assert pad["bearing"]["q_max_unrounded_kpa"] == pytest.approx(pressure, rel=1e-10, abs=1e-9)
    assert pad["bearing"]["q_max_unrounded_kpa"] <= qa
    assert pad["bearing"]["passed"] is True


def _workbook_values(content, title="metadata"):
    from openpyxl import load_workbook

    sheet = load_workbook(io.BytesIO(content))[title]
    return {str(row[0]): row[1] for row in sheet.iter_rows(values_only=True) if row[0] is not None}


def _pdf(content):
    import pymupdf

    return pymupdf.open(stream=content, filetype="pdf")


def _plan_schedule_rows(drawn, geometry, record, register, run_id):
    """Check displaced marks against this room before comparing the complete printed cells."""
    from app.services.generators.wet_room_details import detail_for, floor_section

    floor = record["floor_number"]
    datum, = (float(f["level_z_m"]) for f in geometry["floors"] if f["floor_number"] == floor)
    rooms = {key: room for key, room in drawn.items() if room["floor"] == floor}
    displaced = record["schedule_references"]
    assert displaced.keys() <= rooms.keys(), (floor, displaced.keys() - rooms.keys())
    wall_codes = {"wall_brick_100": "W100", "wall_brick_150_nonbearing": "W150"}
    rows = Counter()
    for key, room in rooms.items():
        section = floor_section(datum, detail_for(register, run_id, key, floor))
        level = f"SL {datum:+.3f}"
        if section["finish_m"] is not None:
            level = f"FFL {section['finish_m']:+.3f}"
        elif section["concrete_m"] is not None:
            level = f"RC {section['concrete_m']:+.3f}"
        walls = {wall_codes[w["wall_type_code"]] for w in geometry["walls"]
                 if str(w.get("room_id")) == key and w.get("wall_type_code") in wall_codes}
        marks = displaced.get(key, [])
        assert marks == [mark for mark in [level, *sorted(walls)] if mark in marks], (key, marks, level, walls)
        rows[(" · ".join([room["name"], *marks]), f"{room['area_m2']:.2f}")] += 1
    return rows


def _register_pages(rcp):
    """The ceiling register of E3: one page or more, always at the end."""
    held = [page.number for page in rcp if "CEILING MATERIAL REGISTER" in page.get_text()]
    assert held == list(range(len(rcp) - len(held), len(rcp))) and held, held
    return [rcp[number] for number in held]


async def _batch_metadata(session, run_id, records):
    """Match the latest valid files without streaming a second copy of every document."""
    from sqlalchemy import select

    from app.models.drawing_export import Export
    from app.services.package_bundles import _load_export_index

    index = await _load_export_index(session, run_id)
    ids = {index[code].id: code for code in records}
    assert len(ids) == len(records)
    for export_id, code in ids.items():
        assert str(export_id) == records[code]["id"]
    rows = await session.execute(select(Export.id, Export.export_metadata).where(
        Export.design_run_id == run_id, Export.id.in_(list(ids))))
    metadata = {ids[row.id]: row.export_metadata for row in rows}
    assert metadata.keys() == records.keys()
    for code, record in records.items():
        assert metadata[code]["batch_id"] == record["batch_id"]
    return metadata


async def check_run_outputs(client, headers, config, session, project, run, case, rooms, pair, *, boq, delivery=None):
    """Return the run's output ledger. `rooms` is the current or historical room list by code."""
    from app.api.bim_lapin import _build_scene_for_run
    from app.models.run_results import DesignRun
    from app.services.cross_artifact_trace import build_document_parity
    from app.services.opening_register import classify_openings, opening_schedule_type
    from app.services.package_bundles import _load_export_map

    async def get(path, **kwargs):
        response = await client.get("/api/v1" + path, headers=headers, **kwargs)
        assert response.status_code == 200, (path, response.text[:600])
        return response

    run_id = run["id"]
    geometry = run["input_snapshot"]["architecture_geometry"]
    codes = {str(r["id"]): code for code, r in rooms.items()}
    source = {str(r["id"]): r for r in geometry["rooms"]}
    openings = {str(o["id"]): o for o in geometry["openings"]}
    scheduled = {}
    for opening in classify_openings(geometry["openings"], geometry["rooms"]):
        if opening_schedule_type(opening) is not None:
            scheduled[str(opening["id"])] = opening
    kinds = Counter(str(o["opening_type"]) for o in openings.values())
    if delivery:
        delivery.pending = "Results"
    result_rows = (await get(f"/design-runs/{run_id}/calc-results")).json()
    calculations = {r["discipline"]: r["output_data"] for r in result_rows}
    if delivery:
        delivery.pending = "2D"
    canvas = (await get(f"/projects/{project}/canvas-data", params={"run_id": run_id})).json()
    drawn = {r["room_id"]: {**r, "floor": f["floor_number"]} for f in canvas["floors"] for r in f["rooms"]}
    if delivery:
        delivery.pending = "3D"
    scene, _ = await _build_scene_for_run(session, await session.get(DesignRun, UUID(run_id)))
    viewer = (await get(f"/projects/{project}/design-runs/{run_id}/bim/scene.json")).json()
    if delivery:
        delivery.pending = "BOQ"
    if delivery:
        await delivery.readback(session, result_rows, canvas, scene, viewer, boq)
    ledger = {}

    def check(output, test):
        """Keep going after a mismatch so one run shows every inconsistent output."""
        try:
            detail, status = test(), "PASS"
        except Exception as exc:
            import traceback
            frame = traceback.extract_tb(exc.__traceback__)[-1]
            detail, status = f"{type(exc).__name__} at {frame.name}:{frame.lineno}: {str(exc)[:700]}", "FAIL"
        previous = ledger.get(output)
        if previous:
            status = "FAIL" if "FAIL" in (status, previous["status"]) else "PASS"
            detail = f"{previous['detail']} | {detail}"
        ledger[output] = {"status": status, "detail": str(detail)}

    # Every document the product lists, through the same endpoints the Studio uses.
    if delivery:
        delivery.pending = "Registry"
    available = [row["code"] for row in (await get("/exports/available")).json()]
    if delivery:
        delivery.registry(available)
        delivery.pending = "Documents"
    export_ids = {}
    files, metadata = {}, {}
    keep = os.getenv("GITHUB_ACTIONS") == "true" and os.getenv("RF05_VIEWER_EVIDENCE") == "1"
    directory = Path(config.getoption("xmlpath")).resolve().parent if keep else None
    records = None
    if os.getenv("SCAFFOLD_TEST_BATCH") == "1":
        from scratch.ci.github.export_batch import issued_exports

        async def listed(path):
            return (await get(path)).json()

        async def issue(path):
            response = await client.post("/api/v1" + path, headers=headers)
            assert response.status_code == 202
            return response.json()

        # The web allows 300 seconds for one document, so keep the drawing time of each one as evidence.
        times = [logging.getLogger(f"scaffold.{name}") for name in ("services.exports", "generators.dxf")]
        levels = [log.level for log in times]
        handler = logging.FileHandler(directory / f"render-times-{case}.log", encoding="utf8") if directory else logging.NullHandler()
        for log in times:
            log.disabled = False  # The migration setup switches off every logger that exists by then.
            log.setLevel(logging.INFO)
            log.addHandler(handler)
        try:
            records = await issued_exports(run_id, available, get=listed, start=issue)
        finally:
            for log, level in zip(times, levels, strict=True):
                log.removeHandler(handler)
                log.setLevel(level)
            handler.close()
        # The authenticated downloads below still read and check every file.
        session.expire_all()
        metadata = await _batch_metadata(session, UUID(run_id), {code: records[code] for code in available})

    for code in sorted(available, key=lambda value: value == "A-00"):
        if records is not None:
            record = records[code]
        else:
            response = await client.post(f"/api/v1/design-runs/{run_id}/exports/{code}", headers=headers)
            if response.status_code != 200:
                ledger[code] = {"status": "NOT PRODUCED", "detail": response.text[:700]}
                continue
            record = response.json()
            metadata[code] = record["metadata"]
        export_ids[code] = record["id"]
        files[code] = (await get(f"/exports/{record['id']}/download")).content
        assert len(files[code]) == record["file_size_bytes"]
        if directory:
            with (directory / f"document-{case}-{code}.{record['file_format']}").open("xb") as out:
                out.write(files[code])

    def opens(code):
        content = files[code]
        assert len(content) > 100
        silent = places_without_notice(content)
        assert not silent, f"{code} does not say NOT FOR CONSTRUCTION on {silent[:5]}"
        if content.startswith(b"%PDF"):
            with _pdf(content) as document:
                text = " ".join(" ".join(page.get_text().split()) for page in document)
                references = set(re.findall(r"REF: ([0-9A-F]{8})\b", text))
                assert references <= {run_id[:8].upper()}, references
                cut = [line for page in document for line in page.get_text().splitlines() if "…" in line]
                assert not cut, f"{code} prints shortened text: {cut[:3]}"
                if code == "X2":
                    summaries = [
                        " ".join(page.get_text().split()) for page in document
                        if "(Validation Summary)" in page.get_text()
                    ]
                    assert len(summaries) == 1 and "(Total Rules Checked)" in summaries[0], (
                        "X2 split heading or missing outcome total", case
                    )
                if code == "STR-CALC" and "Civil Level 2 Preliminary Design" in text:
                    assert text.count("6.1 Seismic and Site Data") == 1, case
                    assert text.count("6.2 Civil Level 2 Preliminary Design") == 1, case
                    assert "Section 6.2 below" in text and "Section 6 below" not in text, case
                return f"{len(document)} page(s), run reference {'printed' if references else 'not printed'}"
        if content.startswith(b"PK"):
            from openpyxl import load_workbook
            from zipfile import ZipFile

            names = ZipFile(io.BytesIO(content)).namelist()
            if "xl/workbook.xml" in names:
                return f"{len(load_workbook(io.BytesIO(content)).sheetnames)} sheet(s)"
            return f"{len(names)} file(s)"
        return f"{len(content)} bytes"

    for code in files:
        check(code, lambda code=code: opens(code))

    def floor_plan_dimensions():
        from app.services.drawing_review import pair_floor_plan

        report = pair_floor_plan(files["FLR-PLAN-DXF"], files["FLR-PLAN-PDF"], run_id)
        if directory:
            (directory / f"paired-plan-{case}.json").write_text(json.dumps(report, ensure_ascii=False), encoding="utf8")
        evidence = [r for r in report["checks"] if r["check"] == "floor_plan_pdf_evidence"]
        assert len(evidence) == 1 and evidence[0]["file_count"] == 1 and evidence[0]["pass"] is True, report["errors"]
        assert report["verdict"] == "PASS" and report["floor_count"] == len(geometry["floors"]), report["errors"]
        return f"Plan dimensions only, {report['floor_count']} floor(s), PDF SHA256 {report['pdf_sha256']}"

    def plan_axes_are_the_column_lines():
        from zipfile import ZipFile

        import ezdxf

        frame = {(row["axis_direction"], row["axis_label"]): 1000 * float(row["position_m"])
                 for row in geometry["ancillary_geometry"].get("structural_grids_v2") or []}
        if not frame:
            return "No column lines in this run"
        plans = 0
        with ZipFile(io.BytesIO(files["FLR-PLAN-DXF"])) as package:
            for name in (n for n in package.namelist() if n.endswith(".dxf")):
                drawn = {}
                drawing = ezdxf.read(io.StringIO(package.read(name).decode("utf8")))
                for line in drawing.modelspace().query("LINE"):
                    tags = [str(tag.value) for tag in line.get_xdata("SCAFFOLD")] if line.has_xdata("SCAFFOLD") else []
                    if "GRID" not in tags:
                        continue
                    direction = "X" if abs(line.dxf.start.x - line.dxf.end.x) < 1 else "Y"
                    label = next(tag[5:] for tag in tags if tag.startswith("axis="))
                    drawn.setdefault((direction, label), set()).add(
                        round(line.dxf.start.x if direction == "X" else line.dxf.start.y))
                if drawn:
                    plans += 1
                    assert drawn == {key: {round(value)} for key, value in frame.items()}, (name, drawn, frame)
        assert plans
        return f"{len(frame)} column lines have the same name and position in {plans} plan drawings"

    def plan_labels_are_clear():
        from zipfile import ZipFile

        with ZipFile(io.BytesIO(files["FLR-PLAN-DXF"])) as package:
            verdict = json.loads(package.read("proofs/cad_acceptance_verdict.json"))
        bad = [reason for reason in verdict["failure_reasons"]
               if "label_clearance failed" in reason or "readable_bounds failed" in reason]
        assert not bad, bad
        return "No room label touches another label or a symbol"

    # Supplemental evidence on the existing record-only CAD row. This does not assess other views.
    if directory and "FLR-PLAN-DXF" in files:
        check("FLR-PLAN-DXF", floor_plan_dimensions)
        check("FLR-PLAN-DXF", plan_axes_are_the_column_lines)
        check("PLAN-LABELS", plan_labels_are_clear)

    def one_basis():
        basis = {code: row.get("design_basis_hash") for code, row in metadata.items()}
        assert all(basis.values()) and len(set(basis.values())) == 1, basis
        return f"{len(basis)} documents share one design basis"

    check("DESIGN-BASIS", one_basis)

    if case.startswith("hip"):
        def hip_design_sources():
            from copy import deepcopy
            from types import SimpleNamespace
            from app.services.calculators import hip_panel, hip_roof_frame
            from app.services.generators.electrical_models import ElectricalModelError, _resolve_panel_basis

            snap = run["input_snapshot"]
            frame = hip_roof_frame.read(snap)
            roof, = geometry["ancillary_geometry"]["roof_planes"]
            solved = roof["properties"]["solved_geometry"]
            assert frame["geometry_sha256"] == solved["geometry_sha256"]
            assert frame["basis"]["gravity_defaults_kn_m2"] == snap["residential_roof_design_inputs"]["gravity_defaults_kn_m2"]
            assert not frame["construction_release"] and len(frame["faces"]) == len(solved["faces"]) == 6
            counts = Counter(m["role"] for m in frame["members"])
            assert (counts["valley"], counts["ridge"], counts["hip"], counts["eave"]) == (1, 2, 6, 6)
            for face in solved["faces"]:
                members = [m for m in frame["members"] if m["face"] == face["id"]]
                assert {"rafter", "purlin"} <= {m["role"] for m in members}
                polygon = Polygon([p[:2] for p in face["vertices_mm"]]).buffer(.01)
                for member in members:
                    assert all(polygon.covers(Point(p[:2])) for p in member["axis_mm"])
            assert all(0 < f["pitch_mm"] <= 1000 for f in frame["faces"])
            assert len(frame["checks"]) == 2 and all(c["passes"] for c in frame["checks"])
            assert frame["upper_grid_mm"] and not any(m["length_mm"] <= 0 for m in frame["members"])
            stale = deepcopy(snap)
            stale["hip_roof_framing"]["members"][0]["length_mm"] += 1
            with pytest.raises(ValueError):
                hip_roof_frame.read(stale)
            with _pdf(files["A7"]) as sheet:
                assert frame["sha256"] in sheet.metadata["keywords"].split()
                assert frame["sha256"][:8] in " ".join(p.get_text() for p in sheet)
            profiles = {i: op["properties"]["section_assembly_profile"] for i, op in openings.items()
                        if op["opening_type"] in ("door", "window")}
            # Two of them are the split window of the living room.
            assert len(profiles) == 28 and all(p["source_status"] == "derived_preliminary" for p in profiles.values())
            finishes = {f["room_id"]: f for f in snap["architecture"]["ceiling_finishes"]}
            required = {i for i, room in source.items() if room["room_type"] not in ("terrace", "parking")}
            assert required <= finishes.keys(), [(source[i]["room_type"], i) for i in required - finishes.keys()]
            assert set(finishes) == required and len(finishes) == 17
            assert len(snap["hip_ceiling_review"]) == len(source) == 19
            habitable = [i for i in required if source[i]["room_type"] in ("living_room", "bedroom")]
            assert len(habitable) == 5
            for i in habitable:
                main = 2800 if source[i]["room_type"] == "living_room" else 2700
                assert finishes[i]["height_above_floor_mm"] == main, (case, i, finishes[i])
            parking = snap["brief_parking_clearance"]
            assert parking["ceiling_target_m"] == 3 and parking["exposed_slab_height_m"] >= 3
            vehicle = parking["vehicle_route"]
            assert vehicle["status"] == "PASS" and vehicle["minimum_mm"] >= 2600, (case, vehicle)
            assert str(vehicle["run_id"]) == str(run_id)
            assert {s["kind"] for s in vehicle["route"]["segments"]} >= {"bay", "portal", "approach"}
            from app.services.calculators.clearance_geometry import ceiling_room_geometry
            from app.services.generators.ceiling_finish_model import validate_beam_drops, read_ceiling_finish

            changed = [f for f in finishes.values() if f.get("beam_drops")]
            assert changed
            for row in changed:
                bound = read_ceiling_finish({**source[row["room_id"]], "ceiling_finish": row},
                                            row["floor_id"], spec_id=geometry["spec_id"])
                validate_beam_drops({row["room_id"]: bound}, geometry)
                room_geometry = ceiling_room_geometry(geometry, row)
                assert room_geometry["run_id"] == str(run_id) and room_geometry["unit"] == "mm"
                assert {r["beam_id"] for r in room_geometry["regions"]} == {
                    None, *(d["beam_id"] for d in row["beam_drops"])}
                if directory:
                    (directory / f"ceiling-{case}-{row['room_id']}.json").write_text(json.dumps(room_geometry))
            with _pdf(files["E3"]) as rcp:
                labels = " ".join(page.get_text() for page in rcp)
                assert "EXPOSED SLAB" in labels and "OPEN TERRACE" in labels
                pages = _register_pages(rcp)
                register = " ".join(page.get_text() for page in pages)
                assert "CEILING COORDINATION" in register and "Default" in register and "Brief" in register
                assert all(r["name"] in register for r in source.values())
                rows = Counter(" ".join(block[4].split()) for page in pages for block in page.get_text("blocks"))
                slab = parking["exposed_slab_height_m"] * 1000
                assert rows[f"1 Parking EXPOSED SLAB 3000 {slab:.0f} 0 Brief"] == 1, (case, rows)
                lowest = vehicle["lowest"]
                route = (f"Vehicle route (frame only) / required {vehicle['required_mm']:g} mm / "
                         f"minimum {vehicle['minimum_mm']:g} mm at {lowest['code'] or 'opening ' + lowest['obstacle_id'][:8]}")
                assert route in " ".join(register.split())
                expected = Counter()
                levels = {str(f["id"]): f["floor_number"] for f in geometry["floors"]}
                targets = {t["room_id"]: t for t in snap["brief_ceiling_targets"]}
                params = {p["room_id"]: p for p in snap["preliminary_ceiling_parameter_register"]}
                for row in changed:
                    main = row["height_above_floor_mm"]
                    rid = row["room_id"]
                    low = min(d["height_above_floor_mm"] for d in row["beam_drops"])
                    target = targets[rid]["target_m"] * 1000
                    assert targets[rid]["minimum_finish_height_m"] == pytest.approx(low / 1000)
                    assert targets[rid]["status"] == ("MODELED_BELOW_TARGET" if low < target else "MODELED_TARGET_REACHED")
                    assert params[rid]["target_met"] == (low >= target)
                    pair = f"{target:.0f} {main:.0f}/{low:.0f} {max(0., target - low):.0f} "
                    assert any(pair in line and source[rid]["name"] in line for line in rows), (case, rid, pair)
                    for drop in row["beam_drops"]:
                        strip = drop["height_above_floor_mm"]
                        expected[f"{levels[str(row['floor_id'])]} {source[row['room_id']]['name']} "
                                 f"{drop['beam_code']} {main:.0f} {strip:.0f} {main - strip:.0f} "
                                 f"{drop['beam_id'][:8]}"] += 1
                assert sum(expected.values()) > 0 and not expected - rows, (case, expected - rows)
            from dataclasses import replace
            bad = replace(bound, drops=(replace(bound.drops[0], beam_code="WRONG"),))
            with pytest.raises(ValueError, match="DROP_BEAM"):
                validate_beam_drops({bad.room_id: bad}, geometry)
            stair, = geometry["ancillary_geometry"]["stair_shafts"]
            steps = stair["properties"]["stair_geometry"]
            clearance = snap["hip_stair_clearance"]
            if directory:
                (directory / f"headroom-{case}.json").write_text(json.dumps(clearance, default=str))
            assert clearance["run_id"] == str(run_id) and clearance["shaft_id"] == str(stair["id"])
            assert clearance["geometry_sha256"] == steps["geometry_sha256"]
            assert clearance["status"] == "PASS" and clearance["measured_mm"] >= 1900, clearance
            assert {s["surface_id"] for s in clearance["surfaces"]} == {
                *(t["id"] for f in steps["flights"] for t in f["treads"]), *(p["id"] for p in steps["landings"])}
            assert steps["riser_count"] == 18 and len(clearance["surfaces"]) == 19
            assert steps["rise_mm"] == pytest.approx(3200 / 18) and steps["net_going_mm"] == 260
            with _pdf(files["A6"]) as sections:
                section = next(p.get_text() for p in sections if "BUILDING SECTION B-B" in p.get_text())
                assert f"Stair headroom {clearance['measured_mm']:.1f} mm" in section
                assert clearance["lowest"]["surface_id"] in section
            assert {r["decision"] for r in snap["hip_ceiling_review"]} == {
                "EXPOSED_SLAB_REVIEW", "OPEN_TERRACE_REVIEW", "PRELIMINARY_BOARD",
            }
            for item in snap["preliminary_ceiling_parameter_register"]:
                assert item["overhead_sources"]
                assert item["height_above_floor_mm"] == finishes[item["room_id"]]["height_above_floor_mm"]
            assert len([r for r in calculations["boq"]["items"] if r.get("kind") == "ceiling_finish"]) == 17
            calc = calculations["electrical"]
            placement = calc["service_panel_placement"]
            assert "clearance_alternative" not in placement
            assert placement["placement_review"]["status"] == "plan_screened"
            assert not placement["placement_review"]["obstacles"]
            assert placement["placement_review"]["door_hinge_basis"] == "any_position_in_wall"
            # Measure the panel area against every leaf again, with the hinge at the finished wall face.
            zones = [Polygon(placement["placement_review"][key]) for key in ("cabinet_xy_m", "working_xy_m")]
            hosts = {str(w["id"]): w for w in geometry["walls"]}
            leaves = [o for o in geometry["openings"] if o["opening_type"] == "door" and o.get("swing_side")
                      and str(o["floor_id"]) == str(placement["floor_id"])]
            assert leaves, case
            for door in leaves:
                wall, width = hosts[str(door["wall_segment_id"])], door["width_m"]
                p0, p1 = ((wall[f"{end}_x_m"], wall[f"{end}_y_m"]) for end in ("start", "end"))
                ux, uy = ((b - a) / math.dist(p0, p1) for a, b in zip(p0, p1, strict=True))
                right = door["swing_side"] == "right"
                opens = 1 if door["swing_direction"] in ("in", "inward") else -1
                nx, ny, reach = -uy * opens, ux * opens, wall["thickness_m"] / 2 + .02
                at = door["position_along_wall_m"] + (width if right else 0)
                hinge = Point(p0[0] + ux * at + nx * reach, p0[1] + uy * at + ny * reach)
                shut = -2 if right else 2
                quarter = Polygon([(hinge.x + ux * shut * a + nx * b, hinge.y + uy * shut * a + ny * b)
                                   for a, b in ((0, 0), (1, 0), (1, 2), (0, 2))])
                leaf = hinge.buffer(width).intersection(quarter)
                assert not any(leaf.intersects(zone) for zone in zones), (case, door["id"])
            layout = calc["panel_basis"]["way_layout"]
            assert layout == hip_panel.layout(calc) and len(layout["circuit_slots"]) == 23
            assert calc["main_breaker_a"] == layout["main"]["amps"] == 40
            assert layout["main"]["reference"] == "A9F84340"
            # Keep the saved 40 A layout attached. Neither the selector nor the
            # document resolver may reuse it for an unsupported replacement main.
            model = SimpleNamespace(calc_results={"electrical": calc}, house_ledger={},
                                    mep_design_basis=snap.get("mep_design_basis") or {})
            branches = [SimpleNamespace(**row) for row in calc["circuits"]]
            _, resolved = _resolve_panel_basis(model, branches, {})
            assert resolved["main"] == layout["main"] and not resolved["unplaced_circuit_ids"]
            for amps in (50, 63):
                altered = deepcopy(calc)
                altered["main_breaker_a"] = amps
                assert hip_panel.layout(altered) is None, (case, amps)
                model.calc_results["electrical"] = altered
                with pytest.raises(ElectricalModelError, match="HIP DIN layout"):
                    _resolve_panel_basis(model, branches, {})
            positions = set()
            for circuit in calc["circuits"]:
                slot, = layout["circuit_slots"][circuit["circuit_id"]]
                way = layout["ways"][slot - 1]
                assert way["phase"] == circuit["phase"] and way["row"] in (2, 3, 4)
                for module in range(way["start_module"], way["start_module"] + way["modules"]):
                    assert 1 <= module <= 18 and (way["row"], module) not in positions
                    positions.add((way["row"], module))
            return f'{len(frame["members"])} axes / {len(finishes)} finishes / {len(profiles)} depths / 23 RCBO'

        check("HIP-CAD-DRAFT", hip_design_sources)
    if directory and case.startswith(("hip", "muji")):
        snap = run["input_snapshot"]
        out = {key: snap.get(key) for key in ("hip_roof_framing", "brief_ceiling_targets", "hip_ceiling_review",
                                              "preliminary_ceiling_parameter_register", "roof_design_review",
                                              "brief_parking_clearance", "hip_stair_clearance", "architecture")}
        out["electrical"] = calculations.get("electrical")
        if case.startswith("hip"):
            out["ceiling_inputs"] = {key: geometry[key] for key in ("rooms", "openings", "walls", "floors", "boundaries")}
            out["ceiling_inputs"]["beams"] = geometry["ancillary_geometry"]["beams_v2"]
        (directory / f"cad-draft-{case}.json").write_text(json.dumps(out, ensure_ascii=False, default=str))

    def canvas_matches():
        assert canvas["run_id"] == run_id
        assert drawn.keys() == source.keys() == codes.keys()
        for key, room in drawn.items():
            assert room["room_type"] == source[key]["room_type"] == rooms[codes[key]]["room_type"]
            assert room["name"] == rooms[codes[key]]["name"]
            assert room["area_m2"] == pytest.approx(float(source[key]["area_sqm"]), abs=0.011), room["name"]
        assert {o["opening_id"] for f in canvas["floors"] for o in f["openings"]} == set(openings)
        return f"{len(drawn)} rooms, {dict(kinds)}"

    check("2D-CANVAS", canvas_matches)

    outlines = {s["room_id"]: Polygon(s["polygon_m"]) for s in scene["spaces"]}

    def scene_matches():
        assert viewer["lineage"]["design_run_id"] == run_id
        spaces = {s["room_id"]: s for s in scene["spaces"]}
        assert spaces.keys() == source.keys()
        for key, space in spaces.items():
            room = drawn[key]
            assert (space["code"], space["name"], space["room_type"]) == (
                codes[key], room["name"], room["room_type"])
            centre = (room["x"] + room["width"] / 2, room["y"] + room["length"] / 2)
            assert outlines[key].centroid.distance(Point(centre)) < 0.05, space["code"]
        assert Counter(str(o["opening_type"]) for o in scene["openings"]) == kinds
        if case.startswith("hip"):
            installed = scene["vehicle_clearance"]
            if directory:
                (directory / f"vehicle-{case}.json").write_text(json.dumps(installed, default=str))
            assert installed["services_included"] and installed["run_id"] == run_id
            assert installed["status"] == "PASS" and installed["minimum_mm"] >= 2600, installed
            parking = run["input_snapshot"]["brief_parking_clearance"]
            envelope = parking["luminaire_envelope"]
            assert installed["luminaire_envelope"] == envelope and envelope["status"] == "PROVISIONAL"
            bay = installed["route"]["room_id"]
            assert installed["wall_plate_reservation"] == parking["wall_plate_reservation"]
            wall_devices = {d["id"]: d for d in calculations["electrical"]["coordination_devices"]
                            if d["type"] in {"switch", "receptacle"} and d.get("room_id") == bay}
            plates = installed["wall_plates"]
            assert len(plates) == len(wall_devices) == 4 and {p["id"] for p in plates} == wall_devices.keys()
            for plate in plates:
                item = wall_devices[plate["id"]]
                assert plate["host_wall_id"] == item["host_wall_id"] and plate["run_id"] == run_id
                landing, = [loc for circuit in calculations["electrical"]["circuits"]
                            for loc in (circuit.get("stair_lighting_group") or {}).get("floor_locations", [])
                            if loc["floor_id"] == item["floor_id"]]
                for key in ("switch_anchor_m", "light_anchor_m"):
                    anchor = landing[key]
                    assert math.dist((item["x_m"], item["y_m"]), (anchor["x_m"], anchor["y_m"])) >= .4
                footprint = Polygon(plate["polygon_mm"])
                assert footprint.area == pytest.approx(120 * 20)
                assert all(footprint.disjoint(Polygon(s["polygon_mm"])) for s in installed["route"]["segments"])
            lights = {d["id"]: d for d in calculations["electrical"]["coordination_devices"]
                      if d["type"] == "light" and d.get("room_id") == bay}
            bodies = installed["luminaire_bodies"]
            assert len(bodies) == len(lights) == 6 and {b["id"] for b in bodies} == lights.keys()
            for body in bodies:
                light = lights[body["id"]]
                assert body["element_id"] == light["mounting_height_source"]["element_id"]
                assert light["mounting_height_m"] == pytest.approx(parking["exposed_slab_height_m"])
                assert body["bottom_z_mm"] == pytest.approx(2974)
                assert Polygon(body["polygon_mm"]).area == pytest.approx(170 ** 2)
            items = [i for i in calculations["boq"]["items"] if i.get("kind") == "ceiling_finish"]
            ceiling_rows = scene["ceilings"]
            finishes = run["input_snapshot"]["architecture"]["ceiling_finishes"]
            assert {c.get("finish_id", c["id"]) for c in ceiling_rows} == {f["finish_id"] for f in finishes}
            assert len({c["id"] for c in ceiling_rows}) == len(ceiling_rows)
            bases = {s["id"]: s["elevation_m"] for s in scene["storeys"]}
            for finish in finishes:
                key = finish["finish_id"]
                grouped = [c for c in ceiling_rows if c.get("finish_id", c["id"]) == key]
                assert all((c["floor_id"], c["room_id"], c["material_ref"]) ==
                           (finish["floor_id"], finish["room_id"], finish["material_ref"]) for c in grouped)
                drops = {d["drop_id"]: d for d in finish.get("beam_drops", [])}
                assert set(drops) == {c["id"] for c in grouped if c.get("part") == "drop"}
                for c in grouped:
                    if c.get("part") == "return":
                        assert c["beam_id"] and c["thickness_m"] > 0
                        continue
                    shape = Polygon(c["exterior_m"], c["holes_m"])
                    assert shape.is_valid and shape.area == pytest.approx(c["area_m2"])
                    row = drops.get(c["id"], finish)
                    if c["id"] in drops:
                        assert c["beam_id"] == row["beam_id"]
                        strip = Polygon([(x / 1000, y / 1000) for x, y in row["polygon_mm"]])
                        assert shape.symmetric_difference(strip).area < 1e-8
                    assert c["z_top_m"] - c["thickness_m"] == pytest.approx(
                        bases[c["floor_id"]] + row["height_above_floor_mm"] / 1000)
                item, = [i for i in items if i.get("quantity_evidence_id") == f"boq.ceiling.{key}"]
                assert float(item["quantity"]) == pytest.approx(sum(c["area_m2"] for c in grouped), abs=.000501)
        return f"{len(spaces)} rooms at the canvas positions, {sum(kinds.values())} openings"

    check("3D-VIEWER", scene_matches)

    def furniture_matches():
        pieces = scene["furniture"]
        found = Counter()
        for piece in pieces:
            key = piece["room_id"]
            shape = box(piece["x_m"], piece["y_m"], piece["x_m"] + piece["width_m"], piece["y_m"] + piece["depth_m"])
            assert piece["room_type"] == source[key]["room_type"], piece["name"]
            assert outlines[key].buffer(0.01).covers(shape), (codes[key], piece["name"])
            found[codes[key]] += 1
        needed = {code for code, r in rooms.items()
                  if r["room_type"] in {"bedroom", "living_room", "dining_room", "kitchen", "bathroom"}}
        assert needed <= found.keys(), sorted(needed - found.keys())
        layout = run["input_snapshot"].get("sanitary_layout")
        if case.startswith(("hip", "muji")):
            # The bodies in 3D are the fixtures of this Run, at the places its pipes serve.
            assert layout and layout["design_run_id"] == run_id
            fixtures = {f["fixture_id"]: f for f in calculations["sanitary"]["fixtures"]}
            drawn = {p["fixture_id"] for p in pieces if p.get("fixture_id")}
            assert drawn == fixtures.keys() == {row["fixture_id"] for row in layout["fixtures"]}
            assert all((row["x_m"], row["y_m"]) == (fixtures[row["fixture_id"]]["x_m"], fixtures[row["fixture_id"]]["y_m"])
                       for row in layout["fixtures"])
            picked = {f["id"]: f for f in viewer["layers"]["fixtures"]}
            assert picked.keys() == drawn
            for row in layout["fixtures"]:
                item = picked[row["fixture_id"]]
                assert item["tag"] == row["tag"]
                assert item["clearances"] == row["check"]
                x0, y0, _, x1, y1, _ = item["body_m"]
                assert [x0, y0, x1, y1] == pytest.approx(row["body_m"], abs=1e-4)
                if row["kind"] == "kitchen_sink":
                    continue
                clearance = row["check"]
                assert clearance["meets_targets"] is True, (case, row["tag"], clearance)
                widths = clearance["dry_entry_widths_mm"]
                review = (not widths or min(widths) < clearance["dry_entry_target_mm"]
                          or clearance["door_over_shower_m2"] > 0)
                assert clearance["wet_zone_review"] is review, (case, row["tag"], clearance)
        return dict(sorted(found.items()))

    check("FURNITURE", furniture_matches)

    def basin_clearance():
        layers = viewer["layers"]
        basins = [f for f in layers["fixtures"] if f["kind"] == "lavatory"]
        assert len(basins) == (3 if case.startswith("hip") else 2)
        pipes = [p for p in layers["xyz"] if p["system"] == "supply"]
        for basin in basins:
            x0, y0, low, x1, y1, high = basin["body_m"]
            body = box(x0, y0, x1, y1)
            branch, = [p for p in pipes if p["fixture_id"] == basin["id"]]
            assert branch["points"][-1][:2] == pytest.approx(basin["ports_m"]["supply"])
            for pipe in pipes:
                radius = pipe["outer_diameter_mm"] / 2000
                for a, b in zip(pipe["points"], pipe["points"][1:]):
                    if max(a[2], b[2]) + radius <= low or min(a[2], b[2]) - radius >= high:
                        continue
                    path = Point(a[:2]) if a[:2] == b[:2] else LineString((a[:2], b[:2]))
                    assert path.distance(body) >= radius - 1e-6, (case, basin["tag"], pipe["id"], a, b)
        return f"{len(basins)} basin bodies clear of cold pipes at outside diameter"

    if case.startswith(("hip", "muji")):
        check("BASIN-CLEARANCE", basin_clearance)

    def hot_water_comparison():
        from openpyxl import load_workbook

        snapshot = run["input_snapshot"]
        assert snapshot["sanitary_products"]["water_closet"]["code"] == "SAN-PRODUCT-2531SC-WT-0"
        assert snapshot["hot_water_study"] == "compare"
        comparison = calculations["sanitary"]["hot_water_study"]
        assert comparison["design_run_id"] == run_id and comparison["selection"] == "NONE_SELECTED"
        options = comparison["arrangements"]
        assert set(options) == {"point_of_use", "multipoint", "central"}
        assert not options["point_of_use"]["routes"]
        for name in ("multipoint", "central"):
            option = options[name]
            assert option["route_status"] == "DESIGNED_DRAFT", (name, option.get("route_finding"))
            assert option["routes"] and option["routes"] == viewer["layers"]["hot_water"][name]
            assert option["missing"]
        book = load_workbook(io.BytesIO(files["FIXTURE-SCHEDULE"]), read_only=True, data_only=True)
        try:
            sheet = book["ศึกษาน้ำร้อน"]
            _check_run_label(book, sheet, "A2", run_id)
            assert "NOT FOR CONSTRUCTION" in sheet["A1"].value
        finally:
            book.close()
        assert b"HOT-" not in files["BIM-MODEL"]
        if directory:
            (directory / f"study-{case}.json").write_text(json.dumps(comparison, ensure_ascii=False), encoding="utf8")
        return "3 preliminary arrangements, 2 draft route layers, no heater selected"

    if case.startswith(("hip", "muji")):
        check("HOT-WATER", hot_water_comparison)

    def ifc_matches():
        text = files["BIM-MODEL"].decode("utf8")
        if case.startswith(("hip", "muji")):
            from app.services.bim_lapin.ifc4_writer import render_ifc4_step

            raw_types = {w["id"]: w.get("wall_type_code") for w in geometry["walls"]}
            types = Counter()
            for wall in scene["walls"]:
                sources = {raw_types[key] or "wall_unspecified" for key in wall["source_wall_ids"]}
                assert wall["wall_type_code"] in sources, (case, wall["id"], sources)
                types[wall["wall_type_code"]] += 1
            assert types == Counter(w["wall_type_code"] for w in viewer["walls"])
            # MUJI also exports the parapets and gable closures as IfcWall.
            expected_walls = Counter((w["wall_type_code"], "STANDARD") for w in scene["walls"])
            for category, kind in (("parapet_walls", "PARAPET"), ("gable_walls", "POLYGONAL")):
                expected_walls.update((w["name"], kind) for w in scene.get(category) or [])
            exported = re.findall(r"IFCWALL\('[^']+',#\d+,'([^']+)',[^;\n]+,\.([A-Z]+)\.\)", text)
            assert Counter(exported) == expected_walls
            # A count can agree while one part is gone or two parts stand in each other's place.
            from tests.helpers.ifc_parts import broken_files, part_faults

            faults = part_faults(scene, text)
            assert not faults, faults[:6]
            broken_parts = broken_files(text)
            assert {"IFCWALL without a body", "IFCWINDOW without a body", "two IFCWINDOW exchanged",
                    "IFCBEAM without a body", "a drain of another type", "two drains exchanged",
                    "two drains with each other's data"} <= broken_parts.keys()
            for name, content in broken_parts.items():
                assert content != text and part_faults(scene, content), f"The part check misses: {name}"
            lamps = [d for d in scene["electrical_devices"] if d["type"] == "light"]
            assert text.count("IFCLIGHTFIXTURE(") == len(lamps)
            hosts = re.findall(r"IFCPROPERTYSINGLEVALUE\('LightHostId',\$,IFCTEXT\('([^']+)'\)", text)
            assert Counter(hosts) == Counter(d["mounting_height_source"]["element_id"] for d in lamps)
            lamp = next(d for d in lamps if d["mounting_height_source"].get("finish_id"))
            for change in ({"room_id": "other"}, {"mounting_height_m": lamp["mounting_height_m"] + .001}):
                broken = [{**d, **change} if d is lamp else d for d in scene["electrical_devices"]]
                with pytest.raises(ValueError, match="Light finish mismatch"):
                    render_ifc4_step({**scene, "electrical_devices": broken})
        if case.startswith("hip"):
            assert text.count("IFCTEXT('provisional_clearance_body')") == 6
            assert text.count("IFCTEXT('911401735842')") == 6
            stair, = scene["stairs"]
            shaft, = geometry["ancillary_geometry"]["stair_shafts"]
            model = shaft["properties"]["stair_geometry"]
            assert stair["id"] == shaft["id"] and len(stair["railings"]) == 4
            guards = geometry["ancillary_geometry"]["guards_v2"]
            edge_guards = [g for g in guards if g["kind"] != "stair_rail"]
            assert {g["id"] for g in scene["guards"]} == {g["id"] for g in edge_guards} and len(edge_guards) == 4
            assert text.count("IFCRAILING(") == len(stair["railings"]) + len(edge_guards)
            assert all(g["passed"] and g["infill"].get("clear_gap_mm", 0) <= 100 for g in guards), guards
            assert all(text.count(f"'{g['id']}',.GUARDRAIL.") == 1 for g in edge_guards)
            assert len(stair["flights"]) == 2 and len(stair["landings"]) == 1
            for flight in model["flights"]:
                pair = []
                for source_key, suffix in (("outer_rail_centreline_mm", "rail"),
                                           ("inner_rail_centreline_mm", "rail-inner")):
                    key = f"{stair['id']}:{flight['id']}:{suffix}"
                    rail, = [r for r in stair["railings"] if r["id"] == key]
                    assert text.count(f"'{key}',.GUARDRAIL.") == 1
                    assert rail["height_m"] * 1000 == pytest.approx(model["profile"]["rail_centreline_height_mm"])
                    for a, b in zip(rail["points_m"], flight[source_key], strict=True):
                        assert [value * 1000 for value in a] == pytest.approx(b, abs=.051)
                    pair.append(rail["points_m"])
                for a, b in zip(*pair, strict=True):
                    assert math.dist(a[:2], b[:2]) * 1000 - 45 >= model["profile"]["clear_width_mm"] - .001
            # Use the complete run so a bad ID cannot be masked by a missing fixture dependency.
            parts = scene["ceilings"]
            i = next(i for i, part in enumerate(parts) if part.get("part") == "drop")
            other = next(s["id"] for s in scene["storeys"] if s["id"] != parts[i]["floor_id"])
            for damage in ({"floor_id": other}, {"room_id": "absent"}, {"beam_id": "absent"}, {"floor_id": "absent"}):
                corrupted = [*parts[:i], {**parts[i], **damage}, *parts[i + 1:]]
                with pytest.raises(ValueError, match="Ceiling part"):
                    render_ifc4_step({**scene, "ceilings": corrupted})
            for key, field in (("FinishId", "finish_id"), ("PartId", "id"), ("BoardPart", "part")):
                actual = re.findall(rf"IFCPROPERTYSINGLEVALUE\('{key}',\$,IFCTEXT\('([^']+)'\)", text)
                expected = [c.get(field, "main" if field == "part" else c["id"]) for c in scene["ceilings"]]
                assert Counter(actual) == Counter(expected), key
        spaces = {(a, b, c) for a, b, c in re.findall(
            r"IFCSPACE\('[^']*',#\d+,'([^']*)','([^']*)',\$,#\d+,#\d+,'([^']*)'", text)}
        assert spaces == {(codes[k], r["room_type"], r["name"]) for k, r in drawn.items()}, spaces
        counts = {name: text.count(f"={entity}(") + text.count(f"= {entity}(") for name, entity in (
            ("door", "IFCDOOR"), ("window", "IFCWINDOW"), ("void", "IFCOPENINGELEMENT"))}
        assert (counts["door"], counts["window"]) == (kinds["door"], kinds["window"]), counts
        circles = sum(o["opening_subtype"] == "fixed_circular_infill" for o in openings.values())
        with _pdf(files["A-11"]) as cards:
            card_text = " ".join(" ".join(page.get_text() for page in cards).split())
        assert ("ช่องแสงกลมติดตาย" in card_text) == bool(circles)
        assert text.count(",'fixed_circular_infill',") == text.count("IFCCIRCLEHOLLOWPROFILEDEF(") == circles
        return f"{len(spaces)} spaces, {counts}, {circles} round"

    check("BIM-MODEL", ifc_matches)

    def pipes_have_one_length():
        """The measured axes, the register, the quantity sheet and the IFC give the same pipes."""
        from openpyxl import load_workbook
        from tests.helpers.pipe_truth import check_pipes

        register = calculations["sanitary"]["route_measurements"]
        if case.startswith("hip"):
            risers = [row for row in register["rows"] if row.get("from_floor") != row.get("to_floor")]
            assert len(risers) == 3 and {row["system"] for row in risers} == {"soil", "supply", "vent"}
            assert all(row["length_m"] and row["missing_z"] == 0 for row in risers)
        facts = check_pipes(scene)
        outside = {("PVC", 50): 60, ("PVC", 100): 114, ("PPR", 20): 20, ("PPR", 32): 32}
        for p in scene["sanitary"]["pipes"]:
            assert p["outer_diameter_mm"] == outside[p["material"], p["dn_mm"]], p["id"]
        for field, count in (("pipe_pairs", facts["pairs"]), ("leg_pairs", facts["leg_pairs"])):
            assert scene["pipe_route_review"][field] == {"tested": count, "expected": count}
        assert register["missing_z_count"] == register["plan_only_count"] == register["schematic_riser_count"] == 0
        rows = {row["segment_id"]: row for row in register["rows"]}
        assert rows.keys() == facts["lengths"].keys()
        assert {key: row["length_m"] for key, row in rows.items()} == pytest.approx(facts["lengths"], abs=0.001)
        drains = {p["id"]: p["points"] for p in scene["sanitary"]["pipes"]
                  if rows[p["id"]]["system"] in {"drain", "soil"}}

        def drops_into_a_main(key):
            """A fixture right above its main drain falls straight, and its foot is a point of that main."""
            points = drains[key]
            return (all(a[:2] == b[:2] and a[2] > b[2] for a, b in pairwise(points))
                    and any(math.dist(points[-1], p) <= 0.001 for other, line in drains.items() if other != key for p in line))

        steep = {key: row["grade_review"] for key, row in rows.items()
                 if row["system"] in {"drain", "soil"} and row["grade_review"] != (
                     "vertical" if row.get("from_floor") != row.get("to_floor") or drops_into_a_main(key) else "consistent")}
        assert not steep, steep
        sanitary_book = load_workbook(io.BytesIO(files["BOQ-SAN"]))
        sheet = sanitary_book["แนวท่อรอตรวจ"]
        crossing_sheet = sanitary_book["ตรวจแนวผนัง"]
        assert crossing_sheet.column_dimensions["H"].hidden
        assert crossing_sheet["B2"].value == len(rows)
        crossing_rows = [line for line in crossing_sheet.values if type(line[0]) is int]
        assert len(crossing_rows) == crossing_sheet["D2"].value
        for line in crossing_rows:
            assert line[1] in rows and line[2] in {f["floor_number"] for f in geometry["floors"]}
            assert all(type(v) in (int, float) for v in line[3:6]) and line[6] and line[7]
            assert set(line[7].split(" / ")) <= {str(w["id"]) for w in geometry["walls"]}
        listed = [row for row in sheet.iter_rows(min_row=5, max_col=9, values_only=True) if isinstance(row[0], int)]
        assert [row[6] for row in listed] == [row["length_m"] for row in register["rows"]]
        assert all(row[5] is None for row in listed)
        groups = {}
        for row in rows.values():
            key = (row["floor"] or row["from_floor"], row["system"], row["diameter_mm"], row["slope"] or "—")
            groups.setdefault(key, []).append(Decimal(str(row["length_m"])))
        summary = [line for line in sheet.values if line[0] == "XYZ"]
        assert len(summary) == len(groups)
        assert {(r[2], r[1], r[4], r[7]): (r[5], Decimal(str(r[6]))) for r in summary} == {
            k: (len(v), sum(v)) for k, v in groups.items()
        }
        if case.startswith(("hip", "muji")):
            works = register["site_works"]
            assert works["status"] == "DRAFTED" and not works["missing"], works["missing"]
            assert works["model_hash"] == register["model_hash"] and works["meets_design_head"], works
            outside_book = {line[0]: line for line in sanitary_book["ระบบนอกบ้านรอตรวจ"].values}
            for pipe in works["pipes"]:
                measured = sum(math.dist(a, b) for a, b in zip(pipe["points"], pipe["points"][1:]))
                assert pipe["length_m"] == pytest.approx(measured, abs=0.001) == outside_book[pipe["id"]][6]
                assert pipe["id"] not in rows
            with _pdf(files["PIPE-LAYOUT"]) as plan:
                site_plan, site_views, profiles = (" ".join(plan[i].get_text().split()) for i in (-3, -2, -1))
            parts = works["parts"]
            # Every part has a place. A reason instead of a part means this pilot lost it.
            assert not parts["missing"], parts["missing"]
            assert {"SW-05", "SV-01"} <= {pipe["id"] for pipe in works["pipes"]}
            cleanouts = {row["id"] for row in parts["cleanouts"]}
            assert cleanouts == {n["id"] for n in works["nodes"] if n["kind"] == "cleanout"} and cleanouts
            for item in (*works["nodes"], *works["pipes"]):
                assert item["id"] in outside_book
                assert item["system"] == "storm" or item["id"] in site_plan or item["id"] in cleanouts
            assert all(site_views.count(node["id"]) == 2 for node in works["nodes"]
                       if node["id"] not in cleanouts and node["system"] != "storm")
            # Every rain pit of the roof falls to the frontage in a system of its own.
            storm = works["storm"]
            assert not storm.get("missing") and storm["receiver"] == "UNDECIDED", storm
            rain_nodes = {n["id"]: n for n in works["nodes"] if n["system"] == "storm"}
            rain_pipes = [p for p in works["pipes"] if p["system"] == "storm"]
            assert {n["pit_id"] for n in rain_nodes.values() if n["kind"] == "rain_inlet"} == {
                part["source_id"] for part in scene["roof_details"] if part["kind"] == "rain_pit"}
            assert all(p["from"] in rain_nodes and p["to"] in rain_nodes and p["points"][0][2] > p["points"][-1][2]
                       for p in rain_pipes)
            assert {p["from"] for p in rain_pipes} == {k for k, n in rain_nodes.items() if n["kind"] != "storm_outfall"}
            assert all(row["flow_lpm"] <= row["capacity_lpm"] for row in storm["lines"])
            with _pdf(files["PIPE-LAYOUT"]) as plan:
                rain_page, = [text for page in plan if "SITE STORM DRAINAGE" in (
                    text := " ".join(page.get_text().split()))]
            assert all(item["id"] in rain_page for item in (*rain_nodes.values(), *rain_pipes))
            with _pdf(files["PIPE-LAYOUT"]) as plan:
                parts_page, = [text for page in plan if "SITE PARTS AND CLEANOUTS" in (
                    text := " ".join(page.get_text().split())) and "บายพาส ท่ออากาศ และข้อต่ออ่อน" in text]
            part_book = {line[0]: line for line in sanitary_book["อุปกรณ์ท่อนอกบ้าน"].values}
            for key in (*cleanouts, "FJ-01", "FJ-02"):
                assert key in parts_page and key in part_book, key
            assert {"SW-05", "SV-01", "VT-01", "BP-01", "BP-02"} <= set(parts_page.split())
            traps = [row for row in parts["traps"] if row["integral"] is None]
            assert {row["tag"] for row in parts["traps"]} <= part_book.keys()
            expected = {f"trap.{row['fixture_id']}" for row in traps} | {
                f"{kind}.{key}" for key in cleanouts for kind in ("cleanout", "cleanout.pipe")} | {
                "flexible_joint.FJ-01", "flexible_joint.FJ-02", "tank_vent.SV-01"}
            # The right hand of each pilot has no public drain. Its drain must end in pits that every document shows.
            pits = [n for n in works["nodes"] if n["kind"] == "soakaway_pit"]
            soak = works["soakaway"]
            if case.endswith("-right"):
                assert soak["status"] == "PRELIMINARY", soak
                assert len(pits) == soak["pits"] and soak["area_m2"] >= soak["needed_area_m2"] > 0
                assert not any(n["kind"] in {"outfall", "inspection_chamber"} for n in works["nodes"])
                assert "บ่อซึมร่าง" in parts_page
            else:
                assert soak["status"] == "HOLD" and not pits
            expected |= {f"soakaway.{kind}.{n['id']}" for n in pits for kind in ("ring", "lid")}
            billed = {row["ref"]: row for row in run["input_snapshot"]["boq_budget"]["items"]
                      if row["ref"].startswith(("trap.", "cleanout.", "flexible_joint.", "tank_vent.", "soakaway."))}
            assert billed.keys() == expected and all(row["total_price_thb"] > 0 for row in billed.values())
            vent, = [pipe for pipe in works["pipes"] if pipe["id"] == "SV-01"]
            assert billed["tank_vent.SV-01"]["quantity"] == vent["length_m"]
            septic = calculations["sanitary"]["septic"]
            assert septic["legal_minimum_l"] <= septic["volume_l"] <= septic["recommended_size_l"]
            ends = {n["id"] for n in pits} or {"OUT-01"}
            assert {"ST-01", "WT-01", "PU-01", "IN-01", *ends} <= set(profiles.split())
            # Each bathroom has a plan and four walls that show the fixtures and connections of this Run.
            fixtures = run["input_snapshot"]["sanitary_layout"]["fixtures"]
            wet = list(dict.fromkeys(f["room_id"] for f in sorted(fixtures, key=lambda f: f["tag"])
                                     if f["kind"] == "water_closet"))
            assert len(wet) == (3 if case.startswith("hip") else 2)
            ports = {(p["fixture_id"], p["system"]): p for p in register["fixture_ports"]}
            with _pdf(files["PIPE-LAYOUT"]) as plan:
                levels = sorted(f["floor_number"] for f in geometry["floors"])
                # A lot with rain drains has one more site page, so the pages are found by their titles.
                pages = [" ".join(page.get_text().split()) for page in plan]
                details = [text for text in pages if "FIXTURE CONNECTION DETAILS" in text]
                printed = [text for text in pages
                           if "BATHROOM PLAN AND CONNECTIONS" in text or "BATHROOM WALL ELEVATIONS" in text]
                assert (len(details), len(printed)) == (len(levels), 2 * len(wet))
            # The schedule, the details and the frozen layout list the same fixtures with the same levels.
            schedule_book = load_workbook(io.BytesIO(files["FIXTURE-SCHEDULE"]), data_only=True)
            tagged = json.loads(dict(schedule_book["metadata"].values)["fixture_ids_by_tag"])
            assert tagged == {f["tag"]: f["fixture_id"] for f in fixtures}
            for level, detail in zip(levels, details, strict=True):
                assert "FIXTURE CONNECTION DETAILS" in detail and "ไม่พบ" not in detail
                assert all(mark in detail for mark in ("P/A", "PRODUCT", "ASSUMED")), (case, level)
                for fixture in (f for f in fixtures if f["floor_number"] == level):
                    assert fixture["tag"] in detail
                    assert fixture["kind"] == "floor_drain" or (fixture["model"] or "") in detail
                    for system in ("supply_cold", "drainage"):
                        if port := ports.get((fixture["fixture_id"], system)):
                            assert f"{port['x_m']:.3f} {port['y_m']:.3f} {port['z_m']:+.3f}" in detail, fixture["tag"]
            for index, room_id in enumerate(wet):
                room_plan, room_walls = printed[2 * index: 2 * index + 2]
                assert "BATHROOM PLAN AND CONNECTIONS" in room_plan and "BATHROOM WALL ELEVATIONS" in room_walls
                assert all(mark in room_plan for mark in ("เขตซ่อม", "ดักกลิ่น", "จุดล้าง")), (case, room_id)
                assert all(mark in room_walls for mark in (
                    "กลางประตูถึงตะแกรง", "ระดับชั้น", "แกนน้ำดีห่างผิวผนัง")), (case, room_id)
                for fixture in (f for f in fixtures if f["room_id"] == room_id):
                    assert fixture["tag"] in room_plan
                    assert fixture["kind"] == "floor_drain" or fixture["tag"] in room_walls
                    supply = ports.get((fixture["fixture_id"], "supply_cold"))
                    assert (fixture["fixture_id"], "drainage") in ports
                    if supply:
                        assert f"+{supply['above_floor_mm']:.0f}" in room_walls, (case, fixture["tag"])
                # The walls also carry the electrical devices and the pipes, with the codes of E4 and of the 3D model.
                corners = [(v["x_m"], v["y_m"]) for v in geometry["boundaries"] if v["room_id"] == room_id]
                (x0, x1), (y0, y1) = ((min(axis), max(axis)) for axis in zip(*corners, strict=True))
                storey, = (f for f in geometry["floors"] if f["id"] == next(
                    r["floor_id"] for r in geometry["rooms"] if r["id"] == room_id))
                shown = [d for d in calculations["electrical"]["coordination_devices"] if d["room_id"] == room_id
                         and d["type"] in ("switch", "receptacle", "ventilation_fan", "water_heater")]
                assert {"switch", "receptacle", "ventilation_fan"} <= {d["type"] for d in shown}, (case, room_id)
                for device in shown:
                    assert f"{device['label']} +{device['mounting_height_m'] * 1000:.0f}" in room_walls, (case, device["label"])
                upright = {
                    pipe["mark"] for pipe in viewer["layers"]["xyz"] if not pipe["missing_z"]
                    for a, b in pairwise(pipe["points"])
                    if math.dist(a[:2], b[:2]) < 0.002 and x0 < a[0] < x1 and y0 < a[1] < y1
                    and min(max(a[2], b[2]), storey["level_z_m"] + 2.0) - max(min(a[2], b[2]), storey["level_z_m"]) > 0.1}
                assert upright and all(mark in room_walls for mark in upright), (case, room_id, upright)
                assert "รหัสที่ไม่มีที่ว่างในรูป" not in room_walls, (case, room_id)
        with _pdf(files["PIPE-LAYOUT"]) as plan:
            for page, floor in enumerate(sorted(f["floor_number"] for f in geometry["floors"])):
                total = sum(row["length_m"] for row in rows.values() if (row["floor"] or row["from_floor"]) == floor)
                axis_label = f"XYZ {total:.3f} m"
                printed = " ".join(plan[page].get_text().split())
                assert axis_label in printed, axis_label
                spans = [s for block in plan[page].get_text("dict")["blocks"]
                         for line in block.get("lines", []) for s in line["spans"]]
                # The bottom register has three columns. Legend rows can share a
                # baseline with WSFU without being part of the summary table.
                heading, = [s for s in spans if "(System Summary)" in s["text"]]
                right = min((s["origin"][0] for s in spans
                             if "(Route Schedule)" in s["text"] and s["origin"][0] > heading["origin"][0] + 1),
                            default=plan[page].rect.width)
                value_x = None
                for word in ("Fixtures", "DFU", "WSFU", "Segments", "Classes", "Status"):
                    label, = [s for s in spans if f"({word})" in s["text"]]
                    assert abs(label["origin"][0] - heading["origin"][0]) < .1
                    candidates = [s for s in spans if label["origin"][0] < s["origin"][0] < right
                                  and abs(s["origin"][1] - label["origin"][1]) < .1]
                    assert len(candidates) == 1, (word, candidates)
                    value, = candidates
                    assert value["bbox"][2] <= right and value["text"].strip(), (word, value)
                    if value_x is None:
                        value_x = value["origin"][0]
                    assert abs(value["origin"][0] - value_x) < .1, (word, value)
                    assert value["bbox"][0] - label["bbox"][2] >= 4, (word, label, value)
                    if word == "Segments":
                        visible = sum(
                            floor in (r["floor"], r["from_floor"], r["to_floor"]) for r in rows.values()
                        )
                        assert value["text"].strip() == str(visible)
                # The upper plan still shows each riser, but it contributes no second quantity.
                schedule = printed.split("Route Schedule)", 1)[1].split("Risers", 1)[0]
                projected = re.findall(r"(Drain|Soil|Supply|Vent) DN(\d+) (\S+) (\d+) (\d+\.\d{3})", schedule)
                assert sorted((system.lower(), int(dn), slope, int(n), Decimal(length))
                              for system, dn, slope, n, length in projected) == sorted(
                    (system, dn, slope, len(values), sum(values))
                    for (level, system, dn, slope), values in groups.items() if level == floor
                ), schedule
                if case.startswith("hip"):
                    assert "Risers" in printed
                    # Both floors name the same risers, so a branch can be followed down.
                    codes = set(re.findall(r"R\d\d-\d\d-(?:CW|HW|DR|VT)-\d\d", printed))
                    assert codes == {f"R01-02-{ {'soil': 'DR', 'supply': 'CW', 'vent': 'VT'}[r['system']]}-01"
                                     for r in risers}, (floor, codes)
                    for riser in risers:
                        assert f"{riser['length_m']:.3f}" in printed
        with _pdf(files["A-12"]) as views:
            # The sanitary sheet is found by its number. Section cuts follow it since Civil V2.
            (sheet_text,) = [text for view in views if "A-12/4" in (text := " ".join(view.get_text().split()))]
            counts = re.findall(r"PLAN FROM XYZ (\d+)", sheet_text)
            assert len(counts) == len(geometry["floors"]) and sum(map(int, counts)) == len(rows)
            if register.get("site_works", {}).get("pipes"):
                assert f"SITE {len(register['site_works']['pipes'])}" in sheet_text
            assert "XY ONLY" not in sheet_text
            room_list = " ".join(views[0].get_text().split())
            assert not [space["name"] for space in scene["spaces"] if space["name"] not in room_list]
        text = files["BIM-MODEL"].decode("utf8")
        # Include the separate rainwater inventory, never in sanitary quantity takeoff.
        details = scene.get("roof_details") or []
        rain = [part for part in details if part["kind"] in {"rain_gutter", "rain_pipe"}]
        site_count = len((register.get("site_works") or {}).get("pipes", []))
        assert text.count("=IFCPIPESEGMENT(") + text.count("= IFCPIPESEGMENT(") == (
            len(rows) + len(rain) + site_count + len(viewer["layers"].get("cooling_routes", [])))
        cylinders = {p["id"]: p for p in rain if p["kind"] == "rain_pipe"}
        if cylinders:
            entities = {line.split("=", 1)[0]: line for line in text.splitlines() if line.startswith("#")}
            segments = {line.split("'")[3]: line for line in entities.values() if "IFCPIPESEGMENT(" in line
                        and " / rain_pipe / " in line}
            assert cylinders.keys() == segments.keys()
            for identity, body in cylinders.items():
                assert (body["dn_mm"], body["outer_diameter_mm"], body["price_code"]) == (100, 114, "SAN-PVC-4")
                assert body["radius_m"] == .057
                entity = segments[identity]
                for expected, index in (("IFCPRODUCTDEFINITIONSHAPE", -1), ("IFCSHAPEREPRESENTATION", -1),
                                        ("IFCEXTRUDEDAREASOLID", -1), ("IFCCIRCLEPROFILEDEF", 0)):
                    entity = entities[re.findall(r"#\d+", entity.split("=", 1)[1])[index]]
                    assert f"={expected}(" in entity
                assert entity.endswith(",0.0570);")
            if case.startswith("hip"):
                bodies = scene["vehicle_clearance"]["rain_pipe_bodies"]
                assert Counter(p["id"] for p in bodies) == Counter(cylinders.keys())
                assert all(p["outer_diameter_mm"] == 114 and p["run_id"] == run_id for p in bodies)
        for key in rows:
            assert any("IFCPIPESEGMENT(" in line and f"'{key}'" in line for line in text.splitlines())
        if case.startswith(("hip", "muji")):
            from app.services.calculators.roof_drainage_draft import read_eave_hydraulic_evidence

            planes = geometry["ancillary_geometry"]["roof_planes"]
            checks = read_eave_hydraulic_evidence(geometry)
            assert checks and set(checks) == {plane["id"] for plane in planes}
            scheduled = [(pid, row) for pid, evidence in checks.items() for row in evidence["receiver_schedule"]]
            pits = {(p["plane_id"], p["source_id"]) for p in details if p["kind"] == "rain_pit"}
            assert len(scheduled) == len(pits) == (6 if case.startswith("hip") else 3)
            assert {(pid, row["receiver_ref"]) for pid, row in scheduled} == pits
            for evidence in checks.values():
                assert not evidence["passes"] and not evidence["shortfalls"]
                assert {r["receiver_ref"] for r in evidence["receiver_schedule"]} == set(
                    evidence["missing"]["receiver_ratings"])
            for _, receiver in scheduled:
                assert receiver["status"] == "UNRATED" and receiver["terminal_run_ids"]
                assert 0 <= receiver["required_lpm"] - receiver["design_flow_lpm"] < .001001
            with _pdf(files["A6"]) as sections:
                assert len(sections) == (3 if case.startswith("hip") else 2)
                if case.startswith("hip"):
                    bay_text = " ".join(sections[2].get_text().split())
                    assert "BUILDING SECTION C-C" in bay_text and "CLEAR UNDER OPENING HEAD" in bay_text
                    assert "2.60" in bay_text
                for page in sections:
                    section_text = " ".join(page.get_text().split())
                    assert "PVC DN100 / required L/min / rating" in section_text
                    assert "ROOF DRAINAGE NEEDS ENGINEER INPUT" in section_text
                    for _, receiver in scheduled:
                        line = f"{receiver['receiver_ref']} {receiver['required_lpm']:.3f} UNRATED"
                        assert section_text.count(line) == 1
            if directory:
                report = {"run": run_id, "by_plane": checks, "parts": details}
                if len(planes) == 1:
                    plane, = planes
                    report.update(evidence=checks[plane["id"]], layout=plane["properties"]["drainage_layout"],
                                  hydraulics=plane["properties"]["drainage_hydraulics"])
                (directory / f"rain-{case}.json").write_text(json.dumps(report, ensure_ascii=False), encoding="utf8")
        if case.startswith("hip"):
            from app.services.bim_lapin.ifc4_writer import _step_str

            plane, = planes
            with _pdf(files["A7"]) as sheet:
                overview = sheet[0].get_text()
                report = " ".join(" ".join(p.get_text().split()) for p in sheet)

                words = sheet[0].get_text("words")
                strokes = sheet[0].get_drawings()
                pt = 72 / 25.4
                bubbles = [Point((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2) for path in strokes
                           if len(path["items"]) == 4 and all(cmd[0] == "c" for cmd in path["items"])
                           for r in [path["rect"]]
                           if abs(r.width / pt - 3.6) < .05 and abs(r.height / pt - 3.6) < .05]
                leaders = [LineString([tuple(cmd[1]), tuple(cmd[2])]) for path in strokes
                           if path.get("color") == pytest.approx((.02, .26, .39), abs=.001)
                           for cmd in path["items"] if cmd[0] == "l"]
                assert bubbles and len(leaders) >= 6
                assert min(line.distance(center) for line in leaders for center in bubbles) > 2.3 * pt
                grid_labels = [box(*w[:4]) for w in words if re.fullmatch(r"[A-Z1-9]", w[4])]
                for outlet in plane["properties"]["drainage_layout"]["outlets"]:
                    assert outlet["id"] in overview and f'{outlet["id"]}: DIA' in report
                    marks = [box(*w[:4]) for w in words if w[4] == outlet["id"]]
                    assert len(marks) == 1, (outlet["id"], marks)
                    assert not any(marks[0].intersection(grid).area for grid in grid_labels), outlet["id"]
                assert "OVERFLOW ROUTE UNVERIFIED" in report and report.count("UNRATED") == 6
            details_by_kind = Counter(p["kind"] for p in details)
            assert details_by_kind["rain_gutter"] == details_by_kind["rain_pit"] == 6
            assert details_by_kind["rain_pipe"] >= 12
            visible = {row["id"] for records in viewer["element_ranges"].values() for row in records}
            assert all(part["id"] in visible and text.count(_step_str(part["id"])) == 1 for part in details)
        if "roof_draft_design_basis" in geometry:
            from app.services.bim_lapin.ifc4_writer import _step_str

            structure = geometry["ancillary_geometry"]["roof_structure_v2"]
            supports = {f"roof_structure_v2:{row['code']}" for row in [*structure["tie_beams"], *structure["posts"]]}
            assert supports == {part["id"] for part in details if part["kind"] == "roof_support"}
            assert {part["kind"] for part in details} - {"roof_support"} == {
                "roof_member", "rain_gutter", "rain_pipe", "rain_pit"}
            members = {f"{plane['id']}:{row['id']}" for plane in geometry["ancillary_geometry"]["roof_planes"]
                       for row in plane["properties"]["structure_layout"]["members"]}
            assert members == {part["id"] for part in details if part["kind"] == "roof_member"}
            visible = {row["id"] for records in viewer["element_ranges"].values() for row in records}
            for part in details:
                assert part["id"] in visible and text.count(_step_str(part["id"])) == 1, part["id"]
        assert "'PlanLength'" not in text
        lengths = [float(value) for value in re.findall(
            r"IFCPROPERTYSINGLEVALUE\('CentrelineLength',\$,IFCLENGTHMEASURE\(([0-9.E+-]+)\)", text)]
        assert sorted(lengths) == pytest.approx(sorted(row["length_m"] for row in register["rows"]), abs=0.001)
        assert not facts["overlaps"], facts["overlaps"]
        facts["lengths"] = round(sum(facts["lengths"].values()), 3)
        return facts

    check("PIPE-ROUTES", pipes_have_one_length)

    def item_receipt():
        from tests.helpers.bim_quantity_readback import check_items

        receipt = check_items(files, viewer, calculations["sanitary"]["route_measurements"], run_id, _pdf)
        if directory:
            (directory / f"items-{case}.json").write_text(json.dumps(receipt, ensure_ascii=False), encoding="utf8")
        return f"{len(receipt['items'])} routes and fixtures linked to issued workbook rows"

    if case.startswith(("hip", "muji")):
        check("BIM-QUANTITIES", item_receipt)

    def plan_matches():
        with _pdf(files["FLR-PLAN-PDF"]) as document:
            for floor in sorted({room["floor"] for room in drawn.values()}):
                page = document[floor - 1]
                record, = (r for r in metadata["FLR-PLAN-PDF"]["setting_out"] if r["floor_number"] == floor)
                expected = _plan_schedule_rows(
                    drawn, geometry, record, calculations["sanitary"]["route_measurements"], run_id,
                )
                (heading,) = page.search_for("ROOM AREA")
                # The table underline and row rules share the same panel width.
                # Read physical cells, not the flattened page or ceiling values.
                rules = []
                for path in page.get_drawings():
                    for item in path["items"]:
                        if item[0] != "l":
                            continue
                        _, start, end = item
                        if abs(start.y - end.y) < 0.1 and start.y > heading.y1:
                            rules.append((min(start.x, end.x), max(start.x, end.x), start.y))
                # Locate the schedule underline immediately below its heading.
                left, right, top = min(
                    (rule for rule in rules if rule[0] <= heading.x0 < rule[1]
                     and rule[1] >= heading.x1),
                    key=lambda rule: rule[2],
                )
                import pymupdf

                bottoms = sorted({
                    y for x0, x1, y in rules
                    if abs(x0 - left) < 0.1 and abs(x1 - right) < 0.1 and y > top
                })
                # First interval includes the header. Its area heading gives
                # the lower edge of the header text, before the first body row.
                area_headers = [
                    rect for rect in page.search_for("m²")
                    if left < rect.x0 < right and top < rect.y0 < bottoms[0]
                ]
                (area_header,) = area_headers
                header_text = page.get_text("text", clip=pymupdf.Rect(left, top, right, area_header.y1 + 0.1))
                has_ceiling = "ฝ้า" in header_text
                # The floor code stands between the name and the ceiling, so the name ends at its heading.
                code_headers = [
                    word for word in page.get_text("words", clip=pymupdf.Rect(left, top, right, area_header.y1 + 0.1))
                    if word[4] == "พื้น"
                ]
                assert len(code_headers) == has_ceiling, (floor, header_text)
                name_end = code_headers[0][0] - 1 if has_ceiling else left + (right - left) * 0.70
                area_start = left + (right - left) * (0.80 if has_ceiling else 0.70)
                previous = area_header.y1 + 0.1
                printed = Counter()
                # Each glyph belongs to the row of its baseline. A Thai tone mark of the next row reaches over the rule.
                lines = [[char for span in line["spans"] for char in span["chars"]]
                         for block in page.get_text("rawdict")["blocks"] for line in block.get("lines", ())]

                def cell(x0, x1, y0, y1, lines=lines):
                    parts = ("".join(char["c"] for char in line
                                     if x0 <= char["origin"][0] < x1 and y0 < char["origin"][1] < y1) for line in lines)
                    return " ".join(" ".join(parts).split())

                for bottom in bottoms[:sum(expected.values())]:
                    printed[(cell(left, name_end, previous, bottom), cell(area_start, right, previous, bottom))] += 1
                    previous = bottom
                assert printed == expected, (floor, printed, expected)
            names = [rooms[code]["name"] for code in pair]
            first, second = (next(r for r in drawn.values() if r["name"] == name) for name in names)
            assert first["floor"] == second["floor"]
            page = document[first["floor"] - 1]
            # The room label is the first hit. The area table follows it in the text order.
            labels = [min(page.search_for(name), key=lambda rect: rect.x0) for name in names]
            for axis, size, sign in (("x", "width", 1), ("y", "length", -1)):
                gap = first[axis] + first[size] / 2 - second[axis] - second[size] / 2
                if abs(gap) > 1.5:
                    shift = sign * (getattr(labels[0], axis + "0") - getattr(labels[1], axis + "0"))
                    assert gap * shift > 0, (names, axis, gap, shift)
        return f"{len(drawn)} names and areas, labels of {pair[0]} and {pair[1]} at the canvas positions"

    check("FLR-PLAN-PDF", plan_matches)

    def schedule_matches(code, kind):
        values = _workbook_values(files[code])
        wanted = {key: o for key, o in scheduled.items() if o["opening_type"] == kind}
        listed = json.loads(values["opening_ids"])
        assert sorted(listed) == sorted(wanted) and values["design_run_id"] == run_id
        from openpyxl import load_workbook

        sheet = load_workbook(io.BytesIO(files[code])).worksheets[0]
        printed = Counter(sheet.cell(row, 3).value for row in range(6, 6 + len(listed)))
        assert printed == Counter(drawn[str(o["room_id"])]["name"] for o in wanted.values()), printed
        return f"{len(listed)} {kind}s in the same rooms"

    check("A3", lambda: schedule_matches("A3", "door"))
    check("A4", lambda: schedule_matches("A4", "window"))

    lines = calculations["boq"]["items"]
    priced = {row["price_snapshot"]["quantity_evidence_id"]: row for row in boq["items"]}

    def opening_quantities():
        rows = [row for row in lines if row["discipline"] == "door_window"]
        assert sum(row["quantity"] for row in rows) == len(scheduled)
        assert sorted(i for row in rows for i in row["quantity_source_ids"]) == sorted(scheduled)
        if case.startswith(("muji", "hip")):
            from tests.helpers.opening_quantity_readback import check_opening_chain

            check_opening_chain(files, scheduled, rows, viewer, run_id, case, directory)
        return f"{len(scheduled)} doors and windows counted once"

    check("BOQ-DW", opening_quantities)

    def cad_blocks_match():
        from tests.helpers.cad_block_readback import check_cad_blocks

        return check_cad_blocks(
            files["FLR-PLAN-DXF"], run_id=run_id, rooms=[str(room["id"]) for room in geometry["rooms"]],
            openings=openings, scheduled=scheduled, lines=lines,
            devices={d["id"]: d["type"] for d in calculations["electrical"]["coordination_devices"]},
            fixtures=[f["fixture_id"] for f in calculations["sanitary"]["fixtures"]],
            footings=[p["footing_code"] for p in calculations["civil"]["civil_v2"]["foundations"]],
            columns=[(c["floor_number"], c["column_label"]) for c in geometry["ancillary_geometry"]["columns_v2"]])

    if case.startswith(("hip", "muji")) and "FLR-PLAN-DXF" in files:
        check("CAD-BLOCKS", cad_blocks_match)

        def cad_systems_match():
            from tests.helpers.cad_system_readback import check_cad_systems, check_surge_device, check_surge_diagram, electrical_space

            surge = check_surge_device(
                files["FLR-PLAN-DXF"], files["BIM-MODEL"].decode("utf8"), calculations["electrical"],
                {str(f["id"]): (int(f["floor_number"]), float(f["level_z_m"])) for f in geometry["floors"]})
            check_surge_diagram(electrical_space(files["FLR-PLAN-DXF"]), calculations["electrical"]["surge_protection"])
            return f"{check_cad_systems(files['FLR-PLAN-DXF'], viewer['layers'], run_id)}, {surge}"

        check("CAD-SYSTEMS", cad_systems_match)

    def finish_quantities():
        rows = {key: row["quantity"] for row in lines if row["kind"] == "floor_finish"
                for key in row["quantity_trace"]}
        assert rows.keys() == source.keys()
        for key, quantity in rows.items():
            assert quantity == pytest.approx(drawn[key]["area_m2"] * 1.05, abs=0.011), codes[key]
        return f"{len(rows)} floor finishes follow the room areas"

    check("BOQ-ARCH", finish_quantities)

    def prices(code):
        values = _workbook_values(files[code])
        assert values["design_run_id"] == run_id
        rows = json.loads(values["boq_truth_payload_json"])
        if delivery:
            delivery.prices(code, rows, values["boq_truth_status"])
        # A document without one priced line has proved no price, so it may not say PASS.
        assert values["boq_truth_status"] == ("PASS" if rows else "PRICE_PENDING"), values["boq_truth_status"]
        assert metadata[code]["boq_truth_status"] == values["boq_truth_status"]
        assert rows or metadata[code]["pending_measurement_count"] > 0, "No priced and no measured line"
        total = sum(Decimal(str(priced[r["quantity_evidence_id"]]["total_price_thb"])) for r in rows)
        assert Decimal(str(values["boq_truth_independent_total_thb"])) == total
        for row in rows:
            assert row["quantity"] == pytest.approx(priced[row["quantity_evidence_id"]]["quantity"])
        if not rows:
            return f"PRICE_PENDING: {metadata[code]['pending_measurement_count']} measured lines wait for a price"
        return f"{len(rows)} priced lines, {total} THB"

    for code in BOQ_CODES:
        check(code, lambda code=code: prices(code))

    review = (await get(f"/design-runs/{run_id}/boq", params={"include_review": True})).json()["review"]

    def civil_v2_refs():
        """Every concrete part and bar size that this Run designed, plus the grade beam forms."""
        takeoff = calculations["civil"]["civil_v2"]["rebar_takeoff"]
        issued = set(takeoff["summary"]["concrete_by_category_m3"])
        parts = {"footing", "pedestal", "column", "grade_beam", "suspended_slab", "slab_on_ground"} | (
            {"floor_beam", "stair"} if case.startswith("hip") else set())
        assert issued == parts, issued
        bars = {f"{row['grade']}.{row['size_mm']}" for row in takeoff["rebar_rows"]}
        return {"boq.civil_v2.formwork.grade_beam", *(f"boq.civil_v2.concrete.{part}" for part in parts),
                *(f"boq.civil_v2.rebar.{bar}" for bar in bars)}

    def price_decisions():
        from app.services.price_review import price_problems

        problems, gaps = price_problems(
            calculations["boq"]["items"], boq["items"], run["input_snapshot"]["preliminary_boq_parameter_register"])
        assert not problems, problems
        assert not review["conflicts"] and not review["unmatched_ids"]
        assert all(row["amount"] is None and row["price_class"] for row in review["pending"])
        if case.startswith(("hip", "muji")):
            civil_refs = {r["ref"]: r for r in review["pending"] if r["ref"].startswith("boq.civil_v2.")}
            for key, row in civil_refs.items():
                expected_code = ("STR-CONC-240" if ".concrete." in key else
                                 "STR-FORMWORK" if ".formwork." in key else None)
                if expected_code:
                    assert row["price_class"] == "CENTRAL_REFERENCE" and row["amount"] is None
                    assert row["regional_reference"]["code"] == expected_code
                    assert row["regional_reference"]["unit"] == row["unit"]
            assert set(civil_refs) == civil_v2_refs()
            assert "boq.civil_v2.formwork.grade_beam" in civil_refs
        if case.startswith("muji"):
            cover, = [r for r in review["scope"] if r["ref"] == "roof_net"]
            planes = geometry["ancillary_geometry"]["roof_planes"]
            surfaces = {p["id"]: p["properties"]["solved_geometry"] for p in planes}
            assert len(surfaces) == 2 and cover["amount"] is None and cover["status"] == "REVIEW"
            assert cover["quantity"] == pytest.approx(sum(m["surface_area_m2"] for m in surfaces.values()))
            assert set(cover["source_ids"]) == {f"{k}:{face['id']}" for k, m in surfaces.items() for face in m["faces"]}
            ceilings = {r["quantity_evidence_id"]: r["catalog_code"] for r in calculations["boq"]["items"]
                        if r.get("kind") == "ceiling_finish"}
            assert len(ceilings) == 10
            for row in review["pending"]:
                if row["ref"] in ceilings or row["ref"].startswith("finish.roof."):
                    assert row["regional_reference"]["code"] == ceilings.get(row["ref"], "ARCH-ROOF-MS40")
                    assert row["regional_reference"]["unit"] == row["unit"] == "m2"
        if case.startswith("hip"):
            from app.services.calculators.wall_surface_takeoff import wall_surface_takeoff

            takeoff = wall_surface_takeoff(geometry, lineage={
                "project_id": str(project), "spec_id": viewer["lineage"]["spec_id"], "design_run_id": run_id,
            })
            assert takeoff is not None
            if directory:
                (directory / f"walls-{case}.json").write_text(json.dumps(
                    {"run": run_id, "assemblies": takeoff["wall_assembly_volumes"],
                     "unbound": takeoff["unbound_opening_ids"]}, ensure_ascii=False), encoding="utf8")
            pump, = [r for r in review["pending"] if r["ref"].startswith("boq.electrical.pump.")]
            assert pump["amount"] is None and not pump.get("regional_reference")
            assert pump["ref"] not in (review.get("supplemental_references") or {})
            cover, = [r for r in review["scope"] if r["ref"] == "roof_net"]
            faces = viewer["element_ranges"]["roof/roof"]
            assert {d["id"] for d in faces} == set(cover["source_ids"]) and len(faces) == 6
            assert cover["amount"] is None and cover["unit"] == "m2" and cover["status"] == "REVIEW"
            plane, = geometry["ancillary_geometry"]["roof_planes"]
            assert cover["quantity"] == pytest.approx(plane["properties"]["solved_geometry"]["surface_area_m2"])
            measured = {r["ref"]: r for r in review["scope"] if r["ref"].startswith("wall_volume.")}
            drainage = [r for r in review["scope"] if r["ref"].startswith("rain.")]
            assert len(drainage) == 18 and not any(r["ref"] == "roof_drainage" for r in review["scope"])
            assert all(r["quantity"] > 0 and r["unit"] == "m" and r["amount"] is None for r in drainage)
            assert len(takeoff["wall_assembly_volumes"]) == len(measured) == 2
            for storey in takeoff["wall_assembly_volumes"]:
                row = measured["wall_volume." + storey["floor_id"]]
                assert not storey["findings"] and row["source_ids"] == sorted(storey["wall_ids"])
                assert row["amount"] is None and row["status"] == "REVIEW" and row["unit"] == "m3"
                assert row["quantity"] == pytest.approx(storey["gross_volume_m3"] - storey["opening_volume_m3"],
                                                        abs=.000002)
                assert not any(r["ref"] in row["source_ids"] for r in review["scope"])
        counts = review["pending_breakdown"]
        workbook = _workbook_values(files["BOQ-ARCH"])
        for i, pending in enumerate(review["pending"], 1):
            row = json.loads(workbook[f"ขอบเขตงาน.{i}"])
            for key in ("ref", "status", "reason", "quantity", "unit", "amount", "price_class"):
                assert row[key] == pending[key], (i, key)
        if directory:
            (directory / f"scope-{case}.json").write_text(json.dumps({
                "run": run_id, "spec": viewer["lineage"]["spec_id"], "project": str(project),
                "pending": review["pending"], "scope": review["scope"], "counts": counts,
                "public_comparison": review.get("public_comparison"), "priced_total_thb": review["priced_total_thb"],
                "prices": review["prices"], "region": review["draft_region"],
                "estimate": review.get("preliminary_estimate"), "subtotal": review["subtotal_thb"],
                "source_items": [{k: r.get(k) for k in ("quantity_evidence_id", "section", "kind", "unit",
                                  "quantity", "catalog_code", "discipline")}
                                 for r in calculations["boq"]["items"]],
            }, ensure_ascii=False), encoding="utf8")
        assert len(gaps) == counts["measured"]
        assert len({row["ref"] for row in review["pending"]}) == len(gaps) + counts["finishes"] == review["pending_count"]
        return (f"{len(boq['items'])} priced, {len(gaps)} measured + {counts['finishes']} finish lines "
                f"= {review['pending_count']} pending with reasons")

    check("PRICE-DECISIONS", price_decisions)

    def same_totals():
        """The client page, the five workbooks and the PDF summary must print one amount."""
        from openpyxl import load_workbook

        from app.services.generators.estimate_scope import PRICE_PENDING_LABEL
        from app.services.generators.thai_boq_forms import DIRECT_COST, HOUSE, PR4, PR5

        listed, open_lines = Decimal(0), 0
        # When every row has a comparable rate, the forms carry the estimate in their editable columns.
        estimate = review["boq_budget"] if (review.get("boq_budget") or {}).get("pricing_summary") else None
        if estimate:
            assert estimate["status"] == "PROVISIONAL" and not estimate["unmatched"], estimate["unmatched"]
        provisional = {r["ref"]: r for r in (review.get("boq_budget") or {}).get("items", [])
                       if r["group"] == "measured"}
        connected = set()
        for code in BOQ_CODES:
            book = load_workbook(io.BytesIO(files[code]), data_only=True)
            if code == "BOQ-CONC" and case.startswith(("hip", "muji")):
                # Read the actual workbook cache, with material, labour and all six region columns.
                regions = ("central_bkk", "north", "northeast", "east", "west", "south")
                expected = []
                for item in review["pending"]:
                    if item["ref"].startswith("boq.civil_v2."):
                        ref = item["regional_reference"]
                        expected.append((ref["code"], item["quantity"], ref["material"], ref["labour"],
                                         *(ref["totals"][k] for k in regions)))
                actual = [(row[1], row[2], *row[4:12]) for row in book["ราคากลาง 6 ภาค"].values
                          if str(row[1]).startswith("STR-")]
                assert len(expected) == len(civil_v2_refs()) and sorted(actual) == sorted(expected)
            for row in book[PR4].values:
                if type(row[0]) is not int:
                    continue
                if row[8] == PRICE_PENDING_LABEL or (estimate and len(row) > 12 and row[12] in provisional):
                    if estimate:
                        assert type(row[8]) in (int, float), (code, row[1], "an estimated row reads as pending")
                        assert (row[4], row[6]) == tuple(provisional[row[12]][k] for k in ("material_thb", "labor_thb"))
                        parts = [Decimal(str(row[k])) for k in (5, 7)]
                        assert Decimal(str(row[8])) == sum(parts), (code, row[1])
                        assert all(part == (Decimal(str(row[2])) * Decimal(str(row[k]))).quantize(
                            Decimal(".01"), rounding="ROUND_HALF_UP") for part, k in zip(parts, (4, 6))), (code, row[1])
                    else:
                        assert row[4] is None and row[6] is None, (code, row[1])
                    if provisional:
                        assert len(row) >= 13 and row[12] in provisional and row[12] not in connected, (code, row)
                        item = provisional[row[12]]
                        assert book[PR4].column_dimensions["N"].hidden
                        assert row[13] == (f"PROVISIONAL · {item['code']} · {item['source']} · "
                                           f"{item['version']} · {item['vat_basis']}")
                        tax = {"VAT_INCLUDED": "รวม VAT แล้ว", "VAT_EXCLUDED": "ยังไม่รวม VAT",
                               "ASSUMED_EXCLUDED": "สมมติว่ายังไม่รวม VAT"}.get(item["vat_basis"], item["vat_basis"])
                        assert row[9].startswith(
                            f"ราคาตั้งงบเบื้องต้น · {material_label(item['code'])} · {item['source']} · {tax}")
                        assert item["version"] not in row[9]
                        assert row[2] == pytest.approx(item["quantity"])
                        assert Decimal(str(row[10])) == Decimal(str(item["unit_price_thb"]))
                        assert Decimal(str(row[11])) == Decimal(str(item["total_price_thb"]))
                        connected.add(row[12])
                    if "ราคากลางอ้างอิง" in str(row[9]):
                        assert "รอราคาโครงการ" in row[9] and "ยังไม่มีราคาที่ตรง" not in row[9]
                    open_lines += 1
                else:
                    assert type(row[8]) in (int, float) and row[8] > 0, (code, row[1], row[8])
                    assert all(cell is None for cell in row[10:13]), (code, row[1])
            total, = [row[4] for row in book[PR5].values if row[1] == DIRECT_COST]
            if total == PRICE_PENDING_LABEL:
                assert metadata[code]["boq_truth_status"] == "PRICE_PENDING"
            else:
                listed += Decimal(str(total))
        assert open_lines == review["pending_count"], (open_lines, review["pending_count"])
        assert connected == provisional.keys(), (connected ^ provisional.keys())
        house = {row[1]: row[4] for row in load_workbook(
            io.BytesIO(files["BOQ-ARCH"]), data_only=True)[HOUSE].values}[DIRECT_COST]
        page = Decimal(str(review["subtotal_thb"]))
        with _pdf(files["OWNER-SUMMARY"]) as pdf:
            text = " ".join(" ".join(part.get_text().split()) for part in pdf)
        assert page == Decimal(str(boq["grand_total_thb"]))
        matched = [row for row in review["pending"] if row.get("regional_reference")]
        no_rate = [row for row in review["pending"] if not row.get("regional_reference")]
        if estimate:
            # The five forms hold the project rates and the measured estimates. The house sheet adds the other work.
            assert listed == page + sum(Decimal(str(r["total_price_thb"])) for r in provisional.values())
            assert Decimal(str(house)) == page + Decimal(str(estimate["subtotal_thb"]))
            assert f"{estimate['budget_total_thb']:,.2f}" in text and "PROVISIONAL" in text
            assert f"{len(review['prices']) + len(estimate['items'])} รายการ" in text
            assert "รอราคา" not in text, "The summary shows a complete estimate and still names pending prices"
        else:
            assert page == listed == Decimal(str(house))
            assert f"{page:,.2f}" in text
            assert f"REF {len(matched)}/{open_lines}" in text and f"OPEN {len(no_rate)}" in text
        if review.get("preliminary_estimate"):
            matched.extend(row for row in review["scope"] if row.get("regional_reference"))
        workbook = load_workbook(io.BytesIO(files["BOQ-ARCH"]), data_only=True)
        if case.startswith(("hip", "muji")):
            budget = run["input_snapshot"]["boq_budget"]
            assert budget == boq["provisional_estimate"] == review["boq_budget"]
            assert run["input_snapshot"]["boq_budget_review_version"] == 1
            assert budget["run"] == run_id and budget["status"] == "PROVISIONAL" and not budget["payable"]
            project_keys = [r["ref"] for r in review["prices"]]
            additions = {r["ref"]: r for r in budget["items"]}
            covered = {r["ref"]: r for r in budget["covered"]}
            storeys = [a for a in additions.values() if a["ref"].startswith("wall_volume.")]
            assert len(storeys) == len(geometry["floors"])
            for item in storeys:
                assert item["code"] == "wall_brick_150_nonbearing", (case, item["code"], item["basis"])
                assert item["unit"] == "m3" and item["status"] == "PROVISIONAL"
                assert item["material_thb"] == pytest.approx(653 / .15)
                assert item["labor_thb"] == pytest.approx(195 / .15)
                assert item["total_price_thb"] == pytest.approx(item["quantity"] * 848 / .15, abs=.0051)
            assert len(set(project_keys)) == len(project_keys)
            assert len(additions) == len(budget["items"]) and len(covered) == len(budget["covered"])
            assert not (set(project_keys) & additions.keys() or covered.keys() & additions.keys())
            from app.services.calculators.equipment_selection import SHOWER_REFERENCE

            # Every printed heater price names its own model beside the drawn one: the machine, its source and its
            # installation, which is a separate line that no machine row repeats.
            machines = [r for r in review["prices"] if r["code"] == "ELEC-WATER-HEATER"]
            installs = [r for r in budget["items"] if r["code"] == "HEATER-INSTALL"]
            assert machines and sum(r["quantity"] for r in machines) == sum(r["quantity"] for r in installs)
            electrical_book = load_workbook(io.BytesIO(files["BOQ-ELEC"]), data_only=True)
            printed = [
                [row[9] for row in electrical_book[PR4].values
                 if type(row[0]) is int and str(row[1]).startswith("เครื่องทำน้ำอุ่น")],
                [row[7] for row in workbook["ที่มาราคา"].values if str(row[2]).startswith("เครื่องทำน้ำอุ่น")],
                [row[9] for row in workbook["งบประมาณทั้งหลัง"].values if row[1] == "HEATER-INSTALL"]]
            assert [len(texts) for texts in printed] == [len(machines), len(machines), len(installs)], printed
            assert all("TURBORA P3500" in text and SHOWER_REFERENCE in text for texts in printed for text in texts)
            assert workbook["metadata"].sheet_state == "hidden"
            saved = {r[0]: r[1] for r in workbook["metadata"].values if r[0]}
            scope = workbook["ขอบเขตงาน"]
            scope_rows = scope.iter_rows(min_row=5, values_only=True)
            pairs = zip([*review["pending"], *review["scope"]], scope_rows, strict=True)
            for number, (raw, cells) in enumerate(pairs, 5):
                note = saved.get(f"source:{scope.title}!F{number}", cells[5])
                if note is not None:
                    short = re.sub(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}",
                                   lambda m: m[0][:8].upper(), note, flags=re.I)
                    assert cells[5] == material_label(short)
                if raw["ref"] in additions:
                    actual = additions[raw["ref"]]
                    assert cells[1] == "งบเบื้องต้น" and cells[3] == pytest.approx(actual["quantity"])
                    assert actual["code"] in note and material_label(actual["code"]) in cells[5]
                    assert all(f"{actual['total_price_thb']:,.2f}" in text for text in (note, cells[5]))
                elif raw["ref"] in covered:
                    assert cells[1] == "ไม่นับซ้ำ" and note == covered[raw["ref"]]["basis"]
                else:
                    assert raw["status"] in {"INCLUDED", "EXCLUDED", "NOT_APPLICABLE"}
            decisions = {r["ref"]: r for r in budget["scope_resolution"]}
            assert len(decisions) == len(budget["scope_resolution"]) == len(review["scope"]) + len(review["pending"])
            trace = workbook["ตรวจขอบเขตงบ"]
            _check_run_label(workbook, trace, "A2", run_id)
            assert trace.max_row == len(decisions) + 3
            for number, values in enumerate(trace.iter_rows(min_row=4, values_only=True), 4):
                label, name, quantity, unit, state, decision, basis = values
                assert label == f"QTY-{number - 3:03d}"
                key = saved[f"source:{trace.title}!A{number}"]
                line = decisions.pop(key)
                original = saved.get(f"source:{trace.title}!G{number}")
                if original is not None:
                    short = re.sub(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}",
                                   lambda m: m[0][:8].upper(), original, flags=re.I)
                    assert basis == material_label(short)
                    basis = original
                assert (unit, state, decision, basis) == tuple(line[k] for k in (
                    "unit", "project_state", "budget_state", "basis"))
                # A complete estimate assumes the bathroom door type. Its printed name says so.
                assert name == (line["name"].replace("รอยืนยันชนิด ", "สมมติชนิด ") if estimate else line["name"])
                assert decision in {"PROVISIONAL", "INCLUDED", "NOT_APPLICABLE", "EXCLUDED", "ZERO_AREA"}
                if quantity is None:
                    assert line["quantity"] is None
                else:
                    assert quantity == pytest.approx(line["quantity"])
            assert not decisions
            # Work that the model measures and no budget row prices keeps its quantity on the scope sheet.
            unbilled = {r["ref"]: r for r in review["scope"] if r["ref"].startswith("unbilled.")}
            # Civil V2 designs the pedestals, so their concrete and bars are priced rows of the bill.
            assert sum(r["category"] == "pedestal" for r in calculations["civil"]["civil_v2"]["rebar_takeoff"][
                "concrete_rows"]) == len(calculations["civil"]["civil_v2"]["framing"]["column_reactions"])
            works = calculations["sanitary"]["route_measurements"]["site_works"]
            # Each pit below a downpipe is measured once. No checked source prices an open 300 mm inlet yet.
            inlets = unbilled.pop("unbilled.rain_inlet")
            pits = {point["id"] for plane in geometry["ancillary_geometry"]["roof_planes"]
                    for point in plane["properties"]["drainage_hydraulics"]["conveyance"]["receiver_points"]}
            assert pits and set(inlets["source_ids"]) == pits and inlets["quantity"] == len(pits)
            assert inlets["status"] == "EXCLUDED" and "ยังไม่รวมในงบ" in inlets["reason"]
            drawn_pits = {n["pit_id"] for n in works.get("nodes") or () if n.get("kind") == "rain_inlet"}
            assert not drawn_pits or drawn_pits == pits
            assert unbilled.keys() == {"unbilled.drive", "unbilled.lintel", "unbilled.lintel_bars", "unbilled.ring_concrete",
                                       "unbilled.ring_forms", "unbilled.ring_bars", "unbilled.roof_steel", "unbilled.site_drain",
                                       "unbilled.site_supply", "unbilled.site_incoming",
                                       "unbilled.porch", "unbilled.cladding",
                                       "unbilled.roof_ridge_cap", "unbilled.junction_box"} | (
                {"unbilled.pile"} if (piles := sum(f.get("pile_count") or 0 for f in calculations["civil"]["civil_v2"][
                    "foundations"] if f["foundation_type"] == "pile_cap")) else set()) | (
                {"unbilled.site_storm"} if any(p.get("system") == "storm" for p in works.get("pipes") or ()) else set()) | (
                {"unbilled.site_storm_chamber"} if any(n.get("kind") == "storm_chamber" for n in works.get("nodes") or ()) else set()) | (
                # Pits stand at the tank, so that lot has no chamber on the way to the road.
                set() if case.endswith("-right") else {"unbilled.site_chamber"}) | (
                {"unbilled.gable_wall"} if case.startswith("muji") else {
                    "unbilled.guard_bars", "unbilled.guard_glass", "unbilled.terrace_seal", "unbilled.roof_valley_gutter"})
            assert all(r["quantity"] > 0 and r["status"] == "UNPRICED" for r in unbilled.values())
            assert not piles or unbilled["unbilled.pile"]["quantity"] == piles
            ceiling_items = [r for r in budget["items"] if r["ref"].startswith("boq.ceiling.")]
            assert any(r["code"] == "CEIL-GYP9-STD" and r["unit_price_thb"] == 364 for r in ceiling_items)
            assert any(r["code"] == "CEIL-GYP9-MOIST" and r["unit_price_thb"] == 407 for r in ceiling_items)
            assert budget.get("pricing_summary") and budget["pricing_summary"]["unmatched_count"] == 0
            allowed = {r["ref"]: r for r in budget["items"] if r["group"] == "unbilled"}
            assert allowed.keys() == unbilled.keys()
            assert all(r["source"] and r["total_price_thb"] > 0 and r["quantity"] == unbilled[key]["quantity"]
                       for key, r in allowed.items())
            roof_structure = geometry["ancillary_geometry"]["roof_structure_v2"]
            assert unbilled["unbilled.roof_steel"]["quantity"] == pytest.approx(roof_structure["steel_kg"], abs=.001)
            assert unbilled["unbilled.ring_concrete"]["quantity"] == pytest.approx(
                sum(r["clear_mm"] * r["design"]["width_mm"] * r["design"]["depth_mm"] for r in roof_structure["ring_beams"]) / 1e9
                + sum(g["concrete_m3"] for g in roof_structure["gables"]), abs=.001)
            parts = calculations["sanitary"]["route_measurements"]["accessories"]
            assert parts and not budget["unmatched"]
            supports = calculations["sanitary"]["route_measurements"]["support_check"]
            assert supports["support_count"] == sum(p["ref"] == "pipe_support" for p in parts)
            assert supports["legs"] and all(0 < s["effective_spacing_m"] <= s["limit_m"] + .000002
                                            for s in supports["legs"])
            assert scene["sanitary"]["accessories"] == budget["pipe_accessories"] == parts
            reservations = run["input_snapshot"]["mep_design_basis"]["sanitary_spatial_source"]["fixture_reservations"]
            assert reservations == run["input_snapshot"]["fixture_reservations"]
            assert reservations["water_closet"]["product"]["model"] == "2531SC-WT-0"
            assert reservations["lavatory"]["product"]["model"] == "L710CDX2"
            fixtures = scene["sanitary"]["fixtures"]
            assert {f["kind"] for f in fixtures} >= reservations.keys()
            fixture_book = load_workbook(io.BytesIO(files["FIXTURE-SCHEDULE"]), data_only=True)
            connection_sheet = fixture_book["ระยะต่อสุขภัณฑ์"]
            _check_run_label(fixture_book, connection_sheet, "A2", run_id)
            source_ids = json.loads(dict(fixture_book["metadata"].values)["fixture_ids_by_tag"])
            tags = []
            for line in connection_sheet.iter_rows(min_row=5):
                tag, room_name, model, z, lateral, rough_in, link = line
                assert room_name.value and model.value == "2531SC-WT-0"
                assert (z.value, lateral.value, rough_in.value) == (180, 180, 305)
                assert link.hyperlink.target == reservations["water_closet"]["product"]["drawing"]
                tags.append(source_ids[tag.value])
            assert sorted(tags) == sorted(f["id"] for f in fixtures if f["kind"] == "water_closet")
            for fixture in fixtures:
                if fixture["kind"] == "water_closet":
                    inlet, = [r for r in scene["sanitary"]["pipes"]
                              if r["fixture_id"] == fixture["id"] and r["system"] == "supply"]
                    soil, = [r for r in scene["sanitary"]["pipes"]
                             if r["fixture_id"] == fixture["id"] and r["system"] == "soil"]
                    assert inlet["points"][-1][2] - soil["points"][0][2] == pytest.approx(.180)
                    assert fixture["profile"]["connection_reference"] == reservations["water_closet"]["product"]
                ref = reservations.get(fixture["kind"])
                if ref:
                    profile = fixture["profile"]
                    assert profile["profile_id"] == ref["profile_id"]
                    assert profile["width_mm"] == ref["width_mm"] >= ref["product"]["width_mm"]
                    assert profile["depth_mm"] == ref["depth_mm"] >= ref["product"]["depth_mm"] + ref["product"]["rear_mm"]
            if case.startswith("hip"):
                zone = scene["vehicle_clearance"]["pipe_accessory_review"]
                assert zone["count"] == len(parts)
                assert zone["nearest"]["plan_offset_mm"] > zone["radius_mm"] > 0
            listed = list(workbook["จุดติดตั้งอุปกรณ์ท่อ"].values)[1:]
            assert len(listed) == len(parts) == len({r["id"] for r in parts})
            by_part = {r["id"]: r for r in parts}
            from app.services.generators.pipe_line_sheet import KINDS

            labels = {key: f"P-{i:03d}" for i, key in enumerate(sorted(by_part), 1)}
            for mark, ref, name, pipe_ids, x, y, z, rate, series, spacing, part_id, kind in listed:
                part = by_part[part_id]
                assert mark == labels[part_id] and name == KINDS[kind]
                assert kind == part["kind"] and pipe_ids == ", ".join(part["pipe_ids"])
                assert (x, y, z) == pytest.approx(part["xyz_m"])
                assert ref == part["ref"] and rate == part["material_thb"] > 0
                assert series.startswith(part["material"]) and spacing == part.get("spacing_limit_m")
            for key in ("pipe_fitting", "pipe_support"):
                bill, = [r for r in budget["items"] if r["ref"] == key]
                units = [p for p in parts if p["ref"] == key]
                assert bill["quantity"] == len(units) > 0 and bill["unit"] == "each"
                assert bill["material_thb"] * len(units) == pytest.approx(sum(p["material_thb"] for p in units))
            sheet = workbook["งบประมาณทั้งหลัง"]
            assert sheet["D1"].value == budget["budget_total_thb"]
            civil_book = load_workbook(io.BytesIO(files["BOQ-CONC"]), data_only=True)
            civil_sheet = civil_book["งบเพิ่มงานโครงสร้าง"]
            assert civil_sheet["D4"].value == sheet["D1"].value
            _check_run_label(workbook, sheet, "A5", run_id)
            _check_run_label(civil_book, civil_sheet, "A5", run_id)
            for tab in (sheet, civil_sheet):
                assert all(tab.column_dimensions[col].hidden for col in ("L", "M"))
            civil_ids = {r["ref"] for r in review["pending"] if r["discipline"] in {"civil", "structural"}}
            extra_ids = {r["ref"] for r in budget["items"] if r["group"] == "formwork"}
            assert civil_ids and extra_ids and civil_ids.isdisjoint(extra_ids)
            printed_rows = list(civil_sheet.iter_rows(min_row=8, values_only=True))
            assert Counter(row[12] for row in printed_rows) == Counter(civil_ids | extra_ids)
            house_rows = {row[12]: row for row in sheet.iter_rows(min_row=8, values_only=True)}
            assert all(row == house_rows[row[12]] for row in printed_rows)
            for address, ids in (("D1", civil_ids | extra_ids), ("D2", civil_ids), ("D3", extra_ids)):
                assert Decimal(str(civil_sheet[address].value)) == sum(Decimal(str(house_rows[k][7])) for k in ids)
            rain_pipes = {k: r for k, r in additions.items() if k.startswith("rain.") and ".RW-" in k}
            assert rain_pipes and all(r["code"] == "SAN-PVC-4" and "PVC DN100" in r["basis"]
                                      and r["unit"] == "m" for r in rain_pipes.values())
            assert not any(r["code"] == "B1113" for r in additions.values())
            sizes = calculations["sanitary"]["septic"]["tank_unit_sizes_l"]
            assert sizes and len(sizes) == sum(key.startswith("septic.") for key in additions)
            septic_rows = {r[12]: r for r in sheet.iter_rows(min_row=8, values_only=True)
                           if str(r[12]).startswith("septic.")}
            for index, size in enumerate(sizes, 1):
                key = f"septic.{index}"
                item, cells = additions[key], septic_rows[key]
                assert cells[1] == item["code"] and cells[7] == item["total_price_thb"]
                assert cells[8] == item["vat_basis"] == "VAT_INCLUDED"
                if size == 2000:
                    assert cells[1:4] == ("C2016", 1, "each") and cells[4:8] == (10890, 2400, 13290, 13290)
                    assert "ตรงความจุ" in cells[9]
                elif size == 1500:
                    assert cells[1] == "C2015" and cells[7] == 9490 and "ใหญ่กว่า" in cells[9]
            optics = {f"device.{key}": zone["reference_code"]
                      for zone in calculations["electrical"]["lighting_review"]["zones"] for key in zone["device_ids"]}
            optics |= {f"device.{row['device_id']}": "โคมผนังภายนอกที่ทางเข้า รอเลือกรุ่นและค่า IP"
                       for row in calculations["electrical"]["lighting_review"].get("entry_lights", [])}
            assert {ref: row["optical_reference"] for ref, row in additions.items()
                    if row.get("rate_scope") == "POINT_ALLOWANCE"} == optics
            printed = {r[12]: r[9] for r in sheet.iter_rows(min_row=8, values_only=True)}
            for ref, model in optics.items():
                assert model in printed[ref] and "ยังไม่มีราคาเฉพาะรุ่น" in printed[ref]
            assert f"{budget['budget_total_thb']:,.2f}" in text
            assert {r[12]: r[7] for r in sheet.iter_rows(min_row=8, values_only=True)} == {
                r["ref"]: r["total_price_thb"] for r in budget["items"]}
            assert {r["ref"] for r in review["pending"]} == {
                r["ref"] for r in budget["items"] if r["group"] == "measured"}
            assert {r["ref"] for r in review["scope"] if r["status"] in {"REVIEW", "UNMEASURED"}} == (
                {r["ref"] for r in budget["items"]
                 if r["group"] not in {"measured", "tank", "device", "equipment", "unbilled"}
                 and not r["ref"].startswith("valves.")} | {r["ref"] for r in budget["covered"]})
        rates_sheet = workbook["ราคากลาง 6 ภาค"]
        start = 0 if estimate else text.index(f"OPEN {len(no_rate)}")
        for col, region in enumerate(("central_bkk", "north", "northeast", "east", "west", "south"), 7):
            amount = sum(Decimal(str(r["regional_reference"]["totals"][region])) for r in matched)
            assert Decimal(str(rates_sheet.cell(7 + len(matched), col).value)) == amount, region
            if estimate:
                continue  # The regional comparison stays in the workbook once every row has a rate.
            start = text.index(f"{amount:,.2f}", start) + len(f"{amount:,.2f}")
        for row in [] if estimate else no_rate:
            if circuit := re.search(r"C-\d+", row["name"]):
                assert circuit[0] in text
        return f"{page} THB on the page, in Excel and in the PDF, {open_lines} open lines"

    check("PRICE-TOTALS", same_totals)

    def public_prices():
        from openpyxl import load_workbook

        public = review["public_comparison"]
        assert public["status"] == "REFERENCE_ONLY"
        assert public["origin"] in ("database", "bundled")
        assert run["input_snapshot"]["public_price_reference"]["origin"] == public["origin"]
        rates, matches = public["rates"], public["matches"]
        assert len(rates) == 70 and "C5008" not in rates
        assert rates["RMUTT-PU"]["price"] == 1000 and rates["RMUTT-D"]["price"] == 6300
        assert rates["C2066"]["price"] == 8600 and rates["C2067"]["price"] == 14980
        book = load_workbook(io.BytesIO(files["BOQ-ARCH"]), data_only=True)
        sheet = book["อัตรารัฐ 2570"]
        printed = {row[0].value: row for row in sheet.iter_rows(min_row=5)}
        assert sheet.max_row == len(rates) + 4 and printed.keys() == rates.keys()
        for key, rate in rates.items():
            cells = printed[key]
            assert [c.value for c in cells[1:6]] == [rate[k] for k in ("name", "unit", "material", "labor", "price")]
            assert cells[9].hyperlink.target == rate["url"] and cells[7].value == rate["vat"]
        by_id = {r["quantity_evidence_id"]: r for r in calculations["boq"]["items"]}
        links = list(book["เทียบแถว 2570"].values)[4:]
        structural = load_workbook(io.BytesIO(files["BOQ-CONC"]), data_only=True)
        structural_rows = [row for item, row in zip(review["pending"], links, strict=True)
                           if item["discipline"] in ("civil", "structural")]
        assert len(structural_rows) == len(civil_v2_refs())
        assert list(structural["เทียบแถว 2570"].values)[4:] == structural_rows
        structural_codes = {key for row in structural_rows for key in row[3].splitlines()}
        assert {row[0]: row for row in list(structural["อัตรารัฐ 2570"].values)[4:]} == {
            code: tuple(c.value for c in printed[code]) for code in structural_codes
        }
        steel = Decimal(0)
        for item, row in zip(review["pending"], links, strict=True):
            codes = matches.get(item["ref"], [])
            assert (row[3] or "").splitlines() == codes and row[1] == item["quantity"]
            assert (row[4] or "").splitlines() == [f"{rates[k]['price']:,.2f}" for k in codes]
            if item["ref"].startswith("boq.civil_v2.rebar."):
                key, = codes
                assert item["unit"] == "kg" and rates[key]["unit"] == "ตัน"
                rate = Decimal(str(rates[key]["price"])) / 1000
                amount = (rate * Decimal(str(item["quantity"]))).quantize(Decimal(".01"), rounding="ROUND_HALF_UP")
                assert Decimal(str(row[7])) == rate and Decimal(str(row[8])) == amount
                steel += amount
            else:
                assert row[7] is None and row[8] is None
            source = by_id.get(item["ref"], {})
            if source.get("kind") == "pump":
                assert not codes, "Cabinet handbook power bands do not describe the selected physical pump"
                duty = calculations["sanitary"]["pump_basis"]["duty"]
                assert duty["code"] == ("DAB-ESYBOX" if case.startswith("hip") else "DAB-ESYBOX-MINI3")
                branch, = [c for c in calculations["electrical"]["circuits"] if c["load_type"] == "pump"]
                pump, = [d for d in calculations["electrical"]["coordination_devices"] if d["type"] == "pump"]
                location, = branch["spatial_placements"]
                assert pump["equipment_model"] == location["equipment_model"] == duty["code"]
                assert pump["provision_status"] == "PROVISIONAL_MODEL" and pump["circuit_id"] == branch["circuit_id"]
                assert pump["equipment_model"] in pump["provision_reason"]
                assert f"IFCTEXT('{duty['code']}')" in files["BIM-MODEL"].decode("utf8")
                assert branch["power_w"] == duty["input_w"]
                assert 220 <= branch["connected_load_va"] / duty["current_a"] <= 240
                quote, = [r for r in review["boq_budget"]["items"] if r["ref"] == item["ref"]]
                assert quote["code"] == duty["code"] and quote["total_price_thb"] == duty["material_thb"]
                assert quote["status"] == "PROVISIONAL" and quote["url"] == duty["price_url"]
                register = calculations["sanitary"]["route_measurements"]
                proof = register["head_check"]
                assert proof["flow_lpm"] == duty["flow_lpm"]
                assert 0 < proof["required_m"] <= duty["head_m"] <= duty["available_head_m"]
                assert proof["required_m"] == pytest.approx(sum(proof[k] for k in (
                    "lift_m", "residual_m", "friction_m", "local_loss_m")))
                assert {p["diameter_mm"] for p in register["rows"]
                        if p["segment_id"].startswith("SUPPLY-MAIN")} == {32}
                with _pdf(files["PUMP-CALC"]) as pump_pdf:
                    assert len(pump_pdf) == 2 and "Hreq" in pump_pdf[0].get_text()
                    assert duty["code"] in pump_pdf[0].get_text()
                    # The governing outlet carries the code of PIPE-LAYOUT, not a database number.
                    assert re.search(r"L0\d-[A-Z]{2,3}-\d\d ·", pump_pdf[0].get_text())
                    assert proof["fixture_id"] not in "".join(pump_pdf[0].get_text().split())
                    assert duty["code"] in pump_pdf[1].get_text()
                    # The page states the house pipes and the total with the site pipes of this Run apart.
                    total = register["site_works"]["head_with_site_feed_m"]
                    heads = re.findall(r"Hreq (\d+\.\d{3}) m · (WITHIN|EXCEEDS) DESIGN",
                                       " ".join(pump_pdf[0].get_text().split()))
                    assert heads == [(f"{proof['required_m']:.3f}", "WITHIN"), (f"{total:.3f}", "WITHIN")]
                    assert proof["required_m"] - .001 <= total <= duty["head_m"]
            elif source.get("kind") == "wall_head_joint":
                assert codes == ["RMUTT-PU"]
            elif source.get("kind") == "door" and not codes:
                # The public table holds the 900 mm bathroom door only. An 800 mm one needs its own frozen shop price.
                shop = run["input_snapshot"]["wet_door_price_reference"]
                quote, = [r for r in review["boq_budget"]["items"] if r["ref"] == item["ref"]]
                assert source["catalog_code"].startswith("REQUIREMENT-WET-DOOR-"), source["catalog_code"]
                assert quote["status"] == "PROVISIONAL" and quote["quantity"] == item["quantity"]
                assert [quote[k] for k in ("code", "source", "url", "version", "vat_basis")] == [
                    shop[k] for k in ("code", "source", "url", "version", "vat_basis")]
                assert Decimal(str(quote["total_price_thb"])) == Decimal(str(item["quantity"])) * (
                    shop["material"] + shop["labor"])
                leaves = [o for o in run["input_snapshot"]["architecture_geometry"]["openings"]
                          if o["id"] in source["quantity_source_ids"]]
                assert len(leaves) == item["quantity"]
                assert all((round(o["width_m"] * 1000), round(o["height_m"] * 1000))
                           == (shop["width_mm"], shop["height_mm"]) for o in leaves)
            elif source.get("kind") in {"distribution_panel", "floor_finish"}:
                # The 70 public rates hold no equal item. The budget must use the frozen, dated price of this very item.
                book = run["input_snapshot"][
                    "panel_price_reference" if source["kind"] == "distribution_panel" else "floor_price_reference"]
                # A drawn DIN rail enclosure is priced by one with the same number of modules.
                price = book.get("din_rates", book["rates"])[source["catalog_code"]]
                quote, = [r for r in review["boq_budget"]["items"] if r["ref"] == item["ref"]]
                assert not codes and quote["code"] == source["catalog_code"] and quote["status"] == "PROVISIONAL"
                assert (quote["source"], quote["url"], quote["version"], quote["vat_basis"]) == (
                    price["source"], price["url"], book["version"], book["vat_basis"])
                total = Decimal(str(item["quantity"])) * (Decimal(str(price["material"])) + price["labor"])
                assert Decimal(str(quote["total_price_thb"])) == total.quantize(Decimal(".01"), rounding="ROUND_HALF_UP")
                assert "ASSUMED" in quote["note"]
                if source["kind"] == "floor_finish":
                    from app.services.calculators.boq_selection import floor_code

                    room, = [r for r in run["input_snapshot"]["architecture_geometry"]["rooms"]
                             if item["ref"] == f"boq.floor_finish.{r['id']}"]
                    assert price["use"] == floor_code(room["room_type"])
                else:
                    assert source["required_rating"] == {k: price[k] for k in ("phase_count", "main_breaker_a")}
                    # The priced enclosure has as many modules as the drawn one.
                    assert price["modules"] == calculations["electrical"]["panel_basis"]["module_capacity"]
            elif source.get("kind") == "ventilation_fan":
                # The public table holds no wall fan. The budget uses the frozen shop price of the drawn model.
                shop = run["input_snapshot"]["fan_price_reference"]
                quote, = [r for r in review["boq_budget"]["items"] if r["ref"] == item["ref"]]
                assert not codes and quote["status"] == "PROVISIONAL" and quote["quantity"] == item["quantity"]
                assert [quote[k] for k in ("code", "source", "url", "version", "vat_basis")] == [
                    shop[k] for k in ("code", "source", "url", "version", "vat_basis")]
                assert Decimal(str(quote["total_price_thb"])) == Decimal(str(item["quantity"])) * (
                    shop["material"] + shop["labor"])
            elif source.get("kind") == "branch_breaker":
                assert codes == (["ALRO-16"] if source["required_protection"]["rating_a"] == 16 else [])
                shop = run["input_snapshot"]["breaker_price_reference"]
                price = {float(k): v for k, v in shop["rates"].items()}[source["required_protection"]["rating_a"]]
                quote, = [r for r in review["boq_budget"]["items"] if r["ref"] == item["ref"]]
                assert (quote["url"], quote["version"], quote["vat_basis"]) == (
                    price["url"], shop["version"], shop["vat_basis"])
                assert quote["material_thb"] == price["material"] and quote["labor_thb"] > 0
            else:
                assert codes, item["ref"]
        assert not set(matches) - {row["ref"] for row in review["pending"]}
        with _pdf(files["OWNER-SUMMARY"]) as pdf:
            text = " ".join(" ".join(page.get_text().split()) for page in pdf)
            assert public["version"] in pdf.metadata["keywords"] and review["edition"] in pdf.metadata["keywords"]
        assert public["version"] not in text.replace(" ", "")
        assert steel > 0 and steel == Decimal(str(public["rebar_comparison_thb"]))
        complete = bool((review.get("boq_budget") or {}).get("pricing_summary"))
        named = text
        if complete:
            # The summary shows one estimate. The models and sources behind it are in the register it names.
            assert "ASSUMPTION-REGISTER" in text
            with _pdf(files["ASSUMPTION-REGISTER"]) as pdf:
                named = " ".join(" ".join(page.get_text().split()) for page in pdf)
        else:
            assert f"{review['priced_total_thb']:,.2f}" in text and f"{steel:,.2f}" in text
        assert ("DAB-ESYBOX" if case.startswith("hip") else "DAB-ESYBOX-MINI3") in named
        sanitary = calculations["sanitary"]
        duty = sanitary["pump_basis"]["duty"]
        held, = [r for r in review["pending"] if by_id.get(r["ref"], {}).get("kind") == "pump"]
        assert held["reason"].startswith("มีรุ่นเบื้องต้น รอยืนยันราคาโครงการ")
        compact = "".join(text.split())
        for expected in (
            f"กำลังปั๊มคำนวณ ณ จุดออกแบบ: {sanitary['pump_power_w']:.0f} W",
            *(() if complete else (
                f"ปั๊มรุ่นประมาณการ {duty['code']} · กำลังไฟฟ้าเข้าสูงสุด (P1 max) {duty['input_w']} W",
                held["reason"],
            )),
        ):
            assert "".join(expected.split()) in compact, (case, expected)
        assert "รอรุ่นปั๊ม" not in compact
        if case.startswith("hip"):
            assert "RMUTT-PU" in named
        return f"{len(rates)} rates via {public['origin']}, {len(matches)}/{len(links)} candidates only"

    if case.startswith(("hip", "muji")):
        check("PRICE-PUBLIC", public_prices)

    def same_central_rates():
        from openpyxl import load_workbook

        rates = {}
        for code in ("BOQ-ARCH", "BOQ-CONC"):
            book = load_workbook(io.BytesIO(files[code]), data_only=True)
            name, = [title for title in book.sheetnames if title.startswith("ราคากลาง")]
            # Six concrete categories share the same code. Preserve every row, including duplicates.
            rates[code] = sorted(row[:13] for row in book[name].values if str(row[1]).startswith("STR-"))
        assert rates["BOQ-CONC"] and rates["BOQ-CONC"] == rates["BOQ-ARCH"], rates
        return f"{len(rates['BOQ-CONC'])} structural rates agree in both workbooks"

    check("PRICE-CENTRAL", same_central_rates)

    def devices_match():
        devices = calculations["electrical"]["coordination_devices"]
        placed = [d for d in devices if d.get("room_id")]
        assert placed
        for device in placed:
            spot = Point(float(device["x_m"]), float(device["y_m"]))
            room = outlines[str(device["room_id"])]
            # The entrance light hangs on the outer face of its room's wall, never inside the room.
            entrance = device["type"] == "light" and device["mounting"] == "wall"
            assert room.buffer(0.4 if entrance else 0.1).covers(spot) and not (entrance and room.covers(spot)), (
                device.get("label"), codes.get(str(device["room_id"])))
        return f"{len(placed)} devices inside their own rooms"

    check("ELECTRICAL", devices_match)

    def elevation_shapes():
        from app.services.generators.elevation_pdf_contour_proof import is_elevation_cover

        diameters = []
        covers = 0
        with _pdf(files["A2"]) as pdf:
            for page in pdf.pages(0, 4):  # The material views after these have their own check.
                scale = int(re.search(r"SCALE\s+1:(\d+)", page.get_text())[1])
                pt_per_mm = 72 / 25.4 / scale
                paths = page.get_drawings()
                for path in paths:
                    rect = path["rect"]
                    if rect.y0 < 16.5 * 72 / 25.4 or rect.y1 > page.rect.height - 82 * 72 / 25.4:
                        continue
                    if path["fill"] == (1., 1., 1.) and path["items"][0][0] == "re":
                        assert is_elevation_cover(path, paths, pt_per_mm), (page.number, rect)
                        covers += 1
                    if (path.get("color") != pytest.approx((.15, .15, .15), abs=.001)
                            or sum(cmd[0] == "c" for cmd in path["items"]) != 4
                            or path["width"] < .30 * 72 / 25.4):
                        continue
                    assert rect.width == pytest.approx(rect.height, abs=.01)
                    diameters.append(rect.width / pt_per_mm)
        source_mm = [min(float(o["width_m"]), float(o["height_m"])) * 1000
                     for o in openings.values() if o.get("opening_subtype") == "fixed_circular_infill"]
        assert sorted(diameters) == pytest.approx(sorted(source_mm), abs=.1), (diameters, source_mm)
        return f"{len(diameters)} circular openings, {covers} rectangular foreground masks"

    check("A2-SHAPES", elevation_shapes)

    def elevation_materials_match():
        """Each side of A2 names its own openings, levels and finishes, and shows the entry of the 3D scene."""
        views = metadata["A2"]["material_pages"]
        assert [v["direction"] for v in views] == ["SOUTH", "NORTH", "WEST", "EAST"]
        plan_numbers = {o["id"]: o["number"] for p in metadata["A-11"]["opening_plans"] if p["kind"] == "plan"
                        for o in p["openings"]}
        exterior = {str(w["id"]) for w in geometry["walls"] if w.get("is_exterior")}
        named: dict[str, str] = {}
        recessed: set[str] = set()
        with _pdf(files["A2"]) as pdf:
            assert len(pdf) == 8
            for index, view in enumerate(views, 4):
                text = pdf[index].get_text()
                for row in view["openings"]:
                    source = openings[row["id"]]
                    named[row["id"]] = row["number"]
                    if row["recessed"]:
                        recessed.add(row["id"])
                    assert row["number"] in text and row["right_mm"] - row["left_mm"] == pytest.approx(
                        1000 * float(source["width_m"]), abs=1), row
                for level in view["levels"]:
                    assert f"{level['level_mm'] / 1000:+.3f}" in text, level
                assert view["finish_tags"].keys() == {k for k in view["visible_area_m2"] if k != "void"}
                assert view["strings_m"]["overall"] and sum(view["strings_m"]["grid"]) > 0
                assert view["rain_pipe_clashes"] == [], view["rain_pipe_clashes"]
                assert all(leader.rsplit(":", 1)[1] in text for leader in view["rain_leaders"])
        planes = geometry["ancillary_geometry"]["roof_planes"]
        outlets = [o["id"] for p in planes for o in (p["properties"].get("drainage_layout") or {}).get("outlets", [])]
        assert outlets and len({leader for v in views for leader in v["rain_leaders"]}) == len(outlets)
        # The stair passage stands behind the front rooms, so no side shows it.
        assert named.keys() - recessed == {key for key, o in openings.items() if str(o["wall_segment_id"]) in exterior
                                           and o.get("opening_subtype") != "stair_passage"}
        # Doors and windows that face the carport or the terrace show through the open side.
        open_rooms = {str(r["id"]) for r in geometry["rooms"] if r["room_type"] in {"parking", "terrace"}}
        toward_open = {key for key, o in openings.items() if str(o["wall_segment_id"]) not in exterior
                       and o["opening_type"] in {"door", "window"}
                       and {str(o.get("room_id")), str(o.get("connects_to_room_id"))} & open_rooms}
        assert toward_open and recessed == toward_open, (recessed, toward_open)
        assert all(number == plan_numbers[key] for key, number in named.items())
        ground = 1000 * min([0.0, *(float(p["z_bottom_m"]) for p in scene["entry_porch"])])
        assert {v["ground_mm"] for v in views} == {round(ground)}
        # The elevations, the sections and the site sheet print one draft ground.
        for code in ("A2", "A6", "X3") if ground < -1 else ("X3",):
            with _pdf(files[code]) as pdf:
                assert f"ดินร่าง {ground / 1000:+.3f}" in " ".join(page.get_text() for page in pdf), code
        for part in ("porch", "canopy") if scene["entry_porch"] else ():
            assert any(part in v["visible_area_m2"] for v in views), part
        gable = {v["direction"]: v["visible_area_m2"].get("gable", 0) for v in views}
        assert (gable["WEST"] + gable["EAST"] + gable["SOUTH"] + gable["NORTH"] > 0) == bool(scene["gable_walls"])
        return f"{len(named)} facade openings, {len(recessed)} behind open sides, ground {ground:+.0f} mm, gable {gable}"

    if case.startswith(("hip", "muji")):
        check("A2-MATERIALS", elevation_materials_match)

    def plan_setting_out():
        """The outside chains of the plan locate the same doors and windows that the four sides of A2 show."""
        records = metadata["FLR-PLAN-PDF"]["setting_out"]
        assert [r["floor_number"] for r in records] == sorted(int(f["floor_number"]) for f in geometry["floors"])
        hosts = {str(w["id"]): w for w in geometry["walls"]}
        ancillary = geometry["ancillary_geometry"]
        grids = {axis: [1000 * float(g["position_m"]) for g in ancillary["structural_grids_v2"]
                        if g["axis_direction"].upper() == axis] for axis in "XY"}
        located: list[str] = []
        with _pdf(files["FLR-PLAN-PDF"]) as pdf:
            for page, record in zip(pdf, records, strict=True):
                text = " ".join(page.get_text().split())
                if case.startswith("muji"):
                    assert "ฝ้าหลัก 2.80 ม. เป้า 2.80 ม." in text and "เป้า 2.70 ม." not in text
                elif case.startswith("hip"):
                    top = "2.80" if record["floor_number"] == 1 else "2.70"  # The ground living room aims higher.
                    assert f"ฝ้าหลัก 2.60–{top} ม. เป้า 2.60–{top} ม." in text
                if case.startswith(("hip", "muji")):
                    # The plan names the lowest box of its own floor, and says that it stays below the target.
                    level = next(str(f["id"]) for f in geometry["floors"]
                                 if int(f["floor_number"]) == record["floor_number"])
                    lowest = min(d["height_above_floor_mm"]
                                 for finish in run["input_snapshot"]["architecture"]["ceiling_finishes"]
                                 if str(finish["floor_id"]) == level for d in finish.get("beam_drops") or [])
                    assert f"ใต้คาน {lowest / 1000:.3f} ม. ต่ำกว่าเป้า" in text, (record["floor_number"], lowest)
                assert all(note in text for note in record["notes"]), [n for n in record["notes"] if n not in text]
                assert not record["unprinted"], record["unprinted"]
                for side, chain in record["opening_chains"].items():
                    axis = "x" if side in {"top", "bottom"} else "y"
                    assert not chain["skipped_ids"], (side, chain)
                    for key in chain["opening_ids"]:
                        wall, opening = hosts[str(openings[key]["wall_segment_id"])], openings[key]
                        first, last = (1000 * float(wall[f"{end}_{axis}_m"]) for end in ("start", "end"))
                        start = 1000 * float(opening["position_along_wall_m"])
                        for distance in (start, start + 1000 * float(opening["width_m"])):
                            edge = first + (distance if last > first else -distance)
                            assert any(abs(edge - value) <= 1 for value in chain["points_mm"]), (side, key, edge)
                        located.append(key)
                    for value, following in zip(chain["points_mm"], chain["points_mm"][1:]):
                        assert f"{following - value:.0f}" in text, (side, value, following)
                for side, axis in (("top", "X"), ("left", "Y")):
                    assert all(any(abs(line - value) <= 1 for value in record["grid_chains"][side]) for line in grids[axis])
                assert set(record["columns"]) == {
                    str(c["column_label"]) for c in ancillary["columns_v2"] if int(c["floor_number"]) == record["floor_number"]}
        shown = {row["id"] for view in metadata["A2"]["material_pages"] for row in view["openings"]
                 if openings[row["id"]]["opening_type"] in {"door", "window"}}
        assert len(located) == len(set(located)) and set(located) == shown, set(located) ^ shown
        assert records[0]["entry_parts"] == len(scene["entry_porch"])
        inside = [row for record in records for row in record["columns_inside_rooms"]]
        assert not inside, inside
        return f"{len(located)} openings located, columns off the walls {inside}"

    if case.startswith(("hip", "muji")):
        check("FLR-SETTING-OUT", plan_setting_out)

    def plan_references():
        """The plan sends the reader to the right page of A2 and A6 and repeats the ceilings of E3."""
        from openpyxl import load_workbook
        from shapely.geometry import Polygon

        from tests.helpers.floor_plan_marks import badge_gaps_mm

        sides = {"SOUTH": "bottom", "NORTH": "top", "WEST": "left", "EAST": "right"}
        elevations = {sides[view["direction"]]: page for page, view in enumerate(metadata["A2"]["pages"], 1)}
        zones = {zone["id"]: zone for page in metadata["E3"]["ceiling_zones"]["pages"] for zone in page["zones"]}
        # The model hangs the eave boards where E3 draws them. Runs issued before the rule keep their own boards.
        if run["input_snapshot"].get("eave_board_rule"):
            eaves = [zone for zone in zones.values() if zone["kind"] == "eave"]
            boards = [s for s in scene["roof_soffit"] if not s["id"].startswith("soffit-carport")]
            assert eaves and boards and all(1000 * s["z_bottom_m"] == pytest.approx(zone["level_mm"], abs=0.1)
                                            for s in boards for zone in eaves), (eaves, boards)
            entry = sum(zone["bill_m2"] for zone in eaves if zone["id"].startswith("void:"))
            assert sum(Polygon(s["exterior_m"]).area for s in boards
                       if s["id"].startswith("soffit-porch")) == pytest.approx(entry, abs=0.01), (entry, boards)
            # Seen from below, the boards of the model fill the area that E3 and BOQ-ARCH count.
            assert sum(Polygon(s["exterior_m"], s["holes_m"]).area for s in boards) == pytest.approx(
                sum(zone["bill_m2"] for zone in eaves), abs=0.02), (eaves, boards)
        with _pdf(files["FLR-PLAN-PDF"]) as plan:
            printed = " ".join(" ".join(page.get_text() for page in plan).split())
        assert "Counter ในแบบ 3 มิติซ้อนเสา" not in printed, "a kitchen counter runs into a column"
        cuts = 0
        with _pdf(files["FLR-PLAN-PDF"]) as plan, _pdf(files["A6"]) as sections:
            for page, record in zip(plan, metadata["FLR-PLAN-PDF"]["setting_out"], strict=True):
                text = " ".join(page.get_text().split())
                assert record["elevation_pages"] == elevations and len(elevations) == 4
                bubbles, badges, gap = badge_gaps_mm(page)
                assert bubbles == len(geometry["ancillary_geometry"]["structural_grids_v2"])
                assert badges == 2 * len(metadata["A6"]["canonical_sections"]) and gap >= 1.0, (badges, gap)
                assert all(line in text for line in record["sheet_index"]), record["sheet_index"]
                for line in record["sheet_index"]:
                    if line.startswith("รูปตัด "):
                        name, number = line.removeprefix("รูปตัด ").split(": A6 แผ่น ")
                        assert f"SECTION {name}" in sections[int(number) - 1].get_text(), line
                        cuts += 1
                for key, ceiling in record["ceilings"].items():
                    zone = zones[key]
                    if zone["height_mm"] is not None:
                        assert ceiling.startswith(f"{zone['tag']} {zone['height_mm'] / 1000:.2f}"), (ceiling, zone)
                    assert ceiling != "ไม่มีข้อมูล" and ceiling in text, ceiling
        assert cuts == len(metadata["A6"]["canonical_sections"]) * len(metadata["FLR-PLAN-PDF"]["setting_out"]) > 0
        # The floor code of each room is the same on the plan and in BOQ-ARCH, and every room is billed once.
        drawn = {key: code for record in metadata["FLR-PLAN-PDF"]["setting_out"] for key, code in record["floor_codes"].items()}
        booked = {row["room_id"]: row for row in metadata["BOQ-ARCH"]["floor_codes"]}
        assert drawn == {key: row["code"] for key, row in booked.items()} and None not in drawn.values(), drawn
        assert drawn.keys() == {str(room["id"]) for room in geometry["rooms"]}
        assert all(row["boq_m2"] and row["boq_m2"] > 0 for row in booked.values()), booked
        page = load_workbook(io.BytesIO(files["BOQ-ARCH"]), data_only=True)["รหัสพื้นรายห้อง"]
        listed = [row[2] for row in page.iter_rows(min_row=3, max_row=2 + len(booked), values_only=True)]
        assert listed == [row["code"] for row in metadata["BOQ-ARCH"]["floor_codes"]], listed
        return f"{len(zones)} zones, {cuts} section references"

    if case.startswith(("hip", "muji")):
        check("FLR-REFERENCES", plan_references)

    def furnished_plan_can_be_walked():
        """Each room is reached with the furniture in place, and the narrowest way is written on its sheet."""
        rows = []
        with _pdf(files["FLR-PLAN-PDF"]) as pdf:
            for page, record in zip(pdf, metadata["FLR-PLAN-PDF"]["setting_out"], strict=True):
                assert record["walk"] and all(row["clear_mm"] > 0 for row in record["walk"]), record["walk"]
                least = min(row["clear_mm"] for row in record["walk"])
                assert f"แคบสุด {least / 1000:.2f} ม." in " ".join(page.get_text().split()), least
                rows += record["walk"]
        inside = {str(r["id"]) for r in geometry["rooms"]
                  if r["room_type"] not in {"parking", "terrace", "balcony", "stair", "staircase"}}
        assert {row["room_id"] for row in rows} == inside
        beds = [sorted((p["width_m"], p["depth_m"])) for p in scene["furniture"] if p["category"] == "bed"]
        assert beds and all(short >= 0.9 and long == pytest.approx(2.0) for short, long in beds), beds
        return f"narrowest {min(row['clear_mm'] for row in rows)} mm"

    def site_setting_out_matches():
        """X3 page 2 measures the same walls, columns and car opening as the frozen geometry."""
        placed = metadata["X3"]["setting_out"]
        x0, y0, x1, y1 = placed["lot_mm"]
        ends = [(1000 * float(w[f"{end}_{axis}_m"]) + sign * 500 * float(w["thickness_m"]), axis)
                for w in geometry["walls"] for end in ("start", "end") for axis in "xy" for sign in (-1, 1)]
        faces = {axis: [value for value, key in ends if key == axis] for axis in "xy"}
        expected = {"front": min(faces["y"]) - y0, "rear": y1 - max(faces["y"]),
                    "left": min(faces["x"]) - x0, "right": x1 - max(faces["x"])}
        assert all(abs(placed["clear_mm"]["wall"][side] - value) <= 1 for side, value in expected.items()), expected
        columns = {str(c["column_label"]): (1000 * float(c["x_m"]), 1000 * float(c["y_m"]))
                   for c in geometry["ancillary_geometry"]["columns_v2"] if int(c["floor_number"]) == 1}
        for point in placed["points"]:
            x, y = columns[point["column"]]
            assert abs(point["x_mm"] + x0 - x) <= 1 and abs(point["y_mm"] + y0 - y) <= 1, point
        bays = [o for o in openings.values() if o["opening_subtype"] == "vehicle_open_front"]
        assert sorted(d["opening_id"] for d in placed["drives"]) == sorted(str(o["id"]) for o in bays) and bays
        for drive in placed["drives"]:
            assert abs(drive["width_mm"] - 1000 * float(openings[drive["opening_id"]]["width_m"])) <= 1, drive
        with _pdf(files["X3"]) as pdf:
            assert len(pdf) == 2
            text = " ".join(pdf[1].get_text().split())
        section, ramp = placed["drive_section"], placed["drives"][0]
        assert (section["run_mm"], section["rise_mm"]) == (ramp["length_mm"], ramp["rise_mm"])
        assert f"รูปตัดตามแนวทางรถ 1:{section['scale']}" in text and f"ชัน {ramp['slope_percent']:.1f}%" in text
        # The plot has no survey file, and the sheet says so.
        missing = [name for name, value, _origin in placed["sources"] if value == "–"]
        assert {"หมุดเขตและพิกัด", "ระดับดินจริง", "แผนที่และภาพถ่าย"} <= set(missing)
        assert all(name in text for name, _value, _origin in placed["sources"])
        assert all(f"{value / 1000:.3f}" in text for value in placed["checks_mm"].values())
        assert all(point["point"] in text and point["column"] in text for point in placed["points"])
        return f"{len(placed['points'])} points, drive {placed['drives'][0]['slope_percent']}%, {placed['over_rule']}"

    if case.startswith(("hip", "muji")):
        check("FLR-WALK", furnished_plan_can_be_walked)
        check("X3-SETTING-OUT", site_setting_out_matches)

    def index_counts_the_issued_sheets():
        listed = metadata["A-00"]["index_sheets"]
        assert set(listed) >= set(files)
        for code, content in files.items():
            if content.startswith(b"%PDF"):
                with _pdf(content) as pdf:
                    assert listed[code] == len(pdf), code
        with _pdf(files["A-00"]) as pdf:
            text = " ".join(pdf[-1].get_text().split())
            assert "A-02" in text and len(metadata["A-00"]["view_corners"]) == 4
            cover = " ".join(pdf[0].get_text().split())
            assert ("บ้านร่มเย็น" if case.startswith("hip") else "บ้านเรียบง่าย") in cover
            assert "ยังไม่มีที่ดินจริง" in cover and "รอสถาปนิกและวิศวกรลงนาม" in cover
            assert all(f"มองจากมุม{name}" in text for name in metadata["A-00"]["view_corners"])
        # The cover shows the side of the parking.
        side = {"left": "หน้าซ้าย", "right": "หน้าขวา"}.get(scene.get("parking_side"))
        assert side is None or metadata["A-00"]["view_corners"][0] == side

    def structural_documents_name_one_basis():
        """C3, STR-CALC and X2 print the loads and materials the frozen member design used."""
        from app.services.generators.structural_basis_register import (
            floor_load_rows, material_rows, pending_rows, roof_load_rows,
        )

        v2 = calculations["civil"]["civil_v2"]
        register = calculations["architecture"].get("roof_parameter_register")
        text = {}
        for code in ("C3", "STR-CALC", "X2"):
            with _pdf(files[code]) as pdf:
                text[code] = "".join("".join(page.get_text().split()) for page in pdf)
        planes = roof_load_rows(v2)
        used = {str(row["roof_plane_id"]): row["loads"] for row in v2["roof_purlin_check"]["checks"]}
        assert len(planes) == len(used) == len(geometry["ancillary_geometry"]["roof_planes"])
        assert sorted((float(row[1]), float(row[3]), float(row[5])) for row in planes) == sorted(
            (loads["dead_kpa"], loads["live_kpa"], loads["wind_uplift_kpa"]) for loads in used.values())
        for row in planes:
            assert all("".join("".join(row).split()) in text[code] for code in ("C3", "STR-CALC")), row
        assert sum(int(row[0].split("·")[1].split()[0]) for row in floor_load_rows(v2)) == len(geometry["rooms"])
        for row in material_rows(v2, register):
            assert "".join(row[1].split()) in text["STR-CALC"], row
        for row in pending_rows(v2, register):
            assert all("".join(row[0].split()) in text[code] for code in ("STR-CALC", "X2")), row
        assert text["STR-CALC"].count("V1เทียบเท่านั้น") == 2
        return f"{len(planes)} roof planes, {len(pending_rows(v2, register))} open items"

    def every_sheet_can_be_named_on_screen():
        """The viewer lists sheets by the title and Run printed in the file (pdfSheetInfo.ts)."""
        titles = {}
        for code, content in files.items():
            if content[:5] != b"%PDF-":
                continue
            with _pdf(content) as pdf:
                for page in pdf:
                    wide = page.rect.width > page.rect.height
                    band = page.rect.height * (0.09 if wide else 0.14)
                    spans = [span for block in page.get_text("dict")["blocks"] for line in block.get("lines", ())
                             for span in line["spans"]
                             if span["text"].strip() not in ("", "SCAFFOLD") and span["origin"][1] <= band]
                    assert spans, (code, page.number + 1, "no title")
                    largest = max(span["size"] for span in spans)
                    titles.setdefault(code, []).append(
                        " ".join(span["text"] for span in spans if span["size"] >= largest - 0.3))
                    assert run_id[:8].upper() in page.get_text().upper(), (code, page.number + 1, "no Run")
        sides = ("FRONT", "REAR", "LEFT", "RIGHT")
        for code, names in {"A2": sides + sides, "A6": ("SECTION A-A", "SECTION B-B")}.items():
            assert len(titles[code]) >= len(names) and len(set(titles[code])) == len(titles[code]), titles[code]
            assert all(name in title for name, title in zip(names, titles[code])), titles[code]
        storeys = len({room["floor"] for room in drawn.values()})
        assert [f"LEVEL {n}" in title for n, title in enumerate(titles["FLR-PLAN-PDF"][:storeys], 1)] == [True] * storeys
        assert not any(f"LEVEL {storeys + 1}" in title for title in titles["FLR-PLAN-PDF"]), titles["FLR-PLAN-PDF"]
        return f"{sum(map(len, titles.values()))} named sheets in {len(titles)} PDFs"

    def no_printed_word_covers_another():
        """Every PDF of the Run, whatever house it shows."""
        from tests.helpers.text_overlap import covered_words

        faults, pages = {}, 0
        for code, content in files.items():
            if content[:5] == b"%PDF-":
                with _pdf(content) as pdf:
                    pages += len(pdf)
                    if found := covered_words(pdf):
                        faults[code] = found[:20]
        assert not faults, faults
        return f"{pages} pages"

    check("TEXT-OVERLAP", no_printed_word_covers_another)

    def every_pipe_mark_can_be_followed():
        """One mark leads from the plan to the table, the workbook and the parts of BOQ-ARCH."""
        from openpyxl import load_workbook

        register = calculations["sanitary"]["route_measurements"]
        rows, parts = register["rows"], register["accessories"]
        book = load_workbook(io.BytesIO(files["BOQ-SAN"]), data_only=True)
        listed = [row for row in book["รหัสแนวท่อ"].iter_rows(min_row=5, values_only=True) if type(row[0]) is int]
        assert [(row[2], row[6], row[7]) for row in listed] == [
            (row["segment_id"], row["diameter_mm"], row["length_m"]) for row in rows]
        marks = {row[2]: row[1] for row in listed}
        assert len(set(marks.values())) == len(rows)
        assert sum(row[12] for row in listed) == sum(part["ref"] == "pipe_support" for part in parts)
        assert sum(row[13] for row in listed) == sum(part["ref"] == "pipe_fitting" for part in parts)
        detail = list(book["จุดอุปกรณ์ท่อ"].iter_rows(min_row=4, values_only=True))
        assert book["จุดอุปกรณ์ท่อ"].column_dimensions["J"].hidden
        assert len(detail) == len(parts) == len({row[8] for row in detail})
        assert {row[9]: row[7] for row in detail} == {
            part["id"]: " · ".join(marks[key] for key in part["pipe_ids"]) for part in parts}
        priced = load_workbook(io.BytesIO(files["BOQ-ARCH"]), data_only=True)["จุดติดตั้งอุปกรณ์ท่อ"]
        assert priced.column_dimensions["K"].hidden
        assert sorted((row[0], row[10]) for row in priced.iter_rows(min_row=2, values_only=True)) == sorted(
            (row[8], row[9]) for row in detail)
        with _pdf(files["PIPE-LAYOUT"]) as plan:
            pages = [page for page in plan if "PIPE LINE LIST" in page.get_text()]
            assert len(pages) == metadata["PIPE-LAYOUT"]["line_sheet_count"] == 3 * len(geometry["floors"])
            printed = [word[4] for page in pages for word in page.get_text("words")]
            text = " ".join(" ".join(page.get_text().split()) for page in pages)
        alerts = register.get("ceiling_alerts", [])
        if case.startswith("hip"):
            # No beam crosses the wet rooms, so every upper drain lies between the lower ceiling and the slab.
            assert alerts == []
        for alert in alerts:
            assert str(alert["run_id"]) == str(run_id)
            assert alert["board_mm"] - alert["underside_mm"] == pytest.approx(alert["below_ceiling_mm"])
            assert alert["below_ceiling_mm"] > 0
        for rid in {a["room_id"] for a in alerts}:
            low = min((a for a in alerts if a["room_id"] == rid), key=lambda a: a["underside_mm"])
            note = (f"{low['room_name']} ({marks[low['pipe_id']]}) "
                    f"{low['underside_mm'] / 1000:.3f}/{low['board_mm'] / 1000:.3f}")
            assert "ตรวจท่อต่ำกว่าฝ้า ชั้น 1" in text and note in text, note
        for row in listed:
            # On the plan and in the table. A riser is also drawn on its upper floor and named in the note there.
            assert printed.count(row[1]) == (4 if row[1].startswith("R") else 2), row[1]
            assert f"{row[6]} {row[7]:.3f} {row[8]:.3f} {row[9]:.3f}" in text, row[1]
        pipes = {pipe["id"]: pipe for pipe in register["site_works"]["pipes"]}
        valves = {row[0]: row for row in book["รหัสแนวท่อ"].values if str(row[0]).startswith(("V-", "CV-"))}
        assert valves.keys() == {"V-01", "V-02", "V-03", "V-04", "V-05", "CV-01", "CV-02"} <= set(printed)
        for mark, row in valves.items():
            pipe = pipes[row[2]]
            assert row[6] == pipe["diameter_mm"] and row[11] == f"{pipe['from']} ไป {pipe['to']}", mark
            assert any(row[7:10] == pytest.approx(tuple(end)) for end in (pipe["points"][0], pipe["points"][-1])), mark
        # Each valve is paid for once: in the tank allowance, or as its own line of the same budget.
        budget = run["input_snapshot"]["boq_budget"]
        lines = {r["ref"]: r for r in budget["items"] if r["ref"].startswith("site_valve.")}
        assert lines.keys() == {f"site_valve.{mark}" for mark in ("V-01", "V-04", "V-05", "CV-01", "CV-02")}, lines
        assert not budget.get("equipment_gaps"), budget["equipment_gaps"]
        traps = {f"grease_trap.{n['id']}" for n in register["site_works"]["nodes"] if n["kind"] == "grease_trap"}
        assert traps and traps == {r["ref"] for r in budget["items"] if r["ref"].startswith("grease_trap.")}
        for mark, row in valves.items():
            line = lines.get(f"site_valve.{mark}")
            assert row[12] == (f"ราคาอ้างอิง {line['total_price_thb']:,.2f} บาท" if line else "อยู่ในงบเผื่อวาล์วถัง"), mark
        assert [r["quantity"] for r in budget["items"] if r["ref"] == "valves.1"] == [2]
        return f"{len(rows)} pipes, {len(parts)} parts, {len(valves)} valves"

    if case.startswith(("hip", "muji")):
        check("PIPE-LINES", every_pipe_mark_can_be_followed)
        check("SHEET-TITLES", every_sheet_can_be_named_on_screen)
        check("A-00-INDEX", index_counts_the_issued_sheets)
        check("STRUCTURAL-BASIS", structural_documents_name_one_basis)

    def receptacle_tags():
        from collections import Counter

        total = 0
        routes = metadata["E4"].get("conduit_route_sheets", [])
        covered = metadata["E4"].get("covered_wall_devices", [])
        # A tank and bowl can both cover one outlet. E4 lists it once per named piece.
        # Keep distinct device IDs and pieces so a missing note still fails the PDF check.
        covered_outlets = {
            (d["id"], d["piece"], d["label"], f"{d['level_m']:.2f}")
            for d in covered if d["label"].startswith("R-C-")
        }
        expected_notes = Counter((label, level) for _, _, label, level in covered_outlets)
        scheduled = set()
        with _pdf(files["E4"]) as pdf:
            plan_count = len(pdf) - len(routes)
            assert plan_count > 0, case
            for sheet in pdf:
                text = sheet.get_text()
                words = sheet.get_text("words")
                tags = [w for w in words if re.fullmatch(r"R[1-9]\d*", w[4])]
                counts = Counter(w[4] for w in tags)
                if sheet.number >= plan_count:
                    # Only the declared meeting sheets repeat device IDs in furniture warnings.
                    title = routes[sheet.number - plan_count]
                    assert title in text and not counts, (case, sheet.number, title, counts)
                    if title.startswith("CONDUIT MEETINGS"):
                        notes = Counter(re.findall(r"(R-C-\d+-\d+)\s+\((-?\d+\.\d{2})\)", text))
                        assert notes == expected_notes, (case, sheet.number, notes, expected_notes)
                        assert text.count("R-C-") == sum(notes.values()), (case, sheet.number)
                        assert all(label in scheduled for label, _ in notes), (case, sheet.number, notes)
                    else:
                        assert "R-C-" not in text, (case, sheet.number)
                    if title.startswith("HVAC PLAN"):
                        # The plan and the table both name each unit and fan of this floor.
                        floor, = (f for f in geometry["floors"] if title == f"HVAC PLAN L{f['floor_number']}")
                        rooms = {r["id"] for r in geometry["rooms"] if r["floor_id"] == floor["id"]}
                        layout = calculations["hvac"]["split_layout"]["units"]
                        expected = [u["mark"].replace("CU", "AC") for u in layout if u["room_id"] in rooms]
                        if floor["floor_number"] == min(f["floor_number"] for f in geometry["floors"]):
                            expected += [u["mark"] for u in layout]
                        printed = Counter(w[4] for w in words)
                        assert expected and all(printed[mark] == 2 for mark in expected), (case, title, expected, printed)
                        fans = sum(d["type"] == "ventilation_fan" and d["floor_id"] == floor["id"]
                                   for d in calculations["electrical"]["coordination_devices"])
                        assert sum(n for word, n in printed.items() if word.startswith("VF-")) == 2 * fans, (case, title)
                    if title.startswith("COMMUNICATION"):
                        data = calculations["electrical"]["communication_layout"]
                        printed = Counter(w[4] for w in words if re.fullmatch(r"(DT|AP|CAM|RK|NET)-\d+", w[4]))
                        level = {f"COMMUNICATION PLAN L{f['floor_number']}": f["id"] for f in geometry["floors"]}.get(title)
                        # A plan and its table both name a point. The riser names it once.
                        expected = {row["mark"]: 2 if level else 1 for row in [data["rack"], *data["points"]]
                                    if level in (None, row["floor_id"])}
                        if any(p["path"] for p in data["points"] if p["floor_id"] == level):
                            # Another storey names the rack where its conduits come up, and once in the notes.
                            expected[data["rack"]["mark"]] = 2
                        assert printed == expected, (case, title, printed)
                    continue
                assert "RECEPTACLE PLAN" in text, (case, sheet.number)
                if not counts:
                    assert "R-C-" not in text, (case, sheet.number)
                    continue
                labels = re.findall(r"R-C-\d+-\d+", text)
                assert len(labels) == len(counts) == text.count("R-C-"), (case, sheet.number, labels)
                scheduled.update(labels)
                assert counts == {f"R{i}": 2 for i in range(1, len(counts) + 1)}, counts
                walls = [box(*p["rect"]).buffer(.28) for p in sheet.get_drawings()
                         if p["width"] == pytest.approx(.55)
                         and p["color"] == pytest.approx((.2, .2, .2), abs=.001)]
                assert walls
                for x0, y0, x1, y1, tag, *_ in tags:
                    if x0 < sheet.rect.width * .46:
                        ink = box(x0, y0 + 1.5, x1, y1 - 1.5)
                        assert not any(ink.intersects(wall) for wall in walls), (sheet.number, tag)
                total += len(counts)
        assert total
        return f"{total} receptacle tags with matching schedule entries and wall clearance"

    check("E4-TAGS", receptacle_tags)

    def chain_is_complete():
        from app.services.electrical_review import electrical_problems

        problems, _ = electrical_problems(calculations["electrical"], None)
        if case.startswith(("muji", "hip")):
            electrical = calculations["electrical"]
            panel = electrical["service_panel_placement"]
            levels = {f["id"]: f["level_z_m"] for f in geometry["floors"]}
            devices = electrical["coordination_devices"]
            prices = {r["price_snapshot"]["quantity_evidence_id"]: float(r["quantity"]) for r in boq["items"]}
            measured = {}
            runs = electrical["branch_run_levels"]
            ordered = sorted(geometry["floors"], key=lambda f: f["level_z_m"])
            from app.services.calculators.roof_beam_boxes import roof_beam_bodies
            from app.services.electrical_clearance_review import conduit_meets

            roof_beams = roof_beam_bodies(geometry)
            assert roof_beams, case
            assert not [row for row in conduit_meets(electrical, geometry, {"pipes": [], "unchecked": [], "available": True})
                        if row.get("roof")], case
            assert set(runs) == {f["id"] for f in ordered}
            for index, floor in enumerate(ordered):
                lamp = max(d["mounting_height_m"] for d in devices if d["type"] == "light" and d["floor_id"] == floor["id"])
                room = math.inf if floor is ordered[-1] else (
                    ordered[index + 1]["level_z_m"] - floor["level_z_m"] - ordered[index + 1]["slab_thickness_m"] - .05)
                wanted = min(lamp + .1, room)
                if floor is ordered[-1] and roof_beams:
                    # Above the beams under the roof, with 24 mm to the axis and 50 mm more for the lower data conduits.
                    wanted = max(wanted, max(b["top_z_m"] for b in roof_beams) - floor["level_z_m"] + .074)
                assert runs[floor["id"]] == pytest.approx(wanted, abs=.0011), (case, floor["floor_number"])

            def xyz(device):
                return (device["x_m"], device["y_m"], levels[device["floor_id"]] + device["mounting_height_m"])

            bodies = electrical["branch_obstacles"]
            assert {r["kind"] for r in bodies["rows"]} >= {"beam", "column", "pipe"}, case
            from app.services.electrical_clearance_review import conduits_in_open_air

            assert conduits_in_open_air(electrical, geometry) == [], case
            west, south, east, north = (v / 10000 for v in bodies["area"])
            detoured = 0

            def hop(p, q):
                # Up to the run of the storey, level along X and Y, down again. Other storeys only through the riser.
                # A detour around a beam or a pipe may only add to this length.
                a, b = xyz(p), xyz(q)
                za, zb = (levels[d["floor_id"]] + runs[d["floor_id"]] for d in (p, q))
                flat = lambda u, v: abs(u[0] - v[0]) + abs(u[1] - v[1])  # noqa: E731
                level = flat(a, b) if p["floor_id"] == q["floor_id"] else (
                    flat(a, xyz(panel)) + abs(za - zb) + flat(xyz(panel), b))
                return abs(a[2] - za) + level + abs(b[2] - zb)

            beams = [[v / 10000 for v in r["box"]] for r in bodies["rows"] if r["kind"] == "beam"]

            lanes = [[v / 10000 for v in r["box"]] for r in bodies["rows"] if r["kind"] == "vehicle_lane"]
            gap = (bodies["envelope_mm"] / 2 + bodies["gap_mm"]) / 1000

            def past_lane(low, u, v):
                # The free height of the parked car can start above the soffit of the beam beside it. Then nothing
                # fits between them, and the conduit walks to the end of the lane and back on the other side.
                for k, lane in ((k, lane) for k in (0, 1) for lane in lanes):
                    across = u[1 - k]
                    if (across == v[1 - k] and lane[1 - k] < across < lane[4 - k] and low[2] - gap < lane[5] + gap
                            and any(lane[k] < end[k] < lane[k + 3] for end in (u, v))
                            and min(abs(lane[k + 3] - low[k]), abs(low[k + 3] - lane[k])) < gap):
                        return 2 * min(across - lane[1 - k], lane[4 - k] - across)
                return 0

            def dips(p, q):
                # Down and up again under every beam across the drafted line, with the gap of the obstacle record.
                a, b = xyz(p), xyz(q)
                stops = [(p, a, b)] if p["floor_id"] == q["floor_id"] else [(p, a, xyz(panel)), (q, xyz(panel), b)]
                total = 0
                for device, s, t in stops:
                    run_z = levels[device["floor_id"]] + runs[device["floor_id"]]
                    for u, v in ((s, (t[0], s[1])), ((t[0], s[1]), t)):
                        total += sum(2 * (run_z - low[2] + gap) + past_lane(low, u, v) for low in beams
                                     if low[2] - gap < run_z < low[5] and all(
                                         min(u[i], v[i]) < low[i + 3] and max(u[i], v[i]) > low[i] for i in (0, 1)))
                return total

            for circuit in electrical["circuits"]:
                key = circuit["circuit_id"]
                route = circuit["branch_route"]
                assert key == route["circuit_id"] and route["ticks_per_m"] == 10000
                members = {d["id"]: d for d in devices if d["circuit_id"] == key}
                assert members.keys() == route["terminals"].keys()
                lengths = []
                for uid, device in members.items():
                    assert [v / 10000 for v in route["terminals"][uid]] == pytest.approx(xyz(device), abs=.000051)
                    if device["type"] == "switch":
                        continue
                    switches = sorted((d for d in members.values() if uid in (d.get("controlled_device_ids") or [])),
                                      key=xyz)
                    chain = [panel, *switches, device]
                    distance = sum(hop(p, q) for p, q in zip(chain, chain[1:]))
                    extra = route["path_lengths_m"][uid] - distance
                    # The way around stairs, pipes and the lane stays below 6 m. Each beam adds only its own depth,
                    # and the walk around the parked car where that beam hangs into its free height.
                    under = sum(dips(p, q) for p, q in zip(chain, chain[1:]))
                    assert -.0005 < extra < 6 + under, (case, key, uid, extra, under)
                    detoured += extra > .0005
                    lengths.append(route["path_lengths_m"][uid])
                assert circuit["route_length_m"] == pytest.approx(max(lengths), abs=.00511)
                pipe = cable = 0
                for seg in route["segments"]:
                    length = sum(abs(b - a) for a, b in zip(seg["from"], seg["to"]))
                    pipe += length
                    cable += length * sum(seg["bundles"].values())
                assert pipe / 10000 == route["conduit_m"] and cable / 10000 == route["wire_m"]
                assert route["shared_m"] + route["individual_m"] == pytest.approx(route["conduit_m"], abs=.0001)
                own = [xyz(d) for d in (*members.values(), panel)]
                for seg in (s for s in route["segments"] if s["from"][2] == s["to"][2]):
                    z = seg["from"][2] / 10000
                    above = min((levels[f] + runs[f] for f in runs if levels[f] + runs[f] > z - .0002), default=None)
                    assert above is not None and z > ordered[0]["level_z_m"] - .0002, (case, key, seg)
                    for x, y in (seg["from"][:2], seg["to"][:2]):
                        inside = west <= x / 10000 <= east and south <= y / 10000 <= north
                        outdoor = any(not (west <= d[0] <= east and south <= d[1] <= north) for d in own)
                        assert inside or outdoor, (case, key, seg)
                upstairs = {d["floor_id"] for d in members.values()} - {panel["floor_id"]}
                assert bool(route["riser"]) is bool(upstairs), (case, key)
                assert prices[f"boq.electrical.conduit.{key}"] == round(pipe / 10000 * 1.1, 2)
                assert prices[f"boq.electrical.cable.{key}"] == round(cable / 10000 * 1.1, 2)
                if circuit.get("stair_lighting_group"):
                    assert len({d["floor_id"] for d in members.values()}) == 2
                    assert route["peak_conductors"] >= 4

                    controls = [d for d in members.values() if d["type"] == "switch"]
                    assert len(controls) == 2
                    for location in circuit["stair_lighting_group"]["floor_locations"]:
                        control, = [d for d in controls if d["floor_id"] == location["floor_id"]]
                        assert control["host_wall_id"], (case, control["label"], "missing landing wall")
                        wall, = [w for w in geometry["walls"] if w["id"] == control["host_wall_id"]]
                        assert wall["floor_id"] == control["floor_id"]
                        axis = LineString([(wall[k + "_x_m"], wall[k + "_y_m"]) for k in ("start", "end")])
                        point = Point(control["x_m"], control["y_m"])
                        assert Polygon(location["landing_vertices_m"]).contains(point)
                        assert axis.distance(point) == pytest.approx(wall["thickness_m"] / 2 + .01, abs=.0001)
                        pin = axis.interpolate(axis.project(point))
                        normal = control["inward_normal_xy"]
                        assert (point.x - pin.x, point.y - pin.y) == pytest.approx(
                            [n * axis.distance(point) for n in normal], abs=.0001
                        )
                        for door in geometry["openings"]:
                            if door.get("wall_segment_id") == wall["id"]:
                                start = door["position_along_wall_m"]
                                assert not start - .06 < axis.project(point) < start + door["width_m"] + .06
                measured[key] = {k: route[k] for k in ("longest_m", "conduit_m", "wire_m", "peak_conductors")}
            assert len(measured) == len(electrical["circuits"]) == (23 if case.startswith("hip") else 13)
            assert electrical["branch_route_version"] == 2
            from openpyxl import load_workbook

            with _pdf(files["E4"]) as sheets:
                texts = [page.get_text() for page in sheets]
            plans = [text for text in texts if re.search(r"CONDUIT L\d", text)]
            summary, = [text for text in texts if "RISER AND CONDUIT LENGTHS" in text]
            assert len(plans) == 2 * len(ordered), (case, len(plans))
            from tests.helpers.coordination_readback import check_axes
            from tests.helpers.electrical_quantity_readback import check_circuit_documents

            book = load_workbook(io.BytesIO(files["BOQ-ELEC"]))
            route_sheet = book["แนวท่อไฟรอตรวจ"]
            legs = [r for r in route_sheet.iter_rows(values_only=True) if r[12] in ("ร่วม", "เดี่ยว")]
            with _pdf(files["SLD"]) as sld:
                check_circuit_documents(electrical["circuits"], legs, prices, boq["items"], summary,
                                        book, load_workbook(io.BytesIO(files["LOAD-SCHEDULE"])), sld)

            check_axes(files["BIM-MODEL"].decode("utf8"), viewer, electrical,
                       calculations["sanitary"]["route_measurements"]["site_works"], legs)
            from tests.helpers.wall_device_readback import pipes_over_wall_devices, pipes_over_windows

            blocked = pipes_over_wall_devices(viewer["layers"], {s["id"]: s["elevation_m"] for s in viewer["storeys"]})
            assert blocked == [] and "pipes_before_devices" not in calculations["sanitary"]["route_measurements"], (case, blocked)
            blocked = pipes_over_windows(viewer["layers"], scene["openings"])
            assert blocked == [], (case, blocked)
            labels = {d["id"]: d["label"] for d in devices}
            for circuit in electrical["circuits"]:
                key, route = circuit["circuit_id"], circuit["branch_route"]
                own = [r for r in legs if r[0] == key]
                assert sum(r[6] for r in own) == pytest.approx(route["conduit_m"], abs=.001)
                reached = " ".join(f"{r[2]} {r[3]}" for r in own)
                assert all(labels[uid] in reached for uid in route["terminals"]), (case, key)
                assert any(key in text for text in plans) and key in summary, (case, key)
                assert f"{route['conduit_m']:.2f}" in summary and f"{route['wire_m']:.2f}" in summary, (case, key)
            assert ("ER-1" in summary) is (len(ordered) > 1)
            assert any("CONDUIT MEETINGS" in text for text in texts), case
            listed = {(r[0], r[3]): r[7] for r in route_sheet.iter_rows(values_only=True)
                      if r[8] in ("ราบ", "ตั้ง", "ราบและตั้ง")}
            leg_ids = {f"{r[0]}:{r[1]}" for r in legs}
            assert all(key[0] in leg_ids for key in listed), case
            assert not listed, (case, "a conduit still meets a beam or a pipe", listed)
            # Read the final ceilings again and look for level conduit under them. The envelope is 32 mm.
            snap = run["input_snapshot"]
            boards = {row["finish_id"]: row["catalog_source"]["board_thickness_mm"]
                      for row in snap["preliminary_ceiling_parameter_register"]}
            zones = []
            for finish in snap["architecture"]["ceiling_finishes"]:
                floor_mm = levels[finish["floor_id"]] * 1000
                room = Polygon([(v["x_m"] * 1000, v["y_m"] * 1000) for v in sorted(
                    (v for v in geometry["boundaries"] if v["room_id"] == finish["room_id"]), key=lambda v: v["vertex_order"])])
                for strip in finish.get("beam_drops") or []:
                    shape = Polygon(strip["polygon_mm"])
                    room = room.difference(shape)
                    zones.append((shape, floor_mm, floor_mm + strip["height_above_floor_mm"] + boards[finish["finish_id"]]))
                zones.append((room, floor_mm, floor_mm + finish["height_above_floor_mm"] + boards[finish["finish_id"]]))
            under = set()
            for circuit in electrical["circuits"]:
                key, route = circuit["circuit_id"], circuit["branch_route"]
                for seg in (s for s in route["segments"] if s["from"][2] == s["to"][2]):
                    a, b = ([v / 10 for v in seg[k]] for k in ("from", "to"))
                    body = box(min(a[0], b[0]) - 15.5, min(a[1], b[1]) - 15.5, max(a[0], b[0]) + 15.5, max(a[1], b[1]) + 15.5)
                    if any(low < a[2] < top + 15.5 and shape.intersection(body).area > 1 for shape, low, top in zones):
                        # Only a short step beside a pipe, over or at a device of the same circuit, may stay in a room.
                        ends = [[v / 10 for v in spot] for spot in route["terminals"].values()]
                        assert abs(a[0] - b[0]) + abs(a[1] - b[1]) < 100, (case, key, "conduit below the ceiling", a, b)
                        assert any(abs(p[0] - e[0]) + abs(p[1] - e[1]) < .2 for p in (a, b) for e in ends), (case, key, a, b)
                        under.add((key, round((a[0] + b[0]) / 2000, 3), round((a[1] + b[1]) / 2000, 3), round(a[2] / 1000, 3)))
            waiting = {(r[1], round(r[4], 3), round(r[5], 3), round(r[6], 3))
                       for r in route_sheet.iter_rows(values_only=True) if r[8] == "รอประสานงาน"}
            assert waiting == under, (case, "ceiling list differs from the routes", waiting ^ under)
            clean = [text for text in texts if "CONDUIT MEETINGS" in text and "ไม่พบแนวท่อแตะตัวคานคอนกรีต" in text]
            assert len(clean) == 1 and "ยังไม่ได้เทียบท่อน้ำ" not in clean[0], case
            assert detoured or not case.startswith("hip"), (case, "the beams of this house need a detour")
            hidden = [r for r in metadata["E4"]["covered_wall_devices"] if r["type"] == "switch"]
            assert not hidden, (case, hidden)
            sinks = {r["room_id"] for r in run["input_snapshot"]["sanitary_layout"]["fixtures"] if r.get("counters_m")}
            above = [d for d in devices if d["type"] == "receptacle" and d["room_id"] in sinks
                     and d["mounting_height_m"] == pytest.approx(1.1)]
            assert above, (case, "no outlet above the kitchen counter")
            with _pdf(files["SLD"]) as sheets:
                checks = " ".join(" ".join(p.get_text().split()) for p in sheets
                                  if "SLD Installation / Supply Check" in p.get_text())
                assert metadata["SLD"]["sheet_count"] == len(sheets)
            assert all(key in checks for key in measured), case
            worst = max(electrical["circuits"], key=lambda c: c["voltage_drop_pct"])
            assert f"{worst['circuit_id']} {worst['voltage_drop_pct']:.3f}%" in checks, (case, worst["circuit_id"])
            over = [c["circuit_id"] for c in electrical["circuits"] if c["voltage_drop_pct"] > c["voltage_drop_limit_pct"]]
            assert not over, (case, over)
            count = len(electrical["circuits"])
            assert f"มีค่า {count} จาก {count} วงจร ไม่พบวงจรที่เกินเกณฑ์" in checks, case
            for heater in (c for c in electrical["circuits"] if c["type"] == "water_heater"):
                assert f"{heater['circuit_id']} {heater['load_va']:g} VA {heater['current_a']:.2f} A" in checks, case
            with _pdf(files["A-12"]) as views:
                xray, = [text for view in views if "A-12/5" in (text := " ".join(view.get_text().split()))]
                whole = " ".join(" ".join(view.get_text().split()) for view in views)
            # Each cut names the pipes that pass through it.
            for cut in metadata["A-12"]["section_views"]:
                axis, value = cut["place"].split()[:2]
                index = 0 if axis == "X" else 1
                listed = {text.split()[0] for text in cut["pipes"]}
                along = [fixture[("y_m", "x_m")[index]] for fixture in viewer["layers"]["fixtures"]]
                for pipe in [*viewer["layers"]["xyz"], *viewer["layers"].get("site_routes", [])]:
                    low, high = min(p[index] for p in pipe["points"]), max(p[index] for p in pipe["points"])
                    if not low - .002 < float(value) < high + .002:
                        assert pipe["id"] not in listed, (case, cut["section_id"], pipe["id"])
                    elif (low + .002 < float(value) < high - .002
                          and all(min(along) <= p[1 - index] <= max(along) for p in pipe["points"])):
                        # The cut may stop before a pipe outside the house, never before one among the fixtures.
                        assert pipe["id"] in listed, (case, cut["section_id"], pipe["id"])
                assert all(text.split()[0] in whole for text in cut["pipes"]), (case, cut["section_id"])
            assert f"วงจรที่แสดงแนวท่อ {len(electrical['circuits'])}" in xray, case
            power = {row["id"]: row for row in viewer["layers"]["power"]}
            ifc = files["BIM-MODEL"].decode("utf8")
            for d in devices:
                if d["type"] not in {"pump", "air_conditioner", "water_heater", "ventilation_fan"}:
                    continue
                ref = d["mounting_height_source"]
                assert ref["run_id"] == run_id and ref["model"] == d["equipment_model"]
                assert ref["floor_id"] == d["floor_id"] and ref["room_id"] == d["room_id"]
                assert ref["status"] == "PROVISIONAL" and ref["installation_verified"] is False
                assert power[d["id"]]["z_m"] == pytest.approx(xyz(d)[2])
                assert f"IFCTEXT('{ref['model']}')" in ifc
            hvac = calculations["hvac"]
            # Every bathroom and kitchen that needs a fan has it on an outside wall, with enough airflow.
            fans = [d for d in devices if d["type"] == "ventilation_fan"]
            outside = {w["id"] for w in geometry["walls"] if w["is_exterior"]}
            assert fans and Counter(d["room_id"] for d in fans) == {
                r["room_id"]: r["fan_count"] for r in hvac["exhaust_fans"]}, case
            assert all(d["host_wall_id"] in outside for d in fans), (case, fans)
            for room in hvac["ventilation"]["rooms"]:
                if room["room_type"] in {"bathroom", "kitchen"} and room["status"] != "NATURAL":
                    given, = (r for r in hvac["exhaust_fans"] if r["room_id"] == room["room_id"])
                    # The fans are sized before the circuits. The finished ceiling must still be the same.
                    assert given["ceiling_height_mm"] == room["height_mm"], (case, room["room_code"])
                    assert given["provided_m3h"] >= (room["min_flow_m3_h"] or room["if_mechanical_m3_h"]), case
            # One outdoor unit for each selected indoor unit, drawn and billed from the same layout.
            layout, layers = hvac["split_layout"], viewer["layers"]
            placed = {u["mark"]: u for u in layout["units"] if u["status"] == "derived_preliminary"}
            assert {u["room_id"] for u in layout["units"]} == {
                r["room_id"] for r in hvac["ac_rooms"] if r.get("reference_equipment")}, case
            assert len(placed) == len(layout["units"]), (case, [u.get("reason") for u in layout["units"]])
            # The pipes pass under the beams and beside the columns of this Run.
            assert not [(mark, u["structure_meets"]) for mark, u in placed.items() if u["structure_meets"]], case
            # Each shower heater hangs on the wall of the tap that it feeds.
            hosts = {w["id"]: LineString([(w["start_x_m"], w["start_y_m"]), (w["end_x_m"], w["end_y_m"])])
                     for w in geometry["walls"]}
            taps = {f["room_id"]: f["ports_m"]["supply"] for f in run["input_snapshot"]["sanitary_layout"]["fixtures"]
                    if f["kind"] == "shower"}
            for d in (d for d in devices if d["type"] == "water_heater"):
                tap = taps[d["room_id"]]
                assert d["host_wall_id"] and hosts[d["host_wall_id"]].distance(Point(tap)) < .13, (case, d["label"], tap)
                assert math.dist((d["x_m"], d["y_m"]), tap) <= 1.5, (case, d["label"], tap)
            # The pipe from the storage tank to the pump stays outside the walls.
            works = calculations["sanitary"]["route_measurements"]["site_works"]
            suction, = (r["points"] for r in works["pipes"] if r["id"] == "SW-03")
            ground = min(geometry["floors"], key=lambda f: f["floor_number"])
            assert not [w["id"] for w in geometry["walls"] if w["floor_id"] == ground["id"]
                        and hosts[w["id"]].distance(LineString([p[:2] for p in suction])) < w["thickness_m"] / 2 + .02], case
            # An outdoor unit stands on open ground: not in a room, and not on the stairs, which are no room.
            corners: dict[str, list[tuple[float, float]]] = {}
            for v in sorted(geometry["boundaries"], key=lambda v: v["vertex_order"]):
                corners.setdefault(v["room_id"], []).append((v["x_m"], v["y_m"]))
            indoor = [Polygon(points) for points in corners.values()] + [
                box(s["x_m"], s["y_m"], s["x_m"] + s["width_m"], s["y_m"] + s["length_m"])
                for s in (geometry.get("ancillary_geometry") or {}).get("stair_shafts") or []]
            for mark, u in placed.items():
                assert not any(Polygon(u["footprint"]).intersects(shape) for shape in indoor), (case, mark, u["x_m"], u["y_m"])
            assert {u["id"]: (u["x_m"], u["y_m"], u["model"]) for u in layers["cooling_units"]} == {
                mark: (u["x_m"], u["y_m"], u["model"]) for mark, u in placed.items()}, case
            assert {r["id"]: r["length_m"] for r in layers["cooling_routes"]} == {
                f"{mark}:{code}": u[system]["length_m"] for mark, u in placed.items()
                for system, code in (("refrigerant", "RF"), ("condensate", "CD"))}, case
            billed = {r["ref"]: r["quantity"] for r in run["input_snapshot"]["boq_budget"]["items"]
                      if r["ref"].startswith("cooling.")}
            assert billed == {f"cooling.base.{u['id']}": 1 for u in placed.values()} | {
                f"cooling.pipe.{u['id']}": pytest.approx(u["refrigerant"]["length_m"] - 4)
                for u in placed.values() if u["refrigerant"]["length_m"] > 4}, case
            # Internet, television, WiFi and camera points: one layout in the drawing, the model and the budget.
            data = electrical["communication_layout"]
            points, totals = data["points"], data["quantities"]
            assert data["run_id"] == run_id and "missing" not in data and data["gaps"] == [], (case, data["gaps"])
            assert {p["floor_id"] for p in points if p["kind"] == "wifi"} == {f["id"] for f in geometry["floors"]}, case
            assert {p["room_id"] for p in points if p["kind"] == "data_tv"} == {
                r["id"] for r in geometry["rooms"] if r["room_type"] in {"living_room", "bedroom", "master_bedroom"}}, case
            assert totals["points"]["cctv"] >= 1, case
            assert Counter(p["kind"] for p in points) == Counter(totals["points"]), case
            assert {p["id"]: (p["x_m"], p["y_m"]) for p in layers["communication_points"]} == {
                p["mark"]: (p["x_m"], p["y_m"]) for p in [data["rack"], *points]}, case
            # The web refuses the whole plan and model when two parts share one code.
            codes = Counter(row["id"] for key in (
                "site_nodes", "site_routes", "conduits", "cooling_units", "cooling_routes",
                "communication_points", "communication_routes") for row in layers.get(key) or [])
            assert not [code for code, count in codes.items() if count > 1], case
            entry, = (p for p in points if p["kind"] == "entry")
            assert {r["id"]: r["length_m"] for r in layers["communication_routes"]} == {
                f"{p['mark']}:CD": p["length_m"] for p in points} | {
                f"{entry['mark']}:DROP": entry["drop"]["length_m"]}, case
            # The conduits keep clear of the bodies that the power conduits of this Run keep clear of.
            assert not [(p["mark"], p["crosses"]) for p in points if p["crosses"]], case
            from app.services.calculators.conduit_detour import KEEP_OFF, bodies_crossed, conduit_rows

            # And clear of the power conduits: the full envelope of both and the gap between them, wherever they pass.
            power, near = conduit_rows(electrical["circuits"]), KEEP_OFF - 1
            grown = [{**r, "box": [*(v - near for v in r["box"][:3]), *(v + near for v in r["box"][3:])]} for r in power]
            assert power and not [(p["mark"], hit) for p in points if (hit := bodies_crossed(p["path"], {"rows": grown}))], case
            lot = Polygon([(v["x_m"], v["y_m"]) for v in sorted(
                geometry["ancillary_geometry"]["site_boundary_vertices"], key=lambda v: v["vertex_order"])])
            road, wall = entry["drop"]["path"]
            assert lot.exterior.distance(Point(road[:2])) < .001 and lot.covers(Point(wall[:2])), case
            surge = electrical["surge_protection"]
            assert surge["breaker"]["poles"] == (3 if electrical["phase_count"] == 3 else 2) and surge["place"], case
            assert surge["place"]["last_module"] - surge["place"]["first_module"] + 1 == surge["total_modules"], case
            assert {r["ref"]: r["quantity"] for r in run["input_snapshot"]["boq_budget"]["items"]
                    if r["ref"].startswith("surge.")} == {"surge.spd": 1, "surge.breaker": 1}, case
            stated, = [r for r in load_workbook(io.BytesIO(files["LOAD-SCHEDULE"]))["COMPLIANCE"].iter_rows(values_only=True)
                       if r[0] == "อุปกรณ์กันไฟกระชาก (SPD)"]
            assert stated[2] == surge["total_modules"] and surge["name"] in stated[4], (case, stated)
            assert stated[3] == "แถว {row} โมดูล {first_module} ถึง {last_module}".format(**surge["place"]), (case, stated)
            with _pdf(files["SLD"]) as sld:
                diagram = " ".join(sld[0].get_text().split())
            assert diagram.count(f"SPD {surge['name']}") == diagram.count(f"CB SPD {surge['breaker']['name']}") == 1, case
            wired = [d for d in devices if d["type"] not in {"light"}]
            for p in points:
                if p["kind"] == "data_tv":
                    assert Polygon(corners[p["room_id"]]).covers(Point(p["x_m"], p["y_m"])), (case, p["mark"])
                    assert all(math.dist((p["x_m"], p["y_m"]), (d["x_m"], d["y_m"])) >= .249
                               for d in wired if d["room_id"] == p["room_id"]), (case, p["mark"])
                elif p["kind"] == "cctv" and p["watches"] == "door":
                    assert not any(shape.buffer(-.02).covers(Point(p["x_m"], p["y_m"])) for shape in [
                        Polygon(corners[p["room_id"]])]), (case, p["mark"])
            communication_costs = [r for r in run["input_snapshot"]["boq_budget"]["items"]
                                   if r["ref"].startswith("communication.")]
            billed = {r["ref"]: r["quantity"] for r in communication_costs}
            assert len(billed) == len(communication_costs), case
            cat6_points = [p for p in points if p["kind"] != "entry"]
            assert entry["cables"] == 0 and len(cat6_points) >= 3, case
            over = sum(max(0, p["length_m"] - 20) for p in cat6_points)
            assert billed == {"communication.rack": 1, "communication.outlet": totals["points"]["data_tv"],
                              "communication.cable": totals["cable_with_spare_m"],
                              "communication.conduit": totals["conduit_m"], "communication.work": len(cat6_points),
                              **({"communication.work_extra": pytest.approx(over)} if over > 1e-9 else {})}, case
            for charge in communication_costs:
                if charge["ref"] in {"communication.work", "communication.work_extra"}:
                    assert charge["material_thb"] == 0 and charge["labor_thb"] > 0, case
            assert hvac["outdoor_unit_weight_kg"] == sum(u["mass_kg"] for u in hvac["outdoor_units"])
            for room in hvac["ac_rooms"]:
                unit = room["reference_equipment"]
                circuit, = [c for c in electrical["circuits"] if c["type"] == "air_conditioner"
                            and room["room_id"] in c["room_ids"]]
                assert unit["input_w"] == circuit["power_w"] == room["circuit_load"]["power_w"]
                assert room["btu"]["envelope"]["finish_id"]
            if directory:
                (directory / f"branches-{case}.json").write_text(json.dumps(measured), encoding="utf8")
            report = calculations["electrical"]["lighting_review"]
            assert report["run_id"] == run_id
            distribution = report["distribution_by_circuit"]
            assert set(distribution) == {c["circuit_id"] for c in calculations["electrical"]["circuits"]
                                         if c["load_type"] == "lighting"}
            kinds = {key: row["distribution"].lower() for row in report["zones"] for key in row["device_ids"]}
            assert Counter((cid, mode, key) for cid, groups in distribution.items()
                           for mode, keys in groups.items() for key in keys) == Counter(
                (d["circuit_id"], kinds[d["id"]], d["id"])
                for d in calculations["electrical"]["coordination_devices"]
                if d["type"] == "light" and d["mounting"] != "wall")
            for zone in report["zones"]:
                expected = "IES" if zone["reference_code"] == "929003251632" else "BEAM_APPROXIMATION"
                assert zone["distribution"] == expected
                for trial in zone["trials"]:
                    if trial["code"] == "911401735842":
                        rotations = trial["orientation_trials"]
                        assert [r["rotation_deg"] for r in rotations] == [0, 90]
                        lower = min(rotations, key=lambda r: r["mean_lux"])
                        assert all(trial[k] == lower[k] for k in ("mean_lux", "minimum_sample_lux"))
            by_zone = [key for zone in report["zones"] for key in zone["device_ids"]]
            assert Counter(by_zone) == Counter(
                d["id"] for d in scene["electrical_devices"] if d["type"] == "light" and d["mounting"] != "wall")
            assert {r["zone_id"] for r in report["zones"] if r["mean_lux"] < r["target_lux"]} == set(
                report["below_target"])
            assert all(r["mean_lux"] >= r["minimum_sample_lux"] > 0 for r in report["zones"])
            with _pdf(files["E3"]) as rcp:
                controls = [d for d in calculations["electrical"]["coordination_devices"] if d["type"] == "switch"]
                lit = Counter(t for d in controls for t in d["controlled_device_ids"])
                lamps = {d["id"] for d in calculations["electrical"]["coordination_devices"] if d["type"] == "light"}
                assert set(lit) == lamps, case
                plans = [" ".join(page.get_text().split()) for page in rcp if "LIGHTING FIXTURE & SWITCH" in page.get_text()]
                assert len(plans) == len(geometry["floors"]) and not any("NO SWITCH" in text for text in plans)
                assert all("not a conduit route (conduit: E-04)" in text for text in plans)
                floors_by_id = {f["id"]: f["floor_number"] for f in geometry["floors"]}
                for switch in controls:
                    row = plans[floors_by_id[switch["floor_id"]] - 1].split(f"{switch['label']} ", 1)[1]
                    named = re.match(r"[^>]*> ((?:L\d+ (?!L-|SW-))*)", row)
                    here = [t for t in switch["controlled_device_ids"] if next(
                        d for d in calculations["electrical"]["coordination_devices"] if d["id"] == t
                    )["floor_id"] == switch["floor_id"]]
                    assert named and len(named[1].split()) == len(here), (case, switch["label"], row[:60])
                    assert ("2-WAY" in named[0]) is any(lit[t] > 1 for t in switch["controlled_device_ids"])
                schedule = " ".join(" ".join(page.get_text() for page in _register_pages(rcp)).split())
                assert "Direct floor light" in schedule and "IES DN065C" in schedule
                assert "100x120 deg" in schedule and "lower 0/90 deg mean" in schedule
                assert f"Below target {len(report['below_target'])}" in schedule
                numbers = {f["id"]: f["floor_number"] for f in geometry["floors"]}
                for row in report["zones"]:
                    assert row["floor_number"] == numbers[row["floor_id"]]
                    if row["room_type"] == "stair_landing":
                        assert f"{row['floor_number']} {row['zone_id']} " in schedule
                    assert f"{row['mean_lux']:.1f}" in schedule and f"{row['target_lux']:.1f}" in schedule
            if directory:
                (directory / f"illuminance-{case}.json").write_text(json.dumps(report), encoding="utf8")
        if case.startswith("muji"):
            boards = {c["id"]: c for c in scene["ceilings"]}
            placed = {d["id"]: d for d in viewer["layers"]["lighting"]}
            finishes = {f["room_id"]: f for f in run["input_snapshot"]["architecture"]["ceiling_finishes"]}
            lights = [d for d in calculations["electrical"]["coordination_devices"]
                      if d["type"] == "light" and d["mounting"] != "wall"]
            assert len(lights) == 15 and {d["room_id"] for d in lights} == finishes.keys()
            for light in lights:
                finish = finishes[light["room_id"]]
                source = light["mounting_height_source"]
                assert source["category"] == "ceilings" and source["finish_id"] == finish["finish_id"]
                board = boards[source["element_id"]]
                assert board["room_id"] == light["room_id"] and board["floor_id"] == light["floor_id"]
                assert board.get("finish_id", board["id"]) == finish["finish_id"]
                assert light["mounting_height_m"] * 1000 == pytest.approx(finish["height_above_floor_mm"])
                assert placed[light["id"]]["z_m"] == pytest.approx(board["z_top_m"] - board["thickness_m"])
        if case.startswith("hip"):
            panel = calculations["electrical"]["service_panel_placement"]
            screen = panel["placement_review"]
            assert panel["mounting_height_m"] == screen["mounting_center_above_floor_m"] > 0
            if "door_swing" in screen["obstacles"]:
                assert screen["status"] == "review_obstruction" and not screen["installation_verified"]
                assert set(screen["door_swing_zones"]) and set(screen["door_swing_zones"]) <= {"cabinet", "working_space"}
                with _pdf(files["E4"]) as drawings, _pdf(files["OWNER-SUMMARY"]) as owner:
                    sheet = drawings[panel["floor_number"] - 1]
                    number = panel["panel_id"]
                    mark = f"{number} / DOOR SWING"
                    assert mark in sheet.get_text() and mark in owner[0].get_text()
                    assert any(w[4] == number and w[0] < sheet.rect.width * .46 for w in sheet.get_text("words"))
                    assert sum(mark in page.get_text() for page in drawings) == 1
                    scale_match = re.search(r"SCALE\s+1:(\d+)", sheet.get_text())
                    assert scale_match
                    scale = int(scale_match[1])
                    for key, colour in (("working_xy_m", (1., .89, .69)), ("cabinet_xy_m", (.69, .24, .08))):
                        shape, = [x["rect"] for x in sheet.get_drawings()
                                  if x.get("fill") == pytest.approx(colour, abs=.001)]
                        x0, y0, x1, y1 = Polygon(screen[key]).bounds
                        assert (shape.width, shape.height) == pytest.approx(
                            [(x1 - x0) * 1000 / scale * 72 / 25.4, (y1 - y0) * 1000 / scale * 72 / 25.4],
                            abs=.02,
                        )
                    assert any(cmd[0] == "c" for p in sheet.get_drawings()
                               if p.get("color") == pytest.approx((.75, .19, .10), abs=.001)
                               for cmd in p["items"]), "Missing swing trace next to the panel"
            devices = calculations["electrical"]["coordination_devices"]
            lights = [d for d in devices if d["type"] == "light" and d["mounting"] != "wall"]
            assert len(lights) == 37
            placed = {d["id"]: d for d in viewer["layers"]["lighting"]}
            floors = {str(f["id"]): f["elevation_m"] for f in scene["storeys"]}
            stair = [d for d in lights if d["circuit_id"] == "C-13"]
            assert len(stair) == 2 and {d["floor_id"] for d in stair} == set(floors)
            terrace = {str(r["id"]) for r in geometry["rooms"] if r.get("room_type") == "terrace"}
            outdoor = [d for d in lights if d.get("room_id") in terrace]
            assert len(outdoor) == 6 and len({(d["x_m"], d["y_m"]) for d in outdoor}) == 6
            finishes = {f["room_id"]: f for f in run["input_snapshot"]["architecture"]["ceiling_finishes"]}
            assert len(finishes) == 17 and set(finishes) <= {d.get("room_id") for d in lights}
            for light in lights:
                assert light.get("mounting_height_source"), (light["label"], light["room_id"], light["x_m"], light["y_m"])
                source = light["mounting_height_source"]
                if finish := finishes.get(light.get("room_id")):
                    assert source["category"] == "ceilings"
                    assert source["finish_id"] == finish["finish_id"]
                    board, = [c for c in scene["ceilings"] if c["id"] == source["element_id"]]
                    assert board.get("finish_id", board["id"]) == finish["finish_id"]
                    assert (board["floor_id"], board["room_id"]) == (light["floor_id"], light["room_id"])
                    point = Point(light["x_m"] * 1000, light["y_m"] * 1000)
                    drops = [d for d in finish.get("beam_drops", []) if Polygon(d["polygon_mm"]).covers(point)]
                    if drops:
                        drop = min(drops, key=lambda d: d["height_above_floor_mm"])
                        assert source["beam_id"] == drop["beam_id"] and board["id"] == drop["drop_id"]
                    else:
                        assert board.get("part", "main") == "main"
                    expected = min([finish["height_above_floor_mm"], *(d["height_above_floor_mm"] for d in drops)])
                    assert light["mounting_height_m"] == pytest.approx(expected / 1000)
                if light in outdoor:
                    assert source["xy_basis"] == "hip_terrace_under_eaves/1"
                assert source["floor_id"] == light["floor_id"] and source["element_id"]
                level = floors[light["floor_id"]] + light["mounting_height_m"]
                assert 0 < light["mounting_height_m"] and level <= source["underside_z_m"] + .00001
                assert placed[light["id"]]["z_m"] == pytest.approx(level)
            if directory:
                (directory / f"heights-{case}.json").write_text(json.dumps({
                    "run": run_id, "panel": calculations["electrical"]["service_panel_placement"],
                    "lights": lights,
                }, ensure_ascii=False), encoding="utf8")
        assert not problems, problems
        return f"{len(calculations['electrical']['circuits'])} circuits reach a device, the panel and the main breaker"

    check("CIRCUIT-CHAIN", chain_is_complete)

    def loads_belong_to_this_plan():
        from app.services.structure_review import load_problems

        problems = load_problems(calculations["civil"], geometry)
        assert not problems, problems
        civil = calculations["civil"]["civil_v2"]
        distribution = civil["framing"]["roof_distribution"]
        assert distribution["method"] == "member_to_carrier_to_support"
        assert distribution["member_reactions"] == civil["load_path_scope"]["roof_member_reactions"] == "VERIFIED_PRELIMINARY"
        bearings = distribution["supports"]
        assert bearings and all(b["source_carrier_ids"] and b["column_id"] and b["stack_id"] for b in bearings)
        return (f"{len(geometry['rooms'])} room loads calculated for this plan, "
                f"{len(bearings)} roof bearings through {len(distribution['stack_ids'])} column stacks, "
                f"{len(civil['foundations'])} foundations")

    check("ROOM-LOADS", loads_belong_to_this_plan)
    if case.startswith(("hip", "muji")):
        from tests.helpers.column_readback import check_column_chain

        check("COLUMN-CHAIN", lambda: check_column_chain(
            files, viewer, geometry, calculations["civil"]["civil_v2"], run_id, case, directory))

    def foundation_pressures():
        v2 = calculations["civil"]["civil_v2"]
        soil = v2["profile"]["soil"]
        qa = soil["allowable_bearing_kpa"]
        if case.startswith(("hip", "muji")):
            # These Briefs name no province and have no soil report. The price book must not matter.
            assert run["input_snapshot"]["draft_soil_basis"]["region_code"] == "central_bkk"
            assert qa == 50 and soil["basis"] == "gross"
            assert soil["source_status"] == "profile_assumed" and soil["soil_test_required"] is True
            with _pdf(files["OWNER-SUMMARY"]) as summary:
                stated = " ".join(" ".join(p.get_text().split()) for p in summary)
            assert f"{qa:g} kPa" in stated and "profile_assumed" in stated
        foundations = [pad for pad in v2["foundations"] if pad.get("bearing")]
        if not foundations:
            return "No spread footing pressure rows"
        for pad in foundations:
            check_bearing_from_reactions(v2, pad)
        for code in ("C4", "STR-CALC"):
            with _pdf(files[code]) as doc:
                pages = [page.get_text("words") for page in doc if "P_svc (kN)" in " ".join(page.get_text().split())]
                assert pages, code
                for pad in foundations:
                    bearing = pad["bearing"]
                    assert bearing["allowable_kpa"] == qa and bearing["source_status"] == soil["source_status"]
                    demand = f"{bearing['q_max_unrounded_kpa']:.2f}/{qa:g}"
                    printed = [{cell[4] for cell in words if abs(cell[1] - anchor[1]) < 3.0}
                               for words in pages for anchor in words if anchor[4] == pad["footing_code"]]
                    required = {demand, f"{pad['service_p_kn']:.3f}", f"{pad['factored_pu_kn']:.3f}"}
                    assert any(required.issubset(row) for row in printed), (
                        code, pad["footing_code"], demand, printed)
        return f"{len(foundations)} footing pressures at {qa:g} kPa / {soil['source_status']}"

    check("FOUNDATION-PRESSURE", foundation_pressures)

    def pile_foundations_fit():
        """These houses stand on the draft soil of Bangkok, so every support is a pile cap that carries its load."""
        from app.services.calculators.structural_document import foundation_failures

        v2 = calculations["civil"]["civil_v2"]
        caps = v2["foundations"]
        assert caps and {row["foundation_type"] for row in caps} == {"pile_cap"}
        assert foundation_failures(v2) == {}
        assert all(row["passed"] and max(row["pile_reactions_service_kn"]) <= row["pile_safe_load_kn"] for row in caps)
        most = max(caps, key=lambda row: row["pile_utilization"])
        return (f"{sum(row['pile_count'] for row in caps)} piles, highest use {most['pile_utilization']:.3f} "
                f"at {most['footing_code']}")

    if case.startswith(("hip", "muji")):
        check("PILE-FOUNDATION", pile_foundations_fit)

    def framing_sheets_match():
        from app.services.calculators.civil_v2.framing_register import column_lines, floor_framing
        from tests.helpers.column_readback import check_c4_plan_columns

        v2, ancillary = calculations["civil"]["civil_v2"], geometry["ancillary_geometry"]
        lines, floors = column_lines(geometry, v2), floor_framing(geometry, v2)
        pages = {}
        with _pdf(files["C4"]) as doc:
            plan_columns = check_c4_plan_columns(doc[0], ancillary)
            for page in doc:
                text = " ".join(page.get_text().split())
                sheet = re.search(r"\b([CS]-[A-Z0-9-]+) \(\d+/\d+\)", text)
                assert sheet and sheet[1] not in pages, text[:200]
                pages[sheet[1]] = text
        table = " ".join(text for name, text in pages.items() if name.startswith("S-14-T")).split()
        assert not [line["grid"] for line in lines if line["level_gaps_m"]]
        for column in ancillary["columns_v2"]:
            assert table.count(column["column_label"]) >= 1, column["column_label"]
        for floor in floors:
            plan, checks = pages[f"S-07-F{floor['number']}"], " ".join(
                text for name, text in pages.items() if name.startswith(f"S-07-F{floor['number']}-T"))
            assert all(beam["code"] in plan for beam in floor["beams"])
            assert all(panel["code"] in checks for panel in floor["panels"])
            assert f"{floor['beam_concrete_m3']:.3f}" in checks and f"{floor['slab_concrete_m3']:.3f}" in checks
            if floor["undesigned_m2"] > 0:
                assert f"{floor['undesigned_m2']:.2f}" in plan
        issued = v2["rebar_takeoff"]["summary"]["concrete_by_category_m3"]
        drawn = sum(floor[f"{kind}_concrete_m3"] for floor in floors for kind in ("beam", "slab"))
        assert abs(drawn - sum(value for key, value in issued.items() 
                               if key in {"grade_beam", "floor_beam", "suspended_slab", "slab_on_ground"})) < 0.002
        bays = [bay for floor in floors for bay in floor["bays"]]
        assert not [bay for bay in bays if bay["status"] == "short"], bays
        with _pdf(files["STR-CALC"]) as doc:
            report = "".join("".join(page.get_text().split()) for page in doc)
        for slab in v2["slab_designs"]:
            if slab["action_type"] != "slab_on_ground":
                span = slab["design_span"]
                assert f"DB{slab['bar_diameter_mm']}@{slab['bar_spacing_mm']}@{span['room_bar_spacing_mm']}" in report
        review = [f"{bay['bay']} {bay['status']}" for bay in bays]
        return (f"{len(lines)} column lines, {len(ancillary['beams_v2'])} beams; "
                f"{plan_columns} C4 column centres and sizes at scale; bays {', '.join(review)}")

    check("C4-FRAMING", framing_sheets_match)

    frame_register = run["input_snapshot"].get("hip_roof_framing")
    if "roof_draft_design_basis" in geometry or frame_register:
        def measured_spacing(axes):
            a0, a1 = axes[0]
            cross = 0 if abs(a1[0] - a0[0]) <= abs(a1[1] - a0[1]) else 1
            positions = sorted({axis[0][cross] for axis in axes})
            return max(b - a for a, b in zip(positions, positions[1:]))

        def roof_purlin_matches():
            v2 = calculations["civil"]["civil_v2"]
            purlin = v2["roof_purlin_check"]
            assert purlin.get("schema") == "scaffold.roof_purlin_check/2"
            assert purlin["status"] == "NEEDS_EVIDENCE" and purlin["passed"] is None
            assert purlin["construction_release"] is False and not purlin["missing_planes"]
            assert purlin["grid_reference"]["role"] == "informational_framing_grid_only"
            x_axes = v2["framing"]["x_axes_m"]
            expected_grid = round(max(b - a for a, b in zip(x_axes, x_axes[1:])), 4)
            assert purlin["grid_reference"]["max_x_bay_m"] == pytest.approx(expected_grid)

            planes = {str(plane["id"]): plane for plane in geometry["ancillary_geometry"]["roof_planes"]}
            a7_sheets = {
                str(sheet["roof_plane_id"]): sheet
                for sheet in metadata["A7"]["source_data_contract"]["roof_review"]
            }
            scope_by_ref = {row["ref"]: row for row in review["scope"]}
            with _pdf(files["A7"]) as a7_doc:
                a7_pages = {page.number + 1: " ".join(page.get_text().split()) for page in a7_doc}
            fascia_rows = [r for r in boq["provisional_estimate"]["items"] if r["ref"].startswith("fascia.")]
            assert {r["ref"] for r in fascia_rows} == {f"fascia.{key}" for key in planes}
            rate, = {r["unit_price_thb"] for r in fascia_rows}
            annotation = f"PROVISIONAL / ARCH-FASCIA-8 / {rate:g} THB/m"
            with _pdf(files["A6"]) as sections:
                a6_text = " ".join(" ".join(page.get_text().split()) for page in sections)
            for sheet, text in (("A6", a6_text), ("A7", " ".join(a7_pages.values()))):
                assert annotation in text, (case, sheet)
                assert "VERIFY PRICE / BOQ" in text, (case, sheet)
                assert "FASCIA CATALOG PRICE AND BOQ ROUTING NEEDS REVIEW" not in text, (case, sheet)
                assert "FASCIA MATERIAL FIXING NEEDS ENGINEER INPUT" in text, (case, sheet)
            assert metadata["STR-CALC"]["roof_purlin_check"] == purlin
            with _pdf(files["STR-CALC"]) as str_doc:
                str_text = " ".join(" ".join(page.get_text().split()) for page in str_doc)
                checksums = str_doc.metadata["keywords"]
            assert "Preliminary purlin screen (C150x50x20x2.3" not in str_text
            assert f"{expected_grid:.3f} m" in str_text

            checked_planes = set()
            for row in purlin["checks"]:
                pid = row["roof_plane_id"]
                checked_planes.add(pid)
                plane = planes[pid]
                layout_members = plane["properties"]["structure_layout"]["members"]
                if frame_register:
                    drawn = {m["id"]: m["axis_mm"] for m in layout_members}
                    groups = frame_register["members"]
                    purlins = sorted(m["id"] for m in groups if m["role"] == "purlin")
                    assert all(m["id"] in drawn and drawn[m["id"]] == m["axis_mm"] for m in groups)
                    assert row["source"]["design_checksum"] == frame_register["sha256"]
                    assert row["loads"]["live_kpa"] == frame_register["basis"]["gravity_defaults_kn_m2"]["ordinary_roof_live"]
                    spans = {}
                    for face in frame_register["faces"]:
                        fid = face["face"]
                        rafters = [drawn[m["id"]] for m in groups if m["role"] == "rafter" and m["face"] == fid]
                        spans[fid] = measured_spacing(rafters)
                    assert row["face_spans_mm"] == pytest.approx(spans, abs=.001)
                    measured_gap = max(spans.values())
                else:
                    purlins = sorted(m["id"] for m in layout_members if m["id"].startswith("PL-"))
                    measured_gap = measured_spacing([m["axis_mm"] for m in layout_members if m["id"].startswith("RF-")])
                assert row["member_ids"] == purlins and purlins
                assert row["support_span_mm"] == pytest.approx(measured_gap, abs=0.01)
                sheet = a7_sheets[pid]
                assert row in sheet["purlin_checks"]
                a7_text = a7_pages[sheet["frame_page"]]
                assert row["section_name"] in a7_text and row["section_name"] in str_text
                assert f"{row['support_span_mm']:.3f}" in a7_text and f"{row['support_span_mm']:.3f}" in str_text
                assert f"{row['checked_length_mm']:.3f}" in a7_text and f"{row['checked_length_mm']:.3f}" in str_text
                assert f"{row['governing_utilization']:.4f}" in a7_text and f"{row['governing_utilization']:.4f}" in str_text
                assert f"Fy {row['material']['fy_mpa']:g}" in a7_text and f"Fy {row['material']['fy_mpa']:g}" in str_text
                reactions = [f"{v:.3f}" for v in row["support_reactions_kn"]["0.9D-1.6Wu"]]
                uplift, = [line for line in sheet["normal_reactions_kn"] if line[0] == row["role"].replace("_", " ")]
                assert uplift[1] == row["section_name"] and uplift[-2:] == reactions
                for side, value in zip(("A", "B"), reactions, strict=True):
                    assert value in a7_pages[sheet["review_page"]] and f"{side} {value} kN" in str_text
                assert pid not in "".join(str_text.split())
                assert f"Roof {plane['plane_label']} (" in str_text and purlins[0] in str_text
                assert row["source"]["design_checksum"] in checksums
                assert row["source"]["design_checksum"][:8] in str_text
                frame_row = scope_by_ref[f"frame.{pid}"]
                assert frame_row["status"] == "REVIEW" and frame_row["unit"] == "kg" and frame_row["amount"] is None
                assert frame_row["quantity"] == pytest.approx(row["steel_takeoff"]["plane_total_steel_kg"])
                assert set(purlins).issubset(set(frame_row["source_ids"]))
            assert checked_planes == set(planes)
            return f"{len(purlin['checks'])} purlin checks across {len(checked_planes)} roof planes match A7, STR-CALC and BOQ"

        check("ROOF-PURLIN", roof_purlin_matches)

        def roof_supports_match():
            """The bearings in A7, the ring beam of the model and the review sheet name the same parts."""
            from openpyxl import load_workbook

            from app.services.calculators.roof_support_register import roof_supports
            from app.services.generators.roof_support_sheets import DESIGN_SHEET, SHEET_NAME

            roof = roof_supports(run["input_snapshot"])
            shown = metadata["A7"]["source_data_contract"]["roof_supports"]
            with _pdf(files["A7"]) as doc:
                pages = {page.number + 1: " ".join(page.get_text().split()) for page in doc}
            ties = {tie["code"]: tie for tie in roof["ties"]}
            model = {beam["code"]: beam for beam in scene["roof_tie_beams"]}
            assert ties.keys() == model.keys() and roof["ring"]["closed"] and not roof["ring"]["free_ends"]
            for code, tie in ties.items():
                beam = model[code]
                assert beam["id"] == f"rb-{tie['beam_id']}"
                assert (beam["width_m"], beam["depth_m"]) == (tie["width_m"], tie["depth_m"])
                assert tie["design"]["passed"], (case, tie)
                assert beam["top_z_m"] == pytest.approx(tie["top_m"], abs=.0002)
                for side in ("start", "end"):
                    assert [1000 * v for v in beam[f"{side}_m"]] == pytest.approx(tie[f"{side}_mm"], abs=.11)
            heads = {o["id"]: o["z_bottom_m"] + o["height_m"] for o in scene["openings"]}
            assert roof["openings"] and all(
                heads[o["id"]] == pytest.approx(o["head_m"], abs=.0002) and o["clear_mm"] >= 0 for o in roof["openings"]
            ), (case, roof["openings"])
            views, = [s for s in shown["sheets"] if s["kind"] == "views"]
            seen = {(s["kind"], s["roof"], s["name"]): s["count"] for s in views["sets"]}
            assert seen["tie", "คอนกรีต", "คานรัดหัวเสา RB"] == len(ties)
            assert sum(n for (kind, _, _), n in seen.items() if kind in {"support", "rafter", "purlin"}) == sum(
                len(p["members"]) for p in roof["planes"])
            assert all(v["lines"] == sum(seen.values()) for v in views["views"])
            assert all(pages[views["page"]].count(c["code"]) >= 2 for c in roof["columns"])
            if case.startswith("muji"):
                joint, = views["joints"]
                assert joint["upper"] == "R1" and joint["length_m"] == pytest.approx(6.0, abs=.01) and joint["step_mm"][0] > 0
            ring_page, = [pages[s["page"]] for s in shown["sheets"] if s["kind"] == "ties"]
            assert all(ring_page.count(code) >= 2 for code in ties) and f"{roof['ring']['concrete_m3']:.3f}" in ring_page
            total = 0
            for plane, record in zip(roof["planes"], shown["planes"], strict=True):
                assert plane["plane_id"] == record["roof_plane_id"] and not record["not_held"], (case, record)
                members = {m["id"]: m for m in plane["members"]}
                assert len(members) == len(plane["members"]) == record["members"]
                total += len(members)
                drawn = {s["kind"]: s for s in shown["sheets"] if s["roof"] == plane["label"] and s["kind"] != "members"}
                table = " ".join(pages[s["page"]] for s in shown["sheets"]
                                 if s["roof"] == plane["label"] and s["kind"] == "members")
                for member in members.values():
                    layer = "purlin" if member["layer"] == "purlin" else "rafter"
                    sheet = drawn[layer]
                    text = pages[sheet["page"]].split()
                    label = member["id"] if member["layer"] == "support" else member["id"].split("-", 1)[1]
                    assert label in text or member["id"] in sheet["unlabelled"], (case, member["id"])
                    for rest in member["rests"]:
                        assert rest["kind"] != "tie_beam" or rest["on"] in ties
                for group in plane["groups"]:
                    assert group["section"] in table
                assert len({m["id"] for m in members.values() if m["layer"] == "purlin"}) == sum(
                    g["count"] for g in plane["groups"] if g["layer"] == "purlin")
            book = load_workbook(io.BytesIO(files["BOQ-CONC"]), data_only=True)[SHEET_NAME]
            cells = {str(row[0]): row for row in book.iter_rows(values_only=True) if row[0]}
            for code, tie in ties.items():
                assert cells[code][6] == pytest.approx(tie["concrete_m3"])
            counts = Counter(item["code"] for plane in roof["planes"] for item in plane["open"])
            structure = roof["structure"]
            assert structure["passed"] and not structure["gaps"], (case, structure["gaps"])
            # Every seat, post and beam under the roof is designed, so only the short jack rafters stay open.
            assert counts.keys() <= {"no_tie_beam"}, (case, counts)
            for row in [*structure["tie_beams"], *structure["posts"]]:
                assert row["code"] in ring_page, (case, row["code"])
            with _pdf(files["A-24"]) as lintels:
                assert "A7" in "".join(page.get_text() for page in lintels), case  # The note names the ring beam table.
            design = {str(cell) for row in load_workbook(io.BytesIO(files["BOQ-CONC"]), data_only=True)[
                DESIGN_SHEET].iter_rows(values_only=True) for cell in row[:1]}
            assert {row["code"] for key in ("ring_beams", "tie_beams", "posts", "seats") for row in structure[key]} <= design
            return (f"{total} members on {len(roof['planes'])} roofs, {len(ties)} ring beams "
                    f"{roof['ring']['concrete_m3']} m3; open {dict(counts)}")

        check("A7-ROOF-SUPPORTS", roof_supports_match)

        def solar_reserve_matches():
            """The panels promised to the owner stand on the solved roof, and a reserve is never billed."""
            from shapely.geometry import Polygon

            solar = calculations["solar"]
            if not solar.get("panel_count"):
                return "No solar in this Run"
            plan = metadata["A7"]["source_data_contract"]["solar_reserve"]
            assert plan["panel_count"] == solar["panel_count"] and plan["placed"] <= plan["panel_count"]
            faces = {}
            for roof in run["input_snapshot"]["architecture_geometry"]["ancillary_geometry"]["roof_planes"]:
                for face in roof["properties"]["solved_geometry"]["faces"]:
                    faces[str(roof["id"]), str(face["id"])] = Polygon(
                        [(x / 1000, y / 1000) for x, y, _ in face["vertices_mm"]])
            drawn = []
            for zone in plan["zones"]:
                for corners in zone["panels_xy_m"]:
                    panel = Polygon(corners)
                    assert faces[zone["roof_plane_id"], zone["face_id"]].covers(panel), (case, zone["face_id"])
                    assert all(panel.intersection(other).area < 1e-4 for other in drawn), (case, zone["face_id"])
                    drawn.append(panel)
            assert len(drawn) == plan["placed"]
            with _pdf(files["A7"]) as doc:
                text = " ".join(doc[plan["page"] - 1].get_text().split())
            for zone in plan["zones"]:
                assert f"{zone['face_id']} · {zone['panel_count']} แผง" in text, (case, text)
            with _pdf(files["OWNER-SUMMARY"]) as summary:
                owner = " ".join(" ".join(page.get_text().split()) for page in summary)
            assert f"{plan['placed']} จาก {plan['panel_count']} แผง" in owner, case
            billed = [row for row in calculations["boq"]["items"]
                      if str(row.get("catalog_code")).startswith("ELEC-SOLAR-")]
            assert bool(billed) == bool(solar.get("installed")), (case, billed)
            return f"{plan['placed']} of {plan['panel_count']} panels on {len(plan['zones'])} faces"

        check("A7-SOLAR-RESERVE", solar_reserve_matches)

        def roof_joints_match():
            """Each roof has its joint cuts, and no eave gutter can spill back under the sheet."""
            from app.services.calculators.roof_joint_sections import SHEET_MM
            from app.services.calculators.roof_support_register import roof_supports

            roof = roof_supports(run["input_snapshot"])
            shown = metadata["A7"]["source_data_contract"]["roof_supports"]
            details = [(s["page"], d) for s in shown["sheets"] if s["kind"] == "joints" for d in s["details"]]
            assert [d["number"] for _, d in details] == [s["number"] for s in roof["sections"]]
            kinds = Counter(s["kind"] for s in roof["sections"])
            if case.startswith("hip"):
                assert kinds == {"eave": 1, "ridge": 1, "hip": 1, "valley": 1}, (case, kinds)
            elif case.startswith("muji"):
                assert kinds == {"eave": 2, "ridge": 1, "step": 1}, (case, kinds)
            with _pdf(files["A7"]) as doc:
                for (page, detail), section in zip(details, roof["sections"], strict=True):
                    text = " ".join(doc[page - 1].get_text().split())
                    assert f"DETAIL {detail['number']} " in text and not detail["unlabelled"], (case, detail)
                    if section["kind"] == "eave":
                        assert section["gutter"]["lip_below_sheet_mm"] >= SHEET_MM - .1, (case, section["gutter"])
            return f"{len(details)} joint details {dict(kinds)}"

        check("A7-ROOF-JOINTS", roof_joints_match)

    def ceiling_zones_match():
        """E3 zones hold every room, lamp and billed ceiling once."""
        report = metadata["E3"]["ceiling_zones"]
        zones = [z for page in report["pages"] for z in page["zones"]]
        rooms = {str(r["id"]) for r in geometry["rooms"]}
        assert {z["id"] for z in zones} >= rooms and len({z["id"] for z in zones}) == len(zones)
        assert not [z for z in zones if z["kind"] == "missing"]
        assert not any(page["unlabelled"] for page in report["pages"])
        lights = [d for d in calculations["electrical"]["coordination_devices"] if d["type"] == "light"]
        assert Counter(k for z in zones for k in z["lamp_ids"]) == Counter(d["id"] for d in lights)
        located = {k: z["id"] for z in zones for k in z["lamp_ids"]}
        assert all(located[d["id"]] == str(d["room_id"]) for d in lights if d.get("room_id") and d["mounting"] != "wall")
        finishes = {str(f["room_id"]): f for f in run["input_snapshot"]["architecture"]["ceiling_finishes"]}
        billed = {i["quantity_evidence_id"]: float(i["quantity"]) for i in calculations["boq"]["items"]
                  if i.get("kind") == "ceiling_finish"}
        boards = {z["id"]: z for z in zones if z["kind"] not in {"slab", "sky", "void", "eave"}}
        assert boards.keys() == finishes.keys()
        for key, zone in boards.items():
            assert zone["height_mm"] == pytest.approx(finishes[key]["height_above_floor_mm"])
            assert zone["bill_m2"] == pytest.approx(billed[f"boq.ceiling.{finishes[key]['finish_id']}"], abs=.0006)
            assert 0 < zone["clear_m2"] < zone["bill_m2"]
        with _pdf(files["E3"]) as doc:
            for page in report["pages"]:
                assert "CEILING FLOOR" in doc[page["page"] - 1].get_text()
            positions = metadata["E3"]["lamp_positions"]
            # The lamp sheets stand between the zones and the register, which is still last.
            last = len(doc) - len(_register_pages(doc)) + 1
            assert [p["page"] for p in [*report["pages"], *positions]] == list(
                range(last - len(report["pages"]) - len(positions), last))
            assert Counter(p["id"] for page in positions for p in page["lamps"]) == Counter(d["id"] for d in lights)
            plans = {page["floor_number"]: page for page in metadata["E3"]["pages"]}
            for page in positions:
                text = doc[page["page"] - 1].get_text()
                assert f"LAMP POSITIONS FLOOR {page['floor_number']}" in text
                plan = " ".join(doc[plans[page["floor_number"]]["sheet_index"] - 1].get_text().split())
                labels = {d["id"]: d["label"] for d in lights}
                for lamp in page["lamps"]:
                    assert f"{lamp['tag']} {labels[lamp['id']]} " in plan, (case, lamp["tag"])
                    assert any(value is not None for value in lamp["faces_mm"].values()), (case, lamp["tag"])
                    assert all(f"{v:.0f}" in text for v in lamp["faces_mm"].values() if v is not None)
        return f"{len(boards)} ceilings, {len(lights)} lamps, {sum(z['bill_m2'] for z in boards.values()):.2f} m2 billed"

    if case.startswith(("hip", "muji")):
        check("E3-CEILING-ZONES", ceiling_zones_match)

    def lighting_leaders_stay_clear():
        """No printed E3 leader crosses a wall or a door swing, and every room is named on its plan."""
        from app.services.generators.cad_package_contract import source_door_swing
        from tests.helpers.report_rcp_pdf import door_ink, plan_leaders

        names = {str(r["id"]): r["name"] for r in geometry["rooms"]}
        levels = {str(f["id"]): f["floor_number"] for f in geometry["floors"]}
        swings = Counter(levels[str(o["floor_id"])] for o in geometry["openings"]
                         if str(o["opening_type"]).casefold() == "door" and source_door_swing(o))
        assert swings
        crossing, count, keys = [], 0, {}
        with _pdf(files["E3"]) as doc:
            for record in metadata["E3"]["pages"]:
                page, floor = doc[record["sheet_index"] - 1], record["floor_number"]
                text = " ".join(page.get_text().split())
                assert all(" ".join(names[key].split()) in text for key in record["room_ids"]), floor
                for key, name in record["room_keys"].items():
                    assert f"{key} / {name}" in text and "R# = Room name key" in text, (floor, key)
                # Without this count, a reader that finds no door would report no crossing.
                leaves, arcs = door_ink(page)
                assert len(leaves) == len(arcs) == swings[floor], (floor, len(leaves), len(arcs), swings[floor])
                leaders = plan_leaders(page)
                assert sum(row["symbol"] for row in leaders) >= len(record["device_ids"]), floor
                assert len(leaders) >= len(record["device_ids"]), (floor, len(leaders))
                assert record["drawing_scale"] <= 75, (floor, record["drawing_scale"])
                count += len(leaders)
                keys[floor] = record["room_keys"]
                crossing += [(floor, row) for row in leaders if row["walls"] or row["doors"]]
                crossing += [(floor, row) for row in record["leader_crossings"]]
        assert metadata["E3"]["sheet_size"] == "A3" and not crossing, crossing
        return f"{count} leaders clear of {sum(swings.values())} door swings, room keys {keys}"

    if case.startswith(("hip", "muji")):
        check("E3-LEADERS", lighting_leaders_stay_clear)

    def general_requirements_follow_the_run(doc, required):
        """The last sheets of A-11 print the values of this Run and leave the unknown ones open."""
        rows = {r["item"]: r for p in required for r in p["rows"]}
        printed = {p["page"]: "".join(doc[p["page"] - 1].get_text().split()) for p in required}
        for p in required:
            assert all("".join(r[key].split()) in printed[p["page"]] for r in p["rows"] for key in ("item", "text"))
        text = "".join(printed.values())
        # No standard is named, because no clause was checked against its full text.
        assert "GENERALCONSTRUCTIONREQUIREMENTS" in text and not any(name in text for name in ("ACI", "มอก.", "วสท.", "มยผ."))
        assert {r["status"].split(" · ")[0] for r in rows.values()} == {"ค่าจากแบบ", "สมมติ", "รอข้อมูล"}
        v2 = calculations["civil"]["civil_v2"]
        covers, material = v2["profile"]["covers_mm"], v2["profile"]["materials"]
        assert f"{material['concrete_grade_ksc']:g} KSC" in rows["คอนกรีตโครงสร้าง คสล."]["text"]
        assert sorted(float(r["text"].split()[0]) for name, r in rows.items() if name.startswith("ระยะหุ้ม")) == sorted(covers.values())
        assert f"{v2['profile']['soil']['allowable_bearing_kpa']:g} kPa" in rows["ดินรับน้ำหนัก"]["text"]
        piles = sum(int(f.get("pile_count") or 0) for f in v2["foundations"])
        assert ("เสาเข็ม" in rows) == bool(piles) and (not piles or rows["เสาเข็ม"]["text"].startswith(f"{piles} ต้น"))
        circuits = calculations["electrical"]["circuits"]
        lighting = {float(c["wire_mm2"]) for c in circuits if c["load_type"] == "lighting"}
        assert all(f"สาย {wire:g} ตร.มม." in rows["วงจร แสงสว่าง"]["text"] for wire in lighting)
        floors = {i["description"].removeprefix("วัสดุปูพื้น ").split(" · ")[0] for i in calculations["boq"]["items"]
                  if i["quantity_evidence_id"].startswith("boq.floor_finish.")}
        assert {f"พื้น {use}" for use in floors} == {name for name in rows if name.startswith("พื้น FL")}

    def open_areas_match():
        """A-11 details name the frozen terrace openings and the devices of the utility room."""
        pages = metadata["A-11"]["open_area_details"]
        assert [p["kind"] for p in pages] == (["terrace", "utility"] if case.startswith("hip") else ["utility"])
        with _pdf(files["A-11"]) as doc:
            later = sum(len(metadata["A-11"].get(key, [])) for key in ("stair_details", "entry_stair_details"))
            later += len(metadata["A-11"]["opening_plans"])
            finishes = metadata["A-11"].get("finish_sheets", [])
            assert [p["page"] for p in finishes] == list(range(
                pages[-1]["page"] + later + 1, pages[-1]["page"] + later + 1 + len(finishes)))
            for p in finishes:
                label = "FLOOR FINISH" if p["kind"] == "finish_plan" else "WALL ELEVATIONS"
                assert label in doc[p["page"] - 1].get_text()
            later += len(finishes)
            required = metadata["A-11"]["general_requirements"]
            assert [p["page"] for p in required] == list(range(pages[-1]["page"] + later + 1, len(doc) + 1))
            general_requirements_follow_the_run(doc, required)
            later += len(required)
            assert len(doc) == metadata["A-11"]["sheet_count"] == pages[-1]["page"] + later
            texts = {p["kind"]: " ".join(doc[p["page"] - 1].get_text().split()) for p in pages}
        utility = pages[-1]
        room = next(r for r in geometry["rooms"] if str(r["id"]) == utility["room_id"])
        assert room["room_type"] == "utility" and "UTILITY ROOM DETAIL" in texts["utility"]
        inside = [d for d in calculations["electrical"]["coordination_devices"] if str(d.get("room_id")) == utility["room_id"]]
        assert inside and {d["id"] for d in inside} == set(utility["device_ids"]) >= set(utility["behind_counter"])
        # An outlet that the counter hides cannot be used or inspected.
        assert not utility["behind_counter"], utility["behind_counter"]
        assert {p["system"] for p in utility["nearest_pipes"]} == {"supply", "drain"}
        for option in utility["machine"].values():
            assert option["fits"] == (option["short_mm"] == 0), option
        assert utility["machine"]["with_counter"]["fits"], utility["machine"]
        if case.startswith("hip"):
            deck = pages[0]
            sides = {str(o["id"]) for o in geometry["openings"] if o["opening_subtype"] == "terrace_open_side"}
            assert set(deck["opening_ids"]) == sides and len(sides) == 2 and deck["door_ids"]
            assert 0 < deck["open_to_sky_m2"] and deck["flow_lpm"] == pytest.approx(
                deck["open_to_sky_m2"] * deck["rain_mm_h"] / 60, abs=.06)
            assert len(deck["draft"]["outlets_mm"]) == 2 and "TERRACE PLAN" in texts["terrace"]
            assert {"no_outlet", "guard_review", "not_in_bill"} <= {r["code"] for r in deck["open"]}
        return f"{len(pages)} detail pages, machine fits {[m['fits'] for m in utility['machine'].values()]}"

    if case.startswith(("hip", "muji")):
        check("A-11-OPEN-AREAS", open_areas_match)

    def stair_detail_match():
        """A-11 prints every step of the frozen stair with the headroom that the Run measured."""
        shafts = geometry["ancillary_geometry"].get("stair_shafts") or []
        if not case.startswith("hip"):
            assert not shafts and "stair_details" not in metadata["A-11"]
            entries = metadata["A-11"].get("entry_stair_details", [])
            for page in entries:
                assert abs(sum(page["rises_m"]) - (page["platform_m"] - page["ground_m"])) < 1e-3, page["rises_m"]
                assert page["ground_m"] == run["input_snapshot"]["entry_stair"]["ground_level_m"]
                with _pdf(files["A-11"]) as doc:
                    text = " ".join(doc[page["page"] - 1].get_text().split())
                assert all(f"{step['top_m']:+.3f}" in text and step["code"] in text for step in page["steps"])
            return f"single storey, {len(entries)} entry stair sheets"
        (page,), (shaft,) = metadata["A-11"]["stair_details"], shafts
        stair, clearance = shaft["properties"]["stair_geometry"], run["input_snapshot"]["hip_stair_clearance"]
        assert page["shaft_id"] == str(shaft["id"]) and page["geometry_sha256"] == stair["geometry_sha256"]
        heads = {s["surface_id"]: s["clear_mm"] for s in clearance["surfaces"]}
        assert len(page["steps"]) == stair["riser_count"] and page["headroom"]["measured_mm"] == clearance["measured_mm"]
        with _pdf(files["A-11"]) as doc:
            text = " ".join(doc[page["page"] - 1].get_text().split())
        for step in page["steps"]:
            assert step["headroom_mm"] == heads[step["surface_id"]] and f"{step['level_mm'] / 1000:+.3f}" in text, step
        assert page["steps"][-1]["level_mm"] == stair["top_level_mm"]
        assert [e["at"] for e in page["edges"]] == ["LANDING-TOP"]
        codes = {r["code"] for r in page["open"]}
        assert {"guard_review", "guard_price"} <= codes and not codes & {"edge_guard", "window_guard", "rail_gap"}
        assert page["edges"][0]["guard"]["passed"] and page["rail"]["gap_mm"] <= 100
        return f"{len(page['steps'])} steps, open edge {page['edges'][0]['length_mm']:.0f} mm"

    if case.startswith(("hip", "muji")):
        check("A-11-STAIR", stair_detail_match)

    def opening_numbers_match():
        """A-3, A-4, the numbered plans of A-11 and the lintel table of A-24 use one number for each opening."""
        from openpyxl import load_workbook

        plans = [p for p in metadata["A-11"]["opening_plans"] if p["kind"] == "plan"]
        named = {o["id"]: o for p in plans for o in p["openings"]}
        assert named.keys() == openings.keys() and len({o["number"] for o in named.values()}) == len(named)
        assert metadata["A-11"]["opening_plans"][-1]["kind"] == "frames"
        lintels = {o["id"]: o for p in metadata["A-24"]["opening_lintels"] for o in p["openings"]}
        assert {k: o["number"] for k, o in lintels.items()} == {k: o["number"] for k, o in named.items()}
        for code, kind in (("A3", "door"), ("A4", "window")):
            sheet = load_workbook(io.BytesIO(files[code])).worksheets[0]
            ids = json.loads(_workbook_values(files[code])["opening_ids"])
            for row, key in enumerate(ids, start=6):
                assert openings[key]["opening_type"] == kind and sheet.cell(row, 1).value == named[key]["number"]
                assert sheet.cell(row, 12).value == named[key]["mark"]
                if kind == "door":
                    swing = named[key]["swing"]
                    assert sheet.cell(row, 13).value == swing["into"]
                    assert sheet.cell(row, 14).value == {"left": "ซ้าย", "right": "ขวา"}[swing["hand"]]
        for code, pages in (("A-11", plans), ("A-24", metadata["A-24"]["opening_lintels"])):
            with _pdf(files[code]) as doc:
                assert len(doc) == metadata[code]["sheet_count"]
                for page in pages:
                    text = doc[page["page"] - 1].get_text()
                    assert all(o["number"] in text for o in page["openings"]), (code, page["page"])
                    if code == "A-11":
                        assert all(o["set_out_mm"] is not None and str(o["set_out_mm"]) in text for o in page["openings"]
                                   if openings[o["id"]]["opening_type"] != "window")
        clashes = {o["number"]: c for o in named.values() for c in o["checks"] if c.startswith(("panel:", "door:"))}
        assert not clashes, clashes
        blocked = sum("leaf_in_way" in o["checks"] for o in named.values())
        # The two MUJI bathroom doors still open into the 1.2 m hall. Change this when the owner has chosen another door.
        assert blocked == (0 if case.startswith("hip") else 2), blocked
        return f"{len(named)} openings, {blocked} leaves in a walkway"

    if case.startswith(("hip", "muji")):
        check("OPENING-NUMBERS", opening_numbers_match)

    def one_code_for_each_part():
        """The code of a part is the same in the 3D model, the IFC, the drawings, the schedules and the books."""
        from openpyxl import load_workbook

        def text(code):
            if files[code][:4] == b"%PDF":
                with _pdf(files[code]) as doc:
                    return " ".join(page.get_text() for page in doc)
            book = load_workbook(io.BytesIO(files[code]), read_only=True)
            return " ".join(str(v) for sheet in book for row in sheet.iter_rows(values_only=True)
                            for v in row if v is not None)

        printed = {code: text(code) for code in (
            "STR-CALC", "C4", "REBAR-SCHEDULE", "BOQ-CONC", "FIXTURE-SCHEDULE", "PIPE-LAYOUT", "BOQ-SAN", "E3", "E4",
            "BOQ-ELEC")}
        ifc = files["BIM-MODEL"].decode("utf8")
        numbers = {o["id"]: o["number"] for p in metadata["A-11"]["opening_plans"] if p["kind"] == "plan"
                   for o in p["openings"]}
        assert {o["id"]: o.get("number") for o in scene["openings"]} == numbers
        tags = Counter(re.findall(r"=(?:IFCDOOR|IFCWINDOW)\(.*?,#\d+,#\d+,'([^']*)',\d", ifc))
        assert tags == Counter(numbers[key] for key, o in openings.items() if o["opening_type"] in {"door", "window"})
        marks = calculations["sanitary"]["route_measurements"]["printed_marks"]
        listed = {row[2]: row[1] for row in load_workbook(io.BytesIO(files["BOQ-SAN"]))["รหัสแนวท่อ"].iter_rows(
            values_only=True) if isinstance(row[0], int)}
        assert listed == marks == {pipe["id"]: pipe["mark"] for pipe in viewer["layers"]["xyz"]}
        assert Counter(re.findall(r"'PrintedMark',\$,IFCTEXT\('([^']*)'\)", ifc)) == Counter(marks.values())
        families = {
            "column": ([c["label"] for c in scene["columns"]], ("STR-CALC", "C4", "REBAR-SCHEDULE", "BOQ-CONC")),
            "footing": ([f["code"] for f in scene["foundations"]], ("STR-CALC", "C4", "REBAR-SCHEDULE", "BOQ-CONC")),
            "beam": ([b["code"] for b in scene["beams"]], ("STR-CALC", "C4", "REBAR-SCHEDULE")),
            "pipe": (list(marks.values()), ("PIPE-LAYOUT", "BOQ-SAN")),
            "fixture": ([f["tag"] for f in viewer["layers"]["fixtures"]], ("FIXTURE-SCHEDULE", "PIPE-LAYOUT", "BOQ-SAN")),
        }
        broken = {}
        for family, (codes, documents) in families.items():
            assert codes and len(set(codes)) == len(codes), family
            for code in documents:
                lost = [c for c in codes if not re.search(rf"(?<![\w-]){re.escape(c)}(?![\w-])", printed[code])]
                if lost:
                    broken[f"{family} in {code}"] = lost
        assert not broken, broken
        shown = {key: row["mark"] for key, row in viewer["part_marks"].items()}
        assert {**numbers, **{c["id"]: c["label"] for c in scene["columns"]}}.items() <= shown.items()
        return ", ".join(f"{len(codes)} {family}s" for family, (codes, _) in families.items())

    if case.startswith(("hip", "muji")):
        check("ID-CHAIN", one_code_for_each_part)

    # Independently read the three stored files used by MEP parity. A superseding
    # batch must never be compared against downloads from an earlier one.
    session.expire_all()
    exports = await _load_export_map(session, UUID(run_id), codes={"SLD", "LOAD-SCHEDULE", "PIPE-LAYOUT"})
    if records is not None:
        for code, export in exports.items():
            assert str(export.id) == export_ids[code]

    def mep_documents():
        parity = build_document_parity(exports)
        assert not parity.get("errors"), parity["errors"]
        return f"{len(parity['checks'])} single-line, load and pipe checks"

    check("SLD / LOAD-SCHEDULE / PIPE-LAYOUT", mep_documents)

    from app.models.geometry_runtime import ElectricalDevicePlacement
    from app.services.generators.dxf_generator import architectural_door_sweeps
    from sqlalchemy import select

    switches = (await session.execute(select(ElectricalDevicePlacement).where(
        ElectricalDevicePlacement.design_run_id == UUID(run_id),
        ElectricalDevicePlacement.device_type == "switch", ElectricalDevicePlacement.room_id.is_not(None),
    ))).scalars().all()

    def switches_stand_clear():
        walls = [{**w, **{f"{k}_mm": float(w[f"{k}_m"]) * 1000 for k in ("start_x", "start_y", "end_x", "end_y")}}
                 for w in geometry["walls"]]
        sweeps = architectural_door_sweeps([
            {**o, "host_wall_segment_id": o["wall_segment_id"], "width_mm": float(o["width_m"]) * 1000,
             "position_along_wall_mm": float(o["position_along_wall_m"]) * 1000}
            for o in openings.values() if o["opening_type"] == "door"], walls, 0, 0)
        assert sweeps and switches
        problems = []
        for switch in switches:
            name = f"{switch.label} in {rooms[codes[str(switch.room_id)]]['name']}"
            point = Point(float(switch.x_m) * 1000, float(switch.y_m) * 1000)
            if any(sweep.covers(point) for sweep in sweeps.get(str(switch.room_id), [])):
                problems.append(f"{name} is inside a door swing")
            if switch.host_wall_segment_id is None or switch.mounting_height_m is None:
                problems.append(f"{name} has no wall or no height")
            paths = switch.properties.get("door_clear_control_paths")
            targets = switch.properties.get("controlled_device_ids") or []
            if (not paths or len(paths) != len(targets)
                    or {k for k, v in paths.items() if v} != set(targets)):
                problems.append(f"{name} has a light without a clear control path")
        assert not problems, problems
        if case.startswith("muji"):
            entry, = [o for o in openings.values() if o.get("opening_subtype") == "entry_single_swing"]
            front, = [s for s in switches if str(s.room_id) == str(entry["room_id"])
                      and not s.properties.get("entry_light_switch")]
            candidates = front.properties["entry_candidates"]
            selected, = [r for r in candidates if r["selected"]]
            assert selected["clear_of_devices"] and selected["wall"] == str(front.host_wall_segment_id)
            # Within reach of the entry: no more than 1.50 m from the latch.
            assert selected["latch_distance_mm"] <= 1500 and not selected["within_leaf_cover"], selected
            assert not any(r["clear_of_devices"] and not r["within_leaf_cover"]
                           and r["latch_distance_mm"] < selected["latch_distance_mm"] for r in candidates)
            if directory:
                (directory / f"switch-{case}.json").write_text(json.dumps({
                    "run": run_id, "door": entry["id"], "switch": str(front.id), "label": front.label,
                    "height_m": float(front.mounting_height_m), "candidates": candidates,
                    "paths": front.properties["door_clear_control_paths"],
                }), encoding="utf8")
        return f"{len(switches)} room switches on a wall, at a height and outside every door swing"

    check("SWITCH-DOOR", switches_stand_clear)

    def entrance_is_lit():
        """One wall light outside the front door has its own switch inside, and every file counts it once."""
        from app.services.calculators.entry_porch import entry_light, recess_area_m2

        devices = calculations["electrical"]["coordination_devices"]
        light, = [d for d in devices if d["type"] == "light" and d["mounting"] == "wall"]
        placed = entry_light(geometry)
        assert (light["x_m"], light["y_m"]) == pytest.approx((placed["x_m"], placed["y_m"]), abs=1e-4)
        assert light["host_wall_id"] == placed["host_wall_segment_id"] and light["mounting_height_m"] >= 2.0
        outlines = {str(r["id"]): Polygon([(v["x_m"], v["y_m"]) for v in sorted(
            (v for v in geometry["boundaries"] if v["room_id"] == r["id"]), key=lambda v: v["vertex_order"])])
            for r in geometry["rooms"] if r["floor_id"] == light["floor_id"]}
        assert not any(shape.covers(Point(light["x_m"], light["y_m"])) for shape in outlines.values())
        switch, = [d for d in devices if d["type"] == "switch" and light["id"] in d["controlled_device_ids"]]
        assert switch["controlled_device_ids"] == [light["id"]] and switch["circuit_id"] == light["circuit_id"]
        assert outlines[str(switch["room_id"])].covers(Point(switch["x_m"], switch["y_m"]))
        circuit, = [c for c in calculations["electrical"]["circuits"] if c["circuit_id"] == light["circuit_id"]]
        assert circuit["quantity"] == sum(d["circuit_id"] == light["circuit_id"] and d["type"] == "light" for d in devices) <= 10
        with _pdf(files["E3"]) as doc:
            text = " ".join(" ".join(page.get_text() for page in doc).split())
        assert "Entrance wall / " + light["circuit_id"] in text and "IP rating by engineer" in text
        zones = [z for page in metadata["E3"]["ceiling_zones"]["pages"] for z in page["zones"]]
        recess = 0.0
        if case.startswith("muji"):
            roof, = [p for p in geometry["ancillary_geometry"]["roof_planes"] if p["plane_label"] == "R1"]
            recess = recess_area_m2(run["input_snapshot"], roof["properties"]["draft_design"]["footprint"]["corners_mm"])
            porch, = [z for z in zones if light["id"] in z["lamp_ids"]]
            assert porch["kind"] == "eave" and porch["clear_m2"] == pytest.approx(recess, abs=.02) and recess > 1
        return f"{light['label']} at the front door, switch {switch['label']}, {recess:.2f} m2 of board over the recess"

    check("ENTRY-LIGHT", entrance_is_lit)

    def plan_is_usable():
        from app.services.plan_review import plan_problems

        problems = plan_problems(geometry, scene)
        assert not problems, problems
        halls = [s["code"] for s in scene["spaces"] if s["room_type"] == "hallway"]
        assert halls
        return f"{kinds['door']} door swings clear of walls and furniture, {len(halls)} corridors wide enough"

    check("PLAN", plan_is_usable)

    def design_points_are_measured():
        """The review list gives every place with a value, and never a pass where a limit is missing."""
        assert measured["run_id"] == run_id
        found = {c["code"]: c for c in measured["checks"]}
        assert all(c["measured"] is not None for c in found.values()), found
        rows = [row for c in found.values() for row in c["rows"]]
        assert all((row["limit"] is None) == (row["status"] == "NEEDS_LIMIT") and row["place"] for row in rows)
        assert not found["FOOTING_PLACE"]["rows"], found["FOOTING_PLACE"]["rows"]
        assert found["WET_ROOM_OUTLET"]["rows"]
        # No outlet of a bathroom stays at the low level of the other rooms.
        assert all(row["value"] >= 1200 for row in found["WET_ROOM_OUTLET"]["rows"]), found["WET_ROOM_OUTLET"]["rows"]
        from app.services.calculators.roof_beam_boxes import beams_through_ceilings, roof_beam_bodies

        # No beam passes through a board: each one stands in a wall or in its own box.
        snap = run["input_snapshot"]
        boards = snap["architecture"]["ceiling_finishes"]
        assert beams_through_ceilings(snap["architecture_geometry"], boards) == []
        overhead = {b["id"] for b in roof_beam_bodies(snap["architecture_geometry"])}
        boxed = Counter(r["room_type"] for r in snap["architecture_geometry"]["rooms"] for f in boards
                        if f["room_id"] == r["id"] and any(d["beam_id"] in overhead for d in f.get("beam_drops") or []))
        # The beam stays where it is. In the swapped MUJI the living room lies under it, not the dining room.
        under = "living_room" if case.startswith("mujiswap") else "dining_room"
        assert boxed == Counter({"bedroom": 3, "bathroom": 2, "hallway": 3} if case.startswith("hip") else {
            "bedroom": 1, "bathroom": 1, "hallway": 1, under: 1}), boxed
        assert bool(found["GABLE_WALL_TYPE"]["rows"]) == case.startswith("muji")
        if case.startswith("hip-"):
            # Both terrace sides, the upper landing and the low window have a designed guard in this Run.
            assert found["OPEN_EDGE"]["measured"] and not found["OPEN_EDGE"]["rows"]
        if case.startswith("muji-"):
            assert found["DOOR_LEAF_PASSAGE"]["rows"] and found["DRIVE_SLOPE"]["rows"]
        return "; ".join(f"{row['code']} {row['place']} {row['value']} {row['unit']}" for row in rows)[:3000]

    measured = (await get(f"/design-runs/{run_id}/design-checks")).json()
    if directory:
        # Keep the element IDs and contact coordinates even if the human-readable summary is truncated.
        (directory / f"design-checks-{case}.json").write_text(json.dumps(measured, ensure_ascii=False), encoding="utf8")
    check("DESIGN-CHECKS", design_points_are_measured)

    def calculated():
        assert {"architecture", "civil", "electrical", "sanitary", "boq"} <= calculations.keys()
        return ", ".join(sorted(calculations))

    check("CALCULATIONS", calculated)

    # Preserve the result of the file and quantity checks separately from the
    # pricing disposition below. An empty priced schedule needs measured lines.
    if delivery:
        delivery.documents(export_ids, files, metadata, ledger)
    for code in BOQ_CODES:
        # The summary repeats what the document says about itself: no price is not a pass.
        if ledger[code]["status"] == "PASS" and metadata[code]["boq_truth_status"] == "PRICE_PENDING":
            ledger[code]["status"] = "PRICE_PENDING"
    for code in RECORD_ONLY & ledger.keys():
        ledger[code]["record_only"] = True
    if directory:
        with (directory / f"consistency-{case}.json").open("x", encoding="utf8") as out:
            json.dump({"source": os.environ["GITHUB_SHA"], "workflow": os.environ["GITHUB_RUN_ID"],
                       "attempt": os.environ["GITHUB_RUN_ATTEMPT"],
                       "case": case, "project": str(project), "run": run_id, "spec": viewer["lineage"]["spec_id"], "outputs": ledger}, out,
                      ensure_ascii=False, indent=1)
    return ledger


def failures(ledger):
    """PRICE_PENDING is an open price, not a mismatch. Its own checks already compared every line."""
    return {code: row for code, row in ledger.items()
            if row["status"] not in {"PASS", "PRICE_PENDING"} and not row.get("record_only")}
