"""Diagnostic only: measure source-grid ink in a local native replay."""
from __future__ import annotations

import io
import json
from pathlib import Path
import zipfile

import ezdxf
import pymupdf

from app.services.generators.cad_native_scale_proof import _native_wall_measurement


ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "scratch/phase28i-grid-final-package-20261027/test_actual_full_dxf_delivers_0/package.zip"
NATIVE = ROOT / "scratch/acceptance-runs/grid-clearance-native-20261027"


def main() -> None:
    with zipfile.ZipFile(PACKAGE) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        for discipline, identity, pdf_name in (
            ("electrical", "E-201-Z02", "e-electrical-layouts.pdf"),
            ("sanitary", "P-211", "p-sanitary-layouts.pdf"),
        ):
            contract = next(row for row in manifest["cad_package_contract"]["discipline_files"]
                            if row["discipline"] == discipline)
            sheet = next(row for row in contract["sheets"] if row["sheet_id"] == identity)
            page_index = contract["sheets"].index(sheet)
            document = ezdxf.read(io.StringIO(archive.read(contract["file_name"]).decode("utf-8")))
            layout = document.layout(identity)
            viewport = next(v for v in layout.query("VIEWPORT") if int(v.dxf.id) > 1 and int(v.dxf.status) > 0)
            source_bars = list(layout.query('LWPOLYLINE[layer=="X-SCBAR"]'))
            with pymupdf.open(NATIVE / pdf_name) as pdf:
                page = pdf[page_index]
                ppm = 72.0 / 25.4
                native_bars = [drawing["rect"] for drawing in page.get_drawings()
                               if drawing.get("layer") == "X-SCBAR" and drawing["type"] in {"s", "fs"}
                               and drawing.get("stroke_opacity", 1) >= .9
                               and drawing.get("color") not in {(1., 1., 1.), None}
                               and len(drawing["items"]) == 1
                               and (drawing["items"][0][0] == "re" or
                                    drawing["items"][0][0] == "qu" and drawing["items"][0][1].is_rectangular)
                               and drawing["rect"].width > ppm and drawing["rect"].height > ppm]
                native_bars.sort(key=lambda rect: rect.x0)
                result = _native_wall_measurement(document, viewport, sheet, page, source_bars, native_bars,
                                                  float(viewport.dxf.view_height) / float(viewport.dxf.height),
                                                  geometry_kind="GRID")
                print(json.dumps({"scope": "DIAGNOSTIC_NOT_GATE_NOT_ACCEPTANCE", **result}, indent=2))


if __name__ == "__main__":
    main()
