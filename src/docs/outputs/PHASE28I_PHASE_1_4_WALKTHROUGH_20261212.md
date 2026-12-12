# SCAFFOLD Phase 1–4 Walkthrough สำหรับ AI

ฐานทดสอบ `069fdff6ba14145368bdab12fc8c5606b6ae2668` บน `codex/phase28-engineer-ready-cad` อ่าน [Handoff](PHASE28I_PHASE_1_4_HANDOFF_20261212.md) ก่อนแก้โค้ด

## 1. ตรวจเร็วโดยใช้ไฟล์จริง

รันจาก checkout เดิม คำสั่งนี้อ่านหลักฐานที่บันทึกไว้และคำนวณ SHA จากไฟล์ใน `scratch/` โดยไม่ต้องเปิด DB หรือ Lapin ใหม่

```powershell
Set-Location -LiteralPath 'D:/Linux_Work/SCAFFOLD_canvas_detail'
git rev-parse HEAD
git status --short --untracked-files=no
git diff --cached --name-only

$evidence = 'scratch/acceptance-runs/phase28i-closure-20261210'
py -3 -B -c 'import sys; sys.path.insert(0, sys.argv[1]); import audit_final_phase_release as a; cases, issued = a.check_issue(); print("ISSUE", issued); print("COLD", a.check_cold(cases))' $evidence
if ($LASTEXITCODE) { throw 'Retained Phase 1–4 evidence check failed' }
```

ผลของชุดฐานคือ `192` standalone, `114` standalone PDF/A, `36` role PDF/A, `18` ZIP, `42` native pair checks และ `315` byte matches จาก `9` processes ใช้ `check_issue()` และ `check_cold()` ตามคำสั่ง ส่วน entry point ทั้งไฟล์รวมการตรวจ HEAD ก่อนรวมโค้ดที่บันทึกไว้สำหรับการปล่อยรุ่นเดิม เมื่อไฟล์หลักฐานหาย ให้ใช้ `NEEDS_EVIDENCE` และเรียกคืนหลักฐานหรือออกไฟล์จาก Run จริงอีกครั้ง

ทดสอบตัวตรวจไฟล์ด้วย PDF จริงของ East และตัวอย่างที่เปลี่ยนหนึ่งไบต์ในหน่วยความจำ ควรได้ `PASS original` และ `EXPECTED_FAIL changed byte`

```powershell
@'
from hashlib import sha256
import json
from pathlib import Path

root = Path("scratch/acceptance-runs/phase28i-closure-20261210/dec12-final-coordinated-delivery")
case = "T4_east_60sqw"
receipt = json.loads((root / "acceptance_summary.json").read_bytes())["cases"][case]["exports"]["E4"]
document = (root / case / "E4.pdf").read_bytes()

def matches(data):
    return len(data) == receipt["bytes"] and sha256(data).hexdigest() == receipt["sha256"]

assert matches(document), "FAIL original E4"
changed = bytearray(document)
changed[len(changed) // 2] ^= 1
assert not matches(changed), "FAIL detector accepted changed bytes"
print("PASS original")
print("EXPECTED_FAIL changed byte")
'@ | py -3 -B -
if ($LASTEXITCODE) { throw 'E4 byte control failed' }
```

สำหรับงานปรับภาพหรือจัดแผ่น ให้รันหก smoke tests นี้ก่อนชุดใหญ่ แล้วเทียบไฟล์จริงตามหัวข้อ 2 คำสั่งใช้จากราก checkout โดยมี Python 3.11 และ local test dependencies

```powershell
$env:PYTHONPATH = 'scratch/.venv/phase28i-workspace-py311-deps;src/backend;.'
$tests = @(
  'src/backend/tests/unit/test_phase3_4_bim_and_sheets.py'
  'src/backend/tests/services/test_phase27_sanitary_route_model.py::test_room_route_label_checks_alternate_lanes_when_its_anchor_is_congested'
  'src/backend/tests/services/test_phase27_sanitary_route_model.py::test_pipe_plan_draws_source_geometry_and_bar_at_the_printed_scale'
)
py -3 -B -m pytest -q --tb=short --show-capture=no -p no:cacheprovider @tests
if ($LASTEXITCODE) { throw 'BIM and print smoke failed' }
```

## 2. เปิดเคสและไฟล์ตามจุดที่แก้

