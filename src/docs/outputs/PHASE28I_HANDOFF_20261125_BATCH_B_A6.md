# SCAFFOLD Phase 28I — จุดรับงานต่อ 25 พฤศจิกายน 2026

## Goal และสถานะ
ปิด Release 1 ก่อน โดยให้ Batch B สองเคสเดิมกับ A6 ผ่านบนโค้ดชุดเดียวกัน จากนั้นผ่าน Required CI, Deploy และทดสอบสร้าง เปิด ดาวน์โหลดจากหน้า Documents บน https://scaffold-web-portal-rc5mtgajza-as.a.run.app/ ตรวจ revision และไฟล์จาก run เดียวกัน แล้วทำข้อ 3 ตรวจความอ่านง่าย ตัวเลขข้าม CAD/PDF/XLSX/BOQ และ PDF/A ตามแผน แก้เฉพาะสิ่งที่กระทบการอ่านหรือความถูกต้อง ตรวจบนเว็บอีกครั้งก่อนปิด Goal
สถานะงาน OPEN. Goal กลับมาทำต่อแล้วตามคำสั่งล่าสุดของผู้ใช้ ยังไม่มี CI/Deploy หรือผลเว็บสำหรับการเปลี่ยนแปลงล่าสุด ห้ามลบ Redis
เกณฑ์ของผู้ใช้: CAD ±0.5 มม. สำหรับมิติที่เทียบหน่วยและต้นทางเดียวกัน เป้าการนำเสนอราว 80–90% ตัวเลขวิศวกรรมต้องตรวจกลับถึงต้นทางได้ งานเกมและ IngeTrazo เลื่อนไว้ก่อน

## เริ่มรับงานจากที่นี่
ทำงานใน D:/Linux_Work/SCAFFOLD_canvas_detail สาขา codex/phase28-engineer-ready-cad ฐาน HEAD c26b508 มีงานค้างใน working tree รวมไฟล์ที่ยังไม่ได้ track ผลทดสอบอ้างถึง working tree บนเครื่องนี้ การ checkout เฉพาะ HEAD จะได้งานไม่ครบ ตรวจ git status ก่อนแก้
อ่าน AGENTS.md, .planning/STATE.md, .planning/phases/28-engineer-ready-cad-cross-artifact/28I-PLAN.md และ src/docs/outputs/PHASE28I_DOCUMENT_INTEGRITY_PROMOTION_RCA_20261114.md
แผนแนบเดิม: C:/Users/Welcome/.codex/attachments/2d65a855-ac95-499a-bdf4-d13b45746d01/pasted-text-1.txt

## หลักฐานและจุดแก้ถัดไป
- scratch/phase28i-standard-profile-batch-b-a6.xml มี 5 เคส ผ่าน 3 (A6 ทั้งสองและการเลือก framing profile) ตก 2 ไม่มี setup error
- src/backend/app/services/design_runs.py เรียก select_framing_declaration ใน src/backend/app/services/calculators/roof_framing_draft.py เพื่ออ่าน candidate จาก StandardProfile ของ Run. การทดสอบยืนยันการ replay หลังเปลี่ยน catalog เฉพาะขอบเขตนี้ ยังไม่มีหลักฐานรับรองกำลังของ candidate
- เปิด src/backend/tests/generators/test_batch_b_source_dims.py ที่ _make_auxiliary_input, test_cad_quality_oracle_passes และ test_cad_quality_oracle_requires_paired_pdf. รูปด้านทั้งสี่ขาด ELEVATION_ROOF_SOURCE_GAP และ ROOF-PLAN ขึ้น ROOF_STRUCTURE_NEEDS_DATA / ROOF_DRAINAGE_NEEDS_DATA. อินพุตเดียวกันยังใช้ในเคสที่จงใจขาดข้อมูล
- งานถัดไปคือให้เคสบวกใช้ข้อมูลแบบร่างจากระบบจริง มีโปรไฟล์ที่ใช้ได้ จุดรองรับ/ทางถ่ายแรง และหลักฐานการระบายน้ำผูกกับ Run เดียวกัน ตรวจข้อมูลก่อนตัดสินคำเตือนในผู้สร้างรูปด้านและแปลนหลังคา เก็บเคสลบเดิมไว้ ห้ามเติมค่าลอยหรือลบคำเตือนเพื่อให้เทสต์เขียว
- รันสองเมธอด Batch B ข้างต้นพร้อม tests/services/test_phase28i_report_roof_views.py::test_a6_pdf_replay_matches_fresh_cad_from_downloaded_source จาก src/backend และเก็บ JUnit ใหม่ ใช้ PostgreSQL ทดสอบบน 127.0.0.1:55439 และแยก Redis ทดสอบจาก production
- scratch/phase28i-transfer-a6-file-check.xml ยืนยัน API/CAD ZIP/A7 บนเครื่องสำหรับกรณีคานถ่ายแรงที่ระบุต้นทาง รวมทั้ง A6 สองกรณี ไฟล์จริงอยู่ใน scratch/phase28i-upper-transfer-download-a45dd8b9/test_new_run_recovers_after_ex0/
- Redis ของ gateway เดิมเคยตอบ PING และอ่านค่าทดสอบคีย์ใหม่ที่ตั้ง NX/TTL 600 วินาทีสำเร็จ นี่เป็นผล ณ เวลาเทสต์ ยังไม่ใช่การตรวจข้อมูลทั้งหมด
- ข้อ 3: Owner Summary และ Load Schedule มีตัวอย่างที่อ่านได้ในรอบก่อน ส่วน BOQ รุ่นปัจจุบันยังต้องตรวจพิมพ์ ตัวเลข และการแบ่งหน้า เปิดโน้ตต้นฉบับ C:/Users/Welcome/Documents/Obsidian Vault/Report  ความถูกต้อง.md สำหรับตัวอย่างและความเห็นผู้ใช้
## Roof overflow note fit and local release check

