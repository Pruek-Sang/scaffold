# SCAFFOLD · บันทึกย้อนหลัง CircleCI

> 18 ธ.ค. 2569 เปลี่ยนไปใช้ [GitHub Actions](scratch/ci/github/README.md) แล้ว เก็บหน้านี้ไว้สำหรับอ้างอิงผลเก่าเท่านั้น

## Owner scope · 17 December 2026 · replaces prior DXF acceptance requirements

CircleCI runs four Fast groups on push. Request four additional parallel Full groups on main only when closure evidence is needed. Full and ROUND use different PostgreSQL databases. The active delivery scope is documents, 2D sheets and 3D. The DXF exporter, its menu and the production bundle contracts remain available. No production or Cloud Build trigger is authorized by this scope change.

- Use the selected HTTP endpoints for 31 catalog items per fresh house. Issue A-00 last. Compare returned export IDs, list results, downloads, timings and file readbacks. The isolated gateway still checks PDF/A, quantities, floor plans, elevations, cuts, electrical, sanitary, IFC and Lapin. Keep the two-house resource and responsiveness limits.
- The detailed E4 outlet check uses Run devices and actual E4 PDF coordinates in ROUND. A6 vector readback uses the shared 2D projection in memory. SLD, load schedule and piping retain trace, run, design basis and completeness checks. Preview ZIP evidence does not certify an engineer or contractor package.
- See scratch/ci/document_scope.json for retired selectors. The previous scope is preserved at b13d2e33. Exclude listed IDs before scheduling. Reject missing, repeated, unexpected, skipped or incomplete active cases. Preserve earlier receipts under their original limits. The first scoped timings are estimates from CircleCI #52, pending measurement.
- Live is limited to authorized document and 2D acceptance. Review 3D, references and room changes visually with before and after evidence. Keep A/B deferred. Never claim engineering clearance from CI.


## #137 · CircleCI เท่านั้น · 17 ธ.ค. 2569 · IN PROGRESS

กติกานี้แทนขั้นตอนรันในเครื่องทั้งหมดด้านล่าง รวมถึง scoped, lint, Fast, Full และ ROUND งานภาพใช้การตรวจด้วยตาแยกจาก CI ตรวจผลตาม SHA และ workflow เดียวกันก่อนรายงานสถานะ เก็บผล #131 ที่ 66b8c0f3 เป็นประวัติเท่านั้น ยังไม่ปิด #131 หรือ #137

- ส่งโค้ดตามประวัติเดิมบน main เพื่อทดสอบ ไม่มีคำสั่งปิดใบ ทุก push แบ่ง Fast 4 เครื่องพร้อมงานตรวจโค้ด, frontend และ gateway หลัง verify-source
- ก่อนปิดใบหรือเมื่อต้องพิสูจน์ชุดหนัก เลือก main และ force_full_run=true ครั้งเดียว แยก Full และ ROUND รวมกัน 4 เครื่องต่างจาก Fast ใช้ PostgreSQL 16 ชั่วคราวต่อเครื่อง migration และ seed แยก ตรวจรายชื่อและพารามิเตอร์ก่อนแบ่ง เทียบ setup/call/teardown กับ JUnit ทุกกลุ่ม ตาม SHA, workflow, ลายนิ้วมือ source และ ROUND baseline
- คำสั่งปกติที่ทับกับ Full 13 ตัวเลือกย้ายเจ้าของเฉพาะรอบ Full คงการทดสอบ solar SLD แยกแบบ --noconftest เพื่อพิสูจน์ว่าอ่านได้โดยไม่พึ่ง fixture
- เปิด Live บน main ตามคำสั่งตรวจเอกสารและแบบ 2D เท่านั้น ตรวจเนื้อหา ข้อมูลจาก Run เดียวกัน การเปิดไฟล์ มาตราส่วนและตัวอักษร ตรวจสิทธิ์และการล้างงานตามเดิม งด deploy และ Cloud Build ในรอบนี้
- ตรวจบ้าน 3D และแก้ห้องด้วย Prompt ด้วยตา เก็บภาพก่อนและหลัง เทียบผังกับโมเดลซ้ายขวาและ Ref รอบบ้าน ดูตำแหน่งห้อง ประตู ทางเดิน แสงเงา วัสดุ และผลกระทบต่อพื้นที่ ตรวจ MUJI/HIP ก่อนอีก 10 แบบ ใช้ Live A/B หลังสเปกคงที่ ระบุเวอร์ชันสเปก หลักฐานตรวจภาพ และเกณฑ์ A/B ก่อนเริ่ม ห้ามนับ CI เป็นการผ่านสายตา

