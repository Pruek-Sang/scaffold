# SCAFFOLD House Layout and Wastewater Handoff

## รอบลงมือ 2 · 6 ธันวาคม 2569 (ปรับผังพาราเมตริก, 3D Thai Contemporary, เฟอร์นิเจอร์ร่วม 3D↔CAD↔PDF, ฝ้า 2.70/3.00 ม. และราคาฉนวน)

สถานะ **NEEDS_EVIDENCE (Local ครบทุกด่าน 100% — รอเปิดตรวจ Native Lapin และคำสั่ง commit/push/Cloud Build Preview จากนายท่าน)** ที่ worktree เดิม `codex/phase28-engineer-ready-cad` ฐาน `a016a11` (แก้ต่อยอดบน diff รอบ 1 ตามมติ Q5)

| กลุ่มงาน | ผลตรวจสอบรอบ 2 (6 ธ.ค. 2569) | หลักฐาน |
|---|---|---|
| ผัง 2 ชั้น & 1 ชั้น (Q2) | บ้าน 2 ชั้น (`7.48×9.40 ม.`) ซ้อนห้องน้ำขนาดจริง `4.18 ตร.ม.`, บันได U แนวนอนในกรอบอาคาร, หน้าบ้านชั้น 2 มีหน้าต่างสมดุล 2 บาน; บ้าน 1 ชั้นเป็นสี่เหลี่ยมผืนผ้าปิดสนิทไร้รูขาวกลางบ้านพร้อมโรงจอด `3.0×5.5 ม.` ชิดขวา | [2-Storey Plan P1](../../../scratch/acceptance-runs/phase28i-house-layout-20261204/q1-q10-source-round2/model-and-pricing/two_storey_hip30-FLR-PLAN-p1.png) · [1-Storey Plan](../../../scratch/acceptance-runs/phase28i-house-layout-20261204/q1-q10-source-round2/model-and-pricing/one_storey_included-FLR-PLAN-p1.png) |
| 3D Thai Contemporary & เฟอร์นิเจอร์ร่วม (Q3) | หลังคาปั้นหยา 30°/จั่วแบบ plumb extrusion ไร้รอยบากมุม, เพิ่มเชิงชาย ฝ้าชายคา มุข/กันสาด ขอบล่างหน้าต่าง ราวบันไดเอียงจริง และเฟอร์นิเจอร์พิกัด WCS ร่วม 3D (`IfcFurnishingElement` 45/34/34 ชิ้น) ↔ CAD (`A-FIXT`) ↔ 2D PDF โดยไม่ปนเข้า BOQ; `A3→A2` 1:50 สำหรับ RCP ที่จอดรถ | [2-Storey Front](../../../scratch/acceptance-runs/phase28i-house-layout-20261204/q1-q10-source-round2/model-and-pricing/two_storey_hip30-views/front.png) · [2-Storey F2 Cutaway](../../../scratch/acceptance-runs/phase28i-house-layout-20261204/q1-q10-source-round2/model-and-pricing/two_storey_hip30-views/floor-2-cutaway.png) · [1-Storey Cutaway](../../../scratch/acceptance-runs/phase28i-house-layout-20261204/q1-q10-source-round2/model-and-pricing/one_storey_included-views/floor-1-cutaway.png) |
| ฝ้า 2.70/3.00 ม., ช่องรถ 2.80 ม. & ราคาฉนวน (Q4/Q6/Q8/Q10) | ทุกห้องอยู่อาศัยถึงเป้าจริง `2.70 ม.` (`MODELED_TARGET_REACHED`), ที่จอดรถ `3.00 ม.`, ช่องเปิดรถ `2.80 ม.`, ฉนวน DURAONE 75 มม. ตั้งราคาเบื้องต้น `169.58 บาท/ตร.ม.` (`PROVISIONAL`) ใน BOQ (รายการ PriceBook ที่นายท่านอัปเดตยังชนะเสมอ) | [Round 2 Readback](../../../scratch/acceptance-runs/phase28i-house-layout-20261204/q1-q10-source-round2/model-and-pricing/readback.json) · [A7 Roof Plan](../../../scratch/acceptance-runs/phase28i-house-layout-20261204/q1-q10-source-round2/model-and-pricing/two_storey_hip30-A7-p1.png) |
| ด่านตรวจสอบรวม | Round 2 API+CAD+BOQ+MCP **3/3 PASS**, IFC4/EXPRESS **0 findings** ทั้ง 3 โมเดล, veraPDF 1.30.4 PDF/A-2b **6/6 PASS**, Ruff **0 errors**, Scoped Pytest (พร้อม DB) **350/350 PASS**, Local 27/27 (`north_50sqw`+`east_60sqw` พร้อม veraPDF) **82/82 PASS (0 RED)**, Original Batch B **40/40 PASS** | [IFC4/EXPRESS](../../../scratch/acceptance-runs/phase28i-house-layout-20261204/q1-q10-source-round2/model-and-pricing/ifc-express-assertions.json) · [350 JUnit](../../../scratch/acceptance-runs/phase28i-house-layout-20261204/q1-q10-source-round2/scoped-pytest-round2.xml) · [Local 27/27 82/82](../../../scratch/acceptance-runs/phase28i-house-layout-20261204/q1-q10-source-round2/local-27-final/live_27_audit.json) · [Batch B 40/40](../../../scratch/acceptance-runs/phase28i-house-layout-20261204/q1-q10-source-round2/original-batch-b-round2.xml) |

## รับช่วงใน Session ใหม่ · 4 ธันวาคม 2569

