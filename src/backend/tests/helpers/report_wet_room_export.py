"""Inspect source-owned numeric ink in actual downloaded wet-room DXF views."""
from __future__ import annotations

import io
import json
import math
from typing import Any
import zipfile

import ezdxf

from app.services.generators.cad_rendered_drafting_gate import _model_metrics
from tests.helpers.report_rcp_cad import data, markers


def verify_downloaded_wet_room_dimensions(content: bytes) -> list[dict[str, Any]]:
    records = []
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        contract = json.loads(archive.read("proofs/cad_package_contract.json"))
        manifest = json.loads(archive.read("manifest.json"))
        file, = [row for row in contract["files"] if row["discipline"] == "sanitary"]
        document = ezdxf.read(io.StringIO(archive.read(file["file_name"]).decode("utf-8")))
        summary, = [row for row in manifest["cad_package_contract"]["discipline_files"]
                    if row["file_name"] == file["file_name"]]
        summaries = {row["sheet_id"]: row for row in summary["sheets"]}
        sheets = [row for row in file["sheets"] if row["model_kind"] == "wet_room_detail"]
        assert sheets, "WET_EXPORT_DETAILS_EMPTY"
        for sheet in sheets:
            identity = sheet["sheet_id"]
            source = ezdxf.read(io.StringIO(archive.read(f"dxf/floor-{sheet['floor_number']}.dxf").decode("utf-8")))
            owners = {tag for entity in source.modelspace().query("LWPOLYLINE")
                      if entity.dxf.layer == "A-ROOM" and data(entity).get("room_id") == sheet["viewport_crop_source_id"]
                      for tag in markers(entity) if tag.startswith("object-")}
            assert len(owners) == 1, ("WET_EXPORT_DIMENSION_OWNER", identity, owners)
            owner, = owners
            expected = {f"room-{owner.removeprefix('object-')}-{axis}" for axis in ("width", "length")}
            originals = {data(entity).get("dim_id"): entity for entity in source.modelspace().query("DIMENSION")}
            dimensions = [entity for entity in document.modelspace().query("DIMENSION")
                          if data(entity).get("cad_sheet_id") == identity]
            ids = [data(entity).get("dim_id") for entity in dimensions]
            assert set(ids) == expected and len(ids) == 2, ("WET_EXPORT_DIMENSION_INVENTORY", identity, ids, expected)
            viewport, = [entity for entity in document.layout(identity).query("VIEWPORT")
                         if entity.dxf.id > 1 and entity.dxf.status > 0]
            scale = viewport.dxf.view_height / viewport.dxf.height
            assert scale == 25. and summaries[identity]["viewport_scale"] == "1:25", ("WET_EXPORT_SCALE", identity, scale)
            for entity in dimensions:
                dim_id = data(entity)["dim_id"]
                assert math.isclose(entity.get_measurement(), originals[dim_id].get_measurement(), rel_tol=0, abs_tol=1e-6), (
                    "WET_EXPORT_DIMENSION_VALUE", identity, dim_id)
                style = document.dimstyles.get(entity.dxf.dimstyle)
                assert style.dxf.dimscale == scale and style.dxf.dimtxt >= 2.5, ("WET_EXPORT_DIMENSION_STYLE", identity, dim_id)
            metrics = _model_metrics(document, summaries[identity], {})
            critical = ("dimension_geometry_collision_count", "collision_pair_count", "small_text_count",
                        "leader_overlap_count", "leader_self_intersection_count", "leader_text_clearance_violation_count",
                        "parallel_leader_ink_violation_count", "viewport_clipped_entity_count", "paper_clipped_entity_count")
            failures = {key: metrics[key] for key in critical if metrics[key] != 0}
            assert failures == {}, ("WET_EXPORT_ACTUAL_INK", identity, failures)
            records.append({"sheet_id": identity, "source_room_id": sheet["viewport_crop_source_id"],
                            "dimension_ids": sorted(ids), "actual_scale": scale, "critical_failures": failures})
    return records