The dedicated test PostgreSQL recovered. Production Redis was not used. With the hydraulic MTEXT line spacing at 0.9, the physical-drainage API download case and both A6 variants passed together. The CAD file preserves the 1:150 viewport and 3 mm letters. The two original Batch B cases still failed on all four elevations and ROOF-PLAN. Evidence: scratch/phase28i-spacing-batch-b-a6.xml and scratch/phase28i-overflow-spacing-downloads/cad.zip. The API test opened the downloaded A7 PDF in memory. A follow-up test-only change saves that PDF before opening it on the next run.

The two positive Batch B tests call the same _make_auxiliary_input as the negative control test_elevation_source_components_project_at_declared_dimensions, which explicitly requires both missing-source markers. Keep the negative input intact. The positives need independently sourced framing and hydraulic inputs and the product must evaluate those inputs before deriving CAD/PDF gap status. No deployment or URL acceptance for this revision.

The rated two-eave Batch B input now carries analytical outlet, gutter, vertical and lateral route, slope, and receiver sources. CAD and PDF resolve the geometry-only drainage-input warning from validated connected hydraulic capacity while retaining the structure gap and restoring drainage warnings on shortfalls. This is fixture evidence only. The original paired-PDF and CAD-only gate assertions remain intact, as does their separate missing-data control. scratch/phase28i-rated-drainage-batch-b-a6.xml: A6 2 passed; original Batch B 2 failed; the ROOF-PLAN missing source list now contains ROOF_STRUCTURE_NEEDS_DATA only. scratch/phase28i-drainage-gap-resolution.xml: 9 focused controls passed. Next address the structural member capacity and support evidence for the Batch B roof. No deploy.

Vertical bearing ratings now follow actual column IDs into the frozen gravity frame. Recomputed contact forces are checked separately against declared compression and uplift capacities for every load combination. A missing rating produces no positive evidence. This check does not establish lateral or moment resistance, connection interaction, member capacity, or whole-roof approval. scratch/phase28i-bearing-source-batch-b-a6.xml: 40 frame/draft checks and both A6 cases passed; both original Batch B gates still fail on the missing roof structure source. No hosted release. The positive Batch B fixture still needs a physically coherent source framing layout with column heads on its two-storey geometry.

The positive Batch B fixture now declares four aligned analytical columns on each of its two floors, generates framing with the same proposal/replay used for a new run, and includes a gravity frame with four column-linked directional contact ratings. CAD source-map verification now independently expects the actual roof member and bearing IDs at their model paths. A recorded numerical equilibrium residual (about 2e-8 kN*m at zero resultant) prompted component-wise relative balance using the sum of reaction magnitudes at the same physical units. Source demand does not establish member or joint strength. scratch/phase28i-gravity-balance-batch-b-a6.xml: 39 frame regression tests and A6 both variants passed, the original Batch B two failed on structural gaps. No deploy.

AR3: new-run profiles can now declare signed uniform vertical loads per projected roof area, including analytical uplift and distributed permanent equipment. Every named case requires a source reference, nonzero intensity and an explicit combination. Combined reactions on the 24 m² calibration roof match the independently integrated total in both directions. The Batch B fixture now exercises both gravity and uplift with per-column seat ratings. These are analytical loads, not a site wind or equipment selection. scratch/phase28i-uplift-batch-b-a6.xml: 38 passed including both A6, original Batch B two failed; scratch/phase28i-uplift-source-guard.xml: final zero-load rejection and signed-pressure replay passed. Section selection, stability and connection evidence remain open; no hosted release.

Automatic profiles can now declare a rectangular hollow catalog section. Net catalog area determines both candidate volume and member self-weight; principal inertias and torsion feed the elastic solver. The catalog identity and properties are frozen in the member layout, checked against the analysis source, and excluded from the solid-rectangle member calculator. Analytical solid/hollow controls for volume, area and reactions passed after binding (scratch/phase28i-frozen-catalog-section.xml). Earlier same-session combined check: 39 passed including A6, original Batch B two still failed (scratch/phase28i-catalog-weight-batch-b-a6.xml). No real catalog was selected, no C/Z or stability/connection approval, no deployment.

