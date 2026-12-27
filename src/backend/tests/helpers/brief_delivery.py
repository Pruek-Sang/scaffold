"""Follow the first Brief through real API responses and the persisted export manifests."""

from collections import Counter
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
from uuid import UUID

import pytest
from shapely.geometry import Polygon
from sqlalchemy import select

from app.models.run_results import BOQItem, CalcResult
from tests.semantic.test_document_generators import check_delivery_registry


def _index(rows, field):
    result = {r[field]: r for r in rows}
    assert result and len(result) == len(rows), f"missing or duplicate {field}"
    return result


class BriefDelivery:
    """Keep the original receipt even when the same project later changes hands or layout."""

    def __init__(self, case, project, config):
        self.case, self.project = case, str(project)
        xml = config.getoption("xmlpath")
        self.directory = Path(xml).resolve().parent if xml else None
        self.spec_id = self.run_id = None
        self.stages = dict.fromkeys((
            "Brief", "Calculate and save Run", "Results", "2D", "3D", "BOQ", "Registry", "Documents",
        ), "BLOCKED")
        self.evidence = {}
        self.files = {}
        self.pending = None

    @contextmanager
    def stage(self, name):
        self.pending = None
        self.stages[name] = "FAIL"
        yield
        self.stages[name] = "PASS"

    def brief(self, payload, spec_id, spec):
        self.spec_id = spec_id
        assert spec["id"] == spec_id and spec["is_latest"]
        self.pilot = payload["pilot_layout"]
        family, hand = self.case.split("-")
        assert self.pilot["archetype_id"] == {"muji": "SC-1F-MUJI", "hip": "SC-2F-HIP"}[family]
        assert self.pilot["mirror_x"] is (hand == "right")
        config = spec["spec_json"]["brief_configuration"]
        assert config["pilot_layout"] == self.pilot
        self.areas = config["pilot_area_ledger"]
        assert self.areas["source_spec_id"] == spec_id
        floors = self.areas["floors"]
        assert len(floors) == (2 if family == "hip" else 1)
        self.measured = _index([r for f in floors for r in f["rooms"]], "room_id")
        codes = _index(list(self.measured.values()), "code")
        assert sum(c.startswith("BED-") for c in codes) == (4 if family == "hip" else 2)
        assert sum(c.startswith("BATH-") for c in codes) == (3 if family == "hip" else 2)
        for r in self.measured.values():
            shape = Polygon(r["clear_polygon_m"])
            assert shape.is_valid and round(shape.area, 8) == r["net_m2"] > 0, r["code"]
        assert sum(f["areas_m2"]["interior"] for f in floors) == pytest.approx(self.areas["net_interior_m2"])
        self.evidence.update(floors=len(floors), rooms=len(codes), net_interior_m2=self.areas["net_interior_m2"])

    def calculated(self, run, results, boq):
        self.run_id = run["id"]
        assert run["project_id"] == self.project and run["spec_id"] == self.spec_id
        assert run["status"] == "completed" and self.run_id
        snapshot = run["input_snapshot"]
        geometry = snapshot["architecture_geometry"]
        assert geometry["design_run_id"] == self.run_id and geometry["spec_id"] == self.spec_id
        assert geometry["pilot_layout"] == snapshot["brief_configuration"]["pilot_layout"] == self.pilot
        assert snapshot["brief_configuration"]["pilot_area_ledger"] == self.areas
        self.source = _index(geometry["rooms"], "id")
        assert self.source.keys() == self.measured.keys()
        assert len(geometry["floors"]) == self.evidence["floors"]
        for key, room in self.source.items():
            assert room["room_code"] == self.measured[key]["code"]
        self.results = results
        self.summary = run["result_summary"]
        self.priced = _index(boq["items"], "id")
        assert self.summary["boq_priced_row_count"] == boq["item_count"] == len(self.priced)
        self.evidence.update(boq_items=len(self.priced), openings=len(geometry["openings"]))

    async def readback(self, session, results, canvas, scene, viewer, boq):
        # Neither result rows nor BOQ lines expose a Run field. Join their IDs to the
        # committed foreign keys so a response from another revision cannot pass.
        async def ids(model):
            stmt = select(model.id).where(model.design_run_id == UUID(self.run_id))
            return {str(key) for key in (await session.scalars(stmt)).all()}

        with self.stage("Results"):
            assert len(results) == self.summary["calc_result_count"]
            assert _index(results, "id").keys() == await ids(CalcResult)
            assert {"architecture", "civil", "electrical", "sanitary", "boq"} <= self.results.keys()
            assert {k: r["output_data"] for k, r in _index(results, "discipline").items()} == self.results
            self.evidence["calculations"] = len(results)

        with self.stage("2D"):
            assert canvas["project_id"] == self.project and canvas["run_id"] == self.run_id
            drawn = _index([r for f in canvas["floors"] for r in f["rooms"]], "room_id")
            assert drawn.keys() == self.source.keys()
            for key, room in drawn.items():
                assert room["room_code"] == self.source[key]["room_code"]
                assert room["net_area_m2"] == self.measured[key]["net_m2"]
                # Canvas rounds the design area to two decimal places. Net area is a separate quantity.
                assert room["area_m2"] == pytest.approx(float(self.source[key]["area_sqm"]), abs=0.011)
            self.evidence["net_by_code_m2"] = {r["room_code"]: r["net_area_m2"] for r in drawn.values()}

        with self.stage("3D"):
            assert viewer["project_id"] == self.project
            assert viewer["lineage"]["design_run_id"] == self.run_id
            assert viewer["lineage"]["spec_id"] == self.spec_id
            spaces = _index(scene["spaces"], "room_id")
            assert spaces.keys() == drawn.keys()
            for key, space in spaces.items():
                assert space["code"] == drawn[key]["room_code"]
                assert space["area_sqm"] == round(float(self.source[key]["area_sqm"]), 3)
            fixtures = _index(self.results["sanitary"]["fixtures"], "fixture_id")
            assert _index(viewer["layers"]["fixtures"], "id").keys() == fixtures.keys()
            self.evidence["fixtures"] = len(fixtures)

        with self.stage("BOQ"):
            assert _index(boq["items"], "id") == self.priced
            assert self.priced.keys() == await ids(BOQItem)
            assert boq["item_count"] == len(self.priced)
            assert boq["grand_total_thb"] == pytest.approx(float(self.summary["boq_grand_total_thb"]), abs=0.005)
            finishes = [r for r in self.results["boq"]["items"] if r["kind"] == "floor_finish"]
            assert len(finishes) == len(self.source)
            by_id = _index(finishes, "item_id")
            for key, room in drawn.items():
                item = by_id[f"BOQ-ARCH-FLOOR-{key}"]
                assert item["quantity_evidence_id"] == f"boq.floor_finish.{key}"
                assert item["quantity_trace"] == {key: item["quantity"]}
                assert item["quantity"] == pytest.approx(room["area_m2"] * 1.05, abs=0.011), key
            self.evidence["priced_thb"] = boq["grand_total_thb"]

    def prices(self, code, rows, status):
        """Bind each schedule to exactly its priced Run lines, including multiplicity."""
        sections = {
            "BOQ-ARCH": {"architecture"}, "BOQ-CONC": {"civil", "structural"},
            "BOQ-DW": {"door_window"}, "BOQ-ELEC": {"electrical"}, "BOQ-SAN": {"sanitary"},
        }
        expected = Counter(
            (r["discipline"], r["price_snapshot"]["quantity_evidence_id"])
            for r in self.priced.values() if r["discipline"] in sections[code]
        )
        assert Counter((r["discipline"], r["quantity_evidence_id"]) for r in rows) == expected
        assert status == ("PASS" if expected else "PRICE_PENDING")
        self.evidence.setdefault("pricing", {})[code] = {"status": status, "priced_rows": len(rows)}

    def registry(self, available):
        with self.stage("Registry"):
            active = check_delivery_registry(available)
            self.files = {code: {"status": "BLOCKED"} for code in sorted(active)}

    def documents(self, ids, files, metadata, ledger):
        with self.stage("Documents"):
            active_ids = [ids[code] for code in self.files if code in ids]
            assert len(set(active_ids)) == len(active_ids)
            failures = []
            for code in self.files:
                try:
                    entry = metadata[code]
                    manifest = entry["house_manifest"]
                    assert entry["document_code"] == code
                    assert manifest["design_run_id"] == self.run_id
                    assert manifest["spec_id"] == self.spec_id and manifest["project_id"] == self.project
                    summary = entry["house_ledger_summary"]
                    assert summary["ledger_hash"] and manifest["ledger_hash"] == summary["ledger_hash"]
                    for field in ("floors", "rooms", "boq_items"):
                        assert summary["counts"][field] == self.evidence[field], field
                    rooms = _index(manifest["source_snapshots"]["architecture_rooms"], "room_id")
                    assert rooms.keys() == self.source.keys()
                    for key, room in rooms.items():
                        assert room["floor_id"] == self.source[key]["floor_id"]
                        assert room["area_m2"] == pytest.approx(float(self.source[key]["area_sqm"])), key
                    doc, = (d for d in manifest["documents"] if d["doc_code"] == code)
                    assert doc["export_id"] == ids[code] and doc["status"] == "generated"
                    digest = sha256(files[code]).hexdigest()
                    assert doc["file_hash_sha256"] == digest
                    # Optional CAD is checked for delivery and lineage, never drawing approval.
                    if code != "FLR-PLAN-DXF":
                        assert ledger[code]["status"] == "PASS", ledger[code]["detail"]
                    self.files[code] = {"status": "PASS", "id": ids[code], "sha256": digest}
                except (AssertionError, KeyError, TypeError, ValueError) as exc:
                    self.files[code] = {"status": "FAIL", "id": ids.get(code)}
                    exc.add_note(f"{self.case} {code} on {self.run_id}")
                    failures.append(exc)
            if failures:
                raise ExceptionGroup("Brief document mismatches", failures)

    def report(self):
        if self.pending:
            self.stages[self.pending] = "FAIL"
        receipt = dict(case=self.case, project=self.project, spec=self.spec_id, run=self.run_id,
                       sha=os.getenv("GITHUB_SHA"), stages=self.stages, evidence=self.evidence, files=self.files)
        heading = f"### {self.case} · Brief API · {self.run_id or 'no completed Run'}"
        rows = [heading, "", "| Stage | Result |", "|---|---|"]
        rows.extend(f"| {name} | {status} |" for name, status in self.stages.items())
        rows.extend(f"| {code} | {data['status']} |" for code, data in self.files.items())
        for code, price in sorted(self.evidence.get("pricing", {}).items()):
            rows.append(f"| {code} price · {price['priced_rows']} priced rows | {price['status']} |")
        table = "\n".join(rows) + "\n\n"
        if self.directory:
            self.directory.mkdir(parents=True, exist_ok=True)
            path = self.directory / f"brief-delivery-{self.case}"
            path.with_suffix(".json").write_text(json.dumps(receipt, indent=2), encoding="utf8")
            path.with_suffix(".md").write_text(table, encoding="utf8")
        if summary := os.getenv("GITHUB_STEP_SUMMARY"):
            with open(summary, "a", encoding="utf8") as out:
                out.write(table)