### อ่าน CircleCI จาก PowerShell โดยไม่ต้องต่อแท็บ Chrome

ตรวจจริงวันที่ 17 ธ.ค. 2569 ด้วย CircleCI CLI 1.23.0 และบัญชีที่ได้รับอนุญาตใน Windows ใช้ `circleci auth login` เฉพาะกรณีสิทธิ์หมดอายุหรือยังไม่เคยเชื่อม ให้เจ้าของบัญชียืนยันในเบราว์เซอร์ ห้ามคัดลอกคีย์ ไฟล์สิทธิ์ หรือ URL อนุญาตลง Git และแชท

```powershell
$cc = (Get-Command circleci.exe -ErrorAction SilentlyContinue).Source
if (-not $cc) {
  $cc = "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\CircleCI.CLI_Microsoft.Winget.Source_8wekyb3d8bbwe\circleci.exe"
}
$sha = git rev-parse HEAD
gh api "repos/Pruek-Sang/scaffold/commits/$sha/statuses?per_page=100" --jq '.[] | [.updated_at,.context,.state,.target_url] | @tsv'
# ตัวอย่างประวัติ Pipeline 48 เท่านั้น เปลี่ยนเป็น URL ของ pipeline ที่ตรงกับ SHA ที่ต้องการ
$run = "https://app.circleci.com/pipelines/gh/Pruek-Sang/scaffold/48"
& $cc run get $run --json --jq '.workflows[] | [.id, (.jobs[] | [.name,.phase,.outcome,.id])]'
& $cc run get $run --failure-report 2>&1 | Select-String '^FAILED .*test_|[0-9]+ failed,'
```

ใช้ UUID งาน `full-regression` จากผลที่ตรงกับ workflow นั้น หา step ของงานก่อนเปิดผลทีละกลุ่ม หมายเลข step เปลี่ยนได้เมื่อ config เปลี่ยน ดูเฉพาะชื่อเคส ตำแหน่ง และจำนวนที่ผ่าน

```powershell
# ตัวอย่าง Pipeline 48
$job = "043f6e31-a795-4dd4-8324-87a641d2fd42"
& $cc job output list $job --execution 0 --tail 2 | Select-String 'Execute full regression group'
$step = 107
foreach ($node in 0..3) {
  Write-Output "node $node"
  & $cc job output get $job --execution $node --step-num $step --strip-ansi |
    Select-String '^(full|round): (running|[0-9]+/[0-9]+ passed)|failure location:'
}
```

ใช้ `circleci job artifact <ledger-job-uuid> --output <empty-directory>` กับงาน master-red-ledger ที่ผ่าน ตรวจ SHA และ workflow กับใบรับผลก่อนนำเข้า ระวัง pipeline หลายรอบบน SHA เดียวกัน ห้ามนับจำนวนสถานะจากคนละรอบรวมกัน

### ทวนก่อนสั่ง Full


- เมื่อเพิ่มเคสให้ใส่ ID ที่ตรวจทวนแล้วใน `tiers.<tier>.additions` ของ `scratch/ci/regression_timings.json` เป็นรายการ pytest node ID เต็มรวมพารามิเตอร์ ใช้เส้นทางจาก `tests/` เก็บจำนวนและแฮชแรกเริ่มของรายการเดิมไว้ เวลารวมผลต้องยังพบรายการเดิมทุกตัว รวมถึงรายการใหม่ครบชุด
- เมื่อรอบปกติผ่านและยืนยันว่าไม่มี Full ซ้ำที่ SHA นี้ เลือกสั่ง Full ผ่าน CLI ด้วย `circleci run trigger --project gh/Pruek-Sang/scaffold --branch main --param force_full_run=true` ตรวจ revision ของงานที่เริ่มอีกครั้ง เก็บ Live และ Deploy ปิดไว้