Batch B now uses the published Steel for Life Blue Book hot-finished RHS 200 x 100 x 4.0 row (UK v18 dimensions/properties; depth-to-solver local-y). Its 18.2 kg/m, 23.2 cm², major/minor inertias 1220/416 cm⁴ and torsional constant 983 cm⁴ are test inputs. Steel stiffness basis SCI P362 §4.1.2.6. This is an analytical fixture, not a Thai project grade or approved section. Checked saved scratch/phase28i-hfrhs-local-files/cad.zip: all 77 frame result rows retained the expected four SI properties; all five DXFs reopened with no audit errors. Saved floor-plan.pdf rendered two text-bearing pages. These are locally generated files. scratch/phase28i-hfrhs-batch-b-a6.xml: A6 two passed, original Batch B two still failed on roof structural disclosures. Stability and combined member/connection resistance remain open.

Batch B S355 HFRHS 200x100x4.0 now has a source-bound axial compression comparison against Steel for Life UK v18, https://www.steelforlifebluebook.co.uk/hfrhs/ec3-ukna/compression-s355. The fixture explicitly assumes effective lengths of 12 m in both axes. CAD model readback in scratch/phase28i-hfrhs-compression.zip: 154/154 axial checks (77 members x 2 combinations), maximum compression 16.568575 kN versus governing resistance 56.5 kN. Signed axial control proves a 4 kN compressive shortfall and no compressive demand in tension; table length shorter than the restraint assumption is rejected. This is conditional axial buckling evidence only. Combined action, actual restraints and joint resistance remain open. scratch/phase28i-compression-batch-b-a6.xml: 42 passed including both A6, both original Batch B still failed. No deploy.

Batch B HFRHS 200x100x4 S355, Steel for Life v18 table https://www.steelforlifebluebook.co.uk/hfrhs/ec3-ukna/bending-s355: uniaxial cross-section bending only. Local y (minor) 6.33165/24.6 kNm and local z (major) 17.80787/53.2 kNm maximum, 154 combinations per axis read back from scratch/phase28i-hfrhs-section-bending.zip. The separate signed analytical calibration rejects the 1.5 kNm reversal above a 1.25 kNm rating. No lateral stability, shear interaction or combined-action verdict follows from these independent axis comparisons. scratch/phase28i-section-bending-batch-b-a6.xml: 42 pass including both A6, 2 original Batch B fail. No deployment or production Redis writes.

Table applicability changed the Batch B analytical candidate: hot-finished S355 RHS 200x100x6.3 has both reduced-axis entries, whereas the earlier 4 mm row lacks the weak-axis entry. Updated mass, area, both inertias, torsion, gravity, bending and buckling ratings together. From Steel for Life v18 axial-force-bending-s355, n=0.1 row uses 49.7/80.9 kNm about solver y/z. Frozen CAD readback: scratch/phase28i-hfrhs-63-reduced-moments.zip; maximum absolute axial ratio 0.014779, 154/154 checked for each axis. Table-range and reduced-moment failures separately tested. These are each-axis checks under axial load; simultaneous biaxial/member interaction, restraint and connections still pending. scratch/phase28i-reduced-moments-batch-b-a6.xml: 42 pass incl. A6 twice; Batch B two fail. No deploy.

Added optional EC3 6.2.1(7) linear cross-section screening under axial force and both bending axes. Independent extrema within each combination give a conservative upper bound; results are conditional on the declared table interval and exclude shear/torsion and member buckling. A two-direction analytic control passes each pure-axis threshold but fails the combined bound at 1.4. Frozen CAD model readback scratch/phase28i-hfrhs-linear-interaction.zip: all 154 within bounds; maximum 0.2882477625. scratch/phase28i-linear-interaction-batch-b-a6.xml: 42 pass including A6 both variants and 2 original Batch B fail. Next check restraint, member stability interaction, shear/torsion and actual joints; no deploy or production Redis change.

Optional closed rectangular hollow section transverse shear/torsion screen now travels through frame recomputation. Batch B readback verifies 154 combinations, major-direction shear resistance rounding to the published 489 kN, perpendicular-direction capacity at half that value for this 200x100 envelope, and elastic torsion using published Wt=208 cm³. Maximum sum of component demand/resistance magnitudes 0.32854182. This is a screen only. Source: https://www.steelforlifebluebook.co.uk/explanatory-notes/ec3-ukna/bending-tables/ . Evidence scratch/phase28i-hfrhs-shear-torsion.zip and scratch/phase28i-rhs-shear-batch-b-a6.xml (42 pass, both original Batch B still fail, A6 passes twice). No deploy. Member stability, authenticated restraint and joint checks still outstanding.

Frame report v4 preserves global XYZ forces and moments exerted by individual submember ends on their source nodes for every combination. Each row identifies the physical member and opposite node. Local validation checks six-component equilibrium against support reactions at every node. Previously saved report schemas v1-v3 retain their existing replay shape. Independent readback of scratch/phase28i-joint-actions.zip found 154 ends at 42 nodes; the largest absolute component residual across both combinations was 1.21e-9 in its native units. This establishes connection demand only, not joint resistance. scratch/phase28i-joint-actions-batch-b-a6.xml: 42 pass, two original Batch B fail; A6 both pass. No deploy.

## Current checkpoint — 26 November 2026

Release 1 and the full Goal remain open.

### Implemented behavior and acceptance evidence

The optional connection-end source binds a physical member ID, its XYZ node
and its directed neighboring node to six symmetric global limits, a detail
reference and a rating reference. The frame report stores the limits,
per-combination utilization and a row for every end. A supplied subset leaves
unmatched ends explicitly marked missing. An undersized envelope remains a
shortfall. Empty/duplicate/unmatched source, stale saved results and nonfinite
utilization are rejected.