### รอบลงมือ 1 · Brief, New Run และหลักฐานในเครื่อง

สถานะ **NEEDS_EVIDENCE** ที่ฐาน `a016a11` กับ diff ใน worktree เดิม เปิด [STATE.md](../../../.planning/STATE.md) ควบคู่กับหลักฐานชุดนี้

| กลุ่ม | หลักฐานรอบนี้ | ยังต้องตรวจ |
|---|---|---|
| Q1 ทรงและวัสดุ | Brief ค้างเมื่อขอหลังคาแบน แล้วสร้าง Run ปั้นหยา 30° มุงกระเบื้องตามที่ยืนยัน อ่านกลับจาก A7 และ IFC จริง | สเปกเหล็ก กำลังจุดต่อ ระบายน้ำและช่องผ่านหลังคาที่ตรงผืนจริง |
| Q2–Q4, Q10 ที่จอดและฝ้า | ระบบรับที่จอดเปิดข้างและความสูงรถจริงเมื่อระบุรถสูง เลือกฝ้า 2.70 ม. ในห้องอยู่อาศัยที่มีระยะรองรับ บันทึกเป้า 3.00 ม. และช่องเปิดที่อ่านได้ 2.10 ม. แยกกัน | โครงสร้างช่องผ่าน ระยะต่ำสุดตลอดเส้นทางใต้คานและงานระบบ และรูปตัดจาก Run เดียวกัน |
| Q5–Q8 พื้นที่ ราคา ฉนวน | Run เป้า 115 ม² ตอบรวมได้บ้าน 98.39 + ที่จอด 16.50 ม² ตอบแยกได้บ้าน 115.07 + ที่จอด 16.50 ม² Owner Summary ระบุรุ่นราคาและรายการค้างราคา IFC และ BOQ-ARCH มีฉนวนเฉพาะห้องอยู่อาศัยใต้หลังคา 76.7814 / 89.823 ม² | เลือกและตรวจราคาที่ผูกกับชุดราคากลางหน่วยม² และยืนยันน้ำหนักฉนวนในฐานแรงออกแบบ |
| Q9 อ่านและคำนวณร่าง | ทดสอบผ่าน Gateway จริงในเครื่อง เปิดอ่าน Run และลองปรับความชันหลังคาในคำตอบ บัญชีอื่นและ Origin ที่ไม่อนุญาตอ่านไม่ได้ จำนวนรายการและไฟล์คงเดิม | ทดสอบจาก client ภายนอกที่เลือก เปิดใช้ด้วย `MCP_READ_ONLY_ENABLED` เฉพาะสภาพแวดล้อมที่อนุมัติ |
| ด่านรวม | 128 tests เฉพาะส่วนผ่าน ไฟล์ IFC จริงสามไฟล์ผ่าน IFC4/EXPRESS ตรวจดูพรีวิวจาก IFC จริง | ยืนยันผล North/East 27 เอกสารต่อบ้าน Original Batch B, Native Lapin และ Cloud Live ของ candidate นี้ |

[หลักฐาน Run และ MCP](../../../scratch/acceptance-runs/phase28i-house-layout-20261204/q1-q10-source-round1/model-and-pricing/readback.json) · [เทียบ BOQ และ IFC](../../../scratch/acceptance-runs/phase28i-house-layout-20261204/q1-q10-source-round1/model-and-pricing/ifc-assertions.json) · [ภาพตัดชั้นบน](../../../scratch/acceptance-runs/phase28i-house-layout-20261204/q1-q10-source-round1/model-and-pricing/roof-BIM-MODEL/floor-2-cutaway.png)

