# Phase 28: Engineer-Ready CAD And Cross-Artifact Baseline

## Summary
- เปิด Phase 28 เพราะ Phase 27G เป็นรากฐาน `discipline ledger + MEP documents`; Phase 28 จะทำ drawing set, Canvas, DXF และ cross-artifact proof ให้ครบ โดยไม่เขียนทับประวัติ Phase 27G
- ทำงานเฉพาะ `D:\Linux_Work\SCAFFOLD_canvas_detail` บน branch `codex/phase28-engineer-ready-cad`; ห้ามสร้าง worktree เพิ่ม และห้าม merge commit `fe01a47` ทั้งก้อน
- Canonical pipeline คือ `Brief -> Spec Version -> Design Run -> Calculators/Ledgers -> Architecture Snapshot -> Drawing Models -> Canvas/PDF/XLSX/DXF -> Oracles -> Native AutoCAD -> Live`
- เป้าหมายคือ engineer-takeover baseline ไม่ใช่แบบก่อสร้างที่ลงนามแล้ว; geometry ที่สังเคราะห์ต้องแสดง `derived_preliminary`
- Reference หลักคือ [DRAFT Guideline DXF for Autocad](<C:/Users/Welcome/Documents/Obsidian Vault/Prototype/DRAFT   Guideline DXF for Autocad.md>), [CAD Quality Gate](D:/Linux_Work/SCAFFOLD_canvas_detail/src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md) และ [Live Protocol](D:/Linux_Work/SCAFFOLD_canvas_detail/src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md)

## Acceptance Contract
ให้คะแนนแยกทุก sheet และทุก scenario ห้ามเฉลี่ยกลบงานที่ตก:

| หมวด | น้ำหนัก | เงื่อนไขขั้นต่ำ |
|---|---:|---|
| Source/lineage correctness | 25 | ทุก entity มี global ID, source ref, design run และ source status |
| Engineering completeness | 25 | geometry/topology/สูตรและรายการที่ contract กำหนดครบ |
| Drafting/visual quality | 20 | อ่านง่าย, scale/lineweight/dimension/title/legend ถูก, ไม่ชนกัน |
| Cross-artifact consistency | 15 | ค่าที่เกี่ยวข้องตรงกัน 100% ระหว่าง Canvas/PDF/XLSX/DXF |
| Native/live proof | 15 | parser, AutoCAD native และ deployed UI journey ผ่านทั้งหมด |

- ทุก sheet ต้องได้ `>=80/100` และทุกหมวดต้องได้อย่างน้อย 80% ของน้ำหนักหมวดนั้น
- Hard gate: source ปลอม, formula drift, missing actual rows, cross-document mismatch, native AutoCAD ไม่ผ่าน หรือ Live ไม่ผ่าน ทำให้ verdict เป็น `FAIL/NEEDS_EVIDENCE` แม้คะแนนรวมเกิน 80
- Load Schedule ต้องมี actual-source completeness 100%; `SPARE` ใช้เฉพาะช่องวงจรเหลือหลังใส่วงจรจริงครบ
- Reference images ใช้ตรวจ feature/composition เท่านั้น ห้ามคัดลอกตัวเลขหรือ geometry เป็น product data

## Shared Interfaces
- ใช้ `ArchitectureGeometrySnapshot v2` เป็น source of truth เดิม; ห้ามสร้างฐาน geometry คู่ขนาน
- เพิ่ม renderer-neutral `ArchitecturalDrawingSetModel` ซึ่งแปลง snapshot + `HouseSourceLedger` เป็น floor, RCP, roof, site, section, elevation และ discipline overlays
- เพิ่ม `CalculationEvidenceManifest` ต่อ design run: formula ID/version, standard profile ID/hash, input, output, unit, rounding, source refs และ status
- เพิ่ม `SheetContract` ต่อ document code: required views/entities/layers/dimensions/title fields/scale/source policy และ rubric
- เพิ่ม `CrossArtifactTrace`: room/opening/dimension/circuit/fixture/route IDs พร้อมค่าที่ Canvas, PDF, XLSX และ DXF consume
- Renderer วาดอย่างเดียว ห้ามคำนวณ breaker, wire, voltage drop, WSFU/DFU, area, slope หรือ quantity ซ้ำ
- Sheet status ใช้สถานะที่แย่ที่สุดของทุก component; มี derived geometry เพียงหนึ่งจุดก็ห้ามระบุทั้ง sheet ว่า `verified`
- ยังไม่ migrate DB; เปิด `DB_GAP_CONFIRMED` ได้เมื่อพิสูจน์ว่า snapshot/JSONB/ledger/metadata เดิมเก็บข้อมูลที่จำเป็นไม่ได้จริงเท่านั้น