The saved-model controls exercise missing coverage, falsified limits,
falsified utilization and changed joint forces after rewriting both the
model and manifest hashes. All are rejected by independent recomputation.
The calibration has one shortfall and one missing detail. Saved artifact
scratch/phase28i-connection-coverage-downloads/analytical-connections-cad.zip.

New optional RHS member stability checks cover Class 1/2 sections explicitly
declared non-susceptible to torsional deformation, Cmy=Cmz=1, effective
lengths at least the physical member span, and lateral table length at least
the declared unrestrained length. The upper bounds kyy=kzz=1.8 and
kyz=kzy=1.08 use the axial demand range up to each declared buckling
resistance. Both local-axis interaction equations are evaluated for every
combination. Table/classification limits and finite values are checked.
These are conditional checks against declared restraint assumptions.
They do not verify actual construction restraints or connection strength.

Sources were visually inspected from downloaded SCI P362 Appendix D and
SCI AD552, February 2026. The latter corrects figure routing in the current
P362 table. The older PDF's own figures label RHS separately. Source URLs

- https://steelconstruction.info/upload/Wiki-Files/6/6a/SCI_P362.pdf
- https://steelconstruction.info/upload/Wiki-Files/d/d1/AD-552.pdf
- https://www.steelforlifebluebook.co.uk/hfrhs/ec3-ukna/axial-force-bending-s355

RHS readback has 77 members and 154 combinations. Highest interaction bound
is 0.490038745. Source PDF and output SHA256 values are recorded in
scratch/phase28i-connection-coverage-downloads/rhs-stability-readback.json.
The actual Batch B candidate still has ZERO connection end details.

### Verification boundary

- scratch/phase28i-connection-coverage-controls.xml — 2 focused controls PASS.
- scratch/phase28i-connection-readback-batch-b-a6.xml — 45 frame controls PASS,
  four database setup errors while the dedicated PostgreSQL was stopped.
  The database was recovered on its existing local directory and port.
- scratch/phase28i-restraint-stability-final-api-a6.xml — 49 PASS / the
  original 2 Batch B FAIL, 162.02 s. Includes all 46 current frame controls,
  actual gravity API new-run/export/download and both A6 variants.
- A subsequent finite-number guard rejects an oversized integer table
  length with a controlled source error. The final same-source focused
  run is scratch/phase28i-stability-finite-final-a6.xml — 48 PASS / original
  Batch B 2 FAIL, 38.22 s. This last run includes A6 twice and all 46 frame
  controls, without repeating the API case.
- Ruff PASS on roof_frame_analysis.py, roof_framing_draft.py,
  roof_member_stability.py and the frame test module. Mypy PASS on those
  three calculator modules.
- Saved API files are api-gravity-cad.zip and api-gravity-roof-plan.pdf in
  scratch/phase28i-connection-coverage-downloads. The API receipt above
  establishes their generation/download lineage. All five DXFs reopened
  with zero audit errors and zero fixes. Both A7 pages rendered and were
  visually inspected. The continuation page preserves the roof structure,
  footprint and soffit disclosures. File hashes are in api-file-readback.json.
  No native AutoCAD or hosted URL acceptance is claimed here.

Self-review is scoped to these changes under the canonical AGENTS.md.
Goal/release acceptance remains incomplete. The original two Batch B
assertions are unchanged and fail on the four elevation source markers and
ROOF_STRUCTURE_NEEDS_DATA. The required next engineering evidence includes
actual restraint applicability and connected joint design, automatic
candidate selection, and remaining AR1–AR5 assembly/hydraulic source proof.
An independently checked linear end envelope alone does not close those
items. Required hosted CI and deployment still wait for both original
Batch B gates and A6 to pass together. Item 3 follows that first release.
Keep Lapin as a sanitary-table reference for item 3. Production Redis was
not connected to or modified in this checkpoint.

## Latest checkpoint — 26 November 2026, geometric weld components

Release 1 and the Goal remain OPEN. The final combined receipt is
`scratch/phase28i-weld-warning-final-api-a6.xml`, with 69 PASS / the original
2 Batch B FAIL, no errors or skips, 213.240 seconds. It includes all 66 frame
controls, the real two-new-run API/CAD/A7 download case and both A6 variants.
The earlier 48/2 and 49/2 receipts above retain their historical scope.

Declared S355 rectangular-hollow-section end details can now supply actual
flat-face fillet-weld segments. The calculator checks their end plane and
face geometry, declared wall/corner dimensions, throat, effective lengths,
non-overlap and section/catalog identity. It derives weld area, centroid,
line inertia and per-combination force/moment stress. Source-bound maximum
stress, resistance, utilization, controlling weld/member/case and remaining
coverage survive CAD and A7. The displayed result is explicitly weld-only.
Parent RHS wall, connecting plate and joint stiffness remain separate checks.

SCI P362 printed pages 80–81 were visually inspected for simplified fillet
weld resistance and effective-length rules. The calibration section rows
were checked against downloaded Steel for Life UK v18 HTML. Their source
URLs, exact hashes and assumptions are in
`scratch/phase28i-weld-sources/source-receipt.json`. The 470 MPa weaker-part
strength is an explicit calibration assumption, without a material
certificate or a verified plate/wall assembly.