ใช้ `scratch/acceptance-runs/phase28i-closure-20261210` เป็นรากของเส้นทางหลักฐาน คอลัมน์ Run ID แสดงตัวนำหน้า ทะเบียนไฟล์ระบุ UUID เต็มกับ SHA ของทุกไฟล์ [ทะเบียนชุดส่งออก](../../../scratch/acceptance-runs/phase28i-closure-20261210/dec12-final-coordinated-delivery/acceptance_summary.json) · [หน้ารวมภาพก่อนแก้](../../../scratch/acceptance-runs/phase28i-closure-20261210/dec12-final-coordinated-visual)

| เคส | Run ID | เปิดก่อนและดูอะไร |
|---|---|---|
| `T1_two_storey_hip30` | `7e4b62bb` | A‑00, A7 และ IFC ดูปั้นหยา 30° สี่ผืนและหลังคาโรงจอด 5° เปิด SN‑01 ดูเส้นชี้เว้นตัวเลขและรหัสสุขภัณฑ์ |
| `T2_single_storey_gable` | `fcb2af46` | E4 ดู 33 เต้ารับในชั้นเดียวและสัญลักษณ์สองด้านของผนังร่วม เปิด A2 และ A‑12 ดูหน้าจั่ว 25° ที่ปิดครบและตรวจจำนวนหน้าตามบ้านชั้นเดียว |
| `T3_north_50sqw` | `94500de5` | FLR-PLAN, A6, A‑12 และ E3 ดูบ้านจั่ว 25° บนแปลงแคบ ทางเดิน ชั้นบน และป้ายในห้องแคบ |
| `T4_east_60sqw` | `1f669d88` | เคสหลักสำหรับเทียบ A‑12 ทั้งสองหน้าและ A6 แนวผ่านบันได เปิด E3/E4 ดูห้อง ป้าย สวิตช์ และเมนชั้น 1 ชุดหกหลังนี้ใช้ปั้นหยา 25° ส่วนเงื่อนไขของ East งบ 2.5 ล้านอยู่ในทะเบียน E‑202 แยก |
| `T5_attached_carport` | `acb3bc7e` | เปิด IFC, A2/A6 และภาพด้านหน้า/หลัง ตรวจปั้นหยา 25° โรงจอดเปิดข้างหลังคา 5° และช่องรถตามแนวที่วัด |
| `T6_modern_parapet` | `90902318` | เปิดภาพหน้ากับหลัง A6 และ A7 ผืนเพิง 5° ต้องต่อเนื่องและจุดสูงสุดใน IFC อยู่ต่ำกว่าใต้ครอบพาราเพต 352 มม. ในเคสนี้ |

ลิงก์เปิดตรง [East A‑12](../../../scratch/acceptance-runs/phase28i-closure-20261210/dec12-final-coordinated-delivery/T4_east_60sqw/A-12.pdf) · [East A6](../../../scratch/acceptance-runs/phase28i-closure-20261210/dec12-final-coordinated-delivery/T4_east_60sqw/A6.pdf) · [T2 E4](../../../scratch/acceptance-runs/phase28i-closure-20261210/dec12-final-coordinated-delivery/T2_single_storey_gable/E4.pdf) · [T1 SN‑01](../../../scratch/acceptance-runs/phase28i-closure-20261210/dec12-final-coordinated-delivery/T1_two_storey_hip30/PIPE-LAYOUT.pdf) · [T6 A6](../../../scratch/acceptance-runs/phase28i-closure-20261210/dec12-final-coordinated-delivery/T6_modern_parapet/A6.pdf) · [T6 ภาพหน้ากับหลัง](../../../scratch/acceptance-runs/phase28i-closure-20261210/dec12-final-coordinated-visual/T6_modern_parapet/board-3.jpg)

## 3. เกณฑ์ผ่านหรือตกและตำแหน่งหลักฐาน

เกณฑ์ต่อไปนี้เป็นข้อรับงาน Local ของ SCAFFOLD วัดที่ขนาดพิมพ์จริงและใช้ค่าจาก Run ที่ออกจริง ตัวเลขรายเคสด้านล่างเป็นค่าของ Run ฐาน