### การปิดใบโดยหลักฐานบน CircleCI

กรณีสั่งผ่านหน้า CircleCI ไม่ได้ ให้ใช้ชื่อ commit บรรทัดแรกตรงกับ `ci: request isolated Full and ROUND on main` บน main เฉพาะรอบที่ต้องตรวจ Full เท่านั้น ใช้ช่องทางนี้หรือ `force_full_run=true` เพียงครั้งเดียวต่อรอบ ใช้ผลจากสี่กลุ่มเดิม แต่ละกลุ่มแยกฐาน Full และ ROUND จากฐานชั่วคราวที่ผ่าน migration และ seed ก่อนเริ่มกระบวนการทั้งสองพร้อมกัน ห้ามใช้ข้อความนี้สั่ง Live หรือ Deploy การส่งงานทั่วไปยังรัน Fast ตามเดิม

ดาวน์โหลด full-receipt.json จาก master-red-ledger ของ Full ที่สำเร็จบน main แล้วใช้ `python scratch/ci/ticket_gate.py import-full --file <path> --ticket <number>` ที่ commit เดียวกัน คำสั่งนี้อ่านหลักฐานและสถานะ GitHub เท่านั้น ใช้ไฟล์ที่นำเข้าใน commit ปิดใบพร้อมเอกสารส่งต่อ ซิงก์เฉพาะ codex/phase28-engineer-ready-cad จากนั้นใช้ `python scratch/ci/ticket_gate.py push` ตรวจและส่งทั้งสองสาขา ห้ามอ้างใบเดิมเมื่อ source เปลี่ยน

### ประวัติเดิม เก็บเพื่ออ่านย้อนหลังเท่านั้น

## 2026-12-15 ICT · RF04

- [หลักฐาน HIP ชั้น 1 และ 2 ทั้งสองด้าน](src/docs/outputs/RF04_HIP_20261215/README.md) ตรวจการสะท้อน LP-1 และ BOQ จากผลคำนวณจริง ชุด Full รวม `test_hip_pilot.py` แล้ว ดูสถานะปิดงานจาก ACTIVE_RELAY_BOARD และใบรับผลของ SHA ปัจจุบัน
- การตรวจ PDF/A ในชุด CAD ต้องใช้ veraPDF 1.30.4 บนเครื่องทดสอบ ตั้งค่าตัวตรวจในโปรเซสเดียวกับ Full หากผลเป็น `PDFA_VALIDATOR_MISSING` ให้แก้พาธก่อนทวนการทดสอบ ห้ามข้าม

### ประวัติช่วง MUJI

- ส่งการเติม StandardProfile หลัง migration แล้วที่ `e8ba7a89` ทั้งสองสาขา รอบนี้รวมการแก้ BriefReplay ที่ `fa8b75cb` และการทดสอบผัง MUJI ที่ `bbba9334` บน Canvas Detail
- [หลักฐานผัง รหัสรายการที่ยังไม่มีราคา และผลทดสอบ](src/docs/outputs/RF04_MUJI_20261215/README.md) ใช้รหัสภาพพร้อมยืนยันนโยบายพื้นที่ใน Brief เท่านั้น ตรวจ CircleCI ทั้งสอง workflow ตาม SHA ล่าสุดก่อนสรุป
- [ผลร่าง MUJI หลังใช้ตู้ DIN](src/docs/outputs/RF04_MUJI_20261215/README.md) ผ่าน E-SLD ทั้งสองด้าน ผ่านใบตรวจเข้ม 3/10 แผ่นต่อด้าน คง 11 รหัสหลังคาต่อด้านไว้ ทดสอบ HIP ต่อได้ตามเกณฑ์แบบร่าง ยังต้องมีใบรับผล Full ก่อนปิด #130
- สถานะด้านล่างเป็นประวัติก่อนรอบนี้ คงการพัก Google Cloud Build และงดทดสอบกับระบบจริง