The actual API test first creates a run without end details, then creates
a NEW run with a deliberately undersized support-incident detail. It
checks that the first frozen snapshot and original editable roof properties
are unchanged. The final downloads are in
`scratch/phase28i-weld-warning-actual-downloads-20261126/`. All five DXFs
reopened with zero audit errors/fixes, and both A7 pages rendered and were
visually inspected. CAD and A7 print the same 10518.9 / 241.204 MPa and
43.61 utilization, SHORTFALL and 269 missing end details. The A7 first page
shows SHORTFALL and directs the reader to the continuation. Capacity
approval remains false. This negative calibration is not a passing design.

The same ZIP's A-ARCH.dxf was opened/audited in AutoCAD 2026, saved as DWG,
reopened/audited with zero errors/fixes and plotted into eight architecture
layouts. Evidence is in
`scratch/acceptance-runs/phase28i-weld-arch-roundtrip-20261126/`.
`native-roundtrip.json` records the open/save stage and its then-pending
plot; `native-plot.json` records the subsequent plot. The later
`weld-native-readback.json` verifies identical CAD/A7/native weld notes,
in-page text and physical scale. A-301 at 1:200 measures
33.4962489 x 74.5066602 mm for the 6700 x 14900 mm roof, against
33.5 x 74.5 mm expected. Nominal CAD character height is 3 mm. The PDF font
EM size is a distinct font metric. Both A7 pages and native A-301 were
visually inspected. No full-set native or hosted acceptance is claimed.

Self-review repaired UUID floor ownership normalization and report viewport
bounds before the final test run. Ruff passed for nine changed modules/tests;
Mypy passed for five product modules. Independent rigid rotation,
translation and force reversal preserve calculated weld stress to 1e-10.
Full requirement, file and verification detail is in
[the scoped review packet](PHASE28I_WELD_COMPONENT_REVIEW_PACKET_20261126.md).

Next preserve both original Batch B assertions and missing-source negatives.
Complete applicable restraint, connected joint wall/plate/stiffness and
bearing evidence, bounded automatic candidate selection, and the remaining
AR1–AR5 source/assembly/hydraulic requirements. The actual original positive
Batch B source still has zero connection details. A single end's weld
component result cannot clear the aggregate structural gap. Then rerun the
two original gates with A6 on one source, required CI, deploy and prove
Generate/Open/Download on the original URL. Item 3 and Lapin sanitary-table
reference follow the first release. Production Redis was not connected to
or modified. No new gallery, Obsidian publication or cosmetic expansion.

## Latest checkpoint — bounded member search, 26 November 2026

Optional selected StandardProfile/direct input now supports one to eight
RHS candidates under common external loads/restraints, explicit strength
and serviceability combinations and sourced displacement limits. Every
candidate uses real geometry, its own net-area self-weight and frame result.
Select minimum weight meeting declared member bounds, with deterministic
ties and explicit exhaustion. Source/outcomes freeze in the Run/calculation
and rebuild on reload. No capacity approval or removal of source warnings.

Current verification comprises three separate source-consistent receipts,
not one full suite: unit117PASS, real API1PASS, A6 bothPASS/originalBatchB2FAIL.
Seven changed product/test/CI hashes verified unchanged. The whole new unit
module is in the CAD CI lane; local selector117PASS, Ruff5/Mypy2PASS.
See scratch/phase28i-member-search-final-readback.json.

Actual four-support roof exhausts all candidates on member bounds/clearance.
A retry adds four explicit real calibration columns and selects the rotated
published RHS, with all principal-axis properties/ratings rotated together.
Its171members/eightbearings weigh73.0324723021kN, strength-screen0.5485125203,
displacement0.3372260279 and342missing connection ends. No automatic supports
or safe default project design is claimed. First frozen Run and editable
roof unchanged. Five delivered DXFs audit clean; two A7 pages inspected.
Full search rationale is frozen in the Run/calculation and separate JSON,
not yet in CAD proof. This is a specific remaining AR5 task. All three owned
calibration projects verified absent after fixture cleanup. Redis unchanged.

Read [the current review packet](PHASE28I_MEMBER_SEARCH_REVIEW_PACKET_20261126.md)
for exact output paths/hashes and genuine API negatives. Continue applicable
joint/restraint/bearing/assembly and default support/profile evidence, then
both original Batch B gates with A6, required CI/deploy and original-URL
acceptance. Item3/Lapin follow Release1. Goal active, no new native/hosted proof.

## Downloaded member-search source — 26 November 2026

The actual CAD ZIP now carries the frozen architecture/search source.
Independent verification reruns every candidate and compares the selected
frame, roof and supporting columns to the delivered model. Source-map
identity binds the selection separately from exact Run/export lineage.
The first actual ZIP exposed load-factor ordering drift. Canonical ordering
fixes new analyses while preserving the existing legacy replay.