| จุดตรวจ | PASS | FAIL | หลักฐานที่เปิด |
|---|---|---|---|
| ทรงบ้านและบันได | IFC4, A6, A7 และภาพใช้ roof family, ผืน, slope และระดับเดียวกัน A‑12 ของบ้านสองชั้นแสดงหนึ่งช่อง สองช่วง 17 ลูกตั้ง × 176.47 มม. ในห้าเคสนี้ | รูปทรงสลับชนิด ช่องจั่วเปิดทั้งที่โมเดลปิด ผืนหลังคาหาย บันไดซ้ำ หรือจำนวนขั้นและระดับในภาพต่างจาก IFC/Run | [IFC geometry](../../../scratch/acceptance-runs/phase28i-closure-20261210/dec12-final-coordinated-delivery/independent-issued-house-geometry.json) · [A2/A6 เทียบ CAD](../../../scratch/acceptance-runs/phase28i-closure-20261210/dec12-complete-electrical-panel-verified/independent-actual-section-elevation-cad-pdf.json) |
| ผังและการชน | เส้นทางผ่านห้องและประตูใช้งานได้ เปิดไฟล์ `.lapin` ของ IFC ที่มี SHA เดียวกับ ZIP ตรวจหน้าต่าง/ประตูกับเสา คานหรือสมาชิก/ตอม่อกับบันได และราวกับผนัง เสา คานหรือสมาชิก ทั้ง 42 คู่ในฐานให้ศูนย์ | ทางเดินถูกเฟอร์นิเจอร์บัง สมาชิกผ่าบันได ผลชนเป็นบวก หรือใช้ IFC คนละ SHA | [ไฟล์ Lapin และผลตรวจ](../../../scratch/acceptance-runs/phase28i-closure-20261210/dec12-complete-electrical-panel-lapin) · [ทางเดินและวงเปิดประตู](../../../scratch/acceptance-runs/phase28i-closure-20261210/dec12-final-coordinated-delivery/dec12-final-issued-furniture-and-use-paths.json) |
| กระดาษและตัวอักษร | มิติพิมพ์ = มิติโมเดล ÷ ตัวหารสเกล เช่น D01 ของ T6 ขนาด 900 × 2,100 มม. ที่ 1:50 ต้องเป็น 18 × 42 มม. รูปตัด A‑24 ขนาด 100 × 100 มม. ที่ 1:10 ต้องเป็น 10 × 10 มม. ข้อความสรุปปกและเนื้อการ์ด A‑11 ใช้ 11.5 pt มิติและสเกลการ์ดใช้ 10.5 pt | สเกลประกาศต่างจากที่วัด ตัวหนังสือชนเส้น/ตัวหนังสือ ถูกตัด หรือยื่นพ้นพื้นที่จัดสรร | [ผลวัด A‑11/A‑24](../../../scratch/acceptance-runs/phase28i-closure-20261210/dec12-final-coordinated-delivery/independent-a11-a24-printed-scales.json) · [สเกลบาร์และรหัสช่องเปิด](../../../scratch/acceptance-runs/phase28i-closure-20261210/dec12-final-coordinated-delivery/independent-issued-paper-coordination.json) |
| ไฟฟ้า | ID, ห้อง, ผนัง, ทิศ และวงจรตรงกันใน E3/E4/CAD/IFC/SLD/Load Schedule ตามประเภท แอร์ 17 เครื่องรวม 6 หลังหันเข้าห้องของตัวเอง มีลูกย่อยแยก เต้ารับ 253 จุดหันเข้า สวิตช์ปกติ 74 จุดมีผนังรองรับ ตรวจ 134 ความสัมพันธ์สวิตช์–ดวงโคมรวมบันได | แอร์หรือเต้ารับหันผิดห้อง เส้น E3 ทับวงเปิดประตู เลขวงจรหรือเบรกเกอร์คลาด ตู้เมน 1 เฟสซ้ำหรือย้ายชั้น หรือนับอุปกรณ์ในแผ่นต่างจากตาราง | [ผลตรวจไฟและรหัสวงจร](../../../scratch/acceptance-runs/phase28i-closure-20261210/dec12-complete-electrical-paper-coordination-audit.json) · [ผล E‑202](../../../scratch/acceptance-runs/phase28i-closure-20261210/dec12-final-north-east-e202-readback.json) |
| สุขาภิบาล | ปั๊มแต่ละหลังอยู่นอก footprint แนวท่อและหมายเลขเจ้าของตรง Run ฐาน SN‑01 ทั้ง 22 หน้ามีศูนย์คำถูกเส้นชี้ตัด แนวท่อพิมพ์ 910 เส้นและรหัสเดิมอยู่ครบ | ปั๊มเข้าอาคาร ย้ายแนวหรือรหัสเมื่อจัดแผ่นอย่างเดียว เส้นชี้ตัดข้อความ หรือเติมระดับท้องท่อที่ต้นทางยังไม่มี | [แนวท่อก่อน–หลัง](../../../scratch/acceptance-runs/phase28i-closure-20261210/dec12-final-coordinated-delivery/independent-sanitary-source-and-print.json) · [ตัวอย่าง SN‑01 ขนาดอ่าน](../../../scratch/acceptance-runs/phase28i-closure-20261210/dec12-t1-sn01-printed-leader-crop.png) |
| สารบัญและชุดผู้รับ | PDF `A-00.pdf` รวมปก A‑00 และสารบัญ A‑01 สารบัญ standalone ตรง 32 รายการต่อ Run สารบัญ Owner/Engineer/Contractor ตรง manifest ของแต่ละ ZIP มี IFC ของ Run เดียวกัน และหลักฐาน Contractor ล็อกก่อนลงนามแล้วเปิดหลังลงนามใน Local | รายการผีหรือตกหล่น ชื่อซ้ำ ขนาดหรือ SHA ต่าง ZIP มีไฟล์คนละ Run หรือ Contractor ข้ามสิทธิ์/สถานะอนุมัติ | [ทะเบียนและผลอ่าน ZIP จริง](../../../scratch/acceptance-runs/phase28i-closure-20261210/dec12-final-coordinated-delivery/independent-exact-paper-packages-all-six.json) |
| PDF/A, BOQ และความนิ่ง | veraPDF 1.30.4 โปรไฟล์ PDF/A‑2b ฐานมี 19 standalone PDFs ต่อหลัง และ 2 PDF ตรวจแยกต่อ ZIP BOQ‑DW มี cased opening 0 แถว ยอดราคาที่มีราคา drift 0.00 บาท และบอกขอบเขตยอดเมื่อมีรายการรอราคา T1/T4/T6 ตรงกันรอบละ 35 ไฟล์ × 3 รอบ | validator ไม่ผ่าน ไฟล์สลับรุ่น ราคาหรือจำนวนเปลี่ยนจากการจัดภาพอย่างเดียว ราคาไม่ครบแต่พิมพ์เป็นยอดรวมบ้าน หรือ revision เดียวกันกับ Run เดียวกันให้ bytes ต่างกัน | [ผล BOQ](../../../scratch/acceptance-runs/phase28i-closure-20261210/dec12-final-coordinated-delivery/independent-issued-boq.json) · [ผล cold](../../../scratch/acceptance-runs/phase28i-closure-20261210/dec12-final-coordinated-cold-supervisor.log) |

