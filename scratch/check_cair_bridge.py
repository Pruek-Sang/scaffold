"""Quick verification of CAIR bridge implementation."""
import json
import sys

sys.path.insert(0, r"D:\Linux_Work\SCAFFOLD\src\backend")

from app.services.artifacts.artifact_bundle import ArtifactBundle
from app.services.artifacts.cair_to_generator import cair_from_dict, cair_to_generator_input

# 1. Test ArtifactBundle
b = ArtifactBundle(
    dxf_bytes=b"dxf",
    lsp_bytes=b"lsp",
    xlsx_bytes={"A": b"x"},
    pdf_bytes={"B": b"y"},
)
assert b.artifact_count == 4, f"Expected 4, got {b.artifact_count}"
assert b.total_size_bytes == 8, f"Expected 8, got {b.total_size_bytes}"  # 3+3+1+1=8
assert set(b.all_artifacts.keys()) == {"FLR-PLAN-DXF", "AUTOLISP", "A", "B"}

b2 = ArtifactBundle()
assert b2.artifact_count == 0
assert b2.total_size_bytes == 0
assert b2.all_artifacts == {}
print("ArtifactBundle: OK")

# 2. Load golden CAIR
d = json.load(
    open(
        r"D:\Linux_Work\SCAFFOLD\tests\golden\cases\thai_residential_small\expected_cair.json",
        encoding="utf-8",
    )
)
cair = cair_from_dict(d)
gi = cair_to_generator_input(cair)
print(f"CAIR: ir_version={cair.ir_version}, seed={cair.seed}")
print(f"GeneratorInput: rooms={len(gi.rooms)}, boq_items={len(gi.boq_items)}")

# 3. Verify room structure
for r in gi.rooms:
    keys = set(r.keys())
    for needed in ["room_id", "room_code", "floor_id", "floor_number", "width_m", "length_m", "area_sqm", "name"]:
        assert needed in keys, f"Room {r.get('room_id','?')} missing {needed}"
    assert r["width_m"] > 0, f"Room {r['room_id']} width_m <= 0"
print("Room structure: OK")

# 4. Verify calc_results structure
cr = gi.calc_results
for section in ["architecture", "electrical", "sanitary", "civil", "solar"]:
    assert section in cr, f"calc_results missing {section}"
print("calc_results structure: OK")

# 5. Verify boq_items format
for item in gi.boq_items:
    for field in ["discipline", "section", "description", "quantity", "unit", "unit_price_thb", "total_price_thb"]:
        assert field in item, f"BOQ item {item.get('item_id','?')} missing {field}"
print("BOQ items: OK")

# 6. Deterministic UUIDs
pid1 = str(gi.project_id)
drid1 = str(gi.design_run_id)
gi2 = cair_to_generator_input(cair)
assert str(gi2.project_id) == pid1, "project_id not deterministic"
assert str(gi2.design_run_id) == drid1, "design_run_id not deterministic"
print(f"Deterministic UUIDs: project_id={pid1}, design_run_id={drid1}")

# 7. Living room should have 5m x 4m from walls
living = [r for r in gi.rooms if r.get("room_type") == "living_room"]
assert len(living) == 1, f"Expected 1 living room, got {len(living)}"
lr = living[0]
assert lr["width_m"] == 5.0, f"Expected width_m=5.0, got {lr['width_m']}"
assert lr["length_m"] == 4.0, f"Expected length_m=4.0, got {lr['length_m']}"
print(f"Living room: {lr['width_m']}m x {lr['length_m']}m = {lr['area_sqm']}m^2")

# 8. has_solar and has_ev
assert gi.has_solar is False, "has_solar should be False"
assert gi.has_ev is False, "has_ev should be False"
print("has_solar/has_ev: OK (False)")

# 9. Full orchestrator test
from app.services.artifacts.artifact_orchestrator import ArtifactOrchestrator
import asyncio

orch = ArtifactOrchestrator()
bundle = asyncio.run(orch.render(cair))
assert bundle.dxf_bytes is not None and len(bundle.dxf_bytes) > 100
assert bundle.lsp_bytes is not None and len(bundle.lsp_bytes) > 0
assert len(bundle.xlsx_bytes) == 8
assert len(bundle.pdf_bytes) == 6
assert bundle.artifact_count == 16
assert bundle.total_size_bytes > 10000
print(f"Orchestrator: {bundle.artifact_count} artifacts, {bundle.total_size_bytes} bytes total")

# 10. Verify file headers
for doc_code, content in bundle.xlsx_bytes.items():
    assert content[:2] == b"PK", f"{doc_code} not a ZIP/XLSX file"
print("XLSX headers: OK")

for doc_code, content in bundle.pdf_bytes.items():
    assert content[:4] == b"%PDF", f"{doc_code} not a PDF file"
print("PDF headers: OK")

print("\n=== ALL CHECKS PASSED ===")
