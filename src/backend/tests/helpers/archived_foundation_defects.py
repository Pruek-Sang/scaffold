"""Independently prove wrong-origin ink in immutable historical CAD packages."""
from hashlib import sha256
import io
import json
import math
from zipfile import ZipFile

import ezdxf


def _tags(entity):
    return [str(tag.value) for tag in entity.get_xdata("SCAFFOLD")] if entity.has_xdata("SCAFFOLD") else []


def assert_archived_foundation_defects(package, truth):
    """Return exact diagnosed negatives; do not derive expected geometry from the verdict."""
    assert truth["verdict"] == "FAIL"
    with ZipFile(io.BytesIO(package)) as archive:
        assert archive.testzip() is None
        manifest = json.loads(archive.read("manifest.json"))
        registry = manifest["drawing_set"]
        model = archive.read(registry["proofs"]["model"])
        assert sha256(model).hexdigest() == registry["proof_hashes"]["model"]
        footings = json.loads(model)["composition"]["footings"]["footings"]
        contract = json.loads(archive.read("proofs/cad_package_contract.json"))
        assert contract["coordinate_system"]["building_rotation_deg"] == 0
        body = archive.read("S-STRUCTURAL-PRELIM.dxf")
        delivered, = [row for row in manifest["cad_package_contract"]["discipline_files"]
                      if row["file_name"] == "S-STRUCTURAL-PRELIM.dxf"]
        assert sha256(body).hexdigest() == delivered["sha256"]
    document = ezdxf.read(io.StringIO(body.decode("utf-8-sig")))
    audit = document.audit()
    assert not audit.errors and not audit.fixes
    identities = {row["id"] for row in footings}
    assert len(identities) == len(footings) == 4
    contours = [e for e in document.modelspace() if "STRUCTURAL_FOOTING_SOURCE" in _tags(e)]
    labels = [e for e in document.modelspace() if "STRUCTURAL_FOOTING_LABEL" in _tags(e)]
    for collection in (contours, labels):
        assert len(collection) == len(identities)
        assert {next(t.split("=", 1)[1] for t in _tags(e) if t.startswith("footing_id="))
                for e in collection} == identities
    failed = {row["check"]: row for row in truth["checks"] if not row["pass"]}
    expected = set()
    for source in footings:
        identity = source["id"]
        outline, = [e for e in contours if f"footing_id={identity}" in _tags(e)]
        label, = [e for e in labels if f"footing_id={identity}" in _tags(e)]
        x,y,w,length = (source[key] for key in ("x_mm", "y_mm", "width_mm", "length_mm"))
        assert w == length == 1200
        actual = [tuple(float(v) for v in point) for point in outline.get_points("xy")]
        wrong = [(x-w/2,y-length/2), (x+w/2,y-length/2),
                 (x+w/2,y+length/2), (x-w/2,y+length/2)]
        correct = [(x,y), (x+w,y), (x+w,y+length), (x,y+length)]
        assert outline.dxftype() == "LWPOLYLINE" and outline.closed and not outline.has_arc
        assert len(actual) == 4 and all(math.dist(a,b) < 1e-8 for a,b in zip(actual, wrong, strict=True))
        assert label.dxftype() == "TEXT" and math.dist(tuple(label.dxf.insert)[:2], (x,y)) < 1e-8
        contour_key = f"S-STRUCTURAL-PRELIM.dxf:structural_footing_contour:{identity}"
        label_key = f"S-STRUCTURAL-PRELIM.dxf:structural_footing_label:{identity}"
        contour = failed[contour_key]["evidence"]
        assert contour["closed_straight"] and contour["maximum_corner_error_mm"] == 600
        assert [tuple(p) for p in contour["actual_corners_mm"]] == actual
        assert [tuple(p) for p in contour["expected_corners_mm"]] == correct
        anchor = failed[label_key]["evidence"]
        assert tuple(anchor["actual_anchor_mm"]) == (x,y)
        assert tuple(anchor["expected_anchor_mm"]) == (x+w/2,y+length/2)
        expected.update((contour_key, label_key))
    assert len(expected) == 8
    return expected
