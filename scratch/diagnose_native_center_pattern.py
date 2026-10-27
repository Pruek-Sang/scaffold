"""Compare native CENTER grid strokes with a source-phase hypothesis; diagnostic only."""
from __future__ import annotations

import io
import json
import math
from pathlib import Path
import zipfile

import ezdxf
import pymupdf

from app.services.generators.cad_native_scale_proof import _clip_linear_edge


ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "scratch/phase28i-grid-final-package-20261027/test_actual_full_dxf_delivers_0/package.zip"
NATIVE = ROOT / "scratch/acceptance-runs/grid-clearance-native-20261027"


def main() -> None:
    with zipfile.ZipFile(PACKAGE) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        for discipline, sheet_id, pdf_name in (("electrical", "E-201-Z02", "e-electrical-layouts.pdf"),
                                                ("sanitary", "P-211", "p-sanitary-layouts.pdf")):
            contract = next(item for item in manifest["cad_package_contract"]["discipline_files"]
                            if item["discipline"] == discipline)
            sheet = next(item for item in contract["sheets"] if item["sheet_id"] == sheet_id)
            doc = ezdxf.read(io.StringIO(archive.read(contract["file_name"]).decode("utf-8")))
            layout = doc.layout(sheet_id)
            view = next(v for v in layout.query("VIEWPORT") if v.dxf.id > 1 and v.dxf.status > 0)
            scale = view.dxf.view_height / view.dxf.height
            bar = min(layout.query('LWPOLYLINE[layer=="X-SCBAR"]'), key=lambda e: min(x for x, _ in e.get_points("xy")))
            bar_origin = min(x for x, _ in bar.get_points("xy")), min(y for _, y in bar.get_points("xy"))
            center = view.dxf.center
            bounds = (center.x-view.dxf.width/2, center.y-view.dxf.height/2,
                      center.x+view.dxf.width/2, center.y+view.dxf.height/2)
            transform = view.get_transformation_matrix()
            with pymupdf.open(NATIVE / pdf_name) as pdf:
                page = pdf[contract["sheets"].index(sheet)]
                ppm = 72/25.4
                drawings = page.get_drawings()
                bar_drawings = [d["rect"] for d in drawings if d.get("layer") == "X-SCBAR" and
                                d["type"] in {"s", "fs"} and len(d["items"]) == 1 and
                                d["items"][0][0] in {"re", "qu"} and d["rect"].width > ppm and
                                d["rect"].height > ppm]
                bar_native = min(bar_drawings, key=lambda r: r.x0)
                dx = bar_native.x0/ppm-bar_origin[0]
                dy = page.rect.height/ppm-bar_native.y1/ppm-bar_origin[1]
                for entity in doc.modelspace().query("LINE"):
                    if "GRID" not in entity.dxf.layer or entity.dxf.layer not in sheet["active_layers"]:
                        continue
                    if str(entity.dxf.get("linetype", "BYLAYER")).upper() not in {"BYLAYER", "CENTER"}:
                        continue
                    a, b = (transform.transform(point) for point in (entity.dxf.start, entity.dxf.end))
                    full = ((a.x, a.y), (b.x, b.y))
                    visible = _clip_linear_edge(*full, bounds)
                    if visible is None or math.dist(*visible) < 5:
                        continue
                    length = math.dist(*visible)
                    direction = ((visible[1][0]-visible[0][0])/length, (visible[1][1]-visible[0][1])/length)
                    offset = sum(direction[i]*(visible[0][i]-full[0][i]) for i in range(2))
                    intervals = []
                    for drawing in drawings:
                        if drawing.get("layer") != entity.dxf.layer:
                            continue
                        for item in drawing["items"]:
                            if item[0] != "l":
                                continue
                            points = tuple((p.x/ppm-dx, page.rect.height/ppm-p.y/ppm-dy) for p in item[1:3])
                            if max(abs(direction[0]*(p[1]-visible[0][1])-direction[1]*(p[0]-visible[0][0]))
                                   for p in points) > .05:
                                continue
                            lo, hi = sorted(sum(direction[i]*(p[i]-visible[0][i]) for i in range(2)) for p in points)
                            lo, hi = max(lo, 0.), min(hi, length)
                            if hi-lo > .05:
                                intervals.append((lo, hi))
                    intervals.sort()
                    print(json.dumps({"scope": "HYPOTHESIS_ONLY", "sheet": sheet_id,
                                      "handle": entity.dxf.handle, "scale": scale,
                                      "source_full_mm": math.dist(*full), "visible_offset_mm": offset,
                                      "visible_length_mm": length, "native_count": len(intervals),
                                      "native_first": intervals[:8], "native_last": intervals[-3:]}))


if __name__ == "__main__":
    main()