**คำตัดสิน** `PASS` เมื่อเปิดหลักฐานของ revision และ Run ที่ทดสอบครบ `FAIL` เมื่อยืนยันจุดผิดโดยระบุไฟล์ หน้า รหัส ค่าที่คาด และค่าที่พบ `NEEDS_EVIDENCE` เมื่อขาดหลักฐานที่จำเป็น เช่น เปิดไฟล์ native ไม่ได้, DB ยังไม่พร้อม, หรือข้อมูลติดตั้งยังขาด

## 4. เลือกชุดตรวจหลังแก้ตามผลกระทบ

| สิ่งที่แก้ | ตรวจทันที | ก่อนสรุปพร้อมส่ง |
|---|---|---|
| มุมกล้อง สี น้ำหนักเส้น ภาพปกหรือ A‑12 | รันหก smoke tests เทียบภาพจาก Run เดียวกัน เปิด T1/T4/T6 และ T2 เมื่อมีผลต่อหน้าจั่วหรือพื้นที่จำกัด | แสดงภาพก่อน–หลังที่เทียบมุมและแผ่นได้ ยืนยัน IFC, BOQ, ทรงหลังคาและจำนวนขั้นด้วยหลักฐานของไฟล์ที่เกี่ยวข้อง |
| จัดข้อความ มิติ ตารางหรือสเกล | เปิด PDF ที่ขนาดพิมพ์ เช็ก text/ink collision, หน่วย, สเกลบาร์, จำนวนและรหัส ตรวจกับ CAD ที่ Run เดียวกัน | ออก PDF ที่ได้รับผล ตรวจ veraPDF และออกรายการ ZIP ที่บรรจุ PDF นั้น แล้วตรวจชื่อไฟล์ ขนาด และ SHA |
| เปลี่ยน source, CAD renderer, model writer, Brief หรือการส่งออก | สร้าง New Run ผ่านเส้นทางปกติ ใช้เกณฑ์ Phase ที่ได้รับผลและเคสเดิม เก็บความผิดจากไฟล์จริงก่อนแก้ | รันกลุ่มที่เกี่ยวข้องกับ Original Batch B, North/East, DB, Lapin/ZIP, PDF/A และ cold replay ตามขอบเขตที่เปลี่ยน หลักฐานเต็มใช้ชุดหกหลัง |