Final local verification was 134 unit PASS and 4 API/A6/incomplete-control
PASS with the two original Batch B gates still failing. Five delivered
DXFs audited clean and both A7 pages rendered and were inspected. Verified
1357 frozen source/dependency inputs. Evidence and hashes are in
[the delivery packet](PHASE28I_MEMBER_SEARCH_DELIVERY_REVIEW_PACKET_20261126.md).
The delivered 171-member roof has 90 mixed-role axis nodes in a rigid-axis
model. Physical connections and restraints at those nodes still need a
detail and evidence. Release 1 remains open.

## Bearing contact checks — 26 November 2026

Signed six-action bearing envelopes now run against the recomputed force
and eccentric moment at each declared column head. Failed contact ratings
reject member candidates. In the real API calibration, all four deliberate
shortfalls are independently reproducible from the delivered CAD. Five
DXFs audit clean and both A7 pages were inspected. The old Run and editable
roof are preserved. Unit 136 PASS. Combined actual API and A6 3 PASS with
both original Batch B positives still failing. The original Batch B
inventory has four rated vertical contacts, zero six-action envelopes
and 154 ends without connection details across 42 nodes.
[Follow-up evidence](PHASE28I_WELD_COMPONENT_REVIEW_PACKET_20261126.md)

## Declared member-end releases — 26 November 2026

New frame input accepts declared local-y and/or local-z bending releases
bound to actual member ends and exact frozen XYZ. The analysis recomputes
the released moments and rejects unsupported mechanisms. Prior rigid
sources keep their previous results.

The original 77-member source now has a separate restraint sensitivity
receipt. Local-z release at 50 purlin ends increases maximum local-depth
displacement from 16.04 to 37.03 mm and maximum column-head moment from
32.87 to 37.17 kN·m. Releasing this axis at all 154 ends is unstable.
These are analytical variants. The original required tests still use their
existing incomplete source. The next required evidence is actual joint
geometry and stiffness/rotation capacity appropriate to each role and action.

Final unit verification 137 PASS. One API two-Run case and both A6 variants
passed against the same state. Both original Batch B gates still fail.
Independent readback of the actual CAD checked the declared axis and its
0 kN·m end moment. Five DXFs audit clean and two A7 pages opened and were
visually inspected. All 1357 frozen source/dependency inputs verified.
Previous Run and editable roof data were preserved.

Receipts are scratch/phase28i-bending-release-unit.xml,
scratch/phase28i-bending-release-api-batch-b-a6.xml,
scratch/phase28i-original-batch-b-release-sensitivity.json and
scratch/phase28i-bending-release-downloads/test_actual_new_run_freezes_we0/cold-readback.json.
No hosted CI or deployment and no production Redis operation.

## Released-end rotation checks — 26 November 2026

The solver obtains each end tangent from the verified displacement
curve and subtracts the local rotation of the same joint. A declared
directional limit shortfall rejects the candidate. Signed axes and
reversal verified against a closed-form beam case. The original Batch B
purlin sensitivity now records signed demands and controlling end IDs
in scratch/phase28i-original-batch-b-rotation-sensitivity.json. The
original fixture still has no applicable physical connection rating.

The first real export exposed an overfull CAD note band. The fit
repair retains the note at 3 mm and gives the connection report access
to the existing measured report placement. Local API CAD/A7, both A6
cases and 22 final focused controls pass. Original Batch B fails
twice. The final runtime receipt is
scratch/phase28i-end-rotation-fit-api-batch-b-a6.xml. The independent
readback and both rendered pages are under
scratch/phase28i-end-rotation-fit-downloads/test_actual_new_run_freezes_we0/.
The CAD and A7 both print 4.73648 / 2 mrad shortfall. Five DXFs audit
clean. The old Run and editable roof are preserved. Production Redis
was not accessed. Goal active and Release 1 open.

## Section fit and bearing identity — 26 November 2026

Declared square-cut member bodies now replay in 3D from the frozen
orientation, cut schedule and section envelope. Analytical and
independent optimization controls verify the overlap result. Candidate
selection rejected a geometry shortfall even though member strength
and displacement passed. In original Batch B, the untrimmed 77-member
layout has 252 overlapping pairs. 82 lack any common analytical
endpoint. Trial purlin cuts still leave 132 pairs. These diagnostics
do not set actual cuts or prescribe connections.

Original bearing selection is by member ID. Two of four seats pick
an inclined rafter whose end half-depth projects 13.397 mm less
vertically than the frozen seat offset. In a separate replay, each
column has a horizontal eave alternative with 10,000 mm² of gross
rectangular projected overlap and the same solved support actions.
The next product change should bind a verified contact footprint to
the actual selected body, including cut setback and fit geometry,
before counting the physical seat as resolved.

Unit 139 PASS. Actual API CAD/A7 and both A6 checks PASS. The original
two Batch B positives remain failed on missing structural source.
The independent CAD readback and visually inspected A7 are in
scratch/phase28i-section-fit-downloads/test_actual_new_run_freezes_we0/.
The separate 135-member API calibration reports 292 overlaps in both
files. The CAD note fits at 3 mm on A-301 at 1:150, and all five DXFs
audit clean. All 1358 frozen inputs verified. See scratch/phase28i-section-fit-api-batch-b-a6.xml.
The Goal stays active. Deployment and live verification are pending.
Production Redis was not accessed.

## Horizontal eave seat checkpoint — 26 November 2026