**จุดส่งต่อ:** นายท่านยืนยัน Q1–Q10 แล้ว แผน สถานะ และรายการภาพสำหรับตรวจพร้อมใช้งาน งานแก้ผังบ้านและสามจุดติดตามมีหลักฐานในเครื่องตามรายการด้านล่าง ส่วนโค้ดสำหรับสเปก Q1–Q10 และ MCP ยังไม่ได้เริ่มในรอบเตรียมแผน เริ่มลงมือที่ Brief และข้อมูลต้นทางของ New Run ตามลำดับในหัวข้อ [แผนที่อนุมัติ](#approved-work-order-and-acceptance).

**ที่ทำงาน:** `D:/Linux_Work/SCAFFOLD_canvas_detail` บน `codex/phase28-engineer-ready-cad` โดย `HEAD` ที่ตรวจ ณ จุดส่งต่อคือ `a016a11ae6092b494761c84e6e210bbfe4df8ed4` มีงานโค้ดและการทดสอบเดิมที่ยังไม่ได้ commit รวมถึง Handoff ฉบับนี้ที่อยู่ในไฟล์ local ยังไม่ได้เพิ่มเข้า Git ใช้ checkout นี้ต่อ เก็บงานเดิมทั้งหมด และตรวจ `git status --short --untracked-files=no`, `git diff --stat` และ diff ของไฟล์ในขอบเขตก่อนแก้ อย่าสลับไป checkout `D:/Linux_Work/SCAFFOLD` หรือใช้ commit เขียวจากประวัติแทนการตรวจชุดที่อยู่ในมือ

### อ่านตามลำดับนี้

| ลำดับ | เปิดอ่าน | ใช้สำหรับ |
|---|---|---|
| 1 | [STATE.md](../../../.planning/STATE.md#owner-decisions-from-the-design-interview) และ [คำสั่ง repo](../../../AGENTS.md) | สเปกที่เจ้าของยืนยันครบ Q1–Q10, สถานะล่าสุด และขอบเขตงานที่อนุญาต |
| 2 | [แผนที่อนุมัติและชุดตรวจ](#approved-work-order-and-acceptance) และ [Obsidian CAD Design Review / 3D Lapin](<C:/Users/Welcome/Documents/Obsidian Vault/CAD Design Review/3D Lapin/00 - Review Index.md>) | ลำดับแก้ต้นทางและภาพอ้างอิงภายนอก/ภาพตัด ใช้ผังแปลงเป็นภาพประกอบ แล้วใช้มิติที่ยืนยันจาก Brief ในการวางบ้าน |
| 3 | [Phase 28I เดิม](../../../.planning/phases/28-engineer-ready-cad-cross-artifact/28I-PLAN.md), [Roadmap](../../../.planning/ROADMAP.md), [BIM Source of Truth](../SCAFFOLD_BIM_NATIVE_SOURCE_OF_TRUTH.md), [Review Packet](../governance/REVIEW_PACKET_CONTRACT.md) และ [Live Acceptance](../testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md) | รักษาด่านเดิมและชนิดหลักฐานที่แต่ละด่านต้องใช้ อ่านเฉพาะส่วนที่กระทบงานนี้ คงแผน Phase 28I เดิมไว้ |
| 4 | [ทางเข้า CodeGraph/DocGraph/RAG](../50_LLM_WIKI/CAD_DOCUMENT_SKILL_ROUTING.md) และ [Cloud Build](../../deploy/cloudbuild/README.md) | ค้นโค้ดและเอกสารของ checkout ที่ถูกต้อง ใช้ workflow เดิมเมื่อต้องตรวจ CI/CD และอ่านผลใน GitHub |

### ทำถึงไหนแล้วและหลักฐานอยู่ไหน

| ชุดงาน | ผลและขอบเขต | หลักฐาน |
|---|---|---|
| ฐาน Hosted และ native รุ่นก่อน | `a016a11` Preview `00016-lok` รายงาน 82/82 หลังเตรียม migration และ seed ครบ ส่วน `cb73db8` เป็นอีกชุดที่มี Cloud Build 9/9 และ 82/82 พร้อมการอ่านไฟล์จริง/เปิด native Lapin มีข้อค้างด้านป้ายห้องและด่าน CAD เข้ม ทั้งคู่เป็นหลักฐานของ revision ที่ระบุ | [Preview audit](../../../scratch/acceptance-runs/phase28i-hosted-adaptive-pdf-20261204/a016a11/cloud-run-log-audit/DEFECTS_AND_LIVE_LOGS.md) · [`cb73db8` Live JUnit](../../../scratch/acceptance-runs/phase28i-hosted-adaptive-pdf-20261204/cb73db8/build-evidence/live27/live_27_audit.xml) |
| แก้ 7 บั๊กก่อนเปลี่ยนแบบบ้าน | ถนนกับที่ดินแยกกัน ยกเลิกฝั่งทางรถได้ ผังแตะเลือกขึ้น สลับโปรเจกต์แล้วแยกร่าง ป้าย SLD ไม่โดนเส้นบัง IFC มีฝ้าตามห้อง และ CAD วาดเสาตามชั้น ทั้ง North/East ออกครบ 27 เอกสารและ Lapin ZIP ผ่านชุด local 82/82 ชุดนี้ยังเป็นฐานก่อนแก้ผังบ้าน | [Local JUnit](../../../scratch/acceptance-runs/phase28i-seven-defects-20261204/local-27-audit/live_27_audit.xml) · [ไฟล์ที่อ่านกลับ](../../../scratch/acceptance-runs/phase28i-seven-defects-20261204/additional-readback/lapin-cad-geometry-readback.json) |
| ผังบ้านและท่อในงานปัจจุบัน | แก้ที่ Generator เดิมให้ตัวบ้านหลักมีกรอบชั้นบน/ล่างตรงกัน บันไดในบ้าน และ Brief สั้นสร้าง Run ได้ ย้ายห้องน้ำโดยคงตัวเลือกฝั่งบ่อแยก รอบติดตามอ่านย้อนเห็นทางจากชานพักถึง 7 พื้นที่โดยไม่เดินผ่านห้องส่วนตัว จุดท่ออากาศย้าย F2 → F4 ตามห้อง และแนวท่อไปบ่อหลบ 12 ฐานในแปลน ระยะ 10.25 ม. ต้องมีระดับตก 102.5 มม. ยังรอระดับดิน/ท้องท่อ ระยะหลบคานและงานระบบ และรายละเอียดจุดทะลุหลังคาจริง | [ก่อน/หลังจาก New Run](../../../scratch/acceptance-runs/phase28i-house-layout-20261204/three-followups-frozen-source/followups-readback.json) · [แปลนชั้นบน](../../../scratch/acceptance-runs/phase28i-house-layout-20261204/three-followups-frozen-source/previews/bathroom-left-plan-2.png) · [A7 ฉบับที่ออกจริง](../../../scratch/acceptance-runs/phase28i-house-layout-20261204/three-followups-frozen-source/bathroom-left/A7.pdf) |
| ที่จอดและ E-101 ในงานปัจจุบัน | ออกจริงสองแบบ ที่จอดในบ้านเปิดด้านหน้า แบบเปิดข้างติดบ้านมีช่องข้างเพิ่ม E-101 ทั้งสองไฟล์มีเส้นชี้ครบ 13 โคมและ 8 สวิตช์ แก้การเบียดของป้ายมิติโดยจัดที่บนกระดาษ ฝ้าจอดรถที่อ่านได้ใน IFC ยังอยู่ที่ 2.60 ม. ช่องเข้าจริงวัดได้ 2.10 ม. จึงยังต้องทำข้อกำหนดใหม่เรื่องเป้า 3.00 ม. และวัดจุดต่ำสุด | [Parking DXF readback](../../../scratch/acceptance-runs/phase28i-house-layout-20261204/three-followups-parking-paper-final/parking-dxf-readback.json) · [IFC ที่จอดเปิดข้าง](../../../scratch/acceptance-runs/phase28i-house-layout-20261204/three-followups-parking-paper-final/external-right/BIM-MODEL.ifc) |
| หลักฐานหลังแก้สามจุด | ชุดหลัก 139 ผ่าน ชุดฝ้าและไฟ 78 ผ่าน มีส่วนทับกัน ทั้งสอง Run ย้ายห้องน้ำออก 5 เอกสารที่เลือกต่อ Run และ IFC ผ่าน schema/EXPRESS โดยไม่มีข้อผิดพลาด ชุดนี้ยังรอ native Lapin ด้วยไฟล์รุ่นเดียวกัน, CAD รวม และ Cloud Live | [139 tests](../../../scratch/acceptance-runs/phase28i-house-layout-20261204/followups-frozen-source-targeted.xml) · [78 tests](../../../scratch/acceptance-runs/phase28i-house-layout-20261204/followups-rcp-disposable.xml) · [IFC readback](../../../scratch/acceptance-runs/phase28i-house-layout-20261204/three-followups-frozen-source/ifc4-express.json) |

### จุดเริ่มลงมือและเกณฑ์ปิดงาน

1. ยืนยัน baseline ของ Brief ด้วยเคสที่อ่านผิดเดิม เช่น `หลังคาทรงแบน` กลายเป็นจั่ว และ `ปั้นหยา 30 องศา มุงกระเบื้อง` กลายเป็น 25° เมทัลชีท แล้วแก้ `brief_contract.py` → `conversation_state.py` → `spec_compiler.py` ให้ชนิด ความชัน วัสดุ และคำตอบพื้นที่จอดรถเข้าสู่ Run จริง ให้ตัวเลือกใน Brief จำคำตอบได้และใช้ข้อมูลที่ผู้ใช้บอกไว้แล้ว
2. ต่อค่าเหล่านั้นเข้า `brief_materialization.py` และ `design_runs.py` ตรวจผัง ที่จอด ระดับฝ้า ช่องรถ โครงหลังคา และเหล็กก่อนส่งออก ใช้เกณฑ์และราคาตาม [Q1–Q10 ใน STATE](../../../.planning/STATE.md#owner-decisions-from-the-design-interview) รวมฉนวนเฉพาะที่อยู่อาศัยและราคาบ้านชั้นเดียวจากปริมาณจริง/Price Book รุ่นที่ได้รับอนุมัติ บันทึกค่าที่ใส่จริง พร้อมแหล่งและสถานะใน Run register ให้ครบและยังออกแบบเบื้องต้นได้ก่อนการรีวิว
3. สร้าง New Run จริงและตรวจตามตารางในแผน ใช้ไฟล์จาก Run เดียวกันทุกชุด เก็บรูปสี่ด้าน ภาพตัดแต่ละชั้นและภาพตัดผ่านบันได/ที่จอด เปิด CAD/PDF ตามสเกลพิมพ์จริงและเปิด BOQ ตรวจยอด อ่านค่าจากไฟล์เพื่อจับข้อขัดแย้งที่มองด้วยตาไม่เห็น รัน regression ของไฟฟ้า SLD ประปา โครงสร้าง A2/A6/A7 และ historical replay รักษา Original Batch B เป็นด่านเดิม หลักฐานการเปิดไฟล์หรือผ่าน IFC schema ยังต้องใช้คู่กับหลักฐานการคำนวณและการมองแบบ
4. ทดสอบ MCP ของ Backend เดิมแยกต่างหาก ให้เรียกอ่านและทดลองร่างตามสิทธิ์ได้ และตรวจว่าข้อมูลใน Brief/Run/ราคา/ไฟล์ส่งออกไม่เปลี่ยนหลังเรียก สำหรับ CI/CD ให้ตรวจ Cloud Preview จาก commit ที่ใช้สร้างไฟล์จริง หลัง local และ native ผ่านแล้วจึงเก็บ build receipt, JUnit, ไฟล์ดาวน์โหลด และ request logs ด้วย workflow ที่รายงานกลับ GitHub ผล Preview เป็นคนละขั้นกับการสลับ production traffic คุมค่าใช้จ่ายและเก็บหลักฐานในตำแหน่งเดิม

ตำแหน่งเก็บหลักฐานคือ `scratch/acceptance-runs/phase28i-house-layout-20261204/` รวม receipt รุ่นโค้ด Run ID ไฟล์จริง ภาพ และผลอ่านกลับ รอบล่าสุดใช้ Python เดิมที่ `scratch/tooling/phase28i-ci312/Scripts/python.exe` และ PostgreSQL ทดสอบแบบแยกเฉพาะงาน ปิด listener หลังจบรอบแล้ว ตรวจ dependency และ startup ของชุดทดสอบก่อนนำไปใช้ซ้ำ ให้บันทึกความคืบหน้าใน [STATE.md](../../../.planning/STATE.md) และอัปเดต handoff ฉบับนี้ต่อจากหลักฐานจริง

## Approved work order and acceptance

นายท่านอนุมัติให้ทำตาม Q1–Q10 ใน [STATE.md](../../../.planning/STATE.md) และตรวจแบบรอบเดียวตั้งแต่ Brief ถึง BOQ รวมการเปิดดูโมเดลกับเอกสารด้วยตา หัวข้อนี้เป็นแผนปัจจุบัน ส่วนผลด้านล่างเป็นหลักฐานตามรอบที่ระบุ ฐานล่าสุดของงานสามจุดอยู่ใน [STATE.md และไฟล์อ่านกลับ](../../../scratch/acceptance-runs/phase28i-house-layout-20261204/three-followups-frozen-source/followups-readback.json) โดยครบ 7 พื้นที่ชั้นบนในตัวอย่าง แนวท่อหลบฐาน 12 จุดในแปลน และ DXF ของที่จอดสองแบบออกได้แล้ว แพ็กเกจ CAD รวมยัง `NEEDS_EVIDENCE`.

| ลำดับ | แก้ที่ไหนและทำอย่างไร | ตรวจว่างานเสร็จด้วยอะไร |
|---|---|---|
| 1. รับโจทย์ใน Brief เดิม | แก้ `src/ai/rag/brief_contract.py`, `conversation_state.py`, `spec_compiler.py` และช่องคำถามเดิมของ Brief เฉพาะส่วนที่จำเป็น จับชนิดหลังคา ความชัน และวัสดุแยกกัน เก็บว่าผู้ใช้เลือกหรือระบบเสนอ แปลงจั่ว ปั้นหยา และเพิงหมาแหงนเข้าชนิดที่ตัวสร้างรองรับ หลังคาแบนเดินต่อได้เมื่อมีวิธีสร้างที่รองรับจริง ถ้ายังรองรับไม่ได้ ให้อธิบายตรงจุดและให้เลือกแบบใหม่ก่อน Run | **Q1** บ้านสองชั้นที่ไม่ระบุทรงออกปั้นหยา เทียบ Brief กับ A7/IFC ส่วนที่ระบุทรงไว้ต้องได้ตามโจทย์หรือแจ้งข้อจำกัดชัดเจน ใช้เคสไทยหลังคาแบนและปั้นหยา 30° มุงกระเบื้องจับการเปลี่ยนโจทย์เงียบ ๆ **Q7** ทดสอบ **ใช่** และ **ไม่ใช่** กับคำถามพื้นที่รวมที่จอด ตรวจพื้นที่ที่บันทึกและส่งออก เปิด Brief ซ้ำแล้วยังจำคำตอบ กรณีตอบชัดหรือไม่มีที่จอดไม่ถามซ้ำ |
| 2. สร้างผังและระดับจากต้นทาง | ใช้ `brief_materialization.py`, `residential_site_program.py`, `design_runs.py` และ `preliminary_ceiling_catalog.py` ให้ที่จอดผูกกับรูปแบบในบ้าน/เปิดข้างและตำแหน่งที่เลือก คงกรอบบ้านหลักสองชั้นซ้อนแนวกัน บันไดอยู่ในบ้านและเข้าห้องจากโถงได้ ทำให้ระดับฝ้าอ้างพื้นสำเร็จเดียวกัน วัดระยะใต้คาน ช่องเข้า และงานระบบจากองค์ประกอบจริง | **Q2** `ที่จอดรถนอกบ้าน` ออกเป็นช่องเปิดข้างติดบ้าน อ่านผนังร่วมและช่องเปิดจริงจาก IFC/DXF และตรวจคำสั่งในบ้าน/ไม่มีที่จอด **Q3** ใช้รถยนต์นั่งเป็นตัวอ้างอิงเมื่อบอกเพียงจำนวน ใช้ความสูงรวมจริงเมื่อระบุรถสูง และตรวจจุดต่ำสุดตลอดทางเทียบเป้า 3.00 ม. ใต้ฝ้า **Q4** ที่จอดเปิดข้างต้องมีฝ้าสำหรับพื้นที่กึ่งภายนอกใน IFC รูปตัดและ BOQ ตามคำตอบล่าสุด **Q10** ห้องนั่งเล่นและห้องนอนได้เป้า 2.70 ม. และวัดระดับจริงจากรูปตัดกับ IFC ดูผลกับบันได แสงสว่าง และรูปด้าน |
| 3. สร้างสเปกหลังคาและระบบจากองค์ประกอบชุดเดียว | ใช้ตัวคำนวณหลังคาและ `roof_parameter_register.py` เดิมสำหรับเรขาคณิต น้ำหนักวัสดุ แรง จุดรองรับ จันทัน แป หน้าตัด/เกรด/ความหนา และรอยต่อ ระบุผลคำนวณกับส่วนที่ข้อมูลยังขาด ใช้แคตตาล็อกกับรายการราคาจริง เก็บฉนวนเป็นรายการเหนือฝ้าเฉพาะพื้นที่ที่ได้ปูจริง เชื่อมจุดท่ออากาศ รางน้ำ และแนวลงท่อไว้กับผืนหลังคาที่เกี่ยวข้อง | **Q6** เมื่อไม่ระบุวัสดุในบ้านประหยัด ใช้เมทัลชีทพร้อมฉนวนเหนือฝ้าตาม [รายการราคาอ้างอิงใน STATE](../../../.planning/STATE.md) ตรวจ DURAONE เป็นตัวตั้งราคา SCG เป็นตัวเทียบ และชุดราคาที่นายท่านอัปเดตชนะค่าอ้างอิงเดิม **Q8** อ่านพื้นที่ติดตั้งฉนวนจากโมเดลและ BOQ ให้ตรงกัน ฝ้าที่จอดยังอยู่แต่ไม่ถูกรวมในปริมาณฉนวนเริ่มต้น ตรวจจุดเจาะจริงเมื่อมีข้อมูลโครง และคงสถานะที่ต้องตรวจเพิ่มเมื่อข้อมูลหน้างานยังขาด |
| 4. ออกไฟล์จาก Run เดียวและตรวจด้วยตา | ให้ Lapin/IFC, CAD และ PDF อ่าน geometry/element IDs จาก snapshot เดียวกัน แล้วให้ BOQ ใช้ปริมาณของชิ้นนั้น ใช้ตัวส่งออกเดิมของแปลน รูปด้าน รูปตัด A6/A7, E3/E-101, PIPE-LAYOUT, STR-CALC และ BOQ โดยไม่สร้างสูตรหรือแบบแยกในแต่ละไฟล์ | เปิดใน Lapin จริง ตรวจภายนอกสี่ด้าน ภาพตัดทั้งสองชั้น และตัดผ่านบันได/ช่องรถ/งานเหนือฝ้า เปิด CAD ตรวจ Model/Layout และเปิด PDF ที่สเกลพิมพ์จริง ตรวจว่าตัวหนังสืออ่านได้ ไม่ชนกัน พื้นที่กรอบพอดี และระยะพิมพ์ตรงสเกล **Q5** ตรวจบ้านชั้นเดียวแบบประหยัดว่าราคาอ่านย้อนจากปริมาณและชุดราคากลางที่นายท่านอัปเดตได้ แสดงพื้นที่ วันที่หรือรุ่นราคา และงานที่รวม ถ้างบขัดกับผังที่ขอ ให้เสนอทางเลือกก่อนลดพื้นที่หรือจำนวนห้อง |
| 5. พิสูจน์ MCP แบบอ่านอย่างเดียว | **Q9** ทำเป็นทางเรียก SCAFFOLD เดิมแยกจากหน้า Brief ให้เห็นเฉพาะข้อมูลที่สิทธิ์เดิมอนุญาต และเรียกคำนวณร่างที่ไม่บันทึกผล ตรวจตัวคำนวณเดิมว่ามีทางเรียกที่ไร้การเขียนก่อนเปิดทูลนั้น ใช้สิทธิ์ผู้เรียกบนเซิร์ฟเวอร์และรายการทูลที่กำหนดไว้ | สาธิต AI client เรียกได้และได้ผลร่าง ตรวจบัญชีอื่นให้ปฏิเสธ ตรวจสถานะและจำนวน Brief/Run/catalog/export ก่อน–หลังว่าคงเดิม ทดสอบว่าคำสั่งแก้ไข สร้าง Run อัปเดตราคา ส่งออกเผยแพร่ หรือ deploy ไม่มีทางเรียกจาก MCP และตรวจว่าไม่มี deployment หรือตัวคำนวณชุดที่สองเกิดจากงานนี้ |

### ชุดทดสอบและภาพที่จะเก็บ

| เคส | สิ่งที่ต้องเห็นและหลักฐานที่ต้องเก็บ |
|---|---|
| Brief สั้น และบ้านชั้นเดียวแบบประหยัด | สรุปสเปกที่โปรแกรมเสนอ รูปบ้านที่สร้างจาก New Run รายการฉนวนเฉพาะพื้นที่อยู่อาศัย และราคาประมาณจากปริมาณจริงกับรุ่น Price Book ดูว่าราคารวมบอกขอบเขตงานและไม่มีราคาเดา |
| `north_50sqw` และ `east_60sqw` จาก Brief เดิม | สร้างและดาวน์โหลดชุดเอกสารทั้งชุด เก็บ manifest, Run/Spec/Export IDs, รายการตรวจรายไฟล์ และมุม Lapin สี่ด้านกับ cutaway ทั้งสองชั้น เทียบผนังชั้นบน/ล่าง ด้านข้าง–หลัง บันไดกับโถง ช่องเปิด และปลายหลังคากับแปลน รูปด้านและรูปตัด ดูรูปตัวอย่างใน [Obsidian 3D Lapin](<C:/Users/Welcome/Documents/Obsidian Vault/CAD Design Review/3D Lapin/00 - Review Index.md>) |
| รวม/ไม่รวมพื้นที่จอด และในบ้าน/เปิดข้าง/ไม่มีที่จอด | เก็บภาพปุ่ม Yes/No ผลสรุปพื้นที่บน Brief และพื้นที่ในไฟล์อ่านกลับ ดูช่องรถ แนวคาน ฝ้ากับระยะต่ำสุดในรูปตัด ตรวจเคสรถสูงหรือพื้นที่จำกัดให้แสดงข้อขัดแย้งที่ตรวจพบจริง |
| เปลี่ยนทรง/ความชัน/วัสดุ และย้ายห้องน้ำในโปรเจกต์เดิม | เก็บรูปหลังคากับรูปตัด ตำแหน่งท่ออากาศบน A7 เทียบ PIPE-LAYOUT แนวท่อไปบ่อและผลกระทบรอบคาน/ฐาน รวมถึงปริมาณและชนิดวัสดุที่เปลี่ยน ตรวจว่าเปลี่ยนจากต้นทางและไม่มีข้อมูลจาก Run คนละตัวปนกัน |
| Regression และความทนทานของด่านตรวจ | ใช้ชุดเดิมกับ A2/A6/A7, E3/E-101, SLD, ประปา, โครงสร้าง และราคา ตรวจเปิด Run เก่าโดยใช้ snapshot/Price Book รุ่นเดิม ทดสอบหลักฐานผิด Run/วัสดุผิด/ขาดชิ้นในไฟล์แล้วต้องแดง ทดสอบโครงสร้างแยกจากการเปิดไฟล์และรักษาด่าน Original Batch B เดิมไว้ |

เก็บไฟล์ในโฟลเดอร์หลักฐานเดิมใต้ `scratch/acceptance-runs/phase28i-house-layout-20261204/` ภาพทุกใบผูกกับ Run และแผ่นจริง สรุปด้วยสถานะข้อกำหนดและหลักฐานใน handoff นี้ เมื่อ local, การดูด้วยตา และ regression ผ่านแล้ว ค่อยใช้ Cloud Build Preview ของ commit เดียวกันเพื่อพิสูจน์ CD/live และตรวจ request logs โดยใช้โควต้าตามที่ตกลง CI, ผลอ่านไฟล์, native Lapin และ hosted live มีหลักฐานคนละชุด ด่านที่ยังขาดให้คง `NEEDS_EVIDENCE`.

## Earlier checkpoint records

The remaining sections preserve the first house-layout handoff and its evidence. Their statuses describe that checkpoint. For the current status of upper circulation, drainage and parking, use [the new-session summary](#รับช่วงใน-session-ใหม่--4-ธันวาคม-2569) at the top.

### Task Identity

Checkpoint 2026-12-04, owner-authorized review candidate, Artesia self-review. Worktree `D:/Linux_Work/SCAFFOLD_canvas_detail`, branch `codex/phase28-engineer-ready-cad`, base `a016a11ae6092b494761c84e6e210bbfe4df8ed4`. The changes are local in the existing dirty worktree. Earlier seven-defect edits coexist with this work. Keep their baselines distinct. No commit, push, Cloud Build, or deployment for this candidate.

### Authority References

- [Current STATE](../../../.planning/STATE.md), [Roadmap](../../../.planning/ROADMAP.md), [28I plan](../../../.planning/phases/28-engineer-ready-cad-cross-artifact/28I-PLAN.md), and [repo instructions](../../../AGENTS.md).
- [Agent OS](../SECOND_BRAIN_AGENT_OS.md), [BIM Native Context Index](../50_LLM_WIKI/BIM_NATIVE_CONTEXT_INDEX.md), [Review Packet Contract](../governance/REVIEW_PACKET_CONTRACT.md), and [Live Acceptance Protocol](../testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md).
- Obsidian `CAD Design Review/3D Lapin` holds the owner-provided exterior, cutaway and parcel references. The parcel image is visual context only. Use confirmed dimensions when placing a house or external tank, and preserve source status. Never use image pixels to certify plot area or surveyed boundaries.

### Acceptance Contract

| ID | Level | Observable requirement |
|---|---|---|
| R1 | MUST | Existing Brief → confirmation when required → New Run. Short house brief yields a preliminary house, while explicit room, parking and site requirements win. |
| R2 | MUST | Simple sample house has the same outer envelope on both storeys, an interior stair, one upper slab opening, and plans with readable physical scale. Preserve older frozen runs. |
| R3 | MUST | Wet room placement and wastewater tank location vary independently. Relocating rooms rebuilds the plans and fixture routes from the revised source. The roof drawing carries the vent location it receives from sanitary. |
| R4 | MUST | Verify source parity, generated files, applicable native Lapin 2D/3D, actual routes and physical fit, and exact-candidate hosted tests before closure. |
| R5 | SHOULD | Account for the 17 observed 30 mA RCBO branch labels, value sources, size assumptions, and review status. |

### Changed Files

| Path or group | Change |
|---|---|
| `src/ai/rag/brief_contract.py`, `src/ai/nlp/conversation_state.py`, `src/ai/nlp/spec_compiler.py` | Split house and plot area, capture independent wastewater side, honor explicit parking/wet area choices, carry intent through a verified correction, and supply a preliminary 2-storey, 3-bedroom, 2-bathroom, 120 m², hip-roof starting point. |
| `src/backend/app/services/brief_materialization.py`, `calculators/residential_site_program.py`, `layout_engine.py`, `bounded_room_layout.py`, `stair_room_layout.py`, `opening_layout.py`, `floor_plate_source.py` | Coordinate the stair and adjoining rooms, write the selected sketch room program, reserve the upper void, suppress auto-generated upper exterior entry on this enclosed profile, and use source geometry for new downstream exports. Preserve authored/protected and legacy branches. |
| `src/backend/app/services/runtime_spec.py`, `calculators/sanitary.py`, `calculators/orchestrator.py`, `generators/sanitary_route_model.py` | Resolve the chosen terminal in a sourced site, feed it to the shared fixture route model, keep invert/ground/clearance review explicit, and apply the opt-in preliminary RCBO flag to branch protection. |
| `src/backend/app/services/generators/floor_plan_pdf_generator.py`, `stair_presentation.py`, `roof_plan_generator.py` | Reuse the CAD stair projection on plan PDFs and report the sanitary vent reference on the preliminary A7, leaving roof aperture and clearance as open engineering checks. |
| Existing backend tests | Regression coverage for enclosed envelope, short Brief, separated direction terms/confirmed correction, 4-side wastewater selection, and no automatic exterior entry upstairs. |

### Evidence Matrix

| ID | Result | Evidence and boundaries |
|---|---|---|
| R1 | PASS, local pilot | `ออกแบบบ้านเรียบ ๆ` generated a New Run, FLR-PLAN-PDF and Lapin ZIP. The source now persists the selected sketch room list. One-storey control also exported its plan and IFC. Detailed parking shape and full suite remain open. |
| R2 | PASS, local geometry and PDFs | Both issued plates occupy [2.000, 3.000] through [8.350, 14.230] m. Net areas are 71.288 m² downstairs and 63.572 m² upstairs. One upper void, no automatically generated exterior upstairs door. Physical PDF text reads UP on page 1, DN on page 2. Upper circulation from the actual stair remains open for room-by-room validation. |
| R3 | PASS, local preliminary intent and cross-file references | In the same project and Brief conversation, the user-side correction moved both bathroom centres from X 7.025 m to 2.975 m. The bathroom fixtures and soil branches changed. The same right tank stayed at (11.675, 8.615) m and remained connected to the draft plan. Another pilot put the tank at (1.000, 8.615) m on the left. Unit coverage includes all four sides. The A7 text moved the shared VENT-F02 plan reference from (1.425, 5.825) to (1.425, 8.845) m. Both roof geometry hashes match because their envelope is the same. |
| R4 | NEEDS_EVIDENCE | IFC4 and EXPRESS reported zero findings for the final before/after pair. A2 PDF ↔ paired CAD ZIP returned PASS on the final left case with no errors. Native Lapin update/review, actual vent/roof opening coordination, safe gravity route/routing clearance and hosted verification for this candidate are still pending. |
| R5 | PASS, preliminary | Right and left site pilots reported RCBO 30 mA on all 17 branch circuits. Panel/main sizing continues through the existing circuit calculation. Pricing and engineer acceptance are separate open checks. |

The latest complete earlier hosted revision was `a016a11` on Cloud Run Preview `00016-lok`, 1 CPU/1 GiB. It passed 82/82 with 54 documents, two Lapin ZIPs, and zero 5xx in the final preview run after canonical migration/seeds. This was before the subsequent fixes. The seven-defect local checkpoint fixed road-vs-plot width, negated/stale access, UI selection and project isolation, SLD bus-label collision, per-room ceilings and level-owned DXF columns. The earlier North/East local acceptance after that checkpoint ran 82/82. See STATE for storage/cost constraints and this version history.

### Verification Log

- Latest focused backend 155 passed in 10.63 seconds. Suite covers room layout, openings, Brief conversation, sanitary and floor plan scale. Roof/PDF regression 110 passed in 55.27 seconds, including some overlapping cases. Ruff, targeted Mypy and Git diff whitespace checks passed.
- Run receipts `6b502503-f895-473c-9648-7f3949ec83e2` before and `64a795d4-e665-4470-a478-fb1f42a8d8b7` after. Before downloaded 5 selected files. After downloaded all 6 selected files including DXF. These are synthetic local API journeys. The local database listener on port 55478 was stopped after downloads.
- [Backend JUnit](../../../scratch/acceptance-runs/phase28i-house-layout-20261204/latest-targeted.xml) · [Roof PDF JUnit](../../../scratch/acceptance-runs/phase28i-house-layout-20261204/roof-pdf-targeted.xml) · [Local API log](../../../scratch/acceptance-runs/phase28i-house-layout-20261204/check-roof-coordination.log) · [Same-project readback](../../../scratch/acceptance-runs/phase28i-house-layout-20261204/roof-coordination-evidence/revision-readback.json) · [IFC4 and EXPRESS](../../../scratch/acceptance-runs/phase28i-house-layout-20261204/roof-coordination-evidence/ifc4-express.json) · [Final A2 PDF/CAD test](../../../scratch/acceptance-runs/phase28i-house-layout-20261204/roof-coordination-evidence/bathroom-left/a2-vs-cad.json).

### Visual And Runtime Evidence

- [Before/after PDF previews](../../../scratch/acceptance-runs/phase28i-house-layout-20261204/coordination-previews/) · [Issued IFC exterior/cutaways](../../../scratch/acceptance-runs/phase28i-house-layout-20261204/coordinated-visual-review/) · [Final post-revision files](../../../scratch/acceptance-runs/phase28i-house-layout-20261204/roof-coordination-evidence/bathroom-left/).
- Open the issued post-revision `BIM-MODEL.ifc` in the owner's updated Lapin. Inspect four elevations, both floor cutaways, the stair and upper landing connection. Compare against the same Run's FLR-PLAN-PDF, A2, A6, A7, PIPE-LAYOUT and the matching DXF layouts as applicable. The saved exterior and cutaway previews were made directly from IFC.

### Known Risks And Unverified Items

1. An upper-level air door was eliminated, but reviewers must prove actual uninterrupted circulation from the stair to each upper room without walking through another bedroom. The attempted stricter rectangle search found no candidate within its tested range and was removed before the current passing local cohort. A separated shared living/utility/kitchen/dining arrangement still needs owner visual review.
2. Wet-core relocation changes fixture branches. Maintain the fixed tank coordinates when explicitly supplied in a future coordinate workflow. A chosen side in this release is a preliminary placement preference; it may rederive where footprint extents change. Validate actual inverts, slope continuity, setbacks, and collisions with foundations before approval. A7 carries the reference coordinate, with penetration, flashing, vent exit and interference unresolved.
3. Detailed parking is parsed and can constrain frontage placement. The physical integrated-vs-external bay treatment and earlier E-101 leader overflow are open. Reproduce the parking gate with the real brief and check the left/right/front cases through the compiled package.
4. No final candidate full 27-document hosted or native acceptance, no release claim. Preserve the old worktree and any unrelated changes and use the existing Cloud Build/GitHub route within the owner budget after fixing the red scope. No deploy or external model routing was performed.
