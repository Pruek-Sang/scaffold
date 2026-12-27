# SCAFFOLD Phase 1–4 · Checkpoint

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

## BLOCKED · RF05 #131 C038 + #138 · 2026-12-17 22:41 ICT

[Active evidence and remaining gates](../../../src/docs/outputs/ACTIVE_RELAY_BOARD.md#rf05-handoff) · [Full 7/7](https://app.circleci.com/workflow/98041729-a460-46aa-a140-2d7fee196c20) on main `81aaef7d`. Imported #131 software receipt. Fast 325, Full 2059, ROUND 45, Vitest 201, Chromium 16 and isolated gateway 92 passed. Reviewed 16 matched backend views on four controls and four drafts. HIP draft soil, vent and supply endpoints align in plan. VENT-10 and other XYZ checks lack Z. Keep selected envelopes. Resolve HIP head details, load path, site soil, roof reactions and drainage. Verify actual pipe levels, wall penetrations, ODs and clearances including VENT-10. Review all calibrated views and four project Runs by ID. Finish C038-C046 and #138 gates. No deployment. Keep 9/15 tickets and 37/61 original tasks.

### History · RF05 before push · 2026-12-17 19:54 ICT

[Local walkthrough](../../../src/docs/outputs/RF05_C038_LOCAL_WALKTHROUGH_20261217.md) · [Active board](../../../src/docs/outputs/ACTIVE_RELAY_BOARD.md#rf05-handoff) · [owner_handoff.local_checkpoint](../../../src/docs/outputs/ACTIVE_RELAY_BOARD.json)

Source `f80f8f1e..a69411e7` on main, local commits only. Four archived Runs show 46/74 beam weights inconsistent with final section dimensions. Review the 8 three-bar sections separately. Check wall support and footing reactions, price the pilot frames before owner selection and keep four new Runs apart from the originals. Neither the revised code nor the 515 XY pairs have a new verification result. No push, sync, Live or deploy. CircleCI only after authorization. Counts stay at 9/15 and 37/61.

## OPEN · #131 RF05 · 2026-12-17 12:57 ICT

Read the [active #131 handoff](../../../src/docs/outputs/ACTIVE_RELAY_BOARD.md#rf05-handoff) and owner_handoff in ACTIVE_RELAY_BOARD.json. Begin C038 with prior evidence. Use #138 pilot frames for four new runs before RF05 closure. Preserve all four prior runs. The 974 plan overlaps group into 515 pairs, with zero verified XYZ comparisons in the baseline. Full 56 and the two successful post-closeout workflows 57 and 58 cover #136 and #137 only. Use CircleCI for automated work. DXF export stays available outside test and closure scope. No local tests, Cloud Build, production or Live requested.

## PASS · 2026-12-17 ICT · #136 Lean and #137 CircleCI DONE

[Main Full 56](https://app.circleci.com/workflow/2973da37-4e8e-4eb4-8b43-531983ac7d57) at 1c229195, 7/7 jobs. Receipts in scratch/ci/receipts/136.json and 137.json. Verified Fast 306, Full 2021, ROUND 45, Vitest 201 and browser 16. Two-house isolated gateway 92/92. Preserve the recovery archive in .tmp/lean-136-1217/. Current active queue and original failures are on ACTIVE_RELAY_BOARD.md. Keep DXF export callable and outside automated test and closure scope. Prior instructions below are historical where superseded.

#131 remains open. Follow #138 for MUJI/HIP proportions and recheck both hands before RF05 closure. The original queue stays at 7/12 and 37/61. No production, visual, engineering or construction approval.

## #137 DONE · 2026-12-17 ICT · Supersedes older local test instructions

All automated verification runs on CircleCI only, including scoped checks and lint. No local test execution, including the old Full command. Run four Fast groups per push. Request four separate Full + ROUND groups once on main when required before closure. Import a successful CircleCI Full receipt for the tested source. See SCAFFOLD_CIRCLECI_REGRESSION_HANDOFF.md and the active relay board. The 66b8c0f3 receipt is historical. Keep #131 open until its engineering workflow and source gates pass. This status supersedes the earlier IN PROGRESS heading in the CircleCI guide.
Live is for explicit document and 2D correctness checks. Require visual inspection of 3D and prompt-driven room edits with before/after evidence. Defer Live A/B until the spec is stable and the visual evidence is recorded. No production or Cloud Build triggers in this change.

## PASS · Local regression #131 · 2026-12-17 02:40 ICT · GitHub #131–138 OPEN

อ่าน [บอร์ดกลางฉบับรวม](../../../src/docs/outputs/ACTIVE_RELAY_BOARD.md) ก่อนบันทึกเก่าด้านล่าง ใช้ `D:/Linux_Work/SCAFFOLD_canvas_detail` บน `main` 66b8c0f3 และซิงก์เฉพาะ `codex/phase28-engineer-ready-cad` เว้นสาขาอื่นทั้งหมด ไม่ force-push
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

## RF05 #131 · 2026-12-16 19:18 ICT · BLOCKED_GIT_INDEX · พร้อมเริ่มงานในเครื่องที่เขียน Git ได้

- scratch/rf05-1215/check-1216/Resume-RF05.cmd ใช้จาก checkout เดิมสำหรับ commit เฉพาะ 15 ไฟล์ที่ผ่านการตรวจและเริ่ม Full --ticket 131 หนึ่งครั้ง เมื่อมีสิทธิ์ปกติในเครื่อง บันทึกผลที่ full-c046/ ไม่สั่งปิดใบ ไม่ push หรือ deploy ห้ามรันซ้ำระหว่างงาน
- ตรวจสิทธิ์ 2026-12-16 19:18 ICT · #131 OPEN บน GitHub ทั้งสองสาขา d08236a9 · main ในเครื่อง aeef0c6c ดัชนีว่าง SHA 15/15 และฐานทดสอบผ่าน · git add --dry-run สร้าง index.lock ไม่ได้ ไม่มีล็อกค้าง · Git HTTPS 443 ยังเชื่อมไม่ได้ · ยังไม่มี Full รอบ C046 ห้ามใช้ใบรับผลเก่า · ดู RF05_C046_HANDOFF.md ในโฟลเดอร์เดียวกับตัวเริ่มงาน

## RF05 #131 · 2026-12-16 18:57 ICT · C042–C046 · LOCAL PASS / BLOCKED_GIT_INDEX

- ปิดจริงถึง #130 เท่านั้น 7/12 ใบ · 37/61 งานย่อย · รับช่วงจาก scratch/rf05-1215/check-1216/RF05_C046_HANDOFF.md และ RF05-C042-C046-evidence.json ในโฟลเดอร์เดียวกัน ใช้ผลเดิมที่ตรงแฮชและแก้รายการค้างตามบอร์ดก่อนตรวจซ้ำ
- ต้นทาง main aeef0c6c + diff 15 ไฟล์ C042–C046 รวมแก้ตู้ DIN เดิม · C043 รักษา ID และสถานะ Solar ปฏิเสธชั่วโมงขัดกัน 12/12 · C044 ตรวจ 23,518 คู่ XY ซ้อน 974 คู่ รอ Z ไม่สรุปชน 3D · C045–046 เทียบ 404 รายการ ราคาเบื้องต้น 256 รอราคา 148 ไม่แก้ยอด
- ผ่านชุดที่ได้รับผลกระทบ 487/487, CI controls 21/21, Ruff, MyPy, Vitest 249, Chromium 16, Fast 306 · ยังไม่มี Full/ROUND ของ diff นี้ ใบรับผล aeef0c6c ใช้ปิดไม่ได้ ไม่ได้ Push, Live หรือ Deploy
- ขั้นถัดไปแก้สิทธิ์เขียนดัชนี Git ของ linked worktree แล้ว commit เฉพาะ 15 ไฟล์ตาม C042-C046-files.json ก่อน Full --ticket 131 ผ่าน gate เดิม ห้ามใช้รายชื่อ 6 ไฟล์เก่าหรือ apply แพตช์ซ้ำ เก็บ #132 study2 ตามลำดับ
- PRELIMINARY / NOT FOR CONSTRUCTION — ต้องให้วิศวกรตรวจสอบและลงนามก่อนก่อสร้าง

## RF05 #131 · 2026-12-16 18:29 ICT · BLOCKED_GIT_INDEX · main aeef0c6c + diff C042

- ปิดถึง #130 รวม 7/12 และ 37/61 เท่านั้น · C042 แก้แล้วในเครื่อง ยังไม่มี Commit, Push, CircleCI ของ diff ใหม่หรือ Live · ดู scratch/rf05-1215/check-1216/RF05_C042_HANDOFF.md และ C042-evidence.json ในโฟลเดอร์เดียวกัน
- ก่อนแก้ aeef0c6c รอบ full-ledger จบ exit 0 ตรวจใบรับผลแล้ว Vitest 249, Chromium 16, Fast 295, Full 2,235, ROUND 55/66 มี 11 known และ 0 new สำเนา full-ledger/receipt-131.json · ห้ามใช้ปิด source หลังแก้
- หลังแก้ ตรวจความกว้างอุปกรณ์ตามรหัสรุ่นและพื้นที่สำรอง แยกจากขั้วและช่องตู้ ผล 27/27 เจาะจง, 382/382 ชุดระบบ, ตัวตรวจ CI 21/21, Ruff และ MyPy ผ่าน · fast-c042 ผ่าน 249/249, 16/16, 295/295 · เพิ่มชุดทดสอบไฟฟ้า 2 โมดูลเข้า Full
- ตรวจ 64 ไฟล์เก่าจาก 4 Run · โมเดลวงจรและตารางตู้ตรง CAD ทั้งสี่ชุด ค่ากับสูตร 38 แผ่น LOAD-SCHEDULE ตรงเดิม ทะเบียนรวม 16 ไฟล์ต่อ Run แฮชเดียวกันแต่ไม่สามารถสร้างทะเบียนทั้งชุดซ้ำจากข้อมูลออฟไลน์ที่ไม่มี geometry จาก DB หลัง rollback · ท่อ 134 แนวขาด XYZ และ 148/404 รายการไม่มีราคา
- ขั้นถัดไปต้องเขียน Git metadata ที่ D:/Linux_Work/SCAFFOLD/.git ได้ ระบบอนุมัติปฏิเสธการยกระดับสิทธิ์สำหรับ git add ดัชนียังว่าง Git HTTPS ไป GitHub 443 ไม่สำเร็จ ทั้งสองสาขาบน GitHub ตรวจล่าสุด d08236a9 · commit เฉพาะ source 6 ไฟล์ตาม C042-evidence.json ก่อน Full --ticket 131 แล้วตรวจใบรับผลตาม gate · แพตช์ C042-widths.patch สำรอง diff ปัจจุบัน ห้าม apply ซ้ำ ห้าม stage รวมเอกสาร PHASE28I เก่าทั้งสองฉบับ
- #132 C047 รอตามลำดับ เก็บ study2 และ Lapin recovery เดิม ภาพ 0/12 · ซอฟต์แวร์เดิม 40/40 หลักฐานก่อสร้าง 13/40 · CircleCI เท่านั้น งด Live และ Deploy
- PRELIMINARY / NOT FOR CONSTRUCTION — ต้องให้วิศวกรตรวจสอบและลงนามก่อนก่อสร้าง

## RF05 #131 · 2026-12-16 18:26 ICT · C042 · LOCAL · ปิดบน GitHub ถึง #130

- aeef0c6c รอบ full-ledger จบ 18:18 ICT · 249/249 Vitest, 16/16 Chromium, 295/295 Fast, 2235/2235 Full, 55/66 ROUND · 11 known, 0 new, solar ผ่าน ตรวจแฮชและเก็บใบรับผลเดิมไว้ที่ scratch/rf05-1215/check-1216/full-ledger/receipt-131.json ใช้ปิด diff ใหม่ไม่ได้
- แก้ C042 ใน working tree แล้ว ตรวจอุปกรณ์ตาม ID รุ่น ความกว้างและพื้นที่สำรอง กรณี UNIT 19 วงจร 28 + 8 = 36M แยกจากตู้จริง ไม่แก้ BOQ หรือเลือกตู้แทน HIP · ก่อนแก้ 18 FAIL / 4 PASS หลังแก้เจาะจง 27/27 ชุดไฟฟ้าและระบบ 382/382 และตัวตรวจ CI 21/21 ผ่าน Ruff และ MyPy 2 โมดูลผ่าน · ดู scratch/rf05-1215/c042-width-*.xml และ check-1216/C042-compliance.png
- Git เขียน D:/Linux_Work/SCAFFOLD/.git/worktrees/SCAFFOLD_canvas_detail/index.lock ไม่ได้ การขอเพิ่มสิทธิ์ถูกปฏิเสธ เครือข่าย GitHub 443 ใช้ไม่ได้ ต้องใช้ workspace เดิมที่เขียนดัชนีและเชื่อมต่อ GitHub ได้ · ห้าม Stage ทั้งหมด ห้ามข้าม gate และห้ามใช้ใบรับผล aeef0c6c หลังเปลี่ยน source
- รอผล check-1216/fast-c042 · เมื่อพร้อม commit เฉพาะ source 6 ไฟล์ แล้วทำ regression.py full --ticket 131 ใหม่นับรวมชุดไฟฟ้า 2 ไฟล์ใน Full ตรวจ XML, ROUND, ใบรับผลและทั้งสองสาขาก่อนปิด #131 · #132 เปิดค้างที่ C047 และภาพ 0/12 คงไฟล์ทดลองและ Lapin recovery เดิม · งด Live และ Deploy
- PRELIMINARY / NOT FOR CONSTRUCTION — ต้องให้วิศวกรตรวจสอบและลงนามก่อนก่อสร้าง

## RF05 #131 · 2026-12-16 18:18 ICT · main aeef0c6c · Full exit 0 · ตรวจ XML และ round-verdict ก่อนปิด · verified receipt, pending owner workflow and closure

vitest 249/249, smoke 16/16, fast 295/295, full 2235/2235, round 55/66 · scratch/rf05-1215/check-1216/full-ledger.log, full-ledger.exit, full-ledger/*.xml · local PG 55826 PID 15364 เฉพาะรอบนี้ ตรวจ 0 clients เมื่อชุดทดสอบสิ้นสุด · ห้าม stage เอกสาร PHASE28I เก่า 2 ฉบับ · CircleCI only

## RF05 #131 · 2026-12-16 18:06 ICT · main aeef0c6c · Full PID 18404 · ห้ามรันซ้ำหรือแก้ source

vitest 249/249, smoke 16/16, fast 295/295, full 2235/2235 · scratch/rf05-1215/check-1216/full-ledger.log, full-ledger.exit, full-ledger/*.xml · local PG 55826 PID 15364 เฉพาะรอบนี้ ตรวจ 0 clients เมื่อชุดทดสอบสิ้นสุด · ห้าม stage เอกสาร PHASE28I เก่า 2 ฉบับ · CircleCI only

## RF05 #131 · 2026-12-16 17:51 ICT · main aeef0c6c · Full PID 18404 · ห้ามรันซ้ำหรือแก้ source

vitest 249/249, smoke 16/16, fast 295/295, full 2235/2235 · scratch/rf05-1215/check-1216/full-ledger.log, full-ledger.exit, full-ledger/*.xml · local PG 55826 PID 15364 เฉพาะรอบนี้ ตรวจ 0 clients เมื่อชุดทดสอบสิ้นสุด · ห้าม stage เอกสาร PHASE28I เก่า 2 ฉบับ · CircleCI only

## RF05 #131 · 2026-12-16 17:37 ICT · main aeef0c6c · Full PID 18404 · ห้ามรันซ้ำหรือแก้ source

vitest 249/249, smoke 16/16, fast 295/295 · scratch/rf05-1215/check-1216/full-ledger.log, full-ledger.exit, full-ledger/*.xml · local PG 55826 PID 15364 เฉพาะรอบนี้ ตรวจ 0 clients เมื่อชุดทดสอบสิ้นสุด · ห้าม stage เอกสาร PHASE28I เก่า 2 ฉบับ · CircleCI only

## RF05 #131 · 2026-12-16 17:22 ICT · main aeef0c6c · Full PID 18404 · ห้ามรันซ้ำหรือแก้ source

vitest 249/249, smoke 16/16, fast 295/295 · scratch/rf05-1215/check-1216/full-ledger.log, full-ledger.exit, full-ledger/*.xml · local PG 55826 PID 15364 เฉพาะรอบนี้ ตรวจ 0 clients เมื่อชุดทดสอบสิ้นสุด · ห้าม stage เอกสาร PHASE28I เก่า 2 ฉบับ · CircleCI only

## RF05 #131 · 2026-12-16 17:08 ICT · main aeef0c6c · Full PID 18404 · ห้ามรันซ้ำหรือแก้ source

vitest 249/249, smoke 16/16, fast 295/295 · scratch/rf05-1215/check-1216/full-ledger.log, full-ledger.exit, full-ledger/*.xml · local PG 55826 PID 15364 เฉพาะรอบนี้ ตรวจ 0 clients เมื่อชุดทดสอบสิ้นสุด · ห้าม stage เอกสาร PHASE28I เก่า 2 ฉบับ · CircleCI only

## RF05 #131 · 2026-12-16 16:54 ICT · main aeef0c6c · Full PID 18404 · ห้ามรันซ้ำหรือแก้ source

vitest 249/249, smoke 16/16, fast 295/295 · scratch/rf05-1215/check-1216/full-ledger.log, full-ledger.exit, full-ledger/*.xml · local PG 55826 PID 15364 เฉพาะรอบนี้ ตรวจ 0 clients เมื่อชุดทดสอบสิ้นสุด · ห้าม stage เอกสาร PHASE28I เก่า 2 ฉบับ · CircleCI only

## RF05 #131 · 2026-12-16 16:39 ICT · main aeef0c6c · Full PID 18404 · ห้ามรันซ้ำหรือแก้ source

vitest 249/249, smoke 16/16, fast 295/295 · scratch/rf05-1215/check-1216/full-ledger.log, full-ledger.exit, full-ledger/*.xml · local PG 55826 PID 15364 เฉพาะรอบนี้ ตรวจ 0 clients เมื่อชุดทดสอบสิ้นสุด · ห้าม stage เอกสาร PHASE28I เก่า 2 ฉบับ · CircleCI only

## RF05 #131 · 2026-12-16 16:25 ICT · main aeef0c6c · Full PID 18404 · ห้ามรันซ้ำหรือแก้ source

vitest 249/249, smoke 16/16, fast 295/295 · scratch/rf05-1215/check-1216/full-ledger.log, full-ledger.exit, full-ledger/*.xml · local PG 55826 PID 15364 เฉพาะรอบนี้ ตรวจ 0 clients เมื่อชุดทดสอบสิ้นสุด · ห้าม stage เอกสาร PHASE28I เก่า 2 ฉบับ · CircleCI only

## RF05 #131 · 2026-12-16 16:10 ICT · main aeef0c6c · Full PID 18404 · ห้ามรันซ้ำหรือแก้ source

vitest 249/249, smoke 16/16, fast 295/295 · scratch/rf05-1215/check-1216/full-ledger.log, full-ledger.exit, full-ledger/*.xml · local PG 55826 PID 15364 เฉพาะรอบนี้ ตรวจ 0 clients เมื่อชุดทดสอบสิ้นสุด · ห้าม stage เอกสาร PHASE28I เก่า 2 ฉบับ · CircleCI only

## RF06 #132 · 2026-12-16 17:43 ICT · FAIL_REFERENCE_MATCH · 0/12 · main aeef0c6c

- ปิดถึง #130 · 7/12 และ 37/61 เท่านั้น #131–135 OPEN · ยังไม่มีผลสรุป Full หรือ ROUND ยืนยัน · ยังไม่มี receipt #131 · ไม่มีการตั้งเวลา push อัตโนมัติ · ตรวจ full-ledger.exit, XML, round-verdict.json และ receipt 131 ก่อนปิด ห้ามเริ่มซ้ำหรือใช้ full-lane เดิม
- เปิด http://127.0.0.1:4198/ หรือ scratch/rf05-1215/check-1216/visual-qa-1216/study2/START_HERE.html · HANDOFF.md และ review-proof.json · เว็บ SHA 096751a6203b2793076f231f7b29cee308bf0b7760b8a39e82d2827493f14943 · แยกจากเว็บผลิตจริงและ Text to Anything
- MUJI/HIP 4 Run · 42 แผ่น · HTTP/file 98 คู่ FAIL 57 พิกเซลเกินเกณฑ์ใน HIP ขวา มุมกระจก ต่างสูงสุด 7/255 หลังรอให้กล้องนิ่ง เก็บผลแรกใน parity-first.json · 58.21–60.05 FPS เปิดปิด 20 รอบ คืน context 18/18 แต่ยังไม่รับรอง zero leak หรือ Lapin Desktop FPS
- โรงรถแยกชั้นซ่อนได้ MUJI 1 คัน HIP 2 คันทั้งสองฝั่ง · WCS แผนผังตรวจผนัง/ไฟฟ้า 484 ID ผ่านตำแหน่ง 376 ขาด Z 108 · 3D คลิกผนังตัวอย่างกลับแผนผังได้ ไม่ใช่ Canvas จริง · ดู _review/wcs.json และ parking.json
- หลัง #131 แก้ C047–C051 ตาม HANDOFF.md เตรียมต้นทาง HIP ช่องบันได ระดับฝ้า ปีกทางเข้า ช่องเปิดและหลังคาซ้อน ก่อนตรวจวัสดุ แสง และ 10 แบบที่เหลือ ทวน Lapin Host แยก ห้ามแตะ recovery · งด deploy · CircleCI เท่านั้น
- HIP พื้นชั้น 2 ใน preview_renderer.py:438 ทับช่อง 9.1602 ตร.ม. แก้ในตัวดูและ GLB ตรวจเท่านั้น ทวน IFC/แปลน 106.3173 ตร.ม. สองฝั่ง ไฟล์ GLB เดิม SHA ตรง 4/4 ห้ามลด BOQ จากข้อผิดพลาดการแสดงผล 404 ปริมาณ 256 มีราคาชั่วคราว 148 รอราคา 134 แนวท่อไม่มี XYZ ครบ ยังไม่รับรองชน
- ตรวจเพิ่ม 17:11 ICT · ledger-scope-1216 และ ledger-prechange-1216 พบ Phase27G [True] ข้อมูลไม่พอเหมือนกัน test_phase27g_mep_contract.py:2089 ใช้แบบทดสอบ 3P 19 วงจร 36 ช่อง odd_even_per_pole, electrical_models.py:649 เก็บ slot/row/side/phase, schedule_generator.py:1314–1318 ระบุ NEEDS_DATA เมื่อมี module_capacity ในทางเดินนี้ ต้องออกแบบช่องรับหลักฐานรุ่นและความกว้างรายอุปกรณ์แล้วทวนความจุจริงก่อนทำให้กรณีบวกผ่าน คงผลลบเมื่อขาดหลักฐาน ห้ามใช้ DIN 1P ของ MUJI ทดแทน
- PRELIMINARY / NOT FOR CONSTRUCTION — ต้องให้วิศวกรตรวจสอบและลงนามก่อนก่อสร้าง

## RF05 #131 · 2026-12-16 16:08 ICT · main aeef0c6c · HANDOFF · Full ยังทำงาน ห้ามเริ่มซ้ำ

[RF06 STUDY 2] **FAIL ภาพ #132 · 0/12 รับรอง** · #130 CLOSED · #131 OPEN รอ Full และ ROUND · #132 OPEN. ให้ใช้ภาพใหม่ใน `scratch\rf05-1215\check-1216\visual-qa-1216\study2` แทนตัวอย่างเก่าที่ถูกปฏิเสธ เปิด `SCAFFOLD_RF06.html` ผ่าน Chrome/Edge เลือก MUJI/HIP ซ้ายขวา เทียบ Ref หมุน ซูม และปิด “ทดลองรูปทรงตาม Ref” เพื่อดูทรงจาก Run. อ่าน `HANDOFF.md` และดู `six-orbit.png` ที่โฟลเดอร์เดียวกัน. แบบเสนอแยกจาก CAD/BOQ/GLB ไม่มีการนำเข้า source ระหว่าง Full.
- รอบจริงเริ่ม 15:27 ICT · PID 18404, worker 2164 · Vitest 249/249, Chromium 16/16, Fast 295/295. ดู `scratch\rf05-1215\check-1216/full-ledger.log`, `full-ledger.exit`, `full-ledger/*.xml`, `full-ledger/round-verdict.json`, `scratch/ci/receipts/131.json`. ห้ามใช้ full-lane เดิมปิดงาน. ทดสอบเฉพาะ PG 127.0.0.1:55826/scaffold_ci (15364).
- ยืนยันไฟล์ GLB เท่าเดิม 4/4 · Web 54.5–60.1 FPS · Lapin Host 0.1.3269 แยกตรวจครบ 4 IFC แต่ชนิดชิ้นงานไม่ตรง. คำสั่งล่าสุด ใช้ Host แยกเท่านั้น ห้ามย้ายหรือแก้ไฟล์กู้คืน Desktop. PRELIMINARY / NOT FOR CONSTRUCTION · หลักฐานก่อสร้าง 13/40.

## RF05 #131 · 2026-12-16 15:56 ICT · main aeef0c6c · Full PID 18404 · ห้ามรันซ้ำหรือแก้ source

vitest 249/249, smoke 16/16, fast 295/295 · scratch/rf05-1215/check-1216/full-ledger.log, full-ledger.exit, full-ledger/*.xml · local PG 55826 PID 15364 เฉพาะรอบนี้ ตรวจ 0 clients เมื่อชุดทดสอบสิ้นสุด · ห้าม stage เอกสาร PHASE28I เก่า 2 ฉบับ · CircleCI only

## RF05 #131 · 2026-12-16 15:41 ICT · main aeef0c6c · Full PID 18404 · ห้ามรันซ้ำหรือแก้ source

vitest 249/249, smoke 16/16, fast 295/295 · scratch/rf05-1215/check-1216/full-ledger.log, full-ledger.exit, full-ledger/*.xml · local PG 55826 PID 15364 เฉพาะรอบนี้ ตรวจ 0 clients เมื่อชุดทดสอบสิ้นสุด · ห้าม stage เอกสาร PHASE28I เก่า 2 ฉบับ · CircleCI only

## RF05 #131 · 2026-12-16 15:35 ICT · main aeef0c6c · Full PID 18404 กำลังทำงาน ห้ามแก้ source หรือรันซ้ำ

ตรวจ full-ledger.log และ full-ledger/*.xml ใน scratch/rf05-1215/check-1216 · Vitest 249/249, smoke 16/16, fast 295/295 ผ่านแล้ว รอ full และ ROUND. เช็ก full-ledger.exit, round-verdict.json, scratch/ci/receipts/131.json และ fingerprint ใน full-ledger-pids.json ก่อนปิด. PostgreSQL 55826 PID 15364 เฉพาะเครื่อง. ชุดเสริม Phase27G raster [True] ตกที่ LOAD-SCHEDULE ด้วยค่าความกว้างอุปกรณ์ไม่ครบทั้ง d08236a9 และ aeef0c6c ตรวจเทียบแล้ว. ห้ามลดเกณฑ์. ยังไม่ push. CircleCI only.
ตรวจภาพจริง 4 Design Runs · scratch/rf05-1215/check-1216/visual-qa-1216/proof.json รวมหลักฐาน 79 ไฟล์, SCAFFOLD_Visual_QA.pdf หน้า 2 และ 6 เทียบ Ref, SCAFFOLD_RF06.html ตัวดูออฟไลน์, SCAFFOLD_SN-201_SN-301.pdf ชุดแยกชั้นล่าง, entry-proof.json เห็นบานประตู 684/684 จุด. ภาพรวมยัง FAIL เพราะรูปทรงเฉลียง MUJI และหลังคาซ้อน/ระเบียง HIP ไม่ตรง. rf06-visual.patch เฉพาะ preview ผ่าน git apply --check, TypeScript และ 5/5 Vitest แยกแล้ว ยังไม่รวม source. รอปิด #131 ก่อนเริ่มรวม #132. คงเอกสารประวัติสองฉบับนอก index. PRELIMINARY ONLY.

## RF05 #131 · 2026-12-16 15:27 ICT · main aeef0c6c · Full PID 18404 · ห้ามรันซ้ำหรือแก้ source

รอ XML · scratch/rf05-1215/check-1216/full-ledger.log, full-ledger.exit, full-ledger/*.xml · local PG 55826 PID 15364 เฉพาะรอบนี้ ตรวจ 0 clients เมื่อชุดทดสอบสิ้นสุด · ห้าม stage เอกสาร PHASE28I เก่า 2 ฉบับ · CircleCI only
รอบ d08236a9 จบ 15:17 ICT ด้วย exit 1 · Vitest 249, smoke 16, fast 295, full 2234 ผ่านครบ · ROUND 54/66 (11 known, 1 new solar). สลับกลุ่มสุขภัณฑ์ 13 จุดแล้วได้ hash เดิมและ hash ผิดทั้งสองค่าตรง XML. แก้ house_source_ledger เรียงตาม frozen schedule, เก็บรายการซ้ำ, ขยับจริง 0.01 m ยังเปลี่ยน hash. solar-order-1216 ผ่าน 1/1, Ruff และ mypy ผ่าน. ชุดเสริม ledger-scope-1216 ผ่าน 207/208. Phase27G raster [True] ล้มเพราะ LOAD-SCHEDULE ระบุข้อมูลความกว้างอุปกรณ์ไม่ครบ แม้มีผังช่องตู้ 36M. คงเกณฑ์จริง ห้ามแก้แบบให้แสดง PASS เทียม. ดู ledger-prechange-1216 และ ledger-scope-1216 ที่ scratch/rf05-1215.
Visual check #132 เปิดภาพแปลนและรูปจริง MUJI/HIP ซ้ายขวา, offline Three.js 4 runs × 8 ด้านพร้อมกลับจุดเริ่ม. PBR และเงาเป็น preview เท่านั้น GLB SHA เท่าเดิมทั้งสี่. ยังไม่ตรง Ref โดยเฉพาะเฉลียง MUJI หลังคาและระเบียง HIP. ชุด SN-201/301 เป็น review แยก 8 หน้า ไม่ได้แก้ CAD ต้นฉบับ. ข้อมูล 3D ท่อขาด Z, จำนวน BOQ ต่อแบบ 50/86 และ 78/116 มีราคา. ดู check-1216/visual-qa-1216. NO construction release. #130 closed · #131 OPEN · #132 pending.

## RF05 #131 · 2026-12-16 15:17 ICT · main d08236a9 · จบรอบด้วย exit 1

Full #131 ที่ scratch/rf05-1215/check-1216/full-lane.log · vitest 249/249, smoke 16/16, fast 295/295, full 2234/2234, round 54/66 · อ่าน XML และ round-verdict ก่อนปิด ตรวจ PostgreSQL 55826 PID 15364 ก่อนหยุด คงสองเอกสารประวัตินอก index ใช้ CircleCI เท่านั้น

## RF05 #131 · 2026-12-16 15:06 ICT · main d08236a9 · กำลังทดสอบ

Full #131 ที่ scratch/rf05-1215/check-1216/full-lane.log · vitest 249/249, smoke 16/16, fast 295/295, full 2234/2234 · อ่าน XML และ round-verdict ก่อนปิด ตรวจ PostgreSQL 55826 PID 15364 ก่อนหยุด คงสองเอกสารประวัตินอก index ใช้ CircleCI เท่านั้น

## RF05 #131 · 2026-12-16 14:51 ICT · main d08236a9 · กำลังทดสอบ

Full #131 ที่ scratch/rf05-1215/check-1216/full-lane.log · vitest 249/249, smoke 16/16, fast 295/295, full 2234/2234 · อ่าน XML และ round-verdict ก่อนปิด ตรวจ PostgreSQL 55826 PID 15364 ก่อนหยุด คงสองเอกสารประวัตินอก index ใช้ CircleCI เท่านั้น

## RF05 #131 · 2026-12-16 14:37 ICT · main d08236a9 · กำลังทดสอบ

Full #131 ที่ scratch/rf05-1215/check-1216/full-lane.log · vitest 249/249, smoke 16/16, fast 295/295 · อ่าน XML และ round-verdict ก่อนปิด ตรวจ PostgreSQL 55826 PID 15364 ก่อนหยุด คงสองเอกสารประวัตินอก index ใช้ CircleCI เท่านั้น

## RF05 #131 · 2026-12-16 14:22 ICT · main d08236a9 · กำลังทดสอบ

Full #131 ที่ scratch/rf05-1215/check-1216/full-lane.log · vitest 249/249, smoke 16/16, fast 295/295 · อ่าน XML และ round-verdict ก่อนปิด ตรวจ PostgreSQL 55826 PID 15364 ก่อนหยุด คงสองเอกสารประวัตินอก index ใช้ CircleCI เท่านั้น

## RF05 #131 · 2026-12-16 14:07 ICT · main d08236a9 · กำลังทดสอบ

Full #131 ที่ scratch/rf05-1215/check-1216/full-lane.log · vitest 249/249, smoke 16/16, fast 295/295 · อ่าน XML และ round-verdict ก่อนปิด ตรวจ PostgreSQL 55826 PID 15364 ก่อนหยุด คงสองเอกสารประวัตินอก index ใช้ CircleCI เท่านั้น

## RF05 #131 · 2026-12-16 13:53 ICT · main d08236a9 · กำลังทดสอบ

Full #131 ที่ scratch/rf05-1215/check-1216/full-lane.log · vitest 249/249, smoke 16/16, fast 295/295 · อ่าน XML และ round-verdict ก่อนปิด ตรวจ PostgreSQL 55826 PID 15364 ก่อนหยุด คงสองเอกสารประวัตินอก index ใช้ CircleCI เท่านั้น

## RF05 #131 · 2026-12-16 13:38 ICT · main d08236a9 · กำลังทดสอบ

Full #131 ที่ scratch/rf05-1215/check-1216/full-lane.log · vitest 249/249, smoke 16/16, fast 295/295 · อ่าน XML และ round-verdict ก่อนปิด ตรวจ PostgreSQL 55826 PID 15364 ก่อนหยุด คงสองเอกสารประวัตินอก index ใช้ CircleCI เท่านั้น

## RF05 #131 · 2026-12-16 13:33 ICT · IN PROGRESS

d08236a9 · Local visual baseline ระหว่าง Full #131 · เกณฑ์ถาวรอยู่ใน ACTIVE_RELAY_BOARD ทั้งสองไฟล์

- เทียบ Run ID, รหัสบ้าน, การกลับผัง, SHA ของ Ref และไฟล์ส่งออกจริง 64/64 กับ 4 Run เดิมครบ (scratch/rf05-1215/check-1216/visual-source-links.json) ตรวจ ID ต้นทางผนัง MUJI 40/ด้าน HIP 78/ด้าน รวม 236 รายการ ระยะตั้งฉากจากแกนผนัง Web ถึงจุดปลายต้นทางสูงสุด 0 มม. ตามความละเอียดที่บันทึก นี่ตรวจเฉพาะแนวแกนและความครอบคลุม ID ยังไม่รับรองปลายผนัง ช่องเปิด IFC หรือภาพรวม
- เปิดภาพ Ref ทั้ง 12 และเทียบภาพ Web จาก Viewer.tsx ใน Chromium เครื่องนี้กับ A-201, A-401, HIP A-202 ทั้งสองด้าน พบภาพเปิดสูง ฐานรากลอยพ้นพื้น ขาดวัสดุและรายละเอียดด้านหน้า ตำแหน่งโรงจอดกลับด้านถูก แต่ภาพแทรกสุขาภิบาลใช้ Y เพิ่มลง ขัดกับแปลนหันเหนือขึ้น (MUJI อุปกรณ์ Y 11.825–12.866 ม. อยู่ด้านท้าย) ก่อนผ่าน #132 ให้ตรวจแกนภาพแทรกกับ CAD โดยคงพิกัดต้นทางจริง สถานะภาพ 0/12 ทั้งสอง pilot ต้องปรับ อีก 10 รอตรวจ
- Excel เปิดอ่านอย่างเดียว 40 ไฟล์ ตัวอย่างพิมพ์ 268 หน้า ตรวจโปรแกรมไม่พบหน้าว่าง ข้อความเกินขอบหน้าหรือรหัสผิดพลาดที่ค้นหา เปิดดูภาพตัวอย่างจริงพบ ปร.4 BOQ-ARCH/CONC/DW/SAN ทั้ง 4 Run รวม 16 ไฟล์ ย่ออักษรส่วนใหญ่หน้าแรกเหลือ 3.48 pt ใน Excel บนเครื่องนี้ (PDF 792 × 612 pt) เพราะคอลัมน์กว้างมากแต่บังคับพอดี 1 หน้า ควรตรวจแบบพิมพ์ A4 อีกครั้ง ต่างจากตัวเลขสูตร C046
- ทดลองเฉพาะในหน่วยความจำกับ BOQ-ARCH/SAN ผังปกติทั้งสองหลัง ปรับความกว้าง A:J เป็น 8/33/12/8/13/13/13/13/13/38 ตัดบรรทัด ปรับความสูงตามเนื้อหา พิมพ์หัวแถว 7 ซ้ำ ขอบซ้ายขวา 24 pt ได้ 7.92 pt และไม่พบ ### ไฟล์ต้นฉบับ SHA คงเดิม ยังไม่ใช่การแก้ generator หรืออนุมัติภาพ ดู rendered/close-left-BOQ-ARCH-print-test.png และ excel-paper-check.json ในโฟลเดอร์เดียวกัน ห้ามเหมาผลโปรแกรมเป็นการตรวจละเอียดด้วยตาครบ 268 หน้า
- เก็บงานทวนภาพในเครื่องก่อนส่ง ไม่ Push เพื่อดูภาพ ห้ามตีความ green CI เป็นภาพผ่าน คงทะเบียนก่อสร้างแยกและ PRELIMINARY ตามเดิม

## RF05 #131 · 2026-12-16 13:24 ICT · IN PROGRESS

**d08236a9 · เจ้าของงานย้ำให้ตรวจภาพในเครื่องก่อน Push ทุกครั้ง** เมื่อเอกสารผ่าน ให้เปิดดูภาพพิมพ์ 2D และโมเดลจริง 3D ของ Run เดียวกันในเครื่อง แก้แล้วตรวจซ้ำเฉพาะจุดและส่วนที่กระทบ เก็บหลักฐานที่ตรวจด้วยตา ไม่ใช้ Push ดูความสวยงาม ไม่สั่ง CI ซ้ำเพื่อดูภาพ เมื่อผ่านขอบเขตของงานจึงรวมส่งตาม gate เดิมด้วย CircleCI เท่านั้น ไม่ตีความผล CI เป็นผลรับรองความงาม

- ตรวจ SHA รูปอ้างอิง 12/12 และเปิดดูครบจาก manifest เดิม ภาพ Web Viewer ปัจจุบันจาก viewer.json ในเครื่อง (ไม่ใช่ Lapin หรือผลทดสอบ FPS) เห็นฐานรากและมุมเปิดสูง ทั้ง MUJI และ HIP ยังไม่ตรง Ref โดยเฉพาะหลังคา ผิวไม้และระเบียง HIP เกณฑ์ #132 ต้องตรงทั้ง Ref และ 2D ครบราย ID ปัจจุบันผ่าน 0/12 ยังไม่ตัดสินอีกสิบหลัง
- ภาพจริงอยู่ใน scratch/rf05-1215/check-1216/rendered/ ดู reference-index.png, *-web.png, *-wet.png, *-P-201.png และ *-local-*.png ผังรายชั้นรวมระบบ P-201 มีกริดและเส้นชี้พาด ไม่ใช่หลักฐานแยก SN-201 / SN-301 ต้องทวนแกน Y ของภาพแทรกสุขาภิบาลกับ CAD เพิ่ม ข้อมูล Z ขาดให้แสดง XY ตามจริง

## RF05 #131 · 2026-12-16 13:23 ICT · main d08236a9 · กำลังทดสอบ

Full #131 ที่ scratch/rf05-1215/check-1216/full-lane.log · vitest 249/249, smoke 16/16, fast 295/295 · อ่าน XML และ round-verdict ก่อนปิด ตรวจ PostgreSQL 55826 PID 15364 ก่อนหยุด คงสองเอกสารประวัตินอก index ใช้ CircleCI เท่านั้น

## RF05 #131 · 2026-12-16 13:18 ICT · IN PROGRESS

**เกณฑ์เจ้าของงาน 16 ธ.ค. 2569 มีผลตั้งแต่รอบนี้ · d08236a9 · #131 ก่อน #132**

- ต้องเปิดดู 2D, 3D และเอกสารส่งออกจริงด้วยตา ทวนภาพที่สเกลพิมพ์ ระบุ Run, แบบ, หน้า, มุมมอง, หลักฐานและข้อที่ไม่ผ่าน ผลอัตโนมัติหรือการมีไฟล์อย่างเดียวไม่พอ
- ภาพตรวจ S__19472388.webp หมวดผังบริเวณงานน้ำ ให้แยกประปา SN-201 กับระบายน้ำ SN-301 คนละแผ่น ตัดกริดเสาและเส้นมิติที่บังสเปกออกจากผังระบายน้ำ กำกับแนวท่อให้เห็นชัด อ่านได้ ไม่ทับแบบและสูงไม่เกิน 2 มม. เมื่อพิมพ์ตามขนาด ขยายสัญลักษณ์จุดเล็กกับรายละเอียดปั๊มและถังน้ำ ใช้คำย่อ ACP dia 20 cm เฉพาะกรณีต้นทางกำหนดท่อชนิดและขนาดนั้น ห้ามดัดแปลงวัสดุหรือขนาดจริงตามภาพตัวอย่าง
- #132 ให้ตรวจทีละหลังครบ 12 ID ใน manifest.json เกณฑ์ผ่าน 3D ต้องเหมือน Ref ของ ID นั้นและสอดคล้องกับ 2D ที่วัดได้จากแหล่งเดียวกัน ตรวจรูปทรง หลังคา ชายคา ชั้น ช่องเปิด เสา ที่จอด วัสดุ แสงและมุมกล้อง ตรวจแต่ละด้านที่รองรับ เก็บภาพเทียบ Ref / 2D / 3D และผลรายหลัง ห้ามใช้สอง pilot แทนอีกสิบหลังหรือสรุป PASS จากภาพปก/จำนวนไฟล์
- คงข้อจำกัด PRELIMINARY / NOT FOR CONSTRUCTION — ต้องให้วิศวกรตรวจสอบและลงนามก่อนก่อสร้าง กำลังรัน Full #131 ใน full-lane.log ห้ามแก้ runtime หรือ HEAD ระหว่างทดสอบ

## RF05 #131 · 2026-12-16 13:09 ICT · main d08236a9 · กำลังทดสอบ

Full #131 ที่ scratch/rf05-1215/check-1216/full-lane.log · vitest 249/249, smoke 16/16, fast 295/295 · อ่าน XML และ round-verdict ก่อนปิด ตรวจ PostgreSQL 55826 PID 15364 ก่อนหยุด คงสองเอกสารประวัตินอก index ใช้ CircleCI เท่านั้น

## RF05 #131 · 2026-12-16 12:55 ICT · IN PROGRESS

main และ codex/phase28-engineer-ready-cad ตรง origin ทั้งคู่ที่ d08236a9 ผ่าน ticket_gate.py push และ CircleCI 5/5 ทั้ง 201fd657-a7ae-48c4-9340-b330e86e5d84 และ a6b732c2-b361-433c-a27f-4f4f19303e8b ดู scratch/rf05-1215/check-1216/circle-d08236a9.json ไม่ต้องรัน CI ซ้ำ
- Full #131 ที่ full-lane.log เริ่ม 12:40 น. Vitest 249, Chromium 16, Fast 295 ผ่านแล้ว รอ Full, ROUND และ receipt ของ 3f6b4877e758b8709c3f9fde61a5640a62ada1fcb4d4f2f72fc4775b2ae76d63 ตัวคุม 1784 worker Full 21748 และบันทึกอัตโนมัติ 2380 ตรวจสถานะจริงก่อนทำต่อ
- อย่าเปิด #132 ก่อนปิด #131 คง PRELIMINARY และข้อจำกัดโครงสร้าง ราคา ตู้ HIP ระดับท่อ และข้อมูลเฉพาะแปลงตาม RF05_REVIEW_20261216.md ฐานทดสอบ scaffold_ci เท่านั้น ห้ามแก้ source/HEAD ระหว่างรันและอย่า stage สองเอกสารประวัติ

## RF05 #131 · 2026-12-16 12:54 ICT · main d08236a9 · กำลังทดสอบ

Full #131 ที่ scratch/rf05-1215/check-1216/full-lane.log · vitest 249/249, smoke 16/16, fast 295/295 · อ่าน XML และ round-verdict ก่อนปิด ตรวจ PostgreSQL 55826 PID 15364 ก่อนหยุด คงสองเอกสารประวัตินอก index ใช้ CircleCI เท่านั้น

## RF05 #131 · 2026-12-16 12:39 ICT · IN PROGRESS

Full #131 รอบแก้ตำแหน่งทดสอบ main d08236a9 ดู scratch/rf05-1215/check-1216/full-lane.log และ full-lane.exit เริ่ม 12:40 ICT ห้ามเปิดซ้ำ ตรวจเฉพาะชุดใหม่ ใช้ PG 55826 scaffold_ci PID 15364 ห้ามเปลี่ยน source, tests, AGENTS, CI, dependencies หรือ HEAD ระหว่างรัน หลัง Fast ผ่านให้ส่ง d08236a9 ผ่าน ticket_gate.py push และตรวจ workflow ของทั้งสองสาขาตาม SHA แยกจากรอบ 7972bf35 ยังไม่ปิดงานก่อนใบรับ Full #131 ตรวจสองไฟล์ประวัติคงนอก staging และคงผล PRELIMINARY

## RF05 #131 · 2026-12-16 12:39 ICT · IN PROGRESS

ส่งทั้งสองสาขาที่ 7972bf35 ผ่าน ticket_gate แล้ว CircleCI รอบ 36 และ 37 ตกงาน backend ที่ guard เดียวกันทั้งคู่ 778/779 จากการเพิ่ม test_fixture_hand_uses_real_door_and_never_reverses_explicit_placements ในโมดูลที่ Full เรียกใช้แต่ CAD ไม่ได้เรียก
- หยุดเฉพาะ worker Full เก่า 14820 หลังตรวจสาย process เนื่องจากต้องเปลี่ยน source ของใบรับ ทิ้งหลักฐานรอบแรก full.log exit 1 ไว้ตามจริง ไม่มี Full XML หรือ receipt เดิม Vitest 249/249, smoke 16/16, fast 295/295 และ DB 55826 ว่างหลังหยุด
- จำลองข้อผิดพลาดได้ 1/1 ย้ายเคสทดสอบไป test_phase28i_direct_source_geometry.py ที่ CAD และ Full เรียกทั้งคู่ เทียบ AST และพารามิเตอร์เดิมแล้ว ไม่มีการแก้ runtime หรือ CI/CD เพิ่ม ตรวจ fixtureLane 8/8, cad-guard-final 148/148, Ruff ผ่าน ต้องใช้ SHA ใหม่รัน Full และตรวจ CircleCI ทั้งสองสาขาก่อนปิด
- C042 ตรวจชุดใช้งาน 4 Run เทียบค่าคำนวณกับ SLD PDF, รายละเอียดใน DXF ไฟฟ้า, LOAD และ VD ผ่านครบ 66 วงจร ดู scratch/rf05-1215/check-1216/c042paired.json ชุด ROUND เดิมกรณี installed เก็บอินเวอร์เตอร์ on_grid 4.909 kW 1 ตัวรอราคา ราคาอ้างอิง 5 kW ไม่ตรงรุ่น ห้ามบังคับยอดหรือลบข้อเตือน คง software 40/40 แยก construction 13/40 และสองไฟล์ประวัตินอก index

## RF05 #131 · 2026-12-16 12:37 ICT · main 7972bf35 · จบรอบด้วย exit 1

Full #131 ที่ scratch/rf05-1215/check-1216/full.log · vitest 249/249, smoke 16/16, fast 295/295 · อ่าน XML และ round-verdict ก่อนปิด ตรวจ PostgreSQL 55826 PID 15364 ก่อนหยุด คงสองเอกสารประวัตินอก index ใช้ CircleCI เท่านั้น

## RF05 #131 · 2026-12-16 12:24 ICT · IN PROGRESS

บน main 7972bf35 แยก commit 1b5caa04 โครงสร้าง, 14d58f2a จุดปั๊มและหลักฐานระดับ, 002d73d8 ตรวจชน, 7972bf35 หลักฐาน ดู src/docs/outputs/RF05_REVIEW_20261216.md และ .json
- หลังแก้ MUJI ผ่าน pumpMirrorPair 10/10, newPumpCad 2/2 ส่งออก 32/32 อ่านกลับ CAD, IFC, PDF/A และ Excel แล้ว ราคาเฉพาะแถวมีราคาเท่ากัน 171,234.17 บาทต่อด้าน C-12 ระยะ 9.97 ม. คง Run เก่า รูปแบบต่างชั้นและคู่ขาดข้อมูลตรวจผ่าน pairCoverage 84/84 Ruff ผ่าน MyPy 383 ไฟล์ผ่าน
- เริ่ม Full #131 เวลา 12:24 ICT ที่ scratch/rf05-1215/check-1216/full.log ตัวคุม PID 7048 ตรวจ .exit และ XML ก่อนทำอย่างอื่น ห้ามรันซ้ำหรือแก้ runtime, tests, AGENTS, CI, dependencies หรือ HEAD ระหว่างทดสอบ ฐานทดสอบ loopback 55826 scaffold_ci PID 15364
- 7/12 · 37/61 จนกว่าจะตรวจผล Full และใบรับ #131 ครบ เก็บสองไฟล์ PHASE28I ไว้นอก staging เสมอ รอ sync สองสาขาและ ticket_gate.py push แล้วใช้ CircleCI ตาม SHA เท่านั้น ไม่แตะ Cloud Build หรือ production คง PRELIMINARY แยกหลักฐานอนุมัติก่อสร้าง 13/40

## RF05 #131 · 2026-12-16 12:13 ICT · IN PROGRESS

รับต่อจาก 1e223cd6 บน main และสาขา sync เดิม #130 ปิดแล้ว 7/12 · 37/61 ห้ามสร้าง Run เพื่ออ่านผลเก่าซ้ำ
- scratch/rf05-1215/verified-input ตรวจรหัสและแฮชไฟล์ทั้งสี่ Run ครบ 64/64 ผล checked.json ไม่มี errors, 16 PDF/A-2b, 22 DXF audit 0 errors/0 fixes, 134 แนวท่อขาด Z 484 จุด HIP 146/148 ต่างที่สาม risers +3 กับ STACK-OUT-01 −1 และสาขาย่อยหักล้างกัน MUJI 95/95 ห้ามใส่ Z=0 แทน
- อ่าน Excel ต้นฉบับ 40 เล่ม 3,222 สูตร 0 เซลล์ผิดพลาด ดู excel-native.json และ check-1216/excel-control.json สมุด BOQ 20 เล่ม forceFullCalc=1 คง xlPending ผล 3,094 สูตรตรงกับสำเนาควบคุมที่เปลี่ยนเฉพาะแฟล็กเป็น 0 ทุกเซลล์ สำเนาจบ xlDone เก็บต้นฉบับเหมือนเดิม
- ตรวจแฮช fresh.inputs.json ตรง 21/21 ก่อนเปลี่ยนปั๊ม งานเก่า rf05-review ไม่มี XML/exit และไม่มี worker ห้ามสรุปผ่านหรือระบุสาเหตุเอง รอบใหม่ review1216.xml ผ่าน 723/723 ใน 198.05 วินาที ดูรายการ 26 โมดูลใน check-1216/scope.txt ยังต้องทวน CAD และ Full จาก source ที่ commit แล้ว
- ราคาเดิม PROVISIONAL ทั้งสี่ชุด ตรงรายการ UNPRICED 38/38/36/36 ชุดเดิม MUJI ต่าง 162.45 บาทที่สายและท่อ C-12 พบตัวจัดตำแหน่งปั๊มสะท้อนเฉพาะ HIP ยืนยัน RED ที่ 5.9875 แทน 8.575 ม. กำลังแก้เฉพาะร่าง MUJI ใหม่และทวน pumpMirrorPair หลังแก้ คง snapshot เก่า ชุดนี้ PG 55826 scaffold_ci PID 15364 ตรวจสถานะก่อนทำต่อ ไม่ปิด #131 จนมีผล Full และตรวจ C038–046 ครบ คงสองเอกสารประวัตินอก index ไม่แตะ production หรือ Cloud Build

## RF05 #131 · ส่งต่องานค้าง · 2026-12-15 21:00 ICT · main 1e223cd6

**IN PROGRESS · หยุดรอหลักฐานการตรวจครบชุด** ณ 20:58 ICT ตรวจรายการโปรเซสในเครื่องแล้วไม่พบ worker ของ rf05-review, pytest, regression.py หรือ postgres.exe บันทึก 19:35 ที่ระบุว่ายังรันอยู่เป็นสถานะเก่า Log ล่าสุด 19:25:32 แสดง 70% แล้วมีจุดต่อท้าย ไม่มีผลสรุป สาเหตุที่หยุดยังไม่ทราบ ห้ามนับว่าผ่านหรือสรุปว่าโค้ดล้มเหลว

**เริ่มต่อ** ใช้ D:/Linux_Work/SCAFFOLD_canvas_detail บน main ตรวจ git status -sb, git log -1 --oneline และ git diff --stat ก่อนแตะไฟล์ อ่าน AGENTS.md → SCAFFOLD_CIRCLECI_REGRESSION_HANDOFF.md → src/docs/outputs/ACTIVE_RELAY_BOARD.json และ .md → RF04_HIP_20261215/README.md และ RF04_MUJI_20261215/{README.md, LP1_MUJI.md} ใน outputs → SCAFFOLD_RF00_RF08_EXECUTION_REVIEW_20261214.md ส่วน C038–C046 → STATE และบันทึกนี้

- GitHub ปิด #124–130 แล้ว รวม 7/12 และ 37/61 ใบงาน เหลือ #131–135 จำนวน 24 ใบงาน นับตามบอร์ด ยังไม่ปิดข้อย่อย RF05 จากผลเฉพาะส่วน
- #130 ปิดที่ 1e223cd6 ทั้งสองสาขาในเครื่องตรงกัน ดู scratch/ci/receipts/130.json และ scratch/rf04-1215/circle-1e223cd6.json ผล Full 2,231 ผ่าน ROUND 55/66 ผิดเดิม 11 ใหม่ 0 และ CircleCI 10/10 ห้ามใช้ hipFull.exit รอบเก่าที่ล้มแทนผลสุดท้าย ห้ามเริ่ม #130 ซ้ำ
- #131 ยังอยู่ใน Working Tree มีงานค้างทั้ง tracked และ untracked ไม่มี staged ณ จุดตรวจ เก็บการแก้เดิมและ 4 ไฟล์ใหม่ใน src/backend ได้แก่ app/services/calculators/civil_v2/support_transfer.py, app/services/bim_lapin/pipe_axis_review.py, tests/unit/civil/test_support_transfer.py และ tests/unit/bim_lapin/test_pipe_axis_review.py รวมถึง src/docs/outputs/RF05_RECHECK_20261215.json
- แยกหลักฐาน RF04 ที่นำมาคำนวณซ้ำใน RF05_RECHECK_20261215.json เวลา 19:05 ออกจากชุด API ใหม่ด้านล่าง แหล่งใน fresh.inputs.json ตรงแฮช 21/21 ตอนส่งต่อ หากโค้ดเปลี่ยนให้ระบุผลกระทบก่อนใช้หลักฐานเดิม

### ชุด API ใหม่ที่ต้องเก็บไว้

ฐานหลักฐานคือ scratch/rf05-1215/ ใช้ verified-input/<กรณี>/exports.json, materialized.json, canvas.json, viewer.json และไฟล์ส่งออกในโฟลเดอร์เดียวกัน ข้อมูลต่อไปนี้มาจากการอ่านไฟล์ที่มีอยู่ ห้ามสร้าง Run ใหม่เพียงเพื่อเปิดอ่านซ้ำ

| กรณี | Run ID | สุขภัณฑ์ | แนวท่อ | จุดขาด Z | ปั๊ม W | ที่มาปริมาณ / แถวมีราคา / รอจำแนก |
|---|---|---:|---:|---:|---:|---:|
| HIP · close-left | 0f13563b-527f-4122-8846-340e65cfdf0d | 13 | 41 | 146 | 332.4 | 116 / 78 / 38 |
| HIP · close-right | cdf98b75-d07c-4a76-9b70-57fb9e13e422 | 13 | 41 | 148 | 332.4 | 116 / 78 / 38 |
| MUJI · din-left | 7b60b8e1-913e-4365-aa34-bf3bbca8ab76 | 9 | 26 | 95 | 291.8 | 86 / 50 / 36 |
| MUJI · din-right | 3b57ad16-85f4-487e-947f-60fd8774244e | 9 | 26 | 95 | 291.8 | 86 / 50 / 36 |

- ครบ 64/64 แฮชตรงกับ exports.json ต่อกรณีมี 10 XLSX, 4 PDF, 1 IFC, 1 ZIP รหัส Run ตรงกันใน manifest, ผลคำนวณ, Canvas และ proofs/drawing_set_model.json ใน ZIP ทวน ID แนวท่อและจำนวนจุดขาด Z ต่อแนวกับ CAD ครบ 134 แนว กำลังปั๊มในไฟฟ้าตรงสุขาภิบาลทั้งสี่กรณี ยังไม่ได้รับรองรูปร่าง ระยะชน หรือเนื้อหาครบทุกหน้า
- HIP ขวาชุดใหม่ขาด Z 148 จุด ต่างจาก 147 ในรอบเก่า ชุดใหม่รวม 484 จุดขาด Z ตรวจเหตุผลของจำนวนจุดซ้ายขวาที่ต่างกัน ห้ามเติมศูนย์หรืออนุมานว่าตรวจชนผ่าน
- ราคาที่พบเป็น PROVISIONAL ทั้งหมด รอจำแนกคือ ID หลักฐานปริมาณที่ไม่อยู่ในแถวมีราคา ยังสรุปไม่ได้ว่าตกหล่นทุกแถว ต้องตรวจเหตุผลการยกเว้นและหน่วยก่อนรวมยอด ห้ามใช้ตัวเลขจาก readback-check.log รุ่นก่อนแทนชุดนี้

### ลำดับรับช่วงต่อโดยไม่รันซ้ำ

1. ทวนเวลาและโปรเซสพร้อม rf05-review.log, rf05-review.sources.json, rf05-review.xml และ rf05-review.exit ก่อน หากมีงานรันอยู่ให้ติดตาม หากยังไม่มี worker และไม่มี XML/exit ให้หาคำสั่งเดิมและขอบเขตที่ขาดจากประวัติการรันและ local.py ตรวจสาเหตุที่หยุดก่อนทวนชุดนั้นในชื่อผลใหม่ ห้ามเดาสาเหตุหรือเริ่ม Full ซ้อน observe.log ระบุ paired exit 0 และ smart stop 0 เวลา 19:35:25 ใช้เฉพาะฐานทดสอบ 127.0.0.1:55826/scaffold_ci เมื่อจำเป็น
2. ผล JUnit ที่มีอยู่ผ่านแยกชุด c038-api 26, paired 4, c039-040-current 492, c044-integrated 84, c046-doc 113 ห้ามบวกชุดซ้อนกัน ตรวจขอบเขตและแฮชเมื่อแก้ต้นทาง โดยเฉพาะ c038-api เริ่มก่อนการแก้ C039
3. ทบทวน readback131.py ก่อนใช้ ตั้งค่า import ของ backend และตรวจ veraPDF ตามคู่มือ CI ตรวจว่าทั้งสี่โฟลเดอร์ยังไม่มี checked.json ก่อนรัน เพราะสคริปต์เขียนแบบสร้างใหม่เท่านั้น ตรวจทุก errors และ prices.missing แม้ exit 0 จากนั้นใช้ excel-native.ps1 ตรวจสูตร 40 เล่มโดยอ่านอย่างเดียวเมื่อไม่มี excel-native.json เดิม ตรวจค่าสูตรเทียบ snapshot ตลอดจน PDF/A และภาษา 16 PDF, DXF ทั้ง 22 ไฟล์ใน 4 ZIP และ IFC 4 ไฟล์ ตรวจภาพจริงแยกจากการตรวจด้วยโปรแกรม
4. C038 ทวนการกระจายแรงขอบพื้น แนวผนังซ้ำ เหล็กและจุดรองรับซ้ายขวาเทียบกรณีก่อนแก้ C039–040 ทวนจุดต่อและประตูเมื่อกลับด้าน ตรวจระดับต่อ vertex, slope, invert, แนวดิ่งและทางระบายหลังคา คงผลดินเป็นสมมติฐานเมื่อข้อมูลขาด
5. C041–043 ทวนโหลดแอร์ เจ้าของโหลด วงจร LP-1 เมน มิเตอร์ หน่วยโมดูล SLD, Solar และ EV ตามผลคำนวณจริง C044 เทียบแนวและจุดชนสามมิติพร้อมกรณีชนจริง ระยะไม่พอและขาดระดับ C045–046 จับคู่หลักฐานปริมาณราย ID กับราคา หน่วย ค่าแรง เศษ VAT และสูตรทุกแถว ป้องกันนับซ้ำ เทียบผลจาก Run เดียว
6. เมื่อผลทวนครบและแหล่งคงที่ จึงทำ Full สำหรับ #131 ตามคู่มือ Root ตรวจ scratch/ci/receipts/131.json กับ SHA จริง ตอนส่งต่อยังไม่มีใบรับผลนี้ ใช้ ticket_gate ก่อนส่งตามสิทธิ์ ตรวจ CircleCI ตาม SHA ทั้งสองสาขา จากนั้นค่อยต่อ #132 RF06 รูปลักษณ์ PBR หมุน 360° และภาพตัด MUJI → HIP เก็บสูตร LLM/RAG และ Secret เดิม

**ขอบเขต** เก็บ diff ประวัติ PHASE28I_ISSUE_REGISTER_20261212.md และ PHASE28I_T2_HANDOFF_20261213.md ไว้นอก staging ห้าม stage รวม, reset, checkout ทับ หรือสร้าง branch/worktree ซ้ำ พัก Cloud Build ไม่ทดสอบระบบจริงหรือ deploy เอง อัปเดต CHECKPOINT และ STATE ระหว่างพัฒนาทุกประมาณ 15 นาที ซอฟต์แวร์เดิม 40/40 แยกจากหลักฐานก่อสร้าง 13/40 คง PRELIMINARY / NOT FOR CONSTRUCTION ต้องให้วิศวกรตรวจสอบและลงนามก่อนก่อสร้าง รอบส่งต่อนี้อ่านหลักฐานและบันทึกสถานะเท่านั้น

## RF05 #131 · CAPTURE EXIT 0 · 2026-12-15 19:35 ICT · main 1e223cd6

c038-api: 26 tests, 0 failures, 0 errors, 0 skipped. rf05-review in progress. JUnit pending. paired: 4 tests, 0 failures, 0 errors, 0 skipped. Last API event 2026-12-15T19:35:15 din-right captured 16 / 16 See scratch/rf05-1215 and src/docs/outputs/RF05_RECHECK_20261215.json. Keep both protected historical documents unstaged. Full #131 has not run. PRELIMINARY / NOT FOR CONSTRUCTION. Verify all files before closing. Check observe.log for smart shutdown.


## RF05 #131 · FRESH PILOT CAPTURE · 2026-12-15 19:22 ICT · main 1e223cd6

c038-api: 26 tests, 0 failures, 0 errors, 0 skipped. rf05-review in progress. JUnit pending. See scratch/rf05-1215 and src/docs/outputs/RF05_RECHECK_20261215.json. Keep both protected historical documents unstaged. Full #131 has not run. PRELIMINARY / NOT FOR CONSTRUCTION. Reusing the same loopback cluster for four temporary in-process API test cases. No live traffic.


## RF05 #131 · SCOPED TESTS ACTIVE · 2026-12-15 19:21 ICT · main 1e223cd6

c038-api in progress. JUnit pending. rf05-review in progress. JUnit pending. See scratch/rf05-1215 and src/docs/outputs/RF05_RECHECK_20261215.json. Keep both protected historical documents unstaged. Full #131 has not run. PRELIMINARY / NOT FOR CONSTRUCTION.


## RF05 #131 · LOCAL VERIFICATION IN PROGRESS · 2026-12-15 19:09 ICT · main 1e223cd6

Local #131 only. c038-api has reached 21/26 without failures so far. Wait for JUnit, no duplicate. rf05-review is processing CAD. Same postgres 17228 on 127.0.0.1:55826/scaffold_ci. One idle observer (scratch/rf05-1215/observe.pid) waits for exit, valid JUnit, unchanged source SHA and zero DB clients before paired. Planned per hand: 10 XLSX, 4 PDF, one CAD ZIP and one IFC. As of this checkpoint these new artifacts are pending. See capture131.py, fresh.inputs.json, observe.log and paired.events. Do not interrupt the tests, run another capture, edit guarded inputs or push. After capture, review readback131.py and verify snapshots before any closure. Smart DB shutdown is requested only on idle. Prior checks 492/492, 84/84 with overlap, frontend DOC 113/113. Historical references and protected files unchanged. #132 visual gaps remain. PRELIMINARY / NOT FOR CONSTRUCTION.


## RF05 #131 · SCOPED TESTS ACTIVE · 2026-12-15 19:05 ICT · main 1e223cd6

Stable c039-040-current 492 passed, C044 integrated MODEL scope 84 passed incl. 12 axis and viewer controls (overlapping tests, do not add). c046-doc Vitest 113/113, Ruff clean, MyPy 383. Read RF05_RECHECK_20261215.json. RF04 CAD matched all 134 registered axes (146/147 missing elevations on HIP left/right and 95 on each MUJI). No complete pilot XYZ pipe. No clash clearance approval. See scratch/rf05-1215/screen44.json. Active c038-api completed 19 cases as of 19:05, roof drainage pending. rf05-review also running. One local observer is reserved for fresh pilot API, CAD, IFC and BOQ checks only after c038-api exits and 55826 is idle. Check observe.pid, observe.log, paired.events, paired.xml and PostgreSQL before any manual restart. Do not start a second job or change the frozen input files listed in fresh.inputs.json. main 1e223cd6, uncommitted. No #131 Full or push. No cloud or live tests.


## RF05 #131 · IN PROGRESS · structural and sanitary replay · 2026-12-15 18:57 ICT · main 1e223cd6

Read src/docs/outputs/RF05_RECHECK_20261215.json. Stable run c039-040-current.xml 492/492 incl. both old drawing failures, three invalid riser controls and explicit zero vs missing elevations. A previous mixed-module run is superseded. Source SHA checks before/after match. Civil V2 paired output and item-level BOQ agree (scratch/rf05-1215/c038-quantities.json). The 256 priced RF04 rows reconcile, with 38/37 HIP and 37/37 MUJI unpriced rows on the historic snapshots. No full-house price approval. c038-api (roof) and rf05-review still active. Keep 55826 isolated. Next use a new API capture after the scoped run finishes. No concurrent DB tests. Preserve both historical diffs, ticket #131 open. No Full #131 or push yet.


## RF05 #131 · C038/C039 IN PROGRESS · 2026-12-15 18:50 ICT · main 1e223cd6

Local Civil V2 projected transfer now applies only to SC-2F-HIP / SC-1F-MUJI. Matched both hands for foundations, reactions, beam loads and takeoff in scratch/rf05-1215/c038-transfer.json. HIP 5714.52 kg, MUJI 2474.21 kg. Soil profile_assumed, transfer NEEDS_EVIDENCE. Initial 6 failures versus HEAD isolated four new regressions (resolved) and two historical sanitary replay failures. c038-scope3.xml 300/302. Captured 2026-11-06 risers had a different XY origin from the new wet wall. Frozen drawing replay now requires matching risers and a full semantic hash. axes-preview.xml 10/10 with CAD ZIP. Final c039-water is running with three new invalid-source controls. Ruff and MyPy clean (382 app files). c039-pilot.json mirrors all 13 HIP + 9 MUJI fixture anchors, preserves explicit anchors. Calculated pump on C-21 332.4 W / C-12 291.8 W once on captured inputs. Fresh paired API/CAD still needed.
Local c038-api in progress (PID 25048, pg_ctl PID of server 17228, 127.0.0.1:55826/scaffold_ci). Began on C038 code before the C039 changes. Do not start a duplicate. Check its XML, then use the same DB exclusively for fresh captures. Original missing-Z counts are 146 left and 147 right HIP, 95 each MUJI. No construction release. GitHub #131 open. No push, no Full started. Keep both historic diffs unstaged.


## RF05 #131 · C038 IN PROGRESS · 2026-12-15 18:40 ICT · main 1e223cd6

Resume after the 17:49 checkpoint gap. #130 closed at 1e223cd6, CircleCI 10/10. RF05 pilot replay matched left/right steel and supports (scratch/rf05-1215/c038-mass.json). The first offline civil scope FAILED at 17:55 with 61 passed and 6 failed (c038-unit.xml). Compare the six cases to the original source before any closure. No staged changes. #132 visual parity is open. PRELIMINARY / NOT FOR CONSTRUCTION.


## RF05 #131 · C038 IN PROGRESS · 2026-12-15 17:49 ICT · main 1e223cd6

RF04 #130 CLOSED on GitHub at 17:37:46 ICT via 1e223cd6, both refs and origin verified. ticket_gate.py check and push passed. CircleCI 10/10, see scratch/rf04-1215/circle-1e223cd6.json. Local receipt 130.json verified, 2,837/2,848 raw (11 known ROUND, 0 new). 55826 smart stop, zero clients. No new branches, no green CI retries, no Cloud Build, no live/deploy. Keep both protected PHASE28I files unstaged. RF04 has 2D pilot approval only. Construction evidence stays 13/40. RF06 visual reference remains FAIL.
Start #131 C038. Check projected slab edges, duplicated wall strips, soil provenance, mirror, quantity and equilibrium on fresh API pairs under scratch/rf04-1215/refcheck-1437/after. Preserve unknown supports. Then C039–C046 and #132. Working only on main. PRELIMINARY / NOT FOR CONSTRUCTION.


## RF04 #130 · DONE 6/6 · 2026-12-15 17:37 ICT · main 2792ad82

C032–C037 complete for preliminary design. 7/12 RF tickets and 37/61 sub-items. The guarded tree matches scratch/ci/receipts/130.json and fingerprint 75d3287f1d0d13d5eb5c9bedef5fab944650d4a143f7f3e2dd395dc217cc0351. Vitest 249, Chromium 16, Fast 286, Full 2231 passed. ROUND 55/66 passed, 11 known failures, 0 new regressions. Both da2d61a8 workflows passed 5/5 each. Check both workflows on the closing commit and confirm #130 closed before starting #131. Keep the historical PHASE28I register and handoff diffs unstaged. Local PostgreSQL 55826 stopped with zero clients.

See src/docs/outputs/RF04_ENTRY_RECHECK_20261215.json. Four fresh API / CAD / Three.js pairs linked by run and SHA-256. 46 door leaves, zero pairwise sector overlaps or reserved parking incursions. No vehicle envelope supplied. HIP 121.8289 m² interior, 78 priced lines per hand match at 299,061.03 THB each. 42 electrical rows changed after moving LP-1 off the entry wall. Previous 299,919 THB is historical only. MUJI 63.21 m². The site pump C-12 still accounts for 162.45 THB between orientations. Reference appearance remains FAIL for #132 including roof, glazing, terrace, fascia and material finish. CAD truth passed, semantic presence failed. Strict HIP 1/12 with 22 open codes per hand, MUJI 3/10 with 11 per hand. Software 40/40. Construction evidence 13/40. PRELIMINARY / NOT FOR CONSTRUCTION — ต้องให้วิศวกรตรวจสอบและลงนามก่อนก่อสร้าง

The measured 2D mirror verdict does not extend to derived Civil V2 footings (HIP 1/9, MUJI 5/10 unmatched) or the 75 mm MUJI carport wall-end discrepancy in the shared 3D compiler. The two-pass scratch replay fixes the latter in memory only. See corner-replay.json and corner-two-pass.py under scratch/rf04-1215/refcheck-1437/after.

Next #131 C038. Check collinear slab-edge sharing and duplicate wall strips against both hands. Compare Civil V2 steel independently of priced lines. C039 must preserve explicit placements and mirror generated anchors with real door swings. Missing Z must remain missing. CircleCI only. No live or deploy work.


## RF04 #130 · 2026-12-15 17:36 ICT · main 2792ad82

Full ended with exit 0. Receipt present: True. Validate receipt, XML, fingerprint and branch gate before closing. Current XML counts vitest 249/249, smoke 16/16, regression-fast 286/286, regression-full 2231/2231, regression-round 55/66.

Guarded source 75d3287f1d0d13d5eb5c9bedef5fab944650d4a143f7f3e2dd395dc217cc0351. Check scratch/rf04-1215/refcheck-1437/full2.log, full2.exit and scratch/ci/receipts/130.json. Isolated PG 127.0.0.1:55826/scaffold_ci only. Stop smart after workers exit and zero clients. CircleCI only, no prod. Never stage the two historical PHASE28I diffs. Keep main, fast-forward existing sync branch and use ticket_gate.py push after verified closure. Previous da2d61a8 failed on colour codes in three known ROUND messages. Prior logs in scratch/rf04-1215/evidence-da2d61a8. Do not edit the baseline.
RF04 entry correction 75bf360a. Guard 21/21, API 7/7, Ruff and MyPy clean. Fresh 4/4 API-CAD captures, 46 leaves. Read src/docs/outputs/RF04_ENTRY_RECHECK_20261215.json and scratch/rf04-1215/refcheck-1437/after/RF04-ThreeJS-audit.html. No sector collisions or bay incursions. No vehicle claim. HIP priced subset 299061.03 THB each. MUJI C-12 site pump differs 162.45 THB as before. Strict CAD HIP 1/12 and MUJI 3/10, semantic presence FAIL. Reference appearance FAIL, pending RF06 geometry and materials. Use same source from project through CAD, IFC, Three.js. Preserve raw gaps and missing Z. After #130 then #131 C038–046, then #132. PRELIMINARY / NOT FOR CONSTRUCTION. Construction evidence 13/40.
Further visual checks (15:13 ICT). RF04 verifies frozen 2D measurements. The shared derived 3D model still fails reference parity. 112 openings across all four runs retain mirrored centers. In MUJI at y=8.875 m the rear carport edge starts at x=2.000 m versus reflected 2.075 m (0.075 m endpoint discrepancy). See scratch/rf04-1215/refcheck-1437/after/corner-replay.json and corner-two-pass.py. scene_compiler.py:369–447 mutates wall endpoints while deciding corner neighbors. Compute all deltas from original endpoints, then apply each wall's own direction. In-memory trial only removed area and centroid deltas on both pilots, unchanged openings. Integrate under RF06 with real tests. Separately, derived Civil V2 scene footings differ 1/9 HIP and 5/10 MUJI after reflection, even when original architecture inputs match. Recheck C038 of RF05 before further validation. Do not hide either difference.


## RF04 #130 · 2026-12-15 17:28 ICT · main 2792ad82

Local Full in progress. Do not edit guarded code, restart, push or close before checking the exit marker, receipt and XML. Current XML counts vitest 249/249, smoke 16/16, regression-fast 286/286, regression-full 2231/2231.

Guarded source 75d3287f1d0d13d5eb5c9bedef5fab944650d4a143f7f3e2dd395dc217cc0351. Check scratch/rf04-1215/refcheck-1437/full2.log, full2.exit and scratch/ci/receipts/130.json. Isolated PG 127.0.0.1:55826/scaffold_ci only. Stop smart after workers exit and zero clients. CircleCI only, no prod. Never stage the two historical PHASE28I diffs. Keep main, fast-forward existing sync branch and use ticket_gate.py push after verified closure. Previous da2d61a8 failed on colour codes in three known ROUND messages. Prior logs in scratch/rf04-1215/evidence-da2d61a8. Do not edit the baseline.
RF04 entry correction 75bf360a. Guard 21/21, API 7/7, Ruff and MyPy clean. Fresh 4/4 API-CAD captures, 46 leaves. Read src/docs/outputs/RF04_ENTRY_RECHECK_20261215.json and scratch/rf04-1215/refcheck-1437/after/RF04-ThreeJS-audit.html. No sector collisions or bay incursions. No vehicle claim. HIP priced subset 299061.03 THB each. MUJI C-12 site pump differs 162.45 THB as before. Strict CAD HIP 1/12 and MUJI 3/10, semantic presence FAIL. Reference appearance FAIL, pending RF06 geometry and materials. Use same source from project through CAD, IFC, Three.js. Preserve raw gaps and missing Z. After #130 then #131 C038–046, then #132. PRELIMINARY / NOT FOR CONSTRUCTION. Construction evidence 13/40.
Further visual checks (15:13 ICT). RF04 verifies frozen 2D measurements. The shared derived 3D model still fails reference parity. 112 openings across all four runs retain mirrored centers. In MUJI at y=8.875 m the rear carport edge starts at x=2.000 m versus reflected 2.075 m (0.075 m endpoint discrepancy). See scratch/rf04-1215/refcheck-1437/after/corner-replay.json and corner-two-pass.py. scene_compiler.py:369–447 mutates wall endpoints while deciding corner neighbors. Compute all deltas from original endpoints, then apply each wall's own direction. In-memory trial only removed area and centroid deltas on both pilots, unchanged openings. Integrate under RF06 with real tests. Separately, derived Civil V2 scene footings differ 1/9 HIP and 5/10 MUJI after reflection, even when original architecture inputs match. Recheck C038 of RF05 before further validation. Do not hide either difference.


## RF04 #130 · 2026-12-15 17:14 ICT · main 2792ad82

Local Full in progress. Do not edit guarded code, restart, push or close before checking the exit marker, receipt and XML. Current XML counts vitest 249/249, smoke 16/16, regression-fast 286/286, regression-full 2231/2231.

Guarded source 75d3287f1d0d13d5eb5c9bedef5fab944650d4a143f7f3e2dd395dc217cc0351. Check scratch/rf04-1215/refcheck-1437/full2.log, full2.exit and scratch/ci/receipts/130.json. Isolated PG 127.0.0.1:55826/scaffold_ci only. Stop smart after workers exit and zero clients. CircleCI only, no prod. Never stage the two historical PHASE28I diffs. Keep main, fast-forward existing sync branch and use ticket_gate.py push after verified closure. Previous da2d61a8 failed on colour codes in three known ROUND messages. Prior logs in scratch/rf04-1215/evidence-da2d61a8. Do not edit the baseline.
RF04 entry correction 75bf360a. Guard 21/21, API 7/7, Ruff and MyPy clean. Fresh 4/4 API-CAD captures, 46 leaves. Read src/docs/outputs/RF04_ENTRY_RECHECK_20261215.json and scratch/rf04-1215/refcheck-1437/after/RF04-ThreeJS-audit.html. No sector collisions or bay incursions. No vehicle claim. HIP priced subset 299061.03 THB each. MUJI C-12 site pump differs 162.45 THB as before. Strict CAD HIP 1/12 and MUJI 3/10, semantic presence FAIL. Reference appearance FAIL, pending RF06 geometry and materials. Use same source from project through CAD, IFC, Three.js. Preserve raw gaps and missing Z. After #130 then #131 C038–046, then #132. PRELIMINARY / NOT FOR CONSTRUCTION. Construction evidence 13/40.
Further visual checks (15:13 ICT). RF04 verifies frozen 2D measurements. The shared derived 3D model still fails reference parity. 112 openings across all four runs retain mirrored centers. In MUJI at y=8.875 m the rear carport edge starts at x=2.000 m versus reflected 2.075 m (0.075 m endpoint discrepancy). See scratch/rf04-1215/refcheck-1437/after/corner-replay.json and corner-two-pass.py. scene_compiler.py:369–447 mutates wall endpoints while deciding corner neighbors. Compute all deltas from original endpoints, then apply each wall's own direction. In-memory trial only removed area and centroid deltas on both pilots, unchanged openings. Integrate under RF06 with real tests. Separately, derived Civil V2 scene footings differ 1/9 HIP and 5/10 MUJI after reflection, even when original architecture inputs match. Recheck C038 of RF05 before further validation. Do not hide either difference.


## RF04 #130 · 2026-12-15 17:00 ICT · main 2792ad82

Local Full in progress. Do not edit guarded code, restart, push or close before checking the exit marker, receipt and XML. Current XML counts vitest 249/249, smoke 16/16, regression-fast 286/286.

Guarded source 75d3287f1d0d13d5eb5c9bedef5fab944650d4a143f7f3e2dd395dc217cc0351. Check scratch/rf04-1215/refcheck-1437/full2.log, full2.exit and scratch/ci/receipts/130.json. Isolated PG 127.0.0.1:55826/scaffold_ci only. Stop smart after workers exit and zero clients. CircleCI only, no prod. Never stage the two historical PHASE28I diffs. Keep main, fast-forward existing sync branch and use ticket_gate.py push after verified closure. Previous da2d61a8 failed on colour codes in three known ROUND messages. Prior logs in scratch/rf04-1215/evidence-da2d61a8. Do not edit the baseline.
RF04 entry correction 75bf360a. Guard 21/21, API 7/7, Ruff and MyPy clean. Fresh 4/4 API-CAD captures, 46 leaves. Read src/docs/outputs/RF04_ENTRY_RECHECK_20261215.json and scratch/rf04-1215/refcheck-1437/after/RF04-ThreeJS-audit.html. No sector collisions or bay incursions. No vehicle claim. HIP priced subset 299061.03 THB each. MUJI C-12 site pump differs 162.45 THB as before. Strict CAD HIP 1/12 and MUJI 3/10, semantic presence FAIL. Reference appearance FAIL, pending RF06 geometry and materials. Use same source from project through CAD, IFC, Three.js. Preserve raw gaps and missing Z. After #130 then #131 C038–046, then #132. PRELIMINARY / NOT FOR CONSTRUCTION. Construction evidence 13/40.
Further visual checks (15:13 ICT). RF04 verifies frozen 2D measurements. The shared derived 3D model still fails reference parity. 112 openings across all four runs retain mirrored centers. In MUJI at y=8.875 m the rear carport edge starts at x=2.000 m versus reflected 2.075 m (0.075 m endpoint discrepancy). See scratch/rf04-1215/refcheck-1437/after/corner-replay.json and corner-two-pass.py. scene_compiler.py:369–447 mutates wall endpoints while deciding corner neighbors. Compute all deltas from original endpoints, then apply each wall's own direction. In-memory trial only removed area and centroid deltas on both pilots, unchanged openings. Integrate under RF06 with real tests. Separately, derived Civil V2 scene footings differ 1/9 HIP and 5/10 MUJI after reflection, even when original architecture inputs match. Recheck C038 of RF05 before further validation. Do not hide either difference.


## RF04 #130 · 2026-12-15 16:46 ICT · main 2792ad82

Local Full in progress. Do not edit guarded code, restart, push or close before checking the exit marker, receipt and XML. Current XML counts vitest 249/249, smoke 16/16, regression-fast 286/286.

Guarded source 75d3287f1d0d13d5eb5c9bedef5fab944650d4a143f7f3e2dd395dc217cc0351. Check scratch/rf04-1215/refcheck-1437/full2.log, full2.exit and scratch/ci/receipts/130.json. Isolated PG 127.0.0.1:55826/scaffold_ci only. Stop smart after workers exit and zero clients. CircleCI only, no prod. Never stage the two historical PHASE28I diffs. Keep main, fast-forward existing sync branch and use ticket_gate.py push after verified closure. Previous da2d61a8 failed on colour codes in three known ROUND messages. Prior logs in scratch/rf04-1215/evidence-da2d61a8. Do not edit the baseline.
RF04 entry correction 75bf360a. Guard 21/21, API 7/7, Ruff and MyPy clean. Fresh 4/4 API-CAD captures, 46 leaves. Read src/docs/outputs/RF04_ENTRY_RECHECK_20261215.json and scratch/rf04-1215/refcheck-1437/after/RF04-ThreeJS-audit.html. No sector collisions or bay incursions. No vehicle claim. HIP priced subset 299061.03 THB each. MUJI C-12 site pump differs 162.45 THB as before. Strict CAD HIP 1/12 and MUJI 3/10, semantic presence FAIL. Reference appearance FAIL, pending RF06 geometry and materials. Use same source from project through CAD, IFC, Three.js. Preserve raw gaps and missing Z. After #130 then #131 C038–046, then #132. PRELIMINARY / NOT FOR CONSTRUCTION. Construction evidence 13/40.
Further visual checks (15:13 ICT). RF04 verifies frozen 2D measurements. The shared derived 3D model still fails reference parity. 112 openings across all four runs retain mirrored centers. In MUJI at y=8.875 m the rear carport edge starts at x=2.000 m versus reflected 2.075 m (0.075 m endpoint discrepancy). See scratch/rf04-1215/refcheck-1437/after/corner-replay.json and corner-two-pass.py. scene_compiler.py:369–447 mutates wall endpoints while deciding corner neighbors. Compute all deltas from original endpoints, then apply each wall's own direction. In-memory trial only removed area and centroid deltas on both pilots, unchanged openings. Integrate under RF06 with real tests. Separately, derived Civil V2 scene footings differ 1/9 HIP and 5/10 MUJI after reflection, even when original architecture inputs match. Recheck C038 of RF05 before further validation. Do not hide either difference.


## RF04 #130 · 2026-12-15 16:32 ICT · main 2792ad82

Local Full in progress. Do not edit guarded code, restart, push or close before checking the exit marker, receipt and XML. Current XML counts vitest 249/249, smoke 16/16, regression-fast 286/286.

Guarded source 75d3287f1d0d13d5eb5c9bedef5fab944650d4a143f7f3e2dd395dc217cc0351. Check scratch/rf04-1215/refcheck-1437/full2.log, full2.exit and scratch/ci/receipts/130.json. Isolated PG 127.0.0.1:55826/scaffold_ci only. Stop smart after workers exit and zero clients. CircleCI only, no prod. Never stage the two historical PHASE28I diffs. Keep main, fast-forward existing sync branch and use ticket_gate.py push after verified closure. Previous da2d61a8 failed on colour codes in three known ROUND messages. Prior logs in scratch/rf04-1215/evidence-da2d61a8. Do not edit the baseline.
RF04 entry correction 75bf360a. Guard 21/21, API 7/7, Ruff and MyPy clean. Fresh 4/4 API-CAD captures, 46 leaves. Read src/docs/outputs/RF04_ENTRY_RECHECK_20261215.json and scratch/rf04-1215/refcheck-1437/after/RF04-ThreeJS-audit.html. No sector collisions or bay incursions. No vehicle claim. HIP priced subset 299061.03 THB each. MUJI C-12 site pump differs 162.45 THB as before. Strict CAD HIP 1/12 and MUJI 3/10, semantic presence FAIL. Reference appearance FAIL, pending RF06 geometry and materials. Use same source from project through CAD, IFC, Three.js. Preserve raw gaps and missing Z. After #130 then #131 C038–046, then #132. PRELIMINARY / NOT FOR CONSTRUCTION. Construction evidence 13/40.
Further visual checks (15:13 ICT). RF04 verifies frozen 2D measurements. The shared derived 3D model still fails reference parity. 112 openings across all four runs retain mirrored centers. In MUJI at y=8.875 m the rear carport edge starts at x=2.000 m versus reflected 2.075 m (0.075 m endpoint discrepancy). See scratch/rf04-1215/refcheck-1437/after/corner-replay.json and corner-two-pass.py. scene_compiler.py:369–447 mutates wall endpoints while deciding corner neighbors. Compute all deltas from original endpoints, then apply each wall's own direction. In-memory trial only removed area and centroid deltas on both pilots, unchanged openings. Integrate under RF06 with real tests. Separately, derived Civil V2 scene footings differ 1/9 HIP and 5/10 MUJI after reflection, even when original architecture inputs match. Recheck C038 of RF05 before further validation. Do not hide either difference.


## RF04 #130 · 2026-12-15 16:18 ICT · main 2792ad82

Local Full in progress. Do not edit guarded code, restart, push or close before checking the exit marker, receipt and XML. Current XML counts vitest 249/249, smoke 16/16, regression-fast 286/286.

Guarded source 75d3287f1d0d13d5eb5c9bedef5fab944650d4a143f7f3e2dd395dc217cc0351. Check scratch/rf04-1215/refcheck-1437/full2.log, full2.exit and scratch/ci/receipts/130.json. Isolated PG 127.0.0.1:55826/scaffold_ci only. Stop smart after workers exit and zero clients. CircleCI only, no prod. Never stage the two historical PHASE28I diffs. Keep main, fast-forward existing sync branch and use ticket_gate.py push after verified closure. Previous da2d61a8 failed on colour codes in three known ROUND messages. Prior logs in scratch/rf04-1215/evidence-da2d61a8. Do not edit the baseline.
RF04 entry correction 75bf360a. Guard 21/21, API 7/7, Ruff and MyPy clean. Fresh 4/4 API-CAD captures, 46 leaves. Read src/docs/outputs/RF04_ENTRY_RECHECK_20261215.json and scratch/rf04-1215/refcheck-1437/after/RF04-ThreeJS-audit.html. No sector collisions or bay incursions. No vehicle claim. HIP priced subset 299061.03 THB each. MUJI C-12 site pump differs 162.45 THB as before. Strict CAD HIP 1/12 and MUJI 3/10, semantic presence FAIL. Reference appearance FAIL, pending RF06 geometry and materials. Use same source from project through CAD, IFC, Three.js. Preserve raw gaps and missing Z. After #130 then #131 C038–046, then #132. PRELIMINARY / NOT FOR CONSTRUCTION. Construction evidence 13/40.
Further visual checks (15:13 ICT). RF04 verifies frozen 2D measurements. The shared derived 3D model still fails reference parity. 112 openings across all four runs retain mirrored centers. In MUJI at y=8.875 m the rear carport edge starts at x=2.000 m versus reflected 2.075 m (0.075 m endpoint discrepancy). See scratch/rf04-1215/refcheck-1437/after/corner-replay.json and corner-two-pass.py. scene_compiler.py:369–447 mutates wall endpoints while deciding corner neighbors. Compute all deltas from original endpoints, then apply each wall's own direction. In-memory trial only removed area and centroid deltas on both pilots, unchanged openings. Integrate under RF06 with real tests. Separately, derived Civil V2 scene footings differ 1/9 HIP and 5/10 MUJI after reflection, even when original architecture inputs match. Recheck C038 of RF05 before further validation. Do not hide either difference.


## RF04 #130 · 2026-12-15 16:04 ICT · main 2792ad82

Local Full in progress. Do not edit guarded code, restart, push or close before checking the exit marker, receipt and XML. Current XML counts vitest 249/249, smoke 16/16, regression-fast 286/286.

Guarded source 75d3287f1d0d13d5eb5c9bedef5fab944650d4a143f7f3e2dd395dc217cc0351. Check scratch/rf04-1215/refcheck-1437/full2.log, full2.exit and scratch/ci/receipts/130.json. Isolated PG 127.0.0.1:55826/scaffold_ci only. Stop smart after workers exit and zero clients. CircleCI only, no prod. Never stage the two historical PHASE28I diffs. Keep main, fast-forward existing sync branch and use ticket_gate.py push after verified closure. Previous da2d61a8 failed on colour codes in three known ROUND messages. Prior logs in scratch/rf04-1215/evidence-da2d61a8. Do not edit the baseline.
RF04 entry correction 75bf360a. Guard 21/21, API 7/7, Ruff and MyPy clean. Fresh 4/4 API-CAD captures, 46 leaves. Read src/docs/outputs/RF04_ENTRY_RECHECK_20261215.json and scratch/rf04-1215/refcheck-1437/after/RF04-ThreeJS-audit.html. No sector collisions or bay incursions. No vehicle claim. HIP priced subset 299061.03 THB each. MUJI C-12 site pump differs 162.45 THB as before. Strict CAD HIP 1/12 and MUJI 3/10, semantic presence FAIL. Reference appearance FAIL, pending RF06 geometry and materials. Use same source from project through CAD, IFC, Three.js. Preserve raw gaps and missing Z. After #130 then #131 C038–046, then #132. PRELIMINARY / NOT FOR CONSTRUCTION. Construction evidence 13/40.
Further visual checks (15:13 ICT). RF04 verifies frozen 2D measurements. The shared derived 3D model still fails reference parity. 112 openings across all four runs retain mirrored centers. In MUJI at y=8.875 m the rear carport edge starts at x=2.000 m versus reflected 2.075 m (0.075 m endpoint discrepancy). See scratch/rf04-1215/refcheck-1437/after/corner-replay.json and corner-two-pass.py. scene_compiler.py:369–447 mutates wall endpoints while deciding corner neighbors. Compute all deltas from original endpoints, then apply each wall's own direction. In-memory trial only removed area and centroid deltas on both pilots, unchanged openings. Integrate under RF06 with real tests. Separately, derived Civil V2 scene footings differ 1/9 HIP and 5/10 MUJI after reflection, even when original architecture inputs match. Recheck C038 of RF05 before further validation. Do not hide either difference.


## RF04 #130 · 2026-12-15 15:50 ICT · main 2792ad82

Local Full in progress. Do not edit guarded code, restart, push or close before checking the exit marker, receipt and XML. Current XML counts vitest 249/249, smoke 16/16, regression-fast 286/286.

Guarded source 75d3287f1d0d13d5eb5c9bedef5fab944650d4a143f7f3e2dd395dc217cc0351. Check scratch/rf04-1215/refcheck-1437/full2.log, full2.exit and scratch/ci/receipts/130.json. Isolated PG 127.0.0.1:55826/scaffold_ci only. Stop smart after workers exit and zero clients. CircleCI only, no prod. Never stage the two historical PHASE28I diffs. Keep main, fast-forward existing sync branch and use ticket_gate.py push after verified closure. Previous da2d61a8 failed on colour codes in three known ROUND messages. Prior logs in scratch/rf04-1215/evidence-da2d61a8. Do not edit the baseline.
RF04 entry correction 75bf360a. Guard 21/21, API 7/7, Ruff and MyPy clean. Fresh 4/4 API-CAD captures, 46 leaves. Read src/docs/outputs/RF04_ENTRY_RECHECK_20261215.json and scratch/rf04-1215/refcheck-1437/after/RF04-ThreeJS-audit.html. No sector collisions or bay incursions. No vehicle claim. HIP priced subset 299061.03 THB each. MUJI C-12 site pump differs 162.45 THB as before. Strict CAD HIP 1/12 and MUJI 3/10, semantic presence FAIL. Reference appearance FAIL, pending RF06 geometry and materials. Use same source from project through CAD, IFC, Three.js. Preserve raw gaps and missing Z. After #130 then #131 C038–046, then #132. PRELIMINARY / NOT FOR CONSTRUCTION. Construction evidence 13/40.
Further visual checks (15:13 ICT). RF04 verifies frozen 2D measurements. The shared derived 3D model still fails reference parity. 112 openings across all four runs retain mirrored centers. In MUJI at y=8.875 m the rear carport edge starts at x=2.000 m versus reflected 2.075 m (0.075 m endpoint discrepancy). See scratch/rf04-1215/refcheck-1437/after/corner-replay.json and corner-two-pass.py. scene_compiler.py:369–447 mutates wall endpoints while deciding corner neighbors. Compute all deltas from original endpoints, then apply each wall's own direction. In-memory trial only removed area and centroid deltas on both pilots, unchanged openings. Integrate under RF06 with real tests. Separately, derived Civil V2 scene footings differ 1/9 HIP and 5/10 MUJI after reflection, even when original architecture inputs match. Recheck C038 of RF05 before further validation. Do not hide either difference.


## RF04 #130 · 2026-12-15 15:36 ICT · main 2792ad82

Local Full in progress. Do not edit guarded code, restart, push or close before checking the exit marker, receipt and XML. Current XML counts vitest 249/249, smoke 16/16, regression-fast 286/286.

Guarded source 75d3287f1d0d13d5eb5c9bedef5fab944650d4a143f7f3e2dd395dc217cc0351. Check scratch/rf04-1215/refcheck-1437/full2.log, full2.exit and scratch/ci/receipts/130.json. Isolated PG 127.0.0.1:55826/scaffold_ci only. Stop smart after workers exit and zero clients. CircleCI only, no prod. Never stage the two historical PHASE28I diffs. Keep main, fast-forward existing sync branch and use ticket_gate.py push after verified closure. Previous da2d61a8 failed on colour codes in three known ROUND messages. Prior logs in scratch/rf04-1215/evidence-da2d61a8. Do not edit the baseline.
RF04 entry correction 75bf360a. Guard 21/21, API 7/7, Ruff and MyPy clean. Fresh 4/4 API-CAD captures, 46 leaves. Read src/docs/outputs/RF04_ENTRY_RECHECK_20261215.json and scratch/rf04-1215/refcheck-1437/after/RF04-ThreeJS-audit.html. No sector collisions or bay incursions. No vehicle claim. HIP priced subset 299061.03 THB each. MUJI C-12 site pump differs 162.45 THB as before. Strict CAD HIP 1/12 and MUJI 3/10, semantic presence FAIL. Reference appearance FAIL, pending RF06 geometry and materials. Use same source from project through CAD, IFC, Three.js. Preserve raw gaps and missing Z. After #130 then #131 C038–046, then #132. PRELIMINARY / NOT FOR CONSTRUCTION. Construction evidence 13/40.
Further visual checks (15:13 ICT). RF04 verifies frozen 2D measurements. The shared derived 3D model still fails reference parity. 112 openings across all four runs retain mirrored centers. In MUJI at y=8.875 m the rear carport edge starts at x=2.000 m versus reflected 2.075 m (0.075 m endpoint discrepancy). See scratch/rf04-1215/refcheck-1437/after/corner-replay.json and corner-two-pass.py. scene_compiler.py:369–447 mutates wall endpoints while deciding corner neighbors. Compute all deltas from original endpoints, then apply each wall's own direction. In-memory trial only removed area and centroid deltas on both pilots, unchanged openings. Integrate under RF06 with real tests. Separately, derived Civil V2 scene footings differ 1/9 HIP and 5/10 MUJI after reflection, even when original architecture inputs match. Recheck C038 of RF05 before further validation. Do not hide either difference.


## RF04 #130 · 2026-12-15 15:22 ICT · main 2792ad82

Local Full in progress. Do not edit guarded code, restart, push or close before checking the exit marker, receipt and XML. Current XML counts vitest 249/249, smoke 16/16, regression-fast 286/286.

Guarded source 75d3287f1d0d13d5eb5c9bedef5fab944650d4a143f7f3e2dd395dc217cc0351. Check scratch/rf04-1215/refcheck-1437/full2.log, full2.exit and scratch/ci/receipts/130.json. Isolated PG 127.0.0.1:55826/scaffold_ci only. Stop smart after workers exit and zero clients. CircleCI only, no prod. Never stage the two historical PHASE28I diffs. Keep main, fast-forward existing sync branch and use ticket_gate.py push after verified closure. Previous da2d61a8 failed on colour codes in three known ROUND messages. Prior logs in scratch/rf04-1215/evidence-da2d61a8. Do not edit the baseline.
RF04 entry correction 75bf360a. Guard 21/21, API 7/7, Ruff and MyPy clean. Fresh 4/4 API-CAD captures, 46 leaves. Read src/docs/outputs/RF04_ENTRY_RECHECK_20261215.json and scratch/rf04-1215/refcheck-1437/after/RF04-ThreeJS-audit.html. No sector collisions or bay incursions. No vehicle claim. HIP priced subset 299061.03 THB each. MUJI C-12 site pump differs 162.45 THB as before. Strict CAD HIP 1/12 and MUJI 3/10, semantic presence FAIL. Reference appearance FAIL, pending RF06 geometry and materials. Use same source from project through CAD, IFC, Three.js. Preserve raw gaps and missing Z. After #130 then #131 C038–046, then #132. PRELIMINARY / NOT FOR CONSTRUCTION. Construction evidence 13/40.
Further visual checks (15:13 ICT). RF04 verifies frozen 2D measurements. The shared derived 3D model still fails reference parity. 112 openings across all four runs retain mirrored centers. In MUJI at y=8.875 m the rear carport edge starts at x=2.000 m versus reflected 2.075 m (0.075 m endpoint discrepancy). See scratch/rf04-1215/refcheck-1437/after/corner-replay.json and corner-two-pass.py. scene_compiler.py:369–447 mutates wall endpoints while deciding corner neighbors. Compute all deltas from original endpoints, then apply each wall's own direction. In-memory trial only removed area and centroid deltas on both pilots, unchanged openings. Integrate under RF06 with real tests. Separately, derived Civil V2 scene footings differ 1/9 HIP and 5/10 MUJI after reflection, even when original architecture inputs match. Recheck C038 of RF05 before further validation. Do not hide either difference.


## RF04 #130 · 2026-12-15 15:08 ICT · main 2792ad82

Local Full in progress. Do not edit guarded code, restart, push or close before checking the exit marker, receipt and XML. Current XML counts pending.

Guarded source 75d3287f1d0d13d5eb5c9bedef5fab944650d4a143f7f3e2dd395dc217cc0351. Check scratch/rf04-1215/refcheck-1437/full2.log, full2.exit and scratch/ci/receipts/130.json. Isolated PG 127.0.0.1:55826/scaffold_ci only. Stop smart after workers exit and zero clients. CircleCI only, no prod. Never stage the two historical PHASE28I diffs. Keep main, fast-forward existing sync branch and use ticket_gate.py push after verified closure. Previous da2d61a8 failed on colour codes in three known ROUND messages. Prior logs in scratch/rf04-1215/evidence-da2d61a8. Do not edit the baseline.
RF04 entry correction 75bf360a. Guard 21/21, API 7/7, Ruff and MyPy clean. Fresh 4/4 API-CAD captures, 46 leaves. Read src/docs/outputs/RF04_ENTRY_RECHECK_20261215.json and scratch/rf04-1215/refcheck-1437/after/RF04-ThreeJS-audit.html. No sector collisions or bay incursions. No vehicle claim. HIP priced subset 299061.03 THB each. MUJI C-12 site pump differs 162.45 THB as before. Strict CAD HIP 1/12 and MUJI 3/10, semantic presence FAIL. Reference appearance FAIL, pending RF06 geometry and materials. Use same source from project through CAD, IFC, Three.js. Preserve raw gaps and missing Z. After #130 then #131 C038–046, then #132. PRELIMINARY / NOT FOR CONSTRUCTION. Construction evidence 13/40.


## RF04 #130 · 2026-12-15 15:00 ICT · main 75bf360a

RF04 #130 OPEN. Active work on main only. Preliminary, no construction release. No Google builds or prod. No parallel Full. Local main 75bf360a, 7 tested files. Remote and sync remain da2d61a8 (CircleCI 10/10). Run 1 ended 14:42:48 exit 1. No 130.json yet. Raw XML/logs in scratch/rf04-1215/evidence-da2d61a8. Local Vitest 249/249, Chromium 16/16, fast 286/286, Full worker 2231/2231. ROUND 55/66 raw. Three changed failures were pytest SGR escapes. Guard now ignores only colour for comparisons, forces no pytest colour, baseline ad7cae27 unchanged. Guard 21/21, old XML replay 11 known, 0 new. Never substitute replay for a fresh Full.
Visual review of both hands via actual Three.js and archived CAD found HIP side entry and parking/living door sector in reserved bay by 0.50196 m² on all 4. Changed HIP front anchor and generated swing toward living, updated mirrored LP-1 host test. Local API 7/7, Ruff clean, MyPy app 381 + CI scripts 3 clean. Fresh outputs in scratch/rf04-1215/refcheck-1437/after via fresh4.xml once complete. Check run IDs and sweep polygons. No actual vehicle envelope supplied. HIP glazing, open terrace finish, roof profile and both pilots' material parity pending #132. Frozen evidence remains unchanged. No waiver of raw sheet failures. Fresh HIP left, Run 925df8e5-6685-456a-b8b7-b14ac3601be4. All 13 door sectors checked from CAD, no intersecting pairs, parking bay gap 149.9 mm, entry sweep to LP-1 anchor 500.06 mm (point only). HIP right run 49d0fae4-e5cc-4105-801c-54aa65c25be1. No material or style parity claim. Keep API -> CAD -> common scene -> Three.js and IFC one pipeline. Full must bind committed source before closure.
C038 next: Civil V2 assigns a slab edge to the first equally near span, so mirrored pilot steel differs by 26.12 kg HIP and 17.45 kg MUJI despite equal priced HIP extracts. In-memory replay with projected span shares balanced all four runs and matched quantities. No RF05 implementation or approval yet. Preserve preliminary source status. No Google builds or production operations. Both refs were verified at da2d61a8. All four export ZIP hashes matched. HIP both hands matched across all 78 priced lines at 299919 THB per hand. HIP strict 1/12, 22 open codes each. MUJI strict 3/10, 11 codes each. Original fingerprint 8cb5ed95131d384b5019aa266ac89a75620dc664e6342e4eb0ecf346cf81145a. Verify final counts with XML and gate. Early diagnostics only for #131 show duplicate wall strips, tie-dependent slab load assignment, and sanitary Z missing at 95/95 points MUJI, 146/147 HIP. Pump load once at 291.8/332.4 W respectively. Unconfirmed wall supports and pipe routes must stay preliminary. Do not conflate the priced extract with civil takeoff. C039 found all 9 MUJI and 13 HIP sanitary anchors follow fixed room-local X rather than the template hand. Replaying place_sanitary_fixtures on the real inputs with mirrored grid candidates and actual door sectors maps 9/9 and 13/13, keeping explicit placements. This is a trial only. Integrate through the sanitary spatial source after RF04, cover with fresh API/CAD tests. No general permission to fill missing Z.

Local scoped results in scratch/rf04-1215, latest first · hip18R 1/1, hip18L 1/1, hipArchive 1/1, hipProtected 3/3, hip18Panel 35/35. See individual XML for earlier revisions. Keep historical PHASE28I diffs unstaged. Preliminary only. Construction 13/40.


## RF04 #130 · 2026-12-15 14:46 ICT · main da2d61a8

RF04 #130 OPEN. Source da2d61a8. Local run exited 1 at 14:42:48 ICT. No 130.json. Raw logs and XML preserved at scratch/rf04-1215/evidence-da2d61a8. Full worker 2231/2231 PASS. ROUND 55/66 raw, 8 known and 3 changed by pytest SGR escape formatting. Removing only colour codes in memory matches all 11 previous signatures, no baseline rewrite allowed. Fix formatting and recheck. The trial door repositioning in refcheck-1437 is uncommitted diagnostic evidence, no software release yet. Existing CircleCI 10/10. Never start a second run while another worker is alive. Guarded tests, gate and two-branch push remain mandatory. C038 next: Civil V2 assigns a slab edge to the first equally near span, so mirrored pilot steel differs by 26.12 kg HIP and 17.45 kg MUJI despite equal priced HIP extracts. In-memory replay with projected span shares balanced all four runs and matched quantities. No RF05 implementation or approval yet. Preserve preliminary source status. No Google builds or production operations. Both refs were verified at da2d61a8. All four export ZIP hashes matched. HIP both hands matched across all 78 priced lines at 299919 THB per hand. HIP strict 1/12, 22 open codes each. MUJI strict 3/10, 11 codes each. Source fingerprint 8cb5ed95131d384b5019aa266ac89a75620dc664e6342e4eb0ecf346cf81145a. Verify final counts with XML and gate. Early diagnostics only for #131 show duplicate wall strips, tie-dependent slab load assignment, and sanitary Z missing at 95/95 points MUJI, 146/147 HIP. Pump load once at 291.8/332.4 W respectively. Unconfirmed wall supports and pipe routes must stay preliminary. Do not conflate the priced extract with civil takeoff. C039 found all 9 MUJI and 13 HIP sanitary anchors follow fixed room-local X rather than the template hand. Replaying place_sanitary_fixtures on the real inputs with mirrored grid candidates and actual door sectors maps 9/9 and 13/13, keeping explicit placements. This is a trial only. Integrate through the sanitary spatial source after RF04, cover with fresh API/CAD tests. No general permission to fill missing Z.

Visual review 14:42 ICT · FAIL, keep visible through #131 and #132. See scratch/rf04-1215/refcheck-1437. Three.js r180 rendered close-left/right and din-left/right from the four frozen architecture and civil snapshots. MEP excluded for these views. Existing HIP entry D01 and porch face the side wall, not the street. Existing parking-to-living 900 mm leaves sweep into each reserved bay by 0.50196 m². The actual vehicle envelope is unknown. Single exterior entry per hand, no door-sector pair clashes across 46 door leaves. The trial-only front HIP entry and reversing the parking door toward living yielded zero bay overlap and no presentation furniture hits. Rebuild from source and recheck before accepting. Original snapshots unchanged. MUJI footing sizes differ across hands. Ground, materials, glazing, the HIP terrace and roof profile remain open. This visual check does not grant construction approval.

Local scoped results in scratch/rf04-1215, latest first · hip18R 1/1, hip18L 1/1, hipArchive 1/1, hipProtected 3/3, hip18Panel 35/35. See individual XML for earlier revisions. Keep historical PHASE28I diffs unstaged. Preliminary only. Construction 13/40.


## RF04 #130 · 2026-12-15 14:32 ICT · main da2d61a8

RF04 #130 remains OPEN. Gate checked and pushed b6953a83 (source), 0a1c79e0 (paired evidence) and da2d61a8 (handoff) together to main and codex/phase28-engineer-ready-cad. The protected PHASE28I diffs stay unstaged. CircleCI on da2d61a8 passed 10/10 at 12:45 ICT. Check scratch/rf04-1215/circle-da2d61a8.json for both workflows 2d97a36b and a589d174 with 5/5 each. Do not retry green CI. Local Full started 12:05 ICT on the same source fingerprint. Worker 23848 finished the Full suite at 14:08:18 ICT, 2231/2231 PASS in scratch/ci-regression-local/regression-full.xml. Parent 18384 proceeded to ROUND. Check round-verdict.json against all 65 baseline cases before closing. Do not start another run or stop PG while active. Inspect hipFull.log/exit and PostgreSQL before touching any process. Avoid simultaneous edits or reruns. Vitest 249/249, Chromium 16/16 and Fast 286/286 PASS. Check scratch/rf04-1215/hipFull.log and hipFull.exit plus scratch/ci-regression-local/*.xml, do not duplicate. Require matching scratch/ci/receipts/130.json before closing. CAD exports and measured results are in RF04_HIP_20261215. C038 next: Civil V2 assigns a slab edge to the first equally near span, so mirrored pilot steel differs by 26.12 kg HIP and 17.45 kg MUJI despite equal priced HIP extracts. In-memory replay with projected span shares balanced all four runs and matched quantities. No RF05 implementation or approval yet. Preserve preliminary source status. No Google builds or production operations. Both refs were verified at da2d61a8. All four export ZIP hashes matched. HIP both hands matched across all 78 priced lines at 299919 THB per hand. HIP strict 1/12, 22 open codes each. MUJI strict 3/10, 11 codes each. Source fingerprint 8cb5ed95131d384b5019aa266ac89a75620dc664e6342e4eb0ecf346cf81145a. Verify final counts with XML and gate. Early diagnostics only for #131 show duplicate wall strips, tie-dependent slab load assignment, and sanitary Z missing at 95/95 points MUJI, 146/147 HIP. Pump load once at 291.8/332.4 W respectively. Unconfirmed wall supports and pipe routes must stay preliminary. Do not conflate the priced extract with civil takeoff. C039 found all 9 MUJI and 13 HIP sanitary anchors follow fixed room-local X rather than the template hand. Replaying place_sanitary_fixtures on the real inputs with mirrored grid candidates and actual door sectors maps 9/9 and 13/13, keeping explicit placements. This is a trial only. Integrate through the sanitary spatial source after RF04, cover with fresh API/CAD tests. No general permission to fill missing Z.

Local scoped results in scratch/rf04-1215, latest first · hip18R 1/1, hip18L 1/1, hipArchive 1/1, hipProtected 3/3, hip18Panel 35/35. See individual XML for earlier revisions. Keep historical PHASE28I diffs unstaged. Preliminary only. Construction 13/40.


## RF04 #130 · 2026-12-15 14:18 ICT · main da2d61a8

RF04 #130 remains OPEN. Gate checked and pushed b6953a83 (source), 0a1c79e0 (paired evidence) and da2d61a8 (handoff) together to main and codex/phase28-engineer-ready-cad. The protected PHASE28I diffs stay unstaged. CircleCI on da2d61a8 passed 10/10 at 12:45 ICT. Check scratch/rf04-1215/circle-da2d61a8.json for both workflows 2d97a36b and a589d174 with 5/5 each. Do not retry green CI. Local Full started 12:05 ICT on the same source fingerprint. Worker 23848 finished the Full suite at 14:08:18 ICT, 2231/2231 PASS in scratch/ci-regression-local/regression-full.xml. Parent 18384 proceeded to ROUND. Check round-verdict.json against all 65 baseline cases before closing. Do not start another run or stop PG while active. Inspect hipFull.log/exit and PostgreSQL before touching any process. Avoid simultaneous edits or reruns. Vitest 249/249, Chromium 16/16 and Fast 286/286 PASS. Check scratch/rf04-1215/hipFull.log and hipFull.exit plus scratch/ci-regression-local/*.xml, do not duplicate. Require matching scratch/ci/receipts/130.json before closing. CAD exports and measured results are in RF04_HIP_20261215. C038 next: Civil V2 assigns a slab edge to the first equally near span, so mirrored pilot steel differs by 26.12 kg HIP and 17.45 kg MUJI despite equal priced HIP extracts. In-memory replay with projected span shares balanced all four runs and matched quantities. No RF05 implementation or approval yet. Preserve preliminary source status. No Google builds or production operations. Both refs were verified at da2d61a8. All four export ZIP hashes matched. HIP both hands matched across all 78 priced lines at 299919 THB per hand. HIP strict 1/12, 22 open codes each. MUJI strict 3/10, 11 codes each. Source fingerprint 8cb5ed95131d384b5019aa266ac89a75620dc664e6342e4eb0ecf346cf81145a. Verify final counts with XML and gate. Early diagnostics only for #131 show duplicate wall strips, tie-dependent slab load assignment, and sanitary Z missing at 95/95 points MUJI, 146/147 HIP. Pump load once at 291.8/332.4 W respectively. Unconfirmed wall supports and pipe routes must stay preliminary. Do not conflate the priced extract with civil takeoff. C039 found all 9 MUJI and 13 HIP sanitary anchors follow fixed room-local X rather than the template hand. Replaying place_sanitary_fixtures on the real inputs with mirrored grid candidates and actual door sectors maps 9/9 and 13/13, keeping explicit placements. This is a trial only. Integrate through the sanitary spatial source after RF04, cover with fresh API/CAD tests. No general permission to fill missing Z.

Local scoped results in scratch/rf04-1215, latest first · hip18R 1/1, hip18L 1/1, hipArchive 1/1, hipProtected 3/3, hip18Panel 35/35. See individual XML for earlier revisions. Keep historical PHASE28I diffs unstaged. Preliminary only. Construction 13/40.


## RF04 #130 · 2026-12-15 14:04 ICT · main da2d61a8

RF04 #130 remains OPEN. Gate checked and pushed b6953a83 (source), 0a1c79e0 (paired evidence) and da2d61a8 (handoff) together to main and codex/phase28-engineer-ready-cad. The protected PHASE28I diffs stay unstaged. CircleCI on da2d61a8 passed 10/10 at 12:45 ICT. Check scratch/rf04-1215/circle-da2d61a8.json for both workflows 2d97a36b and a589d174 with 5/5 each. Do not retry green CI. Local Full began 12:05 ICT on the same guarded source fingerprint, worker 23848. Inspect hipFull.log/exit and PostgreSQL before touching any process. Avoid simultaneous edits or reruns. Vitest 249/249, Chromium 16/16 and Fast 286/286 PASS. Check scratch/rf04-1215/hipFull.log and hipFull.exit plus scratch/ci-regression-local/*.xml, do not duplicate. Require matching scratch/ci/receipts/130.json before closing. CAD exports and measured results are in RF04_HIP_20261215. C038 next: Civil V2 assigns a slab edge to the first equally near span, so mirrored pilot steel differs by 26.12 kg HIP and 17.45 kg MUJI despite equal priced HIP extracts. In-memory replay with projected span shares balanced all four runs and matched quantities. No RF05 implementation or approval yet. Preserve preliminary source status. No Google builds or production operations. Local Full worker started at 12:08:41 on 0a1c79e0, verified active at 12:45. Source fingerprint 8cb5ed95131d384b5019aa266ac89a75620dc664e6342e4eb0ecf346cf81145a. Verify final counts with XML and gate. Early diagnostics only for #131 show duplicate wall strips, tie-dependent slab load assignment, and sanitary Z missing at 95/95 points MUJI, 146/147 HIP. Pump load once at 291.8/332.4 W respectively. Unconfirmed wall supports and pipe routes must stay preliminary. Do not conflate the priced extract with civil takeoff. C039 found all 9 MUJI and 13 HIP sanitary anchors follow fixed room-local X rather than the template hand. Replaying place_sanitary_fixtures on the real inputs with mirrored grid candidates and actual door sectors maps 9/9 and 13/13, keeping explicit placements. This is a trial only. Integrate through the sanitary spatial source after RF04, cover with fresh API/CAD tests. No general permission to fill missing Z.

Local scoped results in scratch/rf04-1215, latest first · hip18R 1/1, hip18L 1/1, hipArchive 1/1, hipProtected 3/3, hip18Panel 35/35. See individual XML for earlier revisions. Keep historical PHASE28I diffs unstaged. Preliminary only. Construction 13/40.


## RF04 #130 · 2026-12-15 13:50 ICT · main da2d61a8

RF04 #130 remains OPEN. Gate checked and pushed b6953a83 (source), 0a1c79e0 (paired evidence) and da2d61a8 (handoff) together to main and codex/phase28-engineer-ready-cad. The protected PHASE28I diffs stay unstaged. CircleCI on da2d61a8 passed 10/10 at 12:45 ICT. Check scratch/rf04-1215/circle-da2d61a8.json for both workflows 2d97a36b and a589d174 with 5/5 each. Do not retry green CI. Local Full began 12:05 ICT on the same guarded source fingerprint, worker 23848. Inspect hipFull.log/exit and PostgreSQL before touching any process. Avoid simultaneous edits or reruns. Vitest 249/249, Chromium 16/16 and Fast 286/286 PASS. Check scratch/rf04-1215/hipFull.log and hipFull.exit plus scratch/ci-regression-local/*.xml, do not duplicate. Require matching scratch/ci/receipts/130.json before closing. CAD exports and measured results are in RF04_HIP_20261215. C038 next: Civil V2 assigns a slab edge to the first equally near span, so mirrored pilot steel differs by 26.12 kg HIP and 17.45 kg MUJI despite equal priced HIP extracts. In-memory replay with projected span shares balanced all four runs and matched quantities. No RF05 implementation or approval yet. Preserve preliminary source status. No Google builds or production operations. Local Full worker started at 12:08:41 on 0a1c79e0, verified active at 12:45. Source fingerprint 8cb5ed95131d384b5019aa266ac89a75620dc664e6342e4eb0ecf346cf81145a. Verify final counts with XML and gate. Early diagnostics only for #131 show duplicate wall strips, tie-dependent slab load assignment, and sanitary Z missing at 95/95 points MUJI, 146/147 HIP. Pump load once at 291.8/332.4 W respectively. Unconfirmed wall supports and pipe routes must stay preliminary. Do not conflate the priced extract with civil takeoff. C039 found all 9 MUJI and 13 HIP sanitary anchors follow fixed room-local X rather than the template hand. Replaying place_sanitary_fixtures on the real inputs with mirrored grid candidates and actual door sectors maps 9/9 and 13/13, keeping explicit placements. This is a trial only. Integrate through the sanitary spatial source after RF04, cover with fresh API/CAD tests. No general permission to fill missing Z.

Local scoped results in scratch/rf04-1215, latest first · hip18R 1/1, hip18L 1/1, hipArchive 1/1, hipProtected 3/3, hip18Panel 35/35. See individual XML for earlier revisions. Keep historical PHASE28I diffs unstaged. Preliminary only. Construction 13/40.


## RF04 #130 · 2026-12-15 13:36 ICT · main da2d61a8

RF04 #130 remains OPEN. Gate checked and pushed b6953a83 (source), 0a1c79e0 (paired evidence) and da2d61a8 (handoff) together to main and codex/phase28-engineer-ready-cad. The protected PHASE28I diffs stay unstaged. CircleCI on da2d61a8 passed 10/10 at 12:45 ICT. Check scratch/rf04-1215/circle-da2d61a8.json for both workflows 2d97a36b and a589d174 with 5/5 each. Do not retry green CI. Local Full began 12:05 ICT on the same guarded source fingerprint, worker 23848. Inspect hipFull.log/exit and PostgreSQL before touching any process. Avoid simultaneous edits or reruns. Vitest 249/249, Chromium 16/16 and Fast 286/286 PASS. Check scratch/rf04-1215/hipFull.log and hipFull.exit plus scratch/ci-regression-local/*.xml, do not duplicate. Require matching scratch/ci/receipts/130.json before closing. CAD exports and measured results are in RF04_HIP_20261215. C038 next: Civil V2 assigns a slab edge to the first equally near span, so mirrored pilot steel differs by 26.12 kg HIP and 17.45 kg MUJI despite equal priced HIP extracts. In-memory replay with projected span shares balanced all four runs and matched quantities. No RF05 implementation or approval yet. Preserve preliminary source status. No Google builds or production operations. Local Full worker started at 12:08:41 on 0a1c79e0, verified active at 12:45. Source fingerprint 8cb5ed95131d384b5019aa266ac89a75620dc664e6342e4eb0ecf346cf81145a. Verify final counts with XML and gate. Early diagnostics only for #131 show duplicate wall strips, tie-dependent slab load assignment, and sanitary Z missing at 95/95 points MUJI, 146/147 HIP. Pump load once at 291.8/332.4 W respectively. Unconfirmed wall supports and pipe routes must stay preliminary. Do not conflate the priced extract with civil takeoff. C039 found all 9 MUJI and 13 HIP sanitary anchors follow fixed room-local X rather than the template hand. Replaying place_sanitary_fixtures on the real inputs with mirrored grid candidates and actual door sectors maps 9/9 and 13/13, keeping explicit placements. This is a trial only. Integrate through the sanitary spatial source after RF04, cover with fresh API/CAD tests. No general permission to fill missing Z.

Local scoped results in scratch/rf04-1215, latest first · hip18R 1/1, hip18L 1/1, hipArchive 1/1, hipProtected 3/3, hip18Panel 35/35. See individual XML for earlier revisions. Keep historical PHASE28I diffs unstaged. Preliminary only. Construction 13/40.


## RF04 #130 · 2026-12-15 13:22 ICT · main da2d61a8

RF04 #130 remains OPEN. Gate checked and pushed b6953a83 (source), 0a1c79e0 (paired evidence) and da2d61a8 (handoff) together to main and codex/phase28-engineer-ready-cad. The protected PHASE28I diffs stay unstaged. CircleCI on da2d61a8 passed 10/10 at 12:45 ICT. Check scratch/rf04-1215/circle-da2d61a8.json for both workflows 2d97a36b and a589d174 with 5/5 each. Do not retry green CI. Local Full began 12:05 ICT on the same guarded source fingerprint, worker 23848. Inspect hipFull.log/exit and PostgreSQL before touching any process. Avoid simultaneous edits or reruns. Vitest 249/249, Chromium 16/16 and Fast 286/286 PASS. Check scratch/rf04-1215/hipFull.log and hipFull.exit plus scratch/ci-regression-local/*.xml, do not duplicate. Require matching scratch/ci/receipts/130.json before closing. CAD exports and measured results are in RF04_HIP_20261215. C038 next: Civil V2 assigns a slab edge to the first equally near span, so mirrored pilot steel differs by 26.12 kg HIP and 17.45 kg MUJI despite equal priced HIP extracts. In-memory replay with projected span shares balanced all four runs and matched quantities. No RF05 implementation or approval yet. Preserve preliminary source status. No Google builds or production operations. Local Full worker started at 12:08:41 on 0a1c79e0, verified active at 12:45. Source fingerprint 8cb5ed95131d384b5019aa266ac89a75620dc664e6342e4eb0ecf346cf81145a. Verify final counts with XML and gate. Early diagnostics only for #131 show duplicate wall strips, tie-dependent slab load assignment, and sanitary Z missing at 95/95 points MUJI, 146/147 HIP. Pump load once at 291.8/332.4 W respectively. Unconfirmed wall supports and pipe routes must stay preliminary. Do not conflate the priced extract with civil takeoff. C039 found all 9 MUJI and 13 HIP sanitary anchors follow fixed room-local X rather than the template hand. Replaying place_sanitary_fixtures on the real inputs with mirrored grid candidates and actual door sectors maps 9/9 and 13/13, keeping explicit placements. This is a trial only. Integrate through the sanitary spatial source after RF04, cover with fresh API/CAD tests. No general permission to fill missing Z.

Local scoped results in scratch/rf04-1215, latest first · hip18R 1/1, hip18L 1/1, hipArchive 1/1, hipProtected 3/3, hip18Panel 35/35. See individual XML for earlier revisions. Keep historical PHASE28I diffs unstaged. Preliminary only. Construction 13/40.


## RF04 #130 · 2026-12-15 13:08 ICT · main da2d61a8

RF04 #130 remains OPEN. Gate checked and pushed b6953a83 (source), 0a1c79e0 (paired evidence) and da2d61a8 (handoff) together to main and codex/phase28-engineer-ready-cad. The protected PHASE28I diffs stay unstaged. CircleCI on da2d61a8 passed 10/10 at 12:45 ICT. Check scratch/rf04-1215/circle-da2d61a8.json for both workflows 2d97a36b and a589d174 with 5/5 each. Do not retry green CI. Local Full began 12:05 ICT on the same guarded source fingerprint, worker 23848. Inspect hipFull.log/exit and PostgreSQL before touching any process. Avoid simultaneous edits or reruns. Vitest 249/249, Chromium 16/16 and Fast 286/286 PASS. Check scratch/rf04-1215/hipFull.log and hipFull.exit plus scratch/ci-regression-local/*.xml, do not duplicate. Require matching scratch/ci/receipts/130.json before closing. CAD exports and measured results are in RF04_HIP_20261215. C038 next: Civil V2 assigns a slab edge to the first equally near span, so mirrored pilot steel differs by 26.12 kg HIP and 17.45 kg MUJI despite equal priced HIP extracts. In-memory replay with projected span shares balanced all four runs and matched quantities. No RF05 implementation or approval yet. Preserve preliminary source status. No Google builds or production operations. Local Full worker started at 12:08:41 on 0a1c79e0, verified active at 12:45. Source fingerprint 8cb5ed95131d384b5019aa266ac89a75620dc664e6342e4eb0ecf346cf81145a. Verify final counts with XML and gate. Early diagnostics only for #131 show duplicate wall strips, tie-dependent slab load assignment, and sanitary Z missing at 95/95 points MUJI, 146/147 HIP. Pump load once at 291.8/332.4 W respectively. Unconfirmed wall supports and pipe routes must stay preliminary. Do not conflate the priced extract with civil takeoff. C039 found all 9 MUJI and 13 HIP sanitary anchors follow fixed room-local X rather than the template hand. Replaying place_sanitary_fixtures on the real inputs with mirrored grid candidates and actual door sectors maps 9/9 and 13/13, keeping explicit placements. This is a trial only. Integrate through the sanitary spatial source after RF04, cover with fresh API/CAD tests. No general permission to fill missing Z.

Local scoped results in scratch/rf04-1215, latest first · hip18R 1/1, hip18L 1/1, hipArchive 1/1, hipProtected 3/3, hip18Panel 35/35. See individual XML for earlier revisions. Keep historical PHASE28I diffs unstaged. Preliminary only. Construction 13/40.


## RF04 #130 · 2026-12-15 12:54 ICT · main da2d61a8

RF04 #130 remains OPEN. Gate checked and pushed b6953a83 (source), 0a1c79e0 (paired evidence) and da2d61a8 (handoff) together to main and codex/phase28-engineer-ready-cad. The protected PHASE28I diffs stay unstaged. CircleCI on da2d61a8 passed 10/10 at 12:45 ICT. Check scratch/rf04-1215/circle-da2d61a8.json for both workflows 2d97a36b and a589d174 with 5/5 each. Do not retry green CI. Local Full began 12:05 ICT on the same guarded source fingerprint, worker 23848. Inspect hipFull.log/exit and PostgreSQL before touching any process. Avoid simultaneous edits or reruns. Vitest 249/249, Chromium 16/16 and Fast 286/286 PASS. Check scratch/rf04-1215/hipFull.log and hipFull.exit plus scratch/ci-regression-local/*.xml, do not duplicate. Require matching scratch/ci/receipts/130.json before closing. CAD exports and measured results are in RF04_HIP_20261215. C038 next: Civil V2 assigns a slab edge to the first equally near span, so mirrored pilot steel differs by 26.12 kg HIP and 17.45 kg MUJI despite equal priced HIP extracts. In-memory replay with projected span shares balanced all four runs and matched quantities. No RF05 implementation or approval yet. Preserve preliminary source status. No Google builds or production operations. Local Full worker started at 12:08:41 on 0a1c79e0, verified active at 12:45. Source fingerprint 8cb5ed95131d384b5019aa266ac89a75620dc664e6342e4eb0ecf346cf81145a. Verify final counts with XML and gate. Early diagnostics only for #131 show duplicate wall strips, tie-dependent slab load assignment, and sanitary Z missing at 95/95 points MUJI, 146/147 HIP. Pump load once at 291.8/332.4 W respectively. Unconfirmed wall supports and pipe routes must stay preliminary. Do not conflate the priced extract with civil takeoff. C039 found all 9 MUJI and 13 HIP sanitary anchors follow fixed room-local X rather than the template hand. Replaying place_sanitary_fixtures on the real inputs with mirrored grid candidates and actual door sectors maps 9/9 and 13/13, keeping explicit placements. This is a trial only. Integrate through the sanitary spatial source after RF04, cover with fresh API/CAD tests. No general permission to fill missing Z.

Local scoped results in scratch/rf04-1215, latest first · hip18R 1/1, hip18L 1/1, hipArchive 1/1, hipProtected 3/3, hip18Panel 35/35. See individual XML for earlier revisions. Keep historical PHASE28I diffs unstaged. Preliminary only. Construction 13/40.


## RF04 #130 · 2026-12-15 12:40 ICT · main da2d61a8

RF04 #130 remains OPEN. Gate checked and pushed b6953a83 (source), 0a1c79e0 (paired evidence) and da2d61a8 (handoff) together to main and codex/phase28-engineer-ready-cad. The protected PHASE28I diffs stay unstaged. Both isolated CircleCI workflows started on da2d61a8. Verify by SHA before retrying anything. Local Full began 12:05 ICT on the same guarded source fingerprint, worker 23848. Inspect hipFull.log/exit and PostgreSQL before touching any process. Avoid simultaneous edits or reruns. Vitest 249/249, Chromium 16/16 and Fast 286/286 PASS. Check scratch/rf04-1215/hipFull.log and hipFull.exit plus scratch/ci-regression-local/*.xml, do not duplicate. Require matching scratch/ci/receipts/130.json before closing. CAD exports and measured results are in RF04_HIP_20261215. C038 next: Civil V2 assigns a slab edge to the first equally near span, so mirrored pilot steel differs by 26.12 kg HIP and 17.45 kg MUJI despite equal priced HIP extracts. In-memory replay with projected span shares balanced all four runs and matched quantities. No RF05 implementation or approval yet. Preserve preliminary source status. No Google builds or production operations. Local Full worker started at 12:08:41 on 0a1c79e0, in CAD cases at 12:20. Source fingerprint 8cb5ed95131d384b5019aa266ac89a75620dc664e6342e4eb0ecf346cf81145a. Verify final counts with XML and gate. Early diagnostics only for #131 show duplicate wall strips, tie-dependent slab load assignment, and sanitary Z missing at 95/95 points MUJI, 146/147 HIP. Pump load once at 291.8/332.4 W respectively. Unconfirmed wall supports and pipe routes must stay preliminary. Do not conflate the priced extract with civil takeoff. C039 found all 9 MUJI and 13 HIP sanitary anchors follow fixed room-local X rather than the template hand. Replaying place_sanitary_fixtures on the real inputs with mirrored grid candidates and actual door sectors maps 9/9 and 13/13, keeping explicit placements. This is a trial only. Integrate through the sanitary spatial source after RF04, cover with fresh API/CAD tests. No general permission to fill missing Z.

Local scoped results in scratch/rf04-1215, latest first · hip18R 1/1, hip18L 1/1, hipArchive 1/1, hipProtected 3/3, hip18Panel 35/35. See individual XML for earlier revisions. Keep historical PHASE28I diffs unstaged. Preliminary only. Construction 13/40.


## RF04 #130 · 2026-12-15 12:26 ICT · main 0a1c79e0

RF04 #130 source b6953a83 and HIP evidence 0a1c79e0 on main. Full started 12:05 ICT on scaffold_ci 127.0.0.1:55826 with veraPDF 1.30.4, Vitest 249/249, Chromium 16/16 and Fast 286/286 PASS. Check scratch/rf04-1215/hipFull.log and hipFull.exit plus scratch/ci-regression-local/*.xml, do not duplicate. Require matching scratch/ci/receipts/130.json before closing. CAD exports and measured results are in RF04_HIP_20261215. C038 next: Civil V2 assigns a slab edge to the first equally near span, so mirrored pilot steel differs by 26.12 kg HIP and 17.45 kg MUJI despite equal priced HIP extracts. In-memory replay with projected span shares balanced all four runs and matched quantities. No RF05 implementation or approval yet. Preserve preliminary source status. No Google builds or production operations. Local Full worker started at 12:08:41 on 0a1c79e0, in CAD cases at 12:20. Source fingerprint 8cb5ed95131d384b5019aa266ac89a75620dc664e6342e4eb0ecf346cf81145a. Verify final counts with XML and gate. Early diagnostics only for #131 show duplicate wall strips, tie-dependent slab load assignment, and sanitary Z missing at 95/95 points MUJI, 146/147 HIP. Pump load once at 291.8/332.4 W respectively. Unconfirmed wall supports and pipe routes must stay preliminary. Do not conflate the priced extract with civil takeoff. C039 found all 9 MUJI and 13 HIP sanitary anchors follow fixed room-local X rather than the template hand. Replaying place_sanitary_fixtures on the real inputs with mirrored grid candidates and actual door sectors maps 9/9 and 13/13, keeping explicit placements. This is a trial only. Integrate through the sanitary spatial source after RF04, cover with fresh API/CAD tests. No general permission to fill missing Z.

Local scoped results in scratch/rf04-1215, latest first · hip18R 1/1, hip18L 1/1, hipArchive 1/1, hipProtected 3/3, hip18Panel 35/35. See individual XML for earlier revisions. Keep historical PHASE28I diffs unstaged. Preliminary only. Construction 13/40.


## RF04 #130 · 2026-12-15 12:12 ICT · main 0a1c79e0

RF04 #130 source b6953a83 and HIP evidence 0a1c79e0 on main. Full started 12:05 ICT on scaffold_ci 127.0.0.1:55826 with veraPDF 1.30.4, Vitest 249/249, Chromium 16/16 and Fast 286/286 PASS. Check scratch/rf04-1215/hipFull.log and hipFull.exit plus scratch/ci-regression-local/*.xml, do not duplicate. Require matching scratch/ci/receipts/130.json before closing. CAD exports and measured results are in RF04_HIP_20261215. C038 next: Civil V2 assigns a slab edge to the first equally near span, so mirrored pilot steel differs by 26.12 kg HIP and 17.45 kg MUJI despite equal priced HIP extracts. In-memory replay with projected span shares balanced all four runs and matched quantities. No RF05 implementation or approval yet. Preserve preliminary source status. No Google builds or production operations.

Local scoped results in scratch/rf04-1215, latest first · hip18R 1/1, hip18L 1/1, hipArchive 1/1, hipProtected 3/3, hip18Panel 35/35. See individual XML for earlier revisions. Keep historical PHASE28I diffs unstaged. Preliminary only. Construction 13/40.


## RF04 #130 · 2026-12-15 12:05 ICT · main b6953a83

HIP source b6953a83. See src/docs/outputs/RF04_HIP_20261215/README.md and audit.json. Mirror, CAD archives, 78 priced BOQ lines (299919 THB per hand), 19 rooms and 36 cuts verified. Both CAD truth gates PASS, strict 1/12 per hand, 22 open engineering codes per hand. No construction release. HIP and LP-1 35/35, protected 3/3, diagnostic 414/415 with sole missing veraPDF retested PASS 1/1 on 1.30.4. Fast 286, Vitest 249, Chromium 16 passed. Full #130 use SCAFFOLD_VERAPDF=scratch/tooling/verapdf/installed/verapdf.bat with local scaffold_ci port 55826. Inspect scratch/rf04-1215/hipFull.log, hipFull.exit and scratch/ci/receipts/130.json before closure. Do not rerun active tests. Keep #130 open until the matching Full receipt.

Local scoped results in scratch/rf04-1215, latest first · hip18R 1/1, hip18L 1/1, hipArchive 1/1, hipProtected 3/3, hip18Panel 35/35. See individual XML for earlier revisions. Keep historical PHASE28I diffs unstaged. Preliminary only. Construction 13/40.


## RF04 #130 · 2026-12-15 11:58 ICT · main 9ef3a877

RF04 #130 HIP left/right two-storey trial runs. Floor ledgers 61.6757 and 60.1532 m2 net, target 192 m2 unresolved by design. Paired exports retesting after bath swing and terrace cuts. All four live-data Canvas floor renders have linked stair and access, 15 treads, no page errors. Ruff and MyPy green. Never promote preliminary sheets to construction release. Full and branch checks pending.

Local scoped results in scratch/rf04-1215, latest first · hipFinal 188/188, hipMuji 2/2, hip12L 1/1, hip12R 1/1, hip14 2/2. See individual XML for earlier revisions. Keep historical PHASE28I diffs unstaged. Preliminary only. Construction 13/40.


## RF04 #130 · 2026-12-15 11:44 ICT · main 9ef3a877

HIP stair between parking and entry wing, F1 living → F2 indoor foyer, two glazed panels. Vehicle head adjusted to 2.40 m after two 2.45 m beam soffits. Added HIP frozen geometry replay after Civil V2. Check hip11, hip8L and hip8R. Earlier E-201 right-hand failure identifies pump PMP-C-21-1. Need final paired exports, min/max, regression before closure. #130 still open.

Local scoped results in scratch/rf04-1215, latest first · hip13 2/2, hip8L 1/1, hip11 3/3, hip8R 0/1, hip9 2/2. See individual XML for earlier revisions. Keep historical PHASE28I diffs unstaged. Preliminary only. Construction 13/40.


## RF04 #130 · 2026-12-15 11:30 ICT · main 9ef3a877

HIP รับช่วงจาก 9ef3a877 พบไฟล์ทดสอบใหม่ test_hip_pilot.py นอก index รวมงานเดิม 10 ไฟล์. BriefPilot 2/2, Ruff และ MyPy 381 ผ่านหลังแก้ชนิดข้อมูลและข้อความเตือน. ตรวจเอกสาร CAD สองด้านที่ติดป้ายโถงชั้นบนและตรวจตำแหน่งบันไดต่อในฐานทดสอบ 127.0.0.1:55826/scaffold_ci. ยังไม่มีใบรับผล Full.

Local scoped results in scratch/rf04-1215, latest first · hipCad 0/2, hip1 2/2, hipRed 0/1. See individual XML for earlier revisions. Keep historical PHASE28I diffs unstaged. Preliminary only. Construction 13/40.


## RF04 #130 · 2026-12-15 04:46 ICT

เจ้าของอนุมัติใช้ค่ากลางในร่างทุกหลังตั้งแต่ 15 ธ.ค. ใช้โหลดและเฟสที่คำนวณจริงก่อนค่าอ้างอิง 50 A รักษาต้นทางผู้ใช้ ป้าย PRELIMINARY / NOT FOR CONSTRUCTION และผลตรวจเข้มตามจริง ไม่ต้องรอใบรับรองก่อสร้างเพื่อเริ่ม HIP
- ต่อจาก de82f4a7 และ 642ebbce ดู src/docs/outputs/RF04_MUJI_20261215/LP1_MUJI.md และ din-evidence.json ทั้งสองด้าน 14,856.70 VA ÷ 230 V = 64.59 A เลือก 80 A อัตโนมัติ ตู้ DIN 27/36M และ 12 วงจร ส่งออก E-SLD 100/100 ทั้งคู่ ใบตรวจเข้ม 3/10 ต่อด้าน เก็บอีก 7 แผ่นและ 11 รหัสหลังคาไว้ รับรองก่อสร้าง 13/40 แยกจากซอฟต์แวร์ 40/40
- Local PG 127.0.0.1:55826 scaffold_ci, dinFocus 243 ผ่าน, dinCad 2 ผ่าน 219.23s และอ่านกลับ ZIP คู่ตรงกับ Canvas + โหลด, Ruff และ MyPy 381 ผ่าน, dinFast 286/286 + Vitest 246/246 + Smoke 16/16 ไม่มีข้าม
- ขั้นถัดไปส่งทั้งสองสาขาผ่าน ticket_gate.py เท่านั้น ตรวจ CircleCI ที่ SHA จริง จากนั้นทำ HIP วัดทีละชั้น เป้า 192 เพดาน 170.50 ทดสอบบันได ระเบียงเหนือที่จอด แกนเปียก จอดซ้ายขวา ขอบเขตและรูปตัด ยังไม่ปิด #130 ต้องตรวจ Full พร้อมใบรับผลก่อนปิด คงเอกสารเก่าสองไฟล์นอก index ห้ามแตะบริการจริง

## RF04 #130 · 2026-12-15 04:34 ICT

CAD replay 2/2 generated, truth PASS and mirror parity in 9 categories. Strict score stays 2/10 with 17 disclosed gaps per hand before LP-1. Source warnings on both hands record +350 mm sill to target, R2 up to 398.452 mm above R1, 5 and 2 column-head projections above the respective control surfaces (max 12.193 and 2.187 mm). No beam soffit claim. ARC/STRUCT/Brief 325, minimum 1, Ruff and MyPy 380 clean. 409 restored. Follow owner's preliminary workflow for the new DIN LP-1 and then HIP. Do not edit the old result, source elevations or clearance thresholds.

## RF04 #130 · 2026-12-15 04:32 ICT

Local PG 55826/scaffold_ci (PID 29624). MUJI bay, source-head faces, R1/R2 joint and beam clearance review added. A consistent 2.59 m opening returned HTTP 500 before the pilot-specific API fix, now 409 NEEDS_ENGINEER_INPUT with required 2.60 m. Minimum pair 1/1, ARC + STRUCT + Brief 325/325. New CAD export in progress. Owner accepts preliminary software review separately from engineer sign-off. Preserve all CAD scores, roof/hydraulic gaps and 13/40. Next implement the owner-specified 36M, 2 x 18 LP-1 preliminary layout only for matching calculated 1P 80 A and 12 RCBO circuits. Preserve measured loads, explicit project data and original price book. See LP1_MUJI.md for the pre-change record. No ticket closure, push or live test this round yet.

## RF04 #130 · 2026-12-15 04:19 ICT

Verified 642ebbce on both local and remote branches. CircleCI 0deb8479-0dd7-4897-aa6a-b664317d98e6 and d7c9fc76-d9ff-49e5-851c-8d68cfd31843 passed 5/5 each. Confirmed existing 53/53, 171/171, A7 2/2, protected mirror 1/1 and Fast 285/285 logs. PG 55826 stopped. Continue with source-bound MUJI clearance and roof evidence. Keep the 409, LP-1 50 A reference vs calculated 80 A and all disclosure gates. CAD 2/10 per hand, HIP locked, Full pending. Historical register and T2 edits remain unstaged.

## RF04 #130 · 82a1307d · 2026-12-15 03:54 ICT

RF04 #130 · A7 / measured bounds · parent 82a1307d (CircleCI 5/5 + 5/5). See src/docs/outputs/RF04_MUJI_20261215/roof-review.json and README.md. Framing 53/53 including 7 legacy cases, drainage + analysis 171/171, vector checks 10/10, MUJI A7 2/2, minimum 1/1, protected mirror 1/1, backend Fast 285/285. Ruff clean, MyPy 380. Test-only 3 m heads with the unmodified 3.2 m negative 409 preserved. PG 55826 stopped cleanly. Verify the A7 commit SHA on both CircleCI workflows. OPEN: 2/10 CAD per hand, 17 gap codes. Need panel/main evidence plus R1/R2 structural and hydraulic inputs. HIP locked. No Full until closure. No deployment. Do not stage the two historical files or write to the retired vault.

## RF04 #130 · 82a1307d · 2026-12-15 03:50 ICT

RF04 #130 OPEN at 82a1307d, 10/10 CircleCI confirmed. Roof diagnostics, analytical test fixture and A7 wide checks pending commit. 171/171 drainage + analysis, 10/10 vectors + Batch B passed. First 10 framing delivery cases passed including the two upper-roof and two weld cases. Wait for scratch/rf04-1215/rf04finalRoof.xml, then pilotOverview, protectedPilot and roofFast in sequence on PG 55826. Keep HIP gated, local drawings still 2/10 per hand. Do not push closure, use ticket_gate for progress. Historical docs excluded. Vault points at retired tree.

## RF04 #130 · 82a1307d · 2026-12-15 03:38 ICT

82a1307d verified CircleCI 5/5 on 49a40710 and 5/5 on fe364838. Local minimum 10.40 × 10.45 m both hands through Canvas, net 61.9775 m². #130 OPEN, HIP locked. Uncommitted roof clearance diagnostics, negative 409 control, explicit synthetic support heads for analytical tests only, A7 wide framing table. Ruff and MyPy 380 clean. Roof vectors + Batch B 10/10. Check scratch/rf04-1215/{rf04finalRoof,roofUnitCheck,pilotOverview,protectedPilot,roofFast} logs before resuming. Local PG 55826 in use. Never stage the two historical docs. No live changes.

## RF04 #130 · 82a1307d · 2026-12-15 03:26 ICT

82a1307d pushed on both branches. Section exports completed after changes. See section-pair.json, 17 gaps per hand, 2/10. Do not repeat the stale 03:09 instructions. Follow both CircleCI workflows 49a40710 / fe364838. Investigating prior analytical roof calibration failures. Preserve real 409 when clearance is inadequate. HIP locked. No live changes.

## RF04 #130 · section-pair · 2026-12-15 03:21 ICT

- Reviewed section exports produced after source edits on b128ea25. See src/docs/outputs/RF04_MUJI_20261215/section-pair.json. Mirror 9/9, planArc 544 incl. 56 Brief API, Fast 285, Vitest 246, Chromium 16, paired exports 2/2, Ruff + MyPy 380 clean. Preliminary section profiles 10 doors / 6 windows. Eave graphics 5/5.
- 17 gaps per hand (was 18). SITE-PLAN + RCP-F1 pass 2/10. Resolve roof proof and main breaker conflicts without dropping markers. Investigate seven prior framing cases. HIP locked. No closure, Full receipt or live action. PG 55826 PID 27620.

## RF04 #130 · b128ea25 · 2026-12-15 03:09 ICT

SW and preview 40/40 confirmed. RF04 #130 OPEN. Owner accepted MUJI preliminary 100/60/35/+10 and 6 mm glass. Added section profiles, grid/column/bay replay and mid-eave plan points at 100 mm. See SCAFFOLD_RF04_MUJI_PRELIMINARY.md. First exports (gutter-*) precede depth inputs, rerun section-* after planArc and Fast. Unvalidated engineering remains open. HIP locked. No live traffic. Historical CI below only. circle-e8ba7a89: 5 successful, 0 pending, 0 failed, 3 successful, 0 pending, 1 failed · circle-ff8c09f6: 3 successful, 0 pending, 1 failed, 3 successful, 0 pending, 1 failed. CircleCI only. Protected historical diffs excluded.

## 2026-12-15 03:02 ICT | RF04 #130 | b128ea25

SW and preview 40/40 confirmed. RF04 #130 OPEN. Owner accepted MUJI preliminary 100/60/35/+10 and 6 mm glass. Added section profiles, grid/column/bay replay and mid-eave plan points at 100 mm. See SCAFFOLD_RF04_MUJI_PRELIMINARY.md. First exports (gutter-*) precede depth inputs, rerun section-* after planArc and Fast. Unvalidated engineering remains open. HIP locked. No live traffic. Historical CI below only.


## RF04 #130 · b128ea25 · 2026-12-15 02:55 ICT

RF04 #130 C032/C033 in progress after b128ea25. SW+preview verified 40/40 unique, no software backlog. Checking floor openings, columns and actual R1/R2 frozen edges. Keep HIP locked. Historical CI only. circle-e8ba7a89: 5 successful, 0 pending, 0 failed, 3 successful, 0 pending, 1 failed · circle-ff8c09f6: 3 successful, 0 pending, 1 failed, 3 successful, 0 pending, 1 failed. CircleCI only. Protected historical diffs excluded.

## 2026-12-15 02:42 ICT | #130 RF04 · Verified remote b128ea25

RF04 #130 C032 OPEN. b128ea25 pushed to main and codex/phase28-engineer-ready-cad. CircleCI 5/5 each (5148c048, 31c95970). See SCAFFOLD_RF04_MUJI_PRELIMINARY.md and src/docs/outputs/RF04_MUJI_20261215/README.md. Both hands exported, 2/10 local sheets pass each. 18 gaps per hand. LP-1 plan clear, 50 A remains reference vs 80 A calculated. C-12 explains 162.45 THB difference in 50 test-priced rows, 37 pending. Fast 284/284, 246/246, 16/16. Extended 601/601 last run, earlier intermittent annotation timeout and protected room identity error. Separate legacy roof framing failures 7 open. Read scratch/rf04-1215/b128ea25-final-receipt.json. Keep HIP locked. Full has not run for closeout. No production or construction release.

## RF04 #130 · b128ea25 · 2026-12-15 02:41 ICT

RF04 #130 OPEN. MUJI draft defaults in root SCAFFOLD_RF04_MUJI_PRELIMINARY.md. Panel code 758f4bc6 screens cabinet and working space. Both hands clear of door swings on plan only. Still 50 A reference vs 80 A calculation. API exports 2/2, local sheets 2/10 each. Keep HIP locked. See src/docs/outputs/RF04_MUJI_20261215/README.md, preliminary-checks.json and lp1-placement.json. Local tests panelCore 94/94 and Fast green. Earlier stable CAD 3/3, drainage 2/2, old framing clearance failures 7 outstanding. Recheck CircleCI by SHA. No Full closeout, no production or construction release. circle-e8ba7a89: 5 successful, 0 pending, 0 failed, 3 successful, 0 pending, 1 failed · circle-ff8c09f6: 3 successful, 0 pending, 1 failed, 3 successful, 0 pending, 1 failed. CircleCI only. Protected historical diffs excluded.

## RF04 #130 · b128ea25 · 2026-12-15 02:27 ICT

RF04 #130 OPEN. MUJI draft defaults in root SCAFFOLD_RF04_MUJI_PRELIMINARY.md. Panel code 758f4bc6 screens cabinet and working space. Both hands clear of door swings on plan only. Still 50 A reference vs 80 A calculation. API exports 2/2, local sheets 2/10 each. Keep HIP locked. See src/docs/outputs/RF04_MUJI_20261215/README.md, preliminary-checks.json and lp1-placement.json. Local tests panelCore 94/94 and Fast green. Earlier stable CAD 3/3, drainage 2/2, old framing clearance failures 7 outstanding. Recheck CircleCI by SHA. No Full closeout, no production or construction release. circle-e8ba7a89: 5 successful, 0 pending, 0 failed, 3 successful, 0 pending, 1 failed · circle-ff8c09f6: 3 successful, 0 pending, 1 failed, 3 successful, 0 pending, 1 failed. CircleCI only. Protected historical diffs excluded.

## 2026-12-15 02:26 ICT | #130 RF04 · MUJI · IN PROGRESS

RF04 #130 OPEN. MUJI draft defaults in root SCAFFOLD_RF04_MUJI_PRELIMINARY.md. Panel code 758f4bc6 screens cabinet and working space. Both hands clear of door swings on plan only. Still 50 A reference vs 80 A calculation. API exports 2/2, local sheets 2/10 each. Keep HIP locked. See src/docs/outputs/RF04_MUJI_20261215/README.md, preliminary-checks.json and lp1-placement.json. Local tests panelCore 94/94 and Fast green. Earlier stable CAD 3/3, drainage 2/2, old framing clearance failures 7 outstanding. Recheck CircleCI by SHA. No Full closeout, no production or construction release.

## RF04 #130 · 6cec6a36 · 2026-12-15 02:13 ICT

RF04 #130 IN PROGRESS. 6cec6a36 synchronized to main and codex, CircleCI 5/5 on each workflow. See SCAFFOLD_RF04_MUJI_PRELIMINARY.md. MUJI draft 63.21 m² both hands. Check panel positioning next. The hallway working zone intersected a door sweep on both runs. The reference main 50 A must stay separate from computed 80 A. Partial prices 168691.47 vs 168343.66 THB before panel relocation (cable +269.69, conduit +78.12). Inspect scratch/rf04-1215/{cadRepeat,drainRepeat,panelRun,panelCore,fast-panel} receipts. Keep HIP and Full closeout gated on actual results, no deployment. circle-e8ba7a89: 5 successful, 0 pending, 0 failed, 3 successful, 0 pending, 1 failed · circle-ff8c09f6: 3 successful, 0 pending, 1 failed, 3 successful, 0 pending, 1 failed. CircleCI only. Protected historical diffs excluded.

## 2026-12-15 02:06 ICT | #130 RF04 · MUJI · IN PROGRESS

RF04 #130 IN PROGRESS. 6cec6a36 synchronized to main and codex, CircleCI 5/5 on each workflow. See SCAFFOLD_RF04_MUJI_PRELIMINARY.md. MUJI draft 63.21 m² both hands. Check panel positioning next. The hallway working zone intersected a door sweep on both runs. The reference main 50 A must stay separate from computed 80 A. Partial prices 168691.47 vs 168343.66 THB before panel relocation (cable +269.69, conduit +78.12). Inspect scratch/rf04-1215/{cadRepeat,drainRepeat,panelRun,panelCore,fast-panel} receipts. Keep HIP and Full closeout gated on actual results, no deployment.

## RF04 #130 · 6cec6a36 · 2026-12-15 01:59 ICT

RF04 #130 open. SC-1F-MUJI measured 63.21 m2, both hands. Root SCAFFOLD_RF04_MUJI_PRELIMINARY.md records approved draft-only assumptions. Local 55/55 brief tests, 377/377 routing checks. E-201 original timeout fixed within budget. Two API ZIP exports PASS truth. SITE-PLAN + RCP-F1 pass local scorecards, eight sheets still fail per hand. LP-1 reference 50 A conflicts with calculated 80 A. Keep HIP locked. No production, no construction release. See src/docs/outputs/RF04_MUJI_20261215/preliminary-checks.json. Code 428b52da. Fast 284/284, Vitest 246/246, smoke 16/16. See RF04_MUJI_20261215/README.md and scratch/rf04-1215/{fast-rev,rev1.xml,newtests.xml,routing2.xml,arc9.xml,cadRepeat.log}. Verify CircleCI by SHA. No Full closeout. circle-e8ba7a89: 5 successful, 0 pending, 0 failed, 3 successful, 0 pending, 1 failed · circle-ff8c09f6: 3 successful, 0 pending, 1 failed, 3 successful, 0 pending, 1 failed. CircleCI only. Protected historical diffs excluded.

## 2026-12-15 01:51 ICT | #130 RF04 · MUJI · IN PROGRESS

RF04 #130 open. SC-1F-MUJI measured 63.21 m2, both hands. Root SCAFFOLD_RF04_MUJI_PRELIMINARY.md records approved draft-only assumptions. Local 55/55 brief tests, 377/377 routing checks. E-201 original timeout fixed within budget. Two API ZIP exports PASS truth. SITE-PLAN + RCP-F1 pass local scorecards, eight sheets still fail per hand. LP-1 reference 50 A conflicts with calculated 80 A. Keep HIP locked. No production, no construction release. See src/docs/outputs/RF04_MUJI_20261215/preliminary-checks.json. Code 428b52da. Fast 284/284, Vitest 246/246, smoke 16/16. See RF04_MUJI_20261215/README.md and scratch/rf04-1215/{fast-rev,rev1.xml,newtests.xml,routing2.xml,arc9.xml,cadRepeat.log}. Verify CircleCI by SHA. No Full closeout.

## 2026-12-15 01:48 ICT | #130 RF04 · MUJI · IN PROGRESS

RF04 #130 open. SC-1F-MUJI measured 63.21 m2, both hands. Root SCAFFOLD_RF04_MUJI_PRELIMINARY.md records approved draft-only assumptions. Local 55/55 brief tests, 377/377 routing checks. E-201 original timeout fixed within budget. Two API ZIP exports PASS truth. SITE-PLAN + RCP-F1 pass local scorecards, eight sheets still fail per hand. LP-1 reference 50 A conflicts with calculated 80 A. Keep HIP locked. No production, no construction release. See src/docs/outputs/RF04_MUJI_20261215/preliminary-checks.json.

## RF04 #130 · 89cb2ab0 · 2026-12-15 01:45 ICT

RF04 #130 open. Remote main and codex at 7f48976f, both include CI seed and replay fix. Exact CLI type check passed for 379 modules. New Canvas changes bind net measurements to run/spec/floor/room and move schematic objects off door sweeps. Re-check local diff and CI before commit. CAD E-201 timed out on both hands. Real frozen inputs, failure context and saved DXF in scratch/rf04-1215/capture-{left,right}/. No production, Google or live tests. Do not bypass the drawing gate or activate HIP. circle-e8ba7a89: 5 successful, 0 pending, 0 failed, 3 successful, 0 pending, 1 failed · circle-ff8c09f6: 3 successful, 0 pending, 1 failed, 3 successful, 0 pending, 1 failed. CircleCI only. Protected historical diffs excluded.

## 2026-12-15 01:41 ICT | #130 RF04 · MUJI · IN PROGRESS

Main ad83a628 + 89cb2ab0 local. Canvas and E-201 export verified both hands, no gate relaxed. Owner authorizes existing PRELIMINARY defaults for draft software on SC-1F-MUJI. See SCAFFOLD_RF04_MUJI_PRELIMINARY.md in root. Implementing opt-in snapshot. Keep LP-1 50 A reference separate from calculated 80 A and retain 12 RCBO branches. Keep HIP locked, no live run, no construction release. Baseline receipts in scratch/rf04-1215/verified-{left,right} and fast-final.

## RF04 #130 · ad83a628 · 2026-12-15 01:31 ICT

RF04 #130 open. Remote main and codex at 7f48976f, both include CI seed and replay fix. Exact CLI type check passed for 379 modules. New Canvas changes bind net measurements to run/spec/floor/room and move schematic objects off door sweeps. Re-check local diff and CI before commit. CAD E-201 timed out on both hands. Real frozen inputs, failure context and saved DXF in scratch/rf04-1215/capture-{left,right}/. No production, Google or live tests. Do not bypass the drawing gate or activate HIP. circle-e8ba7a89: 5 successful, 0 pending, 0 failed, 3 successful, 0 pending, 1 failed · circle-ff8c09f6: 3 successful, 0 pending, 1 failed, 3 successful, 0 pending, 1 failed. CircleCI only. Protected historical diffs excluded.

## RF04 #130 · ad83a628 · 2026-12-15 01:28 ICT

CircleCI only, base 7f48976f both workflows 5/5. Canvas net area and world +Y to screen projection checked on both MUJI plans. API 54 passed, scoped Vitest 36 passed, TS, ESLint, Prettier, Ruff and MyPy (379 app files) passed for Canvas. Offline fresh Chromium shows both 10 complete rooms and 0 invalid openings. E-201 original 64s budget unchanged. Mixed port first pass and parallel ink index under test. Frozen conflict cases now return 51 and 47 paths. Recheck whole packages separately. Original left and new left exports contain unresolved joins, roof, road, RCP, LP-1 data. User requests MUJI evidence only. Keep needs_data and do not enable HIP. No Live/Prod, no closure. Legacy arc9 log pending at 84%, keep local PG for active worker.

## RF04 #130 · 7f48976f · 2026-12-15 01:17 ICT

RF04 #130 open. Remote main and codex at 7f48976f, both include CI seed and replay fix. Exact CLI type check passed for 379 modules. New Canvas changes bind net measurements to run/spec/floor/room and move schematic objects off door sweeps. Re-check local diff and CI before commit. CAD E-201 timed out on both hands. Real frozen inputs, failure context and saved DXF in scratch/rf04-1215/capture-{left,right}/. No production, Google or live tests. Do not bypass the drawing gate or activate HIP. circle-e8ba7a89: 5 successful, 0 pending, 0 failed, 3 successful, 0 pending, 1 failed · circle-ff8c09f6: 3 successful, 0 pending, 1 failed, 3 successful, 0 pending, 1 failed. CircleCI only. Protected historical diffs excluded.

## RF04 #130 · 7f48976f · 2026-12-15 01:16 ICT

CircleCI only. GitHub commit statuses for 7f48976f show 30fe5291 and 5d2aea4c each 5/5 including gateway and ledger. Original arc9 process 23788 still running at 84%. Keep local 55826 open for active workers. Canvas diff under review. Frozen E-201 reached 64s on candidate_conflicts (left 2255996 expansions) and path_expansion (right 1515877). Replay both before accepting drawings. HIP and #130 closure remain gated. Two history files stay unstaged. No live tests or deploy.

## RF04 #130 · 7f48976f · 2026-12-15 01:02 ICT

RF04 #130 open. Remote main and codex at 7f48976f, both include CI seed and replay fix. Exact CLI type check passed for 379 modules. New Canvas changes bind net measurements to run/spec/floor/room and move schematic objects off door sweeps. Re-check local diff and CI before commit. CAD E-201 timed out on both hands. Real frozen inputs, failure context and saved DXF in scratch/rf04-1215/capture-{left,right}/. No production, Google or live tests. Do not bypass the drawing gate or activate HIP. circle-e8ba7a89: 5 successful, 0 pending, 0 failed, 3 successful, 0 pending, 1 failed · circle-ff8c09f6: 3 successful, 0 pending, 1 failed, 3 successful, 0 pending, 1 failed. CircleCI only. Protected historical diffs excluded.

## RF04 #130 · ff8c09f6 · 2026-12-15 00:55 ICT

RF04 #130 OPEN. ff8c09f6 includes bbba9334 and fa8b75cb. CircleCI job #109 found 8 MyPy errors. Fix checked locally using exact CI Ruff and MyPy 379 files; Fast 272/272; warning-strict two-hand replay 2/2. DXF E-201 timed out at 64s for both hands. Legacy roof geometry clearance reproduced on 377c19e7. See src/docs/outputs/RF04_MUJI_20261215/README.md. Do not bypass either check. Check subsequent SHA on both workflows. Keep HIP gated. circle-e8ba7a89: 5 successful, 0 pending, 0 failed, 3 successful, 0 pending, 1 failed · circle-ff8c09f6: 2 successful, 1 pending, 1 failed, 2 successful, 1 pending, 1 failed. CircleCI only. Protected historical diffs excluded.

## RF04 #130 · ff8c09f6 · 2026-12-15 00:48 ICT

Both remote branches confirmed at ff8c09f6 via ticket_gate. Includes fa8b75cb (replay test) and bbba9334 (MUJI). Check both CircleCI workflow IDs for that SHA, no rerun. Local API mirror and normal passed through saved run, Canvas, BOQ reconciliation. 50/77 priced in isolated fixture, see src/docs/outputs/RF04_MUJI_20261215/README.md. #130 OPEN. Inspect arc9 (started on earlier source), ROOF and CAD failures; HIP remains gated. Keep local PG 55826 until tests exit and verify no clients. circle-e8ba7a89: 5 successful, 0 pending, 0 failed, 3 successful, 0 pending, 1 failed · circle-ff8c09f6: 1 successful, 3 pending, 0 failed, 1 successful, 3 pending, 0 failed. CircleCI only. Protected historical diffs excluded.

## RF04 #130 · bbba9334 · 2026-12-15 00:45 ICT

#130 RF04 in progress. e8ba7a89 fixed fresh DB seeding. CircleCI main passed, codex failed BriefReplay timing on that SHA. fa8b75cb fixes the race. MUJI explicit measured pilot, grid, roof and geometry through Brief. Net 63.21 m² on 16 × 22 m lot. No 105 m² promise. Preliminary only. Confirmed geometry stays locked. Frontend 243/243 and smoke 16/16. Local scaffold_ci only. Open HIP, CAD/sections, full gate and CircleCI verification. No construction approval. Backend bbba9334. See src/docs/outputs/RF04_MUJI_20261215/README.md. Price coverage 50/77 in fixture. Check arc9 XML when finished, earlier in-progress source reported failures. No live/deploy. circle-e8ba7a89: 5 successful, 0 pending, 0 failed, 3 successful, 0 pending, 1 failed. CircleCI only. Protected historical diffs excluded.

## RF04 #130 · fa8b75cb · 2026-12-15 00:34 ICT

RF04 #130 open. e8ba7a89 seed fix landed on both branches. fa8b75cb replay timing fix on main. MUJI two-handed pilot in final checks with measured 63.21 m2 interior, 10 columns and 20 openings, attached roof seam, offline Viewer fixture GLB. HIP gated; no construction approval. Local PG 55826 reserved until regression exits. circle-e8ba7a89: 5 successful, 0 pending, 0 failed, 3 successful, 0 pending, 1 failed. CircleCI only. Protected historical diffs excluded.

## RF04 #130 · fa8b75cb · 2026-12-15 00:20 ICT

C032 MUJI pilot in canonical Canvas Detail (main). PostgreSQL localhost:55826/scaffold_ci only. RF04 rehearsal 4/4 including mirror, replay, opt-in API; 65.37 m² net versus 105 target on 16x22 m. CircleCI e8ba7a89 main 5 passed, codex #16 job 99 failed. fa8b75cb fixes BriefReplay locally. Frontend 243 Vitest, tsc fixed. Check scratch/rf04-1215/arc9.xml before rerunning. Verify ridge direction, structural grid and frozen scene next. No construction clearance or closure. circle-e8ba7a89: 5 successful, 0 pending, 0 failed, 3 successful, 0 pending, 1 failed. CircleCI only. Protected historical diffs excluded.

## RF04 #130 · e8ba7a89 · 2026-12-15 00:06 ICT

Fresh DB fix e8ba7a89 pushed through ticket_gate to both refs. No report from previous full worker. Local test PG restarted for RF04 on loopback 55826. C032 polygon and room-layout integration in progress. No ticket closure. circle-e8ba7a89: 1 successful, 3 pending, 0 failed, 1 successful, 3 pending, 0 failed. CircleCI only. Protected historical diffs excluded.

## CircleCI · Fresh DB repair · 2026-12-14 23:56 ICT

- `377c19e7` both workflows caught a missing active StandardProfile in the replay case. Fresh local DB reproduced 267/268. Reuse the official profile seed after migration. Two bootstraps produce one active profile, 268/268 passed, contracts 26/26 + Ruff and MyPy green. Temporary scaffold_test removed.
- Check the new SHA on both branches. Continue #130 C032 after CI. At 2026-12-15 00:04 ICT PIDs 29444/22936 had exited without regression-full.xml. Stopped the idle local PG on 55826. No Full receipt. Re-run Full on the finished RF04 source. No production work or ticket closure.

## CircleCI e27c09fd · Fast verified · 2026-12-14 23:46 ICT

- Read [SCAFFOLD_CIRCLECI_REGRESSION_HANDOFF.md](../../../SCAFFOLD_CIRCLECI_REGRESSION_HANDOFF.md). Fast 268/268 (27.259 s), Vitest 242/242, Chromium 16/16, regression/CI contracts 26/26, Ruff + MyPy 4 files. Shell 18, branch guards 8, mode flags 8, legacy flags 4. RF01 replay 11 known/0 new, RF03 first run 11 known/1 new as expected.
- Full extra tests in progress on local scaffold_ci port 55826 PID 27372. No ticket closure or production request. #130 stays at C032a 8214fb1e, resume polygon and net area checks. No Google builds. Do not stage the historical issue register or T2 handoff changes.

## RF04 #130 · C032 IN PROGRESS · 2026-12-14 23:16 ICT

RF03 #129 ปิดแล้วที่ 16f3a3cf · CircleCI main 10/10 + codex 5/5 · ยืนยันจาก GitHub ตาม workflow จริง ดู src/docs/outputs/SCAFFOLD_RF03_01_08_20261214.md · 6/12 Tickets · 31/61 ใบงานย่อย · ประเด็น ROUND เดิม 11 เคสคงอยู่และแฮช two-floor-solar ผิดครั้งแรก ผ่านเมื่อทวน 2 ครั้ง เก็บให้ #133 ตรวจซ้ำ

CI แยกต่างหาก 0168b72f · Push ปกติผ่านงานแยกจากระบบจริง 5/5 ทั้งสองสาขา ไม่พบ CD หรือ On-Production ที่ SHA นี้ · ใช้ run_onprod_livetest หรือ deploy_production เฉพาะคำสั่งต่อรอบบน main · ห้ามเปิด Google Cloud Build, Scheduler หรือเปลี่ยนบริการจริงเอง

main ในเครื่องมี C032a 8214fb1e · Gap #5 แสดงเป้าเฉพาะภายในกับเพดานก่อนหักผนังในหน้าทวนร่าง MUJI 105 เทียบ 93.75 ตร.ม. และ HIP 192 เทียบ 170.50 ตร.ม. เมื่อเปิดระเบียงเต็มเหนือโรงรถ ไม่แก้เป้า ไม่ขยายกรอบ ไม่คิดราคา · CAT 8/8, ARC + SITE + CONFIG 280/280, Vitest CV + BriefChat + API 74/74, ตรวจ API แบบออฟไลน์ 12 ภาพและไม่เลือกภาพ, Chromium 2/2, Ruff, MyPy 3, ESLint, Prettier, TypeScript และ build ผ่าน หยุด PostgreSQL 55826 แล้ว

ถัดไปอ่าน RF04.01 ใน SCAFFOLD_RF00_RF08_EXECUTION_REVIEW_20261214.md และ SCAFFOLD_HOUSE_3D_V1_PLAN_HANDOFF.md ต่อที่ brief_materialization.py ตรวจ polygon จริงของห้อง ผนัง ที่จอด บันได ระเบียง คอร์ต ช่องโล่ง และ adjacency ก่อนเปิดใช้ตัวสร้างเฉพาะ SC · ห้ามตีความการเลือกภาพเป็นการยืนยันสร้างบ้าน · ยังไม่ปิด C032 หรือ #130 · เหลือ PILOT รวม mirror และ roundtrip ต้องทดสอบส่วนที่ถูกแก้อีกครั้งหลังสร้างผัง เก็บ diff เดิมสองไฟล์ไว้แยกต่างหาก

## RF02 #128 · CLOSED · CircleCI ผ่านครบ · 2026-12-14 21:31 ICT

ตรวจ [โค้ด 0e8a526b887b59fc67a5dfbb58b554e6a5b652bd](https://github.com/Pruek-Sang/scaffold/commit/0e8a526b887b59fc67a5dfbb58b554e6a5b652bd) จากสถานะ GitHub แยกตาม workflow และงาน ผลล่าสุดสำเร็จครบ [main 10/10](https://app.circleci.com/workflow/c24c2484-ce6e-400b-8d1a-e2158908ccc7) รวม L1, L3, L2 และ [verdict](https://app.circleci.com/workflow/c24c2484-ce6e-400b-8d1a-e2158908ccc7/job/2f81678e-f89b-421b-a950-3503c432f7af) กับ [codex/phase28-engineer-ready-cad 5/5](https://app.circleci.com/workflow/8098acdb-0b45-4234-8583-ca3345a50054) ตัวเลขนี้นับสถานะงาน ไม่ใช้ยืนยันการเปลี่ยนรุ่น Production ไม่มีการสั่งรันซ้ำหรือเปิด Google Cloud Build คอมมิตบันทึกผลเป็นเอกสาร [skip ci]

ต่อ [#129 RF03.01](https://github.com/Pruek-Sang/scaffold/issues/129) · C024 สัญญา SC ถึง Spec · เสร็จ 5/12 Tickets และ 23/61 ใบงานย่อย เหลือ 7 Tickets และ 38 ใบงานย่อย อ่าน src/docs/outputs/SCAFFOLD_RF02_01_04_20261214.md และแผนหลัก คงข้อผิดเดิม 11 เคสที่ #130 / #131 / #133 งานซอฟต์แวร์ 40/40 และหลักฐานก่อสร้าง 13/40 อยู่คนละทะเบียน

## RF02 #128 · 2026-12-14 21:19 ICT · รอ CircleCI

SHA 0e8a526b ทั้งสองสาขา ไม่เปลี่ยนโค้ดระหว่างติดตาม L3 Browser ยังเป็น pending ตั้งแต่ 21:03:05 ICT ตามรายการสถานะของ GitHub ตรวจแล้วไม่มีการเปลี่ยนไฟล์ CI/CD, backend หรือภาพต้นทางเทียบ 87196db0 ติดตาม workflow เดิมเท่านั้น

## RF02 #128 · CircleCI · 2026-12-14 21:05 ICT

GitHub CLOSED 4/4 ทั้งสองสาขาตรง 0e8a526b887b59fc67a5dfbb58b554e6a5b652bd ตรวจรายงานแยก workflow แล้ว งานก่อน CD ทั้ง 5 ขั้นผ่านทั้ง [main](https://app.circleci.com/workflow/c24c2484-ce6e-400b-8d1a-e2158908ccc7) และ [codex/phase28-engineer-ready-cad](https://app.circleci.com/workflow/8098acdb-0b45-4234-8583-ca3345a50054) ที่ main ขั้น CD และ L1 รายงาน success ขณะนี้รอ L3 ต่อด้วย L2 และผลรวม ห้ามส่งซ้ำ ไม่มีการเปิด Google Cloud Build และไม่มีการยืนยันเปลี่ยนรุ่น Production จากสถานะงานเพียงอย่างเดียว

## #128 CLOSED · RF02.01 ตรวจการย้อนกลับ · 2026-12-14 20:51 ICT

แก้การย้อนกลับผ่านเมนูให้คง URL เดิมพร้อมคำค้น ธีม และ hash ทดสอบกรณีเดิมตกก่อนแก้ แล้ว Chromium 15/15, Vitest 108/108 และ build + ASSET ผ่าน ดู src/docs/outputs/SCAFFOLD_RF02_01_04_20261214.md สถานะ CircleCI เดิม 5e701455 เข้าเงื่อนไขเอกสารล้วน ให้ตรวจ SHA คอมมิตแก้การย้อนกลับแทน ไม่ trigger ซ้ำ ถัดไป #129 RF03.01 · 5/12 Tickets · 23/61

## RF02 · #128 · DONE 4/4 · 2026-12-14 20:45 ICT

ปิด C020–C023 บน main รวม 5/12 Tickets และ 23/61 ใบงานย่อย เหลือ 7 Tickets และ 38 ใบงานย่อย ถัดไป #129 RF03.01 (C024) ตกลงสัญญาข้อมูล SC ถึง Spec และตรวจรหัสกับรุ่นที่เซิร์ฟเวอร์ก่อนใช้ ห้ามส่งรหัสให้ LLM คง payload เดิมเมื่อข้าม

ตรวจที่ src/docs/outputs/SCAFFOLD_RF02_01_04_20261214.md และ /houses บน Canvas เดิม เลือกได้ 12 ภาพ จัดเก็บเฉพาะภาพแนวคิดในแท็บตามบัญชีกับโปรเจกต์ คง /catalog, Brief และ Night CAD เดิม ผลในเครื่อง CAT + LOCK 256/256, UI + BRIEF 108/108, Chromium 14/14, VISUAL 6/6 และ Gallery ต่อ API ในเครื่อง 6 มุมมอง ตรวจ CircleCI ตาม SHA ที่ส่งจริง ห้ามสั่งรันซ้ำหรือเปิด Google Cloud Build ฐานทดสอบ 55826 ปิดแล้ว

คงปัญหาเดิม 11 เคสที่ #130 / #131 / #133 งานซอฟต์แวร์และตัวอย่าง 40/40 เสร็จแล้ว ทะเบียนก่อสร้าง 13/40 ยังแยกต่างหาก ห้ามใช้แบบตัวอย่างยื่นอนุญาตหรือก่อสร้าง

## RF02 #128 · 2026-12-14 20:39 ICT · ตรวจรอบสุดท้าย

RF02.04 ทำแล้วใน diff เดิมบน main รอปิดพร้อมหลักฐาน ภาพในร่างเก็บเฉพาะแท็บ แยกบัญชีและโปรเจกต์ ตรวจ CAT + IA + NLP + TURN ผ่าน 256/256, UI + BRIEF 108/108, Chromium 14/14, build เทียบภาพ 12 แบบและ negative 5 เคสผ่าน Ruff และ MyPy ผ่าน รอบ VISUAL แรก login 3 ผ่าน journey 3 หยุดตอน refresh เพราะตั้ง SameSite=None โดยไม่มี Secure ใน local HTTP ตัวทดสอบ ปรับเฉพาะตัวทดสอบเป็น Lax และตรวจซ้ำบน 127.0.0.1:3299 ก่อนปิด ต้องคืนหลักฐานหน้าจอเดิมให้ตรงครบ 28 ไฟล์ ปิด API และ PostgreSQL ทดสอบ 55826 แล้วตรวจสถานะ Git และ CircleCI บน SHA จริง ยังไม่ push ไม่แก้ CI/CD

## RF02 #128 · 2026-12-14 20:25 ICT · IN PROGRESS

เริ่มจาก 87196db0 บน main · RF02.01 b980adb2 ทางเข้ากับสิทธิ์ · RF02.02 95747da6 คลังเดิม 12 แบบ · RF02.03 cee23feb ธีมเฉพาะ Gallery ผล Chromium เฉพาะจุดผ่านหลังแก้การคืนโฟกัสเมื่อกด Escape รวมจอ 1440 / 768 / 390 และทั้งสองธีม ต่อ RF02.04 แยกร่างบัญชีและโปรเจกต์ แล้วตรวจ LOCK, CAT, ASSET, UI, BRIEF, SMOKE และ VISUAL ก่อนส่งทั้งสองสาขา PostgreSQL ทดสอบ 55826 เปิดชั่วคราว ต้องปิดเมื่อเสร็จ CircleCI b2bfb037 ยังรอ L3 เมื่อ 20:24 ไม่ส่งงานซ้ำ ไม่เปิด Google Cloud Build คงงานซอฟต์แวร์ 40/40 และหลักฐานก่อสร้าง 13/40 คนละทะเบียน

## Handoff · Canvas Detail · 40/40 DONE · ถัดไป #128 RF02.01 · 2026-12-14 20:06 ICT

> **CI สำหรับผู้รับช่วง · ใช้ [CircleCI ของ Pruek-Sang/scaffold](https://app.circleci.com/pipelines/github/Pruek-Sang/scaffold) เป็นหลัก** ทดสอบส่วนที่แก้ในเครื่องก่อน push แล้วตรวจผลตาม SHA หากมี workflow ของ SHA เดิมกำลังทำงานอยู่ ให้ติดตามผลก่อนสั่งซ้ำ
>
> พัก Google Cloud Build เพื่อควบคุมค่าใช้จ่ายจนกว่าจะมีคำสั่งเปิดอีกครั้ง ห้ามเปิด trigger หรือตารางเวลาเดิม ห้ามส่ง Google Build เองหรือใช้เป็นระบบสำรองเมื่อ CircleCI ล้มเหลว ให้ตรวจ log และแก้ในเครื่องก่อน คงบริการ Cloud Run และฐานข้อมูลที่ใช้งานอยู่
>
> สถานะที่ตรวจ 14 ธ.ค. 2026 เวลา 20:04 ICT ปิด trigger 5/5 รายการ งานประเมิน RAG ตามเวลาอยู่ที่ PAUSED ไม่มี Build รันหรือรอคิว ตรวจ [workflow ของ b2bfb037](https://app.circleci.com/workflow/c38b436f-4a79-4497-9ba0-7b7ffe1046ef) ก่อนเริ่มงาน ผล Google Cloud Build 16/16 ด้านล่างเป็นประวัติของ 7e3824a8 เท่านั้น

- ซอฟต์แวร์และแบบตัวอย่างปิดครบ 40/40 ค้าง 0 ข้อ (13 เดิม + 27 ที่ปิดแล้ว) งาน Relay 15/15 และงานภาพ 7/7 ปิดแล้ว ห้ามเปิด 27 ข้อซ้ำ ยอด 13/40 ใช้ติดตามหลักฐานอนุมัติก่อสร้างเท่านั้น แบบตัวอย่างใช้ทบทวนและแก้ไข
- ใช้ D:/Linux_Work/SCAFFOLD_canvas_detail บน main เดิม ตรวจ git status และอ่าน AGENTS.md กับ src/docs/outputs/ACTIVE_RELAY_BOARD.md และ .json ก่อนทำงาน ห้ามสร้างโครงการ สาขา หรือ worktree ซ้ำ
- Refactor ปิด #124–127 รวม 4/12 tickets และ RF00–RF01 รวม 19/61 ใบงานย่อย เหลือ 8 tickets และ 42 ใบงานย่อย #127 จบ 8/8 ที่ 7e3824a8 ห้ามทำซ้ำ
- ที่ 7e3824a8 ผล Cloud Build ebba7ab7-95e4-4845-9117-65026bde60d1 ผ่าน 16/16 และ live 65/65 รวม L3 visual 6/6 เมื่อ 14 ธ.ค. 2026 เวลา 19:43 ICT ผลนี้แทนสถานะรอผลของรุ่นดังกล่าว
- ผลในเครื่องจาก RF01 ผ่าน pytest 983/994, CAD 586/586, Vitest 179/179, smoke 6/6 ข้อผิดเดิม 11 เคสอยู่ใน #130/#131/#133 ตาม SCAFFOLD_RF01_05_08_20261214.md เก็บ W4 เดิม PostgreSQL 55826 ปิดแล้ว
- หลัง RF01 มีการปรับ CI/CD ที่ 616f4670 และ 70edd105 ชุด CI/CD แบบออฟไลน์ผ่าน 30/30 ที่ 70edd105 ต่อมามี 80cda17b แก้ไวยากรณ์ CircleCI ตรวจ HEAD ก่อนเริ่มเสมอ แยกผล Cloud ตาม SHA
- เริ่ม #128 RF02.01 ตาม SCAFFOLD_RF00_RF08_EXECUTION_REVIEW_20261214.md เพิ่มทางเลือก /houses ใน AppRoutes.tsx และ ProjectPickerPage.tsx ใช้ WorkspaceShell.tsx กับ public/archetypes/v1/manifest.json ที่มี 12 ภาพ ข้ามไป Brief ได้ คง /catalog และ Night CAD การเปิดดูหรือย้อนกลับต้องไม่สร้าง Project ทดสอบ UI + SMOKE + GALLERY ในเครื่องก่อน push
- อัปเดต CHECKPOINT.md และ .planning/STATE.md ทุกประมาณ 15 นาทีระหว่างพัฒนา แยก diff ประวัติเดิมของ PHASE28I_ISSUE_REGISTER และ PHASE28I_T2_HANDOFF ออกจากงานใหม่

### ประวัติรอบก่อนหน้า · ใช้สถานะด้านบนเป็นหลัก

## RF01 #127 · DONE 8/8 · next #128 RF02.01 · 2026-12-14 18:56 ICT

037d05e, cbd57fa, 94788bf, 07d41c4, 309ef86, 4a2b1e5, 7637812, d32276c · 30 files changed, 4092 insertions(+), 3099 deletions(-). pytest 983/994 · ROUND 54/65 · RF00 failures still present 11 · new failures 0 · Vitest 179/179 · smoke 6/6. Ruff/MyPy 11 files, ESLint, Prettier, tsc, build and 21 routes passed. ProjectSpec version 3, one Run on retry. 21 native DXF, 9 PDF/A-2b, 3 Excel workbooks with 68 formulas. W4 is unchanged. Construction 13/40. Local PostgreSQL 55826 stopped. Cloud FAILURE 15/16 for e1f6ba3 only. Full receipt src/docs/outputs/SCAFFOLD_RF01_05_08_20261214.md. Continue in the same main worktree, preserve both PHASE28I history edits.

## RF01 #127 · d32276c · scoped verification · 2026-12-14 18:49 ICT

Verified L3 single POST. Cloud baseline e1f6ba3 failed at 15/16. CAD node IDs split at 478, 576 and 581 for concurrent execution. Use cad-prefix.json and CADREST, ZIPFIRST, ZIPLAST only for the final CAD count. CAD+SHEET+EXPORT 579/586 executed (579 pass) · ROUND 65/65 executed (54 pass). 11 failed, 0 outside RF00 list. Continue existing runners under scratch/rf01-05-08-1214. Keep 127.0.0.1:55826/scaffold_ci isolated until completion. #127 awaits final receipt, branch sync and push. Leave both PHASE28I history edits untouched. Construction 13/40.

## RF01 #127 · d32276c · scoped verification · 2026-12-14 18:35 ICT

Verified L3 single POST. Cloud baseline e1f6ba3 failed at 15/16. CAD node IDs split at 478, 576 and 581 for concurrent execution. Use cad-prefix.json and CADREST, ZIPFIRST, ZIPLAST only for the final CAD count. CAD+SHEET+EXPORT 484/586 executed (484 pass) · ROUND 65/65 executed (54 pass). 11 failed, 0 outside RF00 list. Continue existing runners under scratch/rf01-05-08-1214. Keep 127.0.0.1:55826/scaffold_ci isolated until completion. #127 awaits final receipt, branch sync and push. Leave both PHASE28I history edits untouched. Construction 13/40.

## RF01 #127 · d32276c · scoped verification · 2026-12-14 18:31 ICT

RF01 and L3 on main, prior build e1f6ba3 15/16 due to tablet 180 s vs 183.743 s. New single POST local check 184058 ms HTTP 201, no retry. CAD+SHEET+EXPORT 476/586 executed (476 pass) · ROUND 65/65 executed (54 pass). 11 failed, 0 outside RF00 list. Continue existing runners under scratch/rf01-05-08-1214. Keep 127.0.0.1:55826/scaffold_ci isolated until completion. #127 awaits final receipt, branch sync and push. Leave both PHASE28I history edits untouched. Construction 13/40.

## RF01 #127 · d32276c · scoped verification · 2026-12-14 18:17 ICT

RF01 and L3 on main, prior build e1f6ba3 15/16 due to tablet 180 s vs 183.743 s. New single POST local check 184058 ms HTTP 201, no retry. CAD+SHEET+EXPORT 476/586 executed (476 pass) · ROUND 61/65 executed (51 pass). 10 failed, 0 outside RF00 list. Continue existing runners under scratch/rf01-05-08-1214. Keep 127.0.0.1:55826/scaffold_ci isolated until completion. #127 awaits final receipt, branch sync and push. Leave both PHASE28I history edits untouched. Construction 13/40.

## RF01 #127 · d32276c · scoped verification · 2026-12-14 18:03 ICT

RF01 and L3 on main, prior build e1f6ba3 15/16 due to tablet 180 s vs 183.743 s. New single POST local check 184058 ms HTTP 201, no retry. CAD+SHEET+EXPORT 457/586 executed (457 pass) · ROUND 48/65 executed (39 pass). 9 failed, 0 outside RF00 list. Continue existing runners under scratch/rf01-05-08-1214. Keep 127.0.0.1:55826/scaffold_ci isolated until completion. #127 awaits final receipt, branch sync and push. Leave both PHASE28I history edits untouched. Construction 13/40.

## RF01 #127 · 7637812 · scoped verification · 2026-12-14 17:52 ICT

RF01.05–08 implemented. 4a2b1e5 isolates users/turns and makes run retries idempotent. 7637812 waits for the preview PDF before checking the log. AUTH/IA/NLP/TURN/LOCK 309/309, CLAIM 2/2, PIN7 31/31, VERSION3 1/1 (same run replayed, version 3 verified through downloaded ZIP), Vitest 179/179, smoke 6/6, 21 direct/refresh/back paths including root redirects. Ruff + MyPy 11 files, lint/format/type/build passed. 16 DXFs with zero AutoCAD audit errors, veraPDF 9/9, Excel recalculated 68 formulas in 3 read-only workbooks. CAD+SHEET+EXPORT 428/586 executed (428 pass) · ROUND 30/65 executed (25 pass). 5 failed, 0 outside RF00 list. Continue existing runners under scratch/rf01-05-08-1214. Keep 127.0.0.1:55826/scaffold_ci isolated until completion. #127 awaits final receipt, branch sync and push. Leave both PHASE28I history edits untouched. Construction 13/40.

## RF01 #127 · C018 committed · C019 in verification · 2026-12-14 17:41 ICT

07d41c4 binds ProjectSpec.version to new run, estimate and export with no rewrite of W4. 309ef86 clears the 13 pre-existing MyPy findings in scope. PIN7 31/31 and Ruff/MyPy clean. Two new v2 real DB runs (one-floor-basic, one-floor-wet-core) match spec/snapshot/Canvas/generator/manifest. 60 ZIP entries passed CRC, ezdxf 10/10 without errors, veraPDF 6/6 2b. Excel 16 read-only full recalculation finished for 2 workbooks without formula errors. RF01.08 not yet committed. Two concurrent Brief writes returned 201/201 before the single-child claim; CLAIM now 2/2 incl. run retry and permission. UI e8b 176/176. Continue existing ROUND, CAD+SHEET+EXPORT, AUTH+IA+NLP+TURN+LOCK runners from scratch/rf01-05-08-1214. Two-floor-three-phase failed in baseline and current ROUND. Check native CAD, Cloud, final diffs and exact failures before closure. Keep PostgreSQL 55826 local only until runners finish; stop after. No release approval.

## RF01 #127 · C016 + C017 on main · C018 verification · 2026-12-14 17:29 ICT

RF01.05 037d05e + cbd57fa (two protected redirects reproduced, then fixed), AUTH 41/41, UI + routes 50/50, smoke 6/6, lint / Prettier / tsc / build 0. RF01.06 94788bf, UI + BRIEF + DOC + routes 171/171, IA + NLP + TURN + LOCK 268/268, lint / Prettier / tsc 0. RF01.07 source and tests on disk, not signed off. RF01.08 pending. W4 PIN unchanged: T2 + H13 64 hashes, H13 3 vs 1 and 17 sheet failures. See scratch/rf01-05-08-1214 for progress. Dedicated 127.0.0.1:55826/scaffold_ci only. No duplicate runner, branch, worktree or project. Keep PHASE28I_ISSUE_REGISTER_20261212.md and PHASE28I_T2_HANDOFF_20261213.md out of commits. Not pushed yet. Construction 13/40.

## RF01 #127 · 4/8 · next RF01.05 · 2026-12-14 17:11 ICT

[x] RF01.01–04 · MVC, ST03, EL02, Brief and House Catalog V1 (12 JPEGs) on main. See src/docs/outputs/SCAFFOLD_RF01_01_04_20261214.md. [ ] RF01.05–08 still open. Keep legacy URLs, rights, formulas and history. H13 QA02 remains 3 vs 1. Construction 13/40. No deployment.


## RF00 #126 · DONE · 2026-12-14 17:09 ICT

RF00 #126 [x] DONE · verified baseline on 1a9f53b · pytest 1491/1504, Vitest 119/119, smoke 6/6, 22/22 negative controls. CAD 17/22 FAIL, H13 3 vs 1, construction 13/40. Cloud 98544c22 FAIL (L3 visual-tablet). See src/docs/outputs/SCAFFOLD_RF00_BASELINE_RECEIPT_20261214.md. Next #127 RF01.01–04 in 5 commits (15 / ST03 / EL02 / 3 / 16). Local PostgreSQL 55826 stopped. No deployment.


## RF00 #126 · 2026-12-14 16:58 ICT · ทวน CAD, ZIP และผลหลังปรับตัวอ่าน

- ผลบนดิสก์ {'ROUND': {'failed': 16, 'passed': 49}, 'TAIL': "Counter({'.': 9})", 'CADOTHER': {'passed': 36}, 'FIXALL': "Counter({'.': 44})", 'REPRO': {'passed': 1}, 'FIXROUND': {'failed': 3, 'passed': 11}, 'FIXPUMP2': {'passed': 2}} · ROUND 65 เคสแรก 49 ผ่าน 16 ตก หลังส่งต่อเวอร์ชันจริงให้ตัวทดสอบหลังคาและทวน A4 จริงผ่านเพิ่ม 4 เคส มี REPRO อีก 6 เคสห้ามนับซ้ำ
- คำสั่งตรวจ MyPy ภายใต้ src/backend พร้อม explicit-package-bases และ follow-imports=silent เทียบกับ shadow-file ของ HEAD 270 เดิม / 270 ล่าสุด ไม่เพิ่มข้อผิดพลาดใหม่ ตรวจ Ruff ทั้ง 7 ไฟล์ผ่าน
- ทวน schema จาก process ใหม่ แบ่ง TAIL 88 เป็น CADOTHER 38 เคส, คู่ทดสอบ FEM ตำแหน่ง 9–10 จาก TAIL และ FIXALL อีก 48 เคส ยืนยัน collection ว่าครบทุก ID ไม่มีการแทนผลด้วยการทดสอบอื่น รอบวิเคราะห์เสริม SHAREB/SHAREC ไม่ได้ผลครบและไม่ใช้ตัดสิน โปรดดู diagnostic-attempts.json
- บันทึก aggregate_split.py, make_report.py, board_update.py, commit_groups.py, proof127.py และ push_both.py ใน scratch/rf00-126 ต้องทวนผลล่าสุดและหยุด 55826 ก่อนปิดจริง ทวนทั้ง main และ branch เดิมบน GitHub ก่อน push อะตอมิก ไม่เปลี่ยน Production ระหว่าง RF00

## RF00 #126 · 2026-12-14 16:44 ICT · ตรวจซ้ำผลจริงก่อนปิดและ push

- ผลล่าสุด {'ROUND': {'passed': 45, 'failed': 15}, 'TAIL': "Counter({'.': 8})", 'SHAREB': 'Counter()', 'FIXALL': "Counter({'.': 39})", 'FIXR': {'failed': 13}, 'FIXROUND': {'failed': 3, 'passed': 11}, 'FIXPUMP2': 'Counter()'} · TAIL 88 node ที่เคยติด schema ก่อนเปิด process ใหม่ยังคำนวณ FEM แบบ level 2 ให้รวมผลสุดท้ายตาม node เท่านั้น SHAREB และ FIXALL ตรวจซ้ำเป็นชุดแยก SHAREC มีเพียง partial ห้ามนับซ้ำ
- ทวน 13 เคสที่ตก FIXR พบสัญญาทดสอบเก่า 3 เรื่อง ปรับการตรวจผนังตามเส้นรอบรูปกับแนวปล่องบันได แก้ helper ให้ส่ง civil_method_version จาก snapshot จริง และอ่าน PUMP-CALC A4 Portrait ตามขนาด/subject/REF/เซลล์ตัวเลข พบ C-16 ไม่มีช่วงผนังว่าง ยืนยันปัญหาแล้ว ห้ามลบ assertion
- ให้รวมผล FIXROUND, FIXPUMP2 พร้อม tests/integration/test_phase28h_design_run_roundtrip.py และ tests/helpers/report_roof_host.py ใน #126 และตรวจ delta7 ก่อน commit รายงานตัวเลขจริงทั้งหมด
- ทวนชุด #127 ผ่าน 451/451, ESLint frontend 0, build exit 0, ทดสอบ 5 กลุ่มการ commit ด้วย preview แล้วยังไม่มีการ stage หรือ push · การรวม MVC+คลังขึ้น main หลังปิด #126 ได้รับอนุญาตแล้ว ใช้ commit_groups.py และ proof127.py เมื่อตรวจครบ
- คง 55826 เดิมจนทดสอบเสร็จ หยุดแบบ fast ก่อนปิด ห้ามแก้ historical W4 ห้ามแตะฐาน Production

## RF00 #126 · 2026-12-14 16:30 ICT · ตรวจซ้ำงานระบบและเตรียมรวม #127

- ผ่าน WCS east 270°, RCP ห้อง, wet room 180° และ replay frontage 20/20 รวมกรณีท่อขาด ใช้ตัวแปลง MEP จริงกับ fixture ประวัติในหน่วยความจำ
- ชุด RF01.01–04 ตรวจซ้ำ CORE/CONTRACT/STRUCT/WATER/CAT/LOCK 451/451, ASSET 12/12 และ 5/5 negative, Ruff ผ่าน, MyPy 217 ก่อนและหลังในกราฟของห้าไฟล์ 0 เพิ่มใหม่
- พบ cloud gateway POST design-runs 146.034 และ 159.192 วินาที HTTP 201 บน 98544c22 ระหว่างงาน L3 ปรับ Playwright เฉพาะจุดเป็น 180 วินาที รายงานเมื่อเกิน 120 ไม่ส่งซ้ำ คง 360 วินาทีต่อ journey และดัก canvas GET ก่อน goto ผ่าน TypeScript และ collection ยังไม่รัน live ซ้ำ
- ต้นฉบับ SHA-256 38 ไฟล์ยังครบ ห้องทดสอบ PostgreSQL 55826 เดิมรอปิดหลังจบชุดทวนผล {'ROUND': {'passed': 36, 'failed': 14}, 'TAIL': "Counter({'.': 8})", 'SHAREB': 'Counter()', 'SHAREC': {'passed': 32}}
- ใช้ scratch/rf00-126/aggregate.py, make_report.py และ board_update.py หลังตรวจผลจริง ชุดที่ทับกันนับเฉพาะผลสุดท้ายต่อ pytest node รักษา diff เอกสาร 23/0 และ 46/1 ห้าม stage ปน RF01

## RF00 #126 · 2026-12-14 16:16 ICT · ติดตามผล CAD และ ROUND

- บันทึก C001–C011 ที่ scratch/rf00-126/rf00_baseline_receipt.json ทวน 22/22 คู่ผิดแล้ว ขอบเขตเก็บฐานเท่านั้น ผลเดิมที่ยังไม่ผ่านต้องมีเจ้าของ
- RF01.01–04 ได้รับอนุญาตให้นำขึ้น main ต่อหลังปิด #126 ตามกลุ่ม 15, 1, 1, 3, 16 ไฟล์ ทวน hash ทุกไฟล์กับ C001 ก่อนเพิ่มเข้า index ส่วน #127 ยังมี .05–08
- CAT 7/7, WATER 28/28, npm run build exit 0, ตรวจ manifest และ 12 JPEG ที่ build แล้ว จับ missing, stale, SHA, corrupt, optional ทั้งห้ากรณี (asset-validation.json)
- WCS ค่าเดิม 90° ขัดกับแนวเข้า −Y หมุนตามเข็ม 270° จึงหันตะวันออก เก็บผล BEARING และทวน historical frontage ผ่านตัวแปลง MEP จริง ข้อมูลเดิมไม่มี riser_zones สองชั้น ไม่มีการเปลี่ยนไฟล์หลักฐานหรือข้อมูลบนนอกเครื่อง
- Cloud 98544c22 ของ 1a9f53b สิ้นสุด FAIL 15/16, L3 visual timeout, Policy 2A คง traffic รุ่นใหม่ 100% สามบริการ ห้ามถือเป็นผลรันล่าสุดของ SHA ใหม่
- ผลระหว่างรัน {'FIXREPLAY': "(20, {'passed': 10})", 'ROUND': "(65, {'passed': 5, 'failed': 4})", 'AUTH': "(1391, {'failed': 131, 'passed': 1129})"} รวมผลซ้ำด้วย node ID หลังงานเสร็จเท่านั้น ชุดหลัก 1,391 รายการมี 805 รายการแรกที่ทวนหลัง migration แล้ว ห้ามบวกจำนวนรอบซ้ำ
- คง PostgreSQL 55826 เฉพาะการทดสอบนี้ หยุดแบบ fast หลังจบ ห้ามสร้างคลัสเตอร์ใหม่ ตรวจ fingerprint ทั้ง 38 ไฟล์ก่อน commit แยกประวัติหัวเอกสารเดิม

## RF00 #126 · 2026-12-14 16:03 ICT · ทวนผลรอบสุดท้าย

- เก็บผล C001–C011 ใน scratch/rf00-126/rf00_baseline_receipt.json แล้ว รุ่นอ้างอิง 1a9f53b ทั้งสอง branch เอกสารส่งมอบฉบับติดตาม Git รอรวมผลตาม pytest node ID
- ไฟล์ค้าง RF01 36 ไฟล์ แยก 15 + 2 + 3 + 16 ต้นฉบับ 2 เอกสารให้คง diff ต่างหาก ไม่มีการแก้ runtime
- ผลที่ตรึงได้ 20/20 AST, 14/14 parity, 22/22 negative controls, 119/119 Vitest, 6/6 browser smoke, 41/41 AUTH, 36/36 สองไฟล์ที่แก้ Ruff และ MyPy ผ่าน ชุด CAD และ ROUND ให้ตรวจ results-*.json ห้ามบวกผลซ้ำ
- ช่องว่างเดิม H13 version, CAD 17/22, Brief IN01–08, บัญชี DB export คนละชุดกับ W4, เวลาและ listener เมื่อปิด Viewer รวมถึง Cloud L3 ต้องส่งต่อพร้อมขอบเขต ห้ามปิดเป็นผลก่อสร้าง

## RF00 #126 · 2026-12-14 15:49 ICT · IN PROGRESS

- ฐาน main 1a9f53b · ห้ามทับงาน RF01 · เก็บบัญชีที่ scratch/rf00-126/C001.json แล้ว 7 modified + 31 untracked ในขอบเขต ทดสอบ C002/C003 และเปรียบเทียบ C008, C009 ในโฟลเดอร์เดียวกัน
- W4 64/64 + 17/17 SHA, CalcResult 18/18 และ snapshot 2/2 ตรงฐานประวัติที่เปิดอ่านอย่างเดียว พบ H13 DB/Canvas 3 กับ CAD 1 และ CAD FAIL 17/22 ตามเดิม การอ่านชุดส่งออกจาก DB กับชุด W4 ต้องแยกรุ่น
- Cloud 98544c22-05a3-463d-8190-7c2944ae4b27 FAIL 15/16, L3 visual timeout, 64/65 และทั้งสามบริการรับ traffic 100% ตาม Policy 2A
- คลัสเตอร์ทดสอบเดิม 55826, scaffold_ci, Alembic 032 แล้ว ต้องทวนผลหลังตั้ง schema ก่อนปิดงาน Vitest 119/119 และ Chromium smoke 6/6 เก็บผลแล้ว ห้ามนับการรันครั้งแรกก่อนตั้งฐานรวมกับผลยืนยัน

## 2026-12-14 15:00 ICT · เปิด GitHub Tickets RF00–RF08 (`#124`–`#135`) & ปิด RED 2 ข้อ (`#124`, `#125`)

[แผนลงมือ RF00–RF08 ฉบับเต็ม (61 ใบงานย่อย)](../../../src/docs/outputs/SCAFFOLD_RF00_RF08_EXECUTION_REVIEW_20261214.md) · [บอร์ด SSOT](../../../src/docs/outputs/ACTIVE_RELAY_BOARD.md) · [GitHub Issues (`label:refactor-rf`)](https://github.com/Pruek-Sang/scaffold/issues?q=is%3Aissue+label%3Arefactor-rf)

- [x] **RF-RED-01 (`#124` · CLOSED):** แก้บั๊ก Cloud Build `f2df1963` (`31/32 missing=['A-00']`) ใน `src/backend/app/services/exports.py` ไม่ให้อ่าน expired ORM attributes หลัง `await db.rollback()` ทั้งรอบ `A-00` และ `return` + เพิ่ม expired-ORM regression unit test (`4 passed`, Ruff 0, MyPy 0)
- [x] **RF-RED-02 (`#125` · CLOSED):** เปิด GitHub Labels (`priority:P0`/`P1`/`P2`, `refactor-rf`) + เปิดครบ 12 GitHub Tickets (`#124`–`#135`) และเชื่อมแผน 225 KB เข้า SSOT ครบ 4 ไฟล์ (`AGENTS.md`, `ACTIVE_RELAY_BOARD.json`, `ACTIVE_RELAY_BOARD.md`, `SCAFFOLD_HOUSE_3D_V1_REPORT.md`) + มาตรฐาน Handoff ใน Repo (Obsidian เป็นทางเลือก)
- [ ] **คิวถัดไปที่เปิดค้างไว้บน GitHub (`OPEN` เรียง Priority/Sequence):** `#126` (`[P0][Seq 01] RF00`) → `#127` (`[P0][Seq 02] RF01`) → `#128` (`[P1][Seq 03] RF02`) → `#129` (`[P0][Seq 04] RF03`) → `#130` (`[P0][Seq 05] RF04`) → `#131` (`[P0][Seq 06] RF05`) → `#132` (`[P1][Seq 07] RF06`) → `#133` (`[P0][Seq 08] RF07`) → `#134` (`[P1][Seq 09] RF08-A`) → `#135` (`[P2][Seq 10] RF08-B`)
- โค้ด MVC และชุดคลังบ้าน 12 ภาพ (runtime/assets) ยังคงอยู่ใน Working Tree ครบทุกไฟล์ไม่ถูกทับหรือ stage ปะปน เพื่อแยกจัดการใน `RF00` (`#126`) / `RF01` (`#127`)

## 2026-12-14 13:50 ICT · แผน Refactor ทั้งระบบ · PLAN_READY · ถัดไป RF00

[รายงานรวมที่ Root](../../../SCAFFOLD_HOUSE_3D_V1_REPORT.md#refactor) · [ลำดับงานและเกณฑ์ Regression](../../../SCAFFOLD_HOUSE_3D_V1_REPORT.md#delivery)

- [x] ทวนไฟล์แนบ Pasted text(1).txt กับโค้ดจริงและรวมแผน RF00–RF08 แล้ว ทะเบียน MVC 48 รายการเป็นส่วนหนึ่งของแผน
- [ ] RF00 เก็บผลเดิมเทียบก่อนย้ายโค้ด รวมโครงการเก่า URL สิทธิ์ สูตร ราคา และไฟล์ จากนั้นแยก shell → เลือกภาพ → การ์ดกับ Prompt ไทย → ผัง → งานระบบ → 3D → Studio → ตรวจขยาย 12 แบบ คงทางพิมพ์และ /catalog เดิม
- รอบนี้ปรับเอกสารเท่านั้น ยังไม่เปิด UI หรือเรนเดอร์ใหม่ สถานะ READY_FOR_2D_PILOT เฉพาะข้อมูลสำหรับ RF04

[แผนและ Handoff 2D → Three.js / Lapin](../../../src/docs/outputs/SCAFFOLD_HOUSE_3D_V1_PLAN_HANDOFF.md) · รับภาพ 12/12 · ดัชนี 1.0.1 ตรงกัน · เกินเต็มกรอบ 2 แบบ เกินเมื่อหักจอดเพิ่ม 5 แบบ อีก 5 แบบต้องวัดจากผัง

- [x] ตรวจภาพและแก้ดัชนี · pytest เฉพาะคลังบ้าน 7/7 · Ruff และ MyPy ผ่าน 2 ไฟล์ · รายการตรวจ MVC 48 ข้ออยู่ในแผน
- [ ] RF04 ทำผัง SC-1F-MUJI → SC-2F-HIP ใช้ 2D เดิมช่วยร่างภายใน เก็บที่มาของค่าประมาณ ยังไม่มีโมเดลใหม่หรือผลทดสอบ Cloud รอบนี้
- main ฐาน a7b931d · งาน MVC เดิมและคลังบ้านยังไม่ Commit/Push ห้ามดึงทับหรือ Stage รวม · ซอฟต์แวร์เดิม 40/40 · PRELIMINARY ใช้ดูและแก้ต่อ ห้ามยื่นขออนุญาตหรือก่อสร้าง

## 2026-12-14 13:20 ICT · หลักฐาน MVC ก่อนรับภาพ

งาน MVC อยู่ในเครื่องบน main ที่ฐาน a7b931d ยังไม่ Stage, Commit หรือ Push รวม 28 ไฟล์ (แก้ 12 ใหม่ 16) ต้องเก็บไฟล์ใหม่คู่กับไฟล์ที่แก้ ห้ามดึงงานทับ

แยก MVC ส่วนคำนวณ 9 สาขาและตัวเลือกหน้า Brief แล้ว · รับภาพแล้วตามบันทึกด้านบน [อ่านผลตรวจ 48 รายการและจุดแก้แยกตามสาขา](../../../src/docs/outputs/SCAFFOLD_ARCHETYPE_MVC_AUDIT_20261214.md)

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

## 2026-12-14 03:47 ICT · Checkpoint

- GitHub #120 ปิด 02.44 น. ที่ 8401e90 ทั้งสองสาขา · โปรแกรม 24/27 · ก่อสร้าง 13/40
- #121 กำลังทำที่ Canvas เดิม ติดตั้ง React Three Fiber กับ Three.js แล้ว ยังไม่ทดสอบหรือปิด · ต่อ #122 → #123
- เซสชันขาดช่วงหลัง 02.45 น. บันทึกย้อนหลังตามจริง รอบ 40 นาทีขาดหนึ่งครั้ง ระหว่างนั้น main มี f5dd7dd แก้ python3 ของ Cloud Build, 54e5e00 แก้ metadata และ e8e121d แก้ E2E จากงานอื่น ตรวจ e8e121d ยัง WORKING รอบ 03.46 น. ห้ามทับหรือรันซ้ำ

## 2026-12-14 02:43 ICT · W3-01 #120 · ผ่านในเครื่อง · Software-Ready 24/27 · ก่อสร้าง 13/40

- A-12/3–5 เพิ่มฐานราก สุขาภิบาล และไฟฟ้า 3 มุม แสดงเฉพาะ XYZ ที่มีหลักฐาน แยกท่อ XY 15/38 แนว ขาด Z 59/136 จุด และอุปกรณ์ขาดความสูง 5/15 ชิ้น กู้จุดตั้งต้น STACK-OUT-01 ของ T2Thai จากแหล่งเดิมที่ตรง hash และชั้น ไม่มีการเขียน DB · #05 ผ่าน #08 รอ Web
- pytest a2 60 ผ่าน 0 ข้าม · Ruff/MyPy 5 ไฟล์ · T2Thai + QA-HARD13 rev4 ตรวจภาพ 4+5 หน้า PNG ตรงซ้ำครบ · veraPDF 2b 2/2 · 1,341 รายการคงเดิม · หลักฐาน `scratch/p28-draft-rates-1213/issue120/`
- ฐาน `4f09ed2` · Cloud Build 4f09ed2 ยังตรวจ live-27 ตอน 02.43 น. · ตรวจผล push และ CI ของ commit นี้แยกกัน
- ถัดไป W3-02 (#121) → W3-03 (#122) → W4-01 (#123) · ใช้สอง Run เดิมเท่านั้น · อัปเดตทุก 40 นาที · ห้ามนับเป็นการลงนามก่อสร้าง

## 2026-12-14 02:29:46 ICT · เปลี่ยนบัญชี · ส่งต่อ #120
- ทำงานใน `D:/Linux_Work/SCAFFOLD_canvas_detail` สาขา `main` ตาม AGENTS.md เท่านั้น สาขา `codex/phase28-engineer-ready-cad` ใช้ซิงก์ ห้าม checkout ทับ สร้างสาขา worktree หรือโครงการซ้ำ
- [#119](https://github.com/Pruek-Sang/scaffold/issues/119) ปิดจริง completed เวลา 02.26 น. [7dea8b4](https://github.com/Pruek-Sang/scaffold/commit/7dea8b4d6bbc9f7272335233cbc7ee3eece40a8c) ส่งทั้งสองสาขาแล้ว 28 ไฟล์ ห้าม push ซ้ำ · โปรแกรม 23/27 รอ #05 #08 #37 ส่วน #36 ทำได้บางส่วน · ก่อสร้าง 13/40
- อ่าน `AGENTS.md` → `scratch/p14-audit-1212/resume1212/CHECKPOINT.md` → `.planning/STATE.md` → `src/docs/outputs/PHASE28I_ISSUE_REGISTER_20261212.md` → `ACTIVE_RELAY_BOARD.json` และ `.md` → หัวข้อเปลี่ยนบัญชีใน `src/docs/outputs/PHASE28I_T2_HANDOFF_20261213.md`
- ตรวจสถานะ Git และ CI ก่อนแก้ ล่าสุด 4f09ed2 ทั้งสองสาขา รอผล CI ของ BOQ · ต่อ [#120](https://github.com/Pruek-Sang/scaffold/issues/120) A-12 ยังอ่านโค้ดเท่านั้น เริ่มที่ `arch_3d_sheets_generator.py` บรรทัด 81 เทียบ `bim_model_generator.py` บรรทัด 23 คง Run เดิมและระดับที่ขาด · ถัดไป #121 → #122 → #123
- หลักฐาน #119 อยู่ที่ `scratch/p28-draft-rates-1213/issue119/final/` และ `../catalog-verified.json` ผล b4 / f4 / ui3 เฉพาะ 7dea8b4 ข้อมูลราคายังเป็น PRELIMINARY · ไม่มีการแก้ Neon ไม่มี Run ใหม่

## 2026-12-14 02:25:56 ICT · W2-01 #119 · PASS เฉพาะซอฟต์แวร์ในเครื่อง
- ฐาน main 92a48b2 · แก้ 21 ไฟล์ diff 6c0aed130234 · scratch/p28-draft-rates-1213/issue119/final/receipt.json · คง QA-HARD13 rev4 5fa587a6-8454-4c0c-ba60-e9751ab42889 ตรวจ SHA 32 ไฟล์ ไม่มี Run ใหม่
- Brief เลือกภูมิภาค ทรงหลังคา ตู้ไฟ โซลาร์ จุดชาร์จ และแอร์ได้ แก้การยกเลิกโซลาร์ให้ตรงวัสดุหลังคา คิวตรวจ 12 ค่าเฉพาะโครงการ รุ่นแบบ และรอบเดียวกัน คงล็อกเอกสารก่อสร้าง
- บัญชีวัสดุ → ราคาอ้างอิง 6 ภาค แยก 44 รหัสและปั๊มเดิมอีก 1 รหัสจากยอดอนุมัติ · อ่าน Neon 4,462 รหัส + 68 รหัส พบช่องยี่ห้อต่าง 61 รายการ ไม่เขียนฐานจริง · catalog-verified.json ตรวจ Excel 168 ช่อง ยังจับคู่ราคาไม่ได้ 26 แถว
- b4 pytest 177, Ruff, MyPy 359 ไฟล์ · f4 Vitest 216 กรณี, TypeScript, ESLint · ui3 Chromium จำลองสิทธิ์และฐานข้อมูล ตรวจ 270 ค่าและโหลดคำตอบซ้ำ · ทดสอบท้องถิ่นจบแล้ว
- ปิด #09/#10 ระดับโปรแกรม 23/27 · #36 บางส่วน · #05/08/37 เปิด · ก่อสร้าง 13/40 · ต่อ W3-01 #120 · ตรวจสถานะ push และ CI ตาม commit ที่มี Closes #119 แยกจากงาน CI 92a48b2 ซึ่งพบ 7 จุดในแบบทดสอบก่อนปล่อยระบบ

## 2026-12-14 02:19:18 ICT · W2-01 #119 · ตรวจในเครื่องผ่าน รอปิด Ticket
- main 92a48b2 · Brief เลือก 6 ภาค × 3 ตู้ ระบบไฟ โซลาร์ จุดชาร์จ แอร์ คิววิศวกรตามรุ่นแบบ คงล็อกก่อสร้าง · แยกบัญชีราคาอ้างอิง 44 รายการและปั๊มเสริม 1 รายการ ค้นรหัสหลัก 16 หลักได้ตรงตัว
- scratch/p28-draft-rates-1213/issue119/progress2/receipt.json · 21 ไฟล์ diff 533f84da08cc · b3 pytest 165 Ruff MyPy 359 ไฟล์ · f4 Vitest 216 TypeScript ESLint · ui2 Chromium ทวนยอด 270 ค่าและเปิด Brief ซ้ำ ใช้ API จำลองในเครื่อง ไม่มีการเขียน Neon
- คง QA-HARD13 rev4 5fa587a6-8454-4c0c-ba60-e9751ab42889 · รอตรวจยอดแผ่นงานเดิม เขียนทะเบียน #09/#10 และปิด Ticket ที่ผ่านใน GitHub เท่านั้น · ทดสอบในเครื่องสิ้นสุดแล้ว งาน CI แยกโดยอีกผู้ทำ ก่อสร้าง 13/40

## 2026-12-14 02:04:47 ICT · W2-01 #119 · กำลังตรวจในเครื่อง
- main 06bbf57 · 16 ไฟล์ Brief → Spec → Design Run → Engineer Review พร้อมทดสอบ 6 ภาค × 3 ตัวเลือกตู้ไฟ แก้การส่งตู้ DIN ตายตัว เพิ่มตัวเลือกโซลาร์และจุดชาร์จ เก็บค่าอ้างอิงแยกจากการอนุมัติ คงล็อกชุดผู้รับเหมา
- หลักฐาน scratch/p28-draft-rates-1213/issue119/progress1/receipt.json · diff e7919b588d54 · ไม่สร้างรอบใหม่ คง QA-HARD13 rev4 5fa587a6-8454-4c0c-ba60-e9751ab42889 · ไม่แก้ CI ที่อีกงานกำลังทำ
- b1 ผ่าน pytest 63 และ Ruff · MyPy ที่ root หาโมเดลไม่ครบ รายงาน Any บรรทัด 133 · f1 MyPy ของ CI จาก src/backend ผ่าน 359 ไฟล์ TypeScript และ ESLint ผ่าน Vitest พบกรณีเลือกทางเข้าที่ดินเกิน 5 วินาที ต้องตรวจซ้ำโดยไม่เพิ่มเวลา ตรวจสถานะ process จาก .exit ใน f1
- คงซอฟต์แวร์ 21/27 รอสรุป #09/#10 · ก่อสร้าง 13/40 · ไม่ push หรือ deploy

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

## 2026-12-13 21:40:00 ICT · Canvas Detail · main · ปิดชุดงานง่ายครบ 5 Tickets (`W1-06`, `W1-02B`, `W1-03` safe, `W1-04`, `W2-02` partial) — เหลือเฉพาะ Critical + Wave 2 UI + Wave 3

**FAIL — ยังไม่ผ่านส่งก่อสร้าง (ฐาน 13/40 คงเดิม)** · **PASS — ปิดงานง่ายระดับซอฟต์แวร์เพิ่มครบตามคำสั่งเจ้าของโครงการ (`W1-06`, `W1-02B`, `W1-04` DONE + `W1-03`, `W2-02` safe/local parts DONE; ปิด `NEW-43/45/46/47` ครบ 4/7)**

- **Commits ใหม่บน `main` (1 Ticket = 1 Atomic Commit):**
  - `f288143` (**`W1-06` DONE**): แก้ 2D PDF (`floor_plan_pdf_generator.py`, `sld_generator.py`, `pipe_layout_generator.py`, `elevation_generator.py` + `test_w1_06_pdf_layout_polish.py`) — `275 passed` (รวม veraPDF 25/25) + `verify_elevation_pdf_against_cad` `68/68` PASS (`0` failed) + ตรวจภาพ PNG จริงก่อน–หลังครบ 5 แผ่น (Ruff 0, MyPy 0)
  - `83a7c5b` (**`W1-02B` DONE**): ยืนยัน `EER = 10` เป็น `conservative_electrical_sizing` แยกจากเกณฑ์เลือก ≥ 11 ชัดเจน + ปรับหน่วย `ELEC-LED-12W` (`ดวง (ea)`) ตรงครบ 44/44 รหัสโดยไม่กระทบ `_REGIONAL_HASH` — `149 passed`, Ruff 0, MyPy 0
  - `622f4b8` (**`W1-03` PARTIAL_SW_DONE**): เพิ่ม `audit_stair_approach_column_clearance` (≥ 50 มม.) + `build_brief_wall_thickness_basis` (แจ้งผนังเดี่ยว 150 vs 200/100 มม.) + `ceiling_target_shortfall_m` (ฝ้าโรงรถขาด 0.40 ม.) ใน JSON/`OWNER-SUMMARY` — `104 passed`, Ruff 0, MyPy 0 *(การย้ายเสา T3/T4/T6 แยกเข้า Critical `W1-05`)*
  - **`W1-04` DONE:** Triage 9 แผ่น CAD ทั้ง `QA-HARD13` rev3 และ `T2Thai` (`0` DXF errors/fixes, ทั้ง 9 แผ่นเป็น honest `NEEDS_EVIDENCE` gates) + `58 passed`
  - **`W2-02` PARTIAL_LOCAL_BENCHMARK:** ยืนยัน Lapin Desktop `0.1.3015` + IFC product nodes `T2Thai=141`, `QA-HARD13=253` (`≤ 500` PASS) + compile+IFC `0.060s/0.113s` (`<< 5s` PASS); GPU FPS ใน GUI คงสถานะ `PENDING_MANUAL_GUI_FPS_OBSERVATION`
- **งานถัดไปสำหรับ Codex บัญชีถัดไป (ไม่ต้องรันเทสต์ซ้ำของ `W0-01`, `W1-01`, `W1-06`, `W1-02B`, `W1-04`):** เปิด GitHub Issues (`label:relay-board`) ครบ 8 ใบแล้ว (`#116`–`#123`) — ลุย **`W1-02A` (`#116`)** (CRITICAL: นำเข้า 44 ราคากลาง + ดิน 6 ภาค + LP-1 A/B/3P เข้า DB/Runtime) → **`W1-05` (`#117`)** (CRITICAL: `NEW-41/42`) → `W1-07` (`#118`) → `W2-01` (`#119`) → Wave 3 (`#120`–`#122`) → `W4-01` (`#123`) โดยใส่ `Closes #<เลข>` ท้าย Commit Message และทำครบ 5 ขั้นตอนปิดจบตาม `src/docs/outputs/ACTIVE_RELAY_BOARD.md`

## 2026-12-13 20:55:00 ICT · Canvas Detail · main · ปิด W1-01 โซลาร์ 140,700 บาท + Deep Audit 2D/Docs/3D + สร้างบอร์ดกลาง SSOT (นับ 1)

**FAIL — ยังไม่ผ่านส่งก่อสร้าง (13/40 คงเดิม + พบปัญหาภาพ 2D/3D ใหม่ 7 ข้อ `NEW-41`..`NEW-47`)** · **PASS — ปิดบั๊กราคาโซลาร์ผิดพิกัด 140,700 บาท (`W1-01`) และตั้งบอร์ดรับช่วงกลาง `ACTIVE_RELAY_BOARD.json`**

- ใช้เฉพาะ `D:/Linux_Work/SCAFFOLD_canvas_detail` บนสาขา **`main`** (ปรับ `codex/phase28-engineer-ready-cad` ให้ตรงกับ `main` และเตรียม Push นับ 1 ขึ้น `origin/main` ตามคำสั่งนายท่าน) · อ่านบอร์ดกลาง `src/docs/outputs/ACTIVE_RELAY_BOARD.json` และ `src/docs/outputs/ACTIVE_RELAY_BOARD.md` ก่อนเริ่มทุกครั้ง ห้ามรันเทสต์ซ้ำของ Ticket ที่ `DONE` แล้ว
- **`W1-01` (DONE — ข้อ 29/30/31/32):** แก้ `orchestrator.py` (ส่ง `required_rating` สำหรับ `ELEC-SOLAR-PV-MODULE` และ `ELEC-SOLAR-INVERTER-ON-GRID` พร้อมคำอธิบายไทยตามพิกัดจริง), `design_runs.py` (ปรับ `_rating_mismatch` ให้ float-safe และ fail-closed เมื่อข้อมูลว่าง/bool), `thai_boq_forms.py` (ลบ 550W/5kW hardcode และแสดงพิกัดจริงทั้งกรณี priced/unpriced), และเพิ่มเทสต์ใน `test_phase28h_solar_boq_contract.py`
- **ผลตรวจ `W1-01`:** `pytest` 239/239 PASS (7.92s), `ruff` PASS (0 errors), `mypy` PASS (0 errors ใน 3 ซอร์ส), และ Live Replay บน `QA-HARD13` rev3 ยืนยันแผง `16 × 575 W` และอินเวอร์เตอร์ `8.315 kW` ถูกดัก mismatch เทียบฐาน 550W/5kW และย้ายไป `UNPRICED` (ยอดผิด 140,700 บาท → `0.00 บาท`)
- **ผล Deep Visual Audit 2D + เอกสาร + 3D (`QA-HARD13` rev3 ด้วยตาจริง 12 หน้า):** พบปัญหาใหม่ 7 ข้อ (`NEW-41`..`NEW-47`) ที่ต้องปิดต่อใน Wave 1 & Wave 3:
  - 🔴 `NEW-41`: ผังชั้น 1 เกิดช่องว่างกลางบ้าน + หลังคา `R1` คลุมเฉพาะชั้น 2 ทำให้ Kitchen/Utility/โถงหน้าบ้าน/Bathroom 1 ด้านล่างเปิดฝาโล่งรับฝน + ประตู `D03` เปิดเข้าโรงรถตรง ๆ
  - 🔴 `NEW-42`: ผังฐานราก `C4` ขาดฐานรากแถวกริด 1 (ใต้ครัว/ซักล้าง) และแถวกริด 4 (ใต้บันได/ห้องนอน 3) + ป้าย `F3/F4` ทับกัน
  - 🟠 `NEW-43`, `NEW-45`, `NEW-46`, `NEW-47`: ลูกศร `Section A` ชั้น 2 ล้นทับกรอบ `D02`, ข้อความ `Hallway/Utility/Bathroom` และ `PIPE-LAYOUT` ซ้อนทับกัน, ป้าย `SLD` `C-01..C-06` ชนเส้นวงจร, `A6/A7` พิมพ์ key ภาษาอังกฤษดิบซ้ำ, `A2` ขาดกริด `A–E`
  - 🟠 `NEW-44`: `C4` ขาดแบบขยายคานตามยาว 3 หน้าตัด + หน้าตัดพื้น ค.ส.ล. มาตรฐานกรมโยธาฯ (`S-08`/`S-16`) — เข้าคิว `W3-03`
- **งานถัดไปสำหรับผู้รับช่วง:** เริ่มที่ `W1-02` (EER 10 vs 11 & หน่วย `ELEC-LED-12W`) → `W1-03` → `W1-05` (`NEW-41/42`) → `W1-06` → Wave 2 → Wave 3 (`W3-01` 3D X-Ray Revit CPY, `W3-02` Web 3D Viewer Pascal MIT, `W3-03` DPT `S-08/S-16`) ตาม `src/docs/outputs/ACTIVE_RELAY_BOARD.json`

## 2026-12-13 20:13:22 ICT · Canvas Detail · main · ตรวจรับ QA-HARD13 รุ่น 3 และบัญชี 40 ข้อ

**FAIL — ไม่ผ่านตรวจรับและจัดซื้อ** สถานะ 13/40 ค้าง 27 ข้อ ไม่เพิ่มจำนวนเพราะทดสอบกรณีจำลอง ข้อมูลล่าสุดแทนที่รอบเก่าในรายงานนี้

- ใช้เฉพาะ D:/Linux_Work/SCAFFOLD_canvas_detail บน main ในเครื่อง ซอร์ส 8c749bc รวมประวัติ Canvas ถึง 03a2f50, f2cdd71, 8454e3d, d40fbf0 และ d1e880f แล้ว ตรวจพบ 99/99 commit ใน HEAD reflog ก่อนบันทึกรายงานและ 29/29 พาธจากทะเบียนเดิมอยู่ใน main ไม่มีไฟล์ชนระหว่างรวม Canvas กับ origin/main ที่ 111d6cb ไม่ push
- ใช้ QA-HARD13 โครงการเดิม 69c93915-ef88-4187-872e-01cf1423b5a1 สเปก c97844a0-0639-4f88-844b-e2d438610caa รอบ e8c10ed3-c0b1-494c-8285-f961c8e01c16 เท่านั้น ตัวเลขรอบ e8c5707e เป็นประวัติ ตรวจหลักฐาน scratch/p28-draft-rates-1213/issueHard13/revision3/verified.json และไฟล์ brief-input.txt ในโฟลเดอร์เดียวกันก่อนทำต่อ ห้ามเปิดโครงการใหม่เพื่อแก้ซ้ำ
- แก้การส่งต่อ HALL-02 ขนาด 5.3 ม. ด้วยกลไกเก็บข้อมูลเดิมของ SpecService รวมกรณีทวน Brief และเปลี่ยนค่าโซลาร์ เฮดปั๊มหรือมุมเหนือ คงการตรวจผังหากแก้ขนาดจริง ชุดทดสอบล่าสุดฝั่งหลังบ้านและการทวน Phase 1–4 รวม 350 ผ่าน หน้าเว็บรอบนี้ 208 ผ่าน ตรวจส่งออก 32 ไฟล์และเอกสารเจ้าของ 17 รายการตาม manifest
- งานเร่งด่วนในข้อ 29 และ 32 ราคาตัวอย่างแผง 550 W และอินเวอร์เตอร์ 5 kW ถูกนำไปรวมกับงาน 575 W และ 8.315 kW ไม่ถูกต้อง 140,700 บาท ห้ามใช้งานยอด 897,106.53 บาท ต้องกันรายการไม่ตรงสเปกและออกเอกสารใหม่ ตรวจครบทุกข้อใน src/docs/outputs/PHASE28I_ISSUE_REGISTER_20261212.md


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

## 2026-12-13 17:45:01 ICT · T2 ไทย · ออกแบบร่างแล้ว กำลังทดสอบ
เจ้าของโครงการส่งข้อความเดียว ได้แบบร่างโดยไม่มีการตอบรับแทนวิศวกร ใช้ค่ากลาง กทม. ฐานแผ่เปรียบเทียบ 80 kPa ตู้แบบ B เมน 50 A และ RCBO 11 วงจร เอกสาร 32 รหัสครบจาก Run `07aa1072-9d4b-44e0-9ff9-f91a49ed607e` ตรวจ SHA ครบ เปิด PDF 19 เล่ม 43 หน้า Excel 10 เล่ม DXF 5 ไฟล์ เจ้าของได้ ZIP 200 ชุดวิศวกร 403 ผู้รับเหมา 409 หมวดรับรองยังเปิดอยู่

ฐานงานเดิม 03a2f50 · ดูไฟล์ที่แก้ SHA และ diff ใน `scratch/p28-draft-rates-1213/t2-1730/checkpoint1.json` ผลทดสอบหน้าเว็บ 208 ผ่าน ฝั่งเซิร์ฟเวอร์พบ 2 กรณีต้องทวน กำลังตรวจ PDF/A, CAD และ regression แก้การถามทิศเหนือหลังออกแบบร่างใน Brief แล้ว ถัดไปตรวจค่าดินกรอกเองและอ่านผลทดสอบก่อนปิด ยังไม่นับเพิ่มจาก 13/40 ไม่สร้าง Run ซ้ำ

## 2026-12-13 17:24:46 ICT · แผนรอบถัดไปใน Canvas เดิม

**BLOCKED — ปิดเต็ม 13/40 ค้าง 27 เท่าเดิม** ตรวจ 10/37 ก่อน ต่อด้วยเป้าระดับร่าง 01, 09, 03, 02, 29 ตาม [แผนและเงื่อนไขตรวจซ้ำ](../../../src/docs/outputs/PHASE28I_T2_HANDOFF_20261213.md) กันเวลาทดสอบราว 40% อ่านผลล่าสุด 17:21 ด้านล่าง ยังไม่เปลี่ยนโค้ดหรือผลตรวจในรอบวางแผนนี้

## 2026-12-13 17:21:04 ICT · สถานะปัจจุบันของ Canvas เดิม · 03a2f50

**BLOCKED — ระบบร่างยังไม่ผ่านครบทุกหมวด** · **FAIL — ห้ามใช้ส่งก่อสร้าง** · **PASS — ทดสอบตารางราคาอ้างอิง T2 และงานย่อยที่ระบุแล้ว**

ทะเบียน 40 ข้อปิดเต็ม 13 ข้อ เพิ่ม 0 ข้อ เหลือ 27 ข้อ (ติดข้อมูล 21 แก้บางส่วน 4 ทวนซ้ำ 2) จำนวนนี้เป็นเกณฑ์รวมเดิม แยกจากจำนวนรายการราคาและกรณีทดสอบ ข้อที่ปิดแล้วคือ 11, 12, 13, 14, 15, 16, 26, 30, 31, 33, 38, 39, 40

**ฐานตัดสินใจ** ใช้ [SCAFFOLD_THAI_REGIONAL_DEFAULTS_AND_MIDRANGE_PRICES_2026.md](../../../src/docs/outputs/SCAFFOLD_THAI_REGIONAL_DEFAULTS_AND_MIDRANGE_PRICES_2026.md) ตามมติ 5 ข้อที่หัว handoff ใช้ทั่วประเทศ ฐาน กทม./ปริมณฑล 2568–2569 และตัวคูณ 6 ภาค วัสดุมาตรฐาน อนุญาตรุ่นตลาดในร่าง เป้าหมาย Software-Ready / Preliminary Design System

- ปิดงานย่อยราคาในร่าง T2 ครบ 21/21 แถวตามหมวด 4 ของรายงาน เพิ่มแท็บ “ราคากลาง 6 ภาค” ใน BOQ-ARCH สำหรับรอบใหม่ที่มีข้อมูลอ้างอิงและปริมาณตรงต้นทางเท่านั้น เทียบ RCBO ตาม B แยกจาก A ค่าเริ่มต้น ไม่เปลี่ยนวงจร กำลังปั๊ม ชนิดฐานราก หรือยอดอนุมัติ
- โค้ดปัจจุบันใช้เฉพาะตัวคูณต้นทุนกับราคาที่จับคู่ได้จาก JSON ใน app/assets/boq ไม่เปิดใช้ค่าภูมิภาคแทนผลเจาะดิน ไม่ได้ผูกตัวเลือกภาคใน Brief หรือนำโปรไฟล์ LP-1 ไปเปลี่ยนแบบจริง ตรวจหน่วย ELEC-LED-12W ชุด/ea กับขอบเขตช่วงราคาต่อม้วนและค่าแรงก่อนขยายการจับคู่
- [ไฟล์ทดสอบ T2 ใน Excel](../../p28-draft-rates-1213/resume-1545/continue-1627/region-book1.xlsx) · [ผล Excel 16.0](../../p28-draft-rates-1213/resume-1545/continue-1627/region-book1-excel.json) · [บัญชีหลักฐาน](../../p28-draft-rates-1213/resume-1545/continue-1627/round-report.json) · [ทะเบียน](../../../src/docs/outputs/PHASE28I_ISSUE_REGISTER_20261212.md) ใช้ต้นทาง c212e3b1 จำลองในหน่วยความจำ แก้ข้อมูลผูกห้อง D03 ในชุดทดสอบเท่านั้น ไม่ออก Design Run ใหม่ ไม่ทับไฟล์เดิม ไม่แก้ Neon ไม่ Push/Deploy
- หลังบ้านล่าสุด 258/258 รวมกับการตรวจ CAD และชุดก่อนหน้ามี 283 ชื่อทดสอบไม่ซ้ำ ผ่านทั้งหมดในรอบที่ระบุ ไม่ใช่การรันทั้งระบบครั้งเดียว เว็บ 208/208 และ Chromium 6/6 ผ่าน TypeScript, ESLint, Prettier, build และ Ruff เฉพาะส่วนที่ตรวจ ไฟล์ทดสอบราคาใช้ชื่อโครงการ QA ค่ารุ่นที่คำนวณกลับต่างจากฉบับเก็บเดิม รอยืนยันความเหมือนของข้อมูลส่งออกจากฐานจริงทั้งชุด
- แยกชุดร่างกับการอนุมัติก่อสร้าง ปกเจ้าของและวิศวกร T2 ไทย กับปกผู้รับเหมาชุดทดสอบมี PRELIMINARY และ “แบบเบื้องต้น ห้ามใช้ก่อสร้าง” ทั้ง 3 ชุด พบ 409 เมื่อยังไม่ลงนามครบ ตรวจใน package_bundles.py พบเงื่อนไขสิทธิ์และลงนามครบก่อนดาวน์โหลดชุดผู้รับเหมา ยังไม่พบการตรวจใบเจาะดินและผลสำรวจแปลงแยกในฟังก์ชันดาวน์โหลด ห้ามถือว่า ZIP ที่โหลดได้ผ่านเกณฑ์ก่อสร้าง

[รายละเอียดทั้ง 27 ข้อและคิวตรวจต่อ](../../../src/docs/outputs/PHASE28I_T2_HANDOFF_20261213.md)

## 2026-12-13 17:08:13 ICT · มติและข้อมูลอ้างอิงปัจจุบัน · 03a2f50

**PASS — รับเอกสารและทวนตัวเลขอ้างอิง** · **BLOCKED — ยังไม่รับรองระบบร่างครบทุกข้อ** · **FAIL — ไม่อนุญาตส่งก่อสร้าง**

ใช้ [SCAFFOLD_THAI_REGIONAL_DEFAULTS_AND_MIDRANGE_PRICES_2026.md](../../../src/docs/outputs/SCAFFOLD_THAI_REGIONAL_DEFAULTS_AND_MIDRANGE_PRICES_2026.md) เป็นแหล่งกิจกรรมต่อจากนี้ ต้นฉบับ 61,726 ไบต์ SHA-256 `978a469787e4ca6f6548564fa170c710eab96690a911d41cad407ff462165bc0` ตรงกันทั้งไฟล์ เก็บใน Canvas เดิม ไม่คัดลอกโครงการหรือสร้าง Run ใหม่

1. ระบบออกแบบมาตรฐานสำหรับบ้านทั่วประเทศ เลือกภูมิภาคใน Brief สำหรับแบบร่าง
2. ราคาฐาน กทม./ปริมณฑล 2568–2569 ชุดนี้ 2026-Q2 ก่อน VAT ใช้ตัวคูณวัสดุและค่าแรงแยกกัน 6 ภาค
3. ใช้วัสดุระดับมาตรฐาน Mid-Range Popular
4. ใช้รุ่นอ้างอิงตลาดในแบบร่างได้ แสดงข้อแตกต่างของรุ่นและขอบเขตราคา
5. เป้าหมาย Software-Ready / Preliminary Design System แยกเกณฑ์ส่งก่อสร้างไว้ต่างหาก

**ขอบเขตการใช้** แสดง PRELIMINARY / ราคากลางอ้างอิง แยกจาก Approved Quote เสมอ ห้ามยืนยันผลดินหรือสำรวจแทนหน้างาน ห้ามปลดล็อกเอกสารก่อสร้างเมื่อขาดผลเจาะดิน สำรวจแปลง หรือการลงนามวิศวกร ไม่แก้ฐานข้อมูลและไม่แทนที่ชุดราคาที่บันทึกไว้ ห้ามซิงก์ Neon ซ้ำ ห้าม Push หรือ Deploy

- ภาคกลางและ กทม. `central_bkk` ใช้ `pile_preliminary_required` ในร่าง 50 kPa เป็นข้อมูลบริบท 80 kPa เป็นเพียง `spread_footing_fallback_kpa` อีกห้าภาคใช้ค่าเริ่มต้นตามตาราง ห้ามตั้ง soil_report_verified จากค่ากลาง
- LP-1 มี 6 ฟิลด์ครบใน JSON ทั้ง A และ B ค่าเริ่มต้น A (S9HCL114) และทางเลือก B (DIN-Rail 24 โมดูล) ห้ามเปลี่ยนตำแหน่งหรือจำนวนอุปกรณ์ของฉบับเดิมอัตโนมัติ รุ่น Lapin Desktop 0.1.2557 เกณฑ์ไม่เกิน 500 nodes เปิดไม่เกิน 5 วินาที หมุนอย่างน้อย 30 FPS ตามหมวด 5.3 ต้องวัดบนเครื่องเป้าหมาย
- ทวนรหัส วัสดุ แรง และยอดรวม 44/44 พบ ELEC-LED-12W ตารางบรรทัด 122 ใช้ชุด แต่ JSON ใช้ ea ห้ามแปลงอัตโนมัติจนกำหนดหน่วย ช่วงตลาดบางรหัสเป็นเฉพาะวัสดุหรือราคาต่อม้วน แยกจากยอดติดตั้งต่อหน่วย ไม่ใช่การตรวจราคาภายนอกหรือรับรองมาตรฐานวิศวกรรม
- T2 ไทย c212e3b1 เทียบ 21/21 แถวแบบจำลองหมวด 4 ใช้ B สำหรับ RCBO 11 วงจร รวมเฉพาะส่วนอ้างอิง 304,566.63 บาทก่อน VAT 7% ปั๊มต้นทาง 208.7 W เทียบ 250 W อุปกรณ์ต้นทาง 1 ขั้ว เทียบ 1P+N ต้องทวนสเปก ห้ามรวมกับ 57 แถวเดิม 433,432.43 บาทที่คิดภาษีแล้ว สถานะ 21 แถวเดิม UNPRICED ไม่มีการอนุมัติ
- งานรอบล่าสุด แก้ D03 ยึดห้องน้ำเฉพาะเมื่อระบุได้ห้องเดียว ทวน ปร.4 ครบ 12 บานใน T1–T6 และ T2 ไทย ไม่เปลี่ยนรหัสหรือราคา ขยายการตรวจ fixture CAD เก่า 4 แผ่นโดยพิสูจน์ข้อความจริงและรหัสจากสัญญา ยังคงปฏิเสธไฟล์ผิดเดิม ทดสอบชุดหลังบ้าน 194/194 และ 85/85 แทน 84/85 เว็บ 208/208 และ Chromium 6/6 ทวน ZIP T2 ผ่าน 3 ช่องทางในเครื่องโดยจำลอง HTTP ใช้ไฟล์จริง
- หลักฐาน `scratch/p28-draft-rates-1213/resume-1545/continue-1627/` ดู verified.json, reference-check.json, legacy-pair.json, door-proof-v3.json และ zip-chromium-checked.json ปิดข้อสงสัยส่วนต่างเดิม 3.15 บาทแล้ว ยังไม่นับการรับรองรายสาขา ตารางงานส่งก่อสร้างเดิมคง 13/40 แยกจากเป้าหมายร่าง โปรดอ่านบันทึกล่าสุดก่อนประวัติด้านล่าง

## 2026-12-13 17:01:42 ICT · Canvas เดิม 03a2f50 · ตรวจข้อ 27, 28, 34, 35, 37

**FAIL — ยังไม่ส่งก่อสร้าง** ปิดครบ 13/40 รอหลักฐานและการรับรองอีก 27 ไม่ออก Run ใหม่ ไม่แก้ไฟล์ต้นทางที่บันทึกแล้ว หลักฐานใน scratch/p28-draft-rates-1213/resume-1545 และโฟลเดอร์ย่อย continue-1627

- แก้ Canvas ให้แจ้งข้อมูลขาดแล้วโหลดใหม่ได้ ทวนครบ web-checked-vitest.xml 208/208, canvas-checked.xml 6/6 บน Chromium กับ HTTP จำลอง, TypeScript, ESLint, Prettier และ build ผ่าน แทนผล 5/6
- ข้อ 37 พบ issueb 8b6be1c3, issuec 4b85fea0 และ issued 8360c28c แล้ว ไม่ต้องขอคู่นี้อีก ดู legacy-pair.json ทวน 15 ไฟล์ BOQ และ ปร.4 ต่อรอบมีราคา 56 รายการ รอ 21 รายการ ยอดเฉพาะที่มีราคา 234,063.51 / 234,066.66 / 234,063.51 บาท รุ่นเก่าเมื่อไม่ใช้เสาตามชั้น ช่องประตู X 5.325–6.225 เป็น 5.385–6.285 ม. เปลี่ยนตำแหน่ง LP-1 15 มม. และระยะ 11 วงจร เทียบผลต่าง 22 แถว สาย 2.55 + ท่อ 0.60 = 3.15 บาท ใช้เสาจริงตาม snapshot ทั้ง 8 ต้นแล้วคงจุด (6.610, 9.165) ม. และระยะทั้ง 11 วงจรเหมือนกันในทั้งสามชุด ไม่ใช่พิกัดยืนยันก่อสร้าง
- ข้อ 28 แก้ orchestrator.py กับ opening_register.py เลือกห้องน้ำเมื่อพบด้านเดียวของบานร่วม เดิม D03 บางรอบอ้างครัว ทดสอบก่อนแก้ผิด 2 หลังแก้ od-green.xml 194/194 และ door-proof.json ทวนผ่านการผูกหลักฐานปริมาณกับ ปร.4 เก่า 3 ชุดและ T2 ไทย รวม 4/4 คง 1 บาน รอราคา ไม่แก้รุ่น
- ข้อ 27 ทวนมิติรูปด้าน 4/4 ด้านเหนือไม่มีช่องตามต้นทาง ทดสอบใส่ช่องเกินและลบช่องจริงแล้วถูกปฏิเสธ ดู facade.json ชุดขยาย od-cad.xml 84/85 ตรวจหลักฐาน visible_source_gaps ที่เก็บเพิ่ม 4 แผ่นของชุดเก่าใน test_phase28i_wet_shared_opening_context.py:153 ห้ามข้ามข้อผิดพลาด
- ข้อ 35 พิมพ์ดิจิทัล 9 หน้า ขนาดครบ พบความเข้มลดลง A7 จำนวน 17,201 จุดภายใต้เกณฑ์ 160 ดู color-fonts/tone.json ห้ามสรุปผลเครื่องพิมพ์จริงหรือการรับรองสี

## 2026-12-13 16:43:35 ICT · Canvas เดิม 03a2f50 · งานเว็บข้อ 34 และ 37

**FAIL — ยังไม่ส่งก่อสร้าง** สถานะหลัก 13/40 ค้าง 27 ไม่เปลี่ยนสเปกหรือค่าที่รอคำตอบ ไม่มีสาขาเพิ่ม ไม่ออก Run ใหม่ ไม่แตะ Neon

- ใน src/frontend ตรวจพบข้อความ 27 รายการ 3 จุด เปลี่ยนเป็นใช้ทะเบียน 32 รหัสร่วมกับ Generate all แสดงเหตุผลรอเซ็น เอกสารขาด และไม่มีสิทธิ์ ตรวจ ZIP รายการและขนาด โครงการ ผู้รับ และรอบก่อนส่งให้เบราว์เซอร์ พร้อมตรวจข้อมูล Lapin
- หลักฐาน scratch/p28-draft-rates-1213/resume-1545/zip-ui-verify.xml ผ่าน 100/100 ก่อนแก้ Canvas และ continue-1627/zip-chromium3.json ทวนไบต์ T2 ไทย c212e3b1 ทั้ง 3 ช่องทางตรง SHA-256 ปฏิเสธชุดผู้รับผิดและชุดล็อก ใช้ Chromium กับ HTTP จำลอง ไม่มีการทดสอบ production
- แก้ fixture Canvas ที่ขาดฟิลด์ตาม CanvasDataDTO และเพิ่มการเตือนเมื่อไม่มีรายการห้อง ผนัง หรือช่องเปิด รอบแรกผ่าน 5/6 ยังต้องแก้การคุมเวลาข้อมูลทดสอบไม่ครบให้คงอยู่จนกดโหลดใหม่ กับ Prettier หนึ่งย่อหน้า ดู continue-1627/web-candidate.json เช็กสถานะหลังจบก่อนแก้ต่อ ห้ามถอยแก้เกณฑ์
- งานเดิมให้ดู verified-cycle3.json ต้องคงกรณีรออนุมัติและแยกการตรวจไบต์จากสิทธิ์ระบบจริง

## 2026-12-13 16:24:31 ICT · ปิดรอบตรวจใน Canvas เดิม 03a2f50 · อ่านส่วนนี้ก่อนประวัติด้านล่าง

**FAIL — ไม่ผ่านเกณฑ์ส่งก่อสร้าง** ปิดในเครื่อง 13/40 ค้าง 27 (21 ข้อรอข้อมูล อีก 6 ข้อทวนด้านล่าง) ไม่เปลี่ยน Run, ค่าดิน, การอนุมัติ, ราคา, รูปทรง หรือผลตรวจต้นฉบับ ไม่มีสาขาใหม่ ไม่ Commit, Push, Deploy หรือซิงก์ Neon

ใช้ D:/Linux_Work/SCAFFOLD_canvas_detail สาขา codex/phase28-engineer-ready-cad เท่านั้น หลักฐานอยู่ใน scratch/p28-draft-rates-1213/resume-1545/ ดู verified-cycle3.json ตรวจ SHA ของหลักฐาน 87 ไฟล์และซอร์ส 6 ไฟล์ก่อนทำต่อ T2 ไทย c212e3b1-eea5-4fee-9fc8-eb4e925c518a · TH-2026-12-13-v3

1. **34–35 คำเตือนและชุดเอกสาร** แก้ pdf_design_system, roof_plan_generator และ section_pdf_projection ในตำแหน่งเดิม เพิ่มภาษาไทยเฉพาะคำที่มีคำแปลตรง เก็บอังกฤษอ้างอิง CAD ครบ 18 คู่ใน A6 สองหน้าและ A7 หนึ่งหน้า อีก 30 รหัสคงเดิม ดู review-th/warning-parity.json เปิด ZIP สร้างจากชั้นบริการในเครื่อง สารบัญเจ้าของ 17/17 วิศวกร 36/36 สมาชิก ZIP ทั้งหมด 19 และ 63 ตรวจ CRC, SHA, ปฏิเสธ LOAD-SCHEDULE ที่เปลี่ยน และตรวจ PDF/A-2b ผ่าน 31 รายการ 23 SHA ไม่ซ้ำ ดู review-th/pdfa/results.json ภาพเรนเดอร์ A7/E3/E4 ยังไม่ใช่ผลพิมพ์สีกระดาษจริง สิทธิ์ผิด 403 ชุดผู้รับเหมา T2 ยังล็อก 409 การเปิดผ่าน API 31/31 ใช้ fixture ลงนามจำลองแยกก่อนแก้คำแปลเท่านั้น
2. **28 ปริมาณ** takeoff-contract.json เทียบข้อมูล issueFinal ทุกกรณี ตรวจ 629 รหัสของหกแบบ (485 มีราคา 144 รอ บวกผิว/หลังคา 30) ผนัง 302 ช่วง งานแบบหล่อ 380 ชิ้น เหล็ก 762 แถว แยก T2 ไทย 75 รหัส (57 มีราคา 18 รอ บวกผิว/หลังคา 3) ผนังเบื้องต้น 32/32 แบบหล่อ 118.3301 ตร.ม. ในนั้นคานคอดิน 30.7301 ตร.ม. รวมครั้งเดียว เชิงชาย 47.1988 ม. ฝ้าชายคาร่าง 21.70 ตร.ม. ยังไม่บวกราคา ท่อ 15 ช่วงขาดระดับ 59 จุด ข้อต่อ แขวนท่อ เศษและระยะซ้อนยังวัดไม่ได้ ยอดเฉพาะส่วนที่มีราคา 433,432.43 บาทรวม VAT ตามฐานในระบบ
   ตรวจจับข้อมูลเสีย 7 แบบ เก็บผลทดลองแรก takeoff-review.log แยกไว้ ใช้การปัดปริมาณตาม quantity_evidence.py และ preliminary_boq.py แทนการปัดเงิน 13 จุดที่ต่างกันถูกเก็บใน round_half_up_comparison_only รวม T2 ไทย 17.325 → 17.32 ตร.ม. รหัสผนังบันได 10 ช่วงเป็นข้อยกเว้นที่มีใน preliminary_boq.py:134–149 เฉพาะไม่รับแรง 150 มม. รอรับรองวัสดุ
3. **25 ชานพัก** stair-nosing.json และ landing-approach.json ตรวจ T3/T5 แล้ว T1/T4/T6 เทียบแฮชรูปทรงบันไดตรงกับประวัติ IFC ทั้งห้าหลังคนละ Run ตรวจลูกนอน 75 ผิว ชานพัก 15 จุด ใช้แนวจมูกบันไดเต็มหน้ากว้างกับพื้น คาน ฝ้าห้อง และผิวหลังคา ค่าขั้นต่ำ 1,900 มม. มาจากโมเดล ระยะเฉพาะส่วนที่มีท้องสิ่งกีดขวางต่ำสุด 2,550 มม. ยังไม่มีท้องโครงจริงครบทุกผิว คง needs_data ทางเข้าตามช่องเปิด 1,000 × 1,000 มม. ทั้ง 10 จุดไม่พบพื้นที่เสาทับแนวเข้า แต่ขอบชานพักล่างมีเสากินมุม 100 × 100 มม. T3 C-C3, T4/T6 C-A2 เหลือ 5 มม. ถึงขอบทางเข้า ต้องตรวจผิวสำเร็จและค่าคลาดเคลื่อนกับผู้รับผิดชอบ
4. **27 รูปด้าน** cad-ink.json ผ่าน 64/64 และ dim-map.json จับคู่แหล่งมิติ CAD กับตัวเลขและเส้น PDF A2 ครบ 8/8 ผิดต่างสูงสุด 0.001166 มม. เกณฑ์ในแฟ้ม 1 มม. ปฏิเสธ 4 กรณีผิด เกณฑ์รายแผ่น T2 ยังผ่านเฉพาะ RCP-F1 จาก 10 แผ่น รูปด้านเหนือไม่มีช่องเปิดในทิศนั้นและ T2 ไม่มีบันได ยังต้องทบทวนข้อกำหนดรายแผ่นและแหล่งหลังคา ห้ามบังคับผลผ่าน
5. **37 ทวนความคงที่** replay-scope.json ทวนหลักฐานเดิมเนื้อหาและสูตร 30 คู่ T2 สองฉบับ v3 ตู้ LP-1 จุด (6.610, 9.165) ม. และรายการราคา 57 แถวตรงกัน ยอดก่อนเพิ่ม VAT 406,305.64 บาท ยังไม่ใช่อินพุตเก่าคู่ที่ต่าง 15 มม. และ 3.15 บาท ไม่มีการทดสอบระบบจริงรอบนี้

**ผลสุดท้ายแทนบันทึกรอบ 16:06** 177/177 ชื่อทดสอบไม่ซ้ำ แยก roof-verify.xml 131, archive-gate.xml 25, ink-strict.xml 20 และ contractor.xml 1 (fixture ก่อนเปลี่ยนคำแปล) แก้การเรียก veraPDF 1.30.4 เฉพาะโปรเซส แก้ชุดตรวจ A7 ตามกรอบจริง 173 × 123 มม. ที่ 1:50 และเพิ่มกรณีทำแถบมาตราส่วนผิด T2 ยังเป็น 1:75 ตัวทดสอบ CAD ยืนยันการปฏิเสธรหัสขีดล่างบน 8 แผ่นใน fixture เก่าโดยอ่าน DXF จริง Ruff ผ่าน 6 ไฟล์ mypy ผ่าน 3 ไฟล์ production คงเกณฑ์รับงานทั้งหมด

**ถัดไป** อ่านทะเบียนรายข้อและ Phase28I-Next ก่อนเริ่ม ห้ามออก Run หรือสร้าง branch/worktree ซ้ำ ห้ามใช้ราคาอ้างอิงแทนราคายืนยัน อ่านผลตกเดิมเฉพาะเพื่อย้อนสาเหตุ

## 2026-12-13 16:06:18 ICT · ตรวจชุดผู้รับและคำเตือน A6/A7 บน Canvas เดิม 03a2f50

**FAIL — ยังไม่อนุญาตก่อสร้าง** ปิดในเครื่อง 13/40 ค้าง 27 รอข้อมูล 21 ไม่อนุมัติแทนผู้รับผิดชอบ ไม่สร้าง Run หรือสาขา ไม่ซิงก์ Neon

- #34–35 ใช้ T2 ไทย c212e3b1-eea5-4fee-9fc8-eb4e925c518a อ่านอย่างเดียว ตรวจผ่านชั้นบริการและแฟ้มจริงในเครื่อง owner 17/17 engineer 36/36 สารบัญ CRC และ hash ตรง ผู้รับเหมา T2 ยังถูกล็อก 409 ผิดสิทธิ์ 403 สำหรับชุดผู้รับเหมาใช้ API กับข้อมูลทดสอบแยกเท่านั้น 31/31 ก่อนแก้คำเตือน
- เพิ่มไทยคู่ต้นฉบับใน A6/A7 ด้วยคำแปลที่มีในระบบ ตรวจ 18 คู่ 3 หน้า คงอีก 30 เอกสารเดิม ตรวจพบเมื่อเปลี่ยน LOAD-SCHEDULE ในชุดทดลอง ตรวจ Ruff ผ่าน 4 ไฟล์ mypy ผ่าน 3 ไฟล์
- ผลทดสอบรวม 132 ผ่าน 23 ตกจาก 155 ตรวจสาเหตุต่อก่อนปิด หลังคาตรวจจาก PDF และภาพเรนเดอร์ ยังไม่มีผลพิมพ์กระดาษจริง ดู scratch/p28-draft-rates-1213/resume-1545/roof-green.xml กับ review-th/warning-parity.json

## 2026-12-13 15:47:33 ICT · ทวนราคาเทียบ v3 และสถานะหลัง 15:30 น.

**ผ่านเฉพาะการทวนผลซอฟต์แวร์** ปิดในเครื่อง 13/40 เหลือ 27 ข้อ คง 21 ข้อรอข้อมูล ห้ามใช้ก่อสร้าง ทำต่อที่ Canvas เดิมบนฐาน 03a2f50

- ตรวจหลักฐานหลัง Checkpoint เดิม จาก wave.xml ที่ตก 7 และ final.xml ที่มีปัญหาตั้งฐาน 6 ข้อ ไปยัง restored.xml ผ่าน 218/218 ไม่มีข้าม ครบชื่อเดิม 216 และเพิ่ม DB20/25 อีก 2 ข้อ ไม่ต้องทำ migration หรือทดสอบรอบเดิมซ้ำ แฮช 1,336 ไฟล์ตรงก่อนและหลัง พร้อม HEAD และรายการสภาพแวดล้อมที่บันทึกไว้ตรงกัน เว็บ 66 ข้อจากรอบก่อน
- ยืนยัน TH-2026-12-13-v3 แถวอ้างอิง DB20 ของ T1/T5 และ DB25 ของ T4/T6 รวม 4 แถว หกหลัง 68 → 72 แถว (66 จาก 174 ที่รอราคา บวก 6 นอกยอด) จำนวนรอราคายัง 174 แถว T2 ไทยแยก 11 แถวเทียบ 21 แถวรอราคา ยอดเฉพาะที่มีราคา 433,432.43 บาท ห้ามรวมราคาเทียบในยอดจริง
- ตรวจรหัส Run และ SHA-256 ครบ 42 ไฟล์ใน issueFinal กับ PDF พิมพ์ 7 ชุด 14 หน้า รายงานเดิมตรวจภาพ 3 ชุด ติดตามที่ scratch/p28-draft-rates-1213/resume-1545/receipt-v3.json เก็บบันทึกเดิมแล้ว
- ทำต่อข้อ 34–35 ด้วยต้นทางเดิม ทวน ZIP แยกผู้รับหลังแก้ปก ตรวจข้อห้ามก่อนลงนาม ห้ามนำร่างราคา v3 มาปนกับเอกสารรอบอื่น ห้ามซิงก์ Neon ซ้ำ ไม่ส่งขึ้นระบบ

## 2026-12-13 15:30 ICT · ราคาเทียบร่าง v2 และผลทวนเอกสาร

**ปิดในเครื่อง 13/40 เหลือ 27** ทำต่อบน diff เดิม `03a2f50` ไม่สร้างสาขาหรือคัดลอกโครงการ ใหม่เฉพาะร่างทดสอบในฐานแยก ข้อ 20, 22, 24, 28, 29 คืบหน้าแต่ยังเปิด เพิ่มราคาเทียบแยกจาก ปร.4/5 และ VAT ในหน้าเว็บและ Excel เฉพาะร่างใหม่ ไม่แก้ค่าคำนวณหรือราคาที่ยืนยันไว้

หกหลังจาก 40 เป็น 68 แถวเทียบ ใน 174 แถวรอราคาเทียบได้ 62 และมีอีก 6 แถวนอกยอด คงรอราคา 174 เท่าเดิม T2 ไทยแยกตรวจ 5 → 11 แถว (9 ใน 21 และอีก 2 นอกยอด) ยอด 57 แถวเดิม 433,432.43 บาท ไม่ใช่งบทั้งหลัง ตรวจ 7 แบบ × 6 ไฟล์ตรงรหัสรุ่นและยอดเดิม Excel พิมพ์ครบ 7 เล่ม อ่านภาพ T2 ไทย 2 หน้า

หลักฐาน `scratch/p28-draft-rates-1213/` ดู `rates-verified.json`, `issueDraft-independent.json`, `native/`, `wave.xml`, `front.xml` และ `wave-end.json` ตรงเดิม 1,337 รายการ รอบนี้ Backend ผ่าน 209 ตก 7 เพราะการทดสอบ migration เรียก psycopg แทน psycopg2 ที่โครงการใช้ Frontend 66 ผ่าน Ruff, MyPy, TypeScript และ ESLint ผ่าน ต่อด้วยแก้ไดรเวอร์ในชุดทดสอบและทวน SD40 DB20/25 ที่ยังขาด 4 แถว คงฐานทดสอบแยกจนตรวจเสร็จ ไม่มีการส่ง Neon, Commit, Push หรือ Deploy

## 2026-12-13 15:08 ICT · แผนแก้ 27 ข้อและรายการขอข้อมูล

สถานะคงเดิม ปิดในเครื่อง 13/40 เหลือ 27 ข้อ เปิดแผนใน Obsidian `SCAFFOLD Second Brain/Phase28I-Next.md` กับ `src/docs/outputs/PHASE28I_T2_HANDOFF_20261213.md` เริ่ม 34–35 ทวนชุดผู้รับหลังแก้ปก → 28 ตรวจปริมาณ → 25 ตรวจบันได → 27 เทียบมิติ → 37 ทวนจากจอถึงดาวน์โหลด ส่วน 21 ข้อที่ต้องใช้หลักฐานจริงให้ขอข้อมูลร่วมกันตามแผน ห้ามนับซ้ำกับรายการไร้ราคา 21 แถวของ T2 ไทย

ยึดสาขาและงานเดิม ทวน 13 ข้อที่ปิดเมื่อแก้ส่วนเกี่ยวข้อง เก็บผลแยกรุ่น ถ้าตกเปิดข้อกลับ ห้ามเดาข้อมูลพื้นที่หรือรับรองจากค่าร่าง รอบนี้ตรวจเอกสารและข้อมูลเดิม ไม่ได้แก้โปรแกรม รันชุดทดสอบใหม่ หรือส่งขึ้น Cloud

## 2026-12-13 14:50 ICT · ทวน 13 ข้อเสร็จแล้ว แก้ข้อ 12 ทั้ง API และ CAD

**ส่งต่อ 15:03 ICT · 13 ธ.ค. 2569** ย่อ `handoff.md` ใน Obsidian เหลือ 1,468 ตัวอักษร เกณฑ์ทดสอบครบ 13 ข้ออยู่ที่ `SCAFFOLD Second Brain/Regression Phase 28I.md` เปิดข้อที่ตกกลับในทะเบียน เก็บฉบับเต็มที่ `ประวัติ SCAFFOLD/Handoff 2026-12-13 1450.md` ตรวจแฮชตรงต้นฉบับ รอบนี้ปรับเอกสารเท่านั้น ผลทดสอบยังอ้างรอบ 14:50 ด้านล่าง

**คงปิด 13/40 ในขอบเขตซอฟต์แวร์** ทวนข้อ 11–16, 26, 30, 31, 33, 38–40 แล้ว เหลือ 27 ข้อเดิม พักทั้ง 27 ข้อตามคำสั่งล่าสุด ยังไม่รับรองงานก่อสร้างหรือการใช้งานจริง

- **ข้อ 12 พบสองปัญหา** ยืนยันแก้ที่ดิน 50 เป็น 48 ตร.ว. แล้วไม่มีร่าง แก้ใน `create_brief_turn` วัดจากพิกัดที่บันทึกได้ 192 ตร.ม. ยังรอวิศวกร การปฏิเสธหรือยืนยันค่าที่ขัดกันไม่สร้างผัง อีกจุดพบจากผลพิมพ์ AutoCAD แผ่น SITE-PLAN ตัวเลขทับสัญลักษณ์และขาดหัวลูกศร แก้โดยใช้การจัดข้อความเดียวกับ A-101 ตรวจสี่ทิศจากตก 4 เป็นผ่าน 4
- **แยกผลแต่ละรุ่น** หลังแก้ API ก่อนแก้ CAD ผ่าน 602/602 และ 16/16 ครบชื่อเดิม ไม่มีข้าม หลังแก้ CAD ดาวน์โหลดผ่าน 1/1 อ่านกลับ DXF 6 ไฟล์ ไม่มีข้อผิดพลาดหรือการซ่อม AutoCAD Core 2026 เปิด A-ARCH บันทึก DWG เปิดซ้ำ AUDIT 0/0 ทั้งสองครั้ง ดูผลพิมพ์ A-101 กับ SITE-PLAN แล้ว ข้อความทับจาก 2 คู่เหลือ 0 ชุดตรวจ CAD และทิศผ่าน 62/63 อีกข้อใช้ขนาดสัญลักษณ์ A1 เดิม ปรับตัวตรวจและทวนเฉพาะกลุ่มผ่าน 10/10 รวมกรณีเดิม ห้ามบวกจำนวนข้ามรอบ
- **หลักฐานแยกรอบ** สลับคำตอบผ่าน API 32/32 ตรวจทั้งรุ่นเก่าและใหม่ เว็บระดับคอมโพเนนต์ 110/110 เอกสารทดสอบ 82 ไฟล์จาก 7 กรณีก่อนแก้ข้อ 12 ไม่มีการแก้ที่ดินในชุดนั้น PDF/A-2b 44/44 Excel 35 เล่ม 4,291 สูตร และ IFC 3 ชุด ข้อ 31 ทวนหน่วย 4,462 รหัสเทียบหลักฐาน Neon เดิม ไม่ซิงก์ซ้ำ ราคายังไม่อนุมัติ ไม่ได้รัน Chromium ใหม่
- **รับช่วงใน Canvas เดิม** ฐาน 03a2f50 อ่านตารางใน `src/docs/outputs/PHASE28I_T2_HANDOFF_20261213.md` และ `scratch/p28-closed13-1213/closure.json` ก่อนทำต่อ ห้ามสร้างงานซ้ำ หากแก้ตัวสร้างผัง ให้ทวนทั้ง SITE-PLAN และ A-101 จากไฟล์ที่ออกใหม่ เก็บผลก่อนแก้ไว้ ฐานทดสอบเฉพาะรอบนี้ 3 ฐานล้างแล้ว ไม่มีการแก้โครงการลูกค้า ยังไม่ Commit, Push หรือ Deploy

## 2026-12-13 14:09 ICT · ข้อ 34–35 ปกเอกสารและสารบัญตามผู้รับ

ปิด 13/40 เหลือ 27 ข้อ แก้บางส่วน 27, 28, 34, 35 ทวนซ้ำ 25, 37 รอข้อมูล 21 ข้อ รวมข้อ 10 แล้ว ข้อ 31 ปิดเฉพาะหน่วยและข้อความ ทวน 4,462 รหัสตรงกัน ราคายังไม่อนุมัติ ห้ามซิงก์ซ้ำ

ผล ZIP วิศวกรที่รอตรวจผ่าน 1/1 ก่อนเปลี่ยนปก ตรวจชุดเดิม T2 สารบัญและบัญชีไฟล์ตรงกัน 17/17 และ 36/36 แก้ปกภาษาไทยครบสามบทบาทและแยกลายน้ำจากหัวกระดาษ ผ่าน 6/6 ในรุ่นสุดท้าย ดู scratch/p28-class-print-1213/cover-34/final.xml และ PHASE28I_T2_HANDOFF_20261213.md ทำต่อจาก ZIP ปกใหม่ตามผู้รับกับงานพิมพ์ A7/E3/E4 ห้ามเปิดงานเดิมซ้ำ ฐาน 03a2f50 ยังไม่ได้ส่งขึ้นระบบ

## 2026-12-13 13:51 ICT · ทวนชุดส่งวิศวกร

ทะเบียน ca51b5e21d8f ปิดแล้ว 13 รอข้อมูล 21 แก้บางส่วน 4 ทวน 2 รวม 40 · ฐาน 03a2f50 สาขาเดิม · ตรวจแบบ 511 ผ่าน เว็บ 188 ผ่าน บัญชี 83 ผ่าน ZIP รอบแรก 17 ผ่าน รอตรวจ zip-final-engineer.log ของการทดสอบซ้ำหลังแก้ตัวตรวจ cc25cadda72b ห้ามเปิดซ้ำ ชุดอ้างอิง T2 1a1b273d ผ่านการจับคู่ 8 ข้อ ฐานทดสอบพอร์ต 56631 p28partial1315 และ p28catalog1317 รอปิดเมื่อผลสุดท้ายเสร็จ ห้ามแตะ p37review

## 2026-12-13 13:36 ICT · ข้อ 31 ปิดแล้ว

สาขาเดิม 03a2f50 · ปิด 13/40 เหลือ 27 ข้อ · ฐานราคากลาง Neon ไตรมาส 2 ปี 2569 เทียบกลับ 4,462 รายการ ตรงทั้งหมด แก้หน่วย 3,997 รายการและหมวด 76 รายการ รวมรหัสที่แก้สองเรื่องนี้โดยไม่นับซ้ำ 4,021 รหัส เพิ่มแหล่งอ้างอิง 4,462 รายการ ยังไม่มีการอนุมัติราคา ไม่เปลี่ยนชื่อเดิม ผู้ผลิต ราคา รหัส หรือใบประมาณการเดิม ทดสอบฐานจำลองก่อนซิงก์ ป้องกันการเขียนซ้ำ ผ่าน ทวนได้ที่ scratch/p28-class-print-1213/catalog-review.json และ catalog-final.log

แก้ตัวอ่านบัญชี cd6eb627d695 และไฟล์ตั้งต้น 5766c411a459 แก้คำอธิบาย PDF f82ac1db77f9 รายการเชิงชาย 4ffa6f9453ad และตัวกำหนดรุ่น 993d9caa47b9 · ตรวจ ZIP วิศวกร cb10d756-935a-4cb0-8ddf-7f27e247e0a5 กับ PDF คู่กันผ่าน 14 รายการ ข้อมูลไฟฟ้า 334 วัตถุไม่มีข้อผิดพลาด ทะเบียนข้อมูล CAD ยังตก 11 แผ่นในตัวอย่างสองชั้นนี้ ดู pdf-dxf-linked.json กับ cad-proof-check.json

กำลังทดสอบ partial14-final.log และ zip-partial.log ห้ามเริ่มซ้ำ ฐานในเครื่องพอร์ต 56631 ใช้เฉพาะ p28partial1315 และ p28catalog1317 ไม่แตะ p37review ไม่ส่งซอร์สขึ้นระบบ

## 2026-12-13 13:24 ICT · ทวน 14 ข้อที่แก้บางส่วน

ยังเปิด 28/40 · สาขาเดิม 03a2f50 · ทดสอบในเครื่อง 388 ผ่าน ไม่รวมรอบย่อย แก้ที่มาตัวนำและคำเตือน EER ใน orchestrator.py 9f7f2d08ad7f พร้อม test_phase28i_supply_consistency.py caff5c71d039 แก้ seed_catalog_price_v2.py b53aa5f70fbe ตรวจเทียบ Neon แบบอ่านอย่างเดียว 4,462 รหัส ราคาตรง หน่วยต่าง 2,405 หมวดต่าง 76 ที่มาว่าง 4,462 ทดสอบกับ PostgreSQL จำลองในเครื่องผ่าน ยังไม่เขียน Neon

ดำเนินการข้อ 34 แก้คำในเอกสารหลังเพิ่มกรณีทดสอบที่ยังตก ตรวจไฟล์จากชุดวิศวกร cb10d756-935a-4cb0-8ddf-7f27e247e0a5 · หลักฐาน scratch/p28-class-print-1213/ · PostgreSQL พอร์ต 56631 ฐานชั่วคราว p28partial1315 และ p28catalog1317 สำหรับรอบนี้เท่านั้น ห้ามแตะ p37review ชุด ZIP ยังทำงาน ตรวจ zip-partial.log ก่อนเริ่มงานซ้ำ ไม่ส่งขึ้น Cloud

## 2026-12-13 13:00 ICT · ข้อ 10, 34, 35 ในเครื่อง

ปิดแล้ว 12/40 เหลือ 28 ข้อ · แก้การพิมพ์ชื่อหมวดใน Excel แก้หมายเหตุซ้อนในแผนภาพไฟฟ้า DXF และรักษาค่า 0 ของพลังงานชาร์จรถเมื่อคำนวณโซลาร์แล้ว ข้อ 10, 34 และ 35 ยังเปิด รุ่น 03a2f50 ผ่าน Cloud Build ก่อนแก้ชุดนี้ งานล่าสุดอยู่ในเครื่อง ยังไม่ได้ส่งขึ้นระบบ ข้อ 37 ยังรอทดสอบจริง

ทำต่อจากข้อ 34 ตรวจภาษาและรหัสในไฟล์ผู้รับกับ ZIP แยกตามสิทธิ์ ข้อ 10 ทวนคิววิศวกร ห้ามเริ่มข้อ 13 ซ้ำ · ผลละเอียดในแผน Obsidian PHASE28I_PHASE_1_4_REMEDIATION_PLAN_AND_CHECKPOINT_20261212.md หัวข้อ Handoff 13 ธันวาคม · หลักฐาน scratch/p28-class-print-1213/ · final-regression.log ผ่าน 355/355 ในรอบเดียว Ruff 10 ไฟล์ MyPy 5 ไฟล์ ตรวจ DXF ด้วย AutoCAD Core 2026 เมื่อใช้ Sarabun ผ่านทั้งสองแบบ ไม่มี Design Run ใหม่ ไม่มีงานทดสอบรอบนี้ค้าง

ไฟล์ที่แก้และ SHA-256 ย่อ · calculators.py ae50183f1207 · orchestrator.py 8a27fddcad91 · electrical_panel_workbook.py 899c6e174c19 · report_panel_cad.py 684cdaad2598 · test_phase27_electrical_models.py a6ed9eacca6e · test_phase28i_report_solar_sld.py c16da59f5f58 · test_phase28h_solar_boq_contract.py f765cea9c03c · electrical_sld_presentation.py e7d788289667 · dxf_architectural_views.py 13f93b1c34fa · test_phase28i_report_sld_pdf.py 3a85a874bdb8

## 2026-12-13 11:18 ICT · หลัง Checkpoint 49 ปิดเพิ่ม 12, 13, 15, 16 และ 30

**ห้าม Duplicate งาน ทำต่อในฟังก์ชันเดิม และแก้ไปทดสอบไป** อ่าน [Handoff ฉบับหลัก](../../../src/docs/outputs/PHASE28I_T2_HANDOFF_20261213.md) กับ [ทะเบียน 40 ข้อ](../../../src/docs/outputs/PHASE28I_ISSUE_REGISTER_20261212.md) ก่อนทำงาน ปิดแล้ว 12 จาก 40 ข้อ เหลือ 28 ข้อ แก้บางส่วน 14 ติดข้อมูล 12 ทวนซ้ำ 25 และ 37 ปิดเฉพาะผลตรวจซอฟต์แวร์และเอกสาร คงงานยืนยันข้อมูลจริงและข้อจำกัดการใช้ก่อสร้าง อัปเดตหน้าเดิมใน Obsidian ทุก 30 นาทีขณะทำงานและก่อนจบรอบ เก็บเฉพาะฉบับล่าสุด

**ปิดข้อ 12 เฉพาะการรับข้อมูลและออกผังเบื้องต้น** ระบบแยกถนน 6 ม. ออกจากแปลง 12 × 20 ม. ได้ทั้งรอบแรกและรอบเลือกแปลงใหม่ ระบุ 60 ตร.ว. เก็บเป็นข้อมูลผู้ใช้ เว้นว่างคำนวณได้ 60 ตร.ว. คำว่า “ใช่” ไม่ผ่านกรณี 61 ตร.ว. แปลงรูปตัวแอลหรือยังไม่เลือกแปลง อ่าน PDF X3 กลับได้หน้าบ้านทิศใต้ ขนาดแปลงและถนนตรงคำขอ ทดสอบมุมเหนือ 0° แยกจากทิศหน้าแปลงและทิศเฉียง ข้อ 23 ยังต้องใช้โฉนด แนวเขต ถนนและทิศสำรวจจริง

Backend ชุดรวม 251 ผ่าน ชุด BOQ 75 ผ่านซึ่งมีกรณีซ้ำกับชุดรวม ตรวจ API และไฟล์เฉพาะรอบ 7 ผ่าน ตรวจชุดส่งมอบแยก 1 ผ่าน Frontend เดิม 29 ผ่านและทวนส่วนแสดงผลจำลอง 3 บทบาทผ่าน ตรวจ Ruff, ESLint, TypeScript และ git diff --check ผ่าน ไม่บวกผลข้ามชุด ผลรอบ 11:18 น. มาจากการทดสอบก่อน Commit บนสาขาเดิม ตรวจผล CI และ Cloud Run ของแต่ละรุ่นแยกกัน ไม่ใช้ฐานจริง ไม่สร้าง ZIP เพิ่มเป็นสำเนาถาวร ทดสอบในเครื่องด้วย PostgreSQL จำลองและตัวจำกัดคำขอในหน่วยความจำ ผลนี้ไม่ครอบคลุม Redis ภายนอกหรือ Cloud ไฟล์ทดสอบเดิม 4 ไฟล์รวมลดลง 17 บรรทัด ขนาดรวมเพิ่ม 3,373 ไบต์ ไม่มีไฟล์ทดสอบใหม่คงค้าง

เทียบ Checkpoint 49 เดิมพบไฟล์เปลี่ยนตามงานสะสม 9 ไฟล์ การตั้งค่า 6 รายการ หลักฐาน 111 รายการและข้อมูลส่งออก 87 ไฟล์ยังตรง ตรวจแฮชรวม 65 เส้นทาง ใช้ `paths` จาก checkpoint-49.json ทับตามลำดับด้วย `paths`, `changedSinceStart[*].after` และ `latestReview.after` ใน q13-latest.json ก่อนเริ่มแก้ต่อ ห้ามกู้แพตช์เก่าทับงานใหม่ ปิด PostgreSQL ที่พอร์ต 56631 แล้ว ลบเฉพาะฐานจำลอง p28local1213s และไฟล์ชั่วคราวของรอบนี้ ตรวจว่า p37review ยังอยู่ ไม่มีสำเนาผลทดสอบขนาดใหญ่เพิ่ม อ่าน Handoff และทะเบียนด้านบนก่อนดูประวัติ

## บันทึกก่อนหน้าเพื่อเทียบรุ่นเท่านั้น

จำนวนคงเหลือ หมายเลขรอบทดสอบ และขั้นตอนถัดไปด้านล่างเป็นข้อมูลเก่า ให้ยึดรายการที่หัวเอกสาร ตรวจซอร์สปัจจุบันก่อนสั่งงานหรือเริ่มกระบวนการใหม่

## 2026-12-13 01:34:44 ICT · ค่ากลางบ้านชั้นเดียวและราคาในหน้าเอกสาร

ทะเบียนเดิม 40 ข้อ ปิดก่อนเริ่ม 11, 38, 39 เหลือฐานงาน 37 ข้อ ผู้ใช้ให้เลือกค่ากลางเฉพาะข้อมูลที่เว้นว่างและแยกข้อมูลหน้างานหรือสเปกจริงที่ต้องขอ ตรวจโปรไฟล์และที่มาก่อนใช้ ห้ามทับ 0 การปฏิเสธ ข้อมูลที่ยืนยัน หรือแบบเก่า

หลักฐานรอบนี้อยู่ที่ scratch/phase28i-close37-1213/ บนสาขาเดิม HEAD f49d2c4f3a3f64ee8d03e9412ce589b2ff028e15 รักษาไฟล์เดิม 32 ชิ้นและการแก้อื่นในเครื่อง ไม่ใช้แพตช์เก่าทับ ตรวจภายในเท่านั้น ไม่ได้ส่งขึ้น Cloud

- ข้อ 28, 30, 34 เพิ่มหน้าตรวจราคาใน Documents จาก Run เดียวกับใบราคา พร้อมแยกราคาอ้างอิง รอราคา ขอบเขตนอกยอด และภาษี ตรวจความตรงของรหัส ปริมาณ หน่วย แหล่งราคา และระบุรุ่นใน Excel กับรายงานเจ้าของบ้าน แก้ UI สองจุดหลังพบรหัสซอฟต์แวร์และข้อมูลคนละรุ่น ui-red.xml ตก 2 ก่อนแก้ ui2-ui.xml ผ่าน 79 พร้อม TypeScript และ ESLint
- ต้นแบบ T2 ไทย issueprobe ก่อนขยายงานผนังมีรายการต้นทาง 74 แถว จับคู่ 56 มีราคา 18 รอราคา เพิ่ม 3 งานผิวและหลังคา ยอดมีราคารวมภาษี 249,644.85 บาท ตรวจระบบ 180 ข้อผ่านใน checks1.xml พบ 10 คำเตือน utcnow จาก test_phase28h_solar_boq_contract.py แก้ใช้ UTC แล้ว ต้องทวนผลอีกครั้งหลังแก้ ข้อมูลชุดนี้ใช้เป็นก่อนแก้ผนังเท่านั้น
- ข้อ 14 บ้านชั้นเดียว T2 ใหม่ issuewall ใช้ค่ากลางตรงชนิดอิฐผนังไม่รับน้ำหนักและความหนาจริง 150 มม. ได้ 32 จาก 32 ช่วง มีรหัสแหล่งและสถานะรอตรวจ ไม่ขยายกฎคานคอดินของสองชั้น หลังแก้ยังไม่มีแถวงานก่อใน BOQ ต้องไล่ takeoff และช่องเปิด ห้ามเพิ่มยอดจากพื้นที่ฉาบ เอกสารผ่านการคำนวณซ้ำ 487 สูตรใน issuewall-independent.json ยังไม่พิสูจน์ความครบถ้วนของงานก่อ
- ทำต่อที่การถอดปริมาณผนังและหกหลังใหม่พร้อม T2 ภาษาไทย ทวน VAT หลังแก้ใน Excel และ IFC จริง เก็บปัญหาสำรวจไซต์ ความปลอดภัย และแหล่งราคารอผู้รับผิดชอบ ฐานทดสอบรอบนี้แยกในเครื่อง พอร์ต 56631 ตรวจสถานะก่อนใช้ต่อ

[เปิด Handoff และรายการที่ต้องตรวจ](../../../src/docs/outputs/PHASE28I_T2_HANDOFF_20261213.md)

## 2026-12-13 01:11:09 ICT · Checkpoint 32 ไฟล์ · ทวนโค้ดและหลักฐาน T2 แล้ว

**สถานะล่าสุด · ทดสอบในเครื่องเฉพาะส่วนผ่าน · คง 37 ข้อเปิด · ยังไม่ส่งก่อสร้างหรือขึ้น Cloud**

- ทำต่อใน D:/Linux_Work/SCAFFOLD_canvas_detail สาขา codex/phase28-engineer-ready-cad ฐาน f49d2c4f3a3f64ee8d03e9412ce589b2ff028e15 ใช้ T2 ไทย 1a1b273d-1224-4a82-98c9-37079769ca67 เท่านั้น ไฟล์ 28 รายการเดิมตรง SHA รวมไฟล์ทดสอบไฟฟ้าที่ตรวจผ่านอีก 1 และตัวตรวจ SLD กับกรณีทดสอบ 3 รายการ รวม 32 ไฟล์ที่ระบุชื่อและ SHA ไว้ใน scratch/phase28i_1212_2348/checkpoint-32.json มี checkpoint-32.patch สำหรับกู้เฉพาะส่วน ตรวจย้อนแล้ว ห้ามใส่แพตช์ทับงานเดิม
- แก้การตรวจประเภทโหลด SLD ให้ตรวจข้อความพิมพ์เทียบกับรหัสต้นทางและวงจรทั้งสองมุมมอง ตรวจครบ 594 ชื่อเดิมและทดสอบ SLD เพิ่ม 79 รวม 673 ผ่าน ไม่มีข้าม ดู sld-recheck/current.xml และ audit.json การสลับประเภทโหลดใน PDF ถูกปฏิเสธ
- แยกรอบ zip-seeded ผ่าน 10/10 หลังเปิดการสร้างบทบาทในฐานทดสอบ ตรงกับ 9 กรณีที่เคยได้ HTTP 403 และกรณีตรวจสิทธิ์เชิงลบ cad_pair ผ่าน 2/2 และ panel-0049 ผ่าน 5/5 ทุกฐานทดสอบที่ใช้งานจบแล้ว ไม่มีผลผ่านชุด 300 พร้อมกันในซอร์สล่าสุด คง XML เดิมไว้
- ถัดไปเริ่มข้อ 28 และ 30 เทียบปริมาณกับรายการรอราคาและรุ่นราคาตาม Run เดียวกัน จากนั้นตรวจข้อ 27 จากข้อมูลแผ่นที่ขาด 9/10 และข้อ 37 เรื่องสิทธิ์ข้ามบัญชี ชุด T2 ยังไม่อนุมัติและยังต้องทวนอีกห้าหลัง ไม่มี stage, commit, push, deploy หรือแก้ Neon ในรอบนี้

[เปิด Handoff และรายการที่ต้องตรวจ](../../../src/docs/outputs/PHASE28I_T2_HANDOFF_20261213.md)

## 2026-12-13 01:05:44 ICT · ทวน ZIP ผ่าน 10 ข้อ และทวน Handoff เก่า

**ปิดผล 403 เฉพาะการทดสอบ ZIP ในเครื่อง** · บนฐาน f49d2c4 ใช้หลักฐานใน scratch/phase28i_1212_2348/ ฉบับนี้ใหม่กว่า local-test-status.json เวลา 00:50:36 และบัญชีเดิม 28 ไฟล์

- ตรวจรายชื่อ 10 ข้อตรงกับ final298.txt ครบทั้ง 9 ที่เคยได้ HTTP 403 ใน final298.xml และข้อห้ามเจ้าของบ้านเปิดชุดผู้รับเหมา ผ่าน 10 ไม่ข้าม ไม่มีข้อผิดพลาด ไฟล์ที่ตรวจ 1,118 รายการคงเดิม ดู zip-seeded/result.json และ zip0.xml, zip1.xml, zip2.xml ในโฟลเดอร์เดียวกัน
- ฐานทดสอบแยก 3 ฐาน schema 032 เริ่มต้นไม่มีบทบาท รันโดยกำหนด SCAFFOLD_SKIP_DB_SEED=0 ให้ seed_roles สร้าง Project Owner, Engineer, Contractor แล้วครบทุกฐาน คงสิทธิ์และการลงนามเดิม ปิดฐานชั่วคราวพอร์ต 56614 แล้ว ไม่ได้ตรวจเว็บจริง
- ตรวจไฟล์พิมพ์ T2 ตาม proof-print-29.json ขนาดและ SHA ตรง 38/38 ไฟล์ DXF ตรง 5/5 วงจร 11/11 ป้ายโหลดตรงทั้งผังและตาราง สูตรไฟฟ้ามีค่าบันทึก 22/22 ข้อ 34 ยังไม่ปิดทั้งระบบ
- รอบเดิม 594 ชื่อก่อนแก้ตัวตรวจ SLD ตรวจซ้ำแล้ว 591 ผ่าน 3 ไม่ผ่านเรื่องชื่อประเภทโหลด อ่าน brief-drift/current.xml และ audit.json ไฟล์ 3 จาก 8 เปลี่ยนจากรอบเก่า รอ cad_pair และตรวจซอร์สก่อนแก้ตัวอ่านสองตำแหน่ง ห้ามรวมผลเป็นชุดเดียวหรือขึ้น Cloud

[เปิด Handoff และรายการที่ต้องตรวจ](../../../src/docs/outputs/PHASE28I_T2_HANDOFF_20261213.md)

## 2026-12-13 00:53:35 ICT · ตรวจซ้ำไฟล์ที่ 29 และผล HTTP 403

**ยังไม่ผ่านและยังไม่ขึ้น Cloud** · ฐาน f49d2c4 บน codex/phase28-engineer-ready-cad · Run T2 ไทย 1a1b273d-1224-4a82-98c9-37079769ca67 ฉบับนี้ต่อจากบันทึก Obsidian เวลา 00:35:46

- ใน scratch/phase28i_1212_2348/ ใช้ checkpoint-29.json และ checkpoint-29.patch ที่ตรวจย้อนกับไฟล์จริงแล้ว ครบ 28 SHA เดิมและเพิ่ม test_phase27_electrical_models.py ที่ทดสอบ 5 ผ่านใน panel-0049/panel.xml และ Ruff ผ่าน ฐานแยก 56612 ปิดแล้ว ทดสอบเฉพาะส่วน ห้ามใช้แพตช์ซ้ำ
- ตรวจไฟล์ T2 ที่ issued/T2Thai/ ตรง 32 รายการ ชุดเจ้าของบ้าน 17 และวิศวกร 36 ตรงตาม manifest รวมการสร้างดัชนี A-00 เฉพาะผู้รับ ผู้รับเหมายังต้องลงนาม ช่องเปิด 15 ช่องมี 8 ประตู 6 หน้าต่างและ 1 ทางผ่าน ตรง CAD ทั้ง 15 ID แบบยังไม่ผ่าน 9/10 แผ่นและมี 19 เงื่อนไขกั้นส่งจริง
- all300.xml ผ่าน 289 ไม่ผ่าน 9 ผิดพลาดตอนเตรียมข้อมูล 2 เพราะซอร์สเปลี่ยนระหว่างรัน ส่วน final298.xml ผ่าน 289 ไม่ผ่าน 9 ที่ HTTP 403 เหมือนกัน ห้ามรวมจำนวน รอบ final2 ล้มโดยไม่มี XML ขณะประมวลผลโครงหลังคา ตรวจ cad_pair.log และ XML เพิ่มก่อนสรุป
- ถัดไปทวนการสร้างบทบาทในฐานทดสอบ ZIP โดยแยกฐานและเปิด seed_roles ตรวจสถานะ PostgreSQL 56599 ก่อนใช้ ห้ามลดสิทธิ์หรือข้ามการลงนาม ทะเบียนเดิมค้าง 37/40 รวม Critical 8 รายการ รอข้อมูล 12 ข้อ

[เปิด Handoff และรายการที่ต้องตรวจ](../../../src/docs/outputs/PHASE28I_T2_HANDOFF_20261213.md)

## 2026-12-13 00:50:36 ICT · สถานะทดสอบ T2 และไฟล์ส่งต่อ

- **FAIL — ยังไม่ส่งก่อสร้าง** · สาขา codex/phase28-engineer-ready-cad ฐาน f49d2c4 รอบ 1a1b273d-1224-4a82-98c9-37079769ca67 ขอบเขต 28 ไฟล์ ผลต่าง a3b187637a5f3204 รายไฟล์ดู scratch/phase28i_1212_2348/handoff-now.json
- all300 จบ 300 ข้อ ผิด 9 ขัดข้อง 2 ข้าม 0 · final298 กำลังตรวจ พบไม่ผ่านแล้ว 8 ข้อ · cad_pair กำลังตรวจ · PostgreSQL ทดสอบในเครื่องพอร์ต 56599 ทำงานอยู่ ตั้งให้ปิดเมื่อการทดสอบจบและไม่มีผู้ใช้อื่น ห้ามรวมผลข้ามชุดหรือใช้แทนการตรวจซอร์สหลังแก้ดัชนีทั้งหมด
- จุดเริ่มต่อ อ่านผลล้มเหลวใน scratch/phase28i_1212_2348/ ตรวจที่มาความผิดพลาดของชุดผู้รับและการสร้างแบบหลังคา คงข้อรอข้อมูลและการลงนามทั้งหมด

## 2026-12-13 00:35:46 ICT · สถานะทดสอบ T2 และไฟล์ส่งต่อ

- **FAIL — ยังไม่ส่งก่อสร้าง** · สาขา codex/phase28-engineer-ready-cad ฐาน f49d2c4 รอบ 1a1b273d-1224-4a82-98c9-37079769ca67 ขอบเขต 28 ไฟล์ ผลต่าง a3b187637a5f3204 รายไฟล์ดู scratch/phase28i_1212_2348/handoff-now.json
- all300 กำลังตรวจ · final298 กำลังตรวจ พบไม่ผ่านแล้ว 2 ข้อ · cad_pair กำลังตรวจ · PostgreSQL ทดสอบในเครื่องพอร์ต 56599 ทำงานอยู่ ตั้งให้ปิดเมื่อการทดสอบจบและไม่มีผู้ใช้อื่น ห้ามรวมผลข้ามชุดหรือใช้แทนการตรวจซอร์สหลังแก้ดัชนีทั้งหมด
- จุดเริ่มต่อ อ่านผลล้มเหลวใน scratch/phase28i_1212_2348/ ตรวจที่มาความผิดพลาดของชุดผู้รับและการสร้างแบบหลังคา คงข้อรอข้อมูลและการลงนามทั้งหมด
- ชุดล่าสุดที่ scratch/phase28i_1212_2348/issued/T2Thai/ เปิดชุดเจ้าของบ้าน 17 รายการ วิศวกร 36 รายการ ตรวจรอบ รหัสส่งออก ขนาดและแฮชในชุดตรงกัน ตรวจ DXF แยกครบ 5 ไฟล์ ชุดผู้รับเหมายังล็อกตามสิทธิ์
- เปิดดู A-000 หลังพิมพ์ซ้ำแล้ว ท้ายแผ่นแสดง 8 เรื่องตรงกับเนื้อหา ตรวจขนาดกระดาษ 38 แผ่นตรงทั้งหมด ไม่มีรายงานแทนฟอนต์ ทางไฟฟ้า E-101 เปิดซ้ำผ่านแล้ว ยังมีข้อมูลรายแผ่นไม่ผ่าน 9 จาก 10 รายการและ CTB คนละแฮช
- ชุดทดสอบ ZIP แยกของระบบพบ test_zip_opens ทั้ง owner และ engineer ไม่ผ่าน แม้ข้อมูลจำลองวิศวกรส่งออกครบ 32 รายการ ตรวจสาเหตุจากผล pytest เมื่อจบ งานตรวจคู่ CAD แยกรอบ final2 ออกด้วยรหัส 0xC0000005 ไม่มีผล XML จึงเริ่มตรวจซ้ำแบบไม่เปิดตัวจับสแตกใน cad_pair แยกจากรอบแรก
- ทะเบียน PHASE28I_ISSUE_REGISTER_20261212.md ปิดแล้ว 3 ข้อ แก้บางส่วน 16 ข้อ ทวนซ้ำ 7 ข้อ ต้องแก้ 2 ข้อ รอข้อมูล 12 ข้อ ยังค้าง 37 ข้อ ไม่มีการปิด Critical เพิ่ม รายละเอียดการแก้ดูบันทึก 00:30:32 ด้านล่าง

## 2026-12-13 00:30:32 ICT · อัปเดตด่วน T2 หลังแก้ CAD และเอกสารในเครื่อง

**FAIL — ยังไม่ผ่านส่งก่อสร้าง** · สิ่งที่แก้ลงไฟล์จริงแล้วและสิ่งที่ต้องทำต่อแยกไว้ด้านล่าง

- ทำงานที่ D:/Linux_Work/SCAFFOLD_canvas_detail สาขาเดิม codex/phase28-engineer-ready-cad ฐาน f49d2c4 ไม่มีสาขาหรือ worktree เพิ่ม ไม่มี commit, push, deploy หรือเขียน Neon
- ใช้ T2 จากข้อความไทยรอบเดียว 1a1b273d-1224-4a82-98c9-37079769ca67 เก็บผลส่งออกล่าสุดที่ scratch/phase28i_1212_2348/issued/T2Thai/ ตรวจเลขรอบและ SHA ครบ 32 ไฟล์ เลือกโฟลเดอร์นี้ก่อนโฟลเดอร์ตรวจระหว่างทาง
- แก้คำอธิบายตารางเหล็ก รายงานโครงสร้าง ประเภทโหลด SLD ตารางตู้ไฟ CAD และ Excel แบบรูปตัด ทะเบียนฝ้า E3 เลขอ้างอิงซ้ำและชื่อฝ้าโรงรถ ตัดรหัสภายในออกจากข้อความพิมพ์ที่พบ รักษารหัสกำกับในข้อมูลต้นทาง
- เปิดดูภาพพิมพ์แล้วพบตัวอักษรไทยใน E-602 ขาด จึงใช้ข้อความอังกฤษสำหรับตาราง CAD คงภาษาไทยใน Excel ตรวจภาพที่พิมพ์ซ้ำแล้ว แก้ A-000 ที่แจ้งไม่มีข้อมูลขาดทั้งที่รายการกลางหน้ามี 8 เรื่อง ผลใหม่รายการกำกับหน้าดัชนี A/E/P/S ตรงกับทะเบียน 8/6/4/1 เรื่อง
- แก้ตัวตรวจขนาดกระดาษ E-101 ให้ตรวจภาพรวม A2 1 ต่อ 75 คู่กับแบบขยาย 8 ห้อง 1 ต่อ 50 ตรวจรหัสห้อง ชั้น กรอบ และมาตราส่วน ปฏิเสธตัวอย่างผิด 14 กรณี AutoCAD Core 2026 เปิด บันทึก DWG และเปิดซ้ำผ่าน 4 หมวด แบบพื้นอีก 1 ไฟล์ตรวจ AUDIT ไม่พบข้อผิดพลาด รอบพิมพ์ล่าสุดมี 38/38 แผ่น ณ เวลาอัปเดต ที่ scratch/acceptance-runs/phase28i-t2-0028/fontplot/ ยังไม่รับรองรูปแบบเส้นเพราะ CTB เครื่องกับชุดส่งออกคนละแฮช
- **ข้อมูล CAD ผ่าน RCP-F1** · ไม่ผ่าน E-SLD, ROOF-PLAN, SITE-PLAN, SECTION-A-A, SECTION-B-B, ELEV-SOUTH, ELEV-NORTH, ELEV-WEST, ELEV-EAST ตามผลประเมินข้อมูลรายแผ่น 9 จาก 10 แผ่น ยังไม่ปิดข้อ 27 แม้เปิดไฟล์ได้
- ปร.4 แสดงเตือนผนัง 32 จาก 32 ช่วงยังไม่มีชนิด และแยกพื้นที่แบบหล่อฐานราก 8 ฐาน 12.180 ตร.ม. จากคานคอดินโดยไม่เพิ่มราคา ตรวจสูตร 481 สูตร ช่องเปิด 14 ช่อง วงจร 11 วงจร ท่อ 15 ช่วง ขาดระดับ 59 จุด ยอดเฉพาะ 56 รายการที่มีราคา 234,541.54 บาท จาก 77 รายการ อีก 21 รายการยังไม่อนุมัติราคา ไม่ใช้แทนงบทั้งหลัง
- ชุดเจ้าของบ้านและวิศวกรดาวน์โหลดได้ ชุดผู้รับเหมาถูกระงับตามสิทธิ์ 409 คงการยืนยันของวิศวกรไว้ ข้อ 6–8 ใช้วัสดุมาตรฐาน ราคาเมืองหลวงหรือบัญชีกลางก่อน ไม่ล็อกยี่ห้อ คงข้อที่ติดข้อมูล 12 ข้อ
- ผลทดสอบเฉพาะส่วน focused.xml ผ่าน 129 ก่อนแก้ดัชนีครั้งท้าย และ basis.xml ผ่าน 2 หลังแก้ ตรวจ Ruff, mypy 20 โมดูล และ git diff --check ผ่าน ห้ามบวกผลข้ามชุดหรืออ้างว่า 300 ผ่าน ชุดก่อนแก้ all300 พบข้อขัดข้องและผลไม่ผ่าน รอบแยก final298 ณ จุดนี้ 275 ผ่านตามบันทึก มี 1 ข้อผิด และ 0 ข้อขัดข้อง ชุด final2 ตรวจแบบหลังคาใช้เวลานาน ยังไม่มีผลสรุปทั้งชุด
- เก็บ SHA รายไฟล์ที่ scratch/phase28i_1212_2348/handoff-now.json ผลต่าง a3b187637a5f3204 รวม 28 ไฟล์ในขอบเขตตรวจ ได้แก่ run_native_autocad_gate.ps1, boq_generator.py, cad_package_contract.py, cad_truth_gate.py, discipline_dxf_package.py, dxf_section_elevation_views.py, electrical_model_proof.py, electrical_panel_presentation.py, electrical_panel_workbook.py, foundation_plan_generator.py, lighting_rcp_generator.py, load_combination_generator.py, owner_summary_generator.py, pump_calc_generator.py, schedule_generator.py, section_pdf_projection.py, site_plan_generator.py, sld_generator.py, structural_calc_generator.py, thai_boq_forms.py, validation_report_generator.py, test_batch_d_boq_formulas.py, report_panel_cad.py, test_phase28i_site_frontage.py, test_phase28_architectural_dxf_views.py, test_phase28_mep_dxf_mapper.py, test_generators.py, test_civil_v2_documents_readback.py
- งานต่อทันที ตรวจผลการทดสอบชุดใหญ่ ไล่สาเหตุ CAD และ ZIP อ่านภาพพิมพ์ที่แก้ซ้ำ ตรวจ SHA ชุดผู้รับและปิด PostgreSQL ทดสอบพอร์ต 56599 เมื่อจบ ระหว่างบันทึกยังมีงานทดสอบและฐานข้อมูลในเครื่องทำงานอยู่ ยังไม่รับรองวิศวกรรมและยังไม่ปิด Critical เพิ่ม

## 2026-12-13 00:18:05 ICT · ตรวจผลพิมพ์และแก้ตารางตู้ไฟ

- ใช้สาขาเดิม ฐาน f49d2c4 เฉพาะ T2 1a1b273d-1224-4a82-98c9-37079769ca67 ฐานทดสอบในเครื่องพอร์ต 56599 ยังเปิดอยู่ ไม่มีการเพิ่มสาขาหรือรอบออกแบบ
- พบตัวอักษรไทยขาดในภาพพิมพ์ตารางตู้ไฟ แม้ไม่มีรายงานการแทนฟอนต์ จึงปรับเฉพาะ CAD เป็นคำภาษาอังกฤษ เก็บคำไทยใน Excel ตรวจที่มาผ่านข้อมูลกำกับ แก้ทะเบียนฝ้า E3 ที่แสดงเลขอ้างอิงซ้ำและรหัสวัสดุโรงรถ แสดงสถานะรอข้อมูล เพิ่มคำเตือนงานก่อและพื้นที่แบบหล่อฐานรากตามผลหลักใน ปร.4 โดยไม่บวกยอดเงิน
- ตรวจภาพรวม 38 แผ่นชุดก่อนแก้ตัวอักษรที่ scratch/acceptance-runs/phase28i-t2-0007/fontplot/ ขนาดกระดาษครบ E-101 ยังติดเกณฑ์แผ่นภาพรวม A2 เครื่องใช้ตารางพิมพ์คนละแฮช ยังไม่อนุมัติ
- scratch/phase28i_1212_2348/progress2.json เก็บ SHA และผลต่าง eaef259e0d0cfb85 เปลี่ยน 24 ไฟล์ ได้แก่ boq_generator.py, cad_truth_gate.py, discipline_dxf_package.py, dxf_section_elevation_views.py, electrical_model_proof.py, electrical_panel_presentation.py, electrical_panel_workbook.py, foundation_plan_generator.py, lighting_rcp_generator.py, load_combination_generator.py, owner_summary_generator.py, pump_calc_generator.py, schedule_generator.py, section_pdf_projection.py, site_plan_generator.py, sld_generator.py, structural_calc_generator.py, thai_boq_forms.py, validation_report_generator.py, report_panel_cad.py, test_phase28i_site_frontage.py, test_phase28_mep_dxf_mapper.py, test_generators.py, test_civil_v2_documents_readback.py
- CAD ก่อนแก้การพิมพ์ 57 ผ่าน รอบตรวจหลังแก้ cad3 กำลังทดสอบ · เอกสารและปริมาณ boq4 กำลังทดสอบ · ชุดเดิม all300 กำลังทดสอบ เริ่มก่อนแก้ล่าสุด ไม่บวกจำนวนข้ามชุด ถัดไปตรวจผลส่งออกใหม่ที่ checked-api และพิมพ์ซ้ำด้วย AutoCAD ในเครื่อง ยังไม่ปิดรายการติดข้อมูล

## 2026-12-13 00:04:54 ICT · รอบแก้เอกสารและ CAD ในเครื่อง

- สาขาเดิม codex/phase28-engineer-ready-cad ฐาน f49d2c4 ไม่มีการเพิ่มสาขาและ worktree เว้นข้อที่ติดข้อมูล 12 ข้อไว้
- แก้การแสดงข้อความตารางเหล็ก ประเภทโหลด แรงแผ่นดินไหว วิธีคำนวณ ข้อมูลผู้รับรองและการพิมพ์รายงาน รวมการใช้คำสถานะตู้ไฟของ CAD กับ Excel แก้การแสดงทิศรูปตัด
- ทดสอบเอกสาร 44 ข้อผ่านหลังแก้ 4 กรณี รอบนี้ยังตรวจ CAD ต่อ ดูผลล่าสุดใน scratch/phase28i_1212_2348/ ไฟล์ mid.json เก็บ SHA รายไฟล์และผลต่าง a6ba4a7c2ba9418f รายชื่อ discipline_dxf_package.py, dxf_section_elevation_views.py, electrical_model_proof.py, electrical_panel_presentation.py, electrical_panel_workbook.py, foundation_plan_generator.py, load_combination_generator.py, owner_summary_generator.py, pump_calc_generator.py, schedule_generator.py, section_pdf_projection.py, site_plan_generator.py, sld_generator.py, structural_calc_generator.py, validation_report_generator.py, test_phase28i_site_frontage.py, test_phase28_mep_dxf_mapper.py, test_generators.py, test_civil_v2_documents_readback.py
- ชุดเก่า 850695eb-0cc6-46bb-8d1b-f5665cecc366 เท่านั้น เปิด AutoCAD Core 2026 ครบ 5 DXF อ่านภาพรวม 38 แผ่น พิมพ์ซ้ำด้วย Sarabun ของโครงการ ไม่มีการใช้ฟอนต์แทน ขนาดกระดาษตรง 38 แผ่น ไฟล์ CTB เครื่องคนละแฮช E-101 ไม่ผ่านสัญญาแผ่น A2 พิมพ์แยกเพื่อวิเคราะห์ใน scratch/acceptance-runs/phase28i-t2-2348/fontplot/
- หลังทวนชุดเก่าแล้วสร้าง T2 ใน PostgreSQL ทดสอบแยกเฉพาะเครื่องหนึ่งครั้ง หมายเลข 1a1b273d-1224-4a82-98c9-37079769ca67 ได้เอกสารชุดแรก 21 ไฟล์ ตรวจจาก exports.json ถัดไปออกไฟล์ที่เหลือจากหมายเลขนี้และตรวจซ้ำ PostgreSQL ทดสอบพอร์ต 56599 ยังทำงานอยู่ ไม่มีการแก้ Neon หรือส่งขึ้นระบบ

## 2026-12-12 23:46:00 ICT · ข้อ 34 · ตารางโหลด T2 ภาษาไทย · แก้บางส่วน

**ผ่านเฉพาะตารางโหลดและการทดสอบในเครื่อง** คงค้าง 37 จาก 40 ข้อ รวม Critical 8 ข้อ ยังใช้ก่อสร้างไม่ได้

- ทำต่อใน D:/Linux_Work/SCAFFOLD_canvas_detail สาขา codex/phase28-engineer-ready-cad ฐาน f49d2c4 คง 16 สาขาและ 8 worktree ไม่มี commit, push, deploy หรือการแก้ Neon
- ใช้ข้อมูลตรึง T2 ไทย 850695eb-0cc6-46bb-8d1b-f5665cecc366 เท่านั้น เทียบการส่งออกก่อนและหลังแก้บนฐานเดียวกัน แฮชโมเดลตรงกัน 66b95eb5968cf65d ไม่สร้างรอบออกแบบใหม่หรือทับเอกสารเดิม
- ตรวจ 702 เซลล์บน 8 ชีตที่แสดง ข้อความ NEED 36 → 0 และ profile_default 16 → 0 เก็บสถานะต้นทางในชีตซ่อน คงรหัส 11 วงจร สูตร 22 ช่องและตัวเลข 288 ค่า ค่าเดียวที่นำออกคือศูนย์ของเกณฑ์สามเฟสที่ใช้ไม่ได้กับบ้านเฟสเดียว
- แก้ COMPLIANCE B9 ถึง D9 จากผ่าน วัดได้ศูนย์ เกณฑ์ 15% เป็นไม่เกี่ยวข้อง ไม่มีค่าหรือเกณฑ์แสดง คงเกณฑ์สามเฟสเดิม ทดสอบก่อนแก้พบผลผ่านผิดจริง ไม่อนุมัติข้อมูลตู้ที่ยังขาด
- Excel 16 เปิดได้และพิมพ์ A3 ครบ 8 หน้า ตรวจข้อความที่เปลี่ยน 84 ช่องครบในหน้าพิมพ์ ผลทดสอบรุ่นสุดท้าย 256 ชื่อไม่ซ้ำ ผ่านครบ ไม่มีข้าม แบ่งชุดตาม tests.json ไม่บวกผลเดิม Ruff 5 ไฟล์ MyPy 3 โมดูล และ git diff --check ผ่าน งานทดสอบรอบนี้จบแล้ว
- ซอร์สและชุดทดสอบ 5 ไฟล์ เพิ่ม 169 ลบ 22 บรรทัด SHA-256 ย่อ electrical_panel_workbook.py cfc80793c2 · electrical_model_proof.py d7534b9200 · schedule_generator.py bf84b16685 · test_phase27_electrical_models.py 11fe1f86c2 · test_generators.py b8f9009980 ผลต่าง a2172888df281b3d
- หลักฐาน D:/Linux_Work/SCAFFOLD_canvas_detail/scratch/phase28i_1212_2325/accepted/ ดู T2-LOAD-SCHEDULE.xlsx และ PDF ที่พิมพ์จาก Excel พร้อม verified.json, print-check.json และ tests.json ใช้ชุดนี้แทนรอบระหว่างทาง
- ถัดไป ตรวจคำที่ผู้รับเห็นในเอกสาร Excel อื่น PDF และ ZIP แยกตามผู้รับ ตรวจเส้นทาง API และชุดเดิม 300 ข้อให้ครบในรุ่นเดียวกัน คงข้อรอคำตอบเดิม

## 2026-12-12 23:40:36 ICT · ข้อ 34 · ตรวจตารางโหลด T2 ระหว่างแก้

- ใช้ Canvas เดิม codex/phase28-engineer-ready-cad ฐาน f49d2c4 ไม่สร้างสาขา พื้นที่ทำงาน หรือรอบออกแบบเพิ่ม ไม่มีการแก้ราคาและฐานข้อมูล
- ทดสอบก่อนแก้ตก 3 ข้อ หลังแก้ผ่าน 3 ข้อ รอบก่อนแก้ท้ายหน้าพิมพ์ผ่าน 256 ข้อ ไม่นับซ้ำกับรอบที่กำลังทดสอบ รักษาสถานะรอวิศวกรและเก็บค่าเครื่องในข้อมูลกำกับ
- ใช้ T2 ไทย 850695eb-0cc6-46bb-8d1b-f5665cecc366 เทียบก่อนกับหลังแก้บนฐานเดียวกัน 702 เซลล์ ตัวเลข 289 ค่า สูตร 22 ช่องและ 11 วงจรตรงกัน ชุดก่อนเปลี่ยนชื่อตัวแปรพบข้อความภายในสองกลุ่มลดจาก 36 และ 16 เป็นศูนย์ทั้งคู่
- MyPy พบตัวแปรคอลัมน์ชนิดซ้ำ แก้ชื่อแล้วผ่าน 3 โมดูล Ruff ผ่าน 5 ไฟล์ กำลังทดสอบซอร์สหลังแก้และตรวจงานพิมพ์ Excel รอบสุดท้าย หลักฐาน scratch/phase28i_1212_2325/ ใช้ verified-tests.xml เมื่อจบ ห้ามรวมจำนวนกับ regression.xml หรือ final.xml
- ไฟล์และ SHA-256 ย่อ electrical_panel_workbook.py cfc80793c2 · electrical_model_proof.py d7534b9200 · schedule_generator.py 05d44ba8d0 · test_phase27_electrical_models.py 6534ba5203 · test_generators.py b8f9009980 ผลต่างโค้ด 8f4fa20ccaa89947
- ยังไม่ปิดข้อ 34 รอตรวจเอกสารอื่นและ ZIP คงค้าง 37 ข้อ

## 2026-12-12 22:50:41 ICT · ตรวจชุดบันทึก Canvas ก่อน commit

**PASS เฉพาะชุดทดสอบ 129 ข้อจาก 6 ไฟล์** ทุกข้อผ่าน ไม่มีข้ามใน 11.31 วินาที ทดสอบจากไฟล์ใน Git index โดยไม่รวมงาน MCP และไม่ใช้ฐานข้อมูลจริง ชุดนี้อาจซ้ำกับ 1,084 ข้อก่อนหน้า ห้ามบวกยอด
- รอบแรกผ่าน 128 ข้อ ตก 1 ข้อจากการนำเอกสารไปไม่ครบในโฟลเดอร์ทดสอบ เมื่อนำ `src/docs/price_material_central.md` จาก Git tree เดียวกันไปทดสอบซ้ำจึงผ่านครบ ไม่มีการเปลี่ยนข้อมูลราคา
- ตัดบรรทัดว่างท้ายแฟ้มทดสอบ coordination เพียงหนึ่งบรรทัด เทียบ AST ก่อนและหลังตรงกัน ตรวจ `git diff --cached --check` ผ่าน เก็บผล `canvas-recheck.xml` และรอบแรกไว้ในแฟ้มสำรอง
- ใช้ `codex/phase28-engineer-ready-cad` ภายใน Canvas หลักต่อได้โดยตรง สาขา Canvas เก่าทั้งสองอยู่ในประวัติฐานเดิมแล้ว ณ เวลาตรวจมี 16 สาขาในเครื่อง 9 สาขาที่ origin และ 8 worktree ไม่มีการสร้างหรือรวมสาขาคู่ขนานอื่น คงสถานะ FAIL สำหรับการก่อสร้าง

## 2026-12-12 22:48:24 ICT · Checkpoint Canvas · Phase 28I และ T2

**FAIL — ยังไม่อนุมัติแบบก่อสร้าง** งานปัจจุบันอยู่ใน Canvas หลัก `D:/Linux_Work/SCAFFOLD_canvas_detail` สาขา `codex/phase28-engineer-ready-cad` ต่อจาก `069fdff6ba14145368bdab12fc8c5606b6ae2668` ใช้สาขาเดิมและตรวจ Git ก่อนเริ่มงานต่อ ห้ามนำแพตช์รอบเก่ามาลงซ้ำ

- เก็บโค้ด ชุดทดสอบและข้อมูลราคา 86 ไฟล์ พร้อม STATE, CHECKPOINT, ดัชนีเอกสารและรายงาน 5 ฉบับ รวม 94 ไฟล์ แยกงาน MCP 3 ไฟล์ กราฟเอกสารเดิม 3 ไฟล์ และเอกสารส่งต่อผังบ้าน 4 ธ.ค. ออกจากชุดนี้
- ทวนแฮช 1,312 รายการของรอบ T2 ไทย `850695eb-0cc6-46bb-8d1b-f5665cecc366` ตรงกับหลักฐานเดิม การทดสอบก่อนบันทึกผ่าน 1,084 ข้อ ค้าง 53 ข้อ ทั้งสองจำนวนอ้างถึงสภาพแวดล้อมรอบก่อนหน้า
- คงสถานะ 37 ข้อเปิดจาก 40 ข้อ รวม Critical 8 ข้อ ตาม `src/docs/outputs/PHASE28I_ISSUE_REGISTER_20261212.md` การตรวจ IFC 15 แนวท่อและ 5 อุปกรณ์เป็นผัง X–Y เท่านั้น ผล Three.js ใช้ SwiftShader
- ค่าดิน 80 kPa และผนัง brick_plaster 150 มม. เป็นสมมติฐานสำหรับร่าง ตู้ LP-1 ต้องทวนค่าคำนวณ 50 A กับค่าเริ่มต้น 63 A และข้อมูลขาด 6 ค่า คงจุดท่อขาด Z 59 จุด ผนังขาดรหัส 32 ช่วง แบบเดิมตก 9 แผ่นและราคาไม่ครบ 21 รายการ งดแก้ข้อรอคำตอบ
- สำเนาก่อนบันทึก `pre-checkpoint.zip` และหลักฐาน `T2-evidence.zip` อยู่ที่ `D:/Linux_Work/SCAFFOLD_evidence_archive/phase28i-20261212-canvas-2245/` ตรวจความครบถ้วนแล้ว ตรวจหลักฐานการบันทึกและผลทดสอบแยกใน `receipt.json` หลังเสร็จงาน
- บันทึกในเครื่องเท่านั้น ไม่มีการแก้ฐานข้อมูล เผยแพร่ หรือ deploy ใช้รอบบันทึก 20 นาทีระหว่างทำงาน

## 2026-12-12 22:33:40 ICT · ส่งต่องานเก้าระบบ · IFC และการทดสอบ Viewer รอบ T2

**FAIL — คงข้อจำกัดการใช้ก่อสร้าง** ปิดอาการข้อมูลสุขาภิบาลไม่เข้ารายการ IFC และการขาดผลทดสอบ Three.js เฉพาะ T2 ในเครื่อง ทะเบียนรวม 40 ข้อค้าง 37 ข้อ รวม Critical 8 ข้อ ข้อ 08 และ 36 แก้บางส่วนตามขอบเขต
- เวลาเข้าไฟล์จริง 22:27:17 น. ฐาน Git 069fdff6ba14145368bdab12fc8c5606b6ae2668 ตรวจ 1,312 รายการ SHA-256 `7206500879a3bfd3f8b7f5b1f1242d7863b985bf6a969153edd485996612d4fc` แก้ 6 ไฟล์เดิม เพิ่มโมดูลและชุดทดสอบรวม 2 ไฟล์ เก็บต้นฉบับที่ D:/Linux_Work/SCAFFOLD/scratch/phase28i_1212_2207/backup/
- ทดสอบจริง 837 และ 247 รวม 1,084 รายชื่อไม่ซ้ำ ไม่มีข้ามหรือคำเตือนจาก pytest ผ่าน Ruff 8 ไฟล์ MyPy 5 โมดูล และ git diff --check ชุดเดิมคง 53 รายชื่อที่ยังไม่ได้รัน
- ทวน T2 ไทย 850695eb-0cc6-46bb-8d1b-f5665cecc366 ด้วยข้อมูลที่ตรึงไว้ ไม่ได้สร้าง DesignRun ใหม่หรือแก้ ZIP เดิม IFC4 ผ่านการตรวจ schema และ EXPRESS รหัสเดิม 439 ค่าคงอยู่ครบ เพิ่ม 15 แนวท่อและ 5 รายการอุปกรณ์ในผัง ตรวจครบ 59 จุด ไม่มีการเดา Z หรือสร้างปริมาตรจริงให้ชน
- เปิดตรวจ Three.js r180 และ Web-IFC 0.0.71 ด้วย SwiftShader เลือก 20 รหัสบนผังครบ ภาพตัดและเลือก 3D ใช้งานได้ ทดสอบ 90 เฟรม มัธยฐาน 48.45 ms และ P95 57.2 ms รวมเวลาอ่านพิกเซล ไม่รับรองผล GPU จริงหรือ Lapin
- หยุดเฉพาะส่วนที่รอคำตอบตามคำสั่งล่าสุด คงดินสมมติ ตู้ขาด 6 ค่า ระดับท่อขาด 59 จุด การชน ผนังขาดชนิด 32 ช่วง CAD ไม่ผ่าน 9 แผ่นและราคาไม่ครบ 21 แถว ไม่แตะ Neon, commit, push หรือ deploy
- รายงาน `D:/Linux_Work/SCAFFOLD_canvas_detail/src/docs/outputs/PHASE28I_T2_IFC_QA_20261212_2207.md` เปิดไฟล์ `D:/Linux_Work/SCAFFOLD_canvas_detail/scratch/p14-audit-1212/resume1212/T2-IFC-QA-2207/T2-IFC-Review.html` มี IFC ตรวจพิกัดและตาราง 20 แถวในแฟ้มเดียวกัน
- หลักฐาน `D:/Linux_Work/SCAFFOLD/scratch/phase28i_1212_2207/closed-software.json` การตรวจผ่าน API ใช้การจำลองอ่านข้อมูลรอบเดิมในหน่วยความจำ ถัดไปทวนฐานทดสอบจริงและปลายทางเมื่อพร้อม คงการอัปเดตทุก 20 นาทีระหว่างทำงาน

## 2026-12-12 22:26:30 ICT · รอบ 20 นาที · IFC และ Viewer

**FAIL — ยังไม่ผ่านเกณฑ์ก่อสร้าง** สถานะซอร์ส ณ เวลาตรวจ · ทดสอบในสำเนา รอผลรวมก่อนเข้าไฟล์จริง
- ประกอบข้อมูล T2 ไทยจากแผนผังและไฟล์คำนวณที่ตรวจแฮชตามรอบเดิม รหัส GUID ต้นทาง 439 ค่าคงเดิมทั้งชุด ตรวจด้วย IfcOpenShell พบแนวฉายท่อ 15 รายการ สุขภัณฑ์ 4 รายการ และจุดระบายน้ำพื้น 1 รายการ
- ตรวจตำแหน่ง X–Y ท่อ 59 จุด กรอบอุปกรณ์ 5 จุดตรงแบบ ไม่มีการกำหนด Z แทนข้อมูลขาด ห้ามสรุปเรื่องการชน 3 มิติ
- เปิดตรวจใน Three.js r180 กับ Web-IFC 0.0.71 ภายใน Chromium แบบ SwiftShader ตรวจรูปตัดและเลือก GUID ในผัง 20 รายการแล้ว ยังไม่รับรอง Lapin หรือเครื่องลูกข่าย
- CAD เดิมยังค้าง 9 แผ่น รอข้อมูลตู้ หลังคา เขตถนนและรายละเอียดช่องเปิด ไม่เปลี่ยนดิน ผนัง ระดับท่อหรือราคาอ้างอิงโดยคาดเดา
- หลักฐาน D:/Linux_Work/SCAFFOLD/scratch/phase28i_1212_2207/final-cand/ ตรวจผล full-cand.xml, full-real.xml และไฟล์ยืนยันซอร์สก่อนนำส่ง

## 2026-12-12 22:08:03 ICT · รอบติดตาม 9 ระบบ · ตรวจทุก 20 นาทีขณะทำงาน

**FAIL — แบบก่อสร้างยังไม่พร้อม** ตรวจซอร์สเริ่มงาน 1,310 ไฟล์ตรงกับรอบ 22:00 น. ฐาน Git 069fdff6ba14145368bdab12fc8c5606b6ae2668
- ตรึงข้อรอคำตอบตามทะเบียนข้อ 01, 03–07, 14, 17, 19 และข้อมูลราคา/วัสดุที่ยังไม่ยืนยัน ห้ามแทนค่าเอง
- ตรวจเส้นทางส่งออก IFC จากข้อมูลที่มีจริง เทียบหลักฐาน CAD คู่กับ PDF และตรวจหา Viewer ที่ตรงโครงการและรุ่น
- อ้างอิง T2 ไทย 850695eb-0cc6-46bb-8d1b-f5665cecc366 เก็บหลักฐานรอบนี้ที่ D:/Linux_Work/SCAFFOLD/scratch/phase28i_1212_2207 รักษาผลรอบก่อนแยกจากผลใหม่

## 2026-12-12 22:00:12 ICT · ส่งต่อหลังแก้ซอร์สและทวนแบบไฟฟ้า

**FAIL — ยังไม่พร้อมใช้ก่อสร้าง** ค้าง 37 ข้อ รวม Critical 8 ข้อ ปิดเฉพาะ 11, 38, 39
- ผลล่าสุดแทนผลระหว่างทางด้านล่าง ข้อ 09, 10, 18, 31, 32 แก้บางส่วน ข้อ 33 ตรวจเลขคณิตจากงานเดิม ข้อ 39 ทวนเพิ่มโดยแก้เครื่องหมาย async ของ test_design_runs.py เฉพาะชุด async
- ซอร์สจริง 10 ไฟล์เดิมและ 3 ไฟล์ทดสอบใหม่ ตรวจบัญชี 1,310 ไฟล์ SHA-256 `5df6ac1e884509da8c4647a321e66bef5082c4081f9d50e3e5e31eee88543587` ฐาน Git `069fdff6ba14145368bdab12fc8c5606b6ae2668`
- ผ่าน 967 ข้อไม่ซ้ำ ไม่มีข้ามหรือคำเตือนจาก pytest ชุดหลัก 720 บวก 247 จากชุดเดิม 300 ตรวจ Ruff 12 ไฟล์ MyPy 8 โมดูล และ git diff --check สำหรับซอร์สที่แก้ผ่าน
- เหลือ 53 ข้อใน gates-300.json ได้แก่ Brief ใช้ฐานทดสอบ 30, Excel และอุปกรณ์ 11, CAD คู่ PDF 2, ZIP 10 ห้ามนับผลเดิมมารวม ตรวจ T2 ใหม่ก่อนขยาย T1 และ T3–T6
- ข้อ 18 ป้ายและสัญลักษณ์ LP-1 ใช้แฮช Drawing Set เส้นด้านผนัง 36 เส้นต้องผูกกับวัตถุจริง ตรวจทวน 209 วัตถุในหน่วยความจำ ผ่านเฉพาะสัญญาข้อมูลไฟฟ้า ไม่แก้ ZIP ต้นฉบับ
- ไม่มีการสร้างรอบออกแบบใหม่ ฐานดินสมมติ ตู้ขาด 6 ค่า ขาดระดับท่อ 59 จุด CAD เดิมไม่ผ่าน 9 จาก 10 แผ่น ราคา T2 ไทย 249,644.85 บาทเฉพาะส่วนที่คิดได้ ยังมี 21 แถวรอราคาและงานก่อผนังที่ขาด
- ถัดไปทวนข้อ 12–14 และข้อ 27 พร้อมติดตามข้อมูลหน้างาน คงการกันค่าที่ยังไม่มีผู้ตรวจยืนยัน ห้ามนำไปอนุมัติก่อสร้าง
- รายงาน `D:/Linux_Work/SCAFFOLD_canvas_detail/src/docs/outputs/PHASE28I_BIM_AUDIT_20261212_2120.md` มีตาราง 40 ข้อและ 21 แถวรอราคา หลักฐาน `D:/Linux_Work/SCAFFOLD/scratch/phase28i_1212_2120/cad-landed.json` เก็บต้นฉบับใน backup/ ไม่มีการเขียน Neon, commit, push หรือ deploy

## 2026-12-12 21:49:45 ICT · รอบ 30 นาที · ข้อ 18 อยู่ระหว่างทดสอบ

**FAIL — ค้าง 37 ข้อ รวม Critical 8** ซอร์สใช้งานล่าสุดยังเป็นรอบ 695 ข้อ เก็บงาน CAD แยกในสำเนา
- ในชุดทดสอบเฉพาะ 14 กรณี ตรวจตู้จาก Drawing Set และตรวจเส้นบอกด้านผนังกับตำแหน่งอุปกรณ์ โดยยังตรวจข้อมูลวงจรของโหลดตามเดิม
- อ่าน T2 ไทยเดิม ตรวจหลักฐาน 60 รายการ พบข้อขัดข้องจริงที่ 3B3 และ 3B5 จากที่เคยแจ้ง 38 จุด เมื่อสร้างซ้ำเฉพาะ 59 สัญลักษณ์ 59 ป้าย 36 เส้น ร่วมกับอีก 55 วัตถุเดิม ผลตรวจเฉพาะกลุ่มไฟฟ้า 209 ชิ้นผ่าน ไม่ได้แก้ ZIP หรือล้างผลตรวจทั้งชุด
- หลักฐาน D:/Linux_Work/SCAFFOLD/scratch/phase28i_1212_2120/cad-probe.log และ cad-green.xml ถัดไปตรวจผลรวมและชนิดข้อมูลก่อนนำเข้าซอร์สจริง ไม่ปิดข้อ 18 จากการจำลองนี้

## 2026-12-12 21:43:23 ICT · ตรวจซอร์สจริงรอบไฟฟ้าและบัญชีราคา

**FAIL — ยังไม่พร้อมใช้ก่อสร้าง** ค้าง 37 ข้อ รวม Critical 8 ข้อ คงสถานะปิดเฉพาะ 11, 38, 39
- ปรับ 09, 10, 31, 32 บางส่วน ตรวจเลขคณิตข้อ 33 บนผลส่งออกเก่า ไม่มีการเขียน Neon, commit, push หรือ deploy
- ฐาน 069fdff6ba14145368bdab12fc8c5606b6ae2668 ตรวจ 1,309 ไฟล์ SHA256 `11344d9eb6b5df289040ca5bb284698fd4bce62a6a41170dc56810e2e92247e3` แก้จริง 7 ไฟล์เดิมและเพิ่มชุดทดสอบ 2 ไฟล์ ผ่าน 695/695 รวมชื่อเดิม 594 ข้อ ไม่ข้าม Ruff 8 ไฟล์ MyPy 6 ไฟล์และ git diff --check ผ่าน
- ใช้ Python 3.11.9 ทดสอบออฟไลน์ ไม่เปิดฐานข้อมูล ทวนโหลดจากข้อมูลตรึงของ T2 ไทย 850695eb-0cc6-46bb-8d1b-f5665cecc366 ทั้งโปรไฟล์เดิมกับสำเนา central.json กระแสเมนยังเป็น 46.95 A ตรวจครบ 11 วงจรที่นับได้
- คงยอด T2 ไทย 249,644.85 บาทเฉพาะส่วนมีราคา 56/77 แถว รออีก 21 แถว ไม่มีการสร้าง Run ใหม่ ยังไม่ได้รันชุด 300 ข้อที่รวม CAD และ ZIP บนซอร์สนี้
- หลักฐาน `D:/Linux_Work/SCAFFOLD/scratch/phase28i_1212_2120/` ดู landed.json, actual.xml, applied.json, rerun-t2.log, export-checks.json, catalog-ledger.csv และ boq-verified.json เก็บไฟล์ก่อนแก้ใน backup/
- ถัดไป ตรวจข้อ 18 แยกเส้นด้านผนัง ตู้ LP-1 และวงจร พร้อมทดสอบลิงก์ขาด รอข้อมูลดิน ตู้ และระดับท่อ

## 2026-12-12 21:21:23 ICT · เริ่มตรวจซ้ำ 09 / 10 / 31 / 32

**FAIL — ยังไม่พร้อมก่อสร้าง** ค้าง 37 ข้อ รวม Critical 8 ข้อ ห้ามใช้เอกสารเดิมรับรองซอร์สใหม่
- ตรวจซอร์สก่อนแก้ใน SCAFFOLD_canvas_detail ที่ฐาน 069fdff6 ครบ 1,307 แฮช ตรงหลักฐานรอบ 19:55 น. ตรวจไฟล์ T2 ไทย 850695eb-0cc6-46bb-8d1b-f5665cecc366 ตรงรายการและแฮช 32/32 ไฟล์ รุ่นก่อนแก้
- พบ C-09 และ C-10 ใน calc-local.json ฝั่ง HVAC ใช้ 220 V ได้ 4.81 A แต่ฝั่งไฟฟ้าใช้ 230 V ได้ 4.60 A ที่ 900 W, PF 0.85 สองห้อง ต้องรวมที่มาค่าและทดสอบเมื่อค่าในโปรไฟล์ขัดกัน
- ขั้นต่อไป ทดสอบกรณีผิดก่อนแก้ ตรวจการส่งคำถามให้วิศวกรและการจัดกลุ่มราคา ใช้หลักฐานใน `D:/Linux_Work/SCAFFOLD/scratch/phase28i_1212_2120/` ไม่แก้ Neon และไม่ถือว่าได้ลงนาม

<!-- LOCAL PROFILE 1212 -->
## Phase 28I · 2026-12-12 19:55 ICT · ปิด 11 · แก้ 09 และ 20 บางส่วน

**FAIL — ยังไม่พร้อมก่อสร้าง** ปิดสะสม 11, 38, 39 ค้าง 37 ข้อ รวม Critical 8 ข้อ อัปเดตทะเบียนและ Obsidian Handoff
- ฐาน 069fdff6ba14145368bdab12fc8c5606b6ae2668 · ซอร์ส 1,307 รายการ SHA256 c5fb3e8aaf11828601d8035b0cc3a5eca2ae05c94516ea7372ee59b7b11a4fd5
- เปลี่ยน residential_defaults.py, brief_contract.py, spec_compiler.py, runtime_spec.py, mep_design_basis.py, orchestrator.py, test_runtime_spec.py, test_orchestrator.py รวมไฟล์ใหม่ src/shared/residential_defaults.py ต้องนำไปด้วยเมื่อจัดชุดซอร์ส
- หลักฐาน D:/Linux_Work/SCAFFOLD/scratch/t2_1212_1945/scratch/ ดู approved-source.diff, live-defaults.csv และ landed.json SHA256 ffdf895b3485bf95cfc676cc353a15c8e62009c96312d8a51d2f5d8e7f112acd ทะเบียน SHA256 c7f18c3a4d29bc37bbfce9e7050cdad7e7f7d6d1d0013893dc1024f03ba9134d
- ก่อนแก้ตก 17 จาก 52 ข้อเฉพาะจุดและพบกรณีแอร์ขาดข้อมูลห้องในชุดเดิม สำเนารอบแรกตก 16 จาก 591 ข้อ รวมทรัพยากรทดสอบไม่ครบและรูปแบบสเปกไม่ตรงเดิม แก้แล้วโดยคงรูปแบบเดิมและแยกกรณีทดสอบแอร์
- ไฟล์จริงผ่าน 594/594 รวมรายชื่อเดิม 519 ข้อ ตรวจ MyPy 6 โมดูลและ Ruff 8 ไฟล์ ไม่มีการทดสอบค้าง ไม่สร้าง Run หรือฐานข้อมูลใหม่ อ่าน Neon อย่างเดียว ไม่ commit, push หรือ deploy
- T2 ไทย 850695eb-0cc6-46bb-8d1b-f5665cecc366 และชุด 300 ข้อเป็นผลรุ่นก่อน ตรวจซ้ำก่อนส่งแบบ
- ถัดไปข้อ 09 ตรวจแรงดัน 220/230 และจำนวนตัวนำในโปรไฟล์ 2026-v1 แล้วทวน 10, 31, 32 คงรอผลดิน ตู้ไฟ ระดับท่อ และราคาตรงสเปก

<!-- LOCAL LOT AND QA 1212 -->
## Phase 28I · 2026-12-12 19:42 ICT · ปิด 38 และ 39 · แก้ 12 บางส่วน

**FAIL — ยังไม่พร้อมก่อสร้าง** ค้าง 38 จาก 40 ข้อ รวม Critical 8 ข้อ ทะเบียน PHASE28I_ISSUE_REGISTER_20261212.md และ Obsidian Handoff อัปเดตตรงกัน
- ฐาน 069fdff6ba14145368bdab12fc8c5606b6ae2668 · ไม่ commit, push หรือ deploy ไม่เขียน Neon ไม่มีฐานทดสอบหรือชุดทดสอบรันค้างในงานนี้
- แก้ brief_materialization.py, test_runtime_spec.py, site_dimensions.py, brief_contract.py, spec_compiler.py, conversation_state.py, spec_service.py, test_phase28i_site_validation_workflow.py รักษางานเดิม ตรวจ 1,306 แฮช ชุดซอร์ส SHA256 9069d356e18d716a12ef6cd47d316786d68e3f2e4637103e9debb9eb8eeb941c
- หลักฐาน D:/Linux_Work/SCAFFOLD/scratch/t2_1212_1931/scratch/ ดู approved-source.diff และ landed.json SHA256 de11b2069ff83774cf349cf8fdaed9b39dcc49fbaa50e1e0da828a939de515db ทะเบียน SHA256 bd6813193114dca4d57fd7f1fac092aa8648c7fba21bd3da653f344945e8bef2
- ก่อนแก้ MyPy 4 จุด คำเตือนทำให้ตก 2 ข้อ ชุดพื้นที่เริ่มต้นตก 4 ข้อ หลังแก้ไฟล์จริงผ่าน 519/519 รวม 326 ข้อเดิม ตรวจ MyPy 8 โมดูลและ Ruff 8 ไฟล์ผ่าน ไม่มีข้อข้ามหรือคำเตือน pytest
- ไม่สร้าง Design Run ใหม่ T2 ไทย 850695eb-0cc6-46bb-8d1b-f5665cecc366 และผล 300 ข้อเป็นหลักฐานรุ่นก่อนเท่านั้น
- ต่อข้อ 09 ตรวจค่ากลางและแหล่งที่มาของเฮดปั๊ม 25 กับ 20 ม. ข้อ 12 ทวนทิศหน้าอาคาร ถนนและเหนือจริง แล้วทวนแบบและชุด 300 ข้อบนรุ่นส่งตรวจ ยังขาดผลดิน ข้อมูลตู้ไฟ ระดับท่อ และราคาตรงสเปก

<!-- T2 THAI LIVE 1919 -->
## Phase 28I · 2026-12-12 19:19 ICT · ผลรอบสุดท้ายในเครื่อง

**FAIL — แบบ T2 ยังไม่พร้อมก่อสร้าง** ใช้ทะเบียนกลาง [PHASE28I_ISSUE_REGISTER_20261212.md](D:/Linux_Work/SCAFFOLD_canvas_detail/src/docs/outputs/PHASE28I_ISSUE_REGISTER_20261212.md) ที่ src/docs/outputs/ เป็นจุดวางแผนต่อ SHA256 0c616b5c3fd89723ba99e7fe6febcbf97c8af202e8ddf47f852bcc2ee31df1b0 ตรวจ 40 ข้อไม่ซ้ำ แบ่ง Critical 8, Major 30, Minor 2 มีทั้งงานค้างและงานรอตรวจซ้ำ เริ่มจากที่มาค่าวิศวกรรมและขอหลักฐานหน้างานพร้อมกัน
ทดสอบชุดเดิมผ่าน 300/300 ข้อตามรายชื่อ ไม่ซ้ำ ตรวจฐานจริงอีกชุด 326 ผ่าน 4 คำเตือน ไม่รวมจำนวนสองชุด MyPy ยังมีข้อเดิม 4 จุด ตรวจ 32 ไฟล์และแฮชซอร์ส 1,306 รายการแล้ว ผลจับคู่ CAD ยัง FAIL ฐานทดสอบชั่วคราว 56599 ปิดแล้ว ไม่มี pytest ของรอบนี้ค้าง ไม่มีการแก้ Neon หรือเผยแพร่ระบบ

ฐาน 069fdff6ba14 · Run 850695eb-0cc6-46bb-8d1b-f5665cecc366 เท่านั้น ไม่มีการเปลี่ยนซอร์สเพิ่มหลัง 18:39 น. รายการส่วนต่าง 5 ไฟล์และ SHA256 อยู่ D:/Linux_Work/SCAFFOLD/scratch/t2_1212_1814/scratch/landed-t2.json ใช้ verify_t2.py ในโฟลเดอร์เดียวกันเพื่อตรวจซ้ำแบบอ่านอย่างเดียว ไม่ลงแพตช์เก่าซ้ำ

<!-- T2 THAI LIVE 1905 -->
## Phase 28I · 2026-12-12 19:05 ICT · ติดตามผลในเครื่อง

สถานะ FAIL สำหรับก่อสร้าง ผลตรวจชื่อข้อสอบชุดเดิมผ่าน 293/300 ข้อ รวม CAD 2 และ ZIP กลุ่มแรก 3 ข้อ เหลือ ZIP อีก 7 ข้อ กำลังรัน pytest และ PostgreSQL เฉพาะเครื่อง 56599 ติดตามผลจาก reg300_zip*.xml และปิดฐานชั่วคราวหลังเสร็จ
ทิศทางงานต่อไปตามคำขอคือใช้ค่าตั้งต้นทางวิศวกรรมเมื่อเปิดแบบร่าง แยกข้อเท็จจริงหน้างานออกจากค่าคำนวณและการรับรอง ไม่ให้ลูกค้าอนุมัติสมมติฐานแทนวิศวกร ตรวจ Neon แบบอ่านอย่างเดียวพบ bim.default_values 293 แถว กำกับเฉพาะวิศวกร 98 แถว โปรไฟล์ 2026-v1 ของ T2 และ Neon ให้เฮดปั๊ม 20 เมตร แต่ src/ai/rag/brief_contract.py ฟังก์ชัน _baseline_defaults ยังระบุ 25 เมตร ส่วนข้อมูลโปรไฟล์ไฟฟ้าในเครื่องและ Neon มีชื่อฟิลด์ต่างกัน ต้องตรวจการแปลงและจัดแหล่งค่ากลางก่อนเปิดใช้ ยังไม่ได้เปลี่ยนนโยบายหรือลงข้อมูลบน Neon

ฐาน 069fdff6ba14 · Run 850695eb-0cc6-46bb-8d1b-f5665cecc366 เท่านั้น ไม่มีการเปลี่ยนซอร์สเพิ่มหลัง 18:39 น. รายการส่วนต่าง 5 ไฟล์และ SHA256 อยู่ D:/Linux_Work/SCAFFOLD/scratch/t2_1212_1814/scratch/landed-t2.json ใช้ verify_t2.py ในโฟลเดอร์เดียวกันเพื่อตรวจซ้ำแบบอ่านอย่างเดียว ไม่ลงแพตช์เก่าซ้ำ

<!-- T2 THAI LIVE 1852 -->
## Phase 28I · 2026-12-12 18:52 ICT · ติดตามผลในเครื่อง

ผลรวมงานออกแบบยัง FAIL แม้ฟิลด์ 16/16 รักษาค่าที่กรอกและชุดทดสอบซอร์สจริงผ่าน 326 ข้อ หลักฐานชุดเดิมยืนยันรายชื่อ 288/300 ข้อแล้ว กำลังรอ CAD และ ZIP ใน pytest ชุด reg300 ฐาน PostgreSQL ในเครื่อง 56599 ยังเปิดอยู่ ห้ามสร้าง Run ใหม่
ผลตรวจแบบ PDF คู่กับ DXF ที่ thai_run/T2Thai/paired-check.json พบ 9 แผ่นขาดข้อมูล และตัวตรวจวงจรแจ้ง 38 วัตถุ ตรวจย้อน xdata-audit.json แล้ว 36 เส้นเชื่อมอุปกรณ์และผนังตรงทั้งตำแหน่งและรหัส อีก 2 เป็นสัญลักษณ์และป้าย LP-1 ที่ไม่มีแฮชต้นทาง ห้ามแต่งวงจรให้ตู้หรือปรับลดเกณฑ์ ขั้นต่อไปตรวจชื่อข้อสอบหลังจบ CAD และ ZIP แยกจากความพร้อมก่อสร้าง

ฐาน 069fdff6ba14 · Run 850695eb-0cc6-46bb-8d1b-f5665cecc366 เท่านั้น ไม่มีการเปลี่ยนซอร์สเพิ่มหลัง 18:39 น. รายการส่วนต่าง 5 ไฟล์และ SHA256 อยู่ D:/Linux_Work/SCAFFOLD/scratch/t2_1212_1814/scratch/landed-t2.json ใช้ verify_t2.py ในโฟลเดอร์เดียวกันเพื่อตรวจซ้ำแบบอ่านอย่างเดียว ไม่ลงแพตช์เก่าซ้ำ

<!-- T2 THAI LIVE 1839 -->
## Phase 28I · 2026-12-12 18:39 ICT · ลงไฟล์จริงแล้ว

**FAIL — แบบก่อสร้างยังไม่ผ่าน** บนฐาน 069fdff6ba14 ลงเฉพาะส่วนต่าง T2 จำนวน 5 ไฟล์จากชุดก่อนหน้าแล้ว ห้ามลง CLOSEOUT.patch หรือ t2-delta.patch ซ้ำ ห้ามใช้ผลชุด T1–T6 เดิมร่วมรับรอง Run นี้
หลักฐานรอบนี้อยู่ D:/Linux_Work/SCAFFOLD/scratch/t2_1212_1814/scratch/ ดู landed-t2.json สำหรับ SHA256 ต้นทางและปลายทางทั้ง 5 ไฟล์ เทียบ 1,306 แฮชทุกไฟล์กับชุดทดสอบตรงกันทั้งหมด ไม่แก้ใบรับรองเดิม verify_handoff.py ใช้ได้เฉพาะฐานเดิม
แก้ brief_contract.py 3b3a3ee503fb อ่านจำนวนภาษาไทยและงบบาท, runtime_spec.py 6a89fde7431f แยกที่มาและตรวจค่าขัดแย้ง, design_runs.py cefd3e450ee6 ใช้งบเดียวกัน, brief_materialization.py 24463b686f10 ใช้ที่มาหลังคาร่วมกัน, test_runtime_spec.py 8d377e0191d4 เพิ่มการถดถอย รวม 326 ผ่านจากไฟล์จริงใน live.xml มีคำเตือน 4 รายการ Ruff และ git diff --check ผ่าน MyPy ยังมี 4 ข้อเดิมใน brief_materialization.py เทียบ mypy_pre.log กับ mypy.log
Run ภาษาไทย 850695eb-0cc6-46bb-8d1b-f5665cecc366 อยู่ thai_run/T2Thai ใช้ข้อความแรก 1 ชั้น 3 คน 1 คัน 1,800,000 บาท จั่ว 25 องศา 32 ไฟล์ PDF/A-2b 19 ผ่าน 43 หน้า แฟ้มเจ้าของบ้าน 17 รายการ วิศวกร 36 รายการ ตรวจแฮชตรง ผู้รับเหมาล็อก 409 ไม่มีลายเซ็น ไม่ข้ามขั้น ตรวจ 481 สูตร 14 ประตูหน้าต่าง 1 ช่องจอดรถแยกจากบานจริง สร้าง IFC จากข้อมูลเดิมตรงทุกไบต์
Neon อ่านอย่างเดียว ราคาเบื้องต้น 56 แถว 18 รหัสตรงกับบัญชี 68 รายการ รวมต้นทุนตรงเฉพาะมีราคา 234,541.54 บาท อีก 21 แถวไม่รวม บัญชีกระทรวงพาณิชย์หน่วยต่าง 46 รายการ ไม่ได้ใช้กับ T2
คงสถานะดินสมมติ ตู้ไฟขาดข้อมูล ท่อ 15 ช่วงขาดระดับ 59 จุด IFC ไม่มีท่อและสุขภัณฑ์ DXF เปิดได้ 5 ไฟล์ 9 ใน 10 แผ่นยังไม่ผ่านเกณฑ์ข้อมูลตรงกับกลุ่ม T2 เดิม
กำลังรัน PostgreSQL เฉพาะเครื่อง 56599 และ pytest ชุดเดิม 300 ข้อ ผ่าน 260 และ 28 คนละรายการ หลังเตรียมโครงสร้างฐานทดสอบใหม่ รอบแรก 111 ข้อติดตารางสิทธิ์ที่ยังไม่สร้าง ตรวจ CAD และ ZIP ต่อโดยอ่าน reg300_*.xml รวมกับ migrated_fast.xml เท่านั้น ตรวจ paired-check.json ก่อนปิดงาน

<!-- T2 THAI LOCAL 1814 -->
## Phase 28I · 2026-12-12 18:27 ICT · ทดสอบในเครื่อง

ฐาน 069fdff6ba14 ตรวจ verify_handoff ก่อนแก้ครบ 1,306 แฮช 90 ไฟล์ ผลเดิม T2 15c7c040-b7fe-48b5-b061-f8edeced8f8f แยกจากงานใหม่ ห้ามลงแพตช์เก่าซ้ำ
สำเนาทดสอบ D:/Linux_Work/SCAFFOLD/scratch/t2_1212_1814 มีส่วนต่าง 5 ไฟล์ SHA256 ย่อ brief_contract.py 3b3a3ee503fb, runtime_spec.py 6a89fde7431f, brief_materialization.py 24463b686f10, design_runs.py cefd3e450ee6, test_runtime_spec.py 8d377e0191d4 ยังไม่ลงซอร์สหลัก
พบข้อผิดพลาดก่อนแก้ 12 กรณี รอบเฉพาะจุดแรกผ่าน 31 ข้อ ต่อมาเพิ่มการตรวจหลังคา รอบรวมขาดฟอนต์และโปรไฟล์สี 12 ข้อ นำทรัพยากรต้นฉบับมาทดสอบซ้ำแล้ว Ruff ผ่าน
กำลังรัน PostgreSQL ในเครื่อง 56599, pytest และส่งออกภาษาไทยจาก Run 850695eb-0cc6-46bb-8d1b-f5665cecc366 ที่ scratch/thai_run/T2Thai ในสำเนาทดสอบ ตรวจไฟล์จาก Run นี้เท่านั้น ขั้นต่อไปตรวจราคากับปริมาณ การเปิดไฟล์ และผลทดสอบก่อนลงไฟล์จริง

<!-- BEGIN LOCAL CLOSEOUT 28I -->
## Phase 28I · 2026-12-12 18:14:04 ICT · codex/phase28-engineer-ready-cad

**FAIL — ไม่ผ่าน ต้องแก้ไขก่อนก่อสร้าง** · ผ่านเฉพาะการออกแบบร่างในเครื่อง T1–T6 จำนวน 90/90 ไฟล์ สถานะส่งต่อ 15 ไฟล์แก้จริง ฐาน 069fdff ใช้ `scratch/p14-audit-1212/resume1212/closeout/issuechecked/` เท่านั้นสำหรับ 15 ไฟล์ต่อหลัง ทดสอบเสร็จและหยุด PostgreSQL ชั่วคราวแล้ว ห้าม apply patch ซ้ำ ขั้นแรกจากราก repo ใช้ `& ./scratch/tooling/phase28i-ci312/Scripts/python.exe -B ./scratch/p14-audit-1212/resume1212/closeout/verify_handoff.py` ตรวจแฮชแบบอ่านอย่างเดียว

### จุดเริ่มงานต่อโดยไม่ซ้ำ

1. อ่าน AGENTS.md และ .planning/STATE.md ตรวจ git status ก่อนแก้ ยึด working tree เดิม [ผลต่าง 15 ไฟล์](closeout/CLOSEOUT.patch) สำหรับอ่านเท่านั้น SHA-256 681555becabecbd75781b35fd08086c4d4ac24da0badc192fef9654e17df6f48 เทียบ [แฮชก่อนและหลัง](closeout/landed.json) ห้ามคัดลอก stage/brief/site/original ทับซอร์ส อัปเดตทั้งสองจุดทุก 15 นาทีขณะทำงาน ไม่มี commit, push หรือ deploy
2. [ผลตรวจส่งต่อ](closeout/handoff-verification.log) ทวนแฮช 1,306 รายการ [ทะเบียนล่าสุด](closeout/crosscheck-checked.json) ผูก Run กับไฟล์ อ้างเฉพาะ issuechecked สำหรับ API รอบล่าสุด ใช้ ordered/ เฉพาะประวัติและ CAD รุ่นเดิมเท่านั้น ห้ามรวมจำนวนคนละ Run ห้ามใช้ issuebrief, issuefit, issueclose หรือ issuetakeoff แทนชุดปัจจุบัน
3. [ชุดแรก](closeout/suite1/verified.json) 300/300 ก่อนปรับรอบสอง [รอบสอง](closeout/suite2/verified.json) 288/288 ไม่รวม 2 CAD และ 10 ZIP หลังลง 13 ไฟล์ รอบสุดท้ายแก้ที่มา setback และทดสอบ [312/312](closeout/last.xml) ใน 11 โมดูลหลังลงครบ 15 ไฟล์ มี 4 คำเตือน datetime.utcnow ไม่รวมผลซ้ำ ไม่อ้างว่าทดสอบชุด 300 ใหม่ทั้งหมดบนซอร์สสุดท้าย Ruff ผ่าน mypy ผ่าน 9 ไฟล์ backend และ 1 โมดูล AI ตรวจ diff และ reverse check ผ่าน
4. แก้การอ่านจำนวนคนและที่จอดจาก program.occupant_count และ program.parking_count รวมค่าศูนย์ของที่จอด รักษาคีย์เก่าและป้องกันค่า explicit ขัดกันใน runtime_spec.py แก้ spec_compiler.py ให้ระยะร่น code_calculated เป็น inferred ทดสอบไทยและอังกฤษ ไม่ตัดขั้นยืนยันเมื่อระบบร้องขอ
5. STR แก้ profile_v2 และ combined_footing รักษาที่มาดิน 58 ฐานรวม CF1/CF2 ของ T3 ทั้งหมดยังใช้สมมติฐาน ELE ใช้เสาตามชั้นใน electrical_placement_model และ mep_materializer PLU แก้การอ่านระดับใน sanitary_route_model และสถานะระยะใน design_runs / boq_generator ท่อสัญลักษณ์ 15 ช่วงไม่ลงความยาวใน BOQ แก้ pipe_layout_generator และตัวตรวจ post_test_oracles ทวน [17/17 กรอบ](closeout/issuechecked-metrics.json) สัดส่วน 16.77–34.27% ตรวจสเกลบาร์และเส้นไม่ถูกตัด
6. รุ่นล่าสุด [PDF/A-2b](closeout/pdfa-checked.json) 30/30, Excel 54 เล่ม, IFC 6 ไฟล์ เปิดอ่านข้ามระบบ 112 ประตูหน้าต่าง 96 วงจร 3,748 สูตรตรงค่าบันทึก ปร.4 รวม 658 แถว รอราคา 174 แถว ไม่มี DXF ใหม่ ไม่มีการรับรอง Three.js, clearance หรือความครบทั้งโครงการ
7. **T2 ล่าสุด** Run 15c7c040-b7fe-48b5-b061-f8edeced8f8f ได้ Spec ครั้งแรกจาก Brief ภาษาอังกฤษ 3 คน 1 คัน 600 ลิตร/วัน ปริมาตรสำรอง 720 ลิตร ถังที่ระบบเสนอ 1,000 ลิตร มี 77 แถว ราคาจริงในความหมายของยอดที่ไฟล์บันทึกไว้ 56 แถว ต้นทุนตรง 234,541.54 บาทก่อนคิด VAT เพิ่ม ไม่ใช่ยอดทั้งหลัง อีก 21 แถวมี [แหล่งเปรียบเทียบ](closeout/reference-T2.json) ผ่าน allowances.py + benchmark-th.json เท่านั้น 12 แถวต่างสเปก คง UNPRICED ทั้ง 21 ไม่ได้ผูกฟังก์ชันนี้กับหน้าเว็บหรือเพิ่มยอด ใช้ T2-Review.md และ T2-Preliminary.zip ที่ส่งแล้ว
8. **ทำต่อเฉพาะงานค้าง** ตรวจผลดินจริง ระดับ ขนาดและช่องตู้ LP-1 ระดับท่อ 165 ช่วง ขาด Z 636 จุด รวม 45 บนเส้นสัญลักษณ์ที่ต้องแทนด้วยแนวจริง IFC ที่ตรวจยังไม่มี IFCPIPESEGMENT/IFCSANITARYTERMINAL ตรวจชนหลังมีข้อมูล ค้าง CAD 54/70 แผ่นของชุดเดิมและราคาตามสเปก 174 แถว ทวนทั้งชุดใน Run เดียวกันเมื่อมีต้นทางใหม่ ไม่ถือว่าเป็นผลตรวจรับวิศวกรรม ห้ามเปลี่ยนสถานะเพราะมีเพียงราคาเทียบ

### ประวัติรอบก่อนหน้า

[สถานะโครงการ](../../../.planning/STATE.md) · [ประวัติส่งต่อ](closeout/handoff.json)
<!-- END LOCAL CLOSEOUT 28I -->

**ผ่านเฉพาะลำดับพิมพ์ BOQ ในเครื่อง** แก้ใน working tree แล้ว ตรวจแบบพิมพ์สองรอบครบ 60 เล่ม ไม่มีผลต่างในข้อมูลและสูตรของ ปร.4 กับ ปร.5 ตั้งแต่แถว 6 ลงไป
**BLOCKED — การรับรองเพื่อก่อสร้าง** ยังขาดข้อมูลระดับ ต้นทางแผ่นงาน ราคาตามสเปก และผลทดสอบดิน ห้ามใช้ยอดด้านล่างเป็นราคาทั้งหลัง

## 1. จุดรับช่วงและขอบเขต

- โครงการ `D:/Linux_Work/SCAFFOLD_canvas_detail` สาขา `codex/phase28-engineer-ready-cad` ฐาน `069fdff6ba14145368bdab12fc8c5606b6ae2668` งานปัจจุบันยังไม่ stage, commit, push หรือ deploy
- อ่าน [AGENTS.md](../../../AGENTS.md), [STATE.md](../../../.planning/STATE.md), [ROADMAP.md](../../../.planning/ROADMAP.md), [28I-PLAN.md](../../../.planning/phases/28-engineer-ready-cad-cross-artifact/28I-PLAN.md), [BIM Native](../../../src/docs/SCAFFOLD_BIM_NATIVE_SOURCE_OF_TRUTH.md), [การตรวจเอกสาร](../../../src/docs/50_LLM_WIKI/CAD_DOCUMENT_SKILL_ROUTING.md), [เกณฑ์การส่งตรวจ](../../../src/docs/governance/REVIEW_PACKET_CONTRACT.md), [เกณฑ์ Live](../../../src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md) และ [Walkthrough เดิม](../../../src/docs/outputs/PHASE28I_PHASE_1_4_WALKTHROUGH_20261212.md) ควบคู่กับ checkpoint นี้
- [ผลต่างเฉพาะรอบนี้](ordered/Phase28I-BOQ.patch) ใช้เทียบงานเท่านั้น **แก้ลงไฟล์จริงแล้ว ห้าม apply ซ้ำหรือคัดลอก candidateBoq ทับ** ระวังไฟล์ทดสอบเดิมยังเป็น untracked จึงมองไม่เห็นด้วย `git diff` ปกติ [SHA ก่อนและหลัง](ordered/targets.json)
- [ทะเบียนหลักฐาน](ordered/evidence.json) ผูก 18 Run ที่ต่างกันใน 3 ชุด ชุดละ 6 กรณี รวม 120 ไฟล์ส่งออกเดิมและข้อมูลประกอบ ลิงก์ใน `case_data[].links` อ้างจาก `scratch/p14-audit-1212` ส่วน `proofs` อ้างจากโฟลเดอร์นี้ SHA-256 ของไฟล์ทะเบียนคือ `881ee7c957a849d5f7c6705f79d3346fe41a8d62b98b59913f5cfbfb58dfc3c9`
- รายการตรวจต้นทาง 1,303 ไฟล์ตาม `order1-candidateBoq.json` ได้ SHA-256 `061e087e7d956c48fedb2c8881791ec79ac33d63f2e7947b03b5682f6794eeb4` มีเพียงสองไฟล์ที่ต่างจากชุดทดลอง การเปลี่ยนแปลงอื่นใน working tree มีอยู่ก่อนรอบนี้
- เกณฑ์อ้างอิงคือสัญญาข้อมูลของ Phase 28I และโปรไฟล์ `Thai Residential Building Standard 2026` รุ่น `2026-v1` ที่บันทึกใน Run โปรไฟล์เป็นข้อมูลของระบบ การตรวจนี้ไม่ใช่ใบรับรองตาม วสท. มยผ. ISO 19650 หรือมาตรฐานก่อสร้างฉบับเต็ม

## 2. เส้นทางข้อมูลและผลตรวจ

Brief → Spec → Design Run → ข้อมูลคำนวณและภาพบันทึกของโมเดล → ตัวสร้าง CAD/PDF/IFC/BOQ ผูก project_id, spec_id และ design_run_id ของชุดเดียวกัน เรขาคณิตต้นทางและ IFC ใช้เมตร แกน Z ขึ้น CAD ใช้มิลลิเมตร ระดับพื้นที่บันทึกไว้คือ 0 และ 3 ม. ยกเว้น T2 ชั้นเดียว ห้ามเติมระดับท่อโดยใช้ระดับพื้นแทน ผู้ใช้เว็บทำงานผ่าน React/Konva ส่วนฉาก 3 มิติใช้ตัวสร้างของ Lapin ไม่ได้ทดสอบ Three.js, WebGL, shared coordinates หรือ LOD/LOI ในรอบนี้

| ขอบเขต | หลักฐานและสิ่งที่ยืนยันได้ | สถานะ |
|---|---|---|
| ผังและโครงสร้าง | [ตรวจกริด 38 ภาพบันทึก](stable/grid-replay.json) จากบ้านหลักหกหลังและ Brief ก่อน–หลัง 16 คู่ บ้านหลักมี 108 เสา 141 คาน ปลายคานตรงจุดรองรับ 282 จุด ฐาน 58 ฐานรองรับเสาชั้นล่าง 60 ต้น T3 มีฐานร่วม 2 ฐาน ตรวจพิกัดรายต้นตาม member_column_labels และ column_coords_m | ผ่านด้านเรขาคณิต ยังไม่รับรองกำลังหรือดิน |
| ไฟฟ้า | [ข้อมูลรายบ้าน](ordered/coordination.json) และ `stable/T*-verified.json` วงจร 96 วงจรตรงกันระหว่างการคำนวณ ตารางโหลด SLD และ BOQ รายการ RCBO รอราคา ไม่มีการแทนด้วยราคา MCB ตรวจค่าบันทึกสูตรโหลด 132 ช่อง T2 LP-1 อยู่ X 4.0825, Y 8.74 ม. ทั้งสองรอบ | ผ่านการเทียบรายการ ขาดรายละเอียดเมนและตู้ |
| ประปาและการตรวจชน | [ทะเบียนท่อ](ordered/mep-open.csv) 165 ช่วง ข้อมูล Z ขาด 636 จาก 636 จุด ระบายน้ำ 61 ช่วง มี 5 ช่วง DN100 ไม่มีค่า slope ในข้อมูลที่ตรวจ ต้องแยกช่วงแนวดิ่งกับแนวราบก่อนตัดสิน | BLOCKED |
| 3D และช่องเปิด | [IFC4 ที่สร้างในหน่วยความจำ](ordered/coordination.json) จากชุด issued ทั้งหกหลัง ใช้ GUID รายบานเทียบกับต้นทางและเทียบชนิด ขนาด จำนวนกับ ปร.4 ได้ 112 บาน 41 กลุ่มชนิดรวมรายบ้าน จากช่องเปิด 145 จุด ไม่มี IfcPipeSegment และ IfcSanitaryTerminal | ผ่านเฉพาะประตูหน้าต่าง ไม่ได้เปิด Lapin ใหม่ |
| CAD และ PDF | 35 DXF ไม่มีข้อผิดพลาดหรือการซ่อมตามผลอ่านที่ผูกแฮชกับ Run เทียบมิติ PDF ผ่าน 6 คู่ ใช้ผลเดิม T1/3/5 หลังตรวจ SHA และรันเฉพาะ T2/4/6 เพิ่ม [รายการตก](ordered/cad-open.csv) | FAIL 54 จาก 70 แผ่น |
| Brief | [16 คู่ 32 Run](stable/brief-revisions.json) ตรวจสเปกและไฟล์ที่เก็บไว้พร้อมผลตรวจของเดิมคงอยู่ ไม่ได้เรียก API รอบใหม่ | ผ่านเฉพาะหลักฐานในเครื่อง |
| BOQ | [สร้างซ้ำจากโค้ดหลัก](ordered/canonical-replay.json) 12 Run × 5 เล่ม กลับลำดับรายการและ trace ห้องในชุดสอง 658 แถวต่อรอบ คำนวณสูตรใหม่ 3,748 ช่องต่อรอบ ตรวจหัวตารางข้อมูลโครงการแยกจากเนื้อหา | ผ่านด้านลำดับและสูตร ราคาไม่ครบ |

## 3. จุดที่ต้องปิดต่อ

| ระดับ | หมวด | หลักฐาน | สิ่งที่ต้องแก้และเกณฑ์ตรวจซ้ำ |
|---|---|---|---|
| Critical | ELE / PLU | ทุก Run ใน issued มี LP-1 mounting_height_status = needs_data และ route vertices ไม่มี z_mm | รับระดับอ้างอิงติดตั้ง ขนาดตู้จริง ระยะซ่อมบำรุงที่อนุมัติ ระดับท้องท่อต้น–ปลายและจุดเปลี่ยนแนว ตรวจ slope จากระดับจริงและตรวจชนท่อ–ตู้–คานทั้งตัววัตถุและระยะเผื่อ แยกกรณีคู่ตรวจว่างออกจากผลผ่าน |
| Critical | STR | โปรไฟล์ทั้งหกหลังระบุ soil_test_required ฐานเดี่ยว 56 ฐานมีสถานะ profile_assumed | ตรวจผลสำรวจดินและทบทวนชุดคำนวณฐานเดี่ยวและฐานร่วมกับวิศวกรก่อนอนุมัติ |
| Major | ELE / CAD | E-SLD 6 แผ่น ขาดชนิดและขั้วเมน พิกัดบัส จำนวนทางออก ความจุโมดูลและผังตู้ | ใช้ข้อมูลจากทะเบียนอุปกรณ์จริงใน Run ใหม่ ตรวจ E-SLD และแผงวงจร ให้เกณฑ์ข้อมูลผ่านโดยคงตัวตรวจเดิม |
| Major | CAD | SITE-PLAN 6, ROOF-PLAN 6, รูปตัด 12, รูปด้าน 24 | ตรวจ ROAD_FRONTAGE แหล่งข้อมูลโครงและระบายน้ำหลังคา รายละเอียดช่องเปิดและบันได แยก T2 ELEV-NORTH ที่ตก source_openings เพิ่ม ตรวจ DXF handle ตาม CSV ห้ามลดเกณฑ์ |
| Major | BOQ | [รายการค้าง 174 แถว](ordered/PHASE28I_PENDING_BOQ_20261212.csv) มีไฟล์ แถว Excel และ SHA จาก issueprint1 | ยืนยันสเปกและราคา RCBO 96 ผิวผนัง 22 เหล็ก 22 แอร์ 14 วัสดุมุง 8 บานห้องน้ำ 6 แถวรวม 11 บาน และไฟฟ้าอื่น 6 ตรวจรายการที่ยังไม่ได้วัดแยกต่างหาก ห้ามใช้ 174 เป็นจำนวนงานขาดทั้งหมด |
| Major | 3D / QA | ผลเดิมที่ 069fdff อ้างถึงคนละชุดกับการแก้ล่าสุด | ทวนแบบ A-11, A3/A4, E3, STR-CALC, IFC ใน Lapin และ ZIP ตาม Run ที่ตรงกับโค้ดสุดท้ายก่อนรับรอง ยังไม่มีผล Live หรือการรับรองแบบก่อสร้าง |

### ยอดเฉพาะรายการมีราคา

ตัวเลขด้านล่างมาจากราคาใน Run ไม่รวมงานที่ยังรอราคา แยกยอดที่รวม VAT อยู่แล้วก่อนคิด VAT ส่วนเพิ่ม ค่าตรงกับรายงานเจ้าของบ้านชุด issued ทั้งหกชุด ห้ามนำเงินของหกกรณีทดสอบมารวมเป็นโครงการเดียว

| บ้าน | มีราคา | รอราคา | ยอดในระบบก่อน VAT ส่วนเพิ่ม (บาท) | VAT ส่วนเพิ่ม (บาท) | รวมเฉพาะที่มีราคา (บาท) |
|---|---:|---:|---:|---:|---:|
| T1 | 86 | 31 | 686,421.62 | 44,580.31 | 731,001.93 |
| T2 | 56 | 21 | 234,063.51 | 15,069.85 | 249,133.36 |
| T3 | 85 | 30 | 670,639.20 | 44,518.54 | 715,157.74 |
| T4 | 86 | 30 | 729,903.29 | 47,624.03 | 777,527.32 |
| T5 | 85 | 32 | 671,521.62 | 44,580.31 | 716,101.93 |
| T6 | 86 | 30 | 729,521.03 | 47,597.27 | 777,118.30 |

## 4. การแก้และหลักฐานทดสอบ

- [thai_boq_forms.py](../../../src/backend/app/services/generators/thai_boq_forms.py) บรรทัด 176 และ 242–259 เรียงชื่อห้อง หมวดและแถวด้วยค่าที่ใช้พิมพ์ แยกค่าวัสดุ ค่าแรง เหตุผลรอราคาและลิงก์ต้นทางเมื่อยอดเท่ากัน ไม่รวมแถวซ้ำตามคำบรรยายหรือทิ้งรหัสอ้างอิง
- [test_phase14_price_and_opening_consistency.py](../../../src/backend/tests/unit/test_phase14_price_and_opening_consistency.py) บรรทัด 55 และ 89 เพิ่มกรณีสลับข้อมูลและทดสอบยอดเท่ากันที่มีรายละเอียดต่างกัน [ก่อนแก้](ordered/base.xml) ตก 2 ข้อ [ชุดทดลอง](ordered/trial.xml) ตก 1 ข้อ [โค้ดหลักหลังแก้](ordered/canonical.xml) ผ่าน 26 ข้อ ไม่มีข้าม ไม่บวกผลทดสอบซ้ำ 14 ข้อเข้าไปอีก
- คำสั่งใน `src/backend` ใช้ Python 3.12 จาก `scratch/tooling/phase28i-ci312` และ PYTHONPATH ที่รวม backend กับรากโครงการ ได้ exit 0

```powershell
& $python -B -m pytest --noconftest -p no:cacheprovider --asyncio-mode=auto -q tests/unit/test_phase14_price_and_opening_consistency.py tests/unit/civil/test_civil_v2_boq_parity.py tests/generators/test_batch_d_boq_formulas.py --tb=short
```

- Ruff ทั้งสองไฟล์, mypy ที่ตัวสร้างแบบพิมพ์ และ git diff --check ผ่าน การใช้ --noconftest แยกการตรวจเฉพาะส่วนออกจากการ seed ฐานทดสอบ ไม่มีการอ้างผล API จากคำสั่งนี้ [รายชื่อเดิม 300 ข้อ](reconciled-300.json) ตรวจ SHA ของ XML ทั้งเจ็ดชุดแล้ว เป็นการรวมผลก่อนการแก้ล่าสุด มีสองข้อทดสอบซ้ำ ไม่ใช่ผลรันใหม่ทั้งชุด
- PostgreSQL เดิมที่พอร์ต 56527 ไม่ตอบ ใช้ PostgreSQL 16 แบบ standalone อ่านข้อมูลจากสำเนาชั่วคราวเฉพาะชุดทดสอบ 5 ฐานแบบอ่านอย่างเดียว [ผลอ่าน](ordered/query.log) และ [ผลตรวจราคา](ordered/prices.log) ตรวจ 484 แถวต่อชุด หลีกเลี่ยงการนับสามชุดเป็นงานเพิ่ม ไม่เปลี่ยนฐานต้นฉบับ ไม่ใช้ Cloud หรือ Redis
- การทดสอบสร้างซ้ำครั้งแรกขาด DXF composition ทำให้ขาดวัสดุมุงหลังคา จึงอ่าน snapshot ผ่าน load_architecture_geometry_snapshot และ _map_dxf_composition ของระบบก่อนสร้าง BOQ ใหม่ทุกเล่ม [ผลตรวจล่าสุด](ordered/replay.log) ใช้ไฟล์เดิมเป็นเกณฑ์เทียบ ไม่เขียนทับไฟล์ส่งออก ไม่อ้างว่า ZIP หรือข้อมูลรหัสต่าง Run ตรงกันทั้งไบต์ รหัสผนัง 10 รายการที่ต่างกันในชีตซ่อนเป็นรหัสอ้างอิงของแต่ละ Run ตาม preliminary_boq.py บรรทัด 162

## 5. วิธีรับช่วง

1. ตรวจ git status เฉพาะ src และ SHA จากทะเบียนหลักฐานก่อนลงมือ หากพบไฟล์เปลี่ยนให้เทียบ Diff กับงานใหม่ก่อน ห้ามใช้ผลนี้รับรองโค้ดที่เปลี่ยนภายหลัง
2. เริ่มจากข้อมูลระดับและตู้จริง แยกแหล่งข้อมูลที่ขาดจากข้อผิดพลาดในตัวสร้างเอกสาร เปิด CSV ตาม Run ของแต่ละชุด ตรวจข้อค้างที่มีผลต่อความปลอดภัยก่อนปิดราคา
3. เก็บ Run เดิมและไฟล์ที่ออกแล้ว ห้ามย้ายหลักฐานข้าม Run ใช้ Run ใหม่เมื่อมีข้อมูลต้นทางเปลี่ยนและทวนเฉพาะส่วนที่ได้รับผลกระทบก่อนชุดรับรองสุดท้าย
4. ตรวจหลักฐาน Native, การเปิดแก้แบบ, UI/API, การแยกสิทธิ์ และรายการส่งมอบตามเกณฑ์โครงการเมื่อครบเงื่อนไขแล้ว สถานะปัจจุบันยังไม่อนุมัติปล่อยรุ่น

### ทะเบียนติดตามและแผนปิดงาน 12 ธ.ค. 2569

- ใช้สมุดงานเดียวที่ `C:/Users/Welcome/Documents/Codex/2026-12-12/new-chat-5/outputs/BIM-1212/SCAFFOLD-Closeout.xlsx` รุ่นเริ่มงาน SHA-256 `3d3d8be9aaa3d34a451f0842dcc4df73d65f247732ca4342d43531261491db43` ตรวจแฮชก่อนแก้ และเก็บความคืบหน้าต่อจากรุ่นล่าสุด ห้ามสร้างทับผลติดตามด้วย CSV เดิม หาก SHA เปลี่ยนให้ตรวจ Diff ก่อน
- **PASS เฉพาะไฟล์ติดตาม** เปิดใน Microsoft Excel บน Windows ครบ 5 ชีต เห็นยอด 174 แถว BOQ, 54 แผ่น CAD, 165 ช่วงท่อ และ 636 จุดขาด Z ตรวจ 4,278 ช่องกับ CSV จาก Run ตามข้อ 2 ตรงกัน ตรวจ 472 สูตรและจำลอง 9 กรณีแยกในหน่วยความจำ รวมกรณีราคา 0, หลักฐานว่างและถอนผลตรวจ กลับมาเป็นรายการค้าง ไม่มีการบันทึกค่าทดสอบลงไฟล์
- ตั้งต้นปิดแล้ว 0 จาก 9 งาน ทีมที่ระบุเป็นข้อเสนอ บันทึกสถานะและหลักฐานในช่องสีเหลือง แถว BOQ ต้องมีราคาตัวเลขมากกว่าศูนย์ด้วย คอลัมน์ผลการติดตามตรวจความครบของช่องกรอก การตรวจเนื้อหาเอกสารและเงื่อนไขก่อนเริ่มงานเป็นหน้าที่ผู้ตรวจรับ
- **P0-01 ถึง P0-04** ขอผลดินและเกณฑ์ฐานราก ข้อมูลตู้ LP-1 และระดับท่อพร้อมกัน แล้วทวนการชนและระยะเผื่อกับแบบที่อนุมัติ ห้ามนับคู่ที่ไม่มีข้อมูลเป็นผ่าน
- **P1-01 ถึง P1-03** ขอข้อมูลต้นทาง CAD และใบเสนอราคาได้ทันที ทวน 70 แผ่น จับคู่ปริมาณกับราคาและ VAT เทียบ IFC กับแบบและ BOQ ใน Run เดียวกันต่อหลัง
- **P2-01 ถึง P2-02** ออกและทวนเอกสารหกกรณี ตรวจชุดทดสอบเดิมกับโค้ดล่าสุด เปิดไฟล์ส่งมอบในโปรแกรมจริง ตรวจสิทธิ์และบันทึกหลักฐานรับรองก่อนปล่อยรุ่น สถานะโครงการยังเป็น FAIL ไม่มีการแก้โมเดล ตัวสร้างเอกสาร หรือราคาในรอบจัดทำทะเบียน

## Earlier checkpoint (superseded)

# Phase 1–4 Local continuation · 12 December 2026
Working tree on 069fdff, no staged commit. Earlier handoff and .planning/STATE.md are for the old baseline. Do not release.
Evidence in scratch/p14-audit-1212. Original impact1.log stopped at 216/300 with F at item 205, no terminal XML. resume1212/initial.xml (3 RED) and initialfix.xml (3 PASS). checkred.xml and checkfix.xml (6 RED plus 1 control -> 7 PASS). Snapshot resume-api1-SCAFFOLD_canvas_detail.json, SHA-256 27cb37d025fe59c295e344e7ec8373e95e1b4dbc8c56ed80b12b9cfb8514fd33, 1303 inputs. Check before and after active tests with scratch/tooling/phase28i-ci312/Scripts/python.exe -B scratch/p14-audit-1212/fingerprint.py scratch/p14-audit-1212 resume-api1 from root.
New work since impact1: panel formula caches, stair clear vs framed opening test, solar transport, RCBO calculation/topology/BOQ and per-floor wall finish rounding. 6 new local Brief > runs under issueb, 2 revised Brief cases under issuerev3, reader resume_cold.py and read2.log. T2 CAD check T2-cad.json. Other CAD pairs, BOQ checks and impact suites in progress when written. Verify current processes instead of inferring from this note. Standard alternate DB port 56527 in resume1212, separate from stale 56472. Never touch Neon or change Redis.
focused.xml 323 pass 5 fail incl all 87 materialization passes. basebrief.xml confirms the same five short Thai parsing failures pre-existing. Investigate locally after freeze. impact2 (includes extra Batch B module cases) and zipa..zipd must reconcile to original impact1-inventory.log with focused. Keep runtime/tests/deps/HEAD frozen until every owned run and check terminates.
