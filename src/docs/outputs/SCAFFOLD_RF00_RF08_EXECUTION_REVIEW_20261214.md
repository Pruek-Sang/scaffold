# SCAFFOLD · แผนลงมือ RF00–RF08 และผลตรวจช่องว่าง

**FAIL — แผนเดิมยังใช้รับรองความเท่าเดิมของผลลัพธ์ไม่ได้** พบเลขรุ่น Spec ต่างกันใน Run เดียว ข้อจำกัดในแฟ้ม CAD และเงื่อนไขเลือก LLM ที่ยังไม่มีเกณฑ์เปรียบเทียบก่อน–หลังครบถ้วน

**สถานะ PLAN_READY · รอพิจารณาแผน · ยังไม่เริ่ม RF00**

ตรวจใน `D:/Linux_Work/SCAFFOLD_canvas_detail` สาขา `main` วันที่ 14 ธันวาคม 2569 เวลา ณ จุดตรวจ 14.17 น. ICT ฐาน `a7b931d47496fa607e47bd7f1a6208b6bda31eaf`

### อ่านเร็วสำหรับผู้ตัดสินใจ

| คำถาม | คำตอบที่ใช้เริ่มงาน |
|---|---|
| ปิดอะไรก่อน | [RF00.01](#t0001) ล็อก Working Tree → [RF00.02](#t0002) จับคู่หลักฐาน → [RF00.03](#t0003) พิสูจน์เหตุรุ่น H13 ต่างกัน ทำครบ RF00 ก่อนเริ่มย้ายโค้ด |
| อะไรต้องหยุดหากเปลี่ยน | บริการ LLM และ RAG, Secret, จำนวน call, สิทธิ์, URL, สูตร, ข้อมูลโครงการเก่า หรือการส่งออกผิด Run |
| ทำไมต้องเทียบลึกกว่าแฮช | แฟ้มเดิมตรงแฮช 64/64 แต่ H13 มี spec_version 3 กับ 1 และทั้งคู่มี 17 จาก 22 แผ่นที่ยังตกเกณฑ์ข้อมูลต้นทาง |
| ลูกค้าจะได้ลองอะไรเป็นอย่างแรก | เลือกดูภาพ 12 แบบหรือข้ามไปพิมพ์เดิมได้ เริ่มตรวจผังเฉพาะ SC-1F-MUJI แล้ว SC-2F-HIP |
| เปิด 3D แล้วเห็นอะไร | [มุมเปิดบ้าน วัสดุ และภาพตัด 3D](#visual-3d) หมุนโมเดลได้ทันที ซูมเห็นผิวจริงตามสไตล์ อนุญาตให้จำลองการตกแต่งภายในแยกจากข้อมูลคำนวณ |
| บอกได้อย่างไรว่าใช้ความสามารถครบ | ตรวจตั้งแต่ field ถึงผลสาขาและชิ้นงานจริง ทดสอบทางปฏิเสธและกู้คืน ตรวจตัวเลขทุกบรรทัด ทวน 32 รายการเมื่อครบ ไม่ยอมให้ผลสำเร็จหน้าจอกลบหลักฐานที่ยังตก |

[สรุปตรวจจริง](#facts) · [RF00](#baseline) · [สัญญาการเรียกบริการ](#calls) · [สูตร](#math) · [รายการลงมือ](#work) · [48 รายการ](#risk) · [คำสั่ง](#commands) · [ตรวจปลายทาง](#exit)

> **ตัดสินใจก่อนลงมือ** เริ่มจากล็อกหลักฐานเก่าและไฟล์ที่ยังไม่เข้า Git ต่อด้วยพิสูจน์ว่าข้อมูลรุ่นตรงกัน แล้วจึงย้ายโค้ดและเพิ่มทางเลือกใหม่ ทุกจุดที่ยังพิสูจน์ไม่ได้ให้ระบุหลักฐานที่ขาด การคำนวณร่างยังทำได้ตามกติกาเดิม ทุกไฟล์ตัวอย่างคง PRELIMINARY สำหรับตรวจและแก้ต่อ ห้ามยื่นอนุญาตหรือก่อสร้าง

## ขอบเขตและผลที่จะได้

- เจ้าของบ้านเลือกภาพหรือข้ามไปพิมพ์ Brief ได้ เปลี่ยนใจภายหลังได้ เห็นว่าคำตอบใดมาจากตนเอง ค่าร่าง หรือผลคำนวณ และดูผลที่เปลี่ยนก่อนสร้างรุ่นใหม่
- ตัวชี้วัดการใช้ความสามารถ 100% คือทุกตัวเลือกที่เปิดให้ใช้ต้องมีเส้นทางทดสอบถึงผลที่เกี่ยวข้อง และตัวคำนวณที่เข้าเงื่อนไขต้องถูกเรียกครบ ข้อที่ไม่เกี่ยวต้องมีเหตุผล เช่น เตรียมโซลาร์ไม่คิดต้นทุนติดตั้งจริง ข้อมูลขาดหรือทดสอบข้ามไม่นับผ่าน
- คงระบบเดิมเป็นทางหลัก เปิดส่วนใหม่ตามลำดับ Gallery → Configurator → ผังเฉพาะแบบ → งานระบบ → 3D → Studio ผ่านคู่แรกจึงขยายอีก 10 แบบ
- Software และตัวอย่าง 40/40 · Relay 15/15 · ภาพเดิม 7/7 แยกชุด ปิดตามบอร์ดเดิมแล้ว รวมถึง #116–123 หลักฐานก่อสร้าง 13/40 แยกต่างหาก ห้ามสร้าง Ticket เหล่านี้ซ้ำ รหัส RF ในเอกสารเป็นข้อเสนอภายใน
- รอบนี้ตรวจไฟล์ ซอร์ส เนื้อหา JSON และค่าแฮชบนดิสก์ ไม่เรียกโมเดลหรืออ่านค่า Secret ไม่ต่อ Neon ไม่สร้าง Run ไม่รันชุดทดสอบ ไม่เปิด CAD ในโปรแกรมเขียนแบบ ไม่แก้ Runtime และไม่ส่งขึ้น Git หรือ Cloud

<a id="facts"></a>

## 1 · สิ่งที่ตรวจจริงและผลต่อแผน

### แหล่งอ้างอิง

[กติกา](../../../AGENTS.md) บรรทัด 1–12 · [บอร์ด JSON](ACTIVE_RELAY_BOARD.json) 1–106 · [บอร์ดอ่านง่าย](ACTIVE_RELAY_BOARD.md) 1–54 · [ส่งต่อ](PHASE28I_T2_HANDOFF_20261213.md) 1–37 · [W4](PHASE28I_W4_01_WALKTHROUGH_20261214.md) 1–21 และ 75–91 · [Checkpoint](../../../scratch/p14-audit-1212/resume1212/CHECKPOINT.md) และ [State](../../../.planning/STATE.md) 1–31

[รายงานหลัก](../../../SCAFFOLD_HOUSE_3D_V1_REPORT.md) 275 บรรทัด · [Master Spec](SCAFFOLD_ARCHETYPE_3D_MEP_UI_MASTER_SPEC.md) 225 · [ตรวจ MVC](SCAFFOLD_ARCHETYPE_MVC_AUDIT_20261214.md) 224 · [คลังภาพ](SCAFFOLD_ORIGINAL_HOUSE_CATALOG_V1.md) 87 · [แนวทาง 2D/3D](SCAFFOLD_HOUSE_3D_V1_PLAN_HANDOFF.md) 99 · [รูป 12 แบบ](../../frontend/public/archetypes/v1/) · [หลักฐาน W4](../../../scratch/p28-draft-rates-1213/issue123/receipt.json) · [เกณฑ์ตรวจระบบจริง](../testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md) · [หลักฐานตรวจรับ](../governance/REVIEW_PACKET_CONTRACT.md)

### ก่อนเพิ่มเอกสารนี้

ผล `git status -sb -uno` และ `git diff --stat` มีไฟล์แก้ 12 ไฟล์ เพิ่ม 327 ลบ 3,065 บรรทัด เฉพาะที่ Git ติดตาม ตรวจไฟล์ใหม่ในขอบเขตเพิ่ม 36 ไฟล์ และ staged 0 ไฟล์ refs ในเครื่องของ main, origin/main และสาขา Phase 28 ตรงกัน ยังไม่ใช้ยืนยัน Remote สด ตัวเลขไฟล์ใหม่จะเพิ่มหนึ่งจากเอกสารนี้หากไม่มีงานอื่นแทรก

| มีอยู่แล้ว | ต้องเก็บไว้ด้วยกัน | ผลต่อการเขียนให้น้อย |
|---|---|---|
| Calculator MVC ในเครื่อง | `orchestrator.py`, `house_result.py`, ไฟล์ใน `disciplines/` 13 ไฟล์รวมตัวช่วยและ init | เฉพาะตัวควบคุมลด 3,030 → 110 แต่รวมส่วนที่แยกออกเป็น 110 + 2,961 + 42 = **3,113 บรรทัด** เพิ่ม 83 เมื่อเทียบขอบเขตเดิม |
| Brief ในเครื่อง | `BriefChat.tsx` 355 → 250, `useBriefConversation.ts` 708 → 730, `briefPresets.ts` ใหม่ 97 | รวม 1,063 → 1,077 เพิ่ม 14 บรรทัด รักษาการสลับตัวเลือกเดิม ห้ามสร้าง hook ขนาน |
| การแก้ตัวทดสอบ | `test_phase28i_column_source_transport.py` และ `test_phase28i_site_equipment_source.py` | เก็บเหตุผล ST03 / EL02 และตัวอย่างผิดที่ต้องถูกปฏิเสธ |
| คลังบ้าน | `catalog_v1.json` และ `manifest.json` ตรงกัน byte ต่อ byte, ตัวอ่านและเทสต์, JPEG ครบ 12 ไฟล์ | แหล่งแก้ไขหนึ่งที่ ตรวจ manifest เป็นผลเผยแพร่ ไม่เขียนเครื่องมืออ่านอันที่สอง |
| ผลเดิม | AST 20/20, เทียบพฤติกรรม 14/14, Backend 590, Frontend 48, Catalog 7 | ผลเดิมตามเอกสาร MVC และ Handoff แยกตามรุ่น ไม่มีผลทดสอบใหม่ในรายงานนี้ |

**นโยบายลดโค้ด** วัดบรรทัด runtime ทั้งส่วนที่ลบ ย้าย และไฟล์ใหม่โดยนับไฟล์ที่ยังไม่เข้า Git แยก test, asset, generated และเอกสาร วัดจำนวนกฎ/สูตรซ้ำ จุดแปลงหน่วย สถานะซ้ำ จุดเรียก API ขนาด JS แรกเข้า และเวลาทำงานด้วย ใช้เกณฑ์ศูนย์สูตรใหม่ที่ซ้ำเดิม ศูนย์สำเนา geometry หรือ pricing สำหรับ UI ศูนย์คำขอเพิ่มในเส้นทางเดิม งานย้ายโค้ดที่จำนวนสุทธิเพิ่มต้องชี้ขอบเขตที่ลดความซ้ำหรือความเสี่ยงได้ วัดซ้ำหลังรวมไฟล์ ห้ามบีบบรรทัดหรือตัดการตรวจเพื่อเอาตัวเลข

### ข้อพบเรียงตามผลกระทบ

| ระดับ | ขอบเขตและหลักฐานใน Working Tree | สิ่งที่พบและผลกระทบ | เกณฑ์ที่ต้องปิด |
|---|---|---|---|
| Critical | `api/canvas.py` 245–250 · `services/exports.py` 1758–1761,1811 · `services/design_runs.py` 1546 · `generators/dxf_generator.py` 2158,3255 | QA-HARD13 มี Canvas **3** และ manifest CAD **1** แม้ Project, Spec ID และ Run ตรงกัน Snapshot ทั้งสองไม่มีคีย์บนสุด `version` ส่วน export อ่านค่าเริ่มต้น 1 และ Canvas อ่าน ProjectSpec.version | RF00 เก็บตัวอย่างที่ล้มเหลว ตรวจแถว Spec ที่อ้างจริงก่อน RF01 แก้เฉพาะสายข้อมูลรุ่น ทดสอบค่าที่หาย ห้ามเขียนทับหลักฐานเดิม |
| Critical | `src/ai/nlp/pipeline.py` 217–271 · `gemini_extractor.py` 131,170,179,264 · `core/config.py` 107 | ตัวเรียกใช้โมเดลคนละชื่อกับค่าทั่วไป และมีเงื่อนไขข้าม Tier 3 ใน Brief บ้าน การจัดระเบียบ config อาจเปลี่ยนผู้ให้บริการ จำนวนครั้ง และค่าใช้จ่าย | ล็อกสัญญาตามหัวข้อ 3 ถ้าเปลี่ยนแม้เพียงการเรียกที่เพิ่มหรือลด ให้หยุดชุดนั้น |
| Critical | `CanvasPage.tsx` 29–51 · `useDocumentsQuery.ts` 163,243–245 · `package_bundles.py` 276–292 | Canvas เลือก run_id ได้ ส่วน Documents ใช้ schedule และ ZIP ฝั่ง server เลือก Run ล่าสุด ตัวตรวจ ZIP ฝั่งเว็บมีอยู่แล้ว (`scaffoldApi.ts` 985–1086) แต่ยังเลือก ZIP ของ Run เก่าด้วยเส้นทางนี้ไม่ได้ | ใช้ Run ที่เลือกตลอดเส้นทาง ปฏิเสธผลผิดชุด รวมกรณี Run เปลี่ยนระหว่างดาวน์โหลด คงเส้นทางเดิมที่ไม่ระบุ Run |
| Critical | `design_runs.py` 496–588,692–790,1089–1268,1320–1611 | บันทึก Run ก่อน execute, มีการประกอบ geometry ซ้ำตามเงื่อนไข มี civil_v2, MEP และราคาหลัง calculate_house | ตรวจผลหลัง persist และเปิดใหม่ รวมส่งซ้ำ timeout และ transaction ล้มบางส่วน ห้ามยืนยันจาก calculator เพียงชั้นเดียว |
| Major | `issue123/current/{T2,H13}/FLR-PLAN-DXF.zip` → `proofs/drawing_sheet_scorecards.json` | ค่า local_verdict รายแผ่น FAIL 9/10 และ 8/12 ทั้งที่ DXF audit เดิมไม่มีข้อผิดพลาดด้านรูปแบบไฟล์ | แยกความถูกต้องของไฟล์ มิติ ที่มา และการรับรอง แก้จากต้นทางทุกแผ่นที่ทำได้ เก็บรายการรอหลักฐาน |
| Major | `schemas/brief.py` 13–23 · `api/brief.py` 218–221 · `pipeline.py` 220,242,249 | explicit_tier ภายนอกรับ brief/detailed/structured แต่เงื่อนไขบังคับใน pipeline เทียบ tier1/tier2 | บันทึกผลจริงของ enum ทั้งสองขอบเขต ห้ามตีความว่าเท่ากันหรือแก้การเลือกโมเดลแฝง |
| Major | `archetype_catalog.py` 70–93 · `scaffoldApi.ts` 547–559 · `schemas/design_runs.py` 17–27 | ตัวอ่านตรวจข้อมูลบางส่วน ยังไม่พบจุดเรียกเลือก SC ในทางสร้างบ้าน หน้าเว็บส่ง spec_id และ region_code เมื่อมี แต่ API ยังรับ panel_profile, price_book_id ได้ | ข้อมูลแม่แบบต้องถึง Spec ก่อน materialize ตู้และราคาใช้กติกาเดิม ค่าที่ไม่รองรับต้องแจ้ง |
| Major | `brief_contract.py` 253,374–385,399–401,624–630,1276,1338 · `disciplines/solar.py` 173 | ประโยคไทยมีกรณีกำกวม แผงที่ตกหล่นอาจถูก 550 W ค่าเริ่มต้นกลบ | ตรวจค่าต้นทางและที่มา ใช้ 450 W เป็นตัวแยกผล เปลี่ยนถ้อยคำและปุ่มแล้วเทียบทุกชั้น |
| Major | `Viewer3D/Viewer.tsx` 66 · `model.ts` 182–201 · `ifc4_writer.py` 21,89–90 | Viewer ใช้ Z-up อยู่แล้ว GLB หมุน −π/2 รอบ X ตอนส่งออก GUID ผูก Run และ key | ห้ามสลับแกนอีกครั้งหรือบังคับ GUID เดิมข้าม Run ต้องเทียบ ID เชิงตรรกะและตำแหน่ง |
| Minor | `App.tsx` 416–423,539,595–602 | ค่า night เมื่อ URL ไม่กำหนดธีม การใช้ day ทั้งระบบจะเปลี่ยนพฤติกรรม URL เก่า | กำหนด Day Light เฉพาะทางเข้าใหม่ ให้คำสั่งใน URL และการเลือกของผู้ใช้มีผลก่อน |

**สถานะของข้อพบ** เลขรุ่นและผล scorecard เป็นค่าจากไฟล์จริง การชี้จุดอ่านค่า 1 เป็นหลักฐานทางโค้ดที่อธิบายอาการ ต้องยืนยันเส้นทางที่รันจริงและค่าใน DB ก่อนสรุปสาเหตุทั้งหมด ส่วนการตอบกลับล่าช้า การเรียกซ้ำ และรุ่นผิดระหว่างดาวน์โหลดเป็นความเสี่ยงที่ต้องทดสอบ


<a id="baseline"></a>

## 2 · RF00 ทำอะไรก่อน และใช้หลักฐานใด

ให้ RF00 เป็นงานตรวจพฤติกรรมเดิมที่ทำซ้ำได้ แยกสิ่งที่ระบบทำวันนี้ออกจากสิ่งที่ระบบควรทำ รายการที่ผิดอยู่เดิมต้องปรากฏเป็นข้อผิดพลาดที่รู้แล้วพร้อมตัวอย่างที่พิสูจน์ได้ การย้ายโค้ดต้องไม่เพิ่มความผิดพลาด ส่วนการแก้ไขที่ตั้งใจต้องมีการทดสอบก่อนแก้ที่ล้มเหลวและหลังแก้ที่ผ่าน

### 2.1 คู่เทียบที่ล็อกไว้

ใช้ฐานไฟล์ `scratch/p28-draft-rates-1213/` ในเครื่อง ระบุรอบด้วย Project + Spec ID + Run เสมอ

| รายการ | T2Thai | QA-HARD13 |
|---|---|---|
| โฟลเดอร์ต้นทาง | [issueT2ready/T2Thai](../../../scratch/p28-draft-rates-1213/issueT2ready/T2Thai/) | [issueHard13/revision4](../../../scratch/p28-draft-rates-1213/issueHard13/revision4/) |
| โฟลเดอร์ส่งออกเดิม | [issue123/current/T2](../../../scratch/p28-draft-rates-1213/issue123/current/T2/) | [issue123/current/H13](../../../scratch/p28-draft-rates-1213/issue123/current/H13/) |
| Project | `5f168f8a-c995-49a2-a58e-d1e088739e66` | `69c93915-ef88-4187-872e-01cf1423b5a1` |
| Spec | `6d196acb-538c-48ea-9b4f-b02bb717d82c` | `52d9dcff-d40c-45e3-a9c3-f2bdd07e657a` |
| Design Run | `07aa1072-9d4b-44e0-9ff9-f91a49ed607e` | `5fa587a6-8454-4c0c-ba60-e9751ab42889` |
| spec_version จาก Canvas / CAD | 1 / 1 | **3 / 1** คำว่า revision4 เป็นชื่อรอบ |
| ชั้น / นอน / น้ำ / คน / รถ | 1 / 2 / 1 / 3 / 1 | 2 / 4 / 3 / 6 / 2 |
| แปลง / ทิศ / งบที่ป้อน | 60 ตร.ว. / ใต้ / 1,800,000 บาท | 120 ตร.ว. / ตะวันออก / 6,800,000 บาท |
| วงจร / เฟส · น้ำต่อวัน / สำรอง · กำลังปั๊มที่บันทึก | 11 / 1 · 600 / 720 ลิตร · 208.7 W | 21 / 3 · 1,200 / 1,440 ลิตร · 398.9 W |
| Solar ใน calc-local | ready · 7 × 550 W ที่คำนวณไว้ · installed=false | installed · 24 × 575 W |
| ผลสาขา / รายการดิบใน boq.items | 9 / 75 | 9 / 134 |
| cost.item_count / review.pending_count | 57 / 21 | 100 / 40 |
| cost.grand_total_thb ที่เก็บเดิม | 406,305.64 บาท | 914,644.60 บาท |
| PDF/A รวมเอกสารใน CAD / หน้า · DXF | 20 / 53 · 5 | 20 / 82 · 6 |
| Excel 10 เล่ม ค่าที่เก็บกับสูตร · ขาด Z | 660 · 59 จุด | 1,243 · 136 จุด |
| GLB meshes · Lapin FPS ตาม W4 | 85 · 47.142 | 141 · 46.560 |

ตัวเลขเป็นค่าเปรียบเทียบในแฟ้มเดิม ไม่ใช่ราคาก่อสร้างหรือข้อเสนอออกแบบใหม่ จำนวนรายการดิบ จำนวนแถวมีราคา และจำนวนรอตรวจมีขอบเขตต่างกัน ห้ามบวกเพื่ออนุมานยอด ตรวจความสัมพันธ์หนึ่งต่อหลายด้วยรหัสต้นทาง รายการที่รวม แยก หรือตัดออกต้องมีเหตุผล

- ตรวจ SHA-256 ไฟล์ส่งออกทั้ง 32 + 32 เทียบ `issue123/receipt.json` และแฟ้มประกอบใน `artifacts_sha256` ตรง 17/17 แยกจากจำนวนเอกสาร ตรวจ `run-local.json`, `run-snapshot.json` ส่วน architecture_geometry, `cost.json` ส่วน review.run, Canvas และ scene รวมทั้ง design_basis_hash ใน snapshot กับ `proofs/calculation_truth_audit.json` ตรงกับคู่ของตนทั้งสองหลัง
- ค่า SHA-256 ของ receipt คือ `6ea6ea55fd95197991f3d30c86a54a7aa7709ec8b5ca42f882916dad6912d568` ของ run-snapshot ฝั่ง T2 คือ `c3bfc2445f334b35d1cbba49166c05d24cd49ef7653922f2c2a11c95349a0467` และ H13 คือ `29a77b71659c2d2b21458a9232e3224a6bfb90afbddd35b984fe02b426811e6e`
- `calc-local.json` มีผล 9 สาขาต่อหลัง แต่แต่ละแถวไม่มีฟิลด์ Run ที่ระดับบน ต้องเทียบ ID ของ CalcResult กับ Run ก่อนใช้เป็นผลรับรองรายสาขา เอกสาร W4 ตรวจค่า cache ของสูตร Excel และจำลองตัวตนเจ้าของใน ASGI ยังต้องพิสูจน์การคำนวณใหม่และการเข้าสู่ระบบผ่าน UI
- T2 มี `brief-input.txt` และ `brief-result.json` สัมพันธ์กับ Spec นี้ H13 โฟลเดอร์ revision4 ไม่มีคู่ไฟล์ชื่อนี้ ส่วน revision3 ผูก Spec อื่น `c97844a0-0639-4f88-844b-e2d438610caa` จึงต้องตามลำดับ turn, การแก้ Spec และข้อมูลที่บันทึกจาก ProjectSpec รุ่นที่ตรงแบบอ่านอย่างเดียว ถ้าหาไม่ได้ ให้เทียบตั้งแต่ snapshot ลงไปและบันทึกช่องว่างก่อน Spec แยก ใช้ A/B/C สำหรับเทสต์เส้นทางใหม่ ห้ามย้ายข้อความรอบก่อนมาอ้างว่าเป็น input ที่ยืนยันแล้วของ H13
- หลักฐานเดิมเป็นของรุ่นใน receipt ห้ามเรียกว่าเป็นผล Runtime ของ HEAD ปัจจุบัน และห้ามสร้างโครงการหรือ Run ในฐานลูกค้าเพื่อแทนหลักฐานขาด

### 2.2 วิธีเก็บหลักฐานขั้นต่ำ

1. ทำบัญชีแบบอ่านอย่างเดียวของ HEAD, staged, modified, untracked เฉพาะงานนี้ และ SHA-256 ไฟล์ที่เกี่ยวข้องทั้งก่อน MVC กับหลัง MVC ใช้ `git show HEAD:<path>` อ่านต้นฉบับแยกในหน่วยความจำ เก็บสถานะ Python, Node, OS, ฟอนต์, เครื่องพิมพ์, SDK, รุ่นชุดราคา, revision ของ profile และแหล่ง default ห้ามบันทึกค่าลับ
2. แยกสามฐานชัดเจน ได้แก่ ไฟล์ประวัติ W4, Working Tree ที่มีงานท้องถิ่น, และ candidate ของแต่ละการเปลี่ยน ห้ามเอาฐานหนึ่งมาอ้างเป็นผลรันของอีกฐาน อ้างพาธของหลักฐานเดิมพร้อม hash เก็บเฉพาะผลต่างและใบสรุปรอบล่าสุดที่จำเป็นใน scratch ห้ามคัดลอก 64 ไฟล์หรือโครงการใหม่
3. เก็บ request/response ที่ปิดบังข้อมูลผู้ใช้และข้อมูลยืนยันตัวตน สำหรับ Brief, Spec, Run, Canvas, ราคา, export, ดาวน์โหลด ต่อด้วย mapping และที่มา, ผล defaults, runtime payload ก่อน–หลัง, ผลเต็ม 9 สาขา, snapshot หลัง enrich, ตารางราคาตรึง, scene และผลส่งออก เก็บ status, error code, จำนวน retry, ลำดับและจำนวน call ด้วย
4. จับคู่รุ่นและ entity ก่อนเทียบค่า ใน Run เดิมต้องตรง ID และ SHA ทุกไฟล์ที่อ้าง ในการจำลองสองรอบใช้ความสัมพันธ์จาก source ID และแผนที่ ID หนึ่งต่อหนึ่งที่ตรวจย้อนกลับได้ แยกเวลาและ UUID ที่สร้างใหม่เฉพาะฟิลด์ที่อนุญาต ห้ามลบทุก key ที่ชื่อ id หรือ version ออกจาก JSON โดยรวม
5. ในชุดเปรียบเทียบ calculate_house ตัดเฉพาะ `duration_ms` เช่นเดิม ตรวจ mutation ของ input, คำเตือน, errors, ลำดับและสถานะสาขาด้วย ตรวจ AST ของฟังก์ชันที่ย้ายจาก HEAD และค่าคงที่/ตัวเลือก/ตารางหน่วยที่ถูกเรียก ค่าลอยตัวเทียบก่อน format ตาม precision เดิม ค่าเงินระดับแถวและยอดรวมใช้วิธีปัดเดิม ห้ามชดเชยแถวที่ผิดด้วยยอดรวมเท่ากัน
6. ตรวจให้เครื่องมือจับความผิดได้จริงบนข้อมูลจำลองในหน่วยความจำ สลับ Run หนึ่งไฟล์ เปลี่ยนหน่วย m เป็น mm, ฝืนใช้เลขรุ่น 1, หายหนึ่งห้อง, 0 → ค่าว่าง, 450 → 550, เพิ่มแถว BOQ ซ้ำ, เปลี่ยนสูตรแม้ค่า cache เท่าเดิม, ลบสิทธิ์, เพิ่มการเรียก LLM หนึ่งครั้ง ทุกกรณีต้องชี้ตำแหน่งที่ผิดได้
7. ทดสอบเส้นทางเดิมที่ยังไม่มีหลักฐานในระบบทดสอบแยกด้วยข้อมูลสังเคราะห์และฐาน PostgreSQL สำหรับทดสอบเท่านั้น ล้างเฉพาะข้อมูลของการทดสอบนั้น ห้ามเขียน Neon หรือใช้สคริปต์เก่าที่ออกเอกสารซ้ำโดยไม่ได้ตรวจผลข้างเคียง ออกใบสรุปผลที่มี SHA, แฮช diff, ชื่อ test, ผ่าน/ตก/ข้าม, ระยะเวลา, สิ่งที่ยังไม่ได้ตรวจ, ผู้รับผิดชอบ และวิธีย้อนกลับ

### 2.3 เกณฑ์รายแผ่นที่หลุดจากแผนเดิม

อ่าน `FLR-PLAN-DXF.zip` ของแต่ละคู่ในหัวข้อ 2.1 โดยตรง

| ชุด | ผ่านใน scorecard เดิม | กลุ่มที่ต้องปิดจากหลักฐานจริง |
|---|---|---|
| T2 | A2-04 จำนวน 1 จาก 10 | E-SLD, ROOF-PLAN, SITE-PLAN, SECTION-A-A, SECTION-B-B และ ELEV สี่ทิศ |
| H13 | A2-04, S1-01, A2-01, A2-05 จำนวน 4 จาก 12 | E-SLD, ROOF-PLAN, SECTION-A-A, SECTION-B-B และ ELEV สี่ทิศ |

- แยกตรวจ E_SLD_MAIN_BREAKER ใน H13, ROAD_FRONTAGE ใน T2, drainage_system, SECTION_ROOF_SOURCE_GAP และ ELEVATION_ROOF_SOURCE_GAP จากข้อมูลที่แช่แข็ง ตรวจ source_openings ในด้านเหนือ T2 ถ้าต้นทางยืนยันเป็นศูนย์ ต้องแสดงที่มาว่าเป็นศูนย์จริงและผ่านเกณฑ์ศูนย์แบบมีหลักฐาน ห้ามวาดหน้าต่างสมมติหรือข้ามกฎ
- `proofs/cross_artifact_verdict.json` ยังเป็น NEEDS_EVIDENCE เพราะ ZIP ไม่มี PDF แปลนสำหรับเทียบมิติ ทั้งสองชุดมี `FLR-PLAN-PDF.pdf` ข้าง ZIP อยู่แล้ว ให้ผูกไฟล์พี่น้องด้วย Run และ hash ตรวจทุก floor กับ dim_label_map และ dim_source_map ก่อนพิจารณาเปลี่ยนแพ็กเกจ
- `proofs/cad_truth_manifest.json` ระบุค่าคลาดเคลื่อน 1.0 มม. ส่วนเป้าหมายจุดร่วม 3D ใหม่กำหนด <0.1 มม. ต้องวัดสองเกณฑ์แยก `cad_acceptance_verdict.json` ยังรอ drafting, native และ human เปิด DXF ด้วยโปรแกรม CAD ที่อ่านไฟล์จริง ตรวจตัวหนังสือไทย เส้น มิติ สเกล และการตัดขอบของทุกแผ่น เปรียบเทียบกับ PDF คู่กัน Lapin ใช้ตรวจ 3D ต่างหาก
- RF00 ปิดงานบันทึกฐานได้เมื่อทำซ้ำผลและพิสูจน์ตัวตรวจจับความผิดได้ เกณฑ์ที่ยังตกคงสถานะ FAIL หรือ NEEDS_EVIDENCE พร้อมเจ้าของ ห้ามอ้างความถูกต้องด้าน CAD หรือนำร่องรุ่นที่มีผลเสียใหม่ก่อนแก้



<a id="calls"></a>

## 3 · ขอบเขตที่ห้ามเปลี่ยน LLM, Secret, API และผลข้างเคียง

### เส้นทางที่เรียกจริง

1. `src/frontend/src/App.tsx` 70–72,949 ใช้ BriefChat ที่โหลดเมื่อเข้าใช้งาน `pages/BriefModePage.tsx` ยังอยู่ แต่การแก้เฉพาะหน้านั้นไม่ถึงจุดเข้าหลัก ใช้ `BriefMode/useBriefConversation.ts` 228–238 → `services/scaffoldApi.ts` 459–467 ส่ง POST `/api/v1/brief/projects/{project_id}/turns` พร้อม preliminary=true, conversation_id และ input ประเภท text โดย API ที่ไม่ได้ระบุ preliminary ยังมีค่าเริ่มต้น false
2. `api/brief.py` 174–221 ใช้สิทธิ์โครงการและ AIGovernanceService ก่อนทำงาน ประเมิน prompt_tokens ตาม `max(1, len(content) // 4)` แยกจากการเรียกโมเดลจริง รักษา quota, การบันทึก, ค่าใช้จ่ายที่ระบบติดตาม และสถานะปฏิเสธ
3. `src/ai/nlp/pipeline.py` เริ่มจาก `src/ai/rag/brief_contract.py` ใช้ตัวช่วยตามช่องสำคัญที่ขาด Tier 3 เฉพาะเมื่อไม่เข้า residential profile, ยังต้องยกระดับ และเปิด Gemini ตามทางเดิม ตรวจ routing ก่อน–หลังการแก้ช่องภาษาไทยด้วย หากการเติมช่องทำให้เส้นทางเรียกเปลี่ยน ให้แยกการแก้ค่าไว้หลังการตัดสินใจเดิม หรือหยุดส่งส่วนนั้น ห้ามเพิ่มการเรียกหลอกเพื่อให้จำนวนตรง
4. `src/ai/nlp/gemini_extractor.py` กำหนด `gemini-2.0-flash-lite`, เวลา 10 วินาที ใช้ key ที่ inject หรือชื่อ `GOOGLE_API_KEY` แล้วเรียก `genai.Client` → `models.generate_content(model=..., contents=prompt)` ค่า `LLM_MODEL_NAME` ใน `app/core/config.py` 107 เป็น `gemini-2.5-flash-lite` ห้ามย้ายชื่อหลังไปแทนตัวแรก ห้ามเปลี่ยน prompt, schema การสกัด, SDK, endpoint, model, token policy หรือเพิ่ม retry เอง
5. ไฟล์ `src/backend/requirements.txt` และ `src/ai/requirements.txt` บรรทัด 44 ระบุ `google-generativeai>=0.8.0` ส่วน extractor นำเข้า `from google import genai` และระบุ `google-genai` ในข้อความกรณีขาด SDK ตรวจ metadata ใน phase28i-ci312 พบตัวแรก 0.8.6 ไม่พบ distribution ตัวหลัง นี่เป็นความเสี่ยงเรื่องการเข้าถึง Tier 3 ไม่ยืนยันว่า Cloud เสีย ให้ตรวจ resolved packages ของ image เดิมและ candidate แบบไม่อ่านค่าลับ ใช้ mock พิสูจน์สาขาที่เรียกและสาขาที่คืนค่าว่าง ห้ามติดตั้งหรือเปลี่ยน dependency ในงานนี้
6. `api/brief.py` 141–171,251 · `api/rag.py` 41–63 · `services/rag/client.py` · `services/rag/service.py` แยกการค้น RAG จากการเรียก Gemini โดยใช้ top_k=5, intent=brief_mapping, embedding_mode=none ในคำขอ Brief เลือก external ตาม APP_RUNTIME_ROLE และ RAG_SERVICE_URL มิฉะนั้นใช้ RagService เดิม คง POST /api/v1/rag/search, RAG_AUTH_MODE, RAG_TIMEOUT, audience, token cache, X-Serverless-Authorization สำหรับบริการและ Authorization สำหรับผู้ใช้ คงข้อผิดพลาด 503 ของทาง external และจำนวน/ที่มาของ citations คุณสมบัติ embeddings อื่นคงเดิม
7. เมื่อผ่านเงื่อนไข `advance_turn` → `SpecCompiler.compile` → `materialize_brief_to_rooms` ที่ `api/brief.py` 230,285–368 ข้อมูลที่ลูกค้ายืนยันมีผลก่อนค่าร่าง ตรวจการยืนยันคำแก้ คงห้องหรือทางเดินที่ได้รับการป้องกัน และจัดการ rollback/commit เดิม
8. หลังสั่งสร้างแบบ `useBriefConversation.ts` 420–474 → POST `/api/v1/projects/{project_id}/design-runs` → `api/design_runs.py` 69–81 เรียก create แล้ว execute แยกกัน รักษา payload เดิมเมื่อไม่มี SC ห้ามแทรกข้อความภาพหรือรหัสสินค้าลงใน prompt และห้ามสั่งสร้างซ้ำจากการ render หรือเปิดหน้าเก่า

### วิธีพิสูจน์ว่าจุดเรียกไม่เปลี่ยน

| กรณี | สิ่งที่สังเกตด้วย spy หรือ transport จำลอง | เงื่อนไขหยุด |
|---|---|---|
| เปิดแกลเลอรี เลื่อนรูป ปรับการ์ด พิมพ์แต่ยังไม่ส่ง หมุนโมเดล | โหลดเฉพาะรูปและข้อมูลที่จำเป็น ตรวจจำนวน POST, turn, quota, LLM, RAG และ Run | มีผลข้างเคียงใดก่อนยืนยันหรือการเรียก AI เพิ่ม |
| Brief บ้านครบ / ขาดบางช่อง / แก้คำตอบ | token estimate, governance, Tier 1/2, เกณฑ์ Tier 3, จำนวน citation, HTTP payload, ลำดับอัปเดต | เรียก Gemini บนเส้นทาง residential ที่เดิมข้าม หรือกฎเก่าเปลี่ยนแม้ตัวเลขปลายทางเท่ากัน |
| ข้อความที่เข้า Tier 3 จริงตามเงื่อนไขเดิม | ทดสอบ SDK ปลอมทั้งสำเร็จ ไม่มี key, import ไม่ได้, timeout, response ว่าง/ผิดรูป, provider error | เปลี่ยนชื่อโมเดล/เวลา/คำสั่ง/การจัดการข้อผิดพลาด หรือ trigger เมื่อไม่ควรเรียก |
| RAG ในเครื่อง / Gateway / ถูกปฏิเสธ / 503 | เทียบชื่อ header และชนิด credential โดยใช้ค่าเทียม เทียบ method, path, timeout, payload, token refresh และผลใน DB | ส่ง header สลับหน้าที่ ข้ามสิทธิ์ ออกเน็ตโดยไม่คาดหมาย หรือคิด quota ซ้ำ |
| เครือข่ายช้า กดสองครั้ง เปลี่ยนผู้ใช้ เปลี่ยนโครงการ สองแท็บ | เก็บลำดับ request และการแก้ไขข้อมูล นับหนึ่งผลต่อความตั้งใจ ตรวจกรณี timeout หลัง server commit | นำผลเก่ามาทับ โครงการหรือราคาข้ามบัญชี สร้าง Run ใหม่เพราะ UI retry |
| การตั้งค่าและการออก release | เทียบเฉพาะชื่อแหล่งอ้างอิง Secret, รุ่นอ้างอิง, account/role, ตัวแปรจำเป็น, image digest, package และลำดับเลือกค่า | พบการเปลี่ยน binding, การปลดล็อกสิทธิ์, เปลี่ยน endpoint หรือไม่ทราบว่ารุ่นใดรับ traffic |

เก็บ hash เฉพาะซอร์สที่ติดตามและข้อมูลสังเคราะห์ ค่าลับจริง, ส่วนหัวที่มี token, cookie, connection string, .env, raw prompt ลูกค้า และไฟล์ auth ห้ามอยู่ใน trace, HAR, screenshot, bundle, log หรือ Git ใช้ตัวดักที่ขอบ SDK/HTTP เดิมและกัน network ใน unit test ห้ามทำ LLM อีกตัวเป็นผู้ตัดสิน เปรียบเทียบคำตอบที่แปรผันด้วยผลจำลองเดียวกัน การเรียกจริงหากต้องทวนให้ทำเฉพาะ acceptance เดิมที่ได้รับอนุญาตและไม่ยิงซ้ำเพื่อเปรียบเทียบ

### งาน UI ที่ไม่ต้องเพิ่มการเรียก

เก็บร่างที่แก้เฉพาะในเครื่องก่อนส่ง ใช้ state หลักหนึ่งชุดสำหรับฟิลด์กับที่มา การ์ดแก้เฉพาะค่านั้น เก็บข้อความอิสระและส่วนที่แปลไม่ได้ไว้ กรณีข้อความไทยกำกวมให้แสดงว่ารอทวน เมื่อส่งจริงจึงใช้ผล mapping จาก Controller เดิม ทำ two-way sync แบบนี้โดยไม่มี parser วิศวกรรมหรือ AI ใน React ตัวเลือกภาพเป็น metadata รุ่นที่ระบุชัดในขอบเขต Spec แยกจากข้อความที่เข้าโมเดล อนุญาตเฉพาะค่าเพิ่มที่ตรวจแล้ว และต้องผ่าน client เก่ากับ server ใหม่ รวมทั้ง client ใหม่ที่ server เดิมยังไม่รองรับ

<a id="math"></a>

## 4 · สัญญาการคำนวณและการเก็บผล

`src/backend/app/services/calculators/orchestrator.py` 49–110 มีผลเก้าสาขา เรียกตามลำดับตาราง ตัวช่วย electrical_loads, inputs, supply ไม่เพิ่มจำนวนสาขา รักษาสถานะสำเร็จ/ผิดพลาดและการทำงานต่อเมื่อบางสาขาล้มเหลว ห้ามขนานงานที่ยังมีผลต่อกัน

| รหัสสูตร | ต้นทางใน calculators และส่วนที่เรียก | ค่าที่ต้องเทียบก่อนและหลัง |
|---|---|---|
| F0 | `runtime_spec.py`, `schemas/runtime_house_spec.py`, `inputs.py`, `supply.py` | provenance, aliases program.occupant_count/occupants, program.parking_count/site.car_count, แปลงหน่วย, 0/false/ไม่ระบุ/ขัดกัน, default และ override |
| F1 | `disciplines/architecture.py`, `architecture.py`, `wall_datum_source.py`, `roof_geometry.py`, `floor_plate_source.py` | การลบช่องว่างจาก polygon, ผิวจริง/แกน, ห้องและพื้นที่รายชั้น ความยาวผนัง หลังคา ช่องเปิด ที่จอด กรอบแปลง |
| F2 | `disciplines/sanitary.py`, `sanitary.py`, `services/sanitary_supply_source.py` | จำนวนสุขภัณฑ์ น้ำใช้ ปริมาตรสำรองกับขนาดถังที่เลือก แรงดัน เฮด กำลังปั๊ม หน่วย ตำแหน่งและการแยกระยะฉาย |
| F3 | `disciplines/hvac.py`, `hvac.py`, `electrical_ownership.py` | ขอบเขตห้อง BTU กำลังไฟ ชั่วโมง น้ำหนักคอยล์ร้อน EER/SEER และการส่งโหลดครั้งเดียว |
| F4 | `disciplines/earthing.py`, `earthing.py`, `mep_design_basis.py` | ข้อมูลนำเข้า ขนาดและหน่วยสายดิน หลักดิน ผลและคำเตือน |
| F5 | `disciplines/electrical.py`, `electrical_loads.py`, `breaker_sizer.py`, `wire_sizer.py`, `voltage_drop.py`, `conduit_sizer.py` | W/VA, pf, demand, กระแส เฟส ความไม่สมดุล สาย แรงดันตก ท่อ วงจร ตู้ LP-1 รวมโหลด HVAC ปั๊ม EV และเจ้าของโหลด |
| F6 | `disciplines/solar.py`, `solar.py` | none/ready/installed, kWh ต่อวัน กำลังต่อแผง จำนวนแผง/string พื้นที่หลังคาที่ใช้ได้ น้ำหนัก ต้นทุน และการปัดเศษ |
| F7 | `disciplines/rcd.py`, `rcd_checker.py` | ผลรายวงจร ความต่าง MCB/RCBO จำนวนขั้ว พิกัดและ RCD การป้องกันที่มีในตัวไม่ถูกนับเพิ่ม |
| F8 | `disciplines/civil.py`, `civil.py`, `civil_v2/pipeline.py`, `civil_v2/profile_v2.py` | แรงจากหลังคา แผง ถัง แอร์ ชุดโหลด แนวถ่ายแรง เสา คาน พื้น ฐานเดี่ยว/ร่วม เหล็ก แบบหล่อ แหล่งข้อมูลดินและรุ่นวิธีคำนวณ |
| F9 | `disciplines/boq.py`, `boq.py`, `preliminary_boq.py`, `estimate_reference.py`, `generators/estimate_review.py` | source IDs, ราคาแช่แข็ง รุ่นบัญชี หน่วย จำนวน เผื่อสูญเสีย วัสดุ แรงงาน VAT การปัดตามสูตรเดิม รายการตกหล่น/ซ้ำ/ไร้ที่มา |
| FX | `services/design_runs.py`, `architecture_snapshot.py`, `mep_geometry_enrichment.py`, `services/exports.py` | ข้อมูลหลังจัดแนว โยธา V2, MEP, การลงราคา, สถานะและคำเตือนเมื่อเปิดจากฐานข้อมูลเทียบทุกเอกสาร |
| — | ไม่มีสูตรในงานนั้น | คงค่าเดิม ไม่มีการคำนวณเพิ่มโดย View |

**เส้นทางหลังคำนวณ** การทดสอบต้องครอบคลุมการเลือกฐานราคาและภูมิภาคก่อน execute, โหลดห้องเดิมหรือเติมผังเมื่อเงื่อนไขเดิมกำหนด, สร้าง geometry snapshot, calculate_house, ปรับฐานและคาน, civil_v2, เลือกโปรไฟล์ตู้ตามข้อมูลจริง, enrich MEP, ผูกหลักฐานและบันทึกผล, สร้าง BOQ/price_snapshot และบันทึกสรุป เปิดอ่านจากฐานอีกครั้งเทียบกับไฟล์ ห้ามหยุดที่ฟังก์ชันกลาง

**ราคากลาง** `estimate_reference.py` 370–381 เลือกบัญชีฐานข้อมูลก่อน ใช้แฟ้มสำรองเฉพาะกรณีไม่มีบัญชีและอนุญาตตามพารามิเตอร์ บัญชีเสียหรือข้อมูลไม่ครบต้องรายงาน คงข้อมูลเสริมแยกจากบัญชีที่ใช้จ่ายจริง ทดสอบเปลี่ยนราคากลางหลังสร้าง Run แล้วราคาเก่าคงเดิม รวม 6 ภาคตาม enum เดิมและ 3 โปรไฟล์ตู้ตาม `schemas/design_runs.py` 20–21 ทดสอบชุดที่รองรับและชุดต้องปฏิเสธ รวม auto ที่ไม่ส่งค่า ห้ามบังคับโปรไฟล์เดียวหรือถือว่าทุกคู่ใช้งานได้


<a id="work"></a>

## 5 · ลำดับงานย่อยที่เสนอ

**61 งานย่อย ไม่ใช่จำนวนบั๊ก** จัด 48 ข้อเดิมให้มีผู้รับผิดชอบหลักข้อเดียว ส่วนการพิสูจน์ซ้ำหลังเชื่อมระบบแยกจากเจ้าของหลัก

| เฟส | จำนวน | ผลที่ต้องได้ก่อนเดินหน้า |
|---|---:|---|
| [RF00](#rf00) | 11 | ฐานเปรียบเทียบและตัวตรวจพบข้อผิดจริง แยกหลักฐานเก่าและรายการยังไม่ยืนยัน |
| [RF01](#rf01) | 8 | รักษางานเดิม แยกความรับผิดชอบโดยผลไม่เปลี่ยน จากนั้นแก้ที่มารุ่นและความเสี่ยงส่งซ้ำแยกชุด |
| [RF02](#rf02) | 4 | ดูภาพ 12 แบบและข้ามไปทางเดิมได้ ไม่มีการสร้างโมเดลแทนภาพ |
| [RF03](#rf03) | 8 | ค่าจากการ์ดและข้อความไทยไปถึง Spec และ Run ได้ครบ |
| [RF04](#rf04) | 6 | ผัง MUJI ก่อน HIP มีระดับและตำแหน่งตรวจได้ |
| [RF05](#rf05) | 9 | ผลวิศวกรรมและรายการ BOQ ตรวจย้อนถึงวัตถุได้ |
| [RF06](#rf06) | 5 | ฉากเดียวกัน เว็บ IFC GLB Lapin และผลวัดเครื่องจริง |
| [RF07](#rf07) | 5 | Studio ระบุ Run ถาวรและยืนยันไฟล์รายชนิด |
| [RF08](#rf08) | 5 | ผ่านคู่แรก ขยายทีละแบบ ย้อนรุ่นได้ และตรวจการเปิดใช้เมื่ออนุญาต |

**วิธีอ่านบัตรงาน** เลข C001 เป็นต้นไปเป็นลำดับการเปลี่ยนแปลงที่เสนอหลังอนุมัติ ไม่ใช่ Git SHA ไม่สร้าง commit เปล่าให้รายการตรวจอย่างเดียว หากจำเป็นต้องแบ่ง ให้ส่งส่วนย่อยตามลำดับย่อยที่กำกับ ทุก commit ต้องใช้งานและย้อนแยกได้ เส้นทางไฟล์เป็นจุดที่ตรวจหรือแก้เท่าที่จำเป็น ภายใน RF00 ให้อ่านต้นทางอย่างเดียว สร้างเฉพาะชุดเปรียบเทียบและหลักฐานเมื่อเริ่มงานจริง

- M คือข้อมูลและผลคำนวณ C คือตัวควบคุม V คือส่วนแสดงผลหรือส่งออก ตัวเลขหลัง F ใช้บัญชีสูตรในหัวข้อ 4 เครื่องหมาย — หมายถึงไม่มีสูตรที่แก้
- คงพฤติกรรมเดิมทุกข้อยกเว้นผลต่างที่ระบุในเงื่อนไขรับงาน งานย้ายโค้ดยอมรับผลต่างด้านโครงสร้างไฟล์เท่านั้น งานแก้พฤติกรรมต้องมีตัวอย่างที่ล้มเหลวก่อนพร้อมรายการค่าปลายทางที่ยอมให้เปลี่ยน
- แต่ละบัตรใช้ชื่อชุดตรวจตาม [คำสั่งท้ายเอกสาร](#commands) ร่วมกับกรณีผ่านและปฏิเสธที่ระบุ หากคำสั่งเดิมยังไม่ทดสอบเงื่อนไข ให้เพิ่มกรณีในชุดนั้นก่อนเปลี่ยน runtime ห้ามใช้ผลชุดเดิมแทนการตรวจที่เพิ่มใหม่
- ในอนาคตให้แยกหลักฐาน RF00 ออกจากไฟล์ runtime ที่เตรียมไว้เดิม และแยกเอกสาร/บอร์ดออกจาก commit การเปลี่ยนพฤติกรรม ทวนสถานะหลังแต่ละชุด ห้าม stage รวม ห้าม reset, checkout ทับ, สร้าง branch/worktree หรือสำเนาโปรเจกต์ หากถอยหลังให้ปิดเฉพาะเส้นทางใหม่หรือย้อน commit ที่เป็นของงานนั้นหลังตรวจ dependency ย้อนลำดับ

<a id="rf00"></a>

### RF00 · เก็บพฤติกรรมตั้งต้นก่อนแก้ระบบ

<a id="t0001"></a>

#### RF00.01 · ระบุฐานงานที่ทำซ้ำได้

**C001** · C · สูตร — · เริ่มที่นี่

- **จุดตรวจ** [AGENTS.md](../../../AGENTS.md) · [ACTIVE_RELAY_BOARD.json](../../../src/docs/outputs/ACTIVE_RELAY_BOARD.json) · [orchestrator.py](../../../src/backend/app/services/calculators/orchestrator.py) · [disciplines](../../../src/backend/app/services/calculators/disciplines) · [briefPresets.ts](../../../src/frontend/src/components/BriefMode/briefPresets.ts)
- **ความเสี่ยง** P0 งานในเครื่องหายเมื่อดูเฉพาะ Git
- **รับเมื่อ** คงทั้ง 12+36 แยกไฟล์แผนใหม่เป็นเอกสาร ตรวจ import ที่ยังไม่ track ทุกตัว บันทึก hash และรายการยกเว้นก่อนเทียบ
- **ทดสอบ** `GIT`
- **ย้อนกลับ** ยกเลิกบัญชีที่เก็บผิด ตรวจซ้ำจากไฟล์เดิมโดยไม่คืนทับ

<a id="t0002"></a>

#### RF00.02 · ตรึงคู่เทียบและตามข้อมูลก่อนสร้าง Spec

**C002** · M · สูตร F0 FX · ก่อนทำ [RF00.01](#t0001)

- **จุดตรวจ** [receipt.json](../../../scratch/p28-draft-rates-1213/issue123/receipt.json) · [T2Thai](../../../scratch/p28-draft-rates-1213/issueT2ready/T2Thai) · [revision4](../../../scratch/p28-draft-rates-1213/issueHard13/revision4) · [run_results.py](../../../src/backend/app/models/run_results.py)
- **ความเสี่ยง** P0 อ้าง revision ผิดหรือสร้างงานซ้ำ
- **รับเมื่อ** ตรวจ 3 ID และ hash ทุกชั้น สลับ Run ต้องตก ตรวจความสัมพันธ์ CalcResult และหลักฐานต้นทาง H13 ระบุระดับที่ยังเทียบไม่ได้
- **ทดสอบ** `PIN`
- **ย้อนกลับ** ถอนคู่ที่หลักฐานขัดกัน เก็บไฟล์ต้นฉบับ

<a id="t0003"></a>

#### RF00.03 · ทดสอบรุ่น H13 ที่ขัดกันก่อนแตะตัวออกเอกสาร

**C003** · M→C · สูตร FX · ก่อนทำ [RF00.02](#t0002)

- **จุดตรวจ** [canvas.py](../../../src/backend/app/api/canvas.py) · [exports.py](../../../src/backend/app/services/exports.py) · [design_runs.py](../../../src/backend/app/services/design_runs.py) · [dxf_generator.py](../../../src/backend/app/services/generators/dxf_generator.py)
- **ความเสี่ยง** P0 เลขรุ่น 1 กลบค่า 3
- **รับเมื่อ** ทดสอบให้ตรวจพบ 3 กับ 1 ในแฟ้มเก่า และเลขถูกทั้งสองทางในตัวอย่างควบคุม ตรวจ Spec ID กับ version ในฐานอ่านอย่างเดียว ห้ามเปลี่ยนไฟล์เก่า
- **ทดสอบ** `PIN` + `ROUND` + `CAD`
- **ย้อนกลับ** ยกเลิกเฉพาะตัวเทียบที่จับคู่ผิด คงผลต่างในทะเบียน

<a id="t0004"></a>

#### RF00.04 · ตรึง URL, API, ตัวตน และการแยกโครงการ

**C004** · C/V · สูตร — · ก่อนทำ [RF00.01](#t0001)

- **จุดตรวจ** [App.tsx](../../../src/frontend/src/App.tsx) · [authStore.ts](../../../src/frontend/src/stores/authStore.ts) · [scaffoldApi.ts](../../../src/frontend/src/services/scaffoldApi.ts) · [dependencies.py](../../../src/backend/app/auth/dependencies.py) · [auth.py](../../../src/backend/app/api/auth.py)
- **ความเสี่ยง** P0 เข้าหน้าเก่าไม่ได้หรือข้ามบัญชี
- **รับเมื่อ** ทำตาราง path, method, schema, status, header ที่จำเป็นและสิทธิ์ต่อ role ตรวจ anonymous, หมดอายุ, owner, engineer, contractor และบัญชีอื่น ต้องไม่มีข้อมูลตกค้าง
- **ทดสอบ** `AUTH` + `UI` + `SMOKE`
- **ย้อนกลับ** คืน fixture และ route map เดิม ตัด trace ที่มีข้อมูลจริง

<a id="t0005"></a>

#### RF00.05 · ล็อกการเรียก AI และ Secret ทุกเส้นทาง

**C005** · C/M · สูตร — · ก่อนทำ [RF00.04](#t0004)

- **จุดตรวจ** [brief.py](../../../src/backend/app/api/brief.py) · [rag.py](../../../src/backend/app/api/rag.py) · [governance.py](../../../src/backend/app/services/ai_governance/governance.py) · [client.py](../../../src/backend/app/services/rag/client.py) · [service.py](../../../src/backend/app/services/rag/service.py) · [pipeline.py](../../../src/ai/nlp/pipeline.py) · [gemini_extractor.py](../../../src/ai/nlp/gemini_extractor.py) · [embeddings.py](../../../src/ai/rag/embeddings.py) · [config.py](../../../src/backend/app/core/config.py)
- **ความเสี่ยง** P0 รูปแบบ Brief ใหม่เปลี่ยน Tier หรือค่าใช้จ่าย
- **รับเมื่อ** ใช้ spy ตามหัวข้อ 3 ตรวจทุกสาขา รวม malformed, quota, ไม่มี SDK, ไม่มี key และ 503 ตรวจเทียบกรณีที่ตั้งใจเพิ่ม call ต้องตก
- **ทดสอบ** `IA` + `NLP` + `TURN` + `LOCK`
- **ย้อนกลับ** ถอดตัวดักที่ใช้เฉพาะ test คืน test fixture ห้ามสลับ Secret

<a id="t0006"></a>

#### RF00.06 · วัด Brief เดิมก่อนมีภาพเลือก

**C006** · V→C→M · สูตร F0 · ก่อนทำ [RF00.02](#t0002) · [RF00.05](#t0005)

- **จุดตรวจ** [BriefChat.tsx](../../../src/frontend/src/components/BriefMode/BriefChat.tsx) · [briefPresets.ts](../../../src/frontend/src/components/BriefMode/briefPresets.ts) · [useBriefConversation.ts](../../../src/frontend/src/components/BriefMode/useBriefConversation.ts) · [briefMappingAdapter.ts](../../../src/frontend/src/components/BriefMode/briefMappingAdapter.ts) · [brief_contract.py](../../../src/ai/rag/brief_contract.py) · [conversation_state.py](../../../src/ai/nlp/conversation_state.py) · [spec_compiler.py](../../../src/ai/nlp/spec_compiler.py)
- **ความเสี่ยง** P0 ค่า 0, คำปฏิเสธ และข้อมูลลูกค้าหาย
- **รับเมื่อ** บันทึก T2, H13 ตามระดับที่พิสูจน์ได้ และประโยค A/B/C ครบคำ ตรวจ 10 กลุ่ม 25 ปุ่ม 42 คู่ เก็บผลผิด IN01–08 ให้เห็นที่ช่องแรกที่ต่าง
- **ทดสอบ** `BRIEF` + `TURN` + `NLP`
- **ย้อนกลับ** ถอนเฉพาะตัวอย่างผิดรุ่น ห้ามปรับผลคาดหวังเพื่อกลบข้อพบ

<a id="t0007"></a>

#### RF00.07 · ล็อกสูตรและผลก่อน–หลังการย้าย MVC

**C007** · M · สูตร F0–F9 · ก่อนทำ [RF00.01](#t0001) · [RF00.02](#t0002)

- **จุดตรวจ** [orchestrator.py](../../../src/backend/app/services/calculators/orchestrator.py) · [house_result.py](../../../src/backend/app/services/calculators/house_result.py) · [disciplines](../../../src/backend/app/services/calculators/disciplines) · [runtime_spec.py](../../../src/backend/app/services/runtime_spec.py) · [runtime_house_spec.py](../../../src/backend/app/schemas/runtime_house_spec.py)
- **ความเสี่ยง** P0 สูตรเดิมถูกเปลี่ยนตอนแยกไฟล์
- **รับเมื่อ** ใช้ผลเดิม 20/20 และ 14/14 เฉพาะ source ตรง เก็บรายการฟังก์ชันนำเข้าแยกสาขา เทียบ input mutation และผลเต็ม ตรวจ detector ด้วยตัวเลขผิดหนึ่งตัว
- **ทดสอบ** `CORE` + `CONTRACT` + `AST`
- **ย้อนกลับ** ถอนคู่เทียบที่ source ไม่ตรง ไม่แก้ฟังก์ชันหรือลด tolerance

<a id="t0008"></a>

#### RF00.08 · เก็บเส้นทาง Run หลังคำนวณและยอดก่อนส่งออก

**C008** · C→M · สูตร F0–F9 FX · ก่อนทำ [RF00.03](#t0003) · [RF00.07](#t0007)

- **จุดตรวจ** [design_runs.py](../../../src/backend/app/services/design_runs.py) · [architecture_snapshot.py](../../../src/backend/app/services/architecture_snapshot.py) · [pipeline.py](../../../src/backend/app/services/calculators/civil_v2/pipeline.py) · [mep_geometry_enrichment.py](../../../src/backend/app/services/mep_geometry_enrichment.py) · [estimate_reference.py](../../../src/backend/app/services/calculators/estimate_reference.py) · [estimate_review.py](../../../src/backend/app/services/generators/estimate_review.py)
- **ความเสี่ยง** P0 กดซ้ำ, ข้อมูลหลังบันทึกเปลี่ยน, ยอดอ้างอิงปน
- **รับเมื่อ** เก็บ hash input/geometry/MEP, status, ราคาและผล readback ผูก Run เดิมที่ถูกต้อง เพิ่มราคาหรือรายการซ้ำใน fixture ต้องตก
- **ทดสอบ** `ROUND` + `STRUCT` + `COST` + `CONTRACT`
- **ย้อนกลับ** จำกัดการทำซ้ำใน DB ทดสอบ กลับไปอ่าน snapshot ที่ตรึง

<a id="t0009"></a>

#### RF00.09 · ตั้งฐานตรวจแฟ้ม 32 รายการและสิทธิ์แบบแยกรอบ

**C009** · M/V · สูตร F9 FX · ก่อนทำ [RF00.04](#t0004) · [RF00.08](#t0008)

- **จุดตรวจ** [exports.py](../../../src/backend/app/services/exports.py) · [package_bundles.py](../../../src/backend/app/services/package_bundles.py) · [drawing_sheet_scorecard.py](../../../src/backend/app/services/generators/drawing_sheet_scorecard.py) · [cross_artifact_verifier.py](../../../src/backend/app/services/generators/cross_artifact_verifier.py) · [useDocumentsQuery.ts](../../../src/frontend/src/components/useDocumentsQuery.ts)
- **ความเสี่ยง** P0 เปิดได้แต่ผิดข้อมูล ผิดบัญชี หรือคำนวณใหม่ไม่ตรง
- **รับเมื่อ** บันทึกผลรายแผ่นทั้ง 22 แยกเปิดไฟล์กับเกณฑ์แหล่งข้อมูล สลับไฟล์ต้องตก ตรวจ ZIP ว่าง บางส่วน ครบ ผิดผู้รับ และข้อจำกัด cache สูตร
- **ทดสอบ** `PIN` + `CAD` + `SHEET` + `EXPORT` + `FILE`
- **ย้อนกลับ** คืนเฉพาะข้อมูลจำลอง ยึดไฟล์ W4 เดิมแบบอ่านอย่างเดียว

<a id="t0010"></a>

#### RF00.10 · กำหนดฐาน UI, การหมุนโมเดล และค่าใช้ทรัพยากร

**C010** · V · สูตร FX · ก่อนทำ [RF00.04](#t0004) · [RF00.08](#t0008)

- **จุดตรวจ** [CanvasPage.tsx](../../../src/frontend/src/components/Canvas2D/CanvasPage.tsx) · [Viewer.tsx](../../../src/frontend/src/components/Viewer3D/Viewer.tsx) · [model.ts](../../../src/frontend/src/components/Viewer3D/model.ts) · [scene.ts](../../../src/frontend/src/components/Viewer3D/scene.ts) · [scene_compiler.py](../../../src/backend/app/services/bim_lapin/scene_compiler.py)
- **ความเสี่ยง** P1 เอา FPS เดิมไปรับรองรายละเอียดชุดใหม่
- **รับเมื่อ** บันทึกเครื่อง ฉาก browser รุ่น Lapin เวลาเย็น/อุ่น frame time หน่วยความจำ draw calls และการเปิดปิดหน้า เก็บภาพอ้างอิงแยกเว็บกับ Lapin
- **ทดสอบ** `CV` + `VIEW` + `MODEL` + `PERF`
- **ย้อนกลับ** ทิ้งค่าที่เทียบเครื่องหรือฉากไม่ได้และคงค่าเดิมพร้อมข้อจำกัด

<a id="t0011"></a>

#### RF00.11 · ตัดสินความพร้อมก่อนเริ่มย้ายโค้ด

**C011** · C · สูตร F0–F9 FX · ก่อนทำ [RF00.05](#t0005) · [RF00.06](#t0006) · [RF00.07](#t0007) · [RF00.08](#t0008) · [RF00.09](#t0009) · [RF00.10](#t0010)

- **จุดตรวจ** [SCAFFOLD_ARCHETYPE_MVC_AUDIT_20261214.md](../../../src/docs/outputs/SCAFFOLD_ARCHETYPE_MVC_AUDIT_20261214.md) · [REVIEW_PACKET_CONTRACT.md](../../../src/docs/governance/REVIEW_PACKET_CONTRACT.md) · [receipt.json](../../../scratch/p28-draft-rates-1213/issue123/receipt.json)
- **ความเสี่ยง** P0 นับผลเดิมซ้ำและซ่อนช่องว่าง
- **รับเมื่อ** รวบรวมผลที่มีรุ่นตรงกัน ทุกรายการมีหลักฐานหรือส่วนที่ยังขาดและผู้รับผิดชอบ ตรวจว่าตัวอย่างผิดถูกจับครบ ส่วนที่ไม่มีฐานห้ามอ้าง parity หรือย้ายข้ามโดยพลการ
- **ทดสอบ** `GIT` + `PIN` + `LOCK`
- **ย้อนกลับ** คงระบบเดิม ปิดเฉพาะคิวที่หลักฐานไม่พอ

<a id="rf01"></a>

### RF01 · เก็บงานเดิมและแยกส่วนที่รับผิดชอบ

<a id="t0101"></a>

#### RF01.01 · เก็บการแยก Calculator ที่ทำแล้วไว้เป็นหน่วยเดียว

**C012** · M/C · สูตร F0–F9 · ก่อนทำ [RF00.11](#t0011)

- **จุดตรวจ** [orchestrator.py](../../../src/backend/app/services/calculators/orchestrator.py) · [disciplines](../../../src/backend/app/services/calculators/disciplines) · [house_result.py](../../../src/backend/app/services/calculators/house_result.py)
- **ความเสี่ยง** P0 import หาย ลำดับเรียกเปลี่ยน
- **รับเมื่อ** public import และผลเดิมครบ รวมทั้งกรณีสาขาล้ม ไม่มี calculator ซ้ำ ไม่แยกสาขาเดิมอีกรอบ
- **ทดสอบ** `AST` + `CORE`
- **ย้อนกลับ** ย้อนชุดย้ายทั้งกลุ่มรวม house_result หลังแยกจากงานอื่นแล้ว

<a id="t0102"></a>

#### RF01.02 · จำแนกการแก้ ST03 และ EL02 ที่มีอยู่

**C013 (a ST03 → b EL02)** · M · สูตร F2 F5 F8 · ทะเบียน ST03 · EL02 · ก่อนทำ [RF01.01](#t0101)

- **จุดตรวจ** [test_phase28i_column_source_transport.py](../../../src/backend/tests/unit/test_phase28i_column_source_transport.py) · [test_phase28i_site_equipment_source.py](../../../src/backend/tests/calculators/test_phase28i_site_equipment_source.py)
- **ความเสี่ยง** P0 ปรับตัวทดสอบจนมองข้ามชิ้นซ้ำ
- **รับเมื่อ** แยก 16 แผ่นจาก 12 ฐานตามเคสเดิม คงผนัง ช่องเปิดและ mm→m ในตัวอย่างปั๊ม ตรวจกรณีซ้ำหรือข้อมูลหายแล้วต้องตก เก็บสองการเปลี่ยนเป็นคนละ commit
- **ทดสอบ** `STRUCT` + `WATER`
- **ย้อนกลับ** ย้อนเฉพาะ fixture ที่พิสูจน์ผิด ห้ามเปลี่ยนสูตร

<a id="t0103"></a>

#### RF01.03 · เก็บการแยก Brief Presets ที่มีอยู่

**C014** · C/V · สูตร — · ทะเบียน IN10 · ก่อนทำ [RF00.11](#t0011)

- **จุดตรวจ** [BriefChat.tsx](../../../src/frontend/src/components/BriefMode/BriefChat.tsx) · [useBriefConversation.ts](../../../src/frontend/src/components/BriefMode/useBriefConversation.ts) · [briefPresets.ts](../../../src/frontend/src/components/BriefMode/briefPresets.ts)
- **ความเสี่ยง** P1 การสลับคำสั่งหรือการส่งเปลี่ยน
- **รับเมื่อ** คงข้อความ ชุดปุ่ม พฤติกรรมแก้ดราฟต์ การส่ง และการเปิดร่างเก่า
- **ทดสอบ** `BRIEF` + `UI` + `LOCK`
- **ย้อนกลับ** ย้อนสามไฟล์เป็นกลุ่มเดียว

<a id="t0104"></a>

#### RF01.04 · ปิดชุดคลังอ้างอิงที่มีอยู่ให้ครบทุก dependency

**C015** · M/V · สูตร F1 · ก่อนทำ [RF00.11](#t0011)

- **จุดตรวจ** [catalog_v1.json](../../../src/backend/app/assets/archetypes/catalog_v1.json) · [archetype_catalog.py](../../../src/backend/app/services/archetype_catalog.py) · [manifest.json](../../../src/frontend/public/archetypes/v1/manifest.json) · [ภาพทั้ง 12 แบบ](../../../src/frontend/public/archetypes/v1/) · [test_archetype_catalog.py](../../../src/backend/tests/unit/test_archetype_catalog.py)
- **ความเสี่ยง** P0 รุ่น frontend/backend ไม่ตรงหรือหายจาก image
- **รับเมื่อ** ดัชนี 1.0.1 ตรง 12/12 และไฟล์จริงชื่อ ขนาด SHA ตรง ปฏิเสธตัวซ้ำ reserved และ area_review ผิด ตรวจไฟล์ในผล build
- **ทดสอบ** `CAT` + `ASSET`
- **ย้อนกลับ** คงรุ่นเดิมคู่กัน ปิดทางเข้าเลือกภาพ

<a id="t0105"></a>

#### RF01.05 · แยก route และโครงหน้าเดิมจาก App ที่ยาว 2,983 บรรทัด

**C016** · C/V · สูตร — · ก่อนทำ [RF01.03](#t0103)

- **จุดตรวจ** [App.tsx](../../../src/frontend/src/App.tsx) · [authStore.ts](../../../src/frontend/src/stores/authStore.ts) · [ProjectPickerPage.tsx](../../../src/frontend/src/components/ProjectPickerPage.tsx) · [styles.css](../../../src/frontend/src/styles.css)
- **ความเสี่ยง** P0 redirect, login, query หรือธีมเดิมเสีย
- **รับเมื่อ** แยกเฉพาะความรับผิดชอบที่มีผู้ใช้ร่วม เส้นทางเดิมทุก path เปิดตรง reload และ back ได้ CSS และ lazy chunk เท่าฐาน ไม่มี route ใหม่ใน commit นี้
- **ทดสอบ** `UI` + `AUTH` + `SMOKE`
- **ย้อนกลับ** ย้อนการย้าย route ใช้ WorkspaceShell เดิม

<a id="t0106"></a>

#### RF01.06 · ลดการส่งข้อมูลซ้ำระหว่าง Controller และ API client

**C017** · C · สูตร F0 · ก่อนทำ [RF01.01](#t0101) · [RF01.03](#t0103) · [RF01.05](#t0105)

- **จุดตรวจ** [scaffoldApi.ts](../../../src/frontend/src/services/scaffoldApi.ts) · [useBriefConversation.ts](../../../src/frontend/src/components/BriefMode/useBriefConversation.ts) · [useDocumentsQuery.ts](../../../src/frontend/src/components/useDocumentsQuery.ts) · [brief.py](../../../src/backend/app/api/brief.py) · [design_runs.py](../../../src/backend/app/api/design_runs.py)
- **ความเสี่ยง** P0 client wrapper เปลี่ยน body, header หรือ cache
- **รับเมื่อ** แยกเฉพาะส่วนซ้ำที่พิสูจน์แล้ว คง public exports, project/run/batch keys, AbortSignal, error และจำนวนคำขอเหมือนเดิม ห้ามสร้าง client ใหม่
- **ทดสอบ** `UI` + `BRIEF` + `DOC` + `TURN` + `LOCK`
- **ย้อนกลับ** ย้อนเฉพาะการย้าย ให้ import เดิมยังทำงาน

<a id="t0107"></a>

#### RF01.07 · แก้เลขรุ่นส่งออกที่ตกเป็น 1 แยกจากงานย้ายไฟล์

**C018** · M/C · สูตร FX · ทะเบียน QA02 · ก่อนทำ [RF00.03](#t0003) · [RF01.01](#t0101) · [RF01.06](#t0106)

- **จุดตรวจ** [canvas.py](../../../src/backend/app/api/canvas.py) · [design_runs.py](../../../src/backend/app/services/design_runs.py) · [exports.py](../../../src/backend/app/services/exports.py) · [runtime_house_spec.py](../../../src/backend/app/schemas/runtime_house_spec.py) · [dxf_generator.py](../../../src/backend/app/services/generators/dxf_generator.py)
- **ความเสี่ยง** P0 metadata ขัดกันหรืออ่าน Spec ล่าสุดผิดตัว
- **รับเมื่อ** ตรึงเลขของ Spec ที่ผูกจริงสำหรับ Run ใหม่ เปิดรุ่นเก่าจากข้อมูลอ้างอิงเดียวกัน ถ้าไม่ทราบให้แสดงว่ายังพิสูจน์ไม่ได้ ค่ารุ่นในไฟล์ทดสอบใหม่ต้องตรงทุกชั้น ไม่มีการเขียนทับของเก่า
- **ทดสอบ** `ROUND` + `CAD` + `PIN` + `FILE`
- **ย้อนกลับ** ปิดการเขียน metadata ใหม่ คงตัวอ่านย้อนหลัง กักผลขัดกัน

<a id="t0108"></a>

#### RF01.08 · ป้องกันการส่งซ้ำและคำตอบเก่าทับงานใหม่

**C019** · C · สูตร F0 FX · ก่อนทำ [RF01.06](#t0106) · [RF01.07](#t0107)

- **จุดตรวจ** [useBriefConversation.ts](../../../src/frontend/src/components/BriefMode/useBriefConversation.ts) · [authStore.ts](../../../src/frontend/src/stores/authStore.ts) · [brief.py](../../../src/backend/app/api/brief.py) · [design_runs.py](../../../src/backend/app/api/design_runs.py) · [design_runs.py](../../../src/backend/app/services/design_runs.py)
- **ความเสี่ยง** P0 timeout หลัง commit ทำให้เกิดสอง Run
- **รับเมื่อ** ทดสอบกดซ้ำ สลับสองแท็บ token หมดอายุ สลับผู้ใช้ และตอบกลับสลับลำดับ ตรวจ query เดิมก่อน retry แยกการตั้งใจสร้างรุ่นใหม่ออกจากการส่งซ้ำ แก้เฉพาะช่องว่างที่ทำซ้ำได้
- **ทดสอบ** `BRIEF` + `TURN` + `ROUND` + `AUTH` + `LOCK`
- **ย้อนกลับ** ปิด retry ใหม่ คืน controller เดิม เก็บ Run ที่สร้างแล้วและแจ้งสถานะ

<a id="rf02"></a>

### RF02 · Gallery และธีม

<a id="t0201"></a>

#### RF02.01 · ให้เปิดคลังบ้านแบบเลือกใช้หรือข้ามได้

**C020** · C/V · สูตร — · ก่อนทำ [RF01.04](#t0104) · [RF01.05](#t0105) · [RF01.08](#t0108)

- **จุดตรวจ** [App.tsx](../../../src/frontend/src/App.tsx) · [ProjectPickerPage.tsx](../../../src/frontend/src/components/ProjectPickerPage.tsx) · [manifest.json](../../../src/frontend/public/archetypes/v1/manifest.json)
- **ความเสี่ยง** P0 /catalog หรือ Brief เก่าเปลี่ยนทาง
- **รับเมื่อ** เสนอ /houses ภายใต้สิทธิ์เดิม เลือกรูปก่อนกรอกได้ ข้ามไป Brief เดิมได้ ไม่สร้างโครงการเมื่อเพียงดูรูปหรือกดย้อนกลับ
- **ทดสอบ** `UI` + `SMOKE` + `GALLERY`
- **ย้อนกลับ** ปิดทางเข้า /houses คง /catalog และเส้นทางเดิม

<a id="t0202"></a>

#### RF02.02 · แสดงภาพและตัวกรองจาก manifest ชุดเดียว

**C021** · V · สูตร — · ก่อนทำ [RF02.01](#t0201)

- **จุดตรวจ** [manifest.json](../../../src/frontend/public/archetypes/v1/manifest.json) · [*.jpg](../../../src/frontend/public/archetypes/v1/) · [ProjectPickerPage.tsx](../../../src/frontend/src/components/ProjectPickerPage.tsx) · [styles.css](../../../src/frontend/src/styles.css)
- **ความเสี่ยง** P1 ภาพเสียทั้งหน้า เลือกผิดแบบ
- **รับเมื่อ** แสดงครบ 12 ไม่รวม COMPACT กรองชั้น ห้อง งบเมื่อมีฐาน พื้นที่และสไตล์ เลื่อน ปัด ซูม ปิดด้วยคีย์บอร์ด มีผลลัพธ์ว่างและภาพสำรอง ไม่ตีราคาจากภาพ
- **ทดสอบ** `CAT` + `ASSET` + `GALLERY`
- **ย้อนกลับ** ถอยเฉพาะตัวกรองหรือภาพขยาย ใช้รายการจาก manifest เดิม

<a id="t0203"></a>

#### RF02.03 · แยก Day Light กับ Night CAD ให้คง URL เก่า

**C022** · C/V · สูตร — · ทะเบียน UX04 · ก่อนทำ [RF02.01](#t0201)

- **จุดตรวจ** [App.tsx](../../../src/frontend/src/App.tsx) · [styles.css](../../../src/frontend/src/styles.css) · [viewer.css](../../../src/frontend/src/components/Viewer3D/viewer.css)
- **ความเสี่ยง** P2 ตัวหนังสือไทยหรือเส้นจาง หายเมื่อเปลี่ยนธีม
- **รับเมื่อ** ทางเข้าใหม่ day เมื่อไม่เคยเลือก หน้าเก่าคง night และ ?theme=day เคารพการเลือก ตรวจ contrast, focus, ข้อความไทย เลข สีเตือนทั้งสองธีม
- **ทดสอบ** `SMOKE` + `GALLERY` + `VISUAL`
- **ย้อนกลับ** ถอด style เฉพาะพื้นที่ใหม่ ไม่แก้ค่า theme ของหน้าเก่า

<a id="t0204"></a>

#### RF02.04 · เก็บตัวเลือกภาพเข้าร่างโดยยังไม่สร้างแบบ

**C023** · C/M · สูตร F0 · ทะเบียน UX01 · ก่อนทำ [RF02.02](#t0202) · [RF02.03](#t0203)

- **จุดตรวจ** [useBriefConversation.ts](../../../src/frontend/src/components/BriefMode/useBriefConversation.ts) · [briefMappingAdapter.ts](../../../src/frontend/src/components/BriefMode/briefMappingAdapter.ts) · [App.tsx](../../../src/frontend/src/App.tsx) · [archetype_catalog.py](../../../src/backend/app/services/archetype_catalog.py)
- **ความเสี่ยง** P0 รูปกลายเป็นคำสั่งหรือร่างข้ามบัญชี
- **รับเมื่อ** เก็บรหัสกับรุ่นในร่างที่แยกบัญชีและโครงการ ย้อนกลับ ล้าง เปลี่ยนภาพ ข้ามได้ รุ่นหายหรือภาพไม่พร้อมแจ้งตรงจุด แสดงป้ายภาพแนวคิด ไม่มี Run หรือค่า AI เพิ่ม
- **ทดสอบ** `GALLERY` + `BRIEF` + `LOCK` + `CAT`
- **ย้อนกลับ** ล้างเฉพาะตัวเลือกใหม่ ยังคงข้อความเดิม

<a id="rf03"></a>

### RF03 · ร่าง การ์ด และภาษาไทยสองทาง

<a id="t0301"></a>

#### RF03.01 · ตกลงเส้นทางข้อมูล SC จากการเลือกถึง Spec

**C024** · M/C · สูตร F0 FX · ก่อนทำ [RF02.04](#t0204) · [RF01.07](#t0107)

- **จุดตรวจ** [brief.py](../../../src/backend/app/schemas/brief.py) · [brief.py](../../../src/backend/app/api/brief.py) · [spec_compiler.py](../../../src/ai/nlp/spec_compiler.py) · [archetype_catalog.py](../../../src/backend/app/services/archetype_catalog.py) · [brief_materialization.py](../../../src/backend/app/services/brief_materialization.py) · [runtime_spec.py](../../../src/backend/app/services/runtime_spec.py) · [design_runs.py](../../../src/backend/app/services/design_runs.py)
- **ความเสี่ยง** P0 ฟิลด์ถูกทิ้งหรือส่งรหัสให้ LLM
- **รับเมื่อ** เพิ่มข้อมูลตัวเลือกแบบ optional เฉพาะเมื่อเลือก ตรวจรหัสและรุ่นฝั่ง server ก่อนใช้ ตรึงค่า ที่มา และสิ่งที่แก้พร้อม Spec ก่อน materialize คง payload เดิมเมื่อข้าม ไม่รู้จักต้องหยุดเฉพาะทางเลือกใหม่
- **ทดสอบ** `CAT` + `TURN` + `CONTRACT` + `ROUND` + `LOCK`
- **ย้อนกลับ** ปิดผู้เขียน SC คงการอ่านข้อมูลที่บันทึกไว้

<a id="t0302"></a>

#### RF03.02 · สร้างตารางฟิลด์และการแก้ค่าแบบสองทาง

**C025** · C/M/V · สูตร F0 · ทะเบียน IN09 · ก่อนทำ [RF03.01](#t0301)

- **จุดตรวจ** [briefMappingAdapter.ts](../../../src/frontend/src/components/BriefMode/briefMappingAdapter.ts) · [useBriefConversation.ts](../../../src/frontend/src/components/BriefMode/useBriefConversation.ts) · [BriefChat.tsx](../../../src/frontend/src/components/BriefMode/BriefChat.tsx) · [briefPresets.ts](../../../src/frontend/src/components/BriefMode/briefPresets.ts) · [conversation_state.py](../../../src/ai/nlp/conversation_state.py) · [spec_compiler.py](../../../src/ai/nlp/spec_compiler.py)
- **ความเสี่ยง** P0 ค่าจากการ์ดทับข้อความหรือค่าที่ตรวจแล้ว
- **รับเมื่อ** 5 หมวดผ่าน text, card, mixed ใช้ข้อเสนอรายฟิลด์ ไม่แปล prompt อิสระทิ้ง ค่าใหม่ที่ตั้งใจเลือกชนะ default ค่าขัดกันรอทวน 0/false/ขาดต้องต่างกัน
- **ทดสอบ** `BRIEF` + `NLP` + `TURN` + `LOCK` + `CONFIG`
- **ย้อนกลับ** ซ่อนการ์ด อ่าน mapping และ draft ข้อความเดิม

<a id="t0303"></a>

#### RF03.03 · แก้การอ่านขนาดแปลง ทิศหน้า และทิศเหนือ

**C026 (a หน่วย → b ทิศ)** · M/C · สูตร F0 F1 · ทะเบียน IN01 · IN02 · IN03 · ก่อนทำ [RF03.02](#t0302)

- **จุดตรวจ** [brief_contract.py](../../../src/ai/rag/brief_contract.py) · [conversation_state.py](../../../src/ai/nlp/conversation_state.py) · [site_spec_fields.py](../../../src/backend/app/services/site_spec_fields.py) · [site_dimensions.py](../../../src/shared/utils/site_dimensions.py)
- **ความเสี่ยง** P0 ใต้ชั้นกลายเป็นทิศหรือขนาดถนนกลายเป็นที่ดิน
- **รับเมื่อ** 12 กับ 20 ได้ 60 ตร.ว. เมื่อเป็นสี่เหลี่ยม ทิศเหนือหลังบ้านสัมพันธ์กับหน้าทิศใต้ ทดสอบใต้ชั้น 2 และข้อความขัดกัน แยก commit หน่วยกับทิศ
- **ทดสอบ** `SITE` + `NLP` + `TURN` + `LOCK`
- **ย้อนกลับ** ย้อนกฎย่อยที่เปลี่ยนผลผิด ชี้ช่องรอทวน

<a id="t0304"></a>

#### RF03.04 · แก้ขอบเขตห้องแอร์ EV และกำลังต่อแผง

**C027 (a แอร์ → b EV → c แผง)** · M/C · สูตร F0 F3 F5 F6 · ทะเบียน IN04 · IN05 · IN06 · ก่อนทำ [RF03.02](#t0302)

- **จุดตรวจ** [brief_contract.py](../../../src/ai/rag/brief_contract.py) · [spec_compiler.py](../../../src/ai/nlp/spec_compiler.py) · [runtime_spec.py](../../../src/backend/app/services/runtime_spec.py) · [solar.py](../../../src/backend/app/services/calculators/disciplines/solar.py) · [hvac.py](../../../src/backend/app/services/calculators/disciplines/hvac.py)
- **ความเสี่ยง** P0 ค่า 550 เดิมปิดบังการแปลผิด
- **รับเมื่อ** ทำแยกสาม commit ตรวจเฉพาะห้องนอน, EV มี/ไม่มี/ไม่ระบุ, 450/550/575 W กับความหมายกำลังต่อแผง แยกกำลังรวมและจำนวน กำกวมให้ถาม ผลต่างจำกัดช่องที่ตั้งใจและผล downstream
- **ทดสอบ** `NLP` + `AIR` + `SUN` + `TURN` + `LOCK`
- **ย้อนกลับ** ย้อนเฉพาะกฎภาษา ห้ามแก้ค่า fallback หรือสูตร

<a id="t0305"></a>

#### RF03.05 · เชื่อมสไตล์ บ้าน งบ การจอด ครัว และผู้พักอาศัย

**C028** · M/C/V · สูตร F0 F1 · ทะเบียน IN07 · ก่อนทำ [RF03.02](#t0302) · [RF03.03](#t0303)

- **จุดตรวจ** [BriefPreviewPanel.tsx](../../../src/frontend/src/components/BriefMode/BriefPreviewPanel.tsx) · [briefMappingAdapter.ts](../../../src/frontend/src/components/BriefMode/briefMappingAdapter.ts) · [brief_contract.py](../../../src/ai/rag/brief_contract.py) · [spec_compiler.py](../../../src/ai/nlp/spec_compiler.py) · [runtime_spec.py](../../../src/backend/app/services/runtime_spec.py)
- **ความเสี่ยง** P1 style ถูกเดาเป็น SC หรือจำนวนจอด 0 หาย
- **รับเมื่อ** B/C ต้องรักษาถ้อยคำสไตล์ตามพจนานุกรมที่รองรับ ไม่มีการเลือก SC เอง ทดสอบฐานพื้นที่จอด ฝั่งซ้ายขวา คนสูงอายุ ครัวแยก แก้ห้องแล้วงบเดิมอยู่
- **ทดสอบ** `NLP` + `CONTRACT` + `CONFIG`
- **ย้อนกลับ** ปิดการจับคู่สไตล์ใหม่ คงคำของผู้ใช้

<a id="t0306"></a>

#### RF03.06 · ทำผังแปลงที่แก้ได้จากข้อมูลมีหน่วย

**C029** · V/C · สูตร F0 F1 · ก่อนทำ [RF03.03](#t0303) · [RF03.05](#t0305)

- **จุดตรวจ** [BriefSiteAccessPlan.tsx](../../../src/frontend/src/components/BriefMode/BriefSiteAccessPlan.tsx) · [MiniFloorPlan.tsx](../../../src/frontend/src/components/BriefMode/MiniFloorPlan.tsx) · [briefMappingAdapter.ts](../../../src/frontend/src/components/BriefMode/briefMappingAdapter.ts) · [site_spec_fields.py](../../../src/backend/app/services/site_spec_fields.py)
- **ความเสี่ยง** P0 ใช้ภาพประกอบเป็นขนาดจริง
- **รับเมื่อ** แก้ถนน ประตูรถ ทิศและถังบำบัดแล้วข้อความ/การ์ดตรงกัน แปลงไม่ครบแสดงที่มา ห้ามวัดจาก MiniFloorPlan ห้ามยืนยันที่ดินจากภาพ
- **ทดสอบ** `SITE` + `BRIEF` + `CONFIG`
- **ย้อนกลับ** กลับสู่การอ่านข้อมูลแปลงเดิมและช่องกรอก

<a id="t0307"></a>

#### RF03.07 · รักษาลำดับเลือกราคา ตู้ไฟและค่าขั้นสูง

**C030** · C/M · สูตร F0 F2 F5 F8 F9 · ก่อนทำ [RF03.04](#t0304) · [RF03.05](#t0305)

- **จุดตรวจ** [scaffoldApi.ts](../../../src/frontend/src/services/scaffoldApi.ts) · [design_runs.py](../../../src/backend/app/schemas/design_runs.py) · [design_runs.py](../../../src/backend/app/services/design_runs.py) · [estimate_reference.py](../../../src/backend/app/services/calculators/estimate_reference.py) · [mep_design_basis.py](../../../src/backend/app/services/mep_design_basis.py) · [runtime_house_spec.py](../../../src/backend/app/schemas/runtime_house_spec.py)
- **ความเสี่ยง** P0 ยัดโปรไฟล์หรือราคาที่ผู้ใช้ไม่ได้เลือก
- **รับเมื่อ** ทดสอบ 6 ภาค × auto และ 3 โปรไฟล์ ทั้งข้อมูลเข้ากันและขัดกัน คงค่าวิศวกร หน่วยระดับ ผนัง ฝ้า ดิน ปั๊ม ถัง และที่มา หน้าเดิมต้องส่ง body แบบเดิม
- **ทดสอบ** `CONTRACT` + `ELE` + `COST` + `CONFIG`
- **ย้อนกลับ** หยุดส่งตัวเลือกเพิ่ม ใช้ resolve เดิม

<a id="t0308"></a>

#### RF03.08 · แสดงความพร้อมและทวนค่าร่างก่อนสั่งสร้าง

**C031** · C/V · สูตร F0 · ทะเบียน IN08 · UX02 · ก่อนทำ [RF03.06](#t0306) · [RF03.07](#t0307)

- **จุดตรวจ** [BriefPreviewPanel.tsx](../../../src/frontend/src/components/BriefMode/BriefPreviewPanel.tsx) · [PropertyPanel.tsx](../../../src/frontend/src/components/BriefMode/PropertyPanel.tsx) · [useBriefConversation.ts](../../../src/frontend/src/components/BriefMode/useBriefConversation.ts) · [conversation_state.py](../../../src/ai/nlp/conversation_state.py) · [brief.py](../../../src/backend/app/api/brief.py)
- **ความเสี่ยง** P0 ตัวเลขครบถูกใช้แทนการอนุมัติ
- **รับเมื่อ** แสดงจำนวนจำเป็น ยืนยัน ร่าง ขาด ขัดแย้งตามเงื่อนไข โซลาร์ปิดไม่ถามจำนวน แสดงผลกระทบก่อนส่ง ยืนยันแก้หรือยกเลิกได้ คง preliminary และสิทธิ์เดิม
- **ทดสอบ** `TURN` + `BRIEF` + `CONFIG` + `LOCK`
- **ย้อนกลับ** ซ่อน meter คงข้อความและเงื่อนไข server

<a id="rf04"></a>

### RF04 · ผังรายแบบและพิกัด

<a id="t0401"></a>

#### RF04.01 · เชื่อมแม่แบบกับผังเดิมและทะเบียนพื้นที่

**C032** · M · สูตร F0 F1 · ทะเบียน AR01 · AR02 · AR06 · ก่อนทำ [RF03.08](#t0308)

- **จุดตรวจ** [archetype_catalog.py](../../../src/backend/app/services/archetype_catalog.py) · [brief_materialization.py](../../../src/backend/app/services/brief_materialization.py) · [layout_engine.py](../../../src/backend/app/services/calculators/layout_engine.py) · [bounded_room_layout.py](../../../src/backend/app/services/calculators/bounded_room_layout.py) · [architecture_snapshot.py](../../../src/backend/app/services/architecture_snapshot.py)
- **ความเสี่ยง** P0 นับโรงรถซ้ำหรือใช้เป้าคิดราคา
- **รับเมื่อ** เดินทางใหม่เฉพาะ SC ที่รองรับ คง area_rows และ wet_core เดิม ใช้ polygon แยกพื้นห้อง ผนัง จอด บันได ระเบียง คอร์ต ช่องโล่ง มีความสัมพันธ์ห้องและ ID ที่ย้อนกลับได้
- **ทดสอบ** `CAT` + `ARC` + `SITE` + `PILOT`
- **ย้อนกลับ** ปิด generator เฉพาะ SC คงผังประวัติและการเปิดแบบเดิม

<a id="t0402"></a>

#### RF04.02 · กำหนดกริด ระยะสุทธิ และจุดอ้างระดับเดียว

**C033** · M · สูตร F1 F8 · ทะเบียน AR04 · AR05 · AR08 · ก่อนทำ [RF04.01](#t0401)

- **จุดตรวจ** [wall_datum_source.py](../../../src/backend/app/services/calculators/wall_datum_source.py) · [floor_plate_source.py](../../../src/backend/app/services/calculators/floor_plate_source.py) · [architecture_snapshot.py](../../../src/backend/app/services/architecture_snapshot.py) · [opening_register.py](../../../src/backend/app/services/opening_register.py) · [opening_layout.py](../../../src/backend/app/services/calculators/opening_layout.py)
- **ความเสี่ยง** P0 พื้นซ้อน เสาลอย จอดไม่พอ
- **รับเมื่อ** แยกระยะตามแกนกับระยะจากผิวสำเร็จ ระดับ local + FFL ครั้งเดียว แยก WCS, FFL, SSL, soffit ตรวจเสาเหลื่อม ผนังต่างหนา ช่องเปิดตัดจริงและการเข้าถึง
- **ทดสอบ** `ARC` + `STRUCT` + `PILOT`
- **ย้อนกลับ** ปิดการปรับขนาดที่ไม่ตรง เก็บ datum เดิมของรอบเก่า

<a id="t0403"></a>

#### RF04.03 · นำร่อง MUJI ชั้นเดียว

**C034** · M/V · สูตร F1 · ก่อนทำ [RF04.02](#t0402)

- **จุดตรวจ** [SC-1F-MUJI.jpg](../../../src/frontend/public/archetypes/v1/SC-1F-MUJI.jpg) · [catalog_v1.json](../../../src/backend/app/assets/archetypes/catalog_v1.json) · [brief_materialization.py](../../../src/backend/app/services/brief_materialization.py) · [roof_geometry.py](../../../src/backend/app/services/calculators/roof_geometry.py) · [floor_plan_pdf_generator.py](../../../src/backend/app/services/generators/floor_plan_pdf_generator.py)
- **ความเสี่ยง** P0 เป้า 105 เกินพื้นที่ในกรอบ
- **รับเมื่อ** 2 นอน 2 น้ำ จั่วขนานหน้า โรงรถซ้าย ประตูไม้และช่องกลม ยืนยันส่วนต่างขั้นต่ำ 11.25 เมื่อเป้านับภายใน แสดงทางเลือกโดยไม่ขยายเอง เชื่อมประตู ห้องน้ำ ทางรถ
- **ทดสอบ** `ARC` + `ROOF` + `PILOT`
- **ย้อนกลับ** ปิดเฉพาะ MUJI เหลือการดูภาพและเก็บคำตอบ

<a id="t0404"></a>

#### RF04.04 · ทดสอบกลับด้าน ยืดหด และผังที่ป้องกันไว้

**C035** · M/C · สูตร F1 F8 · ทะเบียน AR03 · ก่อนทำ [RF04.03](#t0403)

- **จุดตรวจ** [protected_layout_source.py](../../../src/backend/app/services/protected_layout_source.py) · [brief_materialization.py](../../../src/backend/app/services/brief_materialization.py) · [protected_layout_constraints.py](../../../src/backend/app/services/calculators/protected_layout_constraints.py) · [opening_layout.py](../../../src/backend/app/services/calculators/opening_layout.py) · [roof_geometry.py](../../../src/backend/app/services/calculators/roof_geometry.py)
- **ความเสี่ยง** P0 ย้ายถนนและทิศเหนือพร้อมบ้าน
- **รับเมื่อ** กลับสองครั้งเท่าเดิม ตรวจขอบต่ำ/สูงและเกินขอบตามกฎจริง ทวนทิศบาน แนวผนัง ตำแหน่งเสา จุดเปียก ไม่ใช้ช่วง 2.5/3 ม. ของ ARC เก่ากับ SC
- **ทดสอบ** `SITE` + `ARC` + `PILOT`
- **ย้อนกลับ** ปิด transform ที่ผิด คืนค่าดราฟต์ก่อนแปลง

<a id="t0405"></a>

#### RF04.05 · นำร่อง HIP สองชั้นหลัง MUJI ผ่าน 2D

**C036** · M/V · สูตร F1 F8 · ทะเบียน AR09 · ก่อนทำ [RF04.04](#t0404)

- **จุดตรวจ** [SC-2F-HIP.jpg](../../../src/frontend/public/archetypes/v1/SC-2F-HIP.jpg) · [brief_materialization.py](../../../src/backend/app/services/brief_materialization.py) · [stair_room_layout.py](../../../src/backend/app/services/calculators/stair_room_layout.py) · [stair_geometry.py](../../../src/backend/app/services/calculators/stair_geometry.py) · [floor_plate_source.py](../../../src/backend/app/services/calculators/floor_plate_source.py) · [roof_geometry.py](../../../src/backend/app/services/calculators/roof_geometry.py)
- **ความเสี่ยง** P0 บันไดหรือระเบียงทับช่องโล่ง
- **รับเมื่อ** 4 นอน 3 น้ำ มีนอนล่าง 1 แกนเปียกซ้อน บันไดชานพักผ่านรูปตัด ระเบียงเหนือที่จอด หักพื้นที่เปิดตาม polygon จริง ตรวจปกติกลับด้านและยืดเหมือน MUJI
- **ทดสอบ** `STEP` + `ARC` + `ROOF` + `PILOT`
- **ย้อนกลับ** ปิด HIP โดย MUJI และโครงการเดิมยังเปิดได้

<a id="t0406"></a>

#### RF04.06 · ผูกหลังคา รูปด้าน รูปตัด และตรวจขอบพื้น

**C037** · M/V · สูตร F1 F8 FX · ทะเบียน AR07 · ก่อนทำ [RF04.05](#t0405)

- **จุดตรวจ** [roof_geometry.py](../../../src/backend/app/services/calculators/roof_geometry.py) · [roof_framing_draft.py](../../../src/backend/app/services/calculators/roof_framing_draft.py) · [roof_drainage_draft.py](../../../src/backend/app/services/calculators/roof_drainage_draft.py) · [dxf_architectural_views.py](../../../src/backend/app/services/generators/dxf_architectural_views.py) · [roof_plan_generator.py](../../../src/backend/app/services/generators/roof_plan_generator.py) · [site_plan_generator.py](../../../src/backend/app/services/generators/site_plan_generator.py)
- **ความเสี่ยง** P0 หลังคาขาดหรืออุดคอร์ตโดยไม่ตั้งใจ
- **รับเมื่อ** นำ R1 และ R2-CARPORT กลับใช้ตามกรณี ตรวจผืนหลังคา ชายคา ทางน้ำลง ขอบเปิด รูปตัดผ่านบันไดและช่องเปิด ทวน ELEV สี่ทิศและถนนจาก source
- **ทดสอบ** `ROOF` + `SITE` + `CAD` + `PILOT`
- **ย้อนกลับ** ถอยเฉพาะ topology ที่ขาดหลักฐาน ปิดการสร้างรุ่นนั้น

<a id="rf05"></a>

### RF05 · วิศวกรรม งานระบบ และราคา

<a id="t0501"></a>

#### RF05.01 · ตรวจโครงสร้างที่รับผังใหม่และข้อมูลดิน

**C038** · M · สูตร F8 FX · ทะเบียน ST01 · ST02 · ก่อนทำ [RF04.06](#t0406)

- **จุดตรวจ** [civil.py](../../../src/backend/app/services/calculators/disciplines/civil.py) · [pipeline.py](../../../src/backend/app/services/calculators/civil_v2/pipeline.py) · [profile_v2.py](../../../src/backend/app/services/calculators/civil_v2/profile_v2.py) · [framing_load_path.py](../../../src/backend/app/services/calculators/civil_v2/framing_load_path.py) · [runtime_spec.py](../../../src/backend/app/services/runtime_spec.py) · [structural_calc_generator.py](../../../src/backend/app/services/generators/structural_calc_generator.py)
- **ความเสี่ยง** P0 แนวถ่ายแรงขาดหรือผลดินสมมติกลายเป็นยืนยัน
- **รับเมื่อ** ตรวจฐาน เสา คาน พื้น ช่องเปิด คานรับหลังคา เหล็ก แบบหล่อและระดับทุกชั้น ทั้งสองทิศ คงชนิดฐาน ค่า override และ assumed ตามจริง แสดงจุดที่ยังไม่มีผลหน้างาน
- **ทดสอบ** `STRUCT` + `STEP` + `ROOF` + `PILOT`
- **ย้อนกลับ** ปิดการใช้ผังใหม่กับสาขาที่ผิด เก็บสูตรเดิมและกรณีที่ตก

<a id="t0502"></a>

#### RF05.02 · ผูกสุขภัณฑ์ น้ำดี ถัง และปั๊มกับห้อง

**C039** · M · สูตร F2 F5 · ก่อนทำ [RF05.01](#t0501)

- **จุดตรวจ** [sanitary_fixture_profile.py](../../../src/backend/app/services/sanitary_fixture_profile.py) · [sanitary_supply_source.py](../../../src/backend/app/services/sanitary_supply_source.py) · [sanitary.py](../../../src/backend/app/services/calculators/disciplines/sanitary.py) · [mep_materializer.py](../../../src/backend/app/services/mep_materializer.py) · [mep_geometry_enrichment.py](../../../src/backend/app/services/mep_geometry_enrichment.py)
- **ความเสี่ยง** P0 วัดผิดชั้นหรือใช้กำลังเทียบแทนกำลังคำนวณ
- **รับเมื่อ** ตรวจจุดต่อ XYZ ทิศผนัง ระยะซ่อม จำนวน น้ำใช้ ถัง กราฟปั๊มเมื่อมี โหลดเข้าวงจรครั้งเดียว ไม่สลับสเปกเพราะราคา
- **ทดสอบ** `WATER` + `PIPE` + `ELE`
- **ย้อนกลับ** ถอยเฉพาะการผูกตำแหน่งใหม่ ถ้าขาดข้อมูลให้คงสถานะรอทวน

<a id="t0503"></a>

#### RF05.03 · ต่อแนวระบายและแยกระดับจริงจากสัญลักษณ์

**C040** · M · สูตร F2 F9 FX · ทะเบียน PL01 · PL02 · ก่อนทำ [RF05.02](#t0502)

- **จุดตรวจ** [sanitary_route_model.py](../../../src/backend/app/services/generators/sanitary_route_model.py) · [mep_materializer.py](../../../src/backend/app/services/mep_materializer.py) · [mep_geometry_enrichment.py](../../../src/backend/app/services/mep_geometry_enrichment.py) · [sanitary_coordination.py](../../../src/backend/app/services/bim_lapin/sanitary_coordination.py) · [pipe_layout_generator.py](../../../src/backend/app/services/generators/pipe_layout_generator.py)
- **ความเสี่ยง** P0 missing_z เป็นศูนย์ลวง
- **รับเมื่อ** ทวนทั้งแนวน้ำดี น้ำทิ้ง โสโครก และอากาศถึงจุดปล่อยที่เกี่ยวข้อง ตรวจจำนวน vertices กับระดับจริง, Z=0, invert, slope, flow, cleanout, shaft และช่วงข้ามชั้น แยก confirmed/inferred/missing ไม่ยกเลิกจุดที่ขาด เดิม 59/136 ยังต้องมองเห็น
- **ทดสอบ** `PIPE` + `MODEL` + `PILOT`
- **ย้อนกลับ** ปิด solid ที่ยังไม่ยืนยัน แสดงฉายพร้อมสถานะต่อได้

<a id="t0504"></a>

#### RF05.04 · ผูกแอร์กับห้องและเจ้าของโหลด

**C041** · M · สูตร F3 F5 F8 · ทะเบียน AC01 · ก่อนทำ [RF05.02](#t0502)

- **จุดตรวจ** [hvac.py](../../../src/backend/app/services/calculators/disciplines/hvac.py) · [electrical_ownership.py](../../../src/backend/app/services/calculators/electrical_ownership.py) · [supply.py](../../../src/backend/app/services/calculators/disciplines/supply.py) · [electrical_loads.py](../../../src/backend/app/services/calculators/disciplines/electrical_loads.py)
- **ความเสี่ยง** P1 ย้ายห้องหรือกลับผังแล้วโหลดซ้ำ
- **รับเมื่อ** ใช้ ID ห้องและชั้น ตรวจเปลี่ยนชื่อ ย้าย ลบ ห้องแอร์เท่านั้น คง BTU, W, ชั่วโมง ความหมาย EER/SEER เครื่องนอกและน้ำหนัก
- **ทดสอบ** `AIR` + `ELE` + `PILOT`
- **ย้อนกลับ** ปิด mapping ใหม่เมื่อ ID หลุด เก็บผลเก่าแบบอ่านได้

<a id="t0505"></a>

#### RF05.05 · ปิดตู้และวงจรตั้งแต่โหลดถึงแบบ

**C042** · M/V · สูตร F4 F5 F7 · ทะเบียน EL01 · EL03 · ก่อนทำ [RF05.03](#t0503) · [RF05.04](#t0504)

- **จุดตรวจ** [electrical.py](../../../src/backend/app/services/calculators/disciplines/electrical.py) · [earthing.py](../../../src/backend/app/services/calculators/disciplines/earthing.py) · [rcd.py](../../../src/backend/app/services/calculators/disciplines/rcd.py) · [mep_design_basis.py](../../../src/backend/app/services/mep_design_basis.py) · [electrical_placement_model.py](../../../src/backend/app/services/electrical_placement_model.py) · [sld_generator.py](../../../src/backend/app/services/generators/sld_generator.py) · [electrical_panel_workbook.py](../../../src/backend/app/services/generators/electrical_panel_workbook.py)
- **ความเสี่ยง** P0 โหลดหาย ผิดชนิด breaker หรือตู้ผิดเฟส
- **รับเมื่อ** ตรวจทุกวงจร รวมจุดกำลัง แสงสว่าง EV ปั๊ม แอร์ เส้นทาง สาย ท่อ สายดิน RCD แยกอุปกรณ์จากเส้นทาง ทวนชนิดเมน ขั้ว bus ways modules สำรองและ mount เทียบ SLD, E-SLD, LOAD, BOQ และตู้ที่เลือก
- **ทดสอบ** `ELE` + `CORE` + `CONTRACT` + `CAD`
- **ย้อนกลับ** ปิดชุดจัดวางใหม่เมื่อต้นทางไม่ครบ เก็บสถานะต้องตรวจ

<a id="t0506"></a>

#### RF05.06 · ตรวจ Solar และ EV กับกำลังจริงตามลำดับเดิม

**C043** · M · สูตร F5 F6 F8 F9 · ทะเบียน PV01 · ก่อนทำ [RF05.05](#t0505)

- **จุดตรวจ** [solar.py](../../../src/backend/app/services/calculators/disciplines/solar.py) · [solar.py](../../../src/backend/app/services/calculators/solar.py) · [electrical_loads.py](../../../src/backend/app/services/calculators/disciplines/electrical_loads.py) · [pipeline.py](../../../src/backend/app/services/calculators/civil_v2/pipeline.py)
- **ความเสี่ยง** P0 สับสน W, kW, kWh หรือถือ ready ว่าติดตั้ง
- **รับเมื่อ** ทวน target load, EV ศูนย์กับขาด, กำลัง/จำนวนแผง พื้นที่ใช้ได้หลังเปลี่ยนทิศและรูปหลังคา สาย เชื่อม BOQ และแรงลงโครงสร้าง ผลเดิมเท่าเดิมเมื่อ inputs เท่ากัน
- **ทดสอบ** `SUN` + `ELE` + `STRUCT` + `PILOT`
- **ย้อนกลับ** ถอยเฉพาะ adapter กำลังหรือผืนหลังคา ห้ามแตะสูตร

<a id="t0507"></a>

#### RF05.07 · ตรวจชนและพื้นที่บริการในระบบพิกัดเดียว

**C044** · M/C · สูตร F1 F2 F5 F8 FX · ทะเบียน PL03 · ก่อนทำ [RF05.03](#t0503) · [RF05.05](#t0505) · [RF05.06](#t0506)

- **จุดตรวจ** [mep_geometry_enrichment.py](../../../src/backend/app/services/mep_geometry_enrichment.py) · [mep_materializer.py](../../../src/backend/app/services/mep_materializer.py) · [mep_design_basis.py](../../../src/backend/app/services/mep_design_basis.py) · [sanitary_coordination.py](../../../src/backend/app/services/bim_lapin/sanitary_coordination.py) · [architecture_snapshot.py](../../../src/backend/app/services/architecture_snapshot.py)
- **ความเสี่ยง** P0 ตีความคู่ที่ขาดข้อมูลว่าปลอดภัย
- **รับเมื่อ** รายงานคู่ที่มีข้อมูลครบ ขาด และไม่เกี่ยว ตรวจท่อกับคาน พื้น ตู้ รางไฟ จุดต่อ ช่องเจาะ ระยะบำรุงและเหนือฝ้า แยก hard/clearance มีคู่ชนจำลองที่ต้องพบ ค่าระยะต้องมีแหล่งอ้างอิง
- **ทดสอบ** `PIPE` + `ELE` + `MODEL` + `CLASH`
- **ย้อนกลับ** หยุดการอ้างผ่านการตรวจชน แสดงตำแหน่งรอข้อมูลต่อได้

<a id="t0508"></a>

#### RF05.08 · ตรวจถอดปริมาณก่อนลงราคา

**C045** · M · สูตร F1 F2 F8 F9 · ทะเบียน QS01 · QS03 · ก่อนทำ [RF05.07](#t0507)

- **จุดตรวจ** [boq.py](../../../src/backend/app/services/calculators/disciplines/boq.py) · [preliminary_boq.py](../../../src/backend/app/services/calculators/preliminary_boq.py) · [quantity_evidence.py](../../../src/backend/app/services/calculators/quantity_evidence.py) · [opening_register.py](../../../src/backend/app/services/opening_register.py) · [sanitary_route_model.py](../../../src/backend/app/services/generators/sanitary_route_model.py)
- **ความเสี่ยง** P0 เส้นฉายกับเส้นจริงรวมซ้ำหรือวัสดุตก
- **รับเมื่อ** ตรวจ lineage รายชิ้น แยกฉาย/สัญลักษณ์/ระยะจริง เส้นจริงใช้ความยาว 3D เท่านั้น ตรวจข้อต่อ แขวน แบบหล่อ เหล็ก ช่องเปิด วงกบและเศษ ไม่คิดของตกแต่งซ้ำ
- **ทดสอบ** `COST` + `PIPE` + `STRUCT` + `FILE`
- **ย้อนกลับ** ถอนเฉพาะชุดรายการที่ผิด คงจำนวนเดิมแยกรุ่น ห้ามเติมศูนย์แทนของขาด

<a id="t0509"></a>

#### RF05.09 · ตรึงราคาและตรวจสูตรทุกเซลล์

**C046** · M/V · สูตร F9 FX · ทะเบียน QS02 · ก่อนทำ [RF05.08](#t0508)

- **จุดตรวจ** [estimate_reference.py](../../../src/backend/app/services/calculators/estimate_reference.py) · [design_runs.py](../../../src/backend/app/services/design_runs.py) · [estimate_review.py](../../../src/backend/app/services/generators/estimate_review.py) · [boq_generator.py](../../../src/backend/app/services/generators/boq_generator.py) · [thai_boq_forms.py](../../../src/backend/app/services/generators/thai_boq_forms.py) · [EstimateReviewPanel.tsx](../../../src/frontend/src/components/EstimateReviewPanel.tsx) · [price_catalog_seed_v2.json](../../../src/database/seeds/price_catalog_seed_v2.json)
- **ความเสี่ยง** P0 ยอดที่ยังไม่อนุมัติปะปนหรือเปลี่ยนย้อนหลัง
- **รับเมื่อ** ทวนทีละบรรทัดกับ edition และ SKU/หน่วย/สเปกจริง DB, bundled ที่อนุญาต, ไม่มีราคา, ผิดหน่วย, เปลี่ยนราคา Excel และย้อนไปเปิด Run เดิม วัดส่วนต่างด้วยจำนวนเงินตามกฎเดิม
- **ทดสอบ** `COST` + `SHEET` + `DOC` + `FILE`
- **ย้อนกลับ** ปิดการนำเสนอเปรียบเทียบใหม่ คง price snapshot และยอดรอบเดิม

<a id="rf06"></a>

### RF06 · Three.js กับ Lapin

<a id="visual-3d"></a>

#### สิ่งที่ลูกค้าต้องเห็นเมื่อเปิดบ้าน 3D

**ข้อกำหนดวันที่ 14 ธันวาคม 2569 · อยู่ในแผน** เปิดแล้วเห็นบ้านทั้งหลังจากมุมเดียวกับภาพที่เลือก ลากหมุนได้ตั้งแต่เฟรมแรกที่เห็นโมเดล ซูมดูเนื้อวัสดุ เปิดหลังคาและเลื่อนแนวตัดดูภายในได้จากฉากเดียวกัน ให้ตรวจคุณภาพระหว่างหมุนด้วย ภาพนิ่งสวยมุมเดียวไม่ผ่าน

**ช่องว่างที่ตรวจพบ** [CanvasPage.tsx](../../frontend/src/components/Canvas2D/CanvasPage.tsx) 41–51 เริ่มที่ 2D ส่วน [Viewer.tsx](../../frontend/src/components/Viewer3D/Viewer.tsx) 51–86 มี OrbitControls และกล้องจัดกรอบรวมอยู่แล้ว [bim_lapin.py](../../backend/app/api/bim_lapin.py) 83–110 ปิดพื้นที่รอบบ้านและเฟอร์นิเจอร์ในฉากที่ส่งให้เว็บ [scene.ts](../../frontend/src/components/Viewer3D/scene.ts) 24–27 รับสามเหลี่ยมจัดกลุ่มตามผิว ขณะที่ [model.ts](../../frontend/src/components/Viewer3D/model.ts) 62–84 ตั้งความหยาบผิวเท่ากันที่ 0.8 และ 145–178 มีการตัดผิวแต่ยังไม่มีหน้าตัดทึบ หลักฐานของ T2Thai และ QA-HARD13 ใช้เทียบการทำงานของ Viewer เก่าเท่านั้น ทั้งสองหลังเป็นคนละแบบกับภาพนำร่อง

**ลำดับการเปิดและการหมุน** · [RF02.04](#t0204) → [RF06.03](#t0603) → [RF07.02](#t0702)

1. เมื่อเข้าดูแบบที่มีโมเดลพร้อมแล้ว ให้เปิด 3D อัตโนมัติใน Studio โดยไม่ต้องสลับจากแปลนอีกครั้ง เก็บภาพย่อไว้สำหรับเลือกแบบ โหลดเฉพาะหลังที่เลือก ลิงก์ Canvas เดิมยังเปิด 2D ได้ตามเดิม
2. ก่อนลูกค้าส่ง Brief ใช้ได้เฉพาะตัวอย่าง 3D ที่ผ่านการตรวจและเตรียมไว้ด้วยกระบวนการเดิม ระบุว่าเป็นบ้านตัวอย่าง เมื่อมี Run ของโครงการแล้วต้องใช้ฉากจาก Run นั้น หากยังมีเพียง JPG ให้แสดงเป็นภาพอ้างอิง ห้ามนับว่าผ่านงาน 3D หรือส่งรูปให้หมุนแทนโมเดล ห้ามเปิดให้ลูกค้าใช้แบบนั้นในฐานะรุ่น 3D จนผ่านการตรวจ
3. เริ่มที่ระดับสายตาใกล้หน้าบ้าน เก็บชายคา ทางเข้ากับพื้นไว้ในกรอบ ตั้งกล้องตามหน้าบ้านและด้านโรงรถหลังกลับแบบ จัดกรอบจากตัวบ้านโดยไม่นับต้นไม้ ถนน หรือขอบเขตฉาก ปุ่มคืนมุมต้องกลับมาที่ภาพนี้ได้เสมอ
4. ลากเมาส์หรือนิ้วเดียวหมุนรอบบ้าน 360° เอียงขึ้นดูหลังคาได้ ล้อเมาส์หรือสองนิ้วซูมและเลื่อน หยุดเมื่อปล่อย ปิดการหมุนเองเป็นค่าเริ่มต้น คงมุมเดิมเมื่อเปลี่ยนขนาดหน้าจอ โหลดผิวเสร็จ หรือสลับแสง ห้ามกล้องทะลุผนังโดยไม่ตั้งใจ
5. ให้โหลดรูปทรงที่หมุนได้ก่อน แล้วเพิ่มความละเอียดของผิวในฉากเดิมโดยไม่ล็อกกล้องหรือเปลี่ยนทรงบ้านระหว่างดู การเลือกรูป ดูตัวอย่าง หมุน เปิดชั้น หรือเลื่อนแนวตัดต้องไม่สร้าง Run ไม่เรียก LLM/RAG เพิ่ม ไม่เปลี่ยน Secret หรือใช้โควตา

**ภาพอ้างอิงสำหรับตรวจมุมเปิด** · ใช้เทียบรูปทรง แสง และวัสดุ ค่าคำนวณและขนาดงานก่อสร้างอ้างอิงข้อมูลโครงการ

| [SC-1F-MUJI · ภาพต้นฉบับ](../../frontend/public/archetypes/v1/SC-1F-MUJI.jpg) | [SC-2F-HIP · ภาพต้นฉบับ](../../frontend/public/archetypes/v1/SC-2F-HIP.jpg) |
|---|---|
| ![บ้านชั้นเดียว โทนปูนขาว ไม้ และช่องกลม](../../frontend/public/archetypes/v1/SC-1F-MUJI.jpg) | ![บ้านสองชั้น หลังคาปั้นหยา ระเบียงกระจกและปีกไม้](../../frontend/public/archetypes/v1/SC-2F-HIP.jpg) |
| จั่วสันขนานหน้าบ้าน หลังคาสีถ่านมีตะเข็บ โรงรถซ้าย ฝ้าไม้ ประตูเว้าลึก หน้าต่างกลมขวา มีเงาสัมผัสที่ขั้นบันได | ปั้นหยาซ้อนระดับ เห็นแถวกระเบื้องและครอบสัน ราวกระจกเหนือโรงรถซ้าย มองผ่านกระจกกลางเห็นบันได ปีกขวาเป็นไม้แนวตั้ง |
| ซูมตรวจตะเข็บและชายคา ลายไม้บริเวณประตู และความลึกกรอบช่องกลม | ซูมตรวจครอบสันและกระเบื้อง รอยต่อราวกระจก และระแนงไม้กับขอบช่องเปิด |

**สิ่งที่ต้องเห็นจากระยะไกลถึงระยะใกล้** · [RF06.01](#t0601)–[RF06.03](#t0603)

- **ทั้งหลัง** ใช้ฉากเดิมและกริดเดิม ผูกส่วนของ mesh ที่รวมกันกลับไปยังชิ้นงานและวัสดุได้ เพิ่มข้อมูลแบบที่ตัวอ่านรุ่นเก่ายังใช้ได้ จัดผิวดินให้บ้านวางบนพื้น มีทางเดิน สนามและเงาใต้ชายคา ซ่อนฐานใต้ดินเฉพาะตอนนำเสนอ ด้านข้างและหลังต้องได้คุณภาพเดียวกับด้านหน้า ห้ามแต่งฉากบังส่วนที่ทำไม่ครบ
- **เดินเข้าใกล้** ส่วนที่ทำให้เงาและเส้นรอบรูปเปลี่ยนต้องมีความหนาจริง เช่น สันหลังคา ขอบฝ้า วงกบ ช่องเปิด มือจับ ราวและขั้นบันได แสงกลางวันเป็นค่าเริ่มต้น เห็นผิวปูนในแดดและรายละเอียดในร่ม กระจกมีทั้งเงาสะท้อนกับภาพภายใน มุมเฉียงต้องไม่ดำทึบหรือเห็นผิวสั่นซ้อนกัน
- **ซูมใกล้** ใช้ชุดวัสดุ PBR ร่วมกัน กำหนดสเกลลายจากหน่วยจริง ทิศเสี้ยนไม้ตามแนวชิ้นงาน รอยต่อกระเบื้องต่อกัน ปูนมีเม็ดละเอียด ปรับสี ความหยาบ และแนวผิวตามวัสดุ ตรวจ UV หลังกลับแบบ ไม่มีลายยืด ลายกลับด้าน รอยต่อเด่นหรือลายซ้ำเป็นตาราง สีสวยต้องไม่แลกกับการเปลี่ยนสเปกหรือปริมาณ
- **เปรียบเทียบโหมด** แยกแสงสร้างบรรยากาศจากการวิเคราะห์ทิศแดด ใช้เส้นเน้นขอบเฉพาะจุดเมื่อดูแบบทางเทคนิค คง Night CAD, X-Ray และการเลือก ID เดิม ถ้าขาดผิวใช้วัสดุสำรองที่อ่านรูปทรงได้ แจ้งรายการที่ขาดและคงสถานะรอตรวจภาพ

**ภาพตัด 3D ที่อนุญาตให้ตกแต่งเพิ่มเติม** · [RF06.04](#t0604)

- เปิดหลังคาดูแปลนสามมิติแบบบ้านจำลอง เลือกชั้น เลื่อนระดับตัดแนวนอน และเลื่อนแนวตัดตั้งตามยาวหรือขวาง หมุนและซูมต่อได้ทุกตำแหน่ง ปิดผิวเฉพาะเนื้อผนัง พื้น เสาและคานที่ถูกตัด ใช้สีตัดทึบเข้มพออ่านความหนา รักษาช่องประตู ช่องบันไดและช่องว่างให้ทะลุจริง แยกจากโหมดโปร่งใสสำหรับงานระบบ
- ให้จัดบรรยากาศภายในได้เมื่อภาพภายนอกไม่ได้บอกข้อมูล เช่น สีผนัง พื้นไม้ ผ้าม่าน โซฟา โต๊ะอาหาร เตียง ชุดครัว แสงในห้องและต้นไม้ เลือกตามสไตล์บ้าน ใช้ชิ้นงานสามมิติร่วมกัน จัดตามขอบเขตห้องและทางเดิน ไม่ทับของจริง ไม่ลอย ไม่บังประตูหรือบันได เปิดซ้ำแล้วของอยู่ตำแหน่งเดิม
- แสดงคำกำกับสั้น ๆ **ภาพจำลองภายใน · ตกแต่งเพื่อแสดงบรรยากาศ** พร้อมปุ่มซ่อนของตกแต่ง เมื่อซ่อนต้องเห็นองค์ประกอบจริงครบ หากห้องใดยังไม่มีขอบเขตยืนยัน ให้เว้นส่วนที่ต้องอาศัยมิตินั้น ห้ามแต่งผังเพื่อให้ตรงภาพ
- ห้ามอนุมานแทนข้อมูลจริงของโครงสร้าง ช่องเปิด ระดับ ท่อ จุดต่อ สุขภัณฑ์ที่ใช้คำนวณ หรือระยะปลอดภัย วัตถุจัดฉากและผิวปิดรอยตัดอยู่เฉพาะตอนแสดงผล ห้ามเปลี่ยน Frozen Model, ID/GUID, ปริมาณ ราคา ผลตรวจชน หรือสถานะรับรอง ตรวจผลเทียบก่อนและหลังซ่อนของตกแต่งทั้ง A-12, CAD, IFC, GLB เต็มฉาก และ BOQ

**หลักฐานที่ต้องส่งก่อนปิด** · [RF00.10](#t0010) เก็บฐานเดิม → [RF06.05](#t0605) วัดรุ่นใหม่ → [RF08.01](#t0801) ตรวจคู่แรก แล้วใช้เกณฑ์เดียวกันกับอีก 10 แบบ

| การตรวจต่อแบบ | หลักฐานที่ต้องเห็น | เหตุให้ส่งกลับแก้ |
|---|---|---|
| ภาพเปิดและการหมุน | วางภาพจริงจากเว็บคู่ภาพอ้างอิงที่สัดส่วนจอเดียวกัน บันทึกการลากต่อเนื่อง 0° ถึง 360° เก็บมุมทุก 45° และกลับมุมเริ่ม ตรวจทั้งด้านหน้า ข้าง หลัง และมุมเงย | ภาพติดจอ หมุนแล้วเห็นฉากแบน ด้านหลังโล่ง กล้องกระโดด ขอบบ้านถูกตัด หรือต้องรอผิวครบจึงหมุนได้ |
| ผิวและแสง | ภาพใกล้สามตำแหน่งตามแถวของแต่ละบ้าน ถ่ายทั้งมุมตรงและมุมเฉียง ทวนภาพด้วยสายตาและทดสอบผิวหายหนึ่งรายการ | ผิวเรียบทุกชนิด แสงล้างรายละเอียด กรอบลอย กระจกผิดลำดับ เงารั่ว หรือแจ้งว่าผ่านทั้งที่ใช้วัสดุสำรอง |
| ภายใน | ภาพเปิดชั้นครบทุกชั้น ภาพตัดตั้งสองทิศผ่านห้องหลักและผ่านบันไดเมื่อมี ทดสอบเปิดและปิดของจัดฉาก เลื่อนผ่านช่องเปิด แล้วเลือกวัตถุ | เห็นผนังกลวง หน้าตัดปิดช่องว่าง คลิกถูกชิ้นที่ซ่อน หรือเพิ่มของตกแต่งเข้าเอกสารและยอดเงิน |
| ประสบการณ์ใช้งาน | เดสก์ท็อป แท็บเล็ต มือถือแนวตั้งและแนวนอน แยกเวลาเห็นฉาก หมุนได้ และผิวครบ ทดสอบแคชว่างและแคชเดิม ยืนยันสร้างถึงหมุนได้ภายใน 10 วินาที วัดอย่างน้อย 30 FPS ระหว่างหมุนบนเครื่องเป้าหมาย แยกเว็บกับ Lapin | นับภาพย่อแทนเฟรมที่โต้ตอบได้ วัดเฉพาะตอนหยุด หรือใช้ผลของ T2Thai แทนรุ่นใหม่ |
| ความคงที่ | ปิดเปิด 20 รอบ สลับแบบเร็วระหว่างโหลด หมุนระหว่างโหลดผิว ลองเครือข่ายช้า ตรวจทรัพยากรตั้งแต่ geometry, material, texture ถึง render target ตรวจทางกลับ 2D เมื่อใช้ WebGL ไม่ได้ | ผิวจากหลังเก่าไปโผล่อีกหลัง ปล่อยของที่ฉากอื่นยังใช้ ทรัพยากรเพิ่มต่อเนื่อง หรือทำให้การใช้งานเดิมหยุด |

**ลำดับส่งมอบ** ตรวจ MUJI ก่อน HIP ให้ผ่านทั้งภาพ กล้อง การตัด ความเร็ว และข้อมูลตรงกัน แล้วจึงขยายอีก 10 แบบ เกณฑ์นี้ใช้กับงานย่อยเดิมด้านล่าง หากภาพยังไม่ผ่านให้ปิดเฉพาะการแสดงผลใหม่ กลับไปใช้ Viewer เดิม และเก็บข้อมูลโครงการเดิมไว้ครบ

<a id="t0601"></a>

#### RF06.01 · สร้างฉากและ IFC จากต้นทางที่ตรงกัน

**C047** · M→V · สูตร F1 FX · ทะเบียน BIM01 · BIM02 · ก่อนทำ [RF05.09](#t0509)

- **จุดตรวจ** [scene_compiler.py](../../../src/backend/app/services/bim_lapin/scene_compiler.py) · [ifc4_writer.py](../../../src/backend/app/services/bim_lapin/ifc4_writer.py) · [bim_lapin.py](../../../src/backend/app/api/bim_lapin.py) · [bim_model_generator.py](../../../src/backend/app/services/generators/bim_model_generator.py) · [scene.ts](../../../src/frontend/src/components/Viewer3D/scene.ts)
- **ความเสี่ยง** P0 เติม geometry ซ้ำ สลับแกน หรือ ID ไม่คงที่
- **รับเมื่อ** ตรวจ ID ครบชนิดที่ส่งออก เทียบ geometry, ชั้น, ตำแหน่งหลังแปลงหน่วย ตรง Run และ GUID ที่คาดใน Run นั้น ไม่มีท่อ solid จากระดับที่ขาด
- **ทดสอบ** `MODEL` + `CV` + `VIEW` + `XFILE`
- **ย้อนกลับ** ปิดชนิด geometry ใหม่ คง schema และตัวอ่านฉากเดิม

<a id="t0602"></a>

#### RF06.02 · เติมรายละเอียดบ้านที่จำเป็นต่อการเทียบรูป

**C048** · M/V · สูตร F1 F8 FX · ทะเบียน BIM06 · ก่อนทำ [RF06.01](#t0601)

- **จุดตรวจ** [scene_compiler.py](../../../src/backend/app/services/bim_lapin/scene_compiler.py) · [ifc4_writer.py](../../../src/backend/app/services/bim_lapin/ifc4_writer.py) · [arch_3d_sheets_generator.py](../../../src/backend/app/services/generators/arch_3d_sheets_generator.py) · [opening_register.py](../../../src/backend/app/services/opening_register.py) · [model.ts](../../../src/frontend/src/components/Viewer3D/model.ts)
- **ความเสี่ยง** P1 รายละเอียดลอย บังช่องจริง หรือเพิ่ม BOQ
- **รับเมื่อ** ตรวจหลังคา ฝ้า กรอบบาน ช่องทะลุ บันได ราว และท้องพื้น แสดงระดับรายละเอียด/ที่มาต่อชนิด ไม่อ้าง LOD 300 จากภาพอย่างเดียว แยกองค์ประกอบตกแต่งออก
- **ทดสอบ** `MODEL` + `STEP` + `VIEW` + `XFILE`
- **ย้อนกลับ** ปิดชั้นรายละเอียดที่มีปัญหา คงผิวและระดับเดิม

<a id="t0603"></a>

#### RF06.03 · ทำกล้องและ PBR ให้เทียบภาพได้

**C049** · V · สูตร — · ทะเบียน BIM04 · ก่อนทำ [RF06.02](#t0602)

- **จุดตรวจ** [Viewer.tsx](../../../src/frontend/src/components/Viewer3D/Viewer.tsx) · [model.ts](../../../src/frontend/src/components/Viewer3D/model.ts) · [viewer.css](../../../src/frontend/src/components/Viewer3D/viewer.css) · [lapin_intent_writer.py](../../../src/backend/app/services/bim_lapin/lapin_intent_writer.py) · [arch_3d_sheets_generator.py](../../../src/backend/app/services/generators/arch_3d_sheets_generator.py)
- **ความเสี่ยง** P1 สวยเฉพาะมุมหน้า วัสดุผิดสเปก
- **รับเมื่อ** เทียบมุมภาพ อีกสามด้าน เปิดหลังคา มุมภายใน บริบทถนนรั้วและแสงตามข้อมูล ตรวจ normal, winding, สี, เงา กระจก วัสดุอ้าง ID และแยกแสงจำลองจากทิศจริง
- **ทดสอบ** `VIEW` + `MODEL` + `VISUAL` + `PERF`
- **ย้อนกลับ** กลับวัสดุและแสงเดิมโดยตำแหน่งคงเดิม

<a id="t0604"></a>

#### RF06.04 · เชื่อมโหมด X-Ray การเลือก และรูปตัด

**C050** · C/V · สูตร FX · ทะเบียน UX03 · ก่อนทำ [RF06.02](#t0602)

- **จุดตรวจ** [Viewer.tsx](../../../src/frontend/src/components/Viewer3D/Viewer.tsx) · [scene.ts](../../../src/frontend/src/components/Viewer3D/scene.ts) · [model.ts](../../../src/frontend/src/components/Viewer3D/model.ts) · [CanvasPage.tsx](../../../src/frontend/src/components/Canvas2D/CanvasPage.tsx) · [sanitary_coordination.py](../../../src/backend/app/services/bim_lapin/sanitary_coordination.py)
- **ความเสี่ยง** P1 คลิกโดนวัตถุถูกตัดหรือส่ง GLB ไม่ครบ
- **รับเมื่อ** หกโหมดตามสเปก หมุน 360° เปิดหลังคา เปลี่ยนชั้น คืนมุม เลือกกลับ 2D และกรองจุดที่ถูก clip ส่ง GLB เต็มฉากแม้กำลังซ่อนชั้น ตรวจ Z และ ID อีกครั้ง
- **ทดสอบ** `VIEW` + `CV` + `MODEL` + `XFILE`
- **ย้อนกลับ** ปิดปุ่มใหม่ คง OrbitControls และการส่งเต็มฉากเดิม

<a id="t0605"></a>

#### RF06.05 · คุมประสิทธิภาพ เว็บ และ Lapin แยกกัน

**C051** · V/C · สูตร — · ทะเบียน BIM03 · BIM05 · ก่อนทำ [RF06.03](#t0603) · [RF06.04](#t0604)

- **จุดตรวจ** [Viewer.tsx](../../../src/frontend/src/components/Viewer3D/Viewer.tsx) · [model.ts](../../../src/frontend/src/components/Viewer3D/model.ts) · [scene.ts](../../../src/frontend/src/components/Viewer3D/scene.ts) · [bim_lapin.py](../../../src/backend/app/api/bim_lapin.py) · [lapin_intent_writer.py](../../../src/backend/app/services/bim_lapin/lapin_intent_writer.py)
- **ความเสี่ยง** P1 GPU และหน่วยความจำสะสม
- **รับเมื่อ** วัด cold/warm เวลาเปิด โมเดล จำนวน node draw calls และ FPS ก่อนเลือก instancing/BVH เฉพาะจุดช้า เปิดปิด 20 รอบแล้วทรัพยากรไม่เพิ่มต่อเนื่อง ปิด WebGL ยังใช้ 2D ได้
- **ทดสอบ** `VIEW` + `PERF` + `VISUAL`
- **ย้อนกลับ** ลดเฉพาะ effect ที่เพิ่ม คืน renderer เดิมและปล่อย resource ที่สร้างโดยชุดใหม่

<a id="rf07"></a>

### RF07 · Studio เดียวกันทั้งแบบและเอกสาร

<a id="t0701"></a>

#### RF07.01 · ให้ Studio, Canvas, Documents และ ZIP อ้าง Run เดียว

**C052** · C/M · สูตร FX · ก่อนทำ [RF06.05](#t0605) · [RF01.07](#t0107)

- **จุดตรวจ** [CanvasPage.tsx](../../../src/frontend/src/components/Canvas2D/CanvasPage.tsx) · [useDocumentsQuery.ts](../../../src/frontend/src/components/useDocumentsQuery.ts) · [scaffoldApi.ts](../../../src/frontend/src/services/scaffoldApi.ts) · [exports.py](../../../src/backend/app/api/exports.py) · [package_bundles.py](../../../src/backend/app/services/package_bundles.py)
- **ความเสี่ยง** P0 เปิด Run เก่าแต่ได้ ZIP ล่าสุด
- **รับเมื่อ** ใช้ context เดียว Project, Spec, Run และ batch คง URL เดิม ตรวจ backend เมื่อจำเป็นต้องเพิ่มตัวเลือก Run แบบเข้ากันได้ ตรวจสิทธิ์เดิมและสถานะเซ็น ห้ามใช้ argument เดา Run ห้ามคืน ZIP ผิดชุด
- **ทดสอบ** `EXPORT` + `DOC` + `ROUND` + `AUTH` + `XFILE`
- **ย้อนกลับ** ปิดการเลือก ZIP ย้อนรุ่นเมื่อยังไม่มีหลักฐาน คงเส้นทางเดิมและตัวตรวจ manifest

<a id="t0702"></a>

#### RF07.02 · รวมหน้าตรวจแบบและราคาโดยไม่คัดลอกหน้าจอ

**C053** · C/V · สูตร FX F9 · ก่อนทำ [RF07.01](#t0701)

- **จุดตรวจ** [App.tsx](../../../src/frontend/src/App.tsx) · [CanvasPage.tsx](../../../src/frontend/src/components/Canvas2D/CanvasPage.tsx) · [DocumentsPage.tsx](../../../src/frontend/src/components/DocumentsPage.tsx) · [EstimateReviewPanel.tsx](../../../src/frontend/src/components/EstimateReviewPanel.tsx) · [documentsCatalog.ts](../../../src/frontend/src/components/documentsCatalog.ts)
- **ความเสี่ยง** P1 ข้อมูลคนละรุ่นหรือต้องโหลดทุกหน้า
- **รับเมื่อ** ใช้ส่วนย่อยเดิม เปิด 2D, 3D, รูปด้าน, ตัด, MEP, BOQ และเอกสารตามต้องการ แสดงที่มา วันที่ รุ่นและสถานะ กลับหน้าเดิมได้ โหลดบางส่วนล้มต้องกู้ได้
- **ทดสอบ** `CV` + `VIEW` + `DOC` + `STUDIO`
- **ย้อนกลับ** ปิด Studio คง URL เดิม Canvas กับ Documents

<a id="t0703"></a>

#### RF07.03 · ตรวจเอกสาร 32 ชนิดและตัวอย่างที่มีบางส่วน

**C054** · C/M/V · สูตร FX · ทะเบียน QA01 · ก่อนทำ [RF07.01](#t0701)

- **จุดตรวจ** [package_bundles.py](../../../src/backend/app/services/package_bundles.py) · [engineer_signoff.py](../../../src/backend/app/services/engineer_signoff.py) · [exports.py](../../../src/backend/app/services/exports.py) · [useDocumentsQuery.ts](../../../src/frontend/src/components/useDocumentsQuery.ts) · [DocumentPreviewModal.tsx](../../../src/frontend/src/components/DocumentPreviewModal.tsx) · [scaffoldApi.ts](../../../src/frontend/src/services/scaffoldApi.ts)
- **ความเสี่ยง** P0 preview เสียหรือหลุดสิทธิ์ผู้รับเหมา
- **รับเมื่อ** ตรวจ 0, 1, บางส่วน, ครบ 32, ชุดผสมและไฟล์เสีย คง preview_empty เมื่อว่าง ตรวจ owner/engineer/contractor และข้ามบัญชี PRELIMINARY ชัดเจน ภาษาไทยอ่านออก ไม่มีรหัสดิบแทนชื่อ
- **ทดสอบ** `EXPORT` + `DOC` + `AUTH` + `FILE` + `STUDIO`
- **ย้อนกลับ** คืนการดาวน์โหลดเดิมที่ตรวจ ZIP แล้ว ไม่ปลดล็อก contractor

<a id="t0704"></a>

#### RF07.04 · ปิดข้อพบ CAD ด้วย source และคู่ PDF จริง

**C055 (a ถนน → b หลังคา → c ตู้ → d ช่องเปิด → e เทียบเอกสาร)** · M/V · สูตร F1 F5 F8 FX · ก่อนทำ [RF07.02](#t0702) · [RF07.03](#t0703)

- **จุดตรวจ** [drawing_sheet_scorecard.py](../../../src/backend/app/services/generators/drawing_sheet_scorecard.py) · [dxf_generator.py](../../../src/backend/app/services/generators/dxf_generator.py) · [dxf_section_elevation_views.py](../../../src/backend/app/services/generators/dxf_section_elevation_views.py) · [cross_artifact_verifier.py](../../../src/backend/app/services/generators/cross_artifact_verifier.py) · [floor_plan_pdf_generator.py](../../../src/backend/app/services/generators/floor_plan_pdf_generator.py) · [cross_artifact_trace.py](../../../src/backend/app/services/cross_artifact_trace.py)
- **ความเสี่ยง** P0 ยอมรับแบบที่ยืนยันที่มาไม่ได้
- **รับเมื่อ** แก้ตามสาเหตุแยกชุดถนน/หลังคา/ตู้/ช่องเปิด ทวนกลุ่มตกเดิม 9 และ 8 รวมแผ่นผ่านเดิมและทุกแผ่นคู่ใหม่ ตรวจ PDF ภายนอก ZIP ด้วย Run และ hash ไม่มีการลบข้อผิดหรือผ่อนเกณฑ์เพื่อให้ผ่าน
- **ทดสอบ** `CAD` + `ROOF` + `SITE` + `FILE` + `XFILE`
- **ย้อนกลับ** ย้อน adapter เฉพาะกลุ่มที่ผิด คง NEEDS_EVIDENCE แยกตามข้อ

<a id="t0705"></a>

#### RF07.05 · ทดสอบผลต่างจากการแก้หนึ่งจุดทั้งระบบ

**C056** · M/C/V · สูตร F1 F8 F9 FX · ก่อนทำ [RF07.04](#t0704)

- **จุดตรวจ** [opening_register.py](../../../src/backend/app/services/opening_register.py) · [architecture_snapshot.py](../../../src/backend/app/services/architecture_snapshot.py) · [door_window_schedule_generator.py](../../../src/backend/app/services/generators/door_window_schedule_generator.py) · [scene_compiler.py](../../../src/backend/app/services/bim_lapin/scene_compiler.py) · [ifc4_writer.py](../../../src/backend/app/services/bim_lapin/ifc4_writer.py) · [design_runs.py](../../../src/backend/app/services/design_runs.py)
- **ความเสี่ยง** P0 เปลี่ยนช่องเดียวแล้วเอกสารเก่าถูกเขียนทับ
- **รับเมื่อ** ย้ายช่องเปิดหนึ่งจุดโดยไม่เปลี่ยนขนาด แล้วทดสอบเปลี่ยนขนาดอีกกรณี เทียบ ID ตำแหน่ง ขนาด รูปตัด A3/A4 A-11 IFC GLB และ BOQ ตามผลกระทบที่คำนวณได้ เปิดรุ่นเก่าซ้ำต้องไม่เปลี่ยน
- **ทดสอบ** `ROUND` + `CAD` + `SHEET` + `MODEL` + `XFILE` + `STUDIO`
- **ย้อนกลับ** ปิดการแก้ผ่าน Studio และคืนการเปิด Run ที่ผู้ใช้เลือก

<a id="rf08"></a>

### RF08 · ตรวจครบวงจรและเปิดทีละกลุ่ม

<a id="t0801"></a>

#### RF08.01 · ตรวจคู่แรกครบทางเดินผู้ใช้และเส้นทางเก่า

**C057** · M/C/V · สูตร F0–F9 FX · ทะเบียน QA03 · ก่อนทำ [RF07.05](#t0705)

- **จุดตรวจ** [frontend-smoke.spec.ts](../../../src/frontend/e2e/frontend-smoke.spec.ts) · [live-visual.spec.ts](../../../src/frontend/e2e/live-visual.spec.ts) · [report-source.e2e.ts](../../../src/frontend/e2e/report-source.e2e.ts) · [App.tsx](../../../src/frontend/src/App.tsx) · [brief.py](../../../src/backend/app/api/brief.py) · [design_runs.py](../../../src/backend/app/services/design_runs.py)
- **ความเสี่ยง** P0 หยุดตรวจที่ HTTP 200 หรือรูปแรก
- **รับเมื่อ** ผ่านเมทริกซ์ท้ายแผนของ T2, H13, MUJI, HIP และ A/B/C พร้อมสิทธิ์/ระบบล่ม/ย้อนรุ่น ทุกผลต่างมีเหตุที่ยืนยันได้ ไม่มี skipped ถูกนับผ่าน
- **ทดสอบ** `ROUND` + `SMOKE` + `CONFIG` + `STUDIO` + `FILE` + `LOCK` + `XFILE` + `PERF`
- **ย้อนกลับ** ปิดเฉพาะทางใหม่ที่ตก คงการใช้งานเก่า รอผลครบก่อนขยาย

<a id="t0802"></a>

#### RF08.02 · ขยายบ้านที่ใช้โครงหลังคาร่วมกัน

**C058 (a–f ตามลำดับ 6 รหัส)** · M/C/V · สูตร F0–F9 FX · ก่อนทำ [RF08.01](#t0801)

- **จุดตรวจ** [catalog_v1.json](../../../src/backend/app/assets/archetypes/catalog_v1.json) · [brief_materialization.py](../../../src/backend/app/services/brief_materialization.py) · [roof_geometry.py](../../../src/backend/app/services/calculators/roof_geometry.py) · [scene_compiler.py](../../../src/backend/app/services/bim_lapin/scene_compiler.py) · [manifest.json](../../../src/frontend/public/archetypes/v1/manifest.json)
- **ความเสี่ยง** P0 ใช้แม่แบบเดิมผิดสัดส่วนหรือซ่อนพื้นที่เกิน
- **รับเมื่อ** ขยาย SC-1F-HIP → TROPICAL → NORDIC → MODERN แล้ว SC-2F-SHED → MODGABLE ทีละรหัส ตรวจแต่ละแบบครบตามเมทริกซ์เปิดใช้ก่อนเพิ่มอีกแบบ
- **ทดสอบ** `CAT` + `ARC` + `ROOF` + `PILOT` + `STUDIO` + `XFILE` + `FILE` + `PERF`
- **ย้อนกลับ** ปิดเพียงรหัสที่ตก คงรูปแนวคิดและรุ่นที่เปิดได้

<a id="t0803"></a>

#### RF08.03 · ตรวจบ้านที่มีลาน ชั้นลอย ต่างระดับ และโถงสูง

**C059 (a–d ตามลำดับ 4 รหัส)** · M/C/V · สูตร F0–F9 FX · ทะเบียน AR10 · ก่อนทำ [RF08.02](#t0802)

- **จุดตรวจ** [brief_materialization.py](../../../src/backend/app/services/brief_materialization.py) · [floor_plate_source.py](../../../src/backend/app/services/calculators/floor_plate_source.py) · [stair_geometry.py](../../../src/backend/app/services/calculators/stair_geometry.py) · [roof_geometry.py](../../../src/backend/app/services/calculators/roof_geometry.py) · [scene_compiler.py](../../../src/backend/app/services/bim_lapin/scene_compiler.py) · [section_generator.py](../../../src/backend/app/services/generators/section_generator.py)
- **ความเสี่ยง** P0 คอร์ตถูกปิดหรือชั้นผิดระดับ
- **รับเมื่อ** SC-1F-COURTYARD → SC-2F-LOFT → SPLIT → DBLVOL ทีละรหัส ใช้ผังลาน รูปตัดชั้นลอย ชานพักและขอบช่องโล่งตามชนิด แยกข้อมูลร่างที่ยังไม่มีหลักฐาน
- **ทดสอบ** `STEP` + `ARC` + `STRUCT` + `ROOF` + `PILOT` + `STUDIO` + `XFILE` + `FILE` + `PERF`
- **ย้อนกลับ** ถอยรายแบบ ถ้าข้อมูลไม่พอให้คงทางดูภาพพร้อมข้อจำกัด

<a id="t0804"></a>

#### RF08.04 · ซ้อมคืนรุ่นและตรวจ image ก่อนอนุญาต release

**C060** · C · สูตร FX · ก่อนทำ [RF08.03](#t0803)

- **จุดตรวจ** [Dockerfile.backend](../../../Docker/Dockerfile.backend) · [Dockerfile.frontend-cloudrun](../../../Docker/Dockerfile.frontend-cloudrun) · [Dockerfile.rag](../../../Docker/Dockerfile.rag) · [.dockerignore](../../../.dockerignore) · [ci-required.yml](../../../.github/workflows/ci-required.yml) · [ci-live-pipeline.yaml](../../../src/deploy/cloudbuild/ci-live-pipeline.yaml) · [release.py](../../../src/deploy/cloudbuild/release.py)
- **ความเสี่ยง** P0 ซอร์สผ่านแต่ image ไม่มี dependency หรือมีการเปลี่ยน Secret
- **รับเมื่อ** ตรวจ assets, schema เก่า/ใหม่, อิมเมจ backend/gateway/RAG ตาม pipeline จริง SHA และ digest เดียวกันทั้งขั้นที่เกี่ยวข้อง ไม่มีการเปลี่ยน service account, Secret และเส้นทางเดิม ซ้อม rollback ในระบบทดสอบ
- **ทดสอบ** `DEPLOY` + `LOCK` + `ASSET` + `BUILD` + `RELEASE`
- **ย้อนกลับ** หยุดก่อน publish และใช้ image ที่ยืนยันได้เดิม

<a id="t0805"></a>

#### RF08.05 · ทยอยเปิดและตรวจหลังปล่อยเมื่อมีคำสั่งใหม่

**C061 (ลำดับตรวจ release ไม่มี commit สำหรับสั่งปล่อย)** · C/V · สูตร F0–F9 FX · ทะเบียน QA04 · ก่อนทำ [RF08.04](#t0804)

- **จุดตรวจ** [ci-live-pipeline.yaml](../../../src/deploy/cloudbuild/ci-live-pipeline.yaml) · [release.py](../../../src/deploy/cloudbuild/release.py) · [cloud-build-result.yml](../../../.github/workflows/cloud-build-result.yml)
- **ความเสี่ยง** P0 เทียบคนละ SHA หรือ rollback แล้วเปิดงานเก่าไม่ได้
- **รับเมื่อ** ตรวจ GitHub, Cloud Build, migration, revision, traffic, L1 API/RAG, L2 เอกสารและสิทธิ์, L3 browser และผล rollback ตาม SHA เดียว เมื่อครบจึงเปิดตามกลุ่มที่ผ่าน
- **ทดสอบ** `DEPLOY` + `RELEASE` + `STUDIO` + `LOCK`
- **ย้อนกลับ** ปิด flag ย้อน traffic ไป revision เดิมที่ตรวจไว้ ทวน schema, client เก่าและสิทธิ์ ห้ามลบข้อมูลเพื่อย้อนรุ่น

<a id="risk"></a>

## 6 · ทะเบียนตรวจครบ 48 รายการ

เลขตามรายงานหลักบรรทัด 228–275 โดยคงระดับ P0 จำนวน 25, P1 จำนวน 22 และ P2 จำนวน 1 สถานะคือสิ่งที่มีหลักฐานในรอบวางแผน การมีระบบเดิมยังต้องทดสอบกับทางเลือกใหม่

| ข้อ | ระดับ | เจ้าของหลัก | สถานะที่ตรวจพบ | ขอบเขตพิสูจน์ |
|---|---|---|---|---|
| IN01 | P0 | [RF03.03](#t0303) | พบในบันทึกและกฎ regex | หน่วยร่วม กว้าง 12 ลึก 20 เมตร ต้องไม่เดาหน้ากว้างจากพื้นที่ |
| IN02 | P0 | [RF03.03](#t0303) | พบในบันทึก | ใต้ชั้น 2 ต้องไม่เปลี่ยนทิศหน้า |
| IN03 | P0 | [RF03.03](#t0303) | พบในบันทึก | ทิศเหนืออยู่หลังบ้านกรณี B ต้องสัมพันธ์กับหน้าและเข็มทิศ |
| IN04 | P0 | [RF03.04](#t0304) | พบเงื่อนไขทับกัน | เฉพาะห้องนอนทุกห้องไม่เพิ่มห้องนั่งเล่นหรือกินข้าว |
| IN05 | P0 | [RF03.04](#t0304) | พบถ้อยคำไม่ครอบคลุม | แยกมีจุดชาร์จ ไม่ติด และยังไม่ระบุ EV |
| IN06 | P0 | [RF03.04](#t0304) | พบค่าเริ่มต้นกลบได้ | เทียบค่าและที่มา 450/550 W ต่อแผง แยกกำลังรวม |
| IN07 | P1 | [RF03.05](#t0305) | พบในบันทึก | สไตล์ B/C ไม่หายและไม่กำหนด SC ให้เอง |
| IN08 | P1 | [RF03.08](#t0308) | ต้องแยกเงื่อนไข | ร่างได้ตามกฎเดิมและเปิดให้ทวนฐานการนับพื้นที่จอด |
| IN09 | P1 | [RF03.02](#t0302) | เสี่ยง | แก้สวนกันและลบค่าแล้วถามเฉพาะข้อขัดแย้ง |
| IN10 | P1 | [RF01.03](#t0103) | แยกในเครื่องแล้ว | คง 10 กลุ่ม 25 ปุ่ม สลับ 42 คู่ |
| AR01 | P0 | [RF04.01](#t0401) | ประเมิน SC ใหม่แล้ว | 2 เกินเต็มกรอบ 5 เกินหลังหักจอด 5 รอ polygon |
| AR02 | P0 | [RF04.01](#t0401) | ข้อตกลง SC ชัดขึ้น | กรอบรวมจอด ห้ามบวกโรงรถซ้ำหรือใช้แทนเขตแปลง |
| AR03 | P0 | [RF04.04](#t0404) | ข้อขัดแย้งตัวอย่างเก่า | ไม่ยกค่าช่วงเสา CON-2F มาเป็นเกณฑ์ SC ตรวจค่าขอบตามจริง |
| AR04 | P0 | [RF04.02](#t0402) | รอ geometry | วัดช่องจอดจากผิวสำเร็จ ตรวจเสา ประตู รัศมีการเข้าที่มีข้อมูล |
| AR05 | P0 | [RF04.02](#t0402) | รอ geometry | ตรวจทั้งแนวแกน ผิวเสาและผนังจริง |
| AR06 | P1 | [RF04.01](#t0401) | ยังไม่มีผังราย SC | มี polygon ชั้น ห้อง adjacency ช่องเปิด shaft และบันได |
| AR07 | P1 | [RF04.06](#t0406) | ระบบเดิมมีบางส่วน | ผัง enclosed และหลังคาเดิมต้องใช้ต่อได้ ตรวจ R1/R2-CARPORT |
| AR08 | P0 | [RF04.02](#t0402) | เสี่ยง | ห้ามบวก FFL ซ้ำ ตรวจกับ datum ของชั้น |
| AR09 | P1 | [RF04.05](#t0405) | รอนำร่อง | เดินจากทางเข้าถึงห้องน้ำ ห้องนอน และบันไดที่เกี่ยวข้องได้ |
| AR10 | P1 | [RF08.03](#t0803) | รอแบบพิเศษ | แยกคอร์ต L/U และช่องโล่งตั้งใจจากพื้นขาด |
| ST01 | P0 | [RF05.01](#t0501) | รอผังใหม่ | ตรวจโหลด กริดและฐานหลัง mirror และยืดทุกกรณี |
| ST02 | P0 | [RF05.01](#t0501) | คงกฎเดิม | ค่าดินภูมิภาคยังเป็นค่าร่าง หลักฐานต้องมีที่มา |
| ST03 | P0 | [RF01.02](#t0102) | แก้ test ในเครื่อง | 12 ฐานจากหลักฐานตรง ไม่ใช้ 16 แผ่นเป็นจำนวนฐาน |
| PL01 | P0 | [RF05.03](#t0503) | ตัวเลขเดิมยืนยันได้ | 59/136 จุดต้องไม่หายจากตัวหาร ปิดเมื่อมีระดับตามหลักฐาน |
| PL02 | P0 | [RF05.03](#t0503) | รอเครือข่าย | ต่อถึงจุดปลาย ตรวจทางไหล จุดค้างและ invert |
| PL03 | P1 | [RF05.07](#t0507) | รอ geometry | ตรวจการบรรจุใน shaft ปลอก ช่องผ่านและระยะบริการ |
| EL01 | P0 | [RF05.05](#t0505) | มีจุดและวงจรเดิม | แยกจุดอุปกรณ์กับแนวระบบ ผูกตู้และวงจรครบ |
| EL02 | P0 | [RF01.02](#t0102) | แก้ test ในเครื่อง | กรณีปั๊มใช้ผนัง ช่องเปิดและระดับจาก snapshot |
| EL03 | P1 | [RF05.05](#t0505) | มีส่วนเลือกตู้แล้ว | ทวน phase, pole, bus และ capacity รวมแหล่ง auto |
| AC01 | P1 | [RF05.04](#t0504) | รอทวนข้ามรุ่น | แอร์อ้างห้องและระดับที่ถูกต้องหลังย้าย |
| PV01 | P1 | [RF05.06](#t0506) | รอผลต่าง | ทวนกำลังกับเนื้อที่ผืนหลังคาที่มีจริงหลังเปลี่ยนทิศ |
| QS01 | P0 | [RF05.08](#t0508) | มีการแยกบางส่วน | แนวสัญลักษณ์ไม่บวกกับระยะจริง |
| QS02 | P0 | [RF05.09](#t0509) | มีบัญชีเดิม | แยกยอดอ้างอิง รอราคา ยืนยัน และประวัติ |
| QS03 | P1 | [RF05.08](#t0508) | เงื่อนไขใหม่ | ไม่มีการถอดของประดับจากจำนวน mesh |
| BIM01 | P0 | [RF06.01](#t0601) | ใช้ compiler ร่วมแล้วบางทาง | ยืนยัน Run และ geometry กับ CAD/PDF/IFC/Web |
| BIM02 | P0 | [RF06.01](#t0601) | ค่าตรวจเดิมต่างเกณฑ์ | เปรียบเทียบจุด 3D ที่ WCS ให้ <0.1 มม. แยก CAD 1.0 มม. |
| BIM03 | P1 | [RF06.05](#t0605) | ยังไม่วัดฉากใหม่ | วัดหลังเพิ่มราว เงาและวงกบ รวมการปล่อยทรัพยากร |
| BIM04 | P1 | [RF06.03](#t0603) | ยังไม่มี PBR รายแบบ | ตรวจการจับคู่วัสดุผ่าน ID กับภาพหลายมุม |
| BIM05 | P1 | [RF06.05](#t0605) | มีผลเก่าของ W4 | บันทึกเวลา FPS เครื่อง ฉาก และขั้นตอนแยกสภาพแวดล้อม |
| BIM06 | P1 | [RF06.02](#t0602) | รอหลักฐานรายชิ้น | LOD และข้อมูลคุณสมบัติต้องมีขอบเขตที่ยืนยันได้ |
| UX01 | P1 | [RF02.04](#t0204) | มีภาพเท่านั้น | ติดป้ายภาพแนวคิดกับภาพจาก Run ให้ต่างชัด |
| UX02 | P1 | [RF03.08](#t0308) | ต้องออกแบบ | 100% ของข้อมูลร่างไม่เปลี่ยนสิทธิ์ก่อสร้าง |
| UX03 | P1 | [RF06.04](#t0604) | มีเครื่องมือเดิมบางส่วน | ทดสอบหกโหมด แยกแท็บผังและรูปตัด |
| UX04 | P2 | [RF02.03](#t0203) | night เป็นค่าเดิม | ตรวจ day/night ทั้งจอและภาษา |
| QA01 | P0 | [RF07.03](#t0703) | preview ปิดแล้ว | คงการดาวน์โหลดบางส่วนและปฏิเสธชุดว่าง |
| QA02 | P0 | [RF01.07](#t0107) | พบเลขรุ่นต่างจริง | รักษา Spec เก่า แก้เฉพาะการผูกรุ่น export และตรวจ SC version |
| QA03 | P1 | [RF08.01](#t0801) | รอคู่แรก | ห้ามเปิดสิบแบบที่เหลือก่อนคู่แรกผ่านครบวงจร |
| QA04 | P1 | [RF08.05](#t0805) | รอ release ที่อนุญาต | แยกผล local, CI, Cloud Build และ traffic ด้วย SHA |

<a id="commands"></a>

## 7 · คำสั่งทดสอบเฉพาะส่วนหลังอนุมัติ

**รายการนี้เป็นแผนคำสั่ง ยังไม่มีการรันชุดทดสอบในรอบนี้** ตรวจชื่อพาธของชุดเดิมแล้ว เงื่อนไขปฏิเสธและกรณีเลือกภาพใหม่ต้องเขียนเพิ่ม ชุดใดมีการข้ามหรือเก็บ test ไม่ได้ต้องแสดงผลแยก ห้ามนับเป็นผ่าน

### กติกาเลือกชุด

- รหัสตัวหนาในตารางเป็นชื่อเรียกในรายงาน ใช้คำสั่งบรรทัดเดียวกันจาก root หลังตั้งค่าใน shell ทดสอบ ทำเฉพาะ dependency ที่เปลี่ยน รวมชื่อไฟล์ที่ซ้ำในคำสั่งเดียวได้ ตรวจผลจาก node ID และรุ่นของโค้ด ไม่บวกจำนวนหลายรอบ ไม่บังคับรัน W0–W4 เดิมซ้ำ
- RF00 ใช้ผลเดิมที่มี hash ต่อเนื่องก่อน เก็บเพิ่มเมื่อขาด baseline หรือตัวทดสอบเปลี่ยน หลังแก้เฉพาะจุดใช้ชุดที่ระบุ สุดท้ายทดสอบการเดินทางครบวงจรใน RF08 และสาขาที่ได้รับผลกระทบครบทั้งหมด
- ใช้เครือข่ายปิดสำหรับ unit, provider จำลองตามข้อ 3 และฐาน PostgreSQL ทดสอบบนเครื่องที่ยืนยันว่าแยกจากข้อมูลผู้ใช้ `tests/conftest.py` อ่าน DATABASE_URL และมีการ seed ส่วน integration บางชุดรัน migration ห้ามปล่อยให้โหลด URL จากไฟล์ของผู้ใช้โดยไม่ตั้งใจ ห้ามพิมพ์ค่าตัวแปรที่ใช้ยืนยันตัวตน
- สำหรับชุด MVC แบบไม่ใช้ DB เดิม ดูตัวเลือกเฉพาะชุดใน [บันทึก MVC](SCAFFOLD_ARCHETYPE_MVC_AUDIT_20261214.md) บรรทัด 180–224 ห้ามตั้งข้าม seed ค้างไว้ในชุดตรวจสิทธิ์

~~~powershell
Set-Location -LiteralPath 'D:/Linux_Work/SCAFFOLD_canvas_detail'
$py = (Resolve-Path './scratch/tooling/phase28i-ci312/Scripts/python.exe').Path
$env:PYTHONPATH = '.;src/backend;src'
$env:SCAFFOLD_VERAPDF = (Resolve-Path './scratch/tooling/verapdf/ci-installed/installed/verapdf.bat').Path

function Invoke-ScaffoldReviewPytest {
    if (-not $env:DATABASE_URL -or $env:DATABASE_URL -notmatch '^postgres(?:ql)?(?:\+\w+)?://(?:[^/]*@)?(?:localhost|127\.0\.0\.1)(?::\d+)?/scaffold_(?:ci|test)(?:\?.*)?$') {
        throw 'A dedicated local test DB is required. Never use an account or production database.'
    }
    if ($env:SCAFFOLD_ALLOW_PROD_LIVE_TESTS -eq '1') { throw 'Live test override is enabled' }
    & $py -B -m pytest -q -ra -p no:cacheprovider --tb=short -m 'not live and not post_test' @args
    if ($LASTEXITCODE -ne 0) { throw 'Inspect pytest results' }
}

function Invoke-ScaffoldReviewVitest {
    Push-Location -LiteralPath './src/frontend'
    try {
        & ./node_modules/.bin/vitest.cmd run --no-file-parallelism @args
        if ($LASTEXITCODE -ne 0) { throw 'Inspect Vitest results' }
    } finally {
        Pop-Location
    }
}
~~~

ตัวกรองชื่อ DB ในตัวอย่างอ้างฐานทดสอบเฉพาะเครื่อง ตรวจปลายทางและความเป็นเจ้าของข้อมูลแยก แม้พอร์ต local ก็อาจต่อ proxy ไปยังระบบจริงได้ ชุดทดสอบที่ต้องใช้ฐานอื่นให้ใช้วิธีจัดสภาพแวดล้อมทดสอบของโครงการที่ตรวจแหล่งแล้ว

### ชุด Python และ Vitest ที่มีไฟล์อยู่ในเครื่อง

คัดลอกเฉพาะบรรทัดที่ ID ตรงกับบัตรงาน สัญลักษณ์ # ขึ้นต้นชื่อชุดใน PowerShell

~~~powershell
# AUTH
Invoke-ScaffoldReviewPytest src/backend/tests/api/test_auth.py src/backend/tests/api/test_rbac.py src/backend/tests/api/test_session_isolation.py src/backend/tests/api/test_projects.py src/backend/tests/api/test_spec_versioning.py

# IA
Invoke-ScaffoldReviewPytest src/backend/tests/api/test_ai_governance.py src/backend/tests/api/test_brief_rag.py src/backend/tests/unit/test_rag_client.py

# NLP
Invoke-ScaffoldReviewPytest src/backend/tests/unit/test_nlp_pipeline.py src/backend/tests/unit/test_nlp_negative.py src/backend/tests/unit/test_rag_brief_contract.py src/backend/tests/unit/test_spec_compiler.py

# TURN
Invoke-ScaffoldReviewPytest src/backend/tests/api/test_brief_state_contract.py src/backend/tests/unit/test_brief_conversation_concurrency.py src/backend/tests/unit/test_phase28i_positive_brief_contract.py src/backend/tests/unit/test_brief_fixes.py

# CONTRACT
Invoke-ScaffoldReviewPytest src/backend/tests/services/test_runtime_spec.py src/backend/tests/api/test_design_runs.py src/backend/tests/unit/test_phase28i_site_alias_contract.py src/backend/tests/unit/test_phase28i_estimate_review.py

# ARC
Invoke-ScaffoldReviewPytest src/backend/tests/services/test_brief_materialization.py src/backend/tests/test_architecture_snapshot.py src/backend/tests/unit/test_phase28i_direct_source_geometry.py src/backend/tests/unit/test_phase28i_floor_plate_source.py

# SITE
Invoke-ScaffoldReviewPytest src/backend/tests/unit/test_phase28i_site_frontage.py src/backend/tests/unit/test_phase28i_site_validation_workflow.py src/backend/tests/unit/test_phase28i_site_source_regressions.py

# CAT
Invoke-ScaffoldReviewPytest src/backend/tests/unit/test_archetype_catalog.py

# CORE
Invoke-ScaffoldReviewPytest src/backend/tests/calculators/test_orchestrator.py src/backend/tests/calculators/test_parity.py src/backend/tests/services/test_phase28_calculation_evidence.py

# STRUCT
Invoke-ScaffoldReviewPytest src/backend/tests/calculators/test_civil.py src/backend/tests/unit/civil/test_civil_v2_benchmarks.py src/backend/tests/unit/civil/test_civil_v2_boq_parity.py src/backend/tests/unit/test_phase28i_column_source_transport.py

# ROOF
Invoke-ScaffoldReviewPytest src/backend/tests/unit/test_phase28i_roof_framing_draft.py src/backend/tests/unit/test_phase28i_roof_drainage_delivery.py src/backend/tests/integration/test_phase28i_roof_framing_delivery.py src/backend/tests/integration/test_phase28i_roof_drainage_delivery.py

# STEP
Invoke-ScaffoldReviewPytest src/backend/tests/calculators/test_phase28i_stair_engine_inventory.py src/backend/tests/calculators/test_phase28i_stair_inventory_source.py src/backend/tests/unit/test_phase28i_stair_access_snapshot.py

# PIPE
Invoke-ScaffoldReviewPytest src/backend/tests/calculators/test_sanitary.py src/backend/tests/services/test_phase27_sanitary_route_model.py src/backend/tests/unit/test_phase28i_sanitary_spatial_basis.py src/backend/tests/unit/test_phase28i_sanitary_vertex_precision.py src/backend/tests/unit/test_phase28i_sanitary_actual_joint_selection.py

# WATER
Invoke-ScaffoldReviewPytest src/backend/tests/calculators/test_phase28i_sanitary_fixture_placement.py src/backend/tests/services/test_phase28i_pump_supply_source.py src/backend/tests/calculators/test_phase28i_site_equipment_source.py

# AIR
Invoke-ScaffoldReviewPytest src/backend/tests/calculators/test_hvac.py src/backend/tests/unit/test_phase28i_ac_conditioning_policy.py src/backend/tests/unit/test_phase28i_supply_consistency.py

# ELE
Invoke-ScaffoldReviewPytest src/backend/tests/calculators/test_breaker_sizer.py src/backend/tests/calculators/test_wire_sizer.py src/backend/tests/calculators/test_voltage_drop.py src/backend/tests/calculators/test_rcd_checker.py src/backend/tests/calculators/test_earthing.py src/backend/tests/calculators/test_conduit_sizer.py src/backend/tests/calculators/test_demand_factor.py src/backend/tests/calculators/test_phase28i_explicit_load_ownership.py src/backend/tests/unit/test_phase28i_wire_minimum_lineage.py

# SUN
Invoke-ScaffoldReviewPytest src/backend/tests/calculators/test_solar.py src/backend/tests/unit/test_phase28h_solar_boq_contract.py src/backend/tests/services/test_phase28i_report_solar_sld.py

# COST
Invoke-ScaffoldReviewPytest src/backend/tests/calculators/test_boq.py src/backend/tests/calculators/test_quantity_evidence.py src/backend/tests/unit/test_phase14_price_and_opening_consistency.py src/backend/tests/unit/test_phase28i_estimate_review.py

# MODEL
Invoke-ScaffoldReviewPytest src/backend/tests/unit/bim_lapin/test_viewer_scene.py src/backend/tests/unit/bim_lapin/test_sanitary_ifc.py src/backend/tests/unit/bim_lapin/test_bim_lapin_bridge.py

# CAD
Invoke-ScaffoldReviewPytest src/backend/tests/services/test_phase28_architectural_dxf_views.py src/backend/tests/services/test_phase28_mep_dxf_mapper.py src/backend/tests/generators/test_batch_b_source_dims.py src/backend/tests/generators/test_batch_c_cross_artifact.py src/backend/tests/unit/test_phase28i_elevation_dimensions.py

# SHEET
Invoke-ScaffoldReviewPytest src/backend/tests/generators/test_batch_d_boq_formulas.py src/backend/tests/generators/test_wave_c_boq_cross_artifact.py src/backend/tests/semantic/test_xlsx_boq.py

# EXPORT
Invoke-ScaffoldReviewPytest src/backend/tests/unit/test_export_and_design_run_responsiveness.py src/backend/tests/unit/test_list_exports_metadata_query.py src/backend/tests/semantic/test_zip_packages.py

# ROUND
Invoke-ScaffoldReviewPytest src/backend/tests/integration/test_phase28h_design_run_roundtrip.py src/backend/tests/semantic/test_design_run_geometry_recovery.py

# DEPLOY
Invoke-ScaffoldReviewPytest src/deploy/test/test_cloudbuild_cd_contract.py src/deploy/test/test_cloud_run_release.py

# UI
Invoke-ScaffoldReviewVitest src/services/scaffoldApi.contract.test.ts src/components/ProjectPickerPage.test.tsx

# BRIEF
Invoke-ScaffoldReviewVitest src/components/BriefMode/__tests__ src/services/scaffoldApi.contract.test.ts

# CV
Invoke-ScaffoldReviewVitest src/components/Canvas2D/CanvasPage.test.tsx src/components/Canvas2D/CanvasViewport.test.tsx src/components/Canvas2D/architecturalGeometry.test.ts src/components/Canvas2D/canvasViewportMath.test.ts

# VIEW
Invoke-ScaffoldReviewVitest src/components/Viewer3D/model.test.ts

# DOC
Invoke-ScaffoldReviewVitest src/components/DocumentsPage.test.tsx src/components/EstimateReviewPanel.test.tsx src/services/scaffoldApi.contract.test.ts
~~~

### รหัสตรวจหลักฐานและบริการ

**GIT** ตรวจสภาพจริงและไฟล์ใหม่จาก root ก่อนเริ่มและก่อนส่งต่อ

~~~powershell
git status -sb -uno
git log -1 --oneline
git diff --stat
git diff --cached --name-only
git diff --check
git ls-files --others --exclude-standard -- SCAFFOLD_HOUSE_3D_V1_REPORT.md src/backend/app src/backend/tests src/frontend/src src/frontend/public/archetypes src/docs/outputs
~~~

**PIN** ตรวจเฉพาะหลักฐานเดิมด้านล่าง ตัวอย่างนี้รายงานเลขรุ่นที่ขัดกันและหยุดพร้อมผลล้มเหลวโดยตั้งใจสำหรับชุดที่ต่าง ห้ามแก้ต้นฉบับเพื่อให้คำสั่งได้ศูนย์ เมื่อตรวจรุ่นที่แก้แล้วให้เปรียบเทียบหลักฐานใหม่แยกรอบตามหลักเดียวกัน

~~~powershell
@'
from pathlib import Path
from hashlib import sha256
from zipfile import ZipFile
import json

def load(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))

base = Path("scratch/p28-draft-rates-1213")
w = base / "issue123"
receipt = load(w / "receipt.json")
fail = []
for tag, label, folder in [
    ("T2", "T2Thai", "issueT2ready/T2Thai"),
    ("H13", "QA-HARD13 rev4", "issueHard13/revision4"),
]:
    rec = receipt["runs"][label]
    path = w / "current" / tag
    snap = load(base / folder / "run-snapshot.json")
    geom = snap["architecture_geometry"]
    run = load(base / folder / "run-local.json")
    canvas = load(w / (tag + "-canvas.json"))
    scene = load(w / (tag + "-scene.json"))
    assert len(rec["sha256"]) == rec["exports"] == 32
    for filename, digest in rec["sha256"].items():
        assert sha256((path / filename).read_bytes()).hexdigest() == digest, filename
    with ZipFile(path / "FLR-PLAN-DXF.zip") as archive:
        assert archive.testzip() is None
        man = json.loads(archive.read("manifest.json"))
        audit = json.loads(archive.read("proofs/calculation_truth_audit.json"))
        sheets = json.loads(archive.read("proofs/drawing_sheet_scorecards.json"))["scorecards"]
    assert run["id"] == rec["run"] == geom["design_run_id"] == man["design_run_id"] == canvas["run_id"] == scene["lineage"]["design_run_id"]
    assert run["spec_id"] == rec["spec"] == geom["spec_id"] == man["spec_id"] == scene["lineage"]["spec_id"]
    assert run["project_id"] == rec["project"] == geom["project_id"] == man["project_id"] == canvas["project_id"]
    assert audit["design_basis_hash"] == snap["mep_design_basis"]["design_basis_hash"]
    assert load(base / folder / "cost.json")["review"]["run"] == rec["run"]
    if str(canvas["spec_version"]) != str(man["spec_version"]):
        fail.append((tag, "spec_version", canvas["spec_version"], man["spec_version"]))
    fail.extend((tag, row["layout_name"], row["local_verdict"]) for row in sheets if row["local_verdict"] != "PASS")
    print(tag, "file hashes", len(rec["sha256"]), "sheets", len(sheets))
for filename, digest in receipt["artifacts_sha256"].items():
    assert sha256((w / filename).read_bytes()).hexdigest() == digest, filename
print(fail)
raise SystemExit(1 if fail else 0)
'@ | & $py -B -
~~~

**LOCK** ทดสอบ IA + NLP + TURN และตรวจ diff แยกทุก candidate กับฐานที่ตรึง ตรวจทั้งไฟล์ใหม่ที่ Git ยังไม่ติดตามและผล build ทุกครั้งที่เกี่ยวข้อง คำสั่ง diff ไม่เพียงพอต่อการปิดหลักฐาน ต้องเพิ่ม spy ในไฟล์ทดสอบเดิมตามหัวข้อ 3 ด้วย ห้ามพิมพ์เนื้อหา config หรือ key

~~~powershell
git diff --name-status a7b931d -- src/ai src/backend/app/api/brief.py src/backend/app/api/rag.py src/backend/app/core/config.py src/backend/app/services/rag src/backend/app/services/ai_governance src/backend/requirements.txt src/frontend/src/services/scaffoldApi.ts Docker src/deploy .github/workflows
~~~

**AST** ใช้ CORE และ `git show a7b931d:src/backend/app/services/calculators/orchestrator.py` เฉพาะการเปรียบเทียบต้นทางเดิม อ่าน AST ในหน่วยความจำ เปรียบเทียบตัวฟังก์ชันที่ย้ายกับไฟล์ปลายทางตามชื่อ ตรวจ decorators, imports, ค่าเริ่มต้นและหน่วยด้วย เก็บตัวอย่างครบ Solar × EV × ถังน้ำแบบเปิด/ปิด 8 ชุด เพิ่มข้อมูลว่าง ห้องเดียว สามเฟส pf=0 โหลดว่าง และระบุชั้นบางห้องอีก 6 ชุด ใช้ผลเดิมหาก hash ตรง เพิ่ม comparator ในชุด orchestrator เมื่อขาดหลักฐาน ห้ามถือว่าคำสั่ง git show พิสูจน์ parity

**ASSET** ใช้ CAT ร่วมกับการตรวจไฟล์จริง 12 ภาพ ชื่อ URL และผล build ของ frontend ต้องตรงทะเบียนรุ่น 1.0.1 ที่ SHA-256 `77e0e985540aae89b2a4a5d00fea4587b020457b09480b25fff28d0a1e6463ec` สำหรับรุ่นนี้เท่านั้น ตรวจ missing, stale, bad SHA, ภาพเสีย และภาพสำรองที่ยังไม่มีไฟล์

~~~powershell
Get-FileHash -Algorithm SHA256 -LiteralPath 'src/backend/app/assets/archetypes/catalog_v1.json','src/frontend/public/archetypes/v1/manifest.json'
Get-ChildItem -LiteralPath 'src/frontend/public/archetypes/v1' -Filter '*.jpg' | Get-FileHash -Algorithm SHA256
~~~

**ตรวจคุณภาพเฉพาะส่วน** กำหนด $changedPython และ $changedWeb เป็น array ของไฟล์ใน Ticket เท่านั้น รวมไฟล์ใหม่ ตรวจ Ruff และ MyPy จาก root ตามตัวอย่างแรก ตรวจ web จาก src/frontend โดยใช้พาธสัมพัทธ์ต่อโฟลเดอร์นั้น ตรวจ TypeScript เมื่อ dependency ของ frontend เปลี่ยน ชุด BUILD ให้ประกอบจริงและตรวจไฟล์ deploy ด้วย

~~~powershell
if ($changedPython) {
    & $py -B -m ruff check @changedPython
    if ($LASTEXITCODE -ne 0) { throw 'Ruff failed' }
    & $py -B -m mypy --ignore-missing-imports @changedPython
    if ($LASTEXITCODE -ne 0) { throw 'MyPy failed' }
}
if ($changedWeb) {
    Push-Location -LiteralPath './src/frontend'
    try {
        & ./node_modules/.bin/eslint.cmd --max-warnings 0 @changedWeb
        if ($LASTEXITCODE -ne 0) { throw 'ESLint failed' }
        & ./node_modules/.bin/prettier.cmd --check @changedWeb
        if ($LASTEXITCODE -ne 0) { throw 'Prettier failed' }
        npm run type-check
        if ($LASTEXITCODE -ne 0) { throw 'TypeScript failed' }
    } finally {
        Pop-Location
    }
}
# BUILD
npm --prefix src/frontend run build
~~~

### Browser และการตรวจไฟล์หลังอนุมัติ

**SMOKE** ใช้ frontend จำลองบนเครื่องจาก root โดยไม่มีตัวแปร live ค้าง **VISUAL** และ **STUDIO** ใช้ UI กับ API จริงในสภาพแวดล้อมทดสอบแยก ห้ามส่งคำสั่งเหล่านี้ไปยัง Cloud หรือโครงการประวัติ ตรวจ PLAYWRIGHT_BASE_URL, LIVE_FRONTEND_URL, LIVE_API_URL ให้เป็นระบบทดสอบเดียวกันก่อนใช้ ค่า stage ที่ไม่ใช่ local ไม่อยู่ในตัวอย่างนี้

~~~powershell
# SMOKE
npm --prefix src/frontend run e2e -- e2e/frontend-smoke.spec.ts --project=chromium
~~~

~~~powershell
# VISUAL และ STUDIO ใน shell ทดสอบต่างหาก
foreach ($name in 'PLAYWRIGHT_BASE_URL','LIVE_FRONTEND_URL','LIVE_API_URL') {
    $target = [Environment]::GetEnvironmentVariable($name)
    if (-not $target -or -not ([Uri]$target).IsLoopback) { throw 'Check the local test endpoints' }
}
$env:SCAFFOLD_LIVE_E2E = '1'
$env:SCAFFOLD_VISUAL_LIVE_GATE = '1'
npm --prefix src/frontend run e2e -- e2e/live-visual.spec.ts --project=visual-desktop --project=visual-tablet --project=visual-mobile
if ($LASTEXITCODE -ne 0) { throw 'Visual suite failed' }
npm --prefix src/frontend run e2e -- e2e/live-integration.spec.ts --project=chromium
if ($LASTEXITCODE -ne 0) { throw 'Integration suite failed' }
npm --prefix src/frontend run e2e:report-source
~~~

ระวัง `playwright.config.ts` เลือก *.spec.ts ส่วน `report-source.e2e.ts` ต้องใช้ config แยกตาม script ข้างบน สคริปต์ report-source มีการสร้างและเก็บโครงการทดสอบเข้าคลัง ใช้เฉพาะ fixture ที่ชุดทดสอบเป็นเจ้าของและตรวจ cleanup ห้ามใช้เป็นวิธีเปิด T2/H13 ซ้ำ การจำลองจอ 1440×900, 768×1024 และ 390×844 ต้องเสริมด้วยอุปกรณ์จริงเมื่ออ้างผลใช้งานจริง

| รหัสตรวจเพิ่ม | ชุดคำสั่งเดิมที่ใช้ต่อ | สิ่งที่ยังต้องเพิ่มหรือวัดเองก่อนปิด |
|---|---|---|
| GALLERY | CAT + BRIEF + SMOKE | เพิ่มกรณีใน frontend-smoke และ BriefChat ทดสอบเลือกทีละรูป ครบ 12 ภาพ กรอง เลื่อน swipe ย้อนกลับ ข้าม ภาพช้า ผิดรุ่น และห้าม POST ก่อนส่ง |
| CONFIG | BRIEF + TURN + NLP + CONTRACT + SMOKE | ต่อกรณี A/B/C, แก้สวนกัน, ยกเลิก, ภาษาไทยและอังกฤษ สัญญา payload และคำตอบล่าช้า |
| PILOT | ARC + ROUND + CV | เพิ่มกรณีสองรหัสในชุด materialization และ roundtrip รวม normal, mirror, double mirror, ยืดที่ขอบและเลยขอบ ปฏิเสธผังผิดชั้น |
| CLASH | PIPE + MODEL + ELE | ใส่คู่ชนและคู่เว้นระยะไม่พอที่รู้ผล คู่ไม่ชน, ฝั่งเดียว, ขาด Z, ศูนย์จริง, รวมโครงสร้าง เปิดจุดพบในฉากและ 2D |
| XFILE | ROUND + MODEL + CAD + SHEET | เปรียบเทียบ per-element ด้วยแผนที่ ID, WCS และผลต่าง 2D/3D/เอกสารหลังแก้ ดูหัวข้อ 8 |
| FILE | EXPORT + CAD + SHEET + PIN เฉพาะแฟ้มฐาน | เปิดไฟล์จริงตามชนิด ตรวจ veraPDF, DXF audit และ CAD native, IFC, Excel คำนวณใหม่, ZIP CRC และ manifest ครบแฟ้มที่เกี่ยวข้อง |
| PERF | VIEW + VISUAL | บันทึกค่าตามโปรโตคอลเครื่องจริงในหัวข้อ 8 ไม่มีคะแนนจากรูปนิ่ง |
| STUDIO | DOC + CV + VIEW + คำสั่ง live-integration, report-source | เพิ่มกรณีเลือกภาพ → Studio → เอกสาร ลงในเส้นทางเดิม ตรวจทั้งผลจริงและการกู้ระบบพร้อมสิทธิ์ |
| RELEASE | DEPLOY + LOCK + BUILD | ตรวจ pipeline ที่ SHA, บันทึก digest/traffic และทวน rollback ตามเกณฑ์ท้ายแผน คำสั่ง deploy ไม่รวมในรายงานนี้ |


<a id="exit"></a>

## 8 · การตรวจรับตั้งแต่ Brief และภาพจนถึงไฟล์

### 8.1 ตรวจเส้นทางจากช่องกรอกไปผลลัพธ์

ให้เก็บตารางตรวจรายช่องตาม Master Spec บรรทัด 146–151 ในชุดทดสอบเดิม ทำก่อนเปิดปุ่มนั้น ๆ ใช้ชื่อจริงที่อ่านได้จาก schema แยกชื่อใน UI ออกจากชื่อใน JSON อย่างชัดเจน

| กลุ่ม | ตัวอย่างเส้นทางที่มีอยู่หรือจุดที่จะเพิ่ม | ต้องเห็นผลที่ใด |
|---|---|---|
| บ้านและงบ | program.floor_count → floors, bedroom_count, bathroom_count, occupant_count → occupants, budget_thb กรณีแก้พื้นที่เป้าหรือโหมดประหยัดทวนขอบเขตและแหล่งราคา | สรุป Brief, ตารางห้อง, กรอบบ้าน, ปริมาณน้ำ, โหลดและ BOQ |
| แปลงและทิศ | site.plot_width_m / plot_depth_m, site.area_sqw → land_area_sqw, front_orientation → orientation, north_direction, ถนน ทางเข้าและถังบำบัด | BriefSiteAccessPlan, ผังบริเวณ ถนน ลูกศรทิศ ระยะร่น แนวสาธารณูปโภคและหลังคา |
| ภาพและการใช้สอย | เพิ่มเฉพาะตัวเลือก ID กับ version จาก Registry และ metadata ที่ตรวจฝั่ง server พร้อม style, roof, kitchen, accessibility และ program.parking_count → car_count ทวนชื่อ alias ฝั่งเก่า | ผังทีละชั้น รูปด้าน ตัด 3D ช่องจอดและการเข้าถึง ไม่มีรหัส SC เกิดขึ้นเองเมื่อข้ามการเลือกภาพ |
| ภูมิภาคและระบบ | region_code กับ panel_profile เป็นพารามิเตอร์สร้าง Run, program.has_ev, program.ac_target_rooms → hvac.ac_target_rooms, solar.intent, solar.panel_watt และชั่วโมงใช้งาน | ฐานราก ตู้ วงจร ตารางโหลด SLD, Solar, พื้นที่และราคา เทียบผลตู้ที่บันทึกไว้ T2 เป็น full_rcbo_din_rail และ H13 เป็น three_phase_load_center โดยรักษาว่า input ครั้งนั้นเลือกเองหรือระบบเลือก |
| วิศวกรรมขั้นสูง | ระดับพื้นถึงพื้น ฝ้า ผนัง หน่วย mm/m, ค่าดิน kPa เฮดปั๊ม m ถัง L บันทึกที่มาและค่าที่ผู้ใช้แก้โดยไม่สร้างค่าอนุมัติ | runtime spec, ภาพตัด, โหลด, clearance, งานระบบและบัญชีสมมติฐาน |

ทุกแถวต้องมีข้อมูลเดิมหรือคำไทย, หน่วย, ตัวเลือก, provenance, request ที่ส่ง, mapping ตอบกลับ, Spec, snapshot, calculator และหลักฐานปลายทาง ถ้าระบบรองรับเพียงบางชั้น ให้แสดงข้อจำกัดของช่องนั้น ห้ามอ้างว่าปรับแบบได้แล้ว ใช้ FieldSource เดิม `user, engineer, system_default, calculation, inferred` การเลือก engineer ในข้อมูลไม่ใช่ลายเซ็น รักษาความหมายของ `_missing`, ค่าศูนย์, false และการล้างค่า

### 8.2 เมทริกซ์ที่ต้องมีทั้งทางสำเร็จและทางปฏิเสธ

| ขอบเขต | ตัวอย่างและเกณฑ์ผ่าน |
|---|---|
| เส้นทางเก่า | เปิด login/register, dashboard, projects, /p/:projectCode, /catalog พร้อมคำค้น, /brief, /canvas, /documents, schedule, engineer/review, /command, /architecture → /canvas, /handoff, /validation, /audit และ URL ที่มี projectId, run_id, theme ตรวจลิงก์ตรง, ย้อนกลับ, reload, หน้าหมดสิทธิ์, session ใหม่ เปิดข้อมูลเก่าต้องไม่มี mutation |
| A/B/C | ใช้ข้อความจริงจาก [Master Spec](SCAFFOLD_ARCHETYPE_3D_MEP_UI_MASTER_SPEC.md) บรรทัด 161,163,165 จากทั้งข้อความอย่างเดียว การ์ดอย่างเดียว และผสม รวม 9 เส้นทางขั้นต่ำ ให้เปรียบเทียบค่าที่ตั้งใจให้เหมือนกัน แยกคำถามหรือช่องที่ไม่รองรับ A ที่ดิน 10×20 ม. 3 ห้องนอน 110 ตร.ม. ไม่ตรง MUJI อัตโนมัติ B มี 188 ตร.ม. ไม่ใช่ค่าเป้า HIP 192 และ C ห้ามเลือก SC ให้จากสไตล์ |
| การแก้หลายรอบ | เริ่มจากการ์ดแล้วพิมพ์แก้และสลับกลับ ลองเปลี่ยนเฉพาะหนึ่งค่า, “ให้แม่อยู่ชั้นล่าง เพิ่มโซลาร์ 550 W ต่อแผง ไม่ติด EV”, ถอดแอร์บางห้อง จุดจอด 0 เปลี่ยนภูมิภาค และข้อความขัดกัน ไม่ประดิษฐ์จำนวนแผงหรือข้อมูลที่ยังไม่ระบุ ทดสอบภาษาอังกฤษเดิมด้วย |
| รูปและรุ่น | เปิด manifest 1.0.1 ทั้ง 12 รหัสในเว็บจริงและเลือกได้เมื่อพร้อม ตรวจหลักฐานต้นฉบับหาย รูปโหลดช้า ผิดขนาด สลับไฟล์ แคชเก่ากับ index ใหม่ ปุ่มยกเลิก เปลี่ยนรุ่นแล้วเปิดงานเก่า ต้องไม่ใช้รุ่นล่าสุดแทนอัตโนมัติ |
| ความพร้อม | คิดจากจำนวนช่องที่ใช้ได้ตามเงื่อนไขหารด้วยช่องที่จำเป็นจริง บอกจำนวนที่ยืนยัน ค่าร่าง ขาด และขัดกัน ตัวหารศูนย์ให้แสดงว่าไม่มีรายการที่ต้องตอบ ข้อมูลขัดกันห้ามปิด 100% คงขั้นตอนขอหลักฐานก่อสร้างแยก |
| สองแบบนำร่อง | MUJI กรอบ 10.5×10.5 = 110.25 ตร.ม. จอด 3×5.5 เหลือไม่เกิน 93.75 ก่อนหักผนัง เป้าภายใน 105 ขาดอย่างน้อย 11.25 แปลงอ้างอิง 12×17 ม. HIP สองชั้นกรอบรวม 231 หักที่จอดเหลือ 200.75 ถ้าระเบียงเปิดเต็ม 5.5×5.5 เหลือไม่เกิน 170.50 ขาด 21.50 จากเป้า 192 ต้องวัดขอบจริงก่อนตัดสิน ทั้งคู่ห้ามปรับเป้าลูกค้าเอง |
| เลือกใช้กับข้าม | เปรียบเทียบเส้นทางไม่มี SC กับฐานเดิมทีละขั้น ส่วนเส้นทางเลือก SC เทียบเท่ากันเมื่อป้อน input ที่ resolve แล้วเหมือนกันทั้งข้อมูลและ geometry หากผังเปลี่ยน ปริมาณต้องเปลี่ยนตามหลักฐานโดยสูตรเดิม แก้แบบหนึ่งต้องไม่กระทบอีกแบบ |
| ความผิดพลาด | เน็ตขาดก่อนและหลัง commit, POST ช้า, เปลี่ยนโครงการขณะส่งออก, กดย้อนกลับระหว่างโหลด, ยกเลิกงาน, ไฟล์ภาพหาย, export บางตัวผิด, ลบ fixture ที่ยังค้างใน DB ทดสอบ, ปิด WebGL ตรวจให้กู้ได้โดยไม่ทับงาน ไม่ทำซ้ำ และยังเปิดของเดิมได้ |
| การเปิดเอกสาร | เมื่อข้อมูลครบต้องตรวจ 32 ชนิดต่อ Run ทั้งเนื้อหาและสิทธิ์ เมื่อยังไม่ครบให้ดาวน์โหลดเฉพาะรายการพร้อมใช้และระบุสิ่งที่ขาด ตรวจ owner ได้ ZIP ตรง Run, บัญชีเจ้าของขอ engineer ได้ 403 และ contractor ได้ 409 ตามกรณี W4 เดิม ทดสอบผู้มี role จริงแยกกัน ห้ามคาดว่าทุก role ได้ผลเหมือน owner |
| วิธีวัดงานที่ครบ | แยกจำนวน field ที่มีผลจริงต่อจำนวนที่เปิดใช้, paths ที่ผ่านต่อ paths ตามสัญญา, สาขาที่เข้าเงื่อนไขและทำงานถูก, ID ที่ผูกสำเร็จ, ไฟล์พร้อมใช้ และรายการราคา ห้ามเฉลี่ยรวมเพื่อกลบ Critical หรืออ้างว่า 32 ไฟล์เท่ากับเซ็นครบ |

### 8.3 การเปิดรูปทั้ง 12 และจุดตรวจรายรหัส

ดัชนีภาพได้จากการสังเกตภาพภายนอกและข้อกำหนดของคลัง ระดับ ความลึกและรายละเอียดภายในให้ยึดข้อมูลจากโมเดลและรูปตัด แผนทดสอบทุกแบบต้องย้อนกล้องไปมุมภาพเดิม ตรวจด้านหลัง เปิดหลังคา และดูภายในเทียบผัง ก่อนการรับรองให้เก็บภาพหลักฐานใหม่เฉพาะรุ่นที่ทดสอบ

| ลำดับ | ภาพ | จุดอ้างอิงที่มองเห็น | สิ่งที่ยังต้องพิสูจน์ |
|---:|---|---|---|
| 1 | [SC-1F-MUJI](../../frontend/public/archetypes/v1/SC-1F-MUJI.jpg) | จั่วขนานหน้า โรงรถซ้าย ประตูไม้ ช่องกลมขวา | ผังหลังบ้าน ช่องกลมและพื้นที่ภายใน |
| 2 | [SC-2F-HIP](../../frontend/public/archetypes/v1/SC-2F-HIP.jpg) | ระเบียงเหนือโรงรถ โถงกระจกกลาง ปีกไม้ขวา | ชานพัก พื้นระเบียงเปิดและแกนเปียก |
| 3 | [SC-1F-HIP](../../frontend/public/archetypes/v1/SC-1F-HIP.jpg) | ปั้นหยาซ้อน เสาหิน เฉลียงและหลังคาจอด | เป้าเกินเต็มกรอบ ทวนรอยต่อและระดับ |
| 4 | [SC-1F-TROPICAL](../../frontend/public/archetypes/v1/SC-1F-TROPICAL.jpg) | ปั้นหยาหลายปีก โรงรถใต้ปีกซ้าย | เป้าเกินเต็มกรอบ ตรวจรอยต่อน้ำฝน |
| 5 | [SC-1F-NORDIC](../../frontend/public/archetypes/v1/SC-1F-NORDIC.jpg) | จั่วคู่ต่างระยะและกระจกสูงขวา | แนวฝ้า ผนังใต้จั่วกับระยะจอด |
| 6 | [SC-1F-MODERN](../../frontend/public/archetypes/v1/SC-1F-MODERN.jpg) | ชายคาเพิงยาว กรอบขาว ช่องแสงสูง | ตำแหน่งช่องแสง ทิศลาดหลังบ้าน |
| 7 | [SC-2F-SHED](../../frontend/public/archetypes/v1/SC-2F-SHED.jpg) | เพิงผืนใหญ่ ฝ้าไม้และกรอบระเบียง | ระดับสูงต่ำ รางน้ำ พื้นที่จริง |
| 8 | [SC-2F-MODGABLE](../../frontend/public/archetypes/v1/SC-2F-MODGABLE.jpg) | จั่วต่ำสันขนานหน้าและระแนง | ความลึกชั้นบน ผังเข้าบ้านและฐานพื้นที่ |
| 9 | [SC-1F-COURTYARD](../../frontend/public/archetypes/v1/SC-1F-COURTYARD.jpg) | ปีกแยก ลานและเสาไม้หน้า | ผังลาน ทางเดินเชื่อม ขอบพื้น/หลังคา |
| 10 | [SC-2F-LOFT](../../frontend/public/archetypes/v1/SC-2F-LOFT.jpg) | จั่วสูงเปลือกสีเข้มและไม้ | ตัดผ่านบันได ขอบชั้นลอย สันจั่ว |
| 11 | [SC-2F-SPLIT](../../frontend/public/archetypes/v1/SC-2F-SPLIT.jpg) | ปีกซ้ายต่ำ โรงรถขวา | ตัดจากปีกซ้ายผ่านชานพักถึงโรงรถ ห้ามสรุปที่จอดจากรถที่เห็น |
| 12 | [SC-2F-DBLVOL](../../frontend/public/archetypes/v1/SC-2F-DBLVOL.jpg) | กระจกสูงสองชั้น กรอบเข้ม ระเบียงขวา | ตัดผ่านโถงและราวชั้นบน ช่องโล่งไม่คิดเป็นพื้นที่พื้น |

### 8.4 การผูกวัตถุและไฟล์

- โมเดลมี `coordinate_system=right_handed_wcs_matching_dxf` และหน่วย m ตรวจ datum เดียวกับ grid และระดับชั้น แปลง m เป็น mm ที่ตัวส่งออก CAD เพียงครั้งเดียว ใช้จุดฐาน จุดปลาย ผิวสำเร็จและช่องเปิดตามชนิด ทดสอบ offset ไกล origin ตรวจ matrix โลก ความนิ่ง และ inverse transform ของ GLB ระยะคลาดเคลื่อนสามมิติให้ดูค่าสูงสุดของทุกจุดร่วมหลังคืนหน่วย <0.1 มม. ห้ามอ้างค่าเฉลี่ยหรือวัดจากพิกเซล
- เลือกชิ้นงานจาก 2D → 3D → IFC → แถว BOQ และย้อนกลับ คง mapping source ID ถึง key และ GlobalId ต่อ Run เลขลำดับ STEP หรือ expressID ถ้ามีเป็นเลขเฉพาะแฟ้ม ไม่ใช้เป็นตัวระบุข้าม Run วัตถุหนึ่งต่อหลาย mesh ต้องไม่เพิ่มจำนวนซื้อ รายการหลายชิ้นรวมเป็นหนึ่งแถวต้องย้อนถึงรายชื่อชิ้นต้นทางได้ครบ
- กรณีย้ายหน้าต่างโดยขนาดและชนิดเดิม ตรวจยอดจำนวนและพื้นที่เปิดเท่าเดิม ทวนตำแหน่ง รูปตัด และผลต่อชิ้นอื่นที่มีเหตุรองรับ กรณีเปลี่ยนขนาดให้ตรวจพื้นที่ช่อง Δ = กว้างใหม่ × สูงใหม่ − กว้างเดิม × สูงเดิม ในหน่วยเดียวกัน ทวนพื้นที่ผนัง สุทธิ วงกบ type mark และการจับคู่ราคา ถ้ารุ่นไม่มีราคาให้แสดงว่าขาด
- ตรวจทุก Run ที่อ้าง 32 ชนิดกับรายชื่อด้านล่าง ห้ามนับ PDF ใน CAD ZIP เพิ่มเป็นไฟล์เดี่ยว ลองทั้งเปิดโดยตรงและดาวน์โหลดจากหน้าเว็บ ไม่เปิดใช้งานสคริปต์จากเอกสารเพียงเพื่อตรวจว่าไฟล์อ่านได้

| กลุ่มส่งออก | รายชื่อจริงตามฐาน W4 | หลักฐานตรวจรับ |
|---|---|---|
| PDF 19 | A-00, A-11, A-12, A-24, A2, A6, A7, C3, C4, E3, E4, FLR-PLAN-PDF, OWNER-SUMMARY, PIPE-LAYOUT, PUMP-CALC, SLD, STR-CALC, X2, X3 | เปิดอ่านทุกหน้า เทียบภาษา ฟอนต์ แนวตัด สเกล อ้างอิง Run, คำเตือนและตารางทุกแผ่น ตรวจ PDF/A-2b ด้วย veraPDF เพิ่ม assumptions-and-gaps.pdf จาก ZIP เป็นรายการตรวจที่ 20 |
| XLSX 10 | A3, A4, BOQ-ARCH, BOQ-CONC, BOQ-DW, BOQ-ELEC, BOQ-SAN, FIXTURE-SCHEDULE, LOAD-SCHEDULE, REBAR-SCHEDULE | ตรวจสูตรรายเซลล์ หน่วย references, cache, คำนวณเต็มซ้ำในสภาพแวดล้อม Excel ที่ควบคุมโดยไม่บันทึกทับไฟล์ต้นฉบับ ทวนยอดกับค่า DB และราคาอ้างอิง รวมกรณีสูตรผิดและค่าเดิมค้าง |
| ZIP CAD | FLR-PLAN-DXF.zip | ตรวจรายชื่อ CRC manifest ความครบชั้นและแผ่น เปิด CAD ที่อ่าน DXF ได้จริง ตรวจ model space กับ layout และ PDF เต็มแผ่น |
| IFC4 | BIM-MODEL.ifc | เปิดด้วยตัวอ่าน IFC และ Lapin เมื่อรองรับ ตรวจหน่วย ชนิด ตำแหน่ง รูปทรง รุ่น GUID รายวัตถุ และการแสดงส่วนที่ยังไม่มีระดับ |
| เอกสารคำสั่ง CAD | AUTOLISP.lsp | ตรวจ encoding ความครบข้อความ และความสัมพันธ์กับชุดแบบด้วยการอ่าน |
| ทางเลือกเพิ่มเติม | GLB จากเว็บ, Lapin ZIP, preview.zip และ ZIP ตามผู้รับ | ตรวจการซ่อนชั้นไม่ลบข้อมูลเต็มฉาก ตรวจ CRC, manifest หรือ LAPIN-INTENT.json, สิทธิ์ เนื้อหา เส้นทางโหลดและการป้องกันข้าม Run แยกจาก 32 รายการ |

### 8.5 เกณฑ์เวลาและคุณภาพที่เสนอให้ตรึงใน RF00

- บันทึกรุ่น browser, Lapin, CPU/GPU, RAM, viewport, network, รุ่นข้อมูล, จำนวน node, mesh, triangles, draw calls, texture และการใช้หน่วยความจำ แยกเครื่องจริงกับการจำลอง อย่ารับรองจากสเปกฮาร์ดแวร์คนละเครื่อง
- เริ่มจับเวลาที่ผู้ใช้ยืนยันสร้างจนตอบสนองต่อการหมุนครั้งแรก แยกเวลา API, คำนวณ, ดาวน์โหลด, decode, render และเวลาออกเอกสาร ใช้เป้าหมายเดิมให้ฉากพร้อมหมุนภายใน 10 วินาที แยก cold/warm เปิดไฟล์เดิมใน Lapin วัดต่างหาก ตรวจ ≥30 FPS ระหว่างหมุนจริงและจำนวนเฟรมที่วัด เป้าจำนวน node หรือเวลาเปิดเฉพาะเครื่องต้องยึดเกณฑ์รุ่นที่ใช้และบันทึกแยก
- เสนอ 5 รอบต่อสภาพแวดล้อมและ cache สำหรับเวลาเปิด รายงานทุกค่า median และค่าสูงสุด แยกรอบที่ล้มเหลว ระหว่างทดสอบเปลี่ยนหน้า 20 ครั้งตรวจ heap, renderer.info, texture/material/geometry, render target, listener และ controls ตรวจการปล่อยทรัพยากรที่ส่วนงานเป็นเจ้าของ ค่า warm-up ไม่ใช้กล่าวอ้างว่าไร้ leak ต้องไม่มีการโตต่อเนื่องหรือ resource ที่ค้างหลังปิด
- งาน UI ใช้สีและฟอนต์จากรายงานหลักบรรทัด 44 ตรวจเมาส์ สัมผัส การปัด focus, keyboard, การซูม และ fallback 2D ทดสอบหกโหมด **ภายนอก · เปิดชั้น · X-Ray สุขาภิบาล · X-Ray กำลัง · X-Ray แสงสว่าง · X-Ray ไฟฟ้ารวม** รูปด้านและรูปตัดแยกจากแถบนี้
- หากผลสมบูรณ์แต่ช้าลง หาสาเหตุจาก profile ก่อนลดข้อมูลบนจอ ห้ามลดความถูกต้อง ตัด layer ที่ต้องมี ตัดการตรวจ หรือข้ามการสร้างเอกสารเพื่อทำเวลา

### 8.6 ก่อนส่งต่อและเปิดใช้

1. เก็บใบรับผลต่อ Ticket มีฐานและ candidate SHA, รายการไฟล์ใหม่, ขอบเขต, ผลต่างที่ยอมรับพร้อมเหตุผล, tests ที่รันจริง/ตก/ข้าม, Run, ผลเปิดไฟล์จริงและผลทดสอบปฏิเสธ ระบุอุปกรณ์และวิธีย้อนกลับ ชุดที่ไม่เปลี่ยน dependency อ้างใบเดิมที่ยังตรงได้
2. ตรวจ diff บริการและ Secret แบบไม่เปิดค่า `scaffoldApi.ts` 294–295,937–942,991–993,1098–1101 คง VITE_SCAFFOLD_API_BASE_URL, prefix /api/v1, Authorization, credentials, refresh, บริการ JSON, ZIP และ binary รวม timeout ของ health, RAG, การเก็บ session และ audit ตรวจเส้นทางปกติ ขาดสิทธิ์ และหมดอายุ ห้ามย้าย key เข้า frontend
3. ตรวจ Docker และผล build จากไฟล์ที่เข้า Git จริง โดยเฉพาะ disciplines, house_result.py, briefPresets.ts, app/assets, public/archetypes, src/ai, shared defaults, site_dimensions และ price_catalog_seed_v2.json ทดสอบ client เก่า/server ใหม่ และ client ใหม่/server ที่ยังไม่รู้จัก SC ห้ามสร้างแบบทั่วไปแทนคำสั่งที่อ่านไม่ได้
4. เปิดใช้แบบเลือกได้ แยกการแสดงคลัง การสร้างรายรหัส และ Studio ใช้จุดตัดสินเดิมที่เล็กที่สุด ไม่แก้ Secret เพื่อเปิดฟีเจอร์ ปิดทีละส่วนได้และยังเปิด snapshot ที่สร้างมาแล้วได้ เปิดกับคู่แรกก่อน กรณีสิทธิ์ผิด สูตรผิด ราคาเปลี่ยนเอง บริการเปลี่ยนรุ่น หรือข้อมูลปน หยุดทันทีและคืนรุ่นที่ยืนยันแล้ว
5. ตรวจ `src/deploy/cloudbuild/ci-live-pipeline.yaml` ในฐานนี้พบ 16 step ID รวมขั้นเผยแพร่ ย้ายข้อมูล canary ตรวจระบบจริงและ rollback การ push จึงอาจมีผลจริง ต้องแยกสถานะ GitHub, Cloud Build, Cloud Run และการทดสอบหลังปล่อย ตรวจจำนวนขั้นของ SHA ที่จะใช้ซ้ำ ตรวจ L1/L2/L3 โดยอ่านข้อมูลจริงและเปิดไฟล์ ห้ามเขียนว่า release ผ่านจากการดู pipeline หรือ 200 เพียงอย่างเดียว
6. ระหว่างทำงานจริงอัปเดต handoff ใน Obsidian ทุก 30 นาทีและก่อนส่งต่อ ระบุสิ่งที่ทำจริง รายการที่ยังรอ รุ่นและจุดเริ่มถัดไป แยกสิ่งที่เป็นข้อเสนอออกจากงานที่ผ่านแล้ว

**คำสั่งเริ่มรอบถัดไปเมื่ออนุมัติ** เปิด RF00.01 → RF00.02 → RF00.03 ก่อนเสมอ ตรวจคู่ Spec และหลักฐาน H13 จากนั้นเดินตาม dependency ที่ระบุ รักษา Git, LLM, Secret, สิทธิ์และ flow เดิม งานแรกที่มีผลเปลี่ยนพฤติกรรมต้องแยก commit จากงานย้ายโค้ด พร้อมหลักฐานก่อนและหลัง ห้ามใช้แผนนี้เป็นใบอนุญาตส่งขึ้นระบบ