The optional `horizontal_eave_bottom_overlap` profile now resolves a
seat from actual level eave bottoms, column outlines and declared cuts.
The version 2 reader independently rebuilds each footprint. The version
1 contract still replays prior Runs. On original Batch B geometry with
only the new profile enabled, each of the four heads has 20,000 mm²
gross overlap across two beams. This geometry is separate from effective
bearing area and joint resistance. The analytical seat force/moment
reference is still the axis seat.

The separate draft-to-download API exercise also reports four 20,000 mm²
seats. The reopened ZIP and both PDF pages were checked. Five DXFs audit
with zero errors and fixes. Both formats show the same note and the
existing missing-source warnings. Unit 140 PASS. Actual API and A6
3 PASS, original Batch B 2 FAIL on the same 1,358-file source freeze.

- Unit receipt `scratch/phase28i-horizontal-seat-unit.xml`.
- A6/Batch B receipt `scratch/phase28i-horizontal-seat-api-batch-b-a6.xml`.
- Source freeze `scratch/phase28i-horizontal-seat-source-freeze.json`.
- Original footprint replay `scratch/phase28i-original-batch-b-seat-product-readback.json`.
- ZIP, PDF, independent readback and rendered pages
  `scratch/phase28i-horizontal-seat-downloads/test_actual_new_run_freezes_we0/`.

Resume from original Batch B member fit and joint details. The legacy
untrimmed layout still gives 252 overlapping envelopes. The two original
tests still fail with `ELEVATION_ROOF_SOURCE_GAP` and
`ROOF_STRUCTURE_NEEDS_DATA`. Release 1 remains open, with deployment and
the same-URL journey pending. Production Redis was not accessed. Lapin
stays a reference for plumbing tables during item 3.

## Batch B direct repair checkpoint: anchor-first framing

Continue in the canonical CAD worktree and the existing PR #115. Base HEAD
before this repair was c26b50852e6f41766448054a224895ed4240208b.
This is a local, uncommitted repair; Release 1 stays OPEN. Do not infer that
component results approve a joint, authorize deployment, or close the Goal.

- Reproduced both original failures on the unchanged baseline with the
  incomplete-input negative passing (46.53 s, local isolated PostgreSQL).
- Fixed an upstream geometry defect in roof_framing_draft.py: the legacy
  regular grid was generated independently before mandatory eave support
  rows were inserted. In the original two-storey fixture it created
  parallel eave/purlin rows just 37.5 mm apart. Added explicit
  station_layout=subdivide_between_anchors for opt-in new Runs. It orders
  required anchors first, subdivides each interval within the same maximum
  spacing, and retains the original algorithm for profiles without the
  option so prior frozen Runs can replay.
- Switched only the supported Batch B fixture to this mode and to the
  existing horizontal eave bearing mode. The geometry probe retained 77
  members and all four actual 20,000 mm2 gross bearing footprints, reduced
  untrimmed overlap pairs from 252 to 170, and reduced pairs with no shared
  analytical endpoint from 82 to 0. The remaining 170 shared-end envelope
  intersections are NOT automatically accepted. Closed analytical axes,
  gross area, and visible notes are not evidence of an assembled joint.
- Next: preserve the same source house and opening/label assertions.
  Resolve actual shared-end body fit and provide traceable joint,
  restraint and bearing evidence, recompute the same Run, and only then
  resolve the structural gap through a single validated source path used
  by CAD/PDF and independent reader. Keep original assertions intact:
  paired PDF PASS, no PDF NEEDS_EVIDENCE, incomplete-input FAIL with
  visible warning, both A6 variants and old Run replay unchanged.
- After local closure, push only scoped reviewed changes to the existing
  PR and verify real hosted node receipts on the candidate revision.
  No merge/CD until the effective pipeline can run without deleting
  production Redis keys. Two current post-deploy steps call a reset
  script using REDIS_URL; isolate or use a verified no-deletion path
  first. Do not print or use that secret during diagnosis.

### Narrow rollback if a regression cannot be corrected

Pre-edit byte-for-byte copies of roof_framing_draft.py,
test_batch_b_source_dims.py, and this Markdown are under
%TEMP%\scaffold-dot-batchb-rollback-20261126 (suffix .before).
The test source and this Markdown already included independent work
before this repair. Do not run git reset --hard, git clean, restore a
whole directory, or force-push. Before any rollback, review a diff
against those exact copies and protect any newer edits; then revert
only the new station-layout and fixture-test hunks. If the scoped change
was already committed, use git revert on that isolated repair commit,
not on the pre-existing work. Re-run the original Batch B tests, A6
and legacy replay after rollback.


### Verified post-change receipts

- scratch/acceptance-runs/phase28i-dot-anchor-repair-20261126/scaffold-dot-anchor-controls.xml:
  97 passed, excluding the two original gate tests from this broad control run.
- scratch/acceptance-runs/phase28i-dot-anchor-repair-20261126/scaffold-dot-anchor-batchb-a6.xml:
  four passed (new seat/geometry regression, incomplete-input negative,
  one-floor A6 and expanded A6). Both original Batch B cases still fail
  with the explicit structural source markers. No test setup errors.