สำหรับการเทียบภาพระหว่าง revision คาดว่า bytes ของ PDF และ PNG ที่ตั้งใจเปลี่ยนจะแตกต่าง ใช้ไฟล์ที่ออกใหม่ตรวจ geometry, IDs, ปริมาณ, ค่าในรายงาน และขอบเขตส่งมอบ การเทียบ cold bytes ใช้ revision, Run, ตัวเลือก export และเอกสารชุดเดียวกัน

### ไล่สาเหตุเมื่อเจอผลแดง

1. เปิด manifest และตรวจ Run ID ก่อนแก้ ถ้า ZIP หรือภาพมาจากอีก Run ให้ออกชุดเทียบที่ตรงรุ่น เมื่อพบค่าผิดใน snapshot ให้แก้ที่ producer แล้วทดสอบผ่าน Brief → Run
2. ถ้า snapshot ถูกและผิดในแผ่นเดียว ให้ตรวจพิกัดบนกระดาษหรือเส้นชี้ก่อนแก้ renderer วัดหน้าเดิมหลังแก้ ยืนยันค่ามิติและ ID เดิม แล้วไล่ไปถึง ZIP ที่ผู้ใช้ดาวน์โหลด
3. ถ้าหน้าตาผ่านแต่ source hash, IFC, ตารางหรือ BOQ ต่าง ให้ถือเป็น regression ของข้อมูล ใช้ diff แบบ semantic พร้อมหลักฐานจากไฟล์สองรุ่น
4. เก็บผลซ้ำโดยใช้ `revision | Run ID | ไฟล์/หน้า/วิว | SHA‑256 | คาดหวัง | พบจริง | ผล | หลักฐาน` บันทึกเงื่อนไขที่ขาดตรงจุดที่ตรวจเมื่อยังไม่มี DB, native process หรือข้อมูลสนาม

## 5. ผลที่บันทึกไว้กับขอบเขตที่ใช้ได้

- [Canonical smoke 138](../../../scratch/acceptance-runs/phase28i-closure-20261210/dec12-final-integrated-smoke.xml), [ไฟฟ้าและ Batch B 122](../../../scratch/acceptance-runs/phase28i-closure-20261210/dec12-final-electric-and-batch-b.xml), [North/East 92](../../../scratch/acceptance-runs/phase28i-closure-20261210/dec12-cover-foundation-regressions/NorthEast/live_27_audit.xml), [สุขาภิบาล 56](../../../scratch/acceptance-runs/phase28i-closure-20261210/dec12-final-pipe-callout-typed-regressions.xml), [BriefChat 8](../../../scratch/acceptance-runs/phase28i-closure-20261210/dec12-final-coordinated-brief-ui.log) และ [3 เฟส](../../../scratch/acceptance-runs/phase28i-closure-20261210/dec12-three-phase-panel-detail.xml) เป็นกลุ่มที่อาจทับซ้อนกัน
- DB รอบเดิมใช้ PostgreSQL 16 Local พอร์ต `55492` การตรวจตอนจัด Handoff พบว่าพอร์ตนี้ยังไม่ตอบ จึงใช้หลักฐานที่บันทึกและชุด smoke ที่ไม่ต้องเปิด DB เมื่อต้องออก Run ใหม่ให้ยืนยันเครื่อง Local และแยก DB ทดสอบก่อนเริ่ม
- ผลเปิด IFC และตรวจชนครอบคลุมคู่ที่ระบุ แบบมีสถานะ preliminary ข้อมูลที่ยังรอ ได้แก่ ความสูงติดตั้งบางจุด ระดับท้องท่อ พิกัดสนาม และขนาด/พิกัดตู้ไฟจริงตามที่ระบุรายแผ่น