## Execution Waves

### Wave 28-0: Preflight And Baseline
- Refresh CodeGraph/Graphify จาก canonical worktree, อ่าน skills, Phase 27 artifacts, guideline, pipeline และ current generators
- ทำ behavior-level diff กับ Phase27G WIP; port เฉพาะ calculation behavior ที่มี contract/test รองรับ ห้าม cherry-pick ทั้ง commit
- สร้าง reference matrix, current scorecard, formula inventory, canonical layer inventory และ baseline renders
- Exit: tracked tree สะอาด, source ownership ชัด, baseline evidence reproducible และไม่มี unknown owner

### Wave 28-1: Calculation Authority
- ย้าย calculation ownership ออกจาก `cair_to_generator` และ renderers ไป calculators/discipline ledgers
- ล็อก electrical, sanitary, structural และ quantity formulas กับ profile IDs/checksums ที่มีอยู่จริง
- Independent oracle คำนวณซ้ำจาก evidence manifest ด้วย implementation/test table คนละชุดกับ production calculator
- Exit: input สองชุดให้ผลต่างตามสูตร, identical input ให้ semantic result เดิม และไม่มี reference-image number ใน runtime

### Wave 28-2: Drawing Models
- สร้าง pure model builders: architectural drawing set, electrical topology/panel schedule และ sanitary route model
- รองรับ confirmed geometry ก่อน; preliminary synthesis ใช้เฉพาะเมื่อ Brief มี source พอและต้อง deterministic/traceable
- เพิ่ม validation: contiguous floors, room containment, opening-on-wall, route connectivity, orphan fixtures และ basic wall/column/footing intersection checks
- Exit: model JSON, semantic hash, validation report และ source map ผ่านก่อนเริ่ม renderer

### Wave 28-3: MEP Closure
- SLD ใช้ circuits ทั้งหมดจาก `ElectricalLedger`: utility, meter, main breaker, panel, ground, branch nodes, protection, wire และ phase
- Load Schedule เลือก 1-phase/3-phase จาก service type; totals, demand, phase balance และ classifications มาจาก ledger เดียวกับ SLD
- Pipe Layout ใช้ fixtures/routes/diameter/slope/stack/vent/supply จาก `SanitaryLedger`; PDF เป็น overview ส่วน DXF มี editable engineering layers
- Exit: SLD circuit IDs = Load Schedule = DXF electrical; Pipe fixtures/routes = schedules/BOQ/DXF sanitary

### Wave 28-4: Floor Plans And Canvas
- รองรับ `area_rows`, `wet_core_left`, `wet_core_right`; variant selection persist ใน spec version แล้วสร้าง design run ใหม่
- Floor plans มี walls, openings, doors/windows, room names/areas, primary furniture/fixtures, dimensions, grids, north, scale และ title block
- Canvas ใช้ drawing model เดียวกัน, มี room palettes/furniture intents, stable fit transform และไม่มี cumulative zoom/resize loop
- Exit: เปลี่ยน variant/room count แล้ว Canvas, floor PDF และ DXF เปลี่ยนร่วมกันโดย IDs และ dimensions ตรงกัน

### Wave 28-5: RCP, Roof And Site
- RCP F1/F2 มี ceiling boundary/grid, lighting symbols, circuit IDs, switch relation, legend, dimensions และ material schedule
- Roof มี footprint, source-driven overhang, ridge/hip/valley, pitch arrows, drainage/downspouts, areas และ dimensions
- Site มี lot boundary/orientation, setbacks, footprint, access, utilities/drainage, north และ dimension chains
- Exit: ทุก feature ใน guideline มี source trace; fixed roof typologyทำได้แต่ scale/footprint/pitch/overhangต้องมาจาก Brief/profile

### Wave 28-6: Sections And Elevations
- สร้าง section จาก persisted section lines; แสดง levels, slabs, walls, openings, stairs, roof และ foundation
- สร้าง front/rear/left/right elevation จาก geometry เดียวกัน พร้อม levels, openings, roof profile และ dimensions
- ตรวจและแก้ coordinate-transform defects รวมถึงแกน `origin_x/origin_y`
- Exit: section/elevation แต่ละ sheet `>=80`, ไม่มี geometry ที่วาดแยกจาก floor/roof snapshot