- An off-model square-cut feasibility probe using the repaired geometry
  avoided box overlap by shortening 55 members while preserving the eave
  beams. It required a trial cut up to 373.206 mm at a tie end. These were
  exploratory geometric bounds, not an admissible joint design: no
  connector geometry, verified stiffness/capacity, or physical load path
  was supplied. Do not adopt these cuts or clear the warnings from them.
- The original quota-limited Codex Goal now references this file. No
  worktree, PR commit, push, merge, deploy, or Redis change was made.

Verified reverse patch: scratch/acceptance-runs/phase28i-dot-anchor-repair-20261126/anchor-repair-code.patch
Read anchor-repair-file-hashes.json and verify there are no newer overlapping edits. git apply --reverse --check passed; no rollback was performed. The patch contains only Dot code/test changes, not the older dirty worktree changes or the handoff.

Corrected geometry inventory: scratch/acceptance-runs/phase28i-dot-anchor-repair-20261126/batch-b-repaired-joint-inventory.json binds each of the 42 analytical nodes and 154 member ends to its roles, remaining uncut interference, and any of the four source column IDs. It intentionally records missing connection details and makes no engineering claim.


Existing API export regression: 2 PASS, zero failures/errors/skips.
Receipt: scratch/acceptance-runs/phase28i-dot-anchor-repair-20261126/scaffold-dot-legacy-export-api.xml.
This reran actual CAD/PDF downloads for both a supplied weld-detail Run and
a source-preserving member selection Run against the isolated local DB.
Ruff and git diff --check passed for the two modified code/test files.
These checks do not turn the two original Batch B quality tests green.
Stop before a hosted run until local Batch B closes or the user explicitly
requests a diagnostic CI run on a scoped, reviewable candidate.


## Exact Batch B closure check

The user asked to focus only on the two original Batch B cases. Reran the
exact two node IDs in the existing CAD worktree; both failed (0 passed,
2 failed, no setup error). Receipt:
scratch/acceptance-runs/phase28i-dot-anchor-repair-20261126/scaffold-dot-two-original-gates.xml.

Independently generated the exact same supported Batch B CAD ZIP and read
its frozen DrawingSet model, rather than assuming the last code change
supplied structural proof. The exported frame has 77 members and 154
end force records, but zero connection details, zero bearing envelopes,
and no section-fit check. Both the model and oracle still show structural
incompleteness: the four elevation sheets and roof plan block the local
gate. The unpaired test never gets to its PDF condition. Evidence:
scratch/acceptance-runs/phase28i-dot-anchor-repair-20261126/batch-b-original-gate-source-readback.json.

Resume here, not on A6 or other API test counts. Supply a traceable fitted
assembly/bearing/connection and restraint source for this fixture, then
implement a shared structural source check in the CAD/PDF generators and
independent package oracle that preserves warnings when evidence is
missing, shortfall, or mismatched. Do not substitute synthetic approval,
suppress markers, or weaken either assertion. Local and cloud release
remain open. No production code or tests changed during this exact
recheck; the earlier two-file patch remains reversible.


## Declared Batch B body-fit fixture

The original supported fixture now supplies explicit reproducible square-cut
body lengths from tests/fixtures/phase28i_batch_b_square_cut_screen.json
to the real frame analysis. The declared test scope is rectangular body
envelopes only, not a connection or fabrication design. CAD ZIP readback
recomputed a fit PASS across 77 members with no body envelope overlaps.
It also confirmed zero connection details and zero bearing envelopes;
cutting bodies clear does not prove a connected load path or capacity.

Exact results: 4 PASS (geometric fixture, original incomplete-source
control, original A6 one-floor and expanded) and original Batch B 2 FAIL
on the same structural source warnings. The production gap and both
original assertions were intentionally left unchanged. No GitHub push,
merge, deployment or production Redis operation. Receipts in
scratch/acceptance-runs/phase28i-dot-anchor-repair-20261126:
scaffold-dot-batch-b-declared-fit.xml and batch-b-square-cut-source-readback.json.

Continuation: obtain connector geometry/details and verified restraints
and bearing/end envelopes that match this source, then independently
recompute the structural closure predicate in CAD/PDF and saved-file
reader. Reject body-fit-only, weld-only, incomplete, shortfall, and
mismatched cases. Do not use earlier exploratory cuts as evidence of an
installed joint. The present fixture validates body fit only.

Rollback of this step: batch-b-square-cut-fixture.patch in the same
receipt folder passed git apply --reverse --check against the current
worktree. Revert this step before attempting to reverse the earlier
anchor-repair-code.patch. No rollback was applied.


## Physical end inputs for structural closure

Read real Batch B CAD export again and extracted all 154 directed ends,
G/UP solver actions, all four bearing nodes, and fitted cut-face centers.
Evidence: scratch/acceptance-runs/phase28i-dot-anchor-repair-20261126/batch-b-connector-inputs.json.
92 face centers no longer coincide with the analysis node after the fit
screen (maximum offset 373.22 mm in this analytical fixture). Existing
weld checks bind to an analytical endpoint, not to those relocated faces.
Do not reuse those checks or treat the zero-overlap cut screen as evidence
of connected geometry or member-end capacity. The missing source is a
rated connected assembly/restraint model, not simply a missing Boolean.

No roof clearance rule or Batch B assertion was changed during this
investigation. The last exact gate verdict remains 0 PASS / 2 FAIL.
