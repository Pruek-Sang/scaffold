"""Run inside the server image: a DXF becomes a DWG that reopens with the same content.

Without an argument the drawing is made here and a damaged one is added, which must be left out.
With a CAD package from the server, convert its drawings again and show the time and size they add.
"""
import io
import json
import resource
import sys
import time
import zipfile

from app.services.generators import native_cad
from app.services.generators.cad_archive_integrity import MANIFEST_SCHEMA, check_archive_inventory


def sample():
    import ezdxf

    drawing = ezdxf.new("R2010", setup=True)
    drawing.layers.add("A-WALL", color=7)
    block = drawing.blocks.new("SC_DOOR")
    block.add_line((0, 0), (900, 0))
    block.add_attdef("TAG", (0, 100), dxfattribs={"height": 100})
    model = drawing.modelspace()
    model.add_lwpolyline([(0, 0), (4000, 0), (4000, 3000)], dxfattribs={"layer": "A-WALL"})
    model.add_text("ห้องนอน 1", dxfattribs={"height": 200}).set_placement((500, 500))
    model.add_blockref("SC_DOOR", (1000, 0)).add_auto_attribs({"TAG": "D1"})
    model.add_linear_dim(base=(0, -500), p1=(0, 0), p2=(4000, 0)).render()
    drawing.layouts.new("A-101").add_viewport((100, 100), (180, 180), (2000, 1500), 4000)
    text = io.StringIO()
    drawing.write(text)
    return {"manifest.json": b"{}", "A-ARCH.dxf": text.getvalue().encode("utf-8"), "BROKEN.dxf": b"not a drawing",
            native_cad.MODEL_PATH: json.dumps({"lineage": {"design_run_id": "image-check"}}).encode()}


if len(sys.argv) > 1:
    with zipfile.ZipFile(sys.argv[1]) as archive:
        bundle = {name: archive.read(name) for name in archive.namelist() if not name.startswith("native/")}
    broken = set()
else:
    bundle, broken = sample(), {"BROKEN"}
drawings = {name.rsplit("/", 1)[-1][:-4] for name in bundle if name.endswith(".dxf")}
started = time.monotonic()
native_cad.finalize_cad_inventory(bundle, {"schema": MANIFEST_SCHEMA})
seconds = time.monotonic() - started
trace = json.loads(bundle["native/trace.json"])
for row in trace:
    print(row["file"], row["status"], row.get("entities"), row.get("reason", ""))
copies = [body for name, body in bundle.items() if name.endswith(".dwg")]
print(f"{len(copies)} DWG copies, {sum(map(len, copies))} bytes, {seconds:.1f} s, "
      f"converter peak {resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss // 1024} MB")
assert {row["file"] for row in trace if row["status"] == "REOPENED"} == drawings - broken
assert {row["file"] for row in trace} == drawings and len(copies) == len(drawings - broken)
assert all(body.startswith(b"AC10") for body in copies)
assert not check_archive_inventory(json.loads(bundle["manifest.json"]), bundle)[1]