### Wave 28-7: Professional DXF Package
- DXF เป็น AC1024/mm พร้อม Model Space และ Paper Space layouts แยกทุก sheet
- ใช้ canonical layer registry เดียว; ปิด mismatch 24/61 และล็อก color, linetype, lineweight, text style, DIMSTYLE
- ใส่ viewport scale, scale bar, title block 10 fields, `dim_id`, XDATA global IDs, source status และ manifest hashes
- Python/ezdxf เป็น generator/oracle เท่านั้น; เหลือ AutoLISP helper ตัวเดียวสำหรับ AutoCAD audit/inspection ห้ามคำนวณหรือสร้างบ้านอีกชุด
- Exit: CAD matrix 25 แถวและ hardening rows 26-45 มี row-by-row evidence ไม่มี `LOCAL_ONLY`

### Wave 28-8: PDF/XLSX/DXF Parity
- PDF ใช้ sheet models เดียวกับ DXF; XLSX ใช้ ledger rows เดียวกับ SLD/BOQ/schedules
- Cross-check areas, dimensions, floors, rooms, loads, breaker/wire, fixtures, pipe sizes/slopes, roof/site values และ quantities
- Normalize units/rounding ก่อน compare; mismatch ใด ๆ ต้องรายงาน ID, source value และ artifact value
- Exit: cross-artifact oracle ผ่าน 100% สำหรับทุกค่าที่ artifacts ใช้ร่วมกัน

### Wave 28-9: Regression And Variation Matrix
- Local/integration scenarios: 1-floor 2BR/1BA, 1-floor 3BR/2BA, 2-floor 3BR/2BA และ 2-floor 4BR/3BA
- ครอบคลุมสาม layout variants, confirmed/preliminary geometry, 1/3-phase, solar on/off, lot/roof changes และหลาย wet rooms
- Metamorphic tests ยืนยันว่าเปลี่ยน Brief แล้วเฉพาะ downstream ที่เกี่ยวข้องเปลี่ยน; identical input ให้ semantic hash เดิม
- ห้าม mock services/DB/API หรือ monkeypatch output; integration/live projects ต้องสร้างผ่าน Brief และ design-run pipeline จริง
- Exit: per-sheet scorecards, formula/vector/image/parser/cross-doc oracles ผ่าน และ intentional visual diffs ได้รับอนุมัติ

### Wave 28-10: Refactor Review
- Implementer AI หยุดที่ `REVIEW_READY` พร้อม review packet; อาร์ทีเซียตรวจและ refactor แบบ behavior-preserving
- ลด `dxf_generator.py` ให้เป็น orchestration; แยก model builders/render contributors/oracles โดยไม่เปลี่ยน semantic output
- ลบ duplicate/dead calculation paths หลัง parity proof เท่านั้น และใส่ comments เฉพาะ synthesis, transforms และ fail-closed rules
- Exit: semantic hashes/scorecardsก่อนและหลัง refactor ตรงกัน และ regression suite ผ่านซ้ำ

### Wave 28-11: Native AutoCAD, CD And Live
- Windows self-hosted runner ใช้ `accoreconsole.exe` เปิด, `AUDIT`, save, close, reopen และตรวจ pre/post semantic diff
- Manual gate ให้ผู้ใช้เปิด ZIP/DXF ชุดเดียวกันใน AutoCAD ตรวจ layers/layouts/scale/editability/lineweights แล้วลง sign-off
- Deploy ผ่าน canary แล้วรัน UI จริง: Brief -> design run -> variant -> calculate -> generate -> Preview -> Download
- Preview/download ต้องเป็น `export_id` และ manifest hash เดียวกัน; รัน `post-deploy-live-file-open`, `live-e2e`, `live-visual`, `live-gate`
- Evidence ต้องมี calculation manifest, drawing model, scorecards, DXF/PDF/XLSX oracles, AutoCAD logs/screenshots และ anti-forgery verdict
- ถ้า production ยัง `503` หรือ billing ปิด ให้สถานะ `BLOCKED_EXTERNAL`; ห้าม claim PASS หรือแทนด้วย local result

## Merge And Completion
- Merge เข้า `main` ได้เมื่อทุก sheet ทุก scenario `>=80`, calculation/data completeness ผ่าน, native runner + manual sign-off และทุก live gate เขียวจริง
- ใช้ status monitoring แบบ bounded command/event watch; ห้ามสร้าง scheduled heartbeat หรือ rerun ถี่โดยไม่มี state change
- Cleanup test DB ได้เฉพาะ project IDs ที่สร้างโดย run นั้นหลัง archive evidence; ห้ามแตะ catalogs, profiles หรือ user projects
- Final claim ต้องระบุ commit SHA, design run/export IDs, CI/CD run IDs, artifact names, AutoCAD verdict และข้อจำกัดที่ยังต้องให้วิศวกรรับช่วง