อัปเดต 2026-12-14 23:56 ICT · `main` · โค้ด CI `e27c09fd` · ฐานก่อนปรับ `6cc7e911` · [CircleCI](https://app.circleci.com/pipelines/github/Pruek-Sang/scaffold)

## สถานะรับช่วง

- [#130 RF04.01](https://github.com/Pruek-Sang/scaffold/issues/130) ยังเปิดอยู่ งาน C032a ที่ `8214fb1e` แสดงข้อจำกัดพื้นที่แล้ว ส่วนการตรวจรูปหลายเหลี่ยมและพื้นที่ใช้สอยจริงยังอยู่ใน C032 เริ่มที่ `brief_materialization.py` ตามแผน RF04.01
- คงสถานะ RF 6/12 และงานย่อย 31/61 ซอฟต์แวร์และชุดตัวอย่างเดิมปิดครบ 40/40 ส่วนหลักฐานก่อสร้างจริงยังอยู่ที่ 13/40
- ใช้ CircleCI เท่านั้น Google Cloud Build และกำหนดการเดิมยังพักไว้ ห้ามเปิดเอง ห้ามใช้ฐานข้อมูลจริงในงานทดสอบนี้
- อ่าน `AGENTS.md` และ `src/docs/outputs/ACTIVE_RELAY_BOARD.{json,md}` ก่อนเริ่มงาน ดูบันทึกล่าสุดใน `.planning/STATE.md` และ `scratch/p14-audit-1212/resume1212/CHECKPOINT.md`

## ระบบตรวจ 3 ระดับ

| ช่วง | สิ่งที่ตรวจ | เมื่อไม่ผ่าน |
| --- | --- | --- |
| ทุก Push ทั้งสองสาขา | Fast ใช้ 5 งานเดิม รวมการตรวจ SHA, Ruff, MyPy, ชุดสัญญาเดิม, PostgreSQL ชั่วคราว, สูตร, สิทธิ์, Brief, Catalog, 3D, อ่าน Excel/PDF, Vitest, Chromium และการจำลองส่งออกเอกสารใน CI | หยุดเมื่อชุดหาย ข้ามเคส หรือตก เก็บผลตาม SHA |
| ก่อนปิด Ticket | Full ในเครื่อง รวม Fast, Backend เพิ่มเติม, CAD, BOQ, ระบบงาน, IFC, ZIP, ROUND และหน้าบ้าน ตรวจผล RF ตามสาขาที่แก้ด้วย | ไม่มีใบรับผลหากพบข้อผิดใหม่ ห้ามปิดหรือรายงานว่าเขียว |
| ส่งมอบจริงเมื่อได้รับคำสั่ง | เฉพาะ `main` เลือก `run_onprod_livetest=true` เพื่อตรวจบริการเดิม หรือ `deploy_production=true` เพื่อใช้ขั้นตอนเผยแพร่เดิม ทั้งสองทางต้องผ่าน Full ก่อน | คงการตรวจสิทธิ์และดาวน์โหลดจริง รวมถึงนโยบายย้อนรุ่นเดิม |

Push ที่ปิดท้ายด้วยเอกสารเคยทำให้ระบบพลาดโค้ดใน Commit ก่อนหน้า จึงยกเลิกการข้ามตามไฟล์ใน Commit สุดท้าย ทุก Push ใช้เครดิต CircleCI รวมถึง Push เอกสาร ควรรวมการแก้กับใบรับผลแล้วส่งสองสาขาพร้อมกัน ไม่ส่งซ้ำเพื่อรอดูผล หากต้องการตรวจ Full บน CircleCI โดยไม่เรียกบริการจริง ให้ตั้งเฉพาะ `force_full_run=true` เมื่อจำเป็น

## ตรวจซ้ำด้วยฐานข้อมูลที่สร้างใหม่

- SHA `377c19e7` เป็น Push ที่ Commit สุดท้ายแก้เอกสาร ทั้งสอง workflow รัน Fast จริงและหยุดที่ 267/268 เหมือนกัน [Log ของงาน 92](https://app.circleci.com/pipelines/gh/Pruek-Sang/scaffold/14/workflows/44a64d9a-f9ec-4b4e-a6cf-ff55782af9f3/jobs/92/parallel-runs/0/steps/0-108) ชี้ไปที่ `test_two_tabs_timeout_and_explicit_new_run`
- ฐานชั่วคราวในเครื่องหลัง migration มี Price Book 1 ชุด แต่ขาด StandardProfile ที่เปิดใช้งาน ได้ 409 ก่อนเข้าเครื่องคำนวณ ทำซ้ำได้ 267/268 เหมือน CI
- เพิ่มขั้นตอนเรียก `seed_standard_profiles.py` เดิมหลัง migration โดยไม่แก้เงื่อนไข API หรือความคาดหวังของเทสต์ ทวนการเตรียมฐาน 2 ครั้ง เหลือโปรไฟล์ที่ใช้งาน 1 รายการ ผล Fast 268/268 ใน 26.562 วินาที ลบเฉพาะฐานชั่วคราวของการทดลองนี้แล้ว

## ผลตรวจในเครื่อง

| รายการ | ผล |
| --- | --- |
| Fast หลังจัดชุด | 268/268 ผ่าน 27.259 วินาที รวม RBAC, สูตรและการอ่านยอด Civil BOQ จาก Excel/PDF |
| Vitest และ Playwright Chromium | 242/242 และ 16/16 ผ่าน ไม่มี retry หรือ skip |
| ตัวตรวจ Regression กับสัญญา CI/CD | 26/26 ผ่าน รวมกรณีสลับเคสที่ตก สาเหตุเปลี่ยน เคสหาย ผลซ้ำ ข้ามเคส ใบรับผลเก่า และจำนวน Smoke ไม่ครบ |
| ตรวจการตั้งค่า | Ruff และ MyPy ผ่าน 4 ไฟล์ ตรวจไวยากรณ์ Shell 18 คำสั่ง เงื่อนไขสาขาและ Live/Deploy 8 แบบ เงื่อนไข Fast/Full 8 แบบ และตัวแปร Live เดิม 4 แบบ |
| ชุดเสริม Backend | ตรวจการเก็บชุดเสริม 2,224 เคสแล้ว ตรวจ 2026-12-15 00:04 ICT ไม่พบ worker เดิม 29444/22936 และไม่มี regression-full.xml ไม่รับรอง Full ต้องรันใหม่ก่อนปิด #130 |
| ROUND จากหลักฐานเดิม | RF01 ครบ 65 เคส ผ่าน 54 ผิดเดิม 11 ผิดใหม่ 0 ส่วน RF03 ชุดแรก RA/RB/RC ตรวจพบผิดเพิ่ม 1 เคส two-floor-solar จึงต้องเป็นสีแดง แม้เคยผ่านเมื่อทวน |

เวลาที่วัดเฉพาะ Fast ในเครื่องเปลี่ยนตามโหลด การสร้าง Excel ด้วย API ครบ 6 เคสเคยใช้ 130.8 จาก 178.2 วินาที จึงเก็บไว้ใน Full และตรวจยอดจากเอกสารโดยตรงใน Fast ตัวเลขนี้ไม่ใช่เวลา Pipeline ทั้งรอบ ไม่มีการสั่ง Production Verification รอบนี้

## วิธีปิด Ticket ครั้งถัดไป

1. ทำงานเฉพาะโฟลเดอร์เดิมบน `main` ทดสอบเฉพาะจุดตามแผนก่อน แล้ว Commit โค้ดโดยยังไม่ใส่คำสั่งปิด Issue เก็บงานผู้อื่นออกจาก index
2. ใช้ PostgreSQL ทดสอบที่ `127.0.0.1:55826/scaffold_ci` เท่านั้น เปิดตามแนวทาง RF00 ในเครื่อง ตรวจสอบ PID และพอร์ต ห้ามนำ URL หรือรหัสผ่านจริงใส่ในคำสั่งหรือรายงาน
3. ใช้คำสั่งนี้จาก Root หลังแก้ #130 เสร็จแล้วเท่านั้น เปลี่ยนเลขให้ตรง Ticket เมื่อรับงานอื่น

```powershell
$py = '.\scratch\tooling\phase28i-ci312\Scripts\python.exe'
$env:SCAFFOLD_VERAPDF = (Resolve-Path -LiteralPath '.\scratch\tooling\verapdf\installed\verapdf.bat' -ErrorAction Stop).Path
& $py -B scratch/ci/regression.py full --ticket 130 --password-file "$env:TEMP/scaffold-rf00-126-local-only.pw"
if ($LASTEXITCODE -ne 0) { throw 'Full regression failed' }
```

4. ตรวจ `scratch/ci-regression-local/` ซึ่งใช้ผลล่าสุดชุดเดียว ตรวจใบรับผล `scratch/ci/receipts/130.json` ที่สร้างเมื่อผ่านเท่านั้น หยุด PostgreSQL ของงานนี้เมื่อไม่มีงานอื่นใช้อยู่ บันทึกผลลงบอร์ด AGENTS และ Checkpoint ตามเดิม Stage เฉพาะใบรับผลและเอกสารส่งต่อที่เกี่ยวข้อง แล้ว Commit ปิดงานพร้อม `Closes #130` หากแก้โค้ดหรือข้อมูลหลังตรวจต้องทำ Full ใหม่
5. ใช้คำสั่งต่อไปนี้เมื่อสาขาซิงก์เดิมอยู่ในประวัติของ main ตรวจเฉพาะสาขาที่มีอยู่แล้ว ห้ามสร้างสาขาใหม่

```powershell
& $py -B scratch/ci/ticket_gate.py check
if ($LASTEXITCODE -ne 0) { throw 'Receipt check failed' }
git merge-base --is-ancestor codex/phase28-engineer-ready-cad main
if ($LASTEXITCODE -ne 0) { throw 'Sync branch diverged or missing' }
git branch -f codex/phase28-engineer-ready-cad main
if ($LASTEXITCODE -ne 0) { throw 'Sync failed' }
& $py -B scratch/ci/ticket_gate.py push
if ($LASTEXITCODE -ne 0) { throw 'Push failed' }
$sha = git rev-parse HEAD
gh api "repos/Pruek-Sang/scaffold/commits/$sha/statuses?per_page=100" --jq '.[] | [.context,.state,.target_url] | @tsv'
```

6. ตรวจทั้งสอง workflow ของ SHA เดียวกันจนจบ หากแดงให้เปิดผลของงานเดิมก่อนแก้ ห้ามสั่ง Pipeline ซ้ำขณะยังทำงาน ตรวจ GitHub Issue อีกครั้งก่อนสรุปปิดจริง

## ขอบเขตของหลักฐาน

- `scratch/ci/regression_suites.json` ระบุชุด Backend 14 + 72 + 2 ไฟล์ แยกตามลำดับ Fast, Full เพิ่มเติม และ ROUND เงื่อนไขขั้นต่ำต่อชุดคือ 268, 2,224, 65 เคส รวมกับ Vitest 242 และ Smoke 16 เฉพาะผลที่ตรวจจริงเท่านั้นที่นับว่าผ่าน
- `scratch/ci/round_baseline.json` เทียบชื่อและลายเซ็นข้อความผิดพลาดรายเคส โดยปรับเฉพาะ UUID, ตำแหน่งหน่วยความจำและช่องว่างที่เปลี่ยนตามรอบ งานเดิม 11 เคสอยู่ใน #130, #131, #133 หากแก้ได้ให้เปลี่ยนค่าของเคสนั้นเป็น `null` เพื่อบังคับให้ผ่านต่อไป ห้ามลบเคสหรือยอมรับข้อผิดใหม่เพื่อทำให้เขียว
- `ticket_gate.py` ตรวจข้อความปิดในประวัติหลัง `6cc7e911` รวม Commit ระหว่างทาง และเทียบ SHA-256 ของไฟล์ Git กับใบรับผล ยกเว้นรายการส่งต่อที่กำหนดไว้และโฟลเดอร์ใบรับผล ใช้คำสั่ง Push ที่ระบุเพื่อกั้นก่อนส่ง หากใช้ git push โดยตรง GitHub อาจปิด Issue ก่อน CircleCI แจ้งผล การปิดผ่านหน้า GitHub อยู่นอกการควบคุมนี้ ไม่มีการแก้ Git hook ส่วนกลางหรือสิทธิ์ GitHub
- ใบรับผลเป็นหลักฐานจากเครื่องผู้ทดสอบ ไม่มีลายเซ็นจากบริการภายนอก ชุดทดสอบนี้ไม่ครอบคลุมทุกกรณีที่อาจเกิดในระบบจริง และไม่มีการออกใบรับผล #130 จากการทดสอบระบบ CI ครั้งนี้
