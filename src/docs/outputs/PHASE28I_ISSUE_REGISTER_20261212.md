# SCAFFOLD BIM · ทะเบียนปัญหา 40 ข้อ

## BIM124 Q37 · 27 Dec 2026 · Software acceptance

The [Fast report](https://github.com/Pruek-Sang/scaffold/actions/runs/52083440730/artifacts/17966066308) and [Full + ROUND](https://github.com/Pruek-Sang/scaffold/actions/runs/52090239327) cover main at 861b06a8715c1074a5450a4a5801b583eae933bf, attempt 1. Full passed 2,723 cases and ROUND passed 45. The 13:54 ICT queue remains a historical snapshot. The GitHub review at 18:39 ICT left 132 unchecked items across 17 open issues before this closeout.

- [x] #42 · Reviewed the status headers in files 00–06 and the file scope of #212. The only scratch changes were two CI configuration files.
- [x] #43 · Five fixture checks and 25 lineage checks passed, including A–F replay with changed-seed controls.
- [x] #46 · All 29 scoped RAG and encoding checks passed, including both keyword search paths in Brief.

The receipts in scratch/ci/receipts/42.json, 43.json and 46.json apply only to that revision. Live isolation, governance evidence, scenario A live replay and construction approval remain separate. PRELIMINARY / NOT FOR CONSTRUCTION · Engineering HOLD.

## MUJI + HIP · ปิดงานซอฟต์แวร์เบื้องต้นครบ 6 ใบ · 2026-12-22 ICT

**ปิดเพิ่ม #154, #153, #150, #152 และ #158** รวม #151 ที่ปิดก่อนหน้า ครบ 6/6 ในคิวนี้ [PR #164](https://github.com/Pruek-Sang/scaffold/pull/164) รวมเข้า main แล้ว [Full + ROUND 50887852382](https://github.com/Pruek-Sang/scaffold/actions/runs/50887852382) attempt 1 ที่ [b768876f](https://github.com/Pruek-Sang/scaffold/commit/b768876f687fa7fbfe7a5db0c7f6f308adae5337) ผ่าน Fast 589, Full 2,146, ROUND 45 ครบสี่กลุ่ม ไม่พบ regression ใหม่

**PRELIMINARY / NOT FOR CONSTRUCTION** ปิดเฉพาะซอฟต์แวร์สำหรับแบบเบื้องต้น ผลตรวจเข้มยัง HOLD ทั้งราคาโครงการ แหล่งอ้างอิงงานหลังคา พิกัดรับน้ำและการอนุมัติแบบ ดู [หลักฐานแยกใบ](https://github.com/Pruek-Sang/scaffold/blob/main/src/docs/outputs/ACTIVE_RELAY_BOARD.md#pr157) ยังไม่มีการรับรองโดยวิศวกรหรืออนุมัติก่อสร้าง เริ่มงานที่ main โค้ด 8bc099d8 ปล่อยแล้ว Live 64 ผ่าน เทียบระบบจริงยังไม่ผ่าน ตรวจฐานข้อมูลก่อนทำซ้ำ ดู[ผล Deploy และการตรวจจริง](https://github.com/Pruek-Sang/scaffold/blob/main/src/docs/outputs/ACTIVE_RELAY_BOARD.md#live164)

## ประวัติการส่งต่อ · สถานะและลำดับเก่าด้านล่างใช้ดูย้อนหลังเท่านั้น

## #151 · DONE · GitHub Actions on main · 2026-12-21 ICT

[PR #157](https://github.com/Pruek-Sang/scaffold/pull/157), [Full corrections #160](https://github.com/Pruek-Sang/scaffold/pull/160) and [nine Full inventory entries #161](https://github.com/Pruek-Sang/scaffold/pull/161) merged. [Full + ROUND](https://github.com/Pruek-Sang/scaffold/actions/runs/50685672324) attempt 1 at `98103d385e8ac7fe73b788801024aebfc5832d08` covered four groups. Full 2,095/2,095, ROUND 45/45, Fast 587/587. See `scratch/ci/receipts/151.json` and `src/docs/outputs/ACTIVE_RELAY_BOARD.md`. Verified 3 combined footing outputs and 12 MUJI/HIP cases. Assumed gross soil bearing 80 kPa where unspecified. PRELIMINARY / NOT FOR CONSTRUCTION. No site, engineer, production or Live approval.

Next work continues in [draft #159](https://github.com/Pruek-Sang/scaffold/pull/159) for #154 and #153, then #150, #152 and #158. Owner authorised one combined merge after the outstanding work is complete. No deployment or Live. Older queue entries below are historical.

## PASS · 2026-12-17 ICT · #136 Lean and #137 CircleCI DONE

[Main Full 56](https://app.circleci.com/workflow/2973da37-4e8e-4eb4-8b43-531983ac7d57) at 1c229195, 7/7 jobs. Receipts in scratch/ci/receipts/136.json and 137.json. Verified Fast 306, Full 2021, ROUND 45, Vitest 201 and browser 16. Two-house isolated gateway 92/92. Preserve the recovery archive in .tmp/lean-136-1217/. Current active queue and original failures are on ACTIVE_RELAY_BOARD.md. Keep DXF export callable and outside automated test and closure scope. Prior instructions below are historical where superseded.

#131 remains open. Follow #138 for MUJI/HIP proportions and recheck both hands before RF05 closure. The original queue stays at 7/12 and 37/61. No production, visual, engineering or construction approval.

## #137 DONE · 2026-12-17 ICT · Supersedes older local test instructions

All automated verification runs on CircleCI only, including scoped checks and lint. No local test execution, including the old Full command. Run four Fast groups per push. Request four separate Full + ROUND groups once on main when required before closure. Import a successful CircleCI Full receipt for the tested source. See SCAFFOLD_CIRCLECI_REGRESSION_HANDOFF.md and the active relay board. The 66b8c0f3 receipt is historical. Keep #131 open until its engineering workflow and source gates pass. This status supersedes the earlier IN PROGRESS heading in the CircleCI guide.
Live is for explicit document and 2D correctness checks. Require visual inspection of 3D and prompt-driven room edits with before/after evidence. Defer Live A/B until the spec is stable and the visual evidence is recorded. No production or Cloud Build triggers in this change.

## PASS · Local regression #131 · 2026-12-17 02:40 ICT · GitHub #131–138 OPEN

อ่าน [บอร์ดกลางฉบับรวม](./ACTIVE_RELAY_BOARD.md) ก่อนบันทึกเก่าด้านล่าง ใช้ `D:/Linux_Work/SCAFFOLD_canvas_detail` บน `main` 66b8c0f3 และซิงก์เฉพาะ `codex/phase28-engineer-ready-cad` เว้นสาขาอื่นทั้งหมด ไม่ force-push
- Vitest 254, Chromium 16, Fast 306, Full 2586, ROUND 66/66 ผ่านในเครื่อง รวม 11 เคสเดิม ใบรับผลตรง ณ เวลารัน ยังไม่ push หรือพิสูจน์ CircleCI/Live ที่ SHA นี้
- ปิดเดิม 7/12 และ 37/61 เพิ่ม 3 ใบแยก #136 Lean → #137 CircleCI และ #138 กรอบบ้านยืดหยุ่น ทวน #131 ทุกสาขากับผังที่เปลี่ยนก่อน #132–135 เริ่ม #136 ด้วยการตรวจรายการเท่านั้น เก็บงานค้างเดิม ห้ามนับร่างแบ่งเทสต์หรือภาพทดสอบว่าผ่านแล้ว

## FAIL · RF05 #131 REOPENED · 2026-12-16 22:20 ICT · 7/12 · 37/61

GitHub #131 เปิดอีกครั้ง ผลเดิม ce97c35f ยืนยันเฉพาะการเทียบรายการเดิม ROUND ผ่าน 55/66 ยังมี 7 เคสที่เกี่ยวกับ #131 และอีก 4 เคสรูปด้านใน #133 เก็บผลเดิม 72cd3204 แยกจากผลแก้ไข หยุดก่อน Deploy จนกว่าจะตรวจผลแก้จริง

| ระดับ | หมวดและรหัส | ผลเดิม | ต้องตรวจหลังแก้ |
| --- | --- | --- | --- |
| Critical | RF05 #131 · BOQ | Solar installed และ A–G ขาด inverter ในรายการมีราคา | ตรวจกำลังที่ต้องใช้กับสินค้าจริงและราคา ห้ามเติมราคาแทน |
| Major | #130/#131 · ผัง | ทางเข้าส่วนซักล้าง ห้องนอน และรหัสช่องเปิดรถ | ตรวจเส้นทาง การเดินผ่านพื้นที่ส่วนตัวและช่องเปิดบนแบบจริง |
| Major | #131/#133 · AC และ E-201 | ตำแหน่งแอร์และแนวเส้นไฟ | ตรวจตำแหน่งและแนวชัดเจนตามต้นทาง |
| Major | #133 · รูปด้าน | รายการผนังด้านตะวันออกไม่ตรงสี่ทิศ | ทวนผิวที่มองเห็นและเอกสารส่งออก |

## PASS · RF05 #131 · C038–C046 · 2026-12-16 22:19 ICT · LOCAL_FULL_VERIFIED

- [x] ซอฟต์แวร์ร่าง RF05 ครบ 9/9 รวม 8/12 ใบและ 46/61 งานย่อย ต้นทาง main 72cd3204 ต่อจาก aeef0c6c ใบรับผล `scratch/ci/receipts/131.json` ตรงกับ `16eab9d0e79b9ba33dc51d24b69230e72096ef468d7bec74fae431ba28dbdaf3`
- Vitest 249, Chromium 16, Fast 306, Full 2557 PASS · ROUND 55/66 · 11 known failures · 0 new regressions. ตรวจแยกจากผลเดิม 487 scoped และ 21 CI controls เก็บ XML และลายเซ็นใน `scratch/rf05-1215/check-1216/full-c046/` ตรวจผล CircleCI สองสาขาที่ SHA ปิดงานก่อนสรุปผลออนไลน์
- คง 484 จุดท่อรอระดับ 974 คู่ทับในแปลน 148 รายการรอราคา งานภาพ 0/12 หลักฐานก่อสร้าง 13/40 งานเดิม 40/40 · PRELIMINARY / NOT FOR CONSTRUCTION
- ต่อ #132 RF06.01 C047 ตรวจ ID และแหล่งรูปทรงก่อนวัสดุ ใช้ `scratch/rf05-1215/check-1216/visual-qa-1216/study2/HANDOFF.md` และ `scratch/rf05-1215/check-1216/review-2101/plan-defaults.json` ตัวเลือกจุดไฟฟ้า 36/108 เป็นผลจำลองแยกจาก Run เดิม

## RF04 #130 · C032 IN PROGRESS · 2026-12-14 23:16 ICT

RF03 #129 ปิดแล้วที่ 16f3a3cf · CircleCI main 10/10 + codex 5/5 · ยืนยันจาก GitHub ตาม workflow จริง ดู src/docs/outputs/SCAFFOLD_RF03_01_08_20261214.md · 6/12 Tickets · 31/61 ใบงานย่อย · ประเด็น ROUND เดิม 11 เคสคงอยู่และแฮช two-floor-solar ผิดครั้งแรก ผ่านเมื่อทวน 2 ครั้ง เก็บให้ #133 ตรวจซ้ำ

CI แยกต่างหาก 0168b72f · Push ปกติผ่านงานแยกจากระบบจริง 5/5 ทั้งสองสาขา ไม่พบ CD หรือ On-Production ที่ SHA นี้ · ใช้ run_onprod_livetest หรือ deploy_production เฉพาะคำสั่งต่อรอบบน main · ห้ามเปิด Google Cloud Build, Scheduler หรือเปลี่ยนบริการจริงเอง

main ในเครื่องมี C032a 8214fb1e · Gap #5 แสดงเป้าเฉพาะภายในกับเพดานก่อนหักผนังในหน้าทวนร่าง MUJI 105 เทียบ 93.75 ตร.ม. และ HIP 192 เทียบ 170.50 ตร.ม. เมื่อเปิดระเบียงเต็มเหนือโรงรถ ไม่แก้เป้า ไม่ขยายกรอบ ไม่คิดราคา · CAT 8/8, ARC + SITE + CONFIG 280/280, Vitest CV + BriefChat + API 74/74, ตรวจ API แบบออฟไลน์ 12 ภาพและไม่เลือกภาพ, Chromium 2/2, Ruff, MyPy 3, ESLint, Prettier, TypeScript และ build ผ่าน หยุด PostgreSQL 55826 แล้ว

ถัดไปอ่าน RF04.01 ใน SCAFFOLD_RF00_RF08_EXECUTION_REVIEW_20261214.md และ SCAFFOLD_HOUSE_3D_V1_PLAN_HANDOFF.md ต่อที่ brief_materialization.py ตรวจ polygon จริงของห้อง ผนัง ที่จอด บันได ระเบียง คอร์ต ช่องโล่ง และ adjacency ก่อนเปิดใช้ตัวสร้างเฉพาะ SC · ห้ามตีความการเลือกภาพเป็นการยืนยันสร้างบ้าน · ยังไม่ปิด C032 หรือ #130 · เหลือ PILOT รวม mirror และ roundtrip ต้องทดสอบส่วนที่ถูกแก้อีกครั้งหลังสร้างผัง เก็บ diff เดิมสองไฟล์ไว้แยกต่างหาก

## RF02 · #128 · DONE 4/4 · 2026-12-14 20:45 ICT

ปิด C020–C023 บน main รวม 5/12 Tickets และ 23/61 ใบงานย่อย เหลือ 7 Tickets และ 38 ใบงานย่อย ถัดไป #129 RF03.01 (C024) ตกลงสัญญาข้อมูล SC ถึง Spec และตรวจรหัสกับรุ่นที่เซิร์ฟเวอร์ก่อนใช้ ห้ามส่งรหัสให้ LLM คง payload เดิมเมื่อข้าม

ตรวจที่ src/docs/outputs/SCAFFOLD_RF02_01_04_20261214.md และ /houses บน Canvas เดิม เลือกได้ 12 ภาพ จัดเก็บเฉพาะภาพแนวคิดในแท็บตามบัญชีกับโปรเจกต์ คง /catalog, Brief และ Night CAD เดิม ผลในเครื่อง CAT + LOCK 256/256, UI + BRIEF 108/108, Chromium 14/14, VISUAL 6/6 และ Gallery ต่อ API ในเครื่อง 6 มุมมอง ตรวจ CircleCI ตาม SHA ที่ส่งจริง ห้ามสั่งรันซ้ำหรือเปิด Google Cloud Build ฐานทดสอบ 55826 ปิดแล้ว

คงปัญหาเดิม 11 เคสที่ #130 / #131 / #133 งานซอฟต์แวร์และตัวอย่าง 40/40 เสร็จแล้ว ทะเบียนก่อสร้าง 13/40 ยังแยกต่างหาก ห้ามใช้แบบตัวอย่างยื่นอนุญาตหรือก่อสร้าง

## RF01 #127 · 4/8 · next RF01.05 · 2026-12-14 17:11 ICT

[x] RF01.01–04 · MVC, ST03, EL02, Brief and House Catalog V1 (12 JPEGs) on main. See src/docs/outputs/SCAFFOLD_RF01_01_04_20261214.md. [ ] RF01.05–08 still open. Keep legacy URLs, rights, formulas and history. H13 QA02 remains 3 vs 1. Construction 13/40. No deployment.


## RF00 #126 · DONE · 2026-12-14 17:09 ICT

RF00 #126 [x] DONE · verified baseline on 1a9f53b · pytest 1491/1504, Vitest 119/119, smoke 6/6, 22/22 negative controls. CAD 17/22 FAIL, H13 3 vs 1, construction 13/40. Cloud 98544c22 FAIL (L3 visual-tablet). See src/docs/outputs/SCAFFOLD_RF00_BASELINE_RECEIPT_20261214.md. Next #127 RF01.01–04 in 5 commits (15 / ST03 / EL02 / 3 / 16). Local PostgreSQL 55826 stopped. No deployment.


## 2026-12-14 13:50 ICT · แผน Refactor ทั้งระบบ · PLAN_READY · ถัดไป RF00

[รายงานรวมที่ Root](../../../SCAFFOLD_HOUSE_3D_V1_REPORT.md#refactor) · [ลำดับงานและเกณฑ์ Regression](../../../SCAFFOLD_HOUSE_3D_V1_REPORT.md#delivery)

- [x] ทวนไฟล์แนบ Pasted text(1).txt กับโค้ดจริงและรวมแผน RF00–RF08 แล้ว ทะเบียน MVC 48 รายการเป็นส่วนหนึ่งของแผน
- [ ] RF00 เก็บผลเดิมเทียบก่อนย้ายโค้ด รวมโครงการเก่า URL สิทธิ์ สูตร ราคา และไฟล์ จากนั้นแยก shell → เลือกภาพ → การ์ดกับ Prompt ไทย → ผัง → งานระบบ → 3D → Studio → ตรวจขยาย 12 แบบ คงทางพิมพ์และ /catalog เดิม
- รอบนี้ปรับเอกสารเท่านั้น ยังไม่เปิด UI หรือเรนเดอร์ใหม่ สถานะ READY_FOR_2D_PILOT เฉพาะข้อมูลสำหรับ RF04

[แผนและ Handoff 2D → Three.js / Lapin](./SCAFFOLD_HOUSE_3D_V1_PLAN_HANDOFF.md) · รับภาพ 12/12 · ดัชนี 1.0.1 ตรงกัน · เกินเต็มกรอบ 2 แบบ เกินเมื่อหักจอดเพิ่ม 5 แบบ อีก 5 แบบต้องวัดจากผัง

- [x] ตรวจภาพและแก้ดัชนี · pytest เฉพาะคลังบ้าน 7/7 · Ruff และ MyPy ผ่าน 2 ไฟล์ · รายการตรวจ MVC 48 ข้ออยู่ในแผน
- [ ] RF04 ทำผัง SC-1F-MUJI → SC-2F-HIP ใช้ 2D เดิมช่วยร่างภายใน เก็บที่มาของค่าประมาณ ยังไม่มีโมเดลใหม่หรือผลทดสอบ Cloud รอบนี้
- main ฐาน a7b931d · งาน MVC เดิมและคลังบ้านยังไม่ Commit/Push ห้ามดึงทับหรือ Stage รวม · ซอฟต์แวร์เดิม 40/40 · PRELIMINARY ใช้ดูและแก้ต่อ ห้ามยื่นขออนุญาตหรือก่อสร้าง

## 2026-12-14 13:20 ICT · หลักฐาน MVC ก่อนรับภาพ

งาน MVC อยู่ในเครื่องบน main ที่ฐาน a7b931d ยังไม่ Stage, Commit หรือ Push รวม 28 ไฟล์ (แก้ 12 ใหม่ 16) ต้องเก็บไฟล์ใหม่คู่กับไฟล์ที่แก้ ห้ามดึงงานทับ

แยก MVC ส่วนคำนวณ 9 สาขาและตัวเลือกหน้า Brief แล้ว · รับภาพแล้วตามบันทึกด้านบน [อ่านผลตรวจ 48 รายการและจุดแก้แยกตามสาขา](./SCAFFOLD_ARCHETYPE_MVC_AUDIT_20261214.md)

ฐานก่อนแก้ `a7b931d` · AST ตรง 20/20 เทียบผล 14/14 กรณี ผลทดสอบรวมหลังตรวจซ้ำ Backend 590 และ Frontend 48 ผ่าน ไม่รวมงานเรนเดอร์ CAD เต็มชุด ฐานข้อมูล และ Cloud งานเดิม 40/40 คงเดิม ห้ามใช้แบบตัวอย่างยื่นขออนุญาตหรือก่อสร้าง


**ปิดครบแล้ว 40/40 สำหรับงานซอฟต์แวร์และแบบตัวอย่าง · DONE** · 2026-12-14 12:17 ICT

ตรวจเลขข้อ 1–40 ครบและไม่ซ้ำตามทะเบียนเดิม 13 ข้อและบอร์ดซอฟต์แวร์ 27 ข้อ งานภาพ 7/7 นับแยก ชุดตัวอย่าง `4ea5c28` ผ่าน pytest 41 และ Vitest 108 ตามผลที่บันทึกไว้

ไม่มีงานค้างในชุดนี้ ห้ามเปิด 27 ข้อเดิมซ้ำจากยอด 13/40 ซึ่งใช้ติดตามหลักฐานก่อสร้างจริงเท่านั้น แบบตัวอย่างใช้ดูและแก้ต่อได้ ห้ามใช้ยื่นขออนุญาตก่อสร้างหรือใช้ก่อสร้าง บันทึกด้านล่างเป็นประวัติ

## 2026-12-14 12:15 ICT · ชุดตัวอย่างสำหรับดูและแก้ต่อ · ต่อจาก `f827d59`

หน้าเอกสาร → ดาวน์โหลดแบบตัวอย่าง (ZIP) รวมเฉพาะไฟล์พร้อมใช้ในรอบล่าสุด ผ่าน `packages/preview.zip` ปกและ README ระบุ **ห้ามใช้ยื่นขออนุญาตก่อสร้างหรือใช้ก่อสร้าง** คงก่อสร้าง 13/40 และล็อกชุดผู้รับเหมาตามเดิม

ตรวจในเครื่องผ่าน pytest 41 · Vitest 108 · Ruff · MyPy · ESLint · Prettier · tsc · ประกอบตัวอย่างจากผลเดิม QA-HARD13 รอบ `5fa587a6` เทียบ SHA-256 ตรงทั้ง 25 รายการ (PDF 13, Excel 10, IFC 1, ZIP CAD 1 มี DXF 6) ตรวจ Cloud Build และ Cloud Run แยกตาม SHA

## 2026-12-14 11:20 ICT · W4-01 #123 และ W2-02 ผ่านในเครื่อง · ซอฟต์แวร์ 27/27 · ภาพ 7/7 · ก่อสร้าง 13/40

- 32×2 · PDF/A-2b 40/40 รวม PDF ใน CAD · DXF 11 ไฟล์ 0 errors/fixes · Excel 1,903/1,903 สูตรมีค่า · Lapin 47.142/46.560 FPS · Playwright 13 ภาพ · GLB 85/141 meshes · RBAC 200/403/409 · Ruff/MyPy 7 ไฟล์ · T2Thai และ QA-HARD13 รุ่น 4 จาก Run เดิม · #36 ผ่านจาก 236/233 เฟรมที่จับคู่ GPU และ Renderer ได้ระหว่างการลากต่อเนื่อง 5 วินาทีต่อบ้าน
- #37 เจ้าของขอ ZIP ผ่าน ASGI ทั้งสอง Run ด้วยตัวตนทดสอบ · owner 200 ตรวจ CRC และ Run ตรง · engineer 403 package_forbidden · contractor 409 contractor_pack_locked จนลงนามครบ · Playwright ใช้ข้อมูล ASGI ที่บันทึกไว้และฟอนต์สำรอง · คงคำเตือน Z ที่ขาด 59/136 จุด ไม่สร้างค่าแทน
- ฐานก่อน commit `b0b78a5` · สร้างเต็มด้วยโมดูล `dfa90bd` และสร้างใหม่เฉพาะ PUMP-CALC กับ FLR-PLAN-DXF ที่ `fae56e5` · 1,349 แฮชตรงกันถึงก่อนเขียนเอกสาร แต่ HEAD เปลี่ยน · รายงาน `src/docs/outputs/PHASE28I_W4_01_WALKTHROUGH_20261214.md` · หลักฐาน `scratch/p28-draft-rates-1213/issue123/receipt.json`
- ตรวจ GitHub #123 และ Cloud Build แยกตาม SHA หลัง push · `51b32d9` ล้มเหลวที่ L3 สองกรณีทั้งที่ L1 6/6 และ L2 52/52 ผ่าน · `b0b78a5` ยังทำงานตอนตรวจ · RAG golden ผ่านที่ `fae56e5` เท่านั้นในรอบที่ตรวจ · งานก่อสร้างยังรอข้อมูลและการลงนาม 27 ข้อ ห้ามเปิดชุดผู้รับเหมา

## 2026-12-14 04:18 ICT · W3-03 #122 · ผ่านในเครื่อง · Software-Ready 25/27 · ก่อสร้าง 13/40

- NEW-44 ผ่านเฉพาะซอฟต์แวร์ · ภาพ S-08 และ S-16 ใน C4 และ DXF มาจาก civil_v2 ชุดเดียวกับ BBS · Run ใหม่ใช้โซนไม่เกิน pitch ที่คำนวณ นับรอยต่อครั้งเดียว และนับเหล็กพื้นแขวนสองหน้า · civil.reinforcement_details ผูกเหล็กพิเศษและงอปลายกับรหัส/ช่วง/ขนาด/แหล่งอ้างอิง พร้อมตรวจความสอดคล้องกับ BBS · ขาดข้อมูลในสอง Run เดิมจึงแสดง L/4 และ L/3 เป็นตำแหน่งอ้างอิง คงปลอกจำนวนเดิม เตือนชั้นเหล็กและการงอที่ไม่ระบุ ห้ามนำไปตัดเหล็กหรือใช้ก่อสร้าง
- pytest 47 ผ่าน (รวมกรณีระยะตัด L/4 และ L/3 ระยะงอ X/Y และข้อมูลผิด) · Ruff/MyPy 9 ไฟล์ · ตรวจ C4 จริง 8+20 หน้า PDF/A-2b 2/2 และ 24 ผัง DXF รวม 71 ชิ้น ezdxf 0 errors/fixes · ตรวจ hash ภาพเวกเตอร์สอง Run เดิมซ้ำตรงกัน · หลักฐาน `scratch/p28-draft-rates-1213/issue122/`
- ฐาน `d5fa418` · Cloud d5fa418 ยังตรวจ live-27 แยกจาก RAG golden ที่ล้มเหลว · พบการแก้ไฟล์อื่นระหว่าง rc3 ถึง rc5 จึงตรวจซ้ำรอบ rc6 ผ่าน โดย hash ทั้ง 1,348 รายการคงเดิม ไม่รวมไฟล์ของผู้แก้คนอื่นใน commit · ตรวจผล push และ CI ของ commit นี้แยกกัน
- ถัดไป W4-01 (#123) · ใช้สอง Run เดิมเท่านั้น · อัปเดตทุก 40 นาที · ห้ามนับเป็นการลงนามก่อสร้าง

## 2026-12-14 04:00 ICT · W3-02 #121 · ผ่านในเครื่อง · Software-Ready 25/27 · ก่อสร้าง 13/40

- Canvas ใช้ API scene.json ตาม Project/Run เดิม แยกหลังคาและช่องเปิด ตัด X และกรองจุดเลือก ผนัง 4 โหมด แยกชั้นไฟฟ้า ท่อ XYZ และแปลน XY พร้อมจำนวน Z ที่ขาด มีพิมพ์เขียวซ้อนผังและ GLB เต็มแบบ · #08 ผ่าน #36 รอ Lapin FPS จริง
- ASGI อ่าน DB เดิม 2 Run จำลองตัวตนเฉพาะการทดสอบ 200/404/422/404 · pytest 3, Ruff/MyPy 2 ไฟล์ · TypeScript/ESLint/Vitest 220 ผ่าน · Playwright v3 ใช้ผล API ในเครื่อง ตรวจ 13 ภาพรวมมือถือและ GLB 85/141 meshes · Google Fonts โหลดไม่ได้ ใช้ฟอนต์สำรอง · หลักฐาน `scratch/p28-draft-rates-1213/issue121/`
- ฐาน `e8e121d` · Cloud Build e8e121d ผ่าน verify-main-fast และ L1/L3 รอผล L2 เมื่อ 03.58 น. · ตรวจผล push และ CI ของ commit นี้แยกกัน
- ถัดไป W3-03 (#122) → W4-01 (#123) · ใช้สอง Run เดิมเท่านั้น · อัปเดตทุก 40 นาที · ห้ามนับเป็นการลงนามก่อสร้าง

## 2026-12-14 02:43 ICT · W3-01 #120 · ผ่านในเครื่อง · Software-Ready 24/27 · ก่อสร้าง 13/40

- A-12/3–5 เพิ่มฐานราก สุขาภิบาล และไฟฟ้า 3 มุม แสดงเฉพาะ XYZ ที่มีหลักฐาน แยกท่อ XY 15/38 แนว ขาด Z 59/136 จุด และอุปกรณ์ขาดความสูง 5/15 ชิ้น กู้จุดตั้งต้น STACK-OUT-01 ของ T2Thai จากแหล่งเดิมที่ตรง hash และชั้น ไม่มีการเขียน DB · #05 ผ่าน #08 รอ Web
- pytest a2 60 ผ่าน 0 ข้าม · Ruff/MyPy 5 ไฟล์ · T2Thai + QA-HARD13 rev4 ตรวจภาพ 4+5 หน้า PNG ตรงซ้ำครบ · veraPDF 2b 2/2 · 1,341 รายการคงเดิม · หลักฐาน `scratch/p28-draft-rates-1213/issue120/`
- ฐาน `4f09ed2` · Cloud Build 4f09ed2 ยังตรวจ live-27 ตอน 02.43 น. · ตรวจผล push และ CI ของ commit นี้แยกกัน
- ถัดไป W3-02 (#121) → W3-03 (#122) → W4-01 (#123) · ใช้สอง Run เดิมเท่านั้น · อัปเดตทุก 40 นาที · ห้ามนับเป็นการลงนามก่อสร้าง

## 2026-12-14 02:25:56 ICT · W2-01 #119 · PASS เฉพาะซอฟต์แวร์ในเครื่อง
- ฐาน main 92a48b2 · แก้ 21 ไฟล์ diff 6c0aed130234 · scratch/p28-draft-rates-1213/issue119/final/receipt.json · คง QA-HARD13 rev4 5fa587a6-8454-4c0c-ba60-e9751ab42889 ตรวจ SHA 32 ไฟล์ ไม่มี Run ใหม่
- Brief เลือกภูมิภาค ทรงหลังคา ตู้ไฟ โซลาร์ จุดชาร์จ และแอร์ได้ แก้การยกเลิกโซลาร์ให้ตรงวัสดุหลังคา คิวตรวจ 12 ค่าเฉพาะโครงการ รุ่นแบบ และรอบเดียวกัน คงล็อกเอกสารก่อสร้าง
- บัญชีวัสดุ → ราคาอ้างอิง 6 ภาค แยก 44 รหัสและปั๊มเดิมอีก 1 รหัสจากยอดอนุมัติ · อ่าน Neon 4,462 รหัส + 68 รหัส พบช่องยี่ห้อต่าง 61 รายการ ไม่เขียนฐานจริง · catalog-verified.json ตรวจ Excel 168 ช่อง ยังจับคู่ราคาไม่ได้ 26 แถว
- b4 pytest 177, Ruff, MyPy 359 ไฟล์ · f4 Vitest 216 กรณี, TypeScript, ESLint · ui3 Chromium จำลองสิทธิ์และฐานข้อมูล ตรวจ 270 ค่าและโหลดคำตอบซ้ำ · ทดสอบท้องถิ่นจบแล้ว
- ปิด #09/#10 ระดับโปรแกรม 23/27 · #36 บางส่วน · #05/08/37 เปิด · ก่อสร้าง 13/40 · ต่อ W3-01 #120 · ตรวจสถานะ push และ CI ตาม commit ที่มี Closes #119 แยกจากงาน CI 92a48b2 ซึ่งพบ 7 จุดในแบบทดสอบก่อนปล่อยระบบ

## 2026-12-14 00:32 ICT · W1-07 #118 ผ่านระดับซอฟต์แวร์ในเครื่อง · ถัดไป W2-01 #119

- ทำต่อใน `D:/Linux_Work/SCAFFOLD_canvas_detail` บน `main` เท่านั้น ใช้โครงการเดิม ห้ามสร้าง branch, worktree หรือ QA-HARD13 ซ้ำ ตรวจสถานะ remote แยกจากผลในเครื่อง ค้น commit ด้วย `git log -1 --grep="Closes #118"`
- ฐาน `642d4d0` · โครงการ `69c93915-ef88-4187-872e-01cf1423b5a1` · รอบ `5fa587a6-8454-4c0c-ba60-e9751ab42889` · ดำเนินการต่อจากชุดเดิม แก้ E3, ตรวจ BOQ-ARCH/ELEC, ออก SLD และอัปเดต A-00 · DB กับไฟล์และทะเบียนตรงกัน 32/32 · หลักฐาน `scratch/p28-draft-rates-1213/issueHard13/revision4/qa118-receipt.json`
- ผ่าน pytest 200 ข้อไม่ซ้ำ (117 + 83), Ruff และ MyPy 359 ไฟล์ · PDF/A-2b 19/19 ไฟล์ รวม 59 หน้า · DXF 6 ไฟล์ errors 0 และ fixes 0 · Excel 10 เล่มมีแคชสูตร 1,243/1,243 ช่อง
- ฐานราคา PRELIMINARY 45 รายการ × 6 ภาค · ตรวจยอดรายบรรทัด 14 × 6 × 2 = 168 ค่า · ภาคเหนือ วัสดุ 1.02 และแรง 0.88 · LP-1 3P · โซลาร์ผิดพิกัด 0.00 บาท ยังไม่ใส่ราคาแผง 24 ชุดและอินเวอร์เตอร์ 1 เครื่อง
- **FAIL ระดับส่งก่อสร้าง คง 13/40** · ฐาน 16 จุดใช้ค่าดินสมมติ · 41 แนวท่อขาด Z รวม 136 ค่า · 3D NOT_VERIFIED · โซลาร์ 56.1 > 52.0 ตร.ม. · รอตรวจข้อมูลต้นทางและลงนาม ห้ามเติมศูนย์หรือใช้ราคาประมาณเป็นราคาที่อนุมัติ

## 2026-12-13 23:23 ICT · W1-05 DONE · #117 · ถัดไป W1-07 #118

- fix(layout): coordinate enclosed storeys, stair supports, vehicle bays and wet stacks (W1-05) · Closes #117 · scoped pytest 51 passed (26.61s), Ruff 0, MyPy 0 (359 files). QA-HARD13 existing project, rollback preview: A-00, FLR-PLAN-PDF F1/F2, A6, A7, C4 inspected. 15 rooms, R1 uncovered 0 m2 excluding parking, D03 to Dining, 16 footings, 38 routes outside LP-1, 3 schematic risers, 3D NOT_VERIFIED. T3/T4/T6 5 to 50.2 mm.
- Git บน main จากฐาน 02e8e26 ค้น commit ด้วย `git log -1 --grep="Closes #117"` ผลซอฟต์แวร์ 21/27 ข้อ ข้อพบใหม่ 6/7 ยังไม่อนุมัติก่อสร้าง
- ยืนยันด้วยการสร้างเอกสารใน transaction ที่ rollback แล้ว ดู PHASE28I_T2_HANDOFF_20261213.md ก่อนสร้าง revision4 ถาวรสำหรับ #118 ห้ามสร้างโครงการใหม่

## 2026-12-13 22:18 ICT · W1-02A DONE · [GitHub #116](https://github.com/Pruek-Sang/scaffold/issues/116)

- Commit on main from `b992c45` — `feat(boq): wire Thai preliminary price book, regional soil and LP-1 profiles (W1-02A)` (`Closes #116`). Resolve with `git log -1 --oneline --grep="^Closes #116$"`.
- W1-02A scoped pytest 318 passed (78.16s), Ruff 0, MyPy 0 (360 files). แก้เงื่อนไขตรวจชนิด request ID ของ MCP หนึ่งบรรทัดให้ MyPy ตรวจทั้งแอปได้ ยังคงรับเฉพาะ str หรือ int และปฏิเสธ bool
- PostgreSQL 16 ชั่วคราว นำเข้าซ้ำ 2 รอบยังมีบัญชีร่าง 1 เล่ม 45 รายการ ทดสอบราคาเพี้ยนแล้วระบบบล็อก ยืนยันแยกจากบัญชีใช้งานจริง ไม่ได้เขียนฐาน production
- `seed_catalog_price_v2.py` ผูก 44 รายการ Q2/2569 + 6 ตัวคูณรายภาคและปั๊ม 400W เสริม รันใหม่หลัง seed โดยไม่ระบุบัญชีใช้กลาง/กทม. และเลือก LP-1 จากเฟสที่คำนวณได้ กำหนดภาคและตู้เองได้ คงค่าดินโครงการหากมี
- `preliminary_estimate` ใช้เฉพาะงานรอราคาที่ตรวจที่มาได้ แก้วัสดุและค่าแรงในชีต ราคากลาง 6 ภาค ได้ ยอด ปร.4/ปร.5 คงเดิม อุปกรณ์และงานขาดหลักฐานยังรอยืนยัน
- ข้อมูลเสริมนอก 44 รายการ [WP-405R2 400W](https://www.mitsubishi-kyw.co.th/sites/default/files/imported/2026-09/Catalog-HP-2026.pdf#page=6) [ราคาวัสดุ 14,006.30 บาทก่อน VAT](https://intersupply1992.co.th/plumbing/pump/mitsubishi-m151-2169) สมมติค่าแรง 1,500 บาทตาม 250W ต้องตรวจ H-Q และ [ขนาดตู้ QO3-100EZ24G/SN](https://www.qualitech.co.th/wp-content/uploads/2023/09/retailer-price-list-schneider-2023_cp.pdf#page=37) ไม่ยืนยันเลขช่องโรงงานหรือพิกัดเมน
- SW 18/27 ปิดบางส่วน 2 รอทำ 7 · Construction sign-off 13/40 FAIL ต้องมีผลเจาะดิน หลักฐานอุปกรณ์ และวิศวกรลงนาม
- ถัดไป W1-05 [#117](https://github.com/Pruek-Sang/scaffold/issues/117) NEW-41/42 ผัง หลังคา D03 ฐานราก ป้าย F3/F4 ท่อหน้าตู้ และระยะเสาใกล้ทางเข้าบันได แล้วจึง W1-07 #118 ตรวจ QA-HARD13 rev4

## 2026-12-13 21:40:00 ICT · Canvas Detail · main · ปิดชุดง่ายครบ 5 Tickets (`W1-06`, `W1-02B`, `W1-03` safe, `W1-04`, `W2-02` partial) — คง Critical ไว้รอบถัดไป

**FAIL — ยังไม่ผ่านเกณฑ์ส่งก่อสร้าง (ฐาน 40 ข้อก่อสร้างคง 13/40 · แยกความคืบหน้าระดับซอฟต์แวร์ชัดเจนตามตาราง Dual-Level ด้านล่าง)**

### สรุปงานที่ปิดและยืนยันผลแล้วในรอบนี้ (Non-Critical / Easy Pass)

1. **`W1-06` (DONE — Commit `f288143`, ปิด `NEW-43`, `NEW-45`, `NEW-46`, `NEW-47`):**
   - `floor_plan_pdf_generator.py`: ล็อกขอบเส้นตัด `Section A/B` ให้อยู่ในกรอบแปลนของชั้นนั้น (แก้ลูกศรชั้น 2 ล้นทับการ์ด `D02` ในแผงขวา), precompute กรอบมิติห้อง + ปรับการจัดวางชื่อห้องแคบ (`Hallway Floor 2`, `Utility Room`, `Bathroom 1/2/3`) ให้หลบวงสวิงประตูและเลขมิติ
   - `sld_generator.py`: แยกป้ายเบรกเกอร์ย่อยเป็น 2 บรรทัดขนาดเต็ม `10.2pt` (`C-01 6A` / `RCBO 30mA`) ไม่ชนเส้นวงจรถัดไปและไม่ล้นกรอบขวา
   - `pipe_layout_generator.py`: เพิ่มรอบจัดวางป้ายหลบแนวท่อ (pipe-clear first pass) + ขยายช่องว่างป้าย ทำให้ป้าย `Bathroom 1` และ `Main Stack F1` เรียงออกพื้นที่ว่างรอบนอกไม่ทับท่อ/ไม่ซ้อนกัน *(ตำแหน่งโหนด `Main Stack F1` คงตามต้นทาง ไม่ปลอมพิกัด)*
   - `elevation_generator.py`: เพิ่มเส้นกริดเสา + ฟองกริด `A–E` / `G1–G4` และค่าระดับสันหลังคา `RIDGE +X.XXX m` โดยคง `A6/A7` English CAD↔PDF parity gap phrases ไว้ครบ
   - **หลักฐานตรวจ:** `275 passed` (94 unit PDF + 152 SLD/Pipe service + 25 veraPDF PDF/A-2b + 4 new regression tests `test_w1_06_pdf_layout_polish.py`), `verify_elevation_pdf_against_cad` บน `QA-HARD13` rev3 `A2.pdf` ผ่าน **`68/68` (`0` failed)**, Ruff 0, MyPy 0, และตรวจภาพ PNG จริงก่อน–หลังครบทั้ง 5 แผ่น
2. **`W1-02B` (DONE — Commit `83a7c5b`, ข้อ #19/#20/#31):**
   - `orchestrator.py`: คงสูตรคำนวณโหลดไฟฟ้าเผื่อความปลอดภัยที่ `EER = 10` (`calculation_policy = "conservative_electrical_sizing"`) เพื่อไม่ลดขนาดสาย/เบรกเกอร์อย่างไม่ปลอดภัย และปรับข้อความเตือนภาษาไทยให้แยกชัดเจนระหว่าง "คำนวณโหลดเผื่อความปลอดภัยที่ EER 10" vs "เกณฑ์เลือกรุ่นประหยัดไฟ ≥ 11"
   - `SCAFFOLD_THAI_REGIONAL_DEFAULTS_AND_MIDRANGE_PRICES_2026.md`: ปรับหน่วย `ELEC-LED-12W` จาก `ชุด` → `ดวง (ea)` ให้ตรงกับ `thai-preliminary-2026-q2.json` ครบ **44/44 รหัส** โดยไม่กระทบ `_REGIONAL_HASH` ของรอบที่ล็อกไว้แล้ว
   - **หลักฐานตรวจ:** `149 passed` (`test_phase28i_ac_conditioning_policy.py`, `test_phase28i_estimate_review.py`, `test_phase28i_catalog_units.py`, `test_phase28i_supply_consistency.py`), Ruff 0, MyPy 0
3. **`W1-03` (PARTIAL_SW_DONE — Commit `622f4b8`, ข้อ #24/#25 ส่วนที่ไม่กระทบ Critical Solver):**
   - `stair_access.py`: เพิ่ม `audit_stair_approach_column_clearance(..., min_clearance_mm=50.0)` ตรวจจับระยะขอบทางเข้าบันไดชิดเสา `< 50 มม.` (เช่น T3 `C-C3` และ T4/T6 `C-A2` ที่ `5.0 มม.`) และเพิ่มตัวเลือก `columns=()` ให้ `derive_stair_access_openings` ขยับช่องทางเข้าหลบเสาอัตโนมัติเมื่อขอบชานพักมีระยะเหลือ *(การย้ายเสาโครงสร้าง/ขยายปล่องบันไดจริงใน T3/T4/T6 แยกไว้คู่ Critical `W1-05`)*
   - `design_runs.py` & `owner_summary_generator.py`: เพิ่ม `build_brief_wall_thickness_basis` และ `ceiling_target_shortfall_m` แจ้งเตือนตรงไปตรงมาทั้งใน JSON และ `OWNER-SUMMARY` เมื่อ Brief ขอผนัง 2 ความหนา (`200/100 มม.`) แต่โมเดลใช้ความหนาเดียว `150 มม.` หรือเมื่อฝ้าโรงจอดรถต่ำกว่าเป้า (`2.60 vs 3.00 ม.` ขาด `0.40 ม.`)
   - **หลักฐานตรวจ:** `104 passed` (scoped W1-03 suite + `test_w1_03_stair_clearance_and_brief_notices.py`), Ruff 0, MyPy 0
4. **`W1-04` (DONE — CAD 9-Sheet Triage & Dual-Level Ledger, ข้อ #23/#27/#34/#35):**
   - ตรวจ `proofs/drawing_sheet_scorecards.json` จาก ZIP จริงทั้ง `QA-HARD13` rev3 (3/12 ผ่าน, 9 แผ่นตก) และ `T2Thai` (1/10 ผ่าน, 9 แผ่นตก):

| แผ่น CAD ที่ตก | `QA-HARD13` rev3 | `T2Thai` | ประเภทสาเหตุ (Triage) | แนวทางรับผิดชอบ |
|---|---|---|---|---|
| `E-SLD` | `needs_data` (ขาด 6 ค่าตู้ 3P + `panel_layout`) | `needs_data` (ขาด `panel_layout`) | **SW Prelim Input Gap + PE Spec** | `W1-02A` ผูก LP-1 A/B/3P + PE รับรองรุ่นจริง |
| `RCP-F1` | `needs_data` (`RCP_NOTE` โคม/ฝ้า) | *(ผ่าน)* | **Site/Spec Evidence Gap** | ข้อ #19 ยืนยันรุ่นโคม/ฝ้าจริง |
| `SITE-PLAN` | *(ผ่าน)* | `preliminary` (`unresolved_entity_source_status`) | **Site Survey Gap** | ข้อ #23 รอโฉนด/หมุดรังวัดจริง |
| `SECTION-A-A` | `SECTION_OPENING_ASSEMBLY_GAP`, `SECTION_ROOF_SOURCE_GAP` | เหมือนกัน | **Site/PE Evidence Gap** | ข้อ #21/#24 รอแบบขยายวงกบ + โครงหลังคา PE |
| `SECTION-B-B` | เพิ่ม `SECTION_STAIR_COORDINATION_GAP` | เหมือน A-A | **Site/PE Evidence Gap** | ข้อ #21/#24/#25 รอท้องบันได/ราว + โครงหลังคา PE |
| `ELEV-SOUTH/NORTH/WEST/EAST` (4 แผ่น) | `ELEVATION_ROOF_SOURCE_GAP` (+ `ELEVATION_DETAIL_GAP` 3 ด้าน) | `ELEVATION_ROOF_SOURCE_GAP` ทั้ง 4 ด้าน | **Site/PE Evidence Gap** | ข้อ #21/#24 รอวงกบ/หลังคา PE |
| `ROOF-PLAN` | `ROOF_DRAINAGE_NEEDS_DATA`, `ROOF_STRUCTURE_NEEDS_DATA` | เหมือนกัน | **Site/PE Evidence Gap** | ข้อ #21 รอรางน้ำ/ท่อลง + โครงถัก PE |

   - **สรุป `W1-04`:** DXF ทั้ง 6 ไฟล์มี **`0` AutoCAD audit errors / `0` fixes / หน่วย mm (4)** · แผ่นที่ตกทั้ง 9 แผ่นในทั้งสองโครงการเป็น **Honest `NEEDS_EVIDENCE` Gates** (ห้ามลดเกณฑ์) ไม่ใช่ไฟล์ DXF เสียหาย · คงการแยก **Software-Ready** ออกจาก **Construction Sign-Off (13/40)** อย่างเคร่งครัด
5. **`W2-02` (PARTIAL_LOCAL_BENCHMARK — ข้อ #36 Lapin `0.1.3015`):**
   - **รุ่นที่ติดตั้งจริงบนเครื่อง:** `C:\Users\Welcome\AppData\Local\Lapin\lapin-desktop.exe` = **`0.1.3015`** (`lapin-host.exe` = `0.1.3015+269397355865690abdcc09fdbc23f19901ba4117`) — ปิดความคลาดเคลื่อนรุ่นเก่า `0.1.2557`
   - **จำนวนโหนด IFC & เวลาสร้างโมเดลจริง (เกณฑ์ `≤ 500 nodes`, `≤ 5.0 s`):**
     - `T2Thai`: **`141` product nodes** (`<= 500` **PASS**, 304.1 KB, 5,046 IFC lines), compile + IFC write = **`0.060 s`** (`0.053s + 0.007s` << `5.0 s` **PASS**)
     - `QA-HARD13` rev3: **`253` product nodes** (`<= 500` **PASS**, 562.4 KB, 9,427 IFC lines), compile + IFC write = **`0.113 s`** (`0.099s + 0.014s` << `5.0 s` **PASS**)
   - **ส่วนที่ยังไม่เมคผล (`PENDING_MANUAL_GUI_FPS_OBSERVATION`):** อัตราเฟรมหมุนกล้องจริงบน GPU (`≥ 30 FPS`) ต้องเปิดวัดด้วยตาในหน้าต่าง GUI ของ Lapin Desktop `0.1.3015`

---

## 2026-12-13 20:55:00 ICT · Canvas Detail · main · ปิด W1-01 โซลาร์ 140,700 บาท + บันทึกปัญหาใหม่ NEW-41..47 + บอร์ดกลาง SSOT

**FAIL — ยังไม่ผ่านส่งก่อสร้าง (ฐาน 40 ข้อปิดเดิม 13/40 คงเดิม · เพิ่มรายการตรวจพบด้วยตาจริงจาก 2D/Docs/3D ใหม่ 7 ข้อ `NEW-41`..`NEW-47`)** · **PASS — ปิดงานโค้ด `W1-01` กันราคาโซลาร์ผิดพิกัด 140,700 บาท**

- **บอร์ดกลางรับช่วงสำหรับทุก Agent:** [`ACTIVE_RELAY_BOARD.json`](./ACTIVE_RELAY_BOARD.json) · [`ACTIVE_RELAY_BOARD.md`](./ACTIVE_RELAY_BOARD.md) บนสาขา **`main`**
- **`W1-01` (ปิดระดับซอฟต์แวร์แล้ว — ข้อ 29/30/31/32):** แก้ `orchestrator.py`, `design_runs.py`, `thai_boq_forms.py`, `test_phase28h_solar_boq_contract.py` — `pytest` 239/239 PASS, `ruff` PASS, `mypy` PASS (0 errors), และ Live Replay บน `QA-HARD13` rev3 พิสูจน์ว่า `ELEC-SOLAR-PV-MODULE` (16×575W) และ `ELEC-SOLAR-INVERTER-ON-GRID` (8.315kW) ถูกดัก mismatch เทียบฐาน 550W/5kW และย้ายเป็น `UNPRICED` (ยอดผิด 140,700 บาท → `0.00 บาท` · คงการรอออก `QA-HARD13` rev4 ใน `W1-07`)
- **ปัญหาใหม่ 7 ข้อที่ตรวจเจอด้วยตาจริงจากไฟล์ PDF/3D ของ `QA-HARD13` rev3 (แยกจาก 40 ข้อเดิมตามกฎ anti-inflation):**
  - **NEW-41 (CRITICAL · `W1-05`):** ผังชั้น 1 แยกปีกมีช่องว่างกลางบ้าน + หลังคา `R1` คลุมเฉพาะชั้น 2 ทำให้ Kitchen/Utility/โถงหน้าบ้าน/Bathroom 1 ด้านล่างเปิดฝาโล่งรับฝน (`A-00`, `A6`, `A7`) และประตู `D03` ห้องน้ำชั้น 1 เปิดตรงสู่โรงจอดรถ (`FLR-PLAN-PDF` p1)
  - **NEW-42 (CRITICAL · `W1-05`):** ผังฐานราก `C4` หน้า 1 วางเพียง 10 ฐาน (`F1–F10`) ขาดเสา/ฐานรากตลอดแถวกริด 1 (ใต้ครัว/ซักล้าง) และแถวกริด 4 (ใต้บันได/ห้องนอน 3) + ป้าย `F3/F4` ซ้อนทับกัน
  - **NEW-43 (MAJOR · `W1-06`):** `FLR-PLAN-PDF` ชั้น 2 ลูกศรตัด `Section A` ล้นทะลุกรอบขวาไปทับกรอบ `D02 (2)` · ป้าย `Hallway Floor 2` ทับ `5300/2200 mm` · ชั้น 1 `Utility Room` ทับวงสวิง `D02` และ `2000 mm`
  - **NEW-44 (MAJOR · `W3-03`):** `C4` ขาดแบบขยายคานตามยาว (Longitudinal Elevation + ระยะตัดเหล็กพิเศษ + โซนปลอก), 3 หน้าตัด (`หัว/กลาง/ปลาย`), และหน้าตัดพื้น ค.ส.ล. ตามมาตรฐานกรมโยธาฯ (`S-08`/`S-16`)
  - **NEW-45 (MAJOR · `W1-06`):** `PIPE-LAYOUT` หน้า 1 ป้ายสุขภัณฑ์/ท่อใน Bathroom 1 ซ้อนทับกัน และ `Main Stack F1` วางลอยอยู่นอกขอบผนังห้องน้ำ/ครัว
  - **NEW-46 (MAJOR · `W1-06`):** `SLD` หน้า 1 ข้อความ `C-01..C-06 RCBO 30mA` ยาวชนเส้นวงจรถัดไป/ล้นกรอบขวา และยังขาดโปรไฟล์อ้างอิงเมนเบรกเกอร์ 3 เฟส
  - **NEW-47 (MINOR · `W1-06`):** `A6/A7` พิมพ์รหัส internal gap ภาษาอังกฤษพิมพ์ใหญ่ซ้ำกับหมายเหตุไทย · `A2` ยังขาดฟองกริดเสา `A–E`

## 2026-12-13 20:13:22 ICT · Canvas Detail · main · ตรวจรับ QA-HARD13 รุ่น 3 และบัญชี 40 ข้อ

**FAIL — ไม่ผ่านตรวจรับและจัดซื้อ** สถานะ 13/40 ค้าง 27 ข้อ ไม่เพิ่มจำนวนเพราะทดสอบกรณีจำลอง ข้อมูลล่าสุดแทนที่รอบเก่าในรายงานนี้

- ใช้เฉพาะ D:/Linux_Work/SCAFFOLD_canvas_detail บน main ในเครื่อง ซอร์ส 8c749bc รวมประวัติ Canvas ถึง 03a2f50, f2cdd71, 8454e3d, d40fbf0 และ d1e880f แล้ว ตรวจพบ 99/99 commit ใน HEAD reflog ก่อนบันทึกรายงานและ 29/29 พาธจากทะเบียนเดิมอยู่ใน main ไม่มีไฟล์ชนระหว่างรวม Canvas กับ origin/main ที่ 111d6cb ไม่ push
- ใช้ QA-HARD13 โครงการเดิม 69c93915-ef88-4187-872e-01cf1423b5a1 สเปก c97844a0-0639-4f88-844b-e2d438610caa รอบ e8c10ed3-c0b1-494c-8285-f961c8e01c16 เท่านั้น ตัวเลขรอบ e8c5707e เป็นประวัติ ตรวจหลักฐาน scratch/p28-draft-rates-1213/issueHard13/revision3/verified.json และไฟล์ brief-input.txt ในโฟลเดอร์เดียวกันก่อนทำต่อ ห้ามเปิดโครงการใหม่เพื่อแก้ซ้ำ
- แก้การส่งต่อ HALL-02 ขนาด 5.3 ม. ด้วยกลไกเก็บข้อมูลเดิมของ SpecService รวมกรณีทวน Brief และเปลี่ยนค่าโซลาร์ เฮดปั๊มหรือมุมเหนือ คงการตรวจผังหากแก้ขนาดจริง ชุดทดสอบล่าสุดฝั่งหลังบ้านและการทวน Phase 1–4 รวม 350 ผ่าน หน้าเว็บรอบนี้ 208 ผ่าน ตรวจส่งออก 32 ไฟล์และเอกสารเจ้าของ 17 รายการตาม manifest
- งานเร่งด่วนในข้อ 29 และ 32 ราคาตัวอย่างแผง 550 W และอินเวอร์เตอร์ 5 kW ถูกนำไปรวมกับงาน 575 W และ 8.315 kW ไม่ถูกต้อง 140,700 บาท ห้ามใช้งานยอด 897,106.53 บาท ต้องกันรายการไม่ตรงสเปกและออกเอกสารใหม่ ตรวจครบทุกข้อใน src/docs/outputs/PHASE28I_ISSUE_REGISTER_20261212.md

### ขอบเขตและหลักฐานตรวจรอบล่าสุด

ตรวจโปรแกรม Canvas Detail ด้วย Brief ภาษาไทยผ่าน API ในฐานทดสอบภายในเครื่องและบัญชีบทบาทเจ้าของโครงการ ตรวจข้อมูลที่บันทึก การคำนวณ 9 หมวด แบบ CAD ไฟล์ IFC ราคาและเอกสารดาวน์โหลด ไม่มีการแก้ระบบจริงหรือการอนุมัติทางวิศวกรรม ใช้เกณฑ์ตามโครงการและข้อกำหนดการส่งมอบในซอร์ส การเปิดไฟล์และการตรวจทางซอฟต์แวร์ไม่รับรองมาตรฐานก่อสร้าง

- บ้านสองชั้น 4 ห้องนอน 3 ห้องน้ำ 6 คน 2 คัน ไฟ 3 เฟส แปลง 20 × 24 ม. เท่ากับ 120 ตร.ว. หน้าบ้านตะวันออก กำหนดเหนือ 0° ทดสอบภาคเหนือ งบสมมติ 6.8 ล้านบาท
- ตัวอ่านรับชั่วโมงเปิดแอร์ แสงแดด กำลังต่อแผง พื้นที่ติดตั้งและประสิทธิผลระบบจากภาษาไทย ตัวเลือกแชตเดิมเพิ่มกรณีไม่มีโหลดโซลาร์กับหลังคาโรงรถแบน ทดสอบการปฏิเสธพารามิเตอร์โซลาร์ผิดรูปแบบตัวเลขและค่าศูนย์ที่ใช้ไม่ได้ ส่งซ้ำข้อความเดิมหลังแก้แล้ว HTTP 201 จากเดิม 422
- ภาระแอร์ 5 × 0.9 × 7 = 31.5 kWh/วัน เป้าหมาย 31.5 ÷ (4.2 × 0.82) = 9.1463 kW ปัดขึ้นเป็น 16 แผงที่ 575 W รวมกำลังป้าย 9.20 kWp อ้างพื้นที่ติดตั้งสมมติ 52 ตร.ม. แยกจากผิวหลังคาหลัก 119.79 ตร.ม. ตัดหลังคาโรงรถออกจากฐานน้ำหนักของหลังคาหลักแล้ว
- เคยพบ HTTP 500 จากค่า roof_area_m2 ขาดและไปเรียก column_basis ต่อ แก้ที่ src/backend/app/services/calculators/orchestrator.py และ design_runs.py ทดสอบกรณีเป้าหมายแล้ว การอ่านค่าจากผิวหลังคาเป็นการประมาณก่อนตรวจพื้นที่ติดตั้งจริง
- **ข้อจำกัดที่ทดสอบพบ** ตัวอ่านรับค่าผนัง 200/100 มม. และพื้นถึงพื้น 3.20 ม. ได้ แต่คำสั่งรวมนี้ได้ 422 ก่อนแก้การส่งต่อผัง และยังไม่ได้ยืนยันการสร้างโมเดลชุดค่านั้นหลังแก้ รุ่นที่ผ่าน API ใช้พื้นถึงพื้น 3.00 ม. ผนังโมเดล 150 มม. ห้ามอ้างว่ารองรับผนังสองความหนา ควรให้ยืนยันความหนาผนังที่ทำได้ก่อนส่งสร้างแบบ และแสดงจุดที่ผังเปลี่ยนจนต้องตรวจบันไดใหม่
- **ที่จอดรถ** พบฝ้าและช่องเปิดต่ำสุดในโมเดล 2.60 ม. เทียบเป้าหมาย 3.00 ม. ขาด 0.40 ม. เป้าหมายนี้เป็นของโครงการ ไม่มีคำตัดสินว่ารถชนจริง
- ท่อซ้อนพื้นที่ทำงานหน้าตู้ในแปลน 6 ช่วง ได้แก่ DRAIN-01, SOIL-02, DRAIN-03, DRAIN-04, DRAIN-05 และ STACK-OUT-01 ตรวจรายการจริงใน spatial.json
- PDF/A 19 ไฟล์ 58 หน้า DXF หน่วยมิลลิเมตร 6 ไฟล์พบข้อผิดพลาดโครงสร้างไฟล์ 0 รายการ Excel 16.0 เปิดอ่าน 10 เล่ม ตรวจ 983 สูตรไม่พบแคชหาย ตรวจ SHA-256 ครบ 32 รายการ ผ่านเกณฑ์ CAD ระดับแผ่นเฉพาะ SAN-RISER, SITE-PLAN, RCP-F2 อีก 9 แผ่นยังไม่ผ่าน ได้แก่ E-SLD, RCP-F1, SECTION-A-A, SECTION-B-B, ELEV-SOUTH, ELEV-NORTH, ELEV-WEST, ELEV-EAST และ ROOF-PLAN
- ที่มาของผลหลักใช้ [บันทึกตรวจ revision3](../../../scratch/p28-draft-rates-1213/issueHard13/revision3/verified.json), [Brief ที่ส่ง](../../../scratch/p28-draft-rates-1213/issueHard13/revision3/brief-input.txt) และ [ผลเปิด Excel](../../../scratch/p28-draft-rates-1213/issueHard13/revision3/excel-readback.json)

### ราคาที่ต้องระงับการใช้

| รายการ | คำนวณได้ | ข้อมูล catalog_presentation.data | เงินที่ถูกรวมผิด (บาท) |
|---|---|---|---:|
| ELEC-SOLAR-PV-MODULE | 16 × 575 W | panel_watt = 550 | 100,800.00 |
| ELEC-SOLAR-INVERTER-ON-GRID | 8.315 kW | rated_power_kw = 5.0 | 39,900.00 |

ระบบรวม 98 แถว 897,106.53 บาท รวม VAT ตามฐานแต่ละรายการ หักเฉพาะสองแถวที่ขัดกัน 140,700.00 บาท เหลือ 756,406.53 บาทเพื่อกระทบยอดเท่านั้น ยังไม่ได้เปลี่ยนยอดในโปรแกรมหรือรับรองราคาที่เหลือ ยอดรอบเก่า 916,006.53 บาทมีอินเวอร์เตอร์ 5 kW ทั้งที่ผลเก่า 9.091 kW ให้ระงับทั้งสองรุ่น ตัวเลขนี้ไม่ครอบคลุมบ้านทั้งหลัง

คง 37 แถวที่โปรแกรมระบุรอราคาไว้แยกต่างหาก มาจาก 31 รายการต้นทางและ 6 รายการขยายงานผิวผนังกับหลังคา ราคาเทียบมี 34 แถวภาคเหนือ 407,669.49 บาทก่อน VAT ตรวจเทียบ 6 ภาค ห้ามบวกเข้าเงินรวม รายการไม่มีราคาเทียบคือหลังคาหลัก หลังคาโรงรถ และปั๊ม 398.9 W

**วิธีแก้ลำดับแรก** ส่ง required_rating จากการสร้างรายการ PV และ inverter ใน orchestrator.py ไปยังการตรวจ _rating_mismatch ของ design_runs.py เทียบ panel_watt, rated_power_kw และชนิดระบบกับบัญชีราคา ถ้าไม่มีรายการที่เข้ากัน ให้ใช้ขั้นตอนเดิม _pending_electrical แทนการรวมราคา คงปริมาณและรหัสไว้ ทวนการใช้ชื่อสินค้าใน generators/thai_boq_forms.py ให้ตรงกับพิกัดที่ขอ ทดสอบกรณีตรง ต่าง และไม่มีข้อมูลทั้งก่อนและหลังใช้แคช แล้วตรวจ UI, API, Excel, PDF กับชุดเจ้าของอีกครั้งก่อนเปลี่ยนผลตรวจ

### ทะเบียนค้างเดิม 27 ข้อและผลใหม่ที่เกี่ยวข้อง

| ข้อ | ระดับ | หมวดและหลักฐาน | ปัญหาที่ยังเปิดและเกณฑ์ตรวจซ้ำ |
|---|---|---|---|
| 01 | Critical | STR · civil_v2.profile.soil | สมมติ 120 kPa ภาคเหนือ ตรวจผลดินจริง ระดับน้ำ ฐานร่วม แรงปฏิกิริยาและทรุดตัวก่อนเลือกฐาน |
| 02 | Critical | ELE · C-01 ถึง C-20 | ตารางโหลด SLD และ BOQ ตรงกันระดับรหัสและพิกัดที่ตรวจ ยังต้องยืนยันรุ่นจริง การประสานอุปกรณ์ตัดวงจรและกระแสลัดวงจร |
| 03 | Critical | ELE · LP-1 | คำนวณ 3 เฟส 20 วงจร แต่ตู้ตัวอย่างเป็น 1 เฟส 12 ช่อง 24 โมดูล สถานะ reference_only ตรวจรุ่น บัส เมน ขั้ว ผังช่องและความจุจากผู้ผลิต |
| 04 | Critical | ELE/PLU · spatial.json | พบแนวฉายพื้นที่ทำงานหน้าตู้ 6 ช่วง ระดับตู้ ระยะเปิดบานและขนาดตู้จริงยังไม่ครบ ตรวจระยะสามมิติก่อนรับแบบ |
| 05 | Critical | PLU · route_measurements | ขาด z 160 จุดในทะเบียน 40 ช่วง ตรวจทิศทาง ไหลตามแรงโน้มถ่วง ท้องท่อ ระดับปลายและความลาดรายช่วง |
| 06 | Critical | STR/ELE/PLU · pipe_panel_clearance | NOT_VERIFIED ขาดผิวท่อ ช่องลอด ปลอกและระดับเทียบคาน ฝ้า และพื้นที่ซ่อม ห้ามสรุปว่าชนจริงหรือปลอดภัยจากภาพฉาย |
| 07 | Major | PLU/BOQ · C-20 | เฮด 24 ม. คำนวณ 398.9 W ยังไม่มีรุ่นตรงกราฟอัตราการไหลเทียบเฮดและราคา ห้ามแทนด้วย 180 หรือ 250 W |
| 08 | Major | 3D/PLU · BIM-MODEL.ifc | มีแนวท่อ 37 และสุขภัณฑ์ 10 อีก 3 ช่วงเป็นสัญลักษณ์ ตรวจพิกัด XYZ รหัส และระดับจริงข้าม IFC กับตัวอ่าน |
| 09 | Critical | ELE · ระบบจ่าย 3 เฟส | ยืนยันแหล่งจ่าย แรงดัน ตัวนำ PF และเงื่อนไขจุดต่อจริง ค่ากลางใช้ทดสอบเท่านั้น |
| 10 | Critical | BIM · brief-result และชุดอนุมัติ | ค้าง engineer_default_confirmation รวมผลสำรวจและผู้รับรองสาขา ตรวจคิวและการลงนามรอบปัจจุบัน |
| 17 | Major | PLU · สุขภัณฑ์และจุดระบาย | ตรวจตำแหน่งต่อ ดักกลิ่น ช่องล้างท่อ แนวอากาศและพื้นที่บำรุงรักษารายจุด |
| 18 | Major | ELE/CAD · E-SLD | ยังขาดแหล่งข้อมูลเมนและตู้ที่เข้ากับ 3 เฟส ต้องทวนสัญลักษณ์รายวงจรและความสัมพันธ์กับแบบจริง |
| 19 | Major | ELE · C-01/02/03/11 และ RCP-F1 | ขาดข้อมูลโคม การกระจายแสง ระดับติดตั้ง ผลแสงและแนวสายจริง |
| 20 | Major | ELE/HVAC · แอร์ 5 โหลด | ระบบเตือน EER ตั้งต้น 10 ต่ำกว่าเกณฑ์เลือก 11 ของโปรแกรม ยืนยันรุ่นจริง ตำแหน่งคอยล์และพื้นที่ซ่อม |
| 21 | Major | STR/CAD · ROOF-PLAN | ระบุวงโครงหลังคา แป จุดยึด ราง ทางน้ำและท่อลง ตรวจความสามารถรับน้ำหนักแผงกับตำแหน่งจริง |
| 22 | Major | STR/BOQ · R1 กับ R2-CARPORT | คงพื้นที่ผืนลาดก่อนหักซ้อน 119.789 และ 45.006 ตร.ม. ระบุวัสดุ ขอบฝ้า และพื้นที่สุทธิก่อนซื้อ |
| 23 | Major | CAD · SITE-PLAN | ตรวจแนวเขต เขตทาง ระดับ และหมุดอ้างอิงจริง ทิศเหนือ 0° เป็นโจทย์สมมติ แยกจากหน้าบ้านทิศตะวันออก |
| 24 | Major | CAD · ช่องเปิดและรูปด้าน | ทวนวงกบ ธรณี ทับหลัง อุปกรณ์ ทิศเปิดกับมิติหน้างาน รวมระยะโรงรถและเส้นทางรถ |
| 25 | Critical | STR/CAD · HALL-02 และ SECTION | ส่งต่อทางเดินเดิม 5.3 ม. ได้เมื่อเจตนาผังไม่เปลี่ยน ต้องตรวจชานพัก ระยะศีรษะ ราว ท้องบันไดและผิวจริง |
| 27 | Major | CAD · drawing_sheet_scorecards.json | ตรวจไฟล์ DXF กับเกณฑ์รายแผ่นแยกกัน แก้แหล่งข้อมูล 9 แผ่นและเก็บผล native กับผู้ตรวจ ห้ามลดเกณฑ์ |
| 28 | Major | BOQ · review.scope | ทะเบียนขอบเขตยังเปิด 86 แถว ต้องตรวจปริมาณ ข้อต่อ อุปกรณ์แขวน ทาบ เศษ แบบหล่อและเหล็ก ห้ามบวกเป็น 86 ราคาใหม่ |
| 29 | Critical | BOQ · price_snapshot | แผงและอินเวอร์เตอร์ไม่ตรงพิกัด ตรวจซ้ำตอนอ่านราคาจาก cache กันราคาไม่ตรงออกทั้งหน้าจอและเอกสาร แล้วทวนยอดรวมและ VAT |
| 32 | Major | BOQ · บัญชีราคา | เปิดตรวจรหัส วัสดุ ที่มาราคา หน่วย ภูมิภาค วันที่และรุ่น รวมเหล็ก DB12, RB9, DB16 และ DB20 ที่ยังไม่มีแหล่งตรงในรอบนี้ |
| 34 | Major | เอกสาร · PDF และ CAD | ตรวจภาษา รหัสและข้อความรายแผ่นด้วยสายตา โดยเฉพาะรายการราคาที่ใช้ข้อความจากบัญชีเดิมแทนความต้องการจริง |
| 35 | Minor | เอกสาร · Excel และแบบพิมพ์ | Excel จริงเปิดครบ แต่ยังไม่ยืนยันตัวพรีวิวที่เคยล้มเหลวและการพิมพ์สีแบบขยายที่ขนาดจริง |
| 36 | Major | 3D · Lapin/IFC | รุ่นติดตั้ง 0.1.3015 ต่างจากรายงาน 0.1.2557 ต้องตกลงรุ่นและวัดจริงตามเกณฑ์โครงการ ไม่เกิน 500 nodes เปิดไม่เกิน 5 วินาที หมุนอย่างน้อย 30 FPS |
| 37 | Critical | ส่งมอบ · contractor_pack_locked | บทบาทเจ้าของเข้าถึงชุดเจ้าของได้ สิทธิ์วิศวกรถูกปฏิเสธ 403 ชุดผู้รับเหมา 409 รออนุมัติรายสาขาตรงรอบและตรวจปล่อยจริง |

### ขอบเขตปิดเดิม 13 ข้อ

คงสถานะตามหลักฐานเดิมด้านล่าง ไม่ได้ตรวจซ้ำทุกกรณีของรายการปิดทั้งหมดในครั้งนี้

| ข้อ | ขอบเขตที่ปิดเดิม |
|---|---|
| 11–13 | 11 ค่าตั้งต้นร่วมกัน 12 แปลงที่ดินและทิศ 13 การเปลี่ยนคำตอบ Brief ตามกรณีเดิม |
| 14–16 | 14 ปริมาณผนังตามเรขาคณิตเดิม 15 แยกผลโครงสร้างหลักจากผลเก่า 16 การนับแบบหล่อและขอบเขตรวมราคา |
| 26 | การแยกรูปทรงหลังคาหลักและโรงจอดรถ |
| 30–31 | 30 ทดสอบเปลี่ยนราคาและรุ่นบัญชี 31 หน่วยและคำไทยของข้อมูลอ้างอิงเดิม ทั้งสองข้อไม่ได้รับรองพิกัดโซลาร์ที่พบใหม่ในข้อ 29/32 |
| 33 | การแก้ภาษีซ้ำในชุดเดิม |
| 38–40 | 38 แก้ชนิดข้อมูลเดิม 39 คำเตือนและเขตเวลาในหลักฐาน 40 ขอบเขตเอกสารเดิมและภาพ |

### ขอบเขต Git และการส่งต่อ

ตรวจ git rev-list, HEAD reflog ของ Canvas Detail และพาธจากทะเบียนเดิมก่อนบันทึกผล สาขา codex/phase28-engineer-ready-cad ไม่มี commit นอก main ส่วนงานเก่าจากสาขาอื่นต่อไปนี้ไม่ปรากฏในประวัติ HEAD ของโฟลเดอร์ Canvas Detail ที่ตรวจได้ การจำลองรวมด้วย git merge-tree พบความขัดแย้ง จึงไม่รวมงานเก่าจากโฟลเดอร์อื่นหรือแก้ประวัตินั้น

| สาขาในเครื่องหรือ stash | ปลายประวัติ | commit นอก main | พาธที่ขัดกันหากรวม |
|---|---|---:|---:|
| codex/cd-split-build-push | 98df04d | 1 | 1 |
| codex/no-fake-green-document-hardening | 66f637b | 2 | 16 |
| codex/phase27-wave0-contract-ledger | f9d1ed8 | 2 | 7 |
| codex/phase27g-pending-consolidation-20260731 | fe01a47 | 1 | 18 |
| fix/brief-mode-phase25-multiturn | 7a04a91 | 7 | 14 |
| stash เดือนพฤษภาคม | 81c5faf | แยกจาก 13 commit | 7 |

จำนวน commit นอกสายประวัติไม่เท่ากับจำนวนฟังก์ชันที่หาย พบเนื้อหาไฟล์จากสองสาขาเก่าครบ 19/19 และ 26/26 ในประวัติ main ไม่ผสานหรือลบสาขาอื่น คงไฟล์ชั่วคราว แคช ชุดทดสอบเฉพาะเครื่อง ฐานข้อมูล และไฟล์ส่งออกขนาดใหญ่ไว้นอก Git เอกสารนี้และผลตรวจรอบสุดท้ายจัดเก็บต่อจาก commit ซอร์สที่ระบุด้านบน


## 2026-12-13 20:02:09 ICT · Canvas Detail · ทวน Brief ภาษาไทย · ทะเบียน 13/40

หลักฐาน d1e880f ใน scratch/p28-draft-rates-1213/issueHard13/revision2/verified.json ของรอบ e8c5707e ตรวจ SHA-256 ส่งออก 32 ไฟล์, PDF/A 19 ไฟล์ 58 หน้า, DXF 6 ไฟล์ไม่มีข้อผิดพลาดของโครงสร้างไฟล์, IFC 37 แนวท่อ 10 สุขภัณฑ์. Excel 16 เปิดอ่าน 10/10 จริงและมีแคช 983 สูตร. วงจร 20 รหัสตรง SLD ตารางโหลด BOQ และ CAD. โปรไฟล์ตู้ 1 เฟสถูกกันไว้เป็นข้อมูลเปรียบเทียบเพราะโหลดจริง 3 เฟส. ยอดมีราคา 98 แถว 916,006.53 บาทรวม VAT ส่วนรอราคา 31 แถวต้นทางและ 6 แถวขยาย. ใน 37 แถวมีราคาเทียบ 34 แถวภาคเหนือ 407,669.49 บาทก่อน VAT แยกออกจากราคาใช้งานจริง. ชุด owner สำเร็จ ส่วน engineer HTTP 403 และ contractor HTTP 409. ยังมี 9 แผ่นไม่ผ่าน E-SLD, RCP-F1, รูปตัด 2, รูปด้าน 4 และ ROOF-PLAN ห้ามลดเกณฑ์

งานหลัง d1e880f เพิ่มตัวอ่านภาษาไทยและตัวเลือกในช่องเดิม แก้การใช้ค่าตั้งต้นทับค่าศูนย์ ชุด hard-thsuite 234 ผ่านในเครื่อง. การทวน API แบบย้อนกลับอัตโนมัติพบ 422 แม้ส่ง Brief เดิมเพราะคำสั่งทวนผ่านแชตไม่ได้ส่งต่อการขยาย HALL-02 จาก 4 เป็น 5.3 เมตร ตรวจพบใน replaylog.log. ตรวจการใช้เส้นทางเดิมของ SpecService ก่อน commit และยืนยันจำนวนรอบคง 3 รายการในโครงการเดียว. คงสถานะส่งก่อสร้าง FAIL ไม่ปิดหมายเลขเพิ่มจากกรณีจำลอง

## 2026-12-13 19:48:49 ICT · Canvas Detail · local main d40fbf0 · QA-HARD13 รอบแก้

คำสั่งล่าสุดให้รวมทุกงาน Canvas Detail ลง main ในเครื่อง เป็นข้อยกเว้นที่ยกเลิกข้อห้าม commit ก่อนหน้า ไม่รวมโฟลเดอร์ SCAFFOLD ธรรมดา, ไม่ push หรือ deploy. หลักฐานก่อนรวม verified.json 19:22 ใช้เป็นประวัติเท่านั้น ไม่รีเซ็ต HEAD ย้อนหลัง

- f2cdd71 รวม 108 ไฟล์งานเดิมและปัจจุบัน, 8454e3d รวม origin/main ณ 111d6cb, d40fbf0 แก้การส่งค่าหลังคาโซลาร์และฐานรากพร้อมชุดทดสอบ รวมไฟล์ QA Phase 1–4 อีก 5 ไฟล์. main และ codex/phase28-engineer-ready-cad ตรงกัน ณ d40fbf0 ไม่พบ conflict. ชุดหน้าเว็บ 208 ผ่าน หลังแก้ solar/column 101 ผ่านและ Phase 1–4 อีก 12 ผ่าน
- โครงการ QA-HARD13 รหัส 69c93915-ef88-4187-872e-01cf1423b5a1 ร่างจำลองเพียงกรณีเดียวในฐานทดสอบเดิม ไม่รวม T1–T6. รอบ dd637dbe ล้มเหลวเพราะพื้นที่หลังคาและ column_basis, 9a91069a รวมหลังคาโรงรถผิด เก็บเป็นประวัติ ห้ามใช้ส่งมอบ. ใช้เฉพาะ e8c5707e-4c0d-402c-a83a-26d011dbc6f1 ใต้ scratch/p28-draft-rates-1213/issueHard13/revision2 ต่อเท่านั้น ตรวจบันทึก hard-docs.log ใน backlog27 ก่อนเรียกส่งออกซ้ำ
- สเปกเดิม 2 ชั้น 4 ห้องนอน 3 ห้องน้ำ 6 คน 2 คัน แอร์ 5 โหลด 3 เฟส 20 วงจร โซลาร์ 19 แผง ปริมาณประเมินพื้นที่หลังคาหลัก 119.79 ตร.ม. ก่อนข้อจำกัดการติดตั้ง. ดิน 120 kPa เป็นสมมติฐานภาคเหนือ ยังขาดผลจริง. พบแนวท่อ 6 ช่วงซ้อนพื้นที่ทำงานในแปลนเท่านั้น ขาด z 160 จุดจาก 40 ช่วงรวมท่อสัญลักษณ์ 3 ช่วง จึงไม่ผ่านส่งก่อสร้าง. ยังต้องตรวจรับไฟล์ส่งออกรอบแก้และสถานะ release. ห้ามนับคะแนนแยกนี้ไปเพิ่มทะเบียนเดิม

## 2026-12-13 19:36:23 ICT · Canvas Detail · รวม main และทดสอบ Brief ยาก 1 กรณี

เจ้าของงานสั่งเพิ่มการทดสอบ Brief จำลองที่ซับซ้อนหนึ่งกรณีในระบบเดิม และรวมสิ่งที่แก้จากรอบปัจจุบันกับก่อนหน้าเข้า main ในเครื่อง คงกฎห้ามซ้ำ ใช้รหัส QA-HARD13 และ scratch/p28-draft-rates-1213/issueHard13 ตรวจการมีอยู่ก่อนสร้างทุกครั้ง ห้ามรวมผลกับ T1–T6 และ T2Thai

เริ่มที่ 03a2f50 ลายนิ้วมือซอร์ส 23 หลักฐาน 44 และเอกสารส่งต่อ 5 ตรงกับ verified.json เวลา 19:22:58 ก่อนอัปเดตครั้งนี้ local main f3eaa82 เป็นบรรพบุรุษของ Canvas Detail และตรวจ origin/main ได้ 111d6cb กำลังตรวจงานที่ยังไม่ commit ไฟล์ประกอบและประวัติเก่าก่อนรวม ทะเบียน 13/40 คงเดิม ไม่มีสิทธิ์ปล่อยก่อสร้างหรือ push ในงานนี้

## 2026-12-13 19:22:42 ICT · Canvas Detail · 13/40 · ตรวจ 27 ข้อแล้ว คงการระงับส่งก่อสร้าง

**FAIL — ไม่ผ่านเกณฑ์ส่งก่อสร้าง ปิดเต็ม 13/40 เท่าเดิม ตรวจส่วนที่ทำได้ครบ 27 หมายเลข** อ่านตารางผลล่าสุดใน src/docs/outputs/PHASE28I_ISSUE_REGISTER_20261212.md รายงาน 18:50 และก่อนหน้าเป็นประวัติ

- ใช้ D:/Linux_Work/SCAFFOLD_canvas_detail บน codex/phase28-engineer-ready-cad ฐาน 03a2f50 แก้ไฟล์จริง ไม่ commit ไม่ push ไม่เปลี่ยนข้อมูลบนระบบจริง ไม่มีรอบออกแบบใหม่ เก็บประวัติ Obsidian ก่อนเขียน ตรวจ git diff เทียบ scratch/p28-draft-rates-1213/backlog27/verified.json ก่อนแก้ ห้ามลงแพตช์ซ้ำ
- แก้ src/backend/app/services/ ที่ mep_design_basis.py, generators/schedule_generator.py, mep_materializer.py, bim_lapin/sanitary_coordination.py, calculators/estimate_reference.py และ generators/estimate_review.py ทดสอบใน src/backend/tests/ ที่ unit/test_phase28i_estimate_review.py, unit/test_phase28i_coordination_closeout.py, unit/bim_lapin/test_sanitary_ifc.py และ services/test_phase27_electrical_models.py
- ผลทดสอบหลังบ้าน 1,180 กรณีไม่ซ้ำ ใช้ผลล่าสุดตามชื่อเต็ม ครบชุดเดิม 495 ก่อนแก้พบ red-din 6, red-axis 8, red-bill 8, red-way 2 กรณีล้มเหลว หลังแก้รวม green-din, green-axis, pump-verapdf, site-cad, green-bill, remaining-1918 green-way และ way-regression พบความจุ 1 โมดูลเคยผ่านผิด 1 กรณี จึงแก้และทวนกรณีที่เกี่ยวข้องผ่าน 10/10 ส่วนชุดปั๊มครั้งแรกขาดการตั้งค่า veraPDF จึงทวนชุดปั๊มครบ 18 ผ่าน Ruff และ git diff --check ผ่าน 10 ไฟล์ mypy ผ่าน 6 ซอร์สตามค่าตรวจโครงการ ไม่รันชุดเว็บซ้ำ
- ยืนยัน JSON หมวด 6 ตรงข้อมูลในโปรแกรมและ SHA รายงานเจ้าของงานเท่ากับสำเนาในโครงการ ทวนตารางโหลด SLD และ IFC จากฐานท้องถิ่นอ่านอย่างเดียว 7 รอบเดิมในหน่วยความจำ ไม่ทับไฟล์ออกแบบ ชุดไทยใช้ issueT2ready/T2Thai รอบ 07aa1072-9d4b-44e0-9ff9-f91a49ed607e เท่านั้น
- หลักฐาน integration-verified.log, run-files-1912.json, regional-1914.json, spatial-1914.json, excel-native.log, excel-csv.log และ excel-old.log ใต้ backlog27/ ไฟล์ส่งออกเดิม 36+32 ตรงใบกำกับ ชุดไทย 57 แถวรวม 433,432.43 บาทรวมภาษี ส่วน 21 แถวอ้างอิง 304,566.63 บาทก่อนภาษี ห้ามรวมกัน
- ทำต่อจาก 03 ผูกผังจริงกับ _resolve_panel_basis และทวน 02/18 ห้ามสร้างตำแหน่งจากเลขวงจร หากยังไม่มีผังให้ทวนข้อถัดไปตามทะเบียน โดยเฉพาะ 05/06/08 ขาดระดับท่อ 636+59 จุด และ 27 เกณฑ์รายแผ่น CAD ค้าง 9 แผ่น ข้อ 36 รุ่นโปรแกรมบนเครื่องไม่ตรงเป้าหมาย ข้อ 10/37 คงสิทธิ์ส่งมอบแบบเดิม

### ผลทวนรายข้อของรอบนี้

หลักฐานใช้ชุดเดิมตาม verified.json ที่ scratch/p28-draft-rates-1213/backlog27/ เท่านั้น คอลัมน์ผลระบุขอบเขตที่ทดสอบได้ ส่วนคอลัมน์สุดท้ายยังต้องตรวจเพิ่มทั้ง 27 รายการ

| ข้อ | ผลโปรแกรมและหลักฐาน | เงื่อนไขค้างก่อนปิด |
| --- | --- | --- |
| 02 | RCBO ตรง BOQ กับตารางโหลดและ SLD ระดับรหัส 96 วงจร และชุดไทย 11 วงจรแยกกัน เพิ่มตรวจชนิด ขั้ว และรหัสซ้ำ | ต้องมีรุ่น ขั้ว พิกัดตัด และราคาตรงสเปก |
| 03 | ตรวจจำนวนวงจรเทียบช่องใช้งาน แยกความกว้างโมดูลจากจำนวนขั้ว แถวบน 16/12 เมื่อเผื่อ 2M ล่าง 6/12 C-08 ไม่กำหนดแถว รวม 24/24 ไม่มีโมดูลสำรอง | ผังจริงว่าง 96 และ 11 วงจร ระบุรุ่น ความกว้างเมนและลูกย่อย ผังรายช่อง บัส สำรอง และขนาดตู้สำหรับเมน 80 A ใน 5 แบบ |
| 18 | อ่าน SLD 3 หน้า E3 2 หน้า E4 และ FLR-PLAN-PDF ชุดไทย ตรวจ DXF ไฟฟ้าพบ C-01 ถึง C-11 ดูภาพ E3 หน้าแรก แปลน CAD ไฟฟ้าและ SLD หน้าแรก | E-SLD มี panel_layout ค้าง ทวนแนวสาย ผนังและภาพทุกแผ่นหลังเติมผังจริง |
| 04 | ตรวจพื้นที่ตู้ A/B ใน spatial-1914.json โดยไม่ยืนยันการติดตั้ง | ขนาด ระดับตู้ ระยะด้านสูงและพื้นที่เปิดบานจริง |
| 05 | ตรวจช่วงย่อยที่มีระดับแม้ช่วงอื่นยังขาด ตรวจย้อนทางและความลาดไม่ถึง | ขาด 636 จุด T1–T6 และ 59 จุดชุดไทย ต้องมีระดับ ท้องท่อและทิศจริง |
| 17 | ตรวจรหัสสุขภัณฑ์และลำดับจุดที่ผูกกับท่อ รวมกรณีสลับสุขภัณฑ์ | ตำแหน่งต่อ ดักกลิ่น ช่องล้างท่อและระยะบริการ |
| 08 | ข้อมูลใหม่ผูก SHA-256 กับรหัสท่อ สุขภัณฑ์ และลำดับ XYZ หน่วยเมตร แยกศูนย์จากค่าว่าง ทวนในหน่วยความจำ 7 รอบและปฏิเสธการย้ายแนวทั้ง 7 | ต้องใช้ระดับจริง รูปทรง จุดต่อและรหัสใน IFC ที่ออกจากข้อมูลดังกล่าว |
| 06 | ต่อหนึ่งโปรไฟล์มีแนวฉาย 150+15 และสัญลักษณ์ 15 แนว ไม่พบแกนทาบพื้นที่ตู้ในแปลน | ยังตรวจผิวท่อ ระยะห่าง ปลอกผ่านโครงสร้างและฝ้าในสามมิติไม่ได้ |
| 07 | ทดสอบปั๊มผ่าน 18 รายการพร้อม veraPDF 1.30.4 ยังคงแยกโหลด 291.8 W จากราคา 250 W | รุ่นจริงและกราฟ H–Q เทียบสองระบบ |
| 01 | ทวนสมมติฐานดินทุกภาคจากรายงานและคงสถานะต้องทดสอบดิน | ผลดินรายแปลงและการตรวจฐานร่วม |
| 09 | ทวนแรงดันวงจรทั้ง 7 รอบได้ 230 V และทดสอบปฏิเสธโปรไฟล์ขัดแย้ง | ยืนยันระบบจ่ายไฟและตัวนำรายโครงการ |
| 23 | ผ่านชุดทดสอบ site_frontage, site_runtime_packaging และ site_validation_workflow | SITE-PLAN ขาดแหล่งอ้างอิง แนวเขต เขตทางและระดับ |
| 21 | ทวน roof_framing_draft และ roof_drainage_delivery | ROOF-PLAN ยังขาดโครงสร้าง ราง แนวระบายและท่อลง |
| 22 | ทวนพื้นที่ฉายชายคาแยกจากผิวมุงและทดสอบป้องกันนับซ้ำ | วัสดุ รายละเอียดขอบฝ้า โครงและขอบเขตสุทธิ |
| 24 | ทวนกรณี D03 ห้องน้ำและรหัสประตูแยกจากช่องเปิดทั่วไป | วงกบ ธรณี ทับหลัง อุปกรณ์ ทิศเปิด และ ELEV-NORTH |
| 25 | ทวนชุดทดสอบบันไดและพื้นรองรับบนกรณีเดิม | รูปตัด ระยะเหนือศีรษะ ท้องบันได ผิวและราวจากแบบสองชั้น |
| 27 | DXF 5 ไฟล์ไม่มีข้อผิดพลาดทางโครงสร้างไฟล์ แต่เกณฑ์รายแผ่นผ่าน 1/10 | ค้าง E-SLD, ROOF-PLAN, SITE-PLAN, SECTION-A-A, SECTION-B-B และ ELEV ทั้ง 4 ทิศ ห้ามลดคะแนนขั้นต่ำ |
| 19 | E3 และคำอธิบาย CAD สอดคล้องระดับ 13 โคม 8 สวิตช์ | ยังขาดสเปกโคม การกระจายแสงและแนวเดินสายจริง |
| 20 | ทวนการจับคู่แอร์ 14 ชุดในหกแบบ แยกโหลดห้องและพิกัดอ้างอิง | รุ่น ประสิทธิภาพ ตำแหน่งคอยล์ร้อนและระยะซ่อม |
| 28 | เพิ่มตรวจรหัสอ้างอิงและผลคูณแต่ละแถว แยกท่อสัญลักษณ์ในทะเบียนใหม่ ตรวจยอด 485+57 แถว | ข้อต่อ อุปกรณ์แขวน ระยะทาบ เศษและแบบหล่อ |
| 29 | ตรวจหน่วย อัตรา ยอดรายภาคและผลลัพธ์ก่อนเขียน Excel เทียบ 72+12 กรณี ไม่เปลี่ยนยอดเดิม | 174+21 แถวรอราคายืนยันตามรุ่น งวดและขอบเขต |
| 32 | เทียบ 76 รหัสกับสำเนาหลักฐานเดิมและแหล่งราคาในเครื่อง ไม่เชื่อมฐานจริงรอบนี้ | ประเภทสินค้า แหล่งราคาและการอนุมัติ |
| 34 | เปิด PDF 25 ไฟล์ ไม่พบอักขระแทนที่ U+FFFD เพิ่มคำอธิบายตารางโหลดและท่อ | ยังต้องตรวจข้อความและรหัสรายแผ่นด้วยสายตา |
| 35 | Excel 16 เปิดไฟล์ชุดไทยเดิม 10 เล่ม สมุดปิดงานเดิม 5 ชีตและ CSV 2 ไฟล์ได้ อ่าน 4,454 สูตรใน 40 ไฟล์ด้วยโปรแกรม ไม่พบค่าแคชว่างหรือเซลล์ผิดพลาด | หน้าพรีวิวเดิมยังไม่ยืนยัน ต้องตรวจพิมพ์สีและแบบขยายจริง |
| 36 | ทวน IFC และการส่งข้อมูลผ่าน Lapin bridge ในเครื่อง พบ Lapin Desktop 0.1.3015 | รายงานกำหนด 0.1.2557 ต้องวัดจริง ≤500 nodes เปิด ≤5 วินาที หมุน ≥30 FPS ตามรุ่นที่ตกลง |
| 10 | ทวนการตรวจลายเซ็นกับรอบงาน ไม่ใช้ข้อมูลร่างรับรองก่อสร้าง | ตรวจคิวจริง ใบสำรวจ ผลดินและผู้รับรองรายสาขา |
| 37 | ยืนยัน contractor_pack_locked ทั้ง 7 รอบเดิมในฐานทดสอบท้องถิ่นแบบอ่านอย่างเดียว | ทดสอบสิทธิ์ระบบจริงเมื่อมีการอนุญาต ห้ามปลดล็อกเอง |

## 2026-12-13 19:10:29 ICT · Canvas Detail · 13/40 · ตรวจ 02/03/18 และ 04–08/17

**สถานะระหว่างทำ 13/40 ยังไม่ปล่อยก่อสร้าง** ต้นทาง 03a2f50 เทียบ verified.json ก่อนแก้ ซอร์ส 20/20 หลักฐาน 15/15 และรายงานค่ากลางตรง SHA ต้นฉบับ เอกสารส่งต่อ 5 ฉบับเปลี่ยนหลังบัญชี 18:42 ตามรอบ 18:50 ห้ามย้อนแพตช์ ใช้ diff ปัจจุบัน

- 02/03/18 แก้ mep_design_basis.py, generators/schedule_generator.py และ test_phase28i_estimate_review.py ตรวจเฟส แรงดัน ขั้ว รหัสซ้ำ ความจุแยกแถว ไม่เดาช่องจริง red-din 6 fail ก่อนแก้ green-din 221 ผ่าน หลักฐานอยู่ใน scratch/p28-draft-rates-1213/backlog27/
- din-replay.log อ่าน T2Thai 07aa1072-9d4b-44e0-9ff9-f91a49ed607e ในเครื่องแบบอ่านอย่างเดียว คำนวณตารางโหลดในหน่วยความจำ ลายนิ้วมือโมเดลไฟฟ้าตรง ZIP เดิมทั้งคู่ ปฏิเสธจำนวนวงจรผิด แบบ B เมื่อใช้ 2M แถวบนรวมเมน 16/12 ล่าง 6/12 C-08 รอจัดแถว รวม 24/24 ค้างผังจริง 11 วงจร ไม่ทับไฟล์ส่งมอบ
- 04/05/17/08/06/07 ทวน mep_materializer.py, bim_lapin/sanitary_coordination.py, mep_design_basis.py เพิ่มตรวจช่วงท่อที่ทราบระดับแม้ช่วงอื่นยังขาด และผูกลำดับจุดกับสุขภัณฑ์ในข้อมูลใหม่ ตรวจ test_phase28i_coordination_closeout.py, bim_lapin/test_sanitary_ifc.py ผล green-axis 174 ผ่าน 1 ขาดการตั้งค่า veraPDF ต้องรันต่อ ไม่มีการเพิ่มระดับจริง
- ทำต่อจาก 07 ตั้งค่าเครื่องตรวจ PDF แล้วทวน site-cad, ราคาและสิทธิ์ คงทะเบียนทั้ง 27 ข้อและผลปิดเต็มเดิม

## 2026-12-13 18:50:21 ICT · ส่งต่อผู้ทำงานรอบถัดไป · ปิดงานเดิมให้ครบ 27 ข้อในไฟล์จริง

**ปิดเต็ม 13/40 คงค้าง 27** ทำต่อในสาขาและไฟล์เดิม เปิด PHASE28I_T2_HANDOFF_20261213.md ใน src/docs/outputs และลงมือแก้ตามลำดับครบทุกกลุ่ม เริ่ม 02/03/18 แล้วทำต่อจนหมด ห้ามจบแค่การวางแผน ตรวจ หรือทำตัวอย่าง ใช้ค่ากลางกับราคากลางเพื่อปิดข้อเดิมเท่านั้น

ต่อข้อให้บันทึกไฟล์ที่แก้ ผลทดสอบปกติและกรณีปฏิเสธ หลักฐานรอบเดียวกัน และสถานะระดับโปรแกรมแยกจากการรับรองก่อสร้าง ติดข้อมูลจริงให้ระบุสิ่งที่ขาดแล้วทำข้ออื่นต่อทันที เมื่อมีข้อมูลให้ย้อนกลับมาปิด ไม่ลดเกณฑ์ ไม่สร้างบ้าน HTML หรือสาขาใหม่

จุดเริ่มล่าสุดอยู่ที่ผังตู้ LP-1 ซึ่งยังไม่มีตำแหน่งสำหรับ 11 วงจรในชุดไทย ใช้ issueT2ready/T2Thai ใน scratch/p28-draft-rates-1213/ เท่านั้น ระวัง issueFinal/T2Thai เป็นคนละรอบ ตรวจเทียบกับ backlog27/verified.json ก่อนเริ่ม ไม่มีการเปลี่ยนซอร์สผลิตภัณฑ์หรือรันผลทดสอบเดิมซ้ำในการส่งต่อรอบนี้

## 2026-12-13 18:42:00 ICT · คำสั่งล่าสุด · ใช้ข้อมูลและราคากลางของเจ้าของงานปิด 27 ข้อเดิมเท่านั้น

**13/40 เต็ม คงค้าง 27** คำสั่งนี้แทนคิวเดิมที่ให้ทำ T2 ก่อน ห้ามแตกงานบ้านตัวอย่าง HTML โครงการ หรือเครื่องคำนวณใหม่ ห้ามสมมติราคาเอง ไม่รวมยอดอ้างอิงกับยอดยืนยัน ห้ามข้ามเกณฑ์เดิม ใช้หลักฐานเดิมแยกตามรอบ บันทึกเลขข้อ สิ่งที่แก้ ผลทดสอบ และสิ่งที่ขาดทุกครั้ง ดูรายละเอียดใน PHASE28I_T2_HANDOFF_20261213.md

ตรวจในเครื่อง 495 กรณีหลังบ้าน 208 กรณีหน้าเว็บผ่าน เทียบราคา 72+12 กรณีในหน่วยความจำ แยกสองชุด ตรวจข้อมูล Neon 76 รหัสแบบอ่านอย่างเดียว ตรวจแนวฉาย 150 แนว แยกสัญลักษณ์ 15 แนว ยังขาดระดับ 636 จุด ห้ามรับรองจุดชนสามมิติ ไม่มีการออกบ้านเพิ่ม ไม่มีงานทดสอบค้าง

ใช้ scratch/p28-draft-rates-1213/backlog27/verified.json ดูรายการแก้ SHA และเลขรอบ ฐาน 03a2f50 ตรวจ 02/03/18 ต่อจากข้อมูลเดิม ห้ามนำแพตช์ก่อนหน้ามาทับ

## 2026-12-13 18:23:29 ICT · กลับมาปิดทะเบียน 27 ข้อตามคำสั่งเจ้าของงาน · ปิดเต็ม 13/40

ให้ใช้ค่ากลางเป็นหลักฐานประกอบแต่ละข้อ ห้ามข้ามขั้นไปออกบ้านใหม่หรือใช้ผลออกไฟล์แทนการปิดข้อ ตรวจพบข้อ 10/37 อ่านลายเซ็นจากรุ่นสเปก ไม่ผูกกับรอบคำนวณที่ส่งมอบ จะเพิ่มการตรวจในคิวและตอนดาวน์โหลด จากนั้นตรวจ 02/03/07/20/29 กับข้อมูล T1–T6 ที่ตรึงแล้ว แยกเกณฑ์โปรแกรมจากข้อมูลจริง

เริ่มที่ 03a2f50 บนสาขาเดิม ค่า SHA เริ่มต้นใน scratch/p28-draft-rates-1213/backlog27/inputs.json ตรงหลักฐานเวลา 18:04 ครบ 26 ไฟล์ สคริปต์ตรวจ 12 ธ.ค. หยุดที่ post_test_oracles ซึ่งมีการแก้ใน 6042159 ห้ามนำแพตช์เก่ามาทับ ไม่สร้างรอบใหม่ ไม่แตะฐานจริง

## 2026-12-13 18:04:36 ICT · PASS — T2 ไทย ออกแบบร่างครบหนึ่งหลังจากข้อความเดียว

เลือกภาคกลาง/กทม. วัสดุมาตรฐาน ตู้แบบ B เจ้าของคำนวณและดาวน์โหลดได้เลย ระบบเก็บงานรอตรวจไว้ภายหลัง ไม่ลงนามแทน ออกแบบร่างรอบเดียว `07aa1072-9d4b-44e0-9ff9-f91a49ed607e` บนสาขาเดิม 03a2f50 ดาวน์โหลดซ้ำครบ 32/32 ไฟล์ตรงกันทั้งหมด บัญชีอื่นถูกปฏิเสธ 5/5

ตรวจราคาใน Neon แบบอ่านอย่างเดียว ตรง 57/57 แถว รวม 433,432.43 บาทรวมภาษี แยกราคาเทียบ 21 แถว 304,566.63 บาทก่อนภาษี ห้ามรวมเป็นราคาทั้งหลัง ผลล่าสุด Backend 314/314, Frontend 208/208, Chromium จำลอง API 6/6, PDF/A 19/19, Excel 660/660 สูตร, DXF 5 ไฟล์ ไม่มีข้อผิดพลาดจากการตรวจโครงสร้างไฟล์

หลักฐาน `scratch/p28-draft-rates-1213/t2-1730` เปิด T2.pdf, T2.html หรือ T2-Draft.zip รายการแก้ 26 ไฟล์พร้อม SHA และ diff ใน gate3-inputs.json ทดสอบบนเครื่องจบแล้ว ยุติชุดเก่าที่ทดสอบซ้ำ ไม่นับผลรวม ไม่ได้ทดสอบชุด ZIP ครบทุกผู้รับบนซอร์สสุดท้าย ไม่ส่งขึ้นระบบจริง

เกณฑ์เดิมปิด 13/40 ค้าง 27 ข้อ ผ่านเฉพาะการออกร่าง T2 เพิ่มหลักฐาน 01–03, 09–10, 29, 32, 37 ไม่รับรองก่อสร้าง ถัดไปทวนพื้นที่ตู้ ระดับท่อ 59 จุด งานติดตั้ง และผังทางเข้าห้องน้ำ ห้ามสร้างรอบซ้ำเพื่ออ้างผลเดิม

## 2026-12-13 17:21:04 ICT · ตรวจสถานะ 40/40 ข้อ

**ปิดเต็ม 13 ข้อ เพิ่ม 0 ค้าง 27** ติดข้อมูล 21 แก้บางส่วน 4 ทวนซ้ำ 2 · [สถานะและหลักฐานครบ 27 ข้อ](PHASE28I_T2_HANDOFF_20261213.md) · [SCAFFOLD_THAI_REGIONAL_DEFAULTS_AND_MIDRANGE_PRICES_2026.md](SCAFFOLD_THAI_REGIONAL_DEFAULTS_AND_MIDRANGE_PRICES_2026.md)

ข้อ 29 ผ่านเฉพาะการเทียบราคา T2 ร่าง 21/21 ใน Excel ไม่อนุมัติราคา รอแบบอื่นและข้อมูลรับรอง ข้อ 37 ทวนรุ่นและการเปิดใช้จริง คงสถานะรอ ห้ามถือผลจำลองเป็นการรับรองก่อสร้าง

## 2026-12-13 17:08:13 ICT · เกณฑ์แยกสองระดับ

[SCAFFOLD_THAI_REGIONAL_DEFAULTS_AND_MIDRANGE_PRICES_2026.md](SCAFFOLD_THAI_REGIONAL_DEFAULTS_AND_MIDRANGE_PRICES_2026.md) · [มติ 5 ข้อและผลตรวจ](PHASE28I_T2_HANDOFF_20261213.md)

รับข้อมูลอ้างอิงสำหรับ Software-Ready / Preliminary Design System แล้ว ใช้ A โดยปริยาย ชุดเทียบ T2 ใช้ B 21 แถว แยกจากยอดยืนยัน 44 รหัสตรงจำนวนเงิน ทวนหน่วยไฟ 12W กับช่วงราคาต่างขอบเขตก่อนนำเข้า คงล็อกก่อสร้าง ผลตรวจเดิม 13/40 เว็บ 208+6 หลังบ้าน 194+85 ผ่าน หลักฐานใน scratch/p28-draft-rates-1213/resume-1545/continue-1627

**2026-12-13 17:01:42 ICT** พบคู่ 3.15 บาท เว็บ 208/208 และ 6/6 แก้ D03 ผ่าน 4 ชุด ตรวจคำเตือนแบบเก่าเพิ่ม [ผลตรวจ](PHASE28I_T2_HANDOFF_20261213.md)

**2026-12-13 16:43:35 ICT** ทวนเว็บดาวน์โหลดในเครื่องตรง SHA-256 ทั้งสามช่องทาง อยู่ระหว่างเทสต์โหลด Canvas ใหม่ [ผลตรวจ](PHASE28I_T2_HANDOFF_20261213.md)

**2026-12-13 16:24:31 ICT** ทวน 6 ข้อแล้ว สถานะเดิม 13/40 · ผลทดสอบล่าสุด 177/177 แทนผลตกชั่วคราวรอบ 16:06 [หลักฐาน](PHASE28I_T2_HANDOFF_20261213.md)

**2026-12-13 16:06:18 ICT** #34–35 ตรวจ 2 ZIP และสิทธิ์ T2 แล้ว ชุดผู้รับเหมาใช้ข้อมูลทดสอบ ยังมี 23 ผลตก [หลักฐาน](PHASE28I_T2_HANDOFF_20261213.md)

**2026-12-13 15:47:33 ICT** ทวนผลรุ่น v3 แล้ว ผ่าน 218/218 เพิ่มราคาเทียบ DB20/25 ทำให้หกหลังมี 72 แถว ยอดจริงคงเดิม ข้อ 28 และ 29 ยังเปิด 13/40 ปิดในเครื่อง ดู [หลักฐาน](PHASE28I_T2_HANDOFF_20261213.md)

**13 ธันวาคม 2569 · Phase 1–4 ภายใต้ Phase 28I · ตรวจในเครื่อง · T2 เป็นบ้านอ้างอิง**

**13 ธ.ค. 15:30 น.** ปิด 13/40 เหลือ 27 ข้อ 20, 22, 24, 28, 29 ได้ราคาเทียบร่าง v2 รวม 68 แถวในหกหลัง ไม่มีการเปลี่ยนยอดจริง ดู [ผลและที่มา](PHASE28I_T2_HANDOFF_20261213.md) ยังต้องแก้ 7 กรณีทดสอบฐานข้อมูลและทวน DB20/25

**สถานะล่าสุด 13 ธ.ค. 14:50 น.** คงปิด 13/40 เหลือ 27 ข้อ ทวนเฉพาะ 11–16, 26, 30, 31, 33, 38–40 แก้ข้อ 12 ที่ API และ CAD พร้อมทวนผลพิมพ์จริง ดู [ตารางหลักฐานทั้ง 13 ข้อ](PHASE28I_T2_HANDOFF_20261213.md) และ [ผลแยกรอบ](../../../scratch/p28-closed13-1213/closure.json)

**ประวัติ 13 ธ.ค. 14:09 น.** ปิด 13/40 เหลือ 27 ข้อ ข้อ 31 ปิดแล้วและย้ายอีก 9 ข้อไปรอข้อมูล ข้อ 34–35 แก้ปกและทวนสารบัญเพิ่ม ยังต้องตรวจชุด ZIP หลังแก้ ดู [บันทึกส่งต่อ](PHASE28I_T2_HANDOFF_20261213.md) และ scratch/p28-class-print-1213/cover-34/

**ประวัติรอบก่อน ปิดเพิ่ม 5 จาก 33 ข้อเปิด · 13 ธ.ค. 2569** ปิด 12, 13, 15, 16, 30 ในขอบเขตซอฟต์แวร์ [ผลทวนรอบล่าสุด](../../../scratch/p14-audit-1212/resume1212/q13-latest.json) ต่อจาก Checkpoint 49 ตรวจ [Handoff ล่าสุด](PHASE28I_T2_HANDOFF_20261213.md) ก่อนอ่านประวัติเดิม T2 ไทยรอบ c8f1156b มีราคาเบื้องต้น 57 แถว รอราคา 21 แถว รวมเฉพาะส่วนที่มีราคา 433,432.43 บาท ราคาเทียบ 5 แถวแยกออกจากยอด ยังไม่ผ่านอนุมัติก่อสร้างและไม่ขึ้น Cloud

**13 ธ.ค. 2569 · ตรวจซ้ำข้อ 27, 28, 30, 34 และ 37** [Handoff และหลักฐาน 32 ไฟล์](PHASE28I_T2_HANDOFF_20261213.md) ใช้ Run T2 1a1b273d-1224-4a82-98c9-37079769ca67 ชุด ZIP ทดสอบที่ตั้งบทบาทครบผ่าน 10/10 รวมทั้ง 9 ข้อที่เคยได้ HTTP 403 ชุด CAD แยกผ่าน 2/2 ตรวจ 594 ข้อเดิมและ 79 ข้อ SLD ผ่าน 673/673 ในรอบเดียวหลังแก้ตัวอ่านชื่อโหลด ตรวจยอด ปร.4 และไฟล์พิมพ์เดิมเพิ่มเติม คงสถานะในทะเบียนทุกข้อ การทดสอบสิทธิ์หลายบัญชีบนหน้าจอจริง ข้อมูลที่ขาดและการลงนามยังเปิดอยู่ บันทึกก่อนหน้าเก็บเพื่อเทียบรุ่น

หลักฐานก่อนแก้ซอร์สล่าสุด · บ้าน T2 ภาษาไทยออกเอกสารได้ครบ 32 ไฟล์ แต่ยังขาดข้อมูลที่ใช้ตรวจความปลอดภัย ตรวจชน และสรุปราคาทั้งหลัง ห้ามนำยอดเฉพาะรายการมีราคาไปเสนอเป็นงบก่อสร้างครบถ้วน

**2026-12-13 00:33:18 เวลาไทย** ตรวจรอบ 1a1b273d-1224-4a82-98c9-37079769ca67 ใช้ไฟล์ที่ scratch/phase28i_1212_2348/issued/T2Thai/ และภาพพิมพ์ที่ scratch/acceptance-runs/phase28i-t2-0028/fontplot/ คงการลงนามเดิม ตรวจทะเบียนในชุดเจ้าของบ้าน 17 รายการและวิศวกร 36 รายการตรงกับไฟล์ภายใน ผู้รับเหมาถูกระงับตามสิทธิ์ ชุดทดสอบแยกของระบบส่งออกยังมีข้อผิดพลาด ห้ามใช้ผลเปิดชุด T2 แทนผลทดสอบระบบทั้งหมด

## ภาพรวมการตัดสินใจ

ทะเบียนนี้เป็นจุดติดตามเดียวสำหรับประเด็นที่พบจากการส่งต่องานและข้อสังเกตจากแบบตัวอย่าง รวมเรื่องซ้ำตามสาเหตุแล้ว เลขข้อใช้ตามงานตลอดอายุเอกสาร ไม่เปลี่ยนเลขเมื่อย้ายลำดับงาน

| ต้องแก้ | ติดข้อมูล | แก้บางส่วน | ทวนซ้ำ | ปิดแล้ว | รวม |
|---:|---:|---:|---:|---:|---:|
| 0 | 21 | 4 | 2 | 13 | **40** |

**คงเหลือ 27 ข้อ** ปิดข้อ 11, 12, 13, 14, 15, 16, 26, 30, 31, 33, 38, 39 และ 40 เฉพาะขอบเขตที่ระบุไว้ ด้านความปลอดภัยยังเปิดข้อ 01–07 ประวัติเดิมด้านล่างเก็บตามเวลาตรวจ

- **Critical เดิม 8 ข้อ** ภาษีซ้ำข้อ 33 ทวนแล้ว คง 01–07 เปิดทั้งหมด
- **Major 30 ข้อ** กระทบความครบถ้วน ความสอดคล้อง หรือความสามารถในการตรวจรับ
- **Minor 2 ข้อ** เป็นการดูแลชุดทดสอบและทบทวนขอบเขตเอกสารเพิ่มเติม
- **ต้องแก้** มีหลักฐานชี้ข้อที่ลงมือได้ทันที **ติดข้อมูล** รอข้อมูลจากหน้างาน ผู้ออกแบบ หรือแค็ตตาล็อก **แก้บางส่วน** ปิดอาการเดิมได้บางด้าน **ทวนซ้ำ** มีหลักฐานคนละรุ่นหรือขอบเขตยังไม่ครบ ให้ตรวจซ้ำก่อนลงมือแก้
- ตัวเลข 19 เงื่อนไขของไฟล์ CAD, 9 แผ่น, 38 วัตถุ, 21 แถวรอราคา และ 40 ข้อในทะเบียนนี้เป็นการนับคนละหน่วย ห้ามรวมเป็นจำนวนข้อผิดพลาด

## ลำดับแก้ที่เสนอ

| รอบ | ทีมหลักและเลขข้อ | งานที่ปลดล็อก | เงื่อนไขจบรอบ |
|---|---|---|---|
| 1 | ข้อมูลและ Brief · 09–13, 31–32 | ให้ค่าทางวิศวกรรมที่มีหลักฐานแก่แบบร่าง ลดคำถามเทคนิคกับลูกค้า | ทดสอบข้อความสั้น ไทยและอังกฤษ การแก้คำตอบ และค่าขัดกันผ่านถึงแบบตรึงรุ่น |
| 2 | โครงสร้างและงานระบบ · 01–08, 14–20 | ทำพร้อมกันตามสาขา ผูกตำแหน่งและรายการวัสดุกับแบบจริง | ข้อมูลครบพอทดสอบจุดชนใน T2 ค่าที่ยังขาดต้องถูกระงับการรับรอง |
| 3 | แบบและราคา · 21–30, 33–35 | ออกแบบคู่กับต้นทาง ถอดปริมาณ ตรวจภาษีและเอกสารผู้รับ | ปิดเงื่อนไขรายแผ่นและรายการตกหล่น แยกยอดอ้างอิงออกจากยอดอนุมัติ |
| 4 | ประกันคุณภาพ · 36–40 และทวนงานทุกสาขา | ทดสอบรอบใหม่หลังซอร์สพร้อม ตรึงหลักฐาน T2 แล้วขยายไป T1, T3–T6 | ตรวจในเครื่องครบ ก่อนพิจารณาขั้นตอนภายนอกตามสิทธิ์ |

**ทำได้ทันทีโดยไม่ต้องถามลูกค้า** แก้การรวมค่ากลางและการแปลงหน่วย ทดสอบคำตอบล่าสุด แยกตัวตรวจสัญลักษณ์กับวงจร ตรวจการตกหล่นของผนังและแบบหล่อ ปรับข้อความผู้รับ และแก้ชนิดข้อมูลในซอร์ส เริ่มขอหลักฐานภาคสนามในเวลาเดียวกัน

**การเปิดงานแบบร่าง** ให้ลูกค้าระบุการใช้งาน จำนวนผู้พักอาศัย งบและข้อมูลแปลงเท่าที่รู้ เลือกวัสดุ แอร์ รถไฟฟ้าและโซลาร์ได้ถ้าต้องการ ระบบแสดงสรุปสิ่งที่สมมติและเปิดให้แก้ในครั้งเดียว ค่าผลิตภัณฑ์หรือค่าที่ต้องคำนวณให้ผู้เชี่ยวชาญรับช่วง การขาดข้อมูลจริงต้องติดตามต่อไปแม้สร้างร่างได้

## ทะเบียนงานตามความรุนแรง

เลขข้อในคอลัมน์วิธีปิดเชื่อมไปยังงานที่เกี่ยวข้องภายในเอกสารนี้ ชื่อไฟล์และตัวแปรมีไว้ตามหลักฐานของทีมพัฒนา เอกสารลูกค้าควรใช้ภาษาที่อ่านเข้าใจได้

### Critical

| ข้อ | สถานะ | เรื่อง | สิ่งที่พบ | วิธีปิดและตรวจซ้ำ | หลักฐาน |
|---|---|---|---|---|---|
| 01 | ติดข้อมูล | โครงสร้าง • ดินและฐานราก | T2 ใช้ 80 kPa แบบสมมติ ยังต้องสำรวจดิน ทั้งหกหลังใช้ค่าที่ยังไม่ได้ยืนยัน · มีแนวทางออกแบบร่าง 6 ภาคแล้ว central_bkk แยกเสาเข็มและค่า fallback ห้ามยกระดับผลดิน | ขอผลสำรวจเฉพาะพื้นที่ ตรึงรุ่นรายงาน คำนวณใหม่และให้วิศวกรทวนกำลังรับน้ำหนัก การทรุด แรงเฉือน เหล็ก และฐานร่วม T3 ทั้งสองฐาน | ผลคำนวณ T2 · civil.footing และ C4 หน้า 2 · หมวด 1 |
| 02 | ติดข้อมูล | ไฟฟ้า • RCBO กับ MCB | แก้ชนิดและพิกัดใน BOQ ครบ 96 วงจรแล้ว แต่ยังไม่มีราคาที่ตรงสเปกทั้ง 96 แถว T2 ไทยมี 11 แถวในชุดของตน · ทวนเงื่อนไขแยกอุปกรณ์และตรวจบัญชีแล้ว ยังรอใบเสนอราคาที่ตรงรุ่น | เทียบชนิด ขั้ว กระแส กระแสเหลือ และพิกัดตัดกับทะเบียนสินค้าเดียวกันทุกวงจร ห้ามใช้ราคา MCB หรือ 1P+N แทนโดยอัตโนมัติ ตรวจการนับ RCD ซ้ำ | BOQ-ELEC · SLD · LOAD-SCHEDULE · T1 C-12 |
| 03 | ติดข้อมูล | ไฟฟ้า • ข้อมูลตู้ LP-1 | ขาด 6 ค่า ได้แก่ ชนิดเมน ขั้ว พิกัดบัส จำนวนช่องใช้งาน ความจุโมดูล และผังจัดวาง · มี 6 ค่าอ้างอิงทั้ง 2 โปรไฟล์แล้ว A เริ่มต้น B สำหรับเทียบ 11 วงจร คงข้อมูลที่ขาดใน Run เก่า | เลือกตู้ตามโหลดและแค็ตตาล็อกจริง ตรวจพื้นที่โมดูลสำรองกับอุปกรณ์ทุกตัว ให้ SLD ตารางโหลด แบบตู้ และ BOQ ตรงกัน | T2 แบบ CAD · E-SLD · หมวด 2 |
| 04 | ติดข้อมูล | ไฟฟ้า • ติดตั้งและบำรุงรักษา | ตำแหน่งแนวราบแก้แล้ว แต่สถานะความสูงยังขาดทั้งหกหลัง ตู้ T2 ยังไม่มีขอบเขตเปิดฝาและพื้นที่ทำงานที่ยืนยันแล้ว | ผูกขนาดตู้กับผนัง ระดับอ้างอิง บานเปิดและพื้นที่ทำงาน ตรวจระยะกับสิ่งกีดขวางและแนวท่อน้ำเหนือแผง | ผลคำนวณ · service_panel_placement |
| 05 | ติดข้อมูล | สุขาภิบาล • เส้นทางสามมิติ | ชุดหกหลัง 165 ช่วงขาดระดับ 636 จุด รวมเส้นข้ามชั้นเชิงสัญลักษณ์ 15 ช่วง ส่วน T2 ไทย 15 ช่วงขาด 59 จุด | แยกแนวราบ แนวดิ่ง และแบบสัญลักษณ์ ยืนยันระดับปลายทาง จุดเปลี่ยนแนว ท้องท่อและความลาด ตรวจ DN100 ที่เคยขาดความลาด 5 ช่วงทีละช่วง เก็บค่าศูนย์จริง | ผลคำนวณ · route_measurements และ mep-open.csv |
| 06 | ติดข้อมูล | โครงสร้างและระบบ • จุดชน | ผลเดิม 42 กลุ่มมีวัตถุทั้งสองฝั่งเพียง 37 กลุ่ม อีก 5 เกี่ยวกับบันได T2 ไม่พบหลักฐานตรวจท่อน้ำกับตู้ครบ | หลัง 03–05 และ 08 ตรวจชนเนื้อวัสดุและระยะใช้งาน แยกกรณีไม่มีวัตถุ ตรวจคาน พื้น ฝ้า รางไฟ ตู้ ปลอกท่อและช่องเปิด ให้ผู้รับผิดชอบอนุมัติการผ่านโครงสร้าง | รายงานตรวจอิสระเดิม · IFC และข้อมูลท่อ T2 |
| 07 | ติดข้อมูล | ประปาและราคา • ปั๊มน้ำ | เลิกใช้ราคา 180 W แทนทุกรุ่นแล้ว T2 ต้องการเบื้องต้น 208.7 W แต่ตัวเทียบเป็น 250 W หกหลังรอราคา 6 แถว · ทวนการส่งต่อกำลังและเฮดแล้ว ยังขาดกราฟรุ่นจริงและราคา · อ้างปั๊ม 250 W หรือ 200 W ในร่าง ต้นทาง C-11 208.7 W ยังต้องทวนจุดทำงาน | แก้การส่งต่อเฮดแล้ว ยังต้องตรวจกราฟอัตราไหลกับเฮด ระบบท่อ จุดใช้งานและกำลังไฟของรุ่นจริง แล้วเทียบ PUMP-CALC ตารางโหลดและ BOQ | T2 · pump_basis และ allowances-local.json · หมวด 3.4 |
| 33 | ปิดแล้ว | BOQ • ภาษีซ้ำเดิม | ตรวจ 35 เล่ม 4,291 สูตร เทียบรายงานเจ้าของบ้าน 7 กรณี และทดลองแก้ใน Excel จริง 35 เล่ม ฐานรวม VAT 7 กรณีและแยก VAT 28 กรณีถูกต้อง | คงราคาอ้างอิงนอกยอด ตรวจข้อ 29–30 ต่อเมื่อได้บัญชีราคาที่ตรงสเปก | issueall2-independent.json · issueall2/excel-edits.json |

### Major

| ข้อ | สถานะ | เรื่อง | สิ่งที่พบ | วิธีปิดและตรวจซ้ำ | หลักฐาน |
|---|---|---|---|---|---|
| 08 | ติดข้อมูล | IFC • ท่อและสุขภัณฑ์ | ตรวจ IFC ที่ดาวน์โหลดใหม่หกหลัง พบ 150 แนวฉายและสุขภัณฑ์รวมจุดระบายน้ำ 50 จุด ตรวจรหัสครบ ส่วนช่วงข้ามชั้นสัญลักษณ์ 15 ช่วงยังไม่เป็นท่อจริง · ทวนกรณี IFC และตัวดูแบบแล้ว ระดับที่ขาดยังไม่ถูกแทนด้วยศูนย์ | ตรวจระดับท่อ 636 จุดและรูปทรงจริงเมื่อมีแหล่งข้อมูล ตรวจระยะใช้งานและปลายทาง | issueall2-cross.json · BIM-MODEL.ifc |
| 09 | ติดข้อมูล | ค่ากลางวิศวกรรม • แหล่งข้อมูล | แก้การใช้แรงดัน L–N และ PF ของแอร์ร่วมกับโหลดไฟฟ้าแล้ว T2 C-09/C-10 ที่ 900 W, PF 0.85 จาก 4.81/4.60 A เหลือ 4.60 A ตรงกันที่ 230 V ตัวนำวงจรย่อย 3/5 มาจากกฎตั้งต้นเมื่อโปรไฟล์ขาดสองช่อง · แยกแหล่งจำนวนตัวนำจากค่าเริ่มต้น โปรไฟล์ หรือโหลดที่ระบุจริงแล้ว · รับหลักอ้างอิงไฟฟ้าสำหรับแบบร่างแล้ว | ให้วิศวกรยืนยันแรงดันจริง ตรวจแหล่งโปรไฟล์และจำนวนตัวนำแยกตามแบบก่อนใช้ก่อสร้าง ห้ามถือค่าเดิม voltage=220 เป็น L–N โดยอัตโนมัติ | 12 ธ.ค. · live-defaults.csv, pre-probe.json, live-probe.json และข้อมูล Neon ที่อ่านไว้ใน central.json · phase28i_1212_2120/landed.json · หมวด 2 |
| 10 | ติดข้อมูล | เปิดงาน • ที่มาค่าและการยืนยัน | รักษาค่าชาร์จรถ 0 kWh/วันทั้ง API และตัวคำนวณโซลาร์ คงสถานะเบื้องต้นของคำตอบลูกค้าและไม่ขอให้ลูกค้ารับรองค่าทางเทคนิค แก้คิววิศวกรให้อ่าน 98 จาก 98 ค่าในสเปกทดสอบพร้อมที่มา เจ้าของลงนามไม่ได้ บุคคลนอกโครงการดูไม่ได้ · ตรวจจอคิวที่เรนเดอร์จากส่วนประกอบจริงแยกจากระบบสิทธิ์ T2 ไทย 78 ค่า ชื่อไม่ซ้ำ แสดง 0.0033 เต็มค่า จอ 390 และ 1180 พิกเซลไม่มีข้อความล้น รอเอกสารมาตรฐานและการรับรองจริง · รับรายการมาตรฐานจากรายงานเป็นฐานร่าง คงการรับรองรายสาขา | ตรวจจอคิววิศวกรกับเอกสารมาตรฐานเต็มฉบับก่อนใช้จริง ไม่ถือการลงนามจำลองเป็นการรับรอง | 13 ธ.ค. · engineer_signoff.py · App.tsx · q13-latest.json ส่วน latestReview · หมวด 5.1 |
| 11 | ปิดแล้ว | เปิดงาน • ค่าปริยายชนกัน | ตัวสร้างสเปกและระบบคำนวณอ่านค่าชุดเดียวกันเมื่อใช้โปรไฟล์บ้านรุ่น 1 ขาดทั้งสองค่าใช้ 2 ชั้น 0 คันเป็นสมมติฐานตามเดิม ข้อมูลนอกโปรไฟล์คง 1 ชั้น 1 คันตามเส้นทางเก่า ค่า 0 คันที่ลูกค้าเลือกยังเป็นข้อมูลลูกค้า | ตรวจทั้งข้อความสั้น สเปกไม่ครบ สเปกเดิมที่ไม่ระบุโปรไฟล์ และการแก้งบภายหลัง รักษาชั้นเดียวและการปฏิเสธที่จอดรถ ห้ามยกค่าตั้งต้นเป็นข้อมูลที่ได้รับการยืนยัน | 12 ธ.ค. · residential_defaults.py, spec_compiler.py, runtime_spec.py และ test_runtime_spec.py · ผลใน live.xml |
| 12 | ปิดแล้ว | ผัง • พื้นที่ดินกับทิศ | 12 × 20 ม. ได้ 60 ตร.ว. แยกที่มาค่าคำนวณกับข้อมูลผู้ใช้ กรณี 61 ตร.ว. หลายตัวเลือกหรือแปลงตัวแอลจะไม่ออกผังจากคำตอบใช่ เลือกแปลงใหม่แล้วความกว้างถนน 6 ม. ไม่ทับหน้ากว้าง 12 ม. อ่านกลับ X3 หน้าบ้านทิศใต้และเก็บมุมเหนือ 0° แยกกัน ยืนยัน 48 ตร.ว. บน 12 × 16 ม. ได้ร่างคงสถานะรอวิศวกร ในแปลงทดสอบ 10 × 20 ม. แก้ป้ายทับและหัวลูกศร SITE-PLAN พิมพ์ทวน A-101 และ SITE-PLAN ใน AutoCAD ถนน 12.50 ม. แยกจากหน้ากว้าง 10 ม. | ปิดเฉพาะการรับข้อมูลและผังเบื้องต้น เขต ถนน ระยะร่นและทิศสำรวจจริงยังรอข้อ 23 | 13 ธ.ค. · test_phase28i_site_validation_workflow.py · q13-latest.json ส่วน latestReview · [ผลพิมพ์ก่อนและหลัง](../../../scratch/p28-closed13-1213/native-site-comparison.json) |
| 13 | ปิดแล้ว | Brief • เปลี่ยนคำตอบ | แก้การยกเลิกหลังคาโรงรถพร้อมเปลี่ยนทรงบ้านและแยกคำปฏิเสธ ทดสอบ 21 ปุ่ม 9 กลุ่ม 32 ทิศทาง ครบทั้ง API 64 ไฟล์และ Chromium 41 รอบ สลับคำตอบ เปิด Brief อีกครั้ง ออกเอกสาร ดาวน์โหลดและเทียบแฮช ตรวจโซลาร์ในเอกสารแล้ว | เมื่อแก้คำถามให้ทวนปุ่มไปกลับและรักษารอบเดิม ห้ามเติมคำตอบโซลาร์ให้เจ้าของ | [ผล API และ browser](../../../scratch/p14-audit-1212/resume1212/q13-latest.json) |
| 14 | ปิดแล้ว | สถาปัตย์และ BOQ • ผนังก่อ | ตรวจปริมาณร่างชุดใหม่ 302 ช่วงใน 11 ชั้นของ T1–T6 และ T2 ไทยเพิ่ม 32 ช่วง คำนวณปริมาตรอิสระจากพิกัดจริงตรงทุกชั้น T2 ไทย 202.552 ตร.ม. เข้าบัญชี 171,764.10 บาท | คงการตรวจวัสดุจริง รายละเอียดเสาเอ็นและรอยต่อไว้ในข้อ 15, 24 ก่อนก่อสร้าง ไม่ขยายผลไปยังผนังรับแรงหรือชนิดอื่น | issueall2-wall-volumes.json · issueall2/T2Thai/BOQ-ARCH.xlsx |
| 15 | ปิดแล้ว | โครงสร้าง • ค่าเดิมและผลหลัก | แยกค่าเดิม V1 ในรายงานและ metadata ของ STR-CALC ให้ยอดหลักใช้ V2 ทวน 7 ชุด 116 ช่วงเสา 150 คาน 66 ฐานกับกริด ระดับ จุดรองรับ ระยะหุ้มและแรงรวม ตรวจ C4 รายฐานถึงมุมรูปและ BOQ-CONC ทดสอบเปลี่ยนมวลพื้นและจุดรองรับคอยล์ร้อน เปิดเอกสารรอบใหม่สองโครงการ | ปิดเฉพาะความตรงกันของผลคำนวณและเอกสาร ปริมาตรปัดรายฐานก่อนรวม ต่างจากปัดครั้งท้ายสูงสุด 0.00015 ลบ.ม. คง 01, 20, 21 สำหรับดิน น้ำหนักจริงรายเครื่องและโครงหลังคา | q13-latest.json · structural · STR-CALC, C3, C4, BOQ-CONC |
| 16 | ปิดแล้ว | โครงสร้างและ BOQ • แบบหล่อ | เทียบ 413 ชิ้นกับขนาดรายชิ้นครบ 7 ชุด คานคอดิน 89 รวมในราคาแล้ว พื้นบนดิน 7 ไม่มีแบบท้องพื้น อีก 317 แสดงปริมาณรอตรวจโดยไม่เพิ่มยอด รหัส พื้นที่หรือยอดกลุ่มขาดห้ามอ้างว่ารวมราคาแล้ว | เปิดชีตขอบเขตงาน BOQ-ARCH หรือหน้าเอกสารสำหรับรอบใหม่ ปิดเฉพาะการวัดและแยกขอบเขต วิธีหล่อหน้างานและราคารวมตามสัญญาอยู่ข้อ 28–29 | q13-latest.json · formwork · BOQ-CONC |
| 17 | ติดข้อมูล | สุขาภิบาล • จุดต่อสุขภัณฑ์ | ขาดหลักฐานผนังหรือพื้นที่รองรับ ตำแหน่งทางออก ระยะติดตั้งและปริมาณเส้นทางที่วัดได้ | ผูกจุดอุปกรณ์กับห้อง ผนัง ช่องบำรุงรักษา และระบบน้ำดี น้ำทิ้ง โสโครก อากาศ ตรวจดักกลิ่น ช่องล้างท่อและปลายทางจริง แยกน้ำร้อนและดับเพลิงตามขอบเขต | T2 แบบ CAD · BOQ-SAN · FIXTURE-SCHEDULE |
| 18 | ติดข้อมูล | ไฟฟ้า • ข้อมูลประกอบ CAD | แยกข้อมูลวงจร ตู้จริง และเส้นด้านผนังแล้ว T2 เดิม 36 เส้นผ่าน เหลือ 3B3 กับ 3B5 ขาดหลักฐาน LP-1 เมื่อสร้างสัญลักษณ์และข้อความซ้ำในหน่วยความจำ ตรวจกลุ่มไฟฟ้าผ่าน 209 ชิ้น · ทวน T2 รอบ 1a1b273d ใน ZIP วิศวกรกับ PDF ตรงทั้ง 8 รายการ ไฟฟ้า 209 วัตถุไม่มีข้อผิดพลาด เหลือข้อมูลติดตั้งข้อ 03–04 | ตรวจ ZIP ใหม่คู่กับ PDF จากรอบเดียวกัน ตรวจการแก้ลิงก์ ผนัง ทิศ ตำแหน่ง และแฮช แล้วตรวจข้อมูลติดตั้งตามข้อ 03–04 ก่อนปิด | t2-linked.json · pdf-dxf-linked.json · test_phase28i_power_xdata.py |
| 19 | ติดข้อมูล | ไฟฟ้า • แสงสว่างและติดตั้ง | วงจร C-01 และ C-02 ขาดข้อมูลโคมและผลความส่องสว่างของห้อง | ยืนยันสเปกโคม ตำแหน่ง ความสูงและสภาพใช้งาน ตรวจเส้นทางเดินสาย รัศมีดัด การลดพิกัด แรงดันตก สายดิน และจุดสวิตช์กับวงเปิดประตูทุกชั้น | calc-local.json · electrical.warnings · E3/E4 |
| 20 | ติดข้อมูล | ปรับอากาศ • รุ่นและโหลด | ตรวจการระบุห้องติดแอร์ 4 กรณีแล้ว ชุดทดสอบเดิมขาดรหัสห้องและชั้น จึงแก้เฉพาะข้อมูลทดสอบ กรณีข้อมูลครบต้องยังได้ 3 ห้อง ข้อมูลขาดให้คงค่าเบื้องต้นเฉพาะ 2 ห้องนอน เมื่อไม่ติดแอร์ได้ 0 วงจร และเมื่อเลือกห้องนั่งเล่นได้ 1 วงจร ตรวจน้ำหนักรวมคอยล์ร้อนจำลองกับจุดรองรับผ่านข้อ 15 · ระบบเตือนเมื่อค่าประสิทธิภาพเบื้องต้นต่ำกว่าค่าในโปรไฟล์ ไม่ใช้ค่าขั้นต่ำแทนกำลังไฟของรุ่นจริง · แยก EER กับ SEER และรุ่นตัวอย่าง 9k–18k BTU | ยังต้องเทียบกำลังเย็น ประสิทธิภาพ รุ่น ราคา โหลด คอยล์ร้อน ระยะซ่อมและแรงบนหลังคารายห้อง 14 แถวในหกหลังยังรอราคา โดย T2 มี 2 แถว ห้ามใช้ราคาต่างขนาดแทน | 12 ธ.ค. · pre_hvac.log, test_orchestrator.py และ live.xml · ราคาตามหลักฐานรุ่นก่อน · หมวด 3.3 |
| 21 | ติดข้อมูล | หลังคา • โครงและน้ำฝน | ไม่มีข้อมูลปิดขอบเขตผืนหลังคา โครงรับแรง และการระบายน้ำครบ | ตรวจทรง ความชัน ขอบเขต จุดรองรับ สมาชิกรับแรง น้ำหนัก รางและทางลงน้ำ ทวนหลังคาระบุเองและช่องท่ออากาศ ตรวจ A7 กับ A6 และ IFC | T2 แบบ CAD · ROOF-PLAN |
| 22 | ติดข้อมูล | หลังคา • เชิงชายและฝ้าชายคา | ยังขาดวัสดุ วิธีติดตั้ง ราคาเชิงชาย และส่วนประกอบฝ้า | ให้รายละเอียดประกอบ แบบขยาย หมวดราคาและการวัดสุทธิอ้างชุดเดียวกัน ป้องกันนับซ้ำกับหลังคา | T2 แบบ CAD · A2/A6/A7 |
| 23 | ติดข้อมูล | ผังบริเวณ • เขต ถนน ระยะร่น | ยังขาดแหล่งความกว้างถนนและแนวเขตจริง การหันหน้าใต้ไม่ยืนยันข้อมูลดังกล่าว | ตรวจโฉนดหรือแบบสำรวจ เขตทาง ทางเข้า ระดับและขอบอาคารตามพื้นที่บังคับใช้ ระบุค่าร่างเป็นสมมติฐาน | T2 แบบ CAD · SITE-PLAN · X3 |
| 24 | ติดข้อมูล | ช่องเปิด • ผนังและวัสดุ | ขนาดและจำนวนบานตรงกันแล้ว แต่รูปตัดยังขาดข้อมูลประกอบ บานห้องน้ำ D03 ยังรอยืนยันวัสดุและราคา · อนุญาต WPC เป็นแบบอ้างอิง D03 แก้ห้องใน BOQ แล้ว รอรายละเอียดจริง | ตรวจวงกบ ธรณี ทับหลัง รอยต่อกับผนังและทิศเปิด เลือกวัสดุจริงก่อนจับราคา ตรวจ A-11, A3/A4, A6, IFC และ BOQ-DW | T2 แบบ CAD · SECTION-A-A และ SECTION-B-B · หมวด 3.2 |
| 25 | ทวนซ้ำ | บันไดและโถง • บ้านสองชั้น | T1, T3–T6 เทียบ IFC 10 ช่วง ลูกตั้งและลูกนอนตรงข้อมูลต้นทาง ตรวจชานพัก 15 แห่งและความสัมพันธ์ช่องเปิดกับพื้นชั้นบน เทียบผิวลูกนอนและชานพักล่างกับคานและพื้น 85 ตำแหน่ง ยังไม่มีค่าระยะเหนือศีรษะครบแนวทั้ง 5 หลัง · ตรวจผิวลูกนอน 75 และชานพัก 15 แห่ง แฮชบันไดตรงกับรอบ IFC ขอบทางเข้าใกล้เสา 5 มม. ที่ T3 C-C3 และ T4/T6 C-A2 ยังขาดท้องโครงจริง | ตรวจผิวสำเร็จ ค่าคลาดเคลื่อน ท้องโครง ราวและแสงกับ A-12/IFC ก่อนรับรอง | q13-latest.json · stairs · issueall2 · resume-1545/stair-nosing.json, landing-approach.json |
| 26 | ปิดแล้ว | รูปบ้าน • หลังคาและโรงรถ | ทวน T1 และ T5 หลังคาหลักปั้นหยา 30 และ 25 องศาแยกจากโรงรถเพิง 5 องศา เงาฉายร่วม 2.5925 ตร.ม. ต่อหลัง คงปริมาณก่อนหักซ้อน T6 ผนังซ่อนหลังคาตรงกับปก รูปด้าน ผังหลังคา และ IFC | คงข้อ 21–22 สำหรับโครงจริง การระบายน้ำ รอยต่อ และส่วนเผื่อ ไม่ใช้พื้นที่ฉายเป็นการหักผืนลาด | roofs-check.json · issueroofs/ |
| 27 | แก้บางส่วน | CAD • ข้อมูลรายแผ่น | แก้ A-000 ให้แจ้งรายการขาด 8 เรื่องตรงทะเบียน แก้ E-101 ตรวจคู่แผ่นภาพรวมและห้องขยาย แต่ผลข้อมูลรายแผ่น T2 ผ่านเฉพาะแปลนฝ้า 1 จาก 10 แผ่น · แยกตัวอย่างสองชั้น cb10d756 พบข้อมูลยังไม่ครบ 11 จาก 12 แผ่น ห้ามรวมกับผล T2 · T2 ไทย v3 เทียบ A2 สี่ทิศกับ DXF ผ่าน 64/64 และมิติ 8/8 ต่างสูงสุด 0.001166 มม. ผ่านรายแผ่นเฉพาะ RCP-F1 · ตรวจรูปด้านจริง 4 ทิศ เหนือ 3 ผนัง 0 ช่องตรงต้นทาง ทดสอบเพิ่มและลบช่องแล้วถูกปฏิเสธ คง CAD รายแผ่น T2 ที่ 1/10 | รอ 03, 18, 21–25 ทวนหลังคา ผังที่ดินและมิติเมื่อมีข้อมูล | paired-check.json · cad-check.json · cad-open.csv · resume-1545/dim-map.json, cad-ink.json, ink-strict.xml · resume-1545/facade.json, od-cad-green.xml |
| 28 | แก้บางส่วน | BOQ • ปริมาณงานขาด | จับคู่ 629 แถวต้นทางของ T1–T6 ครบ เพิ่มงานผิวและหลังคา 30 แถว แยกงานวัดไม่ได้ รอราคา ยกเว้นและนอกขอบเขตในหน้าเอกสารกับ Excel แก้รอยต่อหัวผนัง 3 แถวรอราคาที่เคยหายจากการตรวจยอด จับคู่ตามรหัสต้นทาง เปิด BOQ-ARCH, BOQ-CONC และ OWNER-SUMMARY จากรอบเดียวกัน · รอบใหม่ตรวจเชิงชายตามรูปทรงจริง แยกรอตรวจ ไม่บวกราคา และคงรายการข้อต่อหรืออุปกรณ์แขวนที่จับคู่ไม่ครบไว้ในทะเบียน · ทวนรอบ v3 ทั้ง 629 รหัสและ T2 ไทยแยก 75 รหัส แบบหล่อ 380+33 ชิ้น จับข้อผิดพลาดจำลอง 7 แบบ · D03 ตรวจ ปร.4 ที่สร้างในหน่วยความจำจาก T1–T6 และ T2 ไทย 12 บานตรงห้องและชั้น ไฟล์เดิมคงสภาพ | รอรายละเอียดติดตั้งจริง ข้อต่อ แขวนท่อ ระยะซ้อน เศษ และขอบเขตแบบหล่อที่รวมในราคา | issueall2-independent.json · issueall2-cross.json · latestReview · resume-1545/takeoff-contract.json · resume-1545/continue-1627/door-proof-v3.json |
| 29 | ติดข้อมูล | BOQ • ราคาไม่ครบ | หกหลังรอ 174 แถว T2 ไทยรอ 21 แถว แยกในตารางด้านล่าง · T2 ไทยเทียบ 21 แถว 304,566.63 บาทก่อน VAT เฉพาะ Profile B ตามหมวด 4 ราคายืนยันยังว่าง · เทียบ T2 ผ่าน Excel จริง 132/132 ช่อง 6 ภาคและแก้ค่า 6 กรณี ปร.5 คงยอดเดิม | เฉพาะตัวอย่าง T2 ไทยเทียบครบ 21 แถว รอราคายืนยันตามหน่วยและงวด หกแบบรอ 174 แถวเดิม ต้องทดสอบชุดภูมิภาคต่อ | ปร.4 · allowances-local.json · resume-1545/continue-1627/reference-check.json · continue-1627/round-report.json |
| 30 | ปิดแล้ว | BOQ • ราคาอ้างอิงและรุ่น | ทดสอบเปลี่ยนราคาวัสดุหนึ่งรหัสในบัญชีจำลอง 68 รหัส โครงการและสเปกเดิม ออก Excel 5 เล่มกับ PDF สรุปต่อรอบ ตรวจราคาและรุ่นตรง UI ทั้ง 2 รอบ ส่วนต่างรวม 2,042.75 บาทเฉพาะเล่มคอนกรีต | แก้ราคาใน Excel 10 เล่มแบบไม่บันทึก สูตรถูกและแฮชเดิมคงอยู่ ห้ามใช้ราคา QA แทนราคาจริง | q13-latest.json · priceVersions · issueall2-references.json |
| 31 | ปิดแล้ว | Neon • หน่วยและคำไทย | ตรวจกลับครบ 4,462 รหัส แก้หน่วย 3,997 รหัส รวมม้วน 265 ตัน 70 และถุงละ 100 ก้อนที่ราคาเดิม 168.22 บาท ปรับการอ่านเลขรุ่นถังกับชื่อหลอดไฟที่ขึ้นหลายบรรทัด | ปิดเฉพาะหน่วยและข้อความอ้างอิง ราคาทั้งหมดคงสถานะยังไม่อนุมัติ ห้ามใช้ราคาต่อถุงแทนราคาต่อก้อน | 2026-Q2-v2 · scratch/p28-class-print-1213/catalog-review.json · catalog-typed.log |
| 32 | ติดข้อมูล | Neon • หมวดสินค้าและแหล่งที่มา | จัดกระดาษทราย 8 รหัสและกลุ่ม 15 อีก 68 รหัสเข้า construction_material รอตรวจประเภท เก็บต้นฉบับกำกับ ไม่มีการเปลี่ยนราคาและรหัสทั้ง 4,462 แถว · ทวนราคาทุกรหัสใน Neon แล้ว หมวดที่แก้ 76 รายการยังรอจัดประเภทเฉพาะและตรวจรุ่นตามข้อ 20 · รายงาน 44 รหัสผ่านค่าวัสดุ/แรง/รวม ทวนหน่วย ELEC-LED-12W ก่อนใช้ ไม่ได้ seed | ยืนยันหมวดและข้อมูลราคาใน Neon ต่อรหัส ทวนประสิทธิภาพขั้นต่ำ 11 กับค่าคำนวณเบื้องต้น 10 ตามรุ่นที่เลือก ห้ามอนุมัติจากชื่อหรือหมวดเพียงอย่างเดียว | catalog-review.json · catalog-typed.log · partial14-recheck.log · หมวด 3 และ 6 |
| 34 | แก้บางส่วน | ภาษาและรหัส • ไฟล์ผู้รับ | แก้ตารางเหล็ก สรุปโครงสร้าง เลขอ้างอิงกับชื่อวัสดุฝ้าโรงรถ E3 ข้อความรูปตัดและตารางตู้ไฟพิมพ์ใน AutoCAD ข้อมูลกำกับยังเก็บรหัสเดิม แก้หมวดโหลดจากชนิดวงจรและการพิมพ์ชื่อไทย A3 ทั้ง 1 และ 3 เฟส · แก้ PDF โครงสร้างและคำอธิบายรายการขาด แยกเลขอ้างอิงไปภาคผนวก หน้าบัญชีแสดงชื่อและหน่วยจากต้นฉบับเมื่อรหัส ชื่อ หน่วย หมวด และสาขาตรงกัน · ปก ZIP เพิ่มชื่อผู้รับภาษาไทยและคำเตือนครบสามบทบาท ทวน 6 กรณี ตรวจชุดไฟล์ต่อในรอบถัดมา · เพิ่มคำเตือนไทยคู่ต้นฉบับ A6/A7 ครบ 18 คู่ ตรวจ ZIP เจ้าของและวิศวกร T2 ไทยแล้ว · แก้จำนวนเอกสาร 32 รหัส ข้อความไทย และตรวจ ZIP ก่อนดาวน์โหลด ทดสอบสลับผู้รับและกรณีล็อก | ตรวจภาษาและข้อมูลฉบับจริงหลังรับต้นทางครบและอนุมัติตามสิทธิ์ | scratch/phase28i_1212_2325/accepted/ · verified.json, print-check.json, tests.json · resume-1545/review-th/warning-parity.json · resume-1545/continue-1627/zip-chromium-checked.json |
| 35 | แก้บางส่วน | งานพิมพ์และชุดผู้รับ | AutoCAD Core 2026 เปิดและบันทึกซ้ำครบสี่หมวด แบบพื้นตรวจไม่พบข้อผิดพลาด พิมพ์ครบ 38 แผ่น ขนาดตรง ไม่มีรายงานแทนฟอนต์ แก้หมายเหตุซ้อนใน DXF แผนภาพไฟฟ้าทดสอบ 1 และ 3 เฟสแล้ว ตรวจด้วย Sarabun ของโครงการ ทวนตารางพิมพ์ 255 รูปแบบ ความหนาเส้นตรงกัน ยังต้องทวนการพิมพ์สี · จัดตัวเลขตรงขีดมาตราส่วน 7 ขนาด ตรวจ ZIP ผ่าน 17 ข้อในรอบก่อนแก้ตัวตรวจคู่ไฟล์ ทวนกรณีเอกสารผิด 5 แบบแล้ว · ทวน ZIP วิศวกร 1 ผ่านก่อนแก้ปก สารบัญเดิมตรง 17/17 และ 36/36 ย้ายลายน้ำออกจากหัวกระดาษปกผ่าน PDF/A-2b และตรวจภาพ 6 หน้า · ตรวจปกใหม่ สารบัญ 17/17 และ 36/36 ตรวจ PDF/A-2b ผ่าน 31 รายการ ชุดผู้รับเหมา T2 ล็อก 409 ทดสอบเปิดแยกด้วย fixture 31/31 · พิมพ์ดิจิทัล 9 หน้าขนาดตรงทุกหน้า A7 พบความเข้มลดลง ต้องพิสูจน์สีจริง | ตรวจพิมพ์สีจริง A7/E3/E4 และฉบับขยาย คงล็อกจนลงนามครบ | A-00, A-11, A-12, A-24 · ZIP เจ้าของบ้านและวิศวกร · resume-1545/review-th/pdfa/results.json, contractor-fixture-proof.json · resume-1545/continue-1627/color-fonts/tone.json |
| 36 | ติดข้อมูล | โมเดลและ Viewer | ผ่านการเปิดดู T2 ด้วย Three.js r180 และ Web-IFC 0.0.71 เลือก 20 รหัสผังและทวน 19 GUID จากการเลือกในมุมมอง 3D ทดสอบ 90 เฟรมด้วย SwiftShader · ทดสอบ GTX 1050 แยกรอบจากผลเดิม 90 เฟรม ค่ากลาง 2.1 มิลลิวินาที เปอร์เซ็นไทล์ 95 เท่ากับ 3.1 มิลลิวินาที เลือกผังตรงรหัสและ GUID ครบ 20 รายการ เลือกในโมเดลได้ 13 GUID ไม่ซ้ำ ยังขาดรุ่น Lapin และเกณฑ์ประสิทธิภาพที่อนุมัติ · ได้เป้าหมาย Lapin 0.1.2557 บ้านไม่เกิน 500 nodes เปิดไม่เกิน 5 วินาที หมุนอย่างน้อย 30 FPS แล้ว | ทวน Lapin บนเครื่องเป้าหมายตามข้อ 5.3 และเก็บเวลาและ FPS จริง | T2-IFC-Review.html · ui-test.json · benchmark.json · หมวด 5.3 |
| 37 | ทวนซ้ำ | ระบบและการส่งมอบ | ผ่าน API และทดสอบ Chromium รวม 4 บัญชีจำลอง ตำแหน่ง LP-1 และชุดราคาในแบบชั้นเดียว 3 รอบและสองชั้น 2 รอบคงเดิมเมื่อใช้บัญชีราคาเดียวกัน ทดสอบชุดส่งมอบในเครื่อง 19 รหัสจากรอบเดียวกัน ใช้เอกสารที่สร้างจริงแทนข้อความจำลอง ตรวจสิทธิ์สมาชิก การล็อกชุดผู้รับเหมาก่อนลงนาม การลงนามจำลองครบ 4 สาขาและประวัติทั้งสองชนิด ตรวจ ZIP เจ้าของ 8 รหัส วิศวกร 19 รหัส ผู้รับเหมา 15 รหัส เทียบ SHA-256 กับบัญชีไฟล์และทวนข้อมูลข้ามเอกสารชุดวิศวกรผ่าน · ทวนหลักฐานเก่า Excel 30 คู่และ T2 สองฉบับ v3 LP-1 ตรงกัน (6.610, 9.165) ม. ชุดราคา 57 แถวตรง ยอดก่อนเพิ่ม VAT 406,305.64 บาท · พบคู่ issueb/issuec แล้ว ผลต่าง 22 แถว 3.15 บาทมาจากตำแหน่งตู้เปลี่ยนในวิธีเดิม ปัจจุบันใช้เสาตามชั้นแล้วผลตรงกัน 3 ชุด | ทวนการดาวน์โหลดตามสิทธิ์จริงเมื่อเปิดใช้งาน คงล็อกชุดผู้รับเหมา | LIVE_ACCEPTANCE_TEST_PROTOCOL · ordered/repeat.json · resume-1545/replay-scope.json · resume-1545/continue-1627/legacy-pair.json |
| 38 | ปิดแล้ว | คุณภาพซอร์ส | แก้ข้อผิดพลาดด้านชนิดข้อมูล 4 จุดใน brief_materialization.py ครอบคลุมรายการคุณสมบัติ กรอบที่อาจว่าง ชุดรหัสผนัง และรายการห้องสำหรับตรวจช่องเปิด | คงการตรวจ MyPy และชุดทดสอบเดิม ตรวจผ่าน 4 โมดูลฝั่งระบบและ 4 โมดูลฝั่งภาษาและหน่วยวัด | 12 ธ.ค. · ตรวจในเครื่อง · before_types.log → live_backend.log และ live_ai.log |

### Minor

| ข้อ | สถานะ | เรื่อง | สิ่งที่พบ | วิธีปิดและตรวจซ้ำ | หลักฐาน |
|---|---|---|---|---|---|
| 39 | ปิดแล้ว | คำเตือนและการบันทึกหลักฐาน | แก้เวลาในชุดทดสอบให้ระบุเขตเวลา UTC ก่อนแก้พบ 4 คำเตือนและทดสอบตก 2 ข้อเมื่อบังคับให้คำเตือนเป็นข้อผิดพลาด หลังแก้ชุดล่าสุดไม่มีคำเตือนจาก pytest | คงการตั้งให้คำเตือนเลิกใช้ API ทำให้การทดสอบตก ตรวจชื่อข้อและเก็บหลักฐานแยกรอบ ชุดล่าสุดรวมรายชื่อเดิม 326 ข้อแล้ว | 12 ธ.ค. · ตรวจในเครื่อง · test_runtime_spec.py บรรทัด 49 · before_utc.log → live.xml และ landed.json |
| 40 | ปิดแล้ว | ขอบเขตเอกสารเดิมและภาพ | จำแนกสิ่งที่ระบบส่งมอบ งานตรวจวิศวกรรมที่ยังขาด และภาพตกแต่งแล้ว รวม A-12 สองแผ่นขยายระบบท่อและขอบเขตงานโครงสร้าง | ให้ตรวจข้อวิศวกรรมที่เกี่ยวข้องตามเดิม การทบทวนขอบเขตไม่อนุมัติเอกสารก่อสร้าง | [ผลทบทวนรายรายการ](PHASE28I_DELIVERY_SCOPE_REVIEW_20261213.md) |

## เทียบงานเก่า 4 ระยะ

| แผนเดิม | ขอบเขตตรวจที่ต้องรักษา | ข้อที่ใช้ติดตามต่อ |
|---|---|---|
| ระยะ 1 ผังและความสัมพันธ์อาคาร | กริด ชั้น ห้อง ผนัง การเข้าถึง ทางรถ โถงบันได ตำแหน่งระบบ ความสัมพันธ์แบบและโมเดล | 01, 04–06, 11–17, 23–26 |
| ระยะ 2 วิศวกรรมและเอกสาร | แอร์รายห้อง การชน อุปกรณ์ไฟฟ้า โครงหลังคา เอกสารและ ZIP ชุดทดสอบฐานข้อมูล | 02–08, 14–22, 27–35, 37–39 |
| ระยะ 3 โมเดลและ Brief | บันได เปลือกอาคาร หลังคาสองสาย ภาพสามมิติและตัวเลือกแก้ไข | 08–13, 21–26, 36–37 |
| ระยะ 4 แบบพิมพ์ | แปลน รูปด้าน รูปตัด หลังคา แนวท่อ ไฟฟ้า ปก ตารางช่องเปิด บันไดและรายละเอียดมาตรฐาน | 18–19, 21–27, 34–36, 40 |

รายงานเดิมแบ่ง 13 + 6 + 4 + 4 กลุ่มงาน ตารางนี้ผูกตามหัวข้อ ไม่ถือว่าตรวจรับรายข้อเดิมทั้งหมดบนซอร์สใหม่ การเทียบกับโครงการตัวอย่างเป็นรายการพิจารณา ความต้องการเพิ่มเติมต้องแยกจากข้อบกพร่องที่ตรวจพบแล้ว

## จุดติดขัดของ CAD ที่ต้องแก้จากต้นทาง

ผล T2 ไทยจากไฟล์ DXF คู่กับ PDF แปลนในรอบเดียวกันพบ 10 แผ่น ผ่านเฉพาะ RCP-F1 ที่ระดับเกณฑ์ในเครื่อง อีก 9 แผ่นเป็นชื่อชุดเดียวกับ T2 ในตารางประวัติ ชุดเก่าหกหลังไม่ผ่าน 54 จาก 70 แผ่น ไม่รวม 9 แผ่นรอบใหม่เพิ่มเข้าไป

| แผ่นที่ยังไม่ผ่านใน T2 | จำนวน | ข้อที่ทวนก่อนออกใหม่ |
|---|---:|---|
| E-SLD | 1 | 02–04, 18–19 |
| ROOF-PLAN | 1 | 21–22, 26 |
| SITE-PLAN | 1 | 12, 23 |
| SECTION-A-A, SECTION-B-B | 2 | 15, 21, 24–25 |
| ELEV-SOUTH, ELEV-NORTH, ELEV-WEST, ELEV-EAST | 4 | 21–26 |

### เงื่อนไขที่ปิดกั้นการส่งจริง 19 รายการในไฟล์ CAD ของ T2

| หลักฐานที่ขาด | จำนวน | ข้อ |
|---|---:|---|
| ความกว้างถนนและรายละเอียดประกอบช่องเปิดในรูปตัด | 2 | 23, 24 |
| วัสดุและการยึดเชิงชาย ราคากับหมวด BOQ ของเชิงชาย | 2 | 22 |
| โครงหลังคา ขอบเขตผืนหลังคา การระบายน้ำและส่วนประกอบฝ้าชายคา | 4 | 21, 22 |
| ชนิดและขั้วเมน พิกัดบัส ช่องใช้งาน โมดูล ผังตู้ | 6 | 03 |
| เส้นทางถอดปริมาณ จุดรองรับสุขภัณฑ์ จุดต่อและระยะติดตั้ง | 4 | 05, 17 |
| ผลโครงสร้างยังอยู่ขั้นต้น | 1 | 01, 15 |
| **รวม** | **19** | ครบตาม engineering_gaps.json |

ตัวตรวจการเชื่อมข้อมูลแปลนบางส่วนผ่าน แต่ผลรวมคู่แบบยังตกจากเกณฑ์รายแผ่นและข้อมูลไฟฟ้าเพิ่มเติม การเปิดด้วยตัวอ่าน DXF ไม่พบข้อผิดพลาดทั้ง 5 ไฟล์ และทั้ง 5 ใช้หน่วยมิลลิเมตร ยังไม่ได้รับรองการแก้แบบใน AutoCAD หรือความครบถ้วนของแบบวิศวกรรม

## ทะเบียนปริมาณและราคา

| รายการที่มีแถวแล้วแต่ยังไม่มีราคา | ชุดหกหลัง | T2 ภาษาไทย | สิ่งที่ต้องยืนยัน |
|---|---:|---:|---|
| อุปกรณ์ป้องกัน RCBO | 96 | 11 | ขั้ว ชนิด พิกัด และราคา |
| เหล็กเสริม | 22 | 3 | RB9, DB12, DB16 เกรดและหน่วยราคา |
| ฉาบและทาสี | 22 | 2 | พื้นที่สุทธิ วัสดุ ค่าแรงภายในและภายนอก |
| เครื่องปรับอากาศ | 14 | 2 | ขนาดรายห้องและประสิทธิภาพ |
| วัสดุมุงหลังคา | 8 | 1 | วัสดุ พื้นที่สุทธิ ตัวคูณเผื่อ |
| ประตูห้องน้ำ | 6 | 1 | ชนิดบาน วงกบ และอุปกรณ์ |
| ปั๊มน้ำ | 6 | 1 | รุ่นและจุดทำงาน |
| **รวม** | **174** | **21** | สองคอลัมน์เป็นคนละชุด ห้ามบวกกัน |

- T2 ไทยมี 77 แถวใน ปร.4 ตรงราคากลางเบื้องต้น 56 แถวจาก 18 รหัส อีก 21 แถวไม่เข้ายอดราคา ราคาตัวอย่าง 9 แถวพอเทียบเบื้องต้นได้ อีก 12 แถวต่างสเปก ผลเพิ่มจากราคาตัวอย่างเป็น 0 บาท
- ยอดเฉพาะที่มีราคา 234,541.54 บาท มีฐานที่รวมภาษีแล้ว 18,780.00 บาท คำนวณตามสูตรในไฟล์ (234,541.54 − 18,780.00) × 7% ได้ 15,103.31 บาทหลังปัดเศษ รวม 249,644.85 บาท ตรงกันใน ปร.5 รวมทั้งบ้านและรายงานเจ้าของบ้านหน้า 3 ห้ามใช้เป็นราคาทั้งหลัง
- ประวัตินับเฉพาะเหล็ก 22 แถว ต่อมาพบ 52 แถว และหลังหยุดแทนราคาผิดสเปก ชุดหกหลังมี 174 แถว ใช้จำนวนล่าสุดตามรอบ จำนวนนี้ไม่ครอบคลุมงานที่ยังไม่ถูกสร้างแถว
- บัญชีชั่วคราว 68 รายการตรงกับข้อมูลในเครื่องตามฟิลด์ที่เทียบ บัญชีวัสดุ 4,462 รายการพบหน่วยต่าง 46 รายการ แยกเป็นก้อน 44 ท่อน 1 และหน่วยต่อร้อย 1 ราคาเท่ากันในกลุ่มดังกล่าว ตรวจตามรหัสและระดับความละเอียดที่ใช้เทียบเท่านั้น ไม่มีการเขียนฐานข้อมูลส่วนกลาง

## งานที่มีหลักฐานแล้วและห้ามเปิดแก้ซ้ำโดยไร้เหตุ

| ส่วนงาน | ขอบเขตที่ยืนยันได้ | สิ่งที่ยังต้องระวัง |
|---|---|---|
| อ่านข้อความไทย | สร้าง T2 จากข้อความเดียวได้ 1 ชั้น 2 ห้องนอน 1 ห้องน้ำ 3 คน รถ 1 คัน 60 ตร.ว. งบ 1.8 ล้านบาท จั่ว 25 องศา | การทดสอบกรอกตรงครบ 16 ฟิลด์ไม่ได้ครอบคลุมข้อความสั้น การเปลี่ยนคำตอบ หรือค่าหายทุกแบบ |
| ความต้องการน้ำ | T2 คำนวณได้ 600 ลิตรต่อวัน สำรอง 720 ลิตร และเสนอถัง 1,000 ลิตร | อยู่ในขอบเขตโปรไฟล์แบบร่าง ยังต้องตรวจหน้างานและรุ่นอุปกรณ์ |
| โครงสร้าง | หกหลังมีเสารวม 108 ตำแหน่ง ฐานราก 58 ฐานรองรับ 60 ตำแหน่ง แยกค่าดินสมมติและรักษาข้อมูลฐานร่วมแล้ว | ตรวจตำแหน่งไม่เท่ากับรับรองกำลังและสภาพดิน |
| รายงานโครงสร้าง T2 | หน้าแรกระบุ 1 ชั้น กำกับค่า V1 เป็นค่าเดิม และให้ยึดหัวข้อ 6 เป็นหลัก คอนกรีตฐานราก V2 ตรง ปร.4 | อย่ารวมปริมาตร V1 กับ V2 ตรวจจุดอ่านค่าเก่าตามข้อ 15 |
| อุปกรณ์และช่องเปิด | RCBO ทั้ง 96 วงจรตรงชนิดและพิกัดในบัญชีชุดหกหลัง ช่องเปิดจริง 112 บานตรงกัน T2 ไทยมี 14 บาน อีกหนึ่งช่องเป็นด้านเปิดโรงรถ | รอราคาและรายละเอียดประกอบบาน |
| งานท่อและไฟฟ้า | ชุดก่อนหน้าผ่านแบบขยาย 17 จาก 17 กรอบ ป้องกันระยะสัญลักษณ์เข้า BOQ แล้ว ตรวจเอกสาร E3 ทั้งหกหลังพบเลขอ้างอิงรอบทุกหน้า | ตรวจระดับจริงและความอ่านง่ายในฉบับสุดท้าย |
| ไฟล์ T2 ไทย | PDF 19 ฉบับ 43 หน้า ผ่าน PDF/A-2b, Excel 10 เล่ม, IFC 1, ZIP แบบ CAD 1, AutoLISP 1 รวม 32 รายการ สูตร BOQ 481 ช่องตรงค่าที่บันทึก | การสแกนไม่พบรูปแบบอักขระเสียที่ตรวจ ยังมีศัพท์เทคนิคและคำขอข้อมูลตามข้อ 34 |
| เอกสารผู้รับ | เจ้าของบ้าน 17 รายการ วิศวกร 36 รายการตามสารบัญที่แตกไฟล์ CAD แล้ว ตรวจแฮชตรง ปกสารบัญปรับตามผู้รับ ชุดผู้รับเหมาถูกล็อก 409 เพราะยังลงนามไม่ครบ | จำนวนรายการสารบัญต่างจากจำนวนไฟล์จริงใน ZIP ไม่ต้องปลดล็อกเพื่อให้การทดสอบผ่าน |
| โมเดล | สร้าง IFC T2 เดิมซ้ำได้ตรงทุกไบต์ ส่งแนวฉายท่อและกรอบอุปกรณ์เพิ่ม 20 รายการ ทวนใน Three.js แล้ว | ยังขาดระดับ รูปทรงจริง และการตรวจบนเครื่องปลายทาง |

## คำถามที่ต้องส่งให้ผู้รับผิดชอบ

| ผู้ให้ข้อมูล | สิ่งที่ต้องตัดสินหรือส่งมอบ | งานที่รอ |
|---|---|---|
| เจ้าของโครงการและผู้สำรวจ | มีรูปแปลง แนวถนน ทิศจริง จุดอ้างอิงระดับและจุดเชื่อมท่อสาธารณะหรือไม่ | 05, 12, 23 |
| วิศวกรโครงสร้าง | ผลสำรวจดินและเกณฑ์ตรวจฐานราก โครงหลังคา น้ำหนักเครื่องและช่องเจาะอ้างเอกสารรุ่นใด | 01, 06, 15–16, 21 |
| วิศวกรไฟฟ้าและผู้จำหน่าย | มีแบบตู้พร้อมรุ่น ขนาด อุปกรณ์ภายใน ข้อมูลติดตั้งและทะเบียนโคมใดให้ใช้อ้างอิง | 02–04, 18–19 |
| วิศวกรสุขาภิบาล | จุดรับและปล่อยน้ำ ระดับปลายทาง จุดต่ออุปกรณ์และรุ่นปั๊มที่มีข้อมูลสมรรถนะคืออะไร | 05–08, 17 |
| สถาปนิกและผู้ประมาณราคา | ยืนยันระบบผนัง บานเปียก วัสดุหลังคา ขอบเขตแบบหล่อ แหล่งราคา จังหวัด เดือน และฐานภาษีใด | 14, 16, 20–24, 28–33 |

## หลักฐานและขอบเขตการรับรอง

### 2026-12-12 22:33:40 ICT · ส่งต่องานเก้าระบบ · IFC และการทดสอบ Viewer รอบ T2

**FAIL — คงข้อจำกัดการใช้ก่อสร้าง** ปิดอาการข้อมูลสุขาภิบาลไม่เข้ารายการ IFC และการขาดผลทดสอบ Three.js เฉพาะ T2 ในเครื่อง ทะเบียนรวม 40 ข้อค้าง 37 ข้อ รวม Critical 8 ข้อ ข้อ 08 และ 36 แก้บางส่วนตามขอบเขต
- เวลาเข้าไฟล์จริง 22:27:17 น. ฐาน Git 069fdff6ba14145368bdab12fc8c5606b6ae2668 ตรวจ 1,312 รายการ SHA-256 `7206500879a3bfd3f8b7f5b1f1242d7863b985bf6a969153edd485996612d4fc` แก้ 6 ไฟล์เดิม เพิ่มโมดูลและชุดทดสอบรวม 2 ไฟล์ เก็บต้นฉบับที่ D:/Linux_Work/SCAFFOLD/scratch/phase28i_1212_2207/backup/
- ทดสอบจริง 837 และ 247 รวม 1,084 รายชื่อไม่ซ้ำ ไม่มีข้ามหรือคำเตือนจาก pytest ผ่าน Ruff 8 ไฟล์ MyPy 5 โมดูล และ git diff --check ชุดเดิมคง 53 รายชื่อที่ยังไม่ได้รัน
- ทวน T2 ไทย 850695eb-0cc6-46bb-8d1b-f5665cecc366 ด้วยข้อมูลที่ตรึงไว้ ไม่ได้สร้าง DesignRun ใหม่หรือแก้ ZIP เดิม IFC4 ผ่านการตรวจ schema และ EXPRESS รหัสเดิม 439 ค่าคงอยู่ครบ เพิ่ม 15 แนวท่อและ 5 รายการอุปกรณ์ในผัง ตรวจครบ 59 จุด ไม่มีการเดา Z หรือสร้างปริมาตรจริงให้ชน
- เปิดตรวจ Three.js r180 และ Web-IFC 0.0.71 ด้วย SwiftShader เลือก 20 รหัสบนผังครบ ภาพตัดและเลือก 3D ใช้งานได้ ทดสอบ 90 เฟรม มัธยฐาน 48.45 ms และ P95 57.2 ms รวมเวลาอ่านพิกเซล ไม่รับรองผล GPU จริงหรือ Lapin
- หยุดเฉพาะส่วนที่รอคำตอบตามคำสั่งล่าสุด คงดินสมมติ ตู้ขาด 6 ค่า ระดับท่อขาด 59 จุด การชน ผนังขาดชนิด 32 ช่วง CAD ไม่ผ่าน 9 แผ่นและราคาไม่ครบ 21 แถว ไม่แตะ Neon, commit, push หรือ deploy
- รายงาน `D:/Linux_Work/SCAFFOLD_canvas_detail/src/docs/outputs/PHASE28I_T2_IFC_QA_20261212_2207.md` เปิดไฟล์ `D:/Linux_Work/SCAFFOLD_canvas_detail/scratch/p14-audit-1212/resume1212/T2-IFC-QA-2207/T2-IFC-Review.html` มี IFC ตรวจพิกัดและตาราง 20 แถวในแฟ้มเดียวกัน
- หลักฐาน `D:/Linux_Work/SCAFFOLD/scratch/phase28i_1212_2207/closed-software.json` การตรวจผ่าน API ใช้การจำลองอ่านข้อมูลรอบเดิมในหน่วยความจำ ถัดไปทวนฐานทดสอบจริงและปลายทางเมื่อพร้อม คงการอัปเดตทุก 20 นาทีระหว่างทำงาน

### 2026-12-12 22:00:12 ICT · ส่งต่อหลังแก้ซอร์สและทวนแบบไฟฟ้า

**FAIL — ยังไม่พร้อมใช้ก่อสร้าง** ค้าง 37 ข้อ รวม Critical 8 ข้อ ปิดเฉพาะ 11, 38, 39
- ผลล่าสุดแทนผลระหว่างทางด้านล่าง ข้อ 09, 10, 18, 31, 32 แก้บางส่วน ข้อ 33 ตรวจเลขคณิตจากงานเดิม ข้อ 39 ทวนเพิ่มโดยแก้เครื่องหมาย async ของ test_design_runs.py เฉพาะชุด async
- ซอร์สจริง 10 ไฟล์เดิมและ 3 ไฟล์ทดสอบใหม่ ตรวจบัญชี 1,310 ไฟล์ SHA-256 `5df6ac1e884509da8c4647a321e66bef5082c4081f9d50e3e5e31eee88543587` ฐาน Git `069fdff6ba14145368bdab12fc8c5606b6ae2668`
- ผ่าน 967 ข้อไม่ซ้ำ ไม่มีข้ามหรือคำเตือนจาก pytest ชุดหลัก 720 บวก 247 จากชุดเดิม 300 ตรวจ Ruff 12 ไฟล์ MyPy 8 โมดูล และ git diff --check สำหรับซอร์สที่แก้ผ่าน
- เหลือ 53 ข้อใน gates-300.json ได้แก่ Brief ใช้ฐานทดสอบ 30, Excel และอุปกรณ์ 11, CAD คู่ PDF 2, ZIP 10 ห้ามนับผลเดิมมารวม ตรวจ T2 ใหม่ก่อนขยาย T1 และ T3–T6
- ข้อ 18 ป้ายและสัญลักษณ์ LP-1 ใช้แฮช Drawing Set เส้นด้านผนัง 36 เส้นต้องผูกกับวัตถุจริง ตรวจทวน 209 วัตถุในหน่วยความจำ ผ่านเฉพาะสัญญาข้อมูลไฟฟ้า ไม่แก้ ZIP ต้นฉบับ
- ไม่มีการสร้างรอบออกแบบใหม่ ฐานดินสมมติ ตู้ขาด 6 ค่า ขาดระดับท่อ 59 จุด CAD เดิมไม่ผ่าน 9 จาก 10 แผ่น ราคา T2 ไทย 249,644.85 บาทเฉพาะส่วนที่คิดได้ ยังมี 21 แถวรอราคาและงานก่อผนังที่ขาด
- ถัดไปทวนข้อ 12–14 และข้อ 27 พร้อมติดตามข้อมูลหน้างาน คงการกันค่าที่ยังไม่มีผู้ตรวจยืนยัน ห้ามนำไปอนุมัติก่อสร้าง
- รายงาน `D:/Linux_Work/SCAFFOLD_canvas_detail/src/docs/outputs/PHASE28I_BIM_AUDIT_20261212_2120.md` มีตาราง 40 ข้อและ 21 แถวรอราคา หลักฐาน `D:/Linux_Work/SCAFFOLD/scratch/phase28i_1212_2120/cad-landed.json` เก็บต้นฉบับใน backup/ ไม่มีการเขียน Neon, commit, push หรือ deploy

### 2026-12-12 21:43:23 ICT · ตรวจซอร์สจริงรอบไฟฟ้าและบัญชีราคา

**FAIL — ยังไม่พร้อมใช้ก่อสร้าง** ค้าง 37 ข้อ รวม Critical 8 ข้อ คงสถานะปิดเฉพาะ 11, 38, 39
- ปรับ 09, 10, 31, 32 บางส่วน ตรวจเลขคณิตข้อ 33 บนผลส่งออกเก่า ไม่มีการเขียน Neon, commit, push หรือ deploy
- ฐาน 069fdff6ba14145368bdab12fc8c5606b6ae2668 ตรวจ 1,309 ไฟล์ SHA256 `11344d9eb6b5df289040ca5bb284698fd4bce62a6a41170dc56810e2e92247e3` แก้จริง 7 ไฟล์เดิมและเพิ่มชุดทดสอบ 2 ไฟล์ ผ่าน 695/695 รวมชื่อเดิม 594 ข้อ ไม่ข้าม Ruff 8 ไฟล์ MyPy 6 ไฟล์และ git diff --check ผ่าน
- ใช้ Python 3.11.9 ทดสอบออฟไลน์ ไม่เปิดฐานข้อมูล ทวนโหลดจากข้อมูลตรึงของ T2 ไทย 850695eb-0cc6-46bb-8d1b-f5665cecc366 ทั้งโปรไฟล์เดิมกับสำเนา central.json กระแสเมนยังเป็น 46.95 A ตรวจครบ 11 วงจรที่นับได้
- คงยอด T2 ไทย 249,644.85 บาทเฉพาะส่วนมีราคา 56/77 แถว รออีก 21 แถว ไม่มีการสร้าง Run ใหม่ ยังไม่ได้รันชุด 300 ข้อที่รวม CAD และ ZIP บนซอร์สนี้
- หลักฐาน `D:/Linux_Work/SCAFFOLD/scratch/phase28i_1212_2120/` ดู landed.json, actual.xml, applied.json, rerun-t2.log, export-checks.json, catalog-ledger.csv และ boq-verified.json เก็บไฟล์ก่อนแก้ใน backup/
- ถัดไป ตรวจข้อ 18 แยกเส้นด้านผนัง ตู้ LP-1 และวงจร พร้อมทดสอบลิงก์ขาด รอข้อมูลดิน ตู้ และระดับท่อ

**12 ธันวาคม 2569 · 19:55 น. เวลาไทย · ตรวจในเครื่อง** ปิดข้อ 11 และแก้บางส่วนในข้อ 09 กับ 20

- ตรวจในเครื่อง 594/594 ข้อ ไม่ข้ามและไม่มีคำเตือนจาก pytest รวมชื่อเดิม 519 ข้อแล้ว ตรวจ MyPy 6 โมดูล, Ruff 8 ไฟล์และ git diff --check ผ่าน
- เทียบ 293 แถวตามชื่อกับไฟล์ตั้งต้นรุ่น 011 และ 018 รวมข้อมูลเฉพาะวิศวกร 98 แถว ตรวจค่า หน่วย สิทธิ์ ประเภท และการส่งเข้าสเปก ตรงทั้งหมด ยังไม่ได้รับรองแหล่งอ้างอิงมาตรฐานฉบับเต็มหรือยืนยันการใช้งานทุกฟิลด์ปลายทาง
- ค่าตั้งต้นเฮดปั๊ม 20 ม. เป็นสมมติฐานของโครงการ ค่าที่กรอกเองยังต้องให้วิศวกรทวน โปรไฟล์ทดสอบที่ตั้ง 24 ม. ยังใช้ 24 ม. ไม่ผูกกับการอนุมัติรุ่นหรือราคา
- ตรวจแฮช 1,307 รายการ รวมโมดูลค่ากลางใหม่ หลักฐานอยู่ที่ `D:/Linux_Work/SCAFFOLD/scratch/t2_1212_1945/scratch/` ดู landed.json, live.xml, live-defaults.csv และ approved-source.diff
- อ่าน Neon อย่างเดียว ไม่มีการแก้ฐานข้อมูล ไม่สร้างรอบออกแบบหรือเอกสารใหม่ ยังไม่ได้รันชุด 300 ข้อที่รวม CAD และ ZIP บนซอร์สนี้

### หลักฐานก่อนแก้ค่ากลาง

**12 ธันวาคม 2569 · 19:42 น. เวลาไทย · ตรวจซอร์สในเครื่อง** ปิด 38 และ 39 แก้ข้อ 12 เฉพาะส่วนพื้นที่ดิน

- ผ่าน 519/519 ข้อ ไม่มีข้าม ไม่มีคำเตือนจาก pytest ตรวจชื่อครบทั้ง 326 ข้อเดิมแล้ว ไม่นับผลสำเนาทดสอบซ้ำ ตรวจ MyPy 8 โมดูล, Ruff 8 ไฟล์และ git diff --check ผ่าน
- ทวนข้อความ 5 แบบ ข้อมูล T2 ที่ระบุ 60 ตร.ว. ทั้งไทยและอังกฤษ แบบที่ให้เฉพาะพื้นที่ และแบบไม่มีข้อมูลที่ดินคงผลเดิม ส่วนแบบที่ให้ 12 × 20 เมตรอย่างเดียวเปลี่ยนเฉพาะพื้นที่จาก 80 เป็น 60 ตร.ว. ในชุดค่าที่ตรวจ
- แก้ไฟล์จริง 8 ไฟล์ ตรวจค่าแฮชต้นทาง 1,306 รายการ แฟ้มหลักฐานอยู่ที่ `D:/Linux_Work/SCAFFOLD/scratch/t2_1212_1931/scratch/` ดู landed.json, approved-source.diff, live.xml, precheck.json และ actualcheck.json
- ไม่ได้สร้างรอบออกแบบหรือชุดเอกสารใหม่ ไม่ได้รันชุด 300 ข้อบนซอร์สนี้ ผลด้านล่างเป็นหลักฐานรุ่นก่อน ต้องทดสอบใหม่เมื่อตรวจรับแบบ ห้ามใช้ผลเก่ารับรองซอร์สปัจจุบัน

### ประวัติก่อนแก้ซอร์สรอบนี้

**เวลา 19:18 น. วันที่ 12 ธันวาคม 2569 ตามเวลาไทย** ปิดฐานทดสอบชั่วคราวแล้ว ไม่มีการแก้ฐานข้อมูล Neon ไม่มีการส่งโค้ดขึ้นระบบหรือเผยแพร่ซอฟต์แวร์ในรอบนี้

- ตรวจรายชื่อเดิม 300/300 ข้อครบแบบไม่ซ้ำ ประกอบด้วย 260 + 28 + CAD 2 + ZIP 10 ใช้ผลหลังเตรียมฐานทดสอบสำเร็จ รอบแรก 111 ข้อติดตารางสิทธิ์ที่ยังไม่มี จึงไม่นับรอบนั้น
- รอบก่อนแก้ 326 ข้อผ่าน มีคำเตือน 4 รายการและ MyPy พบ 4 จุด ดูผลหลังแก้ที่ข้อ 38–39
- ผลตรวจไฟล์ซอร์สตรงชุดทดสอบ 1,306 ไฟล์ เทียบฐานก่อนหน้าเปลี่ยน 5 ไฟล์ ได้แก่ brief_contract.py, runtime_spec.py, brief_materialization.py, design_runs.py และ test_runtime_spec.py เป็นผลต่างจากจุดรับช่วง ไม่ใช่ผลต่างทั้งหมดจาก Git
- ใช้ฐาน Git `069fdff6ba14145368bdab12fc8c5606b6ae2668` สาขา `codex/phase28-engineer-ready-cad` ห้ามลงแพตช์เก่าซ้ำ ห้ามใช้ผลคนละรอบรับรองร่วมกัน
- ชุดตรวจเดิม `D:/Linux_Work/SCAFFOLD_canvas_detail/scratch/p14-audit-1212/resume1212/` ใช้ `closeout/crosscheck-checked.json` และ `closeout/issuechecked/` สำหรับหกหลัง 90 ไฟล์ ชุดนั้นไม่มี DXF ใหม่ ประวัติ CAD ใช้ `ordered/cad-open.csv` แยกต่างหาก
- รหัสต้นของรอบหกหลังตามลำดับ T1–T6 คือ `dcf25c2b`, `15c7c040`, `638794a4`, `656ecd14`, `b5d9d830`, `7d689831` จำนวนแถวรอราคาคือ 31, 21, 30, 30, 32, 30 ตามลำดับ ห้ามใช้จำนวนจากคนละแฟ้มแทนกัน
- **T2 ภาษาไทย** ใช้รอบ `850695eb-0cc6-46bb-8d1b-f5665cecc366` เท่านั้น ฐานหลักฐานอยู่ที่ `D:/Linux_Work/SCAFFOLD/scratch/t2_1212_1814/scratch/` ตรวจด้วย `verify_t2.py` แบบอ่านอย่างเดียว ดู `landed-t2.json` และหลักฐาน XML แยกชุด
- ไฟล์ส่งออกอยู่ใน `thai_run/T2Thai/` เทียบ `all-exports.json`, `crosscheck-local.json`, `price-check.json`, `field-check.json`, `readability.json`, `paired-check.json`, `xdata-audit.json` และ `FLR-PLAN-DXF.zip` ภายใน `proofs/engineering_gaps.json` และ `proofs/drawing_sheet_scorecards.json`
- เอกสารย้อนรอยใน `D:/Linux_Work/SCAFFOLD/src/docs/outputs/` ใช้รายงาน PHASE_1_4_INDEPENDENT_AUDIT_20261212 และ PHASE_1_4_NEON_AND_BRIEF_AUDIT_20261212 ร่วมกับประวัติ Phase 1–4 ที่แนบมา 5 ไฟล์ เนื้อหารายงานตรวจซ้ำกัน 2 ไฟล์นับครั้งเดียว ข้อกล่าวถึงงานก่อนหน้าต้องตรวจตามรุ่นที่ระบุเสมอ

**เกณฑ์ปิดทะเบียน** เมื่อปิดแต่ละข้อ ให้บันทึกผู้ตรวจ วันที่ รุ่นซอร์ส เลขรอบ และหลักฐานผลจริงไว้ในแถวนั้น คงรายการที่พิสูจน์แล้วไว้เป็นกรณีป้องกันการเกิดซ้ำ กรณีไม่เกี่ยวข้องให้ระบุเหตุผลแยกจากผลผ่าน ห้ามลดเกณฑ์เดิมเพื่อให้ได้ผลผ่านรวม การตรวจในเอกสารนี้ยังไม่ใช่การรับรองมาตรฐานก่อสร้างหรือใบอนุญาต
